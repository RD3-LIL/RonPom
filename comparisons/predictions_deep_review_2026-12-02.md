# Predictions deep review: College Ratings, December 2, 2026

A deep, critical, super long analysis and evaluation of the predictions
page and the model behind it. Written December 2, 2026, from the files
on disk, with every headline number recomputed from
`data/prediction_scores.csv` and from a fresh run of the backtest code.
Analysis only. No site code was changed for this review, and nothing
in it was pushed.

Author role for this review: the quant. The standard applied
throughout is the lab's own: out-of-sample or it does not count,
report n and p with every claim, and a failed idea stays failed
until new evidence revives it.

## 0. Executive summary

### The one-paragraph verdict

The predictions page is an honest, well-instrumented page built on a
model that is good at picking winners and mediocre at calling
margins, and the gap between those two facts is the whole story.
Live, the model picks the winner 71.4% of the time (728 games),
beats its own backtest baseline on accuracy, Brier, and log loss,
and sits only 0.32 points behind the market on spread MAE on the
same games (10.20 vs 9.88, n=430, paired t=1.65, p about 0.10).
On the full-season backtest the gap is much bigger (10.39 vs 8.86,
n=4,766), and the model has no betting edge at any disagreement
threshold. The model and the market miss the same games: their
errors correlate 0.94 live, and their RMSEs are nearly identical
(12.52 vs 12.40). Most of the remaining error is game variance
nobody in this system can see, not a fixable model defect. The
real, fixable defects are narrower and specific: the model
compresses big margins toward zero from both ends, it under-calls
routs badly (bias -7.41 in games decided by 20+ points live), its
early-season ratings carry a home-schedule bias the solver does
not remove, and its win probabilities were overconfident before
the temperature fix and are still unvalidated after it (only 108
scored games use T=1.5). Nothing tested in this review creates a
betting edge, and one popular idea, blending the spread toward the
market, improves MAE a lot while destroying the edge signal by
construction. The best next steps are not new features. They are:
within-season recency (the one big idea never actually tested),
a defense-specific prior, a pace/OT fix, and presentation changes
that stop the page from implying more than the numbers support.

### Headline numbers, all recomputed for this review

| Metric | Live 2026-27 (recomputed) | Backtest 2025-26 (reproduced) |
| --- | --- | --- |
| Games scored | 728, one row per game, 0 duplicates | 4,766 with a market spread |
| Accuracy | 71.4% | 67.0% |
| Brier | 0.1794 | 0.2102 (0.2047 at T=1.5, selection-biased) |
| Log loss | 0.5231 | 0.6074 (0.5913 at T=1.5, selection-biased) |
| Model spread MAE | 10.03 all, 10.20 same-subset (n=430) | 10.39 |
| Market spread MAE | 9.88 (n=430) | 8.86 |
| Model vs market MAE gap | 0.32 (paired t=1.65, p about 0.10) | 1.53 |
| Model bias | +0.07 | +0.38 |
| Edge cover, 2+ pts | 56.2% (n=235, p=0.124) | 50.6% (n=3,634) |
| Edge cover, 3+ pts | 51.2% (n=170, p=0.625) | 50.6% (n=3,104) |
| Edge cover, 5+ pts | 54.8% (n=84, p=0.332) | 49.6% (n=2,103) |
| Edge cover, 8+ pts | 68.6% (n=35, p=0.028 nominal) | 48.3% (n=1,081) |
| Edge cover, 12+ pts | 76.9% (n=13, p=0.038 nominal) | 52.9% (n=397, p about 0.42) |

The 8+ and 12+ live cover rates look significant and are not a
finding. They rest on 35 and 13 games, they were found by scanning
thresholds after seeing the data, and the full-season backtest
says 48.3% and 52.9% on 1,081 and 397 games. The live 8+ rate
contradicts the backtest; the backtest wins that argument until
500 live games at that threshold exist.

### Top 5 findings

1. **The live MAE gap is small and not significant, and the
   backtest gap is large and real.** Live, the model trails the
   market by 0.32 points on the same 430 games, paired t=1.65.
   That is consistent with no difference at all. On the
   full-season backtest the gap is 1.53 points on 4,766 games.
   Both can be true: the live sample is 12 betting nights, home
   heavy, early season, and 59.1% of scored games have a market
   line at all. Do not quote the live gap as the model's quality.
   The backtest gap is the honest number for the model's quality,
   and the live gap is a running tally that will move.
2. **Model and market errors are the same errors.** Live, the
   correlation between model error and market error is 0.94, and
   RMSE is 12.52 for the model vs 12.40 for the market. The
   market is not beating the model by seeing different games
   better; both systems are surprised by the same games. That
   caps how much any ratings-only improvement can gain: the
   shared component is game variance (shooting nights, fouls,
   garbage time, motivation), and closing the remaining 1.53
   backtest points requires information the ratings do not have
   (injuries, rest, lineups, motivation), not a better average
   of the same box scores.
3. **Compression is real, in both samples, and post-hoc scaling
   cannot fix it.** Backtest bucket bias runs +7.75 (away by
   14+, n=55) to -7.05 (home by 21+, n=209). Live, routs
   (|actual| 20+, n=171) carry bias -7.41 and MAE 15.46 vs
   market 13.78, and 11.5% of scored games (84 of 728) have
   |model error| 20+, contributing 28.9% of total absolute
   error. A global linear stretch (fit cross-fitted, +1.43 +
   1.061 x pred) makes backtest MAE worse (10.61 vs 10.39),
   a slope-only stretch makes it worse (10.65), a piecewise
   stretch of only the extremes makes it worse (10.41 to
   10.48 in this review's rerun), and shrinking toward zero
   helps the backtest slightly (k=0.9, 10.27) while hurting
   live (10.05 vs 10.03). The compression lives in the
   ratings, not in the scale.
4. **The prior-weight direction in the filed backtest note is
   backwards on the spread test.** The filed note suggests a
   lower prior weight so ratings spread out more. Rerun for
   this review: prior weight 600 gives backtest spread MAE
   10.32, weight 300 gives 10.39, weight 150 gives 10.47.
   More shrinkage helps the spread slightly; less hurts it.
   (Caveat: this varies the weight toward a league-average
   prior in a full-season fit, which is not the same knob as
   the live noshrinkw600 prior value. See section 6.)
   Separately, prior weight 150 does improve Brier slightly
   on two tests (paired -0.0009 and -0.0015, CIs exclude
   zero) while losing accuracy and disagreeing on spread MAE,
   which is why it stays unadopted.
5. **The page is honest about the scorecard and misleading
   about the spread.** The scorecard section is the best part
   of the page: same-subset MAE, z and p beside edge cover,
   the full-season backtest next to the live rate, trap games
   suppressed below n=10. The spread column itself is the
   weak part: it shows a model margin and a market line with
   no uncertainty, no statement of how far off a typical
   margin is (about 10 points), and an Edge column that
   reads as a pick. The matchup panels show percentile bars
   for both teams but no statement that the model's own
   spread error is about 10 points, which is larger than
   most of the edges it displays. A reader can leave the
   page believing a 4-point edge is a strong signal. On the
   backtest it covers 50.6%.

### Top 5 recommendations, ranked

Ranked by expected MAE reduction times evidence strength.
Expected impacts are for spread MAE on the backtest unless
stated, and every one needs the validation gate in section 12.

1. **Within-season rolling-origin recency.** Expected: unknown,
   plausibly 0.1 to 0.3 points, the only untested idea with a
   mechanism that fits the data. Evidence: medium (the
   cross-season recency test failed, but it tested a different
   question; KenPom re-weights within season for a reason).
   Cost: medium (rolling refits). Gate: Brier -0.003 with
   accuracy not worse on a pre-registered rolling test.
2. **Defense-specific prior (stronger shrinkage on AdjD).**
   Expected: 0.05 to 0.15 points, mostly in the big-favorite
   buckets. Evidence: medium-low (AdjD spread 6.42 vs AdjO
   7.50 in fit ratings; defense is noisier). Cost: low (two
   constants in the solver). Gate: Brier -0.002 plus bucket
   bias movement on the frozen pair.
3. **Blend the displayed spread toward the market, 20 to 30
   percent, as a presentation decision, not a model change.**
   Expected: 0.5 to 0.8 points of displayed MAE (backtest
   10.39 to 9.63 at a=0.3), at the cost of the edge signal.
   Evidence: strong for MAE, conclusive against edge.
   Cost: trivial. Gate: decide explicitly what the spread
   column is for. If it is for calling margins, blend it. If
   it is for finding disagreements, do not touch it, and say
   so on the page. Do not do both silently.
4. **Pace fix: tempo interaction plus OT normalization.**
   Expected: 0.05 to 0.15 points, concentrated in blowouts
   and OT games. Evidence: low-medium (mechanism is sound,
   size is a guess). Cost: medium (OT rescaling needs care).
   Gate: spread MAE -0.1 on the frozen pair, bucket biases
   move.
5. **Re-fit the logistic on full-season ratings with
   time-blocked cross-validation, then re-test temperature
   on fit-season data only.** Expected: Brier -0.002 to
   -0.005 on win/loss, no MAE change by construction.
   Evidence: medium (the current S-shape may be an artifact
   of half-season crossfit ratings). Cost: low-medium.
   Gate: beats T=1.0 on the test season and the 60-90%
   bucket gap shrinks, then survives 500 live games.

## 1. What was verified, and how

### Files read

`predict.py`, `backtest.py`, `solver.py`, `spread_backtest.py`,
`score_predictions.py`, `trap.py` (skimmed for thresholds),
`prior.py` (prior construction), and the `build_page.py`
predictions machinery (`predictions_section`,
`_scorecard_html`, `_spread_backtest_html`, `_live_edge_text`,
`_matchup_detail`, `_merged_compare_chart`, `_trap_cell`).
Comparison files read in full: `spread_backtest_2025_26.md`,
`backtest_2025_26.md`, `home_court_2026-11-20.md`,
`grok_fixes.md`, `cap_experiment_2026-11-20.md`,
`prior_value_shrink_2026-11-20.md`,
`diagnosis_spread_calibration.md`, `trap_backtest_2025_26.md`,
`live_predictions_scorecard.md`, `mined_analysis_v1.md`,
`mined_analysis_v2_shots.md`, `raw_mining_v2_shots.md`, and
the Quant Lab sports-betting case study
(`~/workspace/quant-lab/sports-betting/README.md`).
Two fresh-context sub-reviews were run for this report, one on
model code and backtest history, one on mined data and page
presentation, and their findings are folded in below with
attribution in the text where they add a number.

### Numbers recomputed, not quoted

- Live: all headline numbers in section 0 were recomputed from
  `data/prediction_scores.csv` (728 rows) by an independent
  script (`/tmp/live_analysis.py`, output in
  `/tmp/live_analysis_out.txt`). They match the filed scorecard
  to the second decimal: accuracy 71.4%, Brier 0.1794, log loss
  0.5231, model MAE 10.03 all and 10.20 same-subset, market
  9.88, edge cover 56.2% / 51.2% / 54.8% at 2 / 3 / 5 pts.
- Backtest: the spread backtest was rerun from code
  (`/tmp/backtest_exp.py`, output in `/tmp/backtest_exp.json`
  and `/tmp/backtest_exp_out.txt`). Baseline reproduced
  exactly: model MAE 10.385, market 8.863, bias +0.382,
  cover 50.6% / 50.6% / 49.6% at 2 / 3 / 5 pts, cover 48.3%
  at 8 pts (n=1,081) and 52.9% at 12 pts (n=397).
- Market coverage by lead time was recomputed from all
  `data/predictions_*.csv` files: lead 0 days 87.2% with a
  line (428 of 491), lead 1 day 22.2% (106 of 478), lead 2
  days 0.0% (0 of 578). The page's stated 87% / 22% / 0% is
  exact.
- One correction to the task brief: the brief said live MAE
  gap is smaller than backtest "but the market still wins".
  That is right, and the size matters: live gap 0.32 on 430
  games is not statistically significant (paired t=1.65),
  while the backtest gap 1.53 on 4,766 games is. The live
  gap should not be quoted without its n.

### What this review did not do

No site code was changed, no HTML was rebuilt, nothing was
pushed. The improvement tests in section 6 are computations
on saved predictions (live) and on a fresh backtest run
(2025-26), not edits to the model. The shot-quality and
mined-data tests cited are from the filed analyses, rerun
numbers are quoted from those files, not re-executed here
except for the shot-row counts (713,827 shots in 2024-25,
738,247 in 2025-26, 203,462 in 2026-27, counted from
`data/mined/shots_*.jsonl`).

### A note on staleness in the filed comparisons

`comparisons/backtest_2025_26.md` on disk still shows the old
home-court 4.69 numbers (accuracy 0.669, Brier 0.2105, log
loss 0.6081). The updated 5.33 numbers (0.670 / 0.2102 /
0.6074, n=5,752) live in `home_court_2026-11-20.md` and in
the `predict.py` header, but that comparison file was not
regenerated. `spread_backtest_2025_26_pw150.md` likewise
still uses home court 4.69. The predictions page itself
quotes the updated numbers, so the page and one filed report
disagree by 0.001 on accuracy and Brier. Small, but it is
exactly the kind of drift that erodes trust in the numbers
on the page. Regenerate the stale files (section 12).

## 2. Live performance, recomputed and split apart

Source: `data/prediction_scores.csv`, 728 rows, November 11 to
December 2, 2026. One row per game, latest forecast before
tipoff, so no duplicate counting: 728 rows are 728 unique games
(verified). Prediction dates run November 11 to November 30.
430 games (59.1%) have a market line; the rest have no edge
and no market MAE, which is a selection effect in every
market comparison below (see section 2.5).

### 2.1 Headline, with uncertainty

Accuracy 71.4% (520 of 728) vs backtest baseline 67.0%. Brier
0.1794 vs 0.2102. Log loss 0.5231 vs 0.6074. Model spread MAE
10.03 on all 728, 10.20 on the 430 with a line. Market MAE
9.88 on the same 430. Model bias +0.07, market bias +0.97.
Model RMSE 12.52, market RMSE 12.40. Model vs market MAE (how
far the model sits from the market) is 3.19 points live, vs
5.35 on the backtest: live, the model's margins are much
closer to the market's than the frozen-rating backtest
suggests, because live ratings update daily and the prior
fades.

The accuracy and Brier gains over baseline flatter the model.
The live sample is home-heavy early season: home teams won
more often than the 63.7% backtest rate, and buy games
dominate November. Accuracy on a home-heavy sample is easier
to earn. The right live comparison is the paired one, model
vs market on the same games, and there the model loses by
0.32 points with a paired standard error of 0.19 (t=1.65,
n=430). That is a small, non-significant deficit, not a
verdict in either direction.

### 2.2 Where the model actually misses

Splits below are model MAE / market MAE (same-subset market
MAE where shown) / bias (predicted minus actual) / n. Market
MAE is only over games with a line, so the two MAEs in a row
are on slightly different sets unless noted; the headline
same-subset comparison is 10.20 vs 9.88.

**Home / away / neutral.** Neutral-site games (n=161):
accuracy 61.5%, model MAE 9.18, market MAE 9.24, bias +0.63.
The model essentially ties the market on neutral floors
live, and beats it by 0.06, while on home/away floors
(n=567) it trails (10.27 vs 10.13). On the backtest the
pattern was reversed: neutral model MAE 10.60 vs market
9.02, home/away 10.36 vs 8.84. The live neutral result is
encouraging but small and confounded (neutral games early in
the season are mostly tournaments with mismatched teams).
Do not claim a neutral-site edge. Do note that the
no-home-court-on-neutral rule is working as designed live,
and the backtest neutral deficit has not reproduced live.

**Favorite / underdog (by predicted margin).** Predicted home
favorite (n=545): accuracy 75.4%, MAE 10.02, bias +0.59.
Predicted home underdog (n=183): accuracy 59.6%, MAE 10.05,
bias -1.45. MAE is the same; the win-pick accuracy differs
because favorites win more. No dog-specific MAE problem.

**Predicted margin size.** 0-3 pts (n=194): accuracy 53.1%,
MAE 9.49, bias +0.08. 3-7 (n=165): 58.8%, 9.85, +0.63.
7-14 (n=181): 76.8%, 10.25, +2.37. 14-21 (n=102): 93.1%,
10.66, -3.60. 21+ (n=86): 100.0%, 10.37, -1.47. The bias
swings from +2.37 in the 7-14 bucket to -3.60 in the 14-21
bucket: the model over-calls mid-size favorites and
under-calls large ones. That is the compression pattern in
miniature, and it is not monotone, which is why a global
scale fails (section 6).

**Actual margin size (where the error lives).** Close games,
|actual| 3 or less (n=112): model MAE 5.50 vs market 5.61,
bias +3.18. Mid, 3-10 (n=238): 8.13 vs 8.01, bias +3.66.
Blowouts, 10-20 (n=207): 10.17 vs 10.71, bias +0.45.
Routs, 20+ (n=171): 15.46 vs 13.78, bias -7.41. Two things
matter here. First, the model is actually slightly better
than the market on close and blowout games live; it loses
the MAE comparison almost entirely in routs. Second, the
bias in close and mid games is positive (+3.18, +3.66):
when the game ends close, the model had usually called a
bigger home margin than happened. That is partly selection
(the games that end close are the ones where the favorite
underperformed), not a pure model bias, and it should not
be read as "add 3 points to the dog".

**Routs dominate the error budget.** 171 of 728 games
(23.5%) ended by 20+ points. 84 games (11.5%) have
|model error| 20+, and they contribute 28.9% of total
absolute error. On the backtest the same story holds:
games with |actual| 20+ are 832 of 4,766 (17.5%) and
contribute 31.9% of model absolute error, and non-rout
model MAE is 8.56 vs market 7.40 (gap 1.16) against an
all-games gap of 1.53. Fixing routs would help the MAE
number, but routs are also where the market's information
advantage (it knows who will sit, who is hurt, who cares)
is largest, so expect only part of that gap to be
recoverable from ratings.

**Tempo.** Fast games, mean AdjT 71+ (n=91): accuracy 63.7%,
model MAE 10.88 vs market 11.38, bias +1.41. Mid tempo
67-71 (n=551): 73.0%, 9.81 vs 9.42, -0.09. Slow, under 67
(n=86): 69.8%, 10.51 vs 10.98, -0.27. The model beats the
market on fast and slow games live and loses in the middle,
where most games are. No tempo effect worth chasing on this
sample; the mid-tempo deficit is 0.39 points on 551 games
and the fast/slow wins are on 91 and 86 games.

**Team quality.** Best team in the game ranked top 25
(n=95): model MAE 11.06 vs market 10.44, bias -2.13.
Ranked 26-100 (n=218): 10.66 vs 10.62, -1.21. Ranked
101-250 (n=317): 9.31 vs 9.29, +1.22. Ranked 251+
(n=98): 9.94 vs 9.31, +1.36. The model loses most ground
when a top-25 team plays, and its bias flips sign: it
under-calls games involving good teams and over-calls
games involving bad ones. That is consistent with the
prior compressing the top of the table early in the season
(the prior is last season's rating regressed 0.85 toward
league, and the best teams have the most to lose from
regression), and with the home-schedule bias (good teams
play buy games at home early).

**Lead time.** Lead 0 days, same-day forecast (n=401):
accuracy 70.3%, MAE 10.34. Lead 1 day (n=271): 74.2%,
9.51. Lead 2 days (n=56): 66.1%, 10.31. No lead-time
degradation is visible; the 1-day sample is better than
same-day, which is the opposite of what staleness would
predict and is most likely opponent mix (1-day-out games
are the next day's slate, same-day includes the early
tournament games). The scored log keeps the latest
forecast before tipoff, so lead time here is the gap
between the prediction file date and the game date, not
the age of the ratings.

**By prediction file.** Accuracy ranges 53.3% (Nov 26,
n=15) to 81.8% (Nov 29, n=44) across files; MAE ranges
8.47 (Nov 29) to 11.18 (Nov 21). File-to-file swings of
this size are expected on 15 to 109 games. No file is an
outlier in a way that suggests a broken day, except Nov 17
(n=54, 0 market lines, MAE 10.81): that file simply has
no market comparison at all.

**Home court era.** Predictions made with home court 4.69
(n=372): accuracy 70.2%, MAE 10.49. With 5.33 (n=356):
72.8%, 9.54. The 5.33 era looks better, but the eras are
different dates, different opponents, and different
sample sizes; the era comparison is confounded by the
calendar. The clean home-court test is the grid in
section 6.4, which finds MAE flat between 3.5 and 5.33.

**Trap games.** 8 scored, accuracy 100% on win picks,
model MAE 8.72 vs market 10.25, underdog covered 6 of 8
and won 0 of 8 outright. The page correctly refuses to
quote a headline rate below n=10. Nothing can be learned
from 8 games except that the trap list is not obviously
broken live; the backtest (n=76, cover 47.4%) remains the
evidence, and it says no signal.

### 2.3 Calibration, split by logistic version

Pooled calibration looks bad in the 60-90% buckets because
it is dominated by pre-T1.5 forecasts (n=620 of 728).
Pre-T1.5: 60-70% predicted 0.648, actual 0.568 (gap
+0.080); 70-80% predicted 0.754, actual 0.627 (+0.127);
80-90% predicted 0.847, actual 0.744 (+0.102). The
overconfidence is real on that version, and it is the
reason T=1.5 was adopted.

T=1.5 (n=108): 50-60% predicted 0.552, actual 0.556
(gap -0.004); 60-70% 0.652 vs 0.650 (+0.002); 70-80%
0.756 vs 0.783 (-0.027); 80-90% 0.857 vs 1.000 (-0.143);
90-100% 0.937 vs 1.000 (-0.063). The middle buckets look
fixed. The top buckets now look underconfident, but on
16 and 19 games, where one miss moves the actual rate by
5 to 6 points. The small buckets are worse: 30-40% has
n=3 (actual 0.667), 40-50% has n=9 (actual 0.111, gap
+0.365). Nothing about T=1.5 can be judged on 108 games,
and the page says so. The honest statement is: T=1.5
fixed the specific 60-90% overconfidence it was adopted
to fix, on the test season it was tuned on, and its live
validation has not happened yet. The conservative fallback
T=1.25 (backtest Brier 0.2061 vs 0.2047 at T=1.5) remains
available if live validation disappoints, and the trigger
for switching should be written down now: if, at 500
post-change scored games, Brier is worse than the
pre-change live Brier on a comparable sample, or the
60-90% gap reappears above +0.05, switch to T=1.25 and
say so.

A refit of the logistic on the live scored games
themselves (in-sample, optimistic ceiling, section 6.5)
gives a=-0.027, b=0.134, vs current T=1.5 a=0.100,
b=0.099. The in-sample Brier gain is only 0.1794 to
0.1765. That is small, and it is in-sample, so the true
out-of-sample gain from refitting would be smaller
still. It also points the other way from T=1.5: the
live data, pooled across versions, wants a steeper
slope, not a flatter one. That contradiction is
unresolved and is itself evidence that 108 post-change
games cannot settle the temperature question. Do not
re-tune temperature on live data until the 500-game bar
is met.

### 2.4 Worst misses

The 15 worst model misses (|error| 25 or more) are
instructive in aggregate, not individually:

- Creighton vs Michigan, Nov 24, neutral: predicted home
  (Creighton) +13.3, actual -26, error +39.3. Market had
  -5.5. The model and the market disagreed by 18.8 points
  and the market was closer by 20 points. A neutral-site
  tournament game where the model trusted the home
  designation more than it should have.
- UTSA at Seattle U, Nov 11: predicted +11.5, actual -27,
  error +38.5. Market -16.5. Same pattern, road underdog
  won by 27.
- Lindenwood at Missouri State, Nov 30: predicted +11.8,
  actual -23, error +34.8. This is the skipped box-score
  game. The ratings excluded it, so the model predicted
  from stale ratings, and the actual final score (84-61)
  is in the scored log. The miss is not a model failure
  in the usual sense; it is a data failure, and it is the
  third-worst miss in the log. It also means the scored
  log contains a game the ratings never saw, which is
  correct scoring (the forecast was made, the game was
  played) but flatters no one.
- AR-Pine Bluff at UCLA, Nov 11: predicted +35.2, actual
  +69, error -33.8. Market -45.5. A 69-point win. The
  model under-called a rout by 34 points, and the market
  under-called it by 24. Nobody calls a 69-point game.
- South Alabama at SMU, Nov 20: predicted +14.1, actual
  +46, error -31.9. Southern Utah at Wake Forest, Nov 14:
  +6.5 vs +38. Norfolk State at Seattle U, Dec 1: +19.9
  vs +51.

The pattern across the worst 15: 9 are road underdogs
winning outright or favorites winning by 30+, and in 11
of 15 the market was also off by 15+ points in the same
direction. The model is not making a distinctive mistake
in these games; it is missing the same blowouts the
market misses, by more. The lesson is about variance,
not about a missing variable: a ratings model built from
season averages cannot predict a 30-point shooting night.

### 2.5 Market coverage and capture timing: the data is good, and lumpy

Market lines exist for 430 of 728 scored games (59.1%),
but coverage by prediction file ranges from 0% (Nov 17)
to 100% (Nov 20, Nov 26, Nov 29). By lead time, computed
over all 1,547 prediction rows in the dated files: same
day 87.2% have a line, one day out 22.2%, two days out
0.0%. The Dec 2 file is the clean example: 61 of 103
rows have a line, all 61 are Dec 2 games, all captured
in a single fetch at 19:28 UTC (13:28 Chicago), and the
Dec 3 and Dec 4 rows have no lines at all. The Edge
column is therefore a same-day column, and the page's
statement of that fact is exact.

Capture lag (market_captured_at to tipoff, n=331 rows
with both stamps): median 9.0 hours before tipoff, mean
9.8, range -0.1 to 29.4 hours. 88 rows were captured
under 6 hours before tipoff, 229 at 6-24 hours, 14 at
24-48 hours, none later. Market MAE by lag: under 6
hours 9.94 (n=86), 6-24 hours 10.01 (n=229), 24-48
hours 9.07 (n=14, noise). There is no staleness gradient
worth acting on: a line captured 20 hours before tipoff
is not measurably worse than one captured 3 hours
before, on this sample. Two rows have a capture stamp
after tipoff by 0.01 and 0.11 hours (South Dakota State
at Idaho State, Nov 20; Santa Clara at Illinois State,
Nov 24, both stamped at the run time, 25 and 6 minutes
after the listed tipoff). That is a rounding/tipoff-time
artifact in one or two rows, not a systematic leak, but
the scorer should exclude rows captured after tipoff
rather than scoring them, and the page should say the
line is the morning line, not a closing line.

The backtest market line has a worse provenance problem,
and the page is honest about it: it is the pickcenter
spread from ESPN's post-game summary, provider and
capture time dropped before the games file, so it is not
a verified closing line and the backtest edge cover is
not a tradable edge. The live line is better (morning
capture, timestamped) but it is also not a closing line,
and it is not the line a bettor could necessarily take
at 6 AM, since the scoreboard odds at fetch time are a
snapshot, not an offered price with limits.

## 3. The backtest, reproduced and decomposed

### 3.1 Headline, reproduced exactly

Fit 2024-25 (5,759 games, 364 teams, league OffEff 107.0,
tempo 67.9, league-average prior because no 2023-24 data
exists), predict 2025-26 (4,766 games with a market
spread). Rerun for this review reproduces the filed
numbers to the third decimal: model MAE 10.385, market
8.863, model bias +0.382, market bias +0.19, model vs
market MAE 5.351. Edge cover: 2 pts 50.6% (n=3,634),
3 pts 50.6% (n=3,104), 5 pts 49.6% (n=2,103), 8 pts
48.3% (n=1,081), 12 pts 52.9% (n=397). The 12-pt rate
has z=+0.20 vs breakeven, p about 0.42: not significant,
despite being the highest number in the table. Win/loss
on the same pair (n=5,752): accuracy 0.670, Brier
0.2102, log loss 0.6074, vs last-season raw Net 0.661 /
0.2142 / 0.6178 and always-home 0.637 / 0.2313 / 0.6552.
Home teams won 63.7% of test games.

### 3.2 Compression, in the bucket table

The bucket table is the most important table in the
backtest, and the page already shows it. Model bias by
market-spread size: away by 14+ (n=55) +7.75, away by
7-14 (n=342) +5.78, away by 0-7 (n=1,110) +3.10, home
by 0-7 (n=1,669) +0.45, home by 7-14 (n=1,035) -1.75,
home by 14-21 (n=346) -4.29, home by 21+ (n=209) -7.05.
Market bias is near zero in every bucket (-0.66 to
+0.55). The model shrinks big margins toward zero from
both ends: it under-calls away favorites by up to 7.75
points and home favorites by up to 7.05 points. Model
MAE is worst at the extremes too (11.63 away by 14+,
12.36 home by 21+), while market MAE is flattest there
(7.66 and 9.98). The fresh test (fit 2025-26, predict
2026-27 to date, n=463) shows the same shape flipped in
sign early in the season: home by 21+ bias -8.35, home
by 14-21 -4.81, overall bias -3.24, predicted margin SD
10.60 vs market-implied 12.97 vs actual 17.74. The
compression is not a one-season artifact.

Why it happens is structural, not a bug in one constant.
The solver shrinks every team's rating toward its prior,
the prior is last season regressed toward league, and the
margin is a difference of two shrunk ratings scaled by
possessions. Two shrunk ratings difference is shrunk
twice over. The filed diagnosis makes the same point
from the other side: fit-season rating SDs are AdjO 7.50
and AdjD 6.42, so at full-season scale the opponent
adjustment spreads ratings out more than the prior
shrinks them, and the prior is not the binding
constraint on spread. That cuts against the filed
suggestion that a lower prior weight would fix the
spread; section 6.3 tests it directly and finds the
opposite.

### 3.3 Error decomposition: how much is fixable

On the backtest, games with |actual| 20+ are 832 of
4,766 (17.5%) and contribute 31.9% of model absolute
error. Excluding them, model MAE is 8.56 vs market 7.40
(gap 1.16, vs 1.53 all games). So routs explain about
0.37 points of the 1.53 gap, roughly a quarter, and the
remaining 1.16-point gap on non-rout games is the
ordinary deficit. On live data the same split gives
routs as the largest single contributor (section 2.2).

The correlation argument bounds the rest. Live, model
error and market error correlate 0.94. If the model's
error were mostly model-specific noise, that correlation
would be much lower. A 0.94 correlation means the two
systems share almost all of their surprise, and the
model's independent error component is small. The RMSE
comparison says the same thing: 12.52 vs 12.40 live is
a 0.12-point gap, while the MAE gap is 0.32, so the
model's extra error is concentrated in the tails
(blowouts), not spread evenly across games. A ratings
improvement that shaves the average error by 0.1 points
is a real achievement in this setting; a claim of 0.5
points from a single tweak should be treated as
suspicious until it survives the frozen pair and a
fresh season.

### 3.4 Calibration on the backtest

Pre-temperature logistic, test season: predicted 0-10%
(n=26) actual 0.115; 10-20% (n=111) 0.155 vs 0.279;
20-30% (n=242) 0.257 vs 0.376; 30-40% (n=370) 0.354
vs 0.427; 40-50% (n=532) 0.452 vs 0.498; 50-60%
(n=730) 0.552 vs 0.559; 60-70% (n=852) 0.651 vs
0.577; 70-80% (n=1,001) 0.751 vs 0.667; 80-90%
(n=985) 0.849 vs 0.738; 90-100% (n=903) 0.947 vs
0.909. The S-shape is clear: underconfident at the low
end (the model says 15.5% and the home team wins 27.9%
of the time) and overconfident in the middle-high
buckets (60-90% over by 0.074 to 0.111). Cross-fitting
fixed the worst of the in-sample version (under 10% was
25.5% actual, over 90% was 87.3%), but the S-shape
remains. The fresh test did not reproduce the
overconfidence (60-70% 0.656 vs 0.685 actual, 70-80%
0.750 vs 0.762, 80-90% 0.855 vs 0.862, 90-100% 0.951
vs 0.954, nearly perfect). The assessment file warns
not to chase a calibration fix the fresh data does not
show, and this review agrees: the old-test
overconfidence may be specific to that test set or to
applying a half-season crossfit logistic to full-season
ratings. That is exactly what recommendation 5 tests.

## 4. The model, exactly

This section states the model as built, so that every
recommendation in section 8 can be judged against what
already exists. Sources: `predict.py`, `backtest.py`,
`solver.py`, `prior.py`, `spread_backtest.py`, and the
fresh-context model review run for this report.

### 4.1 The prediction formula

Possessions per team: `poss = FGA - ORB + TOV + 0.44 * FTA`.
The 0.44 coefficient is hard-coded with no source cited in
code. A 0.475 test was rejected as noise (section 5).

Expected possessions for a game: the plain mean of the two
teams' AdjT, `(AdjT_home + AdjT_away) / 2`. No home-tempo
term, no pace interaction, no overtime adjustment.

Predicted home margin, in points:

```
per_100 = (AdjO_H + AdjD_A - L) - (AdjO_A + AdjD_H - L) + hc
margin  = per_100 * poss / 100
```

L is league average OffEff and cancels algebraically, so
this is exactly `(AdjO_H - AdjD_H) - (AdjO_A - AdjD_A) +
hc`, the Net difference plus home court, scaled by
expected possessions. The rubric-literal formula
`(AdjO_H - AdjD_A) - (AdjO_A - AdjD_H)` was tested as a
diagnostic and is worse (accuracy 0.637, Brier 0.2308,
log loss 0.6542 vs solver 0.669 / 0.2105 / 0.6081,
n=5,752, old home-court version), because AdjD is points
allowed and the printed formula has the defensive term
backwards.

Home court: 5.33 pts/100 poss in predictions only, 0.0 on
a neutral floor. No per-team, per-conference, or altitude
term, no rest or travel term.

Spread formatting: favorite then points ("Illinois -6.5");
`|margin| < 0.05` prints "Pick'em".

Win probability: `P(home win) = 1 / (1 + exp(-(a + b *
margin)))`, z clipped to [-30, 30]. Live constants are
a=0.100, b=0.099, which are the cross-fitted fit-season
values a=0.150, b=0.148 divided by temperature T=1.5.
Temperature changes probabilities only; accuracy and
spread MAE are unchanged by construction.

Market spread and edge: ESPN scoreboard odds, first
numeric spread found in event then competition odds.
Home team's line, negative means home favored. Implied
market home margin is `-market_spread`. Edge is
`margin + market_spread` (model margin minus implied
market margin). Positive edge means the model likes the
home team more than the market. Cover is
`(actual - implied) * edge > 0`, strict, so a push on
the market line counts as a non-win. Live rows carry
`market_captured_at` (UTC fetch stamp, empty if no
line), `market_coverage` (fraction of rows in the file
with a line), and `edge_available`.

### 4.2 The solver

Damped Gauss-Seidel, fixed-point iteration, not a
least-squares solve. There is no explicit objective or
loss in the code. Model equations, for team i on offense
vs team j on defense, with possessions p and points/100
y:

```
y_ij = AdjO_i + AdjD_j - L + h * s_ij
p_ij = AdjT_i + AdjT_j - L_t
```

L is league average OffEff, L_t league average tempo, h
is home court per side (default 0.0), s is +1 home, -1
away, 0 neutral. Note h is per side: a home game swings
the expected margin by 2h, so total home court 5.33
corresponds to h=2.665 in the solver, not 5.33. That
dose error actually happened in the Nov 20 solver
home-court test and was corrected Dec 2; the corrected
run still loses (section 5).

League averages are unweighted means across teams, so a
1-game team counts as much as a 30-game team in the
anchor, which distorts the anchor early in the season
when game counts are uneven.

Iteration: teams visited in sorted alphabetical order
each sweep, in place, damping omega=0.5, max 500
iterations, tolerance 1e-6 on max absolute change across
AdjO/AdjD/AdjT in a sweep. `predict.py` refuses to
predict if the solver did not converge. AdjO/AdjD/AdjT
are initialized at the prior values.

Per-team targets are possession-weighted means of
game-implied values, shrunk to the prior:

```
target_Oi = (sum_p p * (y_ij - AdjD_j + L - h*s_ij) + w * prior_Oi) / (sum_p p + w)
```

with the analogous defensive target, and a tempo target
whose prior weight is converted to games (`w /
league_t`, about 8.8 games at w=600), so tempo is
anchored much more weakly in game units than offense
and defense are in possession units. That conversion is
undocumented outside the code.

The prior anchors two things: without it the system has
a shift degeneracy (add c to every AdjO, subtract c
from every AdjD, predictions unchanged) and disconnected
components on sparse data. Only when prior weight is 0
does the solver instead recenter mean AdjO and mean AdjD
to L after each sweep, and w=0 is not recommended on
sparse data.

### 4.3 The prior: noshrinkw600, exactly

Live prior, adopted Nov 14, 2026, from `prior.py` and
`build_prior_2026.py`:

```
prior_o = L_o + 0.85 * (own_last_AdjO - L_o)
prior_d = L_o + 0.85 * (own_last_AdjD - L_o)
prior_t = L_t + 0.70 * (own_last_AdjT - L_t)
prior_weight = 600 * (0.25 + 0.75 * info)
```

`info` is the returning + transfer minutes share of this
season's minutes played to date, DNP players excluded,
so it reads low, never high. Live info ranges 0.114 to
0.997, mean 0.693. Live weight therefore ranges about
201 to 599 possessions, mean about 462. At about 70
possessions per game, w=600 is about 8.6 games, w=462
is about 6.6 games. At 2 games played (about 140
possessions) a mean live prior is about 77% of the
weight; at 30 games (about 2,100 possessions) it is
about 18%. For comparison, the backtest default w=300
is about 4.3 games: about 68% at 2 games, about 12.5%
at 30 games.

Teams with no last-season rating get league average as
the prior value, with weight `600 * (0.25 + 0.75 *
info)`, or 300 if no current roster is in the profiles.
The 0.85 and 0.70 regressions are chosen constants, not
estimated, and the prior docstring says so: "If you
disagree with 0.85, change it", a choice that changes
year to year. There is no within-season decay of the
prior beyond mechanical dilution as games accumulate,
and no mechanism for a team to outgrow its prior faster
than its game count allows.

Important scope limit: the headline backtest does not
test this prior. It uses a league-average prior at
w=300 because no 2023-24 data exists to build a real
prior for the 2024-25 fit. The live prior's value has
only been validated on rolling-origin early-season tests
(n=364 to 1,215), not a full season.

### 4.4 Home court, exactly

Direct residual estimate on the hc=0 fit ratings:
`(actual - pred0) / (poss/100)`, fit season only. All
5,759 games: 4.69. Non-neutral 5,020: 5.16. Non-OT
5,434: 4.86. Non-neutral, non-OT 4,746 (adopted): 5.33.
Neutral only 739: 1.45 (neutral designated home won
60.9% in 2024-25, team quality not floor effect). OT
only 325: 1.71. Moving 4.69 to 5.33 moved the backtest
0.669 to 0.670 accuracy, Brier 0.2105 to 0.2102, log
loss 0.6081 to 0.6074. The estimate has no reported
confidence interval in the filed note, which is a gap:
a residual mean over 4,746 games with residual SD
around 12 points per 100 possessions has a standard
error around 0.17, so 5.33 plus or minus about 0.35 is
the honest precision, and the live grid in section 6.4
cannot distinguish 4.69 from 5.33 either.

The filed note states the consequence plainly, and so
does the solver docstring: published ratings are
home-schedule-biased early in the season, since most
early games are at home and no home-court effect is
removed from the ratings. The bias fades as road and
neutral games accumulate, but on a 4-5 game sample it
is real and it is in the published numbers.

### 4.5 What the model does not contain

No tempo interaction, no rest days, no travel, no
altitude, no injury, no lineup, no foul trouble, no
shot quality, no Four Factors as separate inputs, no
garbage-time handling, no overtime normalization, no
conference term, no opponent-specific matchup term
beyond AdjO/AdjD. The market's backtest advantage is
attributed in the files to injuries, rest, and
motivation, and nothing in the code closes that gap.
That is not an oversight to be fixed by adding one
variable; it is the boundary of what a box-score
ratings model can see, and any claim to close the
1.53-point gap from ratings alone should be met with
the correlation evidence in section 3.3.

### 4.6 Silent fallbacks and code risks

- Unknown team in prediction: league average, no flag
  on the row.
- Missing market line: edge None, coverage 0.0. Most
  games 2-3 days out have no line (0 of 578 at lead 2
  days), so edge is systematically missing early.
- `fetch_upcoming()` catches any scoreboard exception
  per date and continues, so a failed date silently
  drops that day's games.
- `market_spread()` takes the first numeric spread
  across event and competition odds with no provider
  label. The backtest market line is the post-game
  pickcenter spread with provider and capture time
  dropped before the games file, so it is not a
  verified closing line.
- Missing box score: game skipped, counted only in
  solver `info`, not surfaced on the page except in
  `skipped_games.json`. The Lindenwood game is the
  live example, and it stays excluded until removed by
  hand, while the daily fetch window moves past it.
- Gauss-Seidel visits teams in sorted alphabetical
  order with in-place updates, so sweep order is
  arbitrary and could matter on sparse or disconnected
  data. No order-sensitivity test exists.
- Hard-coded constants with no sensitivity test
  anywhere in the files read: damping 0.5, max_iter
  500, tol 1e-6, possessions coefficient 0.44, the
  0.25 floor in `600 * (0.25 + 0.75 * info)`, and the
  tempo prior-weight conversion `w / league_t`.
- Defense carries less signal than offense and the
  model treats them symmetrically: AdjD SD 6.42 vs
  AdjO SD 7.50 in the fit ratings, same prior weight,
  same regression, same damping. Nothing tests whether
  defense should be shrunk harder.

## 5. Everything already tested, and what it decided

Baseline for the full-season tests: fit 2024-25,
predict 2025-26, n=5,752 win/loss and n=4,766 with a
market spread, home teams won 63.7% of test games.
Breakeven for edge cover at -110 is 52.4%. This table
is the lab's own record, condensed from the comparison
files and verified where this review reran the code.
"Rejected" means tested and not adopted; it does not
mean "never think about again", but any revival needs
new evidence, not a new argument.

| Idea | Test | Result | Verdict |
| --- | --- | --- | --- |
| Margin cap 20, cap 15, per-poss 0.30 | Frozen pair, pre-registered: adopt only if 2 of 3 metrics (spread MAE, Brier, log loss) improve | Cap 20: accuracy 0.671, Brier 0.2117, log loss 0.6112, spread MAE 10.34 vs no-cap 0.670 / 0.2102 / 0.6074 / 10.38. Wins only spread MAE by 0.04, loses Brier and log loss, monotonically worse as cap tightens | Rejected. Live effect would have been large (Illinois Net 37.6 to 26.2, Houston to #1), which is why the backtest decided it, not the table look |
| Home court inside solver | Nov 10, in-sample logistic, HC 2.0 / 3.0 / 4.69; Nov 20 cross-fitted, HC 5.33; Dec 2 corrected dose h=2.665 | Nov 10: Brier 0.2207 / 0.2215 / 0.2230 vs baseline 0.2192, monotonically worse. Nov 20: 0.667 / 0.2124 / 0.6132 vs 0.670 / 0.2102 / 0.6074. Corrected dose: 0.669 / 0.2111 / 0.6099, spread MAE 10.44 vs 10.39 | Rejected, three times. Solver HC stays 0.0 |
| Home court re-estimate 4.69 to 5.33 | Direct residual mean, fit season only, neutral and OT excluded | Backtest 0.669 to 0.670, Brier 0.2105 to 0.2102, log loss 0.6081 to 0.6074 | Adopted. Live validation pending; live grid in section 6.4 cannot distinguish 4.69 from 5.33 |
| Prior weight 150 vs 300 | Frozen pair, plus fresh test (fit 2025-26, predict 2026-27 to date, n=463) | Old: Brier 0.2096 vs 0.2102 (paired -0.0009, SE 0.0001), accuracy 0.668 vs 0.670, spread MAE 10.45 vs 10.39. Fresh: Brier 0.1308 vs 0.1323 (paired -0.0015, SE 0.0004), accuracy 0.806 vs 0.810, spread MAE 10.68 vs 10.97 | Not adopted. Gain is about a third of the pre-registered 0.003 bar, accuracy moves the other way on both tests, spread MAE disagrees across tests |
| Recency, linear 0.5 to 1.0 within fit season | Frozen pair and fresh test | Old: accuracy 0.667, Brier 0.2121, log loss 0.6131, spread MAE 10.39 (paired Brier +0.0015, SE 0.0002). Fresh: 0.801 / 0.1356 / 0.4232, spread MAE 11.56 (paired Brier +0.0033, SE 0.0007) | Rejected for cross-season form. Within-season recency is untested and is recommendation 1 |
| Margin scale, linear and slope-only | Cross-fitted fit-season pairs only | Linear +1.43 + 1.061 x pred: MAE 10.61, bias +2.09. Slope-only 1.151 x pred: MAE 10.65, bias +1.07. Raw 10.39 / +0.38. At prior weight 150 the scales also lose | Rejected. Global stretch amplifies mid-range noise more than it helps extremes |
| Prior value shrink | Rolling origin 2025-26, cutoffs Nov 10/17/24 and Dec 1, next 7 days, pooled n=1,215 | Noshrink 0.757 / 0.1611 / 0.4826 / spread MAE 9.80. Value shrink 0.753 / 0.1618 / 0.4846 / 9.88. Worse on all four metrics | Rejected |
| Prior blend, player-level transfer blend | Rolling origin, n=364 game-slots (Nov 10 and 12 games appear twice, SEs understated) | Noshrink 0.734 / 0.1623 / 10.09. Blend 0.742 / 0.1589 / 10.59. Paired Brier -0.0034, SE 0.0040, not confirmed. KenPom judge: noshrink rho 0.744, MAD 4.4; blend rho 0.470, MAD 6.9 | Rejected. Blend pulls every prior down (Michigan +31.7 to +20.0, Illinois +26.5 to +11.1) by counting freshmen as league average |
| Recruit component, and noshrink plus recruiting hybrid | Same rolling design, n=364 | Recruit 0.745 / 0.1587 / 10.57, paired Brier vs blend -0.0003, SE 0.0002, a precise zero. Hybrid 0.736 / 0.1602 / 10.16, paired vs noshrink -0.0021, SE 0.0013, not confirmed; KenPom rho 0.604 vs noshrink 0.744 | Rejected. All three player-level prior designs lose to noshrinkw600 |
| Transfer-aware prior for fit season | Fresh test n=463, leakage-checked (zeroing 2025-26 stats leaves prior byte-identical) | Baseline 0.810 / 0.1323 / 0.4119, spread MAE 10.97. Transfer-aware 0.812 / 0.1322 / 0.4097, spread MAE 10.66. Paired Brier -0.0002, SE 0.0009, pass bar was 0.003 | Fails bar. Prior is diluted twice (about 12% weight by end of a 5,752-game fit, then a year later), so the effect is tiny by construction. Do not retry with a different share denominator |
| Prior informed-share freeze, roster share | Rolling origin 2026-27 n=854, and 2025-26 analogue n=1,426 | Roster share: Brier 0.1759 vs live 0.1757, paired +0.00020, CI [-0.00053, +0.00093]. Freeze day 7: paired -0.00004, CI [-0.00019, +0.00010]. Freeze day 21: no teams move more than 50 weight | Rejected. Roster weakens the prior by 57 possessions for no gain; freeze discards real information for no gain |
| Temperature T=1.5 | Scanned 5 temperatures on test season n=5,752 | T=1.0 Brier 0.2102, log loss 0.6074, 60-90% gap +0.087. T=1.25: 0.2061 / 0.5942 / +0.048. T=1.5: 0.2047 / 0.5913 / +0.013. T=2.0: 0.2058 / 0.5962 / -0.048 | Adopted provisionally, with selection-bias caveat. Must be judged on 2026-27 live without re-tuning. T=1.25 is the fallback |
| Platt recalibration | Tested on same logistic family | Alpha 0, beta 1, identical scores | Rejected as a structural no-op |
| Possessions coefficient 0.44 vs 0.475 | Frozen pair | 0.475: accuracy unchanged 0.6700, Brier -0.000021, log loss -0.000067, spread MAE +0.0022, edge cover unchanged | Rejected as noise; would churn every published rating by about a point for nothing |
| Shot quality (xPPS) | Chronological split 2025-26 and cross-season to live 2026-27 (section 7) | Test period MAE 10.298 vs baseline 10.216, worse by 0.081, paired t=-2.91, p=0.004. Live test worse by 0.126, p=0.004 | Rejected twice, significantly in the wrong direction |
| Mined play-by-play ideas: win-prob calibration, runs, clutch, foul trouble | Fit 2024-25, test 2025-26 on mined data | Win-prob: frozen Brier 0.2103 vs ESPN opening 0.1803; halftime 76.5% cover is a stale-line illusion. Runs: 12+ pt first-half run worth +10 in first half, -0.86 in second, out of sample. Clutch: r=0.122 across seasons, top-quartile clutch teams won 49.3% of close games next season vs 46.8% bottom. Foul trouble: star 2nd foul costs -0.60 pts, team still covers 49.8% | All killed honestly. See section 7 |
| Trap detector | Fit 2024-25, test 2025-26, n=76 trap games | Underdog covers 47.4%, wins outright 1.3%. Gap only (n=560): cover 54.3%. No signal | Kept as watch list only, correctly. It never touches the spread or win prob |

Two patterns in that table deserve emphasis. First, the lab's
discipline is working: the ideas that lose on Brier and log
loss stay out even when they win on one metric (cap-20 wins
spread MAE by 0.04 and stays out; prior weight 150 wins
Brier by 0.0009 and stays out). Second, the ideas that lose
are disproportionately the ones that add a variable or a
shrinkage: the model is already close to the information
limit of season box scores, and each addition mostly adds
variance. That is the prior this review carries into
section 8: the next gain, if there is one, is more likely
to come from using the same data better over time
(recency, prior timing) than from adding a new variable.

## 6. New tests run for this review

All tests below were run for this review, Dec 2, 2026. Live
tests are on the 728 scored games (430 with a market line)
and are labeled exploratory wherever they tune on the same
sample they score. Backtest tests are on the frozen pair
(fit 2024-25, predict 2025-26, n=4,766 with a spread) and
are out-of-sample in the proper sense, except where noted.
Scripts: `/tmp/live_analysis.py` and `/tmp/backtest_exp.py`,
outputs in `/tmp/live_analysis_out.txt`,
`/tmp/backtest_exp.json`, `/tmp/backtest_exp_out.txt`.

### 6.1 Blend toward the market: the biggest MAE lever, and it kills the edge

Backtest, predicted margin blended toward the implied market
margin, `pred' = pred + a * (implied - pred)`:

| Blend a | Model MAE | Bias | Cover 3+ (n) | Cover 5+ | Cover 8+ (n) |
| --- | --- | --- | --- | --- | --- |
| 0.0 (raw) | 10.39 | +0.38 | 50.6% (3,104) | 49.6% | 48.3% (1,081) |
| 0.1 | 10.11 | +0.36 | 50.2% (2,935) | 50.0% | 49.8% (858) |
| 0.2 | 9.86 | +0.34 | 50.3% (2,716) | 49.3% | 50.4% (637) |
| 0.3 | 9.63 | +0.32 | 49.8% (2,444) | 48.4% | 53.2% (447) |
| 0.4 | 9.43 | +0.30 | 49.6% (2,103) | 49.2% | 52.0% (279) |
| 0.5 | 9.26 | +0.28 | 49.5% (1,722) | 50.4% | 53.9% (102) |

Live, same test on the 430 games with a line: a=0 gives
MAE 10.20, a=0.3 gives 9.95, a=0.5 gives 9.87, a=0.7
gives 9.84. The linear-combination version
(`w * model + (1-w) * market`) gives live MAE 9.83 at
w=0.25 vs 9.88 for the market alone and 10.20 for the
model alone; on the backtest the equivalent blend is
still worse than the market alone at every weight (9.26
at 50/50 vs 8.86 for the market).

Read this carefully, because it is the most
misunderstood result in the review. Blending toward the
market is the single largest MAE improvement available,
about 0.5 to 1.1 points depending on weight, and it is
mechanical: the market is sharper, so moving toward it
makes the prediction sharper. But it does not create
information, and it destroys the thing the Edge column
is for. At a=0.3 the 3+ pt edge set shrinks from 3,104
games to 2,444 and its cover falls to 49.8%; at a=0.5
it shrinks to 1,722 games at 49.5%. The remaining
disagreements are the ones where the model still
insists after being pulled a third of the way toward
the market, and they cover at chance. The 8+ cover
rates at high blend (53-54%) rest on 102 to 447 games
and are not significant. There is no blend weight at
which the model both beats the market on MAE and keeps
an edge, because the edge was never in the margin
difference; it would have to be in information the
market lacks, and the blend test shows the margin
difference is mostly noise.

Recommendation 3 in section 8 follows directly: treat
blending as a presentation decision about what the
spread column is for, not as a model improvement. If
the column's job is to call the margin as accurately
as possible, blend it 20 to 30 percent and say so, and
retire the Edge column as a betting signal. If its job
is to show where the model disagrees with the market,
do not blend it, and show the 10-point typical error
next to every edge. What must not happen is a silent
blend that makes the spread look sharper while the
Edge column keeps implying a pick.

### 6.2 Shrink toward zero and cap the margin: both fail twice

Shrink `pred' = k * pred`. Backtest: k=0.9 gives MAE
10.27 and bias -0.07 (vs raw 10.39 / +0.38); k=0.95
gives 10.32 / +0.16; k=1.05 gives 10.46; k=1.1 gives
10.55; k=1.15 gives 10.65. Live: k=0.95 gives 10.02,
k=1.0 gives 10.03, k=0.9 gives 10.05, k=1.1 gives
10.12. The backtest says shrink a little; live says
do nothing. The disagreement is the finding: the
backtest's +0.38 bias is a property of frozen
full-season ratings, while live bias is +0.07 with
ratings that update daily. A shrink tuned on the
backtest does not transport to live. Do not adopt a
shrink factor. If the live bias drifts above +1.0 or
below -1.0 on 500 games, revisit with live data only.

Cap `|pred|` at C. Backtest: C=18 gives MAE 10.45,
C=20 gives 10.43, C=22 gives 10.41, C=25 gives 10.40,
C=30 gives 10.39, no cap gives 10.39. Live: C=15
gives 10.80, C=20 gives 10.36, C=25 gives 10.20,
C=30 gives 10.10, no cap gives 10.03. Capping hurts
monotonically on both samples. The cap is dead, for
the second time, on two independent samples. The
intuition that blowouts should be capped is wrong in
the data because the games the cap touches are the
games where the favorite really is that much better,
and the market agrees.

Piecewise stretch (leave |pred| 10 or less alone,
stretch only the excess by 1.1x, 1.2x, 1.3x).
Backtest: MAE 10.41, 10.44, 10.48 vs raw 10.39, bias
rising to +0.74. Also dead. The compression is not
fixable by any function of the predicted margin alone,
because the same predicted margin is right in the
middle of the distribution and wrong at the extremes
for different reasons (prior shrinkage at the top,
buy-game mismatch at the bottom).

### 6.3 Prior weight, rerun: higher helps the spread, lower hurts it

Backtest, varying only the prior weight toward the
league-average prior (this is the backtest knob, not
the live noshrinkw600 value knob; see the caveat
below):

| Prior weight | Model MAE | Bias | Cover 2 / 3 / 5 pts |
| --- | --- | --- | --- |
| 150 | 10.47 | +0.57 | 50.6% / 50.3% / 49.5% |
| 300 (baseline) | 10.39 | +0.38 | 50.6% / 50.6% / 49.6% |
| 600 | 10.32 | +0.12 | 50.7% / 50.1% / 49.9% |

The filed spread-backtest note suggests a lower prior
weight "so the ratings spread out more". On the spread
test that direction is wrong: weight 600 beats weight
300 by 0.07 points, weight 150 loses by 0.08. The
difference is small (about 0.07 on n=4,766; a paired
test was not run for this comparison and the gap
should be treated as suggestive, not proven), but the
sign is the opposite of the suggestion, and it agrees
with the Brier story in the other direction: prior
weight 150 wins Brier by 0.0009 while losing spread
MAE by 0.06. The two metrics want different prior
weights, which means neither is a clean win and the
choice should be made on the metric the page cares
most about. The page cares about both, so keep 300.

Caveat, stated twice because it matters: varying the
weight toward a league-average prior in a full-season
fit is not the same experiment as varying the live
prior, whose value is last season's rating regressed
0.85 toward league and whose weight is 600 scaled by
informed share. In a full-season fit the prior is
about 12% of the weight by season end, so its value
barely matters; early in a live season it is about
77% of the weight at 2 games. A live prior-weight
experiment has to be a rolling-origin test, not this
frozen-pair test. Do not change the live prior weight
on the basis of this table. Do correct the filed note's
suggestion, which the table contradicts.

### 6.4 Home court grid on live data: flat, as expected

Reconstructing a home-court-free margin from the scored
log (subtract the home-court points actually used,
`hc_used * poss / 100` with poss from the teams' AdjT,
non-neutral games only) and re-adding a grid of home
court values:

| Home court (pts/100) | Live MAE | Bias | Accuracy |
| --- | --- | --- | --- |
| 0.0 | 10.23 | -2.60 | 70.1% |
| 2.0 | 10.07 | -1.52 | 70.7% |
| 3.0 | 10.03 | -0.99 | 71.4% |
| 3.5 | 10.02 | -0.72 | 71.0% |
| 4.0 | 10.02 | -0.45 | 71.0% |
| 4.69 | 10.02 | -0.08 | 71.4% |
| 5.33 (live) | 10.03 | +0.27 | 71.3% |
| 6.0 | 10.05 | +0.63 | 71.7% |
| 7.0 | 10.10 | +1.16 | 71.7% |

MAE is flat at 10.02 to 10.03 from 3.5 to 5.33, and
accuracy is flat at 71.0% to 71.4% across the whole
grid. Home court is not the lever: the live data
cannot distinguish 4.69 from 5.33, and the 5.33 value
costs about 0.01 MAE points vs 4.69 on this sample,
which is noise. Keep 5.33, because it is the cleaner
fit-season estimate with neutral and OT games
excluded, not because live data validates it. The
bias column is the informative one: bias crosses zero
near 4.69, which is consistent with the fit-season
estimate, and the 5.33 bias of +0.27 is small. If the
live bias drifts past +1.0 on 500 games, that is the
signal to re-estimate home court from live residuals,
not to tune it by hand.

### 6.5 Logistic refit on live data: small, in-sample, contradictory

Fitting (a, b) on the 728 live scored games themselves
gives a=-0.027, b=0.134, vs current T=1.5 a=0.100,
b=0.099 and pre-T1.5 a=0.150, b=0.148. In-sample Brier
improves 0.1794 to 0.1765, log loss 0.5231 to 0.5154.
That is the optimistic ceiling: the true
out-of-sample gain would be smaller, and the fitted
slope is steeper than T=1.5, which points the other
way from the temperature fix. The contradiction is
unresolved because the pooled live sample mixes two
logistic versions and two home-court eras, and the
post-change subset is 108 games. Do not refit on live
data until the 500-game bar is met (section 12).

### 6.6 What the tests did not find

No test in this review found a subset with a
significant, backtest-confirmed edge. Live edge cover
by bucket is U-shaped and noisy: |edge| 0-1: 54.7%
(n=117); 1-2: 55.1% (n=78); 2-3: 69.2% (n=65);
3-4: 54.9% (n=51); 4-5: 37.1% (n=35); 5-6: 37.0%
(n=27); 6-8: 54.5% (n=22); 8+: 68.6% (n=35). A
U-shape with a trough at 4-6 points is not a signal;
it is what noise looks like when you cut 430 games
into 8 buckets. The model and the market disagree on
who is favored in only 41 of 430 games (9.5%), so
most "edge" is a magnitude disagreement, not a
direction disagreement, and magnitude disagreements
are exactly where the compression pattern lives.

## 7. Mined data and shot quality: real traits, no added signal

### 7.1 What exists

The raw ESPN summaries hold play-by-play, live win
probability, leaders, and standings. Mining v1
(`mine_raw.py`) produced 972,262 win-probability points
across 13,906 games, plus 5,836,973 mined play-by-play
events across three seasons. Shot mining produced
713,827 shot rows in 2024-25, 738,247 in 2025-26, and
203,462 in 2026-27 (1,702 games). The shot chart file
(`data/shot_charts_2026_27.json`) carries per-team shot
locations by zone. This is a large, real dataset, and
the question is whether any of it adds to a rating
that already watches the scoreboard. The answer so far
is no, twice over, and the reason is instructive.

### 7.2 The four mined ideas, all killed honestly

Fit on 2024-25, tested on 2025-26 (from
`comparisons/mined_analysis_v1.md` and the Quant Lab
sports-betting case study):

- **Win-prob calibration: no edge.** Frozen model Brier
  0.2103 (n=5,740) vs ESPN's opening win prob 0.1803.
  ESPN wins because it updates in season and the frozen
  model does not. The halftime-disagreement cover rate
  of 76.5% (1,419 of 1,855) is a stale-line illusion:
  the team leading at halftime covers the pregame
  spread, but that spread was gone by tipoff. A signal
  during a game cannot be bet against a pregame price.
- **Runs and comebacks: no edge.** A 12+ point
  first-half run is worth about +10 points in the
  first half and -0.86 points in the second half out
  of sample (2025-26, n=704 home runs). Runs are the
  score, not momentum.
- **Clutch: no edge.** Team close-game win rate
  correlates r=0.122 across seasons (n=360 teams).
  Top-quartile clutch teams in 2024-25 won 49.3% of
  close games in 2025-26 (n=90 teams) vs 46.8% for
  the bottom quartile (n=90). Noise.
- **Foul trouble: real cost, no edge.** A star's 2nd
  first-half foul costs his team -0.60 points on
  average (2025-26), about -0.81 if he sits 5+ minutes
  (n=2,878). But the fouling team still covers the
  pregame spread 49.8% of the time (3,028 of 6,083
  games with a spread), below the 52.4% breakeven. A
  real coaching number, too small to bet on.

Each of these is a good example of the lab's standard
working: the effect is measured, the betting test is
separate from the effect test, and the verdict follows
the betting test.

### 7.3 Shot quality: the cleanest null in the lab

Shot quality (xPPS) is expected points per field-goal
attempt from shot location: zone field-goal rate times
points value, zones rim, paint, mid, corner three,
above-break three. A team's pregame shot feature uses
only games on strictly earlier dates, plus late
2024-25 games with coordinates for the earliest
2025-26 dates. Coverage is essentially complete:
5,750 of 5,752 games in 2025-26 have a shot feature
for both teams. The feature is the shot-quality edge,
home minus away, in points per shot. The shooting
residual (actual minus expected points per shot) was
tested alongside it.

Test 1, chronological split in 2025-26: zone rates and
coefficient fit before Jan 1, 2026, tested from Jan 1
on. Fit period (n=2,206): residual is 1.13 plus 41.0
times the shot-quality edge (SE 8.5, t=4.83,
R2=0.0105). The feature moves predictions by a
material amount (SD 0.035 points per shot, fitted
coefficient near 41, typical adjustment 1.44 points),
so "too small to matter" is ruled out as an excuse.
Test period (n=3,544): baseline MAE 10.216, baseline
plus shot quality 10.298, worse by 0.081, paired
t=-2.91, p=0.004. Cover at 2+ / 3+ / 5+ pts is 49.9%
/ 50.1% / 49.7%. Brier unchanged at 0.2374.

Test 2, cross-season, fit 2025-26, test live 2026-27
through Nov 27 (n=1,179): baseline MAE 11.046,
baseline plus shot quality 11.173, worse by 0.126,
paired t=-2.85, p=0.004. Brier worse too (0.1720 vs
0.1710).

Test 3 asks why. Shot quality persists: first half of
2025-26 vs second half, 365 teams with 200+ attempts
in each half, correlation r=0.585 for shot quality,
0.682 for offensive xPPS, 0.372 for shooting residual.
It persists and still does not help, because AdjO and
AdjD already contain it. A team that takes better
shots scores more points, and that scoring is already
in its offensive rating. The residual regression finds
only 1 to 2 percent of margin variance left (R2=0.0105
in the fit half, 0.0230 on the full season), and the
fitted coefficient does not transport: 41.0 fit on the
first half, and the test half would have wanted a
coefficient near zero or negative. Shot quality is a
good description of a team and a useless addition to a
rating that already watches the scoreboard.

That sentence generalizes. It is the reason to be
skeptical of every "add this feature" proposal in
section 8, and the test any new feature must pass:
show the residual R2 after the ratings, not the raw
correlation with winning, and show it out of sample
on a chronological split. A feature that describes a
team is not a feature that predicts a margin.

### 7.4 What mined data could still be good for

- **In-game diagnostic only.** First-half shot quality
  vs second-half margin, controlling for pregame
  predicted margin and halftime margin, gives a
  coefficient of 11.68 (SE 2.08, t=5.61) on 2025-26
  (n=5,740). There is no halftime line in this
  dataset, so nothing here can be called an edge. It
  is a diagnostic for the Shot Profiles page, not a
  prediction input.
- **Garbage-time research.** The mined plays know
  when points were scored and by whom. That is the
  data a garbage-time discount (recommendation 4's
  cousin) would need, and the games file does not
  carry it. Before proposing a garbage-time test,
  check whether minute-level or lineup-level data
  exists in the mined plays; if it does not, the
  idea is not testable from this repo.
- **Rest and schedule.** The games file carries dates,
  venues, neutral flags, and conference-game flags.
  Rest days and travel distance are computable from
  what is already on disk, with no new data source.
  That is the cheapest untested variable in the repo,
  and it is the market's stated advantage. It belongs
  in the recency work (recommendation 1), not as a
  standalone feature.

### 7.5 Other data the predictions ignore

- **Rosters and player profiles.** Used for the prior
  (returning minutes) and for RPR, not for predictions
  beyond the ratings. A lineup or injury signal would
  need daily roster or injury data, which does not
  exist for free in this repo. Do not chase it without
  a named free source and a cost estimate.
- **Recruits.** Tested inside the prior (section 5),
  rejected. No role in game predictions.
- **SHARP (threes and free throws above league
  average).** A description of how a team scores, not
  an addition to AdjO, for the same reason as shot
  quality. It is already in the points.
- **Four Factors.** Correlations with fit-season
  ratings are eFG% vs AdjO +0.761, vs AdjD -0.358;
  TO% -0.605 / +0.320; OR% +0.426 / -0.423; FTR
  +0.101 / -0.053. They describe the ratings; they do
  not add to them. Any Four Factors proposal must pass
  the residual test in section 7.3.

## 8. Ranked recommendations, in full

Ranking rule: expected MAE reduction times evidence
strength, divided by cost and by risk of overfitting.
"Expected" is a range, not a promise; the falsification
test is part of the recommendation, not an afterthought.
Nothing here is a betting recommendation. No
recommendation below creates an edge on the evidence in
this review.

### 1. Within-season rolling-origin recency

**Hypothesis.** Downweighting older games within the
current season improves prediction, because rosters
are stable within a season and recent games reflect
current form, injuries, and rotations. The rejected
recency test (section 5) only covered cross-season
carryover: a linear 0.5 to 1.0 ramp across the fit
season, predicting the next season. That is a
different question, and the assessment file says so
explicitly. KenPom re-weights within season for a
reason, and this model does not.

**Test design (pre-register before running).**
Rolling origin during 2026-27: refit ratings weekly
(or game by game) with an exponential decay on game
age (try half-lives of 45, 30, and 21 days, plus a
linear ramp as a control), predict the next 7 days,
score accuracy, Brier, log loss, and spread MAE
against the no-decay baseline on the same games.
Pre-register the pass bar: Brier -0.003 with accuracy
not worse, the same bar used for prior weight 150.
Also pre-register a falsification check: apply the
decay only to the second half of the season; if the
gain disappears, it was a schedule-strength artifact
(schedules get harder or easier over the season), not
form. Report the result for each half-life, not just
the best one, and do not pick the half-life on the
test games.

**Expected impact.** Unknown; plausibly 0.1 to 0.3
points of spread MAE and a similar Brier gain, if it
works at all. The honest prior is wide: cross-season
recency failed by +0.0015 to +0.0033 Brier, so the
base rate for "recency helps" in this system is bad,
and within-season is a different mechanism, not a
different dose of the same one.

**Cost.** Medium: rolling refits are compute, not
concept, and the solver already runs daily. The
design work is the pre-registration and the
schedule-strength check.

**Falsified if.** Brier does not improve by at least
0.003, or improves only with accuracy worse, or the
gain is confined to one half-life with no pattern, or
the second-half-only check kills it.

### 2. Defense-specific prior

**Hypothesis.** AdjD is over-shrunk relative to AdjO
(SD 6.42 vs 7.50 in fit ratings) or defense is
noisier, so defense should get a stronger prior
(higher weight) or a stronger regression toward
league average than offense. That would reduce the
bucket bias on big favorites, where defensive gaps
are overstated.

**Test design.** On the frozen pair, grid over defense
prior weight (1.5x and 2x the offense weight) and
defense regression (0.75, 0.65 vs 0.85), scored on
Brier, log loss, and spread MAE by market-spread
bucket. Pre-register: Brier -0.002 plus bucket bias
movement in the right direction. Note the interaction
with recommendation 1: if recency is adopted first,
re-test the defense prior on top of it, not instead
of it.

**Expected impact.** 0.05 to 0.15 points of spread
MAE, mostly in the big-favorite buckets. Evidence is
medium-low: the SD gap is real, but a gap in spread
does not prove a gap in optimal shrinkage.

**Cost.** Low: two constants in the solver, plus the
frozen-pair runs.

**Falsified if.** No defense-specific setting beats
the symmetric baseline on Brier by at least 0.002,
or the bucket biases do not move, or the gain is only
in spread MAE with Brier worse (the cap-experiment
failure mode).

### 3. Blend the displayed spread toward the market (presentation decision)

**What it is.** Move the displayed predicted margin
20 to 30 percent of the way toward the market line.
Backtest MAE falls from 10.39 to 9.86 (a=0.2) or 9.63
(a=0.3); live MAE falls from 10.20 to about 9.95 at
a=0.3. At a=0.5 the backtest MAE is 9.26, still worse
than the market alone at 8.86.

**What it costs.** The edge signal. At a=0.3 the 3+
pt edge set shrinks from 3,104 to 2,444 games and
covers 49.8%; at a=0.5 it shrinks to 1,722 at 49.5%.
The matchup panels would show a spread that is
mostly the market, and the Edge column would be a
difference between two numbers that are no longer
independent. That is not a subtle cost; it changes
what the page is.

**Decision required, not a test.** There is no
experiment that resolves this, because both options
are defensible and they serve different readers. If
the spread column is for calling margins as
accurately as possible, blend it and say so, and
retire the Edge column as a betting signal (keep it
as a "model vs market" diagnostic with its cover
rate). If the spread column is for showing where the
model disagrees with the market, do not blend it,
and put the typical error (about 10 points) next to
every edge. What must not happen is a silent blend.
The current page does the second option honestly; the
blended version would be more accurate and less
useful for finding disagreements. Ron should choose
explicitly. This review leans toward not blending
the model spread, and instead adding the uncertainty
display in section 10, because the page's distinctive
value is the model's independent view, and a blended
spread is a worse market clone.

### 4. Pace fix: tempo interaction plus OT normalization

**Hypothesis.** Expected possessions should not be the
plain mean of AdjT, and OT games distort AdjT and
margins. A pace-interaction term (expected poss pulled
toward the slower team's tempo, or a harmonic or
geometric mean) plus rescaling OT games to regulation
possessions would reduce the big-favorite bias, since
blowouts and OT games concentrate at the extremes.

**Test design.** On the frozen pair, replace the mean
with (a) the slower team's tempo, (b) the geometric
mean, (c) a fitted blend weight on the slower team,
and rescale OT box-score possessions and margins to
40 minutes, each arm separately then jointly, scored
on spread MAE by bucket and Brier. Pre-register:
spread MAE -0.1 on the frozen pair, bucket biases
move in the right direction.

**Expected impact.** 0.05 to 0.15 points, concentrated
in blowouts and OT games. Evidence is low-medium: the
mechanism is sound, the size is a guess, and OT games
are only 325 of 5,759 fit games, so the OT arm alone
cannot move the headline much.

**Cost.** Medium: OT rescaling needs care (possessions
and margins both change, and the win/loss outcome
must stay intact).

**Falsified if.** No pace variant beats the mean on
spread MAE by at least 0.1 points, or OT rescaling
moves Brier the wrong way, or the bucket biases are
unchanged.

### 5. Re-fit the logistic on full-season ratings, then re-test temperature on fit-season data only

**Hypothesis.** The calibration S-shape is an artifact
of applying a half-season crossfit logistic to
full-season ratings, not a property of the margins.
Fitting the logistic on full-season fit ratings with
proper cross-validation (K-fold over teams, or
time-blocked folds), then re-scanning temperature only
on the fit season, would produce a calibration that
generalizes without the T=1.5 selection bias.

**Test design.** Build the new logistic from 2024-25
only, apply to 2025-26, compare Brier, log loss, and
the 60-90% bucket gap against the current T=1.5
numbers (0.2047 / 0.5913 / +0.013). Then, and only
then, judge it on 2026-27 live predictions without
re-tuning. Pre-register: beats T=1.0 on the test
season and the 60-90% gap is smaller than the
crossfit baseline (+0.087).

**Expected impact.** Brier -0.002 to -0.005 on
win/loss, no MAE change by construction (temperature
is monotonic). Evidence is medium: the mechanism is
plausible, but the fresh test did not reproduce the
overconfidence, which suggests the original problem
may have been test-set specific.

**Cost.** Low-medium: a new cross-validation harness
for the logistic, no solver change.

**Falsified if.** The new logistic does not beat T=1.0
on the test season, or its 60-90% gap is not smaller
than the crossfit baseline, or the gain vanishes on
the fresh 2026-27 test.

### 6. Rest and schedule (cheap, untested, attach to recommendation 1)

Rest days and travel distance are computable from the
games file (dates, venues, neutral flags, conference
flags) with no new data source. The market's stated
advantage is injuries, rest, and motivation, and rest
is the one of those three that is already on disk.
Test it as a covariate in the rolling recency work,
not as a standalone feature: does a team on 1 day's
rest underperform its rating by a measurable amount
after controlling for opponent and location? If the
effect is under 0.5 points, drop it. If it is larger,
it is the cheapest real gain in the repo. Do not
build a travel-distance model before checking rest
days; travel without rest is mostly a proxy for rest.

### 7. Garbage-time discounting (only if the data exists)

**Hypothesis.** The cap failed because it discards
signal from the whole game, but garbage-time points
(after the margin exceeds about 20 with under about 8
minutes left, or bench-heavy lineups) are noise while
the competitive portion is signal. A
possession-weighted discount that only downweights
late blowout possessions would keep the cap's spread
MAE gain without its Brier loss.

**Gate before testing.** Check whether minute-level or
lineup-level data exists in the mined plays. The
games file does not carry it. If it does not exist,
the idea is not testable from this repo and should
not be built on an assumption. If it does exist, run
the frozen pair with garbage-time possessions
downweighted 0.5 and 0.25, scored on Brier, log loss,
and spread MAE. Falsified if Brier and log loss still
worsen versus no-cap, or the spread MAE gain is
smaller than the cap-20 gain (0.04), or the effect is
confined to the home-by-21+ bucket with no overall
gain.

### 8. What would actually create an edge (and why it is not in this list)

Nothing in this review creates a betting edge, and
that is the honest headline for the push. An edge
would require information the market lacks, priced
before the market moves, on at least 500 games above
52.4% with a mechanism. The candidates that could in
principle do that are: (a) a faster line than the
morning pull, i.e. re-pulling the scoreboard in the
hour before tipoff and betting only on line moves
since the morning, which is a market-microstructure
play, not a ratings play, and needs a data feed and a
latency the current system does not have; (b) an
injury or lineup signal from a free source, which
does not exist in this repo and would need a named
source and a cost; (c) a genuinely better rating that
closes the 1.53-point backtest gap by at least half,
which no tested idea has done. Until one of those is
built and validated, the paper portfolio should stay
paper, the page should keep saying no edge, and the
500-game bar should stay in place. The model is a
good ratings system that is not a betting system, and
saying that plainly is what makes the rest of the
site trustworthy.

## 9. What NOT to change

Each item below was proposed, tested, or is tempting.
Each stays out unless the stated revival condition is
met. This section is as important as the
recommendations: the fastest way to make the page
worse is to re-adopt a failed idea because the reason
it failed was forgotten.

1. **Margin cap (any form).** Failed on Brier and log
   loss on the frozen pair, and failed again on MAE in
   this review on both samples (backtest 10.45 at cap
   18 vs 10.39 no cap; live 10.80 at cap 15 vs 10.03).
   Revival condition: a new cap design that wins on
   Brier and log loss, not just spread MAE, on the
   frozen pair.
2. **Home court inside the solver.** Failed three
   times, including at the corrected dose (0.669 /
   0.2111 / 0.6099 vs baseline 0.670 / 0.2102 /
   0.6074; spread MAE 10.44 vs 10.39). Revival
   condition: none short of a new solver design; the
   dose error has already been corrected and it still
   loses.
3. **Prior value shrink.** Worse on all four metrics
   on the rolling test (accuracy, Brier, log loss,
   spread MAE). Revival condition: a full-season
   fresh test showing Brier -0.003 with accuracy not
   worse.
4. **Prior weight 150.** Wins Brier by 0.0009 and
   loses accuracy and spread MAE (backtest spread
   10.45 vs 10.39; this review's rerun 10.47). The
   gain is a third of the pre-registered bar.
   Revival condition: a full-season fresh test with
   Brier -0.003 and accuracy not worse.
5. **Global or piecewise margin scale.** Linear,
   slope-only, and piecewise stretches all make
   backtest MAE worse (10.61, 10.65, 10.41-10.48 vs
   10.39). Shrink toward zero helps the backtest by
   0.12 and hurts live. Revival condition: a scale
   that wins on both the frozen pair and a live
   sample, with the same sign.
6. **Player-level prior blend, recruit component, or
   hybrid.** All three lose to noshrinkw600 on Brier
   and spread MAE, and on the KenPom judge (rho 0.470,
   0.435, 0.604 vs 0.744). Revival condition: a new
   design that beats noshrink on the KenPom judge
   (rho 0.7 or better) and on Brier, on a fresh
   rolling test.
7. **Shot quality as a prediction input.** Worse on
   MAE by 0.081 and 0.126 on two independent
   out-of-sample tests, both p=0.004 in the wrong
   direction. Revival condition: a residual test
   showing R2 above 0.02 after the ratings, out of
   sample, on a chronological split. The persistence
   of shot quality (r=0.585 across halves) is not
   such a test; it is already in AdjO and AdjD.
8. **Mined play-by-play signals as betting inputs.**
   Win-prob calibration, runs, clutch, and foul
   trouble were all measured and all failed the
   betting test (section 7.2). Revival condition: a
   new mined signal with a pre-registered betting
   test on at least 500 games.
9. **Temperature re-tuning on live data.** T=1.5 was
   picked by scanning on the test season and carries
   selection bias. Re-tuning it on 108 post-change
   games would compound that bias. Revival condition:
   500 post-change scored games, then judge once,
   with T=1.25 as the named fallback.
10. **Trap games as picks.** Backtest cover 47.4%
    (n=76), live 6 of 8 with 0 outright wins. The
    trap section is a watch list and must stay one.
    Revival condition: a pre-registered trap rule
    covering above 52.4% on at least 500 backtest
    games and 100 live games.
11. **Possessions coefficient 0.44 to 0.475.** Noise
    level deltas, slightly worse spread MAE, would
    churn every published rating by about a point.
    Revival condition: none; it is a rescaling, not
    a model change.
12. **Blending the spread silently.** See section
    6.1 and recommendation 3. A silent blend is worse
    than either honest option.

## 10. Presentation audit: predictions.html

The page as built (Dec 2, 2026, `predictions.html`,
1,176 lines) has four sections in order: the
predictions intro and search, "How we are doing so
far" (live scorecard), "Spread magnitude backtest",
"Trap games", then "All predictions" with clickable
matchup detail panels. The order is right: the
evidence comes before the picks. The scorecard section
is the best-written part of the site, and the spread
column is the weakest part. Findings are ordered by
how much they reduce misreading.

### 10.1 What the page gets right

- **Same-subset MAE.** The scorecard shows model MAE
  on games with a line only (10.20, n=430) next to
  market MAE (9.88, n=430), and says the same-subset
  row is the comparable one. An earlier version
  compared all-games model MAE to market-subset MAE
  and understated the gap; that error is fixed and
  the fix is documented in the code.
- **Uncertainty beside edge cover.** The 3+ pt edge
  row shows the rate, n, z vs breakeven, one-sided p,
  95% CI, and "not significant", plus the full-season
  backtest rate (50.6%, n=3,104) in the same cell.
  A reader who reads that cell cannot honestly claim
  an edge.
- **Trap suppression.** Below 10 scored trap games
  the page shows a count and a CI, not a headline
  rate. That rule prevented "6 of 8" from becoming
  "75%" on the page.
- **Market provenance.** The intro states the market
  line is ESPN scoreboard odds captured by the 6 AM
  run, and the coverage numbers (87% same day, 22%
  one day out, 0% two days out) were verified exact
  for this review. The backtest section states the
  market line is a post-game pickcenter spread with
  provider and capture time not recorded, so it is
  not a verified closing line.
- **Stale predictions warning.** When the predictions
  file is older than today, the page shows a "Stale
  predictions" warning with the file date and the
  reason. That warning is load-bearing, because the
  daily run is the only thing that refreshes the
  file.
- **Matchup panels.** Clicking a game shows both
  teams' percentile bars on one merged chart, key
  players, recent form, and a plain-English pick
  line, plus a live edge-cover line computed from the
  scored log. The merged bars (away on top, home on
  bottom, league-average middle line) are a genuine
  improvement over two separate bar blocks.

### 10.2 What misleads, in order

1. **The spread column shows a point estimate with
   no uncertainty.** A row reads "Illinois -6.5",
   market "-7.5", edge "+1.0" (or similar), with no
   statement on the row that a typical model margin
   is off by about 10 points. Most edges on the page
   are 1 to 4 points, which is a fraction of the
   error bar. A reader who does not scroll to the
   scorecard will treat a 3-point edge as a strong
   signal. Fix: add a one-line uncertainty note at
   the top of the All predictions table ("Typical
   model margin error is about 10 points; most edges
   below are smaller than that"), and consider
   showing the edge with its backtest cover rate in
   the column header or as a tooltip. Cost: trivial.
   Effect: the largest single reduction in misreading
   on the page.
2. **The Edge column reads as a pick.** The column
   is labeled "Edge", the value is signed, and the
   natural reading is "bet the side the edge points
   to". The page never says "bet" in the intro, and
   the scorecard says there is no edge, but the
   column header does the work of a pick list. Fix:
   rename the column "Model vs market" and add a
   subheader ("difference, not a pick; backtest cover
   50.6%"). Cost: trivial. Do not add a "best bets"
   view; `predict.py` already forbids it in its
   docstring ("there is no best-bets view"), and the
   paper portfolio page is the right home for any
   betting presentation.
3. **"Some of these games may already have tipped"
   is stale.** That sentence sits in the predictions
   intro, but rows are filtered by
   `_is_upcoming_prediction` (date today or later,
   no final score in the data), so the listed games
   have not tipped as far as the data knows. The
   sentence was true before the filter and is now
   misleading. Fix: delete it, or replace it with
   "Games are listed until a final score is in the
   data; a game that tipped today but has no final
   score yet may still appear." Cost: trivial.
4. **Win probability is shown as a precise percent
   with no calibration warning.** The table shows
   "Home win%" to one decimal, and the matchup panel
   repeats it. The probabilities were overconfident
   in the 60-90% buckets before T=1.5 and are
   unvalidated after it (108 games). A 78.3% that is
   really 65% is a bigger misstatement than a spread
   that is off by 3 points, because it looks exact.
   Fix: add the live calibration table (or a one-line
   summary of it) under the scorecard, split by
   logistic version as the filed scorecard already
   does, and add a footnote to the win-prob column
   ("probabilities are shrunk toward 50% by T=1.5;
   live validation needs about 500 games"). Cost:
   low (the calibration table already exists in
   `comparisons/live_calibration.json`, written by
   `score_predictions.py` for the builder to embed).
5. **The backtest section is static text, and one
   filed report disagrees with it.** The numbers on
   the page (10.39 / 8.86, cover 50.6% / 50.6% /
   49.6%) match the filed spread backtest, but
   `comparisons/backtest_2025_26.md` still shows the
   old 4.69 home-court numbers (section 1). The page
   also hard-codes the backtest numbers in
   `_spread_backtest_html` rather than reading them
   from a file, so the next re-file can drift again.
   Fix: regenerate the stale comparison file, and
   consider generating the backtest table from the
   same JSON the report writes. Cost: low.
6. **Trap games get a full section for a watch list.**
   The trap section is honest (47.4% backtest, watch
   list not a pick, median market line 16.5), but its
   prominence exceeds its evidence: a full section,
   a table, and a reasons list for a detector with no
   signal. A reader skimming headings sees "Trap
   games" next to "Predictions" and infers a system.
   Fix: demote the trap section below the All
   predictions table, or collapse it behind the
   existing trap filter, and keep the watch-list
   language. Do not delete it; the flags do describe
   something real about letdown context, and the
   backtest table is useful. Cost: low.
7. **Neutral-site games are not visually distinct
   in the table.** The matchup panel and the row text
   carry "(N)" in some views, but the main table does
   not flag neutral floors consistently, and the
   home-court rule (none on neutral) is stated only
   in the intro paragraph. A reader comparing a
   neutral-site spread to a home spread is comparing
   two different quantities. Fix: add a neutral
   marker to every neutral row in the All predictions
   table. Cost: trivial (the data is already in the
   row).
8. **The scorecard's Brier description is imprecise.**
   "0 is perfect, 0.25 is just guessing" is only true
   for a 50/50 base rate; with a 63.7% home win rate,
   a constant guess scores about 0.23. Minor, but
   the page is otherwise precise. Fix: "0 is perfect;
   always guessing the home win rate scores about
   0.23." Cost: trivial.
9. **No date or data-through stamp on the scorecard
   itself.** The page header carries the ratings
   datestamp, but the scorecard does not say which
   games it covers (Nov 11 to Dec 2) or that the
   market subset is 59.1% of scored games. A reader
   cannot tell whether the scorecard is current
   without reading the filed report. Fix: one line
   under the scorecard heading with the scored range
   and the market coverage. Cost: trivial.
10. **The matchup panel's pick line overstates
    confidence.** It states the model pick in plain
    English ("Model has X by Y") with no error bar
    and no market comparison in the same sentence.
    The live edge-cover line is in the panel, but it
    is a separate sentence about the past, not about
    this game. Fix: append the typical error to the
    pick line ("typical margin error about 10
    points") or show the market line next to the
    model spread in the panel header. Cost: low.

### 10.3 What to hide or demote

- The trap section (see 10.2 item 6).
- The 8+ and 12+ pt edge cover rates should not
  appear on the page at all until they have 500
  live games behind them; the live 68.6% and 76.9%
  are in the paper portfolio's supporting analysis,
  not on predictions.html, and they should stay
  there. If they are ever shown, they need the
  backtest rates (48.3%, 52.9%) in the same cell.
- The "All predictions" table should not show an
  Edge value for games whose market line was
  captured more than 24 hours before tipoff without
  a stale marker; only 14 of 331 timestamped rows
  fall in that bucket, so the cost is negligible and
  the honesty gain is real.

### 10.4 Presentation changes that are not worth doing

- A "best bets" or "top edges" sort. The edge
  ranking is a ranking of noise (section 6.6), and
  sorting by it would manufacture a pick list the
  evidence does not support.
- Confidence stars or color-coding edges by size.
  Same reason: edge size does not predict cover
  (U-shaped buckets, section 6.6).
- Showing the paper portfolio bankroll on the
  predictions page. The portfolio has its own page;
  mixing a bankroll into the predictions table would
  imply the predictions are bets.
- Hiding the market line when the model disagrees
  strongly. The disagreement is the information;
  hiding it would make the page less honest, not
  more.

## 11. Build plan, in order

### Phase 0: housekeeping (do first, no model risk)

1. Regenerate the stale comparison files:
   `comparisons/backtest_2025_26.md` (4.69 numbers)
   and `comparisons/spread_backtest_2025_26_pw150.md`
   (4.69 home court) from the current code, and verify
   the predictions page and the filed reports agree to
   the third decimal.
2. Add the 500-game gates to the scorecard code as
   constants with comments (betting claim bar, T=1.5
   validation bar, trap headline bar already exists
   at n=10), so the next person to touch the page
   cannot lower them silently.
3. Exclude rows whose market line was captured after
   tipoff from scoring (2 rows in the live log), and
   log the exclusion.

### Phase 1: presentation (ship with the next push)

4. Uncertainty note above the All predictions table;
   rename Edge to "Model vs market"; delete or fix the
   "already have tipped" sentence; add a neutral
   marker to neutral rows; add the scorecard date
   range and market coverage line; fix the Brier
   description.
5. Embed the live calibration table under the
   scorecard, split by logistic version, from
   `comparisons/live_calibration.json`, with the
   500-game validation note.
6. Demote the trap section below All predictions.
7. Link the paper portfolio page from the scorecard
   ("the betting log lives here, paper only"), so a
   reader who wants the betting view finds the page
   that says no edge, instead of inferring one from
   the Edge column.

Validation for Phase 1: rebuild locally, verify the
numbers on the page match the recomputed numbers in
section 2 to the second decimal, verify no sticky
header regression (the Dec 2 fix), and verify the
page on a phone width (the nav wraps; the new note
must not overflow). No backtest gate applies; these
are words, not numbers.

### Phase 2: model tests (one at a time, pre-registered)

8. Within-season recency (recommendation 1). Write
   the pre-registration (half-lives, pass bar Brier
   -0.003, schedule-strength falsification check)
   to `comparisons/` before running. Run the rolling
   test. If it passes, implement as a solver option
   with the winning half-life locked, and re-run the
   frozen pair to confirm no regression there.
9. Defense-specific prior (recommendation 2). Grid
   on the frozen pair, pre-registered bar Brier
   -0.002 plus bucket bias movement. If it passes,
   implement, then re-test recency on top of it if
   recency was adopted.
10. Logistic refit (recommendation 5). Build the
    time-blocked cross-validated logistic from
    2024-25 only, test on 2025-26, compare against
    T=1.5. If it wins, adopt with the temperature
    re-scanned on fit-season data only, and set the
    live validation trigger (section 2.3).
11. Pace and OT (recommendation 4). Frozen-pair arms,
    separately then jointly. Adopt only arms that
    pass the pre-registered bar.
12. Rest days (recommendation 6), inside the recency
    work. Drop it if the effect is under 0.5 points.

Validation for Phase 2: every test reports Brier, log
loss, accuracy, spread MAE, and edge cover at 2/3/5
pts on the frozen pair AND on a fresh rolling test,
with paired standard errors. A test that wins on one
metric and loses on Brier stays out, following the
cap-20 precedent. No test is adopted on live data
alone.

### Phase 3: the blending decision (Ron decides)

13. Ron chooses explicitly: blend the displayed
    spread 20-30% toward the market, or keep the
    model spread pure with an uncertainty display.
    This review leans toward keeping it pure (section
    8, recommendation 3). Whichever is chosen, the
    choice is stated on the page in one sentence, and
    the Edge column's meaning follows from it. Do not
    ship a silent blend.

### What the push would contain (when Ron approves it)

- This report:
  `comparisons/predictions_deep_review_2026-12-02.md`.
- Regenerated comparison files (Phase 0, item 1).
- `build_page.py`: presentation changes only (Phase 1),
  plus the paper-portfolio page if it has not already
  been pushed (it was built Dec 2, verified locally,
  not pushed at the time of this review).
- Rebuilt `predictions.html` and `index.html` (nav and
  hub card already link the paper portfolio page).
- `daily_update.sh`: no change needed for Phase 1
  (the paper portfolio is already in the batch
  manifest). No change to `predict.py`, `solver.py`,
  or `score_predictions.py` in Phase 1.
- No Phase 2 code in the push. Phase 2 is tests, not
  a shipment, until a test passes its gate.

### Gates that stay in place

- Betting claim: a threshold covering above 52.4%
  out of sample on at least 500 games, with a
  mechanism, and a recalibrated win probability.
  Until then, paper only, and the page keeps saying
  no edge.
- Temperature: 500 post-change scored games before
  judging T=1.5; fallback T=1.25 if Brier is worse
  or the 60-90% gap reappears above +0.05.
- Any model change: frozen-pair win on Brier and no
  accuracy regression, plus a fresh rolling test in
  the same direction, before it touches the live
  ratings.

## Appendix A. Methods and reproducibility

- Live recomputation: `/tmp/live_analysis.py`, output
  `/tmp/live_analysis_out.txt`. Reads only
  `data/prediction_scores.csv`,
  `data/ratings_2026_27.csv`, and
  `data/predictions_*.csv`. Paired t for the MAE gap
  is a plain paired t on per-game absolute-error
  differences (mean +0.32, SD 4.04, SE 0.19, t=1.65,
  n=430). Edge-cover z and p are normal-approximation
  one-sided tests vs the 52.4% breakeven, the same
  method as `score_predictions.py`.
- Backtest rerun: `/tmp/backtest_exp.py`, output
  `/tmp/backtest_exp.json` and
  `/tmp/backtest_exp_out.txt`. Uses
  `spread_backtest.evaluate` and
  `cross_fitted_spread_pairs` from the repo, so the
  baseline is the repo's own code, not a reimplementation.
- Home-court grid: reconstructs a home-court-free
  margin by subtracting `hc_used * poss / 100` with
  poss from the teams' AdjT, non-neutral games only.
  That reconstruction is approximate (AdjT is the
  current rating, not the rating at prediction time),
  so the grid is evidence about the flatness of the
  MAE curve, not a precise estimate of the optimal
  home court.
- Logistic refit: Newton-Raphson on (a, b), same
  code shape as `backtest.fit_logistic`, run on the
  live scored games. In-sample by construction; the
  reported Brier gain is an optimistic ceiling.
- Shot counts: counted lines in
  `data/mined/shots_2024_25.jsonl` (713,827),
  `shots_2025_26.jsonl` (738,247), and
  `shots_2026_27.jsonl` (203,462).

## Appendix B. Open questions this review could not settle

1. Is the live MAE gap (0.32) or the backtest gap
   (1.53) the better guide to the model's true
   quality? The live sample is 12 nights and
   home-heavy; the backtest is a frozen full season
   with a league-average prior. The truth is probably
   between them, and the gap will narrow as the live
   sample grows and the prior fades. Revisit at 500
   scored games with a line.
2. Why is the live model bias +0.07 while the
   backtest bias is +0.38? Possibly the daily-updated
   ratings, possibly the real prior, possibly the
   early-season opponent mix. A rolling bias chart by
   week would separate those, and the page should
   show it when the sample allows.
3. Is the 8+ pt live edge cover (68.6%, n=35) noise
   or the start of a real effect at extreme
   disagreements? The backtest says noise (48.3%,
   n=1,081). The only honest answer is more games:
   the paper portfolio tracks it, and the 500-game
   bar applies.
4. Does the market's advantage live in injuries and
   rest, or in motivation and matchup specifics the
   ratings cannot see? The files assert the former;
   the data in this review cannot distinguish them.
   The rest-days test (recommendation 6) is the
   cheapest way to find out.
5. How much of the rout deficit is garbage time?
   The cap tests say capping does not help, but a
   garbage-time discount was never tested because
   the data question (minute-level plays) was never
   answered. Answer the data question first.

## Appendix C. Second review pass: mined data, shot profiles, and presentation

A second, independent review pass (read-only, Dec 3,
2026) re-checked the mined data, the shot profiles,
and the predictions page against the same sources,
and added the findings below. Nothing in it
contradicts sections 7 or 10; it extends them with
numbers and presentation defects this review had
not listed. Its sources: `comparisons/mined_analysis_v1.md`,
`mined_analysis_v2_shots.md`, `raw_mining_v1.md`,
`raw_mining_v2_shots.md`, `shot_profiles_page.md`,
`useful_data_v3.md`, `quant-lab/sports-betting/README.md`,
`comparisons/live_predictions_scorecard.md`,
`trap_backtest_2025_26.md`,
`recruit_component_2026-11-16.md`, `trap.py`,
`score_predictions.py`, and `build_page.py`.

### C.1 Mined inventory, with the defects filed

Plays mine, `data/mined/plays_*.jsonl`, 293 MB at
filing, from 14,122 raw ESPN summaries (6.1 GB):
6,298 games in 2024-25, 6,318 in 2025-26, 1,506 in
2026-27 at filing. On disk Dec 3 the 2026-27 file
has grown to 1,716 lines, so 14,332 game lines
total. Per game record: compact plays as
`[period, clock_sec, type, team_id, athlete_id,
home_score, away_score, points]`, win-prob points,
leaders, venue, attendance, officials, odds, and
derived flow features. Play text, wallclock,
coordinates, and play ids were dropped for size.
Filed totals: 5,836,973 plays, 1,122,384 scoring
plays, 972,262 win-prob points across 13,906 games
with a feed. Win prob is stored only at scoring
plays plus first and last play, rounded to 3
decimals. Coverage: plays present in 97.4% of
2024-25 games, 99.3% in 2025-26 and 2026-27.
Pickcenter odds: 0% in 2024-25, 76.1% in 2025-26,
78.5% in 2026-27 at filing, 83% of D1 vs D1 in
2025-26 and 99.6% in 2026-27. Median plays per
game: 336 in 2024-25, 461 in 2025-26, 485 in
2026-27. Score reconciles in 13,827 of 14,122
games (97.9%); 216 games have no play feed at all,
79 more have a truncated feed. Known feed defects,
corrected and flagged per game: 6 swapped-score
games, 250 score jumps over 4 points in 213 games,
5,721 score corrections, 9,004 `scoringPlay` flag
disagreements, almost all in 2024-25. Standings
were deliberately not mined as point-in-time data:
the block is a fetch-time snapshot, so a 2024-25
file can carry a "2026-27 Standings" header. Do
not build a standings feature from it.

Shots mine, `data/mined/shots_*.jsonl`, 481 MB at
filing: 713,827 shots in 2024-25 (6,135 games),
738,247 in 2025-26 (6,275 games), 179,105 in
2026-27 at filing (1,496 games), 203,462 now
(1,702 distinct events). Free throws excluded
(538,768 of them, placeholder coordinate 25,0).
Made unknown on only 4,125 shots (0.25%), 3,660 of
them in 2024-25. Coordinates: v1 wrongly said
absent in 2024-25; they arrive mid-season, 0% in
Nov-Dec 2024, 1.5% in Jan 2025, 59.4% in Feb,
99.6% in Mar, first high-coverage game Feb 13,
2025. The usable 2024-25 coordinate sample is
only Mar-Apr, about 783 games and 90,844
attempts. In 2025-26 and 2026-27, 99.6% and 99.7%
of attempts have real coordinates. Coordinate
distance matches play-text distance within 1 ft on
98.3% of 437,448 text-checked shots in 2025-26
and 2026-27, mean absolute error 0.34 ft. Zone
FG% is stable: full 2025-26 rim 0.650 (n=177,442),
paint 0.458 (n=168,488), mid 0.373 (n=105,461),
corner 3 0.357 (n=63,917), above-break 3 0.331
(n=220,328). League expected points per FG attempt
1.008 to 1.021 across tables.

The chart JSON is D1 only: 181,745 shots across
365 teams, vs 203,462 in the shots file; the
21,717-shot difference is non-D1 opponents and
non-D1 teams, per `build_shot_profiles.py`. At Nov
29 the chart JSON held 159,642 D1 shots; it has
grown to 181,745 by Dec 3. Illinois reconciles at
583 shots, 313 made, 1.085 xPPS, 1.271 PPS in both
the Nov 29 page note and the current chart JSON.

### C.2 v3 shot tests: every component hurt

Section 7.3 covered the headline shot-quality test.
The v3 decomposition tested each component
separately, and every one hurt in Test 1
(chronological split, fit before Jan 1 2026, test
Jan 1 on, n=3,544, baseline MAE 10.216):

| Component | Test 1 MAE | Test 2 MAE (live, n=1,179, baseline 11.046) |
| --- | --- | --- |
| Shot defense alone | 10.311 (p under 0.001) | 11.072 (p=0.508) |
| Offense | 10.335 (p under 0.001) | 11.110 (p under 0.001) |
| Making offense | 10.323 (p under 0.001) | not significant |
| Making defense | 10.345 (p under 0.001) | 11.256 (p under 0.001) |
| Rim share edge | 10.339 (p under 0.001) | - |
| 3P share edge | 10.346 (p under 0.001) | - |

Defense fit looked best before testing (coefficient
36.7, SE 10.1, t=3.65, R2=0.0060, n=2,206) and
still hurt. Zone mix is killed: fit t under 1 for
rim and 3P share edges. The residual alone had fit
coefficient 3.6, SE 2.5, t=1.40, R2=0.0009, and
residual-only MAE was worse still (Test 1 10.323,
p under 0.001). This is the strongest form of the
section 7.3 verdict: it is not one feature failing,
it is every decomposition of the feature failing in
the same direction.

### C.3 Halftime win prob and turnovers/fouls: also killed

Halftime win prob with first-half shot quality
(v3), test period 2025-26 from Jan 1 on, n=3,541
games with a halftime win-prob point and 10+
first-half FG attempts per team. Brier: ESPN
halftime win prob alone 0.1512; pregame model
alone 0.2373; pregame plus halftime margin 0.1633;
pregame plus halftime margin plus first-half shot
quality 0.1630 (gain 0.0003); ESPN halftime plus
first-half shot quality 0.1525 (worse than ESPN
alone). Nothing beats ESPN halftime win prob.

Turnovers and fouls pregame and in-game (v3).
Pregame turnover edge: fit coefficient 0.86, SE
0.14, t=5.99, R2=0.0286, but fit n=1,217 only
(needs 5 prior games, mostly December), test MAE
10.216 to 10.278 (p=0.027). Pregame foul edge:
fit t=0.49, test MAE to 10.313 (p under 0.001).
In-game first-half edges vs second-half margin
residual (n=3,541): turnover edge fit t=-0.23,
test t=-0.71, R2=0.0001; foul edge fit coefficient
0.20 (t=2.98, R2=0.0040, n=2,197), test
coefficient 0.10 (t=1.59, R2=0.0007), about 0.10
points per foul of edge, too small to use.

Recalibration (v2 Test 5): temperature 1.25, fit
on 2025-26 first half, improves second-half Brier
0.2374 to 0.2313 (n=3,544), but the 80-90% bucket
still predicted 0.843 and won 0.729 (n=472);
70-80% predicted 0.748, won 0.668 (n=701); 20-30%
predicted 0.257, won 0.417 (n=127). Temperature
1.5, fit on full 2025-26, improves live 2026-27
Brier 0.1710 to 0.1689 (n=1,179). T=1.5 was
adopted Nov 29, 2026; only 108 scored games use
it so far, so live calibration of the current
version is unvalidated. This agrees with section
2.3 and adds the T=1.25 intermediate result.

### C.4 In-game shot quality: the one surviving signal, and its limit

First-half shot quality vs second-half margin,
2025-26, n=5,740. Uncontrolled coefficient 22.5
(SE 2.2, t=10.42); controlling for pregame
predicted margin as well as halftime margin,
coefficient 11.68 (SE 2.08, t=5.61), R2 0.1222 to
0.1270; residual version 4.2 (SE 2.0, t=2.09,
R2=0.0008). Worth roughly 0.6 points for a typical
shot-quality edge. It is new information arriving
during the game, which is why it shows up here and
not pregame. It cannot be called an edge without a
halftime line, and v3 shows ESPN halftime win prob
already prices the score that produced it (Brier
gain 0.0003 over pregame plus halftime margin,
nil over ESPN halftime win prob). Report it as a
diagnostic with Brier vs ESPN halftime win prob,
not as an edge.

### C.5 Unbuilt shot candidates, ranked by plausibility

Of the candidates buildable without new fetching
(all fields already in the shots file: `clock_sec`
and `period`, `distance_ft` and zone, `athlete_id`,
`type`, made vs missed by zone, home vs away
splits), the only ones with a mechanism distinct
from AdjO/AdjD are:

1. **Player-level shot quality for a missing or
   returning star.** Team ratings move slowly and a
   single high-usage player's shot diet is not in
   the team rating the same way. Highest prior of
   the three.
2. **Late-clock shot quality.** Measures halfcourt
   execution under pressure rather than transition
   diet. Joining shots to plays adds shot quality
   after a turnover, after an offensive rebound, and
   in transition vs halfcourt (inferred from clock
   and prior play type), plus fouls drawn on shot
   attempts.
3. **Opponent zone FG% allowed as a contest
   measure**, distinct from selection allowed.
   Weakest of the three: v3's defensive making
   split already hurt (Test 1 MAE to 10.345, Test 2
   to 11.256).

Hot/cold PPS minus xPPS is the least plausible:
making persists less than selection (r=0.372 vs
0.585 across halves), the residual alone had fit
coefficient 3.6, SE 2.5, t=1.40, R2=0.0009, and
residual-only MAE was worse still. Do not build it.

What cannot be built honestly from this data: open
vs contested and assisted vs unassisted (no
defender identity, no assist credit, no contest
distance, no lineup data beyond substitutions in
either mine). Free throws are not in the shots
file, so any FT-rate or and-one feature needs the
plays file or box scores, not shots alone. `type`
granularity (JumpShot vs LayUpShot vs
dunk-adjacent types) was not validated in the
reports; validate it before using it.

### C.6 Honest test protocol for any new shot feature

Use the v2/v3 protocol, do not invent a new one:

1. Define the feature from strictly earlier dates
   in the same season plus late prior-season games
   with coordinates for the earliest dates, with a
   minimum prior-attempts floor (v2 used 100 prior
   coord-known FG attempts per side, feature 0
   otherwise).
2. Freeze zone rates on one period and never fit
   them on test games.
3. Primary test is the chronological split inside
   2025-26, fit before Jan 1, test Jan 1 on
   (n=3,544); secondary test fit all 2025-26, test
   live 2026-27 (n=1,179); both against the same
   frozen solver baseline.
4. Primary metric is paired spread MAE vs the
   baseline on the same games, with paired t and p,
   plus cover at 2+, 3+, 5+ pts vs the 52.4%
   breakeven, and Brier as secondary.
5. Require the feature to improve MAE in both
   tests, not just one, and to survive a shrinkage
   check (fit coefficient transport, not just fit t).
6. Report n for every number, deduplicate games to
   one row each, and state the market MAE on the
   same subset (Test 1 market 8.767, Test 2 market
   9.576).
7. For any in-game feature, test only against a
   price available at that time, a halftime line,
   which this dataset does not have, so report it
   as a diagnostic with Brier vs ESPN halftime win
   prob, not as an edge.

A single-test MAE gain under 0.05 points, or a fit
t above 3 with a test MAE loss, is a kill, as v2
and v3 already demonstrated twice.

### C.7 Other free data in the repo, one-line verdicts

- **Rosters / players** (`data/players_2026_27.csv`,
  8,939 player rows; `players_*.json` for 2023-24
  through 2026-27; `data/parsed/rosters/`): used
  only for top-3 players by RPR in matchup panels
  and team pages, plus the star definition in
  foul-trouble analysis. Distraction for spread
  prediction as a level (minutes and box-score
  production are already in AdjO/AdjD); plausible
  only as an availability shock (a star out), and
  there is no injury feed here to trigger it.
- **RPR** (v1.2, in players files): a transparent
  box-score summary, not a separate signal.
  Descriptive, not predictive beyond the ratings.
- **SHARP** (`data/sharp_2026_27.csv/json`, 1,832
  D1 players, games_included 1,716): extra points
  per game from 3P and FT above league average,
  3P% shrunk m=100, FT% m=50, floor GP 5 and MPG
  20, top Asim Djulovic 1.738. Descriptive, likely
  already inside AdjO, untested as a spread feature
  and low prior that it adds anything; do not add
  without the v2 protocol.
- **Recruits** (`data/recruits_2024/2025/2026.json`,
  2026 class 438 recruits, 331 graded): tested Nov
  16, paired Brier recruit minus blend -0.0003, SE
  0.0002, 95% CI [-0.0006, +0.0001], a precise
  zero; spread MAE 10.57 vs 10.59 blend and 10.09
  noshrinkw600 (n=364 game-slots); KenPom rho
  0.435 vs 0.470 blend. Distraction, adds nothing
  beyond the plain blend prior; keep out of
  predictions.
- **KenPom hand-recorded snapshot**
  (`data/kenpom_2026_27.json`, Dec 2, 2026, KP
  rank only, 7 top-level fields): benchmark only,
  never an input; using it would be importing the
  competitor's rating.
- **Cap-20 sensitivity** (`data/cap20_2026_27.json`):
  margin cap 20, not adopted; backtest cap-20 wins
  spread MAE only (10.34 vs 10.38) and loses
  Brier/log loss. Distraction, already decided.
- **Teams / conferences** (`data/teams.json`,
  `teams_parsed.json`): already used for ranks,
  records, and conference tabs; no predictive
  content beyond the ratings.
- **Games files** (`data/games_2023_24.json` through
  `games_2026_27.json`, about 15 MB, 15 MB, 15 MB,
  4.1 MB): the ratings source itself, not an
  ignored extra; 2023-24 is an untapped extra fit
  season but has no odds on file, so it can only
  ever be a fit season.
- **Mined leaders, attendance, officials, venue**
  (in `plays_*.jsonl`): leaders are per-team
  points/assists/rebounds leaders only; attendance
  is 0 or missing in many 2024-25 games; officials
  are 3 referee names per game. Officials/foul-rate
  is the one untested angle with a faint mechanism
  (referee crew foul propensity); attendance and
  leaders are distractions. Any referee test needs
  a pre-registered crew rate from strictly prior
  games and the v2 protocol, and the prior is low.
- **Mined odds / pickcenter** (in plays and games
  files): already the market benchmark and the
  edge/trap input; the gap is not more odds data
  but a verified closing line (provider and capture
  time not recorded) and halftime lines, neither of
  which exists here.
- **Chat data** (`data/chat-data.json`, 195 KB) and
  `fetch_state.json` / `fetch_failures.jsonl`: site
  and pipeline bookkeeping, not predictive data.

### C.8 Presentation audit, additions to section 10

The second pass inspected the live page as built
Dec 3, 04:09 (523 KB): header "2 games, built
December 2, 2026, 10:09 PM CT, 1,716 events, 1,354
D1 games used"; 103 games, 12/02-12/04, 1 trap;
topnav links to Paper Portfolio and Shot Profiles.
It confirmed section 10 and added the defects
below, ranked by how much they reduce misreading:

1. **Put the team name on the Edge column.** The
   table shows a bare signed number ("+2.2") with
   no team, while the matchup detail rephrases the
   same number as "Edge 2.2 to Harvard". Edge is
   model home margin minus market implied home
   margin, so positive means the model likes the
   home team more, whether home is favorite or
   underdog. A reader who assumes positive edge
   means "bet the favorite" or "bet the home team"
   will be wrong half the time. Fix: "+2.2 HOME"
   or "2.2 to Harvard", matching the matchup detail
   wording.
2. **Fix the Market column sign convention.** The
   Market column uses the opposite sign convention
   from Predicted spread: Predicted spread is
   written as a favorite ("Harvard -3.3"), Market
   is the raw ESPN home line ("+5.5" in the Dec 2
   file for a game where the implied home margin
   is -5.5). Same game, two sign conventions, no
   column note in the table itself; the definition
   is only in the footer note below the table. Fix:
   label the header "Market (home line)".
3. **Move the live calibration onto the page, one
   small table, split by logistic version.** Show
   T=1.5 (n=108, unvalidated, needs about 500
   games) separately from pre-T1.5, with the pooled
   60-90% overconfidence labelled as mostly
   pre-change forecasts. This is the only fix that
   stops a reader trusting the Home win% column at
   face value. (Agrees with section 10.2 item 4.)
4. **Demote the static backtest below the upcoming
   games, or collapse it behind a toggle.** The
   page's job is today's 103 games; the backtest is
   context. Order should be scorecard, trap, all
   predictions, then backtest. This also removes
   the scroll burden that currently buries the
   games.
5. **Add market capture time and line availability
   per row.** Show capture time in the Market cell
   title or a small sub-line, and a one-line
   coverage note above the table ("61 of 103 games
   have a line, 59%"). The intro horizon
   percentages (0% / 22% / 87%) are not a
   substitute for knowing whether this row's line
   is fresh.
6. **Show live edge cover at 2+ and 5+ alongside
   3+, with n, z, p, and CI each.** The backtest
   table already shows all three thresholds; the
   live scorecard showing only 3+ invites
   cherry-picking the threshold that looks best on
   170 games.
7. **Put n beside Brier and log loss, and label the
   Brier comparison.** "Brier 0.1794 (n=728)" and a
   note that the 0.2102 backtest baseline is the
   frozen model, not the live model. Live Brier
   0.1794 is from the live in-season model;
   backtest Brier 0.2102 is from the frozen
   2024-25 model, so the live number looks better
   partly because the model updates in season, the
   same reason ESPN wp0 beats the frozen model in
   v1.
8. **Fix the trap double-count visually and the
   stale wording.** The one trap game is listed in
   the trap table and again in All predictions (104
   `pred-row` rows in the HTML for 103 games). The
   search count dedupes correctly (the JS comment
   says the count is over the All predictions table,
   so a trap game counts once), but a reader
   tallying rows by eye counts 104. Add "(also
   listed below)" to the trap table header or a
   "Trap" badge in the All predictions row instead
   of a separate table that duplicates the row, and
   replace "Some of these games may already have
   tipped" with the actual filter statement
   ("Games that already tipped are hidden") plus
   the file generation time on every build, not
   only when stale.
9. **Add a one-line shot-profile link in each
   matchup panel.** "Shot quality: 1.085, rank 11
   of 365, actual 1.271 (hot)" with a link to Shot
   Profiles. Descriptive, no predictive claim, and
   it connects the two pages the site already has.
10. **Soften the merged-bar Luck row.** Do not bold
    Luck as "better", and add "(noise, regresses)"
    to its label or legend. Luck is the one metric
    where bolding a winner actively misleads. Also
    note: merged-bar length reads as points, but a
    bar reaching the edge means "biggest gap in the
    league" for that metric, not a fixed point gap,
    and the scale differs per metric (Net range vs
    AdjT range vs Luck range). Two bars of equal
    length in different rows are not equal gaps.
    AdjT and SOS lean toward faster/tougher, not
    better.

Additional misreads the second pass confirmed:

- **Home win% reads as favorite win%.** It is the
  home team's win prob, not the favorite's. A 44.3%
  home win% on a game the away team is favored by
  3.3 is correct and looks like a contradiction if
  misread.
- **Trap flags bold number reads as a score or a
  pick.** A bold "3" or "4" in the Trap flags column
  is a count of flags for the favorite, and bold
  means flagged as a trap; a plain "2" is not a trap
  even though it is most of the way there. The
  footer note explains it, but the column header
  does not, and the trap row is also highlighted in
  amber, which reads as "important" rather than
  "watch list". Flag names (TOP25, BIG_WIN,
  MARKET_GAP) are not expanded in the trap table;
  the expansion lives only in the section prose and
  in `trap.py`.
- **Accuracy 71.4% reads as "the model is good".**
  It is in line with the backtest (67.0%) and with
  home-court base rates, and it says nothing about
  spread magnitude, where the model trails the
  market by 0.32 points live on the same 430 games
  (10.20 vs 9.88) and 1.52 points in the full
  backtest.
- **Live calibration is not on the page at all.**
  The calibration table (pooled overconfidence,
  T=1.5 split with only 108 games) lives only in
  `comparisons/live_predictions_scorecard.md`. A
  reader who trusts the Home win% column has no
  way on the page to see that the pre-T1.5 80-90%
  bucket predicted 0.847 and won 0.744 (n=86), or
  that the current calibration is unvalidated.

### C.9 Trap detector, exact definition and backtest

`trap.py`, pre-registered, locked before the
2025-26 backtest. Favorite is the team the model
predicts to win; no clear favorite when |margin|
under 2.0 points, then no trap. One point per flag:

- TOP25: favorite Net rank 25 or better.
- BIG_WIN: favorite won its last game by 20+ points,
  or by 10+ against a top-25 opponent.
- BUSY: favorite played 3+ games in the 7 days
  before this game.
- SHORT_REST: favorite has 1 or 0 days rest since
  its last game, and the underdog has at least 1 day
  more rest.
- ROAD_FAV: favorite is the away team (not a neutral
  site).
- MARKET_GAP: market favors the favorite by at
  least 4 points more than the model does.

Trap when MARKET_GAP is present and total flags 3
or more. Market gap is required because the
original idea was "model likes the underdog way
more than the market does"; without a market line
there is no gap to measure, so no trap, even if
the other flags are present. History uses only
games played before the game date, never the game
itself or later games. Ratings rank comes from the
ratings used for the prediction. What it does not
claim: travel distance is not in the data, so
ROAD_FAV is the only travel proxy; "rival" is not
in the data, so BIG_WIN uses a top-25 opponent
instead of a rivalry label; early-season history is
thin, a team with 2 games played cannot be BUSY
the same way as a team in February.

Backtest cover, fit 2024-25 (5,759 games,
league-average prior, prior weight 300, 364
teams), test 2025-26, 3,851 games with a market
spread and a clear favorite (|model margin| 2 or
more):

| Group | Games | Underdog covers market | Underdog wins outright |
| --- | --- | --- | --- |
| All games | 3,851 | 52.2% | 33.2% |
| Trap | 76 | 47.4% (36 of 76) | 1.3% (1 of 76) |
| Gap only | 560 | 54.3% | 12.5% |
| Gap all | 636 | 53.5% | 11.2% |

Breakeven at -110 is 52.4%. Trap underdogs covered
47.4%, below breakeven and below the 52.2%
all-games rate. The 1.3% outright win rate is not
evidence favorites are safe in trap games; it is
the mismatch talking. Trap games are mostly blowout
favorites: median market favorite margin 16.5
points vs 6.5 for all games, mean 20.1, and 49 of
76 trap games had the favorite by 14 or more. Flag
counts in the test season: TOP25 555 games, BIG_WIN
459, BUSY 69, SHORT_REST 45, ROAD_FAV 877,
MARKET_GAP 636. Note the gap-only subset (54.3%,
n=560) looks better than trap (47.4%, n=76), but
neither clears breakeven with significance on its
n, and the gap-only rate is a post-hoc subset of
the same test, not a separate system.

Live trap record: 8 trap games scored, 8 with a
market line, underdog covered 6 of 8 and won 0 of
8. The page and the scorecard correctly suppress a
headline rate below 10 scored trap games and show
the count with a 95% CI of 45% to 100% instead.
The current slate (Dec 2 file) has 1 trap game in
103. The 47.4% backtest number is verified against
`trap_backtest_2025_26.md` and `trap.py`; the live
6 of 8 is a different, much smaller sample and must
not be quoted as the trap rate.

Verdict, unchanged from section 10: the trap
section helps as a watch list and misleads as a
section. Keep it, demote it below All predictions
or collapse it, keep the backtest number and the
median 16.5-point line next to every trap mention,
keep the under-10 suppression, and do not add a
trap-based paper bet or portfolio rule until a
threshold covers above 52.4% out of sample on at
least 500 games with a mechanism behind it.
