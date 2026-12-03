# Phase 2 results: within-season recency and rest days

Written December 2, 2026. Pre-registered in `comparisons/phase2_recency_prereg.md` before any test ran; no bar was changed after seeing results. New files only; no shipped code was edited, nothing was pushed.

## Baseline reproduction gate: passed

The frozen pair was reproduced with the original cross-fitted logistic before the arms were scored: accuracy 0.6700, Brier 0.2102, log loss 0.6074, home court 5.33, spread MAE 10.39, bias +0.38, edge cover 50.6% at 2 and 3 pts (n=3,634 and 3,104) and 49.6% at 5 pts, n=4,766 with a market spread. All arms below are scored with the locked T=1.5 logistic (a=0.100, b=0.099), so the comparison baseline is the no-decay arm re-scored with T=1.5: frozen Brier 0.2047 and log loss 0.5913, rolling Brier 0.1932 and log loss 0.5670. Spread MAE, bias, accuracy, and edge cover are unchanged by temperature by construction. The weighted solver used for the ramp arm reproduced `solver.solve` exactly at weight 1.0 (max Net difference 0.00).

## Rolling-origin test (primary), 2025-26

19 weekly origins, 20251120 through 20260326, 4,981 scored games per arm (windows are disjoint, each game scored once). Unscored: 764 games played on or before the first origin (November 3 to 20) and 7 games dated April 3 to 6, outside every window. Fit at each origin on 2025-26 games up to that origin, league-average prior, prior weight 300. Paired differences are arm minus no-decay on the same games; negative Brier and absolute-error differences are improvements.

| Arm | Brier | Log loss | Accuracy | Spread MAE | All-games MAE | Bias | Edge 2 pts | Edge 3 pts | Edge 5 pts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No decay | 0.1932 | 0.5670 | 0.696 | 9.15 | 9.24 | 0.37 | 0.503 (n=2,184) | 0.498 (n=1,290) | 0.496 (n=425) |
| Half-life 45 days | 0.1959 | 0.5745 | 0.694 | 9.23 | 9.31 | 0.11 | 0.514 (n=2,379) | 0.510 (n=1,595) | 0.502 (n=615) |
| Half-life 30 days | 0.1978 | 0.5791 | 0.690 | 9.31 | 9.40 | -0.01 | 0.514 (n=2,569) | 0.512 (n=1,777) | 0.492 (n=788) |
| Half-life 21 days | 0.2003 | 0.5852 | 0.687 | 9.43 | 9.51 | -0.14 | 0.516 (n=2,813) | 0.513 (n=2,020) | 0.501 (n=1,008) |
| Linear ramp 0.5 to 1.0 | 0.1950 | 0.5722 | 0.691 | 9.22 | 9.31 | 0.18 | 0.506 (n=2,229) | 0.493 (n=1,402) | 0.494 (n=544) |

Market MAE on the rolling scored games with a line (n=4,759): 8.86 points.

Paired differences vs no decay, rolling test (absolute error on the spread subset):

| Arm | Brier diff (SE) | 95% CI | Spread abs err diff (SE) | Accuracy diff (SE) |
| --- | --- | --- | --- | --- |
| No decay | +0.0000 (0.0000) | [+0.0000, +0.0000] | +0.000 (0.000) | +0.0000 (0.0000) |
| Half-life 45 days | +0.0028 (0.0004) | [+0.0020, +0.0035] | +0.080 (0.022) | -0.0016 (0.0030) |
| Half-life 30 days | +0.0046 (0.0005) | [+0.0036, +0.0056] | +0.162 (0.031) | -0.0060 (0.0036) |
| Half-life 21 days | +0.0071 (0.0007) | [+0.0058, +0.0084] | +0.279 (0.040) | -0.0094 (0.0041) |
| Linear ramp 0.5 to 1.0 | +0.0019 (0.0002) | [+0.0014, +0.0023] | +0.065 (0.014) | -0.0048 (0.0024) |

## Frozen-pair variant (secondary), fit 2024-25, predict 2025-26

Decay applied when fitting 2024-25 (as_of 20250407; ramp over the full fit season). Same metrics and paired SEs. Expectation stated in the pre-registration: the already-failed cross-season question.

| Arm | Brier | Log loss | Accuracy | Spread MAE | All-games MAE | Bias | Edge 2 pts | Edge 3 pts | Edge 5 pts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No decay | 0.2047 | 0.5913 | 0.670 | 10.39 | 10.40 | 0.38 | 0.506 (n=3,634) | 0.506 (n=3,104) | 0.496 (n=2,103) |
| Half-life 45 days | 0.2111 | 0.6096 | 0.668 | 10.52 | 10.80 | -0.29 | 0.503 (n=3,599) | 0.506 (n=3,097) | 0.510 (n=2,167) |
| Half-life 30 days | 0.2152 | 0.6195 | 0.661 | 10.62 | 11.03 | -0.52 | 0.511 (n=3,604) | 0.510 (n=3,092) | 0.510 (n=2,166) |
| Half-life 21 days | 0.2189 | 0.6280 | 0.657 | 10.70 | 11.20 | -0.67 | 0.515 (n=3,605) | 0.513 (n=3,084) | 0.514 (n=2,216) |
| Linear ramp 0.5 to 1.0 | 0.2057 | 0.5948 | 0.672 | 10.40 | 10.46 | 0.20 | 0.503 (n=3,637) | 0.506 (n=3,104) | 0.498 (n=2,116) |

Market MAE on the frozen test games with a line (n=4,766): 8.86 points.

Paired differences vs no decay, frozen pair (absolute error on the spread subset):

| Arm | Brier diff (SE) | 95% CI | Spread abs err diff (SE) | Accuracy diff (SE) |
| --- | --- | --- | --- | --- |
| No decay | +0.0000 (0.0000) | [+0.0000, +0.0000] | +0.000 (0.000) | +0.0000 (0.0000) |
| Half-life 45 days | +0.0064 (0.0006) | [+0.0052, +0.0076] | +0.134 (0.042) | -0.0021 (0.0033) |
| Half-life 30 days | +0.0105 (0.0009) | [+0.0088, +0.0122] | +0.231 (0.057) | -0.0089 (0.0041) |
| Half-life 21 days | +0.0142 (0.0011) | [+0.0120, +0.0163] | +0.315 (0.070) | -0.0127 (0.0048) |
| Linear ramp 0.5 to 1.0 | +0.0010 (0.0002) | [+0.0007, +0.0014] | +0.011 (0.012) | +0.0021 (0.0018) |

## Schedule-strength falsification check

Rolling predictions split by origin: first-half origins before 20260122 (n=2,517), second-half origins 20260122 onward (n=2,464). Paired Brier difference, arm minus no-decay, per half. The pre-registered falsification rule: the recency claim is falsified if the pooled result passes but the second-half Brier difference is greater than -0.001.

| Arm | First-half Brier diff (SE) | Second-half Brier diff (SE) |
| --- | --- | --- |
| No decay | +0.0000 (0.0000) | +0.0000 (0.0000) |
| Half-life 45 days | +0.0031 (0.0004) | +0.0024 (0.0006) |
| Half-life 30 days | +0.0050 (0.0006) | +0.0042 (0.0009) |
| Half-life 21 days | +0.0076 (0.0008) | +0.0066 (0.0011) |
| Linear ramp 0.5 to 1.0 | +0.0031 (0.0003) | +0.0006 (0.0003) |

## Rest days

From the rolling no-decay predictions. Rest is days since a team's last played game before the game date, from all played games in the 2025-26 file (including non-D1 opponents, since a game is a game for rest). Differential is home rest minus away rest, clipped to [-7, +7]. OLS of residual (actual minus predicted margin) on an intercept and the differential.

- n = 4,981 games (0 excluded, either team with no prior game in the season).
- Coefficient: -0.063 points per day of rest differential, SE 0.084 (classic), 0.087 (HC0 robust), t = -0.75. Intercept -0.25 points.
- Implied effect: 0.06 points at a 1-day differential, 0.19 points at 3 days, 0.44 points at 7 days.
- Share of games with |differential| of at least 3 days: 16.6%. Mean differential +0.13 days, mean residual -0.26 points.

## Verdicts

Pass bar (rolling test): pooled Brier difference at most -0.003 with accuracy not worse. Every arm below is judged against that bar as pre-registered; no bar was changed after seeing results.

- Half-life 45 days, rolling: FAIL. Brier difference +0.0028 (SE 0.0004), accuracy difference -0.0016 (SE 0.0030), log loss 0.5745 vs 0.5670 no-decay, spread MAE 9.23 vs 9.15.
- Half-life 30 days, rolling: FAIL. Brier difference +0.0046 (SE 0.0005), accuracy difference -0.0060 (SE 0.0036), log loss 0.5791 vs 0.5670 no-decay, spread MAE 9.31 vs 9.15.
- Half-life 21 days, rolling: FAIL. Brier difference +0.0071 (SE 0.0007), accuracy difference -0.0094 (SE 0.0041), log loss 0.5852 vs 0.5670 no-decay, spread MAE 9.43 vs 9.15.
- Linear ramp 0.5 to 1.0, rolling: FAIL. Brier difference +0.0019 (SE 0.0002), accuracy difference -0.0048 (SE 0.0024), log loss 0.5722 vs 0.5670 no-decay, spread MAE 9.22 vs 9.15.

No arm passes. Every decay arm is worse than no decay on Brier, log loss, accuracy, and spread MAE on the rolling test, and the damage grows monotonically as the half-life shortens (Brier differences +0.0028, +0.0046, +0.0071 for 45, 30, and 21 days). The linear ramp, the mildest recency, is also significantly worse on Brier (+0.0019, SE 0.0002). Within-season recency does not help this model; it hurts, in the same direction as the rejected cross-season test, only smaller.

Falsification check: moot as a rescue, since no arm passed pooled, but informative anyway. The second-half-only Brier differences are positive for every arm (half-life 45: +0.0024, 30: +0.0042, 21: +0.0066, ramp: +0.0006), so there is no hidden second-half gain either. Recency loses in both halves.

Frozen pair: every arm fails there too, by more. Brier differences are +0.0064 (45 days), +0.0105 (30 days), +0.0142 (21 days), and +0.0010 (ramp), all with accuracy worse except the ramp (+0.0021, within noise, while its Brier and spread MAE are worse). This matches the pre-registered expectation that the frozen variant is the already-failed cross-season question.

Rest days: DROP. The coefficient is -0.063 points per day (SE 0.084, t = -0.75), not significant, and the implied effect at a 3-day differential is 0.19 points, under the pre-registered 0.5-point drop threshold (even the 7-day implied effect, 0.44 points, is under 0.5). The sign is also the opposite of the naive expectation (more home rest is associated with a slightly worse-than-predicted home margin), which is consistent with noise around zero, not a real effect. Do not build a rest adjustment on this.

Bottom line: do not adopt any recency weighting, and do not add a rest-days term. The no-decay baseline stands. A small note on edge cover: decay arms show slightly higher cover at 2 and 3 pts on the rolling test (for example half-life 21 covers 51.3% at 3+ pts vs 49.8% no-decay), but only because decay spreads margins out and grows the disagreement set (n=2,020 vs 1,290); the rates stay below the 52.4% breakeven, and Brier and MAE are worse, so this is not a signal.

## Files

- Pre-registration: `comparisons/phase2_recency_prereg.md`.
- Test script: `comparisons/phase2_recency_test.py`.
- Aggregation script: `comparisons/phase2_aggregate.py`.
- Per-game predictions: `comparisons/phase2_recency_predictions.csv`.
- This file: `comparisons/phase2_recency_results.md`.
