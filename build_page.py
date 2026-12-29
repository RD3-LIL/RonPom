"""Build the College Ratings GitHub Pages site (index.html) from the CSVs.

Reads data/ratings_<season>.csv and data/players_<season>.csv, plus
W-L records and conference ids from data/games_<season>.json, and
writes a static index.html at the repo root. No network, no build
step, no dependencies beyond the standard library. Re-run after
regenerating the CSVs.

Format: a KenPom-style dense ratings table is the centerpiece of
each season section, all teams, rank / team / conference / W-L /
AdjO / AdjD / Net / AdjT / Luck / SOS / NCSOS, with click-to-sort
columns, a team
filter, and conference filter tabs. A sticky top nav links to
each season, the player leaders, the top players, and the
predictions. Clicking a team row expands that team's game log
and roster for the season; clicking a team name opens that
team's own page (teams/<slug>.html) with its ratings, game
logs, rosters, and upcoming games for every season it played
in. The players page lists every player with a profile,
sortable and filterable, below the player leaders. The look is our own
(plain typography, no KenPom branding, colors, logos, or text);
only the table shape and column set are in that spirit.

Where the columns come from:
- Conf: ESPN conference short names, read from the raw summary
  files on disk (header.competitions[0].groups). Conferences
  with no conference game in the data yet (the new Pac-12 in
  2026-27) fall back to a label derived from the ESPN slug
  (team.groups.slug, e.g. 'pac-12-conference' -> 'Pac-12').
- W-L: the record in the D1 games these ratings are built from,
  same filter as the solver (played, D1 vs D1, boxscore present).
  W+L equals GP for every team. Non-D1 games are excluded, and
  the table note says so.

Usage:
    python3 build_page.py
"""

import csv
import glob
import html
import json
import math
import re
import statistics
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from landing_range import format_landing_range
import live_page

HERE = Path(__file__).parent
DATA = HERE / "data"
RAW_SUMMARY = DATA / "raw" / "summary"
SEASONS = ["2024-25", "2025-26", "2026-27"]
# Display order: current season first, then the full seasons.
DISPLAY_SEASONS = ["2026-27", "2025-26", "2024-25"]
def _latest_predictions_csv():
    """Newest data/predictions_*.csv, by filename date.

    predict.py writes a dated file each run, so the page
    always shows the latest run without editing this file.
    """
    files = sorted(glob.glob(str(DATA / "predictions_*.csv")))
    return Path(files[-1]) if files else None


PREDICTIONS_CSV = _latest_predictions_csv()


def _latest_snapshot_rows(rows):
    """One row per game: the latest snapshot row for it.

    Dec 17, 2026: predict.py appends immutable intraday
    snapshots to the daily predictions file instead of
    overwriting it, so one game can appear once per
    snapshot. Every reader of a predictions file must go
    through this or games show up once per snapshot. Rows
    order by snapshot_at, file position breaks ties, and
    legacy rows with no stamp sort first, so any stamped
    snapshot beats them. Kept rows return in file order.
    """
    best = {}
    for i, r in enumerate(rows):
        key = (r.get("date", ""), r.get("home", ""),
               r.get("away", ""))
        rank = (r.get("snapshot_at") or "", i)
        if key not in best or rank > best[key][0]:
            best[key] = (rank, i, r)
    return [r for _, _, r in sorted(best.values(),
                                     key=lambda t: t[1])]
SCORES_CSV = DATA / "prediction_scores.csv"
CALIB_JSON = HERE / "comparisons" / "live_calibration.json"
REPO = "https://github.com/RD3-LIL/RonPom"

# Fallback for the prototype games file, copied from solver.py.
# Full-season games files carry conference ids, so this never
# triggers there; it exists so the D1 filter matches the solver
# exactly if a file without conference fields is ever used.
NON_D1 = {
    "Framingham State Rams", "Regent Regent Royals",
    "Virginia Lynchburg Dragons", "Concordia Chicago Cougars",
    "Erskine Flying Fleet", "Christendom Crusaders",
    "Central College Dutch", "Blue Mountain Christian Toppers",
    "Webster Gorloks", "Bob Jones Bruins",
    "Champion Christian Tigers", "Saint Mary of the Woods Pomeroys",
    "West Coast Baptist Eagles", "Grace University Lancers",
    "Salish Kootenai Bison",
}

# Bound the conference scan so a bad day in the raw files cannot
# make the build hang. Coverage of the current data completes
# in under 1,000 files; 4,000 is headroom, not a target.
CONF_SCAN_CAP = 4000


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def player_slug(name, athlete_id, team):
    """Player name -> stable URL slug for players/<slug>.html.

    Same formula as build_player_pages.player_slug (duplicated
    here so the two builders agree without importing each
    other: build_player_pages cannot import this module, it
    rebuilds the whole site on import). Name slug + athlete
    id + team slug.
    """
    norm = unicodedata.normalize("NFKD", name)
    ascii_name = norm.encode("ascii", "ignore").decode("ascii")
    s = ascii_name.lower().replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return f"{s}-{athlete_id}-{team_slug(team)}"


def _top25_teams():
    """Top 25 teams by Net from the 2026-27 ratings CSV.

    These are the teams with player profile pages (see
    build_player_pages.py). Re-derived from the CSV every
    run, so the link set follows the ratings.
    """
    rows = read_csv(DATA / "ratings_2026_27.csv")
    rows.sort(key=lambda r: float(r["net"]), reverse=True)
    return {r["team"] for r in rows[:25]}


TOP25_TEAMS = _top25_teams()


def _d1_teams():
    """Rated (D1) team names, from the 2026-27 ratings CSV.

    Player leader tables, the top-150, SHARP and the
    distributions are D1 only: the players CSV carries 3,157
    non-D1 players (38%), and without this filter a NAIA
    player on 2 games topped the ORtg leaders (Tim Ferguson
    III, Louisiana Christian, 160.0)."""
    return {r["team"] for r in read_csv(DATA / "ratings_2026_27.csv")}


D1_TEAMS = _d1_teams()

# Players who get a profile page even though their team is
# outside the top 25: the top-150 players by RPR, plus every
# player in the qualified top 25 by RPR (D1, min 5 games, 40%
# of team minutes). Without this, the site's RPR #1 (Dior
# Johnson, UCF, 11.62) had no profile while every Illinois
# roster player did, including 1-game players.
# build_player_pages.py uses the same rule; keep the two in
# sync. The qualified top 25 is currently a subset of the top
# 150, but it is named separately so a future top-25 player
# keeps both a page and a link even if the top-150 cut moves.
def _top150_json():
    """Qualified top-150 / top-25 players by RPR from the JSON
    (full-precision RPR), the same source and rule as
    build_player_pages.py. The CSV rounds RPR to 2 decimals,
    so sorting the CSV flips the boundary: Halaifonua 3.2887
    and Zorgvol 3.2932 both round to 3.29, and the CSV sort
    kept the wrong one. Returns (top150_keys, top25_keys,
    rpr_map) with keys (athlete_id str, team)."""
    import json as _json
    try:
        players = _json.loads(
            (DATA / "players_2026_27.json").read_text())["players"]
    except (OSError, ValueError, KeyError):
        return set(), set(), {}
    d1 = [p for p in players if p["team"] in D1_TEAMS]
    qualified = [p for p in d1
                 if (p.get("ratings") or {}).get("rpr") is not None
                 and p["totals"]["gp"] >= 2
                 and (p.get("ratings") or {}).get("min_pct") is not None
                 and (p.get("ratings") or {}).get("min_pct") >= 40]
    ordered = sorted(qualified,
                     key=lambda x: (x.get("ratings") or {}).get("rpr"),
                     reverse=True)
    top150 = ordered[:150]
    q25 = [p for p in qualified
           if p["totals"]["gp"] >= 5]
    top25 = sorted(q25, key=lambda x: (x.get("ratings") or {}).get("rpr"),
                   reverse=True)[:25]
    rpr_map = {(str(p["athlete_id"]), p["team"]):
               (p.get("ratings") or {}).get("rpr") for p in qualified}
    return ({(str(p["athlete_id"]), p["team"]) for p in top150},
            {(str(p["athlete_id"]), p["team"]) for p in top25},
            rpr_map)


TOP150_PROFILE_PLAYERS = set()


def _top150_profile_players():
    # Full-precision JSON ordering (see _top150_json): the CSV
    # rounds RPR to 2 decimals and flips the boundary.
    top150, top25, _ = _top150_json()
    return top150 | top25


TOP150_PROFILE_PLAYERS = _top150_profile_players()


def profile_slug(name, athlete_id, team):
    """players/<slug>.html for a player, or '' if the player
    has no profile page (their team is not in the top 25 and
    they are not in the top 150 by RPR or the qualified top 25
    by RPR)."""
    if team not in TOP25_TEAMS and (athlete_id, team) not in TOP150_PROFILE_PLAYERS:
        return ""
    return player_slug(name, athlete_id, team)


def _cap20_sensitivity():
    """Cap-20 sensitivity from data/cap20_2026_27.json, if present.

    Written by write_ratings.py on the 2026-27 run. Returns
    None when the file is missing (older build), so the page
    degrades to a text note instead of showing stale numbers."""
    path = DATA / "cap20_2026_27.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _edge_significance(rate, n):
    """z / one-sided p vs the 52.4% breakeven, 95% CI."""
    if not n or rate is None:
        return None
    se = math.sqrt(0.524 * (1 - 0.524) / n)
    z = (rate - 0.524) / se
    p = 0.5 * (1 - math.erf(z / math.sqrt(2)))
    se_rate = math.sqrt(rate * (1 - rate) / n)
    return {"z": z, "p": p, "ci_low": rate - 1.96 * se_rate,
            "ci_high": rate + 1.96 * se_rate}


def is_d1_game(g):
    """Same D1 filter as solver.is_d1_game."""
    if "home_conf_id" in g or "away_conf_id" in g:
        return (g.get("home_conf_id") is not None
                and g.get("away_conf_id") is not None)
    return g["home"] not in NON_D1 and g["away"] not in NON_D1


def slug_label(slug):
    """ESPN conference slug -> short label.

    'pac-12-conference' -> 'Pac-12', 'patriot-league' ->
    'Patriot', 'conference-usa' -> 'CUSA'. Only used when a
    conference has no conference game in the raw summaries yet,
    so no display name is on disk.
    """
    if slug == "conference-usa":
        return "CUSA"
    for suffix in ("-conference", "-league"):
        if slug.endswith(suffix):
            slug = slug[: -len(suffix)]
            break
    # Title-case each word, but keep a numeric token attached
    # to the previous word with a hyphen: 'pac-12', not 'Pac 12'.
    parts = []
    for token in slug.split("-"):
        word = token.title()
        if token.isdigit() and parts:
            parts[-1] = parts[-1] + "-" + word
        else:
            parts.append(word)
    label = " ".join(parts)
    return (label.replace(" Usa", " USA").replace(" Acc", " ACC")
            .replace(" Sec", " SEC"))


def team_slug(name):
    """Team name -> stable URL slug for teams/<slug>.html.

    Lowercase, accents stripped (Jose, not Jos), apostrophes
    dropped, every other non-alphanumeric run becomes one
    hyphen. All 366 rated teams map to unique slugs; the
    builder fails loudly on a collision rather than letting
    one team's page overwrite another's.
    """
    norm = unicodedata.normalize("NFKD", name)
    ascii_name = norm.encode("ascii", "ignore").decode("ascii")
    s = ascii_name.lower().replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def conf_map(needed_ids):
    """conf id -> short label, from raw ESPN summaries on disk.

    Primary source is competitions[0].groups (id, shortName) on
    conference games. Scans newest summaries first and stops
    once every needed id has a name, or when no new name has
    appeared in 1,500 files (the remaining ids have no
    conference game in the data, e.g. the new Pac-12 in
    2026-27, and fall back to their slug label). Slugs alone
    must not satisfy the stop condition: they are collected
    from every game, so they would end the scan before the
    names had a chance to accumulate. Returns (map, unmapped
    ids). Unmapped ids get a blank Conf cell rather than a
    guessed label.
    """
    names = {}
    slugs = {}
    files = sorted(glob.glob(str(RAW_SUMMARY / "*.json")), reverse=True)
    last_new = -1
    for i, path in enumerate(files[:CONF_SCAN_CAP]):
        try:
            with open(path) as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        comp = (d.get("header", {}).get("competitions") or [{}])[0]
        groups = comp.get("groups")
        if groups and groups.get("id") and groups["id"] not in names:
            names[groups["id"]] = (groups.get("shortName")
                                   or groups.get("name"))
            last_new = i
        for c in comp.get("competitors", []):
            tg = (c.get("team") or {}).get("groups") or {}
            if tg.get("id") and tg.get("slug"):
                slugs.setdefault(tg["id"], tg["slug"])
        if needed_ids <= set(names):
            break
        if last_new >= 0 and i - last_new > 1500:
            break
    out = {}
    for cid in needed_ids:
        if cid in names:
            out[cid] = names[cid]
        elif cid in slugs:
            out[cid] = slug_label(slugs[cid])
    unmapped = sorted(needed_ids - set(out))
    return out, unmapped


def season_games(season):
    path = DATA / f"games_{season.replace('-', '_')}.json"
    return json.loads(path.read_text())


def season_records(season):
    """(W-L records, team -> conf id) for one season.

    Records use the solver's game set exactly (played, D1 vs D1,
    boxscore present), so W+L equals the GP in the ratings CSV.
    Conference ids are read from every game, including games
    against non-D1 opponents, since a team's conference does
    not depend on the opponent. Games played after the date the
    ratings were solved through do not count (see
    _rated_cutoff): the games file can run a day fresher than
    the ratings, and counting the extra day would make W-L sum
    to more than GP.
    """
    records = {}
    team_conf = {}
    rated_cutoff, _d1 = _rated_cutoff(season)
    for g in season_games(season):
        if g.get("home_conf_id"):
            team_conf.setdefault(g["home"], g["home_conf_id"])
        if g.get("away_conf_id"):
            team_conf.setdefault(g["away"], g["away_conf_id"])
        if g["date"] > rated_cutoff:
            continue  # played after the ratings were solved through
        if g["home_score"] == 0 and g["away_score"] == 0:
            continue  # not played yet
        if not is_d1_game(g):
            continue
        if g.get("stats_missing"):
            continue
        winner = g["home"] if g["home_score"] > g["away_score"] else g["away"]
        loser = g["away"] if winner == g["home"] else g["home"]
        records.setdefault(winner, [0, 0])[0] += 1
        records.setdefault(loser, [0, 0])[1] += 1
    return records, team_conf


# Home-heavy flag (Nov 28, 2026, Grok review follow-up): a team
# is flagged "home heavy so far" when at least 75% of its games
# were at home, or when it has not played an away game yet and
# at least half its games were at home. The second clause needs
# the half-at-home floor so a neutral-heavy team (Houston: 2
# home, 0 away, 4 neutral through Nov 26) is not called home
# heavy just for never leaving a neutral floor. Neutral-site
# games count in the total but not as home games.
HOME_HEAVY_MIN_SHARE = 0.75
HOME_HEAVY_MIN_SHARE_NO_AWAY = 0.5
# Provisional table (same review): the current-season table
# stays provisional while the median team has fewer than 12
# games; the banner says to wait for about 12 to 15 games.
PROVISIONAL_MEDIAN_GP = 12

_HOME_SPLIT_CACHE = {}


def _rated_cutoff(season):
    """(cutoff date, D1 games used) for the ratings on display.

    Derived, not hardcoded: the latest date where the cumulative
    count of played D1 games with a box score equals the sum of
    GP in the ratings CSV divided by 2. The games file can run
    a day fresher than the ratings (on Nov 28 the file runs
    through Nov 27 while the ratings stop at Nov 26), and the
    page must describe the ratings, not the file: the stamp,
    the W-L column, the game logs, and the home share all use
    this cutoff, so they agree with each other. When the files
    agree, the cutoff is simply the latest played date. Cached
    per season.
    """
    if season in _RATED_CUTOFF_CACHE:
        return _RATED_CUTOFF_CACHE[season]
    ratings = read_csv(DATA / f"ratings_{season.replace('-', '_')}.csv")
    target = sum(int(r["gp"]) for r in ratings) // 2
    used = [g for g in season_games(season)
            if not (g["home_score"] == 0 and g["away_score"] == 0)
            and is_d1_game(g) and not g.get("stats_missing")]
    by_date = {}
    for g in used:
        by_date[g["date"]] = by_date.get(g["date"], 0) + 1
    cum, cutoff = 0, ""
    for d in sorted(by_date):
        if cum + by_date[d] > target:
            break
        cum += by_date[d]
        cutoff = d
    out = (cutoff, cum)
    _RATED_CUTOFF_CACHE[season] = out
    return out


_RATED_CUTOFF_CACHE = {}


def season_home_split(season):
    """team -> (home, away, neutral, total), plus cutoff and count.

    Same game set as the ratings: played, D1 vs D1, boxscore
    present, on or before the date the ratings were solved
    through (see _rated_cutoff). That matters because the games
    file can run a day fresher than the ratings (on Nov 28 the
    file runs through Nov 27 while the ratings stop at Nov 26):
    counting the extra day would put a team's home share out of
    step with the W-L in its own row. When the files agree, the
    cutoff is simply the latest played date.
    Returns (split, cutoff_date, d1_games). Cached per season.
    """
    if season in _HOME_SPLIT_CACHE:
        return _HOME_SPLIT_CACHE[season]
    cutoff, d1 = _rated_cutoff(season)
    used = [g for g in season_games(season)
            if g["date"] <= cutoff
            and not (g["home_score"] == 0 and g["away_score"] == 0)
            and is_d1_game(g) and not g.get("stats_missing")]
    split = {}
    for g in used:
        for team, side in ((g["home"], "H"), (g["away"], "A")):
            h, a, n, t = split.get(team, (0, 0, 0, 0))
            if g.get("neutral_site"):
                n += 1
            elif side == "H":
                h += 1
            else:
                a += 1
            split[team] = (h, a, n, t + 1)
    ratings = read_csv(DATA / f"ratings_{season.replace('-', '_')}.csv")
    gp = {r["team"]: int(r["gp"]) for r in ratings}
    bad = [(t, split.get(t, (0, 0, 0, 0))[3], gp[t]) for t in gp
           if split.get(t, (0, 0, 0, 0))[3] != gp[t]]
    if bad:
        print(f"WARNING: home split game counts do not match "
              f"ratings GP for {season}: {bad[:5]}")
    out = (split, cutoff, d1)
    _HOME_SPLIT_CACHE[season] = out
    return out


def is_home_heavy(split_entry):
    """True if a (home, away, neutral, total) entry is home heavy.

    At least 75% of games at home, or no away game yet with at
    least half the games at home. See HOME_HEAVY_MIN_SHARE."""
    home, away, _neutral, total = split_entry
    if total <= 0:
        return False
    share = home / total
    if share >= HOME_HEAVY_MIN_SHARE:
        return True
    return away == 0 and share >= HOME_HEAVY_MIN_SHARE_NO_AWAY


def _gp_summary(season):
    """(min, median, max) games played from a season's ratings CSV.

    Median is an int when whole, so the banner can say
    "about 6 games" instead of "about 6.0 games"."""
    gps = [int(r["gp"]) for r in
           read_csv(DATA / f"ratings_{season.replace('-', '_')}.csv")]
    med = statistics.median(gps)
    if med == int(med):
        med = int(med)
    return min(gps), med, max(gps)


def season_game_logs(season):
    """(team_names, logs) for the expandable game-log panels.

    Same game set as the ratings (played, D1 vs D1, boxscore
    present, on or before the date the ratings were solved
    through, see _rated_cutoff). team_names is the sorted list
    of team names in that set; logs maps a team's index in that
    list to a list of [date, opponent index, venue, points for,
    points against], in date order. Venue is H, A, or N
    (neutral). Opponents are indices, not names, to keep the
    embedded JSON compact: all three seasons together add about
    650 KB.
    """
    rated_cutoff, _d1 = _rated_cutoff(season)
    games = [g for g in season_games(season)
             if g["date"] <= rated_cutoff
             and not (g["home_score"] == 0 and g["away_score"] == 0)
             and is_d1_game(g) and not g.get("stats_missing")]
    names = sorted({g["home"] for g in games}
                   | {g["away"] for g in games})
    idx = {name: i for i, name in enumerate(names)}
    logs = {i: [] for i in range(len(names))}
    for g in sorted(games, key=lambda x: (x["date"], x["event_id"])):
        for side, (team, opp, pts, opp_pts) in enumerate((
                (g["home"], g["away"], g["home_score"], g["away_score"]),
                (g["away"], g["home"], g["away_score"], g["home_score"]))):
            if g.get("neutral_site"):
                venue = "N"
            else:
                venue = "H" if side == 0 else "A"
            logs[idx[team]].append(
                [g["date"], idx[opp], venue, pts, opp_pts])
    return names, logs


def season_rosters(season, rated_teams):
    """(team -> roster) for the expandable detail panels.

    One compact list per team: [name, position, gp, pts_pg, ortg,
    poss_pct, min_pct, rpr, profile_slug], sorted by minutes
    descending. profile_slug is the players/<slug>.html slug
    when the player has a profile page (2026-27, top-25 team),
    '' otherwise.
    2026-27 embeds every player who appeared, all teams in the
    CSV. Older seasons embed rotation players only (%Min >= 20)
    on rated (D1) teams: rosters are only reachable by clicking
    a team row, and only rated teams have rows, so players on
    unrated non-D1 opponents would be dead weight in the page.
    The full profiles stay in the linked players CSV either way.
    """
    players = read_csv(DATA / f"players_{season.replace('-', '_')}.csv")
    by_team = {}
    for p in players:
        if season != "2026-27":
            if p["team"] not in rated_teams:
                continue
            if not p["min_pct"] or float(p["min_pct"]) < 20:
                continue
        by_team.setdefault(p["team"], []).append(p)
    out = {}
    for team, lst in by_team.items():
        lst.sort(key=lambda p: float(p["min"]), reverse=True)
        rows = []
        for p in lst:
            # Roster ORtg floor: a 1-game ORtg is not a rate,
            # it is a cameo. Jake Davis (Illinois) showed
            # ORtg 227.3 on 1 game, 6 minutes, 0 field-goal
            # attempts; the roster now shows a dash for
            # players with fewer than 2 games, instead of
            # a number that reads as a real rating.
            ortg = float(p["ortg"]) if p["ortg"] else None
            if int(p["gp"]) < 2:
                ortg = None
            rows.append([p["name"], p["position"], int(p["gp"]),
                         float(p["pts_pg"]), ortg,
                         float(p["poss_pct"]) if p["poss_pct"] else None,
                         float(p["min_pct"]) if p["min_pct"] else None,
                         float(p["rpr"]) if p["rpr"] else None,
                         profile_slug(p["name"], p["athlete_id"], p["team"])
                         if season == "2026-27" else ""])
        out[team] = rows
    return out


def _sortable_th(label, data_t):
    """A sortable table header: keyboard-focusable, with
    aria-sort for screen readers. The JS click handler also
    fires on Enter/Space and updates aria-sort."""
    return (f"<th data-t=\"{data_t}\" tabindex=\"0\" role=\"button\" "
            f"aria-sort=\"none\">{label}</th>")


def _clean_zero_disp(disp):
    """'-0.0' -> '0.0' for display.

    The ratings CSVs carry negative zero (Utah Valley SOS,
    Nicholls Luck), and small RPR values round to '-0.0' at
    one decimal. The sortable data-v keeps the raw value."""
    try:
        if float(disp) == 0:
            return "0.0"
    except (TypeError, ValueError):
        pass
    return disp


def _fmt1(v):
    """One decimal, with negative zero normalized to 0.0.

    Roster RPR values like -0.04 used to render as '-0.0'."""
    r = round(float(v), 1)
    if r == 0:
        r = 0.0
    return f"{r:.1f}"


def _fmt_signed3(v):
    """Signed three decimals, with negative zero normalized
    ('-0.000' -> '+0.000')."""
    r = round(float(v), 3)
    if r == 0:
        r = 0.0
    return f"{r:+.3f}"


def top_players_section():
    """Every player with a profile page, 2026-27, by RPR.

    Merged with the old Top players index (players/) on Dec 4,
    2026: one page now, not two. The profile set is the same
    rule as build_player_pages.py: every player on a top-25
    team, plus the top 150 by RPR, plus every qualified top-25
    player by RPR (min 5 games, 40% of team minutes).
    Same filters as the 2026-27 leader tables for the RPR
    ranking: min 2 GP, 40% of team minutes. Sortable and
    filterable like the team tables (same th[data-t] / td[data-v]
    pattern). Team names link to that team's row in the
    2026-27 ratings table.
    """
    players = read_csv(DATA / "players_2026_27.csv")
    # Order by the full-precision JSON ranking (see
    # _top150_json): the CSV rounds RPR to 2 decimals and
    # flips the boundary. Display columns still come from
    # the CSV.
    top150_keys, top25_keys, _rpr = _top150_json()
    by_key = {(p["athlete_id"], p["team"]): p for p in players}
    ratings26 = read_csv(DATA / "ratings_2026_27.csv")
    top25_teams = {r["team"] for r in ratings26
                   if int(r["rank"]) <= 25}
    profile_keys = {(p["athlete_id"], p["team"]) for p in players
                    if p["team"] in top25_teams}
    profile_keys |= top150_keys | top25_keys
    top = [by_key[k] for k in
           sorted(profile_keys,
                  key=lambda k: _rpr.get(k, -99),
                  reverse=True)
           if k in by_key]
    # Fall back to the CSV sort if the JSON is unavailable.
    if not top150_keys:
        qualified = [p for p in players
                     if p["team"] in D1_TEAMS
                     and int(p["gp"]) >= 2 and p["rpr"]
                     and p["min_pct"] and float(p["min_pct"]) >= 40]
        top150_csv = sorted(qualified,
                            key=lambda p: float(p["rpr"]),
                            reverse=True)[:150]
        top = [p for p in players if p["team"] in top25_teams]
        seen = {(p["athlete_id"], p["team"]) for p in top}
        top += [p for p in top150_csv
                if (p["athlete_id"], p["team"]) not in seen]
        top = sorted(top,
                     key=lambda p: (float(p["rpr"])
                                    if p["rpr"] else -99),
                     reverse=True)

    def num(v, disp):
        return (f"<td data-v=\"{v}\">{_clean_zero_disp(disp)}</td>"
                if v not in (None, "")
                else "<td data-v=\"0\">&mdash;</td>")

    # Content first: one plain line, then the filter and the
    # table. The click instructions live in a note below.
    out = ["<section id=\"top-players\"><h2>All players</h2>",
           "<p class=\"lede\">Every player with a profile, best RPR "
           "first. Tap a player for their full profile.</p>",
           "<input class=\"filter\" type=\"search\" "
           "placeholder=\"Filter players...\" data-table=\"top-players\">",
           "<div class=\"table-scroll\">"
           "<table class=\"ratings\" id=\"top-players\">"
           "<thead><tr>"
           + _sortable_th("Rk", "num")
           + _sortable_th("Player", "text")
           + _sortable_th("Team", "text")
           + _sortable_th("Pos", "text")
           + _sortable_th("GP", "num")
           + _sortable_th("PPG", "num")
           + _sortable_th("ORtg", "num")
           + _sortable_th("%Poss", "num")
           + _sortable_th("%Min", "num")
           + _sortable_th("RPR", "num")
           + "</tr></thead><tbody>"]
    for rank, p in enumerate(top, 1):
        pos = p["position"] if p["position"] not in ("", "NA") else ""
        name = html.escape(p["name"])
        slug = profile_slug(p["name"], p["athlete_id"], p["team"])
        if slug:
            name = f"<a href=\"players/{slug}.html\">{name}</a>"
        out.append(
            f"<tr>"
            f"<td data-v=\"{rank}\">{rank}</td>"
            f"<td data-v=\"{html.escape(p['name'].lower())}\">"
            f"{name}</td>"
            f"<td data-v=\"{html.escape(p['team'].lower())}\">"
            f"<a href=\"teams/{team_slug(p['team'])}.html\">"
            f"{html.escape(p['team'])}</a></td>"
            f"<td data-v=\"{html.escape(pos.lower())}\">"
            f"{html.escape(pos) if pos else '&mdash;'}</td>"
            f"<td data-v=\"{p['gp']}\">{p['gp']}</td>"
            f"{num(p['pts_pg'], p['pts_pg'])}"
            f"{num(p['ortg'], p['ortg'])}"
            f"{num(p['poss_pct'], p['poss_pct'])}"
            f"{num(p['min_pct'], p['min_pct'])}"
            f"{num(p['rpr'], p['rpr'])}"
            f"</tr>")
    out.append("</tbody></table></div>")
    out.append(
        "<p class=\"note\">Click a column header to sort; the filter "
        "box searches player names. Click a team name to open that "
        "team's own page. Click a player name to open their full "
        "profile. One profile per player on a top-25 team, plus the "
        "top 150 by RPR, plus every qualified top-25 player by RPR "
        "(min 5 games, 40% of team minutes). ORtg is approximate "
        "(no assist credit); read it with %Poss. RPR is our own "
        "single-number rating, not KenPom's proprietary kPOY. "
        "Full profiles in "
        "<a href=\"data/players_2026_27.csv\">players_2026_27.csv</a>."
        "</p></section>")
    return "\n".join(out)


def _rank_map(rows, key, reverse):
    """Competition ranks (1, 2, 2, 4) for one metric column.
    reverse=True means rank 1 is the highest value (AdjO, AdjT,
    Luck, SOS, NCSOS); reverse=False means rank 1 is the lowest
    (AdjD, best defense). Rows with a missing value get no rank."""
    vals = [(r["team"], float(r[key])) for r in rows
            if r.get(key) not in (None, "")]
    vals.sort(key=lambda kv: kv[1], reverse=reverse)
    out, prev_val, prev_rank = {}, None, 0
    for i, (team, v) in enumerate(vals):
        rank = prev_rank if v == prev_val else i + 1
        out[team] = rank
        prev_val, prev_rank = v, rank
    return out


def metric_ranks(rows):
    """Per-metric ranks for one season's rows, keyed by metric
    then team. Stored in SEASON_RANKS so team pages can show
    the same numbers as the main tables."""
    return {
        "adj_o": _rank_map(rows, "adj_o", True),
        "adj_d": _rank_map(rows, "adj_d", False),
        "adj_t": _rank_map(rows, "adj_t", True),
        "luck": _rank_map(rows, "luck", True),
        "sos": _rank_map(rows, "sos", True),
        "ncsos": _rank_map(rows, "ncsos", True),
    }


def _metric_cell(data_v, disp, rank):
    """A metric table cell: value on top, small rank underneath.
    data-v keeps the sortable value; data-r feeds the JS detail
    panel. No rank (missing value) renders a plain cell.
    Display values are cleaned of negative zero ('-0.0')."""
    disp = _clean_zero_disp(disp)
    if rank is None:
        return f"<td data-v=\"{data_v}\">{disp}</td>"
    return (f"<td data-v=\"{data_v}\" data-r=\"{rank}\">{disp}"
            f"<span class=\"sub-rank\">{rank}</span></td>")


def _pct_from_rank(rank, total=365):
    """Percentile 0-100 from a competition rank (rank 1 -> 100,
    rank 365 -> 0). Longer bar means a higher percentile, because
    the rank already encodes direction (AdjD rank 1 is the best
    defense). For AdjT a higher percentile just means faster,
    not better: tempo has no better or worse."""
    if rank is None or total <= 1:
        return 0
    rank = int(rank)
    return round(100 * (total - rank) / (total - 1))


def _bar_html(label, value_disp, rank, total=365, better=False):
    """One percentile bar: label, track, fill, and a dark
    vertical tick at the 50% mark labelled Avg (league
    average). The tick sits above the fill (z-index) so it
    stays visible on mobile and is never hidden by the bar.
    better=True bolds the value (used in matchup panels for
    the team with the better number)."""
    pct = _pct_from_rank(rank, total)
    val = (f"<strong>{value_disp}</strong>" if better else value_disp)
    return (f"<div class=\"hbar-row\"><span class=\"hbar-label\">"
            f"{label}</span><span class=\"hbar-track\">"
            f"<span class=\"hbar-fill\" style=\"width:{pct}%\"></span>"
            f"<span class=\"hbar-avg\"></span>"
            f"<span class=\"hbar-avg-label\">Avg</span></span>"
            f"<span class=\"hbar-val\">{val} "
            f"<span class=\"sub-rank\">#{rank}</span></span></div>")


def _bar_legend():
    return ("<p class=\"hbar-legend\">Bar length is the percentile "
            "vs all 365 teams (longer = higher percentile; for AdjT, "
            "higher = faster, not better). The dark line "
            "is the league average (50th percentile): a bar past "
            "it is above average, a bar short of it is below.</p>")


_METRIC_RANGES = None


def _metric_ranges():
    """League range (max - min) per metric, from the 2026-27
    ratings CSV, cached for the build. The netted comparison
    bar scales the raw gap between two teams against this
    range, so a 14-point Net gap between two elite teams
    still shows up: netting their percentiles would not,
    both are near 100 (UConn #7 vs Illinois #1 is a 2-point
    percentile gap but a 13.8-point Net gap)."""
    global _METRIC_RANGES
    if _METRIC_RANGES is None:
        ranges = {}
        try:
            rows = read_csv(DATA / "ratings_2026_27.csv")
            for key in ("net", "adj_o", "adj_d", "adj_t",
                        "luck", "sos"):
                vals = [float(r[key]) for r in rows
                        if r.get(key) not in (None, "")]
                ranges[key] = ((max(vals) - min(vals))
                             if vals else 0)
        except OSError:
            ranges = {k: 0 for k in
                      ("net", "adj_o", "adj_d", "adj_t",
                       "luck", "sos")}
        _METRIC_RANGES = ranges
    return _METRIC_RANGES


def _merged_bar_row(label, key, a_val, h_val,
                    a_disp, a_rank, a_better,
                    h_disp, h_rank, h_better):
    """One row of a merged two-team comparison chart: a single
    netted bar. Away value on the left, home value on the
    right, the bar between them. It starts at the middle
    (even) and leans toward the team ahead in that category:
    left in away blue, right in home orange. Length is the
    raw gap as a share of the full league range, so a bar
    reaching the edge means the biggest gap in the league.
    AdjD is lower-is-better, so its advantage is inverted.
    AdjT and SOS lean toward the higher side (faster /
    tougher schedule), not toward a better team, and never
    get a winner mark: tempo is not better or worse, SOS is
    context. The better number is bolded (Net/AdjO/Luck
    higher, AdjD lower)."""
    span = _metric_ranges().get(key, 0) or 0
    adv = None
    if a_val is not None and h_val is not None:
        adv = (h_val - a_val) if key == "adj_d" else (a_val - h_val)
    fill = ""
    if span and adv:
        width = min(50.0, abs(adv) / span * 50.0)
        left = 50.0 - width if adv > 0 else 50.0
        side = "away" if adv > 0 else "home"
        fill = (f"<span class=\"cmp-net cmp-{side}\" "
                f"style=\"left:{left:.1f}%;width:{width:.1f}%\">"
                f"</span>")

    def val(disp, rank, better):
        v = (f"<strong>{disp}</strong>" if better else disp)
        return (f"{v} <span class=\"sub-rank\">#{rank}</span>"
                if rank is not None else v)
    return (f"<div class=\"cmp-row\"><span class=\"cmp-label\">"
            f"{label}</span>"
            f"<span class=\"cmp-val cmp-val-away\">"
            f"{val(a_disp, a_rank, a_better)}</span>"
            f"<span class=\"cmp-track\">"
            f"{fill}"
            f"<span class=\"cmp-avg\"></span>"
            f"<span class=\"cmp-avg-label\">Even</span></span>"
            f"<span class=\"cmp-val cmp-val-home\">"
            f"{val(h_disp, h_rank, h_better)}</span></div>")


def _net_bar_legend():
    return ("<p class=\"hbar-legend\">One bar per category, "
            "netted out: it starts at the middle (even) and "
            "leans toward the team ahead in that category, "
            "blue left for the away team, orange right for "
            "the home team. Length is the raw gap as a share "
            "of the full league range, so a bar reaching the "
            "edge means the biggest gap in the league. For "
            "AdjT the lean means faster, not better; for SOS "
            "it means a tougher schedule, not better.</p>")


def _merged_compare_chart(away, home, ar, hr, aranks, hranks):
    """One merged chart for a matchup: one row per metric
    (Net, AdjO, AdjD, AdjT, Luck, SOS), one netted bar per
    row. Away on the left, home on the right, the bar
    between them leaning toward the team ahead. The better
    raw number is bolded (Net/AdjO/Luck higher, AdjD lower);
    AdjT and SOS get no bold, because tempo is not better
    or worse and SOS is context."""
    better = {}
    for key, col, lower in (("net", "net", False),
                            ("adj_o", "adj_o", False),
                            ("adj_d", "adj_d", True),
                            ("luck", "luck", False)):
        av, hv = float(ar[key]), float(hr[key])
        if av == hv:
            continue
        better[key] = away if (av < hv) == lower else home
    rows = []
    for label, key, adisp, hdisp in (
            ("Net", "net", _clean_zero_disp(ar["net"]),
             _clean_zero_disp(hr["net"])),
            ("AdjO", "adj_o", _clean_zero_disp(ar["adj_o"]),
             _clean_zero_disp(hr["adj_o"])),
            ("AdjD", "adj_d", _clean_zero_disp(ar["adj_d"]),
             _clean_zero_disp(hr["adj_d"])),
            ("AdjT", "adj_t", _clean_zero_disp(ar["adj_t"]),
             _clean_zero_disp(hr["adj_t"])),
            ("Luck", "luck", _fmt_signed3(ar["luck"]),
             _fmt_signed3(hr["luck"])),
            ("SOS", "sos", _clean_zero_disp(ar["sos"]),
             _clean_zero_disp(hr["sos"]))):
        arank = (int(ar["rank"]) if key == "net"
                 else aranks.get(key))
        hrank = (int(hr["rank"]) if key == "net"
                 else hranks.get(key))
        rows.append(_merged_bar_row(
            label, key, float(ar[key]), float(hr[key]),
            adisp, arank, better.get(key) == away,
            hdisp, hrank, better.get(key) == home))
    legend = (f"<p class=\"cmp-legend\">"
              f"<span class=\"dot dot-away\"></span>"
              f"{html.escape(away)} (away, left) &nbsp; "
              f"<span class=\"dot dot-home\"></span>"
              f"{html.escape(home)} (home, right)</p>")
    return legend + "\n".join(rows) + _net_bar_legend()


def _strength_line(ranks, total=365):
    """One plain-English line from the metric ranks only:
    elite/strong/solid/below-average/weak offense and defense,
    fast/slow tempo, lucky/unlucky, tough/easy schedule.
    No narrative beyond what the ranks say."""
    def word(rank, labels):
        if rank is None:
            return None
        if rank <= 10:
            return labels[0]
        if rank <= 50:
            return labels[1]
        if rank <= 150:
            return labels[2]
        if rank <= 250:
            return labels[3]
        return labels[4]
    bits = []
    o = word(ranks.get("adj_o"),
             ("elite offense", "strong offense", "average offense",
              "below-average offense", "weak offense"))
    d = word(ranks.get("adj_d"),
             ("elite defense", "strong defense", "average defense",
              "below-average defense", "weak defense"))
    if o:
        bits.append(o)
    if d:
        bits.append(d)
    t = ranks.get("adj_t")
    if t is not None and t <= 50:
        bits.append("plays fast")
    elif t is not None and t >= 316:
        bits.append("plays slow")
    lk = ranks.get("luck")
    if lk is not None and lk <= 65:
        bits.append("lucky so far")
    elif lk is not None and lk >= 300:
        bits.append("unlucky so far")
    s = ranks.get("sos")
    if s is not None and s <= 50:
        bits.append("tough schedule")
    elif s is not None and s >= 316:
        bits.append("easy schedule")
    if not bits:
        return ""
    return bits[0][0].upper() + bits[0][1:] + ", " + ", ".join(bits[1:]) + "."


def _last5_form(games):
    """'W L W W L' from a chronological game list (each game
    is [date, opp_idx, venue, f_pts, a_pts]), last 5 first-to-last."""
    if not games:
        return ""
    return " ".join("W" if g[3] > g[4] else "L" for g in games[-5:])


def _best_worst(games, names, rank_of):
    """(best win, worst loss) as display strings, from
    opponent rank: the best win is the win over the
    best-ranked opponent, the worst loss the loss to the
    worst-ranked opponent. None for a side with no games."""
    best_win, worst_loss = None, None
    for g in games:
        opp = names[g[1]]
        rk = rank_of.get(opp)
        if rk is None:
            continue
        won = g[3] > g[4]
        score = f"{g[3]}-{g[4]}"
        if won and (best_win is None or rk < best_win[0]):
            best_win = (rk, f"Best win: {opp} {score} (#{rk})")
        if not won and (worst_loss is None or rk > worst_loss[0]):
            worst_loss = (rk, f"Worst loss: {opp} {score} (#{rk})")
    return ((best_win[1] if best_win else None),
            (worst_loss[1] if worst_loss else None))


def _top_players_by_rpr(team, season, n=3):
    """Top n roster players by RPR (falls back to minutes
    when RPR is missing), as (name, ppg, rpr, slug) tuples."""
    roster = (ROSTERS.get(season) or {}).get(team) or []
    with_rpr = [p for p in roster if len(p) > 7 and p[7] is not None]
    if with_rpr:
        top = sorted(with_rpr, key=lambda p: p[7], reverse=True)[:n]
    else:
        top = sorted(roster,
                     key=lambda p: p[6] if len(p) > 6 and p[6] is not None else 0,
                     reverse=True)[:n]
    out = []
    for p in top:
        out.append((p[0], p[3], p[7] if len(p) > 7 else None,
                    p[8] if len(p) > 8 else None))
    return out


def _player_link_html(name, ppg, rpr, slug, prefix=""):
    nm = html.escape(name)
    if slug:
        nm = f"<a href=\"{prefix}players/{slug}.html\">{nm}</a>"
    bits = []
    if ppg is not None:
        bits.append(f"{_fmt1(ppg)} PPG")
    if rpr is not None:
        bits.append(f"RPR {_fmt1(rpr)}")
    return f"{nm} ({', '.join(bits)})" if bits else nm


def team_table(season, rows, records, conf_names, log_idx):
    ranks = metric_ranks(rows)
    SEASON_RANKS[season] = ranks
    home_split, _cutoff, _d1 = season_home_split(season)
    tid = season.replace("-", "_")
    # NCSOS is hidden until conference play starts: with only a
    # handful of conference games it duplicates SOS for nearly
    # every team (see SHOW_NCSOS / NCSOS_MIN_CONF_GAMES).
    show_ncsos = SHOW_NCSOS[season]
    confs = sorted({conf_names.get(r["team"], "") for r in rows} - {""})
    tabs = [f"<div class=\"conftabs\" data-table=\"teams-{tid}\">"
            "<button class=\"conf-tab active\" data-conf=\"\">All</button>"]
    for c in confs:
        tabs.append(f"<button class=\"conf-tab\" "
                    f"data-conf=\"{html.escape(c.lower())}\">"
                    f"{html.escape(c)}</button>")
    tabs.append("</div>")
    out = ["\n".join(tabs),
           f"<input class=\"filter\" type=\"search\" "
           f"placeholder=\"Filter teams...\" data-table=\"teams-{tid}\">"]
    header = ("<div class=\"table-scroll\">"
              f"<table class=\"ratings\" id=\"teams-{tid}\">"
              "<thead><tr>"
              + _sortable_th("Rk", "num")
              + _sortable_th("Torvik", "num")
              + _sortable_th("Team", "text")
              + _sortable_th("Conf", "text")
              + _sortable_th("W-L", "wl")
              + _sortable_th("Home", "num")
              + _sortable_th("AdjO", "num")
              + _sortable_th("AdjD", "num")
              + _sortable_th("Net", "num")
              + _sortable_th("AdjT", "num")
              + _sortable_th("Luck", "num")
              + _sortable_th("SOS", "num")
              + (_sortable_th("NCSOS", "num") if show_ncsos else "")
              + "</tr></thead><tbody>")
    out.append(header)
    for r in rows:
        w, l = records.get(r["team"], [0, 0])
        conf = conf_names.get(r["team"], "")
        cls = ("team ill" if r["team"] == "Illinois Fighting Illini"
               else "team")
        luck_disp = _fmt_signed3(r["luck"])
        ncsos_cell = (
            f"{_metric_cell(r['ncsos'] or '0', r['ncsos'] or '-', ranks['ncsos'].get(r['team']))}"
            if show_ncsos else "")
        # Home share, on the same game set as the ratings (see
        # season_home_split): home games over all D1 games, with
        # neutral-site games in the total but not counted as home.
        h, a, _n, t = home_split.get(r["team"], (0, 0, 0, 0))
        share = h / t if t else 0.0
        flag = is_home_heavy((h, a, _n, t))
        home_cell = (
            f"<td data-v=\"{share:.3f}\" "
            f"title=\"{h} of {t} games at home, {a} away\">"
            f"{share * 100:.0f}%"
            f"{'<span class=\"home-flag\">home heavy so far</span>' if flag else ''}"
            f"</td>")
        # Torvik is 2026-27 only (auto-refreshed daily, see
        # fetch_torvik.py); older seasons show a dash. Blanks
        # carry data-v="" so the sort puts them last in either
        # direction (see the JS comparator).
        tv = _torvik_rank(r["team"]) if season == "2026-27" else None
        tv_cell = (f"<td class=\"torvik\" data-v=\"{tv}\">{tv}</td>"
                   if tv is not None else
                   "<td class=\"torvik\" data-v=\"\">&mdash;</td>")
        out.append(
            f"<tr class=\"{cls}\" data-conf=\"{html.escape(conf.lower())}\" "
            f"data-season=\"{season}\" data-tidx=\"{log_idx.get(r['team'], '')}\">"
            f"<td data-v=\"{r['rank']}\">{r['rank']}</td>"
            f"{tv_cell}"
            f"<td data-v=\"{html.escape(r['team'].lower())}\">"
            f"<a class=\"team-page-link\" "
            f"href=\"teams/{team_slug(r['team'])}.html\">"
            f"{html.escape(r['team'])}</a></td>"
            f"<td data-v=\"{html.escape(conf.lower())}\">"
            f"{html.escape(conf)}</td>"
            f"<td data-v=\"{w * 100 - l}\">{w}-{l}</td>"
            f"{home_cell}"
            f"{_metric_cell(r['adj_o'], r['adj_o'], ranks['adj_o'].get(r['team']))}"
            f"{_metric_cell(r['adj_d'], r['adj_d'], ranks['adj_d'].get(r['team']))}"
            f"<td class=\"net\" data-v=\"{r['net']}\">{_clean_zero_disp(r['net'])}</td>"
            f"{_metric_cell(r['adj_t'], r['adj_t'], ranks['adj_t'].get(r['team']))}"
            f"{_metric_cell(r['luck'], luck_disp, ranks['luck'].get(r['team']))}"
            f"{_metric_cell(r['sos'], r['sos'], ranks['sos'].get(r['team']))}"
            f"{ncsos_cell}</tr>")
    out.append("</tbody></table></div>")
    out.append(
        f"<p class=\"note\">Full table above ({len(rows)} teams). "
        f"Download the CSV: <a href=\"data/ratings_"
        f"{season.replace('-', '_')}.csv\">ratings_"
        f"{season.replace('-', '_')}.csv</a>. W-L is the record in "
        f"the D1 games these ratings are built from; non-D1 games "
        f"are excluded, same as the ratings. Home is the share of "
        f"a team's games played at home so far (neutral site "
        f"games count in the total, not as home games). Home "
        f"heavy so far means at least 75% of games at home, or no "
        f"away game yet with at least half the games at home.</p>")
    if season == "2026-27":
        tv_note = _torvik_footnote()
        if tv_note:
            out.append(f"<p class=\"note\">{tv_note}</p>")
    else:
        out.append("<p class=\"note\">Torvik is only shown for "
                   "the 2026-27 season.</p>")
    if not show_ncsos:
        out.append(
            f"<p class=\"note\">NCSOS is hidden until conference play "
            f"starts: only {CONF_GAME_COUNTS[season]} conference "
            f"games are in the data so far, so NCSOS duplicates SOS "
            f"for nearly every team. It returns once "
            f"{NCSOS_MIN_CONF_GAMES} conference games have been "
            f"played.</p>")
    return "\n".join(out)


def player_leaders(season, players, min_games=20):
    # D1 only for 2026-27 (the current season's CSV carries
    # non-D1 players; older seasons' leader tables are
    # already D1-filtered by the roster/ratings join).
    # Without this, Tim Ferguson III (Louisiana Christian,
    # NAIA) was #3 on the ORtg leaders at 160.0 on 2 games.
    qualified = [p for p in players
                 if (season != "2026-27" or p["team"] in D1_TEAMS)
                 and int(p["gp"]) >= min_games and p["rpr"]
                 and float(p["min_pct"]) >= 40]
    by_rpr = sorted(qualified, key=lambda p: float(p["rpr"]),
                    reverse=True)[:5]
    by_ortg = sorted(qualified, key=lambda p: float(p["ortg"] or 0),
                     reverse=True)[:5]
    out = ["<div class=\"leaders\">"]
    out.append("<div><h3>Top players by RPR</h3><table><thead><tr>"
               "<th>Player</th><th>Team</th><th>RPR</th><th>ORtg</th>"
               "<th>PPG</th></tr></thead><tbody>")
    for p in by_rpr:
        name = html.escape(p["name"])
        slug = (profile_slug(p["name"], p["athlete_id"], p["team"])
                if season == "2026-27" else "")
        if slug:
            name = f"<a href=\"players/{slug}.html\">{name}</a>"
        out.append(f"<tr><td>{name}</td>"
                   f"<td>{html.escape(p['team'])}</td>"
                   f"<td>{p['rpr']}</td><td>{p['ortg']}</td>"
                   f"<td>{p['pts_pg']}</td></tr>")
    out.append("</tbody></table></div>")
    out.append("<div><h3>Top players by ORtg</h3><table><thead><tr>"
               "<th>Player</th><th>Team</th><th>ORtg</th><th>%Poss</th>"
               "<th>PPG</th></tr></thead><tbody>")
    for p in by_ortg:
        name = html.escape(p["name"])
        slug = (profile_slug(p["name"], p["athlete_id"], p["team"])
                if season == "2026-27" else "")
        if slug:
            name = f"<a href=\"players/{slug}.html\">{name}</a>"
        out.append(f"<tr><td>{name}</td>"
                   f"<td>{html.escape(p['team'])}</td>"
                   f"<td>{p['ortg']}</td><td>{p['poss_pct']}</td>"
                   f"<td>{p['pts_pg']}</td></tr>")
    out.append("</tbody></table></div></div>")
    out.append(
        f"<p class=\"note\">Min {min_games} games and 40% of team minutes. "
        f"Full profiles in <a href=\"data/players_"
        f"{season.replace('-', '_')}.csv\">players_"
        f"{season.replace('-', '_')}.csv</a>.</p>")
    return "\n".join(out)


def season_section(season, conf_by_id):
    ratings = read_csv(DATA / f"ratings_{season.replace('-', '_')}.csv")
    players = read_csv(DATA / f"players_{season.replace('-', '_')}.csv")
    records, team_conf = season_records(season)
    conf_names = {team: conf_by_id.get(cid, "")
                  for team, cid in team_conf.items()}
    log_names, log_entries = season_game_logs(season)
    LOGS[season] = {"teams": log_names, "logs": log_entries}
    ROSTERS[season] = season_rosters(
        season, {r["team"] for r in ratings})
    log_idx = {name: i for i, name in enumerate(log_names)}
    LOG_IDX[season] = log_idx
    for r in ratings:
        TEAM_SEASONS.setdefault(r["team"], {})[season] = {
            "row": r,
            "record": records.get(r["team"], [0, 0]),
            "conf": conf_names.get(r["team"], ""),
        }
    tid = season.replace("-", "_")
    warn = ""
    cap_html = ""
    team_heading = "<h3>Team ratings</h3>"
    if season == "2026-27":
        _gp_min, gp_med, _gp_max = _gp_summary(season)
        _split, rated_cutoff, rated_d1 = season_home_split(season)
        provisional = gp_med < PROVISIONAL_MEDIAN_GP
        if provisional:
            team_heading = ("<h3>Team ratings "
                            "<span class=\"prov-tag\">Provisional"
                            "</span></h3>")
            warn = (
                "<p class=\"warn\"><strong>Provisional table.</strong> "
                f"Most teams have only about {gp_med} games so far, "
                "and these ratings are still mostly last season plus "
                "a few blowouts. The ratings start from each team's "
                "own last season rating, regressed 0.85 toward the "
                "league average, with the prior weight (not the "
                "value) scaled by returning minutes, so the top of "
                "the table is not a settled ranking. Early ranks "
                "move a lot, so treat the top 25 as a rough sketch "
                "until teams have about 12 to 15 games. "
                f"Data through {_fmt_date(rated_cutoff)}, "
                f"{rated_d1:,} D1 games.</p>")
        # Home court, in plain language, whether the table is
        # provisional or not: the ratings do not remove home
        # court, but the predictions add it back, so a team
        # that has mostly played at home reads a little high.
        warn += (
            "<p class=\"warn\">Home court is not taken out of "
            "these ratings, but predictions add it back (5.33 "
            "points per 100 possessions), so a team that has "
            "mostly played at home reads a little high. Teams "
            "marked home heavy so far in the Home column have "
            "played at least 75% of their games at home, or have "
            "not played away yet.</p>")
        cap = _cap20_sensitivity()
        if cap is not None:
            live = {r["team"]: r for r in cap["live_top10"]}
            cap_rows = "".join(
                f"<tr><td>{c['rank']}</td>"
                f"<td>{html.escape(c['team'])}</td>"
                f"<td>{live.get(c['team'], {}).get('net', '-')}</td>"
                f"<td>{live.get(c['team'], {}).get('rank', '-')}</td>"
                f"<td>{c['net']}</td></tr>"
                for c in cap["cap20_top10"])
            cap_html = (
                "<h3>Blowout sensitivity: what if margins were "
                "capped at 20?</h3>"
                "<p>Margins count at full value in the live "
                "ratings, so a 75-point win moves a team a lot. "
                "Re-solving with every margin capped at +/-20 "
                "points gives the table below. The cap is a "
                "sensitivity check only, it is NOT the live "
                "rating: the Nov 20 backtest says cap-20 wins "
                "only spread MAE (10.34 vs 10.39) and loses "
                "Brier and log loss, so the uncapped table "
                "stays live. Read the cap table as how much of "
                "the top 10 is blowout-driven.</p>"
                "<table class=\"preds\"><thead><tr>"
                "<th>Cap-20 rank</th><th>Team</th>"
                "<th>Live Net</th><th>Live rank</th>"
                "<th>Cap-20 Net</th></tr></thead><tbody>"
                f"{cap_rows}</tbody></table>"
                "<p class=\"note\">The cap-20 #1 is "
                f"{html.escape(cap['cap20_top10'][0]['team'])}; "
                "compare its live rank in the table above. "
                "A flip at the top is the point: early-season "
                "#1 is not a settled claim.</p>")
        else:
            cap_html = (
                "<p class=\"note\">Blowout sensitivity (cap-20 "
                "table) is not in this build: "
                "data/cap20_2026_27.json was not written by "
                "write_ratings.py on this run.</p>")
    # 2026-27 has only a few games per player, so the usual
    # 20-game floor would leave the leaders tables empty.
    min_games = 2 if season == "2026-27" else 20
    leaders = player_leaders(season, players, min_games)
    # The 2026-27 leaders carry the #players anchor the old
    # index nav used; other seasons keep their leaders plain.
    leaders_wrapped = (f"<div id=\"players\">{leaders}</div>"
                       if season == "2026-27" else leaders)
    # Content first: one plain line a stranger can understand,
    # then the table. The caveats and method detail live in
    # Notes at the bottom.
    lede = (f"<p class=\"lede\">{len(ratings)} teams, best to worst. "
            "Higher Net is better. Tap a column to sort, tap a team "
            "for its own page.</p>")
    if season == "2026-27" and "prov-tag" in team_heading:
        lede += (f"<p class=\"lede-note\">Provisional: most teams have "
                 f"only about {gp_med} games so far, so the top 25 is "
                 "a rough sketch.</p>")
    notes = (f"{warn}"
             f"<p>{len(ratings)} teams rated, {len(players)} players. "
             f"Click a column header to sort (or focus it and press "
             f"Enter). Click a team name for "
             f"that team's own page, or a team row to see its game "
             f"log and roster here.</p>")
    if season == "2026-27":
        notes += SKIPPED_NOTE
        notes += f"<p>{SUBTITLE}</p>"
    notes += cap_html
    body = (f"{lede}"
            f"{team_heading}"
            f"{team_table(season, ratings, records, conf_names, log_idx)}"
            "<div class=\"site-notes\"><details>"
            "<summary>Notes and method</summary>"
            f"{notes}</details></div>")
    # full: the old single-page section, ratings table plus
    # leaders (used for History). ratings: table only, no
    # leaders (used for ratings.html). leaders: the leaders
    # block on its own (used for players.html).
    return {
        "full": (f"<section id=\"season-{tid}\"><h2>{season}</h2>"
                 f"{body}<h3>Player leaders</h3>"
                 f"{leaders_wrapped}</section>"),
        "ratings": (f"<section id=\"season-{tid}\"><h2>{season}</h2>"
                    f"{body}</section>"),
        "leaders": leaders,
    }


def fmt_tipoff(tipoff, date_str):
    """'Wed 06:00 PM' in Chicago time, or the date if unparsable."""
    try:
        dt = datetime.fromisoformat(tipoff.replace("Z", "+00:00"))
        return dt.astimezone(ZoneInfo("America/Chicago")).strftime(
            "%a %I:%M %p")
    except (ValueError, TypeError):
        return date_str


def _trap_cell(r):
    """Trap flags column cell for a predictions row.

    The cell is the count of trap flags for the favorite, not
    a verdict: a bold score means the game is flagged as a
    trap, a plain score means it is not."""
    score = r.get("trap_score") or "0"
    is_trap = r.get("trap") in ("True", True)
    if is_trap:
        return f"<td><strong>{score}</strong></td>"
    return f"<td>{score}</td>"


def _live_calibration_html():
    """Live calibration table, split by logistic version.

    Reads comparisons/live_calibration.json (written by
    score_predictions.py): one row per game, bucketed by
    predicted home-win probability, actual home win rate
    beside the mean forecast. Empty string when the file
    is missing or empty, so a build without a scored log
    still works.
    """
    if not CALIB_JSON.exists():
        return ""
    try:
        calib = json.loads(CALIB_JSON.read_text())
    except (json.JSONDecodeError, OSError):
        return ""
    buckets = calib.get("buckets") or []
    if not buckets:
        return ""
    t15_n = sum(b["n"] for b in buckets
                if b["version"].startswith("T=1.5"))
    rows_html = []
    for b in buckets:
        rows_html.append(
            f"<tr><td>{html.escape(b['version'])}</td>"
            f"<td>{b['bucket_lo']}-{b['bucket_hi']}%</td>"
            f"<td>{b['n']}</td>"
            f"<td>{b['mean_pred'] * 100:.1f}%</td>"
            f"<td>{b['actual'] * 100:.1f}%</td></tr>")
    return ("<h3>Live calibration</h3>"
            "<p>Predicted home-win probability buckets vs the "
            "actual home win rate, split by the logistic version "
            "the forecast was made with. Only "
            f"{t15_n} scored games use the current T=1.5 "
            "calibration (adopted Nov 29, 2026); until 500 "
            "post-change games exist, live calibration is "
            "unvalidated, and the pooled table is dominated by "
            "pre-change forecasts.</p>"
            "<div class=\"table-scroll\"><table class=\"preds\">"
            "<thead><tr><th>Logistic version</th><th>Predicted "
            "bucket</th><th>Games</th><th>Mean predicted</th>"
            "<th>Actual home win rate</th></tr></thead><tbody>"
            + "".join(rows_html) +
            "</tbody></table></div>")


def _predicted_game_counts():
    """game_date -> distinct games predicted for that date.

    From every data/predictions_*.csv, counting a game once
    per date, and only from a predictions file dated on or
    before the game date (a later file is a re-prediction of
    a later slate, not a forecast of this game). Used to tell
    a complete scored day from a partial one: Dec 9 was
    predicted 38 distinct games, so 2 scored rows is 5%,
    not a day.
    """
    by_date = {}
    for path in sorted(glob.glob(str(DATA / "predictions_*.csv"))):
        m = re.search(r"(\d{4})_(\d{2})_(\d{2})", Path(path).name)
        if not m:
            continue
        pred_date = "".join(m.groups())
        try:
            rows = read_csv(path)
        except OSError:
            continue
        for r in rows:
            gd = r.get("date", "")
            if not gd or pred_date > gd:
                continue
            by_date.setdefault(gd, set()).add(
                (r.get("home", ""), r.get("away", "")))
    return {d: len(s) for d, s in by_date.items()}


def _complete_scored_dates(all_spread, today_str):
    """Scored dates (with a line) that are complete, not partial.

    Dec 10, 2026: the Dec 9 anchor fix (latest scored date
    before today) was not enough. Intraday rebuilds on the
    morning of Dec 10 ran before the daily update had scored
    Dec 9, so the scores file still held only the 2 early
    Dec 9 finals scored on Dec 9, and the banner flipped to
    Yesterday Dec 9, 1 of 2, and Last 7 days Dec 3-Dec 9.
    A date is complete when it is at least 2 days old (by
    then scoring is final, any missing rows are missing
    lines, not pending finals), or when at least 90% of the
    games predicted for it have been scored with a line
    (Dec 2: 61 of 63, Dec 5: 113 of 114, Dec 8: 43 of 43 all
    pass; Dec 9 at 2 of 38 does not). A date with no
    predictions file covering it cannot be judged, so it
    counts as complete.
    """
    counts = {}
    for r in all_spread:
        counts[r["game_date"]] = counts.get(r["game_date"], 0) + 1
    pred = _predicted_game_counts()
    today_dt = datetime.strptime(today_str, "%Y%m%d")
    complete = set()
    for d, n in counts.items():
        if d >= today_str:
            continue
        d_dt = datetime.strptime(d, "%Y%m%d")
        if (today_dt - d_dt).days >= 2:
            complete.add(d)
            continue
        p = pred.get(d, 0)
        if p == 0 or n >= 0.9 * p:
            complete.add(d)
    return complete


def _latest_complete_day(all_spread, today_str):
    """Latest complete scored date before today, or the latest
    scored date overall when no date is complete yet."""
    complete = _complete_scored_dates(all_spread, today_str)
    past = [d for d in complete if d < today_str]
    if past:
        return max(past)
    all_dates = {r["game_date"] for r in all_spread}
    past_all = [d for d in all_dates if d < today_str]
    return (max(past_all) if past_all
            else max(all_dates) if all_dates else today_str)


def _spread_banner_html():
    """Big win-rate stat at the top of Predictions (Dec 5, 2026,
    Ron: show our win rate at choosing the right side of the
    market spread, right at the beginning; Dec 7, 2026, Ron:
    remove the Right side of the spread card, show the whole
    slate instead).

    Headline is now every spread pick with a line, not just
    the games where our guess was at least 3 points away from
    the Vegas line. A second card, Last 7 days
    (Dec 7, 2026, Ron: show recent performance next to the
    all-time rate), covers the same all-spread-picks universe
    over the last 7 scored days, anchored at the latest
    game_date in the scores file. The Picked the winner card
    was removed Dec 7, 2026, Ron: he does not need it.
    All numbers recomputed from
    data/prediction_scores.csv, with the breakeven next to them,
    so 54% is never read as a proven edge on its own.
    Dec 8, 2026, Ron: include games with no morning line,
    using the DraftKings close from the game summary. The
    banner and chart use effective_cover, morning line when
    we have one, close line when we do not, falling back to
    edge_cover for old scores files without that column.
    Paper portfolio stays morning-only.
    """
    if not SCORES_CSV.exists():
        return ""
    rows = read_csv(SCORES_CSV)
    if not rows:
        return ""
    def _cover(r):
        v = r.get("effective_cover")
        return v if v not in (None, "") else r.get("edge_cover")
    all_spread = [r for r in rows if _cover(r) not in (None, "")]
    if not all_spread:
        return ""
    all_wins = sum(int(_cover(r)) for r in all_spread)
    all_rate = all_wins / len(all_spread)
    # Last 7 scored days, same universe: latest game_date with
    # a line, minus 6 days, inclusive. Dec 9, 2026, Ron: the
    # anchor must be the latest COMPLETE day, not a partial
    # today. Dec 10, 2026: "before today" was still not
    # enough, an intraday rebuild before the daily update
    # scored Dec 9 flipped the anchor to the 2 early Dec 9
    # finals. _latest_complete_day skips a partial day (see
    # _complete_scored_dates), so Yesterday and Last 7 days
    # both use the latest complete day.
    latest = _latest_complete_day(all_spread, TODAY_STR)
    end_dt = datetime.strptime(latest, "%Y%m%d")
    start_dt = end_dt - timedelta(days=6)
    start_ds = start_dt.strftime("%Y%m%d")
    recent = [r for r in all_spread
              if start_ds <= r["game_date"] <= latest]
    recent_wins = sum(int(_cover(r)) for r in recent)
    recent_rate = (recent_wins / len(recent)) if recent else None
    sig = _edge_significance(all_rate, len(all_spread))
    sig_txt = ("not significant yet"
               if sig is None or sig["p"] >= 0.05 else "significant")
    recent_card = ""
    if recent_rate is not None:
        small = (" Small sample, not a finding on its own."
                 if len(recent) < 20 else "")
        recent_card = (
            "<div class=\"stat-card\"><div class=\"stat-label\">"
            "Last 7 days</div>"
            f"<div class=\"stat-value\">{recent_rate:.1%}</div>"
            f"<div class=\"stat-sub\">{recent_wins} of "
            f"{len(recent)} games with a line, "
            f"{_fmt_date(start_ds)}-{_fmt_date(latest)}"
            f"{small}</div></div>")
    # Dec 9, 2026, Ron: a third card, Yesterday, the latest
    # scored day only, so the banner answers how we did
    # the day before. One day is a tiny sample, it is just
    # the most recent result, not a finding.
    yesterday = [r for r in all_spread if r["game_date"] == latest]
    yesterday_card = ""
    if yesterday:
        y_wins = sum(int(_cover(r)) for r in yesterday)
        y_rate = y_wins / len(yesterday)
        yesterday_card = (
            "<div class=\"stat-card\"><div class=\"stat-label\">"
            f"Yesterday, {_fmt_date(latest)}</div>"
            f"<div class=\"stat-value\">{y_rate:.1%}</div>"
            f"<div class=\"stat-sub\">{y_wins} of "
            f"{len(yesterday)} games with a line</div></div>")
    # Dec 15, 2026, Ron: no over/under card in this
    # section. This banner is spread only, every game
    # with a line; OU lives in its own scoreboard
    # below.
    return (
        "<div class=\"stat-cards\">"
        "<div class=\"stat-card\"><div class=\"stat-label\">"
        "All spread picks</div>"
        f"<div class=\"stat-value\">{all_rate:.1%}</div>"
        f"<div class=\"stat-sub\">{all_wins} of {len(all_spread)} "
        "games with a line</div></div>"
        + recent_card + yesterday_card +
        "</div>"
        "<p class=\"note\">All spread picks means the "
        "final score landed on our side of the Vegas line, "
        "on every game with a line, morning line when we have "
        "one, DraftKings close when we do not. "
        "You need 52.4% to break even, and "
        f"{all_rate:.1%} on {len(all_spread)} games "
        f"is {sig_txt}. No proven edge yet. The last 7 days "
        "card is the same measure over a small recent sample, "
        "and the Yesterday card is just the latest day, one "
        "day is not a finding on its own.</p>"
           + _torvik_tracking_html())


def _daily_spread_chart_html():
    """Daily spread cover chart, directly under the banner
    (Dec 7, 2026, Ron: see if the model is trending more
    accurate, less, or stable).

    One dot per scored day with a market line: % of spread
    picks correct that day, with n in the tooltip. The green
    line is the trailing 7 calendar days, game weighted, the
    same measure as the Last 7 days card, so its last point
    matches that card. A dashed line marks the 52.4%
    breakeven. Inline SVG, no chart library, same pattern as
    the bankroll chart. Y runs 0% to 80% so the daily swing
    is readable. Days with no line are skipped, not plotted
    as zero. Dec 9, 2026, Ron: three series, three colors,
    plus a legend. Daily dots are blue, the 7-day line is
    green, breakeven is red dashed. Before this the dots and
    the 7-day line were both green, and the caption still
    said "blue dots".
    """
    if not SCORES_CSV.exists():
        return ""
    rows = read_csv(SCORES_CSV)
    def _cover(r):
        v = r.get("effective_cover")
        return v if v not in (None, "") else r.get("edge_cover")
    spread = [r for r in rows if _cover(r) not in (None, "")]
    if not spread:
        return ""
    # Dec 10, 2026: plot complete days only, same rule as the
    # banner. A partial day (Dec 9 at 1 of 2) would put a
    # wrong dot on the chart and drag its trailing 7-day
    # line away from the Last 7 days card.
    complete = _complete_scored_dates(spread, TODAY_STR)
    by_day = {}
    for r in spread:
        if r["game_date"] not in complete:
            continue
        by_day.setdefault(r["game_date"], []).append(
            int(_cover(r)))
    days = sorted(by_day)
    if len(days) < 2:
        return ""
    daily = []
    for d in days:
        wins = sum(by_day[d])
        daily.append((d, wins / len(by_day[d]), len(by_day[d]),
                      wins))
    rolling = []
    for d in days:
        end_dt = datetime.strptime(d, "%Y%m%d")
        start_ds = (end_dt - timedelta(days=6)).strftime("%Y%m%d")
        w = [r for r in spread
             if r["game_date"] in complete
             and start_ds <= r["game_date"] <= d]
        rolling.append(
            sum(int(_cover(r)) for r in w) / len(w))
    n = len(days)
    x0, x1, y0, y1 = 46.0, 592.0, 14.0, 212.0
    ymax = 0.80

    def _x(i):
        return x0 + (x1 - x0) * i / (n - 1)

    def _y(v):
        return y1 - (v / ymax) * (y1 - y0)

    grid = ""
    for gv in (0.0, 0.2, 0.4, 0.6, 0.8):
        grid += (f"<line x1=\"{x0:.1f}\" y1=\"{_y(gv):.1f}\" "
                 f"x2=\"{x1:.1f}\" y2=\"{_y(gv):.1f}\" "
                 "stroke=\"#232b36\"/>"
                 f"<text x=\"4\" y=\"{_y(gv) + 4:.1f}\" "
                 "font-size=\"11\" fill=\"#9aa7b4\">"
                 f"{gv:.0%}</text>")
    be_y = _y(0.524)
    daily_pts = " ".join(f"{_x(i):.1f},{_y(v):.1f}"
                         for i, (_, v, _, _) in enumerate(daily))
    roll_pts = " ".join(f"{_x(i):.1f},{_y(v):.1f}"
                        for i, v in enumerate(rolling))
    dots = ""
    for i, (d, v, cnt, wins) in enumerate(daily):
        dots += (f"<circle cx=\"{_x(i):.1f}\" cy=\"{_y(v):.1f}\" "
                 "r=\"4\" fill=\"#6ea8fe\">"
                 f"<title>{_fmt_date(d)}: {v:.1%}, "
                 f"{wins} of {cnt} games</title></circle>")
    mid = n // 2
    xlabels = ""
    for i in (0, mid, n - 1):
        anchor = ("start" if i == 0 else
                  "end" if i == n - 1 else "middle")
        xlabels += (f"<text x=\"{_x(i):.1f}\" y=\"{y1 + 16:.1f}\" "
                    f"font-size=\"11\" fill=\"#9aa7b4\" "
                    f"text-anchor=\"{anchor}\">"
                    f"{_fmt_date(days[i])}</text>")
    svg = (
        "<svg viewBox=\"0 0 600 240\" role=\"img\" "
        "aria-label=\"Spread picks correct by day, with a "
        "7-day rolling average and the 52.4 percent "
        "breakeven line\">"
        + grid +
        f"<line x1=\"{x0:.1f}\" y1=\"{be_y:.1f}\" "
        f"x2=\"{x1:.1f}\" y2=\"{be_y:.1f}\" stroke=\"#ff6b5e\" "
        "stroke-dasharray=\"5 4\"/>"
        f"<text x=\"{x1:.1f}\" y=\"{be_y - 5:.1f}\" "
        "font-size=\"11\" fill=\"#ff6b5e\" "
        "text-anchor=\"end\">Breakeven 52.4%</text>"
        f"<polyline points=\"{daily_pts}\" fill=\"none\" "
        "stroke=\"#6ea8fe\" stroke-width=\"1.5\" opacity=\"0.6\"/>"
        f"<polyline points=\"{roll_pts}\" fill=\"none\" "
        "stroke=\"#2fd673\" stroke-width=\"2.5\"/>"
        + dots + xlabels + "</svg>")
    lo = min(v for _, v, _, _ in daily)
    hi = max(v for _, v, _, _ in daily)
    last_start = (datetime.strptime(days[-1], "%Y%m%d")
                  - timedelta(days=6)).strftime("%Y%m%d")
    last_window = [r for r in spread
                   if last_start <= r["game_date"] <= days[-1]]
    last_wins = sum(int(_cover(r)) for r in last_window)
    legend = (
        "<div style=\"display:flex;flex-wrap:wrap;gap:16px;"
        "font-size:12px;color:#9aa7b4;margin:2px 0 8px\">"
        "<span><span style=\"display:inline-block;width:10px;"
        "height:10px;border-radius:50%;background:#6ea8fe;"
        "margin-right:5px\"></span>Each day</span>"
        "<span><span style=\"display:inline-block;width:18px;"
        "height:3px;background:#2fd673;vertical-align:middle;"
        "margin-right:5px\"></span>Trailing 7-day average</span>"
        "<span><span style=\"display:inline-block;width:18px;"
        "border-top:2px dashed #ff6b5e;vertical-align:middle;"
        "margin-right:5px\"></span>Breakeven 52.4%</span>"
        "</div>")
    return (
        "<div class=\"daily-chart\"><h3>Spread picks by day</h3>"
        + legend + svg +
        "<p class=\"note\">Blue dots are each day, with the "
        "number of games in the tooltip. The green line is the "
        "trailing 7-day average, the same measure as the Last "
        "7 days card. The dashed line is breakeven at 52.4%. "
        f"Latest 7-day rolling: {rolling[-1]:.1%} "
        f"({last_wins} of {len(last_window)} games). "
        f"Daily range: {lo:.1%} to {hi:.1%}. "
        + "</p></div>")


def _daily_ou_chart_html(ou):
    """Daily OU lean cover chart, its own chart under the
    Over/under scoreboard (Dec 14, 2026, Ron: if over/under
    has its own section it should have its own chart too;
    removed from the spread chart). Mirror of Spread picks
    by day: blue daily dots, green trailing 7-day line,
    red dashed breakeven. Complete days only. Appears once
    two scored OU days exist."""
    complete = _complete_scored_dates(ou, TODAY_STR)
    by_day = {}
    for r in ou:
        if r["game_date"] not in complete:
            continue
        by_day.setdefault(r["game_date"], []).append(
            int(r["effective_ou_cover"]))
    days = sorted(by_day)
    if len(days) < 2:
        return ("<p class=\"note\">OU leans by day chart "
                "starts once two scored OU days exist.</p>")
    daily = []
    for d in days:
        wins = sum(by_day[d])
        daily.append((d, wins / len(by_day[d]), len(by_day[d]), wins))
    rolling = []
    for d in days:
        end_dt = datetime.strptime(d, "%Y%m%d")
        start_ds = (end_dt - timedelta(days=6)).strftime("%Y%m%d")
        w = [r for r in ou if r["game_date"] in complete
             and start_ds <= r["game_date"] <= d]
        rolling.append(sum(int(r["effective_ou_cover"]) for r in w) / len(w))
    n = len(days)
    x0, x1, y0, y1 = 46.0, 592.0, 14.0, 212.0
    ymax = 0.80
    def _x(i):
        return x0 + (x1 - x0) * i / (n - 1)
    def _y(v):
        return y1 - (v / ymax) * (y1 - y0)
    grid = ""
    for gv in (0.0, 0.2, 0.4, 0.6, 0.8):
        grid += (f"<line x1=\"{x0:.1f}\" y1=\"{_y(gv):.1f}\" x2=\"{x1:.1f}\" y2=\"{_y(gv):.1f}\" stroke=\"#232b36\"/>"
                 f"<text x=\"4\" y=\"{_y(gv) + 4:.1f}\" font-size=\"11\" fill=\"#9aa7b4\">{gv:.0%}</text>")
    be_y = _y(0.524)
    daily_pts = " ".join(f"{_x(i):.1f},{_y(v):.1f}" for i, (_, v, _, _) in enumerate(daily))
    roll_pts = " ".join(f"{_x(i):.1f},{_y(v):.1f}" for i, v in enumerate(rolling))
    dots = ""
    for i, (d, v, cnt, wins) in enumerate(daily):
        dots += (f"<circle cx=\"{_x(i):.1f}\" cy=\"{_y(v):.1f}\" r=\"4\" fill=\"#6ea8fe\">"
                 f"<title>{_fmt_date(d)}: {v:.1%}, {wins} of {cnt} games</title></circle>")
    mid = n // 2
    xlabels = ""
    for i in (0, mid, n - 1):
        anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
        xlabels += (f"<text x=\"{_x(i):.1f}\" y=\"{y1 + 16:.1f}\" font-size=\"11\" fill=\"#9aa7b4\" text-anchor=\"{anchor}\">{_fmt_date(days[i])}</text>")
    svg = ("<svg viewBox=\"0 0 600 240\" role=\"img\" aria-label=\"Over/under leans correct by day, with a 7-day rolling average and the 52.4 percent breakeven line\">"
           + grid
           + f"<line x1=\"{x0:.1f}\" y1=\"{be_y:.1f}\" x2=\"{x1:.1f}\" y2=\"{be_y:.1f}\" stroke=\"#ff6b5e\" stroke-dasharray=\"5 4\"/>"
           + f"<text x=\"{x1:.1f}\" y=\"{be_y - 5:.1f}\" font-size=\"11\" fill=\"#ff6b5e\" text-anchor=\"end\">Breakeven 52.4%</text>"
           + f"<polyline points=\"{daily_pts}\" fill=\"none\" stroke=\"#6ea8fe\" stroke-width=\"1.5\" opacity=\"0.6\"/>"
           + f"<polyline points=\"{roll_pts}\" fill=\"none\" stroke=\"#2fd673\" stroke-width=\"2.5\"/>"
           + dots + xlabels + "</svg>")
    lo = min(v for _, v, _, _ in daily); hi = max(v for _, v, _, _ in daily)
    last_start = (datetime.strptime(days[-1], "%Y%m%d") - timedelta(days=6)).strftime("%Y%m%d")
    last_window = [r for r in ou if last_start <= r["game_date"] <= days[-1]]
    last_wins = sum(int(r["effective_ou_cover"]) for r in last_window)
    legend = ("<div style=\"display:flex;flex-wrap:wrap;gap:16px;font-size:12px;color:#9aa7b4;margin:2px 0 8px\">"
              "<span><span style=\"display:inline-block;width:10px;height:10px;border-radius:50%;background:#6ea8fe;margin-right:5px\"></span>Each day</span>"
              "<span><span style=\"display:inline-block;width:18px;height:3px;background:#2fd673;vertical-align:middle;margin-right:5px\"></span>Trailing 7-day average</span>"
              "<span><span style=\"display:inline-block;width:18px;border-top:2px dashed #ff6b5e;vertical-align:middle;margin-right:5px\"></span>Breakeven 52.4%</span></div>")
    return ("<div class=\"daily-chart\"><h3>OU leans by day</h3>" + legend + svg
            + "<p class=\"note\">Blue dots are each day, with the number of games in the tooltip. "
              "The green line is the trailing 7-day average, the same measure as the OU last 7 days card. "
              "The dashed line is breakeven at 52.4%. "
            + f"Latest 7-day rolling: {rolling[-1]:.1%} ({last_wins} of {len(last_window)} games). "
            + f"Daily range: {lo:.1%} to {hi:.1%}.</p></div>")


def _ou_scoreboard_html():
    """Over/under scoreboard (Dec 14, 2026, Ron: same
    scoreboard as the spread; Dec 15, 2026, Ron: just
    overall, last 7 days, and yesterday, the gap and
    total-error cards are gone). From effective_ou_cover
    in the scores file:
    morning ESPN market total when captured, pickcenter
    close total when not. Forward-only from Dec 14, 2026,
    the first forecasts carrying a model total. Daily chart
    mirrors Spread picks by day once two scored days exist.
    """
    rows = read_csv(SCORES_CSV) if SCORES_CSV.exists() else []
    ou = [r for r in rows
          if r.get("effective_ou_cover") not in (None, "")]
    head = "<h3>Over/under scoreboard</h3>"
    if not ou:
        return (head + "<p class=\"note\">Tracking starts "
                "Dec 14, 2026. Every scored game logs our model "
                "total against the market total, morning ESPN "
                "total when captured, DraftKings close total "
                "when not, the same way the spread record "
                "works. First results land after today's games "
                "finish. Last season's walk-forward test covered "
                "49.8% overall, below the 52.4% breakeven, so "
                "this is a log being built, not a proven "
                "edge.</p>")
    def _card(label, value, sub):
        return ("<div class=\"stat-card\"><div class=\"stat-label\">"
                f"{label}</div><div class=\"stat-value\">{value}"
                f"</div><div class=\"stat-sub\">{sub}</div></div>")
    def _rate_card(label, sub_rows, sub_suffix):
        if not sub_rows:
            return _card(label, "-", "No games yet")
        wins = sum(int(r["effective_ou_cover"]) for r in sub_rows)
        return _card(label, f"{wins / len(sub_rows):.1%}",
                     f"{wins} of {len(sub_rows)} {sub_suffix}")
    latest = _latest_complete_day(ou, TODAY_STR)
    end_dt = datetime.strptime(latest, "%Y%m%d")
    start_ds = (end_dt - timedelta(days=6)).strftime("%Y%m%d")
    recent = [r for r in ou if start_ds <= r["game_date"] <= latest]
    yesterday = [r for r in ou if r["game_date"] == latest]
    cards = ("<div class=\"stat-cards\">"
             + _rate_card("All OU leans", ou,
                          "games with a total")
             + _rate_card("OU last 7 days", recent,
                          f"games, {_fmt_date(start_ds)}-"
                          f"{_fmt_date(latest)}")
             + _rate_card(f"OU yesterday, {_fmt_date(latest)}",
                          yesterday, "games with a total")
             + "</div>")
    note = ("<p class=\"note\">An OU lean covers when the "
            "final combined score lands on our side of the "
            "market total: model total above the market means "
            "we lean Over, below means Under. Morning ESPN "
            "total when captured, DraftKings close total when "
            "not, tracked forward from Dec 14, 2026. Breakeven "
            "is 52.4%. Last season's walk-forward test covered "
            "49.8% overall, so no proven "
            "over/under edge yet. One day is a tiny sample, "
            "not a finding.</p>")
    return head + cards + note + _daily_ou_chart_html(ou)


def _signal_scoreboard_html():
    """Betting signals scoreboard (Dec 14, 2026, Ron: track
    that; Dec 15, 2026, Ron: cards off the page for now,
    tracking continues, re-add the call in
    predictions_section to bring them back).
    Six rules locked Dec 14, 2026 from the Dec 8-13
    discovery sample: sharp spread gap 10+, sharp total gap
    10+, fade 70%+ public total, sharp + model agree,
    line moves with public, moneyline sharp gap 10+. Cards show the forward
    record from Dec 14 onward, discovery sample in the
    sublabel, so the honest test is never mixed with the
    sample that suggested the rule. data/signal_scores.csv
    is rebuilt daily by track_signals.py."""
    path = DATA / "signal_scores.csv"
    rows = read_csv(path) if path.exists() else []
    head = "<h3>Betting signals</h3><p class=\"note\">Tap a signal for the plain-English version.</p>"
    note = ("<p class=\"note\">Six rules locked Dec 14, "
            "2026, tracked forward from that day. Sharp gap "
            "means money% and bets% disagree by 10+ points "
            "and we follow the money side. Fade public total "
            "means 70%+ of total bets on one side and we take "
            "the other. Sharp + model agree is a sharp spread "
            "gap toward the same side as our pick. Line moves "
            "with public is the spread moving toward the side "
            "with more bets. Moneyline sharp is the same gap "
            "in moneyline splits. The Dec 8-13 sample that "
            "suggested these rules is shown separately and "
            "does not count. Judge at a few hundred forward "
            "games, not daily. Breakeven is 52.4%. This record "
            "is Playbook splits; DraftKings splits track "
            "separately from Dec 28, 2026.</p>")
    explain = {
        "sharp_spread": "Money % is 10+ points higher than bet % on one team. Bigger bets on that side, follow it against the spread.",
        "sharp_total": "Same money vs bet gap on the over/under. Follow the money side.",
        "fade_public_total": "70%+ of bets on one side of the total. Bet the other side.",
        "sharp_model_agree": "Sharp spread gap pointing the same way as our model's pick. Two reads agreeing.",
        "move_with_public": "The spread moved toward the side most people are betting.",
        "ml_sharp": "Money % vs bet % gap of 10+ in moneyline bets. Graded on that team covering the spread.",
    }
    def _card(label, key):
        # Playbook record only here. DraftKings rows carry
        # source=draftkings and are tracked separately, never
        # blended into this record (Dec 29, 2026). Rows from
        # before the source column count as Playbook.
        pb_rows = [r for r in rows
                   if (r.get("source") or "playbook") == "playbook"]
        fwd = [int(r[key]) for r in pb_rows
               if r.get("phase") == "forward"
               and r.get(key) not in (None, "")]
        disc = [int(r[key]) for r in pb_rows
                if r.get("phase") == "discovery"
                and r.get(key) not in (None, "")]
        disc_txt = (f"Discovery Dec 8-13: {sum(disc)} of "
                    f"{len(disc)}" if disc else
                    "No discovery sample")
        if fwd:
            value = f"{sum(fwd) / len(fwd):.1%}"
            sub = (f"{sum(fwd)} of {len(fwd)} forward. "
                   + disc_txt)
        else:
            value = "-"
            sub = "Forward tracking starts Dec 14. " + disc_txt
        return ("<details class=\"stat-card\"><summary>"
                "<div "
                f"class=\"stat-label\">{label}</div><div "
                f"class=\"stat-value\">{value}</div><div "
                f"class=\"stat-sub\">{sub}</div></summary>"
                f"<p class=\"note\">{explain[key]}</p>"
                "</details>")
    cards = ("<div class=\"stat-cards\">"
             + _card("Sharp spread gap 10+", "sharp_spread")
             + _card("Sharp total gap 10+", "sharp_total")
             + _card("Fade public total 70%+",
                     "fade_public_total")
             + _card("Sharp + model agree",
                     "sharp_model_agree")
             + _card("Line moves with public",
                     "move_with_public")
             + _card("Moneyline sharp gap 10+", "ml_sharp")
             + "</div>")
    return head + cards + note


def _signal_games_html(rows):
    """Games showing a locked signal right now (Dec 14,
    2026, Ron: track games showing that signal, or any
    signal we deem to provide alpha, so we can potentially
    bet the games we think we have an edge on; key is
    identifying them before they happen). Same three locked
    rules as the Betting signals cards, applied to the
    latest Playbook grab for upcoming games. A watch list,
    not a bet slip: forward record is still being built
    and no signal is proven profitable yet. Dec 17, 2026,
    Ron: highlight a signal green when the betting data and
    the model point the same way. Spread and moneyline
    signals agree when they are on the same side as the
    model edge. Total signals agree when they are on the
    same side as the model total lean against the market
    total. Only the agreeing signal is highlighted, not
    the whole game, because another signal in the same
    game can disagree."""
    items = []
    for r in rows:
        game, _ev, _ts = _betting_for(r)
        if not game:
            continue
        splits = game.get("splits") or {}
        sp = splits.get("spread") or {}
        tp = splits.get("total") or {}
        bets_h = (sp.get("bets") or {}).get("homePercent")
        money_h = (sp.get("money") or {}).get("homePercent")
        bets_o = (tp.get("bets") or {}).get("overPercent")
        money_o = (tp.get("money") or {}).get("overPercent")
        total = (game.get("lines") or {}).get("total")
        home, away = r["home_short"], r["away_short"]
        edge = r.get("edge")

        def spread_agrees(home_side):
            return (edge not in (None, "") and float(edge) != 0
                    and home_side == (float(edge) > 0))

        def total_agrees(side):
            try:
                model_total = float(r["total"])
            except (KeyError, TypeError, ValueError):
                model_total = _model_total(r)[0]
            market_total = total
            if not isinstance(market_total, (int, float)):
                try:
                    market_total = float(r["market_total"])
                except (KeyError, TypeError, ValueError):
                    market_total = None
            if model_total is None or market_total is None:
                return False
            gap = model_total - market_total
            return gap != 0 and (side == "Over") == (gap > 0)

        sigs = []
        if (bets_h is not None and money_h is not None
                and abs(money_h - bets_h) >= 10):
            side = home if money_h > bets_h else away
            bets_s = bets_h if money_h > bets_h else 100 - bets_h
            money_s = money_h if money_h > bets_h else 100 - money_h
            sigs.append((
                f"Sharp spread: {side} ({money_s:.0f}% money vs {bets_s:.0f}% bets)",
                spread_agrees(money_h > bets_h)))
        if (bets_o is not None and money_o is not None
                and abs(money_o - bets_o) >= 10):
            side = "Over" if money_o > bets_o else "Under"
            bets_s = bets_o if money_o > bets_o else 100 - bets_o
            money_s = money_o if money_o > bets_o else 100 - money_o
            tot_txt = f" {total:g}" if total else ""
            sigs.append((
                f"Sharp total: {side}{tot_txt} ({money_s:.0f}% money vs {bets_s:.0f}% bets)",
                total_agrees(side)))
        ml = splits.get("moneyline") or {}
        ml_bets = (ml.get("bets") or {}).get("homePercent")
        ml_money = (ml.get("money") or {}).get("homePercent")
        if (ml_bets is not None and ml_money is not None
                and abs(ml_money - ml_bets) >= 10):
            side = home if ml_money > ml_bets else away
            bets_s = ml_bets if ml_money > ml_bets else 100 - ml_bets
            money_s = ml_money if ml_money > ml_bets else 100 - ml_money
            sigs.append((
                f"Moneyline sharp: {side} ({money_s:.0f}% money vs {bets_s:.0f}% bets)",
                spread_agrees(ml_money > ml_bets)))
        if (bets_h is not None and money_h is not None
                and abs(money_h - bets_h) >= 10
                and spread_agrees(money_h > bets_h)):
            side = home if money_h > bets_h else away
            sigs.append((f"Sharp + model agree: {side}", True))
        if bets_o is not None and (bets_o >= 70 or bets_o <= 30):
            fade = "Under" if bets_o >= 70 else "Over"
            pub = max(bets_o, 100 - bets_o)
            tot_txt = f" {total:g}" if total else ""
            sigs.append((
                f"Fade public total: {fade}{tot_txt} ({pub:.0f}% of bets on the other side)",
                total_agrees(fade)))
        if sigs:
            items.append((r, sigs))
    head = "<h3>Signal games</h3>"
    src_label = _splits_source_label()
    if not items:
        return (head + f"<p class=\"note\">No upcoming game is showing a locked signal in the latest betting grab ({src_label}). <span class=\"signal-agree\">Green signals agree with the model</span> when they appear: spread signals on the same side as the model edge, total signals on the same side as the model total lean.</p>")
    lis = ""
    for r, sigs in items:
        sig_html = "; ".join(
            f"<span class=\"signal-agree\">{html.escape(text)}</span>"
            if agrees else html.escape(text)
            for text, agrees in sigs)
        lis += (f"<li><strong>{html.escape(r['away_short'])} @ {html.escape(r['home_short'])}</strong> "
                f"({html.escape(fmt_tipoff(r['tipoff'], r['date']))}): "
                + sig_html + "</li>")
    return (head + f"<p class=\"note\">Upcoming games showing a locked signal in the latest betting grab ({src_label}), identified before tipoff. <span class=\"signal-agree\">Green signals agree with the model</span>: spread signals on the same side as the model edge, total signals on the same side as the model total lean. Watch list, not a bet slip: no signal is proven profitable yet and the forward record above is still being built.</p>"
            f"<ul>{lis}</ul>")


def _scorecard_html():
    """Live scorecard from data/prediction_scores.csv, if any.

    Same metrics as the backtests, with the game count beside
    each number. Returns an empty string when no predictions
    have been scored yet.
    """
    if not SCORES_CSV.exists():
        return ""
    rows = read_csv(SCORES_CSV)
    if not rows:
        return ""
    n = len(rows)
    acc = sum(int(r["correct_pick"]) for r in rows) / n
    brier = sum(float(r["brier"]) for r in rows) / n
    logloss = sum(float(r["logloss"]) for r in rows) / n
    model_mae = sum(float(r["model_abs_err"]) for r in rows) / n
    market_rows = [r for r in rows if r.get("market_abs_err")]
    market_mae = (sum(float(r["market_abs_err"])
                      for r in market_rows) / len(market_rows)
                  if market_rows else None)
    traps = [r for r in rows if r.get("trap") == "True"]
    trap_cover = None
    if traps:
        covered = [r for r in traps
                   if r.get("trap_dog_covers") != ""]
        if covered:
            trap_cover = (sum(int(r["trap_dog_covers"])
                              for r in covered) / len(covered))
    # Same-subset MAE: model MAE on only the games with a
    # captured morning line, the only fair comparison with
    # market MAE. The spread record above also uses the
    # DraftKings close when no morning line was captured,
    # so its game count is much larger.
    model_mae_subset = (sum(float(r["model_abs_err"])
                            for r in market_rows) / len(market_rows)
                        if market_rows else None)
    market_txt = (f"{market_mae:.2f} (n={len(market_rows)})"
                  if market_mae is not None else "-")
    model_subset_txt = (f"{model_mae_subset:.2f} "
                        f"(n={len(market_rows)})"
                        if model_mae_subset is not None else "-")
    # Date range and morning-line coverage for the intro
    # line. Computed, not hard-coded, so the line stays
    # right as the log grows.
    dates = sorted(r["game_date"] for r in rows
                   if r.get("game_date"))
    date_range_txt = ""
    if dates:
        date_range_txt = (f" Scored games run "
                          f"{_fmt_date(dates[0])} to "
                          f"{_fmt_date(dates[-1])}, 2026.")
    coverage_txt = (f" A morning line was captured for "
                    f"{len(market_rows)} of {n} scored games "
                    f"({len(market_rows) / n:.1%}). Games "
                    "without one use the DraftKings close in "
                    "the spread record when available.")
    n_trap_scored = (len([r for r in traps
                          if r.get("trap_dog_covers") != ""])
                     if traps else 0)
    if traps and n_trap_scored >= 10:
        trap_txt = (f"{len(traps)} scored, underdog cover "
                    f"{trap_cover:.1%}" if trap_cover is not None
                    else f"{len(traps)} scored")
    elif traps:
        # Watch list only: no headline rate below 10 scored
        # trap games; show the count and the CI instead.
        trap_sig = _edge_significance(trap_cover, n_trap_scored) \
            if trap_cover is not None else None
        ci = (f", 95% CI "
              f"{max(0.0, trap_sig['ci_low']):.0%}-"
              f"{min(1.0, trap_sig['ci_high']):.0%}" if trap_sig else "")
        trap_txt = (f"{n_trap_scored} scored, underdog covered "
                    f"{sum(1 for r in traps if r.get('trap_dog_covers') == '1')} "
                    f"of {n_trap_scored}{ci} "
                    f"(watch list, no headline rate below 10 scored trap games)")
    else:
        trap_txt = "0 scored"
    warn = ""
    if n < 100:
        warn = (f" Only {n} games scored so far, so do not draw a "
                "conclusion from this sample yet.")
    # Trap cover is a subsample of the scored games, so it
    # stays noisy long after the headline accuracy
    # stabilises: say so next to the numbers, not just in the
    # written report. Threshold is 10 scored trap games.
    small = []
    if traps and n_trap_scored < 10:
        small.append(
            f"trap cover is only {n_trap_scored} scored game"
            f"{'s' if n_trap_scored != 1 else ''}")
    if small:
        warn += (" " + " and ".join(small).capitalize()
                 + "; do not read it as a betting edge yet.")
    return ("<h3>How we are doing so far</h3>"
            "<p>This table checks how our guesses have done so far. "
            "We compare each guess to the final score."
            f"{date_range_txt}{coverage_txt} For comparison, "
            "here is last season's test (built on 2024-25, "
            "tested on 2025-26): accuracy 67.0%, Brier 0.2102, "
            "log loss 0.6074.</p>"
            "<div class=\"table-scroll\"><table class=\"preds\"><thead><tr><th>Metric</th>"
            "<th>What it means</th><th>Live</th></tr></thead><tbody>"
            f"<tr><td>Accuracy</td><td>How often we picked the winner. Higher is better.</td><td>{acc:.1%} (n={n})</td></tr>"
            f"<tr><td>Brier</td><td>How good our win chances were. Lower is better. 0 is perfect. Just guessing the usual home win rate scores about 0.23.</td><td>{brier:.4f}</td></tr>"
            f"<tr><td>Log loss</td><td>Like Brier, but it punishes us more when we are very sure and wrong. Lower is better.</td><td>{logloss:.4f}</td></tr>"
            f"<tr><td>Spread MAE, model (all scored)</td><td>On average, how many points our final score gap guess was off by.</td><td>{model_mae:.2f} (n={n})</td></tr>"
            f"<tr><td>Spread MAE, model (morning-line games only)</td><td>Same thing, but only for games where we captured the morning Vegas line, so the comparison is fair.</td><td>{model_subset_txt}</td></tr>"
            f"<tr><td>Spread MAE, market (morning-line games only)</td><td>On average, how many points the morning Vegas line was off by. Lower is better.</td><td>{market_txt}</td></tr>"
            f"<tr><td>Trap games</td><td>How often the underdog won the bet in trap games. Very few games so far, so do not read this as proof of anything.</td><td>{trap_txt}</td></tr>"
            "</tbody></table></div>"
            + _live_calibration_html()
            + f"<p class=\"note\">Full log in "
            "<a href=\"data/prediction_scores.csv\">"
            "prediction_scores.csv</a> and the written report in "
            "<a href=\"https://github.com/RD3-LIL/RonPom/blob/main/"
            "comparisons/live_predictions_scorecard.md\">"
            "live_predictions_scorecard.md</a>."
            f"{warn}</p>")


def _live_edge_text():
    """Live edge-cover line for matchup panels, computed
    from data/prediction_scores.csv the same way the
    scorecard does (|edge| >= 3 games)."""
    if not SCORES_CSV.exists():
        return ("Win/loss picks and spread magnitudes are both "
                "backtested (2025-26: model MAE 10.39, market 8.86), "
                "and there is no proven betting edge yet "
                "(no scored games).")
    rows = read_csv(SCORES_CSV)
    edge_rows = [r for r in rows
                 if r.get("edge") and abs(float(r["edge"])) >= 3
                 and r.get("edge_cover") != ""]
    if not edge_rows:
        return ("Win/loss picks and spread magnitudes are both "
                "backtested (2025-26: model MAE 10.39, market 8.86), "
                "and there is no proven betting edge yet "
                "(no scored edge games).")
    rate = (sum(int(r["edge_cover"]) for r in edge_rows)
            / len(edge_rows))
    sig = _edge_significance(rate, len(edge_rows))
    sig_txt = ""
    if sig is not None:
        sig_txt = ("not significant" if sig["p"] >= 0.05
                   else "significant")
    return (f"Win/loss picks and spread magnitudes are both "
            f"backtested (2025-26: model MAE 10.39, market 8.86), "
            f"and there is no proven betting edge: live "
            f"edge cover is {rate:.1%} (n={len(edge_rows)}) vs the "
            f"52.4% breakeven"
            + (f" ({sig_txt})" if sig_txt else "") + ".")


def _clash_lines(a, h, ra, rh):
    """One or two plain-English lines on the key clash,
    from the ranks only: elite offense vs weak defense,
    and a tempo clash. No invented narrative."""
    lines = []
    for att, att_r, dfn, dfn_r in ((a, ra, h, rh), (h, rh, a, ra)):
        ao, dd = att_r.get("adj_o"), dfn_r.get("adj_d")
        if ao is not None and ao <= 25 and dd is not None and dd >= 100:
            lines.append(f"{att} brings an elite offense (AdjO "
                         f"#{ao}) against {dfn}'s #{dd}-ranked "
                         f"defense.")
    if not lines:
        for att, att_r, dfn, dfn_r in ((a, ra, h, rh), (h, rh, a, ra)):
            ao, dd = att_r.get("adj_o"), dfn_r.get("adj_d")
            if ao is not None and ao <= 50 and dd is not None and dd >= 200:
                lines.append(f"{att} has a strong offense (AdjO "
                             f"#{ao}) against {dfn}'s #{dd}-ranked "
                             f"defense.")
    ta, th = ra.get("adj_t"), rh.get("adj_t")
    if ta is not None and th is not None:
        if ta <= 50 and th >= 316:
            lines.append(f"Tempo clash: {a} plays fast (AdjT "
                         f"#{ta}), {h} plays slow (AdjT #{th}).")
        elif th <= 50 and ta >= 316:
            lines.append(f"Tempo clash: {h} plays fast (AdjT "
                         f"#{th}), {a} plays slow (AdjT #{ta}).")
    return lines[:2]


def _matchup_team_col(team):
    """One side of a matchup panel: record, Torvik, percentile
    bars, key players, recent form. Links are root-relative
    (the panel lives on index.html)."""
    d = (TEAM_SEASONS.get(team) or {}).get("2026-27")
    slug = team_slug(team)
    name_html = (f"<a href=\"teams/{slug}.html\">"
                 f"{html.escape(team)}</a>")
    if not d:
        return (f"<div><p class=\"matchup-team\">{name_html}</p>"
                "<p>No ratings for this team.</p></div>")
    r = d["row"]
    w, l = d["record"]
    ranks = (SEASON_RANKS.get("2026-27") or {})
    rk = {k: (ranks.get(k) or {}).get(team) for k in
          ("adj_o", "adj_d", "adj_t", "luck", "sos")}
    tv = _torvik_rank(team)
    head = (f"<p class=\"matchup-team\">{name_html}</p>"
            f"<p class=\"hero-meta\">{w}-{l} (D1) &middot; "
            f"Rank #{r['rank']} &middot; Net "
            f"{_clean_zero_disp(r['net'])}"
            + (f" &middot; Torvik #{tv}" if tv is not None else
               " &middot; Torvik &mdash;") + "</p>")
    return {"head": head, "row": r, "ranks": rk, "torvik": tv,
            "record": (w, l)}


# Betting data, Dec 8 2026. Display only, the model spread never
# changes because of it. Loaded from the latest files in
# data/betting-history/, written 3x a day by the betting-data
# workflow (Playbook splits, PropLine Pinnacle slim). If no
# file exists yet, every matchup just shows "No betting data
# yet", so a build without betting history still works.
_BETTING_ALIASES = {
    "kansas city": "umkc", "long island": "liu",
    "ualbany": "albany", "s dakota st": "south dakota",
    "n dakota st": "north dakota",
    "n'western st": "northwestern",
    # Dec 11, 2026: the apostrophe key above can never be
    # looked up, normalisation strips apostrophes first, so
    # the corrected spelling the validator uses is added.
    "nwestern st": "northwestern",
    "miss valley st": "mississippi valley",
    "uconn": "connecticut",
    # Dec 9, 2026, matcher fix: Playbook lists George
    # Washington as "GW Revolutionaries", PropLine as
    # "George Washington". The "g" expansion covers the
    # PropLine spelling, this alias covers the Playbook one.
    "g washington": "gw",
    # Precautionary, Dec 9, 2026: no UL Monroe game in the
    # Dec 8 or Dec 9 book files to check against, but
    # PropLine-style names spell it out, so if a book lists
    # "Louisiana Monroe Warhawks" this still matches. The
    # raw substring already matches "UL Monroe Warhawks".
    "ul monroe": "louisiana monroe",
    # Dec 9, 2026, same matcher fix, found by testing the
    # fix against the Dec 9 noon files: the books spell
    # these out while our shorts abbreviate them, and the
    # 3-letter token rule blocks the short fallback.
    # Verified in the Dec 8/9 book files: "Massachusetts
    # Minutemen" (UMass), "Tenn-Martin Skyhawks" and
    # "Tennessee-Martin" (UT Martin), "Arkansas-Pine Bluff
    # Golden Lions" (AR-Pine Bluff), "East Tennessee St
    # Buccaneers" (ETSU), "Florida Atlantic Owls" (FAU),
    # "Loyola Marymount" (LMU). FGCU and MTSU are
    # precautionary, no game in the Dec 8/9 files to check,
    # same pattern as UL Monroe above.
    "umass": "massachusetts",
    "ut martin": "martin",
    "ar pine bluff": "arkansas pine bluff",
    "etsu": "east tennessee",
    "fau": "florida atlantic",
    "lmu": "loyola marymount",
    "fgcu": "florida gulf coast",
    "mtsu": "middle tennessee",
    # Dec 9, 2026, validator catch: the books list
    # "SIU-Edwardsville", our short is "SIUE", and the
    # 3-letter token rule blocks "siue" from matching it.
    "siue": "siu edwardsville",
    # Dec 9, 2026, validator catch: Playbook lists the away
    # team as "Fort Wayne Mastodons" with no Purdue, so
    # "Purdue FW" never matched and the panel hid real data.
    "purdue fw": "fort wayne",
}
_BETTING_CACHE = {}

# Abbreviations in our short names, expanded to the words
# the books use. Dec 9, 2026: "nc" is not a substring of
# "North Carolina A&T Aggies" and "sf" is not a substring of
# "Stephen F. Austin Lumberjacks", so those games showed
# "No betting data yet" while real data existed.
# Dec 11, 2026: expansion now applies to every token, on
# both the short and the book side, matching the validator.
# "gw", "mt", and "umass" were added then: the validator
# expands them (GW is George Washington, Mt. is Mount, as
# in the Dec 9 validator fix), and the page only covered
# some of those spellings through aliases.
_BETTING_EXPANSIONS = {
    "s": "southern", "n": "northern", "e": "eastern",
    "w": "western", "se": "southeast", "ne": "northeast",
    "nw": "northwest", "sw": "southwest",
    "nc": "north carolina", "sc": "south carolina",
    "sf": "stephen f",
    # Added Dec 9, 2026, same matcher fix: the 3-letter
    # token rule would otherwise break these. "c" is only
    # ever Central (Arkansas, Connecticut, Michigan),
    # "ca" only Cal Baptist, "ga" only Georgia Southern
    # (and Georgia State, same expansion), "md" only
    # Maryland Eastern Shore, "g" only George Washington.
    # Verified against the Dec 8 book files: "Georgia
    # Southern Eagles", "Maryland Eastern Shore Hawks",
    # "Cal Baptist Lancers" / "California Baptist".
    "c": "central", "ca": "cal", "ga": "georgia",
    "md": "maryland", "g": "george",
    "gw": "george washington", "mt": "mount",
    "umass": "massachusetts",
}


def _betting_norm(s):
    return " ".join(
        (s or "").lower().replace("'", "").replace(".", "")
        .replace("-", " ").split())


def _betting_raw_tokens(s):
    """Lowercase word tokens: apostrophes and dots dropped
    ("St John's" -> "st johns"), other punctuation becomes
    a word break ("SIU-Edwardsville" -> "siu edwardsville",
    "NC A&T" -> "nc a t"). Same tokenisation as the
    validator, Dec 11, 2026."""
    s = (s or "").lower().replace("'", "").replace(".", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return s.split()


def _betting_name_tokens(s):
    """Word tokens with "st", "state", and "saint" collapsed
    to one token (position cannot tell State from Saint, and
    no two D1 teams differ only on that with the same other
    words), and abbreviations expanded to the words the
    books use, on either side of the match."""
    out = []
    for t in _betting_raw_tokens(s):
        if t in ("st", "state", "saint"):
            out.append("st")
        elif t in _BETTING_EXPANSIONS:
            out.extend(_BETTING_EXPANSIONS[t].split())
        else:
            out.append(t)
    return out


def _betting_expand(short):
    """Expanded token form of a short name, for display and
    debugging. Matching itself uses _betting_name_tokens."""
    return " ".join(_betting_name_tokens(short))


def _betting_tokens_match(short_toks, full_toks):
    """True if every short token matches a full token, in
    order. A short token matches a full token when it is
    equal to it or a prefix of it ("se" matches "southeast"
    before expansion, "tenn" matches "tennessee"), or when
    a full token of 3 or more letters is a prefix of the
    short token (the book writes "Chi" or "Mich" where we
    write "Chicago" or "Michigan"), or when a two-letter
    token is the initials of two consecutive full tokens
    ("sc" matches "south carolina"). Every token must
    match: one token on its own is never enough."""
    i = 0
    for t in short_toks:
        matched = False
        while i < len(full_toks):
            f = full_toks[i]
            if f == t or f.startswith(t):
                i += 1
                matched = True
                break
            if len(f) >= 3 and t.startswith(f):
                i += 1
                matched = True
                break
            if (len(t) == 2 and i + 1 < len(full_toks)
                    and f[0] == t[0]
                    and full_toks[i + 1][0] == t[1]):
                i += 2
                matched = True
                break
            i += 1
        if not matched:
            return False
    return True


def _betting_name_matches(short, full):
    """True if a short name identifies a full team name.

    Dec 11, 2026, Daily update run #25 failure: this used
    to match on a substring, the expanded form, an alias,
    or the FIRST TOKEN alone when it was at least 3 letters.
    That last fallback was the bug. "NC State" expands to
    "north carolina state", so its first token "north"
    matched any North team in the book files; "North
    Florida" matched on "north" and "South Dakota" on
    "south". The page therefore put another game's
    Pinnacle line and betting points on the UNC Greensboro @ NC
    State panel, and betting data on North Florida @ South
    Dakota, a game that was not in the Playbook file at
    all. The validator's stricter matcher recomputed both
    panels differently and failed the build, correctly.

    The rule now is the validator's rule in effect: every
    token of the short name must match a token of the
    book's full name, in order (equal, prefix, book
    abbreviation prefix, or two-letter initials), with
    st/state/saint collapsed, abbreviations expanded, and
    the curated alias table above trusted as an alternative
    spelling. Do not re-add a first-token or substring-only
    fallback: a directional word alone identifies nobody.
    """
    s_toks = _betting_name_tokens(short)
    f_toks = _betting_name_tokens(full)
    if not s_toks or not f_toks:
        return False
    if " ".join(s_toks) in " ".join(f_toks):
        return True
    if _betting_tokens_match(s_toks, f_toks):
        return True
    # Phrase alias, looked up on the raw (unexpanded)
    # tokens, because the table's keys use the "st"
    # spelling. Aliases are curated mappings, so they are
    # trusted: "purdue fw" is the Fort Wayne Mastodons,
    # "g washington" is GW, "siue" is SIU-Edwardsville.
    alias = _BETTING_ALIASES.get(
        " ".join(_betting_raw_tokens(short)))
    if alias and _betting_tokens_match(
            _betting_name_tokens(alias), f_toks):
        return True
    return False


def _betting_flip_playbook(game):
    """Flip a Playbook game listed with home/away swapped back
    to the prediction row's home perspective. Neutral-site
    games are often listed that way in the books: Dec 9, 2026,
    Duquesne @ Robert Morris, both Playbook and PropLine list
    Duquesne as home, even though Robert Morris is the home
    team in our data. Without this flip the site reads the
    market line backwards (the Market tile showed -9.5 for a
    game the market had Duquesne by 9.5), the Bets and Money
    bars name the wrong side, and the points compare Pinnacle
    against a flipped market, so it claimed Pinnacle was
    moving towards our model when it was further away than
    the market. Returns a copy with home/away swapped in the
    lines and the splits; totals are symmetric and unchanged.
    PropLine events are NOT flipped here: the Pinnacle line
    is flipped where it is read (_betting_html,
    _matchup_summary_html, _betting_pinnacle), because the
    slim file stores only ml_home and a swap would lose it."""
    import copy as _copy
    g = _copy.deepcopy(game)
    lines = g.get("lines") or {}
    for _key in ("spread", "moneyline"):
        _sub = lines.get(_key) or {}
        if "home" in _sub and "away" in _sub:
            _sub["home"], _sub["away"] = _sub["away"], _sub["home"]
    splits = g.get("splits") or {}
    for _sub in splits.values():
        for _part in ("bets", "money"):
            _d = (_sub or {}).get(_part) or {}
            if "homePercent" in _d and "awayPercent" in _d:
                _d["homePercent"], _d["awayPercent"] = (
                    _d["awayPercent"], _d["homePercent"])
    _ht, _at = g.get("homeTeamName"), g.get("awayTeamName")
    g["homeTeamName"], g["awayTeamName"] = _at, _ht
    return g


def _dk_num(v):
    return float(v) if isinstance(v, (int, float)) else None


def _dk_to_playbook_game(g):
    """Adapt one PropLine DraftKings splits game to the
    Playbook game shape the display and signal code already
    read (Dec 29, 2026, Ron approved wiring DK splits in as
    their own separately tracked source). DraftKings is one
    book's customers, Playbook aggregates about 8-13 books;
    the shape is shared, the records never are. Missing
    markets, sides, or percents become None, never a crash.
    A missing side percent is filled as 100 minus the other
    side when only one side is present."""
    if not isinstance(g, dict):
        return None
    markets = g.get("markets") or {}

    def sel(market, side):
        for o in markets.get(market) or []:
            if isinstance(o, dict) and o.get("side") == side:
                return o
        return {}

    def pcts(market, side_a, side_b, key_a, key_b):
        a = _dk_num(sel(market, side_a).get("bets_pct"))
        b = _dk_num(sel(market, side_b).get("bets_pct"))
        ma = _dk_num(sel(market, side_a).get("handle_pct"))
        mb = _dk_num(sel(market, side_b).get("handle_pct"))
        if a is None and b is not None:
            a = 100 - b
        if b is None and a is not None:
            b = 100 - a
        if ma is None and mb is not None:
            ma = 100 - mb
        if mb is None and ma is not None:
            mb = 100 - ma
        return {"bets": {key_a: a, key_b: b},
                "money": {key_a: ma, key_b: mb}}

    commence = g.get("commence_time") or ""
    total_point = _dk_num(sel("total", "over").get("point"))
    if total_point is None:
        total_point = _dk_num(sel("total", "under").get("point"))
    return {
        "source": "draftkings",
        "homeTeamName": g.get("home_team") or "",
        "awayTeamName": g.get("away_team") or "",
        "date": commence[:10],
        "startTime": commence,
        "event_id": g.get("event_id"),
        "lines": {
            "spread": {
                "home": _dk_num(sel("spread", "home").get("point")),
                "away": _dk_num(sel("spread", "away").get("point")),
            },
            "total": total_point,
            "totalPrice": {
                "over": _dk_num(sel("total", "over").get("price")),
                "under": _dk_num(sel("total", "under").get("price")),
            },
            "moneyline": {
                "home": _dk_num(sel("moneyline", "home").get("price")),
                "away": _dk_num(sel("moneyline", "away").get("price")),
            },
        },
        "splits": {
            "spread": pcts("spread", "home", "away",
                           "homePercent", "awayPercent"),
            "total": pcts("total", "over", "under",
                          "overPercent", "underPercent"),
            "moneyline": pcts("moneyline", "home", "away",
                              "homePercent", "awayPercent"),
        },
    }


def _dk_games(payload):
    games = (payload or {}).get("games") or []
    out = [_dk_to_playbook_game(g) for g in games]
    return [g for g in out if g]


def _choose_splits_source(pb_ts, dk_ts):
    """Freshest splits source wins for display: DraftKings
    when its latest grab is newer than Playbook's latest,
    else Playbook. Tracking stays separate by source either
    way; this only picks what the page shows."""
    if dk_ts and (not pb_ts or dk_ts > pb_ts):
        return "draftkings"
    return "playbook"


def _splits_source_label():
    """Visible source label with grab time, for example
    'DraftKings splits, grabbed Dec 29, 12:01 UTC'."""
    _load_betting()
    source = _BETTING_CACHE.get("source", "playbook")
    ts = _BETTING_CACHE.get("ts", "")
    name = ("DraftKings splits" if source == "draftkings"
            else "Playbook splits")
    if len(ts) >= 14:
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        try:
            when = (f"{months[int(ts[5:7]) - 1]} {int(ts[8:10])}, "
                    f"{ts[11:13]}:{ts[13:15]} UTC")
            return f"{name}, grabbed {when}"
        except (ValueError, IndexError):
            pass
    return name


def _load_betting():
    """Freshest splits list + PropLine slim list. Returns
    (splits_list, propline_list, timestamp) where the splits
    list is DraftKings (adapted to Playbook shape) when its
    latest grab is newer than Playbook's, else Playbook.
    Each game carries a source field. Cached."""
    if _BETTING_CACHE:
        return (_BETTING_CACHE["pb"], _BETTING_CACHE["pp"],
                _BETTING_CACHE["ts"])
    pb, dk, pp = [], [], []
    pb_ts = dk_ts = ""
    try:
        pb_files = sorted((DATA / "betting-history" /
                           "playbook_splits").glob("*.json"))
        if pb_files:
            pb_ts = pb_files[-1].stem
            pb = json.loads(pb_files[-1].read_text()).get("data", []) or []
            for g in pb:
                if isinstance(g, dict):
                    g.setdefault("source", "playbook")
    except (OSError, ValueError):
        pass
    try:
        dk_files = sorted((DATA / "betting-history" / "propline" /
                           "dk_splits").glob("*.json"))
        if dk_files:
            dk_ts = dk_files[-1].stem
            dk = _dk_games(json.loads(dk_files[-1].read_text()))
    except (OSError, ValueError):
        pass
    source = _choose_splits_source(pb_ts, dk_ts)
    games, ts = (dk, dk_ts) if source == "draftkings" else (pb, pb_ts)
    if not games and (pb or dk):
        # Chosen source file was empty or unreadable; show
        # the other source rather than no splits at all.
        games, ts, source = ((pb, pb_ts, "playbook") if dk_ts and not dk
                             else (dk, dk_ts, "draftkings"))
    try:
        pp_files = sorted((DATA / "betting-history" /
                           "propline").glob("*.json"))
        if pp_files:
            pp = json.loads(pp_files[-1].read_text())
    except (OSError, ValueError):
        pass
    _BETTING_CACHE["pb"], _BETTING_CACHE["pp"] = games, pp
    _BETTING_CACHE["ts"] = ts
    _BETTING_CACHE["source"] = source
    return games, pp, ts


def _betting_for(r):
    """(playbook_game, propline_event, ts) for one prediction,
    or (None, None, ts). Matches by short name against the
    books' full team names, in either home/away order, so
    neutral-site listings that swap home and away still match."""
    pb, pp, ts = _load_betting()
    if not pb:
        return None, None, ts
    hs, aws = r.get("home_short", ""), r.get("away_short", "")
    game = None
    for g in pb:
        ht, at = g.get("homeTeamName", ""), g.get("awayTeamName", "")
        if (_betting_name_matches(hs, ht)
                and _betting_name_matches(aws, at)):
            game = g
            break
        if (_betting_name_matches(hs, at)
                and _betting_name_matches(aws, ht)):
            # Book lists the game swapped (neutral site):
            # flip it back to our home perspective.
            game = _betting_flip_playbook(g)
            break
    ev = None
    for e in pp:
        ht, at = e.get("home_team", ""), e.get("away_team", "")
        if (_betting_name_matches(hs, ht)
                and _betting_name_matches(aws, at)):
            ev = e
            break
        if (_betting_name_matches(hs, at)
                and _betting_name_matches(aws, ht)):
            ev = e
            break
    return game, ev, ts


def _betting_morning_line(r, game):
    """Earliest Playbook market line for this game today, so
    the story can say whether the line is moving towards or
    away from our model spread. Returns (morning_home_spread,
    morning_ts) or (None, None). Today is the date on the
    latest file, so a 6:30 AM grab is the morning baseline
    and noon / 5:30 PM grabs are the movement."""
    try:
        pb, _pp, ts = _load_betting()
    except Exception:
        return None, None
    if not ts:
        return None, None
    day = ts[:10]
    source = (game or {}).get("source") or _BETTING_CACHE.get(
        "source", "playbook")
    subdir = (("propline", "dk_splits") if source == "draftkings"
              else ("playbook_splits",))
    try:
        files = sorted((DATA / "betting-history").joinpath(
            *subdir).glob(f"{day}*.json"))
    except OSError:
        return None, None
    if len(files) < 2:
        return None, None
    hs, aws = r.get("home_short", ""), r.get("away_short", "")
    try:
        payload = json.loads(files[0].read_text())
        first = (_dk_games(payload) if source == "draftkings"
                 else payload.get("data", []) or [])
    except (OSError, ValueError):
        return None, None
    for g in first:
        ht, at = g.get("homeTeamName", ""), g.get("awayTeamName", "")
        if (_betting_name_matches(hs, ht)
                and _betting_name_matches(aws, at)):
            line = (g.get("lines") or {}).get("spread") or {}
            if line.get("home") is not None:
                return float(line["home"]), files[0].stem
        if (_betting_name_matches(hs, at)
                and _betting_name_matches(aws, ht)):
            # Book lists the game swapped (neutral site):
            # the morning line flips sign with it.
            line = (g.get("lines") or {}).get("spread") or {}
            if line.get("home") is not None:
                return -float(line["home"]), files[0].stem
    return None, None


_BETTING_DAY_CACHE = {}

def _betting_day(day):
    """Betting snapshots for one game date, for the past-games
    log. day is YYYYMMDD. Returns (latest Playbook list,
    latest PropLine list, earliest Playbook list that day).
    Betting collection started Dec 8, 2026, so earlier dates
    return empty lists. Cached per date."""
    if day in _BETTING_DAY_CACHE:
        return _BETTING_DAY_CACHE[day]
    iso = f"{day[:4]}-{day[4:6]}-{day[6:8]}"
    pb_last, pp_last, pb_first = [], [], []
    try:
        pb_files = sorted((DATA / "betting-history" /
                           "playbook_splits").glob(f"{iso}*.json"))
        dk_files = sorted((DATA / "betting-history" / "propline" /
                           "dk_splits").glob(f"{iso}*.json"))
        source = _choose_splits_source(
            pb_files[-1].stem if pb_files else "",
            dk_files[-1].stem if dk_files else "")
        files = dk_files if source == "draftkings" else pb_files
        if files:
            def _games(path):
                payload = json.loads(path.read_text())
                if source == "draftkings":
                    return _dk_games(payload)
                games = payload.get("data", []) or []
                for g in games:
                    if isinstance(g, dict):
                        g.setdefault("source", "playbook")
                return games
            pb_first = _games(files[0])
            pb_last = _games(files[-1])
    except (OSError, ValueError):
        pass
    try:
        pp_files = sorted((DATA / "betting-history" /
                           "propline").glob(f"{iso}*.json"))
        if pp_files:
            pp_last = json.loads(pp_files[-1].read_text())
    except (OSError, ValueError):
        pass
    out = (pb_last, pp_last, pb_first)
    _BETTING_DAY_CACHE[day] = out
    return out


def _betting_for_lists(r, pb, pp):
    """Same team matching as _betting_for, but against the
    lists passed in, so a past game can use that day's
    snapshots instead of the latest ones."""
    hs, aws = r.get("home_short", ""), r.get("away_short", "")
    game = None
    for g in pb:
        ht, at = g.get("homeTeamName", ""), g.get("awayTeamName", "")
        if (_betting_name_matches(hs, ht)
                and _betting_name_matches(aws, at)):
            game = g
            break
        if (_betting_name_matches(hs, at)
                and _betting_name_matches(aws, ht)):
            # Book lists the game swapped (neutral site):
            # flip it back to our home perspective.
            game = _betting_flip_playbook(g)
            break
    ev = None
    for e in pp:
        ht, at = e.get("home_team", ""), e.get("away_team", "")
        if ((_betting_name_matches(hs, ht)
                and _betting_name_matches(aws, at))
                or (_betting_name_matches(hs, at)
                    and _betting_name_matches(aws, ht))):
            ev = e
            break
    return game, ev


def _betting_pinnacle(r, ev):
    """Pinnacle home spread for one game, flipped to home
    perspective when PropLine lists the teams the other
    way round. None when there is no Pinnacle line."""
    if not ev:
        return None
    books = ev.get("books") or {}
    if "pinnacle" not in books:
        return None
    pin = books["pinnacle"].get("spread_home")
    if pin is None:
        return None
    home, away = r.get("home_short", ""), r.get("away_short", "")
    if (_betting_name_matches(away, ev.get("home_team", ""))
            and not _betting_name_matches(home, ev.get("home_team", ""))):
        pin = -pin
    return pin


# The four books the PropLine collector saves on every grab
# (free-odds-test/collect_betting.py slim_propline). Dec 18,
# 2026, Ron: show all four book lines on Predictions, not
# just Pinnacle. Display only, like the rest of the betting
# data, never a model input.
_BOOKS = (("pinnacle", "Pinnacle"), ("draftkings", "DraftKings"),
          ("fanduel", "FanDuel"), ("betmgm", "BetMGM"))


def _book_lines(r, ev):
    """{book_key: (spread, total)} for the four saved books,
    spread in home perspective (negative = home favored),
    flipped when PropLine lists the teams the other way
    round. Totals are symmetric, no flip. Missing pieces
    are None."""
    out = {}
    if not ev:
        return out
    books = ev.get("books") or {}
    home, away = r.get("home_short", ""), r.get("away_short", "")
    swapped = (_betting_name_matches(away, ev.get("home_team", ""))
               and not _betting_name_matches(home,
                                             ev.get("home_team", "")))
    for key, _label in _BOOKS:
        book = books.get(key) or {}
        spread = book.get("spread_home")
        if spread is not None:
            spread = float(spread)
            if swapped:
                spread = -spread
        total = book.get("total")
        total = float(total) if isinstance(total, (int, float)) else None
        out[key] = (spread, total)
    return out


def _fav_text(val, home, away):
    """Who a home-perspective spread favors, in plain words.
    Negative means home favored, positive means away."""
    if val is None:
        return "no line"
    val = float(val)
    if abs(val) < 0.05:
        return "pick'em"
    return f"{home if val < 0 else away} by {abs(val):.1f}"


def _betting_points(r, bets_h, money_h, pin, model_h, mkt_h, morning):
    """All the betting data for our pick, laid out plain.

    Dec 11, 2026, Ron: the betting grade is gone. No score,
    no letter, no overarching confidence call. Just every
    signal, grouped good / bad / neutral for our pick (the
    model side vs the market), with the numbers on each line
    so he can judge it himself. Signals: sharp money gap,
    public crowd, Pinnacle vs model and market, and line
    movement since this morning. Same thresholds the old
    grade used, only the grouping is left. Display only,
    never an input to the ratings or picks.
    Returns (our_name or None, {"good": [...], "bad": [...],
    "neutral": [...]})."""
    home, away = r["home_short"], r["away_short"]
    pts = {"good": [], "bad": [], "neutral": []}
    if model_h is None or mkt_h is None or abs(model_h - float(mkt_h)) < 1.0:
        pts["neutral"].append(
            "Model and market basically agree, so there is no "
            "clear side to judge the betting data against.")
        if bets_h is not None and money_h is not None:
            pts["neutral"].append(
                f"Bets and money: {max(bets_h, 100 - bets_h):.0f}% "
                f"of bets and {max(money_h, 100 - money_h):.0f}% "
                f"of money on "
                f"{home if bets_h >= 50 else away}.")
        if pin is not None:
            pts["neutral"].append(
                f"Pinnacle: {_fav_text(pin, home, away)}, market "
                f"{_fav_text(mkt_h, home, away)}.")
        else:
            pts["neutral"].append("Pinnacle: no line yet.")
        if morning is not None and mkt_h is not None:
            pts["neutral"].append(
                f"Line move: market was {_fav_text(morning, home, away)} "
                f"this morning, now {_fav_text(mkt_h, home, away)}.")
        return None, pts
    our_side = "home" if model_h < float(mkt_h) else "away"
    our = home if our_side == "home" else away
    # Sharp money gap and public crowd, on our side.
    if bets_h is not None and money_h is not None:
        bets_our = bets_h if our_side == "home" else 100 - bets_h
        money_our = money_h if our_side == "home" else 100 - money_h
        gap = money_our - bets_our
        txt = (f"Sharp money: {money_our:.0f}% of money vs "
               f"{bets_our:.0f}% of bets on {our} (gap {gap:+.0f}).")
        pts["good" if gap >= 5 else "bad" if gap <= -5
            else "neutral"].append(txt)
        if bets_our >= 70:
            pts["bad"].append(
                f"Public bets: {bets_our:.0f}% on {our}, crowded "
                f"on our side.")
        elif bets_our <= 30:
            pts["good"].append(
                f"Public bets: only {bets_our:.0f}% on {our}, "
                f"we are not with the public.")
        else:
            pts["neutral"].append(
                f"Public bets: {bets_our:.0f}% on {our}, not "
                f"crowded either way.")
    else:
        pts["neutral"].append("Bets and money: no splits yet.")
    # Pinnacle vs model and market.
    if pin is not None:
        d_pin = abs(float(pin) - model_h)
        d_mkt = abs(float(mkt_h) - model_h)
        base = (f"Pinnacle: {_fav_text(pin, home, away)}, model "
                f"{_fav_text(model_h, home, away)}, market "
                f"{_fav_text(mkt_h, home, away)}")
        if d_pin < d_mkt - 0.05:
            pts["good"].append(base + ", Pinnacle is closer to our model.")
        elif d_pin > d_mkt + 0.5:
            pts["bad"].append(base + ", Pinnacle is further from our model than the market.")
        else:
            pts["neutral"].append(base + ", Pinnacle is with the market.")
    else:
        pts["neutral"].append("Pinnacle: no line yet.")
    # Line movement, morning to now.
    if morning is not None:
        base = (f"market was {_fav_text(morning, home, away)} "
                f"this morning, now {_fav_text(mkt_h, home, away)}, "
                f"model {_fav_text(model_h, home, away)}")
        if abs(float(mkt_h) - model_h) < abs(float(morning) - model_h) - 0.5:
            pts["good"].append(f"Line moved toward our model: {base}.")
        elif abs(float(mkt_h) - model_h) > abs(float(morning) - model_h) + 0.5:
            pts["bad"].append(f"Line moved away from our model: {base}.")
        else:
            pts["neutral"].append(f"Line has not moved much today: {base}.")
    else:
        pts["neutral"].append("Line move: no morning line to compare.")
    return our, pts


def _betting_bars_html(bets_h, money_h, home, away,
                       source_label="Playbook splits"):
    """Two bars, Bets % and Money %, spread splits only.
    Dec 9, 2026, Ron asked for them back: they were in the
    dark snapshot preview, but the live panel shipped
    without them. Each bar shows the share on the side
    with the most bets or money, so a 62% bar means 62% of
    bets, or money, is on that team. Returns "" when there
    are no splits for the game."""
    if bets_h is None or money_h is None:
        return ""

    def _row(label, pct_h, color):
        pct = float(pct_h)
        side = home if pct >= 50 else away
        share = pct if pct >= 50 else 100 - pct
        return (
            f"<div style=\"display:flex;align-items:center;gap:10px;"
            f"margin:6px 0\"><span style=\"width:48px;font-weight:700\">"
            f"{label}</span><div style=\"flex:1;height:10px;background:"
            f"#232b36;border-radius:6px;overflow:hidden\"><div style=\""
            f"height:100%;width:{share:.0f}%;background:{color}\"></div>"
            f"</div><b>{share:.0f}%</b><span>on {html.escape(side)}"
            f"</span></div>")

    return (
        f"<div style=\"background:#11161d;border:1px solid #232b36;"
        f"border-radius:8px;padding:10px;margin:8px 0\">"
        f"{_row('Bets', bets_h, '#ff6b5e')}"
        f"{_row('Money', money_h, '#2fd673')}"
        f"<p style=\"color:#9aa7b4;font-size:13px;margin:6px 0 0\">"
        f"Spread splits, not moneyline. "
        f"{html.escape(source_label)}.</p></div>")


def _betting_html(r):
    """Betting panel: Bets and Money bars, then all the good
    and bad betting data for our pick, grouped, with the
    numbers. No grade and no confidence call (Dec 11, 2026,
    Ron). Neutral points are shown too, so nothing is hidden
    by the grouping."""
    game, ev, ts = _betting_for(r)
    if not game:
        return ("<p><strong>Betting data:</strong> No betting "
                "data yet for this game.</p>")
    sp = (game.get("splits") or {}).get("spread") or {}
    bets_h = (sp.get("bets") or {}).get("homePercent")
    money_h = (sp.get("money") or {}).get("homePercent")
    line = (game.get("lines") or {}).get("spread") or {}
    home, away = r["home_short"], r["away_short"]
    try:
        model_h = -float(r["margin"]) if r.get("margin") else None
    except (TypeError, ValueError):
        model_h = None
    mkt_h = line.get("home")
    pin = _betting_pinnacle(r, ev)
    morning, _mts = _betting_morning_line(r, game)
    our, pts = _betting_points(r, bets_h, money_h, pin,
                               model_h, mkt_h, morning)
    def _bullet(kind, text):
        mark, color = {
            "good": ("&#10003;", "#2fd673"),
            "bad": ("&#10007;", "#ff6b5e"),
            "neutral": ("&#8226;", "#9aa7b4"),
        }[kind]
        return (f"<div style=\"padding:3px 0\"><span style=\"color:{color};"
                f"font-weight:700\">{mark}</span> {html.escape(text)}</div>")
    bars = _betting_bars_html(bets_h, money_h, home, away,
                              _splits_source_label())
    head = (f"<p><strong>Betting data for our pick ({html.escape(our)}):</strong></p>"
            if our else "<p><strong>Betting data:</strong></p>")
    out = [head, bars]
    for kind, label, color in (("good", "Good", "#2fd673"),
                               ("bad", "Bad", "#ff6b5e"),
                               ("neutral", "Neutral", "#9aa7b4")):
        if kind == "neutral" and not pts[kind]:
            continue
        out.append(f"<div style=\"margin-top:8px\"><strong "
                   f"style=\"color:{color}\">{label}</strong></div>")
        if pts[kind]:
            out.extend(_bullet(kind, t) for t in pts[kind])
        else:
            out.append(_bullet(kind, "None."))
    return "".join(out)


# Over/under, Dec 14, 2026 (Ron: add an over/under section to
# each matchup, easy calc from tempo etc). Model total comes
# from predict.py (expected possessions = mean AdjT, each
# team's points per 100 from its AdjO vs the opponent's AdjD,
# home court split half and half so it cancels out of the
# total and the predicted score gap is the model margin).
# Market total is Playbook lines.total, the same source as
# the Market spread tile, falling back to the ESPN overUnder
# predict.py captured; Pinnacle total is PropLine's. Display
# only, no grade and no confidence call, same rule as the
# spread betting data. Frozen test (fit 2024-25, predict
# 2025-26): model total off by about 15 points on average.
# Walk-forward test (refit daily, 2025-26, 4,790 games vs
# the closing total): model MAE 13.9 vs close 13.3, leans
# covered 49.8% overall and 52.0% at gap 7+, below the
# 52.4% breakeven. A few points of gap is inside the noise.
_RATINGS_2026_CACHE = {}


def _ratings_2026():
    """team -> ratings CSV row (strings), cached. Used for
    AdjT display and the model-total fallback below."""
    if not _RATINGS_2026_CACHE:
        try:
            for r in read_csv(DATA / "ratings_2026_27.csv"):
                _RATINGS_2026_CACHE[r["team"]] = r
        except OSError:
            pass
    return _RATINGS_2026_CACHE


def _model_total(r):
    """(total, home_pts, away_pts, expected_poss) or Nones.

    From the predictions CSV when predict.py wrote the total
    columns. Fallback for a predictions file from before
    Dec 14, 2026 (an intraday rebuild on the morning file):
    recompute from the ratings CSV, with league average
    efficiency approximated by the mean AdjO. That runs about
    half a point low early in the season (the prior pulls
    mean AdjO above the solver's league average), which is
    small next to the roughly 15-point typical total error,
    and the fallback disappears at the next predict.py run.
    The predicted score split uses the model margin, so the
    score gap always matches the spread above it.
    """
    def _f(key):
        try:
            return float(r[key]) if r.get(key) else None
        except (TypeError, ValueError):
            return None
    total, home_pts, away_pts, poss = (
        _f("total"), _f("home_pts"), _f("away_pts"),
        _f("expected_poss"))
    if total is not None and home_pts is not None \
            and away_pts is not None and poss is not None:
        return total, home_pts, away_pts, poss
    ratings = _ratings_2026()
    hr, ar = ratings.get(r["home"]), ratings.get(r["away"])
    if not hr or not ar or not ratings:
        return None, None, None, None
    try:
        league_o = (sum(float(x["adj_o"]) for x in ratings.values())
                    / len(ratings))
        poss = (float(hr["adj_t"]) + float(ar["adj_t"])) / 2.0
        total = poss / 100.0 * (
            (float(hr["adj_o"]) + float(ar["adj_d"]) - league_o)
            + (float(ar["adj_o"]) + float(hr["adj_d"]) - league_o))
        margin = float(r["margin"]) if r.get("margin") else 0.0
    except (KeyError, TypeError, ValueError):
        return None, None, None, None
    return total, (total + margin) / 2.0, (total - margin) / 2.0, poss


def _pinnacle_total(ev):
    """Pinnacle over/under total from a PropLine event, or
    None. Totals are symmetric, so a swapped home/away
    listing needs no flip."""
    if not ev:
        return None
    books = ev.get("books") or {}
    if "pinnacle" not in books:
        return None
    total = books["pinnacle"].get("total")
    return float(total) if isinstance(total, (int, float)) else None


def _ou_html(r):
    """Over/under section for one matchup: model total and
    predicted score, market total, Pinnacle total, and the
    gap in plain words (model leans Over/Under by X), plus
    expected possessions and the total bet/money splits when
    Playbook has them. No grade, no pick call."""
    total, home_pts, away_pts, poss = _model_total(r)
    game, ev, _ts = _betting_for(r)
    mkt_total, mkt_source, price_txt = None, "", ""
    if game:
        lines = game.get("lines") or {}
        if isinstance(lines.get("total"), (int, float)):
            mkt_total = float(lines["total"])
            mkt_source = ("DraftKings"
                          if game.get("source") == "draftkings"
                          else "Playbook")
            price = lines.get("totalPrice") or {}
            if price.get("over") is not None \
                    and price.get("under") is not None:
                price_txt = (f"Over {price['over']:+.0f} / "
                             f"Under {price['under']:+.0f}")
    if mkt_total is None and r.get("market_total"):
        try:
            mkt_total = float(r["market_total"])
            mkt_source = "ESPN"
        except (TypeError, ValueError):
            mkt_total = None
    pin_total = _pinnacle_total(ev)
    home, away = r["home_short"], r["away_short"]

    def _cell(label, val, sub, signed=False):
        if val is None:
            v = "-"
        elif signed:
            v = f"{val:+.1f}" if abs(val) >= 0.05 else "0.0"
        else:
            v = f"{val:.1f}"
        return (f"<div class=\"line-cell\"><div class=\"line-label\">"
                f"{label}</div><div class=\"line-value\">{v}</div>"
                f"<div class=\"line-sub\">{sub}</div></div>")

    if total is not None:
        model_sub = (f"{html.escape(away)} {away_pts:.1f}, "
                     f"{html.escape(home)} {home_pts:.1f}")
    else:
        model_sub = "No model total"
    mkt_sub = (price_txt + (f" &middot; {mkt_source}"
                            if price_txt else mkt_source)
               if mkt_total is not None else "No total yet")
    gap = (total - mkt_total
           if total is not None and mkt_total is not None else None)
    if gap is None:
        gap_sub = "No market total to compare"
    elif abs(gap) < 1.0:
        gap_sub = "Model and market basically agree"
    elif gap > 0:
        gap_sub = f"Model leans Over by {gap:.1f}"
    else:
        gap_sub = f"Model leans Under by {abs(gap):.1f}"
    book_totals = _book_lines(r, ev)
    cells = (_cell("Model total", total, model_sub)
             + _cell("Market total", mkt_total, mkt_sub)
             + _cell("Pinnacle total", pin_total,
                     "sharp book" if pin_total is not None
                     else "No total yet")
             + _cell("Total gap", gap, gap_sub, signed=True)
             + "".join(
                 _cell(f"{label} total",
                       book_totals.get(key, (None, None))[1],
                       "PropLine" if book_totals.get(
                           key, (None, None))[1] is not None
                       else "No total yet")
                 for key, label in _BOOKS[1:]))
    notes = []
    if poss is not None:
        ratings = _ratings_2026()
        ar, hr = ratings.get(r["away"]), ratings.get(r["home"])
        tempo_txt = ""
        if ar and hr:
            tempo_txt = (f" (AdjT {html.escape(away)} "
                         f"{float(ar['adj_t']):.1f}, "
                         f"{html.escape(home)} "
                         f"{float(hr['adj_t']):.1f})")
        notes.append(f"Expected possessions: {poss:.1f}{tempo_txt}.")
    if game:
        sp = ((game.get("splits") or {}).get("total") or {})
        bets_over = (sp.get("bets") or {}).get("overPercent")
        money_over = (sp.get("money") or {}).get("overPercent")
        if bets_over is not None and money_over is not None:
            side = "Over" if bets_over >= 50 else "Under"
            bets_share = (bets_over if side == "Over"
                          else 100 - bets_over)
            money_share = (money_over if side == "Over"
                           else 100 - money_over)
            src = ("DraftKings" if game.get("source") == "draftkings"
                   else "Playbook")
            notes.append(
                f"Total splits ({src}): {bets_share:.0f}% of bets "
                f"and {money_share:.0f}% of money on the {side}.")
    notes.append(
        "Model total is expected possessions times each "
        "offense against the other defense. Home court "
        "cancels out of the total. In last season's "
        "walk-forward test the model total was off by about "
        "14 points on average and its leans covered 49.8% "
        "against the closing total, so a gap of a few "
        "points is well inside the noise. No proven "
        "over/under edge yet.")
    return ("<p><strong>Over/under:</strong></p>"
            f"<div class=\"matchup-summary\">"
            f"<div class=\"line-grid\">{cells}</div></div>"
            f"<p class=\"note\">{' '.join(notes)}</p>")


def _matchup_summary_html(r, pick):
    """At-a-glance card at the top of a matchup: Model /
    Market / Pinnacle / Torvik, side by side. The good and
    bad betting data below fills in why. Torvik is display
    only."""
    game, ev, _ts = _betting_for(r)
    try:
        model_h = -float(r["margin"]) if r.get("margin") else None
    except (TypeError, ValueError):
        model_h = None
    mkt_h = None
    pin = None
    if game:
        mkt_h = (game.get("lines") or {}).get("spread", {}).get("home")
    if ev:
        books = ev.get("books") or {}
        if "pinnacle" in books:
            pin = books["pinnacle"].get("spread_home")
            if (pin is not None
                    and _betting_name_matches(r.get("away_short", ""), ev.get("home_team", ""))
                    and not _betting_name_matches(r.get("home_short", ""), ev.get("home_team", ""))):
                pin = -pin

    def _cell(label, val, sub):
        v = f"{val:+.1f}" if val is not None else "-"
        return (f"<div class=\"line-cell\"><div class=\"line-label\">"
                f"{label}</div><div class=\"line-value\">{v}</div>"
                f"<div class=\"line-sub\">{sub}</div></div>")
    # Dec 11, 2026, Ron: every cell states who is favored,
    # not just a bare signed number ("Market +2.5" alone does
    # not say +2.5 for who). All values are home perspective
    # (negative = home favored), already corrected by
    # _betting_for / the Pinnacle flip above, so the favorite
    # is home when the value is negative, away when positive.
    def _sub(val, source="", missing="No line yet"):
        tail = f" &middot; {source}" if source else ""
        if val is None:
            return f"{missing}{tail}"
        if abs(val) < 0.05:
            return f"Pick'em{tail}"
        fav = r["home_short"] if val < 0 else r["away_short"]
        return f"{html.escape(fav)} by {abs(val):.1f}{tail}"
    # Torvik implied spread, home perspective like the other
    # cells (negative = home favored). Dec 11, 2026, Ron.
    tv_margin = _torvik_implied_margin(
        r["home"], r["away"], r.get("neutral_site") == "True")
    tv_h = -tv_margin if tv_margin is not None else None
    mkt_v = float(mkt_h) if mkt_h is not None else None
    pin_v = float(pin) if pin is not None else None
    # Dec 18, 2026, Ron: the other three saved books join
    # Pinnacle in this grid, so all four book spreads sit
    # next to Model / Market / Torvik. Same in the
    # over/under grid below for totals.
    book_spreads = _book_lines(r, ev)
    cells = (
        _cell("Model", model_h, _sub(model_h, missing=""))
        + _cell("Market", mkt_v,
                _sub(mkt_v,
                     "DraftKings" if (game or {}).get("source")
                     == "draftkings" else "Playbook"))
        + _cell("Pinnacle", pin_v, _sub(pin_v, "sharp book"))
        + _cell("Torvik", tv_h, _sub(tv_h, missing="No Torvik data"))
        + "".join(
            _cell(label, book_spreads.get(key, (None,))[0],
                  _sub(book_spreads.get(key, (None,))[0]))
            for key, label in _BOOKS[1:]))
    return (f"<div class=\"matchup-summary\">"
            f"<div class=\"line-grid\">{cells}</div></div>"
            f"<p>{pick}</p>")


def _matchup_detail(r):
    """Expandable detail panel for one prediction row, from
    data already on file. Rendered into a hidden row under
    the prediction; the JS toggles it on click."""
    home, away = r["home"], r["away"]
    a = _matchup_team_col(away)
    h = _matchup_team_col(home)
    if isinstance(a, dict) and isinstance(h, dict):
        ar, hr = a["row"], h["row"]
        aranks, hranks = a["ranks"], h["ranks"]
        # One merged chart for both teams (one netted bar
        # per metric, away left, home right), instead of
        # two separate bar blocks. The key players and
        # recent form stay in two columns below the chart.
        chart = _merged_compare_chart(
            away, home, ar, hr, aranks, hranks)
        cols = []
        for team, col in ((away, a), (home, h)):
            players = _top_players_by_rpr(team, "2026-27", 3)
            plist = ("<br>".join(
                _player_link_html(nm, ppg, rpr, slug)
                for nm, ppg, rpr, slug in players)
                if players else "No roster data.")
            entry = LOGS.get("2026-27")
            tidx = (LOG_IDX.get("2026-27") or {}).get(team)
            form = ""
            if entry is not None and tidx is not None:
                games = entry["logs"].get(tidx, [])
                form = _last5_form(games)
            cols.append(
                f"<div>{col['head']}"
                f"<p class=\"hero-line\"><strong>Key players:</strong><br>{plist}</p>"
                f"<p class=\"hero-line\"><strong>Recent form:</strong> "
                f"{form or '-'} (last 5)</p></div>")
        # Dec 9, 2026, Ron: the Net bars belong out in the
        # open on each matchup, not hidden inside Team
        # details. Chart is now rendered in the main panel,
        # below the betting bars, so you can see at a glance
        # which team is better at what. Team details keeps
        # only key players and recent form.
        side = ("<div class=\"matchup-cols\">" + "".join(cols)
                + "</div>")
        clash = _clash_lines(away, home, aranks, hranks)
        clash_html = ("<p>" + "<br>".join(clash) + "</p>"
                      if clash else "")
    else:
        chart = ""
        side, clash_html = "", ""
    # The pick, in plain English.
    margin = float(r["margin"]) if r.get("margin") else 0.0
    fav = home if margin >= 0 else away
    pick = (f"<strong>Model has {html.escape(fav)} by "
            f"{abs(margin):.1f}.</strong> "
            f"Model gives {html.escape(home)} a "
            f"{float(r['home_win_prob']) * 100:.0f}% chance to win.")
    if r.get("market_spread"):
        mm = -float(r["market_spread"])
        m_fav = home if mm >= 0 else away
        pick += (f" Market has {html.escape(m_fav)} by "
                 f"{abs(mm):.1f}.")
        if r.get("edge"):
            edge = float(r["edge"])
            e_team = home if edge >= 0 else away
            pick += (f" Edge {abs(edge):.1f} to "
                     f"{html.escape(e_team)}.")
    else:
        pick += " No market line yet, so no edge to compare."
    tv_margin = _torvik_implied_margin(
        home, away, r.get("neutral_site") == "True")
    if tv_margin is None:
        pick += " Torvik implied: -."
    elif abs(tv_margin) < 0.05:
        pick += " Torvik implied: Pick'em."
    else:
        tv_fav = r["home_short"] if tv_margin >= 0 else r["away_short"]
        pick += (f" Torvik implied: {html.escape(tv_fav)} "
                 f"-{abs(tv_margin):.1f}.")
    # Typical error, on the pick line itself: a 3-point edge
    # is well inside the model's usual miss, and the reader
    # should see that next to the pick, not only in the
    # backtest section.
    pick_note = (" Typical model margin error is about 10 points, "
                 "so an edge smaller than that is within the noise.")
    tip = fmt_tipoff(r["tipoff"], r["date"])
    neutral = (" &middot; neutral site"
               if r.get("neutral_site") == "True" else "")
    trap_html = ""
    if r.get("trap") in ("True", True):
        reasons = html.escape(r.get("trap_reasons") or
                              r.get("trap_flags") or "")
        trap_html = (f"<p><strong>Trap flags:</strong> {reasons}. "
                     "This is a watch list, not a pick: trap "
                     "underdogs covered 47.4% in the 2025-26 "
                     "backtest (76 games), below the 52.4% "
                     "breakeven.</p>")
    summary = _matchup_summary_html(r, pick)
    return (f"<div class=\"matchup-detail\">"
            f"<p class=\"matchup-head\">"
            f"<a href=\"teams/{team_slug(away)}.html\">"
            f"{html.escape(r['away_short'])}</a> @ "
            f"<a href=\"teams/{team_slug(home)}.html\">"
            f"{html.escape(r['home_short'])}</a>"
            f" &middot; {tip}{neutral}</p>"
            f"{summary}"
            f"<p class=\"note\">{pick_note}</p>"
            f"{_betting_html(r)}"
            f"{_ou_html(r)}"
            f"{chart}"
            f"<p class=\"note\">{_live_edge_text()}</p>"
            f"<details><summary>Team details: key players, recent form</summary>"
            f"{side}{clash_html}</details>"
            f"{trap_html}</div>")


def _matchup_slug(r):
    """Stable URL slug for one matchup page:
    20261208-illinois-at-minnesota.html"""
    return (f"{r['date']}-{team_slug(r['away_short'])}-at-"
            f"{team_slug(r['home_short'])}")


def _build_matchup_pages(rows):
    """One standalone page per upcoming matchup, under
    matchups/. Same content as the expandable panel on
    Predictions (model pick, betting data, team comparison),
    so a matchup can be linked and shared on its own.
    Display only for betting, the model pick does not change.
    Old matchup pages are left in place, a new date just adds
    new files, so a shared link keeps working."""
    outdir = HERE / "matchups"
    outdir.mkdir(exist_ok=True)
    nav_only = (f"<h1>College Ratings</h1>\n"
                f"<p class=\"datestamp\">{DATASTAMP}</p>\n"
                f"{_nav_html(prefix='../')}")
    n = 0
    for r in rows:
        slug = _matchup_slug(r)
        title = (f"{r['away_short']} at {r['home_short']} "
                 f"{_fmt_date(r['date'])}")
        body = (nav_only
                + f"<p><a href=\"../predictions.html\">&larr; "
                  "Back to Predictions</a></p>"
                + _matchup_detail(r)
                + "<p class=\"note\">Betting data is display "
                  "only. Public money, the sharp gap, and the "
                  "Pinnacle line do not change the model pick "
                  "above. They are here so you can see what the "
                  "market thinks, next to what the model thinks, "
                  "and so we can test, over a lot of games, "
                  "whether they help predict who covers.</p>")
        _write_page(f"matchups/{slug}.html", title, body,
                    logs_seasons=())
        n += 1
    print(f"Wrote {n} matchup pages in matchups/")


def _spread_backtest_html():
    """Spread magnitude backtest, fit 2024-25, predict 2025-26.

    Static numbers from the filed run
    (comparisons/spread_backtest_2025_26.md, n=4,766 games
    with a market spread), published here so the page and
    the report agree. Re-filed Dec 2, 2026 with home court
    5.33. No live 2026-27 data is used here, that would
    be in-sample; the live check is the scorecard above.
    The backtest market line is the pickcenter spread from
    ESPN's post-game summary, provider and capture time
    not recorded, so it is not a verified closing line.
    """
    return ("<h3>Spread magnitude backtest</h3>"
            "<p>This is a test on last season. We built the model "
            "on 2024-25 games, then tested it on 2025-26 games, "
            "4,766 games with a Vegas line. The home team gets "
            "5.33 points per 100 plays, and no home edge on a "
            "neutral floor. Full report: "
            "<a href=\"https://github.com/RD3-LIL/RonPom/blob/main/"
            "comparisons/spread_backtest_2025_26.md\">"
            "spread_backtest_2025_26.md</a>.</p>"
            "<div class=\"table-scroll\"><table class=\"preds\">"
            "<thead><tr><th></th><th>MAE vs actual</th>"
            "<th>Bias vs actual</th><th>What it means</th></tr></thead><tbody>"
            "<tr><td>Model</td><td>10.39</td><td>+0.38</td>"
            "<td>On average, our final score gap guess was off by 10.39 points.</td></tr>"
            "<tr><td>Market</td><td>8.86</td><td>+0.19</td>"
            "<td>On average, the Vegas line was off by 8.86 points. Lower is better, and Vegas beat us by about 1.5 points.</td></tr>"
            "</tbody></table></div>"
            "<p class=\"note\">MAE means the average points off. "
            "Lower is better. Bias means which way we miss on "
            "average. +0.38 means we give the home team about a "
            "third of a point too much, on average.</p>"
            "<div class=\"table-scroll\"><table class=\"preds\">"
            "<thead><tr><th>Min disagreement</th><th>Games</th>"
            "<th>Model cover rate</th><th>What it means</th></tr></thead><tbody>"
            "<tr><td>2 pts</td><td>3,634</td><td>50.6%</td>"
            "<td>When we disagreed with Vegas by 2 or more points, our side won the bet about half the time.</td></tr>"
            "<tr><td>3 pts</td><td>3,104</td><td>50.6%</td>"
            "<td>Same at 3 or more points: about half.</td></tr>"
            "<tr><td>5 pts</td><td>2,103</td><td>49.6%</td>"
            "<td>Same at 5 or more points: under half.</td></tr>"
            "</tbody></table></div>"
            "<p class=\"note\">You need 52.4% to break even at "
            "-110 odds, so all three are below that. Disagreeing "
            "with Vegas is not a way to make money, at least not "
            "here.</p>"
            "<div class=\"table-scroll\"><table class=\"preds\">"
            "<thead><tr><th>Market line</th><th>Games</th>"
            "<th>Model MAE</th><th>Market MAE</th>"
            "<th>Model bias</th></tr></thead><tbody>"
            "<tr><td>Away by 14+</td><td>55</td><td>11.63</td><td>7.66</td><td>+7.75</td></tr>"
            "<tr><td>Away by 7-14</td><td>342</td><td>10.85</td><td>8.75</td><td>+5.78</td></tr>"
            "<tr><td>Away by 0-7</td><td>1,110</td><td>10.33</td><td>8.88</td><td>+3.10</td></tr>"
            "<tr><td>Home by 0-7</td><td>1,669</td><td>10.18</td><td>8.82</td><td>+0.45</td></tr>"
            "<tr><td>Home by 7-14</td><td>1,035</td><td>10.02</td><td>8.68</td><td>-1.75</td></tr>"
            "<tr><td>Home by 14-21</td><td>346</td><td>10.83</td><td>9.21</td><td>-4.29</td></tr>"
            "<tr><td>Home by 21+</td><td>209</td><td>12.36</td><td>9.98</td><td>-7.05</td></tr>"
            "</tbody></table></div>"
            "<p class=\"note\">Bias is how far off we were on "
            "average in each group, in home team points. For big "
            "away favorites we were +7.75. That means we called "
            "the favorite by too little. For big home favorites "
            "we were -7.05, the same thing the other way. Our "
            "model pulls big spreads toward zero.</p>"
            "<p><strong>Takeaway:</strong> our model plays it "
            "safe on big spreads. It calls big favorites by too "
            "little, in both directions. Making the guesses "
            "bigger with a simple stretch did not help. It made "
            "the average miss worse. So the fix has to come from "
            "the ratings themselves, not from stretching the "
            "numbers after.</p>")


def _past_games_html():
    """Past games search (Dec 8, 2026, Ron): search any
    historical game this season, tap a result to see the
    final score and how the predictor did vs the spread.

    Data is data/prediction_scores.csv, one row per scored
    game, embedded as compact JSON and rendered by the
    Past games JS below, so the page does not grow by a
    full table row per game. Only the matching results
    (max 20, latest first) are shown, with a detail card
    for the tapped game. Market line is the morning line
    when we have one, the DraftKings close when we do not,
    labelled as such. No line means no spread result.
    """
    if not SCORES_CSV.exists():
        return ""
    rows = read_csv(SCORES_CSV)
    if not rows:
        return ""
    rows.sort(key=lambda r: (r["game_date"], r["home"], r["away"]),
              reverse=True)
    torvik_by_game = {(r["game_date"], r["home"], r["away"]): r
                      for r in _torvik_log_rows()}
    data = []
    for r in rows:
        def _f(key):
            try:
                return float(r[key]) if r.get(key) not in (None, "") else None
            except (TypeError, ValueError):
                return None
        # Fall back to the morning edge_cover/edge when the
        # effective_* columns are not in the scores file yet
        # (a scores file written before the Dec 8 backfill
        # code ran). The daily run regenerates it, so this
        # fallback only matters for a stale local file.
        eff_edge = _f("effective_edge")
        if eff_edge is None:
            eff_edge = _f("edge")
        eff_cover = (int(r["effective_cover"])
                     if r.get("effective_cover") not in (None, "")
                     else int(r["edge_cover"])
                     if r.get("edge_cover") not in (None, "")
                     else None)
        eff_source = (r.get("effective_source") or
                      ("morning" if r.get("market_spread") not in (None, "")
                       else "close" if r.get("close_spread") not in (None, "")
                       else ""))
        data.append([
            r.get("game_date", ""),
            r.get("away", ""), r.get("home", ""),
            r.get("away_short", "") or r.get("away", ""),
            r.get("home_short", "") or r.get("home", ""),
            _f("away_score"), _f("home_score"),
            _f("margin"), r.get("spread", ""),
            _f("market_spread"), _f("close_spread"),
            eff_source,
            eff_edge,
            eff_cover,
            int(r["correct_pick"]) if r.get("correct_pick") not in (None, "") else None,
            _f("home_win_prob"),
        ])
        # Betting log: attach that day's betting data to the
        # scored game, so the past-games search is also a
        # searchable log of every bet with its betting data.
        # Collection started Dec 8, 2026, so earlier games
        # have no betting data and keep nulls here.
        bet = [None, None, None, None, None]
        gdate = r.get("game_date", "")
        if gdate >= "20261208":
            pb_day, pp_day, pb_first = _betting_day(gdate)
            prow = {"home_short": r.get("home_short", "") or r.get("home", ""),
                    "away_short": r.get("away_short", "") or r.get("away", ""),
                    "margin": r.get("margin", "")}
            game_b, ev_b = _betting_for_lists(prow, pb_day, pp_day)
            if game_b:
                sp_b = (game_b.get("splits") or {}).get("spread") or {}
                bets_b = (sp_b.get("bets") or {}).get("homePercent")
                money_b = (sp_b.get("money") or {}).get("homePercent")
                line_b = (game_b.get("lines") or {}).get("spread") or {}
                mkt_b = line_b.get("home")
                pin_b = _betting_pinnacle(prow, ev_b)
                try:
                    model_b = -float(r["margin"]) if r.get("margin") else None
                except (TypeError, ValueError):
                    model_b = None
                morning_b = None
                if len(pb_first) and pb_day is not pb_first:
                    g2, _e2 = _betting_for_lists(prow, pb_first, [])
                    if g2:
                        ml = (g2.get("lines") or {}).get("spread") or {}
                        if ml.get("home") is not None:
                            morning_b = float(ml["home"])
                bet = [bets_b, money_b, pin_b, morning_b, None]
        _tv_row = torvik_by_game.get(
            (gdate, r.get("home", ""), r.get("away", "")))
        if _tv_row:
            try:
                bet[4] = float(_tv_row["torvik_margin"])
            except (KeyError, TypeError, ValueError):
                pass
        data[-1].extend(bet)
    payload = json.dumps(data, separators=(",", ":"))
    return (
        "<h3>Past games</h3>"
        "<p class=\"lede\">Search any game played so far this "
        "season. Tap a result to see the final score and how "
        "we did vs the spread. Games from Dec 8 onward also "
        "show the good and bad betting data for that game, "
        "public money, Pinnacle, and line movement, so this is the "
        "log of every bet with its betting data attached.</p>"
        "<div class=\"pred-search\">"
        "<input id=\"past-search\" class=\"filter\" type=\"search\" "
        "placeholder=\"Search a team, like Illinois or UConn...\" "
        "aria-label=\"Search past games\">"
        "<button id=\"past-clear\" type=\"button\">Clear</button>"
        "<span id=\"past-count\" class=\"note\"></span></div>"
        "<div id=\"past-results\"></div>"
        "<div id=\"past-detail\"></div>"
        "<script id=\"past-games-data\" type=\"application/json\">"
        f"{payload}</script>"
        "<p class=\"note\">Morning line when we have one, "
        "DraftKings close when we do not. A game with no line "
        "at all has no spread result. Full log in "
        "<a href=\"data/prediction_scores.csv\">"
        "prediction_scores.csv</a>.</p>")


def predictions_section():
    """Upcoming-game spreads from predict.py, if the file exists.

    Reads the newest data/predictions_*.csv file, latest
    snapshot row per game (see _latest_snapshot_rows).
    If no predictions file has been generated yet, the section
    is a short note instead, so the nav link still lands.
    The Trap flags column is the trap detector from trap.py: a
    favorite with a market gap plus letdown flags. Trap games
    are listed first, with their reasons. The backtest is
    honest about it: trap underdogs covered 47.4% in 2025-26
    (76 games), below the 52.4% breakeven, so this is a watch
    list, not a pick.
    """
    _snapshot_torvik_log()
    if PREDICTIONS_CSV is None or not PREDICTIONS_CSV.exists():
        return ("<section id=\"predictions\"><h2>Predictions</h2>"
                "<p>Upcoming-game spreads come from predict.py, which "
                "recomputes them from the current ratings. No "
                "predictions file has been generated yet.</p></section>")
    rows = _latest_snapshot_rows(read_csv(PREDICTIONS_CSV))
    total_rows = len(rows)
    # Drop games that already tipped: a date before today, or a
    # final score already in the data, means it is not upcoming.
    rows = [r for r in rows if _is_upcoming_prediction(r)]
    rows.sort(key=lambda r: (r["date"], r["tipoff"] or ""))
    stale_note = ""
    if PREDICTIONS_STALE:
        stale_note = (
            "<p class=\"warn\"><strong>Stale predictions.</strong> "
            f"This file was generated {_fmt_date(PREDICTIONS_DATE)}; "
            f"it is {_fmt_date(TODAY_STR)} now. Predictions are "
            "generated by the 6 AM daily run (daily_update.sh "
            "runs predict.py --days 3 after the ratings rebuild), "
            "so a build made outside that run reuses the last "
            "predictions file instead of generating a fresh one. "
            "Games that already tipped are hidden below.</p>")
    if not rows:
        return ("<section id=\"predictions\"><h2>Predictions</h2>"
                + stale_note +
                "<p>No upcoming games in the current predictions "
                "file"
                + (f" (generated {_fmt_date(PREDICTIONS_DATE)}, "
                   f"{total_rows} games, all already played)"
                   if PREDICTIONS_DATE else "")
                + ". Fresh predictions come from the 6 AM daily "
                "run, which runs predict.py after the ratings "
                "rebuild; this build did not regenerate them.</p>"
                + _spread_banner_html()
                + _scorecard_html() + _spread_backtest_html()
                + "</section>")
    dates = sorted({r["date"] for r in rows})
    date_range = ""
    if dates:
        def _fmt(ds):
            return f"{ds[4:6]}/{ds[6:8]}"
        date_range = (_fmt(dates[0]) if len(dates) == 1
                      else f"{_fmt(dates[0])}-{_fmt(dates[-1])}")
    traps = [r for r in rows if r.get("trap") in ("True", True)]
    gen = ""
    m = re.search(r"(\d{4})_(\d{2})_(\d{2})",
                  PREDICTIONS_CSV.name)
    if m:
        gen = (f"generated {m.group(2)}/{m.group(3)} "
               f"by predict.py from the 2026-27 ratings: ")
    # Content first: one plain line, then the search and the
    # games table. The long intro, the scorecard, and the
    # backtest live in Notes at the bottom.
    intro = ("<p>Predicted spread means our guess at the final "
             "score gap. Home win% means our chance the home team "
             "wins. Market means the Vegas line. Here are the "
             "games for the next three days, "
             + gen +
             "Our guess gives the home team 5.33 points per 100 "
             "plays, and no home edge on a neutral floor. The "
             "Vegas line is ESPN's scoreboard odds, grabbed by "
             "the 6 AM run. Lines only show up close to tipoff, "
             "so two-day-out games almost never have one (0% so "
             "far), one-day-out games have one about 22% of the "
             "time, and same-day morning games about 87% of the "
             "time. The Model vs market column stays blank until "
             "a line is out. Games stay listed until a final "
             "score is in the data. A game that tipped today but "
             "has no final score yet may still show up. Last "
             "season's test: our guess was off by 10.39 points "
             "on average, Vegas was off by 8.86, and our side "
             "won the bet less than the 52.4% needed to break "
             "even, so there is no betting edge. We keep our "
             "spread as it is, not moved toward Vegas, so the "
             "gap between the two stays easy to see.</p>")
    out = ["<section id=\"predictions\"><h2>Predictions</h2>",
           stale_note,
           f"<p class=\"lede\">Games for the next three days"
           + (f" ({date_range})" if date_range else "")
           + ". Model spread and total vs the Vegas line. Tap a game for "
           "the full matchup.</p>",
           _spread_banner_html(),
           _daily_spread_chart_html(),
           _ou_scoreboard_html(),
           # Dec 15, 2026, Ron: Betting signals cards are
           # off the page for now (forward record started
           # 4-11). Signal games stays, and track_signals.py
           # keeps scoring every signal daily in
           # data/signal_scores.csv, so the cards can come
           # back by re-adding _signal_scoreboard_html()
           # here if the forward record turns.
           _signal_games_html(rows),
           "<div class=\"pred-search\">"
           "<input id=\"pred-search\" class=\"filter\" type=\"search\" "
           "placeholder=\"Search for a game or team...\" "
           "aria-label=\"Search predictions\">"
           "<button id=\"pred-clear\" type=\"button\">Clear</button>"
           "<span id=\"pred-count\" class=\"note\"></span></div>"
           "<p id=\"pred-nomatch\" class=\"note\" style=\"display:none\">"
           "No games match that search.</p>"]
    # Full names plus short names on every row, so the search
    # box matches "UConn Huskies", "Illini", "Central Arkansas",
    # and the short "UConn" alike: the row text itself only
    # carries the short names and the tip-off.
    def _search_attr(r):
        return html.escape(" ".join((r["away"], r["home"],
                                     r["away_short"],
                                     r["home_short"])), quote=True)
    out.append("<h3>All predictions</h3>")
    out.append("<p class=\"note\">Our spread guess is usually "
               "off by about 10 points and our total guess by "
               "about 14. Most gaps below are smaller than "
               "that. Tap a row to see the full matchup: "
               "the pick in plain words, the over/under, both "
               "teams side by side, key players, and recent "
               "form.</p>")
    out.append("<div class=\"table-scroll\"><table class=\"preds\" id=\"pred-all\"><thead><tr><th>Tip-off</th>"
               "<th>Matchup</th><th>Predicted spread</th>"
               "<th>Model total</th>"
               "<th>Home win%</th><th>Market</th>"
               "<th>Model vs market<br><span style=\"font-weight:normal;font-size:85%\">difference, not a pick; backtest cover 50.6%</span></th>"
               "<th>Trap flags</th>"
               "</tr></thead><tbody>")
    for r in rows:
        tip = fmt_tipoff(r["tipoff"], r["date"])
        matchup = f"{r['away_short']} @ {r['home_short']}"
        if r["neutral_site"] == "True":
            matchup += " (N)"
        market = (f"{float(r['market_spread']):+.1f}"
                  if r["market_spread"] else "-")
        edge = (f"{float(r['edge']):+.1f}" if r["edge"] else "-")
        cls = (" class=\"trap-row pred-row\""
               if r.get("trap") in ("True", True)
               else " class=\"pred-row\"")
        _total = _model_total(r)[0]
        total_txt = f"{_total:.1f}" if _total is not None else "-"
        out.append(f"<tr{cls} data-search=\"{_search_attr(r)}\"><td>{tip}</td>"
                   f"<td>{html.escape(matchup)}</td>"
                   f"<td>{html.escape(r['spread'])}</td>"
                   f"<td>{total_txt}</td>"
                   f"<td>{float(r['home_win_prob']) * 100:.1f}%</td>"
                   f"<td>{market}</td><td>{edge}</td>"
                   f"{_trap_cell(r)}</tr>")
        out.append("<tr class=\"pred-detail\" "
                   "style=\"display:none\"><td colspan=\"8\">"
                   f"{_matchup_detail(r)}</td></tr>")
    out.append("</tbody></table></div>")
    out.append(f"<p class=\"note\">{len(rows)} games"
               + (f", {date_range}" if date_range else "")
               + f", {len(traps)} trap. "
               "Model vs market is how far our guess is from the "
               "Vegas line. A plus number means we like the home "
               "team more than Vegas does. A minus number means "
               "we like the away team more. This is a difference, "
               "not a pick. In last season's test, our side won "
               "the bet 50.6% of the time when the gap was 3 or "
               "more points. That is below the 52.4% needed to "
               "break even. Trap flags is a count for the "
               "favorite. A bold number means the game is flagged "
               "as a trap. A plain number means it is not.</p>")
    # Trap section, below All predictions: it is a watch list,
    # not a pick, so it no longer leads the page. One plain
    # line above the table, the full rules in Notes below.
    trap_intro = ("<p>A trap is a favorite Vegas likes even more "
                  "than we do. The Vegas line is at least 4 points "
                  "further toward the favorite than our guess, and "
                  "the favorite has at least two letdown signs: a "
                  "top-25 favorite, a big win in its last game, "
                  "3 or more games in 7 days, short rest while the "
                  "underdog is rested, or a road favorite. The full "
                  "rules are in trap.py. Last season's test (built "
                  "on 2024-25, tested on 2025-26, "
                  "<a href=\"https://github.com/RD3-LIL/RonPom/blob/main/"
                  "comparisons/trap_backtest_2025_26.md\">trap backtest</a>): "
                  "trap underdogs won the bet 47.4% of the time "
                  "(76 games). That is below the 52.4% needed to "
                  "break even. Trap games were mostly big favorites "
                  "too (the middle Vegas line was 16.5 points). "
                  "This is a watch list, games that look odd, not "
                  "a pick.</p>")
    out.append(_past_games_html())
    out.append("<h3>Trap games</h3>")
    out.append("<p class=\"lede\">A trap is a favorite the market likes "
               "even more than the model does. A watch list, not a "
               "pick.</p>")
    if traps:
        out.append("<div class=\"table-scroll\"><table class=\"preds\" id=\"pred-traps\"><thead><tr><th>Tip-off</th>"
                   "<th>Matchup</th><th>Predicted spread</th>"
                   "<th>Market</th><th>Why it is a trap</th>"
                   "</tr></thead><tbody>")
        for r in traps:
            tip = fmt_tipoff(r["tipoff"], r["date"])
            matchup = f"{r['away_short']} @ {r['home_short']}"
            if r["neutral_site"] == "True":
                matchup += " (N)"
            market = (f"{float(r['market_spread']):+.1f}"
                      if r["market_spread"] else "-")
            reasons = html.escape(r.get("trap_reasons") or
                                  r.get("trap_flags") or "")
            out.append(f"<tr class=\"trap-row pred-row\" "
                       f"data-search=\"{_search_attr(r)}\"><td>{tip}</td>"
                       f"<td>{html.escape(matchup)}</td>"
                       f"<td>{html.escape(r['spread'])}</td>"
                       f"<td>{market}</td><td>{reasons}</td></tr>")
            out.append("<tr class=\"pred-detail\" "
                       "style=\"display:none\"><td colspan=\"5\">"
                       f"{_matchup_detail(r)}</td></tr>")
        out.append("</tbody></table></div>")
    else:
        out.append("<p>No trap games in this window. That usually "
                   "means few market lines are out yet, since a "
                   "market gap is required for a trap.</p>")
    # Winner-picking stats stay visible on this page (Dec 5,
    # 2026, Ron): the scorecard lives here, out in the open
    # below the games, not only inside the collapsed notes.
    # The Paper Portfolio itself is hidden for now, the
    # scorecard is not the portfolio.
    out.append(_scorecard_html())
    out.append("<div class=\"site-notes\"><details>"
               "<summary>How this works</summary>"
               + intro + trap_intro
               + _spread_backtest_html()
               + "</details></div>")
    out.append("</section>")
    # Dec 9, 2026, Ron: standalone matchup pages are removed.
    # The "Open this matchup on its own page" link did not
    # work, the matchups/*.html files were built on the
    # runner but never pushed, so they 404'd. The expandable
    # panel on Predictions is the matchup view now, with the
    # betting bars and the Net bars in it. _build_matchup_pages
    # is left defined but no longer called.
    return "\n".join(out)


def _rank_str(season, team, key):
    """' (#n)' for a team's rank in one metric this season,
    or '' when the team has no rank in it."""
    r = SEASON_RANKS.get(season, {}).get(key, {}).get(team)
    return f" (#{r})" if r is not None else ""


def _hero_html(team, season, d):
    """'At a glance' hero card at the top of a team page
    (2026-27 only): big rank and Net, Torvik rank, record,
    data-through date, percentile bars for AdjO/AdjD/AdjT
    with the league-average tick, a strengths line from the
    ranks, top 3 players by RPR, and recent form with best
    win and worst loss. Everything comes from data already
    on file."""
    r = d["row"]
    w, l = d["record"]
    ranks = (SEASON_RANKS.get(season) or {})
    rk = {k: (ranks.get(k) or {}).get(team) for k in
          ("adj_o", "adj_d", "adj_t", "luck", "sos")}
    tv = _torvik_rank(team)
    cutoff, _events, _d1 = CUTOFFS[season]
    tv_txt = (f" &middot; Torvik #{tv}" if tv is not None
              else " &middot; Torvik &mdash;")
    head = (f"<div class=\"hero\">"
            f"<div class=\"hero-top\">"
            f"<span class=\"hero-rank\">#{r['rank']}</span>"
            f"<span class=\"hero-net\">Net "
            f"{_clean_zero_disp(r['net'])}</span>"
            f"<span class=\"hero-meta\">{w}-{l} (D1){tv_txt}"
            f" &middot; Data through {_fmt_date(cutoff)} "
            f"games</span></div>")
    bars = "\n".join([
        _bar_html("AdjO", _clean_zero_disp(r["adj_o"]), rk["adj_o"]),
        _bar_html("AdjD", _clean_zero_disp(r["adj_d"]), rk["adj_d"]),
        _bar_html("AdjT", _clean_zero_disp(r["adj_t"]), rk["adj_t"]),
    ])
    # Net landing range (Dec 17, 2026, Ron approved): where
    # the published Net is expected to land by season end,
    # from the calibrated GP-bucket SDs in landing_range.py.
    # Current-season hero only, so completed seasons never
    # carry a landing range. Missing gp/net omits the line.
    landing_txt = format_landing_range(r.get("net"), r.get("gp"))
    landing_html = (
        f"<p class=\"hero-line\"><strong>{landing_txt}</strong>"
        f"<br>That range is where the published Net is expected "
        f"to land by season end, not a confidence interval for "
        f"true strength. It shrinks as games pile up.</p>"
        if landing_txt else "")
    strength = _strength_line(rk)
    players = _top_players_by_rpr(team, season, 3)
    plist = ("<br>".join(
        _player_link_html(nm, ppg, rpr, slug, prefix="../")
        for nm, ppg, rpr, slug in players)
        if players else "No roster data.")
    form_html = ""
    entry = LOGS.get(season)
    tidx = LOG_IDX.get(season, {}).get(team)
    if entry is not None and tidx is not None:
        games = entry["logs"].get(tidx, [])
        names = entry["teams"]
        rank_of = {t: v[season]["row"]["rank"]
                   for t, v in TEAM_SEASONS.items()
                   if season in v}
        form = _last5_form(games)
        best, worst = _best_worst(games, names, rank_of)
        bits = []
        if form:
            bits.append(f"Last 5: {form}")
        if best:
            bits.append(best)
        if worst:
            bits.append(worst)
        if bits:
            form_html = ("<p class=\"hero-line\">"
                         + " &middot; ".join(bits) + "</p>")
    return (head + landing_html + bars + _bar_legend()
            + (f"<p class=\"hero-line\"><strong>{strength}"
               f"</strong></p>" if strength else "")
            + f"<p class=\"hero-line\"><strong>Key players:</strong>"
              f"<br>{plist}</p>"
            + form_html + "</div>")



def _bankroll_chart_html(night_rows, bal, profit, bets, wins,
                         night_details=None, staked=None,
                         trails=None):
    """Bankroll visual for the Paper Portfolio page: four big
    numbers, then an SVG line of the bankroll by night.
    night_rows is (date, bets, wins, staked, profit, balance).
    night_details is {date: [bet, ...]} where each bet has
    game, score, model, market, edge, stake, bet_team, won,
    pnl. Dots are clickable: tapping one shows that night's
    bets below the chart. All numbers come from the scored
    log, nothing invented. trails, when given, is a list of
    (short label, full label, night_rows, summary) for the
    switchable top visual: one line per strategy, same
    y-scale for all of them so switching never rescales
    the chart, and the big numbers switch with the line."""
    def _money(x):
        return f"${x:,.2f}" if abs(x) >= 100 else f"${x:.2f}"

    def _signed(x):
        return f"-{_money(abs(x))}" if x < 0 else f"+{_money(x)}"
    cover = (wins / bets) if bets else None
    cards = (
        "<div class=\"stat-cards\">"
        "<div class=\"stat-card\"><div class=\"stat-label\">"
        "Bankroll</div>"
        f"<div id=\"stat-bankroll\" class=\"stat-value{' down' if bal < 1000.0 else ' up'}\">"
        f"{_money(bal)}</div>"
        "<div class=\"stat-sub\">from $1,000 paper</div></div>"
        "<div class=\"stat-card\"><div class=\"stat-label\">"
        "Profit</div>"
        f"<div id=\"stat-profit\" class=\"stat-value{' down' if profit < 0 else ' up'}\">"
        f"{_signed(profit)}</div>"
        f"<div class=\"stat-sub\">{len(night_rows)} nights</div></div>"
        "<div class=\"stat-card\"><div class=\"stat-label\">"
        "Bets</div>"
        f"<div class=\"stat-value\">{bets}</div>"
        f"<div class=\"stat-sub\">{wins} wins</div></div>"
        "<div class=\"stat-card\"><div class=\"stat-label\">"
        "Staked</div>"
        f"<div id=\"stat-staked\" class=\"stat-value\">"
        f"{_money(staked) if staked is not None else '-'}</div>"
        "<div class=\"stat-sub\">total bet</div></div>"
        "<div class=\"stat-card\"><div class=\"stat-label\">"
        "Cover</div>"
        f"<div class=\"stat-value\">{cover:.1%}</div>"
        "<div class=\"stat-sub\">breakeven 52.4%</div></div>"
        "</div>")
    if not night_rows:
        return cards
    values = [1000.0] + [nr[5] for nr in night_rows]
    labels = ["Start"] + [f"{nr[0][4:6]}/{nr[0][6:8]}"
                          for nr in night_rows]
    # One line per trail, all on the same y-scale, so
    # switching never rescales the chart and never makes
    # a small move look big. The 2% trail peaks near
    # $1,542 and dips near $776, so that sets the range.
    trail_values = [values]
    trail_colors = ["#7ee787"]
    if trails:
        trail_values = [
            [1000.0] + [nr[5] for nr in t_rows]
            for _, _, t_rows, _ in trails]
        trail_colors = ["#7ee787", "#2fd673", "#8250df",
                        "#ff6b5e", "#bf8700"]
    all_values = [v for vs in trail_values for v in vs]
    ymin = int((min(all_values) - 15) // 10 * 10)
    ymax = int((max(all_values) + 15) // 10 * 10) + 10
    n = len(values)
    x0, x1, y0, y1 = 46.0, 592.0, 14.0, 176.0

    def _x(i):
        return (x0 + i * (x1 - x0) / (n - 1)
                if n > 1 else (x0 + x1) / 2)

    def _y(v):
        return y0 + (ymax - v) / (ymax - ymin) * (y1 - y0)
    def _trail_pts(t_values):
        return " ".join(f"{_x(i):.1f},{_y(v):.1f}"
                        for i, v in enumerate(t_values))

    def _trail_dots(t_idx, t_rows):
        # Clickable dots: every night dot carries its date.
        # A wide transparent hit circle makes each dot easy
        # to tap on a phone (Dec 4, 2026). Dots for a trail
        # other than Flat $5 show that trail's tooltip only;
        # the bet list below the chart is the Flat $5 list.
        parts = []
        for i, nr in enumerate(t_rows):
            v = nr[5]
            d = nr[0]
            ds = f"{d[4:6]}/{d[6:8]}"
            win_pct = nr[2] / nr[1] if nr[1] else 0.0
            tip = (f"{ds}: {_signed(nr[4])}, {nr[2]} of "
                   f"{nr[1]} won ({win_pct:.1%}), bankroll "
                   f"{_money(nr[5])}")
            color = trail_colors[t_idx % len(trail_colors)]
            parts.append(
                f"<circle class=\"bankroll-dot\" data-date=\"{d}\" "
                f"data-trail=\"{t_idx}\" data-tip=\"{tip}\" "
                f"tabindex=\"0\" role=\"button\" "
                f"aria-label=\"{ds}, bankroll {_money(v)}\" "
                f"cx=\"{_x(i + 1):.1f}\" cy=\"{_y(v):.1f}\" r=\"12\" "
                f"fill=\"transparent\"><title>{tip}</title></circle>"
                f"<circle class=\"bankroll-dot\" data-date=\"{d}\" "
                f"data-trail=\"{t_idx}\" data-tip=\"{tip}\" "
                f"cx=\"{_x(i + 1):.1f}\" cy=\"{_y(v):.1f}\" r=\"5\" "
                f"fill=\"{color}\" stroke=\"#0b0e13\" "
                "stroke-width=\"1\">"
                f"<title>{tip}</title></circle>")
        return "".join(parts)

    lines = []
    dot_groups = []
    end_texts = []
    for t_idx, t_values in enumerate(trail_values):
        color = trail_colors[t_idx % len(trail_colors)]
        shown = "" if t_idx == 0 else " style=\"display:none\""
        lines.append(
            f"<polyline class=\"trail-line\" data-trail=\"{t_idx}\""
            f" points=\"{_trail_pts(t_values)}\" fill=\"none\" "
            f"stroke=\"{color}\" stroke-width=\"2.5\" "
            "stroke-linejoin=\"round\" stroke-linecap=\"round\""
            f"{shown}/>")
        t_rows = trails[t_idx][2] if trails else night_rows
        dot_groups.append(
            f"<g class=\"trail-dots\" data-trail=\"{t_idx}\"{shown}>"
            f"{_trail_dots(t_idx, t_rows)}</g>")
        end_texts.append(
            f"<text class=\"trail-end\" data-trail=\"{t_idx}\" "
            f"x=\"{_x(n - 1):.1f}\" "
            f"y=\"{_y(t_values[-1]) - 10:.1f}\" font-size=\"13\" "
            "font-weight=\"700\" fill=\"#e8ecf1\" "
            f"text-anchor=\"end\"{shown}>"
            f"{_money(t_values[-1])}</text>")
    base_y = _y(1000.0)
    svg_parts = [
        "<svg viewBox=\"0 0 600 200\" role=\"img\" ",
        f"aria-label=\"Bankroll by night, {_money(values[0])} to {_money(values[-1])}\">",
        f"<line x1=\"{x0}\" y1=\"{base_y:.1f}\" x2=\"{x1}\" y2=\"{base_y:.1f}\" stroke=\"#8b949e\" stroke-dasharray=\"4 4\"/>",
        f"<text x=\"4\" y=\"{base_y + 4:.1f}\" font-size=\"11\" fill=\"#9aa7b4\">$1,000</text>",
        f"<text x=\"4\" y=\"{y0 + 4:.1f}\" font-size=\"11\" fill=\"#9aa7b4\">${ymax:,}</text>",
        f"<text x=\"4\" y=\"{y1:.1f}\" font-size=\"11\" fill=\"#9aa7b4\">${ymin:,}</text>",
        "".join(lines),
        f"<circle cx=\"{_x(0):.1f}\" cy=\"{_y(1000.0):.1f}\" r=\"3\" fill=\"#7ee787\"/>",
        "".join(dot_groups),
        "".join(end_texts),
        f"<text x=\"{_x(0):.1f}\" y=\"{y1 + 16:.1f}\" font-size=\"11\" fill=\"#9aa7b4\">{labels[0]}</text>",
        f"<text x=\"{_x(n - 1):.1f}\" y=\"{y1 + 16:.1f}\" font-size=\"11\" fill=\"#9aa7b4\" text-anchor=\"end\">{labels[-1]}</text>",
        "</svg>",
    ]
    svg = "".join(svg_parts)
    # Detail panels, one per night, hidden until its dot is
    # tapped. Losses first, so the games that lost that night
    # are at the top. Each row shows the game, the final score,
    # the model and market spreads, the edge, the bet, and
    # whether it won or lost.
    details = ""
    if night_details:
        parts = ["<p class=\"chart-hint\">Tap a dot on the chart "
                 "to see that night's bets (Flat $5 only). Hover "
                 "over a dot to see that night's profit or loss "
                 "and win rate for the strategy shown.</p>"]
        for nr in night_rows:
            d = nr[0]
            bets_d = night_details.get(d, [])
            if not bets_d:
                continue
            ds = f"{d[4:6]}/{d[6:8]}"
            rows = "".join(
                f"<tr><td>{html.escape(b['game'])}</td>"
                f"<td>{html.escape(b['score'])}</td>"
                f"<td>{html.escape(b['model'])}</td>"
                f"<td>{html.escape(b['market'])}</td>"
                f"<td>{b['edge']:+.1f}</td>"
                f"<td>{_money(b['stake'])} on "
                f"{html.escape(b['bet_team'])}</td>"
                f"<td class=\"{'won' if b['won'] else 'lost'}\">"
                f"{'Won' if b['won'] else 'Lost'}</td>"
                f"<td>{_signed(b['pnl'])}</td></tr>"
                for b in bets_d)
            parts.append(
                f"<div class=\"bankroll-night\" id=\"bankroll-night-{d}\" "
                "style=\"display:none\">"
                f"<h4>{ds}: {nr[1]} bets, {nr[2]} won, "
                f"staked {_money(nr[3])}, {_signed(nr[4])}, "
                f"bankroll {_money(nr[5])}</h4>"
                "<div class=\"table-scroll\"><table class=\"preds\">"
                "<thead><tr><th>Game</th><th>Final score</th>"
                "<th>Model</th><th>Market</th><th>Edge</th>"
                "<th>Bet</th><th>Result</th><th>P/L</th>"
                "</tr></thead><tbody>"
                + rows + "</tbody></table></div></div>")
        details = "".join(parts)
    trail_expls = {
        0: "Same $5, $10, $15 bets every night, no matter what "
           "happened before.",
        1: "1 unit is 0.5% of the bankroll that night, so bets "
           "grow a little as you win and shrink a little as "
           "you lose.",
        2: "Same as 0.5%, but 1% of the bankroll, so about "
           "twice the size and twice the swings.",
        3: "Same as 0.5%, but 2% of the bankroll, biggest bets "
           "and biggest swings.",
        4: "Bet normal after a losing night, 1.5x after one "
           "winning night, 2x after two in a row, then reset "
           "on a loss.",
    }
    switch_html = ""
    if trails:
        btns = []
        for t_idx, (short, full, _t_rows, summ) in enumerate(
                trails):
            active = " active" if t_idx == 0 else ""
            btns.append(
                f"<button type=\"button\" class=\"trail-tab{active}\" "
                f"data-trail=\"{t_idx}\" "
                f"data-bankroll=\"{_money(summ['bankroll'])}\" "
                f"data-bankroll-up=\"{'up' if summ['bankroll'] >= 1000.0 else 'down'}\" "
                f"data-profit=\"{_signed(summ['profit'])}\" "
                f"data-profit-up=\"{'up' if summ['profit'] >= 0 else 'down'}\" "
                f"data-staked=\"{_money(summ['staked'])}\" "
                f"data-expl=\"{html.escape(trail_expls.get(t_idx, ''))}\" "
                f"data-title=\"Bankroll over time, {html.escape(full)}\">"
                f"{html.escape(short)}</button>")
        switch_html = ("<div class=\"trail-switch\">"
                       + "".join(btns) + "</div>")
    return (cards
            + "<div class=\"bankroll-chart\">"
            + switch_html
            + "<p id=\"chart-title\" class=\"chart-title\">Bankroll "
            + "over time, Flat $5 (primary)</p>"
            + "<p id=\"trail-expl\" class=\"chart-hint\">"
            + trail_expls[0] + "</p>"
            + svg + details + "</div>"
            + "<script>(function(){var c=document.querySelector"
            "('.bankroll-chart');if(!c)return;var t=c.querySelectorAll"
            "('button.trail-tab');if(!t.length)return;t.forEach(function(b)"
            "{b.addEventListener('click',function(){var i=b.getAttribute"
            "('data-trail');t.forEach(function(x){x.classList.toggle"
            "('active',x===b)});c.querySelectorAll('.trail-line,.trail-dots,"
            ".trail-end').forEach(function(e){e.style.display=e.getAttribute"
            "('data-trail')===i?'':'none'});var ti=document.getElementById"
            "('chart-title');if(ti)ti.textContent=b.getAttribute('data-title');"
            "var ex=document.getElementById('trail-expl');if(ex)ex.textContent"
            "=b.getAttribute('data-expl');var bk=document.getElementById"
            "('stat-bankroll');if(bk){bk.textContent=b.getAttribute('data-bankroll');"
            "bk.className='stat-value '+b.getAttribute('data-bankroll-up');}"
            "var pr=document.getElementById('stat-profit');if(pr){pr.textContent"
            "=b.getAttribute('data-profit');pr.className='stat-value '+b.getAttribute"
            "('data-profit-up');}var st=document.getElementById('stat-staked');"
            "if(st)st.textContent=b.getAttribute('data-staked');});});})();"
            "</script>")


def paper_portfolio_section():
    """Paper betting portfolio, from data/prediction_scores.csv.

    Paper only, no real money. One row per game, latest forecast
    before tipoff, bet side is the model side of the market line,
    odds -110 flat: a win pays stake times 10/11, a loss is the
    full stake. Bankroll is $1,000 paper, 1 unit is $5 (0.5%).
    Primary rule, changed Dec 4, 2026 (Ron asked for all bets):
    bet every game where the model disagrees with the market by
    at least 3 points, tiered 1u for 3 to 4.9 pts, 2u for 5 to
    7.9 pts, 3u for 8+ pts, max 3u ($15) per game, no nightly
    cap. The flat $10 views and the weighted benchmarks
    are shown next to it, so no single threshold is cherry
    picked. All numbers are recomputed from the scored log on
    every build, no trades are invented.
    """
    if not SCORES_CSV.exists():
        return ("<section><h2>Paper Portfolio</h2>"
                "<p>No scored games yet, so there is no paper "
                "portfolio to show. The portfolio starts once "
                "score_predictions.py has scored finished games."
                "</p></section>")
    rows = read_csv(SCORES_CSV)
    scored = [r for r in rows if r.get("market_spread") not in (None, "")
              and r.get("edge_cover") != ""]
    scored.sort(key=lambda r: (r["game_date"], r["home"], r["away"]))
    if not scored:
        return ("<section><h2>Paper Portfolio</h2>"
                "<p>No scored games with a market line yet.</p>"
                "</section>")

    def flat_stats(sel, stake=10.0):
        n = len(sel)
        w = sum(int(r["edge_cover"]) for r in sel)
        staked = n * stake
        profit = w * stake * 10.0 / 11.0 - (n - w) * stake
        return {"n": n, "w": w, "rate": (w / n if n else None),
                "staked": staked, "profit": profit,
                "roi": (profit / staked if staked else None)}

    def tier_units(edge):
        a = abs(edge)
        return 3 if a >= 8 else 2 if a >= 5 else 1

    def weighted_stats(sel, base=5.0):
        n = len(sel)
        w = sum(int(r["edge_cover"]) for r in sel)
        staked = sum(tier_units(float(r["edge"])) * base for r in sel)
        profit = sum((tier_units(float(r["edge"])) * base * 10.0 / 11.0
                      if r["edge_cover"] == "1"
                      else -tier_units(float(r["edge"])) * base)
                     for r in sel)
        return {"n": n, "w": w, "rate": (w / n if n else None),
                "staked": staked, "profit": profit,
                "roi": (profit / staked if staked else None)}

    all_m = scored
    e2 = [r for r in scored if abs(float(r["edge"])) >= 2]
    e3 = [r for r in scored if abs(float(r["edge"])) >= 3]
    e5 = [r for r in scored if abs(float(r["edge"])) >= 5]
    s_all = flat_stats(all_m)
    s2 = flat_stats(e2)
    s3 = flat_stats(e3)
    s5 = flat_stats(e5)
    w2 = weighted_stats(e2)
    w3 = weighted_stats(e3)

    # Primary portfolio: edge 3+, tiered $5 unit, no nightly cap.
    # Every edge 3+ game is bet, Dec 4, 2026 change.
    from collections import defaultdict
    by_day = defaultdict(list)
    for r in e3:
        by_day[r["game_date"]].append(r)
    bal = 1000.0
    peak = 1000.0
    max_dd = 0.0
    bets = 0
    wins = 0
    skipped = 0
    night_rows = []
    for d in sorted(by_day):
        day = sorted(by_day[d], key=lambda r: -abs(float(r["edge"])))
        day_staked = 0.0
        day_profit = 0.0
        day_bets = 0
        day_wins = 0
        for r in day:
            stake = tier_units(float(r["edge"])) * 5.0
            win = r["edge_cover"] == "1"
            bets += 1
            wins += win
            day_bets += 1
            day_wins += win
            day_staked += stake
            pnl = stake * 10.0 / 11.0 if win else -stake
            day_profit += pnl
            bal += pnl
            peak = max(peak, bal)
            max_dd = max(max_dd, (peak - bal) / peak if peak else 0.0)
        night_rows.append((d, day_bets, day_wins, day_staked,
                           day_profit, bal))
    # Per-night bet details for the clickable chart dots.
    # Bet side is the model side of the market line: home when
    # the edge is positive, away when it is negative. Losses
    # first in each night, so the games that lost are on top.
    night_details = {}
    for d in sorted(by_day):
        day_bets = []
        for r in by_day[d]:
            stake = tier_units(float(r["edge"])) * 5.0
            win = r["edge_cover"] == "1"
            pnl = stake * 10.0 / 11.0 if win else -stake
            bet_team = (r["home"] if float(r["edge"]) >= 0
                        else r["away"])
            try:
                market = float(r["market_spread"])
                market_txt = (f"{r['home_short']} "
                              f"{market:+.1f}")
            except (TypeError, ValueError):
                market_txt = r.get("market_spread") or ""
            day_bets.append({
                "game": (f"{r['away_short'] or r['away']} at "
                         f"{r['home_short'] or r['home']}"),
                "score": (f"{r['away_short'] or r['away']} "
                          f"{r.get('away_score') or '-'}, "
                          f"{r['home_short'] or r['home']} "
                          f"{r.get('home_score') or '-'}"),
                "model": r.get("spread") or "",
                "market": market_txt,
                "edge": float(r["edge"]),
                "stake": stake,
                "bet_team": bet_team,
                "won": win,
                "pnl": pnl,
            })
        day_bets.sort(key=lambda b: (1 if b["won"] else 0,
                                     -abs(b["edge"])))
        night_details[d] = day_bets
    primary_profit = bal - 1000.0
    primary_staked = sum(nr[3] for nr in night_rows)

    # Escalating paper trails, added Dec 5, 2026 (Ron).
    # Same picks as the primary rule, edge 3+, tiered
    # 1u/2u/3u, -110, $1,000 start, no nightly cap. Only
    # the sizing changes, and it is recalculated at the
    # start of each night, because games on the same night
    # mostly tip at the same time. A bet-by-bet Paroli is
    # deliberately not a trail: it would assume you know
    # an earlier same-night result before betting a later
    # game, and its backtest profit changes with the sort
    # order inside a night, which is the tell that it is
    # not a real, runnable rule.
    def escalating_stats(kind, pct=None):
        trail_bal = 1000.0
        trail_peak = 1000.0
        trail_dd = 0.0
        trail_staked = 0.0
        trail_nights = []
        mult = 1.0
        for d in sorted(by_day):
            day = sorted(by_day[d],
                         key=lambda r: -abs(float(r["edge"])))
            if kind == "prop":
                unit = trail_bal * pct
            else:
                unit = 5.0
            night_profit = 0.0
            night_staked = 0.0
            night_bets = 0
            night_wins = 0
            for r in day:
                stake = tier_units(float(r["edge"])) * unit
                if kind == "paroli":
                    stake *= mult
                win = r["edge_cover"] == "1"
                pnl = stake * 10.0 / 11.0 if win else -stake
                night_profit += pnl
                night_staked += stake
                night_bets += 1
                night_wins += win
                trail_staked += stake
                trail_bal += pnl
                trail_peak = max(trail_peak, trail_bal)
                trail_dd = max(
                    trail_dd,
                    (trail_peak - trail_bal) / trail_peak
                    if trail_peak else 0.0)
            trail_nights.append((d, night_bets, night_wins,
                                 night_staked, night_profit,
                                 trail_bal))
            if kind == "paroli":
                mult = min(2.0, mult + 0.5) \
                    if night_profit > 0 else 1.0
        return ({"n": bets, "w": wins,
                 "rate": (wins / bets if bets else None),
                 "staked": trail_staked,
                 "profit": trail_bal - 1000.0,
                 "roi": ((trail_bal - 1000.0) / trail_staked
                         if trail_staked else None),
                 "bankroll": trail_bal, "max_dd": trail_dd},
                trail_nights)

    _primary_summary = {"n": bets, "w": wins,
                        "rate": (wins / bets if bets else None),
                        "staked": primary_staked,
                        "profit": primary_profit,
                        "roi": (primary_profit / primary_staked
                                if primary_staked else None),
                        "bankroll": bal, "max_dd": max_dd}
    _s05, _n05 = escalating_stats("prop", pct=0.005)
    _s1, _n1 = escalating_stats("prop", pct=0.01)
    _s2, _n2 = escalating_stats("prop", pct=0.02)
    _sp, _np = escalating_stats("paroli")
    escalating_trails = [
        ("Flat $5 (primary, for reference)", _primary_summary),
        ("1u = 0.5% of bankroll, nightly", _s05),
        ("1u = 1% of bankroll, nightly", _s1),
        ("1u = 2% of bankroll, nightly", _s2),
        ("Night Paroli: 1x, 1.5x, 2x after winning nights", _sp),
    ]
    # Same trails, in chart order, with their per-night rows,
    # so the top bankroll chart can switch between them.
    # Short labels are the switch buttons.
    chart_trails = [
        ("Flat $5", "Flat $5 (primary)", night_rows,
         _primary_summary),
        ("0.5%", "1u = 0.5% of bankroll, nightly", _n05, _s05),
        ("1%", "1u = 1% of bankroll, nightly", _n1, _s1),
        ("2%", "1u = 2% of bankroll, nightly", _n2, _s2),
        ("Paroli", "Night Paroli: 1x, 1.5x, 2x", _np, _sp),
    ]
    sig3 = _edge_significance(s3["rate"], s3["n"]) if s3["rate"] is not None else None
    sig2 = _edge_significance(s2["rate"], s2["n"]) if s2["rate"] is not None else None

    def money(x):
        return f"${x:,.2f}" if abs(x) >= 100 else f"${x:.2f}"

    def pct(x):
        return f"{x:.1%}" if x is not None else "-"

    def stat_row(label, st, note=""):
        return (f"<tr><td>{label}</td><td>{st['n']}</td>"
                f"<td>{pct(st['rate'])}</td>"
                f"<td>{money(st['staked'])}</td>"
                f"<td>{money(st['profit'])}</td>"
                f"<td>{pct(st['roi'])}</td><td>{note}</td></tr>")

    dates = sorted({r["game_date"] for r in scored})
    first = dates[0] if dates else ""
    last = dates[-1] if dates else ""
    nights = len({r["game_date"] for r in scored})

    # Content first: one plain line, then the bankroll chart
    # and the big numbers. The warning, the bankroll rules,
    # and the wallet rules live in Notes at the bottom.
    rules = ('<p class="warn"><strong>Paper only, no real money. '
             "No proven betting edge yet.</strong> Last season's "
             "test (built on 2024-25, tested on 2025-26) had our "
             "side winning the bet about 50% of the time at every "
             "gap size, and none of the live rates below is "
             "strong enough to count as proof. This page is a log "
             "we are building, not a list of picks.</p>"
             "<h3>How we trade, in plain words</h3>"
             "<p><strong>Paper money means fake money.</strong> "
             "We start with $1,000 of fake money. No real money "
             "goes in, and no real bets are placed.</p>"
             "<p><strong>The bankroll is $1,000.</strong> One unit "
             "is $5, which is 0.5% of the bankroll. A win at -110 "
             "odds pays $4.55 on a $5 bet. A loss costs the full "
             "$5.</p>"
             "<p><strong>We always bet our side.</strong> Our side "
             "is the team our guess favors against the Vegas "
             "line. We use the latest guess from before tipoff. "
             "One bet per game, and a game is never counted "
             "twice.</p>"
             "<p><strong>Edge 3+ points means our guess is at "
             "least 3 points away from the Vegas line.</strong> "
             "For example, if Vegas has a team by 5 and we have "
             "them by 9, the gap is 4 points, so we bet. If the "
             "gap is under 3 points, we skip the game.</p>"
             "<h3>How much we bet</h3>"
             "<p><strong>Tiered means the bet size grows with the "
             "gap.</strong> A gap of 3 to 4.9 points is $5. A "
             "gap of 5 to 7.9 points is $10. A gap of 8 or more "
             "points is $15.</p>"
             "<p><strong>Max $15 on one game.</strong> "
             "<strong>No nightly cap.</strong> "
             "We bet every game with a gap of 3 or more points, "
             "so no game is skipped because the night is busy.</p>"
             "<p><strong>Cover means our side won the bet.</strong> "
             "It beat the Vegas line. It does not mean our team "
             "won the game.</p>"
             "<p><strong>Breakeven is 52.4%.</strong> At -110 "
             "odds, you need to win about 52 out of 100 bets "
             "just to not lose money. Below that, you lose money "
             "over time, even if you win more bets than you "
             "lose.</p>"
             "<p><strong>Bigger gaps do not mean better odds "
             "here.</strong> In these games so far, our win rate "
             "does not go up as the gap gets bigger. The bet "
             "sizes are about risk, not about bigger gaps "
             "winning more.</p>"
             "<p><strong>Our win chance is not used to size "
             "bets.</strong> That number is the chance the home "
             "team wins the game, not the chance our side wins "
             "the bet. It is also too sure of itself when it "
             "says 60% to 90%.</p>"
             "<p><strong>Why there is no proven edge yet.</strong> "
             "Last season's test had our side winning about "
             "half the time at every gap size. The live numbers "
             "so far are small, and none of them is strong "
             "enough to say the model beats Vegas.</p>")
    out = ["<section><h2>Paper Portfolio</h2>",
           "<p class=\"lede\">Fake-money bets on the model vs the "
           "market. Started with $1,000. No real money.</p>",
           _bankroll_chart_html(night_rows, bal, primary_profit,
                                bets, wins, night_details,
                                primary_staked,
                                trails=chart_trails),
           f'<p class="datestamp">Scored {len(scored)} games '
           f"with a market line, {first} to {last}, "
           f"{nights} betting nights.</p>",
           "<h3>Simple metrics: $10 a bet</h3>",
           "<p>Each row below uses a flat $10 per bet. The "
           "weighted rows use bigger bets when the gap is "
           "bigger: $5 for a small gap, $10 for 5 or more "
           "points, $15 for 8 or more points.</p>",
           '<div class="table-scroll"><table class="preds">'
           "<thead><tr><th>Set</th><th>Bets</th><th>Cover</th>"
           "<th>Staked</th><th>Profit</th><th>ROI</th>"
           "<th>Note</th></tr></thead><tbody>",
           stat_row("$10, every game with a line", s_all,
                    "36 bets a night on average"),
           stat_row("$10, edge 2+ pts", s2, ""),
           stat_row("$10, edge 3+ pts (primary set)", s3,
                    "Below breakeven so far"),
           stat_row("$10, edge 5+ pts", s5, ""),
           stat_row("Weighted, edge 2+ pts", w2, ""),
           stat_row("Weighted, edge 3+ pts", w3, ""),
           "</tbody></table></div>",
           f'<p class="note">Primary portfolio (edge 3+, '
           f"tiered $5 unit, no nightly cap): {bets} bets, "
           f"{wins} wins ({(wins / bets if bets else 0):.1%} cover), "
           f"staked {money(primary_staked)}, profit "
           f"{money(primary_profit)}, bankroll "
           f"{money(bal)} from $1,000, worst drawdown "
           f"{max_dd:.1%}. No bets skipped. Edge 2+ pts won {pct(s2['rate'])} "
           f"of bets (p {sig2['p']:.3f} vs breakeven) and edge "
           f"3+ pts won {pct(s3['rate'])} "
           f"(p {sig3['p']:.3f} vs breakeven) on these samples. "
           f"The p number says how likely this result is by luck "
           f"alone. Neither one is strong enough to count as "
           f"proof.</p>",
           "<h3>Escalating paper trails</h3>",
           "<p>Same picks as the primary rule, edge 3+, tiered "
           "1u/2u/3u, -110, $1,000 start, no nightly cap. Only "
           "the size changes. The size is set at the start of "
           "each night, because games on the same night mostly "
           "tip at the same time. The Paroli trail bets 1x after "
           "a losing night, 1.5x after one winning night, and "
           "2x after two winning nights in a row, then resets "
           "on a losing night.</p>",
           "<p>These are sizing tests, not a better edge. A "
           "bigger size makes the dollars bigger in both "
           "directions, and the profit here is mostly size, "
           "not skill: the 2% trail staked about four times "
           "as much as the flat trail.</p>",
           '<div class="table-scroll"><table class="preds">'
           "<thead><tr><th>Trail</th><th>Bets</th><th>Cover</th>"
           "<th>Staked</th><th>Profit</th><th>ROI</th>"
           "<th>Bankroll</th><th>Worst drawdown</th>"
           "</tr></thead><tbody>",
           "".join(
               f"<tr><td>{html.escape(label)}</td>"
               f"<td>{st['n']}</td>"
               f"<td>{pct(st['rate'])}</td>"
               f"<td>{money(st['staked'])}</td>"
               f"<td>{money(st['profit'])}</td>"
               f"<td>{pct(st['roi'])}</td>"
               f"<td>{money(st['bankroll'])}</td>"
               f"<td>{st['max_dd']:.1%}</td></tr>"
               for label, st in escalating_trails),
           "</tbody></table></div>",
           "<p class=\"note\">No bet-by-bet Paroli trail is "
           "shown here on purpose. It would assume you know "
           "an earlier same-night result before betting a "
           "later game, and its profit changes with the sort "
           "order inside a night, so it is not a real, "
           "runnable rule.</p>",
           "<h3>Cover by edge size</h3>",
           "<p>A bigger gap does not mean a better chance to "
           "win, at least not in these games. That is why the "
           "bet sizes are about risk, not about bigger gaps "
           "winning more.</p>",
           '<div class="table-scroll"><table class="preds">'
           "<thead><tr><th>Edge</th><th>Bets</th><th>Cover</th>"
           "</tr></thead><tbody>"]
    for lo, hi in [(2, 3), (3, 4), (4, 5), (5, 6), (6, 8), (8, 99)]:
        sel = [r for r in scored
               if lo <= abs(float(r["edge"])) < hi]
        if not sel:
            continue
        w = sum(int(r["edge_cover"]) for r in sel)
        label = f"{lo} to {hi} pts" if hi < 99 else "8+ pts"
        out.append(f"<tr><td>{label}</td><td>{len(sel)}</td>"
                   f"<td>{w / len(sel):.1%} ({w}/{len(sel)})</td></tr>")
    out.append("</tbody></table></div>")
    out.append("<h3>Bankroll by night (primary rule)</h3>")
    out.append('<div class="table-scroll"><table class="preds">'
               "<thead><tr><th>Night</th><th>Bets</th><th>Wins</th>"
               "<th>Staked</th><th>Profit</th>"
               "<th>Bankroll</th></tr></thead><tbody>")
    for d, nb, nw, st, pf, b in night_rows:
        ds = f"{d[4:6]}/{d[6:8]}"
        out.append(f"<tr><td>{ds}</td><td>{nb}</td><td>{nw}</td>"
                   f"<td>{money(st)}</td><td>{money(pf)}</td>"
                   f"<td>{money(b)}</td></tr>")
    out.append("</tbody></table></div>")

    # Open bets from the latest predictions file.
    if PREDICTIONS_CSV is not None and PREDICTIONS_CSV.exists():
        upcoming = [r for r in _latest_snapshot_rows(
                        read_csv(PREDICTIONS_CSV))
                    if _is_upcoming_prediction(r)
                    and r.get("market_spread") not in (None, "")
                    and r.get("edge") not in (None, "")
                    and abs(float(r["edge"])) >= 3]
        upcoming.sort(key=lambda r: (r["date"],
                                     -abs(float(r["edge"]))))
        if upcoming:
            open_rows = []
            for r in upcoming:
                stake = tier_units(float(r["edge"])) * 5.0
                # Bet side is the model side of the market line:
                # home when the edge is positive, away when it is
                # negative. (Dec 4 fix: the old code used the
                # model favorite, which is wrong on a negative edge.)
                fav = r["home"] if float(r["edge"]) >= 0 else r["away"]
                open_rows.append((r, stake, fav))
            out.append("<h3>Open paper bets (latest slate, not yet settled)</h3>")
            out.append("<p>These come from the latest predictions "
                       "file. Only gaps of 3 or more points, same "
                       "bet sizes, no nightly cap. These "
                       "are fake-money bets placed before the game "
                       "starts. They settle once the game is "
                       "scored.</p>")
            out.append('<div class="table-scroll"><table class="preds">'
                       "<thead><tr><th>Game</th><th>Model</th>"
                       "<th>Market</th><th>Edge</th><th>Stake</th>"
                       "</tr></thead><tbody>")
            for r, stake, fav in open_rows:
                ds = f"{r['date'][4:6]}/{r['date'][6:8]}"
                out.append(f"<tr><td>{ds}: "
                           f"{html.escape(r['away_short'] or r['away'])} "
                           f"at {html.escape(r['home_short'] or r['home'])}</td>"
                           f"<td>{html.escape(r['spread'])}</td>"
                           f"<td>{r['market_spread']}</td>"
                           f"<td>{float(r['edge']):+.1f}</td>"
                           f"<td>{money(stake)} on "
                           f"{html.escape(fav)}</td></tr>")
            out.append("</tbody></table></div>")
            out.append(f'<p class="note">{len(open_rows)} open '
                       f"paper bets, {money(sum(s for _, s, _ in open_rows))} "
                       f"at risk. No edge games were left out.</p>")
    out.append("<h3>What would change the verdict</h3>")
    out.append("<p>What would change our mind: one rule that wins "
               "the bet more than 52.4% of the time, on at least "
               "500 new games we did not use to pick the rule, "
               "with a clear reason why it works, and with our "
               "win chances fixed so they are not too sure of "
               "themselves. Until then, fake money only.</p>")
    out.append('<p class="note">Full log in '
               '<a href="data/prediction_scores.csv">'
               "prediction_scores.csv</a> and the written plan in "
               '<a href="https://github.com/RD3-LIL/RonPom/blob/main/'
               'comparisons/paper_portfolio_plan.md">'
               "paper_portfolio_plan.md</a>.</p>")
    out.append("<div class=\"site-notes\"><details>"
               "<summary>Rules and notes</summary>"
               + rules + "</details></div>")
    out.append("</section>")
    return "".join(out)


def _nav_html(prefix=""):

    """The shared topnav, on every page the builder writes.
    prefix is "../" for pages under teams/ or players/.
    Ask was removed Dec 2, 2026 (parked, see build_chat_data.py);
    it is deliberately not in this list. Paper Portfolio was
    hidden Dec 5, 2026 (Ron: keep tracking it, remove it from
    the page for now); it is still built locally, just not
    linked here. Shot Profiles was removed Dec 11, 2026 (Ron:
    remove the page for now until we figure it out); the
    builder and mined data stay, the page and links are gone
    until the refresh workflow is fixed."""
    links = [("index.html", "Home"),
             ("ratings.html", "Ratings"),
             ("players.html", "Players"),
             ("live.html", "Live"),
             ("predictions.html", "Predictions"),
             ("distributions.html", "Distributions"),
             ("3season.html", "3-Season"),
             ("history.html", "History"),
             ("how-to-read.html", "How to read")]
    return ('<nav class="topnav">' + "".join(
        f'<a href="{prefix}{href}">{label}</a>'
        for href, label in links) + '</nav>')


def _team_page_notes(team, seasons_data):
    """Per-team flags shown at the top of a team page, as warn
    paragraphs. All three are presentation notes about data the
    page already carries; none of them changes a number.
    - Missouri State: its Nov 30 loss to Lindenwood is excluded
      from GP, W-L, and Net (ESPN published a final score but no
      box score), while other ratings include it.
    - West Florida: a Division I newcomer with no last-season
      rating, so its prior is just the league average.
    - Saint Francis: left Division I after 2025-26 (now
      Division III), so it has no 2026-27 rating at all."""
    notes = []
    cur = seasons_data.get("2026-27")
    ours = int(cur["row"]["rank"]) if cur else None
    tv = _torvik_rank(team)
    if team == "Missouri State Bears":
        notes.append(
            "Note: this team's Nov 30 loss to Lindenwood (84-61) is "
            "excluded from the GP, W-L, and Net on this page. ESPN "
            "published a final score but no box score, so there are "
            "no stats to rate from, and the game is listed under "
            "Skipped on the home page. Other ratings include "
            "the game, which is part of why Torvik has "
            "Missouri State "
            + (f"#{tv} while we have it #{ours}."
               if tv is not None and ours is not None else "."))
    if team == "West Florida Argonauts":
        notes.append(
            "Note: West Florida is a Division I newcomer with no "
            "last-season rating, so its prior is just the league "
            "average. That is part of why its early-season rank "
            "sits far from Torvik"
            + (f" (ours #{ours}, Torvik #{tv})."
               if tv is not None and ours is not None else "."))
    if team == "Saint Francis Red Wolves":
        notes.append(
            "Note: Saint Francis left Division I after the 2025-26 "
            "season and now plays Division III, so it has no "
            "2026-27 rating. The seasons below are its last "
            "Division I seasons.")
    return notes


def team_page_html(team, slug_by_team, upcoming):
    """One team's full page, as an HTML string.

    slug_by_team maps every rated team name to its slug, so
    game-log opponents link to their own pages too. upcoming
    is the list of predictions rows for this team (possibly
    empty). Uses the same CSS as the index page, so the team
    pages look like part of the same site.
    """
    seasons_data = TEAM_SEASONS[team]
    conf = ""
    for s in DISPLAY_SEASONS:
        if s in seasons_data and seasons_data[s]["conf"]:
            conf = seasons_data[s]["conf"]
            break
    # History-only teams (no 2026-27 season) must not carry the
    # site-wide current-season header as if it applied to them:
    # the Dec 2 ratings do not include them at all.
    if "2026-27" in seasons_data:
        stamp = f"<p class=\"datestamp\">{DATASTAMP}</p>"
    else:
        stamp = ("<p class=\"datestamp\">This team did not play "
                 "Division I in 2026-27, so it has no current-season "
                 "rating. The seasons below are its last Division I "
                 "seasons; the current-season ratings do not include "
                 "it.</p>")
    notes = "".join(
        f"<p class=\"warn\">{html.escape(n)}</p>"
        for n in _team_page_notes(team, seasons_data))
    parts = [f"<h1>{html.escape(team)}</h1>",
             f"<p class=\"subtitle\">"
             f"{html.escape(conf) if conf else 'College basketball'}"
             f" &middot; <a href=\"../index.html\">&larr; College "
             f"Ratings</a></p>",
             stamp,
             _nav_html("../"),
             notes]
    for season in DISPLAY_SEASONS:
        if season not in seasons_data:
            continue
        d = seasons_data[season]
        r = d["row"]
        w, l = d["record"]
        cutoff, events, d1_used = CUTOFFS[season]
        parts.append(f"<section><h2>{season}</h2>")
        parts.append(
            f"<p class=\"datestamp\">Data through "
            f"{_fmt_date(cutoff)} games: {events:,} events, "
            f"{d1_used:,} D1 games used.</p>")
        ncsos_txt = ""
        if SHOW_NCSOS[season]:
            ncsos_txt = (f" &middot; NCSOS "
                         f"{_clean_zero_disp(r['ncsos']) or '-'}"
                         f"{_rank_str(season, team, 'ncsos')}")
        parts.append(
            f"<p>Net rank #{r['rank']} &middot; AdjO "
            f"{_clean_zero_disp(r['adj_o'])}"
            f"{_rank_str(season, team, 'adj_o')} "
            f"&middot; AdjD {_clean_zero_disp(r['adj_d'])}"
            f"{_rank_str(season, team, 'adj_d')} &middot; Net "
            f"{_clean_zero_disp(r['net'])} "
            f"&middot; AdjT {_clean_zero_disp(r['adj_t'])}"
            f"{_rank_str(season, team, 'adj_t')} &middot; Luck "
            f"{_fmt_signed3(r['luck'])}"
            f"{_rank_str(season, team, 'luck')} &middot; SOS "
            f"{_clean_zero_disp(r['sos'])}"
            f"{_rank_str(season, team, 'sos')}"
            f"{ncsos_txt} &middot; {w}-{l} "
            f"(D1 games)</p>")
        if season == "2026-27":
            parts.append(_hero_html(team, season, d))
        entry = LOGS.get(season)
        tidx = LOG_IDX.get(season, {}).get(team)
        if entry is not None and tidx is not None:
            games = entry["logs"].get(tidx, [])
            names = entry["teams"]
            parts.append("<h3>Game log</h3>"
                         "<div class=\"table-scroll\">"
                         '<table class="gamelog"><thead><tr><th>Date</th>'
                         "<th>Opponent</th><th>Venue</th><th>Result</th>"
                         "<th>Score</th></tr></thead><tbody>")
            for g in games:
                opp = names[g[1]]
                opp_html = html.escape(opp)
                if opp in slug_by_team:
                    opp_html = (f"<a href=\"{slug_by_team[opp]}.html\">"
                                f"{opp_html}</a>")
                f_pts, a_pts = g[3], g[4]
                parts.append(
                    f"<tr><td>{g[0][4:6]}/{g[0][6:8]}</td>"
                    f"<td>{opp_html}</td><td>{g[2]}</td>"
                    f"<td>{'W' if f_pts > a_pts else 'L'}</td>"
                    f"<td>{f_pts}-{a_pts}</td></tr>")
            parts.append("</tbody></table></div>")
        else:
            parts.append("<p>No game log for this season.</p>")
        roster = (ROSTERS.get(season) or {}).get(team)
        parts.append("<h3>Roster</h3>")
        if roster:
            parts.append("<div class=\"table-scroll\">"
                         '<table class="roster"><thead><tr><th>Player</th>'
                         "<th>Pos</th><th>GP</th><th>PPG</th><th>ORtg</th>"
                         "<th>%Poss</th><th>%Min</th><th>RPR</th>"
                         "</tr></thead><tbody>")
            for p in roster:
                pos = (p[1] if p[1] not in ("", "NA", None)
                       else "&mdash;")
                name = html.escape(p[0])
                if len(p) > 8 and p[8]:
                    name = (f"<a href=\"../players/{p[8]}.html\">"
                            f"{name}</a>")
                cells = [name, pos, str(p[2])]
                for v in p[3:8]:
                    cells.append("\u2014" if v is None else _fmt1(v))
                parts.append("<tr>" + "".join(
                    f"<td>{c}</td>" for c in cells) + "</tr>")
            parts.append("</tbody></table></div>")
            parts.append('<p class="note">Sorted by minutes. ORtg is '
                         "approximate (no assist credit); RPR is our own "
                         "rating, not KenPom\u2019s kPOY."
                         + ("" if season == "2026-27"
                            else " Rotation players only (%Min \u2265 20); "
                            "full profiles in the players CSV.")
                         + (" Click a player name to open their profile "
                            "page, when their team is in the top 25 or they are in the top 150 by RPR."
                            if season == "2026-27" else "")
                         + "</p>")
        else:
            parts.append("<p>No roster data for this season.</p>")
        parts.append("</section>")
    if upcoming:
        parts.append("<section><h2>Upcoming games</h2>"
                     "<p>Predicted spreads for this team from the "
                     "predictions file. Lines move, and "
                     "some of these games may already have tipped. "
                     "The win/loss picks and the spread magnitudes "
                     "behind these spreads are both backtested "
                     "(2025-26: model MAE 10.39, market 8.86, no "
                     "betting edge). "
                     "Trap flags is the count of trap flags for the "
                     "favorite; a bold score means the game is "
                     "flagged as a trap, a plain score does not. See "
                     "the Predictions page for "
                     "the rules and the backtest.</p>"
                     "<div class=\"table-scroll\">"
                     '<table class="preds"><thead><tr><th>Tip-off</th>'
                     "<th>Opponent</th><th>Venue</th>"
                     "<th>Predicted spread</th><th>Team win%</th>"
                     "<th>Market</th><th>Edge</th><th>Trap flags</th>"
                     "</tr></thead><tbody>")
        for r in sorted(upcoming,
                        key=lambda x: (x["date"], x["tipoff"] or "")):
            is_home = r["home"] == team
            opp = r["away_short"] if is_home else r["home_short"]
            opp_full = r["away"] if is_home else r["home"]
            if r["neutral_site"] == "True":
                venue = "N"
            else:
                venue = "H" if is_home else "A"
            win_prob = float(r["home_win_prob"])
            team_win = win_prob if is_home else 1 - win_prob
            edge = float(r["edge"]) if r["edge"] else None
            edge_team = (edge if is_home else
                         (-edge if edge is not None else None))
            market = (f"{float(r['market_spread']):+.1f}"
                      if r["market_spread"] else "-")
            opp_html = html.escape(opp)
            if opp_full in slug_by_team:
                opp_html = (f"<a href=\"{slug_by_team[opp_full]}.html\">"
                            f"{opp_html}</a>")
            trap_score = r.get("trap_score") or "0"
            is_trap = r.get("trap") in ("True", True)
            trap_cell = (f"<strong>{trap_score}</strong>"
                         if is_trap else trap_score)
            trap_cls = " class=\"trap-row\"" if is_trap else ""
            parts.append(
                f"<tr{trap_cls}><td>{fmt_tipoff(r['tipoff'], r['date'])}</td>"
                f"<td>{opp_html}</td><td>{venue}</td>"
                f"<td>{html.escape(r['spread'])}</td>"
                f"<td>{team_win * 100:.1f}%</td>"
                f"<td>{market}</td>"
                f"<td>{f'{edge_team:+.1f}' if edge_team is not None else '-'}</td>"
                f"<td>{trap_cell}</td></tr>")
        parts.append("</tbody></table></div>"
                     '<p class="note">Market is the home team\u2019s line. '
                     "Edge is from this team\u2019s perspective: positive "
                     "means the model likes this team more than the "
                     "market does.</p></section>")
    body = "\n".join(parts)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(team)} | College Ratings</title>
<meta name="description" content="{html.escape(team)} ratings, game log, roster, and upcoming games on College Ratings, a KenPom-style system built from free ESPN box scores.">
<style>{CSS}</style>
</head>
<body>
{body}
<footer>
<p>Data: ESPN public scoreboard and box scores. Code and full CSVs:
<a href="{REPO}">RD3-LIL/RonPom on GitHub</a>. Built {BUILT}.
Torvik ratings from barttorvik.com. Not affiliated with KenPom or Bart Torvik.</p>
<p>Disclaimer: This site is for informational and entertainment purposes only. Nothing here is financial, investment, or betting advice, or a recommendation to place any wager. Predictions are statistical estimates, have no proven edge, and can be wrong. You are solely responsible for your own decisions. If you choose to bet, do so responsibly, only where legal, and never with money you cannot afford to lose.</p>
</footer>
</body>
</html>
"""


def build_team_pages():
    """Write teams/<slug>.html for every rated team.

    Returns (page count, total bytes). Fails loudly on a slug
    collision. Deletes stale teams/*.html files not written
    this run, so a renamed team cannot leave a dead page.
    """
    teams_dir = HERE / "teams"
    teams_dir.mkdir(exist_ok=True)
    upcoming = {}
    if PREDICTIONS_CSV is not None and PREDICTIONS_CSV.exists():
        # Only games that have not tipped yet: a date before
        # today, or a final score already in the data, is not
        # upcoming (see _is_upcoming_prediction).
        for r in _latest_snapshot_rows(read_csv(PREDICTIONS_CSV)):
            if not _is_upcoming_prediction(r):
                continue
            for key in (r["home"], r["away"]):
                upcoming.setdefault(key, []).append(r)
    seen = {}
    for team in TEAM_SEASONS:
        s = team_slug(team)
        if s in seen:
            raise SystemExit(f"slug collision: {team!r} and "
                             f"{seen[s]!r} both map to {s!r}")
        seen[s] = team
    slug_by_team = {team: s for s, team in seen.items()}
    written = set()
    total = 0
    for team in sorted(TEAM_SEASONS):
        text = team_page_html(team, slug_by_team,
                              upcoming.get(team, []))
        path = teams_dir / f"{slug_by_team[team]}.html"
        path.write_text(text)
        written.add(path.name)
        total += len(text.encode("utf-8"))
    for stale in teams_dir.glob("*.html"):
        if stale.name not in written:
            stale.unlink()
    return len(written), total


CSS = """
body { font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
  max-width: 960px; margin: 0 auto; padding: 24px 16px 64px; color: #e8ecf1;
  background: #0b0e13; color-scheme: dark; line-height: 1.5; }
/* Dec 9, 2026, Ron: dark theme, black background like the
   dark snapshot card. Links are green, muted text is grey. */
a { color: #7ee787; }
h1 { font-size: 2em; margin-bottom: 0; }
h2 { border-bottom: 1px solid #232b36; padding-bottom: 6px; margin-top: 40px; }
h3 { margin-top: 28px; }
.subtitle { color: #9aa7b4; margin-top: 4px; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; }
th, td { border: 1px solid #232b36; padding: 6px 10px; text-align: left; }
th { background: #11161d; }
/* Dec 4, 2026 homepage makeover: the nav is one sticky row at
   every width, horizontally scrollable on phones instead of
   wrapping to 3-4 lines and pushing the content down. It stays
   sticky because it is now a fixed single height (about 44px),
   so it can no longer cover a table header the way the old
   wrapping nav did. */
nav.topnav { position: sticky; top: 0; z-index: 20; background: #11161d;
  border-bottom: 1px solid #232b36; padding: 6px 0; display: flex;
  gap: 6px; flex-wrap: nowrap; overflow-x: auto;
  scrollbar-width: none; -webkit-overflow-scrolling: touch; }
nav.topnav::-webkit-scrollbar { display: none; }
nav.topnav a { padding: 7px 12px; border-radius: 999px; color: #7ee787;
  text-decoration: none; font-weight: 600; font-size: 14px;
  white-space: nowrap; flex-shrink: 0; border: 1px solid transparent; }
nav.topnav a:hover { background: #232b36; }
nav.topnav a:active { background: #0f2a1a; border-color: #7ee787; }
section, div[id] { scroll-margin-top: 60px; }
table.ratings { font-size: 13px; }
table.ratings th, table.ratings td { padding: 3px 8px; }
table.ratings thead th { cursor: pointer;
  user-select: none; }
/* Dec 2, 2026: the header is not sticky at any width. It was
   sticky at top: 40px, assuming a one-line nav about 40px tall,
   but the nav is actually about 46px tall, so the header slid
   under the nav and covered the first row on desktop too:
   Illinois rank 1 on Ratings, Krivas rank 1 on Top players
   (worse there, a one-line row with nothing to peek out).
   Phones and mid widths were already unstuck for the same
   bug. A fixed top cannot work at every width because the
   nav wraps, so the header now scrolls with the table. */
table.ratings thead th:hover { background: #232b36; }
table.ratings thead th.sorted-asc::after { content: " \\25B2"; }
table.ratings thead th.sorted-desc::after { content: " \\25BC"; }
table.ratings tbody tr:nth-child(even) td { background: #11161d; }
table.ratings tbody tr.team { cursor: pointer; }
table.ratings tbody tr.team:hover td { background: #16202e; }
table.ratings td:nth-child(n+5) { text-align: right; font-variant-numeric: tabular-nums; }
table.ratings td.torvik { text-align: right; font-variant-numeric: tabular-nums; }
table.ratings th:nth-child(2) { text-align: right; }
table.ratings td.net { font-weight: 700; }
table.ratings td .sub-rank { display: block; font-size: 10px;
  line-height: 1.1; color: #9aa7b4; font-weight: 400; }
tr.ill td { background: #2a2113 !important; font-weight: 600; }
.prov-tag { font-size: 12px; font-weight: 700; color: #ffd479;
  background: #2a2113; border: 1px solid #e3b341; border-radius: 999px;
  padding: 2px 8px; vertical-align: middle; margin-left: 8px;
  white-space: nowrap; }
.home-flag { display: block; font-size: 10px; line-height: 1.2;
  font-weight: 600; color: #ffd479; white-space: nowrap; }
tr.trap-row td { background: #2a2113; }
table.preds tbody tr.pred-row { cursor: pointer; }
table.preds tbody tr.pred-row:hover td { background: #16202e; }
tr.pred-detail td { background: #11161d; padding: 12px 14px;
  cursor: default; }
.matchup-head { font-size: 18px; font-weight: 700; margin: 0 0 8px; }
.matchup-summary { display: flex; gap: 16px; align-items: stretch;
  background: #11161d; border: 1px solid #232b36; border-radius: 10px;
  padding: 12px 14px; margin: 8px 0; }
.line-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; flex: 1; }
.line-cell .line-label { font-size: 11px; text-transform: uppercase;
  letter-spacing: .04em; color: #9aa7b4; }
.line-cell .line-value { font-size: 18px; font-weight: 700; }
.line-cell .line-sub { font-size: 12px; color: #9aa7b4; }
.story-box { background: #11161d; border-radius: 8px; padding: 10px 12px; margin: 8px 0; }
.matchup-detail details { margin-top: 12px; }
.matchup-detail summary { cursor: pointer; font-weight: 700; }
@media (max-width: 600px) {
  .line-grid { grid-template-columns: repeat(2, 1fr); }
}
.matchup-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
/* Dec 4, 2026: the matchup detail lives in a table row, so
   without a cap it lays out at the table's width and runs off
   a phone screen (the table is wider than the viewport). Cap
   the panel at the viewport so its text wraps on screen, and
   stack the two team columns on narrow screens. */
.pred-detail .matchup-detail { max-width: calc(100vw - 40px); }
@media (max-width: 600px) {
  .matchup-cols { grid-template-columns: 1fr; gap: 4px; }
  .cmp-val { width: 64px; }
  .cmp-track { min-width: 80px; }
  .hbar-val { width: 84px; }
}
.matchup-team { font-weight: 700; margin: 0 0 2px; }
.matchup-detail p { margin: 8px 0; }
.hero { border: 1px solid #232b36; border-radius: 8px;
  padding: 14px 16px; margin: 12px 0 20px; background: #11161d; }
.hero-top { display: flex; flex-wrap: wrap; gap: 6px 16px;
  align-items: baseline; }
.hero-rank { font-size: 2em; font-weight: 700; line-height: 1.1; }
.hero-net { font-size: 1.6em; font-weight: 700; line-height: 1.1; }
.hero-meta { color: #9aa7b4; font-size: 14px; }
.hero-line { margin: 10px 0 0; line-height: 1.9; }
.hbar-row { display: flex; align-items: center; gap: 8px; margin: 6px 0; }
.hbar-label { width: 44px; font-weight: 600; font-size: 13px;
  flex-shrink: 0; }
.hbar-track { position: relative; flex: 1; height: 14px;
  background: #232b36; border-radius: 7px; margin-top: 14px; }
.hbar-fill { position: absolute; left: 0; top: 0; bottom: 0;
  border-radius: 7px; background: #6ea8fe; z-index: 1; }
.hbar-avg { position: absolute; left: 50%; top: -3px; bottom: -3px;
  width: 2px; margin-left: -1px; background: #e8ecf1; z-index: 2; }
.hbar-avg-label { position: absolute; left: 50%; top: -14px;
  transform: translateX(-50%); font-size: 10px; font-weight: 700;
  color: #e8ecf1; white-space: nowrap; z-index: 2; }
.hbar-val { width: 104px; text-align: right; font-size: 13px;
  font-variant-numeric: tabular-nums; flex-shrink: 0; }
.hbar-legend { font-size: 12px; color: #9aa7b4; margin: 2px 0 0; }
.cmp-legend { font-size: 13px; margin: 8px 0 2px; }
.cmp-legend .dot { display: inline-block; width: 12px; height: 12px;
  border-radius: 3px; vertical-align: -1px; margin-right: 4px; }
.dot-away { background: #6ea8fe; }
.dot-home { background: #d97706; }
.cmp-row { display: flex; align-items: center;
  gap: 4px 6px; margin: 6px 0; }
.cmp-label { width: 40px; font-weight: 600; font-size: 13px;
  flex-shrink: 0; }
.cmp-val { width: 82px; font-size: 13px;
  font-variant-numeric: tabular-nums; flex-shrink: 0; }
.cmp-val-away { text-align: right; }
.cmp-val-home { text-align: left; }
.cmp-track { position: relative; flex: 1; min-width: 110px;
  height: 16px; background: #232b36; border-radius: 7px;
  margin-top: 14px; }
.cmp-net { position: absolute; top: 1px; bottom: 1px;
  border-radius: 6px; z-index: 1; }
.cmp-net.cmp-away { background: #6ea8fe; }
.cmp-net.cmp-home { background: #d97706; }
.cmp-avg { position: absolute; left: 50%; top: -3px; bottom: -3px;
  width: 2px; margin-left: -1px; background: #e8ecf1; z-index: 2; }
.cmp-avg-label { position: absolute; left: 50%; top: -14px;
  transform: translateX(-50%); font-size: 10px; font-weight: 700;
  color: #e8ecf1; white-space: nowrap; z-index: 2; }
.pred-search { display: flex; flex-wrap: wrap; gap: 8px;
  align-items: center; margin: 12px 0 4px; }
.pred-search input.filter { flex: 1; min-width: 200px; }
.pred-search button { padding: 6px 14px; font-size: 14px;
  border: 1px solid #232b36; border-radius: 6px; background: #11161d;
  cursor: pointer; }
.pred-search button:hover { background: #232b36; }
.past-detail-card { background: #11161d; border: 1px solid #232b36;
  border-radius: 8px; padding: 12px 14px; margin: 12px 0; }
.past-detail-card h4 { margin: 0 0 6px; }
.past-detail-card p { margin: 6px 0; }
/* Dec 4, 2026 homepage makeover: the hub cards are the first
   thing on the home page, two across on phones (the old
   minmax(240px) forced one narrow column on a phone) and three
   across on desktop. Bigger tap targets, a short description,
   and an arrow so each card reads as a place to go. */
.hub-intro { font-size: 13px; font-weight: 700; letter-spacing: .04em;
  text-transform: uppercase; color: #9aa7b4; margin: 16px 0 8px; }
.hub-cards { display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px; margin: 0 0 8px; }
a.hub-card { display: flex; flex-direction: column; min-height: 96px;
  border: 1px solid #232b36; border-radius: 12px; padding: 14px;
  text-decoration: none; color: #e8ecf1; background: #11161d;
  box-shadow: 0 1px 2px rgba(31, 35, 40, .06); }
a.hub-card:hover { background: #16202e; border-color: #7ee787; }
a.hub-card:active { background: #0f2a1a; }
a.hub-card strong { display: block; font-size: 17px; line-height: 1.25;
  color: #7ee787; margin-bottom: 4px; }
a.hub-card span.hub-desc { font-size: 13px; line-height: 1.4;
  color: #9aa7b4; }
a.hub-card span.hub-go { margin-top: auto; padding-top: 8px;
  font-size: 13px; font-weight: 700; color: #7ee787; }
@media (min-width: 700px) {
  .hub-cards { grid-template-columns: repeat(3, 1fr); gap: 12px; }
  a.hub-card { min-height: 110px; }
}
.top5-head { display: flex; flex-wrap: wrap; gap: 4px 12px;
  align-items: baseline; justify-content: space-between; }
.top5-head a { font-size: 14px; font-weight: 600;
  text-decoration: none; }
/* Dec 4, 2026, content-first pass: every page opens with one
   plain line a stranger can understand, then the main content.
   The long explanations live in a Notes section at the bottom.
   .lede is that one line. .stat-cards is the row of big numbers
   on the Paper Portfolio page, with the bankroll chart under it. */
.lede { font-size: 15px; color: #e8ecf1; margin: 6px 0 12px; }
.lede-note { font-size: 14px; color: #ffd479; margin: -6px 0 12px; }
.stat-cards { display: grid; grid-template-columns: repeat(2, 1fr);
  gap: 10px; margin: 12px 0; }
@media (min-width: 700px) {
  .stat-cards { grid-template-columns: repeat(5, 1fr); }
}
/* Dec 15, 2026, Ron: Us vs Torvik is just two boxes side
   by side, our ATS % and Torvik's, at every width. */
.torvik-cards { display: grid; grid-template-columns: repeat(2, 1fr);
  gap: 10px; margin: 12px 0; max-width: 640px; }
.stat-card { border: 1px solid #232b36; border-radius: 12px;
  padding: 12px 14px; background: #11161d; }
.stat-card .stat-label { font-size: 12px; font-weight: 700;
  letter-spacing: .04em; text-transform: uppercase;
  color: #9aa7b4; }
.stat-card .stat-value { font-size: 26px; font-weight: 700;
  line-height: 1.2; margin-top: 2px;
  font-variant-numeric: tabular-nums; }
.stat-card .stat-sub { font-size: 13px; color: #9aa7b4; }
.stat-card .stat-value.down { color: #ff6b5e; }
.stat-card .stat-value.up { color: #2fd673; }
.bankroll-chart { border: 1px solid #232b36; border-radius: 12px;
  padding: 12px 14px; background: #11161d; margin: 12px 0;
  position: relative; }
.daily-chart { border: 1px solid #232b36; border-radius: 12px;
  padding: 12px 14px; background: #11161d; margin: 12px 0; }
.daily-chart h3 { margin: 0 0 8px; }
.daily-chart svg { display: block; width: 100%; height: auto; }
.bankroll-tip { position: absolute; background: #e8ecf1;
  color: #0b0e13; padding: 6px 10px; border-radius: 6px;
  font-size: 13px; white-space: nowrap; pointer-events: none;
  z-index: 10; transform: translate(-50%, -100%);
  box-shadow: 0 2px 8px rgba(0,0,0,.25); }
.bankroll-chart .chart-title { font-size: 13px; font-weight: 700;
  color: #9aa7b4; margin: 0 0 4px; }
.trail-switch { display: flex; flex-wrap: wrap; gap: 4px;
  margin: 0 0 8px; }
button.trail-tab { padding: 4px 10px; font-size: 13px;
  border: 1px solid #232b36; border-radius: 999px; background: #11161d;
  cursor: pointer; }
button.trail-tab.active { background: #e8ecf1; color: #0b0e13;
  border-color: #e8ecf1; }
.bankroll-chart svg { display: block; width: 100%; height: auto; }
.bankroll-chart .chart-hint { font-size: 13px; color: #9aa7b4;
  margin: 8px 0 0; }
.bankroll-dot { cursor: pointer; }
.bankroll-dot:focus { outline: 2px solid #7ee787; outline-offset: 2px; }
.bankroll-night { margin-top: 12px; }
.bankroll-night h4 { margin: 0 0 6px; font-size: 14px; }
.bankroll-night td.won { color: #2fd673; font-weight: 700; }
.bankroll-night td.lost { color: #ff6b5e; font-weight: 700; }
.site-notes { margin-top: 28px; border-top: 1px solid #232b36;
  padding-top: 4px; }
.site-notes summary { cursor: pointer; font-weight: 700;
  font-size: 15px; padding: 10px 0 4px; color: #e8ecf1; }
.site-notes .subtitle { margin-top: 8px; }
tr.detail td { background: #11161d; padding: 10px 14px; cursor: default; }
.detail-box { margin-bottom: 8px; }
table.gamelog { font-size: 13px; width: auto; margin: 0; }
table.gamelog th, table.gamelog td { padding: 2px 10px; }
table.gamelog td:nth-child(n+3) { text-align: right; }
.detail-box h4 { margin: 14px 0 4px; }
table.roster { font-size: 13px; width: auto; margin: 0; }
table.roster th, table.roster td { padding: 2px 10px; }
table.roster td:nth-child(n+3) { text-align: right; }
a.team-link, a.team-page-link { color: #7ee787; text-decoration: none; }
a.team-link:hover, a.team-page-link:hover { text-decoration: underline; }
.conftabs { display: flex; flex-wrap: wrap; gap: 4px; margin: 8px 0 4px; }
button.conf-tab { padding: 3px 9px; font-size: 12px;
  border: 1px solid #232b36; border-radius: 999px; background: #11161d;
  cursor: pointer; }
button.conf-tab.active { background: #e8ecf1; color: #0b0e13;
  border-color: #e8ecf1; }
table.preds { font-size: 14px; }
table.preds td:nth-child(n+3) { text-align: right;
  font-variant-numeric: tabular-nums; }
input.filter { padding: 6px 10px; font-size: 14px; width: 240px;
  border: 1px solid #232b36; border-radius: 6px; margin: 4px 0; }
.leaders { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
.leaders table { font-size: 15px; }
.leaders td:nth-child(n+3) { text-align: right; }
@media (max-width: 700px) {
  .leaders { grid-template-columns: 1fr; }
  .matchup-cols { grid-template-columns: 1fr; }
  .hbar-val { width: 88px; }
  .cmp-label { width: 36px; }
  .cmp-val { width: 72px; font-size: 12px; }
  .cmp-track { min-width: 90px; }
  .hero { padding: 12px; }
  /* Dec 4, 2026: the nav no longer wraps, it scrolls sideways
     in one sticky row, so it stays sticky on phones too. The
     table header is static at every width since Dec 2, 2026. */
  body { padding-top: 16px; }
  h1 { font-size: 1.7em; }
}
.note { color: #9aa7b4; font-size: 14px; }
.signal-agree { color: #7ee787; background: #123524;
  border-radius: 4px; padding: 1px 4px; font-weight: 700; }
.datestamp { color: #9aa7b4; font-size: 14px; margin: 4px 0 0; }
.table-scroll { overflow-x: auto; }
.warn { background: #2a2113; border: 1px solid #e3b341; padding: 10px 14px;
  border-radius: 6px; }
footer { margin-top: 48px; color: #9aa7b4; font-size: 14px;
  border-top: 1px solid #232b36; padding-top: 16px; }
"""

JS = """
// Ratings tables: click-to-sort, text filter, conference tabs,
// and click a team row to expand its game log (GAME_LOGS is
// embedded in the page by the builder). Plain script, no
// network, no dependencies. Numeric columns sort on the
// data-v value; team and conference sort as text; W-L sorts on
// wins first (data-v is wins*100 - losses).
function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
function fmt1(v) {
  if (v === null || v === undefined) return "\u2014";
  // Normalize negative zero: -0.04 would render as "-0.0".
  var r = Math.round(v * 10) / 10;
  if (r === 0) r = 0;
  return r.toFixed(1);
}
function closeDetails(table) {
  table.querySelectorAll("tbody tr.detail").forEach(function (d) {
    d.remove();
  });
}
function applyFilter(table) {
  var q = table._q || "";
  var conf = table._conf || "";
  table.querySelectorAll("tbody tr:not(.detail)").forEach(function (r) {
    // Team is cells[2]: columns are Rk, Torvik, Team, Conf, ...
    var team = r.cells[2].textContent.toLowerCase();
    var ok = (q === "" || team.indexOf(q) !== -1)
      && (conf === "" || r.dataset.conf === conf);
    r.style.display = ok ? "" : "none";
  });
}
function openDetail(table, row) {
  var next = row.nextElementSibling;
  if (next && next.classList.contains("detail")) {
    next.remove();
    return;
  }
  closeDetails(table);
  var entry = GAME_LOGS[row.dataset.season];
  if (!entry || row.dataset.tidx === "") return;
  var games = entry.logs[row.dataset.tidx] || [];
  var teams = entry.teams;
  var c = row.cells;
  // Columns are Rk, Torvik, Team, Conf, W-L, Home, AdjO, AdjD, Net,
  // AdjT, Luck, SOS, [NCSOS].
  var html = '<div class="detail-box"><strong>' + esc(c[2].textContent)
    + '</strong> &mdash; AdjO ' + c[6].dataset.v + ' (#' + c[6].dataset.r + ') &middot; AdjD '
    + c[7].dataset.v + ' (#' + c[7].dataset.r + ') &middot; Net ' + c[8].dataset.v
    + ' &middot; AdjT ' + c[9].dataset.v + ' (#' + c[9].dataset.r + ') &middot; '
    + c[4].textContent + ' (D1 games)</div>'
    + '<table class="gamelog"><thead><tr><th>Date</th><th>Opponent</th>'
    + '<th>Venue</th><th>Result</th><th>Score</th></tr></thead><tbody>';
  games.forEach(function (g) {
    var f = g[3], a = g[4];
    html += "<tr><td>" + g[0].slice(4, 6) + "/" + g[0].slice(6, 8)
      + "</td><td>" + esc(teams[g[1]]) + "</td><td>" + g[2]
      + "</td><td>" + (f > a ? "W" : "L") + "</td><td>"
      + f + "-" + a + "</td></tr>";
  });
  html += "</tbody></table>";
  var roster = (ROSTERS[row.dataset.season] || {})[c[2].textContent];
  if (roster && roster.length) {
    html += "<h4>Roster</h4>"
      + '<table class="roster"><thead><tr><th>Player</th><th>Pos</th>'
      + "<th>GP</th><th>PPG</th><th>ORtg</th><th>%Poss</th>"
      + "<th>%Min</th><th>RPR</th></tr></thead><tbody>";
    roster.forEach(function (p) {
      var nm = esc(p[0]);
      if (p[8]) { nm = '<a href="players/' + p[8] + '.html">' + nm + "</a>"; }
      html += "<tr><td>" + nm + "</td><td>"
        + ((p[1] && p[1] !== "NA") ? esc(p[1]) : "\u2014")
        + "</td><td>" + p[2] + "</td><td>" + fmt1(p[3]) + "</td><td>"
        + fmt1(p[4]) + "</td><td>" + fmt1(p[5]) + "</td><td>"
        + fmt1(p[6]) + "</td><td>" + fmt1(p[7]) + "</td></tr>";
    });
    html += "</tbody></table>"
      + '<p class="note">Sorted by minutes. ORtg is approximate '
      + "(no assist credit); RPR is our own rating, not KenPom\u2019s "
      + "kPOY."
      + (row.dataset.season === "2026-27"
        ? " Click a player name to open their profile page, "
          + "when their team is in the top 25 or they are in the top 150 by RPR."
        : " Rotation players only (%Min \u2265 20); full profiles "
        + "in the players CSV.")
      + "</p>";
  }
  var tr = document.createElement("tr");
  tr.className = "detail";
  var td = document.createElement("td");
  td.colSpan = table.querySelectorAll("thead th").length;
  td.innerHTML = html;
  tr.appendChild(td);
  row.after(tr);
}
document.querySelectorAll("table.ratings").forEach(function (table) {
  var headers = table.querySelectorAll("thead th");
  headers.forEach(function (th, i) {
    th.addEventListener("click", function () {
      closeDetails(table);
      var asc = !th.classList.contains("sorted-asc");
      headers.forEach(function (h) {
        h.classList.remove("sorted-asc", "sorted-desc");
        h.setAttribute("aria-sort", "none");
      });
      th.classList.add(asc ? "sorted-asc" : "sorted-desc");
      th.setAttribute("aria-sort", asc ? "ascending" : "descending");
      var rows = Array.from(table.querySelectorAll("tbody tr:not(.detail)"));
      var numeric = th.dataset.t === "num" || th.dataset.t === "wl";
      rows.sort(function (a, b) {
        var va = a.cells[i].dataset.v, vb = b.cells[i].dataset.v;
        // Blank cells (Torvik dashes) sort last in either direction.
        var aBlank = va === "" || va === undefined;
        var bBlank = vb === "" || vb === undefined;
        if (aBlank && bBlank) return 0;
        if (aBlank) return 1;
        if (bBlank) return -1;
        var cmp = numeric ? (parseFloat(va) - parseFloat(vb))
          : (va < vb ? -1 : va > vb ? 1 : 0);
        return asc ? cmp : -cmp;
      });
      var body = table.querySelector("tbody");
      rows.forEach(function (r) { body.appendChild(r); });
    });
    // Keyboard: Enter or Space sorts, same as a click.
    th.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        th.click();
      }
    });
  });
  table.querySelectorAll("tbody tr.team").forEach(function (row) {
    row.addEventListener("click", function (e) {
      // The team name is a link to the team page; let it go
      // there instead of toggling the detail panel.
      if (e.target.closest("a")) return;
      openDetail(table, row);
    });
  });
});
document.querySelectorAll("input.filter").forEach(function (input) {
  input.addEventListener("input", function () {
    var table = document.getElementById(input.dataset.table);
    closeDetails(table);
    table._q = input.value.trim().toLowerCase();
    applyFilter(table);
  });
});
document.querySelectorAll(".conftabs").forEach(function (bar) {
  bar.addEventListener("click", function (e) {
    var btn = e.target.closest("button.conf-tab");
    if (!btn) return;
    bar.querySelectorAll("button").forEach(function (b) {
      b.classList.remove("active");
    });
    btn.classList.add("active");
    var table = document.getElementById(bar.dataset.table);
    closeDetails(table);
    table._conf = btn.dataset.conf;
    applyFilter(table);
  });
});
// Predictions tables: click a matchup row to expand its
// detail panel (built into the hidden row right below it).
// Clicking again, or another row, closes it.
document.querySelectorAll("table.preds tbody tr.pred-row").forEach(function (row) {
  row.addEventListener("click", function () {
    var next = row.nextElementSibling;
    if (!next || !next.classList.contains("pred-detail")) return;
    var open = next.style.display !== "none";
    document.querySelectorAll("tr.pred-detail").forEach(function (d) {
      d.style.display = "none";
    });
    next.style.display = open ? "none" : "";
  });
});
// Predictions search: one box filters both predictions
// tables live as you type (case-insensitive, matches team
// names, short names, and tip-off text, since the row text
// carries all of those). Non-matching rows and their hidden
// detail panels are hidden; matching rows still expand on
// click. The count is over the All predictions table, so a
// trap game listed in both tables counts once.
(function () {
  var input = document.getElementById("pred-search");
  if (!input) return;
  var section = document.getElementById("predictions");
  var count = document.getElementById("pred-count");
  var nomatch = document.getElementById("pred-nomatch");
  var clearBtn = document.getElementById("pred-clear");
  function applyPredSearch() {
    var q = input.value.trim().toLowerCase();
    var total = 0, shown = 0;
    section.querySelectorAll("table.preds").forEach(function (table) {
      var isAll = table.id === "pred-all";
      table.querySelectorAll("tbody tr.pred-row").forEach(function (row) {
        var hay = (row.textContent + " " +
          (row.getAttribute("data-search") || "")).toLowerCase();
        var ok = q === "" || hay.indexOf(q) !== -1;
        row.style.display = ok ? "" : "none";
        var next = row.nextElementSibling;
        if (next && next.classList.contains("pred-detail")) {
          next.style.display = "none";
        }
        if (isAll) {
          total++;
          if (ok) shown++;
        }
      });
    });
    if (count) {
      count.textContent = q === "" ? total + " games"
        : shown + " of " + total + " games";
    }
    if (nomatch) {
      nomatch.style.display = (q !== "" && shown === 0) ? "" : "none";
    }
  }
  input.addEventListener("input", applyPredSearch);
  if (clearBtn) {
    clearBtn.addEventListener("click", function () {
      input.value = "";
      applyPredSearch();
      input.focus();
    });
  }
  applyPredSearch();
})();
// Past games search: data is the compact JSON in
// #past-games-data, one array per scored game:
// [date, away, home, away_short, home_short, away_score,
//  home_score, margin, spread, market_spread, close_spread,
//  effective_source, effective_edge, effective_cover,
//  correct_pick, home_win_prob, bet_score, bet_letter,
//  bet_signal, bet_bets_h, bet_money_h, bet_pin,
//  bet_morning]. bet_* are null for games before Dec 8,
//  2026, when betting collection started. Shows the latest 20
// matches, latest first. Tap a result for a detail card
// with the final score and the spread verdict in plain
// words. No line means no spread result.
(function () {
  var input = document.getElementById("past-search");
  var dataEl = document.getElementById("past-games-data");
  if (!input || !dataEl) return;
  var games = [];
  try { games = JSON.parse(dataEl.textContent || "[]"); } catch (e) { games = []; }
  var results = document.getElementById("past-results");
  var detail = document.getElementById("past-detail");
  var count = document.getElementById("past-count");
  var clearBtn = document.getElementById("past-clear");
  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function fmtDate(ds) {
    return ds.length === 8 ? ds.slice(4, 6) + "/" + ds.slice(6, 8) : ds;
  }
  function fmtLine(v) {
    if (v === null || v === undefined || v === "") return "-";
    return (v > 0 ? "+" : "") + Number(v).toFixed(1);
  }
  function showDetail(g) {
    var date = g[0], away = g[1], home = g[2];
    var awayScore = g[5], homeScore = g[6];
    var actual = homeScore - awayScore;
    var margin = g[7];
    var market = g[9], close = g[10], source = g[11];
    var effEdge = g[12], effCover = g[13], correct = g[14];
    var line = market !== null && market !== undefined ? market : close;
    var lineLabel = market !== null && market !== undefined ? "Morning line"
      : (close !== null && close !== undefined ? "Close line (backfill)" : "No line");
    var winner = actual > 0 ? home : away;
    var modelFav = margin > 0 ? home : away;
    var modelLine = Math.abs(margin).toFixed(1);
    var html = '<div class="past-detail-card"><h4>'
      + esc(away) + " " + awayScore + " at " + esc(home) + " " + homeScore
      + "</h4><p>" + fmtDate(date) + ". Final score. "
      + esc(winner) + " won by " + Math.abs(actual) + ".</p>"
      + "<p>Model: " + esc(modelFav) + " by " + modelLine
      + " (home win " + Math.round(g[15] * 100) + "%).</p>"
      + "<p>Market: " + lineLabel + " "
      + (line !== null && line !== undefined ? fmtLine(line) : "-")
      + (line !== null && line !== undefined
        ? ", " + (Math.abs(line) < 0.05 ? "pick'em"
          : (line > 0 ? esc(away) : esc(home)) + " favored by "
            + Math.abs(line).toFixed(1)) : "") + ".</p>";
    if (line === null || line === undefined || effCover === null || effCover === undefined) {
      html += "<p><strong>Spread:</strong> no market line, so no spread result.</p>";
    } else {
      var covered = effCover === 1;
      var side = effEdge > 0 ? home : away;
      html += "<p><strong>Spread: " + (covered ? "covered" : "did not cover")
        + ".</strong> Model liked " + esc(side) + " by "
        + Math.abs(effEdge).toFixed(1) + " more than the market, and the actual margin "
        + "landed on " + (covered ? "that side." : "the other side.") + "</p>";
    }
    html += "<p><strong>Winner pick:</strong> "
      + (correct === 1 ? "correct, we picked " + esc(winner) + "."
        : correct === 0 ? "wrong, we picked " + esc(modelFav) + "."
        : "unknown.") + "</p>";
    // Betting data, good and bad laid out, no grade
    // (Dec 11, 2026, Ron). Payload: g[16] bets %, g[17]
    // money %, g[18] Pinnacle, g[19] morning line, g[20]
    // Torvik implied home margin (logged pregame Dec 11+).
    var betsH = g[16], moneyH = g[17], pinV = g[18], mornV = g[19];
    var torvikM = g[20];
    if (torvikM !== null && torvikM !== undefined) {
      var tvFav = torvikM > 0 ? home : away;
      var tvTxt = "<p><strong>Torvik implied:</strong> " + esc(tvFav)
        + " by " + Math.abs(torvikM).toFixed(1) + ".";
      if (line !== null && line !== undefined && actual + line !== 0) {
        var tvCovered = ((torvikM + line) > 0) === ((actual + line) > 0);
        tvTxt += " Torvik's side " + (tvCovered ? "covered" : "did not cover")
          + " the spread.";
      }
      html += tvTxt + "</p>";
    }
    if (betsH !== null && betsH !== undefined) {
      html += "<p><strong>Betting data for our pick:</strong></p>";
      function barRow(label, pctH, color) {
        var side = pctH >= 50 ? g[4] : g[3];
        var share = pctH >= 50 ? pctH : 100 - pctH;
        return '<div style="display:flex;align-items:center;gap:10px;margin:6px 0"><span style="width:48px;font-weight:700">' + label + '</span><div style="flex:1;height:10px;background:#232b36;border-radius:6px;overflow:hidden"><div style="height:100%;width:' + share.toFixed(0) + '%;background:' + color + '"></div></div><b>' + share.toFixed(0) + '%</b><span>on ' + esc(side) + '</span></div>';
      }
      if (moneyH !== null && moneyH !== undefined) {
        html += '<div style="background:#11161d;border:1px solid #232b36;border-radius:8px;padding:10px;margin:8px 0">' + barRow('Bets', betsH, '#ff6b5e') + barRow('Money', moneyH, '#2fd673') + '<p style="color:#9aa7b4;font-size:13px;margin:6px 0 0">Spread splits, not moneyline.</p></div>';
      }
      var pts = {good: [], bad: [], neutral: []};
      var modelH = -margin, mktH = line;
      function favTxt(v) {
        if (v === null || v === undefined) return "no line";
        if (Math.abs(v) < 0.05) return "pick'em";
        return esc(v < 0 ? g[4] : g[3]) + " by " + Math.abs(v).toFixed(1);
      }
      if (mktH === null || mktH === undefined || Math.abs(modelH - mktH) < 1) {
        pts.neutral.push("Model and market basically agreed, so there was no clear side to judge the betting data against.");
      } else {
        var ourSide = modelH < mktH ? "home" : "away";
        var our = ourSide === "home" ? g[4] : g[3];
        if (moneyH !== null && moneyH !== undefined) {
          var betsOur = ourSide === "home" ? betsH : 100 - betsH;
          var moneyOur = ourSide === "home" ? moneyH : 100 - moneyH;
          var gap = moneyOur - betsOur;
          var sharpTxt = "Sharp money: " + moneyOur.toFixed(0) + "% of money vs "
            + betsOur.toFixed(0) + "% of bets on " + esc(our)
            + " (gap " + (gap >= 0 ? "+" : "") + gap.toFixed(0) + ").";
          pts[gap >= 5 ? "good" : gap <= -5 ? "bad" : "neutral"].push(sharpTxt);
          if (betsOur >= 70) pts.bad.push("Public bets: " + betsOur.toFixed(0) + "% on " + esc(our) + ", crowded on our side.");
          else if (betsOur <= 30) pts.good.push("Public bets: only " + betsOur.toFixed(0) + "% on " + esc(our) + ", we were not with the public.");
          else pts.neutral.push("Public bets: " + betsOur.toFixed(0) + "% on " + esc(our) + ", not crowded either way.");
        }
        if (pinV !== null && pinV !== undefined) {
          var dPin = Math.abs(pinV - modelH), dMkt = Math.abs(mktH - modelH);
          var pinBase = "Pinnacle: " + favTxt(pinV) + ", model " + favTxt(modelH)
            + ", market " + favTxt(mktH);
          if (dPin < dMkt - 0.05) pts.good.push(pinBase + ", Pinnacle was closer to our model.");
          else if (dPin > dMkt + 0.5) pts.bad.push(pinBase + ", Pinnacle was further from our model than the market.");
          else pts.neutral.push(pinBase + ", Pinnacle was with the market.");
        } else {
          pts.neutral.push("Pinnacle: no line that day.");
        }
        if (mornV !== null && mornV !== undefined) {
          var moveBase = "market was " + favTxt(mornV) + " that morning, line "
            + favTxt(mktH) + ", model " + favTxt(modelH);
          if (Math.abs(mktH - modelH) < Math.abs(mornV - modelH) - 0.5)
            pts.good.push("Line moved toward our model: " + moveBase + ".");
          else if (Math.abs(mktH - modelH) > Math.abs(mornV - modelH) + 0.5)
            pts.bad.push("Line moved away from our model: " + moveBase + ".");
          else pts.neutral.push("Line did not move much that day: " + moveBase + ".");
        } else {
          pts.neutral.push("Line move: no morning line to compare.");
        }
      }
      [["good", "Good", "#2fd673", "\u2713"],
       ["bad", "Bad", "#ff6b5e", "\u2717"],
       ["neutral", "Neutral", "#9aa7b4", "\u2022"]].forEach(function (grp) {
        var kind = grp[0];
        if (kind === "neutral" && !pts[kind].length) return;
        html += '<div style="margin-top:8px"><strong style="color:'
          + grp[2] + '">' + grp[1] + "</strong></div>";
        var items = pts[kind].length ? pts[kind] : ["None."];
        items.forEach(function (t) {
          html += '<div style="padding:2px 0"><span style="color:'
            + grp[2] + ';font-weight:700">' + grp[3] + "</span> " + t + "</div>";
        });
      });
    } else {
      html += "<p><strong>Betting data:</strong> none, betting collection started Dec 8, 2026.</p>";
    }
    html += "</div>";
    detail.innerHTML = html;
    detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  function render() {
    var q = input.value.trim().toLowerCase();
    var matches = games.filter(function (g) {
      if (q === "") return true;
      var hay = (g[1] + " " + g[2] + " " + g[3] + " " + g[4] + " " + g[0]).toLowerCase();
      return hay.indexOf(q) !== -1;
    });
    var shown = matches.slice(0, 20);
    if (count) {
      count.textContent = q === ""
        ? games.length + " past games, latest 20 shown"
        : shown.length + " of " + matches.length + " matches";
    }
    if (!shown.length) {
      results.innerHTML = '<p class="note">No past games match that search.</p>';
      return;
    }
    var html = '<div class="table-scroll"><table class="preds"><thead><tr><th>Date</th><th>Matchup</th><th>Final</th><th>Model</th><th>Market</th><th>Spread</th></tr></thead><tbody>';
    shown.forEach(function (g) {
      var line = g[9] !== null && g[9] !== undefined ? g[9] : g[10];
      var spreadTxt = g[13] === 1 ? "Covered" : (g[13] === 0 ? "Missed" : "-");
      // Explicit favorite, Dec 11, 2026: a bare signed line
      // does not say who it is for. Line is home perspective
      // (negative = home favored), so show "Fav -X.X".
      var marketTxt = (line === null || line === undefined) ? "-"
        : (Math.abs(line) < 0.05 ? "Pick'em"
          : esc(line < 0 ? g[4] : g[3]) + " -" + Math.abs(line).toFixed(1));
      html += '<tr class="pred-row past-row" data-idx="' + games.indexOf(g) + '"><td>'
        + fmtDate(g[0]) + "</td><td>" + esc(g[3]) + " @ " + esc(g[4]) + "</td><td>"
        + g[5] + "-" + g[6] + "</td><td>" + esc(g[8] || "") + "</td><td>"
        + marketTxt + "</td><td>" + spreadTxt + "</td></tr>";
    });
    html += "</tbody></table></div>";
    results.innerHTML = html;
    results.querySelectorAll("tr.past-row").forEach(function (row) {
      row.addEventListener("click", function () {
        showDetail(games[parseInt(row.getAttribute("data-idx"), 10)]);
      });
    });
  }
  input.addEventListener("input", render);
  if (clearBtn) {
    clearBtn.addEventListener("click", function () {
      input.value = "";
      detail.innerHTML = "";
      render();
      input.focus();
    });
  }
  render();
})();
// Paper Portfolio bankroll chart: switch the top visual
// between strategies. One line per trail is already in the
// SVG, all on the same y-scale; switching just shows one
// line and its dots, and swaps the big Bankroll / Profit /
// Staked numbers and the chart title from the button's
// data attributes. The night bet list stays Flat $5 only.
(function () {
  var chart = document.querySelector(".bankroll-chart");
  if (!chart) return;
  var tabs = chart.querySelectorAll("button.trail-tab");
  if (!tabs.length) return;
  function moneyEl(id) { return document.getElementById(id); }
  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      var idx = tab.getAttribute("data-trail");
      tabs.forEach(function (t) {
        t.classList.toggle("active", t === tab);
      });
      chart.querySelectorAll(".trail-line, .trail-dots, "
        + ".trail-end").forEach(function (el) {
        el.style.display =
          el.getAttribute("data-trail") === idx ? "" : "none";
      });
      var title = document.getElementById("chart-title");
      if (title) title.textContent = tab.getAttribute("data-title");
      var expl = document.getElementById("trail-expl");
      if (expl) expl.textContent = tab.getAttribute("data-expl");
      var b = moneyEl("stat-bankroll");
      if (b) {
        b.textContent = tab.getAttribute("data-bankroll");
        b.className = "stat-value "
          + tab.getAttribute("data-bankroll-up");
      }
      var p = moneyEl("stat-profit");
      if (p) {
        p.textContent = tab.getAttribute("data-profit");
        p.className = "stat-value "
          + tab.getAttribute("data-profit-up");
      }
      var s = moneyEl("stat-staked");
      if (s) s.textContent = tab.getAttribute("data-staked");
      document.querySelectorAll(".bankroll-night").forEach(
        function (panel) { panel.style.display = "none"; });
    });
  });
})();
// Paper Portfolio bankroll chart: hover a dot for a tooltip
// with that night's profit/loss and win rate. The native SVG
// <title> tooltip did not show up for Ron (Dec 4), so this is
// a real div positioned over the dot, shown on mouseenter and
// hidden on mouseleave.
(function () {
  var chart = document.querySelector(".bankroll-chart");
  if (!chart) return;
  var tip = document.createElement("div");
  tip.className = "bankroll-tip";
  tip.style.display = "none";
  chart.appendChild(tip);
  document.querySelectorAll("circle.bankroll-dot").forEach(function (dot) {
    function showTip() {
      var text = dot.getAttribute("data-tip");
      if (!text) return;
      tip.textContent = text;
      tip.style.display = "block";
      var r = dot.getBoundingClientRect();
      var c = chart.getBoundingClientRect();
      tip.style.left = (r.left - c.left + r.width / 2) + "px";
      tip.style.top = (r.top - c.top - 8) + "px";
    }
    function hideTip() {
      tip.style.display = "none";
    }
    dot.addEventListener("mouseenter", showTip);
    dot.addEventListener("mousemove", showTip);
    dot.addEventListener("mouseleave", hideTip);
  });
})();
// Paper Portfolio bankroll chart: tap a dot to see that
// night's bets. Each dot carries data-date, each detail panel
// is bankroll-night-<date>. Tapping again, or another dot,
// closes it. Keyboard: Enter or Space on a focused dot.
document.querySelectorAll("circle.bankroll-dot").forEach(function (dot) {
  function toggleDot() {
    // The bet list below the chart is the Flat $5 list
    // only, so dots on any other trail show a tooltip
    // and do not open it.
    if (dot.getAttribute("data-trail")
        && dot.getAttribute("data-trail") !== "0") return;
    var date = dot.getAttribute("data-date");
    var panel = document.getElementById("bankroll-night-" + date);
    if (!panel) return;
    var wasOpen = panel.style.display !== "none";
    document.querySelectorAll(".bankroll-night").forEach(function (p) {
      p.style.display = "none";
    });
    if (!wasOpen) {
      panel.style.display = "";
      panel.scrollIntoView({behavior: "smooth", block: "nearest"});
    }
  }
  dot.addEventListener("click", toggleDot);
  dot.addEventListener("keydown", function (e) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggleDot();
    }
  });
});
// Team names in the ratings tables and the top-players table
// are plain links to teams/<slug>.html, so they need no
// handler here. Clicking a team row anywhere else still opens
// the inline detail panel (see the guard in the row handler
// above, which lets link clicks through).
"""

# Conference ids needed across all three seasons, mapped once
# and shared by the sections.
needed_conf_ids = set()
for _s in SEASONS:
    for _g in season_games(_s):
        for _k in ("home_conf_id", "away_conf_id"):
            if _g.get(_k):
                needed_conf_ids.add(_g[_k])
CONF_BY_ID, CONF_UNMAPPED = conf_map(needed_conf_ids)
if CONF_UNMAPPED:
    print(f"WARNING: no label for conference ids {CONF_UNMAPPED}; "
          "those Conf cells are blank")
print(f"Conference map: {len(CONF_BY_ID)} ids "
      f"({', '.join(sorted(CONF_BY_ID.values()))})")

# Game logs, rosters, and per-season team data, filled in by
# season_section as each section is built. TEAM_SEASONS maps a
# team name to {season: {"row": ratings CSV row, "record":
# (wins, losses), "conf": conference label}}; LOG_IDX maps a
# season to {team name: index into that season's log teams}.
LOGS = {}
ROSTERS = {}
LOG_IDX = {}
TEAM_SEASONS = {}
SEASON_RANKS = {}

# Date stamp, staleness, and NCSOS visibility, computed here
# from the data files on disk. Nothing below is a hardcoded
# date: the stamp, the cutoff, and the stale label all follow
# whatever the data files actually contain on this run.
TODAY_CT = datetime.now(ZoneInfo("America/Chicago"))
TODAY_STR = TODAY_CT.strftime("%Y%m%d")
BUILT_FULL = TODAY_CT.strftime("%B %-d, %Y, %-I:%M %p CT")
# Date-only stamp for the page footers. This must live at module
# level: team_page_html (called by build_team_pages at the end
# of main) reads the global BUILT, and a local definition inside
# main is not visible to it. That scoping mistake broke the
# Nov 25 daily build with NameError: BUILT not defined.
BUILT = TODAY_CT.strftime("%B %-d, %Y")


def _fmt_date(ds):
    """'20261119' -> 'Nov 19'."""
    return datetime.strptime(ds, "%Y%m%d").strftime("%b %-d")


def _season_cutoff(season):
    """(latest played date, events, D1 games used) for a season.

    Events and the cutoff date come from the games file. D1
    games used comes from the ratings CSV (sum of GP / 2),
    because that is the game set the displayed ratings were
    actually solved on. The two usually agree, but they can
    differ if the ratings were built before a re-fetch fixed
    a box score: on Nov 20 the games file held 803 D1 games
    while the ratings were solved on 801, because the Nov 10
    Vanderbilt-Memphis and Iowa-Virginia Tech box scores were
    cached empty when the ratings were built. That stale-cache
    bug was fixed Nov 20 (both games re-fetched, validation
    gate added to daily_update.sh), and the counts agree again
    (854 on the Nov 21 run). The stamp must match the ratings
    on display, so the CSV is the source here. The cutoff date
    is derived the same way (see _rated_cutoff): on Nov 28 the
    games file runs through Nov 27 while the ratings stop at
    Nov 26, so the stamp says Nov 26, not Nov 27."""
    games = season_games(season)
    cutoff, d1 = _rated_cutoff(season)
    return cutoff, len(games), d1


CUTOFFS = {s: _season_cutoff(s) for s in SEASONS}


def _conf_game_count(season):
    """Played D1 games where both teams share a conference id."""
    return sum(1 for g in season_games(season)
               if (g["home_score"] or g["away_score"])
               and is_d1_game(g) and not g.get("stats_missing")
               and g.get("home_conf_id")
               and g.get("home_conf_id") == g.get("away_conf_id"))


CONF_GAME_COUNTS = {s: _conf_game_count(s) for s in SEASONS}

# NCSOS duplicates SOS until conference play starts. On Nov 20
# only 2 conference games had been played and NCSOS equalled
# SOS for 362 of 365 teams, so the column is hidden while
# conference games are scarce. 50 games is the threshold,
# roughly a week into conference play.
NCSOS_MIN_CONF_GAMES = 50
SHOW_NCSOS = {s: CONF_GAME_COUNTS[s] >= NCSOS_MIN_CONF_GAMES
              for s in SEASONS}

# Predictions staleness: the file is named for the day
# predict.py generated it. If that day is before today, the
# games in it have tipped and the section is labelled stale.
PREDICTIONS_DATE = None
if PREDICTIONS_CSV is not None:
    _m = re.search(r"(\d{4})_(\d{2})_(\d{2})",
                   PREDICTIONS_CSV.name)
    if _m:
        PREDICTIONS_DATE = f"{_m.group(1)}{_m.group(2)}{_m.group(3)}"
PREDICTIONS_STALE = (PREDICTIONS_DATE is not None
                     and PREDICTIONS_DATE < TODAY_STR)

# Played games in 2026-27, keyed (home, away, date).
PLAYED_KEYS = {(g["home"], g["away"], g["date"])
               for g in season_games("2026-27")
               if g["home_score"] or g["away_score"]}


def _is_upcoming_prediction(r):
    """True only if the predicted game has not tipped yet: its
    date is today or later, and no final score for it is in
    the data."""
    return (r["date"] >= TODAY_STR
            and (r["home"], r["away"], r["date"]) not in PLAYED_KEYS)


# Current-season stamp, e.g. "Ratings through Nov 20 games,
# built Nov 21, 2026, 6:01 AM CT. 1,129 events, 854 D1 games
# used". Shown at the top of the index and every team page.
_cut, _ev, _d1 = CUTOFFS["2026-27"]
DATASTAMP = (f"Ratings through {_fmt_date(_cut)} games, built "
             f"{BUILT_FULL} · {_ev:,} events, {_d1:,} D1 games used")


def _skipped_note():
    """One-line flag for games excluded from the ratings.

    Read from data/skipped_games.json (ESPN published a final
    score but no box score). Empty string when nothing is
    skipped, so the index stays clean most days.
    """
    try:
        skipped = json.loads((DATA / "skipped_games.json").read_text())
    except (OSError, ValueError):
        return ""
    if not skipped:
        return ""
    bits = []
    for s in skipped:
        bits.append(f"{s['away']} {s['away_score']}, "
                    f"{s['home']} {s['home_score']} "
                    f"({_fmt_date(s['date'])})")
    return ('<p class="warn">Skipped from the ratings: ' + "; ".join(bits) +
            " &mdash; ESPN published a final score but no box score, "
            "so there are no stats to rate from.</p>")


SKIPPED_NOTE = _skipped_note()

# One-sentence method summary, used in the home hub About
# section and in the 2026-27 ratings Notes. It never leads
# a page, it is the method in one line for anyone who asks.
SUBTITLE = ("College Ratings is a KenPom-style rating system for "
            "all 365 Division I teams, built from free ESPN box "
            "scores. AdjO, AdjD, Net, and AdjT come from an "
            "opponent-adjusted solve per 100 possessions, starting "
            "from each team's last-season rating, regressed 0.85 "
            "toward the league average, with the prior weight "
            "(not the value) scaled by returning minutes. "
            "Predictions compare the model spread and total with "
            "the market, Pinnacle, and Torvik's implied spread, "
            "and flag signal games where the betting data shows a "
            "locked signal, highlighted green when it agrees with "
            "the model. Torvik, market, Pinnacle, and betting data "
            "are comparison only and never feed the ratings or "
            "picks, and the model has no proven betting edge yet.")

# Short plain description for search results and link previews.
SITE_DESCRIPTION = ("KenPom-style college basketball ratings for all "
                    "365 Division I teams, built from free ESPN box "
                    "scores, with player ratings, model spreads and "
                    "totals next to the market, Pinnacle, and Torvik, "
                    "and a signal games watch list.")


# Torvik comparison column, from data/torvik_2026_27.json.
# Dec 11, 2026, Ron: Torvik replaces the hand-recorded KP
# column because Torvik refreshes daily on his own and KP
# did not. fetch_torvik.py downloads Torvik's free public
# CSV in the daily update and writes this JSON; build_page
# only reads it from disk, never refetches, so intraday
# Predictions rebuilds use the committed file. Display and
# comparison only: Torvik never feeds our ratings, picks,
# picks, or paper portfolio. Empty when the file is
# absent, so a build without it still works and shows dashes.
# The old data/kenpom_2026_27.json stays in the repo for
# history; it is no longer displayed.
TORVIK_MAP = {}
TORVIK_META = {}
try:
    _tv = json.loads((DATA / "torvik_2026_27.json").read_text())
    TORVIK_MAP = _tv.get("teams", {}) or {}
    TORVIK_META = {k: _tv.get(k) for k in
                   ("source", "source_url", "fetched_at",
                    "fetched_at_chicago", "mapped_count",
                    "torvik_rows")}
except (OSError, ValueError):
    pass

# Same home-court value our model uses (predict.py
# HOME_COURT, pts per 100 poss, 0 on a neutral floor), so
# Torvik's implied spread is converted the same way ours is.
TORVIK_HOME_COURT = 5.33


def _torvik_rank(team):
    row = TORVIK_MAP.get(team)
    return row.get("rank") if row else None


def _torvik_implied_margin(home, away, neutral):
    """Torvik's implied home margin in points, or None.

    Same conversion as our model (backtest.margin_model):
    per-100 margin is net_home - net_away + home court,
    scaled by expected possessions (average AdjT) / 100.
    Torvik net is adjoe - adjde from the stored JSON.
    Display only; never an input to our spread or picks."""
    h = TORVIK_MAP.get(home)
    a = TORVIK_MAP.get(away)
    if not h or not a:
        return None
    try:
        per_100 = (float(h["net"]) - float(a["net"])
                   + (0.0 if neutral else TORVIK_HOME_COURT))
        poss = (float(h["adjt"]) + float(a["adjt"])) / 2.0
    except (KeyError, TypeError, ValueError):
        return None
    return per_100 * poss / 100.0


# Torvik spread tracking, forward only from Dec 11, 2026.
# Ron wants to see if his model beats Torvik's implied
# spread. Each game-day build snapshots that day's games
# before tipoff into data/torvik_spread_log.csv: our margin,
# Torvik's implied margin, and the market line, all pregame.
# First snapshot wins, a row is never rewritten. No backfill
# for earlier games: today's Torvik ratings already include
# those results, so scoring them would be lookahead. The
# head-to-head record is computed at build time by joining
# the log to prediction_scores.csv finals, same games and
# same line for both sides.
TORVIK_LOG = DATA / "torvik_spread_log.csv"
TORVIK_LOG_FIELDS = ["game_date", "tipoff", "home", "away",
                     "home_short", "away_short", "neutral_site",
                     "model_margin", "torvik_margin",
                     "market_spread", "captured_at",
                     "torvik_fetched_at"]


def _torvik_log_rows():
    if not TORVIK_LOG.exists():
        return []
    try:
        return read_csv(TORVIK_LOG)
    except OSError:
        return []


def _snapshot_torvik_log():
    """Log today's not-yet-tipped games, pregame. Idempotent:
    games already in the log are left exactly as first seen."""
    if not TORVIK_MAP or PREDICTIONS_CSV is None:
        return
    try:
        rows = _latest_snapshot_rows(read_csv(PREDICTIONS_CSV))
    except OSError:
        return
    existing = _torvik_log_rows()
    seen = {(r["game_date"], r["home"], r["away"]) for r in existing}
    now = datetime.now(ZoneInfo("America/Chicago"))
    added = []
    for r in rows:
        if r.get("date") != TODAY_STR:
            continue
        key = (r["date"], r["home"], r["away"])
        if key in seen:
            continue
        # Pregame only: skip anything that already tipped.
        try:
            tip = datetime.strptime(
                r["tipoff"], "%Y-%m-%dT%H:%MZ").replace(
                    tzinfo=ZoneInfo("UTC"))
            if tip <= now:
                continue
        except (KeyError, ValueError):
            pass
        tv = _torvik_implied_margin(
            r["home"], r["away"], r.get("neutral_site") == "True")
        if tv is None:
            continue
        added.append({
            "game_date": r["date"], "tipoff": r.get("tipoff", ""),
            "home": r["home"], "away": r["away"],
            "home_short": r.get("home_short", ""),
            "away_short": r.get("away_short", ""),
            "neutral_site": r.get("neutral_site", ""),
            "model_margin": r.get("margin", ""),
            "torvik_margin": f"{tv:.4f}",
            "market_spread": r.get("market_spread", ""),
            "captured_at": now.isoformat(timespec="seconds"),
            "torvik_fetched_at": TORVIK_META.get("fetched_at") or "",
        })
    if not added:
        return
    all_rows = sorted(existing + added,
                      key=lambda r: (r["game_date"], r["tipoff"],
                                     r["home"]))
    with open(TORVIK_LOG, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TORVIK_LOG_FIELDS)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k, "") for k in TORVIK_LOG_FIELDS})
    print(f"Torvik log: added {len(added)} games for {TODAY_STR}, "
          f"{len(all_rows)} total")


def _torvik_tracking():
    """Head-to-head numbers: us vs Torvik, same scored games,
    same line. Returns a dict, or None with no log yet."""
    log = _torvik_log_rows()
    if not log:
        return None
    scores = {}
    if SCORES_CSV.exists():
        for r in read_csv(SCORES_CSV):
            scores[(r.get("game_date"), r.get("home"),
                    r.get("away"))] = r
    n = ats_n = tv_wins = model_wins = 0
    tv_mae = model_mae = 0.0
    tv_winner = model_winner = 0
    for r in log:
        sc = scores.get((r["game_date"], r["home"], r["away"]))
        if not sc or not sc.get("actual_home_margin"):
            continue
        actual = float(sc["actual_home_margin"])
        model_m = float(r["model_margin"])
        tv_m = float(r["torvik_margin"])
        n += 1
        tv_mae += abs(tv_m - actual)
        model_mae += abs(model_m - actual)
        if actual != 0:
            tv_winner += int((tv_m > 0) == (actual > 0))
            model_winner += int((model_m > 0) == (actual > 0))
        line = r.get("market_spread") or sc.get("market_spread") \
            or sc.get("close_spread")
        if line in (None, ""):
            continue
        line = float(line)
        if actual + line == 0:
            continue  # push, counts for neither side
        ats_n += 1
        covered_home = (actual + line) > 0
        tv_wins += int(((tv_m + line) > 0) == covered_home)
        model_wins += int(((model_m + line) > 0) == covered_home)
    return {"logged": len(log), "scored": n, "ats_n": ats_n,
            "tv_wins": tv_wins, "model_wins": model_wins,
            "tv_mae": tv_mae / n if n else None,
            "model_mae": model_mae / n if n else None,
            "tv_winner": tv_winner, "model_winner": model_winner,
            "since": min(r["game_date"] for r in log)}


def _torvik_tracking_html():
    """Us vs Torvik on Predictions. Dec 15, 2026, Ron: just
    two boxes side by side, one Torvik's ATS % and one ours,
    big % with the record under it. Margin error and winner
    picks dropped from the card. Forward tracking only."""
    t = _torvik_tracking()
    if not t:
        return ""
    since = _fmt_date(t["since"])
    attrs = (f'data-torvik-logged="{t["logged"]}" '
             f'data-torvik-scored="{t["scored"]}" '
             f'data-torvik-ats-n="{t["ats_n"]}" '
             f'data-torvik-ats-wins="{t["tv_wins"]}" '
             f'data-model-ats-wins="{t["model_wins"]}"')
    def _box(label, wins):
        value = (f"{wins / t['ats_n']:.1%}"
                 if t["ats_n"] else "-")
        return ("<div class=\"stat-card\"><div class=\"stat-label\">"
                f"{label}</div>"
                f"<div class=\"stat-value\">{value}</div>"
                f"<div class=\"stat-sub\">{wins} of {t['ats_n']} "
                "against the spread</div></div>")
    if not t["scored"]:
        note = (f"Tracking started {since}. {t['logged']} games "
                "logged pregame so far, none scored yet. First "
                "results land after those games finish.")
    else:
        note = (f"Same {t['scored']} scored games since {since}, "
                "same market line for both. 52.4% breaks even. "
                + (" Small sample, not a finding yet."
                   if t["scored"] < 100 else ""))
    return ("<h3>Us vs Torvik</h3>"
            f"<div class=\"torvik-cards\" {attrs}>"
            + _box("Us", t["model_wins"])
            + _box("Torvik", t["tv_wins"])
            + "</div>"
            f"<p class=\"note\">{note} Full log: "
            "<a href=\"data/torvik_spread_log.csv\">"
            "torvik_spread_log.csv</a>.</p>")

def _torvik_gap_lines(n=7):
    """Largest ours-vs-Torvik rank gaps, as (team, our rank,
    Torvik rank, our rank minus Torvik rank) sorted by
    absolute gap. Negative means we rank the team higher
    (better) than Torvik does. Computed from the ratings CSV
    and TORVIK_MAP every run, so the list follows the data
    instead of a hardcoded snapshot."""
    if not TORVIK_MAP:
        return []
    ours = {r["team"]: int(r["rank"]) for r in
            read_csv(DATA / "ratings_2026_27.csv")}
    gaps = [(t, ours[t], row["rank"], ours[t] - row["rank"])
            for t, row in TORVIK_MAP.items()
            if t in ours and row.get("rank") is not None]
    gaps.sort(key=lambda g: -abs(g[3]))
    return gaps[:n]


def _torvik_footnote():
    """Torvik footnote for the 2026-27 table: what the column
    is, when it was fetched, and why Torvik and we disagree
    most early in the season (our prior)."""
    if not TORVIK_MAP:
        return ""
    fetched = TORVIK_META.get("fetched_at_chicago") or "the last daily update"
    base = ("Torvik is Bart Torvik's T-Rank from barttorvik.com, "
            f"fetched {fetched} and auto-refreshed in the daily "
            "update. It is a comparison column only, it does not "
            "feed our ratings. A dash means no Torvik rank was "
            "mapped for that team.")
    gaps = _torvik_gap_lines()
    if not gaps:
        return base
    gap_txt = "; ".join(
        f"{t} ours #{o} vs Torvik #{k}" for t, o, k, _ in gaps)
    return (base + " Why Torvik and we disagree: with only a few "
            "games played, our ratings are still mostly each "
            "team's prior (its own last-season rating, regressed "
            "toward the league average, with the prior weight "
            "scaled by returning minutes), so teams with heavy "
            "roster turnover, and newcomers with no prior at "
            "all, sit far from Torvik. "
            f"Largest gaps: {gap_txt}.")


def _how_to_read_html(gp_min, gp_med, gp_max):
    """The How to read this section, as its own page.
    No Ask mention: Ask was removed Dec 2, 2026 (parked)."""
    _gaps = _torvik_gap_lines()
    _gap_txt = ("Largest gaps right now: "
                + "; ".join(f"{t} ours #{o} vs Torvik #{k}"
                            for t, o, k, _ in _gaps) + "."
                if _gaps else "")
    return f"""<section id="how-to-read"><h2>How to read this</h2>
    <p><strong>Getting around</strong>: the bar at the top links to
    Ratings (the 2026-27 table), Players (player leaders and every
    player with a profile), Predictions (spreads, totals, signal
    games, and matchup detail), Live (today's scoreboard, checked
    every 30 seconds in your browser, with our model spread and
    total next to the current DraftKings line, a recalculated
    Live model spread and total during games, plain cover status,
    and tap-in matchup details from Predictions),
    History (past seasons), and How to read, plus Distributions
    and 3-Season. Conference tabs
    above the ratings table filter to one conference; the filter box
    searches team names. Click a team name anywhere to open that
    team's own page, with its ratings, game log, roster, and
    upcoming games for every season it played in. On the Ratings
    page, click a team row to see its game log and roster for the
    season right there.</p>
    <p><strong>AdjO / AdjD</strong>: points scored and allowed per 100
    possessions, adjusted for opponent. The small number under each
    value is that team's rank in the metric; AdjD rank 1 is the best
    defense. <strong>Net</strong> is AdjO minus AdjD, the same idea as
    KenPom's AdjEM, and its rank is the Rk column.
    <strong>Torvik</strong> is Bart Torvik's T-Rank from
    barttorvik.com, auto-refreshed in the daily update and shown
    only for comparison; it does not feed our ratings, and a dash
    means no Torvik rank was mapped for that team. On Predictions,
    each matchup also shows Torvik's implied spread, his net
    ratings converted the same way ours are (tempo-scaled, same
    home court), next to our model spread and the market line.
    <strong>AdjT</strong> is
    adjusted tempo, possessions per 40 minutes.
    <strong>Conf</strong> is the ESPN conference abbreviation.
    <strong>W-L</strong> is the record in the D1 games these ratings
    are built from, so W+L equals GP; non-D1 games are excluded.
    <strong>Home</strong> is the share of a team's games played at
    home so far, with home heavy teams marked in that column.</p>
    <p><strong>Net landing range</strong>: each current-season
    team page shows Net plus or minus a range, for example
    Net +45.7 ±4.1 with an 80% end-of-season landing range of
    +41.6 to +49.8. That is where the published Net is expected
    to land by season end, based on how much Net ratings at the
    same games-played stage moved by season end in 2024-25 and
    2025-26. The 80% ranges contained the final Net about 81%
    of the time when tested across those seasons. It is not a
    confidence interval for true strength, and it is not a rank
    range. It shrinks as games pile up, from about ±5.2 points
    at 6 or fewer games to about ±1.6 at 22 or more. Completed
    seasons do not show one, because their Net has already
    landed.</p>
    <p><strong>Why Torvik and we disagree</strong>: both columns rank the
    same games, but ours start from each team's prior, its own
    last-season rating regressed 0.85 toward the league average, with
    the prior weight (not the value) scaled by returning minutes. With
    only a few games played, the table is still mostly prior plus a few
    blowouts, so teams whose roster turned over sit far from Torvik, and
    newcomers with no last-season rating at all start from the league
    average alone. {_gap_txt} One game can also explain a gap on its
    own: Missouri State's Nov 30 loss to Lindenwood is excluded from
    our GP, W-L, and Net because ESPN published a final score but no
    box score, while Torvik includes it.</p>
    <p><strong>Luck</strong>: actual winning percentage minus the
    Pythagorean expected winning percentage from AdjO and AdjD
    (exponent 11.5). Positive Luck means the record is better than
    the play, usually close wins and blowout losses; negative means
    the reverse. Ours is the Pythagorean version; KenPom's own Luck
    uses a correlated-Gaussian method on per-game margins.
    <strong>SOS</strong> is the average Net rating of a team's
    opponents, positive means a harder schedule than average.
    <strong>NCSOS</strong> is the same average over non-conference
    games only, where a team chooses its difficulty. NCSOS is
    hidden from the tables until conference play starts, since
    it duplicates SOS before then.</p>
    <p><strong>ORtg</strong> (players) is a simplified approximation:
    points per 100 possessions used, with no assist credit, so it
    underrates playmakers. Read it with %Poss. <strong>RPR</strong> is
    our own single-number player rating v1.2, not KenPom's proprietary
    kPOY: the counting terms are centered on league averages, so an
    average player scores about 0 and a star about +3 to +8, and the
    four components (scoring, playmaking, defense, rebounding) sum to
    the total, shown on each profile page. Leaderboards only include D1 players with at least 40% of their
    team's minutes, so a two-minute cameo cannot top the list.
    Players on top-25 teams, plus the top 150 players by RPR,
    plus every qualified top-25 player by RPR (min 5 games),
    have a full profile page (season line,
    shooting, RPR breakdown, game log, NCAA ranks); click a player name in the
    leaders, the top-150 table, or a team roster to open it.
    Roster ORtg is blank for players with fewer than 2 games:
    a 1-game ORtg (for example 227.3 on 6 minutes) is a cameo,
    not a rate.</p>
    <p><strong>Betting data</strong>: each matchup lays out the
    good and bad betting data for our pick, with the numbers:
    sharp money (money % vs bets % on our side), public crowd,
    Pinnacle vs our model and the market, and line movement
    since the morning. Each matchup summary shows all four
    saved books, Pinnacle, DraftKings, FanDuel, and BetMGM,
    next to the model, market, and Torvik spreads, and the
    over/under section shows the same four books' totals,
    all from the latest PropLine grab. There is no grade and no single
    confidence call, judge the points yourself. It is display
    only and never changes our ratings or picks. Betting splits
    are grabbed five times a day Chicago time (6:00 AM, noon,
    3:00, 5:30, and 7:30 PM) and every grab is saved, so the
    history at every time of day is kept for backtests.
    <strong>Live model</strong>: on the Live page, an in-progress
    card recalculates the spread and total as a projected final,
    current score plus the pregame expectation pro-rated by the
    fraction of regulation time left (overtime counts as its
    5 minutes against the 40 minute game), and shows that
    projection against the saved pregame line and total. It is a
    simple clock pro-rate with no pace blending and no fouling
    or garbage-time adjustment, so late close games and blowouts
    will move it. Points only, not a proven live betting edge.
    The date strip at the top of Live picks any date this
    season to see that day's games and the model record for the
    day, graded against the last line saved before tipoff.
    Tapping Matchup details on a Live card loads the pregame
    panel from the current Predictions page into the card, so
    it shows only for today and the next two days.
    <strong>Signal games</strong> on Predictions lists upcoming
    games showing a locked betting signal in the latest grab;
    a signal highlighted green agrees with the model (spread
    and moneyline signals against the model edge, total
    signals against the model total lean). Six signals track
    forward from Dec 14, 2026, graded on the last grab before
    tipoff, with the Dec 8-13 discovery sample kept separate.
    It is a watch list, not a bet slip: no signal is proven
    profitable yet. <strong>Over/under</strong>: each matchup
    shows a model total and predicted score next to the market
    and Pinnacle totals, with the lean in plain Over or Under
    words and no grade; a walk-forward test put leans at
    49.8% against the closing total, so there is no proven
    over/under edge yet.
    <strong>Us vs Torvik</strong>: since Dec 11, 2026 we log
    Torvik's implied spread pregame every game day and score
    it against the same market line as our model, shown as two
    against-the-spread boxes, ours and Torvik's, on the same
    scored games. Forward only, no backfill, because today's
    Torvik ratings already include earlier results.</p>
    <p><strong>Honest limits</strong>: 2026-27 is {gp_min} to {gp_max} games
    per team (median {gp_med}), so its order is mostly noise. The 2024-25 and 2025-26
    seasons are full seasons. The ratings are also home-schedule-biased
    early in the season: home court is off in the solver (a 5.33 pts/100
    poss home-court term was tested and lost to 0.0 on Brier and log loss),
    so teams that have played most of their first games at home get no
    home-court effect removed from their ratings; home court lives only
    in the predictions (5.33 pts/100 poss, re-estimated Nov 20
    from non-neutral, non-OT games). Torvik's rankings are not used
    in our ratings or picks; the Torvik column and implied spread
    are shown only for comparison. The cap-20 sensitivity table on the
    Ratings page, below the 2026-27 table, shows how much of the top 10 is
    blowout-driven; the cap itself is not adopted, because the
    backtest says it predicts worse.</p></section>"""


def _write_live_page():
    """Live scoreboard (Dec 18, 2026, Ron): static page whose
    browser JS fetches ESPN scores every 30 seconds and overlays
    the predictions CSV served by this site. Written in both the
    full build and --predictions-only mode so the embedded
    fallback payload stays fresh; the page itself also refetches
    the CSV in the browser, since intraday workflows only commit
    predictions.html. See live_page.py."""
    return live_page.write_live_page(
        HERE, _nav_html(), CSS, DATASTAMP, BUILT,
        SITE_DESCRIPTION, REPO, PREDICTIONS_CSV)


def _write_page(filename, title, body, logs_seasons=()):
    """Write one split page (hub, ratings, players, predictions,
    history, how-to-read) with the shared nav already in the
    body. Game-log and roster JSON are embedded only for the
    seasons the page actually shows, so no page carries the
    other seasons' data: that is what made the old single
    index 3.1 MB."""
    logs = {s: LOGS[s] for s in logs_seasons if s in LOGS}
    rosters = {s: ROSTERS[s] for s in logs_seasons if s in ROSTERS}
    logs_json = json.dumps(logs, separators=(",", ":"))
    rosters_json = json.dumps(rosters, separators=(",", ":"))
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | College Ratings</title>
<meta name="description" content="{SITE_DESCRIPTION}">
<style>{CSS}</style>
</head>
<body>
{body}
<footer>
<p>Data: ESPN public scoreboard and box scores. Code and full CSVs:
<a href="{REPO}">RD3-LIL/RonPom on GitHub</a>. Built {BUILT}.
Torvik ratings from barttorvik.com. Not affiliated with KenPom or Bart Torvik.</p>
<p>Disclaimer: This site is for informational and entertainment purposes only. Nothing here is financial, investment, or betting advice, or a recommendation to place any wager. Predictions are statistical estimates, have no proven edge, and can be wrong. You are solely responsible for your own decisions. If you choose to bet, do so responsibly, only where legal, and never with money you cannot afford to lose.</p>
</footer>
<script>var GAME_LOGS = {logs_json};</script>
<script>var ROSTERS = {rosters_json};</script>
<script>{JS}</script>
</body>
</html>
"""
    out = HERE / filename
    out.write_text(doc)
    print(f"Wrote {out}: {len(doc)} bytes")
    return len(doc)


def main():
    """Build the split site: a short home hub plus one page per
    section (ratings, players, predictions, history,
    how-to-read), and all team pages.

    The old single index.html was 3.1 MB and one long scroll;
    each new page carries only its own section plus the game
    logs for the seasons it shows. Guarded so importing this
    module does not rebuild the whole site.
    """
    if "--predictions-only" in sys.argv:
        # Dec 9, 2026, Ron: the Predictions page must refresh
        # whenever new data lands (betting grabs, market lines),
        # not only on the 6:30 AM daily build. The intraday
        # workflows call this instead of the full build.
        # season_section fills LOGS / LOG_IDX / TEAM_SEASONS,
        # which the matchup detail panels need for recent form
        # and key players, so it runs first even though its
        # ratings table is discarded here.
        season_section("2026-27", CONF_BY_ID)
        predictions = predictions_section()
        nav_only = (f"<h1>College Ratings</h1>\n"
                    f"<p class=\"datestamp\">{DATASTAMP}</p>\n"
                    f"{_nav_html()}")
        _write_page("predictions.html", "Predictions",
                    nav_only + predictions,
                    logs_seasons=())
        _write_live_page()
        return 0
    sections = {s: season_section(s, CONF_BY_ID)
                for s in DISPLAY_SEASONS}
    top_players = top_players_section()
    predictions = predictions_section()
    _gp_min, _gp_med, _gp_max = _gp_summary("2026-27")
    how_to_read = _how_to_read_html(_gp_min, _gp_med, _gp_max)

    subtitle = SUBTITLE
    nav_only = (f"<h1>College Ratings</h1>\n"
                f"<p class=\"datestamp\">{DATASTAMP}</p>\n"
                f"{_nav_html()}")

    # Ratings: 2026-27 table only, with Torvik, sort, conference
    # tabs, filter, blowout sensitivity, provisional and
    # home-court notes. Content first: no method paragraph
    # above the table, the subtitle and skipped-game note
    # live in the section's Notes at the bottom.
    _write_page("ratings.html", "2026-27 Ratings",
                nav_only
                + "<p class=\"note\">Past seasons live on "
                  "<a href=\"history.html\">History</a>; player "
                  "leaders live on <a href=\"players.html\">Players</a>."
                  "</p>"
                + sections["2026-27"]["ratings"],
                logs_seasons=("2026-27",))

    # Players: 2026-27 leaders plus every player with a profile.
    # One plain line first, then the tables.
    _write_page("players.html", "Players",
                nav_only
                + "<p class=\"lede\">The best players so far, by "
                  "RPR and by ORtg. Tap a player for their full "
                  "profile.</p>"
                + "<section id=\"players\"><h2>Player leaders</h2>"
                + sections["2026-27"]["leaders"]
                + "</section>"
                + top_players,
                logs_seasons=())

    # Predictions: scorecard, trap games, all predictions,
    # with the search box and merged matchup detail panels.
    _write_page("predictions.html", "Predictions",
                nav_only + predictions,
                logs_seasons=())

    # Live: today's ESPN scoreboard in the browser, model overlay.
    _write_live_page()

    # Paper Portfolio: paper betting log, recomputed from
    # data/prediction_scores.csv on every build. Dec 5, 2026:
    # still built and still tracked (score_predictions.py
    # keeps scoring it), just not linked from the nav, the
    # home hub, or the predictions scorecard, so it is easy
    # to bring back by re-adding those three links.
    _write_page("paper-portfolio.html", "Paper Portfolio",
                nav_only + paper_portfolio_section(),
                logs_seasons=())

    # History: past seasons, ratings plus leaders, as they
    # were on the old index.
    _write_page("history.html", "History",
                nav_only
                + sections["2025-26"]["full"]
                + sections["2024-25"]["full"],
                logs_seasons=("2025-26", "2024-25"))

    # How to read: method, definitions, honest limits.
    _write_page("how-to-read.html", "How to read",
                nav_only + how_to_read,
                logs_seasons=())

    # Home hub (Dec 4, 2026 makeover): short, fast, no full
    # table and no game-log JSON. Order is the point: title and
    # data date, sticky nav, then the cards to every part of
    # the site FIRST, then Top 5. The long method write-up, the
    # provisional note, and the skipped-game note all move to
    # a notes section at the bottom, nothing is deleted, it
    # just stops leading the page. The other pages follow the
    # same rule now (one plain line, then the main content),
    # this hub uses its own compact header.
    ratings26 = read_csv(DATA / "ratings_2026_27.csv")
    top5 = sorted(ratings26, key=lambda r: int(r["rank"]))[:5]
    top5_rows = "".join(
        f"<tr><td>{r['rank']}</td>"
        f"<td><a href=\"teams/{team_slug(r['team'])}.html\">"
        f"{html.escape(r['team'])}</a></td>"
        f"<td>{_clean_zero_disp(r['net'])}</td>"
        f"<td>{_torvik_rank(r['team']) or '&mdash;'}</td></tr>"
        for r in top5)
    prov = ""
    if _gp_med < PROVISIONAL_MEDIAN_GP:
        prov = ("<p class=\"warn\"><strong>Provisional table.</strong> "
                f"Most teams have only about {_gp_med} games so far, "
                "so the top 25 is a rough sketch until teams have "
                "about 12 to 15 games. See the Ratings page for the "
                "full note.</p>")
    # Dec 23, 2026, Ron: Live is the first box on the home
    # page, ahead of Ratings and Players.
    cards = [
        ("live.html", "Live",
         "Today's scores, updated every 30 seconds, with our model "
         "spread and total next to the current DraftKings line."),
        ("ratings.html", "Ratings",
         "All 365 teams, 2026-27, with Torvik rank for comparison."),
        ("players.html", "Players",
         "Player leaders by RPR and ORtg, plus every player profile."),
        ("predictions.html", "Predictions",
         "Model spreads and totals vs market, Pinnacle, and Torvik, "
         "plus signal games and past games."),
        # Paper Portfolio card removed Dec 5, 2026 (Ron: keep
        # tracking it, hide it for now). Still built locally.
        ("distributions.html", "Distributions",
         "How every D1 player is spread across each stat."),
        ("3season.html", "3-Season",
         "Best single-season teams of the past 3 years, by Net."),
        # Shot Profiles card removed Dec 2026, removal landed
        # live Dec 14 (Ron: remove the page for now).
        ("history.html", "History",
         "2025-26 and 2024-25 team ratings and player leaders."),
        ("how-to-read.html", "How to read",
         "What Net, AdjO, AdjD, Luck, SOS, RPR, SHARP, and Torvik mean."),
    ]
    cards_html = ("<p class=\"hub-intro\">Explore the site</p>"
                  "<div class=\"hub-cards\">" + "".join(
        f"<a class=\"hub-card\" href=\"{href}\"><strong>{title}</strong>"
        f"<span class=\"hub-desc\">{desc}</span>"
        f"<span class=\"hub-go\">Open &rarr;</span></a>"
        for href, title, desc in cards) + "</div>")
    hub_head = (f"<h1>College Ratings</h1>\n"
                f"<p class=\"datestamp\">{DATASTAMP}</p>\n"
                f"{_nav_html()}")
    hub = (hub_head
           + cards_html
           + "<div class=\"top5-head\"><h2>Top 5</h2>"
             "<a href=\"ratings.html\">See full ratings &rarr;</a></div>"
           + "<div class=\"table-scroll\"><table class=\"preds\">"
             "<thead><tr><th>Rk</th><th>Team</th><th>Net</th>"
             "<th>Torvik</th></tr></thead><tbody>"
           + top5_rows + "</tbody></table></div>"
           + "<div class=\"site-notes\">"
           + prov + SKIPPED_NOTE
           + "<details><summary>About this site</summary>"
           + f"<p class=\"subtitle\">{subtitle}</p>"
           + "<p class=\"note\">Ratings rebuild every morning "
             "(6:30 AM CT, with an 8:00 AM backup), and Torvik "
             "refreshes with that build. Market lines refresh at "
             "noon and 5:30 PM CT, and betting splits are grabbed "
             "five times a day (6:00 AM, noon, 3:00, 5:30, and "
             "7:30 PM CT), with every grab saved for later "
             "backtests. Market, Pinnacle, and betting data are "
             "display only, no signal is proven profitable yet, "
             "and the model has no proven betting edge yet. Full "
             "method and limits: "
             "<a href=\"how-to-read.html\">How to read</a>.</p>"
           + "</details></div>"
           + "<script>(function () {"
             "var map = {\"#season-2026_27\": "
             "\"ratings.html#season-2026_27\", "
             "\"#season-2025_26\": "
             "\"history.html#season-2025_26\", "
             "\"#season-2024_25\": "
             "\"history.html#season-2024_25\", "
             "\"#players\": \"players.html#players\", "
             "\"#top-players\": \"players.html#top-players\", "
             "\"#predictions\": \"predictions.html\", "
             "\"#how-to-read\": \"how-to-read.html\"};"
             "var dest = map[location.hash];"
             "if (dest) location.replace(dest);"
             "})();</script>")
    # The hub carries no game-log JSON and no table JS: it
    # has no tables to sort or expand, so it stays small.
    hub_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>College Ratings</title>
<meta name="description" content="{SITE_DESCRIPTION}">
<style>{CSS}</style>
</head>
<body>
{hub}
<footer>
<p>Data: ESPN public scoreboard and box scores. Code and full CSVs:
<a href="{REPO}">RD3-LIL/RonPom on GitHub</a>. Built {BUILT}.
Torvik ratings from barttorvik.com. Not affiliated with KenPom or Bart Torvik.</p>
<p>Disclaimer: This site is for informational and entertainment purposes only. Nothing here is financial, investment, or betting advice, or a recommendation to place any wager. Predictions are statistical estimates, have no proven edge, and can be wrong. You are solely responsible for your own decisions. If you choose to bet, do so responsibly, only where legal, and never with money you cannot afford to lose.</p>
</footer>
</body>
</html>
"""
    out = HERE / "index.html"
    out.write_text(hub_doc)
    print(f"Wrote {out}: {len(hub_doc)} bytes")

    n_team_pages, team_pages_bytes = build_team_pages()
    print(f"Wrote {n_team_pages} team pages in teams/: "
          f"{team_pages_bytes} bytes")

    return 0


if __name__ == "__main__":
    sys.exit(main())
