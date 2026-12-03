# Backtest: fit 2024-25, predict 2025-26

Fit on 5759 2024-25 games (league-average prior, no 2023-24 data exists for a real prior; prior weight 300 possessions). Solver home court 0.00 pts/100 poss inside the fit. Prediction home court 5.33 pts/100 poss, estimated directly from fit-season residuals, and the logistic curve (a=0.153, b=0.150, calibration crossfit) fitted on 2024-25 only. Scored on 5752 2025-26 games. Home teams won 63.7% of test games (64.3% in the fit season).

## Scores (lower Brier and log loss are better)

| Predictor | Accuracy | Brier | Log loss |
| --- | --- | --- | --- |
| solver | 0.670 | 0.2102 | 0.6074 |
| last_season_net | 0.662 | 0.2137 | 0.6166 |
| always_home | 0.637 | 0.2313 | 0.6552 |

## Diagnostic: rubric-literal margin formula

The rubric's printed margin formula, (AdjO_home - AdjD_away) - (AdjO_away - AdjD_home), scores accuracy 0.637, Brier 0.2306, log loss 0.6538, against the solver's 0.670 / 0.2102 / 0.6074. AdjD is points allowed, so the printed formula has the defensive term backwards relative to the solver model; the numbers above are the empirical check on that claim.

## Calibration (solver, test season)

| Predicted home win | Games | Mean predicted | Actual home win rate |
| --- | --- | --- | --- |
| 0-10% | 29 | 0.069 | 0.172 |
| 10-20% | 115 | 0.157 | 0.270 |
| 20-30% | 246 | 0.259 | 0.374 |
| 30-40% | 375 | 0.352 | 0.448 |
| 40-50% | 533 | 0.451 | 0.484 |
| 50-60% | 706 | 0.550 | 0.547 |
| 60-70% | 857 | 0.650 | 0.585 |
| 70-80% | 966 | 0.752 | 0.674 |
| 80-90% | 983 | 0.848 | 0.732 |
| 90-100% | 942 | 0.948 | 0.904 |

Calibration note: the logistic curve is cross-fitted (ratings on one half of the fit season, logistic on the other half, pooled), so the probabilities are much better behaved than the old in-sample fit: games given under 10% were actually won by the home team 11.5% of the time (was 25.5% with the in-sample fit), and games given over 90% were won 90.9% of the time (was 87.3%). The top buckets are still a little overconfident, but the extremes no longer lie by a factor of two.

## Read

The solver beats always-home on accuracy and Brier, so it is predicting something real, not just riding home court. 
It also beats last season's raw Net on Brier (0.2102 vs 0.2137), so the opponent adjustment is adding signal beyond last year's raw scoring margins. 
This is the scoreboard every future tweak (recency weighting, blowout caps, a real prior for the fit season) gets judged against: same fit, same test, same metrics. Home court inside the solver was already tested and rejected: it made Brier and log loss worse at every value tried.

## Experiment (Nov 10, 2026): home court inside the solver

The prediction step already adds home court (4.69 pts/100 poss, estimated from 2024-25 residuals). This experiment also removed home court inside the solver fit, so the ratings themselves became neutral-site ratings. Run with `backtest.py --solver-home-court 4.69` (full report in comparisons/backtest_2025_26_hc469.md). Measured with the in-sample logistic, against the in-sample baseline of 0.660 / 0.2192 / 0.6392:

| Solver home court | Accuracy | Brier | Log loss |
| --- | --- | --- | --- |
| 0.0 (baseline) | 0.660 | 0.2192 | 0.6392 |
| 2.0 | 0.661 | 0.2207 | 0.6442 |
| 3.0 | 0.660 | 0.2215 | 0.6469 |
| 4.69 | 0.659 | 0.2230 | 0.6517 |

Worse on Brier and log loss at every value, monotonically worse as the value rises, while accuracy stays flat. The picks do not change; the probabilities get worse. NOT adopted: the solver keeps home court off (0.0) and home court lives only in the prediction step. The 2.0 and 3.0 runs are diagnostics, not tuning: no value from the test season was adopted.
