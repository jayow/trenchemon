"""The day's card pool: every Solana token listed on CoinGecko, with rarity and traits.

Rarity is the lower of two tiers and never goes down:
  peak market cap (ATH price x circulating supply, highest ever seen)
  watchlist users (highest ever seen)
Stablecoins are flagged: they are not pulled from packs; they are sold as trumps in the shop.
"""
import json
import re
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "cards.sqlite"

TIERS = ["legendary", "epic", "rare", "uncommon", "common"]
PEAK_MCAP = {"legendary": 1e9, "epic": 1e8, "rare": 1e7, "uncommon": 1e6}
WATCHLIST = {"legendary": 50_000, "epic": 10_000, "rare": 2_000, "uncommon": 300}

# CoinGecko categories that are not card traits: chain listings, investor portfolios, indexes, wrappers.
LAUNCH_PLATFORMS = {"Pump.fun Ecosystem", "BONK.fun Ecosystem", "Believe.app Ecosystem", "BagsApp Ecosystem", "Moonshot Ecosystem"}
NOT_TRAITS = re.compile(r"Ecosystem|Portfolio|Index|Spotlight|Made in|Token-2022|Bridged|Wrapped|Wormhole|Base Native")


def connect():
    con = sqlite3.connect(DB, timeout=60)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS peaks (id TEXT PRIMARY KEY, peak_mcap REAL, max_watchlist INTEGER);
        CREATE TABLE IF NOT EXISTS pool (day TEXT, id TEXT, symbol TEXT, name TEXT, image TEXT, tier TEXT,
                                         traits TEXT, stable INTEGER, PRIMARY KEY (day, id));
    """)
    return con


def tier_of(value, cutoffs):
    for t in TIERS[:-1]:
        if value is not None and value >= cutoffs[t]:
            return t
    return "common"


def traits_of(categories):
    cats = json.loads(categories or "[]")
    return [c.replace(" Ecosystem", "") if c in LAUNCH_PLATFORMS else c
            for c in cats if c in LAUNCH_PLATFORMS or not NOT_TRAITS.search(c)]


def build_pool(con, day):
    """Update peaks from the latest snapshot and write the day's pool. Tiers only ever go up."""
    rows = con.execute("""
        SELECT m.id, m.symbol, m.name, m.image, m.ath * m.circulating_supply, d.watchlist_users, d.categories
        FROM markets m
        JOIN coins c USING (id)
        LEFT JOIN details d USING (id)
        WHERE m.snapshot_date = (SELECT max(snapshot_date) FROM markets)
          AND (c.platforms LIKE '%"solana"%' OR m.id = 'solana')
    """).fetchall()
    con.executemany("""
        INSERT INTO peaks VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET
          peak_mcap = max(coalesce(peak_mcap, 0), coalesce(excluded.peak_mcap, 0)),
          max_watchlist = max(coalesce(max_watchlist, 0), coalesce(excluded.max_watchlist, 0))
    """, [(r[0], r[4], r[5]) for r in rows])
    peaks = {i: (p, w) for i, p, w in con.execute("SELECT id, peak_mcap, max_watchlist FROM peaks")}
    con.execute("DELETE FROM pool WHERE day = ?", (day,))
    pool = []
    for coin_id, symbol, name, image, _, _, categories in rows:
        peak, watch = peaks[coin_id]
        tier = TIERS[max(TIERS.index(tier_of(peak, PEAK_MCAP)), TIERS.index(tier_of(watch, WATCHLIST)))]
        stable = int("Stablecoins" in json.loads(categories or "[]"))
        pool.append((day, coin_id, symbol, name, image, tier, json.dumps(traits_of(categories)), stable))
    con.executemany("INSERT INTO pool VALUES (?,?,?,?,?,?,?,?)", pool)
    con.commit()
    return {t: sum(1 for p in pool if p[5] == t and not p[7]) for t in TIERS} | {"stablecoins": sum(p[7] for p in pool)}
