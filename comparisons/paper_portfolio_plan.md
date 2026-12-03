# Paper betting portfolio: plan (not built yet)

Planned Dec 2, 2026, per Ron. Parked until he says go. Paper only,
no real money, no live betting. This is the design to build when
we get to it.

## Correction, Dec 2, 2026 (evening): numbers below are stale

The figures in the sections below were checked on the Dec 2
pre-exclusion log (728 scored games, 430 with a market line).
Two rows were then excluded because their market line was
captured after tipoff (South Dakota State at Idaho State,
Nov 20; Santa Clara at Illinois State, Nov 23), so the log is
now 726 scored games, 428 with a market line, on the same 12
betting nights. The logistic coefficients were also corrected
the same evening from the rounded 0.150/0.148 to the exact
crossfit refit a=0.1526, b=0.1500 (T=1.5 rows 0.1526/1.5,
0.1500/1.5). That correction changed the coefficient record
and all future forecasts, but it moved no scored metric: the
log scores each forecast as made, and the stored win
probabilities were computed with the rounded coefficients at
forecast time. The number changes below are all from the
2-row exclusion, which removed two losses. The page itself
(`paper-portfolio.html`) recomputes from the corrected log on
every build and already shows these current numbers.

Current results through Dec 2, 2026 ($10 base unit):

- Every game with a line: 428 bets, 239 wins, 55.8% cover,
  staked $4,280, profit +$282.73, ROI +6.6%. (Was 430 bets,
  55.6%, +$262.73, +6.1%.)
- Edge 2+ pts: 234 bets, 132 wins, 56.4%, staked $2,340,
  profit +$180.00, ROI +7.7%. (Was 235 bets, 56.2%,
  +$170.00, +7.2%.)
- Edge 3+ pts: 169 bets, 87 wins, 51.5%, staked $1,690,
  profit -$29.09, ROI -1.7%. (Was 170 bets, 51.2%, -$39.09,
  -2.3%.)
- Edge 5+ pts: 83 bets, 46 wins, 55.4%, staked $830,
  profit +$48.18, ROI +5.8%. (Was 84 bets, 54.8%, +$38.18,
  +4.5%.)
- Weighted, edge 2+ pts, 1u/2u/3u: staked $3,520, profit
  +$336.36, ROI 9.6%. (The old $3,190 / +$208.18 figure used
  a 1u/2u-only weighting; the page's definition is 1u/2u/3u.)
- Weighted, edge 3+ pts, 1u/2u/3u: staked $2,870, profit
  +$127.27, ROI 4.4%. (Was $2,890 / +$107.27.)
- Primary rule (edge 3+, tiered, $100/night cap): 58 bets,
  25 wins, 43.1% cover, staked $1,040, profit -$85.45,
  bankroll $914.55 from $1,000, worst drawdown 12.0%,
  111 bets skipped by the nightly cap. (Was 112 skipped.)
- At $100 flat (10u): edge 3+ pts is -$290.90 on $16,900
  staked, bankroll $9,709.10 from $10,000. Edge 2+ pts is
  +$1,800, bankroll $11,800. The $10 version: edge 3+ pts
  bankroll $970.91 from $1,000. (Was -$391 / $9,609,
  +$1,700 / $11,700, $960.91.)
- Edge buckets now: 2-3 pts 69.2% (n=65), 3-4 pts 54.9%
  (n=51), 4-5 pts 37.1% (n=35), 5-6 pts 38.5% (n=26),
  6-8 pts 54.5% (n=22), 8+ pts 68.6% (n=35). Only the 5-6
  bucket moved (was 37.0% on n=27).
- Edge 2+ pts at 56.4% on 234 games is z +1.23 vs the 52.4%
  breakeven, p 0.110 one sided. (Was z +1.16, p 0.124.)
  Still not significant, still no edge.

The older figures are left in place below as the record of
what was checked before the exclusion.

## Page

New page on the College Ratings site: `paper-portfolio.html`,
linked in the shared topnav and as a hub card on `index.html`.
Built by `build_page.py`, like predictions.html, so the daily
update rebuilds it. Local only until pushed, same as other pages.

## Data source

`data/prediction_scores.csv`, one row per game, latest forecast
before tipoff, matched to its final score. Same rule as the live
scorecard, so a game is never double counted. Only games with a
market line can be bet. Through Dec 2, 2026: 728 scored games,
430 with a market line, on 12 betting nights (Nov 11 to Dec 2).

Bet side is the model side of the market line. Odds are -110
flat for every bet: win pays stake times 10/11, loss is the full
stake. No pushes in the scored data so far.

## Wallet and risk rules (recommended defaults)

Bankroll: $1,000 paper to start. 1 unit = $10 (1% of bankroll). This matches the $10 simple metric Ron asked for, Dec 2, 2026.

Staking is risk based, never all in on one game:

- Bet only when the model disagrees with the market by at least
  3 points (the middle threshold in the scorecard).
- Tiered units by edge size: 1u for 3 to 4.9 pts, 2u for 5 to
  7.9 pts, 3u for 8+ pts. Max 3u ($30) per game, which is 3% of bankroll.
- Max exposure per night: 10u ($100), which is 10% of bankroll, strongest
  edge first. A normal night has 10 to 36 edge games, so the cap
  binds often. Uncapped, a big night would risk $360 at $10 flat.
- One bet per game, earliest usable forecast only, no chasing,
  no doubling after a loss.

Why tiers are capped and labeled as risk tiers, not proven edge
tiers: in the live sample, cover does not rise with edge size.
Edge 2 to 3 pts covered 69.2% (n=65), 3 to 4 pts 54.9% (n=51),
4 to 5 pts 37.1% (n=35), 5 to 6 pts 37.0% (n=27), 6 to 8 pts
54.5% (n=22), 8+ pts 68.6% (n=35). That U shape is noise on
small samples, not a sizing signal. The full season backtest
(fit 2024-25, predict 2025-26) is about 50% at every threshold.

Do not use the model win probability for Kelly sizing. It is
the win probability, not the cover probability, and it is
overconfident in the 60 to 90% buckets. A quarter Kelly test
on the same data staked $56,690 to win $3,485, but put up to
$9,020 at risk in one night. That fails the exposure rule.

## Simple metrics to show on the page

All at $10 base unit, so the numbers read as dollars, not units:

- $10 on the model side, every game with a line.
- $10, edge 2+ pts only.
- $10, edge 3+ pts only (the primary rule).
- $10, edge 5+ pts only.
- Weighted benchmark next to each: 1u for small edge, 2u for
  5+ pts, 3u for 8+ pts, same $10 base unit.

Each row shows bets, wins, cover rate, staked, profit/loss,
ROI, and running paper bankroll. Each metric carries its n,
so a small sample never reads as a finding.

## Results through Dec 2, 2026 (checked, $10 base unit)

- Every game with a line: 430 bets, 239 wins, 55.6% cover,
  staked $4,300, profit +$262.73, ROI +6.1%.
- Edge 2+ pts: 235 bets, 132 wins, 56.2%, staked $2,350,
  profit +$170.00, ROI +7.2%.
- Edge 3+ pts: 170 bets, 87 wins, 51.2%, staked $1,700,
  profit -$39.09, ROI -2.3%.
- Edge 5+ pts: 84 bets, 46 wins, 54.8%, staked $840,
  profit +$38.18, ROI +4.5%.
- Weighted, edge 2+ pts, 1u/2u: staked $3,190, profit +$208.18.
- Weighted, edge 3+ pts, 1u/2u/3u: staked $2,890, profit +$107.27.

At $100 flat (10u), the same numbers are 10x: edge 3+ pts is
-$391 on $17,000 staked, bankroll $9,609 from $10,000.
Edge 2+ pts is +$1,700, bankroll $11,700. The page shows the
$10 version: edge 3+ pts bankroll $960.91 from $1,000.

None of these is significant. Edge 2+ pts at 56.2% on 235
games is z +1.16 vs the 52.4% breakeven, p 0.124 one sided.
Edge 3+ pts is below breakeven. The full season backtest
says no edge. The page must say that plainly: paper trade
only, no proven betting edge yet.

## What would change the verdict

Same bar as the sports betting case study: a threshold that
covers above 52.4% out of sample on at least 500 games, with
a mechanism behind it, and a recalibrated win probability.
Until then, the portfolio is a log being built, not a pick
service.
