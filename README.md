# Project GEAP · Making an open-world game? What Steam tells a studio

```bash
docker compose up        # then open http://localhost:8050 : the dashboard, with the data we collected
```

## What and why

We put ourselves in the shoes of a **small independent studio that wants to make an open-world game for PC**.
Before spending years on it, the studio wants to know three things:

1. **The market.** How big is it, and in which niche (survival, co-op, story-rich…) does a new game still
   get noticed?
2. **The competitors.** In the niche it picks: who is already there, how good are they, how much do they cost?
3. **The sentiment.** Which kinds of game do players reward or punish, and which games are rising or
   falling right now?

Steam is where PC games are sold, and its store is public: about 14,000 games carry the player tag
"Open World", each with a price, reviews and tags. We scrape them and turn them into a dashboard.

Steam does not publish sales, so we use **reviews** as the sign of success: a game with **500+ reviews** is
"established" (it found its players).

## How it works

```
1. Selenium        Chrome opens the store, refuses the cookies, types "open world" in the search bar,
   browser.py      clicks the tag "Open World" and the type "Games", sorts by name, scrolls.
                   Chrome's network log then shows the hidden URL that the scroll calls.
2. requests + BS4  That URL, called page after page (100 games each): 14,216 games with their price,
   search.py       discount, reviews, release date and tags. BeautifulSoup reads each row.
3. requests + BS4  The page of each game with 500+ reviews: the studio, the reviews of the last 30 days,
   game_page.py    the names of the tags. 400 new pages per run; each page is saved on disk.
4. pandas          A score and a rank for each game.
   analysis.py
5. SQLite          Everything into output/steam.db.
   database.py

dashboard.py       Plotly Dash reads the database. It never contacts Steam.
```

**Why both tools?** The search bar, the filters and the infinite scroll are drawn by JavaScript, so we need a
real browser (Selenium) to use them. But a browser is slow: once it has shown us the URL behind the scroll,
plain `requests` + BeautifulSoup do the 143 search pages and the game pages.

**The score.** "% of positive reviews" is unfair: 99% of 600 reviews says less than 93% of 400,000. We use the
SteamDB formula, `score = avg − (avg − 0.5) · 2^(−log10(reviews + 1))`: with few reviews the score is pulled
towards 50.

### The code, in reading order

About 1,200 lines of Python. Every function has a comment that says what it does.

| File | Lines | What it does |
|---|---:|---|
| `main.py` | 90 | **Start here.** The five steps, in order |
| `steam/settings.py` | 30 | Every setting: User-Agent, pauses, limits, file names |
| `steam/polite.py` | 50 | The HTTP client: robots.txt, a pause before every request, a longer wait on a 429 |
| `steam/robots.py` | 55 | Our robots.txt matcher (the one from project 1) |
| `steam/browser.py` | 160 | Step 1: the Selenium scenario and the network log |
| `steam/search.py` | 115 | Step 2: the search rows (BeautifulSoup) and the paging |
| `steam/game_page.py` | 65 | Step 3: one game page (BeautifulSoup), saved on disk |
| `steam/analysis.py` | 105 | Step 4 and the dashboard's numbers: score, niches, competitors, sentiment |
| `steam/database.py` | 95 | Step 5: the four SQLite tables, `save` and `load` |
| `dashboard.py` | 265 | The dashboard: three tabs |
| `check.py` | 200 | 14 tests without internet, on real Steam pages saved in `samples/` |

## Results

Data collected on **2026-12-05**: 14,216 open-world games, 2,209 established, 693 game pages read.

**1 · The market (analytics).** It is booming: 140 open-world games came out in 2014, **1,197 in 2025**, and
**5,662 more** are announced. But of the 5,202 games released from 2020 to 2025, only **19%** got 500+ reviews.
The chance depends a lot on the niche (a niche = one of the game's top tags, with 100+ games released 2020–2025):

| Best chances | Games | 500+ reviews | | Worst chances | Games | 500+ reviews |
|---|---:|---:|---|---|---:|---:|
| Co-op | 120 | **61%** | | Hidden Object | 126 | 4% |
| Multiplayer | 393 | **57%** | | Walking Simulator | 252 | 6% |
| Free to Play | 117 | 50% | | Action Roguelike | 138 | 6% |
| Online Co-Op | 131 | 48% | | Top-Down | 117 | 6% |
| Story Rich | 264 | 38% | | 2D Platformer | 129 | 6% |

The biggest niches (Adventure: 1,811 games, Exploration: 1,739) are below average (14% and 13%). **Co-op stands
out: three times the average chance, with few games.** The worst niches are full of very cheap games (median
price around €4).

**2 · The competitors (competitor analytics).** Pick a niche in the menu, get its established games. For
**Survival**: 358 competitors, median price €14.79, median score 73.7, and a 25% chance for a new game. The
best ones are Terraria (96.2), RimWorld and Subnautica; the most reviewed are Terraria, Rust and Valheim. The
menu also has "All open-world games": the full ranking. Top 5: Stardew Valley 97.0, Factorio 96.6,
Slime Rancher 96.3, A Short Hike 96.2, Terraria 96.2.

**3 · The sentiment (sentiment analysis).** A Steam review is a thumbs up or a thumbs down, so the % of positive
reviews *is* the sentiment. Median score of the established games, per tag (all games: 77.5):

- **Rewarded:** Cute 87.2, Physics 85.2, Puzzle 85.1, Funny 84.1, Story Rich 83.0.
- **Punished:** Massively Multiplayer 64.9, MMORPG 65.6, Free to Play 69.6, PvP 70.8, Shooter 71.9. These are
  games that live on servers, updates and monetisation: one bad patch turns the reviews.
- **Rising and falling now:** for 542 games we compare the last 30 days with all time. 103 are rising and 104
  are falling by 5+ points. *BIGFOOT* went from 82% to 25%, *HELLDIVERS 2* from 78% to 39%, while *Call of
  Duty: Black Ops 6* went from 43% to 83%.

**What the studio should take away:** an open world with **co-op**, or a **story-rich** single-player one,
avoids the crowded, cheap end of the market. Online service features need care: the reviews punish them hardest.

## Where the data is stored: SQLite

Everything is in **`output/steam.db`**: one file, no server, read with Python's own `sqlite3`. `main.py`
rebuilds it at each run; the dashboard reads it.

| Table | Rows | Key | One row is |
|---|---:|---|---|
| `game` | 14,216 | `appid` | one game: name, URL, release, price, discount, reviews, score, rank, and from its page: studio, reviews of the last 30 days |
| `tag` | 414 | `tag_id` | one Steam tag: id → name |
| `game_tag` | 94,532 | `appid, tag_id` | "this game has this tag" (many to many: foreign keys to `game` and `tag`) |
| `crawl` | 1 | | when the data was collected, and how many results Steam announced |

Ask it questions in SQL:

```bash
python -m steam.database        # how many rows in each table
python -m steam.database "SELECT rank, name, score, price FROM game WHERE rank <= 5 ORDER BY rank"
```

```sql
-- the established games of three niches: how many, how good, how expensive
SELECT tag.name, COUNT(*) AS established, ROUND(AVG(score), 1) AS avg_score, ROUND(AVG(price), 2) AS avg_price
FROM game JOIN game_tag USING (appid) JOIN tag USING (tag_id)
WHERE rank IS NOT NULL AND tag.name IN ('Survival', 'Co-op', 'Story Rich')
GROUP BY tag.name ORDER BY avg_score DESC;
-- Story Rich 202 80.9 22.22 | Co-op 181 76.7 20.18 | Survival 358 71.9 14.77
```

Next to the database, `output/pages/` keeps the 694 game pages exactly as Steam sent them (121 MB). A page is
never downloaded twice, and `main.py --offline` can rebuild the database from them without any request.
This folder is not in the git repository (too heavy, and they are Steam's pages, not ours): the database is.
Without the pages, `--offline` has nothing to rebuild and says so; `python main.py` downloads them again.

## Run it

**With Docker** (nothing else to install: the image has the code, Chromium and the data):

```bash
docker compose up                    # the dashboard: http://localhost:8050
docker compose run --rm check        # the 14 tests, without internet
docker compose run --rm sql "SELECT name, score FROM game WHERE rank <= 10 ORDER BY rank"
docker compose run --rm offline      # rebuild the database from the saved pages, no request
docker compose run --rm scrape       # the real collection on Steam (see below)
```

**Without Docker** (Python 3.12 and Chrome):

```bash
pip install -r requirements.txt
python check.py
python main.py --offline     # or: python main.py, the real collection
python dashboard.py          # http://127.0.0.1:8050
```

The real collection is slow on purpose (one request every 4 seconds): about 10 minutes for the search, then
about 25 minutes for 400 game pages. Run it again to get the next 400 pages.

## Did we respect robots.txt? Yes, and the code checks it

Steam's robots.txt (a copy is in `samples/robots.txt`) has one group, `User-agent: *`. It only disallows personal
and embed pages: `/share/`, `/news/externalpost/`, `/account/...?*token=`, `/login/?*guestpasskey=`,
`/join/?*redir=`, `/account/ackgift/`, `/email/`, `/widget/`. There is no `Crawl-delay`. The project only opens
`/`, `/search/`, `/search/results/` and `/app/<id>/`.

- **Checked before every request.** Every `requests` call goes through `PoliteClient.get` (`steam/polite.py`),
  which downloads robots.txt and asks it first. Selenium asks the same client before it opens the store. A
  disallowed URL raises `NotAllowed` and nothing is sent. If robots.txt cannot be read, the program stops.
- **Tested** (`check.py`): the URLs we open are allowed, Steam's Disallow lines are refused, and a refused URL
  sends no request.
- **Checked afterwards:** all the URLs of the 2026-12-05 collection (the browser pages, 143 search pages, 694
  game pages) are allowed, by our matcher and by Python's own `urllib.robotparser`.
- **Beyond robots.txt:** an honest User-Agent that says who we are (in requests and in Chrome), no stealth
  plugin, a pause before every request, a long wait after a 429, pages saved so nothing is downloaded twice,
  cookies refused, and the age check never bypassed.

## What we learned while scraping

1. **The search bar is not the right filter.** Typing "open world" gives about 27,000 results: the text search
   matches *titles*. The tag "Open World" without the text gives 14,267 real open-world games. So Selenium
   types the text like a human would, then switches to the tag and empties the box.
2. **Stable selectors.** Steam's class names are generated (`rFKwchjD-WU-`) and change with each release. We
   use names, ids and `data-*` attributes: `input[name="term"]`, `#rejectAllButton`, `[data-param="tags"]`.
3. **Waits, not sleeps.** The cookie banner comes a few seconds after the page and covers the filters: we wait
   for it and click "Reject all". After a filter, Steam replaces the rows: we wait until the old first row is
   gone (`staleness_of`).
4. **429 Too Many Requests.** At 1 request per second Steam answered 429 after about 60 pages. At 1 every
   4 seconds: none. After a 429 the client waits 2 minutes, then 4, 8, 16.
5. **A list that moves while you read it.** In the default order ("Relevance"), 1,309 games came twice during
   the 10 minutes of reading, and as many were missed. Sorted by name, the list stays still.
6. **The age check.** Some mature games answer with an age check page. We do not go past it: that game keeps
   the data of the search, without the details of its page.

## Limits

- **Reviews are not sales.** 500 reviews is a sign that a game found players, not a revenue figure.
- **Older games had more time** to collect reviews. That is why the niches only use games released 2020–2025.
- **Tags are voted by players**, and we only see the top 7 tags of each game.
- **English reviews only** (`l=english`): every game is measured the same way, but counts are lower than the
  all-language totals.
- **The sentiment is thumbs up or down**, not the text of the reviews.
- **"Last 30 days" exists for the 693 game pages we read** (the most reviewed games).
- **Only what the search shows.** *Grand Theft Auto V Legacy* is hidden from the search by its publisher, so it
  is not in the data. *GTA V Enhanced* is (rank 864, score 81.0). GTA 6 is not on PC.
- **A snapshot** of 2026-12-05: prices include that day's discounts. A new run replaces the data.
