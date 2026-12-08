"""Honest as-of-date backfill for missing early-season games.

Ron, Dec 8, 2026: add the games we never predicted, but only
if we can fill them in as if we were doing it as of that time.
This script does exactly that, and nothing else:

- For each missing D1 game on date D, ratings are solved
  from games with date < D only, plus the preseason prior
  (2025-26 ratings, regressed 0.85 toward league, weight 600
  scaled by returning-minutes share; built by
  build_prior_2026.py, no 2026-27 data in it). No game on
  or after D is ever used to predict a game on D.
- Constants are the ones live on that date, from
  score_predictions._version_for_date: home court 4.69
  before Nov 23, 5.33 after; logistic 0.1526/0.1500 before
  Nov 29, divided by T=1.5 after. The scored row is
  labelled with those constants by score_predictions.py.
- Market line is left blank. The morning scoreboard line
  for Nov 2-10 is gone from ESPN (stripped after games),
  so there is no honest morning line to put in. The spread
  record for these games is therefore vs the DraftKings
  close from the game summary, via the Dec 8 close
  backfill in score_predictions.py (effective_source=close).
  Winner pick, Brier, log loss and model MAE do not need a
  market line.
- Trap is always False: a trap needs a market gap, and
  there is no market line in these files.
- Only games NOT already scored are written. A game that
  already has a scored row is never overwritten, and a
  backfill file dated D only contains missing games from D,
  so score_predictions.py's latest-forecast-wins rule
  cannot replace an existing row with a backfilled one.

Nov 2 is the special case: train is empty, so ratings are
the prior itself (adj_o/d/t = prior_o/d/t, league
averages = mean prior). That is what a live run on Nov 2
would have had: prior only, no games yet.

Output: data/predictions_YYYY_MM_DD.csv, one per missing
date, in the exact format predict.py writes. Then run
score_predictions.py to rebuild data/prediction_scores.csv
and the scorecard report.

Usage:
    python3 backfill_early_season.py [--dry-run]
"""

import argparse
import csv
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from backtest import margin_model, played_d1, win_prob  # noqa: E402
from predict import format_spread  # noqa: E402
from score_predictions import _version_for_date  # noqa: E402
from solver import solve  # noqa: E402
from write_ratings import load_prior  # noqa: E402

SEASON = "2026-27"
FIELDNAMES = [
    "date", "tipoff", "home", "away", "home_short", "away_short",
    "neutral_site", "margin", "spread", "home_win_prob",
    "market_spread", "edge", "market_captured_at",
    "market_coverage", "edge_available",
    "trap", "trap_score", "trap_flags", "trap_reasons",
    "trap_favorite",
]


def short_names():
    """Full team name -> short name, from existing prediction files."""
    out = {}
    for path in glob.glob(str(DATA / "predictions_*.csv")):
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                for full, short in ((r.get("home"), r.get("home_short")),
                                    (r.get("away"), r.get("away_short"))):
                    if full and short and full not in out:
                        out[full] = short
    return out


def prior_ratings(prior):
    """Ratings dict from the prior alone (Nov 2, no games yet)."""
    ratings = {}
    for name, entry in prior.items():
        ratings[name] = {
            "adj_o": entry.get("prior_o"),
            "adj_d": entry.get("prior_d"),
            "adj_t": entry.get("prior_t"),
        }
    league_o = sum(v["adj_o"] for v in ratings.values()) / len(ratings)
    league_t = sum(v["adj_t"] for v in ratings.values()) / len(ratings)
    return ratings, league_o, league_t


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    games = json.loads((DATA / "games_2026_27.json").read_text())
    prior, prior_desc = load_prior(SEASON)
    print(f"Prior: {prior_desc}")

    scored = set()
    scores_path = DATA / "prediction_scores.csv"
    if scores_path.exists():
        with open(scores_path, newline="") as f:
            for r in csv.DictReader(f):
                scored.add((r["game_date"], r["home"], r["away"]))
    print(f"Already scored: {len(scored)} games")

    missing = [g for g in played_d1(games)
               if (g["date"], g["home"], g["away"]) not in scored]
    print(f"Missing D1 games: {len(missing)}")
    by_date = defaultdict(list)
    for g in missing:
        by_date[g["date"]].append(g)
    for d in sorted(by_date):
        print(f"  {d}: {len(by_date[d])} missing")

    shorts = short_names()
    print(f"Short names known: {len(shorts)} teams")

    if args.dry_run:
        return 0

    for d in sorted(by_date):
        hc, log_a, log_b = _version_for_date(d)
        train = [g for g in games
                 if g["date"] < d and g.get("status") == "Final"]
        if not train:
            ratings, league_o, league_t = prior_ratings(prior)
            print(f"{d}: train 0 games, prior-only ratings")
        else:
            ratings, league_o, league_t, info = solve(
                train, prior=prior, return_info=True)
            print(f"{d}: train {len(train)} games, "
                  f"converged {info['converged']}, "
                  f"{info['iterations']} iterations, "
                  f"league OffEff {league_o:.1f}, tempo {league_t:.1f}")
        rows = []
        for g in sorted(by_date[d], key=lambda x: (x["home"], x["away"])):
            margin = margin_model(ratings, league_o, league_t, g, hc)
            prob = win_prob(margin, log_a, log_b)
            hs = shorts.get(g["home"], g["home"])
            aws = shorts.get(g["away"], g["away"])
            rows.append({
                "date": d,
                "tipoff": "",
                "home": g["home"], "away": g["away"],
                "home_short": hs, "away_short": aws,
                "neutral_site": g.get("neutral_site", False),
                "margin": margin,
                "spread": format_spread(margin, hs, aws),
                "home_win_prob": prob,
                "market_spread": "",
                "edge": "",
                "market_captured_at": "",
                "market_coverage": 0.0,
                "edge_available": False,
                "trap": False,
                "trap_score": 0,
                "trap_flags": "",
                "trap_reasons": "",
                "trap_favorite": "",
            })
        out = DATA / f"predictions_{d[:4]}_{d[4:6]}_{d[6:8]}.csv"
        if out.exists():
            # A live prediction file already exists for this
            # date. Append only the missing games, leaving
            # every existing row byte-for-byte alone: those
            # rows were scored live, and score_predictions.py
            # keeps the latest forecast per game, so adding
            # rows for games it never had cannot replace a
            # live row.
            with open(out, newline="") as f:
                existing = list(csv.DictReader(f))
            existing_keys = {(r.get("date"), r.get("home"),
                              r.get("away")) for r in existing}
            # A game already in the file is skipped, never
            # overwritten. That is usually a live row that was
            # excluded from scoring because its line was
            # captured seconds after tipoff (e.g. South Dakota
            # State at Idaho State, Nov 20, line 25 seconds
            # late). Its forecast already exists live; we do
            # not replace it with a backfilled copy.
            rows = [r for r in rows
                    if (r["date"], r["home"], r["away"])
                    not in existing_keys]
            skipped = len(by_date[d]) - len(rows)
            if skipped:
                print(f"  skipped {skipped} game(s) already in "
                      f"{out.name}")
            if not rows:
                continue
            with open(out, "a", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
                writer.writerows(rows)
            print(f"  appended {len(rows)} games to {out.name} "
                  f"({len(existing)} live rows untouched)")
            continue
        with open(out, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
        print(f"  wrote {out.name}: {len(rows)} games")
    print("Done. Next: python3 score_predictions.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
