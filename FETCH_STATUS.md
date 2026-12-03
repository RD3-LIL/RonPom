# Data grab status (Step 1)

Last updated: Dec 2, 2026. All four seasons are complete
locally; the original pull finished in Nov 2026 and the daily
run keeps 2026-27 current. The stale inventory, progress, and
ETA sections this file used to carry (2026-27 to Nov 9,
2025-26 IN PROGRESS on 2025-11-03, 2024-25 NOT STARTED,
12,500 summaries / 8 hours remaining) were wrong and have
been removed; the numbers below are from the local games
files as of Dec 2, 2026.

## Current status (Dec 2, 2026)

| Season | Dates | Games | D1-vs-D1 | D1 teams | Status |
|---|---|---|---|---|---|
| 2023-24 | 2023-11-06 to 2024-04-08 | 6,226 | 5,709 | 362 | Complete |
| 2024-25 | 2024-11-04 to 2025-04-07 | 6,298 | 5,769 | 364 | Complete |
| 2025-26 | 2025-11-03 to 2026-04-06 | 6,318 | 5,767 | 365 | Complete |
| 2026-27 to date | 2026-11-02 to 2026-12-02 | 1,716 | 1,360 | 365 | Current, daily |
| Total | | 20,558 | 18,605 | | |

20,558 raw summaries in `data/raw/summary/`, one per game.
Teams list: DONE, 365 teams, `data/teams.json` +
`data/teams_parsed.json`. Rosters: fetched via
`fetch_rosters.py` (see Resume below).

2026-27 validation, Dec 2 run of `validate_full.py`:
12 bad stat rows, all expected (three postponed 0-0 games
Nov 14, one postponed 0-0 Nov 15, one postponed 0-0 Dec 1,
and the skipped Lindenwood game below), 0 gate-bad D1 rows.
The one-pass diagnostic ratings there (Illinois Net +44.3)
are early-season noise with no prior and are NOT the live
ratings; the live ratings come from the iterative solver v2
via `write_ratings.py`.

## Skipped games (Dec 2, 2026)

One game is excluded from the ratings and from the daily
validation gate, listed in `data/skipped_games.json`:

- Lindenwood Lions 84, Missouri State Bears 61, Nov 30, 2026
  (event 401928625). ESPN published a final score but no box
  score; the summary is still empty after re-fetch on Dec 1
  and Dec 2. With no stats there is nothing to solve from, so
  the game counts in no team's GP, W-L, or Net.

It is NOT picked back up automatically. The daily fetch only
re-fetches the last 3 days, so this Nov 30 game leaves the
re-fetch window on Dec 4 and is never re-fetched after that.
`daily_update.sh` re-checks any skipped game that has gone 7
days without a check (the `last_checked` field in
`data/skipped_games.json`, currently Dec 2) by fetching its
ESPN summary directly, and fails the run if the box score has
since been published; the entry must then be removed by hand
for the game to enter the ratings. The gate also fails if
there are more than 2 skipped games, or if a skip goes more
than 7 days without a re-check.

The live site was stuck 6 days stale (through Nov 26 games)
because this one game failed the validation gate on every run
from Nov 30 to Dec 2; the gate now allowlists
`data/skipped_games.json` and the Dec 2 run rebuilds
everything else (1,716 events through Dec 2 in the local
games file, 1,360 D1-vs-D1).

## Resume (do NOT restart from scratch)

```
cd ~/workspace/kenpom-clone
python3 -u fetch_full.py
```

It reads `data/fetch_state.json`, reuses every existing
`data/raw/summary/{event_id}.json` and `data/parsed/{season}/{YYYYMMDD}.json`,
and continues at the next unfinished date. Failures are
logged to `data/fetch_failures.jsonl` and recorded as event
ids in `data/fetch_state.json` under `failed_events`; a date
with a failed summary is NOT marked done, so the next run
re-processes that date and retries exactly the failed events.
Nothing reads `fetch_failures.jsonl` as a queue; it is a
human-readable log only, the retry is driven by the state
file.

Then, after all three seasons finish:

```
python3 fetch_rosters.py     # rosters, 365 teams x 3 seasons, ~10 min
python3 validate_full.py     # counts + one-pass ratings per season
python3 test_ratings.py      # unit tests for the ratings engine
```

Key finding: the DEFAULT scoreboard (no groups param) returns only
featured games (18 events on 2026-11-02). With `groups=50` it returns
the full slate (182 that day). D1 identity = `conferenceId` present
in the scoreboard payload; non-D1 opponents have none. That
conferenceId is captured from the scoreboard, because the summary
payload does NOT carry it.

One data quirk: event 401921153 (Warren Wilson at NC A&T, Nov 3,
92-53 final) has a final score but EMPTY boxscore statistics for
both teams in ESPN's summary. It is D1-vs-non-D1, flagged
`stats_missing: true` in the parsed record, and excluded from any
ratings solve. If a D1-vs-D1 game ever arrived like that, the same
flag keeps it out of the solve instead of dividing by zero.

## ESPN 403 incident (solved, documented for the next run)

ESPN's bot protection returned HTTP 403 twice after bursts of
requests, then cleared after ~3 minutes of no requests. Fixes in
`fetch_full.py`: full browser headers, 403/429 backoff of
10s / 60s / 180s / 300s (fast retries during a penalty box only
extend it), per-date scoreboard failure handling (date left for
retry, not marked done), and teams-list failure no longer aborts
the run. If a 403 appears again: stop, wait 5 minutes, re-run the
same resume command.

## KenPom rubric (for the later model step, NOT an input)

Do not scrape KenPom's site or paywall. After our model is built,
the benchmark is a hand-recorded sample of his published ratings
for one date: AdjO, AdjD, AdjT and Net for Illinois plus a few top
teams, compared against ours for the same date, then tune the prior
and the iterative solve until close.

What ESPN cannot give us, and the model must approximate instead:
- KenPom's exact preseason prior formula and iterative weighting
  (proprietary; not in ESPN).
- Returning minutes / recruiting inputs (not in ESPN as fields).
  Approximation available from what we ARE pulling: last season's
  final AdjO/AdjD per team, player minutes from last season's raw
  summary box scores (`boxscore.players[].statistics[].athletes[]`,
  minutes key), and rosters per season (`fetch_rosters.py`,
  `?season=` param works: 2027 = 2026-27, 2026 = 2025-26,
  2025 = 2024-25; note the ?season= roster is a postseason
  snapshot, e.g. Illinois 10 athletes vs 14 on the current roster).
- Conference names: ESPN gives only numeric `conferenceId` in the
  scoreboard; there is no conference name in the teams payload
  either. A static id-to-name map is a later gap to fill, not
  needed for ratings.
