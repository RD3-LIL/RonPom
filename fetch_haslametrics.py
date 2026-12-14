#!/usr/bin/env python3
"""Trial fetch of Haslametrics rankings for RonPom.

Dec 14, 2026, Ron: test whether Haslametrics can be grabbed
like Torvik, at minimum just his rankings, for a column next
to Torvik on the ratings page. The owner states the data is
free to use however you like with a link back, and robots.txt
is empty. But every PHP page on haslametrics.com timed out
from Muse's environment on Dec 14, so the table structure is
unverified. This script is the trial: it runs once a day
inside daily_update.sh on GitHub Actions (a different IP),
fetches https://haslametrics.com/ratings.php once with a
short timeout, and writes a diagnostic JSON to
data/haslametrics_trial.json recording HTTP status, byte
count, table/row counts, candidate ranking rows, and a raw
sample. Nothing on the site reads that file yet.

Fail-soft by design: this script always exits 0 and never
blocks the daily update, whatever the fetch does. If the
runner gets the page and the rows parse (365 ranked teams),
the next step is the Torvik treatment: strict name mapping
with a hand alias table, a Hasla rank column next to Torvik
with a credit link, validator coverage. If it hangs from
Actions too, drop the trial.

Display/comparison only, same rule as Torvik: Haslametrics
would never feed our ratings, predictions, or picks.

Usage: python3 fetch_haslametrics.py [--url URL] [--out PATH]
"""

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
DATA = HERE / "data"
URL = "https://haslametrics.com/ratings.php"
OUT = DATA / "haslametrics_trial.json"
CHICAGO = ZoneInfo("America/Chicago")
TIMEOUT = 20
HEADERS = {
    "User-Agent": ("CollegeRatings/1.0 (personal college "
                   "basketball ratings site; one fetch a day; "
                   "rankings credited with link back)"),
    "Accept": "text/html,*/*",
}


class _TableParser(HTMLParser):
    """Collect table rows as lists of cell text, plus links
    carrying a tid= team id and script sources, so the trial
    JSON shows what the page actually contains."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self._row = None
        self._cell = None
        self.tid_links = 0
        self.script_srcs = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
        elif tag == "a" and "tid=" in (attr.get("href") or ""):
            self.tid_links += 1
        elif tag == "script" and attr.get("src"):
            self.script_srcs.append(attr["src"])

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            text = " ".join("".join(self._cell).split())
            if self._row is not None:
                self._row.append(text)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def candidate_rankings(rows):
    """Rows whose first cell is a rank 1-365, as
    {rank, cells}. The minimum Ron wants is rank + team;
    whatever else the row carries rides along raw until the
    structure is verified."""
    out = []
    for row in rows:
        if not row:
            continue
        m = re.fullmatch(r"(\d{1,3})\.?", row[0].strip())
        if m and 1 <= int(m.group(1)) <= 365 and len(row) >= 2:
            out.append({"rank": int(m.group(1)), "cells": row})
    return out


def trial(url):
    """One polite fetch. Returns the diagnostic dict; never
    raises."""
    now = datetime.now(CHICAGO)
    result = {
        "source": "Haslametrics",
        "source_url": url,
        "fetched_at_chicago": now.strftime("%Y-%m-%d %I:%M %p CT"),
        "status": None,
        "bytes": 0,
        "error": None,
        "games_through": None,
        "table_rows": 0,
        "tid_links": 0,
        "script_srcs": [],
        "candidate_rankings": 0,
        "rankings": [],
        "sample_rows": [],
    }
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            result["status"] = resp.status
            body = resp.read()
    except urllib.error.HTTPError as e:
        result["status"] = e.code
        result["error"] = f"HTTP {e.code}"
        return result
    except Exception as e:  # timeout, DNS, TLS, anything
        result["error"] = f"{type(e).__name__}: {e}"
        return result
    result["bytes"] = len(body)
    text = body.decode("utf-8", errors="replace")
    m = re.search(r"[Ii]ncludes games through ([^<.]+)", text)
    if m:
        result["games_through"] = " ".join(m.group(1).split())
    parser = _TableParser()
    try:
        parser.feed(text)
    except Exception as e:
        result["error"] = f"parse: {type(e).__name__}: {e}"
        return result
    result["table_rows"] = len(parser.rows)
    result["tid_links"] = parser.tid_links
    result["script_srcs"] = parser.script_srcs[:20]
    rankings = candidate_rankings(parser.rows)
    result["candidate_rankings"] = len(rankings)
    result["rankings"] = rankings
    result["sample_rows"] = parser.rows[:15]
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=URL)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    result = trial(args.url)
    out = Path(args.out)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=1))
    except OSError as e:
        print(f"haslametrics trial: could not write {out}: {e}")
        return 0
    if result["error"]:
        print(f"haslametrics trial: {result['error']} "
              f"(status {result['status']}); site unaffected")
    else:
        print(f"haslametrics trial: HTTP {result['status']}, "
              f"{result['bytes']} bytes, "
              f"{result['table_rows']} table rows, "
              f"{result['candidate_rankings']} candidate "
              f"rankings, games through "
              f"{result['games_through']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
