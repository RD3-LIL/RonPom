# Pre-registration: Phase 2 within-season recency and rest days

Written December 2, 2026, before any test in this phase was run.
Quant subagent work in `~/workspace/kenpom-clone`, from the deep
review at `comparisons/predictions_deep_review_2026-12-02.md`,
section 8 recommendations 1 and 6, section 11 items 8 and 12.

## Question

Does downweighting older games within the current season improve
prediction, and does rest (days since a team's last game) explain
any of the residual? The rejected cross-season recency test (linear
0.5 to 1.0 ramp across the fit season, predicting the next season)
tested a different question, so it does not settle this one.

## Locks (same for every arm)

- Prior: league-average prior, prior_weight 300 possessions, matching
  the frozen pair. No real prior, no transfer prior, no cap.
- Home court in prediction: 5.33 pts/100 poss, none on a neutral
  floor (`predict.HOME_COURT`, `predict_margin`).
- Win probabilities: locked T=1.5 logistic, a=0.100, b=0.099,
  everywhere, so Brier and log loss differences come from ratings,
  not from the logistic.
- Solver home court inside the fit: 0.0, the live setting.
- No shipped code is edited. All new code lives in
  `comparisons/phase2_recency_test.py`, all new outputs in
  `comparisons/` or `/tmp`. Nothing is pushed.

## Baseline reproduction gate

Before judging any arm, reproduce the frozen pair with the original
cross-fitted logistic (the filed numbers): fit 2024-25, predict
2025-26, spread MAE 10.39, bias +0.38, Brier 0.2102, log loss
0.6074, accuracy 0.670, edge cover 50.6% at 3+ pts, n=4,766 with
a market spread. If that reproduction fails, stop and report why.

Note on the two Brier baselines: the filed 0.2102 uses the
cross-fitted T=1.0 logistic. All arms in this phase are scored
with the locked T=1.5 logistic, so the comparison baseline for
every arm is the no-decay arm re-scored with T=1.5 (expected
Brier about 0.2047, log loss about 0.5913, from the review).
Spread MAE, bias, accuracy, and edge cover are unchanged by
temperature by construction, so those reproduce exactly either way.

## Rolling-origin test (the fresh test, primary)

- Season: 2025-26, games from `data/games_2025_26.json`, filtered
  by `played_d1`.
- Origins, weekly, 19 in total: 20251120, 20251127, 20251204,
  20251211, 20251218, 20251225, 20260101, 20260108, 20260115,
  20260122, 20260129, 20260205, 20260212, 20260219, 20260226,
  20260305, 20260312, 20260319, 20260326.
- At each origin, fit ratings on 2025-26 games with date on or
  before the origin, then predict games with date in
  (origin, origin + 7 days]. Windows are disjoint, so each scored
  game appears exactly once.
- Games dated April 3 to 6, 2026 fall outside every window and are
  unscored; the count will be reported.
- Arms, five, fit at every origin:
  1. No decay (baseline).
  2. Exponential decay, half-life 45 days.
  3. Exponential decay, half-life 30 days.
  4. Exponential decay, half-life 21 days.
  5. Linear ramp control, 0.5 to 1.0 over the fit window (see below).
- Decay arms use the solver test-only knob:
  `solve(..., decay_half_life=<days>, as_of=<origin>)`, which
  weights each game's observations by 0.5**(age_days/half_life).
  The prior weight is not decayed, only game observations.

## Linear-ramp control, implementation

The ramp weight for a game at date d is
r = 0.5 + 0.5 * (d - dmin) / (dmax - dmin), where dmin is the
earliest fit-game date and dmax is the origin date (frozen
variant: dmin and dmax span the full 2024-25 fit season).

Implementation note, recorded before running: the ramp is
implemented as per-game observation weights in a local weighted
solver in my own script, with the same Gauss-Seidel updates as
`solver.solve`, validated to reproduce `solver.solve` exactly
(max Net difference under 1e-6) when every weight is 1.0. Raw
totals, league averages, and tempo observations use true
possessions; only the observation weights are ramped. This is
the same weighting semantics as the solver decay knob, and the
same approach `fresh_backtest.py` used for the prior linear
recency test.

The literal alternative suggested in the task (scaling each
game's scores and box-score stats by the ramp weight) is not
used, because it is unworkable as specified: scaling the stats
scales `possessions()`, which the solver uses not only as an
observation weight but also as the tempo observation and the
raw tempo anchor (`raw_t`, league_t). That would shrink
expected possessions by roughly the mean ramp weight (about
25 percent) and shrink every predicted margin with it, so the
arm would measure a tempo artifact, not recency. The control
is therefore kept, implemented by observation weights, with
this deviation from the literal scaling route documented here
before any run.

## Metrics (every arm, both tests)

Brier, log loss, accuracy, spread MAE (model and market, with
n), model bias, edge cover at 2, 3, and 5 pts (with n), on the
frozen pair AND the rolling test. Paired standard errors: paired
t on per-game Brier and per-game absolute error versus the
no-decay arm on the same games (mean difference, SE, t, 95%
confidence interval). Accuracy differences also get a paired SE
from the per-game correct indicator. Every arm is reported, not
just the best. No half-life is picked on the test games.

## Pass bar (rolling test, pre-registered)

An arm passes only if, pooled over all rolling origins versus
the no-decay arm on the same games:

- Brier difference is at most -0.003 (improvement of 0.003 or
  more), and
- accuracy difference is at least 0.000 (accuracy not worse, on
  the point estimate).

Log loss and spread MAE are reported for every arm and must not
be ignored if they contradict Brier, but they are not part of
the pass bar. A gain confined to one half-life with no pattern
across neighboring half-lives does not pass as a real effect,
even if that one arm clears the bar numerically.

## Schedule-strength falsification check

Split the rolling predictions by origin: first-half origins are
those before 20260122 (9 origins), second-half origins are
20260122 onward (10 origins). Report the paired Brier
difference (decay minus no-decay) separately for each half.
The recency claim is falsified if the pooled result passes the
bar but the second-half-only Brier difference is greater than
-0.001 (essentially zero or worse): in that case the gain was
a schedule-strength artifact (schedules get harder or easier
over the season), not form.

## Frozen-pair variant (secondary, for completeness)

Fit 2024-25 with each decay arm (as_of = 20250407, the last fit
date; ramp over the full fit season), predict 2025-26 with the
locked home court and T=1.5 logistic. Same metrics and paired
SEs. Expectation, stated before running: this is the
already-failed cross-season question, so no arm is expected to
pass here. It is reported for completeness only and cannot
rescue or overturn the rolling verdict.

## Rest days (recommendation 6)

- Source: rolling baseline (no-decay) predictions only.
- Rest for a team before a game on date d: d minus the date of
  that team's most recent played game before d, from the
  2025-26 games file. Games where either team has no prior
  played game in 2025-26 are excluded (rest undefined).
- Rest differential: home rest minus away rest, clipped to
  [-7, +7] days.
- Regression: OLS of the residual (actual margin minus predicted
  margin) on an intercept and the clipped rest differential.
  Report the coefficient (points per day of rest differential),
  its standard error, n, the share of games with |differential|
  of at least 3 days, and implied points at differentials of
  1, 3, and 7 days.
- Drop rule, pre-registered: drop rest days if the implied
  effect at a 3-day differential (|coefficient| * 3) is under
  0.5 points, that is |coefficient| under 0.167 points per day.
  The 7-day implied effect is also reported for context, but
  the drop decision uses the 3-day figure, a realistic large
  differential, not the clipped maximum.

## Outputs

- This file: `comparisons/phase2_recency_prereg.md`.
- Test script: `comparisons/phase2_recency_test.py`.
- Per-game predictions: `comparisons/phase2_recency_predictions.csv`.
- Results: `comparisons/phase2_recency_results.md`, with a plain
  pass/fail statement per arm and per gate, and no re-run with
  different bars after seeing results.
