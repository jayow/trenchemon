"""Daily job: index CoinGecko, fetch details, holders and first seen dates for Solana coins,
rebuild today's pool and card stats."""
import datetime as dt

import cards
import fetch_details
import fetch_first_seen
import fetch_holders
import index_coins
import stats

if __name__ == "__main__":
    index_coins.main()
    fetch_details.main()       # new coins only
    fetch_first_seen.main()    # new coins only
    fetch_holders.main()       # every coin, today's count
    con = cards.connect()
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    print("pool:", cards.build_pool(con, today))
    print("card stats:", stats.build_stats(con, today))
