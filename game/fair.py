"""Provably fair randomness.

Each UTC day has a secret seed; its sha256 is public before anything uses it, and the seed is revealed the next day.
Every random result is sha256(seed | Solana blockhash | ...context), so nobody, including us, knows a result in advance,
and anyone can recompute it later.
"""
import hashlib
import json
import secrets
import time
import urllib.request

from . import rules

SOLANA_RPC = "https://api.mainnet-beta.solana.com"


def day_seed(con, day):
    row = con.execute("SELECT seed, seed_hash FROM seeds WHERE day = ?", (day,)).fetchone()
    if row:
        return row["seed"], row["seed_hash"]
    seed = secrets.token_hex(32)
    seed_hash = hashlib.sha256(seed.encode()).hexdigest()
    con.execute("INSERT OR IGNORE INTO seeds VALUES (?,?,?)", (day, seed, seed_hash))
    con.commit()
    return day_seed(con, day)


_latest = {"at": 0.0, "value": None}


def latest_blockhash(max_age=20):
    """The newest finalized Solana blockhash and slot. The server refreshes it every few seconds in the
    background (refresh_blockhash), so requests don't wait on the RPC; this only calls it when that copy is stale."""
    if _latest["value"] and time.monotonic() - _latest["at"] < max_age:
        return _latest["value"]
    return refresh_blockhash()


def refresh_blockhash():
    req = urllib.request.Request(SOLANA_RPC, headers={"content-type": "application/json"}, data=json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "getLatestBlockhash", "params": [{"commitment": "finalized"}]}).encode())
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.load(r)["result"]
    value = res["value"]["blockhash"], res["context"]["slot"]
    _latest.update(at=time.monotonic(), value=value)
    return value


def digest(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()


def number(h, i):
    """The i-th 8 byte number in a hash (i = 0..3)."""
    return int.from_bytes(h[8 * i: 8 * i + 8], "big")


def roll_tier(h, min_tier=None):
    """Roll a tier from the odds. With min_tier, only that tier or rarer, at the same odds rescaled."""
    tiers = rules.TIERS if min_tier is None else rules.TIERS[: rules.TIERS.index(min_tier) + 1]
    total = sum(rules.ODDS_BP[t] for t in tiers)
    roll = number(h, 0) % total
    for t in tiers:
        if roll < rules.ODDS_BP[t]:
            return t
        roll -= rules.ODDS_BP[t]


def draw_card(h, tier_lists, min_tier=None):
    tier = roll_tier(h, min_tier)
    ids = tier_lists[tier]
    return tier, ids[number(h, 1) % len(ids)]


def chance(h, bp):
    """True with probability bp / 10,000."""
    return number(h, 2) % 10_000 < bp


def draw_stats(h, keys, n=rules.ROUNDS):
    """Pick n different stats in a fair random order."""
    return sorted(keys, key=lambda k: digest(h.hex(), k))[:n]


def bot_level(h):
    roll = number(h, 3) % 10_000
    for level, bp in rules.BOT_LEVEL_BP.items():
        if roll < bp:
            return level
        roll -= bp
