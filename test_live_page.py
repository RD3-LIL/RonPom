"""Tests for live_page.py: payload, matching, plain words.

Synthetic rows only, no data files read. Run:
    python3 test_live_page.py
"""
import live_page as lp


def row(date="20261218", home="Nevada Wolf Pack",
        away="Colorado State Rams", margin="5.0",
        snapshot="2026-12-18T18:00:00+00:00", **kw):
    r = {"date": date, "tipoff": "2026-12-18T21:30Z",
         "home": home, "away": away, "home_short": "Nevada",
         "away_short": "Colorado St", "neutral_site": "True",
         "margin": margin, "total": "153.8",
         "home_pts": "79.4", "away_pts": "74.4",
         "market_spread": "-4.5", "market_total": "148.5",
         "snapshot_at": snapshot}
    r.update(kw)
    return r


def test_payload_latest_snapshot_wins():
    games = lp.payload_from_rows([
        row(margin="4.0", snapshot="2026-12-18T12:00:00+00:00"),
        row(margin="5.0", snapshot="2026-12-18T18:00:00+00:00"),
        row(home="Illinois Fighting Illini", away="Duke Blue Devils",
            home_short="Illinois", away_short="Duke", margin="-2.5",
            market_spread="3.5"),
    ])
    assert len(games) == 2, games
    nevada = [g for g in games if g["home"].startswith("Nevada")][0]
    assert nevada["margin"] == 5.0
    assert nevada["market_spread"] == -4.5
    assert nevada["neutral"] is True
    illinois = [g for g in games if g["home"].startswith("Illinois")][0]
    assert illinois["margin"] == -2.5


def test_payload_missing_numbers_become_none():
    games = lp.payload_from_rows([
        row(market_spread="", market_total="", total="")])
    assert games[0]["market_spread"] is None
    assert games[0]["market_total"] is None
    assert games[0]["total"] is None


def test_match_exact_and_swapped():
    games = lp.payload_from_rows([row()])
    hit = lp.match_prediction(games, "Nevada Wolf Pack",
                              "Colorado State Rams", "20261218")
    assert hit is not None and hit[1] is False
    # Neutral-site listing flipped: ESPN calls Colorado State home.
    hit = lp.match_prediction(games, "Colorado State Rams",
                              "Nevada Wolf Pack", "20261218")
    assert hit is not None and hit[1] is True
    # Non-D1 opponent: no prediction, score only.
    assert lp.match_prediction(games, "Youngstown State Penguins",
                               "Penn State Shenango Nittany Lions",
                               "20261218") is None


def test_match_prefers_same_date():
    games = lp.payload_from_rows([
        row(date="20261218", margin="5.0"),
        row(date="20261220", margin="7.0",
            snapshot="2026-12-18T19:00:00+00:00"),
    ])
    hit = lp.match_prediction(games, "Nevada Wolf Pack",
                              "Colorado State Rams", "20261220")
    assert hit[0]["margin"] == 7.0


def test_plain_words():
    assert lp.plain_spread("Nevada", "Colorado St", 5.04) == \
        "Nevada by 5.0"
    assert lp.plain_spread("Nevada", "Colorado St", -3.26) == \
        "Colorado St by 3.3"
    assert lp.plain_spread("Nevada", "Colorado St", 0.01) == "Pick'em"
    assert lp.plain_spread("Nevada", "Colorado St", None) == ""
    # Market line: home favorite is negative in the file.
    assert lp.plain_line("Nevada", "Colorado St", -4.5) == \
        "Nevada by 4.5"
    assert lp.plain_line("Nevada", "Colorado St", 4.5) == \
        "Colorado St by 4.5"
    assert lp.plain_line("Nevada", "Colorado St", 0) == "Pick'em"


def test_cover_text():
    # Model likes Nevada (home) by 5, line Nevada by 4.5.
    assert lp.cover_text(5.0, -4.5, 40, 32) == \
        "Our pick is covering by 3.5 right now"
    assert lp.cover_text(5.0, -4.5, 40, 38) == \
        "Our pick is 2.5 points short of covering right now"
    assert lp.cover_text(5.0, -4.0, 40, 36) == \
        "Our pick is exactly on the line right now"
    assert lp.cover_text(5.0, -4.5, 80, 72, final=True) == \
        "Our pick covered by 3.5"
    assert lp.cover_text(5.0, -4.5, 80, 78, final=True) == \
        "Our pick missed covering by 2.5"
    # Model likes the away team: margin negative, line home by 4.5
    # means our pick gets 4.5, down 2 is still covering by 2.5.
    assert lp.cover_text(-1.0, -4.5, 40, 38) == \
        "Our pick is covering by 2.5 right now"
    assert lp.cover_text(5.0, None, 40, 32) == ""


def test_live_projection_halftime_example():
    # The example Ron approved: pregame Nevada by 5.0, total
    # 153.8, halftime Nevada up 40-35 projects Nevada by 7.5,
    # total 151.9, final about Colorado St 72, Nevada 80.
    p = lp.live_projection(5.0, 153.8, 40, 35, 1, "0:00",
                           "STATUS_HALFTIME")
    assert p["fraction_remaining"] == 0.5
    assert abs(p["projected_margin"] - 7.5) < 1e-9
    assert abs(p["projected_total"] - 151.9) < 1e-9
    assert round(p["projected_home"]) == 80
    assert round(p["projected_away"]) == 72
    assert lp.plain_spread("Nevada", "Colorado St",
                           p["projected_margin"]) == "Nevada by 7.5"
    assert lp.projected_cover_text(
        p["projected_margin"], 5.0, -4.5) == \
        "Projected to cover the pregame line by 3.0"
    assert lp.projected_total_text(p["projected_total"], 148.5) == \
        "Projected total is 3.4 over the pregame total"


def test_live_projection_late_and_ot():
    # 2:00 left in the second half is 120/2400 = 5% of the game.
    p = lp.live_projection(5.0, 150.0, 70, 66, 2, "2:00")
    assert abs(p["fraction_remaining"] - 0.05) < 1e-9
    assert abs(p["projected_margin"] - 4.25) < 1e-9
    assert abs(p["projected_total"] - 143.5) < 1e-9
    assert lp.projected_cover_text(
        p["projected_margin"], 5.0, -4.5) == \
        "Projected short of the pregame line by 0.2"
    # Full OT still to play adds 5/40 of the pregame expectation.
    p = lp.live_projection(5.0, 160.0, 80, 80, 3, "5:00")
    assert abs(p["fraction_remaining"] - 0.125) < 1e-9
    assert abs(p["projected_margin"] - 0.625) < 1e-9
    assert abs(p["projected_total"] - 180.0) < 1e-9
    # First half clock: 10:00 left in the first is 75% remaining.
    assert lp.fraction_remaining(1, "10:00") == 0.75
    assert lp.parse_clock_seconds("45.6") == 45.6
    assert lp.parse_clock_seconds("0:45.6") == 45.6


def test_live_projection_swapped_and_missing():
    # Swapped neutral-site listing: ESPN home is Colorado State,
    # so the caller flips the pregame margin to -5.0 and the
    # current margin is Colorado State's. Halftime Colorado
    # State 35, Nevada 40 still projects Nevada by 7.5.
    p = lp.live_projection(-5.0, 153.8, 35, 40, 1, "0:00",
                           "STATUS_HALFTIME")
    assert abs(p["projected_margin"] - (-7.5)) < 1e-9
    assert lp.plain_spread("Colorado St", "Nevada",
                           p["projected_margin"]) == "Nevada by 7.5"
    assert round(p["projected_home"]) == 72
    assert round(p["projected_away"]) == 80
    # Missing or bad clock, upcoming, and final: no recalc.
    assert lp.live_projection(5.0, 150.0, 40, 35, 2, "") is None
    assert lp.live_projection(5.0, 150.0, 40, 35, 2, None) is None
    assert lp.live_projection(5.0, 150.0, 0, 0, 0, "0:00",
                              state="pre") is None
    assert lp.live_projection(5.0, 150.0, 80, 72, 2, "0:00",
                              state="post") is None
    assert lp.fraction_remaining(2, "25:00") is None
    assert lp.fraction_remaining(3, "7:00") is None


def test_find_matchup_row():
    rows = [
        {"search": "Colorado State Rams Nevada Wolf Pack "
                   "Colorado St Nevada", "tip": "Fri 03:30 PM"},
        {"search": "Nevada Wolf Pack Colorado State Rams "
                   "Nevada Colorado St", "tip": "Sun 07:30 PM"},
        {"search": "Missouri Tigers Indiana Hoosiers "
                   "Missouri Indiana", "tip": "Fri 04:30 PM"},
    ]
    # Exact orientation and swapped orientation find the same row.
    assert lp.find_matchup_row(
        rows, "Colorado State Rams", "Nevada Wolf Pack",
        "Fri 03:30 PM") == 0
    assert lp.find_matchup_row(
        rows, "Nevada Wolf Pack", "Colorado State Rams",
        "Fri 03:30 PM") == 0
    # Same teams, different date: tip text picks the right row.
    assert lp.find_matchup_row(
        rows, "Colorado State Rams", "Nevada Wolf Pack",
        "Sun 07:30 PM") == 1
    # Ambiguous with no tip match: no guessed panel.
    assert lp.find_matchup_row(
        rows, "Colorado State Rams", "Nevada Wolf Pack",
        "Sat 01:00 PM") is None
    # Non-matching game fails gracefully.
    assert lp.find_matchup_row(
        rows, "Youngstown State Penguins",
        "Penn State Shenango Nittany Lions",
        "Fri 03:30 PM") is None


def test_section_html_markers():
    games = lp.payload_from_rows([row()])
    doc = lp.live_section_html(games)
    assert "LIVE_EMBEDDED" in doc
    assert "mens-college-basketball/scoreboard" in doc
    assert "30000" in doc and "30 seconds" in doc
    assert "data-live-filter" in doc
    assert "Live model:" in doc
    assert "liveProjection" in doc
    assert "projected final" in doc
    assert "Matchup details" in doc
    assert "data-matchup-toggle" in doc
    assert "extractMatchupDetail" in doc
    assert "grade" not in doc.lower()
    assert "confidence" not in doc.lower()


if __name__ == "__main__":
    test_payload_latest_snapshot_wins()
    test_payload_missing_numbers_become_none()
    test_match_exact_and_swapped()
    test_match_prefers_same_date()
    test_plain_words()
    test_cover_text()
    test_live_projection_halftime_example()
    test_live_projection_late_and_ot()
    test_live_projection_swapped_and_missing()
    test_find_matchup_row()
    test_section_html_markers()
    print("test_live_page: all tests passed")
