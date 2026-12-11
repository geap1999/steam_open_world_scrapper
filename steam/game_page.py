"""Step 3: one game page (store.steampowered.com/app/<id>/), read with requests + BeautifulSoup.

The page is plain HTML sent by the server: no browser needed. We read three things the search does not give:

    the studio              <div class="dev_row"><b>Developer:</b> <a>Rockstar Games</a></div>
    the recent reviews      <div class="user_reviews_summary_row"
                                 data-tooltip-html="96% of the 28,321 user reviews in the last 30 days are positive.">
    the names of the tags   {"tagid":1695,"name":"Open World", ...}   (the search only gives the ids)

Some mature games answer with an "age check" page instead. We never go past it: that game keeps its search data.
"""
import re

from bs4 import BeautifulSoup

from .settings import COUNTRY, LANGUAGE, PAGES, SITE


def page_file(appid):
    """Where the page of this game is kept on disk."""
    return PAGES / f"app_{appid}.html"


def read_page(client, appid):
    """The HTML of a game page: from the disk if we already have it, else from Steam (and then saved)."""
    file = page_file(appid)
    if not file.exists():
        answer = client.get(f"{SITE}/app/{appid}/", params={"cc": COUNTRY, "l": LANGUAGE})
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(answer.text, encoding="utf-8")
    return file.read_text(encoding="utf-8")


def find_developers(soup):
    """The studio(s) of the game: the links of the row that starts with "Developer:"."""
    for row in soup.select("#genresAndManufacturer .dev_row"):
        if row.find("b").get_text(strip=True) == "Developer:":
            return ", ".join(link.get_text(strip=True) for link in row.select("a"))
    return None


def find_recent_reviews(soup):
    """(% positive, how many reviews) in the last 30 days. Too few recent reviews: Steam shows nothing -> (None, 0)."""
    for row in soup.select(".user_reviews_summary_row[data-tooltip-html]"):
        tooltip = row["data-tooltip-html"]
        match = re.search(r"(\d+)% of the ([\d,]+) user reviews", tooltip)
        if match and "last 30 days" in tooltip:
            return int(match.group(1)), int(match.group(2).replace(",", ""))
    return None, 0


def parse_game_page(html):
    """What we read on one game page, as a dict. None when it is not a game page (the age check page)."""
    soup = BeautifulSoup(html, "lxml")
    if not soup.select_one("#appHubAppName"):          # no game name on the page: an age check, we stop here
        return None
    recent_pct, recent_count = find_recent_reviews(soup)
    tag_names = re.findall(r'\{"tagid":(\d+),"name":"([^"]+)"', html)
    return {
        "developers": find_developers(soup),
        "recent_pct": recent_pct,
        "recent_count": recent_count,
        "tag_names": {int(tag_id): name for tag_id, name in tag_names},
    }
