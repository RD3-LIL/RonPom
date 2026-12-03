# Spread backtest: fit 2024-25, predict 2025-26

Fit on 5759 2024-25 games (league-average prior, prior weight 300 possessions), 364 teams, league OffEff 107.0, tempo 67.9. Scored on 4766 2025-26 games with a market spread. Home court 5.33 pts/100 poss, none on a neutral floor, read from predict.py. The market line is the pickcenter spread from ESPN's post-game summary, provider and capture time not recorded, so it is not a verified closing line.

## Headline (points; lower MAE is better)

| | MAE vs actual | Bias vs actual |
| --- | --- | --- |
| Model | 10.39 | +0.38 |
| Market | 8.86 | +0.19 |

Model vs market MAE: 5.35 points. That is how far the model sits from the market on average, the number to watch as the calculator is refined.

## Edge cover (does disagreeing with the market pay?)

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3634 | 50.6% |
| 3 pts | 3104 | 50.6% |
| 5 pts | 2103 | 49.6% |

Breakeven at -110 is 52.4%. Above it, the model's disagreements are real money; at or below 50%, they are noise and the model should stay closer to the market.

## By market-spread size

| Market line | Games | Model MAE | Market MAE | Model bias | Market bias |
| --- | --- | --- | --- | --- | --- |
| away by 14+ | 55 | 11.63 | 7.66 | +7.75 | -0.66 |
| away by 7-14 | 342 | 10.85 | 8.75 | +5.78 | -0.20 |
| away by 0-7 | 1110 | 10.33 | 8.88 | +3.10 | -0.32 |
| home by 0-7 | 1669 | 10.18 | 8.82 | +0.45 | +0.55 |
| home by 7-14 | 1035 | 10.02 | 8.68 | -1.75 | +0.49 |
| home by 14-21 | 346 | 10.83 | 9.21 | -4.29 | -0.34 |
| home by 21+ | 209 | 12.36 | 9.98 | -7.05 | +0.20 |

## Neutral-site split

| | Games | Model MAE | Market MAE | Model bias |
| --- | --- | --- | --- | --- |
| Home/away | 4207 | 10.36 | 8.84 | +0.55 |
| Neutral site | 559 | 10.60 | 9.02 | -0.85 |

## Calibrated margins

Scales fitted on the fit season only (cross-fitted, no test-season data). A slope above 1 stretches the compressed raw margins.

| Variant | Scale | MAE vs actual | Bias vs actual | Model vs market MAE |
| --- | --- | --- | --- | --- |
| Raw | - | 10.39 | +0.38 | 5.35 |
| Linear | +1.43 + 1.061 * pred | 10.61 | +2.09 | 5.69 |
| Slope only | +0.00 + 1.151 * pred | 10.65 | +1.07 | 5.76 |

Edge cover, linear:

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3697 | 49.7% |
| 3 pts | 3180 | 49.8% |
| 5 pts | 2266 | 50.3% |

Bias by market-spread size, linear:

| Market line | Games | Model bias |
| --- | --- | --- |
| away by 14+ | 55 | +8.63 |
| away by 7-14 | 342 | +7.00 |
| away by 0-7 | 1110 | +4.54 |
| home by 0-7 | 1669 | +2.11 |
| home by 7-14 | 1035 | +0.14 |
| home by 14-21 | 346 | -2.07 |
| home by 21+ | 209 | -4.33 |

Edge cover, slope only:

| Min disagreement | Games | Model cover rate |
| --- | --- | --- |
| 2 pts | 3696 | 50.2% |
| 3 pts | 3185 | 50.1% |
| 5 pts | 2285 | 49.5% |

Bias by market-spread size, slope only:

| Market line | Games | Model bias |
| --- | --- | --- |
| away by 14+ | 55 | +6.39 |
| away by 7-14 | 342 | +5.26 |
| away by 0-7 | 1110 | +3.13 |
| home by 0-7 | 1669 | +1.01 |
| home by 7-14 | 1035 | -0.59 |
| home by 14-21 | 346 | -2.33 |
| home by 21+ | 209 | -3.85 |

## Read

The market beats the model on spread error (8.86 vs 10.39 points), as expected: the market prices injuries, rest, and motivation the ratings cannot see. The gap is the room the refinement has to close.

Neither scale improves the test season: both raise MAE and move the model further from the market, so neither was adopted. The compression pattern in the bucket biases is real, but a global stretch amplifies noise in the middle, where most games are, more than it helps at the extremes. The fix has to come from the ratings themselves, not a post-hoc scale. Note the direction is the opposite of the old suggestion here: the prior-weight grid shows weight 600 beats 300 by 0.07 points on spread MAE, while weight 150 loses by 0.08, so a lower prior weight is not the fix.

