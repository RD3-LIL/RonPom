"""Tests for collect_betting.py ration guard and DK splits.

No network: fake fetch, temp directories. Run as:
python3 free-odds-test/test_collect_betting.py
"""
import datetime
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location(
    "collect_betting", HERE / "collect_betting.py")
cb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cb)
CT = ZoneInfo("America/Chicago")


def at(hour, minute):
    return datetime.datetime(2026, 12, 28, hour, minute, tzinfo=CT)


def test_playbook_ration_slots():
    # Only the 5:30 PM and 7:30 PM Chicago grabs may spend a
    # Playbook call (5 weighted units each, about 100/month).
    for hour, minute in [(6, 0), (12, 0), (15, 0), (17, 14),
                         (18, 0), (19, 46), (23, 0)]:
        assert cb.playbook_allowed(at(hour, minute)) is False, \
            (hour, minute)
    for hour, minute in [(17, 15), (17, 30), (17, 45),
                         (19, 15), (19, 30), (19, 45)]:
        assert cb.playbook_allowed(at(hour, minute)) is True, \
            (hour, minute)


def test_dk_splits_saved_raw_in_subdir():
    orig_fetch, orig_history = cb.fetch, cb.HISTORY
    try:
        with tempfile.TemporaryDirectory() as td:
            cb.HISTORY = Path(td)
            os.environ["PROPLINE_API_KEY"] = "test-key-not-real"
            payload = {"sport": "basketball_ncaab",
                       "source": "draftkings", "count": 1,
                       "games": [{"event_id": 1,
                                  "home_team": "Illinois",
                                  "away_team": "Duke",
                                  "markets": {"spread": [{
                                      "side": "home",
                                      "handle_pct": 70,
                                      "bets_pct": 55}]}}]}
            body = json.dumps(payload).encode()
            urls = []

            def fake_fetch(url, timeout=30):
                urls.append(url)
                return 200, body

            cb.fetch = fake_fetch
            assert cb.propline_splits("2026-12-28T2330Z") is True
            saved = list(Path(td).rglob("*.json"))
            assert len(saved) == 1
            assert saved[0].parent.name == "dk_splits"
            assert saved[0].read_bytes() == body
            assert "basketball_ncaab/splits" in urls[0]
            # Bad shape is skipped, never saved.
            cb.fetch = lambda url, timeout=30: (200, b"[]")
            assert cb.propline_splits("2026-12-29T0130Z") is False
            assert len(list(Path(td).rglob("*.json"))) == 1
    finally:
        cb.fetch, cb.HISTORY = orig_fetch, orig_history


def test_playbook_rejects_non_json_and_never_overwrites():
    orig_fetch, orig_history = cb.fetch, cb.HISTORY
    try:
        with tempfile.TemporaryDirectory() as td:
            cb.HISTORY = Path(td)
            os.environ["PLAYBOOK_API_KEY"] = "test-key-not-real"
            cb.fetch = lambda url, timeout=30: (200, b"<html>x</html>")
            assert cb.playbook("2026-12-28T2330Z") is False
            assert not list(Path(td).rglob("*.json"))
            good = json.dumps({"data": [{"gameId": "x"}]}).encode()
            cb.fetch = lambda url, timeout=30: (200, good)
            assert cb.playbook("2026-12-28T2330Z") is True
            assert cb.playbook("2026-12-28T2330Z") is True
            names = sorted(p.name for p in Path(td).rglob("*.json"))
            assert names == ["2026-12-28T2330Z.json",
                             "2026-12-28T2330Z_2.json"], names
    finally:
        cb.fetch, cb.HISTORY = orig_fetch, orig_history


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for t in tests:
        t()
        print(f"{t.__name__} passed")
    print("all collect_betting tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
