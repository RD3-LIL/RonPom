"""Synthetic tests for track_paper_totals.py. No live data."""
import csv
import io

import track_paper_totals as tp


def snap(date="20261220", tip="2026-12-20T19:00:00Z",
         home="Low A", away="Low B", at="2026-12-20T12:00:00Z",
         model="150.0", market="144.0"):
    return {"date": date, "tipoff": tip, "home": home,
            "away": away, "snapshot_at": at, "total": model,
            "market_total": market}


def game(home="Low A", away="Low B", hc="22", ac="19",
         hs=80, as_=75, date="20261220", status="Final"):
    return {(date, home, away): {
        "date": date, "home": home, "away": away,
        "event_id": "401000001", "home_conf_id": hc,
        "away_conf_id": ac, "home_score": hs,
        "away_score": as_, "status": status}}


def build(snaps, games=None, team_conf=None, scores=None):
    return tp.build_entries(snaps, games or {}, team_conf or {},
                            scores or {})


def test_primary_first_qualifying_only_and_clv_over():
    rows = build([
        snap(at="2026-12-20T10:00:00Z", model="148.0",
             market="144.0"),          # gap 4, control only
        snap(at="2026-12-20T12:00:00Z", model="150.0",
             market="144.0"),          # gap 6, primary entry
        snap(at="2026-12-20T15:00:00Z", model="151.0",
             market="146.0"),          # later, not a new entry
        snap(at="2026-12-20T18:30:00Z", model="151.0",
             market="147.0"),          # close
    ], game())
    primary = [r for r in rows if r["group"] == "primary"]
    assert len(primary) == 1, rows
    r = primary[0]
    assert r["side"] == "over" and r["entry_total"] == "144.0"
    assert r["entry_at"] == "2026-12-20T12:00:00Z"
    assert r["hours_to_tip"] == "7.00"
    assert r["close_total"] == "147.0" and r["clv"] == "3.00"
    assert r["actual_total"] == "155" and r["result"] == "win"
    assert r["roi_units"] == "0.9091"
    assert r["tier"] == "low_major"
    control = [r for r in rows if r["group"] == "control_low_gap"]
    assert len(control) == 1 and control[0]["entry_total"] == "144.0"
    print("test_primary_first_qualifying_only_and_clv_over passed")


def test_under_clv_sign_and_loss():
    rows = build([
        snap(model="138.0", market="144.0"),
        snap(at="2026-12-20T18:00:00Z", model="139.0",
             market="142.0"),
    ], game(hs=80, as_=70))
    r = rows[0]
    assert r["group"] == "primary" and r["side"] == "under"
    assert r["clv"] == "2.00", r  # close fell toward model
    assert r["result"] == "loss" and r["roi_units"] == "-1.0000"
    print("test_under_clv_sign_and_loss passed")


def test_three_hour_rule_and_gap_threshold():
    rows = build([
        snap(at="2026-12-20T16:30:00Z", model="152.0",
             market="144.0"),  # 2.5h to tip, too late
    ], game())
    assert rows == [], rows
    rows = build([snap(model="148.9", market="144.0")], game())
    assert [r["group"] for r in rows] == ["control_low_gap"], rows
    rows = build([snap(model="146.9", market="144.0")], game())
    assert rows == [], rows  # gap 2.9, below every rule
    print("test_three_hour_rule_and_gap_threshold passed")


def test_tier_grouping_and_unknown():
    rows = build([snap()], game(hc="2", ac="22"))  # ACC vs Patriot
    assert rows[0]["group"] == "control_non_low", rows
    assert rows[0]["tier"] == "non_low_major"
    rows = build([snap()], game(hc=None, ac="22"))
    assert rows[0]["group"] == "control_unknown", rows
    assert rows[0]["tier"] == "unknown"
    # Team-conf fallback when the game row lacks a conf id.
    rows = build([snap()], game(hc=None, ac="19"),
                 team_conf={"Low A": "22"})
    assert rows[0]["group"] == "primary", rows
    print("test_tier_grouping_and_unknown passed")


def test_push_and_ungraded_entry():
    rows = build([snap()], game(hs=72, as_=72))  # actual 144
    assert rows[0]["result"] == "push"
    assert rows[0]["roi_units"] == "0.0000"
    rows = build([snap()], game(status="Scheduled", hs=0, as_=0))
    r = rows[0]
    assert r["result"] == "" and r["clv"] == ""
    assert r["close_total"] == "" and r["actual_total"] == ""
    print("test_push_and_ungraded_entry passed")


def test_pre_start_excluded_and_post_tip_ignored():
    rows = build([snap(date="20261217",
                       tip="2026-12-17T19:00:00Z",
                       at="2026-12-17T12:00:00Z")],
                 game(date="20261217"))
    assert rows == [], rows
    rows = build([
        snap(),
        snap(at="2026-12-20T19:30:00Z", model="150.0",
             market="160.0"),  # after tip, never the close
    ], game())
    assert rows[0]["close_total"] == "144.0", rows
    assert rows[0]["clv"] == "0.00"
    print("test_pre_start_excluded_and_post_tip_ignored passed")


def test_idempotent_rebuild_bytes():
    snaps = [snap(),
             snap(at="2026-12-20T18:00:00Z", market="146.0")]
    def render():
        rows = build(list(snaps), game())
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=tp.FIELDS,
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue()
    assert render() == render()
    summary = tp.summarize(build(snaps, game()))
    assert summary["primary"]["entries"] == 1
    assert summary["primary"]["mean_clv"] == 2.0
    print("test_idempotent_rebuild_bytes passed")


if __name__ == "__main__":
    test_primary_first_qualifying_only_and_clv_over()
    test_under_clv_sign_and_loss()
    test_three_hour_rule_and_gap_threshold()
    test_tier_grouping_and_unknown()
    test_push_and_ungraded_entry()
    test_pre_start_excluded_and_post_tip_ignored()
    test_idempotent_rebuild_bytes()
    print("all paper totals tests passed")
