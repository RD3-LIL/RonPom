"""Run solver v2 on each consolidated season and write team ratings.

For each data/games_<season>.json, runs solver.solve() and writes
data/ratings_<season>.csv: rank, team, gp, adj_o, adj_d, net, adj_t,
luck, exp_wpct, sos, ncsos. Luck / SOS / NCSOS come from
extra_stats.py (Pythagorean Luck, opponent-Net SOS), computed
from the same ratings and games, no new data pull.
The CSVs are what goes on GitHub; the games JSONs stay local.

Prior: 2026-27 uses the real preseason prior from
data/prior_2026_27.json (own 2025-26 final rating, regressed
0.85 toward league, weight 600 scaled by informed minutes
share; adopted Nov 14, 2026, built by build_prior_2026.py). 2024-25 and
2025-26 still use the league-average prior: no prior season is
wired in for them yet (2025-26 could use 2024-25 the same way,
not done yet). If the prior file is missing for 2026-27, the
run falls back to the league-average prior and says so.

Usage:
    python3 write_ratings.py
    python3 write_ratings.py 2024-25
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from extra_stats import compute_extra  # noqa: E402
from solver import solve  # noqa: E402

SEASONS = ["2024-25", "2025-26", "2026-27"]


PRIOR_FILES = {
    "2026-27": DATA / "prior_2026_27.json",
}


def load_prior(season):
    """Real preseason prior for this season, or None.

    Returns (prior_dict, description). Missing file for a season
    that has one configured is a loud fallback, not a silent
    one: the caller prints the description.
    """
    path = PRIOR_FILES.get(season)
    if path is None:
        return None, "league-average prior (no prior season wired in)"
    if not path.exists():
        return None, (f"league-average prior (prior file {path.name} "
                      "missing, run build_prior_2026.py)")
    prior = json.loads(path.read_text())
    n_real = sum(1 for v in prior.values() if v.get("has_prior"))
    return prior, (f"real prior from {path.name} "
                   f"({n_real} teams with a returning-minutes prior)")


def run_season(season):
    path = DATA / f"games_{season.replace('-', '_')}.json"
    games = json.loads(path.read_text())
    prior, prior_desc = load_prior(season)
    out_path = DATA / f"ratings_{season.replace('-', '_')}.csv"
    teams, league_o, league_t, info = solve(
        games, prior=prior, return_info=True)
    if not info["converged"]:
        raise RuntimeError(
            f"{season}: solver did not converge "
            f"({info['iterations']} iterations, max change "
            f"{info['max_change']:.2g}); refusing to write "
            f"{out_path.name} from unconverged ratings")
    extra = compute_extra(teams, games)
    ranked = sorted(teams.items(), key=lambda kv: kv[1]["net"],
                    reverse=True)
    with open(out_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["rank", "team", "gp", "adj_o", "adj_d", "net",
                         "adj_t", "luck", "exp_wpct", "sos", "ncsos"])
        for rank, (name, t) in enumerate(ranked, 1):
            e = extra[name]
            writer.writerow([rank, name, t["games"],
                             round(t["adj_o"], 1), round(t["adj_d"], 1),
                             round(t["net"], 1), round(t["adj_t"], 1),
                             round(e["luck"], 3),
                             round(e["exp_wpct"], 3),
                             round(e["sos"], 1),
                             (round(e["ncsos"], 1)
                              if e["ncsos"] is not None else "")])
    # Cap-20 sensitivity, 2026-27 only, for the site (not live):
    # re-solve with every margin capped at +/-20 points and
    # write data/cap20_2026_27.json (top 10 cap Net/rank).
    # The cap is NOT adopted live: the Nov 20 backtest
    # (comparisons/cap_experiment_2026-11-20.md) says cap-20
    # wins only spread MAE (10.34 vs 10.38) and loses Brier
    # and log loss, so the uncapped table stays live. The
    # sensitivity exists so a reader can see how much of the
    # top of the table is blowout-driven: on Dec 2 Illinois
    # falls from #1 (42.9) to #3 (25.9) under cap-20 and
    # Houston becomes #1 (28.4).
    if season == "2026-27":
        cap_teams, cap_lo, cap_lt, cap_info = solve(
            games, prior=prior, margin_cap=20, return_info=True)
        if not cap_info["converged"]:
            raise RuntimeError(
                f"{season}: cap-20 solver did not converge "
                f"({cap_info['iterations']} iterations); refusing "
                "to write the cap-20 sensitivity")
        cap_ranked = sorted(cap_teams.items(),
                            key=lambda kv: kv[1]["net"], reverse=True)
        cap_top = [{"rank": i, "team": name,
                    "net": round(t["net"], 1)}
                   for i, (name, t) in enumerate(cap_ranked[:10], 1)]
        cap_path = DATA / "cap20_2026_27.json"
        cap_path.write_text(json.dumps({
            "season": season,
            "margin_cap": 20,
            "note": ("Sensitivity only, cap NOT adopted live. "
                     "Backtest: cap-20 wins spread MAE only "
                     "(10.34 vs 10.38) and loses Brier/log loss."),
            "live_top10": [{"rank": i, "team": name,
                            "net": round(t["net"], 1)}
                           for i, (name, t) in enumerate(ranked[:10], 1)],
            "cap20_top10": cap_top,
        }, indent=2))
        print(f"  cap-20 sensitivity -> {cap_path.name}: "
              f"Illinois cap-20 "
              f"#{[i for i, (n, _) in enumerate(cap_ranked, 1) if 'Illinois' in n][0]} "
              f"Net {dict(cap_ranked)['Illinois Fighting Illini']['net']:.1f}, "
              f"Houston #1 Net {cap_ranked[0][1]['net']:.1f}")
    print(f"{season}: {info['n_games']} games used, "
          f"{info['n_teams']} teams, league OffEff {league_o:.1f}, "
          f"tempo {league_t:.1f}, {info['iterations']} iterations, "
          f"converged={info['converged']}, prior: {prior_desc} "
          f"-> {out_path.name}")
    for rank, (name, t) in enumerate(ranked[:5], 1):
        print(f"  {rank} {name} Net {t['net']:.1f} "
              f"(AdjO {t['adj_o']:.1f}, AdjD {t['adj_d']:.1f})")
    for rank, (name, t) in enumerate(ranked, 1):
        if "Illinois Fighting Illini" in name:
            print(f"  Illinois: rank {rank}, Net {t['net']:.1f}, "
                  f"AdjO {t['adj_o']:.1f}, AdjD {t['adj_d']:.1f}, "
                  f"AdjT {t['adj_t']:.1f}, GP {t['games']}")
            break
    return out_path


def main():
    seasons = sys.argv[1:] or SEASONS
    for season in seasons:
        run_season(season)
    return 0


if __name__ == "__main__":
    sys.exit(main())
