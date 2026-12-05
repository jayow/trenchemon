"""Pulling cards: packs, the starter pack, streak rewards and duel drops. Every pull is provably fair and gets a mint number."""
from . import fair, rules
from .db import pool_day, today


def tier_lists(con, pday):
    """Fighter ids per tier in a pool day, sorted by id (stablecoins never come from pulls)."""
    lists = {t: [] for t in rules.TIERS}
    for r in con.execute("SELECT id, tier FROM m.pool WHERE day = ? AND stable = 0 ORDER BY id", (pday,)):
        lists[r["tier"]].append(r["id"])
    return lists


def pull(con, pid, wallet, kind, n=rules.PACK_SIZE, min_tier=None, commit=True):
    """Pull n cards for a player. min_tier guarantees the first card is that tier or rarer."""
    day, pday = today(), pool_day(con)
    lists = tier_lists(con, pday)
    seed, _ = fair.day_seed(con, day)
    blockhash, slot = fair.latest_blockhash()
    nonce = con.execute("SELECT coalesce(max(nonce), 0) + 1 FROM pulls WHERE pid = ? AND day = ?", (pid, day)).fetchone()[0]
    con.execute("INSERT INTO pulls (pid, day, nonce, kind, pool_day, min_tier, blockhash, slot) VALUES (?,?,?,?,?,?,?,?)",
                (pid, day, nonce, kind, pday, min_tier, blockhash, slot))
    cards = []
    for slot_no in range(n):
        h = fair.digest(seed, blockhash, wallet, nonce, slot_no)
        tier, coin_id = fair.draw_card(h, lists, min_tier if slot_no == 0 else None)
        mint_no = con.execute("SELECT coalesce(max(mint_no), 0) + 1 FROM owned WHERE coin_id = ?", (coin_id,)).fetchone()[0]
        cur = con.execute("INSERT INTO owned (pid, coin_id, mint_no, pulled_tier, day, nonce, slot_no) VALUES (?,?,?,?,?,?,?)",
                          (pid, coin_id, mint_no, tier, day, nonce, slot_no))
        cards.append({"uid": cur.lastrowid, "coin_id": coin_id, "tier": tier, "mint_no": mint_no})
    con.execute("INSERT INTO events (pid, type, data) VALUES (?, 'pull', ?)", (pid, kind))
    if commit:
        con.commit()
    return cards


def verify(con, pid, wallet, day, nonce, seed):
    """Recompute a past pull from the revealed seed. True if every card matches."""
    import hashlib
    row = con.execute("SELECT seed_hash FROM seeds WHERE day = ?", (day,)).fetchone()
    if not row or hashlib.sha256(seed.encode()).hexdigest() != row["seed_hash"]:
        return False
    p = con.execute("SELECT * FROM pulls WHERE pid = ? AND day = ? AND nonce = ?", (pid, day, nonce)).fetchone()
    lists = tier_lists(con, p["pool_day"])
    got = [r["coin_id"] for r in con.execute(
        "SELECT coin_id FROM owned WHERE pid = ? AND day = ? AND nonce = ? ORDER BY slot_no", (pid, day, nonce))]
    want = [fair.draw_card(fair.digest(seed, p["blockhash"], wallet, nonce, s), lists, p["min_tier"] if s == 0 else None)[1]
            for s in range(len(got))]
    return got == want
