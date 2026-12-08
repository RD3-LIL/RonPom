#!/usr/bin/env python3
"""Collect betting data for RonPom, 3x a day via GitHub Actions.

Providers (free only, no card):
  - Playbook splits: 1 call per grab, bet % + money % spread/ML/total,
    plus the line. Free limit 500 requests/month.
  - PropLine: 1 call per grab, Pinnacle + 119 books. Free limit
    1,000 requests/day. Raw response is ~39 MB, so it is NEVER
    saved raw. Only the slim extract below is written to disk.

Keys come only from environment variables (GitHub Secrets in the
workflow): PLAYBOOK_API_KEY, PROPLINE_API_KEY. Never hardcoded,
never printed.

Limits, hard stop:
  - No retry loop. A 401 or 429 is logged, that provider is skipped
    for this grab, the other provider still runs, and nothing is
    upgraded. Monthly/daily limits just reset on their own.
  - Playbook usage at 3 grabs/day: 1 call x 3 x 30 = 90/month,
    18% of the 500/month free limit.
  - PropLine usage at 3 grabs/day: 3/day, 0.3% of the 1,000/day
    free limit.

Output, timestamped UTC, never overwritten:
  - data/betting-history/playbook_splits/YYYY-MM-DDTHHMMZ.json (raw, ~57 KB)
  - data/betting-history/propline/YYYY-MM-DDTHHMMZ.json (slim only, ~15 KB)
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
HISTORY = BASE / "data" / "betting-history"


def ts_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H%MZ")


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "RonPom-betting-collector/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()


def playbook(ts):
    key = os.environ.get("PLAYBOOK_API_KEY")
    if not key:
        print("playbook: no PLAYBOOK_API_KEY, skipped")
        return False
    status, body = fetch(f"https://api.playbook-api.com/v1/splits?league=NCAAB&api_key={key}")
    if status == 401 or status == 429:
        print(f"playbook: HTTP {status}, limit/auth hit, skipped this grab, no retry")
        return False
    if status != 200:
        print(f"playbook: HTTP {status}, skipped this grab")
        return False
    d = HISTORY / "playbook_splits"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{ts}.json").write_bytes(body)
    try:
        data = json.loads(body)
        print(f"playbook: saved {len(data.get('data', []))} games")
    except Exception:
        print("playbook: saved (unparsed)")
    return True


def slim_propline(data):
    """Keep only what RonPom needs: Pinnacle main line, plus the
    three soft books for a sharp-vs-soft comparison. One market
    per book, main spread/total/ML only."""
    out = []
    want = ("pinnacle", "draftkings", "fanduel", "betmgm")
    for ev in data if isinstance(data, list) else []:
        row = {
            "home_team": ev.get("home_team"),
            "away_team": ev.get("away_team"),
            "commence_time": ev.get("commence_time"),
            "books": {},
        }
        for b in ev.get("bookmakers", []) or []:
            if b.get("key") not in want:
                continue
            book = {}
            seen = set()
            for m in b.get("markets", []) or []:
                # Only the first main market of each type. Later
                # markets are alternates or team totals, and would
                # overwrite the main line if we kept looping.
                if m.get("line_type") != "main":
                    continue
                if m.get("key") in seen:
                    continue
                if m.get("key") == "spreads":
                    seen.add(m.get("key"))
                    for o in m.get("outcomes", []) or []:
                        if o.get("side") == "home":
                            book["spread_home"] = o.get("point")
                            book["spread_home_price"] = o.get("price")
                elif m.get("key") == "totals":
                    # Game total only. Team totals are also marked
                    # main and come first for some books, so skip
                    # any totals market under 100 points.
                    for o in m.get("outcomes", []) or []:
                        if o.get("name") == "Over" and o.get("point") and o.get("point") > 100:
                            book["total"] = o.get("point")
                            seen.add(m.get("key"))
                elif m.get("key") == "h2h":
                    seen.add(m.get("key"))
                    for o in m.get("outcomes", []) or []:
                        if o.get("side") == "home":
                            book["ml_home"] = o.get("price")
            row["books"][b["key"]] = book
        out.append(row)
    return out


def propline(ts):
    key = os.environ.get("PROPLINE_API_KEY")
    if not key:
        print("propline: no PROPLINE_API_KEY, skipped")
        return False
    status, body = fetch(
        "https://api.prop-line.com/v1/sports/basketball_ncaab/odds"
        f"?markets=h2h,spreads,totals&apiKey={key}"
    )
    if status == 401 or status == 429:
        print(f"propline: HTTP {status}, limit/auth hit, skipped this grab, no retry")
        return False
    if status != 200:
        print(f"propline: HTTP {status}, skipped this grab")
        return False
    try:
        data = json.loads(body)
    except Exception:
        print("propline: bad JSON, skipped")
        return False
    slim = slim_propline(data)
    d = HISTORY / "propline"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{ts}.json").write_text(json.dumps(slim, indent=2))
    n_pin = sum(1 for r in slim if "pinnacle" in r["books"])
    print(f"propline: saved slim {len(slim)} events, {n_pin} with Pinnacle")
    return True


def main():
    ts = ts_now()
    print(f"betting collect {ts}")
    ok_play = playbook(ts)
    ok_prop = propline(ts)
    if not ok_play and not ok_prop:
        print("ERROR: no provider succeeded")
        return 1
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
