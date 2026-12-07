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
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()  # UTC, same day as the pool and the server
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

    # The paged list leaves out coins with no market cap rank (CoinGecko does not rank wrapped,
    # staked and bridged tokens, e.g. JitoSOL, wBTC, bridged HYPE). Ask for the Solana ones by id.
    missing = [r[0] for r in con.execute(
        """SELECT id FROM coins WHERE platforms LIKE '%"solana"%'
           AND id NOT IN (SELECT id FROM markets WHERE snapshot_date = ?)""", (today,))]
    added = 0
    for i in range(0, len(missing), 100):
        batch = cg.get("/coins/markets", vs_currency="usd", ids=",".join(missing[i:i + 100]), per_page=250,
                       price_change_percentage="24h,7d,30d,1y")
        priced = [c for c in batch if c.get("current_price") is not None]  # no price = dead coin, same as the paged list
        con.executemany(
            f"INSERT OR REPLACE INTO markets VALUES ({','.join('?' * (len(FIELDS) + 1))})",
            [(today, *[_num(c.get(f)) for f in FIELDS]) for c in priced],
        )
        added += len(priced)
    print(f"unranked Solana coins added by id: {added} of {len(missing)} asked")
    con.commit()
    print(f"coins listed: {len(coins)}, market rows: {rows}, pages: {page - 1}, api calls: {cg.calls}")


if __name__ == "__main__":
    main()
