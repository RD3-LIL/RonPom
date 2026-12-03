# Pre-registration: fresh backtest and recency experiment

Written BEFORE running any new experiment, per the decide_what_matters v4 skill.
Date: 2026-11-13. Author: subagent run for RonPom refinement.

## Goal and decision

- Goal: predict, rung 1 only. No causal or intervention claim is being made.
- Decision: whether to change the live solver defaults (prior weight 300, no recency
  weighting, no margin cap) for College Ratings.
- Who acts: Ron, after this report. Nothing is adopted here. No solver default,
  live rating file, or GitHub push changes in this run.
- Cost of being wrong: adopting a tweak that only looked good on a mined test set
  makes live ratings worse and misleads predictions for the rest of the season.
- If the answer is no signal: keep prior weight 300, no cap, no recency, and record
  the no as a result.

## Base rate and reference class

- Always-home wins 63.7% of games in the 2025-26 test season. Any predictor must
  beat that on Brier, not just on accuracy.
- Old mined baseline, fit 2024-25 predict 2025-26, crossfit logistic: solver
  0.669 accuracy, Brier 0.2105, log loss 0.6081. Last season raw Net 0.661 / 0.2142
  / 0.6178. Always-home 0.637 / 0.2313 / 0.6552.
- Spread reference: model MAE 10.38 vs market 8.86, edge cover about 50% at 2, 3,
  and 5 points, below the 52.4% breakeven. The market is the magnitude benchmark.

## Primary metric and pass bars

- Primary metric: Brier score on the test season. Accuracy and log loss are
  secondary. Spread MAE is secondary and reported only where market lines exist.
- Prior weight 150 vs 300, fresh test: CONFIRM 150 only if fresh Brier improves
  by at least 0.003 over 300 with accuracy and log loss not worse by more than
  0.002 and 0.005. Otherwise keep 300. The old-test PW150 gain was only 0.0009
  on Brier, which is inside noise, so the fresh test must clear a real bar.
- Recency weighting: PASS only if fresh Brier improves by at least 0.003 AND old
  Brier does not worsen by more than 0.001, with accuracy and log loss not
  materially worse on either test. Otherwise reject.
- Exclusions, fixed before running: non-D1 games, unplayed games (0-0), games
  with stats_missing. Same filter as backtest.py played_d1.
- Independent units: games are the scored rows, but teams repeat, so the
  effective sample is smaller. The fresh test is about 600 games over about
  10 days in early season, so a Brier move under 0.003 is treated as noise.
- Stopping rule: one tweak at a time, four new trials maximum in this run
  (listed below). No further tweaks if recency fails both tests. No adoption
  on the mined old test set alone.

## Trials pre-registered in this run (trial count)

New trials, 4 total:
1. Fresh baseline, fit 2025-26 predict 2026-27 to date, prior weight 300, no recency.
2. Fresh prior weight 150, same fit and test, no recency.
3. Old recency, fit 2024-25 predict 2025-26, prior weight 300, linear recency.
4. Fresh recency, fit 2025-26 predict 2026-27 to date, prior weight 300, linear recency.

Previously mined trials on the old test set, counted here, not repeated:
home court in solver at 2.0, 3.0, 4.69 (3 trials, all rejected), blowout cap 20
(1 trial, rejected), prior weight 150 (1 trial, marginal, not adopted).
Cumulative trials on the old test set including this run: 5 mined + 1 new
(old recency) = 6. The fresh test has 3 trials in this run (baseline counts
as the reference, not a tweak).

## Recency design, locked before running

- Domain reason: teams evolve through a season. Late-season games reflect the
  rotation that actually finished the season, freshman development, injuries
  healing or accumulating, and transfers gelling. Early-season games with
  experimental rotations are less informative about the team that finished
  the season. KenPom weights recent games more for the same reason.
- Exact formula, linear ramp by date within the fit season only:
  f(date) = 0.5 + 0.5 * (date - first_date) / (last_date - first_date).
  Earliest game gets weight 0.5, latest game gets weight 1.0. The factor
  multiplies the observation weight (possessions) in the solver only. Raw
  totals, efficiencies, and league averages use true possessions. Tempo
  observation weight is f instead of 1.0. One parameter, floor 0.5, locked.
- Would I keep it if the backtest got worse: no.
- What it is not: it is not a post-hoc margin scale, not a blowout cap, and
  not a change to the prior. The prior stays league-average for the fit season
  in all four trials, stated explicitly below.

## Prior choice for the fresh test

- Fit season 2025-26 uses a league-average prior, exactly as the old backtest
  used a league-average prior for 2024-25. Reason: a transfer-aware prior for
  the fit season would need 2025-26 minutes to weight 2024-25 ratings, and
  full-season minutes are not known at the prediction point (start of 2025-26).
  Using them would leak fit-season outcomes into the prior. The live 2026-27
  ratings use the real transfer-aware prior, but the backtest prediction uses
  fit-season ratings only, so the fit prior is the choice that matters here.
- A transfer-aware fit prior is a separate future trial, not part of this run.

## Spread and calibration diagnosis, analysis only, not trials

- Check AdjO vs AdjD compression by comparing the spread of predicted margins
  to the spread of market-implied margins and actual margins, and by the
  cross-fitted margin slope.
- Check Four Factors only if the box-score fields allow it, otherwise state
  that the data does not allow it.
- Report calibration buckets on the fresh test and compare with the old test
  middle buckets, 60-70% predicted vs 57.7% actual, 70-80% vs 66.7%,
  80-90% vs 73.8% on the old crossfit baseline.
- State whether the error is calibration or information, with evidence.
