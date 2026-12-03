# Recency experiment: fit 2024-25, predict 2025-26, prior weight 300, linear recency 0.5 to 1.0

Fit 2024-25 (5759 games, league-average prior, prior weight 300 possessions, recency ON linear 0.5 to 1.0), predict 2025-26 (5752 games). Home court 5.16 pts/100 poss from fit-season residuals only, logistic a=0.061 b=0.160 cross-fitted on the fit season only. Test teams missing from fit ratings: 1. Home teams won 63.7% of test games (64.3% in the fit season).

## Scores, primary metric Brier (lower is better)

| Predictor | Accuracy | Brier | Log loss |
| --- | --- | --- | --- |
| solver | 0.667 | 0.2121 | 0.6131 |
| last_season_net | 0.661 | 0.2142 | 0.6177 |
| always_home | 0.637 | 0.2313 | 0.6552 |

## Calibration (solver, test season)

| Predicted home win | Games | Mean predicted | Actual home win rate |
| --- | --- | --- | --- |
| 0-10% | 36 | 0.070 | 0.083 |
| 10-20% | 118 | 0.156 | 0.305 |
| 20-30% | 245 | 0.255 | 0.380 |
| 30-40% | 382 | 0.352 | 0.435 |
| 40-50% | 530 | 0.452 | 0.513 |
| 50-60% | 724 | 0.550 | 0.557 |
| 60-70% | 835 | 0.650 | 0.578 |
| 70-80% | 989 | 0.751 | 0.683 |
| 80-90% | 1027 | 0.850 | 0.733 |
| 90-100% | 866 | 0.946 | 0.901 |

## Spread (test games with a market line)

n=4766, model MAE 10.39, market MAE 8.86, model bias -0.18, market bias +0.19, model vs market MAE 5.38.

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3637 | 50.5% |
| 3 pts | 3111 | 50.2% |
| 5 pts | 2127 | 49.7% |

By market-spread size:

| Market line | Games | Model MAE | Market MAE | Model bias |
| --- | --- | --- | --- | --- |
| away by 14+ | 55 | 11.49 | 7.66 | +7.93 |
| away by 7-14 | 342 | 10.76 | 8.75 | +5.73 |
| away by 0-7 | 1110 | 10.19 | 8.88 | +2.87 |
| home by 0-7 | 1669 | 10.10 | 8.82 | +0.05 |
| home by 7-14 | 1035 | 10.01 | 8.68 | -2.48 |
| home by 14-21 | 346 | 11.08 | 9.21 | -5.57 |
| home by 21+ | 209 | 13.60 | 9.98 | -9.80 |

Cross-fitted margin slope, actual on predicted, fit season only: 1.153. A slope above 1 means raw margins are compressed and need stretching.

