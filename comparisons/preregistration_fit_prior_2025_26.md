# Pre-registration: transfer-aware prior for the FIT season

Written BEFORE running any new experiment, per the decide_what_matters v4 skill.
Date: 2026-11-13. Author: subagent run for RonPom refinement.

## Goal and decision

- Goal: predict, rung 1 only. No causal or intervention claim is being made.
- Decision: whether a transfer-aware prior for the fit season improves the
  fresh backtest enough to adopt it for College Ratings. The live 2026-27
  prior is already transfer-aware and is NOT changed by this run. This trial
  tests the same idea one season earlier, for the fit season (2025-26).
- Who acts: Ron, after this report. Nothing is adopted here. No solver
  default, live rating file, live prior file, or GitHub push changes in
  this run.
- Cost of being wrong: adopting a prior that only looked good because it
  leaked fit-season outcomes would make live ratings worse and would
  corrupt every future backtest that reuses the same construction.
- If the answer is no signal: keep the league-average fit prior, keep prior
  weight 300, and record the no as a result.

## Base rate and reference class

- Fresh baseline, fit 2025-26 (5,752 games, league-average prior), predict
  2026-27 to date (463 D1 games, all with a market line), prior weight 300,
  no recency, no cap: solver accuracy 0.810, Brier 0.1323, log loss 0.4119.
  Always-home Brier 0.1874, last season raw Net 0.1557. Spread model MAE
  10.97 vs market 9.00, edge cover 46.0-46.9%.
- Regime warning carried over: home teams won 79.7% of fresh test games vs
  63.7% in the fit season (early-season buy games), so Brier is the honest
  primary metric, not accuracy.
- Old mined baseline, fit 2024-25 predict 2025-26: solver 0.669 accuracy,
  Brier 0.2105, log loss 0.6081.

## Primary metric and pass bar

- Primary metric: Brier score on the fresh test season (fit 2025-26,
  predict 2026-27 to date). Accuracy and log loss are secondary. Spread
  MAE and calibration buckets are secondary and reported only.
- PASS only if fresh Brier improves by at least 0.003 over the fresh
  baseline (0.1323, so 0.1293 or better) AND accuracy is not worse than
  baseline (0.810). Otherwise keep the league-average fit prior.
- The 0.003 bar is the same bar used in the previous run (preregistration
  _fresh_backtest.md). The prior-weight-150 gain on the fresh test was
  0.0015 and was not confirmed; a prior change must clear a real bar.
- A paired Brier difference with standard error and 95% CI will be
  reported for interpretation, but the pass/fail decision uses the bar
  above, not the CI.
- Exclusions, fixed before running: non-D1 games, unplayed games (0-0),
  games with stats_missing. Same filter as backtest.py played_d1.
- Stopping rule: one tweak only, this single trial. No further tweaks in
  this run whatever the outcome. No adoption on the mined old test set
  alone; this trial is run on the fresh test only.

## Trial count

- This is 1 new trial. Cumulative trials on the old test set are unchanged
  (6, from the previous run); this trial does not touch the old test set.
- Fresh-test trials so far: baseline, prior weight 150, recency (3). This
  trial is the 4th fresh-test trial, the 1st that changes the fit prior.

## Prior construction, locked before running

Same shape and constants as the live transfer-aware prior
(build_prior_2026.py), with the weighting changed to be leak-free.
Formula, per team X in 2025-26:

- Roster R_X: players whose team in players_2025_26.json is X. ONLY the
  team field (membership) is read from that file. No totals, no minutes,
  no points, no games played from 2025-26 are used anywhere in the prior.
- For each roster player, last-season record: the player's profile in
  players_2024_25.json, by athlete_id. Weight w_i = totals.min from
  2024-25 (minutes played last season). Source team S_i = team in
  2024-25. Players with no 2024-25 profile are new (freshmen, DNPs,
  walk-ons): w_i = 0, they contribute nothing to the blend.
- Source rating: rating of S_i in ratings_2024_25.csv (adj_o, adj_d,
  adj_t). If S_i has no 2024-25 rating (non-D1 source team), that player
  contributes the league average for that component and still counts as
  informed.
- Blended rating: minutes-weighted mean of source ratings over informed
  players (w_i > 0), weights w_i.
- League averages: mean of ratings_2024_25.csv, adj_o = adj_d = 107.07,
  adj_t = 67.88. These are the same values prior.py would compute as the
  mean of last-season ratings.
- Informed share: info = min(1, sum(w_i over informed players) / 6626),
  where 6626 is the median total minutes of a D1 team in 2024-25
  (computed from players_2024_25.json, D1 teams only, before this
  preregistration was written). Returning share = sum(w_i for S_i == X)
  / 6626, transfer share = sum(w_i for S_i != X) / 6626, each capped so
  their sum is at most 1. The median denominator is used instead of the
  team's own 2024-25 total so a long tournament run does not shrink the
  share; both denominators give nearly the same mean share (0.585 vs
  0.580), so this choice is not load-bearing.
- Prior value, exactly as build_prior_2026.py:
  prior_o = L_o + info * 0.85 * (blended_o - L_o)
  prior_d = L_o + info * 0.85 * (blended_d - L_o)
  prior_t = L_t + info * 0.70 * (blended_t - L_t)
- Prior weight: 300 * (0.25 + 0.75 * info), exactly as the live prior.
  Teams with no informed players get the league average, has_prior False,
  prior_weight 150.
- Duplicate profiles: 10 athlete_ids appear twice in 2024-25, 2 in
  2025-26, all involving a one-game appearance at a second team. Rule,
  locked here: for 2024-25, use the profile with the most minutes as the
  player's last-season record. For 2025-26 roster membership, if a player
  appears on two teams, prefer the D1 team, else the first listed.
- Would I keep it if the backtest got worse: no.

## Leakage guard, locked before running

- The prior uses ONLY: (a) ratings_2024_25.csv, (b) team membership from
  players_2025_26.json (athlete_id + team only), (c) totals.min and team
  from players_2024_25.json, (d) the median D1 team total minutes in
  2024-25.
- It uses NO 2025-26 game outcomes, NO 2025-26 minutes, points, games
  played, or any other 2025-26 statistic, and NO 2026-27 data of any kind.
- The one subtle point, stated plainly: roster membership for 2025-26 is
  recovered from the full-season players_2025_26.json file, which is
  written after the season. Membership itself is a preseason fact (a
  player was on the roster at season start whether he first appeared in
  November or February), and only the membership field is used, so no
  outcome information enters. The same limitation as the live prior
  applies: DNP players are excluded from the profiles, so deep-bench
  roster players are missed and shares read low. That is a measurement
  undercount, not a leak.
- Verification, to be done before the trial runs: grep the prior-building
  code for any read of 2025-26 totals/minutes and confirm there is none;
  assert the prior is identical if the 2025-26 games file is replaced by
  an empty file (the prior builder must not read it at all); check that
  no prior value changes when 2025-26 game outcomes are shuffled.
  The shuffle check is the direct test: the prior is a function of
  preseason inputs only, so shuffling fit-season outcomes cannot move it.
- The prior is a preseason prior, so it is used in every solve of the
  fit season, including the two half-season crossfit solves that fit the
  logistic and the half-season solves that fit the spread slope. That
  matches the baseline, where the league-average prior was also used in
  every solve, and it is not leakage: the prior was knowable before the
  fit season started.

## Domain reason

- The fit season currently starts from a league-average prior, which
  says every team is average until games prove otherwise. That is
  pessimistic, not optimistic, and it throws away real preseason
  information: most of a team's rotation played somewhere in D1 last
  season, and where they played predicts how good they are. The live
  2026-27 prior already showed this helps early-season ratings: the
  KenPom top-25 comparison improved from rho 0.342 (league-average
  prior) to 0.592 (transfer-aware prior), and LSU's prior went from Net
  0.0 to +6.4 when its 64% transfer minutes were counted toward the new
  team instead of being dropped. The question is whether the same
  construction, built leak-free, improves out-of-sample prediction on a
  fresh test, or whether the early-season KenPom agreement was cosmetic.
- This attacks the actual weak spot (the early-season prior), not the
  games the solver already uses well. Recency across seasons was
  rejected and prior weight 150 was not confirmed, so the prior is the
  remaining untried adjustment.
