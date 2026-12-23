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
    # Pick is the edge side, not the model favorite (fixed
    # Dec 21, 2026 while adding the date strip: grading the
    # favorite showed Dec 19 as 43-40, the edge side 31-52,
    # next to the official 29-50 morning-line record). Model
    # home by 2.0 vs saved home by 4.5 picks away getting 4.5,
    # so home winning by 3 still covers our pick by 1.5.
    assert lp.cover_text(2.0, -4.5, 75, 72, final=True) == \
        "Our pick covered by 1.5"
    assert lp.projected_cover_cushion(3.0, 2.0, -4.5) == 1.5
    assert lp.final_spread_text(2.0, -4.5, 75, 72) == \
        "Spread: covered by 1.5"
    assert lp.grade_final(2.0, -4.5, 153.8, 148.5, 75, 72)[0] \
        == "W"
    # Model exactly on the line: no pick, nothing to judge.
    assert lp.cover_text(4.5, -4.5, 80, 72) == ""
    assert lp.projected_cover_cushion(7.5, 4.5, -4.5) is None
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
        "Spread: projected to cover the pregame line by 3.0"
    assert lp.projected_total_text(p["projected_total"], 153.8, 148.5) == \
        "Total: Over lean, projected 3.4 over the pregame total"


def test_live_projection_late_and_ot():
    # 2:00 left in the second half is 120/2400 = 5% of the game.
    p = lp.live_projection(5.0, 150.0, 70, 66, 2, "2:00")
    assert abs(p["fraction_remaining"] - 0.05) < 1e-9
    assert abs(p["projected_margin"] - 4.25) < 1e-9
    assert abs(p["projected_total"] - 143.5) < 1e-9
    assert lp.projected_cover_text(
        p["projected_margin"], 5.0, -4.5) == \
        "Spread: projected short of the pregame line by 0.2"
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


def test_pace_class():
    # Dec 18, 2026, Ron: card border follows the projected
    # cover, green on pace, red short, neutral otherwise.
    # Halftime example: projected Nevada by 7.5 against the
    # saved Nevada by 4.5 line is a 3.0 cushion, green.
    cushion = lp.projected_cover_cushion(7.5, 5.0, -4.5)
    assert abs(cushion - 3.0) < 1e-9
    assert lp.pace_class(cushion) == "pace-cover"
    # Ron's screenshot: projected Colorado St by 0.5 (margin
    # -0.5 for Nevada) is 5.0 short of the line, red.
    cushion = lp.projected_cover_cushion(-0.5, 5.0, -4.5)
    assert abs(cushion + 5.0) < 1e-9
    assert lp.pace_class(cushion) == "pace-short"
    # Away pick flips the sign the same way.
    assert lp.pace_class(
        lp.projected_cover_cushion(-7.5, -5.0, 4.5)) == "pace-cover"
    # Exact projected push is neutral, neither color.
    assert lp.projected_cover_cushion(4.5, 5.0, -4.5) == 0
    assert lp.pace_class(0) == ""
    # No saved line or no projection (missing clock upstream)
    # is neutral, never green just for being live. A pick'em
    # model against a home by 4.5 line picks away, so a
    # projected home win by 7.5 is 3.0 short for our pick.
    assert lp.projected_cover_cushion(7.5, 5.0, None) is None
    assert lp.projected_cover_cushion(7.5, 0, -4.5) == -3.0
    assert lp.projected_cover_cushion(None, 5.0, -4.5) is None
    assert lp.pace_class(None) == ""
    p = lp.live_projection(5.0, 153.8, 40, 35, 1, "")
    assert p is None
    # Upcoming and final produce no projection, so no color.
    assert lp.live_projection(5.0, 153.8, 0, 0, 1, "20:00",
                              state="pre") is None
    assert lp.live_projection(5.0, 153.8, 80, 72, 2, "0:00",
                              state="post") is None


def test_total_pace():
    # Dec 18, 2026, Ron: the Total line gets its own color,
    # labeled with the lean, separate from the spread pace.
    # Nevada screenshot: model total 153.8 vs market 148.5 is
    # an Over lean, projected 158.3 is 9.8 over, green, while
    # the spread line in that screenshot was red.
    cushion = lp.total_pace_cushion(158.3, 153.8, 148.5)
    assert abs(cushion - 9.8) < 1e-9
    assert lp.pace_class(cushion) == "pace-cover"
    assert lp.projected_total_text(158.3, 153.8, 148.5) == \
        "Total: Over lean, projected 9.8 over the pregame total"
    # Over lean but projected under the pregame total: red.
    assert lp.pace_class(
        lp.total_pace_cushion(145.0, 153.8, 148.5)) == "pace-short"
    assert lp.projected_total_text(145.0, 153.8, 148.5) == \
        "Total: Over lean, projected 3.5 under the pregame total"
    # Under lean: projected under is green, projected over red.
    assert lp.pace_class(
        lp.total_pace_cushion(140.0, 143.0, 148.5)) == "pace-cover"
    assert lp.pace_class(
        lp.total_pace_cushion(151.5, 143.0, 148.5)) == "pace-short"
    assert lp.projected_total_text(151.5, 143.0, 148.5) == \
        "Total: Under lean, projected 3.0 over the pregame total"
    # Projected exactly on the pregame total: neutral.
    assert lp.total_pace_cushion(148.5, 153.8, 148.5) == 0
    assert lp.pace_class(0) == ""
    assert lp.projected_total_text(148.5, 153.8, 148.5) == \
        "Total: Over lean, projected right on the pregame total"
    # Model equals market: no lean, neutral, labeled as such.
    assert lp.total_pace_cushion(155.0, 148.5, 148.5) is None
    assert lp.pace_class(
        lp.total_pace_cushion(155.0, 148.5, 148.5)) == ""
    assert lp.projected_total_text(155.0, 148.5, 148.5) == \
        "Total: no lean, projected 6.5 over the pregame total"
    # Missing market or model total: neutral, labeled.
    assert lp.total_pace_cushion(155.0, 153.8, None) is None
    assert lp.total_pace_cushion(155.0, None, 148.5) is None
    assert lp.projected_total_text(155.0, 153.8, None) == \
        "Total: no saved pregame total to judge against"
    # Spread line labels itself and stays neutral with no line.
    assert lp.projected_cover_text(-0.8, 5.0, -4.5) == \
        "Spread: projected short of the pregame line by 5.3"
    assert lp.projected_cover_text(7.5, 5.0, None) == \
        "Spread: no saved pregame line to judge against"


def test_final_result_lines():
    # Dec 18, 2026, Ron: final cards get the same two labeled
    # lines, colored by result, graded like the record boxes.
    # Charlotte 67, UIC 63: model UIC by 2.1, saved UIC by 1.5,
    # model total 146.1 vs market 141.5. Both red.
    assert lp.final_spread_text(2.1, -1.5, 63, 67) == \
        "Spread: missed covering by 5.5"
    assert lp.pace_class(
        lp.projected_cover_cushion(-4, 2.1, -1.5)) == "pace-short"
    assert lp.final_total_text(146.1, 141.5, 63, 67) == \
        ("Total: Over lean missed, finished 11.5 under "
         "the pregame total")
    assert lp.pace_class(
        lp.total_pace_cushion(130, 146.1, 141.5)) == "pace-short"
    # Spread cover and push.
    assert lp.final_spread_text(5.0, -4.5, 80, 72) == \
        "Spread: covered by 3.5"
    assert lp.final_spread_text(5.0, -4.5, 76, 72) == \
        "Spread: missed covering by 0.5"
    assert lp.final_spread_text(4.5, -4.0, 76, 72) == \
        "Spread: push"
    # Away pick orientation flips the same way.
    assert lp.final_spread_text(-5.0, 4.5, 72, 80) == \
        "Spread: covered by 3.5"
    # Total leans hit and miss both ways.
    assert lp.final_total_text(153.8, 148.5, 80, 72) == \
        ("Total: Over lean hit, finished 3.5 over "
         "the pregame total")
    assert lp.final_total_text(143.0, 148.5, 70, 66) == \
        ("Total: Under lean hit, finished 12.5 under "
         "the pregame total")
    assert lp.final_total_text(143.0, 148.5, 80, 72) == \
        ("Total: Under lean missed, finished 3.5 over "
         "the pregame total")
    # Total push, no lean, missing lines: neutral wording.
    assert lp.final_total_text(153.8, 152.0, 80, 72) == \
        ("Total: Over lean, push, finished right on "
         "the pregame total")
    assert lp.final_total_text(148.5, 148.5, 80, 72) == \
        "Total: no lean, finished 3.5 over the pregame total"
    assert lp.final_spread_text(5.0, None, 80, 72) == \
        "Spread: no saved pregame line to judge against"
    assert lp.final_total_text(153.8, None, 80, 72) == \
        "Total: no saved pregame total to judge against"
    assert lp.final_total_text(None, 148.5, 80, 72) == \
        "Total: no saved pregame total to judge against"
    # Card lines and record boxes grade the same game the
    # same way: Charlotte at UIC is L and L in both.
    assert lp.grade_final(2.1, -1.5, 146.1, 141.5, 63, 67) == \
        ("L", "L")


def test_grade_final_and_tally():
    # Dec 18, 2026, Ron: today record boxes, finals graded
    # against the saved pregame line and total.
    # Nevada pick by 5.0 vs saved Nevada by 4.5, wins 80-72:
    # spread win. Model total 153.8 over market 148.5, actual
    # 152: over lean wins.
    assert lp.grade_final(5.0, -4.5, 153.8, 148.5, 80, 72) == \
        ("W", "W")
    # Same pick loses outright and the game goes under.
    assert lp.grade_final(5.0, -4.5, 153.8, 148.5, 70, 72) == \
        ("L", "L")
    # Exact line and exact total are pushes, counted apart.
    assert lp.grade_final(5.0, -4.5, 153.8, 148.5, 76, 71.5) \
        == ("P", "L")
    assert lp.grade_final(5.0, -4.5, 153.8, 148.5, 80, 68.5) \
        == ("W", "P")
    # Swapped orientation: caller flips margin and line, the
    # away pick covering still grades a win.
    assert lp.grade_final(-5.0, 4.5, 153.8, 148.5, 72, 80) == \
        ("W", "W")
    # Under lean: model total below market, low final wins,
    # high final loses.
    assert lp.grade_final(5.0, -4.5, 140.0, 148.5, 70, 66) == \
        ("L", "W")
    assert lp.grade_final(5.0, -4.5, 140.0, 148.5, 85, 80) == \
        ("W", "L")
    # Model total exactly on the market total: no lean, the
    # over/under is not graded. No saved line: spread not
    # graded. Pick'em model vs home by 4.5 picks away, and
    # home winning by 8 beats that pick. Model exactly on the
    # line: no pick, not graded.
    assert lp.grade_final(5.0, -4.5, 148.5, 148.5, 80, 72) == \
        ("W", None)
    assert lp.grade_final(5.0, None, 153.8, None, 80, 72) == \
        (None, None)
    assert lp.grade_final(0, -4.5, 153.8, 148.5, 80, 72)[0] \
        == "L"
    assert lp.grade_final(4.5, -4.5, 153.8, 148.5, 80, 72)[0] \
        is None
    # Tally counts only today's finals.
    entries = [
        {"date": "20261218", "state": "post",
         "spread": "W", "ou": "L"},
        {"date": "20261218", "state": "post",
         "spread": "P", "ou": "W"},
        {"date": "20261218", "state": "in",
         "spread": "W", "ou": "W"},
        {"date": "20261217", "state": "post",
         "spread": "W", "ou": "W"},
        {"date": "20261219", "state": "post",
         "spread": "L", "ou": "L"},
        {"date": "20261218", "state": "post",
         "spread": None, "ou": None},
    ]
    tally = lp.tally_today(entries, "20261218")
    assert tally["spread"] == {"w": 1, "l": 0, "p": 1}
    assert tally["ou"] == {"w": 1, "l": 1, "p": 0}


def test_projected_record():
    # Dec 18, 2026, Ron: a Projected line under the actual
    # record in each box, finals plus the live games graded at
    # their current pace by the same rules that color the cards.
    # Halftime Nevada up 40-35 projects Nevada by 7.5 against
    # the saved Nevada by 4.5 line and total 151.9 against the
    # saved 148.5 with an Over lean: projected win both ways.
    assert lp.grade_live(5.0, -4.5, 153.8, 148.5, 40, 35, 1,
                         "0:00", "STATUS_HALFTIME") == ("W", "W")
    # Halftime down 30-40 projects short of the line and under
    # the total against the Over lean: projected loss both ways.
    assert lp.grade_live(5.0, -4.5, 153.8, 148.5, 30, 40, 1,
                         "0:00", "STATUS_HALFTIME") == ("L", "L")
    # Projected pushes: halftime up 37-35 projects Nevada by
    # exactly 4.5, right on the line. A 35-35 half with model
    # total 150.0 projects total 145.0, right on the saved
    # total, while the spread projects short.
    assert lp.grade_live(5.0, -4.5, 153.8, 148.5, 37, 35, 1,
                         "0:00", "STATUS_HALFTIME") == ("P", "W")
    assert lp.grade_live(5.0, -4.5, 150.0, 145.0, 35, 35, 1,
                         "0:00", "STATUS_HALFTIME") == ("L", "P")
    # Nothing to judge against counts in neither box, same as
    # no pace color: no saved line or total, no usable clock,
    # and no model margin (the card shows no projection then).
    assert lp.grade_live(5.0, None, 153.8, None, 40, 35, 1,
                         "0:00", "STATUS_HALFTIME") == (None, None)
    assert lp.grade_live(5.0, -4.5, 153.8, 148.5, 40, 35, 2,
                         "") == (None, None)
    assert lp.grade_live(None, -4.5, 153.8, 148.5, 40, 35, 1,
                         "0:00", "STATUS_HALFTIME") == (None, None)
    # One side can count without the other: no lean leaves the
    # over/under out, model exactly on the line leaves the
    # spread out. A pick'em model picks away getting 4.5, and
    # halftime home up 5 projects home by 5, so that pick is
    # projected short.
    assert lp.grade_live(5.0, -4.5, 148.5, 148.5, 40, 35, 1,
                         "0:00", "STATUS_HALFTIME") == ("W", None)
    assert lp.grade_live(4.5, -4.5, 153.8, 148.5, 40, 35, 1,
                         "0:00", "STATUS_HALFTIME") == (None, "W")
    assert lp.grade_live(0, -4.5, 153.8, 148.5, 40, 35, 1,
                         "0:00", "STATUS_HALFTIME") == ("L", "W")
    # Ron's screenshot moment: actual 0-2 in both boxes, Nevada
    # projected to win both, the other live game projected
    # short on the spread, so spread projected reads 1-3.
    entries = [
        {"date": "20261218", "state": "post",
         "spread": "L", "ou": "L"},
        {"date": "20261218", "state": "post",
         "spread": "L", "ou": "L"},
        {"date": "20261218", "state": "in",
         "spread": "W", "ou": "W"},
        {"date": "20261218", "state": "in",
         "spread": "L", "ou": "W"},
        # Upcoming games never count, other dates never count,
        # and a live game with nothing to judge against does
        # not add to the live count.
        {"date": "20261218", "state": "pre",
         "spread": "W", "ou": "W"},
        {"date": "20261217", "state": "in",
         "spread": "W", "ou": "W"},
        {"date": "20261218", "state": "in",
         "spread": None, "ou": None},
    ]
    tally = lp.tally_projected(entries, "20261218")
    assert tally["spread"] == {"w": 1, "l": 3, "p": 0, "live": 2}
    assert tally["ou"] == {"w": 2, "l": 2, "p": 0, "live": 2}
    assert lp.projected_record_text(tally["spread"]) == \
        "Projected: 1-3 · 25% · 2 live counted"
    assert lp.projected_record_text(tally["ou"]) == \
        "Projected: 2-2 · 50% · 2 live counted"
    # Actual tally stays finals only.
    actual = lp.tally_today(entries, "20261218")
    assert actual["spread"] == {"w": 0, "l": 2, "p": 0}
    # Pushes show as a third number, out of the percent.
    push_tally = lp.tally_projected([
        {"date": "20261218", "state": "post",
         "spread": "P", "ou": "W"},
        {"date": "20261218", "state": "in",
         "spread": "P", "ou": "P"},
        {"date": "20261218", "state": "in",
         "spread": "W", "ou": "L"},
    ], "20261218")
    assert lp.projected_record_text(push_tally["spread"]) == \
        "Projected: 1-0-2 · 100% · 2 live counted"
    assert lp.projected_record_text(push_tally["ou"]) == \
        "Projected: 1-1-1 · 50% · 2 live counted"
    # No live games counted: projected still shows, equal to
    # the actual record.
    finals_only = lp.tally_projected(entries[:2], "20261218")
    assert lp.projected_record_text(finals_only["spread"]) == \
        "Projected: 0-2 · 0% · no live games counted"
    empty = lp.tally_projected([], "20261218")
    assert lp.projected_record_text(empty["ou"]) == \
        "Projected: 0-0 · no live games counted"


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
    # Bottom hide button on an expanded panel (Ron, Dec 18):
    # same toggle target as the top button, distinct marker,
    # full width class, and the collapse scrolls back up.
    assert "Hide matchup details" in doc
    assert "data-matchup-hide-bottom" in doc
    assert "matchup-toggle-bottom" in doc
    assert "hideMatchupButton" in doc
    assert "toggleMatchup" in doc
    assert "scrollIntoView" in doc
    assert doc.count("data-matchup-hide-bottom") >= 2
    assert "pace-cover" in doc and "pace-short" in doc
    assert "green border" in doc and "red border" in doc
    assert "border follows" in doc and "spread pace" in doc
    assert "Spread: projected" in doc
    assert "Over lean" in doc
    assert "Under lean" in doc
    assert "totalPaceCushion" in doc
    assert "Spread: covered by" in doc
    assert "Spread: missed covering by" in doc
    assert " hit" in doc and " missed" in doc
    assert "finalSpreadText" in doc
    assert "finalTotalText" in doc
    assert "green for a" in doc
    assert "Spread today" in doc and "Over/under today" in doc
    assert "vs saved pregame line" in doc
    assert "dailyRecord" in doc
    # Projected record line under the actual record (Ron,
    # Dec 18): live grading and the legend. Since the date
    # strip (Dec 21) it shows only when the selected date has
    # live games, so the static placeholder has no Projected
    # line and the subtext drops the word both.
    assert "Projected: 0-0" not in doc
    assert "showProjected" in doc
    assert "live counted" in doc
    assert "live-record-projected" in doc
    assert "scoreLive" in doc
    assert "projectedRecordText" in doc
    assert "both vs saved" in doc
    assert "vs saved pregame line" in doc
    assert "adds those games at their" in doc
    # Date strip (Ron, Dec 21): ESPN-style strip plus calendar
    # jump, selected date in the URL, past and future dates
    # fetch once while today polls, record boxes relabel.
    assert "live-datestrip" in doc
    assert "data-live-date" in doc
    assert "live-date-input" in doc
    assert "Jump to date" in doc
    assert "URLSearchParams" in doc
    assert "replaceState" in doc
    assert "selectDate" in doc
    assert "recordLabel" in doc
    assert "matchupAllowed" in doc
    assert "2026-11-02" in doc
    assert "Pick a date in the strip" in doc
    # Sort (Ron, Dec 23): live first, then upcoming, then
    # finals, strongest combined rank first inside each group.
    assert "combinedRank" in doc
    assert "sortEvents" in doc
    assert "fetchRanks" in doc
    assert "ratings_2026_27.csv" in doc
    assert "combined team rank" in doc
    assert "366" in doc
    assert "last line and" in doc
    assert "\u2014" not in doc
    assert "grade" not in doc.lower()
    assert "confidence" not in doc.lower()


def test_pregame_snapshot_selection():
    # Dec 21, 2026, Ron: a past date grades against the last
    # snapshot saved at or before tipoff, never a post-tip grab
    # whose market line moved. Tipoff 21:30Z in row().
    games = lp.payload_from_rows([
        row(margin="4.0", market_spread="-3.5",
            snapshot="2026-12-18T12:00:00+00:00"),
        row(margin="5.0", market_spread="-4.5",
            snapshot="2026-12-18T21:00:00+00:00"),
        row(margin="9.0", market_spread="-8.5",
            market_total="160.5",
            snapshot="2026-12-19T01:00:00+00:00"),
    ])
    assert len(games) == 1
    assert games[0]["margin"] == 5.0
    assert games[0]["market_spread"] == -4.5
    # Snapshot exactly at tipoff counts as pregame.
    games = lp.payload_from_rows([
        row(market_spread="-4.5",
            snapshot="2026-12-18T21:00:00+00:00"),
        row(market_spread="-5.5",
            snapshot="2026-12-18T21:30:00+00:00"),
    ])
    assert games[0]["market_spread"] == -5.5
    # Only a post-tip snapshot: keep the model numbers, blank
    # the market line and total so nothing grades against a
    # moved line.
    games = lp.payload_from_rows([
        row(market_spread="-8.5", market_total="160.5",
            snapshot="2026-12-19T01:00:00+00:00"),
    ])
    assert games[0]["margin"] == 5.0
    assert games[0]["market_spread"] is None
    assert games[0]["market_total"] is None
    # Early-season file with no snapshot_at, no tipoff, and no
    # total columns: spread verdict only, total stays None.
    early = {"date": "20261102", "home": "App State Mountaineers",
             "away": "Merrimack Warriors",
             "home_short": "App State", "away_short": "Merrimack",
             "margin": "-0.2", "market_spread": "1.5"}
    games = lp.payload_from_rows([early])
    assert games[0]["total"] is None
    assert games[0]["home_pts"] is None
    assert lp.grade_final(-0.2, 1.5, games[0]["total"],
                          games[0]["market_total"], 72, 70) == \
        ("W", None)


def test_merge_across_prediction_files():
    # Game date D merges the D-2, D-1, and D files, oldest
    # first. A pre-tip snapshot in the D file beats older
    # snapshots and a post-tip snapshot in the same file.
    def game(margin, line, snapshot):
        return lp.payload_from_rows([row(
            margin=str(margin), market_spread=str(line),
            snapshot=snapshot)])[0]
    merged = lp.merge_payload_lists([
        [game(3.0, -2.5, "2026-12-16T12:00:00+00:00")],
        [game(4.0, -3.5, "2026-12-17T12:00:00+00:00")],
        [game(5.0, -4.5, "2026-12-18T12:00:00+00:00"),
         game(9.0, -8.5, "2026-12-19T01:00:00+00:00")],
    ])
    # Note: payload_from_rows already collapsed the D list to
    # its pre-tip row; merging raw lists behaves the same.
    assert len(merged) == 1
    assert merged[0]["margin"] == 5.0
    assert merged[0]["market_spread"] == -4.5
    # No snapshot_at anywhere (early season): the file closest
    # to the game date wins, so the later list wins.
    def bare(margin, line):
        g = game(margin, line, "2026-12-18T12:00:00+00:00")
        g["snapshot_at"] = ""
        g["tipoff"] = ""
        return g
    merged = lp.merge_payload_lists([
        [bare(3.0, -2.5)], [bare(4.0, -3.5)], [bare(5.0, -4.5)]])
    assert merged[0]["margin"] == 5.0
    # A no-snapshot row beats a post-tip-only snapshot row.
    merged = lp.merge_payload_lists([
        [bare(4.0, -3.5)],
        [game(9.0, -8.5, "2026-12-19T01:00:00+00:00")],
    ])
    assert merged[0]["margin"] == 4.0
    assert merged[0]["market_spread"] == -3.5


def test_date_strip_helpers():
    # Dec 21, 2026, Ron: date strip labels and file coverage.
    assert lp.live_date_label("2026-12-20") == "Sun Dec 20"
    assert lp.live_date_label("2026-12-19") == "Sat Dec 19"
    assert lp.live_date_label("2026-11-02") == "Mon Nov 2"
    assert lp.record_box_label("Spread", "2026-12-21",
                               "2026-12-21") == "Spread today"
    assert lp.record_box_label("Spread", "2026-12-20",
                               "2026-12-21") == \
        "Spread \u00b7 Sun Dec 20"
    assert lp.record_box_label("Over/under", "2026-12-20",
                               "2026-12-21") == \
        "Over/under \u00b7 Sun Dec 20"
    assert lp.prediction_file_dates("2026-12-20") == [
        "2026-12-18", "2026-12-19", "2026-12-20"]
    assert lp.prediction_file_dates("2027-01-01") == [
        "2026-12-30", "2026-12-31", "2027-01-01"]
    # Matchup details only for the current Predictions slate:
    # today through today plus two, never a past date.
    assert lp.matchup_details_allowed("2026-12-21", "2026-12-21")
    assert lp.matchup_details_allowed("2026-12-23", "2026-12-21")
    assert not lp.matchup_details_allowed("2026-12-20",
                                          "2026-12-21")
    assert not lp.matchup_details_allowed("2026-12-24",
                                          "2026-12-21")


def test_combined_rank_sort_key():
    # Dec 23, 2026, Ron: lowest combined rank is the strongest
    # matchup and sorts first inside its group; a non-D1 team
    # counts 366, just below the worst D1 team.
    ranks = lp.ranks_from_rows([
        {"rank": "1", "team": "Illinois Fighting Illini"},
        {"rank": "2", "team": "Houston Cougars"},
        {"rank": "100", "team": "Nevada Wolf Pack"},
        {"rank": "101", "team": "Colorado State Rams"},
        {"rank": "365", "team": "Arkansas-Pine Bluff Golden Lions"},
        {"rank": "", "team": "Broken Row"},
    ])
    assert ranks["illinois fighting illini"] == 1
    assert "broken row" not in ranks
    assert lp.combined_rank("Illinois Fighting Illini",
                            "Houston Cougars", ranks) == 3
    assert lp.combined_rank("Nevada Wolf Pack",
                            "Colorado State Rams", ranks) == 201
    assert lp.combined_rank("Illinois Fighting Illini",
                            "Penn State Shenango Nittany Lions",
                            ranks) == 367
    assert lp.combined_rank("Arkansas-Pine Bluff Golden Lions",
                            "Penn State Shenango Nittany Lions",
                            ranks) == 731
    # Embedded ranks ride along in the section payload.
    doc = lp.live_section_html([], ranks)
    assert '"ranks":{"illinois fighting illini":1' in doc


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
    test_pace_class()
    test_total_pace()
    test_final_result_lines()
    test_grade_final_and_tally()
    test_projected_record()
    test_find_matchup_row()
    test_pregame_snapshot_selection()
    test_merge_across_prediction_files()
    test_date_strip_helpers()
    test_combined_rank_sort_key()
    test_section_html_markers()
    print("test_live_page: all tests passed")
