# Paper totals experiment: low-major closing line value

Pre-registered Dec 17, 2026, before any forward results
existed. Ron approved the experiment that evening. Paper
only: no real money, no site display, no model or prediction
formula change. Tracker: `track_paper_totals.py`, output
`data/paper_totals.csv`, rebuilt deterministically each daily
run from the append-only prediction snapshots.

## Why

The model total has no proven over/under edge against the
market total: leans covered 49.8% in the walk-forward test,
and at gap 7+ the actual cover rate was about 51.5% against
an implied 70.9% (see `docs/experiments.md`). Beating the
closing total is the wrong test if the closing total already
absorbed the information. This experiment tests a narrower
claim: early totals in low-major conferences are priced
lazily, so when the model disagrees with the market total
hours before tip, the closing total moves toward the model.
That movement is closing line value (CLV), and positive CLV
at a bettable entry price is the first thing a real edge
would have to show.

## Rules, locked

- Start: games tipping on or after Dec 18, 2026. Forward
  only, no backfill. No rule changes midstream; a changed
  rule is a new, versioned experiment with its own start
  date, and this one keeps running or is closed as-is.
- Universe: D1 games with a model total and a market total
  in a pre-tip prediction snapshot
  (`data/predictions_*.csv`, snapshot columns added Dec 17,
  2026).
- Conference tier: ESPN conference ids from the games file.
  A game is low-major only when both teams are in the
  explicit list below. If either conference is unknown, the
  tier is unknown: excluded from primary, kept in its own
  control group.
- Primary entry: the first pre-tip snapshot at least 3 hours
  before tip where abs(model total minus market total) is
  at least 5.0 points. Side is over when the model total is
  higher, under when lower. Entry total is that snapshot's
  market total. Entry time and hours to tip are recorded.
  One primary entry per game.
- Controls, tracked the same way, for comparison only and
  never as separate claims:
  - `control_non_low`: non-low-major games, same gap at
    least 5.0 rule.
  - `control_low_gap`: low-major games, gap 3.0 to 4.9.
  - `control_unknown`: unknown tier, gap at least 5.0.
  Each group enters at its own first qualifying snapshot, so
  a game can appear in primary and in `control_low_gap`.
- Closing total: market total in the latest pre-tip
  snapshot. CLV points are close minus entry for an over,
  entry minus close for an under, so positive CLV means the
  close moved toward the model. Close, CLV, and result are
  recorded only once the game is final.
- Primary metric: mean CLV in the primary group. Secondary:
  win/loss/push against the entry total at assumed -110
  odds, ROI in units, mean CLV by group, and entry gap
  bucket.

## Low-major conference list

ESPN conference ids, verified against Torvik conference
labels on Dec 17, 2026. The list excludes the power leagues
and the strong mid-majors (AAC, Mountain West, A10, WCC,
MVC, CUSA, MAC, Sun Belt, Ivy, Pac-12), where books
plausibly spend real effort pricing totals. What remains is
where lazy pricing is most plausible:

America East (1), Big Sky (5), Big South (6), Big West (9),
CAA (10), MAAC (13), MEAC (16), NEC (19), OVC (20),
Patriot (22), SoCon (24), Southland (25), SWAC (26),
UAC (30), Horizon (45), ASUN (46), Summit (49).

## Judge bars

- Report after every 100 primary entries. The date of the
  first report is unknown until entries accumulate.
- 300 primary entries: hint only, no claim either way.
- 500 primary entries: decision sample.
- A claim requires both: mean CLV above 0.3 points with
  p below 0.01 (one-sample t-test on per-entry CLV, with a
  sign test as a sanity check), and a win rate above the
  52.4% breakeven at -110, directionally.
- Anything short of that is a verdict of no printer, stated
  plainly. Controls beating primary would also kill the
  low-major story even if primary CLV is positive.
- No real-money recommendation comes from this experiment
  alone, even if it passes. Passing would justify a second,
  separately designed test of bettable prices and execution.

## Known limitations

- First-seen and entry totals are the lines our snapshots
  captured, not the true opening line and not proof the
  price was bettable at size.
- Odds are assumed -110 on both sides; actual total prices
  vary and are not captured.
- There is no injury or lineup news speed component. The
  model only knows season box scores.
- Snapshot timing follows the existing grab schedule
  (daily update plus market refreshes), so entry times are
  coarse. The 3-hour rule keeps entries honest about that.
- Conference membership can change between seasons; the id
  list is frozen for this experiment regardless.
