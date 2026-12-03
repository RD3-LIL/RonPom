# Phase 2 pace and OT pre-registration

Date: December 2, 2026. Written before any test in this phase was run.
Task: deep review recommendation 4 and build plan item 11
(`comparisons/predictions_deep_review_2026-12-02.md`, section 8 rec 4,
section 11 item 11). This file locks the arms, the fitting procedure,
the metrics, the bucket definitions, and the pass bar. No threshold,
bar, or bucket is changed after results are seen.

## 1. Question and hypothesis

Expected possessions is currently the plain mean of the two teams'
AdjT (`backtest.expected_poss`). OT games distort AdjT and margins:
an OT game contributes 45-plus minutes of possessions and points to
ratings that are supposed to describe 40-minute games. Hypothesis:
pulling expected possessions toward the slower team's tempo, and
rescaling OT games to 40 minutes in the fit season, reduces the
big-favorite bias (the model under-calls large margins from both
ends) and lowers spread MAE on the frozen pair.

## 2. Frozen pair

Fit: 2024-25, `played_d1(load_games("2024-25"))`, league-average
prior, prior weight 300 possessions, solver home court 0.0.
Test: 2025-26, `played_d1` for win/loss (n=5,752 expected),
`with_spread` subset for spread metrics (n=4,766 expected).
Home court in every prediction: 5.33 pts/100 poss
(`predict.HOME_COURT`), none on a neutral floor.
Win probabilities everywhere in the experiment scoring use the
locked T=1.5 logistic, a=0.100, b=0.099. Temperature is monotonic,
so it cannot change accuracy or spread MAE; it only sets Brier
and log loss.

## 3. Baseline reproduction gate

Before any arm runs, reproduce the filed baseline with the shipped
code, unmodified:
- `spread_backtest.evaluate` with shipped `predict_margin`:
  spread MAE 10.39, bias +0.38, edge cover 50.6% at 3+ pts.
- `backtest.run()` (cross-fitted logistic, T=1.0 as shipped):
  accuracy 0.670, Brier 0.2102, log loss 0.6074.
Tolerances: spread MAE plus or minus 0.02, bias plus or minus 0.02,
Brier plus or minus 0.001, log loss plus or minus 0.001, accuracy
plus or minus 0.002, edge cover plus or minus 0.5 points.
If the baseline does not reproduce inside these tolerances, stop
and report why. No arm is run.
Note: the experiment baseline for paired arm comparisons is the
same margins scored with the T=1.5 win probs. Its Brier and log
loss are therefore expected near 0.2047 and 0.5913 (the review's
T=1.5 numbers), not 0.2102 and 0.6074. Both are reported, labeled,
so the paired deltas are on the same footing.

## 4. Arms (frozen pair, each run separately)

All pace arms change only the expected-possessions term in a copy
of the `margin_model` formula. The per-100 term, home court, and
ratings are identical to the baseline. Let th = home AdjT,
ta = away AdjT, mean = (th + ta) / 2.

- (a) Slower-team tempo: expected poss = min(th, ta).
- (b) Geometric mean: expected poss = sqrt(th * ta).
- (c) Fitted blend on the slower team: expected poss =
  w * min(th, ta) + (1 - w) * mean, with w fitted as in section 5.
  w = 0 is the baseline mean, w = 1 is arm (a).
- (d) OT rescaling of fit-season games only: for each fit game with
  `overtime` true and `periods` = p, scale factor
  f = 40 / (40 + 5 * (p - 2)). Multiply home_score, away_score,
  and the box-score stats fga, fta, orb, tov in home_stats and
  away_stats by f. Regulation games are untouched. Test games are
  predicted as usual and scored against their actual final
  margins. The winner of a rescaled game is unchanged (f > 0).
  Mechanism note, stated in advance: scaling scores and stats by
  the same f leaves per-game efficiencies (points per possession)
  unchanged; the arm works purely by downweighting OT games'
  possession counts in the solver and in tempo. OT games are
  325 of the 2024-25 file (268 one-OT, 46 two-OT, 10 three-OT,
  1 four-OT), so the headline effect of this arm alone is
  expected to be small.
- Joint: best pace arm (by frozen-pair spread MAE improvement,
  arms (a), (b), (c)) plus OT rescaling (d).

Implementation: pace variants are new margin functions in the
experiment script only, monkeypatched onto
`spread_backtest.predict_margin` for the spread evaluation.
No shipped file is edited. The OT arm passes transformed fit
games to the shipped `evaluate` and `solve`.

## 5. Fitting the blend weight (arm c)

w is fitted on fit-season cross-fitted pairs only, never on the
test season. Procedure: for each w in {0, 0.25, 0.5, 0.75, 1.0},
build cross-fitted margins over the 2024-25 season with
`backtest.cross_fitted_margins` (chronological half split, home
court 5.33) using the blend margin function at that w, and score
spread MAE of those margins against actual fit-season margins.
Pick the w with the lowest cross-fitted MAE. Tie-break, fixed in
advance: if two values are within 0.02 MAE of each other, pick
the smaller w (closer to the baseline). The full grid table is
reported. w is fitted once, then frozen for the test-season run.

## 6. Metrics (every arm, frozen pair and rolling)

Win/loss on all test games: accuracy, Brier, log loss (T=1.5).
Spread on the with-spread subset: spread MAE, bias (mean
predicted minus actual), market MAE for reference, edge cover
at 2, 3, and 5 pts with n. Bucket bias by predicted-margin bucket
(section 8). Paired standard errors vs the baseline on the same
games for the MAE difference, the Brier difference, and the
accuracy difference: SE = SD(per-game paired difference) /
sqrt(n), with the paired t statistic. Edge cover is reported as
a rate with n; pick sets differ across arms because the edge
depends on the prediction, so no paired SE is claimed for cover.

## 7. Predicted-margin bucket bias (definition, fixed in advance)

Buckets are on the absolute predicted home margin |pred|:
0-3, 3-7, 7-14, 14-21, 21+ points. Two bias columns are reported
per bucket:
- raw bias: mean(pred - actual) in the bucket.
- favorite-direction bias: mean(sign(pred) * (pred - actual)),
  where sign(pred) is +1 for a predicted home favorite and -1
  for a predicted away favorite. A negative favorite-direction
  bias means the favorite was under-called (compression);
  zero means no compression in that bucket. This sign convention
  is what makes the bucket test meaningful: raw bias mixes
  home and away favorites and partly cancels.
The pooled big-favorite set is |pred| >= 14 (the 14-21 and 21+
buckets combined).

## 8. Pass bar (fixed in advance, per arm)

An arm passes only if all three conditions hold on the frozen
pair:
1. Spread MAE improves by at least 0.10 points vs baseline
   (arm MAE <= baseline MAE - 0.10).
2. Bucket biases move in the right direction: the
   favorite-direction bias magnitude |bias_fav| in the pooled
   |pred| >= 14 set strictly decreases vs baseline, and neither
   the 14-21 nor the 21+ bucket's |bias_fav| increases by more
   than 0.5 points.
3. Guardrail from the lab's cap-20 precedent (a spread-only win
   with Brier worse stays out): Brier (T=1.5) worsens by no more
   than 0.001 vs baseline, and accuracy drops by no more than
   0.002 vs baseline.
The joint arm is judged by the same bar vs baseline. No arm is
adopted on live data alone, and no bar is re-run or re-cut after
seeing results.

## 9. Rolling test (fresh, within 2025-26)

Run the best arm, if any, plus the no-change rolling baseline.
Best arm = largest frozen-pair spread MAE improvement among
(a), (b), (c), (d), and joint; ties broken by larger Brier
improvement. If no arm improves frozen MAE at all, the best arm
is still run on rolling as a diagnostic, but a rolling win alone
cannot pass a failed arm.
Design: weekly origins 20251120, 20251127, 20251204, 20251211,
20251218, 20251225, 20260101, 20260108, 20260115, 20260122,
20260129, 20260205, 20260212, 20260219, 20260226, 20260305,
20260312, 20260319, 20260326 (19 origins). For each origin:
fit on 2025-26 played-D1 games with date <= origin,
league-average prior, prior weight 300; predict played-D1 games
with origin < date <= origin + 7 days. Windows are consecutive
and non-overlapping, so no game is scored twice. OT arm
mechanics carry over: fit games transformed, test games as usual.
Report the same metrics as section 6, pooled over all windows,
with paired standard errors vs the rolling baseline. The rolling
test is a confirmation check, not a second bite at the pass bar:
an arm passes only on the frozen pair (section 8).

## 10. Analysis rules

- Report every arm, pass or fail, with full numbers. No
  cherry-picked thresholds: edge cover is reported at 2, 3, and
  5 pts only, the pre-registered set.
- No re-running with different bars, buckets, or blend grids
  after seeing results. If a result looks odd, report it and
  check the code, do not re-tune.
- If nothing passes, say so plainly and recommend leaving the
  shipped code unchanged.
