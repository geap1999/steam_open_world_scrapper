"""Step 5: the results in a SQLite database (output/steam.db). One file, no server, Python's own sqlite3.

Four tables:

    game       one row per game       appid (key), name, url, release, year, released, price, base_price,
                                      discount_pct, review_pct, review_count, score, rank,
                                      developers, recent_pct, recent_count      (the last 3: from the game page)
    tag        one row per tag        tag_id (key), name
    game_tag   which game has which tag (many to many)      appid -> game, tag_id -> tag
    crawl      one row: when the data was collected, and how many results Steam announced

Ask it a question in SQL:
    python -m steam.database "SELECT rank, name, score, price FROM game WHERE rank <= 10 ORDER BY rank"
"""
import sqlite3
import sys

import pandas as pd

from .settings import DATABASE

SCHEMA = """
DROP TABLE IF EXISTS game_tag;
DROP TABLE IF EXISTS tag;
DROP TABLE IF EXISTS game;
DROP TABLE IF EXISTS crawl;

CREATE TABLE crawl (
    collected_at  TEXT NOT NULL,       -- "2026-12-05T11:10+00:00"
    steam_total   INTEGER              -- how many results Steam announced
);
CREATE TABLE game (
    appid         INTEGER PRIMARY KEY, -- Steam's id of the game
    name          TEXT NOT NULL,
    url           TEXT,
    release       TEXT,                -- as Steam writes it: "9 Dec, 2020", "Coming soon" ...
    year          INTEGER,
    released      INTEGER,             -- 1 = already out when we collected the data
    price         REAL,                -- euros, today (0 = free, NULL = not for sale)
    base_price    REAL,                -- euros, without the discount
    discount_pct  INTEGER,
    review_pct    INTEGER,             -- % of positive reviews
    review_count  INTEGER,
    score         REAL,                -- SteamDB score, 0 to 100
    rank          INTEGER,             -- 1 = best score; only for the games with 500+ reviews
    developers    TEXT,                -- from the game page (NULL = page not read)
    recent_pct    INTEGER,             -- % of positive reviews in the last 30 days
    recent_count  INTEGER
);
CREATE TABLE tag (
    tag_id        INTEGER PRIMARY KEY,
    name          TEXT                 -- NULL = a tag we never saw the name of
);
CREATE TABLE game_tag (
    appid         INTEGER REFERENCES game,
    tag_id        INTEGER REFERENCES tag,
    PRIMARY KEY (appid, tag_id)
);
"""
GAME_COLUMNS = ["appid", "name", "url", "release", "year", "released", "price", "base_price", "discount_pct",
                "review_pct", "review_count", "score", "rank", "developers", "recent_pct", "recent_count"]


def save(games, tags, tag_names, crawl, path=DATABASE):
    """Write everything into the database. The tables are rebuilt at each run: the file always holds the
    last collection, and only that.
    games = one row per game; tags = (appid, tag_id) rows; tag_names = {tag_id: name}; crawl = when, total."""
    tag_table = pd.DataFrame({"tag_id": sorted(tags["tag_id"].unique())})
    tag_table["name"] = tag_table["tag_id"].map(tag_names)
    db = sqlite3.connect(path)
    with db:                                               # one transaction: everything is saved, or nothing
        db.executescript(SCHEMA)
        db.execute("INSERT INTO crawl VALUES (?, ?)", (crawl["collected_at"], crawl["steam_total"]))
        games[GAME_COLUMNS].to_sql("game", db, if_exists="append", index=False)
        tag_table.to_sql("tag", db, if_exists="append", index=False)
        tags[["appid", "tag_id"]].to_sql("game_tag", db, if_exists="append", index=False)
    db.close()


def load(path=DATABASE):
    """Read the database back: (games, tags, crawl).
    tags has one row per (game, tag) with the NAME of the tag: a JOIN of game_tag and tag."""
    db = sqlite3.connect(path)
    games = pd.read_sql("SELECT * FROM game", db)
    games["released"] = games["released"].astype(bool)
    tags = pd.read_sql("SELECT appid, tag_id, name AS tag FROM game_tag JOIN tag USING (tag_id)", db)
    collected_at, steam_total = db.execute("SELECT collected_at, steam_total FROM crawl").fetchone()
    db.close()
    return games, tags, {"collected_at": collected_at, "steam_total": steam_total}


if __name__ == "__main__":
    # python -m steam.database "a SQL question"    (without a question: how many rows in each table)
    question = sys.argv[1] if len(sys.argv) > 1 else """
        SELECT 'game' AS "table", COUNT(*) AS "rows" FROM game UNION ALL SELECT 'tag', COUNT(*) FROM tag
        UNION ALL SELECT 'game_tag', COUNT(*) FROM game_tag UNION ALL SELECT 'crawl', COUNT(*) FROM crawl"""
    print(pd.read_sql(question, sqlite3.connect(DATABASE)).to_string(index=False))
