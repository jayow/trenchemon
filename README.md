# Trenchemon

**Battle Card Game: Gotta Pump 'em all.** Every Solana token listed on CoinGecko is a card. Players log in with Privy (Solana wallet, email or X), claim daily Gems, open packs, collect, and duel. Just for fun: no transfers, no money. X: @playtrenchemon

Data provided by CoinGecko.

## Part 1: Packs and card inventory (`inventory/`)

1. `index_coins.py`: every coin with market data (`/coins/markets`) and the coin list with chain addresses (`/coins/list`).
2. `fetch_details.py`: sectors, listing date and watchlist count for Solana coins not fetched yet.
3. `cards.py`: rarity, traits and the day's pool (stablecoins flagged for the shop).
4. `fetch_holders.py`, `fetch_first_seen.py`: today's Solana holder counts; first priced day for Age.
5. `stats.py`: the 11 battle stats as 0 to 100 scores.
6. `daily.py`: runs all of the above. Run once a day; new CoinGecko listings join the pool automatically.

Rarity is the lower of two tiers and never goes down (it can go up on a new peak):

| Tier | Peak market cap (ATH price x supply) | Watchlist users (highest seen) |
|---|---|---|
| Legendary | $1B+ | 50k+ |
| Epic | $100M+ | 10k+ |
| Rare | $10M+ | 2k+ |
| Uncommon | $1M+ | 300+ |
| Common | below | below |

Traits are the token's CoinGecko categories, without chain, portfolio and index tags. Launch platforms (Pump.fun, BONK.fun, Believe.app, BagsApp, Moonshot) are kept.

Packs cost 100 Gems (daily claim is 100 Gems). Each slot rolls a tier (legendary 0.3%, epic 2%, rare 12%, uncommon 30%, common 55.7%), then picks a token in that tier. Supply is unlimited; every card gets a mint number ("JUP #3" is the 3rd JUP ever pulled).

Provably fair: each day's seed hash is public before any pack opens. A slot's result is `sha256(seed | solana blockhash | wallet | pack number | slot)`: the first 8 bytes roll the tier, the next 8 pick the token from the day's pool (sorted by id). The seed is revealed the next day; `game/pulls.verify` reruns it.

## Part 2: Game (`game/`)

1. `rules.py`: every number (odds, prices, energy, rewards, trumps, cosmetics). Change here only.
2. `pulls.py` + `fair.py`: provably fair pulls (packs, starter, streak cards, duel drops) with mint numbers.
3. `economy.py`: players, Gems ledger (never transferable), daily claim and streaks, energy, shop, referrals, campaigns, titles, leaderboard.
4. `match.py`: duel rules, the easy, medium and hard bots, and the guided demo. Players see real CoinGecko values only; one round per match is "lowest wins"; missing data always loses. The 0 to 100 scores stay on the server for the bots.
5. `server.py`: FastAPI REST + websocket for the queue and live duels; serves the web app.
6. `test_game.py`: end to end checks (`.venv/bin/python -m game.test_game`).

The web app is in `web/` (Vite + React + Privy).

## Setup

1. `.env` at this folder's root (never committed):
   ```
   COINGECKO_API_KEY=...
   PRIVY_APP_ID=...
   PRIVY_APP_SECRET=...
   ```
2. Web: `cd web && npm install && VITE_PRIVY_APP_ID=... npm run build`
3. Data, once a day: `python3 inventory/daily.py`
4. Server: `.venv/bin/python -m uvicorn --app-dir . game.server:app --port 8000`

Local testing without Privy: build the web app without `VITE_PRIVY_APP_ID` and run the server with `DEV_LOGIN=1`. Never set `DEV_LOGIN` in production.
