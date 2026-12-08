# Open vs close backtest, Dec 8, 2026

Ron asked Dec 8, 2026: grab spreads from the last 3 seasons and
run a backtest, with the caveat that the final line is likely
not as friendly as opening lines would be.

That caveat is exactly right, and it is now measured.

## What seasons actually have lines

- 2024-25: no lines. The games file has 0 spreads in 6,298
  games, and every raw ESPN summary on disk (sampled Nov
  through Apr, including Duke tournament games) has an empty
  pickcenter, and a live ESPN fetch for Duke vs Houston,
  Apr 5, 2025, also returns an empty pickcenter. ESPN has
  stripped betting data for that season, or it was never
  stored. There is no 2024-25 line to backtest against, from
  ESPN. That season can only be the fit season, as in the
  existing spread backtest.
- 2025-26: full season, 4,766 D1 games with a line. Open and
  close are both in the raw summaries, for all 4,766 games.
  Open differs from close in 3,170 of 4,766 (66.4%).
- 2026-27 to Dec 6: 883 live scored games with a line.
  Open differs from close in 1,175 of 1,604 games in the
  games file (73.3%). Dec 7 games are excluded here, their
  summaries were fetched for the close backfill only.

Open line here is the DraftKings pointSpread home open line
from the ESPN summary. Close line is the pickcenter spread
in the games file, which equals the pointSpread home close
line in the raw summaries.

## 2025-26, fit 2024-25, predict 2025-26 (same model, same
## prior weight 300, as spread_backtest_2025_26.md)

| Line | n | Model MAE | Market MAE | Edge 2+ | Edge 3+ | Edge 5+ |
| --- | --- | --- | --- | --- | --- | --- |
| Close | 4,766 | 10.39 | 8.86 | 50.6% (3,634) | 50.6% (3,104) | 49.6% (2,103) |
| Open | 4,766 | 10.39 | 8.97 | 51.6% (3,644) | 51.1% (3,105) | 50.5% (2,155) |

Open is friendlier by 0.5 to 1.0 points, and the market is
slightly worse on open (MAE 8.97 vs 8.86), as expected:
the market moves toward the truth. Still below the 52.4%
breakeven at every threshold. No edge, open or close.

## 2026-27 live, to Dec 6 (model margins from the live
## prediction_scores.csv, 883 games)

| Line | n | All picks | Edge 2+ | Edge 3+ | Edge 5+ |
| --- | --- | --- | --- | --- | --- |
| Close | 883 | 52.5% (464) | 51.6% (486) | 49.9% (335) | 49.3% (150) |
| Open | 883 | 53.5% (472) | 55.7% (463) | 54.7% (329) | 58.1% (155) |

Open looks much friendlier here than in 2025-26, especially
at edge 5+ (58.1% on 155 games). That is not a finding yet:
edge 3+ open at 54.7% on 329 games is z about 0.8 vs
breakeven, edge 5+ at 58.1% on 155 is z about 1.4, both
well short of significance, and the 2025-26 full season
says the open advantage is only about half a point.
The morning line, which is what was actually bet, sits
between open and close: 52.8% on 373 games, edge 3+
52.7% on 188, in the live scorecard.

## Read

- A 3-season backtest is not possible from ESPN. It is a
  2-season backtest: 2025-26 full, 2026-27 to date.
- The close-line verdict stands: no edge.
- The open-line verdict is also no edge, on the only full
  season we have. The 2026-27 open numbers are higher,
  but small, early-season, and not significant.
- Do not use open-line cover as a betting claim. The line
  you could actually take in the morning is between open
  and close, and that record is 52.8% on 373, also not
  significant.
