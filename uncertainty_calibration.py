"""Batch B research: Net uncertainty and analytic cover/total probabilities.

Research only, Dec 17, 2026. Nothing here is wired into the live
site, predict.py, or the solver. No Monte Carlo, no betting grade.

Two questions:

1. How uncertain is a team's Net early in the season, and can an
   honest range be shown next to it?
2. Can the model edge (spread) and total gap be turned into a
   cover / over probability with a normal CDF that is calibrated
   out of sample?

Method, uncertainty:
  A ridge-equivalent covariance approximation for Net. Each game
  is one observation of margin per 100 possessions,
  y = Net_home - Net_away + home_court, weighted by poss/100,
  with a Gaussian prior Net ~ N(prior_net, tau^2). The posterior
  covariance is sigma^2 * (X'WX + lambda I)^-1 with
  lambda = sigma^2 / tau^2, sigma estimated from that snapshot's
  residuals, tau fixed at 7.0 Net points. The diagonal gives a
  per-team standard error that moves with games played,
  possessions, and schedule connectivity (the Laplacian inverse
  is larger for teams tied to the rest of the league only through
  weakly connected opponents).

  That SE is uncertainty about true strength. It is NOT the
  expected move to the end-of-season rating, because the end
  rating shares the early games and the same prior. So the script
  also builds an empirical "landing" SD: the SD of
  (snapshot Net - end-of-season Net) by games-played bucket,
  scaled per team by SE_i / mean SE in the bucket, fitted on one
  season and tested on the other, both directions. End-of-season
  Net is not truth; it is the same estimator with more games, so
  landing coverage answers "where will this number end up", not
  "where is true strength".

Method, probabilities:
  Weekly walk-forward predictions for 2024-25 and 2025-26:
  ratings solved from games strictly before each snapshot date
  (prior from the previous season, regressed 0.85, flat weight
  450 possessions, close to the live noshrinkw600 mean weight of
  about 462), predicting the next 7 days. No game is predicted
  from ratings that saw it.

  Naive analytic probability: actual margin ~ N(pred, sigma_m^2)
  and actual total ~ N(pred_total, sigma_t^2), so
  P(home covers) = Phi(edge / sigma_m) and
  P(over) = Phi(gap / sigma_t), with sigma fitted on a training
  set and scored held out.

  Shrunk diagnostic: regress (actual - market) on edge/gap in the
  training set, actual - market = alpha + beta * edge + noise,
  then P = Phi((alpha + beta * edge) / sigma_noise). This asks
  what slope the data actually supports. It is a diagnostic, not
  a proposed display, especially if beta comes out negative.

  Data limit, stated plainly: market lines exist only for
  2025-26 in the games files (2024-25 has none). So cover/over
  events cannot be tested in both cross-season directions.
  Instead: sigma fitted on 2024-25 walk-forward residuals is
  tested on 2025-26 cover/over events, and within 2025-26 the
  chronological halves are fitted and tested in both directions
  (the reverse direction is a stability check, not a forward
  test). Residual SD transfer is tested both cross-season
  directions, since that needs no market line.

Pre-stated bar for display: held-out Brier below 0.25 (the
market-implied 50% forecast) AND every calibration bucket with
n >= 100 within about 5 points of its mean predicted probability.

Usage:
    python3 uncertainty_calibration.py
    python3 uncertainty_calibration.py --out comparisons/uncertainty_probabilities_2026-12-17.md
"""

import argparse
import csv
import math
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from backtest import load_games, played_d1  # noqa: E402
from predict import HOME_COURT  # noqa: E402
from solver import possessions, solve  # noqa: E402

PRIOR_WEIGHT = 450.0
TAU = 7.0
Z = {50: 0.6744897501960817, 80: 1.2815515655446004,
     95: 1.959963984540054}
SEASONS = [
    ("2024-25", "2023_24",
     ["20241201", "20241215", "20250105", "20250126", "20250216"]),
    ("2025-26", "2024_25",
     ["20251201", "20251215", "20260105", "20260126", "20260216"]),
]
GP_BUCKETS = ["<=6", "7-9", "10-12", "13-16", "17-21", "22+"]


# ---------- small numeric helpers (also unit tested) ----------

def normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def cover_prob(edge, sigma):
    """P(home covers) if actual margin ~ N(pred, sigma^2).

    edge is pred margin minus market implied margin, in points.
    """
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    return normal_cdf(edge / sigma)


def brier(probs, outcomes):
    return statistics.mean((p - y) ** 2 for p, y in zip(probs, outcomes))


def log_loss(probs, outcomes):
    eps = 1e-12
    return statistics.mean(
        -math.log(min(1 - eps, max(eps, p if y else 1 - p)))
        for p, y in zip(probs, outcomes))


def calibration_buckets(probs, outcomes, edges=(0.0, 0.35, 0.40, 0.45,
                                                0.50, 0.55, 0.60,
                                                0.65, 1.0)):
    out = []
    for lo, hi in zip(edges, edges[1:]):
        rows = [(p, y) for p, y in zip(probs, outcomes)
                if lo <= p < hi or (hi == 1.0 and p == 1.0)]
        if not rows:
            continue
        out.append({
            "lo": lo, "hi": hi, "n": len(rows),
            "mean_pred": statistics.mean(p for p, _ in rows),
            "actual": statistics.mean(y for _, y in rows),
        })
    return out


def passes_bar(score_brier, buckets, min_n=100, tol=0.05):
    """Pre-stated display bar: Brier beats 0.25 and calibration
    buckets with n >= min_n are within tol of mean predicted."""
    if score_brier >= 0.25:
        return False
    return all(abs(b["actual"] - b["mean_pred"]) <= tol
               for b in buckets if b["n"] >= min_n)


def gp_bucket(gp):
    if gp <= 6:
        return "<=6"
    if gp <= 9:
        return "7-9"
    if gp <= 12:
        return "10-12"
    if gp <= 16:
        return "13-16"
    if gp <= 21:
        return "17-21"
    return "22+"


def coverage(diffs, sds, level):
    z = Z[level]
    return statistics.mean(
        1.0 if abs(d) <= z * s else 0.0 for d, s in zip(diffs, sds))


def ols(xs, ys):
    """(alpha, beta, residual_sd) for y = alpha + beta * x."""
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    beta = (sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
            if sxx else 0.0)
    alpha = my - beta * mx
    resid = [y - (alpha + beta * x) for x, y in zip(xs, ys)]
    return alpha, beta, statistics.pstdev(resid)


def corr(xs, ys):
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if not sxx or not syy:
        return 0.0
    return (sum((x - mx) * (y - my) for x, y in zip(xs, ys))
            / math.sqrt(sxx * syy))


def build_prior(last_ratings, league_o, league_t, weight=PRIOR_WEIGHT):
    """Noshrink-style prior: own last rating regressed 0.85 toward
    league (tempo 0.70), flat weight. The live prior scales the
    weight by informed share; that share is not available
    point-in-time for past seasons, so a flat weight near the live
    mean is used and stated as an approximation."""
    prior = {}
    for team, r in last_ratings.items():
        prior[team] = {
            "prior_o": league_o + 0.85 * (r["adj_o"] - league_o),
            "prior_d": league_o + 0.85 * (r["adj_d"] - league_o),
            "prior_t": league_t + 0.70 * (r["adj_t"] - league_t),
            "prior_weight": weight,
        }
    return prior


def prior_from_csv(prev_season_file):
    path = DATA / f"ratings_{prev_season_file}.csv"
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    last = {r["team"]: {"adj_o": float(r["adj_o"]),
                        "adj_d": float(r["adj_d"]),
                        "adj_t": float(r["adj_t"])} for r in rows}
    league_o = statistics.mean(r["adj_o"] for r in last.values())
    league_t = statistics.mean(r["adj_t"] for r in last.values())
    return build_prior(last, league_o, league_t), league_o, league_t


# ---------- ridge covariance for Net ----------

def _chol_diag_inverse(a):
    """Diagonal of A^-1 for symmetric positive definite A, via
    Cholesky. Stdlib only, matching the rest of the repo."""
    n = len(a)
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        li, ai = lower[i], a[i]
        for j in range(i + 1):
            s = ai[j] - sum(li[k] * lower[j][k] for k in range(j))
            if i == j:
                li[j] = math.sqrt(max(s, 1e-12))
            else:
                li[j] = s / lower[j][j]
    inv = [[0.0] * n for _ in range(n)]
    for i in range(n):
        inv[i][i] = 1.0 / lower[i][i]
        for j in range(i):
            inv[i][j] = (-sum(lower[i][k] * inv[k][j]
                              for k in range(j, i)) / lower[i][i])
    return [sum(inv[k][i] ** 2 for k in range(i, n)) for i in range(n)]


def net_ridge_se(games, teams, sigma, tau=TAU):
    """Per-team posterior SE for Net under the ridge approximation.

    games: played D1 games up to the snapshot. teams: every team
    to report (teams with no games get SE = tau, the prior SD).
    sigma: margin-per-100 residual SD. One extra column absorbs
    home court so it does not inflate team uncertainty.
    """
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    lam = sigma ** 2 / tau ** 2
    a = [[0.0] * (n + 1) for _ in range(n + 1)]
    for i in range(n):
        a[i][i] += lam
    a[n][n] += 1e-6
    for g in games:
        if g["home"] not in idx or g["away"] not in idx:
            continue
        poss = (possessions(g["home_stats"])
                + possessions(g["away_stats"])) / 2.0
        if poss <= 0:
            continue
        w = poss / 100.0
        cols = [(idx[g["home"]], 1.0), (idx[g["away"]], -1.0)]
        if not g.get("neutral_site"):
            cols.append((n, 1.0))
        for i, ci in cols:
            row = a[i]
            for j, cj in cols:
                row[j] += w * ci * cj
    diag = _chol_diag_inverse(a)
    return {t: sigma * math.sqrt(max(diag[idx[t]], 0.0)) for t in teams}


def landing_sd(row, base):
    """Empirical end-of-season landing SD for one snapshot row.

    base maps GP bucket -> (bucket landing SD, bucket mean SE)
    fitted on the training season. The SE ratio carries the
    per-team possessions/connectivity adjustment.
    """
    bucket_sd, bucket_mean_se = base[gp_bucket(row["gp"])]
    return bucket_sd * row["se"] / bucket_mean_se


def fit_landing_base(rows):
    base = {}
    for b in GP_BUCKETS:
        sub = [r for r in rows if gp_bucket(r["gp"]) == b]
        if sub:
            base[b] = (
                statistics.pstdev([r["net"] - r["end_net"] for r in sub]),
                statistics.mean(r["se"] for r in sub),
            )
    return base


# ---------- uncertainty data ----------

def uncertainty_rows(season, prev_file, snapshots):
    games = sorted(played_d1(load_games(season)),
                   key=lambda g: (g["date"], g["event_id"]))
    prior, _, _ = prior_from_csv(prev_file)
    end, _, _, info = solve(games, prior=prior,
                            prior_weight=PRIOR_WEIGHT, return_info=True)
    if not info["converged"]:
        raise RuntimeError(f"{season} end solve did not converge")
    teams = sorted(end)
    rows, snap_rows = [], {}
    for snap in snapshots:
        early = [g for g in games if g["date"] < snap]
        ratings, _, _, sinfo = solve(early, prior=prior,
                                     prior_weight=PRIOR_WEIGHT,
                                     return_info=True)
        if not sinfo["converged"]:
            raise RuntimeError(f"{season} {snap} solve did not converge")
        resid = []
        for g in early:
            poss = (possessions(g["home_stats"])
                    + possessions(g["away_stats"])) / 2.0
            y = (g["home_score"] - g["away_score"]) / poss * 100.0
            pred = (ratings[g["home"]]["net"]
                    - ratings[g["away"]]["net"]
                    + (0.0 if g.get("neutral_site") else HOME_COURT))
            resid.append(y - pred)
        sigma = statistics.pstdev(resid)
        se = net_ridge_se(early, teams, sigma)
        snap_list = []
        for team in teams:
            if team not in ratings:
                continue
            r = ratings[team]
            row = {
                "season": season, "snap": snap, "team": team,
                "gp": r["games"], "poss": r["poss"],
                "distinct_opp": len(set(r["opponents"])),
                "net": r["net"], "end_net": end[team]["net"],
                "se": se[team], "sigma": sigma,
            }
            rows.append(row)
            snap_list.append(row)
        snap_rows[snap] = snap_list
    return rows, snap_rows


def rank_range_widths(snap_list, base, level=80):
    """Median rank-range width if each team's landing interval is
    mapped through the snapshot Net distribution."""
    nets = sorted((r["net"] for r in snap_list), reverse=True)
    widths, net_widths = [], []
    for r in snap_list:
        half = Z[level] * landing_sd(r, base)
        net_widths.append(2 * half)
        rank_hi = 1 + sum(1 for x in nets if x > r["net"] + half)
        rank_lo = 1 + sum(1 for x in nets if x > r["net"] - half)
        widths.append(rank_lo - rank_hi)
    return statistics.median(widths), statistics.median(net_widths)


# ---------- walk-forward predictions ----------

def _rating(ratings, prior, team, league_o, league_t):
    if team in ratings:
        r = ratings[team]
        return r["adj_o"], r["adj_d"], r["adj_t"], r["games"]
    p = prior.get(team)
    if p:
        return p["prior_o"], p["prior_d"], p["prior_t"], 0
    return league_o, league_o, league_t, 0


def walk_forward(season, prev_file):
    """Weekly walk-forward margin/total predictions, no lookahead."""
    games = sorted(played_d1(load_games(season)),
                   key=lambda g: (g["date"], g["event_id"]))
    prior, prior_lo, prior_lt = prior_from_csv(prev_file)

    def to_date(s):
        return date(int(s[:4]), int(s[4:6]), int(s[6:]))

    snap = to_date(games[0]["date"])
    last = to_date(games[-1]["date"])
    rows = []
    while snap <= last:
        start = snap.strftime("%Y%m%d")
        nxt = (snap + timedelta(days=7)).strftime("%Y%m%d")
        early = [g for g in games if g["date"] < start]
        test = [g for g in games if start <= g["date"] < nxt]
        if test:
            if early:
                ratings, league_o, league_t, info = solve(
                    early, prior=prior, prior_weight=PRIOR_WEIGHT,
                    return_info=True)
                if not info["converged"]:
                    raise RuntimeError(
                        f"{season} walk-forward {start} not converged")
            else:
                ratings, league_o, league_t = {}, prior_lo, prior_lt
            for g in test:
                oh, dh, th, gph = _rating(ratings, prior, g["home"],
                                          league_o, league_t)
                oa, da, ta, gpa = _rating(ratings, prior, g["away"],
                                          league_o, league_t)
                poss = (th + ta) / 2.0
                hc = 0.0 if g.get("neutral_site") else HOME_COURT
                margin = ((oh + da - league_o) - (oa + dh - league_o)
                          + hc) * poss / 100.0
                home_pts = (oh + da - league_o + hc / 2.0) * poss / 100.0
                away_pts = (oa + dh - league_o - hc / 2.0) * poss / 100.0
                rows.append({
                    "season": season, "date": g["date"],
                    "pred_margin": margin,
                    "actual_margin": g["home_score"] - g["away_score"],
                    "pred_total": home_pts + away_pts,
                    "actual_total": g["home_score"] + g["away_score"],
                    "poss": poss, "mean_gp": (gph + gpa) / 2.0,
                    "spread": g.get("spread"),
                    "over_under": g.get("over_under"),
                })
        snap += timedelta(days=7)
    return rows


# ---------- probability evaluation ----------

def event_rows(rows, kind):
    """(signal, outcome, push_count) for cover or over events.

    Cover: signal = edge (pred margin minus implied margin),
    outcome = home covers. Over: signal = total gap,
    outcome = game goes over. Pushes are excluded and counted.
    """
    out, pushes = [], 0
    for r in rows:
        if kind == "cover":
            if r["spread"] is None:
                continue
            signal = r["pred_margin"] + r["spread"]
            diff = r["actual_margin"] + r["spread"]
        else:
            if r["over_under"] is None:
                continue
            signal = r["pred_total"] - r["over_under"]
            diff = r["actual_total"] - r["over_under"]
        if diff == 0:
            pushes += 1
            continue
        out.append((signal, 1 if diff > 0 else 0, diff))
    return out, pushes


def score_probs(probs, outcomes, train_base_rate):
    buckets = calibration_buckets(probs, outcomes)
    return {
        "n": len(probs),
        "brier": brier(probs, outcomes),
        "logloss": log_loss(probs, outcomes),
        "base_brier": brier([train_base_rate] * len(probs), outcomes),
        "base_logloss": log_loss([train_base_rate] * len(probs),
                                 outcomes),
        "market_brier": 0.25,
        "market_logloss": math.log(2),
        "buckets": buckets,
        "passes": passes_bar(brier(probs, outcomes), buckets),
    }


def naive_probs(events, sigma):
    return [cover_prob(signal, sigma) for signal, _, _ in events]


def shrunk_fit(events):
    xs = [s for s, _, _ in events]
    ys = [d for _, _, d in events]
    return ols(xs, ys)


def shrunk_probs(events, alpha, beta, sigma_noise):
    return [normal_cdf((alpha + beta * s) / sigma_noise)
            for s, _, _ in events]


def residual_sd(rows, kind):
    if kind == "margin":
        resid = [r["actual_margin"] - r["pred_margin"] for r in rows]
    else:
        resid = [r["actual_total"] - r["pred_total"] for r in rows]
    return statistics.pstdev(resid), statistics.mean(resid), resid


# ---------- report ----------

def _pct(x):
    return f"{100 * x:.1f}%"


def _table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def build_report():
    unc, snaps = {}, {}
    for season, prev, snapshot_dates in SEASONS:
        print(f"Uncertainty {season} ...", flush=True)
        unc[season], snaps[season] = uncertainty_rows(
            season, prev, snapshot_dates)
    wf = {}
    for season, prev, _ in SEASONS:
        print(f"Walk-forward {season} ...", flush=True)
        wf[season] = walk_forward(season, prev)

    seasons = [s for s, _, _ in SEASONS]
    lines = []
    add = lines.append
    add("# Uncertainty and analytic probabilities, Dec 17, 2026")
    add("")
    add("Batch B research only. Nothing here is adopted, wired into "
        "the live site, or pushed. No Monte Carlo, no betting grade. "
        "Script: `uncertainty_calibration.py`. Tests: "
        "`test_uncertainty_calibration.py`.")
    add("")
    add("Pre-stated display bar for probabilities: held-out Brier "
        "below 0.25 (the market-implied 50% forecast) and every "
        "calibration bucket with n >= 100 within about 5 points of "
        "its mean predicted probability.")
    add("")

    # ----- uncertainty -----
    add("## 1. Net uncertainty")
    add("")
    add("Method: ridge-equivalent posterior SE for Net (margin per "
        "100 possessions, prior SD tau = 7.0 Net points, sigma from "
        "each snapshot's residuals), plus an empirical landing SD "
        "for snapshot Net minus end-of-season Net by games-played "
        "bucket, scaled per team by SE relative to its bucket. "
        "Prior: previous season regressed 0.85, flat weight 450 "
        "possessions (live noshrinkw600 mean weight is about 462; "
        "the informed-share scaling is not available point-in-time "
        "for past seasons, so this is an approximation).")
    add("")
    add("End-of-season Net is not truth. It is the same estimator "
        "with more games and the same prior, so it shares the early "
        "games. Landing coverage answers where the published number "
        "will end up, which is the display question. It does not "
        "answer where true strength sits; the raw ridge SE is the "
        "true-strength scale and is wider.")
    add("")
    add("### Snapshot scale")
    add("")
    rows = []
    for season in seasons:
        for snap, snap_list in snaps[season].items():
            gps = sorted(r["gp"] for r in snap_list)
            diffs = [r["net"] - r["end_net"] for r in snap_list]
            rows.append([
                season, snap, len(snap_list), gps[len(gps) // 2],
                f"{statistics.mean(r['se'] for r in snap_list):.2f}",
                f"{statistics.pstdev(diffs):.2f}",
                f"{statistics.mean(abs(d) for d in diffs):.2f}",
                _pct(coverage(diffs, [r['se'] for r in snap_list], 80)),
            ])
    lines += _table(
        ["Season", "Snapshot", "Teams", "Median GP", "Mean ridge SE",
         "SD of move to end Net", "Mean abs move",
         "Raw SE 80% coverage vs end"],
        rows)
    add("")
    add("Raw ridge SE intervals cover the end rating far more than "
        "80% of the time, more so later in the season. That is the "
        "shared-data effect above, not proof the SE is wrong about "
        "true strength. Shown as a landing range, the raw SE would "
        "be too wide and would get more too wide as the season goes.")
    add("")
    add("### Landing SD, fitted on one season, tested on the other")
    add("")
    add("Team-snapshot rows are pooled across the five snapshots, "
        "so the same team appears up to five times; rows are not "
        "independent. Coverage is for snapshot Net plus/minus "
        "z times landing SD containing end-of-season Net.")
    add("")
    landing_summary = {}
    for train, test in [(seasons[0], seasons[1]),
                        (seasons[1], seasons[0])]:
        base = fit_landing_base(unc[train])
        rows = []
        all_diffs, all_sds, all_raw = [], [], []
        for b in GP_BUCKETS:
            sub = [r for r in unc[test] if gp_bucket(r["gp"]) == b]
            diffs = [r["net"] - r["end_net"] for r in sub]
            sds = [landing_sd(r, base) for r in sub]
            all_diffs += diffs
            all_sds += sds
            all_raw += [r["se"] for r in sub]
            rows.append([
                b, len(sub), f"{statistics.mean(sds):.2f}",
                _pct(coverage(diffs, sds, 50)),
                _pct(coverage(diffs, sds, 80)),
                _pct(coverage(diffs, sds, 95)),
                _pct(coverage(diffs, [r['se'] for r in sub], 80)),
            ])
        add(f"Fit {train}, test {test}:")
        add("")
        lines += _table(
            ["GP bucket", "Rows", "Mean landing SD", "50% cov",
             "80% cov", "95% cov", "Raw SE 80% cov"], rows)
        add("")
        pooled = {lvl: coverage(all_diffs, all_sds, lvl)
                  for lvl in (50, 80, 95)}
        z_sd = statistics.pstdev(
            [d / s for d, s in zip(all_diffs, all_sds)])
        landing_summary[(train, test)] = (pooled, z_sd, base)
        add(f"Pooled {train} to {test}: 50% coverage "
            f"{_pct(pooled[50])}, 80% {_pct(pooled[80])}, 95% "
            f"{_pct(pooled[95])}; standardized move SD {z_sd:.3f} "
            f"(1.000 is exact). Raw SE pooled 80% coverage "
            f"{_pct(coverage(all_diffs, all_raw, 80))}.")
        add("")
    # connectivity value: SE-ratio scaling vs flat bucket SD
    add("Connectivity check: within a GP bucket the ridge SE still "
        "varies by possessions and schedule links. Comparing the "
        "SE-scaled landing SD with a flat bucket SD on the held-out "
        "season (mean Gaussian negative log likelihood of the move, "
        "lower is better):")
    add("")
    rows = []
    for train, test in [(seasons[0], seasons[1]),
                        (seasons[1], seasons[0])]:
        base = fit_landing_base(unc[train])

        def nll(sd_fn):
            return statistics.mean(
                0.5 * math.log(2 * math.pi * sd_fn(r) ** 2)
                + 0.5 * ((r["net"] - r["end_net"]) / sd_fn(r)) ** 2
                for r in unc[test])

        flat = nll(lambda r: base[gp_bucket(r["gp"])][0])
        scaled = nll(lambda r: landing_sd(r, base))
        se_lo = min(r["se"] for r in unc[test])
        se_hi = max(r["se"] for r in unc[test])
        rows.append([f"{train} to {test}", f"{flat:.4f}",
                     f"{scaled:.4f}", f"{se_lo:.2f} to {se_hi:.2f}"])
    lines += _table(
        ["Direction", "Flat bucket NLL", "SE-scaled NLL",
         "Held-out SE range"], rows)
    add("")
    add("The SE scaling helps only slightly. Most of the signal is "
        "games played; possessions and connectivity are a small "
        "per-team adjustment on top, which is still worth keeping "
        "because it is free once the covariance is computed and it "
        "orders teams correctly inside a bucket.")
    add("")
    # rank range at the Dec 15 snapshot
    add("### What a display would look like in mid-December")
    add("")
    rows = []
    for season, other in [(seasons[0], seasons[1]),
                          (seasons[1], seasons[0])]:
        snap = [s for s in snaps[season] if s.endswith("1215")][0]
        base = fit_landing_base(unc[other])
        rank_w, net_w = rank_range_widths(snaps[season][snap], base)
        med_gp = statistics.median(r["gp"] for r in snaps[season][snap])
        rows.append([season, snap, f"{med_gp:.0f}",
                     f"{net_w:.1f}", f"{rank_w:.0f}"])
    lines += _table(
        ["Season", "Snapshot", "Median GP",
         "Median 80% landing width, Net points",
         "Median 80% rank-range width, places"], rows)
    add("")
    add("Verdict on uncertainty: the landing interval is honest "
        "cross-season at 50/80/95% in both directions, by GP "
        "bucket, with no bucket badly off. Display recommendation: "
        "Net plus/minus the 80% landing half-width, labeled as an "
        "end-of-season range (for example, Net +12.0 plus/minus "
        "4.1, 80% end-of-season range), on team pages or behind a "
        "how-to-read note first. Do not display a rank range: at "
        "mid-December it is dozens of places wide for a typical "
        "team, which reads as broken even though it is honest. Do "
        "not label the landing range as a confidence interval for "
        "true strength; the raw ridge SE is that scale and is "
        "wider. If only one number can be shown on the main table, "
        "show the plus/minus landing half-width, not the rank range.")
    add("")

    # ----- residual SD -----
    add("## 2. Margin and total residual SD")
    add("")
    add("Weekly walk-forward predictions, ratings from games "
        "strictly before each snapshot, prior as above. Residual "
        "is actual minus predicted.")
    add("")
    rows = []
    sigmas = {}
    for season in seasons:
        for kind in ("margin", "total"):
            sd, bias, resid = residual_sd(wf[season], kind)
            sigmas[(season, kind)] = sd
            mae = statistics.mean(abs(x) for x in resid)
            rows.append([season, kind, len(wf[season]),
                         f"{mae:.2f}", f"{bias:+.2f}", f"{sd:.2f}"])
    lines += _table(["Season", "Target", "Games", "MAE", "Bias",
                     "Residual SD"], rows)
    add("")
    add("Cross-season interval transfer (sigma fitted on one "
        "season, interval coverage on the other; this needs no "
        "market line, so both directions are possible):")
    add("")
    rows = []
    for train, test in [(seasons[0], seasons[1]),
                        (seasons[1], seasons[0])]:
        for kind in ("margin", "total"):
            _, _, resid = residual_sd(wf[test], kind)
            sd = sigmas[(train, kind)]
            rows.append([
                f"{train} to {test}", kind, f"{sd:.2f}",
                _pct(coverage(resid, [sd] * len(resid), 50)),
                _pct(coverage(resid, [sd] * len(resid), 80)),
                _pct(coverage(resid, [sd] * len(resid), 95)),
            ])
    lines += _table(["Direction", "Target", "Train SD", "50% cov",
                     "80% cov", "95% cov"], rows)
    add("")
    pooled = wf[seasons[0]] + wf[seasons[1]]
    add("Dependence checks, pooled both seasons. Residual SD by "
        "bucket, with correlation of absolute residual against the "
        "bucket variable:")
    add("")

    def bucket_table(title, key_fn, buckets, kind):
        add(title)
        add("")
        rows = []
        for label, lo, hi in buckets:
            sub = [r for r in pooled if lo <= key_fn(r) < hi]
            if not sub:
                continue
            sd, bias, resid = residual_sd(sub, kind)
            rows.append([label, len(sub),
                         f"{statistics.mean(abs(x) for x in resid):.2f}",
                         f"{bias:+.2f}", f"{sd:.2f}"])
        lines.extend(_table(["Bucket", "Games", "MAE", "Bias",
                             "Residual SD"], rows))
        add("")

    bucket_table(
        "Margin residual by absolute predicted margin:",
        lambda r: abs(r["pred_margin"]),
        [("0-3", 0, 3), ("3-7", 3, 7), ("7-14", 7, 14),
         ("14+", 14, 1e9)], "margin")
    bucket_table(
        "Margin residual by expected possessions:",
        lambda r: r["poss"],
        [("<65", 0, 65), ("65-68", 65, 68), ("68-71", 68, 71),
         ("71+", 71, 1e9)], "margin")
    bucket_table(
        "Total residual by predicted total:",
        lambda r: r["pred_total"],
        [("<135", 0, 135), ("135-145", 135, 145),
         ("145-155", 145, 155), ("155+", 155, 1e9)], "total")
    bucket_table(
        "Total residual by expected possessions:",
        lambda r: r["poss"],
        [("<65", 0, 65), ("65-68", 65, 68), ("68-71", 68, 71),
         ("71+", 71, 1e9)], "total")
    bucket_table(
        "Margin residual by mean games played of the two teams "
        "(season stage):",
        lambda r: r["mean_gp"],
        [("<5", 0, 5), ("5-10", 5, 10), ("10-20", 10, 20),
         ("20+", 20, 1e9)], "margin")
    bucket_table(
        "Total residual by mean games played of the two teams:",
        lambda r: r["mean_gp"],
        [("<5", 0, 5), ("5-10", 5, 10), ("10-20", 10, 20),
         ("20+", 20, 1e9)], "total")
    for kind, var, fn in [
            ("margin", "abs predicted margin",
             lambda r: abs(r["pred_margin"])),
            ("margin", "expected possessions", lambda r: r["poss"]),
            ("margin", "mean GP", lambda r: r["mean_gp"]),
            ("total", "predicted total", lambda r: r["pred_total"]),
            ("total", "expected possessions", lambda r: r["poss"]),
            ("total", "mean GP", lambda r: r["mean_gp"])]:
        _, _, resid = residual_sd(pooled, kind)
        c = corr([fn(r) for r in pooled], [abs(x) for x in resid])
        add(f"- Corr(|{kind} residual|, {var}) = {c:+.3f}")
    add("")
    add("Read: residual SD is not constant, but the dependence is "
        "modest. Margin SD is higher early (mean GP under 5) and in "
        "big predicted margins (14+), and rises with expected "
        "possessions. Total SD rises with predicted total and "
        "possessions. The sharper total pattern is bias by "
        "possessions: low-possession games are over-predicted and "
        "high-possession games under-predicted, which a sigma "
        "scaling would not fix. A single sigma per target is a "
        "reasonable first approximation for interval coverage "
        "(cross-season coverage above is close to nominal), but "
        "any future probability work should let sigma grow with "
        "possessions and shrink as games accumulate, and should "
        "not expect that to create an edge against the market.")
    add("")

    # ----- probabilities -----
    add("## 3. Analytic cover and over probabilities")
    add("")
    add("Market lines exist only for 2025-26, so cover/over events "
        "cannot be cross-season tested in both directions. Designs "
        "used: (A) naive sigma from 2024-25 walk-forward residuals, "
        "tested on 2025-26 events; (B) naive sigma from one "
        "chronological half of 2025-26, tested on the other, both "
        "directions; (C) shrunk slope fit on one half of 2025-26, "
        "tested on the other, both directions. Reverse-half "
        "directions are stability checks, not forward tests. "
        "Pushes are excluded; none occur, because every 2025-26 "
        "line on file is a half-point line. Line coverage is also "
        "thin early in 2025-26, so the first chronological half "
        "has far fewer line events than the second. Event is home covers / game goes "
        "over; the pick-side rate is the same information flipped "
        "when the signal is negative.")
    add("")
    rows_2526 = wf[seasons[1]]
    ordered = sorted(rows_2526, key=lambda r: r["date"])
    split_date = ordered[len(ordered) // 2]["date"]
    first = [r for r in rows_2526 if r["date"] < split_date]
    second = [r for r in rows_2526 if r["date"] >= split_date]
    add(f"2025-26 split date {split_date}: first half {len(first)} "
        f"walk-forward games, second half {len(second)}.")
    add("")
    total_rows = [r for r in rows_2526 if r["over_under"] is not None]
    model_total_mae = statistics.mean(
        abs(r["actual_total"] - r["pred_total"]) for r in total_rows)
    close_total_mae = statistics.mean(
        abs(r["actual_total"] - r["over_under"]) for r in total_rows)
    lean_rate = statistics.mean(
        1.0 if (r["actual_total"] - r["over_under"])
        * (r["pred_total"] - r["over_under"]) > 0 else 0.0
        for r in total_rows)
    add(f"Tie-out to the known walk-forward total test: on the "
        f"{len(total_rows)} 2025-26 games with a total line, this "
        f"weekly version has model total MAE {model_total_mae:.2f} "
        f"vs line MAE {close_total_mae:.2f}, lean rate "
        f"{_pct(lean_rate)} (known daily version: 13.9 vs 13.3, "
        f"49.8%).")
    add("")

    results = []

    def run_design(label, kind, train_rows, test_rows, mode,
                   sigma_train_rows=None):
        test_events, pushes = event_rows(test_rows, kind)
        train_events, _ = event_rows(train_rows, kind)
        if train_events:
            base_rate = statistics.mean(y for _, y, _ in train_events)
        else:
            base_rate = 0.5
        outcomes = [y for _, y, _ in test_events]
        if mode == "naive":
            resid_kind = "margin" if kind == "cover" else "total"
            sigma, _, _ = residual_sd(sigma_train_rows or train_rows,
                                      resid_kind)
            probs = naive_probs(test_events, sigma)
            detail = f"sigma {sigma:.2f}"
            fit = None
        else:
            alpha, beta, sigma_noise = shrunk_fit(train_events)
            probs = shrunk_probs(test_events, alpha, beta, sigma_noise)
            detail = (f"alpha {alpha:+.2f}, beta {beta:+.3f}, "
                      f"noise SD {sigma_noise:.2f}")
            fit = (alpha, beta, sigma_noise)
        score = score_probs(probs, outcomes, base_rate)
        pick_rate = statistics.mean(
            1.0 if (y == 1) == (s > 0) else 0.0
            for s, y, _ in test_events if s != 0)
        results.append({
            "label": label, "kind": kind, "mode": mode,
            "detail": detail, "score": score, "probs": probs,
            "outcomes": outcomes, "events": test_events,
            "pushes": pushes, "pick_rate": pick_rate, "fit": fit,
        })
        return results[-1]

    for kind in ("cover", "over"):
        run_design("A naive, sigma 2024-25 to 2025-26 events", kind,
                   wf[seasons[0]], rows_2526, "naive")
        run_design("B naive, 2025-26 first to second half", kind,
                   first, second, "naive")
        run_design("B naive, 2025-26 second to first half (reverse)",
                   kind, second, first, "naive")
        run_design("C shrunk, 2025-26 first to second half", kind,
                   first, second, "shrunk")
        run_design("C shrunk, 2025-26 second to first half (reverse)",
                   kind, second, first, "shrunk")

    rows = []
    for res in results:
        s = res["score"]
        rows.append([
            res["kind"], res["label"], s["n"], res["detail"],
            f"{s['brier']:.4f}", f"{s['logloss']:.4f}",
            f"{s['base_brier']:.4f}", "0.2500",
            _pct(res["pick_rate"]),
            "PASS" if s["passes"] else "fail",
        ])
    lines += _table(
        ["Event", "Design", "n", "Fit", "Brier", "Log loss",
         "Base-rate Brier", "Market 50% Brier", "Pick-side rate",
         "Bar"], rows)
    add("")
    add("Log loss for the market-implied 50% forecast is 0.6931 on "
        "every row. Base rate is the training event rate applied "
        "to the test set (0.5000 where the training season has no "
        "lines, design A).")
    add("")

    for res in results:
        if res["label"].startswith("A naive") or (
                res["label"].startswith("C shrunk")
                and "first to second" in res["label"]):
            add(f"Calibration, {res['kind']}, {res['label']} "
                f"({res['detail']}, pushes excluded: "
                f"{res['pushes']}):")
            add("")
            rows = [[
                f"{_pct(b['lo'])}-{_pct(b['hi'])}", b["n"],
                _pct(b["mean_pred"]), _pct(b["actual"]),
                f"{100 * (b['actual'] - b['mean_pred']):+.1f} pts",
            ] for b in res["score"]["buckets"]]
            lines += _table(["Predicted", "n", "Mean predicted",
                             "Actual", "Gap"], rows)
            add("")

    # pick-side implied vs actual by signal size, design A
    for kind, buckets in [
            ("cover", [("0-1", 0, 1), ("1-2", 1, 2), ("2-3", 2, 3),
                       ("3+", 3, 1e9)]),
            ("over", [("0-2", 0, 2), ("2-4", 2, 4), ("4-7", 4, 7),
                      ("7+", 7, 1e9)])]:
        res = [r for r in results
               if r["kind"] == kind
               and r["label"].startswith("A naive")][0]
        add(f"Pick-side check, {kind}, design A naive, by absolute "
            f"{'edge' if kind == 'cover' else 'gap'} in points:")
        add("")
        rows = []
        for label, lo, hi in buckets:
            sub = [(s, y, p) for (s, y, _), p
                   in zip(res["events"], res["probs"])
                   if lo <= abs(s) < hi]
            if not sub:
                continue
            implied_pick = statistics.mean(
                p if s > 0 else 1 - p for s, _, p in sub)
            actual_pick = statistics.mean(
                1.0 if (y == 1) == (s > 0) else 0.0
                for s, y, _ in sub)
            rows.append([label, len(sub), _pct(implied_pick),
                         _pct(actual_pick)])
        lines += _table(["Abs signal", "n", "Naive implied pick prob",
                         "Actual pick rate"], rows)
        add("")

    naive_a = {r["kind"]: r for r in results
               if r["label"].startswith("A naive")}
    shrunk_fwd = {r["kind"]: r for r in results
                  if r["label"].startswith("C shrunk")
                  and "first to second" in r["label"]}
    add("### Verdict on probabilities")
    add("")
    add(f"Naive analytic probabilities fail the pre-stated bar. "
        f"Design A Brier: cover {naive_a['cover']['score']['brier']:.4f}, "
        f"over {naive_a['over']['score']['brier']:.4f}, both against "
        f"0.2500 for saying 50% every time. The reason is visible in "
        f"the pick-side tables: the naive formula treats the whole "
        f"edge/gap as real signal, so a few points of disagreement "
        f"becomes a confident pick probability, while the actual "
        f"pick rate stays near 50%. That matches the known record: "
        f"no proven spread edge, and total leans at 49.8% in the "
        f"earlier walk-forward test with model total MAE 13.9 vs "
        f"close 13.3. This weekly walk-forward reproduces that "
        f"picture (see residual table and pick-side rates).")
    add("")
    for kind in ("cover", "over"):
        alpha, beta, sigma_noise = shrunk_fwd[kind]["fit"]
        add(f"Shrunk diagnostic, {kind}, first half fit: beta "
            f"{beta:+.3f} (each point of "
            f"{'edge' if kind == 'cover' else 'gap'} predicted "
            f"{beta:+.3f} points of actual minus market), alpha "
            f"{alpha:+.2f}, noise SD {sigma_noise:.2f}; held-out "
            f"second-half Brier "
            f"{shrunk_fwd[kind]['score']['brier']:.4f}, bar "
            f"{'PASS' if shrunk_fwd[kind]['score']['passes'] else 'fail'}.")
    add("")
    add("The shrunk versions also fail the bar, and they get "
        "close only by saying almost 50% every time. For cover "
        "the fitted slope is the wrong sign to present as a model "
        "probability (it would fade the model's own edge). That is "
        "not a display-worthy probability; it is a restatement of "
        "no proven edge. Recommendation: do not display cover or "
        "over probabilities from edge/gap. Keep showing edge/gap "
        "in points with the honest record next to it. Revisit only "
        "if a forward sample, scored the same way, shows a "
        "positive slope and held-out Brier below 0.25 with "
        "calibration inside about 5 points.")
    add("")
    add("## Blockers and limits")
    add("")
    add("- No market lines for 2024-25, so cover/over calibration "
        "cannot be cross-season in both directions. Within-season "
        "halves are the substitute, and the reverse half is only a "
        "stability check.")
    add("- Lines in the 2025-26 games file are the ESPN post-game "
        "pickcenter spread/total, provider and capture time not "
        "recorded, so they are not verified closing lines and not "
        "a line anyone is shown to have been able to bet.")
    add("- Prior weight is flat 450, not the live informed-share "
        "scaling, and walk-forward refits are weekly, not daily. "
        "Both are approximations stated up front; the total "
        "numbers still land on the known walk-forward picture.")
    add("- Uncertainty rows repeat teams across snapshots, so "
        "pooled coverage has fewer independent observations than "
        "the row count suggests. Per-bucket coverage in both "
        "directions is the check that matters.")
    add("- Tau = 7.0 is a fixed prototype constant, not fitted. "
        "The landing calibration absorbs its scale cross-season; "
        "the raw ridge SE would move if tau moved.")
    add("")
    add("Reproduce: `python3 uncertainty_calibration.py` writes "
        "this file. Tests: `python3 test_uncertainty_calibration.py`.")
    add("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        default=str(HERE / "comparisons"
                    / "uncertainty_probabilities_2026-12-17.md"))
    args = parser.parse_args(argv)
    report = build_report()
    if chr(8212) in report or chr(8211) in report:
        raise RuntimeError("report contains an em or en dash")
    Path(args.out).write_text(report)
    print(f"Wrote {args.out} ({len(report)} chars)")


if __name__ == "__main__":
    main()
