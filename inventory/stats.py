"""The 11 battle stats for every card, as raw values and 0 to 100 scores (percentile rank in the day's pool).
Higher always wins. Missing data scores 0."""
import sqlite3

STATS = {
    # key: (label, plain explanation)
    "size": ("Size", "Market cap"),
    "volume": ("Volume", "Trading volume, last 24h"),
    "pump24": ("Pump 24h", "Price change, last 24h"),
    "pump7": ("Pump 7d", "Price change, last 7 days"),
    "age": ("Age", "Days since CoinGecko first priced it"),
    "fame": ("Fame", "CoinGecko watchlist users"),
    "rekt": ("Rekt", "How far below its all time high. More crashed = stronger"),
    "comeback": ("Comeback", "How far above its all time low"),
    "price": ("Price", "Price of one token"),
    "supply": ("Supply", "Tokens in circulation"),
    "holders": ("Holders", "Wallets holding it on Solana"),
}

RAW_SQL = """
SELECT p.id,
       nullif(m.market_cap, 0),
       nullif(m.total_volume, 0),
       m.price_change_percentage_24h_in_currency,
       m.price_change_percentage_7d_in_currency,
       julianday(:day) - julianday(f.first_ts),
       nullif(d.watchlist_users, 0),
       -m.ath_change_percentage,
       m.atl_change_percentage,
       nullif(m.current_price, 0),
       nullif(m.circulating_supply, 0),
       (SELECT count FROM holders h WHERE h.id = p.id ORDER BY h.day DESC LIMIT 1)
FROM pool p
JOIN markets m ON m.id = p.id AND m.snapshot_date = (SELECT max(snapshot_date) FROM markets)
LEFT JOIN details d ON d.id = p.id
LEFT JOIN first_seen f ON f.id = p.id
WHERE p.day = :day
"""


def build_stats(con, day):
    """Write card_stats for the day: one row per card with raw values and scores."""
    keys = list(STATS)
    rows = con.execute(RAW_SQL, {"day": day}).fetchall()
    scores = {r[0]: {} for r in rows}
    for j, key in enumerate(keys, start=1):
        present = sorted((r[j], r[0]) for r in rows if r[j] is not None)
        n = len(present)
        i = 0
        while i < n:  # equal values share the same score
            k = i
            while k + 1 < n and present[k + 1][0] == present[i][0]:
                k += 1
            score = round(100 * ((i + k) / 2) / (n - 1)) if n > 1 else 100
            for x in range(i, k + 1):
                scores[present[x][1]][key] = score
            i = k + 1
    cols = ", ".join(f"{k} REAL, {k}_score INTEGER" for k in keys)
    con.execute(f"CREATE TABLE IF NOT EXISTS card_stats (day TEXT, id TEXT, {cols}, PRIMARY KEY (day, id))")
    con.execute("DELETE FROM card_stats WHERE day = ?", (day,))
    con.executemany(
        f"INSERT INTO card_stats VALUES ({','.join('?' * (2 + 2 * len(keys)))})",
        [(day, r[0], *[v for j, k in enumerate(keys, 1) for v in (r[j], scores[r[0]].get(k, 0))]) for r in rows],
    )
    con.commit()
    return len(rows)
