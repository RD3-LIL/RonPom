"""AdjT double-count fix backtest (Dec 21, 2026).

Research only at test time. solver.solve now takes a
tempo_prior_mult parameter: the shipped default 0.5 (one tempo
observation per game at half prior weight, mathematically
identical to the old double count) versus 1.0 (one observation
at full prior weight, the documented-intent fix). This script
is the only caller that sets it to 1.0.

Question: the tempo update comment says one observation per
game, but the home/away loop appends each game twice per team,
so the tempo prior is effectively half as strong as intended.
Does counting each game once (the documented intent) help or
hurt out of sample?

Design mirrors production_walkforward.py exactly: 2024-25
scored with a 2023-24 prior and 2025-26 scored with a 2024-25
prior, weekly origins after a 7-day burn-in, fit strictly
before each origin, production prior (own last-season rating
regressed 0.85, tempo 0.70, weight 600 scaled by informed
share), prediction home court 5.33 pts/100, frozen logistic.

Arms:
  current     shipped behavior, prior-season AdjT from the
              ratings CSV (itself produced by the buggy solver)
  fixed       tempo_prior_mult=1.0, same prior CSV. This is
              the immediate production change if adopted now.
  fixed_both  tempo_prior_mult=1.0 and prior-season AdjT
              refit with the fix (AdjO/AdjD unchanged, they
              never depended on tempo observations). This is
              the long-run state once priors roll over.

Primary metrics, stated before results: paired per-game
differences (fixed minus current) in total absolute error and
margin absolute error, pooled across both seasons. The fix is
a correctness change (code matching its own documented
intent), so a claim of improvement needs both diffs at or
below zero; a small worsening would be reported as the cost
of correctness, not hidden. Secondary: Brier, accuracy,
spread cover (all picks and edge 3+, 2025-26 market subset),
over/under cover (all leans and gap 5+, 2025-26), expected
possessions error, and the size of the AdjT change itself.
Results are also split by season and phase; a pooled win that
loses in both seasons or every phase is not a win.

Usage: python3 comparisons/adjt_fix_experiment.py
Writes comparisons/adjt_fix_2026-12-21.md. Needs the local
raw summary cache for origin-safe minutes, like
production_walkforward.py.
"""

import math
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "comparisons"))

from backtest import margin_model, played_d1, win_prob  # noqa: E402
from predict import predict_score  # noqa: E402
from production_walkforward import (  # noqa: E402
    BASE_PRIOR_WEIGHT, DATA, HOME_COURT, LEAGUE_PRIOR_WEIGHT,
    LOGISTIC_A, LOGISTIC_B, SEASONS, info_snapshots,
    load_games, load_prior_athlete_ids, load_ratings, phase_of,
    production_prior, weekly_origins,
)
from solver import possessions, solve  # noqa: E402

ARMS = ["current", "fixed", "fixed_both"]
OUT = HERE / "comparisons" / "adjt_fix_2026-12-21.md"


def run_season(season, prior_season):
    games_all = load_games(season)
    games = sorted(played_d1(games_all),
                   key=lambda g: (str(g["date"]), str(g["event_id"])))
    last_ratings = load_ratings(prior_season)
    _, league_o, league_t, info = solve(
        load_games(prior_season), prior=None,
        prior_weight=LEAGUE_PRIOR_WEIGHT, return_info=True)
    assert info["converged"]
    # Prior-season AdjT refit with the fix, for fixed_both.
    prior_teams, lo2, lt2, info2 = solve(
        load_games(prior_season), prior=None,
        prior_weight=LEAGUE_PRIOR_WEIGHT, tempo_prior_mult=1.0,
        return_info=True)
    assert info2["converged"]
    assert abs(lo2 - league_o) < 1e-9 and abs(lt2 - league_t) < 1e-9
    last_fixed = {t: dict(v) for t, v in last_ratings.items()}
    for team, vals in last_fixed.items():
        if team in prior_teams:
            vals["adj_t"] = prior_teams[team]["adj_t"]

    origins = weekly_origins(games[0]["date"], games[-1]["date"])
    prior_ids = load_prior_athlete_ids(prior_season)
    snapshots, missing = info_snapshots(
        games_all, origins, prior_ids, DATA / "raw" / "summary")

    rows = {arm: [] for arm in ARMS}
    adjt_diffs = []
    for oi, origin in enumerate(origins):
        fit = [g for g in games if str(g["date"]) < origin]
        window_end = origins[oi + 1] if oi + 1 < len(origins) else None
        window = [g for g in games
                  if str(g["date"]) >= origin
                  and (window_end is None
                       or str(g["date"]) < window_end)]
        minutes = snapshots[origin]
        priors = {
            "current": production_prior(
                last_ratings, league_o, league_t, minutes),
            "fixed": production_prior(
                last_ratings, league_o, league_t, minutes),
            "fixed_both": production_prior(
                last_fixed, league_o, league_t, minutes),
        }
        solved = {}
        for arm in ARMS:
            ratings, lo, lt, sinfo = solve(
                fit, prior=priors[arm],
                prior_weight=BASE_PRIOR_WEIGHT,
                tempo_prior_mult=(0.5 if arm == "current" else 1.0),
                return_info=True)
            assert sinfo["converged"], (season, arm, origin)
            solved[arm] = (ratings, lo, lt)
        cur, fix = solved["current"][0], solved["fixed"][0]
        adjt_diffs.extend(
            abs(fix[t]["adj_t"] - cur[t]["adj_t"])
            for t in cur if t in fix)
        # AdjO/AdjD must match to solver tolerance: tempo obs
        # never feed them, only the shared stopping rule can
        # leave a sub-tolerance residue.
        assert all(abs(cur[t]["adj_o"] - fix[t]["adj_o"]) < 1e-4
                   and abs(cur[t]["adj_d"] - fix[t]["adj_d"]) < 1e-4
                   for t in cur if t in fix)
        for arm in ARMS:
            ratings, lo, lt = solved[arm]
            for g in window:
                margin = margin_model(ratings, lo, lt, g, HOME_COURT)
                home_pts, away_pts, poss = predict_score(
                    ratings, lo, lt, g)
                actual_poss = (possessions(g["home_stats"])
                               + possessions(g["away_stats"])) / 2
                rows[arm].append({
                    "season": season, "date": str(g["date"]),
                    "event_id": str(g["event_id"]),
                    "phase": phase_of(g["date"]),
                    "margin": margin,
                    "prob": win_prob(margin, LOGISTIC_A, LOGISTIC_B),
                    "actual": g["home_score"] - g["away_score"],
                    "outcome": 1 if g["home_score"] > g["away_score"]
                               else 0,
                    "implied": (-float(g["spread"])
                                if g.get("spread") is not None
                                else None),
                    "total": home_pts + away_pts,
                    "actual_total": g["home_score"] + g["away_score"],
                    "market_total": (float(g["over_under"])
                                     if g.get("over_under") is not None
                                     else None),
                    "poss": poss, "actual_poss": actual_poss,
                })
    for arm in ARMS:
        keys = [(r["date"], r["event_id"]) for r in rows[arm]]
        assert len(keys) == len(set(keys)), (season, arm)
    diag = {"season": season, "n_scored": len(rows["current"]),
            "origins": len(origins), "missing": missing,
            "adjt_mean_abs_diff": statistics.mean(adjt_diffs),
            "adjt_max_abs_diff": max(adjt_diffs)}
    return rows, diag


def cover(rows, pred_key, line_key, actual_key, min_gap=0.0):
    picks = [r for r in rows if r[line_key] is not None
             and abs(r[pred_key] - r[line_key]) >= min_gap
             and r[pred_key] != r[line_key]]
    if not picks:
        return None
    wins = sum(1 for r in picks
               if (r[actual_key] - r[line_key])
               * (r[pred_key] - r[line_key]) > 0)
    return wins, len(picks) - wins, wins / len(picks)


def metrics(rows):
    n = len(rows)
    sp = cover(rows, "margin", "implied", "actual")
    sp3 = cover(rows, "margin", "implied", "actual", 3.0)
    ou = cover(rows, "total", "market_total", "actual_total")
    ou5 = cover(rows, "total", "market_total", "actual_total", 5.0)
    return {
        "n": n,
        "acc": statistics.mean(
            1.0 if (r["prob"] > 0.5) == bool(r["outcome"]) else 0.0
            for r in rows),
        "brier": statistics.mean(
            (r["prob"] - r["outcome"]) ** 2 for r in rows),
        "margin_mae": statistics.mean(
            abs(r["margin"] - r["actual"]) for r in rows),
        "margin_bias": statistics.mean(
            r["margin"] - r["actual"] for r in rows),
        "total_mae": statistics.mean(
            abs(r["total"] - r["actual_total"]) for r in rows),
        "total_bias": statistics.mean(
            r["total"] - r["actual_total"] for r in rows),
        "poss_mae": statistics.mean(
            abs(r["poss"] - r["actual_poss"]) for r in rows),
        "poss_bias": statistics.mean(
            r["poss"] - r["actual_poss"] for r in rows),
        "spread": sp, "spread3": sp3, "ou": ou, "ou5": ou5,
    }


def paired(arm_rows, base_rows, fn):
    assert len(arm_rows) == len(base_rows)
    diffs = []
    for a, b in zip(arm_rows, base_rows):
        assert (a["season"], a["date"], a["event_id"]) == \
            (b["season"], b["date"], b["event_id"])
        va, vb = fn(a), fn(b)
        if va is None or vb is None:
            continue
        diffs.append(va - vb)
    mean = statistics.mean(diffs)
    se = statistics.stdev(diffs) / math.sqrt(len(diffs))
    return mean, se, mean - 1.96 * se, mean + 1.96 * se, len(diffs)


PAIRED_FNS = {
    "margin abs err": lambda r: abs(r["margin"] - r["actual"]),
    "total abs err": lambda r: abs(r["total"] - r["actual_total"]),
    "poss abs err": lambda r: abs(r["poss"] - r["actual_poss"]),
    "brier": lambda r: (r["prob"] - r["outcome"]) ** 2,
}


def fmt_cover(c):
    if c is None:
        return "n/a"
    return f"{c[0]}-{c[1]} ({100 * c[2]:.1f}%)"


def main():
    start = time.time()
    all_rows = {arm: [] for arm in ARMS}
    diags = []
    for season, prior_season in SEASONS:
        rows, diag = run_season(season, prior_season)
        diags.append(diag)
        for arm in ARMS:
            all_rows[arm].extend(rows[arm])
        print(season, diag, flush=True)

    lines = []
    lines.append("# AdjT double-count fix backtest, Dec 21, 2026")
    lines.append("")
    lines.append(
        "Research only. Production prior, weekly origins, both "
        "historical seasons, exactly as in "
        "production_walkforward.py. Arms: current (shipped, "
        "each game counted twice per team in tempo), fixed "
        "(counted once, prior CSV unchanged), fixed_both "
        "(counted once and prior-season AdjT refit with the "
        "fix). AdjO and AdjD are identical across arms by "
        "construction and asserted so at every origin.")
    lines.append("")
    for d in diags:
        lines.append(
            f"- {d['season']}: {d['n_scored']} scored games, "
            f"{d['origins']} origins, mean |AdjT change| across "
            f"team-origins {d['adjt_mean_abs_diff']:.3f} poss, "
            f"max {d['adjt_max_abs_diff']:.2f}.")
    lines.append("")

    groups = [("Pooled", lambda r: True),
              ("2024-25", lambda r: r["season"] == "2024-25"),
              ("2025-26", lambda r: r["season"] == "2025-26"),
              ("November", lambda r: r["phase"] == "first_month"),
              ("Dec-Feb", lambda r: r["phase"] == "conference"),
              ("March+", lambda r: r["phase"] == "march")]
    for label, keep in groups:
        lines.append(f"## {label}")
        lines.append("")
        lines.append(
            "| Arm | n | Acc | Brier | Margin MAE | Margin bias "
            "| Total MAE | Total bias | Poss MAE | Spread cover "
            "| Edge 3+ | OU cover | OU gap 5+ |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|"
                     "---:|---|---|---|---|")
        for arm in ARMS:
            m = metrics([r for r in all_rows[arm] if keep(r)])
            lines.append(
                f"| {arm} | {m['n']} | {m['acc']:.3f} | "
                f"{m['brier']:.4f} | {m['margin_mae']:.3f} | "
                f"{m['margin_bias']:+.3f} | {m['total_mae']:.3f} | "
                f"{m['total_bias']:+.3f} | {m['poss_mae']:.3f} | "
                f"{fmt_cover(m['spread'])} | "
                f"{fmt_cover(m['spread3'])} | "
                f"{fmt_cover(m['ou'])} | {fmt_cover(m['ou5'])} |")
        lines.append("")
        for arm in ("fixed", "fixed_both"):
            for name, fn in PAIRED_FNS.items():
                mean, se, lo, hi, n = paired(
                    [r for r in all_rows[arm] if keep(r)],
                    [r for r in all_rows["current"] if keep(r)], fn)
                lines.append(
                    f"- Paired {arm} minus current, {name}: "
                    f"{mean:+.4f} (SE {se:.4f}, 95% CI "
                    f"[{lo:+.4f}, {hi:+.4f}], n={n}). "
                    "Negative is an improvement.")
        lines.append("")

    lines.append(f"Runtime: {time.time() - start:.1f} seconds.")
    OUT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
