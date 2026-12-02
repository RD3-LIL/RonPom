# Data grab status (Step 1)

## Skipped games (Dec 2, 2026)

One game is excluded from the ratings and from the daily
validation gate, listed in `data/skipped_games.json`:

- Lindenwood Lions 84, Missouri State Bears 61, Nov 30, 2026
  (event 401928625). ESPN published a final score but no box
  score; the summary is still empty after re-fetch on Dec 1
  and Dec 2. With no stats there is nothing to solve from, so
  the game counts in no team's GP, W-L, or Net. It will be
  picked back up automatically if ESPN ever publishes the box
  score. The live site was stuck 6 days stale (through Nov 26
  games) because this one game failed the validation gate on
  every run from Nov 30 to Dec 2; the gate now allowlists
  `data/skipped_games.json` and the Dec 2 run rebuilds
  everything else (1,713 events through Dec 1 in the local
  games file, 1,358 D1-vs-D1).

Last updated: 2026-11-10 ~06:15 UTC, while the full pull is still running.
Background job: `nohup python3 -u fetch_full.py`, log `/tmp/fetch_full.log`,
pid 9247 at launch. It is checkpointed per date and safe to leave running.

## Resume (do NOT restart from scratch)

```
cd ~/workspace/kenpom-clone
python3 -u fetch_full.py
```

It reads `data/fetch_state.json`, reuses every existing
`data/raw/summary/{event_id}.json` and `data/parsed/{season}/{YYYYMMDD}.json`,
and continues at the next unfinished date. Same command also retries
any failures logged in `data/fetch_failures.jsonl`.

Then, after all three seasons finish:

```
python3 fetch_rosters.py     # rosters, 365 teams x 3 seasons, ~10 min
python3 validate_full.py     # counts + one-pass ratings per season
python3 test_ratings.py      # unit tests for the ratings engine
```

## Inventory (scoreboard, groups=50) — complete for all 3 seasons

| Season | Dates | Events | D1 teams | D1-vs-D1 | D1-vs-non-D1 |
|---|---|---|---|---|---|
| 2024-25 | 2024-11-04 to 2025-04-07 | 6,299 | 364 | 5,769 | 530 |
| 2025-26 | 2025-11-03 to 2026-04-06 | 6,318 | 365 | 5,767 | 551 |
| 2026-27 to date | 2026-11-02 to 2026-11-09 | 521 | 364 | 359 | 161 |
| Total | | 13,138 | | 11,895 | 1,242 |

Key finding: the DEFAULT scoreboard (no groups param) returns only
featured games (18 events on 2026-11-02). With `groups=50` it returns
the full slate (182 that day). D1 identity = `conferenceId` present
in the scoreboard payload; non-D1 opponents have none. That
conferenceId is captured from the scoreboard, because the summary
payload does NOT carry it.

## Progress

- 2026-27: DONE. 520 games, 503 teams, 360 D1-vs-D1, 358 D1 teams.
  1 skipped (unplayed Nov 9 game), 0 failed.
  `data/games_2026_27.json`, raw summaries in `data/raw/summary/`.
- 2025-26: IN PROGRESS, on 2025-11-03 (first date, 169 events).
  ~42 summaries fetched when this file was written.
- 2024-25: NOT STARTED.
- Teams list: DONE. 365 teams, `data/teams.json` + `data/teams_parsed.json`.
- Rosters: NOT STARTED (`fetch_rosters.py`, ready to run).

Observed rate ~25 summaries/min (0.9s sleep + ~1.5s download of a
~440 KB summary). Remaining ~12,500 summaries ≈ 8 hours at that rate.
That is the honest ETA; the job is designed to survive interruption.

## 2026-27 validation (existing one-pass ratings, D1-vs-D1 only)

League OffEff 106.5, tempo 70.7. Top 10 are all 1-2 game teams with
huge Nets (Boise State +45.1 on 1 game), which is early-season noise
with no prior, exactly as the prototype warned. Illinois Fighting
Illini: 2 games (120-45 vs Fairleigh Dickinson, 112-70 vs Penn),
AdjO 119.2, AdjD 93.7, Net +25.5, AdjT 75.0, rank 15 of 358.
Prototype on the 57-game subset had it at Net +10.1, rank 18 of 84;
the full-data version rates it higher because opponents' raw
efficiencies now come from full schedules, not 1-game samples.

One data quirk: event 401921153 (Warren Wilson at NC A&T, Nov 3,
92-53 final) has a final score but EMPTY boxscore statistics for
both teams in ESPN's summary. It is D1-vs-non-D1, flagged
`stats_missing: true` in the parsed record, and excluded from any
ratings solve. If a D1-vs-D1 game ever arrived like that, the same
flag keeps it out of the solve instead of dividing by zero.

Spreads: present on 360 of 520 games (exactly the D1-vs-D1 set),
from pickcenter (DraftKings). Win probability present on 519 of 520.
OT games 13, neutral-site 31.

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
