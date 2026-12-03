# Live predictions scorecard

Scored 726 live games so far. Each row is one game, the latest forecast before tipoff, matched to its final score after the game. A game predicted in several dated files is scored once, from its freshest forecast, so the log counts games, not forecasts.
Excluded 2 row(s) whose market line was captured after tipoff, so the line was not knowable before the game: South Dakota State Jackrabbits at Idaho State Bengals (20261120, line captured 2026-11-20T21:00:25.978608+00:00, tipoff 2026-11-20T21:00Z); Santa Clara Broncos at Illinois State Redbirds (20261123, line captured 2026-11-24T00:06:46.805284+00:00, tipoff 2026-11-24T00:00Z).

## Headline (live, vs the 2025-26 backtest baseline)

| Metric | Live | Backtest baseline |
| --- | --- | --- |
| Accuracy | 71.5% (n=726) | 67.0% |
| Brier | 0.1788 | 0.2102 |
| Log loss | 0.5217 | 0.6074 |
| Spread MAE, model (all scored) | 10.02 (n=726) | - |
| Spread MAE, model (games with a line only) | 10.18 (n=428) | - |
| Spread MAE, market | 9.88 (n=428) | - |

Model vs market MAE must be read on the same games: the same-subset row above is the comparable one. On this run that gap is 0.30 (10.18 vs 9.88), not the smaller gap the old all-games-vs-market-subset comparison implied.

## Edge cover (does disagreeing with the market pay?)

| Min disagreement | Games | Model cover rate | z vs breakeven | One-sided p | Full-season backtest |
| --- | --- | --- | --- | --- | --- |
| 2 pts | 234 | 56.4% | +1.23 | 0.110 | 50.5% (n=3634) |
| 3 pts | 169 | 51.5% | -0.24 | 0.595 | 50.6% (n=3104) |
| 5 pts | 83 | 55.4% | +0.55 | 0.291 | 49.6% (n=2103) |

Breakeven at -110 is 52.4%. None of the live edge rates is significant at p < 0.05 on its sample size (see the z and p columns), and the full-season backtest (fit 2024-25, predict 2025-26, thousands of games) is about 50% at every threshold: no edge. The live rates are a small, home-heavy early-season sample, not a finding. The bar for calling anything an edge is a threshold covering above breakeven out of sample on at least 500 games, with a mechanism behind it and a recalibrated win probability.

## Trap games

8 trap games scored (8 with a market line to judge cover). Underdog covered 6 of 8 and won 0 of 8 outright. No cover rate is quoted as a headline below 10 scored trap games: the sample is too small for a percentage to mean anything. 95% CI 45%-100%. Trap stays a watch list, not a pick.

## Live calibration (predicted vs actual home win rate)

Predicted home-win probability buckets vs the actual home win rate, split by the logistic version the forecast was made with. Only 108 scored games use the current T=1.5 calibration (adopted Nov 29, 2026); until 500 post-change games exist, live calibration is unvalidated, and the pooled table is dominated by pre-change forecasts. The 60-90% overconfidence in the pooled table is mostly those pre-change forecasts; the post-change rows are too few to judge the current calibration yet.

| Logistic version | Predicted home win | Games | Mean predicted | Actual home win rate |
| --- | --- | --- | --- | --- |
| T=1.5 (a=0.102, b=0.100) | 30-40% | 3 | 0.378 | 0.667 |
| T=1.5 (a=0.102, b=0.100) | 40-50% | 9 | 0.476 | 0.111 |
| T=1.5 (a=0.102, b=0.100) | 50-60% | 18 | 0.552 | 0.556 |
| T=1.5 (a=0.102, b=0.100) | 60-70% | 20 | 0.652 | 0.650 |
| T=1.5 (a=0.102, b=0.100) | 70-80% | 23 | 0.756 | 0.783 |
| T=1.5 (a=0.102, b=0.100) | 80-90% | 16 | 0.857 | 1.000 |
| T=1.5 (a=0.102, b=0.100) | 90-100% | 19 | 0.937 | 1.000 |
| pre-T1.5 (a=0.153, b=0.150) | 0-10% | 1 | 0.091 | 1.000 |
| pre-T1.5 (a=0.153, b=0.150) | 10-20% | 9 | 0.157 | 0.111 |
| pre-T1.5 (a=0.153, b=0.150) | 20-30% | 28 | 0.257 | 0.250 |
| pre-T1.5 (a=0.153, b=0.150) | 30-40% | 33 | 0.347 | 0.364 |
| pre-T1.5 (a=0.153, b=0.150) | 40-50% | 60 | 0.456 | 0.500 |
| pre-T1.5 (a=0.153, b=0.150) | 50-60% | 76 | 0.549 | 0.513 |
| pre-T1.5 (a=0.153, b=0.150) | 60-70% | 88 | 0.648 | 0.568 |
| pre-T1.5 (a=0.153, b=0.150) | 70-80% | 83 | 0.754 | 0.627 |
| pre-T1.5 (a=0.153, b=0.150) | 80-90% | 86 | 0.847 | 0.744 |
| pre-T1.5 (a=0.153, b=0.150) | 90-100% | 154 | 0.955 | 0.968 |

## Read

Live accuracy is in line with the backtest so far. Keep collecting, the value is in the trend over hundreds of games, not in any one night.

