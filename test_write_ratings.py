"""Tests for write_ratings.py. No network, synthetic season only.

Run as: python3 test_write_ratings.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import write_ratings  # noqa: E402

STATS = {"fga": 60, "orb": 10, "tov": 10, "fta": 20}


def _game(home, away, hs, aws, date="20261101"):
    return {"date": date, "event_id": 1, "home": home, "away": away,
            "home_score": hs, "away_score": aws,
            "home_stats": dict(STATS), "away_stats": dict(STATS)}


def _season_games():
    # Four teams, round-robin, varied margins so the nets differ.
    # One team is Illinois: run_season prints an Illinois line,
    # so the fixture must include it.
    teams = ["Illinois Fighting Illini", "Beta Bears", "Gamma Goats",
             "Delta Ducks"]
    scores = {(0, 1): (80, 70), (0, 2): (90, 60), (0, 3): (85, 75),
              (1, 2): (78, 72), (1, 3): (88, 66), (2, 3): (81, 79)}
    games = []
    for (i, j), (hs, aws) in scores.items():
        games.append(_game(teams[i], teams[j], hs, aws))
    return games


def _run_in_tmp(monkeypatch=True):
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    data.mkdir()
    (data / "games_2026_27.json").write_text(
        json.dumps(_season_games()))
    old_data = write_ratings.DATA
    old_priors = write_ratings.PRIOR_FILES
    write_ratings.DATA = data
    write_ratings.PRIOR_FILES = {}
    return tmp, data, old_data, old_priors


def _restore(old_data, old_priors):
    write_ratings.DATA = old_data
    write_ratings.PRIOR_FILES = old_priors


def test_cap20_ranks_are_one_based():
    # The Nov 23 bug: enumerate(..., 1) then rank i + 1 wrote
    # ranks 2-11 instead of 1-10. Both top-10 lists in
    # cap20_2026_27.json must be 1-based now.
    tmp, data, old_data, old_priors = _run_in_tmp()
    try:
        write_ratings.run_season("2026-27")
    finally:
        _restore(old_data, old_priors)
    cap = json.loads((data / "cap20_2026_27.json").read_text())
    assert [r["rank"] for r in cap["live_top10"]] == [1, 2, 3, 4]
    assert [r["rank"] for r in cap["cap20_top10"]] == [1, 2, 3, 4]
    # Rank 1 is the highest Net in each list.
    assert cap["live_top10"][0]["net"] == max(
        r["net"] for r in cap["live_top10"])
    assert cap["cap20_top10"][0]["net"] == max(
        r["net"] for r in cap["cap20_top10"])


def test_run_season_refuses_unconverged():
    tmp, data, old_data, old_priors = _run_in_tmp()
    real_solve = write_ratings.solve

    def fake_solve(*args, **kwargs):
        return {}, 0.0, 0.0, {"converged": False, "iterations": 500,
                              "max_change": 0.5, "n_games": 0,
                              "n_teams": 0}

    write_ratings.solve = fake_solve
    try:
        try:
            write_ratings.run_season("2026-27")
        except RuntimeError as e:
            assert "did not converge" in str(e)
        else:
            raise AssertionError(
                "run_season should have raised on an "
                "unconverged solve")
        assert not (data / "ratings_2026_27.csv").exists()
    finally:
        write_ratings.solve = real_solve
        _restore(old_data, old_priors)


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for t in tests:
        t()
        print(f"{t.__name__} passed")
    print("all write_ratings tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
