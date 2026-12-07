"""Players, Gems, daily claim and streaks, energy, shop, referrals, campaigns, cosmetics and titles.
Gems can never be sent between players: there is no function that moves Gems from one player to another."""
import datetime as dt
import hashlib
import json
import re

from . import pulls, rules
from .db import now, pool_day, today


class GameError(Exception):
    pass


# ---------- players ----------

def player(con, pid):
    p = con.execute("SELECT * FROM players WHERE pid = ?", (pid,)).fetchone()
    if not p:
        raise GameError("unknown player")
    return p


def join(con, pid, wallet, ref_code=None, name=None):
    """Get a player, creating them on first login: starter pack, starter Gems, referral welcome."""
    p = con.execute("SELECT * FROM players WHERE pid = ?", (pid,)).fetchone()
    if p:
        return p, None
    code = hashlib.sha256(pid.encode()).hexdigest()[:8]
    referrer = None
    if ref_code:
        r = con.execute("SELECT pid FROM players WHERE ref_code = ?", (ref_code,)).fetchone()
        referrer = r["pid"] if r and r["pid"] != pid else None
    con.execute("INSERT INTO players (pid, wallet, name, ref_code, referred_by, energy, energy_window) VALUES (?,?,?,?,?,?,?)",
                (pid, wallet, name or wallet[:4] + "…" + wallet[-4:], code, referrer, rules.ENERGY_MAX, energy_window()))
    add_gems(con, pid, rules.STARTER_GEMS, "starter", commit=False)
    if referrer:
        add_gems(con, pid, rules.REFERRAL_WELCOME, "referral_welcome", referrer, commit=False)
    starter = pulls.pull(con, pid, wallet, "starter", commit=False)
    con.commit()
    return player(con, pid), starter


# ---------- gems ----------

def balance(con, pid):
    return con.execute("SELECT coalesce(sum(amount), 0) FROM gems WHERE pid = ?", (pid,)).fetchone()[0]


def add_gems(con, pid, amount, reason, ref=None, commit=True):
    """Credit Gems. Earned Gems also pay the referrer their cut (one level, daily cap)."""
    con.execute("INSERT INTO gems (pid, amount, reason, ref) VALUES (?,?,?,?)", (pid, amount, reason, ref))
    if amount > 0 and reason in rules.EARNED_REASONS:
        referrer = con.execute("SELECT referred_by FROM players WHERE pid = ?", (pid,)).fetchone()["referred_by"]
        if referrer:
            paid_today = con.execute("""SELECT coalesce(sum(amount), 0) FROM gems
                                        WHERE pid = ? AND reason = 'referral_cut' AND date(ts) = ?""", (referrer, today())).fetchone()[0]
            cut = min(int(amount * rules.REFERRAL_CUT), rules.REFERRAL_CUT_DAILY_CAP - paid_today)
            if cut > 0:
                con.execute("INSERT INTO gems (pid, amount, reason, ref) VALUES (?,?,?,?)", (referrer, cut, "referral_cut", pid))
    if commit:
        con.commit()


def spend(con, pid, amount, reason, ref=None):
    if balance(con, pid) < amount:
        raise GameError(f"not enough Gems (need {amount})")
    con.execute("INSERT INTO gems (pid, amount, reason, ref) VALUES (?,?,?,?)", (pid, -amount, reason, ref))


# ---------- daily claim and streaks ----------

def claim_daily(con, pid):
    p = player(con, pid)
    day = today()
    if p["last_claim_day"] == day:
        raise GameError("already claimed today")
    yesterday = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    streak = p["streak"] + 1 if p["last_claim_day"] == yesterday else 1
    con.execute("UPDATE players SET streak = ?, last_claim_day = ? WHERE pid = ?", (streak, day, pid))
    add_gems(con, pid, rules.DAILY_GEMS, "daily", commit=False)
    card = None
    min_tier = rules.streak_reward(streak)
    if min_tier:
        card = pulls.pull(con, pid, p["wallet"], "streak", n=1, min_tier=min_tier, commit=False)[0]
    if streak == rules.REFERRAL_BONUS_STREAK and p["referred_by"]:
        _pay_referral_bonus(con, p["referred_by"], pid)
    con.commit()
    return {"gems": rules.DAILY_GEMS, "streak": streak, "streak_card": card}


def _pay_referral_bonus(con, referrer, referee):
    done = con.execute("SELECT 1 FROM events WHERE pid = ? AND type = 'ref_qualified' AND data = ?", (referrer, referee)).fetchone()
    if done:
        return
    con.execute("INSERT INTO events (pid, type, data) VALUES (?, 'ref_qualified', ?)", (referrer, referee))
    paid = con.execute("SELECT ref_bonus_paid FROM players WHERE pid = ?", (referrer,)).fetchone()["ref_bonus_paid"]
    if paid < rules.REFERRAL_BONUS_MAX:
        con.execute("UPDATE players SET ref_bonus_paid = ref_bonus_paid + 1 WHERE pid = ?", (referrer,))
        add_gems(con, referrer, rules.REFERRAL_BONUS, "referral_bonus", referee, commit=False)


# ---------- energy ----------

def energy_window(t=None):
    t = t or now()
    return f"{t.date().isoformat()}T{t.hour // rules.ENERGY_REFILL_HOURS * rules.ENERGY_REFILL_HOURS:02d}"


def energy(con, pid):
    """Current energy and when the next full refill happens (UTC, every 4 hours)."""
    p = player(con, pid)
    window = energy_window()
    if p["energy_window"] != window:
        con.execute("UPDATE players SET energy = ?, energy_window = ? WHERE pid = ?", (rules.ENERGY_MAX, window, pid))
        con.commit()
        e = rules.ENERGY_MAX
    else:
        e = p["energy"]
    t = now()
    next_refill = t.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=rules.ENERGY_REFILL_HOURS - t.hour % rules.ENERGY_REFILL_HOURS)
    return {"energy": e, "max": rules.ENERGY_MAX, "next_refill": next_refill.isoformat()}


def use_energy(con, pid):
    if energy(con, pid)["energy"] <= 0:
        raise GameError("no energy left")
    con.execute("UPDATE players SET energy = energy - 1 WHERE pid = ?", (pid,))


def buy_energy(con, pid):
    energy(con, pid)
    spend(con, pid, rules.ENERGY_REFILL_PRICE, "energy")
    con.execute("UPDATE players SET energy = ? WHERE pid = ?", (rules.ENERGY_MAX, pid))
    con.commit()


# ---------- shop ----------

def buy_pack(con, pid):
    p = player(con, pid)
    spend(con, pid, rules.PACK_PRICE, "pack")
    cards = pulls.pull(con, pid, p["wallet"], "pack", commit=False)
    con.commit()
    return cards


def stable_shop(con):
    rows = con.execute("SELECT id, symbol, name, image, tier FROM m.pool WHERE day = ? AND stable = 1", (pool_day(con),)).fetchall()
    items = [{**dict(r), "boost": rules.TRUMP[r["tier"]][0], "price": rules.TRUMP[r["tier"]][1]} for r in rows]
    return sorted(items, key=lambda i: (-i["boost"], i["symbol"]))


def buy_stable(con, pid, coin_id):
    item = next((i for i in stable_shop(con) if i["id"] == coin_id), None)
    if not item:
        raise GameError("not a stablecoin in the shop")
    spend(con, pid, item["price"], "trump", coin_id)
    con.execute("""INSERT INTO stables VALUES (?, ?, 1) ON CONFLICT(pid, coin_id) DO UPDATE SET qty = qty + 1""", (pid, coin_id))
    con.commit()


def buy_cosmetic(con, pid, item):
    if item not in rules.COSMETICS:
        raise GameError("unknown item")
    if con.execute("SELECT 1 FROM cosmetics WHERE pid = ? AND item = ?", (pid, item)).fetchone():
        raise GameError("already owned")
    spend(con, pid, rules.COSMETICS[item][2], "cosmetic", item)
    con.execute("INSERT INTO cosmetics VALUES (?, ?)", (pid, item))
    con.commit()


NAME_RE = re.compile(r"[A-Za-z0-9_]{3,16}")


def set_name(con, pid, name):
    """3 to 16 letters, digits or underscores, unique ignoring case (names show on the leaderboard)."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise GameError("username must be 3 to 16 letters, numbers or _")
    if con.execute("SELECT 1 FROM players WHERE lower(name) = lower(?) AND pid != ?", (name, pid)).fetchone():
        raise GameError("that username is taken")
    con.execute("UPDATE players SET name = ? WHERE pid = ?", (name, pid))
    con.commit()


def equip(con, pid, slot, item):
    """slot: frame, card_back, banner or title. item None removes it."""
    if slot not in ("frame", "card_back", "banner", "title"):
        raise GameError("unknown slot")
    if item is not None:
        if slot == "title":
            if item not in titles(con, pid):
                raise GameError("title not earned")
        elif not con.execute("SELECT 1 FROM cosmetics WHERE pid = ? AND item = ?", (pid, item)).fetchone() \
                or rules.COSMETICS[item][0] != slot:
            raise GameError("item not owned")
    con.execute(f"UPDATE players SET {slot} = ? WHERE pid = ?", (item, pid))
    con.commit()


def titles(con, pid):
    p = player(con, pid)
    earned = []
    if p["ref_bonus_paid"] >= 5:
        earned.append("recruiter")
    if p["streak"] >= 20:
        earned.append("diamond_streak")
    if con.execute("SELECT 1 FROM owned WHERE pid = ? AND mint_no = 1", (pid,)).fetchone():
        earned.append("first_edition")
    rekt = con.execute("""SELECT count(DISTINCT o.coin_id) FROM owned o
                          JOIN m.markets k ON k.id = o.coin_id AND k.snapshot_date = (SELECT max(snapshot_date) FROM m.markets)
                          WHERE o.pid = ? AND k.ath_change_percentage <= -99""", (pid,)).fetchone()[0]
    if rekt >= 10:
        earned.append("rekt_collector")
    return earned


# ---------- campaigns ----------

DEFAULT_CAMPAIGNS = [
    # id, name, description, kind, task, param, target, reward, code, multiplier
    ("hackathon_week", "Hackathon Week", "Open 3 packs", "task", "packs", None, 3, 100, None, None),
    ("meme_season", "Meme Season", "Win 3 rounds with Meme cards", "task", "trait_round_wins", "Meme", 3, 50, None, None),
    ("fresh_listing", "Fresh Listing", "Pull a card CoinGecko listed in the last 7 days", "task", "fresh_pull", "7", 1, 25, None, None),
    ("follow_jake", "Follow @jayowtrades", "Follow @jayowtrades on X", "social", None, "https://x.com/jayowtrades", 1, 100, None, None),
    ("promo_longtail", "Promo code", "Enter a promo code", "promo", None, None, 1, 50, "LONGTAIL", None),
]


def seed_campaigns(con, start, end):
    for c in DEFAULT_CAMPAIGNS:
        con.execute("""INSERT OR IGNORE INTO campaigns (id, name, description, kind, task, param, target, reward, code, multiplier, start, end)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (*c, start, end))
    con.commit()


def _progress(con, pid, c):
    p = player(con, pid)
    if c["task"] == "packs":
        return con.execute("SELECT count(*) FROM pulls WHERE pid = ? AND kind = 'pack' AND ts >= ?", (pid, c["start"])).fetchone()[0]
    if c["task"] == "wins":
        return con.execute("SELECT count(*) FROM events WHERE pid = ? AND type = 'win' AND ts >= ?", (pid, c["start"])).fetchone()[0]
    if c["task"] == "streak":
        return p["streak"]
    if c["task"] == "trait_round_wins":
        return con.execute("SELECT count(*) FROM events WHERE pid = ? AND type = 'round_win' AND ts >= ? AND data LIKE ?",
                           (pid, c["start"], f'%"{c["param"]}"%')).fetchone()[0]
    if c["task"] == "fresh_pull":
        return con.execute("""SELECT count(*) FROM owned o JOIN pulls u ON u.pid = o.pid AND u.day = o.day AND u.nonce = o.nonce
                              JOIN m.first_seen f ON f.id = o.coin_id
                              WHERE o.pid = ? AND u.ts >= ? AND julianday(u.day) - julianday(f.first_ts) <= ?""",
                           (pid, c["start"], int(c["param"]))).fetchone()[0]
    return 0


def campaigns(con, pid):
    t = now().strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for c in con.execute("SELECT * FROM campaigns WHERE start <= ? AND end > ? ORDER BY reward DESC", (t, t)):
        claimed = bool(con.execute("SELECT 1 FROM campaign_claims WHERE campaign_id = ? AND pid = ?", (c["id"], pid)).fetchone())
        item = {k: c[k] for k in ("id", "name", "description", "kind", "target", "reward", "end", "param", "multiplier")}
        if c["kind"] == "task":
            item["progress"] = min(_progress(con, pid, c), c["target"])
        item["claimed"] = claimed
        out.append(item)
    return out


def claim_campaign(con, pid, campaign_id, code=None):
    t = now().strftime("%Y-%m-%d %H:%M:%S")
    c = con.execute("SELECT * FROM campaigns WHERE id = ? AND start <= ? AND end > ?", (campaign_id, t, t)).fetchone()
    if not c or c["kind"] == "boost":
        raise GameError("no such active campaign")
    if con.execute("SELECT 1 FROM campaign_claims WHERE campaign_id = ? AND pid = ?", (campaign_id, pid)).fetchone():
        raise GameError("already claimed")
    if c["kind"] == "task" and _progress(con, pid, c) < c["target"]:
        raise GameError("task not finished")
    if c["kind"] == "promo" and (code or "").strip().upper() != c["code"]:
        raise GameError("wrong code")
    con.execute("INSERT INTO campaign_claims (campaign_id, pid) VALUES (?, ?)", (campaign_id, pid))
    add_gems(con, pid, c["reward"], "campaign", campaign_id, commit=False)
    if c["reward_item"]:
        con.execute("INSERT OR IGNORE INTO cosmetics VALUES (?, ?)", (pid, c["reward_item"]))
    con.commit()
    return c["reward"]


def win_multiplier(con):
    t = now().strftime("%Y-%m-%d %H:%M:%S")
    r = con.execute("SELECT max(multiplier) FROM campaigns WHERE kind = 'boost' AND start <= ? AND end > ?", (t, t)).fetchone()[0]
    return r or 1


# ---------- leaderboard ----------

def leaderboard(con, limit=20):
    def top(sql):
        return [dict(r) for r in con.execute(sql, (limit,))]
    return {
        "wins": top("""SELECT p.name, p.title, count(*) AS value FROM events e JOIN players p USING (pid)
                       WHERE e.type = 'win' GROUP BY p.pid ORDER BY value DESC LIMIT ?"""),
        "collection": top("""SELECT p.name, p.title, count(DISTINCT o.coin_id) AS value FROM owned o JOIN players p USING (pid)
                             GROUP BY p.pid ORDER BY value DESC LIMIT ?"""),
        "recruiters": top("""SELECT p.name, p.title, count(*) AS value FROM events e JOIN players p USING (pid)
                             WHERE e.type = 'ref_qualified' GROUP BY p.pid ORDER BY value DESC LIMIT ?"""),
    }
