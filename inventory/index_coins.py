"""Index every CoinGecko coin with market data into data/cards.sqlite (one row per coin, one snapshot per day)."""
import datetime as dt
import json
import sqlite3
from pathlib import Path

import cg

DB = Path(__file__).resolve().parent.parent / "data" / "cards.sqlite"
FIELDS = [
    "id", "symbol", "name", "image", "current_price", "market_cap", "market_cap_rank",
    "fully_diluted_valuation", "total_volume", "circulating_supply", "total_supply", "max_supply",
    "ath", "ath_change_percentage", "ath_date", "atl", "atl_change_percentage", "atl_date",
    "price_change_percentage_24h_in_currency", "price_change_percentage_7d_in_currency",
    "price_change_percentage_30d_in_currency", "price_change_percentage_1y_in_currency", "last_updated",
]


def _num(v):
    """SQLite ints max out at 2^63; some supplies are bigger, so store those as floats."""
    return float(v) if isinstance(v, int) and abs(v) >= 2**63 else v


def main():
    today = dt.date.today().isoformat()
    con = sqlite3.connect(DB)
    con.execute(f"CREATE TABLE IF NOT EXISTS markets (snapshot_date TEXT, {', '.join(f + ' ' for f in FIELDS)}, PRIMARY KEY (snapshot_date, id))")
    con.execute("CREATE TABLE IF NOT EXISTS coins (id TEXT PRIMARY KEY, symbol TEXT, name TEXT, platforms TEXT, first_seen TEXT)")

    # Full coin list with contract addresses (tells us which coins live on Solana).
    coins = cg.get("/coins/list", include_platform="true")
    con.executemany(
        "INSERT INTO coins VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET platforms=excluded.platforms",
        [(c["id"], c["symbol"], c["name"], json.dumps(c.get("platforms") or {}), today) for c in coins],
    )

    # Market data, 250 coins a page, until a page comes back empty.
    page, rows = 1, 0
    while True:
        batch = cg.get("/coins/markets", vs_currency="usd", per_page=250, page=page,
                       order="market_cap_desc", price_change_percentage="24h,7d,30d,1y")
        if not batch:
            break
        con.executemany(
            f"INSERT OR REPLACE INTO markets VALUES ({','.join('?' * (len(FIELDS) + 1))})",
            [(today, *[_num(c.get(f)) for f in FIELDS]) for c in batch],
        )
        rows += len(batch)
        page += 1
    con.commit()
    print(f"coins listed: {len(coins)}, market rows: {rows}, pages: {page - 1}, api calls: {cg.calls}")


if __name__ == "__main__":
    main()
