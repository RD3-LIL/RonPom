# Pre-registration: defense-specific prior test (Phase 2, recommendation 2)

Date: December 2, 2026. Author role: quant subagent.
Source: `comparisons/predictions_deep_review_2026-12-02.md`, section 8
recommendation 2 and section 11 item 9.
Status: written BEFORE any test in this experiment was run. No numbers
below come from running the arms in this test; the baseline values
quoted are the published numbers from the deep review and the filed
backtests, reproduced here so the reproduction check is explicit.

## 1. Hypothesis

AdjD spread is narrower than AdjO spread in the fit ratings (SD 6.42
vs 7.50), so defense may be over-shrunk or noisier than offense.
Defense should therefore get a stronger prior (higher prior weight)
or a stronger regression toward the league average than offense.
Expected effect: 0.05 to 0.15 points of spread MAE, mostly in the
big-favorite buckets, where defensive gaps are overstated. Evidence
is medium-low: the SD gap is real, but a gap in spread does not
prove a gap in optimal shrinkage.

## 2. Frozen-pair test

Fit: 2024-25 season, league-average prior (no 2023-24 data exists
for a real prior), prior_weight=300 possessions. Test: 2025-26
season. Win/loss scored on all played D1-vs-D1 test games
(n=5,752 expected); spread scored on test games with a market
spread (n=4,766 expected). Home court in prediction is HOME_COURT
from predict.py (5.33 pts/100 poss, none on a neutral floor).
Win probabilities everywhere use the locked T=1.5 logistic,
a=0.100, b=0.099. The solver knob under test is
`solve(..., defense_prior_weight_mult=<float>)`, which multiplies
the prior weight in the defense update only (default 1.0,
symmetric). No shipped code is edited; the test calls the solver
directly with the knob.

Grid (frozen pair): defense_prior_weight_mult 1.0 (baseline),
1.5, 2.0. The defense prior-value regression arms (0.75, 0.65)
are NOT run on the frozen pair: the frozen fit uses a
league-average prior, so there is no prior value to regress and
the regression knob is meaningless there. Regression arms run
only in the rolling test (section 3).

### Baseline reproduction check (run first, before judging arms)

The baseline arm (mult 1.0) must reproduce the published frozen
pair numbers. Spread metrics: model spread MAE 10.39, model bias
+0.38, edge cover 50.6% at 3+ pts. Win/loss: accuracy 0.670.
Brier and log loss need a temperature note. The published
0.2102 / 0.6074 are the untempered crossfit-logistic values
(a=0.150, b=0.148). With the locked T=1.5 constants used here
(a=0.100, b=0.099), the same baseline margins give Brier about
0.2047 and log loss about 0.5913 (deep review, sections 0 and 5).
Both will be computed and reported for the baseline arm. The
reproduction check passes if spread MAE, bias, accuracy, and
edge cover reproduce to the second decimal, and if the
untempered Brier/log loss reproduce 0.2102/0.6074 while the
T=1.5 Brier/log loss reproduce about 0.2047/0.5913. The pass
bar below is a paired delta, so it is unaffected by which
temperature anchors the level. If the spread metrics or
accuracy do not reproduce, stop and report why; do not proceed
to judge the arms.

## 3. Rolling test with a real prior (the fresh test)

Within 2025-26, weekly origins from November 20, 2025 through
January 29, 2026 inclusive (11 origins: Nov 20, Nov 27, Dec 4,
Dec 11, Dec 18, Dec 25, Jan 1, Jan 8, Jan 15, Jan 22, Jan 29).
At each origin, fit ratings on 2025-26 games played up to that
origin (date <= origin), predict the next 7 days (origin < date
<= origin + 7 days), score. The 7-day windows are disjoint, so
no game is scored twice. Expected scored n is about 3,200 games
(about 290 per week), with the spread subset smaller (only
games with a market spread on file).

Prior construction (built once, before the origins run, and
identical for every origin and every arm except for the
regression constant under test):
- Solve the full 2024-25 season (league-average prior,
  prior_weight=300, default solver settings) and take each
  team's adj_o, adj_d, adj_t, plus the league averages from
  that solve (league OffEff about 107.0, tempo about 67.9).
- Prior value for a team with a 2024-25 rating:
  prior_o = L + r_o * (last_adj_o - L),
  prior_d = L + r_d * (last_adj_d - L),
  prior_t = L_t + 0.70 * (last_adj_t - L_t),
  where L is league OffEff, L_t league tempo, r_o = 0.85 in
  every arm, and r_d = 0.85 in the baseline and mult arms,
  0.75 in the regression-0.75 arm, 0.65 in the regression-0.65
  arm. Tempo regression stays 0.70 in every arm; tempo is not
  under test.
- Teams with no 2024-25 rating get the league average as the
  prior value.
- prior_weight = 600 flat for every team (the global solve
  argument; no per-team weight is put in the prior entries).
  Note this is deliberately simpler than the live noshrinkw600
  prior: no informed-share weighting, because the informed
  share is a live-pipeline quantity and this test isolates the
  defense constants. That simplification is documented here,
  not hidden.
- The prior is a preseason prior: it is built from 2024-25 only
  and never uses 2025-26 games, so no leakage into any origin.

Arms (rolling test): baseline (mult 1.0, regression 0.85),
mult 1.5, mult 2.0, regression 0.75 (mult 1.0), regression 0.65
(mult 1.0). Five arms, each solved separately at each origin.
Same logistic (T=1.5, a=0.100, b=0.099) and same home court
for all arms.

## 4. Metrics reported for every arm on both tests

Brier, log loss, accuracy (win/loss games); spread MAE, model
bias, market MAE (same subset, for reference only, it does not
move across arms); edge cover at 2, 3, and 5 points (own-set
rate and n per arm); model bias by predicted-margin bucket
(section 5). Paired standard errors vs baseline on the same
games for Brier, log loss, accuracy, and spread MAE: per-game
paired differences, SE = SD of the differences / sqrt(n), with
a 95% confidence interval. Edge cover is reported per arm with
its own n and a binomial SE; the cover sets differ across arms
because the predictions differ, so no paired SE is claimed
for cover.

## 5. Bias buckets (defined here, before seeing results)

Buckets are on the absolute predicted home margin, |predicted|:
0-3, 3-7, 7-14, 14-21, 21+ points. Model bias in a bucket is the
mean of (predicted minus actual) over games in that bucket,
reported with n and MAE. Compression toward zero means big
favorites are under-called: in the 21+ bucket (mostly home
favorites) baseline bias is expected to be negative, and in
the 14-21 bucket negative as well. "Bucket-bias movement in
the right direction" means: the mean absolute bias across the
14-21 and 21+ buckets decreases vs baseline. The small buckets
(0-3, 3-7, 7-14) are reported for completeness and must not
worsen by more than 0.5 points of absolute bias each; a gain
bought by wrecking the small buckets is not a pass.

## 6. Pass bar (locked before running)

Primary pass, frozen pair, for an arm: paired Brier improvement
vs baseline of at least 0.002 (paired delta Brier <= -0.002)
AND bucket-bias movement in the right direction as defined in
section 5. Guards (either voids a pass on either test): log
loss worsens by more than 0.001, or accuracy drops by more
than 0.002, or spread MAE worsens. This is the cap-experiment
precedent: a test that wins on one metric and loses on Brier
stays out, and a spread-MAE-only gain with Brier worse stays
out.

Adoption bar (stronger than the primary pass): an arm must
pass the primary bar on the frozen pair AND must not fail on
the rolling test, where failing means pooled paired delta
Brier > 0 (worse than baseline) or the big-bucket mean
absolute bias increases. An arm that passes frozen but fails
rolling is not adopted. An arm that passes both is a candidate
to implement as a solver default, subject to the re-test rule
in section 7.

No cherry-picking: all five arms are reported on both tests
(or, for the frozen pair, all three mult arms), no thresholds
are re-scanned after seeing results, no bars are re-run with
different values. If nothing passes, the result is "no pass"
and the recommendation is to leave the code unchanged.

## 7. Scope notes

- This test does not touch within-season recency (deep review
  recommendation 1). Recency is not adopted, so this test runs
  on the symmetric baseline. If recency is adopted first, the
  defense prior must be re-tested on top of it, not instead of
  it.
- The frozen-pair regression arms are out of scope here for
  the reason in section 2 (league-average prior). The rolling
  test is where regression is tested.
- No live 2026-27 data is used for any decision here. Live
  data may be reported as a sanity check only if a later
  decision asks for it; it is not part of this pass bar.
- Files: this pre-registration, the experiment script
  `comparisons/phase2_defense_experiment.py`, and the results
  in `comparisons/phase2_defense_results.md`. No shipped code
  is edited. Nothing is pushed.
