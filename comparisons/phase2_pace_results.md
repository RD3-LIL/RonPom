# Phase 2 pace and OT results

Date: December 2, 2026. Pre-registered in
`comparisons/phase2_pace_prereg.md` before any test ran. Script:
`comparisons/phase2_pace.py`. Raw numbers:
`comparisons/phase2_pace_raw.json`. No shipped file was edited,
nothing was pushed.

## Verdict

Nothing passes. Every arm fails the pre-registered bar (spread MAE
improvement of at least 0.10 on the frozen pair, plus bucket biases
moving in the right direction, plus the Brier guardrail). The best
arm, the joint arm, gains 0.030 points of spread MAE, less than a
third of the bar. The rolling test does not confirm even that:
the joint arm gains 0.001 points there, with Brier significantly
worse. Recommendation: leave the shipped code unchanged. Do not
adopt any pace variant or OT rescaling.

## Baseline reproduction (gate, passed)

Shipped code, unmodified, reproduced the filed numbers exactly:

| Metric | Reproduced | Filed |
| --- | --- | --- |
| Spread MAE (n=4,766) | 10.385 | 10.39 |
| Bias | +0.382 | +0.38 |
| Edge cover, 3+ pts (n=3,104) | 50.58% | 50.6% |
| Accuracy (n=5,752) | 0.6700 | 0.670 |
| Brier (shipped crossfit logistic, T=1.0) | 0.2102 | 0.2102 |
| Log loss (shipped crossfit logistic, T=1.0) | 0.6074 | 0.6074 |
| Home court | 5.33 | 5.33 |

All six gate tolerances passed. My mean-possession margin copy
matches shipped `predict_margin` exactly (max difference 0.0),
and my solve's margins match the shipped `evaluate` rows exactly
(max difference 0.0). Solver converged (131 iterations baseline,
130 iterations OT-rescaled fit).

Experiment baseline (same margins, T=1.5 win probs a=0.100,
b=0.099): accuracy 0.6700, Brier 0.2047, log loss 0.5913, spread
MAE 10.385, market MAE 8.863. All arm comparisons below are
paired against this baseline.

## Blend weight fit (arm c, fit season only)

Cross-fitted fit-season MAE (n=5,759 pairs) by blend weight w,
where w=0 is the plain mean and w=1 is the slower team's tempo:

| w | Crossfit MAE |
| --- | --- |
| 0.00 | 9.9905 |
| 0.25 | 9.9930 |
| 0.50 | 9.9955 |
| 0.75 | 9.9982 |
| 1.00 | 10.0010 |

MAE rises monotonically with w. Fitted w = 0.0, so arm (c) is
identical to the baseline by construction (all paired differences
exactly zero). The fit-season data says: put no weight on the
slower team at all.

## Frozen pair results (fit 2024-25, test 2025-26)

Win/loss n=5,752, spread n=4,766, win probs T=1.5. Paired
differences are arm minus baseline on the same games; a negative
paired MAE mean is an improvement.

| Arm | Acc | Brier | Log loss | Spread MAE | Bias | MAE gain | Paired MAE mean (SE, t) | Paired Brier mean (SE) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline (mean poss) | 0.6700 | 0.2047 | 0.5913 | 10.385 | +0.382 | - | - | - |
| (a) Slower-team tempo (min) | 0.6697 | 0.2046 | 0.5913 | 10.359 | +0.297 | +0.026 | -0.0263 (0.0033, -7.96) | -0.00006 (0.00004) |
| (b) Geometric mean | 0.6700 | 0.2047 | 0.5913 | 10.385 | +0.380 | +0.001 | -0.0005 (0.00007, -6.95) | -0.00000 (0.00000) |
| (c) Fitted blend (w=0) | 0.6700 | 0.2047 | 0.5913 | 10.385 | +0.382 | 0.000 | 0.0000 (0.0000, 0.00) | 0.00000 (0.00000) |
| (d) OT rescale (fit only) | 0.6692 | 0.2047 | 0.5914 | 10.380 | +0.346 | +0.005 | -0.0049 (0.0012, -4.23) | +0.00003 (0.00002) |
| Joint (a + d) | 0.6683 | 0.2047 | 0.5914 | 10.355 | +0.261 | +0.030 | -0.0305 (0.0040, -7.62) | -0.00002 (0.00005) |

Market MAE is 8.863 on every row (same market lines). Paired
accuracy differences: (a) -0.0003 (SE 0.0003, t -1.00, 2 net
games), (b) 0.0000, (c) 0.0000, (d) -0.0009 (SE 0.0006,
t -1.39, 5 net games), joint -0.0017 (SE 0.0007, t -2.67,
10 net games).

Edge cover (no arm creates an edge; breakeven is 52.4%):

| Arm | 2+ pts (n) | 3+ pts (n) | 5+ pts (n) |
| --- | --- | --- | --- |
| Baseline | 50.55% (3,634) | 50.58% (3,104) | 49.64% (2,103) |
| (a) Min tempo | 50.58% (3,626) | 50.68% (3,104) | 49.66% (2,084) |
| (b) Geomean | 50.55% (3,634) | 50.56% (3,105) | 49.67% (2,104) |
| (c) Blend w=0 | 50.55% (3,634) | 50.58% (3,104) | 49.64% (2,103) |
| (d) OT rescale | 50.58% (3,640) | 50.53% (3,111) | 49.55% (2,101) |
| Joint | 50.52% (3,626) | 50.52% (3,100) | 49.45% (2,077) |

## Bucket bias tables (frozen pair)

Buckets are on |predicted margin|. Raw bias is mean(pred - actual).
Favorite-direction bias is mean(sign(pred) * (pred - actual)):
negative means the favorite was under-called, positive means
over-called, zero means no compression in that bucket.

Baseline:

| |pred| bucket | n | Raw bias | Fav-direction bias |
| --- | --- | --- | --- |
| 0-3 | 1,301 | -0.94 | +0.19 |
| 3-7 | 1,435 | -0.20 | +1.93 |
| 7-14 | 1,429 | +1.54 | +3.89 |
| 14-21 | 435 | +2.61 | +2.85 |
| 21+ | 166 | -0.04 | +0.84 |
| Pooled |pred| >= 14 | 601 | - | +2.30 |

(a) Min tempo:

| |pred| bucket | n | Raw bias | Fav-direction bias |
| --- | --- | --- | --- |
| 0-3 | 1,326 | -0.94 | +0.19 |
| 3-7 | 1,460 | -0.31 | +1.80 |
| 7-14 | 1,405 | +1.63 | +3.85 |
| 14-21 | 420 | +2.22 | +2.34 |
| 21+ | 155 | -0.72 | +0.22 |
| Pooled |pred| >= 14 | 575 | - | +1.77 |

(b) Geomean:

| |pred| bucket | n | Raw bias | Fav-direction bias |
| --- | --- | --- | --- |
| 0-3 | 1,301 | -0.94 | +0.19 |
| 3-7 | 1,435 | -0.20 | +1.93 |
| 7-14 | 1,430 | +1.56 | +3.90 |
| 14-21 | 434 | +2.54 | +2.79 |
| 21+ | 166 | -0.05 | +0.83 |
| Pooled |pred| >= 14 | 600 | - | +2.25 |

(c) Blend w=0: identical to baseline in every bucket.

(d) OT rescale:

| |pred| bucket | n | Raw bias | Fav-direction bias |
| --- | --- | --- | --- |
| 0-3 | 1,306 | -0.94 | +0.15 |
| 3-7 | 1,440 | -0.26 | +1.95 |
| 7-14 | 1,426 | +1.57 | +3.89 |
| 14-21 | 430 | +2.36 | +2.53 |
| 21+ | 164 | -0.01 | +0.89 |
| Pooled |pred| >= 14 | 594 | - | +2.08 |

Joint (a + d):

| |pred| bucket | n | Raw bias | Fav-direction bias |
| --- | --- | --- | --- |
| 0-3 | 1,333 | -0.94 | +0.23 |
| 3-7 | 1,460 | -0.34 | +1.73 |
| 7-14 | 1,406 | +1.53 | +3.77 |
| 14-21 | 416 | +2.24 | +2.29 |
| 21+ | 151 | -0.62 | +0.34 |
| Pooled |pred| >= 14 | 567 | - | +1.77 |

Note on the bucket sign, reported because the pre-registration
assumed the opposite: by predicted-margin buckets the baseline
big-favorite bias is positive (+2.30 pooled), meaning that
conditional on the model predicting a big favorite, the favorite
is over-called on average. That is the opposite sign to the
review's market-spread buckets (home by 21+ bias -7.05), and it
is a conditioning effect: bucketing by the prediction selects
the games where the model was optimistic. The arms shrink the
positive bias toward zero (joint: +2.30 to +1.77), so the
pre-registered magnitude condition was met for (a), (b), (d),
and joint, but the pattern does not show the under-calling
compression the hypothesis aimed at, and the MAE bar fails by
a wide margin, so the verdict is unaffected.

## Pass/fail vs the pre-registered bar

Bar: (1) spread MAE gain >= 0.10, (2) pooled |pred| >= 14
favorite-direction |bias| strictly decreases with neither the
14-21 nor the 21+ bucket's |bias| increasing by more than 0.5,
(3) Brier worsens by no more than 0.001 and accuracy drops by
no more than 0.002.

| Arm | (1) MAE >= 0.10 | (2) Buckets | (3) Brier guardrail | Overall |
| --- | --- | --- | --- | --- |
| (a) Min tempo | Fail (0.026) | Pass | Pass | FAIL |
| (b) Geomean | Fail (0.001) | Pass | Pass | FAIL |
| (c) Blend w=0 | Fail (0.000) | Fail (no change) | Pass | FAIL |
| (d) OT rescale | Fail (0.005) | Pass | Pass | FAIL |
| Joint (a + d) | Fail (0.030) | Pass | Pass | FAIL |

Two honest caveats. First, the MAE gains for (a), (b), (d), and
joint are statistically significant on paired t (t from -4.23
to -7.96), so they are not sampling noise on these games; they
are simply tiny (0.005 to 0.030 points) and far below the 0.10
bar and below any practical relevance. Second, the joint arm's
accuracy drop (10 net games, paired t -2.67) stays inside the
guardrail but points the wrong way.

## Rolling test (fresh, within 2025-26)

Best frozen arm by MAE gain was the joint arm (a + d), so it ran
on rolling. 19 weekly origins, Nov 20, 2025 to Mar 26, 2026,
fit on 2025-26 games up to each origin (league-average prior,
weight 300), predict the next 7 days, pooled, no game scored
twice. All 19 origins converged.

| | Baseline | Joint (a + d) | Paired diff (SE, t) |
| --- | --- | --- | --- |
| Win/loss n | 4,981 | 4,981 | - |
| Accuracy | 0.6960 | 0.6975 | +0.0014 (0.0007, +2.11) |
| Brier | 0.1932 | 0.1935 | +0.00028 (0.00004, +6.30) |
| Log loss | 0.5670 | 0.5679 | - |
| Spread n | 4,759 | 4,759 | - |
| Spread MAE | 9.150 | 9.149 | -0.0009 (0.0036, -0.26) |
| Bias | +0.366 | +0.255 | - |
| Market MAE | 8.861 | 8.861 | - |
| Edge cover 2+ pts | 50.32% (2,184) | 50.37% (2,174) | - |
| Edge cover 3+ pts | 49.84% (1,290) | 49.65% (1,295) | - |
| Edge cover 5+ pts | 49.65% (425) | 50.23% (432) | - |
| Pooled |pred| >= 14 fav bias | -2.39 (n=552) | -2.95 (n=515) | - |

The rolling test does not confirm the frozen-pair gain: MAE gain
0.001 points (paired t -0.26, indistinguishable from zero), and
Brier is significantly worse (+0.00028, t +6.30). The rolling
bucket pattern also runs the other way from the frozen pair:
baseline pooled big-favorite bias is -2.39 here (under-called),
and the joint arm moves it to -2.95, further from zero. Rolling
spread MAE (9.15) is well below frozen MAE (10.39) for both arms
because rolling fits use current-season games, the same
live-vs-backtest gap the review describes; it is not an arm
effect.

## What this means

- The plain mean of AdjT is, for practical purposes, the right
  expected-possessions term. Pulling toward the slower team helps
  by 0.026 points at most (min tempo), the geometric mean by
  0.001, and the fitted blend weight is exactly zero.
- OT rescaling is a near no-op on the headline (0.005 points),
  as the pre-registration anticipated: only 325 of 5,759 fit
  games are OT, and rescaling leaves per-game efficiencies
  unchanged, so it only downweights those games' possession
  counts. It also costs 5 net win picks on the frozen pair.
- The joint arm's 0.030-point frozen gain evaporates on rolling
  (0.001) with Brier worse, so there is no second-test rescue.
- The compression problem the review documents (market-spread
  buckets) is not fixed by pace or OT handling. The mechanism
  lives in the ratings, as the review concludes, not in the
  possessions term.

## Methods notes

- First script run completed the frozen pair, then crashed on
  the rolling summary because my rolling rows lacked the
  `neutral_site` key the shipped `summarize` reads. Fixed by
  adding that field (one line, two places), re-ran the whole
  script from scratch. Frozen-pair numbers were identical across
  both runs (MAE 10.359 / 10.385 / 10.380 / 10.355), so the
  re-run changed nothing except completing the rolling test.
- OT counts: 325 OT games in the 2024-25 fit season (268 one-OT,
  46 two-OT, 10 three-OT, 1 four-OT) and 325 in the 2025-26 test
  season. Test games were never rescaled; only fit games were,
  and only for arms (d) and joint.
- The blend weight was fitted on fit-season cross-fitted pairs
  only (n=5,759), never on the test season. No threshold, bar,
  or bucket was changed after results were seen.
