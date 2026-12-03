# Spread backtest: fit 2024-25, predict 2025-26

Fit on 5759 2024-25 games (league-average prior, prior weight 150 possessions), 364 teams, league OffEff 107.0, tempo 67.9. Scored on 4766 2025-26 games with a market spread. Home court 5.33 pts/100 poss, none on a neutral floor, read from predict.py. The market line is the pickcenter spread from ESPN's post-game summary, provider and capture time not recorded, so it is not a verified closing line.

## Headline (points; lower MAE is better)

| | MAE vs actual | Bias vs actual |
| --- | --- | --- |
| Model | 10.47 | +0.57 |
| Market | 8.86 | +0.19 |

Model vs market MAE: 5.48 points. That is how far the model sits from the market on average, the number to watch as the calculator is refined.

## Edge cover (does disagreeing with the market pay?)

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3656 | 50.6% |
| 3 pts | 3127 | 50.3% |
| 5 pts | 2189 | 49.5% |

Breakeven at -110 is 52.4%. Above it, the model's disagreements are real money; at or below 50%, they are noise and the model should stay closer to the market.

## By market-spread size

| Market line | Games | Model MAE | Market MAE | Model bias | Market bias |
| --- | --- | --- | --- | --- | --- |
| away by 14+ | 55 | 11.30 | 7.66 | +6.73 | -0.66 |
| away by 7-14 | 342 | 10.87 | 8.75 | +5.28 | -0.20 |
| away by 0-7 | 1110 | 10.45 | 8.88 | +2.88 | -0.32 |
| home by 0-7 | 1669 | 10.33 | 8.82 | +0.51 | +0.55 |
| home by 7-14 | 1035 | 10.15 | 8.68 | -1.36 | +0.49 |
| home by 14-21 | 346 | 10.87 | 9.21 | -3.24 | -0.34 |
| home by 21+ | 209 | 11.66 | 9.98 | -4.62 | +0.20 |

## Neutral-site split

| | Games | Model MAE | Market MAE | Model bias |
| --- | --- | --- | --- | --- |
| Home/away | 4207 | 10.43 | 8.84 | +0.73 |
| Neutral site | 559 | 10.72 | 9.02 | -0.58 |

## Calibrated margins

Scales fitted on the fit season only (cross-fitted, no test-season data). A slope above 1 stretches the compressed raw margins.

| Variant | Scale | MAE vs actual | Bias vs actual | Model vs market MAE |
| --- | --- | --- | --- | --- |
| Raw | - | 10.47 | +0.57 | 5.48 |
| Linear | +1.59 + 0.966 * pred | 10.53 | +2.01 | 5.58 |
| Slope only | +0.00 + 1.051 * pred | 10.57 | +0.81 | 5.64 |

Edge cover, linear:

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3687 | 50.0% |
| 3 pts | 3165 | 49.9% |
| 5 pts | 2216 | 50.5% |

Bias by market-spread size, linear:

| Market line | Games | Model bias |
| --- | --- | --- |
| away by 14+ | 55 | +8.66 |
| away by 7-14 | 342 | +7.00 |
| away by 0-7 | 1110 | +4.47 |
| home by 0-7 | 1669 | +1.98 |
| home by 7-14 | 1035 | -0.04 |
| home by 14-21 | 346 | -2.12 |
| home by 21+ | 209 | -3.83 |

Edge cover, slope only:

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3676 | 50.4% |
| 3 pts | 3167 | 50.0% |
| 5 pts | 2245 | 49.6% |

Bias by market-spread size, slope only:

| Market line | Games | Model bias |
| --- | --- | --- |
| away by 14+ | 55 | +6.22 |
| away by 7-14 | 342 | +5.08 |
| away by 0-7 | 1110 | +2.88 |
| home by 0-7 | 1669 | +0.70 |
| home by 7-14 | 1035 | -0.95 |
| home by 14-21 | 346 | -2.53 |
| home by 21+ | 209 | -3.43 |

## Read

The market beats the model on spread error (8.86 vs 10.47 points), as expected: the market prices injuries, rest, and motivation the ratings cannot see. The gap is the room the refinement has to close.

Neither scale improves the test season: both raise MAE and move the model further from the market, so neither was adopted. The compression pattern in the bucket biases is real, but a global stretch amplifies noise in the middle, where most games are, more than it helps at the extremes. The fix has to come from the ratings themselves, not a post-hoc scale. Note the direction is the opposite of the old suggestion here: the prior-weight grid shows weight 600 beats 300 by 0.07 points on spread MAE, while weight 150 loses by 0.08, so a lower prior weight is not the fix.

