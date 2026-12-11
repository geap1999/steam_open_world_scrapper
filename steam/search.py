"""Step 2: every open-world game, read from the search results with requests + BeautifulSoup.

Steam's search page loads more games when you scroll. Behind the scroll there is a hidden URL (browser.py
finds it in Chrome's network log):

    /search/results/?infinite=1&start=0&count=100&tags=1695&category1=998&sort_by=Name_ASC...

It answers JSON: {"results_html": "<a ...>...</a><a ...>...</a>", "total_count": 14267}
"results_html" is a piece of HTML with one <a> per game. One of them, simplified:

    <a class="search_result_row" href="https://store.steampowered.com/app/1091500/Cyberpunk_2077/?snr=..."
       data-ds-appid="1091500" data-ds-tagids="[4115,1695,6650,122,4182,1742,1663]">
      <span class="title">Cyberpunk 2077</span>
      <div class="search_released">9 Dec, 2020</div>
      <span class="search_review_summary" data-tooltip-html="Very Positive<br>89% of the 406,622 user reviews ...">
      <div class="discount_block" data-price-final="1799" data-discount="70">
        <div class="discount_original_price">59,99€</div><div class="discount_final_price">17,99€</div>
"""
import json
import re
from urllib.parse import parse_qsl, urlsplit

from bs4 import BeautifulSoup

from .settings import COUNTRY, LANGUAGE, PAGE_SIZE, SITE

SEARCH_URL = f"{SITE}/search/results/"


def parse_price(text):
    """ "59,99€" -> 59.99"""
    return float(re.sub(r"[^\d,]", "", text).replace(",", "."))


def parse_reviews(tooltip):
    """ "Very Positive<br>89% of the 406,622 user reviews ..." -> (89, 406622). No reviews yet -> (None, 0)."""
    match = re.search(r"(\d+)% of the ([\d,]+) user reviews", tooltip or "")
    if not match:
        return None, 0
    return int(match.group(1)), int(match.group(2).replace(",", ""))


def release_year(text):
    """ "9 Dec, 2020" -> 2020 ; "Coming soon" -> None"""
    match = re.search(r"\b(19|20)\d{2}\b", text)
    return int(match.group()) if match else None


def parse_prices(row):
    """(price today, normal price, discount in %) of one game row, in euros. Not for sale: (None, None, 0)."""
    shown = row.select_one(".discount_final_price")
    if not shown:
        return None, None, 0
    price = int(row.select_one("[data-price-final]")["data-price-final"]) / 100       # the price, in cents
    original = row.select_one(".discount_original_price")                             # only there during a sale
    base_price = parse_price(original.get_text()) if original else price
    discount = int(row.select_one("[data-discount]")["data-discount"]) if original else 0
    return price, base_price, discount


def parse_row(row):
    """One game row (an <a> tag) as a dict."""
    release = row.select_one(".search_released").get_text(strip=True)
    review = row.select_one(".search_review_summary")
    review_pct, review_count = parse_reviews(review["data-tooltip-html"] if review else None)
    price, base_price, discount = parse_prices(row)
    return {
        "appid": int(row["data-ds-appid"]),
        "name": row.select_one(".title").get_text(strip=True),
        "url": row["href"].split("?")[0],
        "release": release,
        "year": release_year(release),
        "price": price,                    # what you pay today (0 = free, None = not for sale)
        "base_price": base_price,          # the normal price, without the discount
        "discount_pct": discount,
        "review_pct": review_pct,          # % of positive reviews
        "review_count": review_count,
        "tag_ids": json.loads(row.get("data-ds-tagids") or "[]"),     # the top player tags of the game
    }


def parse_rows(results_html):
    """All the games of a piece of search HTML, as dicts. Bundles (several app ids: "12,34") are skipped."""
    soup = BeautifulSoup(results_html, "lxml")
    rows = soup.select("a.search_result_row")
    return [parse_row(row) for row in rows if row.get("data-ds-appid", "").isdigit()]


def params_from_url(url):
    """The filters of the URL captured in Chrome, without its paging part (we do our own paging).
    ".../search/results/?start=50&count=50&tags=1695&infinite=1" -> {"tags": "1695"}"""
    params = dict(parse_qsl(urlsplit(url).query))
    for paging in ("start", "count", "infinite", "force_infinite", "snr"):
        params.pop(paging, None)
    return params


def crawl(client, params):
    """Call the hidden URL page after page, 100 games each time, until Steam has no more.
    Returns (the games, the total Steam announces)."""
    games, start, total = {}, 0, None
    while total is None or start < total:
        paging = {"infinite": 1, "start": start, "count": PAGE_SIZE, "cc": COUNTRY, "l": LANGUAGE}
        data = client.get(SEARCH_URL, params={**params, **paging}).json()
        total = int(data["total_count"])
        rows = parse_rows(data["results_html"])
        if not rows:                               # nothing more (the announced total can be a little too high)
            break
        for game in rows:
            games[game["appid"]] = game            # a dict: a game seen twice is kept once
        start += PAGE_SIZE
        print(f"      {min(start, total):>6} / {total} rows read")
    return list(games.values()), total
