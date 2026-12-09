# Trenchemon

**Battle Card Game: Gotta Pump 'em all.** Every Solana token listed on CoinGecko is a card. Players log in with Privy (Solana wallet, email or X), claim daily Gems, open packs, collect, and duel with real market stats. Just for fun: no transfers, no money. X: @playtrenchemon

**Live app:** https://trenchemon.hanyon.app

**Demo video:** https://x.com/playtrenchemon/status/2130619458448453895

Built for the Long Tail hackathon by CoinGecko API and Superteam, Consumer Apps track. All of it was built from 1 Dec 2026 onwards.

Data provided by [CoinGecko](https://www.coingecko.com). On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com).

## Screenshots

| Landing | Starter pack |
|---|---|
| ![Landing](docs/screenshots/1-landing.jpg) | ![Starter pack reveal](docs/screenshots/2-pack-reveal.jpg) |
| **Battle with real stats** | **Provably fair with Solana** |
| ![Battle](docs/screenshots/3-battle.jpg) | ![Provably fair](docs/screenshots/4-provably-fair.jpg) |

## What it is

Most people learn what market cap, volume, holders or a 99% drawdown mean by losing money on a token. Trenchemon lets them learn by playing.

1. Every Solana token on CoinGecko (over 6,000) is a card. Its stats are the token's real numbers: size (market cap), volume, 24h and 7d pump, rekt (drop from the all time high), comeback (rise from the low), price, supply, holders, age, fame (CoinGecko watchlist users) and traits (CoinGecko categories).
2. Rarity comes from the token's peak market cap and how many people watch it on CoinGecko, so blue chips like BONK and JUP are Legendary and fresh launches are Common.
3. Log in with a wallet, email or X. New players get a free starter pack of 5 cards and 100 Gems, then a guided practice battle.
4. Duel a player or a bot over 5 rounds. Each round picks a stat and the bigger real number wins. One round is lowest wins. A token with missing data always loses that round.
5. Come back daily: claim Gems, keep a streak, finish quests, climb the ranks, invite friends.
6. Cards and Gems cannot be bought with money, sold or transferred. Nothing here is financial advice.

## How CoinGecko API is used

CoinGecko data is the whole game: it decides which tokens exist as cards, their rarity, their traits and every number used in battle. A daily job refreshes it, so cards move with the market and new CoinGecko listings join the pool automatically.

| Endpoint | Used for |
|---|---|
| `/coins/list?include_platform=true` | Finding every coin with a Solana contract (the card pool) |
| `/coins/markets` | Price, market cap, volume, supply, ATH and ATL, 24h, 7d, 30d and 1y change for every coin (paged), plus a second call by id for unranked Solana coins (wrapped, staked, bridged) |
| `/coins/{id}` | Categories (traits), listing date and watchlist users (fame and rarity) |
| `/coins/{id}/market_chart` | First priced day (age) |
| `/onchain/networks/solana/tokens/{address}/info` | Holder counts for Solana tokens |

Attribution ("Data provided by CoinGecko" and "On-chain data provided by GeckoTerminal", linked) is shown on every page of the app.

## How Solana is used

1. **Wallet login:** players log in with a Solana wallet (Phantom and others) through Privy. Players who use email or X get a Solana embedded wallet made for them. The wallet is the player's game identity, checked on the server from the Privy access token.
2. **Solana onchain data:** the card pool is every token with a Solana contract, and holder counts come from CoinGecko's Solana onchain endpoint.
3. **Provably fair with a Solana blockhash:** every pack, starter pack and card drop is `sha256(daily seed | Solana blockhash | wallet | pull number | slot)`. The server reads the latest finalized blockhash from Solana mainnet (`getLatestBlockhash`). Each day's seed hash is public before any pack opens, and the seed is revealed the next day, so anyone can recheck every pull on the Fair page. The blockhash means nobody, including us, knows a result in advance.

## Setup

### Quick start (no API keys needed)

The repo ships a snapshot of the card data in `seed/`, so you can run the full game locally with a dev login.

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
mkdir -p data && gunzip -c seed/cards-seed.sqlite.gz > data/cards.sqlite
cd web && npm install && npm run build && cd ..
DEV_LOGIN=1 .venv/bin/python -m uvicorn --app-dir . game.server:app --port 8000
```

Open http://localhost:8000 and click Dev login. Building the web app without `VITE_PRIVY_APP_ID` gives the dev login screen. Never set `DEV_LOGIN` in production.

### Full setup (live data and real login)

1. Copy `.env.example` to `.env` and fill in your CoinGecko API key and Privy app ID and secret. `.env` is never committed.
2. Web: `cd web && npm install && VITE_PRIVY_APP_ID=... npm run build`
3. Data, once a day: `python3 inventory/daily.py` (or set `DAILY_JOB=1` and the server runs it each day).
4. Server: `.venv/bin/python -m uvicorn --app-dir . game.server:app --port 8000`

Deployed on Railway from the `Dockerfile`, with a volume at `/app/data`.

## How it works

### Part 1: Packs and card inventory (`inventory/`)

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

### Part 2: Game (`game/`)

1. `rules.py`: every number (odds, prices, energy, rewards, trumps, cosmetics). Change here only.
2. `pulls.py` + `fair.py`: provably fair pulls (packs, starter, streak cards, duel drops) with mint numbers.
3. `economy.py`: players, usernames, Gems ledger (never transferable), daily claim and streaks, energy, shop, referrals, campaigns, titles, leaderboard.
4. `match.py`: duel rules, the easy, medium and hard bots, and the guided demo. Players see real CoinGecko values only; one round per match is "lowest wins"; missing data always loses. The 0 to 100 scores stay on the server for the bots.
5. `server.py`: FastAPI REST + websocket for the queue and live duels; serves the web app. Includes a per IP rate limit, security headers and daily database snapshots.
6. `test_game.py`: end to end checks (`.venv/bin/python -m game.test_game`).

The web app is in `web/` (Vite + React + Privy).
