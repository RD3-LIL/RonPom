# Backfill vs closing line, Dec 8, 2026

Ron asked Dec 8, 2026: can we go back and grab the missing market
spreads to see how we did, and include them in the overall record?

Yes. The morning scoreboard line is gone after tipoff, the scoreboard
API returns 0 odds for past dates, but the ESPN game summary keeps
the DraftKings pickcenter, with an open line and a closing line.
Our games file already stores that pickcenter spread for 1,604 of
1,996 games this season (80.4%), including all 524 live scored games
that had no morning line.

## What this is, and what it is not

- Morning line: ESPN scoreboard odds captured at 6:30 AM Chicago,
  the line the model and the paper portfolio actually bet on.
- Closing line: DraftKings close from the ESPN summary pickcenter,
  the line at tipoff. It moved from the morning line in 218 of 373
  games where we have both (morning == close in only 155 of 373,
  41.6%), usually a point or two, and usually in the smart
  direction, as Ron noted. So a close-line score is a little
  tougher than a morning-line score, and it is not a replacement
  for the morning record. It is a second, fuller record.
- Paper portfolio stays morning-only. A close-line bet was never
  placed in the morning, so backfilled games do not enter the
  paper portfolio. Only the overall spread record (All spread
  picks, Last 7 days, Spread picks by day) uses the combined
  morning-or-close measure, called effective spread cover below.

## Results, live scored games (site universe, 897 games)

| Measure | Games | Cover rate |
| --- | --- | --- |
| Morning line only (site before backfill) | 373 | 52.8% (197 of 373) |
| Closing line, all scored games | 897 | 52.3% (469 of 897) |
| Closing line, games with no morning line | 524 | 51.5% (270 of 524) |
| Edge 2+ vs close | 493 | 51.5% (254 of 493) |
| Edge 3+ vs close | 339 | 49.9% (169 of 339) |
| Edge 5+ vs close | 152 | 49.3% (75 of 152) |

Dec 7 vs close: 5 of 14, 35.7%, worse than the morning 6 of 14.
That night the close moved against us on Fordham (close -17.5,
morning -15.5) and Iowa (close -1.5, morning -2.5), and for us
on VCU (close -29.5, morning -30.5).

## By day, vs close

Nov 11 48.9% (22/45), Nov 12 58.3% (14/24), Nov 13 58.2% (32/55),
Nov 14 57.4% (31/54), Nov 17 59.3% (32/54), Nov 20 56.1% (23/41),
Nov 21 66.7% (32/48), Nov 22 48.5% (16/33), Nov 23 46.4% (13/28),
Nov 24 58.1% (36/62), Nov 25 55.6% (25/45), Nov 27 52.5% (21/40),
Nov 28 39.3% (24/61), Nov 29 52.3% (23/44), Dec 2 55.7% (34/61),
Dec 3 54.2% (13/24), Dec 4 27.8% (5/18), Dec 5 50.9% (57/112),
Dec 6 32.4% (11/34), Dec 7 35.7% (5/14).

## Read

No edge, either way. Morning 52.8% on 373, close 52.3% on 897,
edge 3+ vs close 49.9% on 339. The fuller sample does not rescue
the edge claim, it just makes the no-edge verdict firmer, with
a much larger n. The 500-game bar for an edge claim is now met
on sample size for the combined record, and the rate is still
below breakeven at edge 3+.

## How it is implemented

score_predictions.py, Dec 8, 2026: score_row() now reads the
game's pickcenter spread from data/games_2026_27.json and writes
close_spread, close_edge, close_cover, plus effective_cover and
effective_edge, where effective is the morning line when we have
one and the close line when we do not. market_spread, edge and
edge_cover are unchanged, so the paper portfolio, which filters
on market_spread, stays morning-only. build_page.py All spread
picks, Last 7 days and Spread picks by day now use
effective_cover. The scorecard report adds a combined section
with the same numbers as above.
