# Results: defense-specific prior test (Phase 2, recommendation 2)

Date: December 2, 2026. Author role: quant subagent.
Pre-registration: `comparisons/phase2_defense_prereg.md` (written
before any test in this experiment was run). Experiment script:
`comparisons/phase2_defense_experiment.py`. Raw numbers:
`/tmp/phase2_defense_out.json` (also printed in full in
`/tmp/phase2_defense_run.log`).
Source: deep review section 8 recommendation 2 and section 11
item 9. No shipped code was edited. Nothing was pushed.

## Verdict, in one paragraph

No pass. No defense-specific setting beats the symmetric baseline
on Brier on either test, and every arm moves the big-favorite
bucket bias the wrong way or not at all. The stronger defense
prior does shave 0.02 to 0.03 points off frozen-pair spread MAE,
but it worsens Brier and log loss significantly on the same
games, which is exactly the cap-experiment failure mode the
pre-registration said voids a pass. On the rolling test the
mult arms are worse on every metric. The regression arms are
flat to slightly worse on Brier with a statistically zero MAE
change. Recommendation: leave the code unchanged. Do not adopt
any defense prior weight multiplier or defense regression value
from this test.

## 1. Baseline reproduction check (passed)

Frozen pair, mult 1.0, T=1.5 logistic (a=0.100, b=0.099):
accuracy 0.6700, Brier 0.2047, log loss 0.5913, spread MAE 10.39,
model bias +0.38, edge cover 50.6% at 3+ pts (n=3,104). This
matches the published numbers exactly: spread MAE 10.39, bias
+0.38, cover 50.6%, accuracy 0.670, and the T=1.5 Brier/log loss
0.2047/0.5913 from the deep review. The untempered check also
reproduces: with the exact crossfit logistic fitted by
backtest.py (a=0.1526, b=0.1500, home court 5.3259 from fit
residuals), Brier is 0.2102 and log loss 0.6074, exactly the
published values. (The rounded constants quoted in the review,
a=0.150, b=0.148, give 0.2099/0.6063; the 0.0003 gap is rounding
in the quoted constants, not a reproduction failure, as the
exact refit shows.) All solves converged. Frozen fit: 5,759
games, league OffEff 106.97, tempo 67.88. Test: 5,752 win/loss
games, 4,766 with a market spread. Market MAE 8.86, market bias
+0.19 on the same 4,766 games.

## 2. Frozen pair: mult grid (league-average prior, prior_weight=300)

Win probs use T=1.5 (a=0.100, b=0.099). Paired deltas are arm
minus baseline on the same games, with paired standard errors.

| Arm | Acc | Brier | Log loss | Spread MAE | Bias | Cover 2 / 3 / 5 pts |
| --- | --- | --- | --- | --- | --- | --- |
| mult 1.0 (baseline) | 0.6700 | 0.2047 | 0.5913 | 10.39 | +0.38 | 50.6% (3,634) / 50.6% (3,104) / 49.6% (2,103) |
| mult 1.5 | 0.6693 | 0.2049 | 0.5921 | 10.37 | +0.31 | 50.7% (3,619) / 50.3% (3,108) / 49.6% (2,100) |
| mult 2.0 | 0.6692 | 0.2052 | 0.5930 | 10.35 | +0.25 | 50.5% (3,622) / 50.1% (3,114) / 50.0% (2,096) |

Paired deltas vs baseline, frozen pair:

| Arm | dBrier (SE) | 95% CI | dLogLoss (SE) | dAcc (SE) | dSpreadMAE (SE) | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| mult 1.5 | +0.0002 (0.0001) | [+0.0001, +0.0003] | +0.0009 (0.0002) | -0.0007 (0.0011) | -0.020 (0.005) | [-0.031, -0.010] |
| mult 2.0 | +0.0005 (0.0001) | [+0.0002, +0.0007] | +0.0017 (0.0003) | -0.0009 (0.0015) | -0.034 (0.010) | [-0.053, -0.015] |

Read: both mult arms improve spread MAE by a real but small
amount (0.02 and 0.03 points, CIs exclude zero) while making
Brier and log loss significantly worse (CIs exclude zero on
the wrong side). The pass bar needed dBrier at most -0.002;
the observed deltas are +0.0002 and +0.0005, about 0.0022 to
0.0025 short of the bar and in the wrong direction. Accuracy
is flat to slightly down. Edge cover is flat (50.1 to 50.7%
at 3 pts, vs 50.6% baseline, all far below the 52.4%
breakeven). This is the cap-experiment failure mode named in
the pre-registration: a spread-MAE-only gain with Brier worse
stays out.

### Frozen-pair bias by predicted-margin bucket

Buckets are on |predicted home margin|. Model bias is mean
(predicted minus actual). Mean |bias| across the 14-21 and
21+ buckets is the pre-registered bucket criterion.

| Arm | 0-3 (n) | 3-7 (n) | 7-14 (n) | 14-21 (n) | 21+ (n) | Mean |bias| 14-21 and 21+ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mult 1.0 | -0.94 (1,301) | -0.20 (1,435) | +1.54 (1,429) | +2.61 (435) | -0.04 (166) | 1.33 |
| mult 1.5 | -0.97 (1,336) | -0.05 (1,455) | +1.44 (1,413) | +2.15 (417) | -0.58 (145) | 1.37 |
| mult 2.0 | -0.86 (1,376) | -0.08 (1,482) | +1.36 (1,389) | +1.94 (392) | -1.26 (127) | 1.60 |

Two things to note. First, the frozen-pair bucket pattern does
not match the pre-registered expectation: the 14-21 bucket bias
is +2.61, meaning the model OVER-calls favorites it predicts
by 14-21 points, while the 21+ bucket bias is near zero
(-0.04). The compression pattern by predicted margin is not
the same shape as the compression pattern by market spread
(home by 21+ bias -7.05 in the review), because the two
bucketings select different games. Second, the mult arms do
shrink the 14-21 bias toward zero (+2.61 to +2.15 to +1.94),
but they push the 21+ bias negative (-0.04 to -0.58 to -1.26),
so the pre-registered mean |bias| across the two big buckets
gets worse (1.33 to 1.37 to 1.60). The bucket criterion fails
on the frozen pair for both arms. The small buckets do not
worsen by more than 0.5 points of absolute bias in any arm,
so the small-bucket guard is not the binding failure; Brier
and the big-bucket mean are.

## 3. Rolling test with a real prior (the fresh test)

Design as pre-registered. Prior built once from full-season
2024-25 ratings: solve 2024-25 (league-average prior,
prior_weight=300), take adj_o/adj_d/adj_t and league averages
(league OffEff 106.97, tempo 67.88, 364 teams). Prior value:
AdjO regressed 0.85 toward league in every arm; AdjD regressed
0.85 (baseline and mult arms), 0.75, or 0.65 by arm; tempo
regressed 0.70 in every arm. Teams with no 2024-25 rating get
league average. prior_weight=600 flat for every team (global
solve argument, no per-team weight in the entries). This is
deliberately simpler than the live noshrinkw600 prior: no
informed-share weighting, so the test isolates the defense
constants. Weekly origins Nov 20, 2025 through Jan 29, 2026
(11 origins), fit on games played up to the origin, predict
the next 7 days. Pooled n=3,180 games (2,958 with a market
spread); the 7-day windows are disjoint, so no game is scored
twice. Market MAE 8.92, market bias +0.25 on the spread subset
(same for all arms, as expected). All 55 solves converged.

Per-origin counts: Nov 20 train 764, test 351 (spread 150);
Nov 27 train 1,115, test 270 (252); Dec 4 train 1,385, test
228 (226); Dec 11 train 1,613, test 245 (245); Dec 18 train
1,858, test 192 (192); Dec 25 train 2,050, test 196 (196);
Jan 1 train 2,246, test 351 (351); Jan 8 train 2,597, test
345 (345); Jan 15 train 2,942, test 339 (339); Jan 22 train
3,281, test 315 (315); Jan 29 train 3,596, test 348 (347).

| Arm | Acc | Brier | Log loss | Spread MAE | Bias | Cover 2 / 3 / 5 pts |
| --- | --- | --- | --- | --- | --- | --- |
| baseline (mult 1.0, reg 0.85) | 0.7123 | 0.1865 | 0.5497 | 9.20 | +0.61 | 49.7% (1,290) / 52.4% (757) / 50.7% (213) |
| mult 1.5 | 0.7123 | 0.1875 | 0.5522 | 9.24 | +0.57 | 49.2% (1,359) / 51.7% (816) / 53.6% (265) |
| mult 2.0 | 0.7082 | 0.1883 | 0.5544 | 9.28 | +0.55 | 49.2% (1,436) / 50.2% (916) / 50.8% (319) |
| reg 0.75 | 0.7145 | 0.1866 | 0.5502 | 9.19 | +0.56 | 49.9% (1,301) / 53.0% (759) / 50.0% (208) |
| reg 0.65 | 0.7151 | 0.1868 | 0.5508 | 9.19 | +0.52 | 50.0% (1,309) / 51.9% (763) / 49.8% (199) |

Paired deltas vs baseline, rolling test:

| Arm | dBrier (SE) | 95% CI | dLogLoss (SE) | dAcc (SE) | dSpreadMAE (SE) | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| mult 1.5 | +0.0010 (0.0002) | [+0.0006, +0.0014] | +0.0026 (0.0004) | +0.0000 (0.0023) | +0.041 (0.010) | [+0.021, +0.061] |
| mult 2.0 | +0.0019 (0.0003) | [+0.0013, +0.0025] | +0.0047 (0.0007) | -0.0041 (0.0031) | +0.084 (0.017) | [+0.050, +0.118] |
| reg 0.75 | +0.0001 (0.0001) | [+0.0000, +0.0003] | +0.0005 (0.0002) | +0.0022 (0.0013) | -0.007 (0.005) | [-0.016, +0.002] |
| reg 0.65 | +0.0003 (0.0001) | [+0.0001, +0.0006] | +0.0012 (0.0003) | +0.0028 (0.0018) | -0.008 (0.009) | [-0.025, +0.009] |

Read: the mult arms are worse on every metric on the rolling
test, and the worsening grows with the multiplier (Brier
+0.0010 at 1.5x, +0.0019 at 2.0x; spread MAE +0.04 and +0.08).
Unlike the frozen pair, there is no MAE gain here at all to
trade against the Brier loss. The regression arms are
statistically flat: Brier +0.0001 and +0.0003 (CIs at or
above zero), log loss slightly worse, spread MAE -0.007 and
-0.008 with CIs covering zero, accuracy +0.002 to +0.003 with
CIs covering zero. Nothing in either regression arm is within
reach of the -0.002 Brier bar, and the point estimates are on
the wrong side of zero.

### Rolling-test bias by predicted-margin bucket

| Arm | 0-3 (n) | 3-7 (n) | 7-14 (n) | 14-21 (n) | 21+ (n) | Mean |bias| 14-21 and 21+ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | +0.90 (753) | +0.44 (855) | +1.43 (865) | -0.37 (313) | -2.22 (172) | 1.30 |
| mult 1.5 | +0.90 (778) | +0.50 (857) | +1.25 (855) | -0.29 (309) | -2.67 (159) | 1.48 |
| mult 2.0 | +1.08 (790) | +0.40 (852) | +1.07 (854) | -0.27 (306) | -2.66 (156) | 1.47 |
| reg 0.75 | +0.80 (762) | +0.73 (868) | +1.23 (860) | -0.43 (308) | -3.19 (160) | 1.81 |
| reg 0.65 | +0.94 (771) | +0.64 (870) | +1.14 (864) | -0.45 (300) | -3.94 (153) | 2.20 |

Here the big-bucket pattern is the expected compression shape
(21+ bias -2.22, under-calling big favorites), and every test
arm makes it worse: the 21+ bias goes from -2.22 to -2.67,
-2.66, -3.19, and -3.94. Shrinking defense harder compresses
ratings further, so big favorites get under-called more, which
is the opposite of the hypothesis. The mean |bias| across the
two big buckets rises from 1.30 to 1.47-2.20 in every arm. The
bucket criterion fails on the rolling test for all four arms.
Small buckets move by at most 0.29 points of absolute bias in
any arm, inside the 0.5 guard.

## 4. Pass/fail vs the pre-registered bar

Primary bar (frozen pair): paired dBrier at most -0.002 AND
big-bucket mean |bias| decreases. Adoption bar: primary pass
on the frozen pair AND no failure on the rolling test
(pooled dBrier at most 0 with same-direction bucket movement).
Guards: log loss worsening over 0.001 or accuracy drop over
0.002 voids a pass.

| Arm | Frozen dBrier | Frozen buckets | Rolling dBrier | Rolling buckets | Verdict |
| --- | --- | --- | --- | --- | --- |
| mult 1.5 | +0.0002 (fail) | 1.33 to 1.37 (fail) | +0.0010 (fail) | 1.30 to 1.48 (fail) | FAIL both tests |
| mult 2.0 | +0.0005 (fail) | 1.33 to 1.60 (fail) | +0.0019 (fail) | 1.30 to 1.47 (fail) | FAIL both tests |
| reg 0.75 | not run (league-average prior) | not run | +0.0001 (fail) | 1.30 to 1.81 (fail) | FAIL |
| reg 0.65 | not run (league-average prior) | not run | +0.0003 (fail) | 1.30 to 2.20 (fail) | FAIL |

No arm passes on either test. The mult arms additionally trip
the spirit of the log-loss guard on the rolling test (mult 2.0
worsens log loss by +0.0047) and the frozen-pair Brier guard
in the wrong direction. No thresholds were re-scanned, no bars
were changed after seeing results, and all arms are reported.

## 5. Interpretation

The SD gap that motivated the test (AdjD 6.42 vs AdjO 7.50)
does not imply defense is over-shrunk. The evidence here says
the opposite: the solver already shrinks defense about as much
as the data supports, and shrinking it harder costs Brier on
both tests. Two details support that reading. First, the
damage scales with the dose: Brier worsens monotonically from
mult 1.0 to 1.5 to 2.0 on both tests, and the 21+ bucket bias
worsens monotonically with the regression dose on the rolling
test (-2.22 to -3.19 to -3.94). Second, the frozen-pair MAE
gain (0.02 to 0.03) does not survive the fresh test, where the
same arms lose 0.04 to 0.08 of MAE; the frozen MAE gain looks
like the fit-season-specific artifact it is, not a real
improvement. The regression arms are the cleanest null in the
file: near-zero effects on every metric, with Brier point
estimates on the wrong side of zero and CIs that exclude any
improvement close to the -0.002 bar.

One honest caveat: the rolling test uses a simplified prior
(prior_weight=600 flat, no informed-share weighting) rather
than the live noshrinkw600 construction, as pre-registered.
That simplification affects the level of every arm equally
and cannot manufacture the dose-response pattern above, but
a defense prior tested inside the exact live prior would be a
different experiment, not a rerun of this one. Given that all
four arms fail in the same direction on two independent tests,
rerunning inside the live prior is not justified by this
evidence.

## 6. Recommendation

Leave the code unchanged. Do not add a defense prior weight
multiplier or a defense-specific regression constant to the
solver defaults. The test-only knob
`defense_prior_weight_mult` stays test-only. If within-season
recency (recommendation 1) is adopted later, this question may
be revisited on top of it, per the review, but the burden is
on new evidence: the current evidence is a consistent, dosed
failure, not a near miss.
