# Uncertainty and analytic probabilities, Dec 17, 2026

Batch B research, Dec 17, 2026. Update the same day: Ron approved the Net landing range for team pages, implemented in `landing_range.py` with the flat GP-bucket SDs pooled from the two cross-season directions below. Cover/over probabilities remain rejected and are not displayed. No Monte Carlo, no betting grade. Script: `uncertainty_calibration.py`. Tests: `test_uncertainty_calibration.py`, `test_landing_range.py`.

Pre-stated display bar for probabilities: held-out Brier below 0.25 (the market-implied 50% forecast) and every calibration bucket with n >= 100 within about 5 points of its mean predicted probability.

## 1. Net uncertainty

Method: ridge-equivalent posterior SE for Net (margin per 100 possessions, prior SD tau = 7.0 Net points, sigma from each snapshot's residuals), plus an empirical landing SD for snapshot Net minus end-of-season Net by games-played bucket, scaled per team by SE relative to its bucket. Prior: previous season regressed 0.85, flat weight 450 possessions (live noshrinkw600 mean weight is about 462; the informed-share scaling is not available point-in-time for past seasons, so this is an approximation).

End-of-season Net is not truth. It is the same estimator with more games and the same prior, so it shares the early games. Landing coverage answers where the published number will end up, which is the display question. It does not answer where true strength sits; the raw ridge SE is the true-strength scale and is wider.

### Snapshot scale

| Season | Snapshot | Teams | Median GP | Mean ridge SE | SD of move to end Net | Mean abs move | Raw SE 80% coverage vs end |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2024-25 | 20241201 | 364 | 7 | 5.07 | 4.21 | 3.40 | 87.9% |
| 2024-25 | 20241215 | 364 | 9 | 4.65 | 3.59 | 2.85 | 90.4% |
| 2024-25 | 20250105 | 364 | 13 | 4.23 | 2.77 | 2.25 | 94.8% |
| 2024-25 | 20250126 | 364 | 19 | 3.76 | 1.98 | 1.58 | 98.6% |
| 2024-25 | 20250216 | 364 | 25 | 3.45 | 1.27 | 1.02 | 99.7% |
| 2025-26 | 20251201 | 365 | 7 | 5.01 | 3.95 | 3.09 | 89.3% |
| 2025-26 | 20251215 | 365 | 10 | 4.61 | 3.40 | 2.67 | 91.5% |
| 2025-26 | 20260105 | 365 | 14 | 4.15 | 2.90 | 2.29 | 92.3% |
| 2025-26 | 20260126 | 365 | 19 | 3.72 | 2.04 | 1.64 | 98.9% |
| 2025-26 | 20260216 | 365 | 25 | 3.43 | 1.26 | 0.99 | 100.0% |

Raw ridge SE intervals cover the end rating far more than 80% of the time, more so later in the season. That is the shared-data effect above, not proof the SE is wrong about true strength. Shown as a landing range, the raw SE would be too wide and would get more too wide as the season goes.

### Landing SD, fitted on one season, tested on the other

Team-snapshot rows are pooled across the five snapshots, so the same team appears up to five times; rows are not independent. Coverage is for snapshot Net plus/minus z times landing SD containing end-of-season Net.

Fit 2024-25, test 2025-26:

| GP bucket | Rows | Mean landing SD | 50% cov | 80% cov | 95% cov | Raw SE 80% cov |
| --- | --- | --- | --- | --- | --- | --- |
| <=6 | 131 | 4.06 | 53.4% | 79.4% | 94.7% | 88.5% |
| 7-9 | 398 | 3.92 | 54.0% | 81.4% | 94.7% | 89.4% |
| 10-12 | 290 | 3.27 | 49.0% | 83.1% | 95.5% | 92.8% |
| 13-16 | 297 | 2.72 | 48.5% | 83.2% | 93.9% | 93.3% |
| 17-21 | 353 | 1.90 | 48.2% | 76.8% | 92.6% | 98.9% |
| 22+ | 356 | 1.28 | 54.5% | 80.6% | 94.7% | 100.0% |

Pooled 2024-25 to 2025-26: 50% coverage 51.2%, 80% 80.8%, 95% 94.3%; standardized move SD 1.002 (1.000 is exact). Raw SE pooled 80% coverage 94.4%.

Fit 2025-26, test 2024-25:

| GP bucket | Rows | Mean landing SD | 50% cov | 80% cov | 95% cov | Raw SE 80% cov |
| --- | --- | --- | --- | --- | --- | --- |
| <=6 | 145 | 4.10 | 51.0% | 82.1% | 94.5% | 91.0% |
| 7-9 | 415 | 3.81 | 44.1% | 78.3% | 94.0% | 88.2% |
| 10-12 | 270 | 3.14 | 48.5% | 78.1% | 94.1% | 92.2% |
| 13-16 | 290 | 2.82 | 51.4% | 82.8% | 94.8% | 94.1% |
| 17-21 | 353 | 2.05 | 49.3% | 83.0% | 97.2% | 99.2% |
| 22+ | 347 | 1.28 | 49.9% | 82.1% | 94.5% | 99.7% |

Pooled 2025-26 to 2024-25: 50% coverage 48.6%, 80% 80.9%, 95% 94.9%; standardized move SD 1.001 (1.000 is exact). Raw SE pooled 80% coverage 94.3%.

Connectivity check: within a GP bucket the ridge SE still varies by possessions and schedule links. Comparing the SE-scaled landing SD with a flat bucket SD on the held-out season (mean Gaussian negative log likelihood of the move, lower is better):

| Direction | Flat bucket NLL | SE-scaled NLL | Held-out SE range |
| --- | --- | --- | --- |
| 2024-25 to 2025-26 | 2.3449 | 2.3428 | 3.21 to 5.65 |
| 2025-26 to 2024-25 | 2.3599 | 2.3593 | 3.26 to 5.68 |

The SE scaling helps only slightly. Most of the signal is games played; possessions and connectivity are a small per-team adjustment on top, which is still worth keeping because it is free once the covariance is computed and it orders teams correctly inside a bucket.

### What a display would look like in mid-December

| Season | Snapshot | Median GP | Median 80% landing width, Net points | Median 80% rank-range width, places |
| --- | --- | --- | --- | --- |
| 2024-25 | 20241215 | 9 | 9.3 | 80 |
| 2025-26 | 20251215 | 10 | 8.7 | 68 |

Verdict on uncertainty: the landing interval is honest cross-season at 50/80/95% in both directions, by GP bucket, with no bucket badly off. Display recommendation: Net plus/minus the 80% landing half-width, labeled as an end-of-season range (for example, Net +12.0 plus/minus 4.1, 80% end-of-season range), on team pages or behind a how-to-read note first. Do not display a rank range: at mid-December it is dozens of places wide for a typical team, which reads as broken even though it is honest. Do not label the landing range as a confidence interval for true strength; the raw ridge SE is that scale and is wider. If only one number can be shown on the main table, show the plus/minus landing half-width, not the rank range.

## 2. Margin and total residual SD

Weekly walk-forward predictions, ratings from games strictly before each snapshot, prior as above. Residual is actual minus predicted.

| Season | Target | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- | --- |
| 2024-25 | margin | 5759 | 9.09 | +0.16 | 11.64 |
| 2024-25 | total | 5759 | 13.28 | -0.20 | 16.95 |
| 2025-26 | margin | 5752 | 9.27 | -0.26 | 11.77 |
| 2025-26 | total | 5752 | 14.09 | +0.38 | 17.70 |

Cross-season interval transfer (sigma fitted on one season, interval coverage on the other; this needs no market line, so both directions are possible):

| Direction | Target | Train SD | 50% cov | 80% cov | 95% cov |
| --- | --- | --- | --- | --- | --- |
| 2024-25 to 2025-26 | margin | 11.64 | 50.5% | 80.8% | 94.4% |
| 2024-25 to 2025-26 | total | 16.95 | 47.5% | 78.9% | 94.4% |
| 2025-26 to 2024-25 | margin | 11.77 | 52.1% | 81.9% | 94.9% |
| 2025-26 to 2024-25 | total | 17.70 | 54.0% | 82.3% | 96.0% |

Dependence checks, pooled both seasons. Residual SD by bucket, with correlation of absolute residual against the bucket variable:

Margin residual by absolute predicted margin:

| Bucket | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- |
| 0-3 | 2971 | 9.10 | +0.10 | 11.42 |
| 3-7 | 3305 | 9.13 | -0.42 | 11.72 |
| 7-14 | 3348 | 8.86 | -0.45 | 11.39 |
| 14+ | 1887 | 9.98 | +1.09 | 12.56 |

Margin residual by expected possessions:

| Bucket | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- |
| <65 | 125 | 7.39 | -1.40 | 9.14 |
| 65-68 | 3784 | 9.02 | -0.18 | 11.44 |
| 68-71 | 6541 | 9.24 | +0.04 | 11.79 |
| 71+ | 1061 | 9.60 | +0.00 | 12.31 |

Total residual by predicted total:

| Bucket | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- |
| <135 | 425 | 12.37 | -0.42 | 15.85 |
| 135-145 | 3890 | 13.47 | -0.16 | 17.14 |
| 145-155 | 5543 | 13.73 | +0.09 | 17.33 |
| 155+ | 1653 | 14.37 | +0.78 | 18.12 |

Total residual by expected possessions:

| Bucket | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- |
| <65 | 125 | 12.62 | -6.11 | 14.94 |
| 65-68 | 3784 | 13.40 | -2.32 | 16.74 |
| 68-71 | 6541 | 13.65 | +0.84 | 17.30 |
| 71+ | 1061 | 15.02 | +4.79 | 18.36 |

Margin residual by mean games played of the two teams (season stage):

| Bucket | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- |
| <5 | 2154 | 10.10 | +1.82 | 12.86 |
| 5-10 | 1718 | 9.34 | +0.25 | 11.96 |
| 10-20 | 3673 | 9.00 | -0.95 | 11.41 |
| 20+ | 3966 | 8.79 | -0.37 | 11.07 |

Total residual by mean games played of the two teams:

| Bucket | Games | MAE | Bias | Residual SD |
| --- | --- | --- | --- | --- |
| <5 | 2154 | 14.38 | +1.27 | 18.32 |
| 5-10 | 1718 | 13.38 | -0.20 | 16.97 |
| 10-20 | 3673 | 13.63 | -0.25 | 17.26 |
| 20+ | 3966 | 13.48 | -0.12 | 16.97 |

- Corr(|margin residual|, abs predicted margin) = +0.039
- Corr(|margin residual|, expected possessions) = +0.040
- Corr(|margin residual|, mean GP) = -0.061
- Corr(|total residual|, predicted total) = +0.028
- Corr(|total residual|, expected possessions) = +0.035
- Corr(|total residual|, mean GP) = -0.025

Read: residual SD is not constant, but the dependence is modest. Margin SD is higher early (mean GP under 5) and in big predicted margins (14+), and rises with expected possessions. Total SD rises with predicted total and possessions. The sharper total pattern is bias by possessions: low-possession games are over-predicted and high-possession games under-predicted, which a sigma scaling would not fix. A single sigma per target is a reasonable first approximation for interval coverage (cross-season coverage above is close to nominal), but any future probability work should let sigma grow with possessions and shrink as games accumulate, and should not expect that to create an edge against the market.

## 3. Analytic cover and over probabilities

Market lines exist only for 2025-26, so cover/over events cannot be cross-season tested in both directions. Designs used: (A) naive sigma from 2024-25 walk-forward residuals, tested on 2025-26 events; (B) naive sigma from one chronological half of 2025-26, tested on the other, both directions; (C) shrunk slope fit on one half of 2025-26, tested on the other, both directions. Reverse-half directions are stability checks, not forward tests. Pushes are excluded; none occur, because every 2025-26 line on file is a half-point line. Line coverage is also thin early in 2025-26, so the first chronological half has far fewer line events than the second. Event is home covers / game goes over; the pick-side rate is the same information flipped when the signal is negative.

2025-26 split date 20260114: first half 2832 walk-forward games, second half 2920.

Tie-out to the known walk-forward total test: on the 4790 2025-26 games with a total line, this weekly version has model total MAE 13.92 vs line MAE 13.34, lean rate 49.7% (known daily version: 13.9 vs 13.3, 49.8%).

| Event | Design | n | Fit | Brier | Log loss | Base-rate Brier | Market 50% Brier | Pick-side rate | Bar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cover | A naive, sigma 2024-25 to 2025-26 events | 4766 | sigma 11.64 | 0.2564 | 0.7066 | 0.2500 | 0.2500 | 49.6% | fail |
| cover | B naive, 2025-26 first to second half | 2919 | sigma 12.25 | 0.2541 | 0.7016 | 0.2500 | 0.2500 | 50.3% | fail |
| cover | B naive, 2025-26 second to first half (reverse) | 1847 | sigma 11.23 | 0.2600 | 0.7145 | 0.2500 | 0.2500 | 48.5% | fail |
| cover | C shrunk, 2025-26 first to second half | 2919 | alpha +0.07, beta -0.106, noise SD 11.38 | 0.2501 | 0.6934 | 0.2500 | 0.2500 | 50.3% | fail |
| cover | C shrunk, 2025-26 second to first half (reverse) | 1847 | alpha -0.27, beta -0.086, noise SD 11.02 | 0.2501 | 0.6933 | 0.2500 | 0.2500 | 48.5% | fail |
| over | A naive, sigma 2024-25 to 2025-26 events | 4790 | sigma 16.95 | 0.2627 | 0.7205 | 0.2500 | 0.2500 | 49.7% | fail |
| over | B naive, 2025-26 first to second half | 2919 | sigma 18.20 | 0.2588 | 0.7117 | 0.2503 | 0.2500 | 50.0% | fail |
| over | B naive, 2025-26 second to first half (reverse) | 1871 | sigma 17.14 | 0.2663 | 0.7289 | 0.2507 | 0.2500 | 49.4% | fail |
| over | C shrunk, 2025-26 first to second half | 2919 | alpha +0.59, beta -0.008, noise SD 17.02 | 0.2507 | 0.6946 | 0.2503 | 0.2500 | 50.0% | fail |
| over | C shrunk, 2025-26 second to first half (reverse) | 1871 | alpha +0.41, beta +0.142, noise SD 16.70 | 0.2507 | 0.6945 | 0.2507 | 0.2500 | 49.4% | fail |

Log loss for the market-implied 50% forecast is 0.6931 on every row. Base rate is the training event rate applied to the test set (0.5000 where the training season has no lines, design A).

Calibration, cover, A naive, sigma 2024-25 to 2025-26 events (sigma 11.64, pushes excluded: 0):

| Predicted | n | Mean predicted | Actual | Gap |
| --- | --- | --- | --- | --- |
| 0.0%-35.0% | 113 | 30.3% | 53.1% | +22.8 pts |
| 35.0%-40.0% | 201 | 37.9% | 46.8% | +8.9 pts |
| 40.0%-45.0% | 547 | 42.8% | 49.5% | +6.7 pts |
| 45.0%-50.0% | 1031 | 47.7% | 50.0% | +2.3 pts |
| 50.0%-55.0% | 1286 | 52.5% | 48.1% | -4.5 pts |
| 55.0%-60.0% | 957 | 57.3% | 48.3% | -9.0 pts |
| 60.0%-65.0% | 447 | 62.1% | 51.9% | -10.2 pts |
| 65.0%-100.0% | 184 | 68.1% | 53.8% | -14.3 pts |

Calibration, cover, C shrunk, 2025-26 first to second half (alpha +0.07, beta -0.106, noise SD 11.38, pushes excluded: 0):

| Predicted | n | Mean predicted | Actual | Gap |
| --- | --- | --- | --- | --- |
| 45.0%-50.0% | 1481 | 49.4% | 49.4% | -0.1 pts |
| 50.0%-55.0% | 1438 | 50.6% | 48.9% | -1.7 pts |

Calibration, over, A naive, sigma 2024-25 to 2025-26 events (sigma 16.95, pushes excluded: 0):

| Predicted | n | Mean predicted | Actual | Gap |
| --- | --- | --- | --- | --- |
| 0.0%-35.0% | 332 | 29.1% | 49.4% | +20.3 pts |
| 35.0%-40.0% | 333 | 37.7% | 53.5% | +15.8 pts |
| 40.0%-45.0% | 543 | 42.7% | 50.5% | +7.7 pts |
| 45.0%-50.0% | 723 | 47.6% | 46.1% | -1.5 pts |
| 50.0%-55.0% | 897 | 52.5% | 48.7% | -3.7 pts |
| 55.0%-60.0% | 855 | 57.5% | 46.2% | -11.3 pts |
| 60.0%-65.0% | 587 | 62.3% | 53.2% | -9.2 pts |
| 65.0%-100.0% | 520 | 69.5% | 49.4% | -20.1 pts |

Calibration, over, C shrunk, 2025-26 first to second half (alpha +0.59, beta -0.008, noise SD 17.02, pushes excluded: 0):

| Predicted | n | Mean predicted | Actual | Gap |
| --- | --- | --- | --- | --- |
| 50.0%-55.0% | 2919 | 51.4% | 48.0% | -3.3 pts |

Pick-side check, cover, design A naive, by absolute edge in points:

| Abs signal | n | Naive implied pick prob | Actual pick rate |
| --- | --- | --- | --- |
| 0-1 | 1644 | 51.7% | 49.3% |
| 1-2 | 1322 | 55.0% | 48.5% |
| 2-3 | 890 | 58.4% | 49.6% |
| 3+ | 910 | 64.3% | 51.6% |

Pick-side check, over, design A naive, by absolute gap in points:

| Abs signal | n | Naive implied pick prob | Actual pick rate |
| --- | --- | --- | --- |
| 0-2 | 1530 | 52.3% | 51.0% |
| 2-4 | 1318 | 56.9% | 48.4% |
| 4-7 | 1222 | 62.3% | 48.6% |
| 7+ | 720 | 70.9% | 51.5% |

### Verdict on probabilities

Naive analytic probabilities fail the pre-stated bar. Design A Brier: cover 0.2564, over 0.2627, both against 0.2500 for saying 50% every time. The reason is visible in the pick-side tables: the naive formula treats the whole edge/gap as real signal, so a few points of disagreement becomes a confident pick probability, while the actual pick rate stays near 50%. That matches the known record: no proven spread edge, and total leans at 49.8% in the earlier walk-forward test with model total MAE 13.9 vs close 13.3. This weekly walk-forward reproduces that picture (see residual table and pick-side rates).

Shrunk diagnostic, cover, first half fit: beta -0.106 (each point of edge predicted -0.106 points of actual minus market), alpha +0.07, noise SD 11.38; held-out second-half Brier 0.2501, bar fail.
Shrunk diagnostic, over, first half fit: beta -0.008 (each point of gap predicted -0.008 points of actual minus market), alpha +0.59, noise SD 17.02; held-out second-half Brier 0.2507, bar fail.

The shrunk versions also fail the bar, and they get close only by saying almost 50% every time. For cover the fitted slope is the wrong sign to present as a model probability (it would fade the model's own edge). That is not a display-worthy probability; it is a restatement of no proven edge. Recommendation: do not display cover or over probabilities from edge/gap. Keep showing edge/gap in points with the honest record next to it. Revisit only if a forward sample, scored the same way, shows a positive slope and held-out Brier below 0.25 with calibration inside about 5 points.

## Blockers and limits

- No market lines for 2024-25, so cover/over calibration cannot be cross-season in both directions. Within-season halves are the substitute, and the reverse half is only a stability check.
- Lines in the 2025-26 games file are the ESPN post-game pickcenter spread/total, provider and capture time not recorded, so they are not verified closing lines and not a line anyone is shown to have been able to bet.
- Prior weight is flat 450, not the live informed-share scaling, and walk-forward refits are weekly, not daily. Both are approximations stated up front; the total numbers still land on the known walk-forward picture.
- Uncertainty rows repeat teams across snapshots, so pooled coverage has fewer independent observations than the row count suggests. Per-bucket coverage in both directions is the check that matters.
- Tau = 7.0 is a fixed prototype constant, not fitted. The landing calibration absorbs its scale cross-season; the raw ridge SE would move if tau moved.

Reproduce: `python3 uncertainty_calibration.py` writes this file. Tests: `python3 test_uncertainty_calibration.py`.
