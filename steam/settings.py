"""All the settings of the project, in one place."""
from pathlib import Path

# ----- who we are: an honest User-Agent, the same in requests and in Chrome -----
USER_AGENT = "Mozilla/5.0 (compatible; ESILV-Lab-Advanced/1.0; educational use)"

# ----- what we search -----
SITE = "https://store.steampowered.com"
SEARCH_TEXT = "open world"     # what a human types in the search bar
OPEN_WORLD_TAG = 1695          # Steam's id of the player tag "Open World"
GAMES_TYPE = 998               # the type "Games" (no DLC, no soundtrack, no software)
COUNTRY = "fr"                 # prices in euros
LANGUAGE = "english"           # page language

# ----- politeness -----
HEADLESS = True                # False: watch Chrome type, click and scroll
TIMEOUT = 20                   # seconds before we give up on an answer
DELAY = 4                      # seconds before every request (1 request per second got us a 429)
BACKOFF = [120, 240, 480, 960] # after a "429 Too Many Requests": wait 2 min, then 4, 8, 16
PAGE_SIZE = 100                # games per search page (the most Steam gives)

# ----- limits -----
MIN_REVIEWS = 500              # a game with 500+ reviews is "established": it gets a rank and a page visit
MAX_NEW_PAGES = 400            # new game pages downloaded per run (about 25 min); the next run goes on

# ----- files -----
ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"               # real Steam pages saved once, for check.py (no internet)
PAGES = ROOT / "output" / "pages"        # every downloaded game page is kept: never downloaded twice
DATABASE = ROOT / "output" / "steam.db"  # the results (SQLite)
