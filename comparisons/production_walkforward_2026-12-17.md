# Production-faithful walk-forward: does the production prior help?

Batch B1, Dec 17, 2026. Research only: no live code, prior, or rating was changed, and nothing was pushed. Script: `production_walkforward.py`. Tests: `test_production_walkforward.py`.

## Pass bar, stated before results

The production prior is validated only if pooled Brier improves by at least 0.002 versus the league-average weight 300 arm and spread MAE does not worsen on the market-line subset. Otherwise the verdict is that the older league-prior backtests were not materially understating the production model. No adoption beyond this verdict.

## Design

Both historical seasons: 2024-25 scored with a prior from 2023-24, and 2025-26 scored with a prior from 2024-25. Weekly origins, first origin 7 days after the first played D1 game date of the season, then every 7 days. Windows are [origin, next origin), disjoint, each scored game scored once per arm, last window to season end. The fit at an origin uses only games dated strictly before the origin.

Production arm: prior value is the team's own last-season rating regressed 0.85 toward the prior season league average (tempo 0.70), weight 600 * (0.25 + 0.75 * info). Info at an origin is the share of current-season minutes accrued in games dated strictly before the origin (all opponents, from raw box scores, matching what player_profiles.py feeds the daily production rebuild) played by athletes with a prior-season profile, returning plus transfer. Full-season current minutes are never read. Edge cases mirror build_prior_2026.build_prior_noshrink: no current minutes before the origin means a league average prior at weight 300, and current minutes with no last-season rating means a league average value at the scaled weight. League arm: league-average prior, weight 300. Flat arm: same regressed values as production, flat weight 450 for every team.

Same solver for every arm (solver.solve, home court off inside the solver, as in production). Prediction home court 5.33 pts per 100 poss, none on a neutral floor. Frozen logistic a = 0.1526 / 1.5 = 0.1017, b = 0.1500 / 1.5 = 0.1000 (temperature T = 1.5, the predict.py constants). Caveat: T was selected by scanning on 2025-26, so 2025-26 Brier and log loss levels carry selection bias; spread MAE is unaffected by temperature.

Phases by game date: first month is November (before Dec 1), conference play window is Dec 1 to Feb 29 (bulk of conference play, some December non-conference games included), March onward is Mar 1 to season end including April finals. Bias is mean predicted minus actual home margin over all scored games. Spread MAE, market MAE, and edge 3+ cover use only games with a market line. The market line is the spread in the games file, the pickcenter spread from ESPN post-game summaries: effectively a closing line, but ESPN does not label it as one. 2024-25 has no spreads on file, so all market metrics, including pooled spread MAE, are 2025-26 only. Edge cover counts a push in the denominator, not as a cover.

- 2024-25 (prior 2023-24, league OffEff 105.89, tempo 68.39): 5,759 played D1 games from 20241104 to 20250407, 22 weekly origins from 20241111 to 20250407, 304 games before the first origin unscored, 5,455 scored. Minimum games before the first origin: the first fit has 304 games across 358 teams, median 2 games per team. Mean informed share among teams with a prior: 0.751 at the first origin (mean weight 488), 0.748 at the last origin (mean weight 486). Missing raw summaries skipped for minutes: 0. Scored games where a team had no fit game yet (league fallback in prediction, as in production): 11.
- 2025-26 (prior 2024-25, league OffEff 106.97, tempo 67.88): 5,752 played D1 games from 20251103 to 20260406, 22 weekly origins from 20251110 to 20260406, 312 games before the first origin unscored, 5,440 scored. Minimum games before the first origin: the first fit has 312 games across 354 teams, median 2 games per team. Mean informed share among teams with a prior: 0.694 at the first origin (mean weight 462), 0.701 at the last origin (mean weight 465). Missing raw summaries skipped for minutes: 0. Scored games where a team had no fit game yet (league fallback in prediction, as in production): 19.

## Results

### Overall, by season and pooled

| Group | Arm | n | Accuracy | Brier | Log loss | Spread MAE (n with line) | Market MAE | All-games MAE | Bias | Edge 3+ cover (n) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024-25 | Production (600 scaled by info) | 5,455 | 0.715 | 0.1850 | 0.5476 | n/a (0) | n/a | 9.003 | +0.002 | n/a (0) |
| 2024-25 | League average, weight 300 | 5,455 | 0.715 | 0.1886 | 0.5577 | n/a (0) | n/a | 9.226 | -0.477 | n/a (0) |
| 2024-25 | Regressed prior, flat weight 450 | 5,455 | 0.715 | 0.1849 | 0.5472 | n/a (0) | n/a | 9.001 | +0.009 | n/a (0) |
| 2025-26 | Production (600 scaled by info) | 5,440 | 0.713 | 0.1865 | 0.5496 | 9.059 (4,766) | 8.863 | 9.147 | +0.518 | 0.517 (918) |
| 2025-26 | League average, weight 300 | 5,440 | 0.707 | 0.1900 | 0.5599 | 9.145 (4,766) | 8.863 | 9.333 | -0.029 | 0.491 (1,292) |
| 2025-26 | Regressed prior, flat weight 450 | 5,440 | 0.713 | 0.1864 | 0.5495 | 9.062 (4,766) | 8.863 | 9.145 | +0.525 | 0.516 (910) |
| Pooled | Production (600 scaled by info) | 10,895 | 0.714 | 0.1857 | 0.5486 | 9.059 (4,766) | 8.863 | 9.075 | +0.260 | 0.517 (918) |
| Pooled | League average, weight 300 | 10,895 | 0.711 | 0.1893 | 0.5588 | 9.145 (4,766) | 8.863 | 9.279 | -0.253 | 0.491 (1,292) |
| Pooled | Regressed prior, flat weight 450 | 10,895 | 0.714 | 0.1856 | 0.5483 | 9.062 (4,766) | 8.863 | 9.073 | +0.267 | 0.516 (910) |

### By phase, pooled across seasons

| Group | Arm | n | Accuracy | Brier | Log loss | Spread MAE (n with line) | Market MAE | All-games MAE | Bias | Edge 3+ cover (n) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First month (November, before Dec 1) | Production (600 scaled by info) | 1,860 | 0.738 | 0.1680 | 0.5042 | 10.161 (263) | 9.766 | 9.808 | -0.986 | 0.576 (92) |
| First month (November, before Dec 1) | League average, weight 300 | 1,860 | 0.742 | 0.1777 | 0.5324 | 10.671 (263) | 9.766 | 10.613 | -2.719 | 0.471 (119) |
| First month (November, before Dec 1) | Regressed prior, flat weight 450 | 1,860 | 0.742 | 0.1676 | 0.5032 | 10.100 (263) | 9.766 | 9.788 | -0.975 | 0.548 (84) |
| Conference play window (Dec 1 to Feb 29) | Production (600 scaled by info) | 7,626 | 0.709 | 0.1888 | 0.5559 | 8.999 (3,877) | 8.821 | 8.941 | +0.610 | 0.517 (735) |
| Conference play window (Dec 1 to Feb 29) | League average, weight 300 | 7,626 | 0.704 | 0.1915 | 0.5633 | 9.075 (3,877) | 8.821 | 9.039 | +0.333 | 0.493 (1,070) |
| Conference play window (Dec 1 to Feb 29) | Regressed prior, flat weight 450 | 7,626 | 0.707 | 0.1888 | 0.5559 | 9.007 (3,877) | 8.821 | 8.945 | +0.614 | 0.517 (737) |
| March onward (Mar 1 to season end) | Production (600 scaled by info) | 1,409 | 0.709 | 0.1927 | 0.5673 | 8.970 (626) | 8.741 | 8.828 | +0.010 | 0.462 (91) |
| March onward (Mar 1 to season end) | League average, weight 300 | 1,409 | 0.705 | 0.1932 | 0.5693 | 8.936 (626) | 8.741 | 8.818 | -0.170 | 0.495 (103) |
| March onward (Mar 1 to season end) | Regressed prior, flat weight 450 | 1,409 | 0.713 | 0.1925 | 0.5669 | 8.965 (626) | 8.741 | 8.818 | +0.024 | 0.483 (89) |

### By phase and season

| Group | Arm | n | Accuracy | Brier | Log loss | Spread MAE (n with line) | Market MAE | All-games MAE | Bias | Edge 3+ cover (n) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024-25, First month (November, before Dec 1) | Production (600 scaled by info) | 927 | 0.720 | 0.1744 | 0.5199 | n/a (0) | n/a | 9.724 | -1.241 | n/a (0) |
| 2024-25, First month (November, before Dec 1) | League average, weight 300 | 927 | 0.728 | 0.1827 | 0.5443 | n/a (0) | n/a | 10.544 | -2.855 | n/a (0) |
| 2024-25, First month (November, before Dec 1) | Regressed prior, flat weight 450 | 927 | 0.727 | 0.1741 | 0.5192 | n/a (0) | n/a | 9.725 | -1.244 | n/a (0) |
| 2024-25, Conference play window (Dec 1 to Feb 29) | Production (600 scaled by info) | 3,745 | 0.709 | 0.1875 | 0.5531 | n/a (0) | n/a | 8.884 | +0.469 | n/a (0) |
| 2024-25, Conference play window (Dec 1 to Feb 29) | League average, weight 300 | 3,745 | 0.707 | 0.1906 | 0.5617 | n/a (0) | n/a | 9.004 | +0.196 | n/a (0) |
| 2024-25, Conference play window (Dec 1 to Feb 29) | Regressed prior, flat weight 450 | 3,745 | 0.707 | 0.1874 | 0.5528 | n/a (0) | n/a | 8.884 | +0.473 | n/a (0) |
| 2024-25, March onward (Mar 1 to season end) | Production (600 scaled by info) | 783 | 0.737 | 0.1859 | 0.5538 | n/a (0) | n/a | 8.714 | -0.760 | n/a (0) |
| 2024-25, March onward (Mar 1 to season end) | League average, weight 300 | 783 | 0.736 | 0.1861 | 0.5550 | n/a (0) | n/a | 8.724 | -0.885 | n/a (0) |
| 2024-25, March onward (Mar 1 to season end) | Regressed prior, flat weight 450 | 783 | 0.738 | 0.1856 | 0.5532 | n/a (0) | n/a | 8.701 | -0.729 | n/a (0) |
| 2025-26, First month (November, before Dec 1) | Production (600 scaled by info) | 933 | 0.756 | 0.1617 | 0.4886 | 10.161 (263) | 9.766 | 9.890 | -0.734 | 0.576 (92) |
| 2025-26, First month (November, before Dec 1) | League average, weight 300 | 933 | 0.756 | 0.1727 | 0.5206 | 10.671 (263) | 9.766 | 10.681 | -2.585 | 0.471 (119) |
| 2025-26, First month (November, before Dec 1) | Regressed prior, flat weight 450 | 933 | 0.758 | 0.1612 | 0.4874 | 10.100 (263) | 9.766 | 9.850 | -0.708 | 0.548 (84) |
| 2025-26, Conference play window (Dec 1 to Feb 29) | Production (600 scaled by info) | 3,881 | 0.709 | 0.1900 | 0.5586 | 8.999 (3,877) | 8.821 | 8.996 | +0.746 | 0.517 (735) |
| 2025-26, Conference play window (Dec 1 to Feb 29) | League average, weight 300 | 3,881 | 0.702 | 0.1923 | 0.5650 | 9.075 (3,877) | 8.821 | 9.072 | +0.464 | 0.493 (1,070) |
| 2025-26, Conference play window (Dec 1 to Feb 29) | Regressed prior, flat weight 450 | 3,881 | 0.707 | 0.1901 | 0.5589 | 9.007 (3,877) | 8.821 | 9.005 | +0.751 | 0.517 (737) |
| 2025-26, March onward (Mar 1 to season end) | Production (600 scaled by info) | 626 | 0.674 | 0.2013 | 0.5842 | 8.970 (626) | 8.741 | 8.970 | +0.972 | 0.462 (91) |
| 2025-26, March onward (Mar 1 to season end) | League average, weight 300 | 626 | 0.668 | 0.2021 | 0.5873 | 8.936 (626) | 8.741 | 8.936 | +0.725 | 0.495 (103) |
| 2025-26, March onward (Mar 1 to season end) | Regressed prior, flat weight 450 | 626 | 0.681 | 0.2011 | 0.5839 | 8.965 (626) | 8.741 | 8.965 | +0.965 | 0.483 (89) |

### Paired differences, overall

Paired per-game differences, first arm minus second, same games. Negative Brier, log loss, and absolute error differences are improvements. Spread absolute error is paired on the market-line subset only.

| Group | Comparison | Brier diff (SE) | 95% CI | Log loss diff (SE) | Accuracy diff (SE) | All-games abs err diff (SE) | Spread abs err diff (SE, n) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024-25 | Production minus league300 | -0.0036 (0.0006) | [-0.0048, -0.0023] | -0.0102 (0.0015) | +0.0004 (0.0037) | -0.223 (0.037) | n/a |
| 2024-25 | Flat450 minus league300 | -0.0037 (0.0006) | [-0.0050, -0.0025] | -0.0106 (0.0014) | +0.0002 (0.0036) | -0.225 (0.036) | n/a |
| 2024-25 | Production minus flat450 | +0.0002 (0.0001) | [-0.0000, +0.0004] | +0.0004 (0.0002) | +0.0002 (0.0013) | +0.002 (0.006) | n/a |
| 2025-26 | Production minus league300 | -0.0036 (0.0006) | [-0.0048, -0.0024] | -0.0104 (0.0014) | +0.0055 (0.0035) | -0.186 (0.038) | -0.086 (0.033, n=4,766) |
| 2025-26 | Flat450 minus league300 | -0.0036 (0.0006) | [-0.0048, -0.0024] | -0.0104 (0.0014) | +0.0053 (0.0034) | -0.188 (0.038) | -0.083 (0.032, n=4,766) |
| 2025-26 | Production minus flat450 | +0.0000 (0.0001) | [-0.0001, +0.0002] | +0.0001 (0.0002) | +0.0002 (0.0013) | +0.002 (0.005) | -0.002 (0.005, n=4,766) |
| Pooled | Production minus league300 | -0.0036 (0.0004) | [-0.0045, -0.0027] | -0.0103 (0.0010) | +0.0029 (0.0025) | -0.205 (0.026) | -0.086 (0.033, n=4,766) |
| Pooled | Flat450 minus league300 | -0.0037 (0.0004) | [-0.0045, -0.0028] | -0.0105 (0.0010) | +0.0028 (0.0025) | -0.206 (0.026) | -0.083 (0.032, n=4,766) |
| Pooled | Production minus flat450 | +0.0001 (0.0001) | [-0.0000, +0.0002] | +0.0002 (0.0002) | +0.0002 (0.0009) | +0.002 (0.004) | -0.002 (0.005, n=4,766) |

### Paired differences by phase, pooled, production only

Paired per-game differences, first arm minus second, same games. Negative Brier, log loss, and absolute error differences are improvements. Spread absolute error is paired on the market-line subset only.

| Group | Comparison | Brier diff (SE) | 95% CI | Log loss diff (SE) | Accuracy diff (SE) | All-games abs err diff (SE) | Spread abs err diff (SE, n) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First month (November, before Dec 1) | Production minus league300 | -0.0097 (0.0018) | [-0.0132, -0.0061] | -0.0282 (0.0041) | -0.0043 (0.0081) | -0.805 (0.113) | -0.509 (0.248, n=263) |
| Conference play window (Dec 1 to Feb 29) | Production minus league300 | -0.0027 (0.0004) | [-0.0035, -0.0018] | -0.0074 (0.0010) | +0.0046 (0.0029) | -0.098 (0.025) | -0.076 (0.035, n=3,877) |
| March onward (Mar 1 to season end) | Production minus league300 | -0.0005 (0.0006) | [-0.0017, +0.0007] | -0.0020 (0.0013) | +0.0035 (0.0050) | +0.010 (0.033) | +0.034 (0.054, n=626) |

## Verdict

Pooled Brier: production 0.1857 versus league300 0.1893, paired difference -0.0036 (SE 0.0004, 95% CI [-0.0045, -0.0027], n=10,895). The bar needs an improvement of at least 0.002, i.e. a difference of -0.0020 or lower.

Spread MAE on the market-line subset (2025-26 only, n=4,766): production 9.059 versus league300 9.145, paired difference -0.086 (SE 0.033). The bar needs this to be 0 or lower. Market MAE on the same subset: 8.863.

**Validated.** Both halves of the pre-stated bar pass: pooled Brier improves by at least 0.002 and spread MAE does not worsen. The older league-prior backtests were materially understating the production model on this evidence. That is the whole verdict; no adoption step follows from this report alone.

Two readings of the tables, stated plainly. First, the informed-share weight scaling adds nothing measurable over the flat weight: production minus flat450 pooled Brier difference +0.0001 (SE 0.0001). The gain over league300 is the regressed prior value at a heavier weight, not the per-team scaling. Second, this is not a betting edge: production edge 3+ cover is 0.517 on 918 games, below the 52.4% breakeven at -110, and market MAE 8.863 still beats production spread MAE 9.059 on the same games.

## Caveats

- Weekly origins are coarser than production, which refits daily. Ratings and informed shares here are up to 6 days staler than production would be on the same game date, in every arm.
- Temperature T = 1.5 was selected on 2025-26, so 2025-26 Brier and log loss levels are optimistic. Paired differences share the same frozen logistic in both arms, and spread MAE does not depend on it.
- Market metrics exist only for 2025-26. The pooled spread MAE half of the bar is therefore a one-season test, and the line is a post-game summary line of unknown capture time, not a labeled close anyone could have bet.
- Prior values come from the rounded ratings CSVs, as production reads them. Prior-season league averages come from a full prior-season solve with the league-average prior at weight 300.
- Informed share needs the local data/raw/summary box-score cache. A bare clone cannot rerun this script until that cache is rebuilt. Missing summaries are counted above and skipped, which can only lower a team's minutes, never leak future minutes.
- The first week of each season is unscored, so this says nothing about opening-week predictions, where production itself has almost no current minutes and the prior is mostly the league fallback.
- Production versus league300 bundles two changes, prior value and prior weight. The flat450 arm separates them partway: flat450 versus league300 is value plus a moderate weight increase, and production versus flat450 is the informed-share weight scaling.

Runtime: 199.1 seconds for both seasons, all arms, including raw box-score parsing.
