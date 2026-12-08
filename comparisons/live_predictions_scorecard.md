# Live predictions scorecard

Scored 1603 live games so far. Each row is one game, the latest forecast before tipoff, matched to its final score after the game. A game predicted in several dated files is scored once, from its freshest forecast, so the log counts games, not forecasts.
Excluded 2 row(s) whose market line was captured after tipoff, so the line was not knowable before the game: South Dakota State Jackrabbits at Idaho State Bengals (20261120, line captured 2026-11-20T21:00:25.978608+00:00, tipoff 2026-11-20T21:00Z); Santa Clara Broncos at Illinois State Redbirds (20261123, line captured 2026-11-24T00:06:46.805284+00:00, tipoff 2026-11-24T00:00Z).

## Headline (live, vs the 2025-26 backtest baseline)

| Metric | Live | Backtest baseline |
| --- | --- | --- |
| Accuracy | 74.0% (n=1603) | 67.0% |
| Brier | 0.1674 | 0.2102 |
| Log loss | 0.4951 | 0.6074 |
| Spread MAE, model (all scored) | 10.39 (n=1603) | - |
| Spread MAE, model (games with a line only) | 10.00 (n=512) | - |
| Spread MAE, market | 9.76 (n=512) | - |

Model vs market MAE must be read on the same games: the same-subset row above is the comparable one. On this run that gap is 0.24 (10.00 vs 9.76), not the smaller gap the old all-games-vs-market-subset comparison implied.

## Edge cover (does disagreeing with the market pay?)

| Min disagreement | Games | Model cover rate | z vs breakeven | One-sided p | Full-season backtest |
| --- | --- | --- | --- | --- | --- |
| 2 pts | 268 | 56.7% | +1.41 | 0.079 | 50.5% (n=3634) |
| 3 pts | 188 | 52.7% | +0.07 | 0.472 | 50.6% (n=3104) |
| 5 pts | 92 | 55.4% | +0.58 | 0.280 | 49.6% (n=2103) |

Breakeven at -110 is 52.4%. None of the live edge rates is significant at p < 0.05 on its sample size (see the z and p columns), and the full-season backtest (fit 2024-25, predict 2025-26, thousands of games) is about 50% at every threshold: no edge. The live rates are a small, home-heavy early-season sample, not a finding. The bar for calling anything an edge is a threshold covering above breakeven out of sample on at least 500 games, with a mechanism behind it and a recalibrated win probability.

## Overall spread record (morning line, close line backfill where morning is missing)

All spread picks, effective: 50.8% (814 of 1602 games). Morning line when we have one, DraftKings close from the game summary when we do not. The close usually moved a point or two from the morning line, usually in the smart direction, so this is a little tougher than a morning-only score. Paper portfolio stays morning-only.

| Min disagreement | Games | Model cover rate | z vs breakeven | One-sided p | Full-season backtest |
| --- | --- | --- | --- | --- | --- |
| 2 pts | 974 | 50.3% | -1.31 | 0.904 | 50.5% (n=3634) |
| 3 pts | 737 | 49.1% | -1.78 | 0.963 | 50.6% (n=3104) |
| 5 pts | 413 | 48.9% | -1.42 | 0.922 | 49.6% (n=2103) |

## Trap games

9 trap games scored (9 with a market line to judge cover). Underdog covered 6 of 9 and won 0 of 9 outright. No cover rate is quoted as a headline below 10 scored trap games: the sample is too small for a percentage to mean anything. 95% CI 36%-97%. Trap stays a watch list, not a pick.

## Live calibration (predicted vs actual home win rate)

Predicted home-win probability buckets vs the actual home win rate, split by the logistic version the forecast was made with. Only 359 scored games use the current T=1.5 calibration (adopted Nov 29, 2026); until 500 post-change games exist, live calibration is unvalidated, and the pooled table is dominated by pre-change forecasts. The 60-90% overconfidence in the pooled table is mostly those pre-change forecasts; the post-change rows are too few to judge the current calibration yet.

| Logistic version | Predicted home win | Games | Mean predicted | Actual home win rate |
| --- | --- | --- | --- | --- |
| T=1.5 (a=0.102, b=0.100) | 10-20% | 3 | 0.166 | 0.333 |
| T=1.5 (a=0.102, b=0.100) | 20-30% | 4 | 0.291 | 0.750 |
| T=1.5 (a=0.102, b=0.100) | 30-40% | 23 | 0.361 | 0.304 |
| T=1.5 (a=0.102, b=0.100) | 40-50% | 35 | 0.462 | 0.343 |
| T=1.5 (a=0.102, b=0.100) | 50-60% | 70 | 0.552 | 0.486 |
| T=1.5 (a=0.102, b=0.100) | 60-70% | 63 | 0.646 | 0.683 |
| T=1.5 (a=0.102, b=0.100) | 70-80% | 80 | 0.751 | 0.762 |
| T=1.5 (a=0.102, b=0.100) | 80-90% | 42 | 0.852 | 0.952 |
| T=1.5 (a=0.102, b=0.100) | 90-100% | 39 | 0.939 | 1.000 |
| pre-T1.5 (a=0.153, b=0.150) | 0-10% | 2 | 0.092 | 0.500 |
| pre-T1.5 (a=0.153, b=0.150) | 10-20% | 13 | 0.157 | 0.077 |
| pre-T1.5 (a=0.153, b=0.150) | 20-30% | 42 | 0.254 | 0.405 |
| pre-T1.5 (a=0.153, b=0.150) | 30-40% | 69 | 0.350 | 0.304 |
| pre-T1.5 (a=0.153, b=0.150) | 40-50% | 91 | 0.454 | 0.473 |
| pre-T1.5 (a=0.153, b=0.150) | 50-60% | 130 | 0.551 | 0.500 |
| pre-T1.5 (a=0.153, b=0.150) | 60-70% | 179 | 0.652 | 0.642 |
| pre-T1.5 (a=0.153, b=0.150) | 70-80% | 162 | 0.753 | 0.679 |
| pre-T1.5 (a=0.153, b=0.150) | 80-90% | 193 | 0.851 | 0.793 |
| pre-T1.5 (a=0.153, b=0.150) | 90-100% | 363 | 0.953 | 0.967 |

## Read

Live accuracy is in line with the backtest so far. Keep collecting, the value is in the trend over hundreds of games, not in any one night.

