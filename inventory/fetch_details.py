"""Fetch per coin details (sectors, listing date, watchlist count) for Solana coins not fetched yet."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cg

DB = Path(__file__).resolve().parent.parent / "data" / "cards.sqlite"
SOLANA_IDS = """
    SELECT id FROM coins WHERE platforms LIKE '%"solana"%' OR id = 'solana'
"""


def fetch(coin_id):
    try:
        d = cg.get(f"/coins/{coin_id}", localization="false", tickers="false", market_data="false",
                   community_data="false", developer_data="false", sparkline="false")
    except cg.NotFound:
        return coin_id, None
    return coin_id, (json.dumps(d.get("categories") or []), d.get("listing_timestamp"),
                     d.get("genesis_date"), d.get("watchlist_portfolio_users"))


def main():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS details (id TEXT PRIMARY KEY, categories TEXT,
                   listing_timestamp TEXT, genesis_date TEXT, watchlist_users INTEGER)""")
    todo = [r[0] for r in con.execute(f"{SOLANA_IDS} EXCEPT SELECT id FROM details")]
    print(f"to fetch: {len(todo)}", flush=True)
    with ThreadPoolExecutor(8) as pool:
        for i, (coin_id, row) in enumerate(pool.map(fetch, todo), 1):
            if row:
                con.execute("INSERT OR REPLACE INTO details VALUES (?,?,?,?,?)", (coin_id, *row))
            if i % 250 == 0:
                con.commit()
                print(f"{i}/{len(todo)}", flush=True)
    con.commit()
    print(f"done, api calls: {cg.calls}")


if __name__ == "__main__":
    main()
