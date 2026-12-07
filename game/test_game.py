"""End to end check of the game rules on a throwaway database. Run: python3 -m game.test_game"""
import os
import tempfile

from . import economy, match as m, pulls, rules
from .db import connect, today
from .economy import GameError

tmp = os.path.join(tempfile.mkdtemp(), "game.sqlite")
con = connect(game_db=tmp)
economy.seed_campaigns(con, "2026-12-01 00:00:00", "2027-01-31 00:00:00")
A = ("dev:AAAA1111111111111111111111111111111111111111", "AAAA1111111111111111111111111111111111111111")
B = ("dev:BBBB1111111111111111111111111111111111111111", "BBBB1111111111111111111111111111111111111111")


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    assert cond, msg


def raises(fn, msg):
    try:
        fn()
    except GameError:
        return check(True, msg)
    check(False, msg)


# join, starter, referral welcome
pa, starter = economy.join(con, *A)
check(len(starter) == rules.PACK_SIZE and economy.balance(con, A[0]) == rules.STARTER_GEMS, "starter pack of 5 + 100 Gems")
check(not con.execute("SELECT 1 FROM owned o JOIN m.pool p ON p.id = o.coin_id AND p.day = (SELECT max(day) FROM m.pool) WHERE p.stable = 1").fetchone(),
      "no stablecoins from pulls")
pb, _ = economy.join(con, *B, ref_code=pa["ref_code"])
check(pb["referred_by"] == A[0] and economy.balance(con, B[0]) == rules.STARTER_GEMS + rules.REFERRAL_WELCOME, "referred player gets welcome Gems")
check(economy.join(con, *A)[1] is None, "second login gives no new starter")

# daily claim, streak, referral cut
r = economy.claim_daily(con, B[0])
check(r["streak"] == 1 and r["gems"] == 100, "daily claim 100 Gems, streak 1")
raises(lambda: economy.claim_daily(con, B[0]), "can't claim twice a day")
check(economy.balance(con, A[0]) == rules.STARTER_GEMS + 10, "referrer gets 10% cut of the daily claim")

# streak milestones: fake 2 previous days, then day 3 gives a rare or better card
con.execute("UPDATE players SET streak = 2, last_claim_day = date(?, '-1 day') WHERE pid = ?", (today(), A[0]))
r = economy.claim_daily(con, A[0])
check(r["streak"] == 3 and r["streak_card"]["tier"] in ("legendary", "epic", "rare"), f"day 3 streak card is rare+ ({r['streak_card']['tier']})")
con.execute("UPDATE players SET streak = 19, last_claim_day = date(?, '-1 day') WHERE pid = ?", (today(), B[0]))
con.execute("UPDATE players SET last_claim_day = date(?, '-1 day') WHERE pid = ?", (today(), B[0]))
r = economy.claim_daily(con, B[0])
check(r["streak"] == 20 and r["streak_card"]["tier"] == "legendary", "day 20 streak card is legendary")

# referral bonus at 3 day streak (B passed 3 on the way? simulate directly)
con.execute("UPDATE players SET streak = 2, last_claim_day = date(?, '-1 day') WHERE pid = ?", (today(), B[0]))
before = economy.balance(con, A[0])
economy.claim_daily(con, B[0])
gain = economy.balance(con, A[0]) - before
check(gain == rules.REFERRAL_BONUS + 10, f"referrer gets 25 bonus + 10 cut at referee's 3 day streak (got {gain})")

# packs, mint numbers, fairness
gems = economy.balance(con, A[0])
cards = economy.buy_pack(con, A[0])
check(len(cards) == 5 and economy.balance(con, A[0]) == gems - rules.PACK_PRICE, "pack costs 100 and gives 5")
seed = con.execute("SELECT seed FROM seeds WHERE day = ?", (today(),)).fetchone()["seed"]
nonces = [r["nonce"] for r in con.execute("SELECT nonce FROM pulls WHERE pid = ? AND day = ?", (A[0], today()))]
check(all(pulls.verify(con, A[0], A[1], today(), n, seed) for n in nonces), "every pull verifies with the seed")
check(not pulls.verify(con, A[0], A[1], today(), nonces[0], "0" * 64), "wrong seed fails verification")
con.execute("UPDATE players SET streak = 0 WHERE pid = ?", (A[0],))
raises(lambda: [economy.buy_pack(con, B[0]) for _ in range(20)], "can't buy packs without Gems")

# shop: stablecoin trump, cosmetics, energy
economy.add_gems(con, A[0], 2000, "test")
shop = economy.stable_shop(con)
check(len(shop) > 0 and all(s["price"] == rules.TRUMP[s["tier"]][1] for s in shop), f"{len(shop)} stablecoins in the shop, priced by rarity")
usdc = next(s for s in shop if s["id"] == "usd-coin")
economy.buy_stable(con, A[0], "usd-coin")
check(usdc["tier"] == "legendary" and usdc["boost"] == 0.20, "USDC is a legendary +20% trump")
economy.buy_cosmetic(con, A[0], "frame_gold")
economy.equip(con, A[0], "frame", "frame_gold")
raises(lambda: economy.equip(con, A[0], "card_back", "back_moon"), "can't equip an item you don't own")
raises(lambda: economy.equip(con, A[0], "title", "recruiter"), "can't equip an unearned title")

# match vs bot: tutorial is easy, no trump
deck = [r["uid"] for r in con.execute("SELECT uid FROM owned WHERE pid = ? LIMIT 5", (A[0],))]
e0 = economy.energy(con, A[0])["energy"]
mt = m.new_match(con, [{"pid": A[0], "deck_uids": deck, "trump_coin": "usd-coin"}])
check(mt.tutorial and mt.sides[1].bot == "easy" and mt.sides[0].trump is None, "first match is an easy bot tutorial without trump")
check(len(mt.stats) == 5 and len(set(mt.stats)) == 5, f"5 different stats: {mt.stats}")
check(economy.energy(con, A[0])["energy"] == e0 - 1, "match uses 1 energy")
raises(lambda: mt.pick(0, 999999), "can't play a card not in hand")
while not mt.finished:
    mt.bot_pick(0)  # play our side well
    mt.bot_pick(1)
    mt.resolve()
check(len(mt.log) == 5 and all(len(mt.sides[i].hand()) == 0 for i in (0, 1)), "5 rounds, each card played once")
res = m.finish(con, mt)
print("   result:", mt.score(), "winner", mt.winner, "rewards", res[0])

# second match: random bot level, trump works and is used up
mt = m.new_match(con, [{"pid": A[0], "deck_uids": deck, "trump_coin": "usd-coin"}])
check(mt.sides[1].bot in ("easy", "medium", "hard") and mt.sides[0].trump["boost"] == 0.20, f"bot level {mt.sides[1].bot}, trump loaded")
mt.bot_pick(1)
mt.pick(0, mt.sides[0].hand()[0]["uid"], use_trump=True)
r1 = mt.resolve()
raw1 = r1["cards"][0]["raw"]
want = None if raw1 is None else (raw1 - abs(raw1) * 0.2 if r1["low"] else raw1 + abs(raw1) * 0.2)
check(r1["cards"][0]["boost"] == 0.20 and r1["cards"][0]["value"] == want, "trump makes the real value 20% better")
check("score" not in r1["cards"][0] and all("scores" not in c for c in mt.view(0)["me"]["hand"] + mt.view(0)["opponent"]["deck"]),
      "players never see 0 to 100 scores")
check(mt.low_round in range(rules.ROUNDS) and mt.view(0)["low_round"] == mt.low_round, "one lowest wins round, shown at the start")
raises(lambda: mt.pick(0, mt.sides[0].hand()[0]["uid"], use_trump=True), "trump can't be used twice")
mt.leave(0)
check(mt.finished and mt.winner == 1, "leaving counts as a loss")
m.finish(con, mt)
check(con.execute("SELECT qty FROM stables WHERE pid = ? AND coin_id = 'usd-coin'", (A[0],)).fetchone()["qty"] == 0, "used trump is gone")

# round rules on real values
check(m.round_winner(5, 3, False) == 0 and m.round_winner(5, 3, True) == 1, "higher wins, lowest wins round flips it")
check(m.round_winner(None, -90, False) == 1 and m.round_winner(None, 1, True) == 1 and m.round_winner(None, None, False) is None,
      "missing data always loses")
check(m.card_value(-10, 0.2, False) == -8 and m.card_value(-10, 0.2, True) == -12, "trump helps negative values the right way")

# guided demo: free, coached, nothing saved
gems, energy0, n_matches = economy.balance(con, A[0]), economy.energy(con, A[0])["energy"], con.execute("SELECT count(*) FROM matches").fetchone()[0]
dm = m.demo_match(con, A[0], "A")
v = dm.view(0)
check(v["demo"] and v["low_round"] == rules.DEMO_LOW_ROUND and v["coach"] in {c["uid"] for c in v["me"]["hand"]}, "demo has a coach pick each round")
while not dm.finished:
    dm.pick(0, dm.view(0)["coach"])
    dm.bot_pick(1)
    dm.resolve()
check(m.finish(con, dm) == {0: {}, 1: {}} and economy.balance(con, A[0]) == gems and economy.energy(con, A[0])["energy"] == energy0
      and con.execute("SELECT count(*) FROM matches").fetchone()[0] == n_matches, "demo uses no energy, gives no rewards, saves nothing")

# delisted card can't be played
con.execute("UPDATE owned SET coin_id = 'not-a-real-coin' WHERE uid = ?", (deck[0],))
raises(lambda: m.player_deck(con, A[0], deck), "delisted card can't go in a deck")

# energy runs out, refill for Gems
con.execute("UPDATE players SET energy = 0 WHERE pid = ?", (A[0],))
raises(lambda: economy.use_energy(con, A[0]), "no energy, no match")
economy.buy_energy(con, A[0])
check(economy.energy(con, A[0])["energy"] == rules.ENERGY_MAX, "energy refill for 75 Gems")

# campaigns
c = {x["id"]: x for x in economy.campaigns(con, A[0])}
check(c["hackathon_week"]["progress"] == 1, "pack campaign counts bought packs")
raises(lambda: economy.claim_campaign(con, A[0], "hackathon_week"), "unfinished task can't be claimed")
raises(lambda: economy.claim_campaign(con, A[0], "promo_longtail", "nope"), "wrong promo code fails")
check(economy.claim_campaign(con, A[0], "promo_longtail", "longtail") == 50, "promo code LONGTAIL gives 50")
check(economy.claim_campaign(con, A[0], "follow_jake") == 100, "follow campaign gives 100")
raises(lambda: economy.claim_campaign(con, A[0], "follow_jake"), "campaign claims once")

# bot strength: hard should beat easy most of the time
wins = {"hard": 0, "easy": 0}
for _ in range(60):
    mt = m.Match("sim", today(), m.fair.draw_stats(os.urandom(32), m.STAT_KEYS), [
        m.Side("x", "x", m.bot_deck(con, os.urandom(16)), bot="hard"), m.Side("y", "y", m.bot_deck(con, os.urandom(16)), bot="easy")], "bh")
    while not mt.finished:
        mt.bot_pick(0)
        mt.bot_pick(1)
        mt.resolve()
    if mt.winner == 0:
        wins["hard"] += 1
    elif mt.winner == 1:
        wins["easy"] += 1
check(wins["hard"] > wins["easy"], f"hard bot beats easy bot more often ({wins})")
# PvP safety: a bad side never costs the other player energy; farmed wins pay nothing
con.execute("UPDATE players SET tutorial_done = 1, energy = 5 WHERE pid IN (?, ?)", (A[0], B[0]))
con.commit()
live = "SELECT uid FROM owned WHERE pid = ? AND coin_id IN (SELECT id FROM m.pool WHERE day = (SELECT max(day) FROM m.pool)) LIMIT 5"
deck = [r["uid"] for r in con.execute(live, (A[0],))]
deck_b = [r["uid"] for r in con.execute(live, (B[0],))]
ea, eb = economy.energy(con, A[0])["energy"], economy.energy(con, B[0])["energy"]
raises(lambda: m.new_match(con, [{"pid": A[0], "deck_uids": deck}, {"pid": B[0], "deck_uids": deck_b, "trump_coin": "usd-coin"}]),
       "PvP with a trump the player doesn't own fails")
con.rollback()
check(economy.energy(con, A[0])["energy"] == ea and economy.energy(con, B[0])["energy"] == eb, "and costs nobody energy")


def pvp(quit_after=None):
    x = m.new_match(con, [{"pid": A[0], "deck_uids": deck}, {"pid": B[0], "deck_uids": deck_b}])
    while not x.finished:
        if quit_after is not None and len(x.log) == quit_after:
            x.leave(1)
            break
        x.bot_pick(0)
        x.bot_pick(1)
        x.resolve()
    return x, m.finish(con, x)


x, r = pvp(quit_after=1)
check(x.winner == 0 and r[0].get("farmed") and "gems" not in r[0], "opponent quitting after 1 round pays the winner nothing")
con.execute("UPDATE players SET energy = 10 WHERE pid IN (?, ?)", (A[0], B[0]))
paid = 0
for _ in range(8):
    x, r = pvp(quit_after=3)   # quits late enough to count, so only the daily cap stops it
    paid += "gems" in r[0]
check(paid == rules.PAID_WINS_PER_OPPONENT, f"only {rules.PAID_WINS_PER_OPPONENT} paid wins a day against the same player ({paid})")

print("\nall checks passed")
