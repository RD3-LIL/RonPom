"""Tests for DraftKings splits wiring (Dec 29, 2026).

Synthetic DK payloads only, no network. Covers the adapter
shape, flipped orientation, missing markets, freshest-source
selection, and tracking source separation.

Run as: python3 test_dk_splits.py
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import build_page as bp
import track_signals as ts


def dk_game(home="Illinois Fighting Illini",
            away="Duke Blue Devils",
            commence="2026-12-30T00:00:00Z"):
    return {
        "event_id": 123, "dk_event_id": "dk123",
        "home_team": home, "away_team": away,
        "commence_time": commence,
        "markets": {
            "spread": [
                {"selection": "Illinois -4.5", "side": "home",
                 "point": -4.5, "price": -110,
                 "handle_pct": 78, "bets_pct": 58},
                {"selection": "Duke +4.5", "side": "away",
                 "point": 4.5, "price": -110,
                 "handle_pct": 22, "bets_pct": 42},
            ],
            "total": [
                {"selection": "Over 151.5", "side": "over",
                 "point": 151.5, "price": -105,
                 "handle_pct": 52, "bets_pct": 74},
                {"selection": "Under 151.5", "side": "under",
                 "point": 151.5, "price": -115,
                 "handle_pct": 48, "bets_pct": 26},
            ],
            "moneyline": [
                {"selection": "Illinois", "side": "home",
                 "point": None, "price": -180,
                 "handle_pct": 55, "bets_pct": 30},
                {"selection": "Duke", "side": "away",
                 "point": None, "price": 160,
                 "handle_pct": 45, "bets_pct": 70},
            ],
        },
    }


def test_adapter_shape():
    g = bp._dk_to_playbook_game(dk_game())
    assert g["source"] == "draftkings"
    assert g["homeTeamName"] == "Illinois Fighting Illini"
    assert g["date"] == "2026-12-30"
    assert g["lines"]["spread"] == {"home": -4.5, "away": 4.5}
    assert g["lines"]["total"] == 151.5
    assert g["lines"]["totalPrice"] == {"over": -105.0,
                                        "under": -115.0}
    assert g["lines"]["moneyline"] == {"home": -180.0,
                                       "away": 160.0}
    sp = g["splits"]["spread"]
    assert sp["bets"] == {"homePercent": 58.0,
                          "awayPercent": 42.0}
    assert sp["money"] == {"homePercent": 78.0,
                           "awayPercent": 22.0}
    tp = g["splits"]["total"]
    assert tp["bets"]["overPercent"] == 74.0
    assert tp["money"]["underPercent"] == 48.0
    ml = g["splits"]["moneyline"]
    assert ml["bets"]["homePercent"] == 30.0
    assert ml["money"]["homePercent"] == 55.0


def test_adapter_missing_market_and_side():
    g = dk_game()
    del g["markets"]["total"]
    g["markets"]["spread"] = [g["markets"]["spread"][0]]
    out = bp._dk_to_playbook_game(g)
    assert out["lines"]["total"] is None
    assert out["splits"]["total"]["bets"]["overPercent"] is None
    # Missing away side fills as complement of home.
    assert out["splits"]["spread"]["bets"]["awayPercent"] == 42.0
    assert out["lines"]["spread"]["away"] is None
    assert bp._dk_to_playbook_game(None) is None
    assert bp._dk_to_playbook_game({})["splits"]["spread"][
        "bets"]["homePercent"] is None
    assert bp._dk_games({}) == []
    assert bp._dk_games(None) == []


def test_flipped_orientation():
    # Book lists Duke as home; flip restores Illinois home.
    g = bp._dk_to_playbook_game(dk_game(
        home="Duke Blue Devils", away="Illinois Fighting Illini"))
    flipped = bp._betting_flip_playbook(g)
    assert flipped["homeTeamName"] == "Illinois Fighting Illini"
    assert flipped["lines"]["spread"]["home"] == 4.5
    assert flipped["splits"]["spread"]["bets"][
        "homePercent"] == 42.0
    assert flipped["splits"]["total"]["bets"][
        "overPercent"] == 74.0


def test_freshest_source_selection():
    assert bp._choose_splits_source(
        "2026-12-23T1201Z", "2026-12-28T2100Z") == "draftkings"
    assert bp._choose_splits_source(
        "2026-12-29T2330Z", "2026-12-29T2100Z") == "playbook"
    assert bp._choose_splits_source("", "2026-12-28T2100Z") \
        == "draftkings"
    assert bp._choose_splits_source("2026-12-23T1201Z", "") \
        == "playbook"
    assert bp._choose_splits_source("", "") == "playbook"


def _score_row():
    return {"game_date": "20261229", "home": "Illinois Fighting Illini",
            "away": "Duke Blue Devils", "tipoff": "2026-12-30T00:00:00Z",
            "home_score": "80", "away_score": "70",
            "actual_home_margin": "10",
            "close_spread": "-4.5", "market_spread": "-4.5",
            "effective_edge": "2.0", "model_total": "155"}


def test_tracking_source_separation():
    # Same game, both sources, graded separately. DK tip is
    # Dec 30 UTC for a Dec 29 game date: proximity match.
    dk_grabs = [("2026-12-29T23:30:00Z",
                 bp._dk_games({"games": [dk_game()]}))]
    pb_game = bp._dk_to_playbook_game(dk_game())
    pb_game["source"] = "playbook"
    pb_game["date"] = "2026-12-29"
    pb_grabs = [("2026-12-29T23:30:00Z", [pb_game])]
    dk_rows = ts._source_rows([_score_row()], dk_grabs,
                              "draftkings")
    pb_rows = ts._source_rows([_score_row()], pb_grabs,
                              "playbook")
    assert len(dk_rows) == 1 and len(pb_rows) == 1
    assert dk_rows[0]["source"] == "draftkings"
    assert pb_rows[0]["source"] == "playbook"
    assert dk_rows[0]["phase"] == "forward"
    # Sharp spread gap 78-58=20 toward Illinois, covered.
    assert dk_rows[0]["sharp_spread"] == 1
    assert dk_rows[0]["sharp_spread_agree"] == 1
    # Fade public total: 74% bets Over, actual 150 under
    # 151.5, fade wins.
    assert dk_rows[0]["fade_public_total"] == 1
    # No DK rows before first collection.
    early = dict(_score_row(), game_date="20261220")
    assert ts._source_rows([early], dk_grabs, "draftkings") == []
    # Grab after tip never grades.
    late = [("2026-12-30T01:00:00Z", dk_grabs[0][1])]
    assert ts._source_rows([_score_row()], late,
                           "draftkings") == []


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for t in tests:
        t()
        print(f"{t.__name__} passed")
    print("all dk splits tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
