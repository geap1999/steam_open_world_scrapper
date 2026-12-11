"""The scraper. Five steps, each one in its own file of the steam/ folder:

    1. browser.py     Selenium searches like a human and finds the hidden URL behind the infinite scroll
    2. search.py      requests + BeautifulSoup read every open-world game through that URL (about 10 min)
    3. game_page.py   requests + BeautifulSoup read the page of the games with 500+ reviews (400 new per run)
    4. analysis.py    a score and a rank for each game
    5. database.py    everything into SQLite: output/steam.db

    python main.py             the real collection on Steam (slow on purpose: one request every 4 seconds)
    python main.py --offline   no request at all: steps 3 to 5 again, from the database and the saved pages

Then: python dashboard.py
"""
import sys
from datetime import datetime, timezone

import pandas as pd
import requests

from steam import analysis, browser, database, game_page, search
from steam.polite import PoliteClient
from steam.settings import MAX_NEW_PAGES, MIN_REVIEWS, OPEN_WORLD_TAG, PAGES


def search_steam(client):
    """Steps 1 and 2. Returns (games, tags, crawl): one row per game, one row per (game, tag id), and
    when the search was done."""
    print("1. Chrome: search, filters, scroll ...")
    endpoint = browser.find_search_endpoint(client)
    print(f"   the scroll called: {endpoint}")
    print("2. requests: every page of that URL")
    rows, steam_total = search.crawl(client, search.params_from_url(endpoint))
    games = pd.DataFrame(rows)
    tags = games[["appid", "tag_ids"]].explode("tag_ids").dropna().drop_duplicates()
    tags = tags.rename(columns={"tag_ids": "tag_id"}).astype(int)
    tags = tags[tags["tag_id"] != OPEN_WORLD_TAG]           # every game has this tag: it says nothing
    crawl = {"collected_at": datetime.now(timezone.utc).isoformat(timespec="minutes"), "steam_total": steam_total}
    return games.drop(columns="tag_ids"), tags, crawl


def pages_to_read(games, download):
    """The games whose page we read: 500+ reviews, most reviewed first. The pages already on disk cost
    nothing; at most MAX_NEW_PAGES new ones are downloaded (the next run goes on from there)."""
    wanted = games[games["review_count"] >= MIN_REVIEWS].sort_values("review_count", ascending=False)["appid"]
    on_disk = [appid for appid in wanted if game_page.page_file(appid).exists()]
    missing = [appid for appid in wanted if not game_page.page_file(appid).exists()]
    return on_disk + (missing[:MAX_NEW_PAGES] if download else [])


def read_game_pages(client, games, download):
    """Step 3. Returns (pages, tag_names): one row per game page read (the index is the appid), and
    {tag id: tag name} collected on all those pages."""
    appids = pages_to_read(games, download)
    print(f"3. {len(appids)} game pages to read")
    details, tag_names = {}, {}
    for appid in appids:
        try:
            page = game_page.parse_game_page(game_page.read_page(client, appid))
        except requests.RequestException as error:          # a timeout, Steam too busy: skip this page
            print(f"      app {appid} skipped: {error}")
            continue
        if page:                                            # None = an age check page: we do not go past it
            tag_names.update(page.pop("tag_names"))
            details[appid] = page
    pages = pd.DataFrame.from_dict(details, orient="index", columns=["developers", "recent_pct", "recent_count"])
    return pages, tag_names


def run(offline=False):
    """The five steps, in order."""
    if offline and not any(PAGES.glob("*.html")):           # the saved pages are not in the git repository
        sys.exit("No saved game pages in output/pages/: nothing to rebuild. The database is already complete.")
    client = PoliteClient()                                 # sends nothing until its first request
    if offline:
        games, tags, crawl = database.load()                # the search of the last run
    else:
        games, tags, crawl = search_steam(client)
    pages, tag_names = read_game_pages(client, games, download=not offline)
    for column in pages.columns:                            # the page columns, next to the search columns
        games[column] = games["appid"].map(pages[column])

    games = analysis.add_scores(games, crawl["collected_at"])
    database.save(games, tags, tag_names, crawl)
    print(f"4. {games['rank'].notna().sum()} games with {MIN_REVIEWS}+ reviews ranked. The best:")
    print(games.nsmallest(5, "rank")[["rank", "name", "score", "price"]].to_string(index=False))
    print(f"5. {len(games)} games saved in output/steam.db. Now: python dashboard.py")


if __name__ == "__main__":
    run(offline="--offline" in sys.argv)
