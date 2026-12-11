"""Step 4 and the dashboard: the numbers a studio wants, computed with pandas. No request here.

Two tables are used everywhere:
    games    one row per game (price, reviews, release date ...)
    tags     one row per (game, tag): the columns appid and tag ("Survival", "Co-op" ...)

Three definitions:
    score         Steam shows "% of positive reviews", but 99% of 600 reviews says less than 93% of 400,000.
                  We use the formula of SteamDB (steamdb.info/blog/steamdb-rating): with few reviews the score
                  is pulled towards 50; the more reviews, the closer it stays to the real %.
    established   a game with 500+ reviews. Steam does not publish sales: the number of reviews is the public
                  sign that a game found its players.
    recent        released from 2020 to 2025: today's market, and every game had about a year to get reviews.
"""
import math

import pandas as pd

from .settings import MIN_REVIEWS

FIRST_YEAR, LAST_YEAR = 2020, 2025


def weighted_score(pct, reviews):
    """The SteamDB score, from 0 to 100. pct = % of positive reviews, reviews = how many reviews."""
    if pd.isna(pct) or reviews <= 0:
        return None
    average = pct / 100
    return round(100 * (average - (average - 0.5) * 2 ** (-math.log10(reviews + 1))), 2)


def add_scores(games, collected_at):
    """Add three columns to the games: score, rank (established games only, 1 = best) and released.
    released = Steam shows a full date ("9 Dec, 2020") that is not after the day we collected the data.
    "Coming soon" or "2027" are announcements, not releases."""
    games = games.copy()
    games["score"] = [weighted_score(pct, n) for pct, n in zip(games["review_pct"], games["review_count"])]
    is_established = games["review_count"] >= MIN_REVIEWS
    games["rank"] = games["score"].where(is_established).rank(ascending=False, method="min").astype("Int64")
    dates = pd.to_datetime(games["release"], format="%d %b, %Y", errors="coerce")
    games["released"] = dates <= pd.Timestamp(collected_at[:10])
    return games


def established(games):
    """The games with 500+ reviews: the competitors that count."""
    return games[games["review_count"] >= MIN_REVIEWS]


def recent(games):
    """The games released from 2020 to 2025."""
    return games[games["released"] & games["year"].between(FIRST_YEAR, LAST_YEAR)]


def market_size(games):
    """The headline numbers of the market."""
    recent_games = recent(games)
    return {
        "listed": len(games),
        "released": int(games["released"].sum()),
        "announced": int((~games["released"]).sum()),
        "recent": len(recent_games),
        "success": len(established(recent_games)) / len(recent_games),    # share of recent games with 500+ reviews
    }


def releases_per_year(games, first_year=2010):
    """How many open-world games came out each year: a Series {year: games}."""
    years = games.loc[games["released"] & (games["year"] >= first_year), "year"].astype(int)
    return years.value_counts().sort_index()


def niche_table(games, tags, min_games=100):
    """One row per niche (a tag with 100+ recent games):
        games     how many recent games have the tag            = the competition
        success   the share of them with 500+ reviews           = the chance to be noticed
        price     their median normal price
    """
    recent_games = recent(games).merge(tags, on="appid")
    recent_games["success"] = recent_games["review_count"] >= MIN_REVIEWS
    table = recent_games.groupby("tag").agg(
        games=("appid", "size"), success=("success", "mean"), price=("base_price", "median"))
    table = table[table["games"] >= min_games]
    return table.sort_values("success", ascending=False).reset_index()


def competitors(games, tags, niche=None):
    """The established games, best score first. With a niche: only the games that have this tag."""
    found = established(games)
    if niche:
        found = found[found["appid"].isin(tags.loc[tags["tag"] == niche, "appid"])]
    return found.sort_values("score", ascending=False)


def score_by_tag(games, tags, min_games=60):
    """The median score of the established games of each tag (tags with 60+ such games), lowest first.
    It shows which kinds of game players reward, and which ones they punish."""
    scored = established(games).merge(tags, on="appid")
    table = scored.groupby("tag")["score"].agg(["median", "count"])
    return table[table["count"] >= min_games].sort_values("median")


def sentiment_trend(games, min_recent=50):
    """Is a game liked more or less than before? trend = % positive of the last 30 days - % positive of all
    time. Only the games with 50+ reviews in the last 30 days (read on their page). Biggest fall first."""
    active = games[games["recent_count"] >= min_recent]
    return active.assign(trend=active["recent_pct"] - active["review_pct"]).sort_values("trend")
