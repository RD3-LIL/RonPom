"""Tests for score_predictions.py. No network, synthetic only.

Run as: python3 test_score_predictions.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score_predictions import (  # noqa: E402
    _edge_significance, _version_for_date, calibration_table,
    report_text, score_row, summarize)


def _pred(home="Alpha Aces", away="Beta Bears", margin=6.0,
          prob=0.7, market=-5.0, trap="False"):
    return {"date": "20261111", "tipoff": "", "home": home,
            "away": away, "home_short": "Alpha",
            "away_short": "Beta", "neutral_site": "False",
            "margin": str(margin), "spread": "Alpha -6.0",
            "home_win_prob": str(prob),
            "market_spread": "" if market is None else str(market),
            "edge": "" if market is None else str(margin + market),
            "trap": trap, "trap_score": "0", "trap_flags": "",
            "trap_favorite": home if margin > 0 else away}


def _game(hs=80, aws=70):
    return {"home_score": hs, "away_score": aws}


def test_score_row_win_and_cover():
    r = score_row(_pred(), "predictions_2026_11_11.csv",
                  "20261111", _game(80, 70))
    assert r["actual_home_margin"] == 10
    assert r["home_won"] == 1
    assert r["correct_pick"] == 1
    assert float(r["model_abs_err"]) == 4.0
    # Market implied 5, actual 10, edge +1, actual on model side.
    assert r["edge_cover"] == 1


def test_score_row_loss_and_brier():
    r = score_row(_pred(prob=0.7), "predictions_2026_11_11.csv",
                  "20261111", _game(60, 70))
    assert r["home_won"] == 0
    assert r["correct_pick"] == 0
    assert abs(float(r["brier"]) - 0.49) < 1e-6


def test_score_row_no_market_is_blank():
    r = score_row(_pred(market=None), "predictions_2026_11_11.csv",
                  "20261111", _game(80, 70))
    assert r["market_abs_err"] == ""
    assert r["edge_cover"] == ""
    assert r["effective_cover"] == ""


def test_score_row_close_backfill():
    # No morning line, but the game has a pickcenter close
    # spread of -5. Model margin 6, actual 10, close implied 5,
    # so the close pick covers.
    g = _game(80, 70)
    g["spread"] = -5.0
    r = score_row(_pred(market=None), "predictions_2026_11_11.csv",
                  "20261111", g)
    assert r["market_spread"] == ""
    assert r["edge_cover"] == ""
    assert r["close_spread"] == -5.0
    assert r["close_cover"] == 1
    assert r["effective_cover"] == 1
    assert r["effective_source"] == "close"
    # Morning line wins when we have one, close is ignored
    # for the effective record.
    r2 = score_row(_pred(), "predictions_2026_11_11.csv",
                   "20261111", g)
    assert r2["effective_cover"] == 1
    assert r2["effective_source"] == "morning"


def test_score_row_trap_dog():
    p = _pred(margin=20.0, prob=0.95, market=-30.0, trap="True")
    p["trap_favorite"] = "Alpha Aces"
    r = score_row(p, "predictions_2026_11_12.csv",
                  "20261112", _game(80, 70))
    # Favorite won by 10, market wanted 30, dog covers, dog loses.
    assert r["trap_dog_covers"] == 1
    assert r["trap_dog_wins"] == 0


def test_summarize_counts():
    rows = [
        score_row(_pred(), "f.csv", "20261111", _game(80, 70)),
        score_row(_pred(), "f.csv", "20261111", _game(60, 70)),
    ]
    s = summarize(rows)
    assert s["n"] == 2
    assert s["accuracy"] == 0.5
    assert s["n_market"] == 2


def test_version_for_date_cutovers():
    # Home court 4.69 -> 5.33 on Nov 23, 2026; temperature
    # T=1.5 (0.1526/0.1500 divided by 1.5) on Nov 29, 2026.
    assert _version_for_date("20261111") == (4.69, 0.1526, 0.1500)
    assert _version_for_date("20261122") == (4.69, 0.1526, 0.1500)
    assert _version_for_date("20261123") == (5.33, 0.1526, 0.1500)
    assert _version_for_date("20261128") == (5.33, 0.1526, 0.1500)
    assert _version_for_date("20261129") == (5.33, 0.1526 / 1.5,
                                             0.1500 / 1.5)
    assert _version_for_date("20261202") == (5.33, 0.1526 / 1.5,
                                             0.1500 / 1.5)


def test_score_row_carries_version_and_capture_time():
    p = _pred(margin=6.0, prob=0.7, market=-5.0)
    p["market_captured_at"] = "2026-11-29T12:02:00+00:00"
    r = score_row(p, "predictions_2026_11_29.csv",
                  "20261129", _game(80, 70))
    assert r["home_court"] == 5.33
    assert r["logistic_a"] == 0.1526 / 1.5
    assert r["logistic_b"] == 0.1500 / 1.5
    assert r["market_captured_at"] == "2026-11-29T12:02:00+00:00"
    assert r["market_source"] == "ESPN scoreboard odds"
    # A pre-change forecast carries the old constants.
    r2 = score_row(_pred(), "predictions_2026_11_11.csv",
                   "20261111", _game(80, 70))
    assert r2["home_court"] == 4.69
    assert r2["logistic_a"] == 0.1526
    assert r2["logistic_b"] == 0.1500
    assert r2["market_captured_at"] == ""
    assert r2["market_source"] == "ESPN scoreboard odds"
    # No line at all: no source, no capture time.
    r3 = score_row(_pred(market=None), "predictions_2026_11_11.csv",
                   "20261111", _game(80, 70))
    assert r3["market_captured_at"] == ""
    assert r3["market_source"] == ""


def test_calibration_table_splits_by_version():
    rows = []
    for pred_date, prob, won in (
            ("20261111", 0.65, 1), ("20261111", 0.75, 0),
            ("20261129", 0.65, 1), ("20261129", 0.75, 1)):
        rows.append({"prediction_date": pred_date,
                     "home_win_prob": str(prob), "home_won": won,
                     "logistic_a": "", "logistic_b": ""})
    table = calibration_table(rows)
    versions = {c["version"] for c in table}
    assert versions == {"pre-T1.5 (a=0.153, b=0.150)",
                        "T=1.5 (a=0.102, b=0.100)"}
    pre = [c for c in table
           if c["version"].startswith("pre-T1.5")
           and c["bucket_lo"] == 70][0]
    assert pre["n"] == 1 and pre["actual"] == 0.0
    post = [c for c in table
            if c["version"].startswith("T=1.5")
            and c["bucket_lo"] == 70][0]
    assert post["n"] == 1 and post["actual"] == 1.0


def _summary_for_trap(n_trap_scored, cover_rate):
    # Hand-built summary: report_text only needs these keys.
    return {
        "n": 100, "accuracy": 0.7, "brier": 0.2, "logloss": 0.6,
        "model_mae": 10.0, "model_mae_market_subset": 10.0,
        "market_mae": 9.0, "n_market": 50,
        "edge_cover": {t: {"n": 50, "rate": 0.5,
                           "sig": {"z": 0.0, "p_one_sided": 0.5,
                                   "ci_low": 0.4, "ci_high": 0.6,
                                   "significant": False},
                           "full_season": {"n": 3000, "rate": 0.5}}
                     for t in (2.0, 3.0, 5.0)},
        "n_trap": n_trap_scored,
        "trap_dog_cover": cover_rate,
        "trap_dog_win": 0.0,
        "n_trap_scored": n_trap_scored,
        "trap_dog_cover_sig": _edge_significance(
            cover_rate, n_trap_scored),
    }


def test_report_text_suppresses_trap_headline_below_10():
    # 6/8 must never render as a "75.0%" headline: count and
    # CI only, until 10 scored trap games.
    text = report_text(_summary_for_trap(8, 0.75), 0)
    assert "75.0%" not in text
    assert "covered 6 of 8" in text
    assert "won 0 of 8" in text
    assert "95% CI 45%-100%" in text
    assert "No cover rate is quoted as a headline" in text


def test_report_text_shows_trap_rate_at_10():
    text = report_text(_summary_for_trap(10, 0.7), 0)
    assert "Underdog cover 70.0%" in text


def test_dedup_one_row_per_game():
    # End to end: the same game predicted in two dated files
    # scores once, from the latest forecast before tipoff.
    import csv as _csv
    import json as _json
    import score_predictions as sp
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    data.mkdir()
    games = [{"date": "20261112", "home": "Alpha Aces",
              "away": "Beta Bears", "home_score": 80,
              "away_score": 70}]
    (data / "games_2026_27.json").write_text(_json.dumps(games))
    fields = ["date", "tipoff", "home", "away", "home_short",
              "away_short", "neutral_site", "margin", "spread",
              "home_win_prob", "market_spread", "edge",
              "market_captured_at", "trap", "trap_score",
              "trap_flags", "trap_favorite"]
    old_pred = _pred(margin=6.0, prob=0.7, market=-5.0)
    old_pred["date"] = "20261112"
    old_pred["market_captured_at"] = ""
    new_pred = _pred(margin=8.0, prob=0.75, market=-6.0)
    new_pred["date"] = "20261112"
    new_pred["market_captured_at"] = "2026-11-12T12:00:00+00:00"
    for fname, pred in (("predictions_2026_11_11.csv", old_pred),
                        ("predictions_2026_11_12.csv", new_pred)):
        with open(data / fname, "w", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerow(pred)
    old_data, old_games, old_here = sp.DATA, sp.GAMES_FILE, sp.HERE
    old_argv = sys.argv
    sp.DATA, sp.GAMES_FILE, sp.HERE = data, data / "games_2026_27.json", tmp
    sys.argv = ["score_predictions.py", "--out",
                str(tmp / "scores.csv"), "--report",
                str(tmp / "scorecard.md")]
    try:
        assert sp.main() == 0
    finally:
        sp.DATA, sp.GAMES_FILE, sp.HERE = old_data, old_games, old_here
        sys.argv = old_argv
    with open(tmp / "scores.csv", newline="") as f:
        scored = list(_csv.DictReader(f))
    assert len(scored) == 1
    row = scored[0]
    assert row["prediction_file"] == "predictions_2026_11_12.csv"
    assert row["margin"] == "8.0"
    assert row["home_court"] == "4.69"  # Nov 12, before the Nov 23 change
    assert row["market_captured_at"] == "2026-11-12T12:00:00+00:00"
    assert row["market_source"] == "ESPN scoreboard odds"
    assert (tmp / "comparisons" / "live_calibration.json").exists()
    assert "Scored 1 live games" in (tmp / "scorecard.md").read_text()


def test_score_picks_latest_pre_tip_snapshot():
    # Dec 17, 2026 snapshots: one file holds the morning,
    # noon, and a post-tipoff snapshot of the same game.
    # Scoring keeps the noon (latest pre-tipoff) forecast,
    # excludes the post-tipoff snapshot, and carries the
    # snapshot stamp, model version, and first-seen lines.
    import csv as _csv
    import json as _json
    import score_predictions as sp
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    data.mkdir()
    games = [{"date": "20261218", "home": "Alpha Aces",
              "away": "Beta Bears", "home_score": 80,
              "away_score": 70}]
    (data / "games_2026_27.json").write_text(_json.dumps(games))
    fields = ["date", "tipoff", "home", "away", "home_short",
              "away_short", "neutral_site", "margin", "spread",
              "home_win_prob", "market_spread", "edge",
              "market_captured_at", "trap", "trap_score",
              "trap_flags", "trap_favorite", "snapshot_at",
              "model_version", "first_seen_market_spread",
              "first_seen_market_total", "first_seen_at",
              "total", "market_total"]
    snaps = []
    for margin, market, snap in (
            (6.0, -5.0, "2026-12-18T12:30:00+00:00"),
            (6.5, -6.0, "2026-12-18T18:00:00+00:00"),
            (99.0, -20.0, "2026-12-19T01:00:00+00:00")):
        p = _pred(margin=margin, prob=0.7, market=market)
        p.update({"date": "20261218",
                  "tipoff": "2026-12-19T00:00Z",
                  "market_captured_at": snap,
                  "snapshot_at": snap,
                  "model_version": "test-model-v1",
                  "first_seen_market_spread": "-5.0",
                  "first_seen_market_total": "140.0",
                  "first_seen_at": "2026-12-18T12:30:00+00:00",
                  "total": "145.0", "market_total": "142.5"})
        snaps.append(p)
    with open(data / "predictions_2026_12_18.csv", "w",
              newline="") as f:
        w = _csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(snaps)
    old_data, old_games, old_here = sp.DATA, sp.GAMES_FILE, sp.HERE
    old_argv = sys.argv
    sp.DATA, sp.GAMES_FILE, sp.HERE = data, data / "games_2026_27.json", tmp
    sys.argv = ["score_predictions.py", "--out",
                str(tmp / "scores.csv"), "--report",
                str(tmp / "scorecard.md")]
    try:
        assert sp.main() == 0
    finally:
        sp.DATA, sp.GAMES_FILE, sp.HERE = old_data, old_games, old_here
        sys.argv = old_argv
    with open(tmp / "scores.csv", newline="") as f:
        scored = list(_csv.DictReader(f))
    assert len(scored) == 1
    row = scored[0]
    assert row["margin"] == "6.5"  # noon, not morning or post-tip
    assert row["market_spread"] == "-6.0"
    assert row["snapshot_at"] == "2026-12-18T18:00:00+00:00"
    assert row["model_version"] == "test-model-v1"
    assert row["first_seen_market_spread"] == "-5.0"
    assert row["first_seen_at"] == "2026-12-18T12:30:00+00:00"
    # The post-tip snapshot is normal history here, not an
    # exclusion, since the game scored pre-tipoff.
    assert "Excluded" not in (tmp / "scorecard.md").read_text()


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for t in tests:
        t()
        print(f"{t.__name__} passed")
    print("all score_predictions tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
