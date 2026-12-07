"""Game database (players, cards owned, Gems, matches). Market data is attached read only as `m`."""
import datetime as dt
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
GAME_DB = DATA / "game.sqlite"
CARDS_DB = DATA / "cards.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
  pid TEXT PRIMARY KEY, wallet TEXT UNIQUE, name TEXT, ref_code TEXT UNIQUE, referred_by TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, energy INTEGER, energy_window TEXT,
  streak INTEGER DEFAULT 0, last_claim_day TEXT, ref_bonus_paid INTEGER DEFAULT 0, tutorial_done INTEGER DEFAULT 0,
  frame TEXT, card_back TEXT, banner TEXT, title TEXT);
CREATE TABLE IF NOT EXISTS gems (pid TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP, amount INTEGER, reason TEXT, ref TEXT);
CREATE INDEX IF NOT EXISTS gems_pid ON gems (pid);
CREATE TABLE IF NOT EXISTS seeds (day TEXT PRIMARY KEY, seed TEXT, seed_hash TEXT);
CREATE TABLE IF NOT EXISTS pulls (pid TEXT, day TEXT, nonce INTEGER, kind TEXT, pool_day TEXT, min_tier TEXT,
  blockhash TEXT, slot INTEGER, ts TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (pid, day, nonce));
CREATE TABLE IF NOT EXISTS owned (uid INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT, coin_id TEXT, mint_no INTEGER,
  pulled_tier TEXT, day TEXT, nonce INTEGER, slot_no INTEGER, UNIQUE (coin_id, mint_no));
CREATE INDEX IF NOT EXISTS owned_pid ON owned (pid);
CREATE TABLE IF NOT EXISTS stables (pid TEXT, coin_id TEXT, qty INTEGER, PRIMARY KEY (pid, coin_id));
CREATE TABLE IF NOT EXISTS cosmetics (pid TEXT, item TEXT, PRIMARY KEY (pid, item));
CREATE TABLE IF NOT EXISTS matches (id TEXT PRIMARY KEY, day TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  p1 TEXT, p2 TEXT, bot_level TEXT, stats TEXT, blockhash TEXT, log TEXT, winner TEXT, finished_at TEXT);
CREATE TABLE IF NOT EXISTS events (pid TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP, type TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS events_pid ON events (pid, type);
CREATE TABLE IF NOT EXISTS campaigns (id TEXT PRIMARY KEY, name TEXT, description TEXT, start TEXT, end TEXT,
  kind TEXT, task TEXT, param TEXT, target INTEGER, reward INTEGER, reward_item TEXT, code TEXT, multiplier REAL);
CREATE TABLE IF NOT EXISTS campaign_claims (campaign_id TEXT, pid TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (campaign_id, pid));
"""


def connect(game_db=GAME_DB, cards_db=CARDS_DB):
    con = sqlite3.connect(Path(game_db).as_uri(), uri=True, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    if "x_handle" not in {r[1] for r in con.execute("PRAGMA table_info(players)")}:
        con.execute("ALTER TABLE players ADD COLUMN x_handle TEXT")
    con.execute(f"ATTACH DATABASE '{Path(cards_db).as_uri()}?mode=ro' AS m")
    return con


def today():
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def now():
    return dt.datetime.now(dt.timezone.utc)


def pool_day(con, day=None):
    """The newest pool on or before `day` (so a missed daily job never breaks the game)."""
    return con.execute("SELECT max(day) FROM m.pool WHERE day <= ?", (day or today(),)).fetchone()[0]


def stats_day(con, day=None):
    return con.execute("SELECT max(day) FROM m.card_stats WHERE day <= ?", (day or today(),)).fetchone()[0]
