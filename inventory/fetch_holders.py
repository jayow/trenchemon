"""Today's Solana holder count for every Solana coin (CoinGecko onchain token info), one call per token.
Results are written in one go at the end, so the database is not held while the calls run."""
import datetime as dt
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cg

DB = Path(__file__).resolve().parent.parent / "data" / "cards.sqlite"
WSOL = "So11111111111111111111111111111111111111112"  # SOL has no mint; wrapped SOL stands in


def solana_tokens(con):
    """(coin id, Solana mint address) for every Solana coin with market data."""
    rows = con.execute("""
        SELECT id, platforms FROM coins
        WHERE id IN (SELECT id FROM markets) AND (platforms LIKE '%"solana"%' OR id = 'solana')
    """).fetchall()
    out = []
    for coin_id, platforms in rows:
        addr = WSOL if coin_id == "solana" else json.loads(platforms).get("solana")
        if addr:
            out.append((coin_id, addr))
    return out


def holders(token):
    coin_id, addr = token
    try:
        a = cg.get(f"/onchain/networks/solana/tokens/{addr}/info")["data"]["attributes"]
    except (cg.NotFound, RuntimeError):
        return coin_id, None
    return coin_id, (a.get("holders") or {}).get("count")


def main():
    con = sqlite3.connect(DB, timeout=60)
    con.execute("CREATE TABLE IF NOT EXISTS holders (id TEXT, day TEXT, count INTEGER, PRIMARY KEY (id, day))")
    tokens = solana_tokens(con)
    con.close()
    print(f"holders: {len(tokens)} tokens", flush=True)
    with ThreadPoolExecutor(8) as pool:
        results = [r for r in pool.map(holders, tokens) if r[1] is not None]
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    con = sqlite3.connect(DB, timeout=60)
    con.executemany("INSERT OR REPLACE INTO holders VALUES (?,?,?)", [(i, today, n) for i, n in results])
    con.commit()
    print(f"done: {len(results)} with holders, api calls: {cg.calls}", flush=True)


if __name__ == "__main__":
    main()
