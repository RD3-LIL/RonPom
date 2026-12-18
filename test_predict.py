"""Tests for predict.py. No network: all fixtures are synthetic.

Run as: python3 test_predict.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from predict import (  # noqa: E402
    MODEL_VERSION, PREDICTION_FIELDS, format_spread,
    latest_snapshot_rows, market_spread, market_total,
    parse_upcoming, predict_all, predict_margin,
    predict_score, write_predictions,
)


def _ratings():
    # Two teams: A is much better than B. League OffEff 107.
    return {
        "Alpha Aces": {"adj_o": 120.0, "adj_d": 95.0, "adj_t": 70.0},
        "Beta Bears": {"adj_o": 100.0, "adj_d": 110.0, "adj_t": 66.0},
    }, 107.0, 68.0


def _game(home="Alpha Aces", away="Beta Bears", neutral=False):
    return {"home": home, "away": away, "neutral_site": neutral,
            "home_short": "Alpha", "away_short": "Beta"}


def test_predict_margin_home_favored():
    ratings, lo, lt = _ratings()
    m = predict_margin(ratings, lo, lt, _game())
    assert m > 0, f"home favorite should win by points, got {m}"
    # Per 100: (120+110-107) - (100+95-107) + 5.33 = 40.33,
    # times ~68 poss / 100 = ~27.4.
    assert 25.0 < m < 29.0, f"unexpected margin {m}"


def test_predict_margin_neutral_site_gets_no_home_court():
    ratings, lo, lt = _ratings()
    home_game = predict_margin(ratings, lo, lt, _game(neutral=False))
    neutral_game = predict_margin(ratings, lo, lt, _game(neutral=True))
    # Difference is exactly home court scaled by possessions.
    assert home_game - neutral_game > 3.0
    assert neutral_game > 0


def test_predict_margin_unknown_team_is_league_average():
    ratings, lo, lt = _ratings()
    m = predict_margin(ratings, lo, lt,
                       _game(home="Unknown Utes", away="Beta Bears"))
    # Unknown home team is league average: per 100 =
    # (107+110-107) - (100+107-107) + 5.33 = 15.33, ~68 poss.
    assert 8.0 < m < 12.0, f"unexpected margin {m}"


def test_format_spread_names_the_favorite():
    assert format_spread(6.5, "Illinois", "Duke") == "Illinois -6.5"
    assert format_spread(-3.5, "Illinois", "Duke") == "Duke -3.5"


def test_parse_upcoming_filters_and_keeps_odds():
    payload = {"events": [
        # D1 vs D1, scheduled, with a market line.
        {"id": "1", "date": "2026-11-11T16:30Z", "odds": [
            {"spread": -6.5, "overUnder": 148.5}],
         "competitions": [{"neutralSite": False,
                           "status": {"type": {"state": "pre"}},
                           "competitors": [
                               {"homeAway": "home", "team": {
                                   "displayName": "Alpha Aces",
                                   "shortDisplayName": "Alpha",
                                   "conferenceId": 1}},
                               {"homeAway": "away", "team": {
                                   "displayName": "Beta Bears",
                                   "shortDisplayName": "Beta",
                                   "conferenceId": 2}}]}]},
        # Non-D1 opponent: dropped.
        {"id": "2", "date": "2026-11-11T18:00Z",
         "competitions": [{"neutralSite": False,
                           "status": {"type": {"state": "pre"}},
                           "competitors": [
                               {"homeAway": "home", "team": {
                                   "displayName": "Alpha Aces",
                                   "shortDisplayName": "Alpha",
                                   "conferenceId": 1}},
                               {"homeAway": "away", "team": {
                                   "displayName": "Gamma College",
                                   "shortDisplayName": "Gamma",
                                   "conferenceId": None}}]}]},
        # Already played: dropped.
        {"id": "3", "date": "2026-11-11T19:00Z",
         "competitions": [{"neutralSite": False,
                           "status": {"type": {"state": "post"}},
                           "competitors": [
                               {"homeAway": "home", "team": {
                                   "displayName": "Alpha Aces",
                                   "shortDisplayName": "Alpha",
                                   "conferenceId": 1}},
                               {"homeAway": "away", "team": {
                                   "displayName": "Beta Bears",
                                   "shortDisplayName": "Beta",
                                   "conferenceId": 2}}]}]},
        # Neutral site, no market line yet.
        {"id": "4", "date": "2026-11-11T20:00Z",
         "competitions": [{"neutralSite": True,
                           "status": {"type": {"state": "pre"}},
                           "competitors": [
                               {"homeAway": "home", "team": {
                                   "displayName": "Beta Bears",
                                   "shortDisplayName": "Beta",
                                   "conferenceId": 2}},
                               {"homeAway": "away", "team": {
                                   "displayName": "Alpha Aces",
                                   "shortDisplayName": "Alpha",
                                   "conferenceId": 1}}]}]},
    ]}
    games = parse_upcoming(payload, "20261111")
    assert [g["event_id"] for g in games] == ["1", "4"]
    assert games[0]["market_spread"] == -6.5
    assert games[0]["market_total"] == 148.5
    assert games[0]["neutral_site"] is False
    assert games[1]["market_spread"] is None
    assert games[1]["market_total"] is None
    assert games[1]["neutral_site"] is True


def test_market_spread_missing_is_none():
    assert market_spread({}, {}) is None
    assert market_spread({"odds": [{"details": "ALPHA -6.5"}]}, {}) is None


def test_predict_all_edge_is_model_minus_implied_market():
    ratings, lo, lt = _ratings()
    games = [_game()]
    games[0]["date"] = "20261111"
    games[0]["market_spread"] = -6.5
    rows = predict_all(ratings, lo, lt, games)
    assert len(rows) == 1
    r = rows[0]
    assert r["margin"] > 0
    assert 0.0 < r["home_win_prob"] < 1.0
    # Market -6.5 means the home team is favored by 6.5, so the
    # implied home margin is +6.5 and the edge is margin - 6.5.
    assert r["edge"] == r["margin"] + r["market_spread"]
    assert r["edge"] == r["margin"] - 6.5
    assert r["spread"].startswith("Alpha -")
    assert abs(r["total"] - (r["home_pts"] + r["away_pts"])) < 1e-9
    assert abs((r["home_pts"] - r["away_pts"]) - r["margin"]) < 1e-9
    assert r["expected_poss"] == 68.0
    assert r["market_total"] is None


def test_predict_score_gap_is_margin_and_sum_is_total():
    ratings, lo, lt = _ratings()
    home_pts, away_pts, poss = predict_score(
        ratings, lo, lt, _game())
    margin = predict_margin(ratings, lo, lt, _game())
    assert poss == 68.0  # mean of AdjT 70 and 66
    assert abs((home_pts - away_pts) - margin) < 1e-9
    # Per 100: home 120+110-107+2.665 = 125.665, away
    # 100+95-107-2.665 = 85.335, times 68/100.
    assert abs(home_pts - 125.665 * 0.68) < 1e-9
    assert abs(away_pts - 85.335 * 0.68) < 1e-9


def test_predict_score_home_court_cancels_from_total():
    ratings, lo, lt = _ratings()
    h_home, a_home, _ = predict_score(ratings, lo, lt, _game())
    h_neu, a_neu, _ = predict_score(
        ratings, lo, lt, _game(neutral=True))
    assert abs((h_home + a_home) - (h_neu + a_neu)) < 1e-9
    assert h_home > h_neu and a_home < a_neu


def test_predict_score_unknown_team_is_league_average():
    ratings, lo, lt = _ratings()
    home_pts, away_pts, poss = predict_score(
        ratings, lo, lt,
        _game(home="Unknown Utes", away="Beta Bears"))
    # Unknown team: AdjO = AdjD = league 107, AdjT = league
    # 68, so poss is mean(68, 66) = 67.
    assert poss == 67.0
    assert home_pts > away_pts


def test_market_total_missing_is_none():
    assert market_total({}, {}) is None
    assert market_total({"odds": [{"spread": -6.5}]}, {}) is None
    assert market_total(
        {"odds": [{"overUnder": 151.5}]}, {}) == 151.5


def test_load_ratings_refuses_unconverged():
    import predict
    real_solve = predict.solve

    def fake_solve(*args, **kwargs):
        return {}, 0.0, 0.0, {"converged": False, "iterations": 500,
                              "max_change": 0.5, "n_games": 0,
                              "n_teams": 0}

    predict.solve = fake_solve
    try:
        try:
            predict.load_ratings()
        except RuntimeError as e:
            assert "did not converge" in str(e)
        else:
            raise AssertionError(
                "load_ratings should have raised on "
                "an unconverged solve")
    finally:
        predict.solve = real_solve


def _snap_rows(market=-6.5, total=148.5,
               captured="2026-12-18T12:30:00+00:00"):
    """One synthetic prediction row, game Dec 18 evening CT."""
    ratings, lo, lt = _ratings()
    game = _game()
    game.update({"date": "20261218",
                 "tipoff": "2026-12-19T00:00Z",
                 "market_spread": market,
                 "market_total": total,
                 "market_captured_at": captured})
    return predict_all(ratings, lo, lt, [game])


def _read_rows(path):
    import csv as _csv
    with open(path, newline="") as f:
        return list(_csv.DictReader(f))


def test_snapshot_append_preserves_prior_and_first_seen():
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    out = tmp / "predictions_2026_12_18.csv"
    morning = _snap_rows()
    assert write_predictions(
        morning, out,
        snapshot_at="2026-12-18T12:30:00+00:00") is True
    before_text = out.read_text()
    before = _read_rows(out)
    assert len(before) == 1
    # Prediction values survive the CSV round trip exactly,
    # and the row carries the snapshot and model stamps.
    for field in ("margin", "home_win_prob", "total", "edge"):
        assert float(before[0][field]) == morning[0][field]
    assert before[0]["snapshot_at"] == "2026-12-18T12:30:00+00:00"
    assert before[0]["model_version"] == MODEL_VERSION
    assert before[0]["first_seen_market_spread"] == "-6.5"
    assert before[0]["first_seen_market_total"] == "148.5"
    assert before[0]["first_seen_at"] == "2026-12-18T12:30:00+00:00"
    # Noon: the line moved. A new snapshot appends, the
    # morning row is preserved byte for byte, and first-seen
    # still points at the morning line.
    noon = _snap_rows(market=-7.5, total=150.5,
                      captured="2026-12-18T18:00:00+00:00")
    assert write_predictions(
        noon, out,
        snapshot_at="2026-12-18T18:00:00+00:00") is True
    assert out.read_text().startswith(before_text)
    rows = _read_rows(out)
    assert len(rows) == 2
    assert rows[0] == before[0]
    assert rows[1]["market_spread"] == "-7.5"
    assert rows[1]["first_seen_market_spread"] == "-6.5"
    assert rows[1]["first_seen_market_total"] == "148.5"
    assert rows[1]["first_seen_at"] == "2026-12-18T12:30:00+00:00"
    # The model did not move, only the market did.
    assert rows[1]["margin"] == rows[0]["margin"]
    assert rows[1]["home_win_prob"] == rows[0]["home_win_prob"]


def test_snapshot_identical_rerun_noops():
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    out = tmp / "predictions_2026_12_18.csv"
    assert write_predictions(
        _snap_rows(), out,
        snapshot_at="2026-12-18T12:30:00+00:00") is True
    before = out.read_bytes()
    # Same substance, fresher timestamps and coverage only:
    # the file must stay byte-identical so the market
    # workflow hash check still no-ops.
    rerun = _snap_rows(captured="2026-12-18T18:00:00+00:00")
    rerun[0]["market_coverage"] = 0.5
    assert write_predictions(
        rerun, out,
        snapshot_at="2026-12-18T18:00:00+00:00") is False
    assert out.read_bytes() == before


def test_first_seen_carries_across_daily_files():
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    day1 = tmp / "predictions_2026_12_17.csv"
    day2 = tmp / "predictions_2026_12_18.csv"
    # Dec 17 file sees the Dec 18 game with no line yet.
    assert write_predictions(
        _snap_rows(market=None, total=None, captured=""), day1,
        snapshot_at="2026-12-17T12:30:00+00:00") is True
    row = _read_rows(day1)[0]
    assert row["first_seen_market_spread"] == ""
    assert row["first_seen_at"] == ""
    # Dec 18 morning: line is out. First seen is now, not
    # the Dec 17 no-line snapshot.
    assert write_predictions(
        _snap_rows(market=-5.0, total=140.0), day2,
        snapshot_at="2026-12-18T12:30:00+00:00") is True
    row = _read_rows(day2)[0]
    assert row["first_seen_market_spread"] == "-5.0"
    assert row["first_seen_at"] == "2026-12-18T12:30:00+00:00"
    # Dec 18 noon append: first-seen carries from the
    # morning snapshot in the same file.
    assert write_predictions(
        _snap_rows(market=-7.0, total=144.0,
                   captured="2026-12-18T18:00:00+00:00"), day2,
        snapshot_at="2026-12-18T18:00:00+00:00") is True
    row = _read_rows(day2)[1]
    assert row["first_seen_market_spread"] == "-5.0"
    assert row["first_seen_market_total"] == "140.0"
    # A fresh Dec 19 file for the same game (still pre-tip
    # in this fixture) inherits first-seen from the prior
    # daily files, not from its own fresher line.
    day3 = tmp / "predictions_2026_12_19.csv"
    assert write_predictions(
        _snap_rows(market=-8.0, total=146.0,
                   captured="2026-12-18T23:30:00+00:00"), day3,
        snapshot_at="2026-12-18T23:30:00+00:00") is True
    row = _read_rows(day3)[0]
    assert row["first_seen_market_spread"] == "-5.0"
    assert row["first_seen_at"] == "2026-12-18T12:30:00+00:00"


def test_snapshot_legacy_file_still_works():
    import csv as _csv
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    out = tmp / "predictions_2026_12_18.csv"
    # Legacy format: no total columns, no snapshot columns.
    legacy_fields = [
        "date", "tipoff", "home", "away", "home_short",
        "away_short", "neutral_site", "margin", "spread",
        "home_win_prob", "market_spread", "edge",
        "market_captured_at", "market_coverage",
        "edge_available", "trap", "trap_score", "trap_flags",
        "trap_reasons", "trap_favorite"]
    legacy = {k: _snap_rows()[0].get(k, "") for k in legacy_fields}
    with open(out, "w", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=legacy_fields)
        w.writeheader()
        w.writerow(legacy)
    # First stamped run appends a snapshot. Legacy values are
    # preserved exactly, new columns backfill blank with
    # model_version unknown, history is not rewritten.
    assert write_predictions(
        _snap_rows(market=-7.5, total=150.5,
                   captured="2026-12-18T18:00:00+00:00"), out,
        snapshot_at="2026-12-18T18:00:00+00:00") is True
    rows = _read_rows(out)
    assert len(rows) == 2
    for k in legacy_fields:
        assert rows[0][k] == str(legacy[k]), k
    assert rows[0]["snapshot_at"] == ""
    assert rows[0]["model_version"] == "unknown"
    assert rows[0]["first_seen_market_spread"] == ""
    assert rows[1]["model_version"] == MODEL_VERSION
    # First-seen derives from the legacy row's line and its
    # capture stamp, even though the legacy row itself keeps
    # blank first-seen columns.
    assert rows[1]["first_seen_market_spread"] == "-6.5"
    assert rows[1]["first_seen_at"] == "2026-12-18T12:30:00+00:00"
    assert list(rows[0].keys()) == PREDICTION_FIELDS


def test_latest_snapshot_rows_dedupes_consumers():
    rows = [
        {"date": "20261218", "home": "A", "away": "B",
         "snapshot_at": "", "market_spread": "-5.0"},
        {"date": "20261218", "home": "A", "away": "B",
         "snapshot_at": "2026-12-18T12:30:00+00:00",
         "market_spread": "-6.5"},
        {"date": "20261218", "home": "C", "away": "D",
         "snapshot_at": "2026-12-18T12:30:00+00:00",
         "market_spread": "-2.0"},
        {"date": "20261218", "home": "A", "away": "B",
         "snapshot_at": "2026-12-18T18:00:00+00:00",
         "market_spread": "-7.5"},
    ]
    latest = latest_snapshot_rows(rows)
    assert [(r["home"], r["market_spread"]) for r in latest] == [
        ("C", "-2.0"), ("A", "-7.5")]
    # The validator's independent copy must agree.
    import validate_predictions as vp
    assert vp.latest_snapshot_rows(rows) == latest
    # Legacy-only rows pass through one per game.
    legacy = [dict(r, snapshot_at="") for r in rows[:1]]
    assert latest_snapshot_rows(legacy) == legacy


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for t in tests:
        t()
        print(f"{t.__name__} passed")
    print("all predict tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
