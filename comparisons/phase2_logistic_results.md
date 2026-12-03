# Results: logistic refit test (Phase 2, recommendation 5)

Date: December 2, 2026. Pre-registration:
`comparisons/phase2_logistic_prereg.md`. Script: `/tmp/phase2_logistic.py`.
Full numeric output: `/tmp/phase2_logistic_out.json`. No shipped code
was edited, nothing was pushed, no live 2026-27 data was used.

## Verdict: FAIL

The refit fails both prongs of the pre-registered bar, so it is not
adopted. The current live setting (crossfit logistic with T=1.5)
stays as is, with its selection-bias caveat intact. This test did
not fix that bias; it showed the bias cannot be fixed this way.

## Baseline reproduction: passed

`backtest.run` with crossfit calibration, prior weight 300, solver
home court 0.0, reproduced the filed baseline exactly on the
2025-26 test season (n=5,752):

- T=1.0: accuracy 0.6700, Brier 0.2102, log loss 0.6074,
  60-90% gap +0.0874
- T=1.5: accuracy 0.6700, Brier 0.2047, log loss 0.5913,
  60-90% gap +0.0133

Both match the review to the fourth decimal. Fit-season home court
re-estimated at 5.3259, matching the adopted 5.33.

One discrepancy to record: the task brief states the current
crossfit logistic as a=0.150, b=0.148, but the code reproduces
a=0.1526, b=0.1500 (printed as 0.153, 0.150). The Brier numbers
reproduce exactly either way, so the gate passes, but the brief's
coefficients appear to be rounded from an older run. All numbers
below use the code's reproduced values.

## Refit logistic and time-blocked CV

Cross-fitted pairs from 2024-25: n=5,759, dates 20241104 to
20250407, outcome check against the source games passed. Four
chronological blocks of 1439 to 1440 games each.

### CV table: held-out Brier by temperature

| Fold | Held-out dates | n held | Fold (a, b) | T=1.0 | T=1.25 | T=1.5 | T=1.75 | T=2.0 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 20241104 to 20241207 | 1440 | (0.009, 0.163) | 0.1967 | 0.1969 | 0.1988 | 0.2013 | 0.2040 |
| 1 | 20241207 to 20250116 | 1440 | (0.141, 0.145) | 0.1837 | 0.1865 | 0.1902 | 0.1942 | 0.1979 |
| 2 | 20250116 to 20250215 | 1439 | (0.268, 0.147) | 0.2056 | 0.2040 | 0.2047 | 0.2064 | 0.2085 |
| 3 | 20250215 to 20250407 | 1440 | (0.189, 0.146) | 0.1931 | 0.1943 | 0.1969 | 0.2000 | 0.2031 |
| Mean | | | | 0.1948 | 0.1954 | 0.1977 | 0.2005 | 0.2034 |

Chosen T: 1.0 (lowest mean held-out Brier, 0.1948). Mean held-out
Brier rises monotonically with T, so on fit-season held-out data
there is no temperature at all: the untempered logistic is best.
Only fold 2 preferred any tempering (T=1.25, by 0.0016), and the
other three folds preferred T=1.0 outright.

Refit logistic on all cross-fitted pairs: a=0.1526, b=0.1500.
This is identical to the current crossfit logistic, which is
expected: it is the same construction on the same pairs. The
refit changes no coefficient; the only thing the test could
change was temperature, and the fit-season CV says T=1.0.

Side observation: fold intercepts vary widely (0.009 to 0.268)
while slopes are stable (0.145 to 0.163). The intercept
instability across blocks is worth noting for any future
calibration work, but it was not a pre-registered question and
nothing is concluded from it here.

## Test-season comparison (2025-26, n=5,752)

| Version | Accuracy | Brier | Log loss | 60-90% gap (n) |
| --- | --- | --- | --- | --- |
| Refit, T=1.0 (chosen) | 0.6700 | 0.2102 | 0.6074 | +0.0874 (n=2,806) |
| Current, T=1.0 | 0.6700 | 0.2102 | 0.6074 | +0.0874 (n=2,806) |
| Current, T=1.5 | 0.6700 | 0.2047 | 0.5913 | +0.0133 (n=3,044) |

The refit with chosen T is byte-identical in scoring to baseline
T=1.0: paired Brier difference refit minus T=1.0 is +0.0000
(SE 0.0000). Paired Brier refit minus T=1.5 is +0.0055
(SE 0.0007), so the refit is significantly worse than T=1.5 on
the test season.

Secondary check on the with-market-spread subset (n=4,766,
from `spread_backtest.evaluate` rows):

| Version | Accuracy | Brier | Log loss | 60-90% gap (n) |
| --- | --- | --- | --- | --- |
| Refit, T=1.0 | 0.6450 | 0.2240 | 0.6425 | +0.1008 (n=2,392) |
| Current, T=1.5 | 0.6450 | 0.2166 | 0.6198 | +0.0310 (n=2,487) |
| Current, T=1.0 | 0.6450 | 0.2240 | 0.6425 | +0.1008 (n=2,392) |

Same story on the subset: the refit equals T=1.0 and loses to
T=1.5 on Brier, log loss, and gap.

## Pass/fail vs the pre-registered bar

The bar required BOTH on the test season (n=5,752):

1. Refit Brier beats T=1.0 Brier (0.2102). Result: 0.2102,
   a tie, not a beat. FAIL.
2. Refit 60-90% gap smaller than the crossfit baseline of
   +0.087. Result: +0.0874, not smaller. FAIL.

A Brier win with the gap not improved would already have been
a fail; here neither prong passes.

## Calibration tables, test season (n=5,752)

### Refit T=1.0 (identical to current T=1.0)

| Bucket | n | Mean pred | Actual | Gap |
| --- | --- | --- | --- | --- |
| 0-10% | 29 | 0.069 | 0.172 | -0.103 |
| 10-20% | 115 | 0.157 | 0.270 | -0.112 |
| 20-30% | 246 | 0.259 | 0.374 | -0.115 |
| 30-40% | 375 | 0.352 | 0.448 | -0.096 |
| 40-50% | 533 | 0.451 | 0.484 | -0.033 |
| 50-60% | 706 | 0.550 | 0.547 | +0.003 |
| 60-70% | 857 | 0.650 | 0.585 | +0.065 |
| 70-80% | 966 | 0.752 | 0.674 | +0.078 |
| 80-90% | 983 | 0.848 | 0.732 | +0.116 |
| 90-100% | 942 | 0.948 | 0.904 | +0.043 |

The S-shape is fully present: underconfident below 50%,
overconfident from 60% up.

### Current T=1.5

| Bucket | n | Mean pred | Actual | Gap |
| --- | --- | --- | --- | --- |
| 0-10% | 2 | 0.075 | 0.000 | +0.075 |
| 10-20% | 37 | 0.165 | 0.162 | +0.003 |
| 20-30% | 126 | 0.257 | 0.317 | -0.061 |
| 30-40% | 408 | 0.356 | 0.380 | -0.024 |
| 40-50% | 725 | 0.454 | 0.487 | -0.033 |
| 50-60% | 1097 | 0.551 | 0.564 | -0.013 |
| 60-70% | 1221 | 0.649 | 0.632 | +0.017 |
| 70-80% | 1100 | 0.746 | 0.715 | +0.032 |
| 80-90% | 723 | 0.846 | 0.867 | -0.021 |
| 90-100% | 313 | 0.933 | 0.978 | -0.045 |

T=1.5 flattens the S-shape on the test season, which is why it
wins there, but it was selected on this same season, so that win
carries the selection bias the review flagged.

## Interpretation

The hypothesis is falsified in this form. Fitting the logistic
on the same cross-fitted 2024-25 margins reproduces the same
coefficients, and time-blocked CV inside the fit season says
the best temperature is none at all (T=1.0, monotone worsening
with T), while the test season says T=1.5. The two seasons
disagree about temperature. That means the test-season
overconfidence that T=1.5 fixes is not visible in fit-season
held-out data, so no fit-season-only procedure can discover
the T=1.5 correction. This is consistent with the review's
other evidence that the overconfidence may be test-set
specific: the fresh test (fit 2025-26, predict 2026-27 to
date) did not reproduce it either.

Two consequences follow. First, the refit as specified cannot
remove the T=1.5 selection bias, because there is no unbiased
fit-season signal pointing to T=1.5. Second, the live
validation trigger from review section 2.3 is now the only
honest way to judge T=1.5: judge it on 2026-27 live scored
games without re-tuning, and fall back to T=1.25 if live
validation disappoints at 500 post-change games. The
section 6.5 live refit (a=-0.027, b=0.134, steeper slope)
remains an unresolved contradiction and was not used here,
per the pre-registration.

## Adoption

Do not adopt the refit. It is identical to the current T=1.0
baseline on every test-season metric and fails the
pre-registered bar on both prongs. No code changes follow
from this test. The live T=1.5 setting stays provisional,
with its selection-bias caveat, until the live 500-game
validation trigger is reached.
