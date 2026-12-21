"""Build a 3-Season Ranking page for the College Ratings site (RonPom).

Reads data/ratings_2024_25.csv (final), data/ratings_2025_26.csv
(final) and data/ratings_2026_27.csv (in progress) and writes
3season.html at the repo root.

No averages anywhere. Each row is one team in one season, ranked
by Net (AdjO minus AdjD, per 100 possessions, our model, not
KenPom's):

  * Headline: Best single seasons, completed seasons only
    (2024-25 final and 2025-26 final), top 25 by Net.
  * 2026-27 so far: top 10, clearly labeled Provisional.
  * Per-season top 10s: one short table per season, so each year
    stands on its own.

Why 2026-27 is not in the headline table: the current season is
only 3-10 games per team (most teams 5-9), early-season Nets are inflated by
blowouts, and Illinois at 42.9 after 8 games would falsely top
Duke's 37.7 final from 2024-25. The page says that plainly.

Static HTML, vanilla CSS reused from build_page.py, stdlib only.
No network.
"""

import csv
import re
import unicodedata
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

SEASONS = [
    ("2024_25", "2024-25", "final"),
    ("2025_26", "2025-26", "final"),
    ("2026_27", "2026-27", "in progress"),
]


def team_slug(name):
    norm = unicodedata.normalize("NFKD", name)
    ascii_name = norm.encode("ascii", "ignore").decode("ascii")
    s = ascii_name.lower().replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def load_site_css():
    try:
        src = (HERE / "build_page.py").read_text()
        start = src.index('CSS = """') + len('CSS = """')
        end = src.index('"""', start)
        return src[start:end]
    except (OSError, ValueError):
        return ("body { font-family: sans-serif; max-width: 960px; "
                "margin: 0 auto; padding: 24px 16px 64px; "
                "line-height: 1.5; }")


def load_ratings(season_key):
    """Return list of dicts sorted by Net desc, with season label."""
    label = dict((k, v) for k, v, _ in SEASONS)[season_key]
    out = []
    with open(DATA / f"ratings_{season_key}.csv", newline="") as f:
        for r in csv.DictReader(f):
            out.append({
                "season": label,
                "team": r["team"],
                "net": float(r["net"]),
                "rank": int(r["rank"]),
                "adj_o": float(r["adj_o"]),
                "adj_d": float(r["adj_d"]),
                "gp": int(r["gp"]),
            })
    out.sort(key=lambda s: -s["net"])
    return out


def load_datestamp():
    """Reuse the index's own datestamp so this page never claims a
    newer through-date than the ratings it is built from."""
    try:
        m = re.search(r"Ratings through ([^,<]+ games)",
                      (HERE / "index.html").read_text())
        if m:
            return m.group(1)
    except OSError:
        pass
    return "Nov 26 games"


def fmt(v):
    return f"{v:.1f}"


def team_cell(team, team_pages):
    slug = team_slug(team)
    if slug in team_pages:
        return (f'<a href="teams/{escape(slug)}.html">'
                f"{escape(team)}</a>")
    return escape(team)


def build_table(rows, title, subtitle, team_pages, show_season=True,
                title_html=None):
    """title is plain text and escaped; title_html, when given, is a
    trusted fragment (e.g. a title plus a Provisional pill span)
    inserted unescaped. Never pass user or data text as title_html."""
    title_cell = title_html if title_html is not None else escape(title)
    lines = [f"<h3>{title_cell}</h3>", f"<p>{subtitle}</p>",
             '<div class="table-scroll"><table>',
             "<thead><tr><th>#</th>"]
    if show_season:
        lines.append("<th>Season</th>")
    lines.append("<th>Team</th><th>Net</th><th>Rank in season</th>"
                 "<th>AdjO</th><th>AdjD</th></tr></thead><tbody>")
    for i, row in enumerate(rows, 1):
        cells = [f"<td>{i}</td>"]
        if show_season:
            cells.append(f"<td>{escape(row['season'])}</td>")
        cells.append(f"<td>{team_cell(row['team'], team_pages)}</td>")
        cells.append(f"<td><strong>{fmt(row['net'])}</strong></td>")
        cells.append(f"<td>#{row['rank']}</td>")
        cells.append(f"<td>{fmt(row['adj_o'])}</td>")
        cells.append(f"<td>{fmt(row['adj_d'])}</td>")
        lines.append("<tr>" + "".join(cells) + "</tr>")
    lines.append("</tbody></table></div>")
    return "\n".join(lines)


def main():
    by_season = {key: load_ratings(key) for key, _, _ in SEASONS}
    team_pages = {p.stem for p in (HERE / "teams").glob("*.html")}

    completed = by_season["2024_25"] + by_season["2025_26"]
    completed.sort(key=lambda s: -s["net"])
    headline = completed[:25]

    current = by_season["2026_27"][:10]

    gps = sorted(s["gp"] for s in by_season["2026_27"])
    gp_min, gp_max = gps[0], gps[-1]

    def _pct(sorted_vals, q):
        pos = (len(sorted_vals) - 1) * q
        return sorted_vals[int(pos)]
    gp_lo, gp_hi = _pct(gps, 0.05), _pct(gps, 0.95)

    print("headline top 5:")
    for r in headline[:5]:
        print(f"  {r['season']} {r['team']}: {r['net']:.1f} (#{r['rank']})")
    print(f"2026-27 so far top 3:")
    for r in current[:3]:
        print(f"  {r['team']}: {r['net']:.1f} (#{r['rank']})")
    print(f"2026-27 GP range (5th-95th pct): {gp_lo}-{gp_hi}")

    datestamp = load_datestamp()
    css = load_site_css()

    ill = by_season["2026_27"][0]
    duke_final = next(s for s in completed
                      if s["team"] == "Duke Blue Devils"
                      and s["season"] == "2024-25")

    headline_table = build_table(
        headline,
        "Best single seasons, completed seasons only",
        "Each row is one team in one season, ranked by Net. "
        "2024-25 and 2025-26 finals only, top 25. Net is AdjO minus "
        "AdjD, per 100 possessions, our model, not KenPom's numbers.",
        team_pages)
    current_table = build_table(
        current,
        "2026-27 so far",
        f"Top 10 so far this season, ranked by Net. "
        f"{gp_min}-{gp_max} games per team (most teams "
        f"{gp_lo}-{gp_hi}), so this will move a lot.",
        team_pages,
        title_html="2026-27 so far "
                   "<span class=\"prov-tag\">Provisional</span>")
    per_season = []
    for key, label, status in SEASONS:
        tag = (" <span class=\"prov-tag\">Provisional</span>"
               if status == "in progress" else "")
        per_season.append(build_table(
            by_season[key][:10],
            f"{label} top 10",
            f"Top 10 of {label}"
            + (" (final)." if status == "final"
               else " so far (provisional)."),
            team_pages, show_season=False,
            title_html=f"{label} top 10{tag}" if tag else None))

    html = HTML_TEMPLATE.replace("__SITE_CSS__", css)
    html = html.replace("__DATESTAMP__", escape(datestamp))
    html = html.replace("__ILL_NET__", f"{ill['net']:.1f}")
    html = html.replace("__ILL_TEAM__", escape(ill["team"]))
    html = html.replace("__ILL_GP__", str(ill["gp"]))
    html = html.replace("__DUKE_NET__", f"{duke_final['net']:.1f}")
    html = html.replace("__GP_LO__", str(gp_lo))
    html = html.replace("__GP_HI__", str(gp_hi))
    html = html.replace("__GP_MIN__", str(gp_min))
    html = html.replace("__GP_MAX__", str(gp_max))
    html = html.replace("__HEADLINE__", headline_table)
    html = html.replace("__CURRENT__", current_table)
    html = html.replace("__PER_SEASON__", "\n".join(per_season))
    (HERE / "3season.html").write_text(html)
    print(f"wrote 3season.html, {(HERE / '3season.html').stat().st_size} bytes")


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>3-Season Ranking | College Ratings</title>
<style>
__SITE_CSS__
</style>
</head>
<body>
<h1>College Ratings</h1>
<nav class="topnav">
<a href="index.html">Home</a>
<a href="ratings.html">Ratings</a>
<a href="players.html">Players</a>
<a href="predictions.html">Predictions</a>
<a href="distributions.html">Distributions</a>
<a href="3season.html">3-Season</a>
<a href="history.html">History</a>
<a href="how-to-read.html">How to read</a>
</nav>

<h2>Best single seasons of the past 3 years</h2>
<p class="datestamp">2026-27 ratings through __DATESTAMP__</p>
<p class="lede">The best single seasons of the past 3 years, ranked by Net. One team in one season per row.</p>

__HEADLINE__

__CURRENT__

__PER_SEASON__

<div class="site-notes"><details><summary>Notes</summary>
<p>Each row is one team in one season, ranked by Net. No averages:
a great year stands on its own, so Duke 2024-25 can sit next to
Michigan 2025-26. Net is AdjO minus AdjD, per 100 possessions, our
model, not KenPom's numbers. Click a team name for that team's own
page.</p>

<p class="warn"><strong>Why 2026-27 is not in the headline table.</strong>
The current season is only __GP_MIN__-__GP_MAX__ games per team so far
(most teams __GP_LO__-__GP_HI__),
and early-season Nets are inflated by blowouts. __ILL_TEAM__ sits at
__ILL_NET__ after just __ILL_GP__ games, which would falsely top Duke's
__DUKE_NET__ final from 2024-25. The current season gets its own
provisional table below instead.</p>
</details></div>
<footer><p>Disclaimer: This site is for informational and entertainment purposes only. Nothing here is financial, investment, or betting advice, or a recommendation to place any wager. Predictions are statistical estimates, have no proven edge, and can be wrong. You are solely responsible for your own decisions. If you choose to bet, do so responsibly, only where legal, and never with money you cannot afford to lose.</p></footer>
</body>
</html>
"""


if __name__ == "__main__":
    main()
