# Recency experiment: fit 2025-26, predict 2026-27 to date, prior weight 300, linear recency 0.5 to 1.0

Fit 2025-26 (5752 games, league-average prior, prior weight 300 possessions, recency ON linear 0.5 to 1.0), predict 2026-27 (463 games). Home court 4.77 pts/100 poss from fit-season residuals only, logistic a=0.116 b=0.144 cross-fitted on the fit season only. Test teams missing from fit ratings: 1. Home teams won 79.7% of test games (63.7% in the fit season).

## Scores, primary metric Brier (lower is better)

| Predictor | Accuracy | Brier | Log loss |
| --- | --- | --- | --- |
| solver | 0.801 | 0.1356 | 0.4232 |
| last_season_net | 0.782 | 0.1557 | 0.4833 |
| always_home | 0.797 | 0.1874 | 0.5652 |

## Calibration (solver, test season)

| Predicted home win | Games | Mean predicted | Actual home win rate |
| --- | --- | --- | --- |
| 10-20% | 5 | 0.161 | 0.400 |
| 20-30% | 5 | 0.253 | 0.400 |
| 30-40% | 22 | 0.355 | 0.500 |
| 40-50% | 20 | 0.444 | 0.500 |
| 50-60% | 28 | 0.557 | 0.500 |
| 60-70% | 57 | 0.655 | 0.684 |
| 70-80% | 73 | 0.752 | 0.795 |
| 80-90% | 100 | 0.857 | 0.880 |
| 90-100% | 153 | 0.951 | 0.948 |

## Spread (test games with a market line)

n=463, model MAE 11.56, market MAE 9.00, model bias -4.59, market bias -0.36, model vs market MAE 6.49.

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 377 | 47.5% |
| 3 pts | 327 | 47.1% |
| 5 pts | 254 | 46.9% |

By market-spread size:

| Market line | Games | Model MAE | Market MAE | Model bias |
| --- | --- | --- | --- | --- |
| away by 14+ | 1 | 27.74 | 14.50 | +27.74 |
| away by 7-14 | 13 | 12.15 | 9.42 | +8.60 |
| away by 0-7 | 59 | 8.46 | 8.53 | -0.75 |
| home by 0-7 | 74 | 8.52 | 7.96 | +0.17 |
| home by 7-14 | 88 | 9.53 | 8.23 | -0.55 |
| home by 14-21 | 80 | 12.41 | 9.06 | -6.61 |
| home by 21+ | 148 | 14.90 | 10.06 | -11.19 |

Cross-fitted margin slope, actual on predicted, fit season only: 1.113. A slope above 1 means raw margins are compressed and need stretching.

