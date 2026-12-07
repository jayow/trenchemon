"""Every tunable number in Trenchemon. Change here, nothing else."""

TIERS = ["legendary", "epic", "rare", "uncommon", "common"]

# Card odds per pull, basis points (adds to 10,000)
ODDS_BP = {"legendary": 30, "epic": 200, "rare": 1200, "uncommon": 3000, "common": 5570}
PACK_SIZE = 5

# Gems
PACK_PRICE = 100
DAILY_GEMS = 100
STARTER_GEMS = 100          # plus a free starter pack of 5 fighters
REFERRAL_WELCOME = 50       # paid to the new player at signup
REFERRAL_BONUS = 25         # paid to the referrer when the new player reaches a 3 day streak
REFERRAL_BONUS_STREAK = 3
REFERRAL_BONUS_MAX = 5      # max referrals that pay the 25 bonus
REFERRAL_CUT = 0.10         # share of a referred player's earned Gems, one level only
REFERRAL_CUT_DAILY_CAP = 50
EARNED_REASONS = {"daily", "win", "streak"}  # what counts as "earned" for the referral cut

# Energy
ENERGY_MAX = 10
ENERGY_REFILL_HOURS = 4     # full refill at every 4 hour UTC mark
ENERGY_REFILL_PRICE = 75

# Duels
ROUNDS = 5
DECK_SIZE = 5
PICK_SECONDS = 20
PAID_WINS_PER_OPPONENT = 3  # paid wins a day against the same human opponent
QUEUE_SECONDS = 15          # wait for a real player before a bot takes the seat
WIN_GEMS = 5
DROP_CHANCE_BP = {"easy": 500, "medium": 500, "hard": 1000, "player": 500}
BOT_LEVEL_BP = {"easy": 3000, "medium": 5000, "hard": 2000}

# Streak milestones: (rule, minimum tier of the free card)
def streak_reward(streak):
    if streak % 20 == 0:
        return "legendary"
    if streak % 7 == 0:
        return "epic"
    if streak == 3:
        return "rare"
    return None

# Stablecoin trumps: boost and price by the stable's rarity. One per match, used up.
TRUMP = {
    "common": (0.01, 10),
    "uncommon": (0.02, 20),
    "rare": (0.05, 40),
    "epic": (0.10, 75),
    "legendary": (0.20, 150),
}

# Cosmetics sold for Gems: id -> (kind, name, price)
COSMETICS = {
    "frame_gold": ("frame", "Gold Frame", 100),
    "frame_neon": ("frame", "Neon Frame", 250),
    "frame_rainbow": ("frame", "Rainbow Frame", 500),
    "back_trench": ("card_back", "Trench Camo", 200),
    "back_moon": ("card_back", "Moon Mission", 400),
    "back_rug": ("card_back", "Rug Pattern", 600),
    "back_diamond": ("card_back", "Diamond Hands", 1000),
    "banner_meme": ("banner", "Meme Season", 150),
    "banner_ai": ("banner", "AI Agents", 150),
    "banner_rwa": ("banner", "Real World", 150),
    "emotes_basic": ("emotes", "gm / gn / wagmi / ngmi", 50),
    "emotes_spicy": ("emotes", "rugged / pump it / ser / cope", 50),
}
EMOTES = {
    "emotes_basic": ["gm", "gn", "wagmi", "ngmi"],
    "emotes_spicy": ["rugged", "pump it", "ser", "cope"],
}

# Earned titles: id -> (name, how to earn)
TITLES = {
    "recruiter": ("Recruiter", "5 referred players reached a 3 day streak"),
    "diamond_streak": ("Diamond Streak", "Reach a 20 day streak"),
    "first_edition": ("First Edition", "Own any #1 mint"),
    "rekt_collector": ("Rekt Collector", "Own 10 cards down 99% from their all time high"),
}

X_HANDLE = "playtrenchemon"

# Show the opponent's 5 cards at the start (picks stay hidden each round). Adds strategy and mind games.
SHOW_OPPONENT_DECK = True

# Guided demo: free practice match with coach tips. No energy, no rewards, nothing saved.
DEMO_DECK = ["bonk", "jupiter-exchange-solana", "dogwifcoin", "popcat", "moo-deng"]
DEMO_BOT_DECK = ["raydium", "orca", "official-trump", "goatseus-maximus", "peanut-the-squirrel"]
DEMO_STATS = ["holders", "age", "pump24", "price", "volume"]
DEMO_LOW_ROUND = 3            # round 4 (price): lowest wins
DEMO_PICK_SECONDS = 120
