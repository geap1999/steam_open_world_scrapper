"""Tests WITHOUT internet: the parsers, the politeness and the analysis, on real Steam pages saved in samples/.

    python check.py        ✅ = right, ❌ = wrong (the message says what)

If Steam changes its HTML one day: save a new sample, run this file, and it says which parser broke.
"""
import json
import tempfile
from pathlib import Path

import pandas as pd

from steam import analysis, browser, database, robots, search
from steam.game_page import parse_game_page
from steam.polite import NotAllowed, PoliteClient
from steam.settings import SAMPLES

ROBOTS = (SAMPLES / "robots.txt").read_text()
ROWS = search.parse_rows(json.loads((SAMPLES / "search_results_page1.json").read_text())["results_html"])
GAMES = pd.DataFrame(ROWS).drop(columns="tag_ids")


class FakeSession:
    """Stands for requests in the tests: it gives prepared answers (their status codes) and counts the requests."""
    def __init__(self, statuses=()):
        """statuses = the status codes to answer, in order: [429, 200] ..."""
        self.headers, self.statuses, self.sent = {}, list(statuses), 0

    def get(self, url, **options):
        """Like requests.get: count the request, and answer with the next status code."""
        self.sent += 1
        answer = type("Answer", (), {})()
        answer.status_code = self.statuses.pop(0)
        return answer


def same(got, expected):
    """Stop the test with a clear message when two values differ."""
    assert got == expected, f"got {got!r}, expected {expected!r}"


def test_robots_allows_what_we_open():
    """Every kind of URL the project opens is allowed by Steam's robots.txt."""
    for url in ["https://store.steampowered.com/?l=english&cc=fr",
                "https://store.steampowered.com/search/?term=open world",
                "https://store.steampowered.com/search/results/?tags=1695&category1=998&infinite=1&start=100",
                "https://store.steampowered.com/app/1174180/?cc=fr&l=english"]:
        assert robots.allowed(ROBOTS, url), url


def test_robots_refuses_disallowed_pages():
    """Steam's Disallow lines are respected."""
    assert not robots.allowed(ROBOTS, "https://store.steampowered.com/widget/1174180/")
    assert not robots.allowed(ROBOTS, "https://store.steampowered.com/account/emailoptout/?a=1&token=abc")


def test_client_sends_nothing_when_not_allowed():
    """The polite client refuses a disallowed URL BEFORE sending anything."""
    session = FakeSession()
    client = PoliteClient(robots_text=ROBOTS, session=session, sleep=lambda seconds: None)
    try:
        client.get("https://store.steampowered.com/widget/1/")
        raise AssertionError("the request was not refused")
    except NotAllowed:
        same(session.sent, 0)


def test_client_waits_after_a_429():
    """After a 429 the client waits 2 minutes, then 4, before trying again."""
    pauses = []
    client = PoliteClient(robots_text=ROBOTS, session=FakeSession([429, 429, 200]), sleep=pauses.append)
    same(client.get("https://store.steampowered.com/search/results/").status_code, 200)
    same(pauses, [4, 124, 244])                   # the normal pause, then 2 min + pause, then 4 min + pause


def test_search_rows():
    """The search sample: 100 games; Cyberpunk 2077 is on sale; free games cost 0."""
    same(len(ROWS), 100)
    game = next(row for row in ROWS if row["appid"] == 1091500)
    same(game["name"], "Cyberpunk 2077")
    same(game["url"], "https://store.steampowered.com/app/1091500/Cyberpunk_2077/")
    same((game["price"], game["base_price"], game["discount_pct"]), (17.99, 59.99, 70))
    same((game["review_pct"], game["review_count"], game["year"]), (89, 406622, 2020))
    assert 1695 in game["tag_ids"], "the Open World tag is missing"
    same(len([row for row in ROWS if row["price"] == 0]), 12)


def test_search_url_filters():
    """The filters of the URL seen in Chrome are kept, its paging is dropped."""
    url = "https://store.steampowered.com/search/results/?start=50&count=50&sort_by=Name_ASC&tags=1695&infinite=1"
    same(search.params_from_url(url), {"sort_by": "Name_ASC", "tags": "1695"})


def test_crawl_pages():
    """The crawl asks page after page (start = 0, 100 ...) and stops when Steam sends no more rows."""
    first_page = json.loads((SAMPLES / "search_results_page1.json").read_text())
    starts = []

    class FakeClient:
        """Stands for the polite client: the saved first page, then an empty page."""
        def get(self, url, params):
            """Note which page is asked (start), and answer like Steam does."""
            starts.append(params["start"])
            answer = type("Answer", (), {})()
            answer.json = lambda: first_page if params["start"] == 0 else {"results_html": "", "total_count": 14267}
            return answer

    games, total = search.crawl(FakeClient(), {"tags": "1695"})
    same((len(games), total, starts), (100, 14267, [0, 100]))


def test_network_log():
    """The hidden URL is found in Chrome's network log."""
    def entry(method, url):
        """One line of the network log, written the way Chrome writes it."""
        return {"message": json.dumps({"message": {"method": method, "params": {"request": {"url": url}}}})}
    driver = type("Driver", (), {})()
    driver.get_log = lambda name: [entry("Network.requestWillBeSent", "https://x/search/results/?tags=1695"),
                                   entry("Network.requestWillBeSent", "https://x/picture.jpg"),
                                   entry("Network.responseReceived", "https://x/search/results/?tags=1695")]
    same(browser.requested_urls(driver, "/search/results"), ["https://x/search/results/?tags=1695"])


def test_game_page():
    """A game page (Red Dead Redemption 2): the studio, the recent reviews, the names of the tags."""
    page = parse_game_page((SAMPLES / "app_1174180.html").read_text())
    same(page["developers"], "Rockstar Games")
    same((page["recent_pct"], page["recent_count"]), (96, 28321))
    same(page["tag_names"][1695], "Open World")


def test_age_check_page():
    """An age check page is not a game page: we get None, and we never go past it."""
    same(parse_game_page((SAMPLES / "agecheck_420290.html").read_text()), None)


def test_score():
    """The score: many reviews beat a few very good ones; a game without reviews has no score."""
    same(analysis.weighted_score(99, 600), 91.86)
    same(analysis.weighted_score(93, 400000), 92.11)
    same(analysis.weighted_score(None, 0), None)


def test_rank_and_released():
    """Only the games with 500+ reviews get a rank; "Coming soon" is not a release."""
    games = pd.DataFrame({"appid": [1, 2, 3], "release": ["9 Dec, 2020", "1 Jan, 2021", "Coming soon"],
                          "review_pct": [80, 95, None], "review_count": [1000, 5000, 0]})
    games = analysis.add_scores(games, "2026-12-05T11:10+00:00")
    same(games["rank"].tolist(), [2, 1, pd.NA])
    same(games["released"].tolist(), [True, True, False])


def test_niche_table():
    """A niche: how many recent games, and the share of them with 500+ reviews."""
    games = pd.DataFrame({"appid": [1, 2, 3], "release": ["9 Dec, 2020", "1 Jan, 2021", "5 May, 2022"],
                          "year": [2020, 2021, 2022], "review_pct": [80, 95, 70], "review_count": [1000, 5000, 20],
                          "base_price": [10.0, 20.0, 30.0]})
    games = analysis.add_scores(games, "2026-12-05T11:10+00:00")
    tags = pd.DataFrame({"appid": [1, 2, 3, 3], "tag": ["Survival", "Survival", "Survival", "Co-op"]})
    niche = analysis.niche_table(games, tags, min_games=3).iloc[0]
    same((niche["tag"], niche["games"], round(niche["success"], 2), niche["price"]), ("Survival", 3, 0.67, 20.0))


def test_database():
    """What is saved in SQLite comes back the same: the games, their tags with their names, the crawl."""
    games = analysis.add_scores(GAMES.assign(developers=None, recent_pct=None, recent_count=None), "2026-12-05")
    tags = pd.DataFrame({"appid": [1091500, 1091500], "tag_id": [122, 4182]})
    crawl = {"collected_at": "2026-12-05T11:10+00:00", "steam_total": 14267}
    with tempfile.TemporaryDirectory() as folder:
        database.save(games, tags, {122: "RPG"}, crawl, path=Path(folder) / "test.db")
        saved_games, saved_tags, saved_crawl = database.load(path=Path(folder) / "test.db")
    same(saved_crawl, crawl)
    same(len(saved_games), 100)
    cyberpunk = saved_games[saved_games["appid"] == 1091500].iloc[0]
    same((cyberpunk["name"], cyberpunk["price"], cyberpunk["score"]), ("Cyberpunk 2077", 17.99, 88.2))
    same(len(saved_tags), 2)
    same(saved_tags["tag"].dropna().tolist(), ["RPG"])            # tag 4182 has no name: we never saw it


if __name__ == "__main__":
    tests = [test for name, test in list(globals().items()) if name.startswith("test_")]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"✅ {test.__doc__}")
        except Exception as error:
            failed += 1
            print(f"❌ {test.__doc__}\n      {type(error).__name__}: {error}")
    print(f"\n{len(tests) - failed} / {len(tests)} passed")
    raise SystemExit(1 if failed else 0)
