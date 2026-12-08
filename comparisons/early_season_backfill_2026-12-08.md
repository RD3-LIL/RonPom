# Honest early-season backfill, Dec 8, 2026

Ron asked Dec 8, 2026: why do we only have 897 scored games
when about 1,600 D1 games have been played, and can we add
them if we can do it honestly, as if we were doing it as of
that time.

## What was missing

- 1,610 D1 games played Nov 2 to Dec 6, 2026 (games file).
- 975 scored locally, 897 scored on the live site.
- Missing: 417 D1 games Nov 2 to Nov 10, before the first
  prediction file (Nov 11), plus 148 games on gap days
  Nov 15-16 and Nov 18-19, plus small gaps on covered days.

## Method (backfill_early_season.py)

For each missing D1 game on date D, ratings are solved
from games with date < D only, plus the preseason prior
(2025-26 ratings, regressed 0.85 toward league, weight 600
scaled by returning-minutes share; no 2026-27 data in it).
No game on or after D is ever used to predict a game on D.

Constants are the ones live on that date, from
score_predictions._version_for_date: home court 4.69
before Nov 23, 5.33 after; logistic 0.1526/0.1500 before
Nov 29, divided by T=1.5 after. Scored rows are labelled
with those constants.

Market line is left blank. The morning scoreboard line
for Nov 2-10 is gone from ESPN (stripped after games),
so there is no honest morning line to put in. Spread
scoring for these games is therefore vs the DraftKings
close from the game summary, via the Dec 8 close backfill
(effective_source=close). Winner pick, Brier, log loss
and model MAE do not need a market line.

Trap is always False: a trap needs a market gap, and
there is no market line in these files.

Only games NOT already scored are written. A game that
already has a scored row is never overwritten. Nov 2 is
the special case: train is empty, so ratings are the
prior itself. That is what a live run on Nov 2 would
have had: prior only, no games yet.

One neutral-site quirk found while doing this: live
prediction files sometimes list a neutral game with
home/away swapped vs the games file, so score_predictions
never matched it and it stayed unscored. Backfill rows
use the games-file home/away, so those games now score.

## Verification

- 628 new scored games, total 1,603 scored (local, through
  Dec 6). Only 2 D1 games remain unscored, both excluded
  because their live line was captured after tipoff:
  South Dakota State at Idaho State (Nov 20, line 25
  seconds late) and Santa Clara at Illinois State
  (Nov 23, line 6 minutes late).
- 0 existing scored rows changed in margin, win prob,
  outcome, or market line. New rows only.
- Nov 2-10 backfilled games: accuracy 83.0%, MAE 11.51
  (n=417). Opening week is buy-game heavy, favorites win
  a lot, so winner picking is easier there, even though
  the margin error is larger. Nov 23 to Dec 6: accuracy
  70.3%, MAE 9.40 (n=661). The model gets sharper as
  ratings accumulate, as expected.

## Results (local, through Dec 6)

- Accuracy 74.0% (n=1603), was 70.9% (n=975).
  Backtest baseline 67.0%.
- Brier 0.1674, log loss 0.4951. Baseline 0.2102 / 0.6074.
- Model MAE 10.39 (all scored), market MAE 9.76 on the
  same 512 games with a morning line. Market still wins
  on spread error.
- Morning edge cover 3+: 52.7% (n=188), unchanged, not
  significant.
- Overall spread record, effective (morning when we have
  one, close when we do not): 50.8% (814 of 1602).
  Edge 3+ effective: 49.1% (n=737). Still no edge, and
  now on a much larger sample, so the no-edge verdict is
  stronger, not weaker.

## What this does not change

- Paper portfolio stays morning-only. Backfilled games
  have no morning line, so they never enter it.
- No existing scored row was rewritten.
- Dec 7 games are not in the local games file yet, so
  they are not in this total. Tomorrow's 6:30 AM daily
  run will add them, and will score the backfill files
  the same way, since the prediction files are in the
  repo.
