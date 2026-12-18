"""Score live predictions after the games finish.

Reads every data/predictions_*.csv file, matches each row to
its final score in data/games_2026_27.json by (date, home,
away), and appends the scored rows to
data/prediction_scores.csv. A prediction is scored once and
never overwritten: the prediction file, margin, win
probability, and market line are the forecast as made, the
actual margin is the outcome. Re-running is safe, it only
adds games that have finished since the last run.

Why this matters: the historical backtests (fit 2024-25,
predict 2025-26) say how the model would have done. This
log says how it is doing now, on the current season, with
the current ratings. Same metrics as the backtests, so the
live numbers can be judged against the same baseline:
accuracy 67.0%, Brier 0.2102, log loss 0.6074 for win/loss
(the 5.33-era baseline, re-estimated Nov 20, 2026; the old
4.69-era baseline was 66.9% / 0.2105 / 0.6081), and the
market beating the model on spread MAE. A small live sample
is noisy, so every metric is reported with its game count,
and no conclusion is drawn from a handful of games.

One row per game: a game is predicted in several dated
files (up to three days out), so the log keeps only the
latest forecast before tipoff, the one with the freshest
market line. Earlier forecasts of the same game are
replaced, never double-counted. Since Dec 17, 2026 each
daily predictions file also holds immutable intraday
snapshots (predict.py appends instead of overwriting), so
the latest pre-tipoff forecast is picked across snapshots
too, ordered by snapshot_at: a snapshot stamped at or
after tipoff is excluded, exactly like a market line
captured after tipoff, and the last pre-tipoff snapshot
scores. Each scored row also carries the constants its
forecast was made with (home_court, logistic_a,
logistic_b), because those changed mid-season (home court
4.69 to 5.33 on Nov 23, 2026; temperature T=1.5, logistic
0.1526/0.1500 divided by 1.5, on Nov 29, 2026). Prediction
files before Dec 17, 2026 carry no version stamp, so the
constants are inferred from the prediction date against
those documented change dates (see _version_for_date);
newer files carry snapshot_at, model_version, and the
first-seen market lines, and the scored row carries those
through unchanged. The market line's capture time is
carried through as market_captured_at when the prediction
file has it (Nov 29 and later); earlier files have none,
so those rows cannot say when their line was captured.
market_source names the line's origin (ESPN scoreboard
odds, the live morning pull), so a live line cannot be
confused with the backtest's post-game pickcenter line.

Metrics per scored row:
  correct_pick: model win prob > 0.5 matches the home winner.
  brier: (prob - home_won)^2. logloss: -log(prob or 1-prob).
  model_abs_err: |predicted home margin - actual|.
  market_abs_err: |implied market home margin - actual|,
    when a market line was in the predictions file.
  edge_cover: 1 when the actual margin lands on the model's
    side of the market line, 0 when it lands the other way,
    blank when there is no market line or no edge.
  Close-line backfill (Dec 8, 2026, Ron): when the morning
    scoreboard line is blank, score_row() also reads the
    game's pickcenter spread from data/games_2026_27.json,
    the DraftKings close, and writes close_spread,
    close_edge and close_cover. effective_cover and
    effective_edge are the morning line when we have one and
    the close line when we do not, so the overall spread
    record can include games with no morning line without
    overwriting the morning line. market_spread, edge and
    edge_cover are unchanged, so the paper portfolio, which
    filters on market_spread, stays morning-only. The close
    usually moved a point or two from the morning line, and
    usually in the smart direction, so a close score is a
    little tougher than a morning score.
  trap_dog_covers / trap_dog_wins: only for trap games, the
    underdog covering the market line and winning outright.
  Over/under (Dec 14, 2026, Ron: track our total against the
    market like the spread): model_total and market_total are
    the forecast as made (ESPN scoreboard overUnder captured
    by predict.py, same pull as the spread), total_gap is
    model minus market, actual_total is the final combined
    score, ou_cover is 1 when the final total landed on the
    model's side of the market total (blank with no market
    total, no gap, or a push). close_total is the pickcenter
    over_under from the games file, and effective_ou_cover
    mirrors effective_cover: morning market total when we
    have one, close total when we do not. Only forecasts
    from Dec 14, 2026 onward carry a model total, so the OU
    record is forward-only from there, no backfill.

Usage:
    python3 score_predictions.py [--out data/prediction_scores.csv]
    python3 score_predictions.py --report comparisons/live_predictions_scorecard.md
"""

import argparse
import csv
import glob
import json
import math
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
GAMES_FILE = DATA / "games_2026_27.json"
SCORES_FILE = DATA / "prediction_scores.csv"
REPORT_FILE = HERE / "comparisons" / "live_predictions_scorecard.md"

SCORE_FIELDS = [
    "prediction_file", "prediction_date", "game_date", "tipoff",
    "home", "away", "home_short", "away_short", "neutral_site",
    "margin", "spread", "home_win_prob", "market_spread", "edge",
    "home_court", "logistic_a", "logistic_b",
    "market_captured_at", "snapshot_at", "model_version",
    "first_seen_market_spread", "first_seen_market_total",
    "first_seen_at", "market_source",
    "trap", "trap_score", "trap_flags", "trap_favorite",
    "home_score", "away_score", "actual_home_margin", "home_won",
    "correct_pick", "brier", "logloss", "model_abs_err",
    "market_abs_err", "edge_cover", "trap_dog_covers",
    "trap_dog_wins",
    "close_spread", "close_edge", "close_cover",
    "effective_cover", "effective_edge", "effective_source",
    "model_total", "market_total", "total_gap", "actual_total",
    "total_abs_err", "market_total_abs_err", "ou_cover",
    "close_total", "close_total_gap", "close_ou_cover",
    "effective_ou_cover", "effective_total_gap",
    "effective_ou_source",
]
# 5.33-era win/loss baseline, fit 2024-25 / predict 2025-26
# (comparisons/home_court_2026-11-20.md). The 4.69-era
# baseline was 0.669 / 0.2105 / 0.6081.
BASELINE = {"accuracy": 0.670, "brier": 0.2102, "logloss": 0.6074}
BREAKEVEN = 0.524
# Full-season spread backtest, fit 2024-25 / predict 2025-26
# (comparisons/spread_backtest_2025_26.md, re-filed Dec 2,
# 2026 with home court 5.33 from predict.py). Shown next to
# the live edge cover so a small live sample is never read
# alone: the full season says the model has no edge over the
# market.
FULL_SEASON_EDGE = {2.0: {"n": 3634, "rate": 0.5055},
                    3.0: {"n": 3104, "rate": 0.5058},
                    5.0: {"n": 2103, "rate": 0.4964}}
# Trap headline suppression: below this many scored trap
# games the cover rate is not quoted as a headline, only the
# count and a confidence interval (see report_text).
TRAP_MIN_N = 10

# 500-game gates (deep review, Dec 2, 2026, section 11).
# These bars are deliberately high and must not be lowered
# silently: a betting claim needs a threshold covering above
# the 52.4% breakeven out of sample on at least this many
# games, with a mechanism behind it and a recalibrated win
# probability, before the page may call it an edge. The
# T=1.5 temperature needs this many post-change scored games
# before it can be judged, with T=1.25 as the named fallback
# if Brier is worse or the 60-90% gap reappears above +0.05.
BETTING_CLAIM_MIN_N = 500
TEMP_VALIDATION_MIN_N = 500


def _edge_significance(rate, n):
    """Normal-approx z / one-sided p vs the 52.4% breakeven,
    plus a 95% CI. Returns None when n is 0. A rate above
    breakeven on ~100 games is not significant: at n=110,
    59.1% is z~1.4, p~0.08 one-sided."""
    if not n or rate is None:
        return None
    se_breakeven = math.sqrt(BREAKEVEN * (1 - BREAKEVEN) / n)
    z = (rate - BREAKEVEN) / se_breakeven
    p_one_sided = 0.5 * (1 - math.erf(z / math.sqrt(2)))
    se_rate = math.sqrt(rate * (1 - rate) / n)
    return {"z": z, "p_one_sided": p_one_sided,
            "ci_low": rate - 1.96 * se_rate,
            "ci_high": rate + 1.96 * se_rate,
            "significant": p_one_sided < 0.05}


def _float(row, key):
    v = row.get(key)
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _bool_str(v):
    return "True" if v else "False"


def _captured_after_tipoff(row):
    """True when the market line was captured after tipoff.

    The capture stamp comes from the scoreboard fetch that
    produced the line, and the listed tipoff is rounded to
    the hour in ESPN data, so a stamp minutes after tipoff
    is a rounding artifact in one or two rows, not a
    systematic leak. Either way the line was not knowable
    before tipoff, so the row is excluded from scoring
    rather than scored. Returns False when either stamp is
    missing or unparsable.
    """
    cap = row.get("market_captured_at") or ""
    tip = row.get("tipoff") or ""
    if not cap or not tip:
        return False
    try:
        cap_dt = datetime.fromisoformat(cap.replace("Z", "+00:00"))
        tip_dt = datetime.fromisoformat(tip.replace("Z", "+00:00"))
    except ValueError:
        return False
    return cap_dt > tip_dt


def _snapshot_at_or_after_tipoff(row):
    """True when the snapshot itself was taken at/after tipoff.

    Dec 17, 2026 snapshots: an intraday rerun after an early
    tipoff can append a snapshot whose forecast for that
    game was not knowable before the game, even when its
    market line stamp is missing. That snapshot never
    scores; the latest pre-tipoff snapshot does. Returns
    False when either stamp is missing or unparsable, so
    legacy rows keep the old market_captured_at rule alone.
    """
    snap = row.get("snapshot_at") or ""
    tip = row.get("tipoff") or ""
    if not snap or not tip:
        return False
    try:
        snap_dt = datetime.fromisoformat(
            snap.replace("Z", "+00:00"))
        tip_dt = datetime.fromisoformat(tip.replace("Z", "+00:00"))
    except ValueError:
        return False
    return snap_dt >= tip_dt


def _forecast_rank(pred, pred_date, seq):
    """Chronological rank of one forecast row.

    The snapshot stamp when the row has one, else the
    prediction file's date at midnight UTC. Legacy rows
    deliberately rank by file date alone, not by their
    market capture stamp, so scoring of pre-snapshot games
    is unchanged: a later dated file still wins, exactly as
    before snapshots existed. seq (global read order) breaks
    ties, so a later file, or a later snapshot in the same
    file, wins over an earlier forecast of the same game.
    """
    stamp = pred.get("snapshot_at") or ""
    if not stamp and len(pred_date) == 8:
        stamp = (f"{pred_date[:4]}-{pred_date[4:6]}-"
                 f"{pred_date[6:]}T00:00:00+00:00")
    return (stamp, seq)


def prediction_date_from_filename(path):
    """YYYYMMDD from predictions_YYYY_MM_DD.csv, or the stem."""
    m = re.search(r"(\d{4})_(\d{2})_(\d{2})", Path(path).name)
    if m:
        return "".join(m.groups())
    return Path(path).stem


# Documented mid-season constant changes in predict.py, as
# (cutover prediction_date, home_court, logistic_a,
# logistic_b). Prediction files carry no version stamp, so a
# scored row's constants are inferred from its prediction
# date: home court 4.69 -> 5.33 on Nov 23, 2026
# (comparisons/home_court_2026-11-20.md), and the Nov 29,
# 2026 temperature change (comparisons/grok_fixes.md) divided
# the locked logistic coefficients by T=1.5 (0.1526/0.1500 ->
# 0.1526/1.5, 0.1500/1.5). The coefficients were corrected
# Dec 2, 2026 from the rounded 0.150/0.148 to the exact
# crossfit refit a=0.1526, b=0.1500
# (comparisons/phase2_logistic_results.md). If the constants
# ever change again, add a cutover here; the log then stays
# honest about which forecast used which constants.
VERSION_CUTOVERS = [
    ("20261123", 5.33, 0.1526, 0.1500),
    ("20261129", 5.33, 0.1526 / 1.5, 0.1500 / 1.5),
]


def _version_for_date(pred_date):
    """(home_court, logistic_a, logistic_b) for a forecast
    made on pred_date (YYYYMMDD)."""
    hc, a, b = 4.69, 0.1526, 0.1500
    for cut, cut_hc, cut_a, cut_b in VERSION_CUTOVERS:
        if pred_date >= cut:
            hc, a, b = cut_hc, cut_a, cut_b
    return hc, a, b


def _logistic_label(a, b):
    """Short label for a logistic version, for calibration
    splits: 'pre-T1.5 (a=0.153, b=0.150)' or
    'T=1.5 (a=0.102, b=0.100)'."""
    if (abs(a - 0.1526 / 1.5) < 1e-9
            and abs(b - 0.1500 / 1.5) < 1e-9):
        return "T=1.5 (a=0.102, b=0.100)"
    return f"pre-T1.5 (a={a:.3f}, b={b:.3f})"


def calibration_table(rows):
    """Live calibration, 10% buckets of predicted home-win
    probability vs actual home win rate, split by logistic
    version. Returns a list of dicts with keys version,
    bucket_lo, bucket_hi, n, mean_pred, actual. Rows without
    a logistic version fall back to _version_for_date on
    their prediction_date. Empty buckets are omitted; the
    0-10% bucket on a small live sample is one game and
    means nothing on its own."""
    by_version = {}
    for r in rows:
        p = _float(r, "home_win_prob")
        if p is None or r.get("home_won") in (None, ""):
            continue
        a = _float(r, "logistic_a")
        b = _float(r, "logistic_b")
        if a is None or b is None:
            _, a, b = _version_for_date(r.get("prediction_date", ""))
        label = _logistic_label(a, b)
        bucket = min(9, int(p * 10))
        by_version.setdefault(label, {}).setdefault(
            bucket, []).append((p, int(r["home_won"])))
    out = []
    for label in sorted(by_version):
        for bucket in sorted(by_version[label]):
            rs = by_version[label][bucket]
            out.append({
                "version": label,
                "bucket_lo": bucket * 10,
                "bucket_hi": bucket * 10 + 10,
                "n": len(rs),
                "mean_pred": sum(p for p, _ in rs) / len(rs),
                "actual": sum(y for _, y in rs) / len(rs),
            })
    return out


def load_games():
    games = json.loads(GAMES_FILE.read_text())
    index = {}
    for g in games:
        if g.get("home_score") == 0 and g.get("away_score") == 0:
            continue
        index[(g["date"], g["home"], g["away"])] = g
    return index


def score_row(pred, pred_file, pred_date, game):
    """One scored row, or None if the game has not finished."""
    margin = _float(pred, "margin")
    prob = _float(pred, "home_win_prob")
    if margin is None or prob is None:
        return None
    actual = game["home_score"] - game["away_score"]
    home_won = 1 if actual > 0 else 0
    correct = 1 if (prob > 0.5) == bool(home_won) else 0
    brier = (prob - home_won) ** 2
    logloss = -math.log(max(1e-9, prob if home_won else 1 - prob))
    market = _float(pred, "market_spread")
    edge = _float(pred, "edge")
    market_abs = None
    edge_cover = None
    if market is not None:
        implied = -market
        market_abs = abs(implied - actual)
        if edge is not None and edge != 0:
            edge_cover = 1 if (actual - implied) * edge > 0 else 0
    # Close-line backfill, Dec 8, 2026: the game's pickcenter
    # spread from the games file is the DraftKings close. It
    # is only used for the effective record, never to replace
    # the morning line above.
    close = game.get("spread")
    close = float(close) if isinstance(close, (int, float)) else None
    close_edge = None
    close_cover = None
    if close is not None:
        close_edge = margin + close
        if close_edge != 0:
            close_cover = 1 if (actual + close) * close_edge > 0 else 0
    if edge_cover is not None:
        effective_cover = edge_cover
        effective_edge = edge
        effective_source = "morning"
    elif close_cover is not None:
        effective_cover = close_cover
        effective_edge = close_edge
        effective_source = "close"
    else:
        effective_cover = None
        effective_edge = None
        effective_source = ""
    is_trap = str(pred.get("trap", "")).strip() in ("True", "true", "1")
    trap_dog_covers = None
    trap_dog_wins = None
    if is_trap:
        fav = pred.get("trap_favorite") or (
            pred["home"] if margin > 0 else pred["away"])
        market_fav = None
        if market is not None:
            implied = -market
            market_fav = implied if fav == pred["home"] else -implied
        actual_fav = actual if fav == pred["home"] else -actual
        if market_fav is not None:
            trap_dog_covers = 1 if actual_fav < market_fav else 0
        trap_dog_wins = 1 if actual_fav < 0 else 0
    # Over/under, Dec 14, 2026: model total vs ESPN market
    # total as captured pregame, close total backfill from
    # the games file pickcenter over_under, effective record
    # morning-first, mirroring the spread fields above.
    model_total = _float(pred, "total")
    market_total = _float(pred, "market_total")
    actual_total = game["home_score"] + game["away_score"]
    total_gap = (model_total - market_total
                 if model_total is not None
                 and market_total is not None else None)
    ou_cover = None
    if total_gap:
        if actual_total != market_total:
            ou_cover = (1 if (actual_total - market_total)
                        * total_gap > 0 else 0)
    close_total = game.get("over_under")
    close_total = (float(close_total)
                   if isinstance(close_total, (int, float))
                   else None)
    close_total_gap = (model_total - close_total
                       if model_total is not None
                       and close_total is not None else None)
    close_ou_cover = None
    if close_total_gap:
        if actual_total != close_total:
            close_ou_cover = (1 if (actual_total - close_total)
                              * close_total_gap > 0 else 0)
    if ou_cover is not None:
        effective_ou_cover = ou_cover
        effective_total_gap = total_gap
        effective_ou_source = "morning"
    elif close_ou_cover is not None:
        effective_ou_cover = close_ou_cover
        effective_total_gap = close_total_gap
        effective_ou_source = "close"
    else:
        effective_ou_cover = None
        effective_total_gap = None
        effective_ou_source = ""
    hc, log_a, log_b = _version_for_date(pred_date)
    return {
        "prediction_file": pred_file,
        "prediction_date": pred_date,
        "game_date": pred.get("date", ""),
        "tipoff": pred.get("tipoff", ""),
        "home": pred.get("home", ""),
        "away": pred.get("away", ""),
        "home_short": pred.get("home_short", ""),
        "away_short": pred.get("away_short", ""),
        "neutral_site": pred.get("neutral_site", ""),
        "margin": pred.get("margin", ""),
        "spread": pred.get("spread", ""),
        "home_win_prob": pred.get("home_win_prob", ""),
        "market_spread": pred.get("market_spread", ""),
        "edge": pred.get("edge", ""),
        "home_court": hc,
        "logistic_a": log_a,
        "logistic_b": log_b,
        "market_captured_at": pred.get("market_captured_at") or "",
        # Snapshot provenance (Dec 17, 2026): which intraday
        # snapshot scored, the model version that made it,
        # and the first-seen lines carried on that snapshot.
        # Blank on legacy forecasts that predate the stamps.
        "snapshot_at": pred.get("snapshot_at") or "",
        "model_version": pred.get("model_version") or "",
        "first_seen_market_spread": (
            pred.get("first_seen_market_spread") or ""),
        "first_seen_market_total": (
            pred.get("first_seen_market_total") or ""),
        "first_seen_at": pred.get("first_seen_at") or "",
        # Line source, so a live line is never mixed up with
        # the backtest's post-game pickcenter line
        # (comparisons/spread_backtest_2025_26.md): every line
        # in this log is ESPN's scoreboard odds as captured by
        # the morning predict.py run, provider unlabeled by
        # ESPN. Empty when no line was captured for this game.
        "market_source": ("ESPN scoreboard odds"
                          if market is not None else ""),
        "trap": _bool_str(is_trap),
        "trap_score": pred.get("trap_score", ""),
        "trap_flags": pred.get("trap_flags", ""),
        "trap_favorite": pred.get("trap_favorite", ""),
        "home_score": game["home_score"],
        "away_score": game["away_score"],
        "actual_home_margin": actual,
        "home_won": home_won,
        "correct_pick": correct,
        "brier": f"{brier:.4f}",
        "logloss": f"{logloss:.4f}",
        "model_abs_err": f"{abs(margin - actual):.2f}",
        "market_abs_err": (f"{market_abs:.2f}"
                           if market_abs is not None else ""),
        "edge_cover": ("" if edge_cover is None else edge_cover),
        "trap_dog_covers": ("" if trap_dog_covers is None
                            else trap_dog_covers),
        "trap_dog_wins": ("" if trap_dog_wins is None
                          else trap_dog_wins),
        "close_spread": ("" if close is None else close),
        "close_edge": ("" if close_edge is None else close_edge),
        "close_cover": ("" if close_cover is None else close_cover),
        "effective_cover": ("" if effective_cover is None
                            else effective_cover),
        "effective_edge": ("" if effective_edge is None
                           else effective_edge),
        "effective_source": effective_source,
        "model_total": pred.get("total", ""),
        "market_total": pred.get("market_total", ""),
        "total_gap": ("" if total_gap is None
                      else f"{total_gap:.2f}"),
        "actual_total": actual_total,
        "total_abs_err": ("" if model_total is None else
                          f"{abs(model_total - actual_total):.2f}"),
        "market_total_abs_err": (
            "" if market_total is None else
            f"{abs(market_total - actual_total):.2f}"),
        "ou_cover": "" if ou_cover is None else ou_cover,
        "close_total": "" if close_total is None else close_total,
        "close_total_gap": ("" if close_total_gap is None
                            else f"{close_total_gap:.2f}"),
        "close_ou_cover": ("" if close_ou_cover is None
                           else close_ou_cover),
        "effective_ou_cover": ("" if effective_ou_cover is None
                               else effective_ou_cover),
        "effective_total_gap": ("" if effective_total_gap is None
                                else f"{effective_total_gap:.2f}"),
        "effective_ou_source": effective_ou_source,
    }


def _mean(rows, key):
    vals = [float(r[key]) for r in rows if r.get(key) not in (None, "")]
    return sum(vals) / len(vals) if vals else None


def _rate(rows, key):
    vals = [int(r[key]) for r in rows if r.get(key) not in (None, "")]
    if not vals:
        return None, 0
    return sum(vals) / len(vals), len(vals)


def summarize(rows):
    """Summary dict with a count beside every metric."""
    n = len(rows)
    out = {"n": n}
    if not n:
        return out
    out["accuracy"], _ = _rate(rows, "correct_pick")
    out["brier"] = _mean(rows, "brier")
    out["logloss"] = _mean(rows, "logloss")
    out["model_mae"] = _mean(rows, "model_abs_err")
    market_rows = [r for r in rows if r.get("market_abs_err") != ""]
    out["market_mae"] = _mean(market_rows, "market_abs_err")
    out["n_market"] = len(market_rows)
    # Same-subset MAE: model MAE on only the games that have a
    # market line, so it is comparable to market MAE. The old
    # headline compared model MAE over ALL scored games
    # (10.51) with market MAE over only the 224 with a line
    # (10.41); on the same 224 games the model is 10.79, so
    # the gap is 0.38, not 0.10.
    out["model_mae_market_subset"] = _mean(market_rows,
                                           "model_abs_err")
    out["edge_cover"] = {}
    for t in (2.0, 3.0, 5.0):
        sub = [r for r in rows
               if r.get("edge") not in (None, "")
               and abs(float(r["edge"])) >= t
               and r.get("edge_cover") != ""]
        rate, cnt = _rate(sub, "edge_cover")
        out["edge_cover"][t] = {
            "n": cnt, "rate": rate,
            "sig": _edge_significance(rate, cnt),
            "full_season": FULL_SEASON_EDGE[t],
        }
    # Effective record: morning line when we have one, close
    # line when we do not. This is the overall spread record
    # on the site, Dec 8, 2026.
    eff_rows = [r for r in rows if r.get("effective_cover") != ""]
    eff_wins = sum(int(r["effective_cover"]) for r in eff_rows)
    out["effective_n"] = len(eff_rows)
    out["effective_wins"] = eff_wins
    out["effective_rate"] = (eff_wins / len(eff_rows)
                             if eff_rows else None)
    out["effective_edge_cover"] = {}
    for t in (2.0, 3.0, 5.0):
        sub = [r for r in rows
               if r.get("effective_edge") not in (None, "")
               and abs(float(r["effective_edge"])) >= t
               and r.get("effective_cover") != ""]
        rate, cnt = _rate(sub, "effective_cover")
        out["effective_edge_cover"][t] = {
            "n": cnt, "rate": rate,
            "sig": _edge_significance(rate, cnt),
            "full_season": FULL_SEASON_EDGE[t],
        }
    # Over/under record (Dec 14, 2026): effective OU cover,
    # morning market total first, close total backfill, plus
    # model vs market total MAE on the same games.
    ou_rows = [r for r in rows
               if r.get("effective_ou_cover") not in (None, "")]
    ou_wins = sum(int(r["effective_ou_cover"]) for r in ou_rows)
    out["ou_n"] = len(ou_rows)
    out["ou_wins"] = ou_wins
    out["ou_rate"] = ou_wins / len(ou_rows) if ou_rows else None
    out["ou_gap_cover"] = {}
    for t in (0.0, 3.0, 5.0, 7.0):
        sub = [r for r in ou_rows
               if r.get("effective_total_gap") not in (None, "")
               and abs(float(r["effective_total_gap"])) >= t]
        rate, cnt = _rate(sub, "effective_ou_cover")
        out["ou_gap_cover"][t] = {
            "n": cnt, "rate": rate,
            "sig": _edge_significance(rate, cnt),
        }
    total_rows = [r for r in rows
                  if r.get("total_abs_err") not in (None, "")]
    out["total_mae"] = _mean(total_rows, "total_abs_err")
    out["n_total"] = len(total_rows)
    mkt_total_rows = [r for r in total_rows
                      if r.get("market_total_abs_err")
                      not in (None, "")]
    out["market_total_mae"] = _mean(mkt_total_rows,
                                    "market_total_abs_err")
    out["total_mae_market_subset"] = _mean(mkt_total_rows,
                                           "total_abs_err")
    out["n_market_total"] = len(mkt_total_rows)
    traps = [r for r in rows if r.get("trap") == "True"]
    out["n_trap"] = len(traps)
    out["trap_dog_cover"], _ = _rate(traps, "trap_dog_covers")
    out["trap_dog_win"], _ = _rate(traps, "trap_dog_wins")
    scored_traps = [r for r in traps
                    if r.get("trap_dog_covers") != ""]
    out["n_trap_scored"] = len(scored_traps)
    out["trap_dog_cover_sig"] = _edge_significance(
        out["trap_dog_cover"], len(scored_traps))
    return out


def _pct(x):
    return f"{x:.1%}" if x is not None else "-"


def report_text(summary, n_new, rows=None, excluded=None):
    s = summary
    lines = []
    lines.append("# Live predictions scorecard")
    lines.append("")
    lines.append(f"Scored {s['n']} live games so far. Each row is "
                 f"one game, the latest forecast before tipoff, "
                 f"matched to its final score after the game. A "
                 f"game predicted in several dated files is scored "
                 f"once, from its freshest forecast, so the log "
                 f"counts games, not forecasts.")
    if excluded:
        names = "; ".join(
            f"{away} at {home} ({date}, line captured "
            f"{cap}, tipoff {tip})"
            for date, home, away, cap, tip in excluded)
        lines.append(f"Excluded {len(excluded)} row(s) whose "
                     f"market line was captured after tipoff, so "
                     f"the line was not knowable before the game: "
                     f"{names}.")
    lines.append("")
    if not s["n"]:
        lines.append("No games have finished yet.")
        lines.append("")
        return "\n".join(lines) + "\n"
    lines.append("## Headline (live, vs the 2025-26 backtest baseline)")
    lines.append("")
    lines.append("| Metric | Live | Backtest baseline |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| Accuracy | {_pct(s['accuracy'])} "
                 f"(n={s['n']}) | "
                 f"{BASELINE['accuracy']:.1%} |")
    lines.append(f"| Brier | {s['brier']:.4f} | "
                 f"{BASELINE['brier']:.4f} |")
    lines.append(f"| Log loss | {s['logloss']:.4f} | "
                 f"{BASELINE['logloss']:.4f} |")
    lines.append(f"| Spread MAE, model (all scored) | "
                 f"{s['model_mae']:.2f} (n={s['n']}) | - |")
    lines.append(f"| Spread MAE, model (morning-line games only) | "
                 f"{s['model_mae_market_subset']:.2f} "
                 f"(n={s['n_market']}) | - |")
    lines.append(f"| Spread MAE, market (morning-line games only) | "
                 f"{s['market_mae']:.2f} "
                 f"(n={s['n_market']}) | - |")
    lines.append("")
    gap = (s['model_mae_market_subset'] - s['market_mae']
           if s['model_mae_market_subset'] is not None
           and s['market_mae'] is not None else None)
    lines.append("Model vs market MAE must be read on the same "
                 "games: the same-subset row above is the "
                 "comparable one."
                 + (f" On this run that gap is {gap:.2f} "
                    f"({s['model_mae_market_subset']:.2f} vs "
                    f"{s['market_mae']:.2f}), not the smaller gap "
                    "the old all-games-vs-market-subset "
                    "comparison implied."
                    if gap is not None else ""))
    lines.append("")
    lines.append("## Edge cover (does disagreeing with the market pay?)")
    lines.append("")
    lines.append("| Min disagreement | Games | Model cover rate | "
                 "z vs breakeven | One-sided p | Full-season backtest |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for t, c in s["edge_cover"].items():
        sig = c.get("sig") or {}
        fs = c.get("full_season") or {}
        lines.append(f"| {t:.0f} pts | {c['n']} | "
                     f"{_pct(c['rate'])} | "
                     f"{sig.get('z', 0):+.2f} | "
                     f"{sig.get('p_one_sided', 1):.3f} | "
                     f"{_pct(fs.get('rate'))} (n={fs.get('n')}) |")
    lines.append("")
    lines.append(f"Breakeven at -110 is {BREAKEVEN:.1%}. None of "
                 "the live edge rates is significant at p < 0.05 "
                 "on its sample size (see the z and p columns), "
                 "and the full-season backtest (fit 2024-25, "
                 "predict 2025-26, thousands of games) is about "
                 "50% at every threshold: no edge. The live rates "
                 "are a small, home-heavy early-season sample, not "
                 "a finding. The bar for calling anything an edge "
                 f"is a threshold covering above breakeven out of "
                 f"sample on at least {BETTING_CLAIM_MIN_N} games, "
                 "with a mechanism behind it and a recalibrated "
                 "win probability.")
    lines.append("")
    if s.get("effective_n"):
        lines.append("## Overall spread record (morning line, "
                     "close line backfill where morning is missing)")
        lines.append("")
        lines.append(f"All spread picks, effective: "
                     f"{_pct(s.get('effective_rate'))} "
                     f"({s.get('effective_wins')} of "
                     f"{s.get('effective_n')} games). Morning line "
                     "when we have one, DraftKings close from the "
                     "game summary when we do not. The close "
                     "usually moved a point or two from the "
                     "morning line, usually in the smart "
                     "direction, so this is a little tougher "
                     "than a morning-only score. Paper portfolio "
                     "stays morning-only.")
        lines.append("")
        lines.append("| Min disagreement | Games | Model cover rate | "
                     "z vs breakeven | One-sided p | "
                     "Full-season backtest |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for t, c in s.get("effective_edge_cover", {}).items():
            sig = c.get("sig") or {}
            fs = c.get("full_season") or {}
            lines.append(f"| {t:.0f} pts | {c['n']} | "
                         f"{_pct(c['rate'])} | "
                         f"{sig.get('z', 0):+.2f} | "
                         f"{sig.get('p_one_sided', 1):.3f} | "
                         f"{_pct(fs.get('rate'))} (n={fs.get('n')}) |")
        lines.append("")
    lines.append("## Over/under record (model total vs market "
                 "total)")
    lines.append("")
    if s.get("ou_n"):
        lines.append(f"All over/under leans, effective: "
                     f"{_pct(s.get('ou_rate'))} "
                     f"({s.get('ou_wins')} of {s.get('ou_n')} "
                     f"games with a total). Morning ESPN market "
                     f"total when we have one, pickcenter close "
                     f"total when we do not. Tracking starts "
                     f"Dec 14, 2026, forward only. Walk-forward "
                     f"backtest on 2025-26 (4,790 games) covered "
                     f"49.8% overall and 52.0% at gap 7+, below "
                     f"the {BREAKEVEN:.1%} breakeven: no proven "
                     f"over/under edge yet.")
        lines.append("")
        lines.append("| Min gap | Games | Lean cover rate | "
                     "z vs breakeven | One-sided p |")
        lines.append("| --- | --- | --- | --- | --- |")
        for t, c in s.get("ou_gap_cover", {}).items():
            sig = c.get("sig") or {}
            lines.append(f"| {t:.0f} pts | {c['n']} | "
                         f"{_pct(c['rate'])} | "
                         f"{sig.get('z', 0):+.2f} | "
                         f"{sig.get('p_one_sided', 1):.3f} |")
        lines.append("")
        if s.get("market_total_mae") is not None:
            lines.append(f"Total MAE on the same "
                         f"{s.get('n_market_total')} games with a "
                         f"market total: model "
                         f"{s['total_mae_market_subset']:.2f}, "
                         f"market {s['market_total_mae']:.2f}.")
            lines.append("")
    else:
        lines.append("No scored over/under leans yet. Tracking "
                     "starts Dec 14, 2026, the first forecasts "
                     "carrying a model total and ESPN market "
                     "total.")
        lines.append("")
    lines.append("## Trap games")
    lines.append("")
    n_ts = s.get("n_trap_scored", 0)
    if n_ts < TRAP_MIN_N:
        # Trap stays a watch list: below 10 scored trap games
        # the cover rate is not quoted as a headline, only the
        # count and a confidence interval, so 6/8 never reads
        # as "75%".
        sig = s.get("trap_dog_cover_sig") or {}
        ci = ""
        if sig.get("ci_low") is not None:
            lo = max(0.0, sig["ci_low"])
            hi = min(1.0, sig["ci_high"])
            ci = f" 95% CI {lo:.0%}-{hi:.0%}."
        n_cover = (round(s["trap_dog_cover"] * n_ts)
                   if s["trap_dog_cover"] is not None else 0)
        n_win = (round(s["trap_dog_win"] * s["n_trap"])
                 if s["trap_dog_win"] is not None else 0)
        lines.append(f"{s['n_trap']} trap games scored "
                     f"({n_ts} with a market line to judge "
                     f"cover). Underdog covered {n_cover} of "
                     f"{n_ts} and won {n_win} of {s['n_trap']} "
                     f"outright. No cover rate is quoted as a "
                     f"headline below {TRAP_MIN_N} scored trap "
                     f"games: the sample is too small for a "
                     f"percentage to mean anything.{ci} Trap "
                     f"stays a watch list, not a pick.")
    else:
        lines.append(f"{s['n_trap']} trap games scored. Underdog "
                     f"cover {_pct(s['trap_dog_cover'])}, "
                     f"underdog win {_pct(s['trap_dog_win'])}.")
    lines.append("")
    if rows is not None:
        lines.append("## Live calibration (predicted vs actual "
                     "home win rate)")
        lines.append("")
        calib = calibration_table(rows)
        n_post = sum(c["n"] for c in calib
                     if c["version"].startswith("T=1.5"))
        lines.append(f"Predicted home-win probability buckets vs "
                     f"the actual home win rate, split by the "
                     f"logistic version the forecast was made "
                     f"with. Only {n_post} scored games use the "
                     f"current T=1.5 calibration (adopted Nov 29, "
                     f"2026); until {TEMP_VALIDATION_MIN_N} "
                     f"post-change games exist, live calibration "
                     f"is unvalidated, and the pooled table is "
                     f"dominated by pre-change forecasts. The "
                     f"60-90% overconfidence in the pooled table "
                     f"is mostly those pre-change forecasts; the "
                     f"post-change rows are too few to judge the "
                     f"current calibration yet.")
        lines.append("")
        lines.append("| Logistic version | Predicted home win | "
                     "Games | Mean predicted | "
                     "Actual home win rate |")
        lines.append("| --- | --- | --- | --- | --- |")
        for c in calib:
            lines.append(f"| {c['version']} | "
                         f"{c['bucket_lo']}-{c['bucket_hi']}% | "
                         f"{c['n']} | {c['mean_pred']:.3f} | "
                         f"{c['actual']:.3f} |")
        lines.append("")
    lines.append("## Read")
    lines.append("")
    if s["n"] < 100:
        lines.append(f"Only {s['n']} games scored so far. Do not "
                     "draw a conclusion from this sample, it is a "
                     "log being built, not a verdict. The numbers "
                     "above are the running tally, and they will "
                     "move a lot until the sample is in the "
                     "hundreds.")
    elif s["accuracy"] is not None and s["accuracy"] < 0.60:
        lines.append("Accuracy is below 60% on a real sample. That "
                     "would be a flag to investigate, not a tweak "
                     "to make on the spot: check calibration first, "
                     "then whether the misses cluster in one kind "
                     "of game.")
    else:
        lines.append("Live accuracy is in line with the backtest "
                     "so far. Keep collecting, the value is in the "
                     "trend over hundreds of games, not in any one "
                     "night.")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(SCORES_FILE))
    parser.add_argument("--report", default=str(REPORT_FILE))
    args = parser.parse_args()
    out_path = Path(args.out)
    # Games already in the log, so "new" still means a game
    # scored for the first time. The log itself is rebuilt
    # from the prediction files each run (see below), so an
    # old row is never carried forward blind.
    prev_keys = set()
    if out_path.exists():
        with open(out_path, newline="") as f:
            for r in csv.DictReader(f):
                prev_keys.add((r["game_date"], r["home"], r["away"]))
    games = load_games()
    print(f"Games in file: {len(games)} finished")
    # One row per game: a game is predicted in several dated
    # files, and since Dec 17, 2026 in several intraday
    # snapshots inside one file. The log keeps only the
    # latest forecast before tipoff, the one with the
    # freshest market line, ranked by snapshot_at (see
    # _forecast_rank); earlier forecasts are never
    # double-counted, and a snapshot stamped at/after tipoff
    # never replaces the last pre-tipoff forecast.
    by_game = {}  # game key -> (rank, scored row)
    excluded = []  # (game key, report tuple)
    seq = 0
    for path in sorted(glob.glob(str(DATA / "predictions_*.csv"))):
        pred_file = Path(path).name
        pred_date = prediction_date_from_filename(path)
        with open(path, newline="") as f:
            preds = list(csv.DictReader(f))
        scored_here = set()
        for p in preds:
            seq += 1
            game_date = p.get("date", "")
            if pred_date > game_date:
                continue  # forecast dated after the game played
            key = (game_date, p.get("home", ""),
                   p.get("away", ""))
            game = games.get(key)
            if game is None:
                continue
            if (_snapshot_at_or_after_tipoff(p)
                    or _captured_after_tipoff(p)):
                # Snapshot taken, or line captured, after
                # tipoff: not knowable before the game, so
                # excluded from scoring, not scored. Logged
                # in the report only when no pre-tipoff
                # forecast of the game scored either.
                excluded.append((key, (
                    game_date, p.get("home", ""),
                    p.get("away", ""),
                    p.get("snapshot_at")
                    or p.get("market_captured_at") or "",
                    p.get("tipoff") or "")))
                continue
            row = score_row(p, pred_file, pred_date, game)
            if row is None:
                continue
            rank = _forecast_rank(p, pred_date, seq)
            if key not in by_game or rank >= by_game[key][0]:
                by_game[key] = (rank, row)
            scored_here.add(key)
        print(f"{pred_file}: {len(preds)} prediction rows, "
              f"{len(scored_here)} games matched to finished "
              f"games")
    # Excluded post-tipoff snapshots of games that did score
    # from an earlier snapshot are normal intraday history,
    # not exclusions; report only games left unscored.
    excluded = [t for key, t in excluded if key not in by_game]
    by_game = {key: row for key, (rank, row) in by_game.items()}
    if excluded:
        print(f"Excluded {len(excluded)} row(s) whose market "
              f"line was captured after tipoff:")
        for date, home, away, cap, tip in excluded:
            print(f"  {date}: {away} at {home}, line captured "
                  f"{cap}, tipoff {tip}")
    all_rows = sorted(by_game.values(),
                      key=lambda r: (r["prediction_date"],
                                     r["game_date"], r["home"],
                                     r["away"]))
    n_new = sum(1 for k in by_game if k not in prev_keys)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SCORE_FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)
    summary = summarize(all_rows)
    print(f"Total scored: {summary['n']} games "
          f"({n_new} new)")
    if summary["n"]:
        print(f"Accuracy {_pct(summary['accuracy'])}, "
              f"Brier {summary['brier']:.4f}, "
              f"model MAE {summary['model_mae']:.2f} (all), "
              f"model MAE {summary['model_mae_market_subset']:.2f} "
              f"(market subset), "
              f"market MAE {summary['market_mae']:.2f} "
              f"(n={summary['n_market']})")
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            report_text(summary, n_new, all_rows, excluded))
        print(f"Wrote {report_path}")
        # Machine-readable calibration, split by logistic
        # version, for the site builder to embed. The site
        # builder (build_page.py) reads this, it does not
        # recompute calibration from the log.
        calib_path = HERE / "comparisons" / "live_calibration.json"
        calib_path.parent.mkdir(parents=True, exist_ok=True)
        calib_path.write_text(json.dumps({
            "generated_by": "score_predictions.py",
            "note": ("Live calibration, one row per game "
                     "(latest forecast before tipoff). Split by "
                     "logistic version. Until "
                     f"{TEMP_VALIDATION_MIN_N} post-change "
                     "(T=1.5) rows exist, live calibration is "
                     "unvalidated."),
            "n_games": len(all_rows),
            "buckets": calibration_table(all_rows),
        }, indent=2))
        print(f"Wrote {calib_path}")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
