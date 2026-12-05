"""CoinGecko Pro API client. Key comes from the environment (Railway) or .env (local); never printed."""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://pro-api.coingecko.com/api/v3"
ROOT = Path(__file__).resolve().parent.parent
calls = 0
# Shared pacing across all worker threads. Analyst plan allows 500 calls a minute; stay under it.
RATE_PER_MIN = int(os.environ.get("CG_RATE_PER_MIN", "400"))
_lock = threading.Lock()
_next_slot = 0.0


def _wait_for_slot():
    """Space calls evenly at RATE_PER_MIN, however many threads are calling."""
    global _next_slot
    with _lock:
        now = time.monotonic()
        slot = max(now, _next_slot)
        _next_slot = slot + 60.0 / RATE_PER_MIN
    time.sleep(max(0.0, slot - now))


def _key():
    if os.environ.get("COINGECKO_API_KEY"):
        return os.environ["COINGECKO_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("COINGECKO_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise SystemExit("COINGECKO_API_KEY missing (set it in .env or the environment)")


KEY = _key()


class NotFound(Exception):
    pass


def get(path, **params):
    """GET a CoinGecko endpoint. Retries on 429 and 5xx; raises NotFound on 404."""
    global calls
    url = BASE + urllib.parse.quote(path, safe="/:") + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"x-cg-pro-api-key": KEY, "accept": "application/json"})
    for attempt in range(5):
        _wait_for_slot()
        calls += 1
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(path)
            if (e.code == 429 or e.code >= 500) and attempt < 4:
                retry_after = e.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else 5 * 2 ** attempt)
                continue
            raise RuntimeError(f"HTTP {e.code} on {path}: {e.read()[:300]!r}")
        except urllib.error.URLError:
            if attempt < 4:
                time.sleep(2 ** attempt)
                continue
            raise
