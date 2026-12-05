"""First day CoinGecko has a price for each Solana coin (used for the Age stat). Fetched once per coin; age only grows."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cg
from fetch_holders import solana_tokens

DB = Path(__file__).resolve().parent.parent / "data" / "cards.sqlite"


def first_day(coin_id):
    try:
        prices = cg.get(f"/coins/{coin_id}/market_chart", vs_currency="usd", days="max", interval="daily")["prices"]
    except (cg.NotFound, RuntimeError):
        return coin_id, None
    return coin_id, (prices[0][0] // 1000 if prices else None)


def main():
    con = sqlite3.connect(DB, timeout=60)
    con.execute("CREATE TABLE IF NOT EXISTS first_seen (id TEXT PRIMARY KEY, first_ts INTEGER)")
    done = {r[0] for r in con.execute("SELECT id FROM first_seen")}
    todo = [i for i, _ in solana_tokens(con) if i not in done]
    con.close()
    print(f"first_seen: {len(todo)} coins", flush=True)
    with ThreadPoolExecutor(8) as pool:
        results = [r for r in pool.map(first_day, todo) if r[1] is not None]
    con = sqlite3.connect(DB, timeout=60)
    con.executemany("INSERT OR REPLACE INTO first_seen VALUES (?, date(?, 'unixepoch'))", results)
    con.commit()
    print(f"done: {len(results)}, api calls: {cg.calls}", flush=True)


if __name__ == "__main__":
    main()
