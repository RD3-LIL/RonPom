# Pre-registration: logistic refit test (Phase 2, recommendation 5)

Date: December 2, 2026. Written BEFORE any test in this task was run.
Task: recommendation 5 from `predictions_deep_review_2026-12-02.md`
(section 8 rec 5, section 6.5, section 11 item 10).

## Question

Does fitting the logistic on 2024-25 with proper cross-validation,
then re-scanning temperature only on fit-season data, produce a
calibration that generalizes to 2025-26 without the selection bias
in the current T=1.5, which was picked by scanning on the 2025-26
test season?

## Hypothesis

The calibration S-shape is an artifact of applying a half-season
crossfit logistic to full-season ratings, not a property of the
margins. A refit built from 2024-25 only, with temperature chosen
by time-blocked cross-validation inside 2024-25, should beat the
T=1.0 baseline on the 2025-26 test season and shrink the 60-90%
calibration gap, without ever touching the test season during
fitting or temperature selection.

## Frozen pair

Fit season 2024-25, test season 2025-26. Win/loss scoring on all
D1 test games (n=5,752 expected). Secondary check on the
with-market-spread subset (n=4,766 expected). No live 2026-27
data is used anywhere in this test, and nothing is re-tuned on
live data.

## Current baseline (to reproduce first)

Cross-fitted logistic on 2024-25: a=0.150, b=0.148. Live
temperature T=1.5 gives a=0.100, b=0.099. On the 2025-26 test
season, as filed in the review:

- T=1.0: Brier 0.2102, log loss 0.6074, 60-90% gap +0.087
- T=1.5: Brier 0.2047, log loss 0.5913, 60-90% gap +0.013

Gate: the baseline must reproduce T=1.0 Brier 0.2102 and T=1.5
Brier 0.2047 on the test season (n=5,752) to within 0.001. If it
does not reproduce, stop and report why. No further work happens
until the baseline reproduces.

## Method, step by step

1. Cross-fitted fit-season pairs. Call
   `backtest.cross_fitted_margins` on the 2024-25 D1 games with
   `margin_model`, solver home court 0.0, hc equal to the
   fit-season direct home-court estimate (expected 5.33, record
   the actual value), prior weight 300, no margin cap. This is
   the same construction that produced the current (0.150, 0.148).
   Each pair is a (predicted margin, home-win outcome) with no
   in-sample leakage. The test season is never touched here.
2. Dates for the pairs. `cross_fitted_margins` returns pairs
   without dates, so reconstruct them deterministically: it sorts
   fit games by (date, event_id), splits in half, and returns
   second-half games first, then first-half games, each in sorted
   order. Assign dates by replicating that exact order. Verify
   the reconstruction by checking the pair count equals the fit
   game count and the date range matches the fit season.
3. Time-blocked cross-validation for temperature. Sort the
   cross-fitted pairs chronologically by game date and split
   into 4 contiguous blocks, as equal in size as possible. For
   each held-out block: fit the logistic with
   `backtest.fit_logistic` on the other three blocks combined,
   then scan temperature T in {1.0, 1.25, 1.5, 1.75, 2.0} on the
   held-out block, where applying T means dividing (a, b) by T,
   and score each T by Brier on the held-out block. Pick T by
   the lowest mean held-out Brier across the 4 folds. Ties are
   broken toward the smaller T.
4. Final refit. Fit the logistic with `backtest.fit_logistic` on
   ALL cross-fitted pairs from 2024-25. Record the refit (a, b).
   This is the candidate logistic; the temperature applied to it
   is the T chosen in step 3, and only that T.
5. Test-season evaluation. Solve full-season 2024-25 ratings
   (prior weight 300, solver home court 0.0), predict 2025-26
   margins with `backtest.margin_model` at the fit-season hc,
   outcome is home win (actual margin greater than 0). Also
   compute the same metrics on the with-spread subset from
   `spread_backtest.evaluate` rows (predicted margin, actual
   margin, outcome is actual greater than 0) as a secondary
   check. Report for each version (refit with chosen T, current
   T=1.5, current T=1.0): Brier, log loss, accuracy, and the
   60-90% calibration gap.
6. Calibration gap definition. Pool the 60-70%, 70-80%, and
   80-90% predicted-probability buckets: gap equals mean
   predicted probability minus mean actual win rate over all
   games in those three buckets pooled, computed from
   unrounded probabilities. Same definition as the review.

## Pass bar (fixed before seeing results)

The refit passes only if BOTH hold on the 2025-26 test season
(n=5,752):

- Refit Brier beats T=1.0 Brier (0.2102).
- Refit 60-90% calibration gap is smaller than the crossfit
  baseline of +0.087.

A win on Brier with the gap not improved is a FAIL. A gap
improvement with Brier not beating T=1.0 is a FAIL. No
thresholds are cherry-picked and no bars are re-run after
seeing results.

## Adoption rule

Adopt the refit only if it passes the bar above. If it passes,
adoption still requires the live validation trigger from review
section 2.3 (judge on 2026-27 live predictions without
re-tuning; fallback T=1.25 if live validation disappoints).
This test does not change any shipped code and does not push
anything.

## What is NOT done

- No fitting or temperature scanning on the 2025-26 test season.
- No fitting on live 2026-27 scored games (the section 6.5
  live refit, a=-0.027, b=0.134, is in-sample and points the
  other way from T=1.5; that contradiction stays unresolved
  and is not settled here).
- No solver change, no margin rescaling, no new features.
- No re-running with different bars, folds, or temperature
  grids after seeing results.
