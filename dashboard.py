"""The dashboard (Plotly Dash): a studio wants to make an open-world game. What does Steam tell it?

    python dashboard.py        then open http://127.0.0.1:8050      (with Docker: docker compose up)

It only reads the database written by main.py (output/steam.db): it never contacts Steam.
Three tabs, one question each:
    1. The market        how big is it, and in which niche does a new game still get noticed?   (analytics)
    2. The competitors   pick a niche: who is already there, how good, how expensive?           (competitor analytics)
    3. The sentiment     which kinds of game do players reward, who is rising or falling now?   (sentiment analysis)
"""
import os
import sys

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, dash_table, dcc, html

from steam import analysis, database
from steam.settings import DATABASE

# ----- the data: read once, when the dashboard starts -----
if not DATABASE.exists():
    sys.exit("No database yet. Run first: python main.py")
GAMES, TAGS, CRAWL = database.load()
SIZE = analysis.market_size(GAMES)                     # the headline numbers
NICHES = analysis.niche_table(GAMES, TAGS)             # one row per niche
TREND = analysis.sentiment_trend(GAMES)                # last 30 days vs all time
EVERY_GAME = "All open-world games"                    # the first choice of the niche menu

# ----- the look (dark theme; the rest is in assets/style.css) -----
SURFACE, GRID, INK, INK_2 = "#191919", "#303030", "#efefef", "#9c9c9c"
BLUE, RED = "#338ced", "#eb6263"                       # blue = good or neutral, red = bad
TAB = {"backgroundColor": "#0b0b0b", "color": INK_2, "border": "none", "padding": "12px 18px", "fontWeight": "600"}
TAB_SELECTED = {**TAB, "color": INK, "borderBottom": f"2px solid {BLUE}"}


# ==============================================================================
# Small building blocks
# ==============================================================================

def graph(fig, height, x_title, y_title=""):
    """Give a Plotly chart the look of the dashboard, name its axes, and return it ready to put on the page."""
    fig.update_layout(template="none", height=height, margin=dict(l=8, r=24, t=16, b=8), showlegend=False,
                      paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, font=dict(color=INK_2, size=12),
                      hoverlabel=dict(bgcolor="#262626", font=dict(color=INK)))
    fig.update_xaxes(title=x_title, gridcolor=GRID, linecolor=GRID, zeroline=False, automargin=True)
    fig.update_yaxes(title=y_title, gridcolor=GRID, linecolor=GRID, zeroline=False, automargin=True)
    return dcc.Graph(figure=fig, config={"displayModeBar": False})


def kpi(label, value, note):
    """A tile with one big number."""
    return html.Div(className="kpi", children=[
        html.Div(label, className="kpi-label"), html.Div(value, className="kpi-value"),
        html.Div(note, className="kpi-note")])


def card(title, subtitle, content):
    """A box with a title, one sentence that says how to read it, and a chart or a table."""
    return html.Div(className="card", children=[html.H2(title), html.P(subtitle, className="muted"), content])


def table(frame):
    """A sortable table made from a DataFrame: its column names are the headers."""
    cell = {"backgroundColor": SURFACE, "color": INK, "border": "none", "borderBottom": f"1px solid {GRID}",
            "fontFamily": "system-ui", "fontSize": "14px", "padding": "8px 10px", "textAlign": "left"}
    numbers = frame.select_dtypes("number").columns
    frame = frame.astype(object).where(frame.notna(), None)          # an empty cell, not "NaN"
    return dash_table.DataTable(
        data=frame.to_dict("records"), columns=[{"name": column, "id": column} for column in frame.columns],
        sort_action="native", page_size=12, style_as_list_view=True, style_cell=cell,
        style_header={**cell, "color": INK_2, "fontWeight": "600"},
        style_cell_conditional=[{"if": {"column_id": column}, "textAlign": "right"} for column in numbers])


# ==============================================================================
# Tab 1: the market
# ==============================================================================

def niche_chart():
    """One dot per niche. To the right = more competitors. Up = a better chance to be noticed.
    Only the 5 best chances and the biggest niche get their name on the chart (hover for the others)."""
    named = pd.concat([NICHES.nlargest(5, "success"), NICHES.nlargest(1, "games")])["tag"]
    fig = go.Figure(go.Scatter(
        x=NICHES["games"], y=NICHES["success"] * 100, mode="markers+text",
        marker=dict(size=11, color=BLUE, line=dict(width=2, color=SURFACE)),
        text=NICHES["tag"].where(NICHES["tag"].isin(named), ""), textposition="middle right",
        textfont=dict(color=INK), hovertext=NICHES["tag"],
        hovertemplate="<b>%{hovertext}</b><br>%{x} games released 2020–2025<br>%{y:.0f}% have 500+ reviews"
                      "<extra></extra>"))
    fig.add_hline(y=SIZE["success"] * 100, line=dict(color="#474747", width=1))      # all open-world games
    # a log axis counts in powers of 10: 1.95 to 3.6 = from about 90 to 4,000 games
    fig.update_xaxes(type="log", range=[1.95, 3.6], tickvals=[100, 200, 500, 1000, 2000])
    fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    return graph(fig, 520, "Competition: games released in the niche, 2020–2025 (log scale)",
                 "Chance to be noticed: % with 500+ reviews")


def releases_chart():
    """Bars: how many open-world games came out each year."""
    yearly = analysis.releases_per_year(GAMES)
    fig = go.Figure(go.Bar(x=yearly.index, y=yearly.values, marker=dict(color=BLUE),
                           hovertemplate="<b>%{x}</b><br>%{y:,} games released<extra></extra>"))
    return graph(fig, 520, "Release year", "Open-world games released")


def niche_rows():
    """The niche table, with readable column names."""
    return pd.DataFrame({
        "Niche": NICHES["tag"],
        "Games 2020–25": NICHES["games"],
        "With 500+ reviews (%)": (NICHES["success"] * 100).round(),
        "Median price (€)": NICHES["price"].round(2),
    })


def market_tab():
    """What is on the first tab."""
    return html.Div([
        html.Section(className="grid-2", children=[
            card("Which niche?", "Each dot is a niche (a player tag). To the right: more competitors. Up: a bigger "
                 f"share of its games got 500+ reviews. The line is the average of all open-world games "
                 f"({SIZE['success']:.0%}).", niche_chart()),
            card("The open-world boom", f"Games released per year. {SIZE['announced']:,} more are announced.",
                 releases_chart()),
        ]),
        card("Every niche", "Tags with 100+ games released 2020–2025. Click a column title to sort.",
             table(niche_rows())),
    ])


# ==============================================================================
# Tab 2: the competitors (the only part that reacts to a choice of the user)
# ==============================================================================

def competitor_chart(found):
    """One dot per competitor: its price today and its score. The 5 most reviewed games get their name."""
    found = found[found["price"].notna()]
    named = found.nlargest(5, "review_count")["name"]
    fig = go.Figure(go.Scatter(
        x=found["price"], y=found["score"], mode="markers+text",
        marker=dict(size=8, color=BLUE, opacity=0.6, line=dict(width=1, color=SURFACE)),
        text=found["name"].where(found["name"].isin(named), ""), textposition="top center",
        textfont=dict(color=INK), hovertext=found["name"], customdata=found["review_count"],
        hovertemplate="<b>%{hovertext}</b><br>score %{y:.1f} · %{x:.2f} € · %{customdata:,} reviews"
                      "<extra></extra>"))
    return graph(fig, 480, "Price today (€)", "Score")


def competitor_rows(found):
    """The competitors as a table, best score first."""
    trend = TREND.set_index("appid")["trend"]
    return pd.DataFrame({
        "Rank": found["rank"].astype(int),
        "Game": found["name"],
        "Studio": found["developers"],
        "Reviews": found["review_count"],
        "Score": found["score"].round(1),
        "Price (€)": found["price"],
        "Year": found["year"],
        "Last 30 days vs all time (pts)": found["appid"].map(trend),
    })


def competitors_tab():
    """What is on the second tab: a menu, then three empty places that show_competitors fills."""
    menu = dcc.Dropdown(id="niche", options=[EVERY_GAME] + sorted(NICHES["tag"]), value="Survival",
                        clearable=False)
    return html.Div([
        html.Section(className="filters", children=[html.Label("The niche of your game"), menu]),
        html.Section(id="competitor-kpis", className="kpis"),
        card("Price and score of the competitors", "Each dot is an established game (500+ reviews) of the niche.",
             html.Div(id="competitor-chart")),
        card("The competitors, best score first", "Rank = the rank among all established open-world games. "
             "The last column compares the reviews of the last 30 days with all the reviews (when there are "
             "50+ recent reviews).", html.Div(id="competitor-table")),
    ])


# ==============================================================================
# Tab 3: the sentiment
# ==============================================================================

def reward_chart():
    """The 10 tags with the lowest median score (red) and the 10 with the highest (blue)."""
    by_tag = analysis.score_by_tag(GAMES, TAGS)
    shown = pd.concat([by_tag.head(10), by_tag.tail(10)])
    fig = go.Figure(go.Scatter(
        x=shown["median"], y=shown.index, mode="markers", customdata=shown["count"],
        marker=dict(size=11, color=[RED] * 10 + [BLUE] * 10),
        hovertemplate="<b>%{y}</b><br>median score %{x:.1f}<br>%{customdata} established games<extra></extra>"))
    fig.add_vline(x=analysis.established(GAMES)["score"].median(), line=dict(color="#474747", width=1))
    return graph(fig, 600, "Median score of the established games with this tag")


def trend_chart():
    """Bars: the 10 games that fell the most (red) and the 10 that rose the most (blue)."""
    shown = pd.concat([TREND.head(10), TREND.tail(10)])
    fig = go.Figure(go.Bar(
        x=shown["trend"], y=shown["name"].str.slice(0, 34), orientation="h",
        marker=dict(color=[RED] * 10 + [BLUE] * 10), customdata=shown[["review_pct", "recent_pct"]],
        hovertemplate="<b>%{y}</b><br>all time: %{customdata[0]:.0f}% positive<br>last 30 days: "
                      "%{customdata[1]:.0f}%<extra></extra>"))
    return graph(fig, 600, "Last 30 days minus all time (points of % positive)")


def sentiment_tab():
    """What is on the third tab."""
    rising, falling = (TREND["trend"] >= 5).sum(), (TREND["trend"] <= -5).sum()
    return html.Section(className="grid-even", children=[
        card("What players reward, what they punish", "A Steam review is a thumbs up or a thumbs down: the % of "
             "positive reviews IS the sentiment. The line is the median of all established games.", reward_chart()),
        card("Rising and falling now", f"Reviews of the last 30 days compared with all time, for {len(TREND)} "
             f"games: {rising} are rising and {falling} are falling by 5+ points.", trend_chart()),
    ])


# ==============================================================================
# The page
# ==============================================================================

app = Dash(__name__, title="Open-world games on Steam")
app.layout = html.Div(className="page", children=[
    html.H1("Making an open-world game? What Steam tells a studio"),
    html.P(className="muted", children=(
        f"{SIZE['listed']:,} games with the tag “Open World” on the Steam store, collected "
        f"{CRAWL['collected_at'][:10]} with Selenium + requests + BeautifulSoup, stored in SQLite. "
        "Score = SteamDB rating of the reviews. Established = 500+ reviews (Steam publishes no sales).")),
    html.Section(className="kpis", children=[
        kpi("Open-world games listed", f"{SIZE['listed']:,}", f"{SIZE['released']:,} already released"),
        kpi("Announced, not out yet", f"{SIZE['announced']:,}", "the competition to come"),
        kpi("Got 500+ reviews", f"{SIZE['success']:.0%}", f"of the {SIZE['recent']:,} released 2020–2025"),
        kpi("Established games", f"{len(analysis.established(GAMES)):,}", "500+ reviews: the competitors"),
    ]),
    dcc.Tabs(className="tabs", children=[
        dcc.Tab(label="1 · The market", style=TAB, selected_style=TAB_SELECTED, children=market_tab()),
        dcc.Tab(label="2 · The competitors", style=TAB, selected_style=TAB_SELECTED, children=competitors_tab()),
        dcc.Tab(label="3 · The sentiment", style=TAB, selected_style=TAB_SELECTED, children=sentiment_tab()),
    ]),
    html.Footer("Public Steam store pages, robots.txt respected, one request every 4 seconds. ESILV project.",
                className="muted"),
])


@app.callback(Output("competitor-kpis", "children"), Output("competitor-chart", "children"),
              Output("competitor-table", "children"), Input("niche", "value"))
def show_competitors(niche):
    """Runs each time a niche is chosen in the menu: fills the tiles, the chart and the table of tab 2."""
    if niche == EVERY_GAME:
        found, chance = analysis.competitors(GAMES, TAGS), SIZE["success"]
    else:
        found = analysis.competitors(GAMES, TAGS, niche)
        chance = NICHES.set_index("tag")["success"][niche]
    tiles = [
        kpi("Established competitors", f"{len(found):,}", "games with 500+ reviews"),
        kpi("Their median price", f"{found['price'].median():.2f} €", "today, discounts included"),
        kpi("Their median score", f"{found['score'].median():.1f}", f"the best: {found['name'].iloc[0]}"),
        kpi("Chance to be noticed", f"{chance:.0%}", "of its 2020–2025 games got 500+ reviews"),
    ]
    return tiles, competitor_chart(found), table(competitor_rows(found))


if __name__ == "__main__":
    # in Docker the container sets HOST=0.0.0.0, so that the page can be opened from outside the container
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8050")))
