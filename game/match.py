"""Duel rules. 5 cards each, 5 rounds, 5 stats drawn fairly from 11 and shown at the start.
Each round both sides pick a card (hidden), each card plays once, higher score wins the round.
One stablecoin trump per side per match boosts a card's score; it is used up.
Most rounds won takes the match; equal rounds = draw, nobody wins.
Card scores are frozen when the match starts."""
import itertools
import json
import random
import secrets

from . import economy, fair, pulls, rules
from .db import pool_day, stats_day, today

STAT_KEYS = ["size", "volume", "pump24", "pump7", "age", "fame", "rekt", "comeback", "price", "supply", "holders"]


def _cards(con, coin_ids):
    """Frozen card data: identity, tier, traits, and every stat's score and raw value."""
    sday, pday = stats_day(con), pool_day(con)
    cols = ", ".join(f"s.{k}, s.{k}_score" for k in STAT_KEYS)
    out = {}
    for r in con.execute(f"""SELECT p.id, p.symbol, p.name, p.image, p.tier, p.traits, {cols}
                             FROM m.pool p LEFT JOIN m.card_stats s ON s.id = p.id AND s.day = ?
                             WHERE p.day = ? AND p.stable = 0 AND p.id IN ({','.join('?' * len(coin_ids))})""",
                         (sday, pday, *coin_ids)):
        out[r["id"]] = {
            "coin_id": r["id"], "symbol": r["symbol"].upper(), "name": r["name"], "image": r["image"], "tier": r["tier"],
            "traits": json.loads(r["traits"]),
            "scores": {k: r[f"{k}_score"] or 0 for k in STAT_KEYS},
            "raw": {k: r[k] for k in STAT_KEYS},
        }
    return out


def player_deck(con, pid, uids):
    """Validate a deck: 5 cards the player owns, none delisted. Duplicates of a token are fine."""
    if len(uids) != rules.DECK_SIZE or len(set(uids)) != rules.DECK_SIZE:
        raise economy.GameError(f"a deck needs {rules.DECK_SIZE} different cards")
    rows = con.execute(f"SELECT uid, coin_id, mint_no FROM owned WHERE pid = ? AND uid IN ({','.join('?' * len(uids))})",
                       (pid, *uids)).fetchall()
    if len(rows) != rules.DECK_SIZE:
        raise economy.GameError("you don't own all of these cards")
    data = _cards(con, [r["coin_id"] for r in rows])
    missing = [r["coin_id"] for r in rows if r["coin_id"] not in data]
    if missing:
        raise economy.GameError(f"delisted cards can't be played: {', '.join(missing)}")
    return [{**data[r["coin_id"]], "uid": r["uid"], "mint_no": r["mint_no"]} for r in rows]


def bot_deck(con, h):
    lists = pulls.tier_lists(con, pool_day(con))
    ids = [i for t in rules.TIERS for i in lists[t]]
    rng = random.Random(h)
    picked = rng.sample(ids, rules.DECK_SIZE)
    data = _cards(con, picked)
    return [{**data[c], "uid": -(n + 1), "mint_no": None} for n, c in enumerate(picked)]


class Side:
    def __init__(self, pid, name, deck, trump=None, bot=None, wallet=None):
        self.pid, self.name, self.deck, self.bot, self.wallet = pid, name, deck, bot, wallet
        self.trump = trump            # {"coin_id", "symbol", "boost"} or None
        self.trump_used = False
        self.played = set()           # uids
        self.plan = None              # hard bot: uid per round

    def hand(self):
        return [c for c in self.deck if c["uid"] not in self.played]


class Match:
    def __init__(self, match_id, day, stats, sides, blockhash, tutorial=False):
        self.id, self.day, self.stats, self.sides, self.blockhash = match_id, day, stats, sides, blockhash
        self.tutorial = tutorial
        self.round = 0
        self.pending = [None, None]   # (uid, use_trump)
        self.log = []                 # one dict per finished round
        self.winner = None            # side index, or "draw"
        self.finished = False
        self.forfeit = None

    # ----- picks -----
    def pick(self, i, uid, use_trump=False):
        side = self.sides[i]
        if self.finished or self.pending[i] is not None:
            raise economy.GameError("not your turn")
        if uid not in {c["uid"] for c in side.hand()}:
            raise economy.GameError("card not in hand")
        if use_trump and (not side.trump or side.trump_used):
            raise economy.GameError("no trump available")
        self.pending[i] = (uid, bool(use_trump))

    def auto_pick(self, i):
        """Timeout: a random card from hand, no trump."""
        self.pending[i] = (secrets.choice(self.sides[i].hand())["uid"], False)

    def bot_pick(self, i):
        side, stat = self.sides[i], self.stats[self.round]
        hand = side.hand()
        if side.bot == "easy":
            uid = secrets.choice(hand)["uid"]
        elif side.bot == "medium":
            best = max(hand, key=lambda c: c["scores"][stat])
            uid = best["uid"] if secrets.randbelow(100) >= 30 else secrets.choice(hand)["uid"]
        else:  # hard: plan all rounds at the start to get the most total score (score = chance to beat a random card)
            if side.plan is None:
                stats = self.stats[self.round:]
                best = max(itertools.permutations(hand), key=lambda perm: sum(c["scores"][s] for c, s in zip(perm, stats)))
                side.plan = {self.round + k: c["uid"] for k, c in enumerate(best)}
            uid = side.plan[self.round]
        self.pending[i] = (uid, False)

    def ready(self):
        return all(p is not None for p in self.pending)

    # ----- resolve -----
    def resolve(self):
        stat = self.stats[self.round]
        result = {"round": self.round + 1, "stat": stat, "cards": []}
        values = []
        for i, side in enumerate(self.sides):
            uid, use_trump = self.pending[i]
            card = next(c for c in side.deck if c["uid"] == uid)
            side.played.add(uid)
            boost = 0
            if use_trump:
                boost = side.trump["boost"]
                side.trump_used = True
            value = round(card["scores"][stat] * (1 + boost), 2)
            values.append(value)
            result["cards"].append({"uid": uid, "coin_id": card["coin_id"], "symbol": card["symbol"], "image": card["image"],
                                    "score": card["scores"][stat], "raw": card["raw"][stat], "boost": boost, "value": value,
                                    "trump": side.trump["symbol"] if use_trump else None, "traits": card["traits"]})
        result["winner"] = 0 if values[0] > values[1] else 1 if values[1] > values[0] else None
        self.log.append(result)
        self.pending = [None, None]
        self.round += 1
        if self.round == rules.ROUNDS:
            self._finish()
        return result

    def score(self):
        return [sum(1 for r in self.log if r["winner"] == i) for i in (0, 1)]

    def _finish(self):
        a, b = self.score()
        self.winner = 0 if a > b else 1 if b > a else "draw"
        self.finished = True

    def leave(self, i):
        """Leaving counts as a loss."""
        if not self.finished:
            self.winner, self.finished, self.forfeit = 1 - i, True, i

    # ----- view -----
    def view(self, i):
        me, opp = self.sides[i], self.sides[1 - i]
        return {
            "id": self.id, "you": i, "stats": self.stats, "round": self.round, "tutorial": self.tutorial,
            "score": self.score(), "log": self.log, "finished": self.finished, "forfeit": self.forfeit,
            "winner": self.winner if self.winner in (None, "draw") else ("you" if self.winner == i else "opponent"),
            "waiting_for_opponent": self.pending[i] is not None and self.pending[1 - i] is None,
            "me": {"name": me.name, "hand": me.hand(), "deck": me.deck, "trump": me.trump, "trump_used": me.trump_used},
            "opponent": {"name": opp.name, "bot": opp.bot, "deck": opp.deck if rules.SHOW_OPPONENT_DECK else None,
                         "played": sorted(opp.played), "has_trump": bool(opp.trump and not opp.trump_used)},
        }


# ----- creating and finishing matches (database side) -----

def new_match(con, sides_in, match_id=None):
    """sides_in: list of dicts {pid, name, wallet, deck_uids, trump_coin} for humans; a missing second side means a bot.
    Uses 1 energy per human. Returns a Match."""
    match_id = match_id or secrets.token_hex(8)
    day = today()
    seed, _ = fair.day_seed(con, day)
    blockhash, _ = fair.latest_blockhash()
    h = fair.digest(seed, blockhash, "match", match_id)
    stats = fair.draw_stats(h, STAT_KEYS)
    sides = []
    tutorial = False
    for s in sides_in:
        p = economy.player(con, s["pid"])
        if not p["tutorial_done"]:
            tutorial = True
        deck = player_deck(con, s["pid"], s["deck_uids"])
        trump = None
        if s.get("trump_coin") and not tutorial:
            row = con.execute("SELECT qty FROM stables WHERE pid = ? AND coin_id = ?", (s["pid"], s["trump_coin"])).fetchone()
            item = next((x for x in economy.stable_shop(con) if x["id"] == s["trump_coin"]), None)
            if not row or row["qty"] < 1 or not item:
                raise economy.GameError("you don't have that stablecoin")
            trump = {"coin_id": item["id"], "symbol": item["symbol"].upper(), "boost": item["boost"]}
        economy.use_energy(con, s["pid"])
        sides.append(Side(s["pid"], p["name"], deck, trump, wallet=p["wallet"]))
    bot = None
    if len(sides) == 1:
        bot = "easy" if tutorial else fair.bot_level(h)
        sides.append(Side(f"bot:{bot}", f"Trench Bot ({bot})", bot_deck(con, h), bot=bot))
    con.execute("INSERT INTO matches (id, day, p1, p2, bot_level, stats, blockhash) VALUES (?,?,?,?,?,?,?)",
                (match_id, day, sides[0].pid, sides[1].pid, bot, json.dumps(stats), blockhash))
    con.commit()
    return Match(match_id, day, stats, sides, blockhash, tutorial)


def finish(con, match):
    """Save the result and pay rewards: Gems for a win, a chance at a card, used trumps removed."""
    rewards = {0: {}, 1: {}}
    seed, _ = fair.day_seed(con, match.day)
    for i, side in enumerate(match.sides):
        if side.bot:
            continue
        if side.trump_used:
            con.execute("UPDATE stables SET qty = qty - 1 WHERE pid = ? AND coin_id = ?", (side.pid, side.trump["coin_id"]))
        con.execute("UPDATE players SET tutorial_done = 1 WHERE pid = ?", (side.pid,))
        for r in match.log:
            if r["winner"] == i:
                con.execute("INSERT INTO events (pid, type, data) VALUES (?, 'round_win', ?)", (side.pid, json.dumps(r["cards"][i]["traits"])))
        if match.winner == i:
            gems = int(rules.WIN_GEMS * economy.win_multiplier(con))
            economy.add_gems(con, side.pid, gems, "win", match.id, commit=False)
            con.execute("INSERT INTO events (pid, type, data) VALUES (?, 'win', ?)", (side.pid, match.id))
            rewards[i]["gems"] = gems
            opp = match.sides[1 - i]
            bp = rules.DROP_CHANCE_BP[opp.bot or "player"]
            if fair.chance(fair.digest(seed, match.blockhash, "drop", match.id, i), bp):
                rewards[i]["card"] = pulls.pull(con, side.pid, side.wallet, "drop", n=1, commit=False)[0]
    w = match.winner
    con.execute("UPDATE matches SET log = ?, winner = ?, finished_at = CURRENT_TIMESTAMP WHERE id = ?",
                (json.dumps(match.log), "draw" if w == "draw" else match.sides[w].pid, match.id))
    con.commit()
    return rewards
