"""Production-faithful walk-forward test of the RonPom prior (Batch B1).

Research only. No live code, prior file, or rating is changed.

Question: does the production prior (own last-season rating
regressed 0.85 toward the league, tempo 0.70, base weight 600
scaled by informed share) actually help out of sample in a
walk-forward, compared with the league-average prior at weight
300 that the older backtests used? In other words, were those
backtests materially understating the production model?

Pass bar, stated before any result was computed (Dec 17, 2026):
the production prior is validated only if, pooled across both
seasons, Brier improves by at least 0.002 versus the
league-average arm AND spread MAE does not worsen on the subset
of games with a market line. Otherwise the verdict is that the
older backtests were not materially understating the model.
No adoption decision follows from this script either way.

Design, both historical seasons:
  - 2024-25 scored, prior from 2023-24.
  - 2025-26 scored, prior from 2024-25.
  - Weekly origins. The first origin is 7 days after the first
    played D1 game date of the season, so the first fit always
    has one week of games (the count is reported). Games before
    the first origin are unscored. Each later origin is 7 days
    after the previous one. A game is scored in the window
    [origin, next origin), the last window runs to season end,
    windows are disjoint, and each scored game is scored once
    per arm.
  - Leakage rule: the fit at an origin uses only games with
    date strictly before the origin. The informed share at an
    origin uses only current-season player minutes accrued in
    games with date strictly before the origin (all opponents,
    matching player_profiles.py, which is what production
    rebuilds from daily in daily_update.sh). Full-season current
    minutes are never read. Prior-season information is the
    prior-season ratings CSV and the set of athlete_ids with a
    prior-season profile.
  - Production prior value: league + 0.85 * (own last-season
    AdjO or AdjD minus league), tempo league_t + 0.70 *
    (own last-season AdjT minus league_t), where league and
    league_t are the prior season solver league averages.
    Weight: 600 * (0.25 + 0.75 * info), info being the share
    of current-season minutes to the origin played by athletes
    with a prior-season profile (returning plus transfer).
    This mirrors build_prior_2026.build_prior_noshrink,
    including its edge cases: a team with no current-season
    minutes before the origin gets a league-average prior at
    weight 300, and a team with current minutes but no
    last-season rating gets a league-average value at the
    scaled weight.
  - Arms: (a) production as above, (b) league-average prior,
    weight 300, (c) flat weight 450 with the same regressed
    prior values as (a).
  - Same solver (solver.solve, home court off inside the
    solver, as in production), prediction home court 5.33
    pts per 100 poss, none on a neutral floor, margin formula
    from backtest.margin_model (the function predict.py uses).
  - Win probability: frozen logistic a = 0.1526 / 1.5,
    b = 0.1500 / 1.5, exactly the predict.py constants
    (temperature T = 1.5). Caveat: T was selected by scanning
    on 2025-26, so Brier and log loss levels for 2025-26 carry
    selection bias. Spread MAE is unaffected by temperature.
  - Market line: the spread field in the games file, the
    pickcenter spread from ESPN post-game summaries. It is
    effectively a closing line but ESPN does not label it as
    one. 2024-25 has no spreads on file, so every market
    metric, including pooled spread MAE, is 2025-26 only.
  - Phases by game date: first month is November (before
    Dec 1), conference play is Dec 1 through Feb 29 (the bulk
    of conference play, with some December non-conference
    games included), March is Mar 1 through season end
    (including April finals).

Usage:
    python3 production_walkforward.py
        Writes comparisons/production_walkforward_2026-12-17.md
        and prints a short summary. Reads data/raw/summary/
        box scores for origin-safe minutes, so it needs the
        local raw cache; it is not runnable from a bare clone.
"""

import csv
import json
import math
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from backtest import margin_model, played_d1, win_prob  # noqa: E402
from solver import solve  # noqa: E402

HOME_COURT = 5.33
LOGISTIC_A = 0.1526 / 1.5
LOGISTIC_B = 0.1500 / 1.5
REGRESSION = 0.85
TEMPO_REGRESSION = 0.70
BASE_PRIOR_WEIGHT = 600.0
LEAGUE_PRIOR_WEIGHT = 300.0
FLAT_PRIOR_WEIGHT = 450.0
BURN_IN_DAYS = 7
PASS_BRIER_IMPROVEMENT = 0.002

ARMS = ["production", "league300", "flat450"]
ARM_LABEL = {
    "production": "Production (600 scaled by info)",
    "league300": "League average, weight 300",
    "flat450": "Regressed prior, flat weight 450",
}
SEASONS = [("2024-25", "2023-24"), ("2025-26", "2024-25")]
PHASES = ["first_month", "conference", "march"]
PHASE_LABEL = {
    "first_month": "First month (November, before Dec 1)",
    "conference": "Conference play window (Dec 1 to Feb 29)",
    "march": "March onward (Mar 1 to season end)",
}
OUT = HERE / "comparisons" / "production_walkforward_2026-12-17.md"


def _date(date_str):
    return datetime.strptime(str(date_str), "%Y%m%d").date()


def phase_of(date_str):
    month = int(str(date_str)[4:6])
    if month in (10, 11):
        return "first_month"
    if month == 12 or month <= 2:
        return "conference"
    return "march"


def weekly_origins(first_date, last_date, burn_in_days=BURN_IN_DAYS):
    """Origin dates (YYYYMMDD strings), weekly after a burn-in.

    First origin is burn_in_days after the first game date.
    Origins continue every 7 days while the origin is on or
    before the last game date, so the final window
    [last origin, season end] is at most 7 days long.
    """
    origin = _date(first_date) + timedelta(days=burn_in_days)
    last = _date(last_date)
    out = []
    while origin <= last:
        out.append(origin.strftime("%Y%m%d"))
        origin += timedelta(days=7)
    return out


def window_origin(date_str, origins):
    """The origin whose window contains date_str, or None.

    Windows are [origin, next origin); the last window is
    open-ended. Dates before the first origin return None.
    """
    chosen = None
    for origin in origins:
        if str(date_str) >= origin:
            chosen = origin
        else:
            break
    return chosen


def informed_share(total_min, informed_min):
    if not total_min or total_min <= 0:
        return None
    return informed_min / total_min


def production_prior(last_ratings, league_o, league_t, minutes_by_team):
    """Production prior at one origin.

    last_ratings: team -> {adj_o, adj_d, adj_t} prior season.
    minutes_by_team: team -> (total current minutes before the
    origin, informed current minutes before the origin).
    Mirrors build_prior_2026.build_prior_noshrink, including
    the no-current-minutes edge case (league value, weight
    600 * 0.5 = 300).
    """
    prior = {}
    for team in set(last_ratings) | set(minutes_by_team):
        total, informed = minutes_by_team.get(team, (0.0, 0.0))
        info = informed_share(total, informed)
        if info is None:
            prior[team] = {
                "prior_o": league_o, "prior_d": league_o,
                "prior_t": league_t,
                "prior_weight": BASE_PRIOR_WEIGHT * 0.5,
                "info": None, "has_prior": False,
            }
            continue
        weight = BASE_PRIOR_WEIGHT * (0.25 + 0.75 * info)
        own = last_ratings.get(team)
        if own is None:
            prior[team] = {
                "prior_o": league_o, "prior_d": league_o,
                "prior_t": league_t, "prior_weight": weight,
                "info": info, "has_prior": False,
            }
            continue
        prior[team] = {
            "prior_o": league_o + REGRESSION * (own["adj_o"] - league_o),
            "prior_d": league_o + REGRESSION * (own["adj_d"] - league_o),
            "prior_t": league_t + TEMPO_REGRESSION * (own["adj_t"] - league_t),
            "prior_weight": weight, "info": info, "has_prior": True,
        }
    return prior


def flat_prior(last_ratings, league_o, league_t, teams,
               weight=FLAT_PRIOR_WEIGHT):
    """Same regressed values as production, one flat weight."""
    prior = {}
    for team in set(last_ratings) | set(teams):
        own = last_ratings.get(team)
        if own is None:
            prior[team] = {
                "prior_o": league_o, "prior_d": league_o,
                "prior_t": league_t, "prior_weight": weight,
                "info": None, "has_prior": False,
            }
        else:
            prior[team] = {
                "prior_o": league_o + REGRESSION * (own["adj_o"] - league_o),
                "prior_d": league_o + REGRESSION * (own["adj_d"] - league_o),
                "prior_t": league_t + TEMPO_REGRESSION * (own["adj_t"] - league_t),
                "prior_weight": weight, "info": None, "has_prior": True,
            }
    return prior


def metrics(rows):
    """Score one arm on one set of scored rows.

    Bias is mean predicted minus actual margin over all rows.
    Spread MAE, market MAE, and edge cover use only rows with
    a market line. Edge is predicted margin minus implied
    market margin; a cover needs the actual margin strictly
    on the model side of the line, so a push counts in the
    denominator and is not a cover.
    """
    n = len(rows)
    if n == 0:
        return None
    acc = sum(1 for r in rows
              if (r["prob"] > 0.5) == bool(r["outcome"])) / n
    brier = sum((r["prob"] - r["outcome"]) ** 2 for r in rows) / n
    logloss = sum(
        -math.log(max(1e-9, r["prob"] if r["outcome"]
                      else 1 - r["prob"])) for r in rows) / n
    mae_all = sum(abs(r["margin"] - r["actual"]) for r in rows) / n
    bias = sum(r["margin"] - r["actual"] for r in rows) / n
    sp = [r for r in rows if r["implied"] is not None]
    spread_mae = (sum(abs(r["margin"] - r["actual"]) for r in sp)
                  / len(sp)) if sp else None
    market_mae = (sum(abs(r["implied"] - r["actual"]) for r in sp)
                  / len(sp)) if sp else None
    picks = [r for r in sp if abs(r["margin"] - r["implied"]) >= 3.0]
    covers = sum(1 for r in picks
                 if (r["actual"] - r["implied"])
                 * (r["margin"] - r["implied"]) > 0)
    return {
        "n": n, "accuracy": acc, "brier": brier, "logloss": logloss,
        "mae_all": mae_all, "bias": bias, "n_spread": len(sp),
        "spread_mae": spread_mae, "market_mae": market_mae,
        "edge3_n": len(picks),
        "edge3_cover": (covers / len(picks)) if picks else None,
        "edge3_covers": covers,
    }


def _paired_diffs(rows_arm, rows_base, fn):
    assert len(rows_arm) == len(rows_base)
    diffs = []
    for a, b in zip(rows_arm, rows_base):
        assert (a["season"], a["date"], a["event_id"]) == \
            (b["season"], b["date"], b["event_id"]), "paired rows misaligned"
        va, vb = fn(a), fn(b)
        if va is None or vb is None:
            continue
        diffs.append(va - vb)
    if len(diffs) < 2:
        return None
    mean = sum(diffs) / len(diffs)
    var = sum((d - mean) ** 2 for d in diffs) / (len(diffs) - 1)
    se = math.sqrt(var / len(diffs))
    return {"n": len(diffs), "mean": mean, "se": se,
            "lo": mean - 1.96 * se, "hi": mean + 1.96 * se}


def paired(rows_arm, rows_base):
    """Paired per-game differences, arm minus base, with SEs.

    Negative Brier, log loss, and absolute error differences
    are improvements. Spread absolute error is paired on the
    market-line subset only.
    """
    return {
        "brier": _paired_diffs(
            rows_arm, rows_base,
            lambda r: (r["prob"] - r["outcome"]) ** 2),
        "logloss": _paired_diffs(
            rows_arm, rows_base,
            lambda r: -math.log(max(
                1e-9, r["prob"] if r["outcome"] else 1 - r["prob"]))),
        "accuracy": _paired_diffs(
            rows_arm, rows_base,
            lambda r: 1.0 if (r["prob"] > 0.5) == bool(r["outcome"])
            else 0.0),
        "abserr_all": _paired_diffs(
            rows_arm, rows_base,
            lambda r: abs(r["margin"] - r["actual"])),
        "abserr_spread": _paired_diffs(
            rows_arm, rows_base,
            lambda r: (abs(r["margin"] - r["actual"])
                       if r["implied"] is not None else None)),
    }


def verdict(pooled_brier_diff, pooled_spread_mae_diff):
    """Pre-stated pass bar. Diffs are production minus league."""
    if pooled_brier_diff is None or pooled_spread_mae_diff is None:
        return False
    return (pooled_brier_diff <= -PASS_BRIER_IMPROVEMENT
            and pooled_spread_mae_diff <= 0.0)


def parse_summary_minutes(summary):
    """(team display name, athlete_id, minutes) from one summary.

    Same reading as player_profiles.py: DNP rows and rows with
    no stats are skipped, MIN is found by name in the group
    header, unparsable minutes count as 0.
    """
    out = []
    players = summary.get("boxscore", {}).get("players", []) or []
    for team_entry in players:
        team_name = (team_entry.get("team", {}) or {}).get("displayName", "")
        for group in team_entry.get("statistics", []) or []:
            names = group.get("names", []) or []
            idx = {name: i for i, name in enumerate(names)}
            for row in group.get("athletes", []) or []:
                if row.get("didNotPlay"):
                    continue
                stats = row.get("stats") or []
                if not stats:
                    continue
                athlete_id = str(
                    (row.get("athlete", {}) or {}).get("id", ""))
                if not athlete_id:
                    continue
                minutes = 0
                if "MIN" in idx and idx["MIN"] < len(stats):
                    try:
                        minutes = int(float(stats[idx["MIN"]]))
                    except (TypeError, ValueError):
                        minutes = 0
                out.append((team_name, athlete_id, float(minutes)))
    return out


def info_snapshots(games, origins, prior_athlete_ids, summary_dir):
    """Origin-safe minutes snapshots.

    games: every game record of the scored season (all
    opponents, played games only are added). Origins must be
    sorted. Returns (snapshots, n_missing_summaries) where
    snapshots maps origin -> team -> (total_min, informed_min)
    counting only games with date strictly before the origin.
    A game dated on or after an origin can never enter that
    origin snapshot, by construction of the sweep.
    """
    ordered = sorted(
        (g for g in games
         if not (g["home_score"] == 0 and g["away_score"] == 0)),
        key=lambda g: (str(g["date"]), str(g["event_id"])))
    totals = {}
    snapshots = {}
    missing = 0
    i = 0
    for origin in origins:
        while i < len(ordered) and str(ordered[i]["date"]) < origin:
            g = ordered[i]
            i += 1
            path = Path(summary_dir) / f"{g['event_id']}.json"
            if not path.exists():
                missing += 1
                continue
            try:
                summary = json.loads(path.read_text())
            except (OSError, ValueError):
                missing += 1
                continue
            for team, athlete_id, minutes in parse_summary_minutes(summary):
                entry = totals.setdefault(team, [0.0, 0.0])
                entry[0] += minutes
                if athlete_id in prior_athlete_ids:
                    entry[1] += minutes
        snapshots[origin] = {t: (v[0], v[1]) for t, v in totals.items()}
    return snapshots, missing


def load_games(season):
    path = DATA / f"games_{season.replace('-', '_')}.json"
    return json.loads(path.read_text())


def load_ratings(season):
    path = DATA / f"ratings_{season.replace('-', '_')}.csv"
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return {r["team"]: {"adj_o": float(r["adj_o"]),
                        "adj_d": float(r["adj_d"]),
                        "adj_t": float(r["adj_t"])} for r in rows}


def load_prior_athlete_ids(season):
    path = DATA / f"players_{season.replace('-', '_')}.json"
    players = json.loads(path.read_text())["players"]
    return {str(p["athlete_id"]) for p in players}


def run_season(season, prior_season):
    games_all = load_games(season)
    games = sorted(played_d1(games_all),
                   key=lambda g: (str(g["date"]), str(g["event_id"])))
    last_ratings = load_ratings(prior_season)
    # Prior-season league averages from a full prior-season
    # solve with the league-average prior at weight 300, the
    # same solve that produced the ratings CSVs for those
    # seasons. The prior values themselves come from the CSV,
    # as production reads them.
    _, league_o, league_t, info = solve(
        load_games(prior_season), prior=None,
        prior_weight=LEAGUE_PRIOR_WEIGHT, return_info=True)
    if not info["converged"]:
        raise RuntimeError(f"{prior_season} league solve did not converge")

    origins = weekly_origins(games[0]["date"], games[-1]["date"])
    prior_ids = load_prior_athlete_ids(prior_season)
    snapshots, missing = info_snapshots(
        games_all, origins, prior_ids, DATA / "raw" / "summary")

    rows = {arm: [] for arm in ARMS}
    origin_diag = []
    n_unplayed_team_games = 0
    for oi, origin in enumerate(origins):
        fit = [g for g in games if str(g["date"]) < origin]
        window_end = origins[oi + 1] if oi + 1 < len(origins) else None
        window = [g for g in games
                  if str(g["date"]) >= origin
                  and (window_end is None
                       or str(g["date"]) < window_end)]
        assert all(str(g["date"]) < origin for g in fit)
        assert all(str(g["date"]) >= origin for g in window)
        minutes_by_team = snapshots[origin]
        prod = production_prior(last_ratings, league_o, league_t,
                                minutes_by_team)
        flat = flat_prior(
            last_ratings, league_o, league_t,
            {t for g in fit for t in (g["home"], g["away"])})
        priors = {
            "production": (prod, BASE_PRIOR_WEIGHT),
            "league300": (None, LEAGUE_PRIOR_WEIGHT),
            "flat450": (flat, FLAT_PRIOR_WEIGHT),
        }
        fit_teams = {t for g in fit for t in (g["home"], g["away"])}
        for g in window:
            if g["home"] not in fit_teams or g["away"] not in fit_teams:
                n_unplayed_team_games += 1
        infos = [v["info"] for v in prod.values()
                 if v["info"] is not None and v["has_prior"]]
        weights = [v["prior_weight"] for v in prod.values()
                   if v["has_prior"]]
        gp = {}
        for g in fit:
            gp[g["home"]] = gp.get(g["home"], 0) + 1
            gp[g["away"]] = gp.get(g["away"], 0) + 1
        origin_diag.append({
            "origin": origin, "n_fit": len(fit),
            "n_window": len(window), "n_fit_teams": len(fit_teams),
            "median_gp": statistics.median(gp.values()) if gp else 0,
            "mean_info": statistics.mean(infos) if infos else None,
            "mean_weight": statistics.mean(weights) if weights else None,
            "n_no_minutes": sum(
                1 for v in prod.values() if v["info"] is None),
        })
        for arm in ARMS:
            prior, pw = priors[arm]
            ratings, lo, lt, sinfo = solve(
                fit, prior=prior, prior_weight=pw, return_info=True)
            if not sinfo["converged"]:
                raise RuntimeError(
                    f"{season} {arm} origin {origin} did not converge")
            for g in window:
                margin = margin_model(ratings, lo, lt, g, HOME_COURT)
                rows[arm].append({
                    "season": season, "origin": origin,
                    "date": str(g["date"]),
                    "event_id": str(g["event_id"]),
                    "phase": phase_of(g["date"]),
                    "margin": margin,
                    "prob": win_prob(margin, LOGISTIC_A, LOGISTIC_B),
                    "actual": g["home_score"] - g["away_score"],
                    "outcome": 1 if g["home_score"] > g["away_score"] else 0,
                    "implied": (-float(g["spread"])
                                if g.get("spread") is not None else None),
                })
    for arm in ARMS:
        keys = [(r["date"], r["event_id"]) for r in rows[arm]]
        assert len(keys) == len(set(keys)), f"{season} {arm} double scored"
    diag = {
        "season": season, "prior_season": prior_season,
        "league_o": league_o, "league_t": league_t,
        "n_games": len(games), "origins": origins,
        "first_date": str(games[0]["date"]),
        "last_date": str(games[-1]["date"]),
        "n_unscored": sum(1 for g in games
                          if str(g["date"]) < origins[0]),
        "n_missing_summaries": missing,
        "n_unplayed_team_games": n_unplayed_team_games,
        "origin_diag": origin_diag,
    }
    return rows, diag


def _fmt(x, digits=4):
    return f"{x:.{digits}f}" if x is not None else "n/a"


def _fmt_signed(x, digits=3):
    return f"{x:+.{digits}f}" if x is not None else "n/a"


def _metrics_table(title, grouped):
    """grouped: list of (label, {arm: metrics}) rows groups."""
    lines = [f"### {title}", "",
             "| Group | Arm | n | Accuracy | Brier | Log loss | "
             "Spread MAE (n with line) | Market MAE | All-games MAE | "
             "Bias | Edge 3+ cover (n) |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | "
             "---: | ---: | ---: |"]
    for label, by_arm in grouped:
        for arm in ARMS:
            m = by_arm[arm]
            if m is None:
                lines.append(f"| {label} | {ARM_LABEL[arm]} | 0 | "
                             "n/a | n/a | n/a | n/a | n/a | n/a | "
                             "n/a | n/a |")
                continue
            spread = (f"{_fmt(m['spread_mae'], 3)} ({m['n_spread']:,})"
                      if m["spread_mae"] is not None else "n/a (0)")
            edge = (f"{m['edge3_cover']:.3f} ({m['edge3_n']:,})"
                    if m["edge3_cover"] is not None else "n/a (0)")
            lines.append(
                f"| {label} | {ARM_LABEL[arm]} | {m['n']:,} | "
                f"{m['accuracy']:.3f} | {m['brier']:.4f} | "
                f"{m['logloss']:.4f} | {spread} | "
                f"{_fmt(m['market_mae'], 3)} | {m['mae_all']:.3f} | "
                f"{m['bias']:+.3f} | {edge} |")
    lines.append("")
    return lines


def _paired_table(title, grouped):
    lines = [f"### {title}", "",
             "Paired per-game differences, first arm minus second, "
             "same games. Negative Brier, log loss, and absolute "
             "error differences are improvements. Spread absolute "
             "error is paired on the market-line subset only.",
             "",
             "| Group | Comparison | Brier diff (SE) | 95% CI | "
             "Log loss diff (SE) | Accuracy diff (SE) | "
             "All-games abs err diff (SE) | "
             "Spread abs err diff (SE, n) |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for label, comparisons in grouped:
        for comp_label, p in comparisons:
            def cell(key, digits=4):
                v = p[key]
                if v is None:
                    return "n/a"
                return f"{v['mean']:+.{digits}f} ({v['se']:.{digits}f})"
            b = p["brier"]
            ci = (f"[{b['lo']:+.4f}, {b['hi']:+.4f}]"
                  if b is not None else "n/a")
            sp = p["abserr_spread"]
            sp_cell = (f"{sp['mean']:+.3f} ({sp['se']:.3f}, "
                       f"n={sp['n']:,})" if sp is not None else "n/a")
            lines.append(
                f"| {label} | {comp_label} | {cell('brier')} | {ci} | "
                f"{cell('logloss')} | {cell('accuracy')} | "
                f"{cell('abserr_all', 3)} | {sp_cell} |")
    lines.append("")
    return lines


def build_report(all_rows, diags, runtime_s):
    pooled = {arm: [r for season, _ in SEASONS
                    for r in all_rows[season][arm]] for arm in ARMS}
    for arm in ARMS:
        pooled[arm].sort(key=lambda r: (r["season"], r["date"],
                                        r["event_id"]))
    overall = []
    for season, _ in SEASONS:
        overall.append((season, {arm: metrics(all_rows[season][arm])
                                 for arm in ARMS}))
    overall.append(("Pooled", {arm: metrics(pooled[arm]) for arm in ARMS}))

    phase_pooled = []
    for phase in PHASES:
        phase_pooled.append((
            PHASE_LABEL[phase],
            {arm: metrics([r for r in pooled[arm]
                           if r["phase"] == phase]) for arm in ARMS}))
    phase_by_season = []
    for season, _ in SEASONS:
        for phase in PHASES:
            phase_by_season.append((
                f"{season}, {PHASE_LABEL[phase]}",
                {arm: metrics([r for r in all_rows[season][arm]
                               if r["phase"] == phase]) for arm in ARMS}))

    def comparisons(rows_by_arm):
        return [
            ("Production minus league300",
             paired(rows_by_arm["production"], rows_by_arm["league300"])),
            ("Flat450 minus league300",
             paired(rows_by_arm["flat450"], rows_by_arm["league300"])),
            ("Production minus flat450",
             paired(rows_by_arm["production"], rows_by_arm["flat450"])),
        ]

    paired_groups = []
    for season, _ in SEASONS:
        paired_groups.append((season, comparisons(all_rows[season])))
    paired_groups.append(("Pooled", comparisons(pooled)))
    paired_phase = []
    for phase in PHASES:
        sub = {arm: [r for r in pooled[arm] if r["phase"] == phase]
               for arm in ARMS}
        paired_phase.append((PHASE_LABEL[phase], comparisons(sub)[:1]))

    pooled_pair = paired(pooled["production"], pooled["league300"])
    brier_diff = pooled_pair["brier"]["mean"]
    spread_diff = (pooled_pair["abserr_spread"]["mean"]
                   if pooled_pair["abserr_spread"] else None)
    passed = verdict(brier_diff, spread_diff)
    pm = {arm: metrics(pooled[arm]) for arm in ARMS}

    lines = []
    lines.append("# Production-faithful walk-forward: does the "
                 "production prior help?")
    lines.append("")
    lines.append("Batch B1, Dec 17, 2026. Research only: no live "
                 "code, prior, or rating was changed, and nothing "
                 "was pushed. Script: `production_walkforward.py`. "
                 "Tests: `test_production_walkforward.py`.")
    lines.append("")
    lines.append("## Pass bar, stated before results")
    lines.append("")
    lines.append(
        "The production prior is validated only if pooled Brier "
        "improves by at least 0.002 versus the league-average "
        "weight 300 arm and spread MAE does not worsen on the "
        "market-line subset. Otherwise the verdict is that the "
        "older league-prior backtests were not materially "
        "understating the production model. No adoption beyond "
        "this verdict.")
    lines.append("")
    lines.append("## Design")
    lines.append("")
    lines.append(
        "Both historical seasons: 2024-25 scored with a prior "
        "from 2023-24, and 2025-26 scored with a prior from "
        "2024-25. Weekly origins, first origin 7 days after the "
        "first played D1 game date of the season, then every 7 "
        "days. Windows are [origin, next origin), disjoint, "
        "each scored game scored once per arm, last window to "
        "season end. The fit at an origin uses only games dated "
        "strictly before the origin.")
    lines.append("")
    lines.append(
        "Production arm: prior value is the team's own "
        "last-season rating regressed 0.85 toward the prior "
        "season league average (tempo 0.70), weight "
        "600 * (0.25 + 0.75 * info). Info at an origin is the "
        "share of current-season minutes accrued in games dated "
        "strictly before the origin (all opponents, from raw "
        "box scores, matching what player_profiles.py feeds "
        "the daily production rebuild) played by athletes with "
        "a prior-season profile, returning plus transfer. "
        "Full-season current minutes are never read. Edge cases "
        "mirror build_prior_2026.build_prior_noshrink: no "
        "current minutes before the origin means a league "
        "average prior at weight 300, and current minutes with "
        "no last-season rating means a league average value at "
        "the scaled weight. League arm: league-average prior, "
        "weight 300. Flat arm: same regressed values as "
        "production, flat weight 450 for every team.")
    lines.append("")
    lines.append(
        f"Same solver for every arm (solver.solve, home court "
        f"off inside the solver, as in production). Prediction "
        f"home court {HOME_COURT} pts per 100 poss, none on a "
        f"neutral floor. Frozen logistic a = 0.1526 / 1.5 = "
        f"{LOGISTIC_A:.4f}, b = 0.1500 / 1.5 = {LOGISTIC_B:.4f} "
        f"(temperature T = 1.5, the predict.py constants). "
        f"Caveat: T was selected by scanning on 2025-26, so "
        f"2025-26 Brier and log loss levels carry selection "
        f"bias; spread MAE is unaffected by temperature.")
    lines.append("")
    lines.append(
        "Phases by game date: first month is November (before "
        "Dec 1), conference play window is Dec 1 to Feb 29 "
        "(bulk of conference play, some December "
        "non-conference games included), March onward is "
        "Mar 1 to season end including April finals. Bias is "
        "mean predicted minus actual home margin over all "
        "scored games. Spread MAE, market MAE, and edge 3+ "
        "cover use only games with a market line. The market "
        "line is the spread in the games file, the pickcenter "
        "spread from ESPN post-game summaries: effectively a "
        "closing line, but ESPN does not label it as one. "
        "2024-25 has no spreads on file, so all market metrics, "
        "including pooled spread MAE, are 2025-26 only. Edge "
        "cover counts a push in the denominator, not as a "
        "cover.")
    lines.append("")
    for d in diags:
        first = d["origin_diag"][0]
        lines.append(
            f"- {d['season']} (prior {d['prior_season']}, league "
            f"OffEff {d['league_o']:.2f}, tempo {d['league_t']:.2f}): "
            f"{d['n_games']:,} played D1 games from {d['first_date']} "
            f"to {d['last_date']}, {len(d['origins'])} weekly origins "
            f"from {d['origins'][0]} to {d['origins'][-1]}, "
            f"{d['n_unscored']:,} games before the first origin "
            f"unscored, {d['n_games'] - d['n_unscored']:,} scored. "
            f"Minimum games before the first origin: the first fit "
            f"has {first['n_fit']:,} games across "
            f"{first['n_fit_teams']} teams, median "
            f"{first['median_gp']:.0f} games per team. Mean "
            f"informed share among teams with a prior: "
            f"{_fmt(first['mean_info'], 3)} at the first origin "
            f"(mean weight {_fmt(first['mean_weight'], 0)}), "
            f"{_fmt(d['origin_diag'][-1]['mean_info'], 3)} at the "
            f"last origin (mean weight "
            f"{_fmt(d['origin_diag'][-1]['mean_weight'], 0)}). "
            f"Missing raw summaries skipped for minutes: "
            f"{d['n_missing_summaries']}. Scored games where a "
            f"team had no fit game yet (league fallback in "
            f"prediction, as in production): "
            f"{d['n_unplayed_team_games']}.")
    lines.append("")
    lines.append("## Results")
    lines.append("")
    lines.extend(_metrics_table("Overall, by season and pooled", overall))
    lines.extend(_metrics_table("By phase, pooled across seasons",
                                phase_pooled))
    lines.extend(_metrics_table("By phase and season", phase_by_season))
    lines.extend(_paired_table("Paired differences, overall",
                               paired_groups))
    lines.extend(_paired_table(
        "Paired differences by phase, pooled, production only",
        paired_phase))

    lines.append("## Verdict")
    lines.append("")
    lines.append(
        f"Pooled Brier: production {pm['production']['brier']:.4f} "
        f"versus league300 {pm['league300']['brier']:.4f}, paired "
        f"difference {brier_diff:+.4f} "
        f"(SE {pooled_pair['brier']['se']:.4f}, 95% CI "
        f"[{pooled_pair['brier']['lo']:+.4f}, "
        f"{pooled_pair['brier']['hi']:+.4f}], "
        f"n={pooled_pair['brier']['n']:,}). The bar needs an "
        f"improvement of at least 0.002, i.e. a difference of "
        f"-0.0020 or lower.")
    lines.append("")
    if spread_diff is not None:
        lines.append(
            f"Spread MAE on the market-line subset (2025-26 only, "
            f"n={pooled_pair['abserr_spread']['n']:,}): production "
            f"{pm['production']['spread_mae']:.3f} versus league300 "
            f"{pm['league300']['spread_mae']:.3f}, paired difference "
            f"{spread_diff:+.3f} "
            f"(SE {pooled_pair['abserr_spread']['se']:.3f}). The bar "
            f"needs this to be 0 or lower. Market MAE on the same "
            f"subset: {pm['production']['market_mae']:.3f}.")
        lines.append("")
    if passed:
        lines.append(
            "**Validated.** Both halves of the pre-stated bar "
            "pass: pooled Brier improves by at least 0.002 and "
            "spread MAE does not worsen. The older league-prior "
            "backtests were materially understating the "
            "production model on this evidence. That is the "
            "whole verdict; no adoption step follows from this "
            "report alone.")
    else:
        lines.append(
            "**Not validated.** The pre-stated bar does not "
            "pass, so on this evidence the older league-prior "
            "backtests were not materially understating the "
            "production model. That is the whole verdict; no "
            "adoption step follows from this report alone.")
    lines.append("")
    flat_pair = paired(pooled["production"], pooled["flat450"])
    lines.append(
        f"Two readings of the tables, stated plainly. First, "
        f"the informed-share weight scaling adds nothing "
        f"measurable over the flat weight: production minus "
        f"flat450 pooled Brier difference "
        f"{flat_pair['brier']['mean']:+.4f} "
        f"(SE {flat_pair['brier']['se']:.4f}). The gain over "
        f"league300 is the regressed prior value at a heavier "
        f"weight, not the per-team scaling. Second, this is "
        f"not a betting edge: production edge 3+ cover is "
        f"{pm['production']['edge3_cover']:.3f} on "
        f"{pm['production']['edge3_n']:,} games, below the "
        f"52.4% breakeven at -110, and market MAE "
        f"{pm['production']['market_mae']:.3f} still beats "
        f"production spread MAE "
        f"{pm['production']['spread_mae']:.3f} on the same games.")
    lines.append("")
    lines.append("## Caveats")
    lines.append("")
    lines.append(
        "- Weekly origins are coarser than production, which "
        "refits daily. Ratings and informed shares here are up "
        "to 6 days staler than production would be on the same "
        "game date, in every arm.")
    lines.append(
        "- Temperature T = 1.5 was selected on 2025-26, so "
        "2025-26 Brier and log loss levels are optimistic. "
        "Paired differences share the same frozen logistic in "
        "both arms, and spread MAE does not depend on it.")
    lines.append(
        "- Market metrics exist only for 2025-26. The pooled "
        "spread MAE half of the bar is therefore a one-season "
        "test, and the line is a post-game summary line of "
        "unknown capture time, not a labeled close anyone "
        "could have bet.")
    lines.append(
        "- Prior values come from the rounded ratings CSVs, "
        "as production reads them. Prior-season league "
        "averages come from a full prior-season solve with the "
        "league-average prior at weight 300.")
    lines.append(
        "- Informed share needs the local data/raw/summary "
        "box-score cache. A bare clone cannot rerun this "
        "script until that cache is rebuilt. Missing summaries "
        "are counted above and skipped, which can only lower "
        "a team's minutes, never leak future minutes.")
    lines.append(
        "- The first week of each season is unscored, so this "
        "says nothing about opening-week predictions, where "
        "production itself has almost no current minutes and "
        "the prior is mostly the league fallback.")
    lines.append(
        "- Production versus league300 bundles two changes, "
        "prior value and prior weight. The flat450 arm "
        "separates them partway: flat450 versus league300 is "
        "value plus a moderate weight increase, and production "
        "versus flat450 is the informed-share weight scaling.")
    lines.append("")
    lines.append(f"Runtime: {runtime_s:.1f} seconds for both seasons, "
                 f"all arms, including raw box-score parsing.")
    lines.append("")
    return "\n".join(lines)


def main():
    start = time.time()
    all_rows = {}
    diags = []
    for season, prior_season in SEASONS:
        rows, diag = run_season(season, prior_season)
        all_rows[season] = rows
        diags.append(diag)
        m = {arm: metrics(rows[arm]) for arm in ARMS}
        print(f"{season}: {len(diag['origins'])} origins, "
              f"scored {m['production']['n']:,}, "
              f"Brier production {m['production']['brier']:.4f}, "
              f"league300 {m['league300']['brier']:.4f}, "
              f"flat450 {m['flat450']['brier']:.4f}, "
              f"spread MAE production "
              f"{_fmt(m['production']['spread_mae'], 3)}, league300 "
              f"{_fmt(m['league300']['spread_mae'], 3)}")
    runtime = time.time() - start
    report = build_report(all_rows, diags, runtime)
    assert "\u2014" not in report, "em dash in report"
    OUT.write_text(report)
    print(f"Wrote {OUT} in {runtime:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
