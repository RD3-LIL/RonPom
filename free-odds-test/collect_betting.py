#!/usr/bin/env python3
"""Collect betting data for RonPom, 5x a day via GitHub Actions.

Providers (free only, no card):
  - Playbook splits: bet % + money % spread/ML/total, plus the
    line, aggregated across about 8-13 books. RATIONED since
    Dec 28, 2026: the free tier is 500 weighted units/month and
    each splits call counts as 5 units, so only about 100 splits
    calls/month total across both sites, not 500. RonPom calls
    Playbook only on the 5:30 PM and 7:30 PM Chicago grabs
    (2/day); the NBA site calls it once a day at 5:30 PM.
    Combined 3/day is about 90 calls or 450 units a month.
  - PropLine odds: 1 call per grab, Pinnacle + 119 books. Free
    limit 1,000 requests/day. Raw response is ~39 MB, so it is
    NEVER saved raw. Only the slim extract below is written.
  - PropLine DraftKings splits: 1 call per grab, DraftKings
    customers only (one book, not the whole market), handle %
    and bets % for moneyline, spread, and total. Free tier,
    counts against the same 1,000 requests/day. Saved raw.

Keys come only from environment variables (GitHub Secrets in the
workflow): PLAYBOOK_API_KEY, PROPLINE_API_KEY. Never hardcoded,
never printed.

Limits, hard stop:
  - No retry loop. A 401 or 429 is logged, that provider is skipped
    for this grab, the other provider still runs, and nothing is
    upgraded. Monthly/daily limits just reset on their own.
  - Playbook usage rationed: RonPom 2 calls/day plus NBA 1/day
    is about 90 calls/month at 5 units each, 450 of 500 units.
    Before rationing, 8 calls/day exhausted the month on
    Dec 23, 2026 (HTTP 429 from that noon grab on).
  - PropLine usage: odds plus DraftKings splits, 2 calls per
    grab x 5 grabs = 10/day here, plus 10/day on the NBA site,
    2% of the 1,000/day free limit.

Output, timestamped UTC, never overwritten:
  - data/betting-history/playbook_splits/YYYY-MM-DDTHHMMZ.json (raw, ~57 KB)
  - data/betting-history/propline/YYYY-MM-DDTHHMMZ.json (slim only, ~15 KB)
  - data/betting-history/propline/dk_splits/YYYY-MM-DDTHHMMZ.json
    (raw DraftKings splits; subdir so the propline/*.json glob
    consumers never read it as an odds grab, while the workflow
    git add of the propline dir still commits it)
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent.parent
HISTORY = BASE / "data" / "betting-history"


def ts_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H%MZ")


# Playbook ration slots, Chicago time. The betting grabs run at
# 6:00 AM, noon, 3:00 PM, 5:30 PM, and 7:30 PM Chicago. Only
# the two evening grabs, closest to tip, may spend a Playbook
# splits call (5 weighted units each). A run outside these
# windows, scheduled or manual, skips Playbook entirely and
# spends nothing. Windows are wide enough for a late trigger.
PLAYBOOK_SLOTS = ((17, 15, 17, 45), (19, 15, 19, 45))


def playbook_allowed(now=None):
    """True when Chicago time is inside a rationed Playbook slot."""
    if now is None:
        now = datetime.datetime.now(ZoneInfo("America/Chicago"))
    mins = now.hour * 60 + now.minute
    return any(h1 * 60 + m1 <= mins <= h2 * 60 + m2
               for h1, m1, h2, m2 in PLAYBOOK_SLOTS)


def write_never_overwrite(directory, ts, payload):
    """Write payload to directory/<ts>.json, never replacing an
    earlier grab. A same-minute rerun gets a _2, _3 suffix."""
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / f"{ts}.json"
    n = 2
    while True:
        try:
            with open(candidate, "xb") as f:
                f.write(payload)
            return candidate
        except FileExistsError:
            candidate = directory / f"{ts}_{n}.json"
            n += 1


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
    try:
        data = json.loads(body)
    except Exception:
        # An unparseable 200 body is an error page, not a grab.
        print("playbook: HTTP 200 but body is not JSON, skipped this grab")
        return False
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        print("playbook: HTTP 200 but no data list, skipped this grab")
        return False
    path = write_never_overwrite(HISTORY / "playbook_splits", ts, body)
    print(f"playbook: saved {len(data['data'])} games to {path.name}")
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


def propline_splits(ts):
    """DraftKings splits via PropLine, every grab, free tier.

    One book's customers only, unlike Playbook's multi-book
    aggregate. Saved raw under propline/dk_splits/ so existing
    propline/*.json consumers never mistake it for odds.
    """
    key = os.environ.get("PROPLINE_API_KEY")
    if not key:
        print("dk_splits: no PROPLINE_API_KEY, skipped")
        return False
    status, body = fetch(
        "https://api.prop-line.com/v1/sports/basketball_ncaab/splits"
        f"?apiKey={key}"
    )
    if status == 401 or status == 429:
        print(f"dk_splits: HTTP {status}, limit/auth hit, skipped this grab, no retry")
        return False
    if status != 200:
        print(f"dk_splits: HTTP {status}, skipped this grab")
        return False
    try:
        data = json.loads(body)
    except Exception:
        print("dk_splits: bad JSON, skipped")
        return False
    if not isinstance(data, dict) or not isinstance(data.get("games"), list):
        print("dk_splits: HTTP 200 but no games list, skipped this grab")
        return False
    path = write_never_overwrite(
        HISTORY / "propline" / "dk_splits", ts, body)
    print(f"dk_splits: saved {len(data['games'])} games to {path.name}")
    return True


def main():
    ts = ts_now()
    print(f"betting collect {ts}")
    if playbook_allowed():
        ok_play = playbook(ts)
    else:
        print("playbook: skipped by ration guard "
              "(evening slots only, no request spent)")
        ok_play = False
    ok_prop = propline(ts)
    ok_dk = propline_splits(ts)
    if not ok_play and not ok_prop and not ok_dk:
        print("ERROR: no provider succeeded")
        return 1
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
