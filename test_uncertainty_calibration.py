"""Synthetic tests for uncertainty_calibration.py. No network,
no data files: every fixture is built here.

Run: python3 test_uncertainty_calibration.py
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from uncertainty_calibration import (  # noqa: E402
    brier, build_prior, calibration_buckets, corr, cover_prob,
    coverage, event_rows, fit_landing_base, gp_bucket, landing_sd,
    log_loss, naive_probs, net_ridge_se, normal_cdf, ols,
    passes_bar, residual_sd, shrunk_probs,
)

STATS = {"fga": 60, "orb": 10, "tov": 10, "fta": 20}  # poss 68.8


def _game(home, away, neutral=False):
    return {"home": home, "away": away, "neutral_site": neutral,
            "home_score": 70, "away_score": 65,
            "home_stats": dict(STATS), "away_stats": dict(STATS)}


def test_normal_cdf_known_values():
    assert abs(normal_cdf(0.0) - 0.5) < 1e-12
    assert abs(normal_cdf(1.0) - 0.8413447460685429) < 1e-9
    assert abs(normal_cdf(-1.96) - 0.02499789514822043) < 1e-9


def test_cover_prob_zero_edge_is_half_and_monotone():
    assert cover_prob(0.0, 11.0) == 0.5
    assert cover_prob(5.0, 11.0) > cover_prob(1.0, 11.0) > 0.5
    assert cover_prob(-5.0, 11.0) < 0.5
    # Same edge, larger sigma: closer to a coin flip.
    assert cover_prob(5.0, 20.0) < cover_prob(5.0, 10.0)
    try:
        cover_prob(1.0, 0.0)
    except ValueError:
        pass
    else:
        raise AssertionError("sigma 0 should raise")


def test_brier_and_log_loss():
    assert brier([0.5, 0.5], [1, 0]) == 0.25
    assert abs(log_loss([0.5, 0.5], [1, 0]) - math.log(2)) < 1e-12
    assert brier([1.0, 0.0], [1, 0]) == 0.0
    assert brier([0.9], [1]) < brier([0.6], [1])


def test_calibration_buckets_and_bar():
    probs = [0.52] * 100 + [0.9] * 10
    outcomes = [1] * 52 + [0] * 48 + [1] * 9 + [0]
    buckets = calibration_buckets(probs, outcomes)
    big = [b for b in buckets if b["n"] >= 100]
    assert len(big) == 1
    assert abs(big[0]["actual"] - 0.52) < 1e-9
    assert passes_bar(0.24, buckets)
    assert not passes_bar(0.25, buckets)
    assert not passes_bar(0.26, buckets)
    bad = [{"n": 200, "mean_pred": 0.60, "actual": 0.50}]
    assert not passes_bar(0.24, bad)
    small_bad = [{"n": 50, "mean_pred": 0.60, "actual": 0.40}]
    assert passes_bar(0.24, small_bad)


def test_gp_bucket_boundaries():
    assert gp_bucket(0) == "<=6"
    assert gp_bucket(6) == "<=6"
    assert gp_bucket(7) == "7-9"
    assert gp_bucket(12) == "10-12"
    assert gp_bucket(16) == "13-16"
    assert gp_bucket(21) == "17-21"
    assert gp_bucket(22) == "22+"


def test_coverage_and_ols_and_corr():
    assert coverage([0.0, 10.0], [1.0, 1.0], 80) == 0.5
    assert coverage([0.0, 0.5], [1.0, 1.0], 80) == 1.0
    alpha, beta, sd = ols([0, 1, 2, 3], [1, 3, 5, 7])
    assert abs(alpha - 1.0) < 1e-9
    assert abs(beta - 2.0) < 1e-9
    assert sd < 1e-9
    assert abs(corr([1, 2, 3], [2, 4, 6]) - 1.0) < 1e-9
    assert corr([1, 1, 1], [1, 2, 3]) == 0.0


def test_build_prior_regression():
    last = {"Alpha": {"adj_o": 120.0, "adj_d": 100.0, "adj_t": 70.0}}
    prior = build_prior(last, league_o=110.0, league_t=68.0,
                        weight=450.0)
    entry = prior["Alpha"]
    assert abs(entry["prior_o"] - (110.0 + 0.85 * 10.0)) < 1e-9
    assert abs(entry["prior_d"] - (110.0 + 0.85 * -10.0)) < 1e-9
    assert abs(entry["prior_t"] - (68.0 + 0.70 * 2.0)) < 1e-9
    assert entry["prior_weight"] == 450.0


def test_net_ridge_se_no_games_is_tau():
    se = net_ridge_se([], ["Alpha", "Beta"], sigma=15.0, tau=7.0)
    assert abs(se["Alpha"] - 7.0) < 1e-6
    assert abs(se["Beta"] - 7.0) < 1e-6


def test_net_ridge_se_shrinks_with_games():
    teams = ["Alpha", "Beta", "Gamma", "Delta"]
    few = [_game("Alpha", "Beta"), _game("Gamma", "Delta")]
    many = []
    for _ in range(20):
        many += [_game("Alpha", "Beta"), _game("Beta", "Alpha"),
                 _game("Gamma", "Delta"), _game("Delta", "Gamma"),
                 _game("Alpha", "Gamma"), _game("Delta", "Beta")]
    se_few = net_ridge_se(few, teams, sigma=15.0, tau=7.0)
    se_many = net_ridge_se(many, teams, sigma=15.0, tau=7.0)
    for team in teams:
        assert se_many[team] < se_few[team] < 7.0


def test_net_ridge_se_connectivity():
    # Alpha only plays Beta, and Beta plays nobody else: that pair
    # is weakly tied to the league, so Alpha keeps more uncertainty
    # than Gamma, who is woven into a round robin, at equal GP.
    teams = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta"]
    games = [_game("Alpha", "Beta"), _game("Beta", "Alpha"),
             _game("Alpha", "Beta"), _game("Beta", "Alpha")]
    league = ["Gamma", "Delta", "Epsilon", "Zeta"]
    for i, home in enumerate(league):
        for away in league:
            if home != away:
                games.append(_game(home, away))
    # Gamma has 6 games in the round robin; give Alpha 6 too.
    games += [_game("Alpha", "Beta"), _game("Beta", "Alpha")]
    se = net_ridge_se(games, teams, sigma=15.0, tau=7.0)
    assert se["Alpha"] > se["Gamma"]


def test_landing_sd_scaling_and_base_fit():
    rows = [
        {"gp": 8, "net": 10.0, "end_net": 6.0, "se": 4.0},
        {"gp": 9, "net": 0.0, "end_net": 4.0, "se": 6.0},
        {"gp": 8, "net": 5.0, "end_net": 5.0, "se": 5.0},
    ]
    base = fit_landing_base(rows)
    bucket_sd, bucket_mean_se = base["7-9"]
    assert abs(bucket_mean_se - 5.0) < 1e-9
    assert bucket_sd > 0
    # A team with SE above its bucket mean gets a wider landing SD.
    wide = landing_sd({"gp": 8, "se": 6.0}, base)
    narrow = landing_sd({"gp": 8, "se": 4.0}, base)
    assert wide > bucket_sd > narrow
    assert abs(landing_sd({"gp": 8, "se": 5.0}, base)
               - bucket_sd) < 1e-9


def test_event_rows_cover_over_and_pushes():
    rows = [
        # Home favored by 5 (spread -5), wins by 10: covers.
        {"pred_margin": 8.0, "actual_margin": 10, "spread": -5.0,
         "pred_total": 150.0, "actual_total": 160,
         "over_under": 145.0},
        # Home favored by 5, wins by exactly 5: push both ways.
        {"pred_margin": 3.0, "actual_margin": 5, "spread": -5.0,
         "pred_total": 140.0, "actual_total": 145,
         "over_under": 145.0},
        # No lines: skipped entirely.
        {"pred_margin": 0.0, "actual_margin": -2, "spread": None,
         "pred_total": 130.0, "actual_total": 120,
         "over_under": None},
    ]
    cover, cover_pushes = event_rows(rows, "cover")
    assert cover_pushes == 1
    assert len(cover) == 1
    signal, outcome, diff = cover[0]
    assert signal == 3.0 and outcome == 1 and diff == 5.0
    over, over_pushes = event_rows(rows, "over")
    assert over_pushes == 1
    assert over[0][0] == 5.0 and over[0][1] == 1


def test_naive_and_shrunk_probs():
    events = [(0.0, 1, 3.0), (11.0, 1, 20.0), (-11.0, 0, -20.0)]
    probs = naive_probs(events, sigma=11.0)
    assert probs[0] == 0.5
    assert abs(probs[1] - normal_cdf(1.0)) < 1e-12
    assert abs(probs[2] - normal_cdf(-1.0)) < 1e-12
    # Zero slope: shrunk probability is the same for every signal.
    flat = shrunk_probs(events, alpha=0.0, beta=0.0, sigma_noise=11.0)
    assert flat == [0.5, 0.5, 0.5]
    # Negative slope flips the naive direction.
    flipped = shrunk_probs(events, alpha=0.0, beta=-0.1,
                           sigma_noise=11.0)
    assert flipped[1] < 0.5 < flipped[2]


def test_residual_sd():
    rows = [
        {"pred_margin": 5.0, "actual_margin": 15,
         "pred_total": 140.0, "actual_total": 130},
        {"pred_margin": 5.0, "actual_margin": -5,
         "pred_total": 140.0, "actual_total": 150},
    ]
    sd, bias, resid = residual_sd(rows, "margin")
    assert resid == [10.0, -10.0]
    assert abs(sd - 10.0) < 1e-9
    assert bias == 0.0
    sd_t, bias_t, _ = residual_sd(rows, "total")
    assert abs(sd_t - 10.0) < 1e-9
    assert bias_t == 0.0


def main():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print(f"ok {name}")
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    main()
