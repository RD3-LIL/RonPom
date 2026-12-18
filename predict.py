"""Predict the spread and total for upcoming matchups.

Reads the current 2026-27 solver ratings (real preseason prior),
fetches the ESPN scoreboard for the next few days, and prints a
predicted spread, predicted total (over/under), home win
probability, and market line (when ESPN has one yet) for every
scheduled D1-vs-D1 game.

The total is the same model read the other way (Dec 14, 2026,
Ron: add an over/under section to each matchup). Expected
possessions is the mean of the two AdjT values, the same term
the margin uses. Home points per 100 is AdjO_home + AdjD_away
- league average + half the home court, away points per 100
is AdjO_away + AdjD_home - league average - half the home
court (0 on a neutral floor), so home court moves points
between the teams and cancels out of the total, and the
predicted score's gap is exactly the predicted margin.
Frozen test (fit 2024-25, predict 2025-26, 5,752 games): the
mean-AdjT total was off by 15.3 points on average with a
-3.9 bias, better than additive or multiplicative tempo
(15.6 each). That bias is mostly the next season scoring
more than the fit season. Walk-forward test (refit daily
through 2025-26, 4,790 games with a closing total, prior
from 2024-25 regressed 0.85 at flat weight 450): model
total MAE 13.9, bias +0.2, vs closing total MAE 13.3;
model leans covered 49.8% overall, 50.2% at gap 3+, 52.0%
at gap 7+ (663 games), all below the 52.4% breakeven, and
each point of gap predicted only 0.08 points of actual
minus close. Either way a few points of gap vs the market
total is inside the noise and there is no proven
over/under edge yet.

The spread is quoted from the favorite: "Illinois -6.5" means
Illinois is favored by 6.5. The market line, when present, is
the home team's line in ESPN's convention: negative means the
home team is favored, positive means the home team is getting
points, so the market's implied home margin is the negative
of the line. The edge is the model home margin minus the
market's implied home margin (margin + market line): positive
means the model likes the home team more than the market does.

Constants are locked by the backtest
(comparisons/backtest_2025_26.md, fit 2024-25, predict 2025-26),
with home court re-estimated Nov 20, 2026
(comparisons/home_court_2026-11-20.md): home court 5.33
pts/100 poss (non-neutral, non-OT games only; the old 4.69
included neutral-site and OT games and dragged the estimate
down), cross-fitted logistic a=0.1526, b=0.1500. The re-estimate
moved the backtest slightly in the right direction
(accuracy 0.669 to 0.670, Brier 0.2105 to 0.2102, log loss
0.6081 to 0.6074 on 5,752 test games). Live validation of
5.33 is pending: the live scorecard to date was scored from
predictions made with 4.69, so it cannot validate 5.33;
judge 5.33 on predictions made after this change, not on
the old log. If the backtest is re-run on a new fit season,
update them here. Neutral-site games get no home court; the
backtest's margin function does not make that distinction,
this tool does.

Market lines usually appear on the scoreboard only close to
tip-off (the day before, 0 of 67 games had one), so the market
column is often empty for games two or three days out. That is
missing data, not a bug.

Each prediction row therefore carries market provenance, so
the page (and any reader) can tell a missing line from a
stale one instead of showing a blank Edge column:
  - market_captured_at: UTC ISO timestamp of the scoreboard
    fetch that produced the line (or the run time when the
    row was built without a fetch stamp). Empty only when no
    line was captured at all.
  - market_coverage: fraction of rows in this file that have
    a market line, 0.0 to 1.0, the same value on every row.
    When it is 0.0 the file has no market lines at all, so the
    Edge column must be hidden or flagged as unavailable, not
    shown blank.
  - edge_available: True when this row has a market line and
    edge is a real number, False otherwise. Edge is a
    model-minus-market disagreement, not a betting pick: do
    not present it as one, and there is no best-bets view.

Snapshots (Dec 17, 2026, Ron: keep intraday history instead
of overwriting it): writing to an existing predictions file
appends a new snapshot of the whole slate, it never rewrites
or deletes prior rows. Each row carries snapshot_at (UTC ISO
run time, the same on every row of one snapshot),
model_version (see MODEL_VERSION below), and first-seen
market lines: first_seen_market_spread and
first_seen_market_total are the earliest pre-tipoff lines we
observed for that game, carried forward across snapshots in
the same file and across the prior daily files in the same
directory, and first_seen_at is when the first-seen spread
was observed (or the total, when no spread was ever seen).
First-seen means first seen by our grabs, never the opening
line, which we do not observe. A rerun whose substance is
identical to the latest snapshot (ignoring snapshot_at,
market_captured_at, market_coverage, and the first-seen
columns) leaves the file byte-identical, so the workflows'
no-change hash checks still no-op. Consumers must use the
latest snapshot row per game (see latest_snapshot_rows);
the scorer keeps the latest pre-tipoff snapshot per game.

Usage:
    python3 predict.py [--days 3] [--date YYYYMMDD] [--out FILE.csv]
"""

import argparse
import csv
import io
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from backtest import (  # noqa: E402
    _rating, expected_poss, margin_model, played_d1, win_prob)
from solver import is_d1_game, solve  # noqa: E402
from trap import build_history, flags_for_game, rank_map  # noqa: E402
from write_ratings import load_prior  # noqa: E402

SEASON = "2026-27"
HOME_COURT = 5.33
# Temperature calibration, adopted Nov 29, 2026 (comparisons/
# grok_fixes.md): win probabilities are shrunk toward 0.5 by
# temperature T=1.5, which is the same as dividing the locked
# logistic coefficients by 1.5 (0.1526/1.5 = 0.102, 0.1500/1.5 =
# 0.100). The numerators are the exact crossfit refit
# (a=0.1526, b=0.1500, comparisons/phase2_logistic_results.md),
# corrected Dec 2, 2026 from the rounded 0.150/0.148. On the 2025-26 test season this moved Brier 0.2102
# to 0.2047 and log loss 0.6074 to 0.5913, and closed the
# 60-90% calibration gap from +0.087 to +0.013, with spread
# MAE unchanged by construction (temperature is monotonic).
# Honest caveat: T=1.5 was picked by scanning 5 temperatures
# on the test season, so that gain carries selection bias.
# It is locked now and must be judged on 2026-27 live
# predictions without re-tuning. T=1.25 (Brier 0.2061) is the
# conservative fallback if live validation disappoints.
# Platt recalibration was tested and rejected: it is a no-op
# on the same logistic family (alpha 0, beta 1).
LOGISTIC_A = 0.1526 / 1.5
LOGISTIC_B = 0.1500 / 1.5
# Model version stamp (Dec 17, 2026): one stable string
# encoding every locked choice behind a prediction, so a
# scored row can say exactly what produced it instead of
# inferring constants from the date. It encodes the prior
# (noshrinkw600: league plus 0.85 times last-season rating,
# weight 600 scaled by informed share), home court 5.33,
# the cross-fitted logistic numerators a=0.1526, b=0.1500,
# temperature T=1.5 dividing them, and the total method
# (expected possessions is mean AdjT, home court split half
# and half). Bump the trailing version, and update the
# encoded parts, whenever any of those change. Rows written
# before this stamp existed are backfilled as "unknown" when
# their file gains the column; their values never change.
MODEL_VERSION = ("noshrinkw600-hc5.33-a0.1526-b0.1500"
                 "-T1.5-totalmeanadjT-v1")
# CSV columns, in file order. The snapshot columns go last
# so the legacy column order is untouched.
PREDICTION_FIELDS = [
    "date", "tipoff", "home", "away", "home_short",
    "away_short", "neutral_site", "margin", "spread",
    "home_win_prob", "expected_poss", "home_pts",
    "away_pts", "total", "market_spread",
    "market_total", "edge",
    "market_captured_at", "market_coverage",
    "edge_available",
    "trap", "trap_score", "trap_flags",
    "trap_reasons", "trap_favorite",
    "snapshot_at", "model_version",
    "first_seen_market_spread", "first_seen_market_total",
    "first_seen_at"]
# Columns that do not count as substance when deciding
# whether a rerun appends a snapshot: run/capture timestamps,
# the file-level coverage fraction, and the derived
# first-seen columns. Everything else, including
# model_version, is substance: a model change appends.
_SUBSTANCE_IGNORE = {
    "snapshot_at", "market_captured_at", "market_coverage",
    "first_seen_market_spread", "first_seen_market_total",
    "first_seen_at"}
SB_BASE = ("https://site.api.espn.com/apis/site/v2/sports/basketball/"
           "mens-college-basketball/scoreboard")
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0.0.0 Safari/537.36"),
}
SCOREBOARD_SLEEP = 0.3
CHICAGO = ZoneInfo("America/Chicago")


def get_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def market_spread(ev, comp):
    """Market home-team line from a scoreboard event, or None.

    ESPN's scoreboard odds carry a numeric spread when the line
    is out. It is the home team's line: negative means the home
    team is favored. No odds yet is the common case a day or
    more before tip-off, and returns None.
    """
    for odds in (ev.get("odds") or []) + (comp.get("odds") or []):
        spread = odds.get("spread")
        if isinstance(spread, (int, float)):
            return float(spread)
    return None


def market_total(ev, comp):
    """Market over/under total from a scoreboard event, or None.

    ESPN's scoreboard odds carry overUnder next to the spread
    when the total is out. Same missing-data story as the
    spread: no total yet a day or more before tip-off is the
    common case, and returns None.
    """
    for odds in (ev.get("odds") or []) + (comp.get("odds") or []):
        total = odds.get("overUnder")
        if isinstance(total, (int, float)):
            return float(total)
    return None


def parse_upcoming(payload, date_str):
    """Scheduled D1-vs-D1 games from one scoreboard payload."""
    out = []
    for ev in payload.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        if comp.get("status", {}).get("type", {}).get("state") != "pre":
            continue
        comps = comp.get("competitors", [])
        if len(comps) != 2:
            continue
        info = {}
        for c in comps:
            t = c.get("team", {})
            info[c.get("homeAway", "")] = {
                "name": t.get("displayName"),
                "short": t.get("shortDisplayName") or t.get("displayName"),
                "conf_id": t.get("conferenceId"),
            }
        home = info.get("home") or info[list(info)[0]]
        away = info.get("away") or info[list(info)[1]]
        game = {
            "home": home["name"], "away": away["name"],
            "home_short": home["short"], "away_short": away["short"],
            "home_conf_id": home["conf_id"],
            "away_conf_id": away["conf_id"],
            "neutral_site": bool(comp.get("neutralSite")),
        }
        if not is_d1_game(game):
            continue
        game["date"] = date_str
        game["event_id"] = ev.get("id")
        game["tipoff"] = ev.get("date")
        game["market_spread"] = market_spread(ev, comp)
        game["market_total"] = market_total(ev, comp)
        out.append(game)
    return out


def predict_margin(ratings, league_o, league_t, game):
    """Predicted home margin in points for an upcoming game.

    Model-consistent margin (same formula as the backtest),
    with home court applied only when the game is not on a
    neutral floor.
    """
    hc = 0.0 if game.get("neutral_site") else HOME_COURT
    return margin_model(ratings, league_o, league_t, game, hc)


def predict_score(ratings, league_o, league_t, game):
    """Predicted (home_pts, away_pts, expected_poss).

    Same efficiencies as predict_margin, split by team: home
    court is half added to the home team and half taken from
    the away team (the solver's per-side convention), so
    home_pts - away_pts is exactly the predicted margin and
    home_pts + away_pts is the model total.
    """
    oh, dh, _ = _rating(ratings, game["home"], league_o, league_t)
    oa, da, _ = _rating(ratings, game["away"], league_o, league_t)
    poss = expected_poss(ratings, game["home"], game["away"],
                         league_t)
    hc_half = 0.0 if game.get("neutral_site") else HOME_COURT / 2.0
    home_pts = (oh + da - league_o + hc_half) * poss / 100.0
    away_pts = (oa + dh - league_o - hc_half) * poss / 100.0
    return home_pts, away_pts, poss


def format_spread(margin, home_short, away_short):
    """'Illinois -6.5': the favorite, then the points."""
    if abs(margin) < 0.05:
        return "Pick'em"
    if margin >= 0:
        return f"{home_short} -{margin:.1f}"
    return f"{away_short} -{abs(margin):.1f}"


def load_ratings():
    """Current 2026-27 ratings, league OffEff, and tempo."""
    path = DATA / "games_2026_27.json"
    games = json.loads(path.read_text())
    prior, prior_desc = load_prior(SEASON)
    teams, league_o, league_t, info = solve(
        games, prior=prior, return_info=True)
    if not info["converged"]:
        raise RuntimeError(
            f"Ratings: {SEASON} solver did not converge "
            f"({info['iterations']} iterations, max change "
            f"{info['max_change']:.2g}); refusing to predict "
            "from unconverged ratings")
    print(f"Ratings: {SEASON}, {info['n_games']} games, "
          f"{info['n_teams']} teams, league OffEff {league_o:.1f}, "
          f"tempo {league_t:.1f}, prior: {prior_desc}", flush=True)
    return teams, league_o, league_t


def fetch_upcoming(start_date, days):
    """Scheduled games for the next `days` days from `start_date`."""
    games = []
    for i in range(days):
        d = start_date + timedelta(days=i)
        ds = d.strftime("%Y%m%d")
        try:
            payload = get_json(
                f"{SB_BASE}?dates={ds}&limit=500&groups=50")
        except Exception as e:
            print(f"{ds}: scoreboard failed: {e}", flush=True)
            continue
        # Stamp the fetch time on every game from this date, so
        # a market line in the output can be traced to when it
        # was captured, not just to the game date.
        captured_at = datetime.now(timezone.utc).isoformat()
        for g in parse_upcoming(payload, ds):
            g["market_captured_at"] = captured_at
            games.append(g)
        time.sleep(SCOREBOARD_SLEEP)
    return games


def load_history(ranks):
    """Per-team prior-game index for the trap detector.

    Played D1 games from the current season only, so every
    trap flag uses games played before the upcoming game's
    date, never future games.
    """
    path = DATA / "games_2026_27.json"
    games = json.loads(path.read_text())
    return build_history(played_d1(games), ranks)


def predict_all(ratings, league_o, league_t, games,
                ranks=None, history=None):
    """One prediction row per upcoming game.

    Each row also carries the trap detector output from
    trap.py: trap (bool), trap_score, trap_flags, and
    trap_reasons. The trap flag never changes the spread
    or win probability.
    """
    if ranks is None:
        ranks = rank_map(ratings)
    if history is None:
        history = {}
    # File-level market coverage, stamped on every row so a
    # reader of one row can tell whether the file had any
    # market lines at all. Rows built without a fetch (tests,
    # or a hand-built game list) fall back to the run time.
    run_captured_at = datetime.now(timezone.utc).isoformat()
    # One snapshot stamp for the whole slate. write_predictions
    # may restamp it when the rows are written, and it fills
    # the first-seen columns from history; the values here are
    # the no-history defaults (first seen is this run).
    snapshot_at = run_captured_at
    with_market = sum(1 for g in games
                      if g.get("market_spread") is not None)
    coverage = (with_market / len(games)) if games else 0.0
    rows = []
    for g in games:
        margin = predict_margin(ratings, league_o, league_t, g)
        home_pts, away_pts, poss = predict_score(
            ratings, league_o, league_t, g)
        prob = win_prob(margin, LOGISTIC_A, LOGISTIC_B)
        market = g.get("market_spread")
        trap = flags_for_game(g, margin, market, ranks, history)
        rows.append({
            "date": g["date"],
            "tipoff": g.get("tipoff"),
            "home": g["home"], "away": g["away"],
            "home_short": g["home_short"],
            "away_short": g["away_short"],
            "neutral_site": g.get("neutral_site", False),
            "margin": margin,
            "spread": format_spread(margin, g["home_short"],
                                     g["away_short"]),
            "home_win_prob": prob,
            "expected_poss": poss,
            "home_pts": home_pts,
            "away_pts": away_pts,
            "total": home_pts + away_pts,
            "market_spread": market,
            "market_total": g.get("market_total"),
            # Market line is the home team's line, so the implied
            # home margin is -market. Edge = model margin minus
            # implied market margin = margin + market.
            "edge": (margin + market) if market is not None else None,
            "market_captured_at": (
                (g.get("market_captured_at") or run_captured_at)
                if market is not None else ""),
            "market_coverage": coverage,
            "edge_available": market is not None,
            "trap": trap["trap"],
            "trap_score": trap["score"],
            "trap_flags": ";".join(trap["flags"]),
            "trap_reasons": "; ".join(trap["reasons"]),
            "trap_favorite": trap["favorite"] or "",
            "snapshot_at": snapshot_at,
            "model_version": MODEL_VERSION,
            "first_seen_market_spread": market,
            "first_seen_market_total": g.get("market_total"),
            "first_seen_at": (
                snapshot_at
                if market is not None
                or g.get("market_total") is not None else ""),
        })
    return rows


def _csv_str(value):
    """The string csv.DictWriter would write for a value."""
    return "" if value is None else str(value)


def _game_key(row):
    return (str(row.get("date") or ""), row.get("home") or "",
            row.get("away") or "")


def latest_snapshot_rows(rows):
    """One row per game: the latest snapshot row for it.

    Rows are ordered by snapshot_at, with file position
    breaking ties (legacy rows have no snapshot_at and sort
    first, so any stamped snapshot beats them). The kept
    rows come back in file order. Consumers of a predictions
    file must read it through this, or a game predicted in
    three snapshots shows up three times.
    """
    best = {}
    for i, r in enumerate(rows):
        key = _game_key(r)
        rank = (r.get("snapshot_at") or "", i)
        if key not in best or rank > best[key][0]:
            best[key] = (rank, i, r)
    return [r for _, _, r in sorted(best.values(),
                                     key=lambda t: t[1])]


def _parse_dt(raw):
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _observed_at(row):
    """When this row's market line was observed, as stamped."""
    return row.get("snapshot_at") or row.get(
        "market_captured_at") or ""


def _pre_tip_observation(row):
    """False only when the row was stamped at/after tipoff.

    A line first observed after tipoff is not a pregame line,
    so it never becomes a first-seen line. Rows with no
    stamp (legacy files) count as pre-tip observations: they
    were written by a pregame run, we just do not know when.
    """
    obs = _parse_dt(_observed_at(row))
    tip = _parse_dt(row.get("tipoff"))
    return not (obs is not None and tip is not None
                and obs >= tip)


def _first_seen_map(rows):
    """game key -> earliest observed pre-tipoff market lines.

    Rows must be in chronological order (prior daily files,
    then this file's snapshots in order, then the new
    snapshot). Spread and total are tracked separately,
    since a total can post hours after the spread; the
    snapshot history itself keeps the exact timing of each.
    """
    out = {}
    for r in rows:
        if not _pre_tip_observation(r):
            continue
        entry = out.setdefault(_game_key(r), {
            "spread": "", "spread_at": "",
            "total": "", "total_at": ""})
        spread = _csv_str(r.get("market_spread"))
        if spread and not entry["spread"]:
            entry["spread"] = spread
            entry["spread_at"] = _observed_at(r)
        total = _csv_str(r.get("market_total"))
        if total and not entry["total"]:
            entry["total"] = total
            entry["total_at"] = _observed_at(r)
    return out


def _prior_daily_rows(out_path):
    """Prediction rows from earlier daily files next to out.

    A game is predicted up to three days out, so its first
    observed line usually sits in a prior day's file. Scan
    the predictions_*.csv siblings dated on or before the
    output file and at most seven days earlier (every
    sibling when the output name carries no date), oldest
    first. This is what lets first-seen lines carry across
    days with no workflow change: the daily and market
    workflows already commit each day's file, and the next
    day's run reads it back from the checkout.
    """
    out_path = Path(out_path)
    m = re.search(r"(\d{4})_(\d{2})_(\d{2})", out_path.name)
    out_date = None
    if m:
        try:
            out_date = datetime(
                int(m.group(1)), int(m.group(2)),
                int(m.group(3))).date()
        except ValueError:
            out_date = None
    rows = []
    for path in sorted(out_path.parent.glob("predictions_*.csv")):
        if path.resolve() == out_path.resolve():
            continue
        pm = re.search(r"(\d{4})_(\d{2})_(\d{2})", path.name)
        if out_date is not None:
            if not pm:
                continue
            try:
                p_date = datetime(
                    int(pm.group(1)), int(pm.group(2)),
                    int(pm.group(3))).date()
            except ValueError:
                continue
            if p_date > out_date or (out_date - p_date).days > 7:
                continue
        try:
            with open(path, newline="") as f:
                rows.extend(csv.DictReader(f))
        except OSError:
            continue
    return rows


def _substance(rows):
    """game key -> substance tuple, timestamps ignored."""
    return {
        _game_key(r): tuple(
            _csv_str(r.get(f)) for f in PREDICTION_FIELDS
            if f not in _SUBSTANCE_IGNORE)
        for r in rows}


def write_predictions(rows, out_path, snapshot_at=None):
    """Write prediction rows as an append-only snapshot.

    Returns True when the file changed (new file, or a new
    snapshot appended), False when it was left byte-identical
    because the substance matches the latest snapshot already
    in the file. Prior rows are never rewritten or deleted:
    appending to a current-format file is a literal text
    append, and appending to a legacy file (no snapshot
    columns) rewrites only the header, backfilling the new
    columns blank, model_version "unknown", with every
    legacy value preserved exactly.

    An empty slate never overwrites a non-empty file: that
    is a scoreboard fetch failure, not a real slate, and the
    last good snapshot stays.
    """
    out_path = Path(out_path)
    if snapshot_at is None:
        snapshot_at = (
            rows[0].get("snapshot_at") if rows else None
        ) or datetime.now(timezone.utc).isoformat()
    existing_fields = None
    existing_rows = []
    existing_text = ""
    if out_path.exists() and out_path.stat().st_size > 0:
        existing_text = out_path.read_text()
        reader = csv.DictReader(io.StringIO(existing_text))
        existing_fields = reader.fieldnames
        existing_rows = [
            {k: v for k, v in r.items() if k is not None}
            for r in reader]
    if not rows:
        if existing_rows:
            print(f"WARNING: no games fetched; leaving "
                  f"{out_path} unchanged with its "
                  f"{len(existing_rows)} existing rows",
                  flush=True)
            return False
        if existing_fields == PREDICTION_FIELDS:
            return False
        with open(out_path, "w", newline="") as f:
            csv.DictWriter(
                f, fieldnames=PREDICTION_FIELDS).writeheader()
        return True
    new_rows = []
    for r in rows:
        nr = {f: _csv_str(r.get(f)) for f in PREDICTION_FIELDS}
        nr["snapshot_at"] = snapshot_at
        nr["model_version"] = MODEL_VERSION
        new_rows.append(nr)
    # First-seen lines: earliest pre-tipoff observation in
    # prior daily files, then this file's snapshots, then
    # this snapshot itself.
    first_seen = _first_seen_map(
        _prior_daily_rows(out_path) + existing_rows + new_rows)
    for nr in new_rows:
        entry = first_seen.get(_game_key(nr), {})
        nr["first_seen_market_spread"] = entry.get("spread", "")
        nr["first_seen_market_total"] = entry.get("total", "")
        nr["first_seen_at"] = (entry.get("spread_at")
                               or entry.get("total_at") or "")
    if existing_rows:
        latest = latest_snapshot_rows(existing_rows)
        # latest_snapshot_rows keeps one row per game across
        # all snapshots; the substance comparison must be
        # against the latest snapshot alone, or a game that
        # dropped off the slate would block the no-op check
        # forever. The latest snapshot is the set of rows
        # sharing the newest snapshot_at (all rows, when the
        # file is legacy and none carry a stamp).
        newest = max((r.get("snapshot_at") or "")
                     for r in existing_rows)
        latest = [r for r in existing_rows
                  if (r.get("snapshot_at") or "") == newest]
        if _substance(latest) == _substance(new_rows):
            return False
    if existing_rows and existing_fields == PREDICTION_FIELDS:
        with open(out_path, "a", newline="") as f:
            if existing_text and not existing_text.endswith("\n"):
                f.write("\n")
            writer = csv.DictWriter(f,
                                    fieldnames=PREDICTION_FIELDS)
            writer.writerows(new_rows)
        return True
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=PREDICTION_FIELDS)
        writer.writeheader()
        for r in existing_rows:
            writer.writerow({
                fld: (r.get(fld) if r.get(fld) not in (None, "")
                      else ("unknown" if fld == "model_version"
                            else ""))
                for fld in PREDICTION_FIELDS})
        writer.writerows(new_rows)
    return True


def tipoff_chicago(row):
    """Tip-off time in Chicago time, or the date if unparsable."""
    raw = row.get("tipoff")
    if not raw:
        return row["date"]
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(CHICAGO).strftime("%a %I:%M %p")
    except ValueError:
        return row["date"]


def print_table(rows):
    with_market = sum(1 for r in rows if r["market_spread"] is not None)
    n_trap = sum(1 for r in rows if r.get("trap"))
    print(f"{len(rows)} upcoming D1 games, {with_market} with a "
          f"market line so far, {n_trap} trap games")
    if rows and with_market == 0:
        print("No market lines in this file (coverage 0.0): "
              "the Edge column is unavailable, hide or flag it "
              "instead of showing it blank.")
    print(f"{'Tip-off':<14} {'Matchup':<44} {'Spread':<20} "
          f"{'Home win%':<9} {'Total':<7} {'MktTot':<7} "
          f"{'Market':<9} {'Edge':<6} {'Trap':<5}")
    for r in rows:
        market = (f"{r['market_spread']:+.1f}"
                  if r["market_spread"] is not None else "-")
        edge = (f"{r['edge']:+.1f}"
                if r["edge"] is not None else "-")
        trap = (f"{r.get('trap_score', 0)}*"
                if r.get("trap") else str(r.get("trap_score", 0)))
        matchup = f"{r['away_short']} @ {r['home_short']}"
        if r["neutral_site"]:
            matchup += " (N)"
        mkt_total = (f"{r['market_total']:.1f}"
                     if r.get("market_total") is not None else "-")
        print(f"{tipoff_chicago(r):<14} {matchup:<44} "
              f"{r['spread']:<20} {r['home_win_prob'] * 100:>7.1f}% "
              f"{r['total']:<7.1f} {mkt_total:<7} "
              f"{market:<9} {edge:<6} {trap:<5}")
        if r.get("trap"):
            print(f"  TRAP: {r.get('trap_favorite')} - "
                  f"{r.get('trap_reasons')}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=3,
                        help="days ahead to fetch (default 3)")
    parser.add_argument("--date", default=None,
                        help="start date YYYYMMDD (default today, "
                             "Chicago time)")
    parser.add_argument("--out", default=None,
                        help="also write predictions to this CSV")
    args = parser.parse_args()
    if args.date:
        start = datetime.strptime(args.date, "%Y%m%d").date()
    else:
        start = datetime.now(CHICAGO).date()
    ratings, league_o, league_t = load_ratings()
    ranks = rank_map(ratings)
    history = load_history(ranks)
    games = fetch_upcoming(start, args.days)
    rows = predict_all(ratings, league_o, league_t, games,
                       ranks=ranks, history=history)
    rows.sort(key=lambda r: (r["date"], r["tipoff"] or ""))
    print_table(rows)
    if args.out:
        changed = write_predictions(rows, args.out)
        if changed:
            print(f"wrote {args.out} (snapshot appended, "
                  f"model {MODEL_VERSION})")
        else:
            print(f"{args.out} unchanged: substance matches "
                  f"the latest snapshot, no snapshot appended")
    return 0


if __name__ == "__main__":
    sys.exit(main())
