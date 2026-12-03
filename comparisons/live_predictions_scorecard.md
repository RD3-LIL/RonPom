# Live predictions scorecard

Scored 728 live games so far. Each row is one game, the latest forecast before tipoff, matched to its final score after the game. A game predicted in several dated files is scored once, from its freshest forecast, so the log counts games, not forecasts.

## Headline (live, vs the 2025-26 backtest baseline)

| Metric | Live | Backtest baseline |
| --- | --- | --- |
| Accuracy | 71.4% (n=728) | 67.0% |
| Brier | 0.1794 | 0.2102 |
| Log loss | 0.5231 | 0.6074 |
| Spread MAE, model (all scored) | 10.03 (n=728) | - |
| Spread MAE, model (games with a line only) | 10.20 (n=430) | - |
| Spread MAE, market | 9.88 (n=430) | - |

Model vs market MAE must be read on the same games: the same-subset row above is the comparable one. On this run that gap is 0.32 (10.20 vs 9.88), not the smaller gap the old all-games-vs-market-subset comparison implied.

## Edge cover (does disagreeing with the market pay?)

| Min disagreement | Games | Model cover rate | z vs breakeven | One-sided p | Full-season backtest |
| --- | --- | --- | --- | --- | --- |
| 2 pts | 235 | 56.2% | +1.16 | 0.124 | 50.5% (n=3634) |
| 3 pts | 170 | 51.2% | -0.32 | 0.625 | 50.6% (n=3104) |
| 5 pts | 84 | 54.8% | +0.43 | 0.332 | 49.6% (n=2103) |

Breakeven at -110 is 52.4%. None of the live edge rates is significant at p < 0.05 on its sample size (see the z and p columns), and the full-season backtest (fit 2024-25, predict 2025-26, thousands of games) is about 50% at every threshold: no edge. The live rates are a small, home-heavy early-season sample, not a finding.

## Trap games

8 trap games scored (8 with a market line to judge cover). Underdog covered 6 of 8 and won 0 of 8 outright. No cover rate is quoted as a headline below 10 scored trap games: the sample is too small for a percentage to mean anything. 95% CI 45%-100%. Trap stays a watch list, not a pick.

## Live calibration (predicted vs actual home win rate)

Predicted home-win probability buckets vs the actual home win rate, split by the logistic version the forecast was made with. Only 108 scored games use the current T=1.5 calibration (adopted Nov 29, 2026); until about 500 post-change games exist, live calibration is unvalidated, and the pooled table is dominated by pre-change forecasts. The 60-90% overconfidence in the pooled table is mostly those pre-change forecasts; the post-change rows are too few to judge the current calibration yet.

| Logistic version | Predicted home win | Games | Mean predicted | Actual home win rate |
| --- | --- | --- | --- | --- |
| T=1.5 (a=0.100, b=0.099) | 30-40% | 3 | 0.378 | 0.667 |
| T=1.5 (a=0.100, b=0.099) | 40-50% | 9 | 0.476 | 0.111 |
| T=1.5 (a=0.100, b=0.099) | 50-60% | 18 | 0.552 | 0.556 |
| T=1.5 (a=0.100, b=0.099) | 60-70% | 20 | 0.652 | 0.650 |
| T=1.5 (a=0.100, b=0.099) | 70-80% | 23 | 0.756 | 0.783 |
| T=1.5 (a=0.100, b=0.099) | 80-90% | 16 | 0.857 | 1.000 |
| T=1.5 (a=0.100, b=0.099) | 90-100% | 19 | 0.937 | 1.000 |
| pre-T1.5 (a=0.150, b=0.148) | 0-10% | 1 | 0.091 | 1.000 |
| pre-T1.5 (a=0.150, b=0.148) | 10-20% | 10 | 0.160 | 0.200 |
| pre-T1.5 (a=0.150, b=0.148) | 20-30% | 28 | 0.257 | 0.250 |
| pre-T1.5 (a=0.150, b=0.148) | 30-40% | 34 | 0.347 | 0.353 |
| pre-T1.5 (a=0.150, b=0.148) | 40-50% | 60 | 0.456 | 0.500 |
| pre-T1.5 (a=0.150, b=0.148) | 50-60% | 76 | 0.549 | 0.513 |
| pre-T1.5 (a=0.150, b=0.148) | 60-70% | 88 | 0.648 | 0.568 |
| pre-T1.5 (a=0.150, b=0.148) | 70-80% | 83 | 0.754 | 0.627 |
| pre-T1.5 (a=0.150, b=0.148) | 80-90% | 86 | 0.847 | 0.744 |
| pre-T1.5 (a=0.150, b=0.148) | 90-100% | 154 | 0.955 | 0.968 |

## Read

Live accuracy is in line with the backtest so far. Keep collecting, the value is in the trend over hundreds of games, not in any one night.

