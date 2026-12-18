"""Synthetic tests for production_walkforward.py.

Covers the leakage rules (origin windows, origin-safe minutes),
the production prior formula and its edge cases, metrics, paired
differences, and the pre-stated verdict bar. No real data files
are read except through the module import.

Run: python3 -m pytest test_production_walkforward.py
or:  python3 test_production_walkforward.py
"""

import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from production_walkforward import (  # noqa: E402
    flat_prior, info_snapshots, informed_share, metrics, paired,
    parse_summary_minutes, phase_of, production_prior, verdict,
    weekly_origins, window_origin,
)


def _row(margin, prob, actual, implied=None, date="20251115",
         event_id="1", outcome=None):
    return {
        "season": "2025-26", "origin": "20251110", "date": date,
        "event_id": event_id, "phase": phase_of(date),
        "margin": margin, "prob": prob, "actual": actual,
        "outcome": (1 if actual > 0 else 0) if outcome is None else outcome,
        "implied": implied,
    }


def test_weekly_origins_burn_in_and_spacing():
    origins = weekly_origins("20251103", "20251201")
    assert origins[0] == "20251110"
    assert origins == ["20251110", "20251117", "20251124", "20251201"]
    # Origin on the last game date is included, never after it.
    assert weekly_origins("20251103", "20251109") == []
    assert weekly_origins("20251103", "20251110") == ["20251110"]


def test_window_assignment_disjoint_and_no_lookahead():
    origins = weekly_origins("20251103", "20251231")
    dates = ["20251103", "20251109", "20251110", "20251116",
             "20251117", "20251231", "20260115"]
    assigned = [window_origin(d, origins) for d in dates]
    assert assigned[0] is None and assigned[1] is None
    assert assigned[2] == "20251110" and assigned[3] == "20251110"
    assert assigned[4] == "20251117"
    # Last window is open ended.
    assert assigned[5] == origins[-1] and assigned[6] == origins[-1]
    # Every scored game sits in a window starting on or before
    # its date, and before the next origin: fit dates are
    # strictly before the origin, so no game predicts itself.
    for d, o in zip(dates, assigned):
        if o is None:
            continue
        assert o <= d
        later = [x for x in origins if x > o]
        if later:
            assert d < later[0]


def test_phase_boundaries():
    assert phase_of("20251130") == "first_month"
    assert phase_of("20251201") == "conference"
    assert phase_of("20260228") == "conference"
    assert phase_of("20260301") == "march"
    assert phase_of("20260406") == "march"


def test_production_prior_formula():
    last = {"A": {"adj_o": 120.0, "adj_d": 95.0, "adj_t": 70.0}}
    prior = production_prior(last, 110.0, 68.0, {"A": (200.0, 100.0)})
    # info = 0.5, weight = 600 * (0.25 + 0.75 * 0.5) = 375.
    assert prior["A"]["info"] == 0.5
    assert prior["A"]["prior_weight"] == 375.0
    assert prior["A"]["prior_o"] == 110.0 + 0.85 * 10.0
    assert prior["A"]["prior_d"] == 110.0 + 0.85 * -15.0
    assert prior["A"]["prior_t"] == 68.0 + 0.70 * 2.0
    assert prior["A"]["has_prior"] is True


def test_production_prior_edge_cases():
    last = {"A": {"adj_o": 120.0, "adj_d": 95.0, "adj_t": 70.0}}
    # No current minutes: league value, weight 300, even though
    # a last-season rating exists. This mirrors production.
    prior = production_prior(last, 110.0, 68.0, {})
    assert prior["A"]["prior_o"] == 110.0
    assert prior["A"]["prior_weight"] == 300.0
    assert prior["A"]["info"] is None
    # Current minutes but no last-season rating: league value,
    # scaled weight. info = 1 gives the full 600.
    prior = production_prior(last, 110.0, 68.0,
                             {"B": (200.0, 200.0), "A": (200.0, 0.0)})
    assert prior["B"]["prior_o"] == 110.0
    assert prior["B"]["prior_weight"] == 600.0
    assert prior["B"]["has_prior"] is False
    # info = 0 gives the floor weight 600 * 0.25 = 150, but the
    # regressed value still applies.
    assert prior["A"]["prior_weight"] == 150.0
    assert prior["A"]["prior_o"] == 110.0 + 0.85 * 10.0


def test_flat_prior_weight_and_values():
    last = {"A": {"adj_o": 120.0, "adj_d": 95.0, "adj_t": 70.0}}
    prior = flat_prior(last, 110.0, 68.0, {"A", "B"})
    assert prior["A"]["prior_weight"] == 450.0
    assert prior["B"]["prior_weight"] == 450.0
    assert prior["A"]["prior_o"] == 110.0 + 0.85 * 10.0
    assert prior["B"]["prior_o"] == 110.0


def test_informed_share():
    assert informed_share(0.0, 0.0) is None
    assert informed_share(200.0, 50.0) == 0.25


def _summary(team, rows):
    return {"boxscore": {"players": [{
        "team": {"displayName": team},
        "statistics": [{
            "names": ["MIN", "PTS"],
            "athletes": [
                {"didNotPlay": dnp, "stats": stats,
                 "athlete": {"id": aid}}
                for aid, stats, dnp in rows],
        }],
    }]}}


def test_parse_summary_minutes_skips_dnp():
    summary = _summary("A", [("1", ["30", "10"], False),
                             ("2", [], True),
                             ("3", ["bad", "0"], False)])
    assert parse_summary_minutes(summary) == [
        ("A", "1", 30.0), ("A", "3", 0.0)]


def test_info_snapshots_never_use_future_minutes():
    games = [
        {"date": "20251105", "event_id": "g1",
         "home_score": 80, "away_score": 70},
        {"date": "20251110", "event_id": "g2",
         "home_score": 80, "away_score": 70},
        {"date": "20251120", "event_id": "g3",
         "home_score": 80, "away_score": 70},
        {"date": "20251106", "event_id": "g4",
         "home_score": 0, "away_score": 0},
    ]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "g1.json").write_text(json.dumps(_summary(
            "A", [("old", ["100"], False), ("new", ["100"], False)])))
        (td / "g2.json").write_text(json.dumps(_summary(
            "A", [("new", ["100"], False)])))
        (td / "g3.json").write_text(json.dumps(_summary(
            "A", [("old", ["900"], False)])))
        origins = ["20251110", "20251117"]
        snaps, missing = info_snapshots(games, origins, {"old"}, td)
    assert missing == 0
    # Origin Nov 10 sees only the Nov 5 game. The Nov 10 game
    # itself and the Nov 20 game are excluded, and the 0-0
    # game contributes nothing.
    assert snaps["20251110"]["A"] == (200.0, 100.0)
    # Origin Nov 17 also sees the Nov 10 game, still not Nov 20.
    assert snaps["20251117"]["A"] == (300.0, 100.0)


def test_info_snapshots_counts_missing_summaries():
    games = [{"date": "20251105", "event_id": "nope",
              "home_score": 80, "away_score": 70}]
    with tempfile.TemporaryDirectory() as td:
        snaps, missing = info_snapshots(
            games, ["20251110"], {"old"}, Path(td))
    assert missing == 1
    assert snaps["20251110"] == {}


def test_metrics_known_values():
    rows = [
        _row(10.0, 0.8, 12, implied=8.0, event_id="1"),
        _row(-5.0, 0.3, -2, implied=-8.0, event_id="2"),
        _row(2.0, 0.6, -4, implied=None, event_id="3"),
    ]
    m = metrics(rows)
    assert m["n"] == 3
    assert m["accuracy"] == 2 / 3
    expected_brier = ((0.8 - 1) ** 2 + (0.3 - 0) ** 2
                      + (0.6 - 0) ** 2) / 3
    assert abs(m["brier"] - expected_brier) < 1e-12
    expected_ll = (-math.log(0.8) - math.log(0.7)
                   - math.log(0.4)) / 3
    assert abs(m["logloss"] - expected_ll) < 1e-12
    assert m["mae_all"] == (2 + 3 + 6) / 3
    assert m["bias"] == (-2 - 3 + 6) / 3
    # Spread subset is the two lined games only.
    assert m["n_spread"] == 2
    assert m["spread_mae"] == (2 + 3) / 2
    assert m["market_mae"] == (4 + 6) / 2
    # Edge 3+ picks: game 2 only (edge +3). Actual -2 versus
    # implied -8 is on the model side, so it covers.
    assert m["edge3_n"] == 1
    assert m["edge3_cover"] == 1.0


def test_metrics_push_is_not_a_cover():
    rows = [_row(10.0, 0.8, 5, implied=5.0, event_id="1")]
    m = metrics(rows)
    assert m["edge3_n"] == 1
    assert m["edge3_cover"] == 0.0
    assert metrics([]) is None


def test_paired_differences_and_alignment():
    base = [_row(0.0, 0.5, 10, implied=5.0, event_id="1"),
            _row(0.0, 0.5, -10, implied=-5.0, event_id="2")]
    arm = [_row(8.0, 0.8, 10, implied=5.0, event_id="1"),
           _row(-8.0, 0.2, -10, implied=-5.0, event_id="2")]
    p = paired(arm, base)
    assert p["brier"]["mean"] < 0
    assert p["brier"]["n"] == 2
    assert p["accuracy"]["mean"] == 0.5
    assert p["abserr_spread"]["mean"] == -8.0
    # Misaligned rows must fail loudly, not pair silently.
    bad = [dict(arm[0], event_id="x"), arm[1]]
    try:
        paired(bad, base)
    except AssertionError:
        pass
    else:
        raise AssertionError("misaligned paired rows did not raise")


def test_verdict_bar():
    assert verdict(-0.002, 0.0) is True
    assert verdict(-0.005, -0.1) is True
    assert verdict(-0.0019, -0.1) is False
    assert verdict(-0.005, 0.01) is False
    assert verdict(None, -0.1) is False
    assert verdict(-0.005, None) is False


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print(f"ok {name}")
    print(f"{len(tests)} tests passed")
