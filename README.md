# College Ratings (RonPom)

KenPom-style college basketball ratings for all 365 Division I
teams, built from free ESPN box scores. No KenPom data, no
paywall, no login. Live site: https://rd3-lil.github.io/RonPom/

What is on the site: team ratings (AdjO, AdjD, Net, AdjT, Luck,
SOS, NCSOS) with Bart Torvik's T-Rank shown for comparison,
player leaders and profiles (RPR, ORtg, SHARP), predictions for
the next 3 days with the model spread next to the market line,
Pinnacle, and Torvik's implied spread, an over/under section
for each matchup (model total and predicted score from
expected possessions and each offense against the other
defense, next to the market and Pinnacle totals; home court
cancels out of the total, and a walk-forward last-season
test put the typical total error at about 14 points with
leans covering 49.8% against the closing total, so there
is no proven over/under edge yet), plus the good and bad
betting data for each pick with no grade or confidence call,
a Signal games watch list (upcoming games showing a locked
betting signal, highlighted green when the signal agrees with
the model), distributions, 3-season best teams, and past
seasons. (Shot Profiles was removed, landing live Dec 14,
2026, until its refresh workflow is fixed.) Torvik, market,
Pinnacle, and betting data are display only. They never feed
the ratings or the picks, and the model has no proven betting
edge yet (50.7% against the spread, 978 of 1,929 scored games
through Dec 16, 2026, below the 52.4% breakeven).

Last updated: Dec 17, 2026. Ratings through Dec 16 games:
1,937 D1 games used, 365 teams, 6-14 games per team (median
11). Top 5: 1 Illinois Net +45.7, 2 Houston +35.3,
3 Vanderbilt +33.3, 4 Duke +33.2, 5 Utah State +31.9. The
table is still provisional at about 11 games per team.

Updates run on GitHub Actions, triggered by cron-job.org
since Dec 17, 2026 because GitHub's own scheduler kept
dropping runs. Ratings rebuild at 6:30 AM Chicago time
(8:00 AM backup if that run is dropped), and Torvik refreshes
inside that morning build. Market lines refresh at noon and
5:30 PM Chicago time. Betting splits (Playbook bet/money
percentages, plus PropLine Pinnacle lines) are grabbed five
times a day Chicago time: 6:00 AM, noon, 3:00, 5:30, and
7:30 PM. Every grab is saved as its own timestamped file
under `data/betting-history/` and never overwritten, so the
full history at every time of day is kept for later
backtests. Predictions refreshes on every grab. A validator
independently recomputes the predictions page after each
build and stops the push if the numbers do not check out.

Torvik spread tracking started Dec 11, 2026, forward only.
Each game-day build logs that day's games pregame in
`data/torvik_spread_log.csv` (our margin, Torvik's implied
margin, market line), and Predictions shows the head-to-head
record against the spread on the same scored games and the
same line, shown as two ATS boxes (ours and Torvik's). No
backfill: today's Torvik ratings already include earlier
results.

Betting signals: six locked rules (sharp spread gap, sharp
total gap, fade a 70%+ public total, sharp gap agreeing with
the model pick, line moves with the public, and moneyline
sharp gap) track forward from Dec 14, 2026 in
`data/signal_scores.csv`, rebuilt daily by `track_signals.py`.
The Dec 8-13 sample that suggested the rules is kept separate
as the discovery sample. Each signal is graded on the last
betting grab before tipoff, not the morning grab, so a signal
that melts away during the day does not count. The Signal
games list on Predictions flags upcoming games showing a
signal in the latest grab, with the signal highlighted green
when it agrees with the model (spread and moneyline signals
against the model edge, total signals against the model total
lean). The `*_agree` columns in `data/signal_scores.csv`
record that green or plain state at the last pre-tip grab for
each graded signal, so green and plain records can be tallied
directly. The per-signal scoreboard cards came off Predictions
on Dec 15, 2026 after a 4-11 forward start; Signal games stays
and tracking continues in the background. No signal is proven
profitable yet.

Numbers in this file are a snapshot. If a number here disagrees
with the live site, the site is right.

## Method (current)

Possessions (Dean Oliver / KenPom formula):
  Poss = FGA - ORB + TOV + 0.44 * FTA

Raw efficiency, per 100 possessions:
  OffEff = 100 * points / possessions
  DefEff = 100 * opponent points / possessions
  Tempo = possessions per game

Adjusted efficiency is solved, not one-pass adjusted. `solver.py`
runs damped Gauss-Seidel on y_ij = AdjO_i + AdjD_j - league_avg,
with a preseason prior and home court off by default. Net = AdjO - AdjD.
The 2026-27 prior is noshrinkw600, adopted Nov 14, 2026: a team's
own 2025-26 final rating, regressed 0.85 toward the league average,
weight 600 possessions scaled by informed returning-minutes share,
no minutes fade (see `build_prior_2026.py` and `write_ratings.py`).
2024-25 and 2025-26 still use a league-average prior.

The one-pass additive adjustment (v1) was the prototype; it is
kept in the history note below, not the current method.

## History: the Nov 2-8 prototype

The first version ran on 57 games, 84 teams, Nov 2-8, 2026, from
ESPN's public scoreboard/summary endpoints (`fetch_games.py`).
Excluded: not-yet-played games (Nov 9, 0-0), and obvious non-D1
opponents. League avg OffEff 104.2, tempo 72.4. Illinois: AdjO
106.6, AdjD 96.5, Net +10.1, AdjT 74.1, rank 18 of 84
(120-45 vs Fairleigh Dickinson, 112-70 vs Penn).

The prototype used a one-pass additive adjustment (v1):
  AdjO = RawO + (league_avg - avg opponent RawD)
  AdjD = RawD + (league_avg - avg opponent RawO)
  AdjT = RawT + (league_avg_tempo - avg opponent RawT)

On the same 57 games, solver v2 gave Illinois AdjO 115.3, AdjD
94.4, Net +20.9, AdjT 75.9, rank 1 of 84 (v1: 106.6, 96.5,
+10.1, 74.1, rank 18). Spearman rank correlation v1 vs v2 was
only 0.496, mean absolute rank change 19.2. The biggest v2 fix
was Chattanooga: v1 ranked it 1st (Net +25.9) after losing its
only game, v2 had it at Net -1.4. The 17-way tie at Net 0 in v1
is gone. But v2 was still noisy on that tiny sample: Illinois
at rank 1 said more about two blowouts of weak teams than about
Illinois, and a prior on one team in a tiny component could even
push its Net the "wrong" way (see solver.py). The real prior
from last season is now in place for 2026-27 (noshrinkw600, see
Method above), so that caveat no longer applies in the same way.

## Solver (current)

`python3 solver.py` runs the solve: damped Gauss-Seidel on the
system y_ij = AdjO_i + AdjD_j - league_avg, with a prior
(default: league average, 300 possessions, about 4 games of
weight) and home court off by default (pass `--home-court 1.5`
to enable it). It converged in 33 iterations on the prototype.
`build_prior_2026.py` builds the live preseason prior (noshrinkw600).
`prior.py` is superseded (Nov 23, 2026) and is not the live method;
its formula fades the prior value by returning minutes, which
the live prior does not do. `rubric.md` defines how to compare to KenPom without
scraping or using his paywall. Run `python3 test_solver.py` for
the full check, including a synthetic 8-team season where the
solver recovers the true ordering (Spearman 0.9 or better).

## Team ratings (full seasons)

`python3 write_ratings.py` runs solver v2 on each consolidated
season and writes `data/ratings_<season>.csv` (rank, team, GP,
AdjO, AdjD, Net, AdjT). Those CSVs are in the repo; the games
JSONs are not, they are about 15 MB per full season.

- 2024-25: 5,759 D1 games used, 364 teams. 1 Duke Net +37.7,
  2 Houston +34.3, 3 Auburn +32.8. Illinois rank 14, Net +23.3.
- 2025-26: 5,752 D1 games used, 365 teams. 1 Michigan +37.3,
  2 Duke +36.2, 3 Arizona +33.9. Illinois rank 5, Net +31.1.
- 2026-27 (current, through Dec 16, 2026): 1,937 D1 games used,
  365 teams, 6-14 games per team (median 11). 1 Illinois
  Net +45.7 (AdjO 138.4, AdjD 92.7, AdjT 74.3, 11 GP),
  2 Houston +35.3, 3 Vanderbilt +33.3, 4 Duke +33.2,
  5 Utah State +31.9. Still provisional at about 11 games per team,
  even with the noshrinkw600 preseason prior (see
  `write_ratings.py`). The prior value is the team's own
  last-season rating regressed 0.85 toward league; only the
  prior weight is scaled by returning minutes. `prior.py` is
  superseded and is not the live method.

## Honest limits (read this before trusting the ranking)

1. Early season, 6-14 games per team as of Dec 16, 2026.
   The noshrinkw600 preseason
   prior helps, and KenPom leans on priors early in the season
   for exactly this reason, but the top of the table is still
   mostly blowout noise, not a real ranking. Big early wins are
   counted at full value, so blowouts move teams a lot.
2. The prototype one-pass adjustment (v1) is not the current
   method. The current solver (v2, damped Gauss-Seidel) does
   converge, 36 iterations on Nov 20, but on 1-2 game blowouts
   an early version diverged: a bad team's adjusted defense
   explodes and collapses its opponents' offense. The one-pass
   version was stable, but it had a known flaw: a team with only
   one game, against an opponent who also played only that game,
   gets AdjO = AdjD = league average and Net 0, because there
   is no other information to adjust with. Those teams all tie
   in the middle of the table. That is the math telling you it
   does not know yet.
3. Non-D1 games are excluded from the ratings solve, and D1
   games with no box score yet are skipped.
   ESPN's scoreboard with groups=50 returns the full slate,
   unlike the default scoreboard which returns only featured games.
   The ratings are also home-schedule-biased early in the season:
   home court is off in the solver (a 5.33 pts/100 poss home-court
   term was tested and lost to 0.0 on Brier and log loss), so
   teams that have played most of their first games at home get
   no home-court effect removed from their ratings; home court
   lives only in the predictions (predict.py).

Next step if you want to take it further: keep updating daily as
the sample grows, and re-check the prior and the solve against
KenPom's published numbers as the season fills in.

## Data grab (full, Nov 2026)

`fetch_full.py` pulls three seasons from the free ESPN endpoints
(scoreboard with groups=50, full summary JSON per game):
2024-25 (Nov 4, 2024 to Apr 7, 2025), 2025-26 (Nov 3, 2025 to
Apr 6, 2026), and 2026-27 to date (from Nov 2, 2026).
Raw summaries
live in `data/raw/summary/{event_id}.json`, parsed games in
`data/games_2024_25.json`, `data/games_2025_26.json`,
`data/games_2026_27.json`. Teams list in `data/teams_parsed.json`
(365 teams). See `data/inventory.md` for per-season counts.
Checkpointed per date, so a re-run resumes where it left off.

## Player Profiles

`player_profiles.py` aggregates the raw box scores into per-player,
per-season profiles. It reads only local files, no network calls.

```
python3 player_profiles.py
    # writes data/players_2026_27.json and .csv, same for 2025-26
python3 player_profiles.py --season 2026-27 --team "Illinois Fighting Illini"
python3 player_profiles.py --season 2026-27 --player "Stojakovic"
python3 player_profiles.py --season 2026-27 --top pts_per_game --min-games 2 --limit 10
```

Each profile carries totals, per-game and per-40 numbers, shooting
splits (FG%, 3P%, FT%, eFG%, TS%), and KenPom-style ratings: ORtg
(simplified approximation, points per 100 possessions used, no
assist credit), %Poss usage, %Min, and RPR, our own
single-number rating (not KenPom's proprietary kPOY). The full JSON
stays local (too large for the push route); the repo gets the CSV.
Leaderboards (`--top`) have a minutes floor: a player must have
played at least 40% of his team's minutes to qualify, so a
two-minute cameo cannot top the ORtg list. Use `--min-min-pct 0`
to turn the floor off, or another number to change it.

Each profile has totals (GP, GS, MIN, PTS, FGM/FGA, 3PM/3PA, FTM/FTA,
REB, OREB, DREB, AST, TO, STL, BLK, PF), per-game and per-40 numbers,
and shooting: FG%, 3P%, FT%, eFG% = (FGM + 0.5*3PM)/FGA,
TS% = PTS / (2*(FGA + 0.44*FTA)). Percentages are null when the
denominator is zero. DNP players are excluded, so they do not count
as a game played. A player id appearing for two teams in one season
gets two profiles and is flagged in the run output.

The JSON file is the full local version (totals, per-game, per-40,
shooting, headshot URL). The CSV is a compact version with totals
plus per-game PTS/REB/AST and shooting, made for GitHub, because
the full JSON is too large for the snapshot push route (HTTP 413
above about 5 MB). Per-40 can be recomputed from totals and
minutes, and the headshot URL is deterministic from the ESPN
athlete id.

Current state (Dec 17, 2026):
2024-25: 6,298 events in `data/games_2024_25.json`, 5,759 D1
games used, 9,812 players in `data/players_2024_25.csv`.
2025-26: 6,318 events, 5,752 D1 games used, 10,027 players.
2026-27 to date: 1,937 D1 games used through Dec 16, 2026,
with player profiles in `data/players_2026_27.csv`, up to
14 GP.
Leaderboards, top-150, SHARP league rates, distributions and
player-profile ranks are D1 only.
Re-run `python3 player_profiles.py` to rebuild all three files
from the raw summaries on disk.
Tests: `python3 test_player_profiles.py`.

Player profile pages: `build_player_pages.py` writes
`players/<slug>.html` for players on top teams plus the top
players by RPR (including the directory at
`players/index.html`), not every player in the CSV. Each page has the headshot and bio, at-a-glance
RPR/PPG/RPG/APG/ORtg/TS% with ranks, season line (totals, per
game, per 40), shooting bars against the league average,
points breakdown, the RPR v1.2 component breakdown,
playmaking/defense/rebounding, consistency and last-7-days
trend, the full game log, and teammates. Height, weight, and
class year come from the roster pull, joined by ESPN
athlete_id, with players missing from the roster files left
blank, never guessed.

Player-stats research, corrected after a Nov 18 fresh-context
review (Block verdict, 7 blockers fixed): see
`docs/player-stats-research.md`. Research only, no code changed
by that doc; Phase 1 is not built yet.

Honest limits: height, weight, and class year come from the
roster pull (`fetch_rosters.py`, run Nov 28, 2026), joined by
ESPN athlete_id; players missing from the roster files have
no bio fields, never a guessed value.
Early-season numbers are still small samples (about 11 games
per team as of Dec 16, 2026), so per-game leaders can move fast. eFG% and TS% can read over 100% on tiny
samples when a player scores almost only on threes; that is the
standard formula, not a bug. One data quirk: athlete id 5325549
(Jeremiah White) appears for two non-D1 teams in 2025-26 (Paine
and Bluefield, 1 game each), likely an ESPN id reuse, not a
mid-season transfer. Verification: in a 25-game sample of
2026-27, summed player points matched the parsed team score in
25 of 25 games, both teams.

## Benchmark comparison (display only, NOT an input)

Bart Torvik's T-Rank is the live comparison column on the
ratings page, and his implied spread sits next to the model,
market, and Pinnacle on Predictions. It comes from his free
public CSV (`fetch_torvik.py`, refreshed in the morning daily
build) and is display only: it never feeds our ratings or
picks. KenPom is not scraped, not
used as an input, and no longer shown on the site. The old
hand-recorded KP column was removed Dec 11, 2026 because it
could not refresh daily. `rubric.md` keeps the original
comparison rules.

## Run it

The real pipeline, in order. Stdlib only, no dependencies.
The fetch steps (`fetch_full.py`, `predict.py`, `fetch_torvik.py`,
and the market/betting grabs) touch the network; the rest read
local files only.

```
python3 fetch_full.py --season 2026-27 --start 20261117 --end 20261120
    # re-pull ESPN scoreboards and summaries for a date window;
    # checkpointed, so a re-run resumes where it left off
python3 player_profiles.py --season 2026-27
    # rebuild data/players_2026_27.json and .csv from the raw summaries
python3 build_prior_2026.py
    # rebuild the noshrinkw600 preseason prior, data/prior_2026_27.json
python3 write_ratings.py 2026-27
    # solve and write data/ratings_2026_27.csv
python3 build_page.py
    # rebuild index.html and every teams/*.html page
python3 predict.py --days 3
    # upcoming-game spreads, writes data/predictions_YYYY_MM_DD.csv
python3 score_predictions.py
    # score finished predictions into data/prediction_scores.csv
python3 track_signals.py
    # grade the six betting signals (and green *_agree flags)
    # into data/signal_scores.csv, last grab before tipoff
```

`daily_update.sh` runs the pipeline every morning on GitHub
Actions at 6:30 AM Chicago time, with an 8:00 AM backup run
(fetch recent games, profiles, prior, ratings, Torvik, site,
predictions, scoring, signal tracking, validation, then
push). Since Dec 17, 2026 the workflows are triggered by
cron-job.org (GitHub's scheduler kept dropping runs) and
GitHub Actions does the work: market lines at noon and
5:30 PM Chicago time, betting data five times a day (6:00 AM,
noon, 3:00, 5:30, and 7:30 PM), each grab saved timestamped
under `data/betting-history/` and refreshing Predictions. If
the predictions file ever lags the ratings, the site labels
it stale instead of presenting it as current.

Tests: `python3 test_solver.py` (solver and prior checks),
`python3 test_player_profiles.py`, `python3 test_predict.py`,
and the rest of `test_*.py`. Run them all with:

```
for f in test_*.py; do python3 "$f" || exit 1; done
```

## What is local-only (reproducibility)

The repo is a curated subset, not a full rebuild kit. These
files are intentionally local-only and are covered by
`.gitignore`, so a fresh clone cannot rebuild the site without
re-fetching:

- `data/raw/` (about 5.9 GB): the raw ESPN summary JSONs.
- `data/games_*.json` (about 15 MB per full season): parsed games.
- `data/players_*.json` (about 7-9 MB each): full player profiles.
- `data/teams.json`, `data/recruits_*.json`: team and recruit lists.
- `kenpom.db`: SQLite database from the prototype pipeline.

What the repo does carry: the derived CSVs
(`data/ratings_*.csv`, `data/players_*.csv`), the prior
(`data/prior_2026_27.json`), the built site (`index.html`,
`teams/*.html`), and all the code. With the local data files
present, the pipeline in "Run it" rebuilds everything. From
scratch, `fetch_full.py` re-pulls all three seasons from the
free ESPN endpoints, then the rest of the pipeline runs on
local files. No KenPom data is used anywhere.
