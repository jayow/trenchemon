"""Trenchemon API server: REST for players, packs, shop and campaigns; a websocket for the queue and live duels.

Env:
  PRIVY_APP_ID, PRIVY_APP_SECRET   Privy login (required in production)
  DEV_LOGIN=1                      local testing only: trust an X-Dev-Wallet header / ?dev= instead of Privy
Run: uvicorn game.server:app
"""
import asyncio
import base64
import datetime as dt
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import jwt
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import economy, fair, match as m, pulls, rules
from .db import connect, pool_day, stats_day, today
from .economy import GameError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "inventory"))
from stats import STATS  # noqa: E402  (stat labels live with the stats builder)
for line in (ROOT / ".env").read_text().splitlines() if (ROOT / ".env").exists() else []:
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

PRIVY_APP_ID = os.environ.get("PRIVY_APP_ID", "")
PRIVY_APP_SECRET = os.environ.get("PRIVY_APP_SECRET", "")
DEV_LOGIN = os.environ.get("DEV_LOGIN") == "1"

app = FastAPI(title="Trenchemon", docs_url=None, redoc_url=None, openapi_url=None)  # no public API docs
con = connect()
economy.seed_campaigns(con, "2026-12-01 00:00:00", "2027-01-31 00:00:00")

# Daily data job (CoinGecko index, holders, pool, card stats) runs inside this process so it shares the
# data volume. Every 15 minutes: if today's (UTC) market snapshot is missing and it's past 00:30 UTC, run it.
# Missed days and restarts catch up by themselves. Off unless DAILY_JOB=1 (keeps local dev from spending API calls).
DAILY_JOB = os.environ.get("DAILY_JOB") == "1"


async def _daily_loop():
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        latest = con.execute("SELECT max(snapshot_date) FROM m.markets").fetchone()[0]
        if (latest or "") < now.date().isoformat() and (now.hour, now.minute) >= (0, 30):
            print(f"daily job: latest snapshot {latest}, running", flush=True)
            proc = await asyncio.create_subprocess_exec(sys.executable, "daily.py", cwd=ROOT / "inventory")
            print(f"daily job: finished with exit code {await proc.wait()}", flush=True)
        await asyncio.sleep(15 * 60)


async def _blockhash_loop():
    """Keep a fresh Solana blockhash in memory so packs and matches never wait on the public RPC."""
    while True:
        try:
            await asyncio.to_thread(fair.refresh_blockhash)
        except Exception as e:
            print(f"blockhash refresh failed: {e}", flush=True)
        await asyncio.sleep(5)


BACKUP_DIR = ROOT / "data" / "backups"
BACKUP_KEEP = 7


def _snapshot():
    """Copy game.sqlite to data/backups/game-DAY.sqlite (SQLite's online backup, safe while the game runs); keep 7."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    out = BACKUP_DIR / f"game-{today()}.sqlite"
    if out.exists():
        return
    import sqlite3
    dst = sqlite3.connect(out)
    with dst:
        con.backup(dst, name="main")
    dst.close()
    for old in sorted(BACKUP_DIR.glob("game-*.sqlite"))[:-BACKUP_KEEP]:
        old.unlink()
    print(f"backup: wrote {out.name}", flush=True)


async def _backup_loop():
    while True:
        try:
            _snapshot()
        except Exception as e:
            print(f"backup failed: {e!r}", flush=True)
        await asyncio.sleep(60 * 60)


@app.on_event("startup")
async def _start_background_jobs():
    asyncio.create_task(_blockhash_loop())
    asyncio.create_task(_backup_loop())
    if DAILY_JOB:
        asyncio.create_task(_daily_loop())


# One shared connection: a request that fails partway must undo its own writes, or the next commit
# anywhere would save them (e.g. Gems taken for a pack with no cards given).
@app.exception_handler(GameError)
async def game_error(_, e):
    con.rollback()
    return JSONResponse({"error": str(e)}, status_code=400)


@app.exception_handler(Exception)
async def server_error(_, e):
    con.rollback()
    print(f"server error: {e!r}", flush=True)
    return JSONResponse({"error": "server error"}, status_code=500)


SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                    "Referrer-Policy": "strict-origin-when-cross-origin",
                    "Strict-Transport-Security": "max-age=31536000"}

# Per-IP limit on API calls: a player makes a few a minute, so 120 a minute only stops floods.
API_PER_MINUTE = 120
_hits = {}   # ip -> (window start, count)


_ip_source_logged = False


def _client_ip(request):
    """Railway's edge puts the caller's address in X-Real-IP (and replaces any copy a client sends);
    locally there is no proxy."""
    global _ip_source_logged
    real = request.headers.get("x-real-ip")
    if not _ip_source_logged:
        _ip_source_logged = True
        print(f"rate limit: client IP from {'X-Real-IP' if real else 'the socket (no X-Real-IP header)'}", flush=True)
    return real or (request.client.host if request.client else "?")


@app.middleware("http")
async def security_headers(request, call_next):
    if request.url.path.startswith("/api/"):
        now, ip = time.monotonic(), _client_ip(request)
        start, n = _hits.get(ip, (now, 0))
        if now - start >= 60:
            start, n = now, 0
            if len(_hits) > 10_000:   # forget old windows so the table stays small
                for k in [k for k, (t, _) in _hits.items() if now - t >= 60]:
                    del _hits[k]
        _hits[ip] = (start, n + 1)
        if n + 1 > API_PER_MINUTE:
            return JSONResponse({"error": "too many requests, slow down"}, status_code=429,
                                headers={"Retry-After": str(int(60 - (now - start)) + 1), **SECURITY_HEADERS})
    res = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        res.headers.setdefault(k, v)
    return res


# ---------- auth ----------

_jwks = jwt.PyJWKClient(f"https://auth.privy.io/api/v1/apps/{PRIVY_APP_ID}/jwks.json") if PRIVY_APP_ID else None
_wallets = {}


def _privy_user(did):
    """The user's record from the Privy API (linked wallets, X and so on)."""
    auth = base64.b64encode(f"{PRIVY_APP_ID}:{PRIVY_APP_SECRET}".encode()).decode()
    req = urllib.request.Request(f"https://auth.privy.io/api/v1/users/{did}",
                                 headers={"privy-app-id": PRIVY_APP_ID, "Authorization": f"Basic {auth}",
                                          "User-Agent": "trenchemon-server/1.0"})  # Cloudflare blocks the urllib default
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _privy_wallet(did):
    """The user's Solana wallet address from the Privy API (cached)."""
    if did in _wallets:
        return _wallets[did]
    user = _privy_user(did)
    for acct in user.get("linked_accounts", []):
        if acct.get("type") == "wallet" and acct.get("chain_type") == "solana":
            _wallets[did] = acct["address"]
            return acct["address"]
    raise HTTPException(401, "no Solana wallet on this account")


def identify(token=None, dev=None):
    """(pid, wallet) for a request. Privy access token in production; dev wallet only with DEV_LOGIN=1."""
    if DEV_LOGIN and dev:
        return f"dev:{dev}", dev
    if not token or not _jwks:
        raise HTTPException(401, "login required")
    try:
        key = _jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["ES256"], audience=PRIVY_APP_ID, issuer="privy.io")
    except Exception:
        raise HTTPException(401, "invalid login")
    return claims["sub"], _privy_wallet(claims["sub"])


async def who(request: Request):
    """Login check off the event loop: the first login of an account calls Privy, which can take seconds."""
    auth = request.headers.get("authorization")
    token = auth.split(" ", 1)[1] if auth and " " in auth else None
    return await asyncio.to_thread(identify, token, request.headers.get("x-dev-wallet"))


async def me_pid(request: Request):
    pid, _ = await who(request)
    economy.player(con, pid)
    return pid


# ---------- player ----------

def _profile(pid):
    p = economy.player(con, pid)
    return {
        "name": p["name"], "wallet": p["wallet"], "x_handle": p["x_handle"], "gems": economy.balance(con, pid), "energy": economy.energy(con, pid),
        "streak": p["streak"], "claimed_today": p["last_claim_day"] == today(), "next_streak_reward": _next_reward(p),
        "ref_code": p["ref_code"], "referrals": con.execute("SELECT count(*) FROM players WHERE referred_by = ?", (pid,)).fetchone()[0],
        "referrals_qualified": p["ref_bonus_paid"], "tutorial_done": bool(p["tutorial_done"]),
        "equipped": {k: p[k] for k in ("frame", "card_back", "banner", "title")},
        "titles": economy.titles(con, pid),
        "cosmetics": [r["item"] for r in con.execute("SELECT item FROM cosmetics WHERE pid = ?", (pid,))],
        "stables": [dict(r) for r in con.execute("""SELECT s.coin_id, s.qty, p.symbol, p.image, p.tier FROM stables s
            JOIN m.pool p ON p.id = s.coin_id AND p.day = ? WHERE s.pid = ? AND s.qty > 0""", (pool_day(con), pid))],
    }


def _next_reward(p):
    s = p["streak"] if p["last_claim_day"] == today() else 0
    for d in range(s + 1, s + 21):
        t = rules.streak_reward(d)
        if t:
            return {"day": d, "tier": t}


@app.post("/api/join")
async def join(request: Request):
    body = await request.json() if await request.body() else {}
    pid, wallet = await who(request)
    ref = body.get("ref") if isinstance(body, dict) else None
    _, starter = economy.join(con, pid, wallet, ref if isinstance(ref, str) else None)
    return {"profile": _profile(pid), "starter": _with_cards(starter) if starter else None}


@app.get("/api/me")
async def me(request: Request):
    return _profile(await me_pid(request))


@app.post("/api/claim")
async def claim(request: Request):
    res = economy.claim_daily(con, await me_pid(request))
    if res["streak_card"]:
        res["streak_card"] = _with_cards([res["streak_card"]])[0]
    return res


def _with_cards(items):
    """Attach card data (symbol, image, real values) to pulled or owned items. Scores stay on the server."""
    data = m._cards(con, list({i["coin_id"] for i in items})) if items else {}
    return [{**i, **{k: v for k, v in data.get(i["coin_id"], {}).items() if k not in ("tier", "scores")},
             "delisted": i["coin_id"] not in data} for i in items]


@app.get("/api/collection")
async def collection(request: Request):
    pid = await me_pid(request)
    rows = [dict(r) for r in con.execute("SELECT uid, coin_id, mint_no, pulled_tier FROM owned WHERE pid = ? ORDER BY uid DESC", (pid,))]
    tiers = {r["id"]: r["tier"] for r in con.execute("SELECT id, tier FROM m.pool WHERE day = ?", (pool_day(con),))}
    return [{**c, "tier": tiers.get(c["coin_id"], c["pulled_tier"])} for c in _with_cards(rows)]


# ---------- shop ----------

@app.get("/api/shop")
async def shop():
    return {"pack_price": rules.PACK_PRICE, "pack_size": rules.PACK_SIZE, "energy_price": rules.ENERGY_REFILL_PRICE,
            "stables": economy.stable_shop(con),
            "cosmetics": [{"id": k, "kind": v[0], "name": v[1], "price": v[2]} for k, v in rules.COSMETICS.items()]}


@app.post("/api/shop/pack")
async def buy_pack(request: Request):
    return _with_cards(economy.buy_pack(con, await me_pid(request)))


@app.post("/api/shop/energy")
async def buy_energy(request: Request):
    pid = await me_pid(request)
    economy.buy_energy(con, pid)
    return economy.energy(con, pid)


@app.post("/api/shop/stable")
async def buy_stable(request: Request):
    body = await request.json()
    economy.buy_stable(con, await me_pid(request), body["coin_id"])
    return {"ok": True}


@app.post("/api/shop/cosmetic")
async def buy_cosmetic(request: Request):
    body = await request.json()
    economy.buy_cosmetic(con, await me_pid(request), body["item"])
    return {"ok": True}


@app.post("/api/equip")
async def equip(request: Request):
    body = await request.json()
    economy.equip(con, await me_pid(request), body["slot"], body.get("item"))
    return {"ok": True}


@app.post("/api/name")
async def set_name(request: Request):
    body = await request.json()
    economy.set_name(con, await me_pid(request), body.get("name") if isinstance(body, dict) else None)
    return {"ok": True}


@app.post("/api/x/sync")
async def x_sync(request: Request):
    """Read the player's linked X account from Privy (never from the client) and store the handle."""
    pid = await me_pid(request)
    if pid.startswith("dev:"):
        raise GameError("connecting X needs a real login")
    user = await asyncio.to_thread(_privy_user, pid)
    handle = next((a.get("username") for a in user.get("linked_accounts", []) if a.get("type") == "twitter_oauth"), None)
    con.execute("UPDATE players SET x_handle = ? WHERE pid = ?", (handle, pid))
    con.commit()
    return {"x_handle": handle}


# ---------- campaigns, leaderboard, rules, fairness ----------

@app.get("/api/campaigns")
async def campaigns(request: Request):
    return economy.campaigns(con, await me_pid(request))


@app.post("/api/campaigns/claim")
async def claim_campaign(request: Request):
    body = await request.json()
    return {"gems": economy.claim_campaign(con, await me_pid(request), body["id"], body.get("code"))}


@app.get("/api/leaderboard")
async def leaderboard():
    return economy.leaderboard(con)


@app.get("/api/rules")
async def game_rules():
    return {"stats": {k: {"label": v[0], "help": v[1]} for k, v in STATS.items()},
            "odds": {t: bp / 100 for t, bp in rules.ODDS_BP.items()}, "tiers": rules.TIERS,
            "trump": {t: {"boost": b, "price": p} for t, (b, p) in rules.TRUMP.items()},
            "titles": {k: {"name": v[0], "how": v[1]} for k, v in rules.TITLES.items()},
            "emotes": rules.EMOTES, "x_handle": rules.X_HANDLE,
            "numbers": {k: getattr(rules, k) for k in ("PACK_PRICE", "DAILY_GEMS", "STARTER_GEMS", "ENERGY_MAX", "ENERGY_REFILL_HOURS",
                                                        "ENERGY_REFILL_PRICE", "WIN_GEMS", "ROUNDS", "DECK_SIZE", "PICK_SECONDS",
                                                        "REFERRAL_WELCOME", "REFERRAL_BONUS", "REFERRAL_CUT", "REFERRAL_CUT_DAILY_CAP", "QUEUE_SECONDS",
                                                        "DEMO_PICK_SECONDS")},
            "data_day": stats_day(con)}


@app.get("/api/fairness")
async def fairness():
    fair.day_seed(con, today())
    seeds = [dict(r) for r in con.execute("SELECT day, seed_hash, CASE WHEN day < ? THEN seed END AS seed FROM seeds ORDER BY day DESC LIMIT 30", (today(),))]
    return {"today": today(), "seeds": seeds,
            "formula": "card = sha256(seed | solana blockhash | wallet | pull number | slot); first 8 bytes roll the tier against the odds, next 8 pick the token from that day's pool sorted by id",
            "odds_bp": rules.ODDS_BP}


@app.get("/api/fairness/mine")
async def my_pulls(request: Request):
    pid = await me_pid(request)
    p = economy.player(con, pid)
    out = []
    for r in con.execute("SELECT day, nonce, kind, blockhash, slot FROM pulls WHERE pid = ? ORDER BY ts DESC LIMIT 50", (pid,)):
        seed = con.execute("SELECT seed FROM seeds WHERE day = ? AND day < ?", (r["day"], today())).fetchone()
        out.append({**dict(r), "verified": pulls.verify(con, pid, p["wallet"], r["day"], r["nonce"], seed["seed"]) if seed else None})
    return out


# ---------- live duels ----------

class Arena:
    """Queue and running matches. One process, in memory; finished matches are saved to the database."""

    def __init__(self):
        self.waiting = None       # (pid, ws, side_in)
        self.sockets = {}         # pid -> websocket
        self.matches = {}         # pid -> (Match, side index)
        self.events = {}          # match id -> asyncio.Event (set when a pick arrives)
        self.queueing = set()     # pids with a queue request in progress (one at a time)

    async def send(self, pid, msg):
        ws = self.sockets.get(pid)
        if ws:
            try:
                await ws.send_json(msg)
            except Exception:
                pass

    async def queue(self, pid, ws, side_in):
        if pid in self.matches:
            raise GameError("already in a match")
        if pid in self.queueing:
            raise GameError("already looking for a match")
        self.queueing.add(pid)
        try:
            await self._queue(pid, ws, side_in)
        finally:
            self.queueing.discard(pid)

    async def _queue(self, pid, ws, side_in):
        p = economy.player(con, pid)
        m.player_deck(con, pid, side_in["deck_uids"])        # validate deck and trump before waiting, so a bad
        if p["tutorial_done"]:                               # side can never break a match for the player it meets
            m.player_trump(con, pid, side_in["trump_coin"])
        if economy.energy(con, pid)["energy"] <= 0:
            raise GameError("no energy left")
        if not p["tutorial_done"]:
            return await self.start([side_in])
        if self.waiting and self.waiting[0] != pid:
            other = self.waiting
            self.waiting = None
            return await self.start([other[2], side_in])
        self.waiting = (pid, ws, side_in)
        await self.send(pid, {"type": "queued", "seconds": rules.QUEUE_SECONDS})
        await asyncio.sleep(rules.QUEUE_SECONDS)
        if self.waiting and self.waiting[0] == pid:
            self.waiting = None
            await self.start([side_in])

    async def demo(self, pid):
        if pid in self.matches:
            raise GameError("already in a match")
        p = economy.player(con, pid)
        await self.launch(m.demo_match(con, pid, p["name"]))

    async def start(self, sides_in):
        await self.launch(m.new_match(con, sides_in))

    async def launch(self, match):
        self.events[match.id] = asyncio.Event()
        for i, s in enumerate(match.sides):
            if not s.bot:
                self.matches[s.pid] = (match, i)
        asyncio.create_task(self.run(match))

    async def broadcast(self, match, msg_type, extra=None):
        for i, s in enumerate(match.sides):
            if not s.bot:
                await self.send(s.pid, {"type": msg_type, "state": match.view(i), **(extra or {})})

    async def run(self, match):
        await self.broadcast(match, "match")
        await asyncio.sleep(2.5)   # VS screen and round call (web INTRO_MS)
        while not match.finished:
            for i, s in enumerate(match.sides):
                if s.bot:
                    match.bot_pick(i)
            deadline = time.monotonic() + (rules.DEMO_PICK_SECONDS if match.demo else rules.PICK_SECONDS)
            while not match.ready() and not match.finished and time.monotonic() < deadline:
                ev = self.events[match.id]
                ev.clear()
                try:
                    await asyncio.wait_for(ev.wait(), timeout=max(0.1, deadline - time.monotonic()))
                except asyncio.TimeoutError:
                    pass
            if match.finished:
                break
            for i in (0, 1):
                if match.pending[i] is None:
                    match.auto_pick(i)
            result = match.resolve()
            await self.broadcast(match, "round", {"result": result})
            if not match.finished:
                await asyncio.sleep(8.5)   # time for the fight animation (web ROUND_MS)
        try:
            rewards = m.finish(con, match)
        except Exception as e:
            con.rollback()
            print(f"match {match.id}: finish failed: {e!r}", flush=True)
            rewards = {0: {}, 1: {}}
        for i, s in enumerate(match.sides):
            if not s.bot:
                r = rewards[i]
                if r.get("card"):
                    r["card"] = _with_cards([r["card"]])[0]
                await self.send(s.pid, {"type": "end", "state": match.view(i), "rewards": r})
                self.matches.pop(s.pid, None)
        self.events.pop(match.id, None)

    async def pick(self, pid, uid, use_trump):
        match, i = self.matches[pid]
        match.pick(i, uid, use_trump)
        self.events[match.id].set()
        await self.broadcast(match, "picked", {"by": i})

    async def emote(self, pid, text):
        match, i = self.matches[pid]
        owned = {r["item"] for r in con.execute("SELECT item FROM cosmetics WHERE pid = ?", (pid,))}
        if not any(text in rules.EMOTES[k] for k in owned if k in rules.EMOTES):
            raise GameError("emote not owned")
        for s in match.sides:
            if not s.bot:
                await self.send(s.pid, {"type": "emote", "by": i, "text": text})

    def leave(self, pid):
        if self.waiting and self.waiting[0] == pid:
            self.waiting = None
        if pid in self.matches:
            match, i = self.matches[pid]
            match.leave(i)
            self.events[match.id].set()


arena = Arena()


MSG_PER_10S = 40   # a player sends a few messages a round; far above that is a flood


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    """First message must be {"type": "auth", "token"} (or "dev" with DEV_LOGIN=1); tokens stay out of URLs and logs."""
    await ws.accept()
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=10)
        if not isinstance(first, dict) or first.get("type") != "auth":
            raise ValueError("auth first")
        pid, _ = await asyncio.to_thread(identify, first.get("token"), first.get("dev"))
        economy.player(con, pid)
    except Exception:
        try:
            await ws.send_json({"type": "error", "error": "login required"})
            await ws.close()
        except Exception:
            pass
        return
    arena.sockets[pid] = ws
    if pid in arena.matches:   # reconnect into a running match
        match, i = arena.matches[pid]
        await ws.send_json({"type": "match", "state": match.view(i)})
    window, count = time.monotonic(), 0
    try:
        while True:
            msg = await ws.receive_json()
            count += 1
            if time.monotonic() - window > 10:
                window, count = time.monotonic(), 1
            if count > MSG_PER_10S:
                await ws.close(code=1008)
                break
            try:
                if not isinstance(msg, dict):
                    raise GameError("bad message")
                if msg["type"] == "queue":
                    asyncio.create_task(_safe(pid, arena.queue(pid, ws, {"pid": pid, "deck_uids": msg["deck"], "trump_coin": msg.get("trump")})))
                elif msg["type"] == "demo":
                    asyncio.create_task(_safe(pid, arena.demo(pid)))
                elif msg["type"] == "pick":
                    await arena.pick(pid, msg["uid"], bool(msg.get("trump", False)))
                elif msg["type"] == "emote":
                    await arena.emote(pid, str(msg["text"]))
                elif msg["type"] == "leave":
                    arena.leave(pid)
            except Exception as e:
                con.rollback()
                await ws.send_json({"type": "error", "error": str(e) if isinstance(e, GameError) else "bad message"})
    except Exception:
        pass   # disconnect, or a frame that isn't JSON
    finally:
        if arena.sockets.get(pid) is ws:
            arena.sockets.pop(pid, None)
        if arena.waiting and arena.waiting[0] == pid:
            arena.waiting = None
        # a running match keeps going: missed picks time out to random cards, so the player can reconnect


async def _safe(pid, coro):
    try:
        await coro
    except Exception as e:
        con.rollback()
        if not isinstance(e, GameError):
            print(f"queue error for {pid}: {e!r}", flush=True)
        await arena.send(pid, {"type": "error", "error": str(e) if isinstance(e, GameError) else "something went wrong"})


# ---------- web app ----------

DIST = (ROOT / "web" / "dist").resolve()
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"])
    async def spa(path: str):
        f = (DIST / path).resolve()  # resolve "..", then refuse anything outside web/dist
        return FileResponse(f if path and f.is_relative_to(DIST) and f.is_file() else DIST / "index.html")
