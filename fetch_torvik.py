#!/usr/bin/env python3
"""Fetch Bart Torvik T-Rank ratings for display on RonPom.

Dec 11, 2026, Ron's ask: Torvik replaces the hand-recorded
KenPom column because Torvik updates daily on his own and KP
did not. Source is Torvik's free public CSV (no key, no
login): https://barttorvik.com/2027_team_results.csv

Display/comparison only. Nothing here feeds our ratings,
predictions, spread picks, the betting grade, or the paper
portfolio. The model stays pure, same rule the KP column had.

Fail-soft by design: on any fetch, validation, or mapping
failure this script prints a clear warning, leaves the
previous data/torvik_2026_27.json untouched, and exits 0, so
Torvik can never block the morning daily update. The site
then shows yesterday's Torvik file with its fetched_at date.

Name matching is strict (Dec 11, 2026 lesson from the betting
matcher: first-token-only matching caused NC State / North
Florida false matches and a failed daily run). A Torvik name
must match every token, in order, as the leading tokens of
exactly one of our team names (mascot tokens after that are
ignored), or be in the hand map below. Prefix candidates that
fit more than one team are disambiguated by overall W-L
(Torvik record vs our games file, allowing Torvik to be one
game ahead or behind from fetch timing); if that still does
not leave exactly one team, the Torvik row is left unmapped
and reported, never guessed. Unmapped teams show a dash.

Usage: python3 fetch_torvik.py [--url URL] [--out PATH]
"""

import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
DATA = HERE / "data"
URL = "https://barttorvik.com/2027_team_results.csv"
OUT = DATA / "torvik_2026_27.json"
CHICAGO = ZoneInfo("America/Chicago")
HEADERS = {
    # barttorvik.com sometimes 403s programmatic agents.
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0.0.0 Safari/537.36"),
    "Accept": "text/csv,text/plain,*/*",
}

SAINT_NAMES = {
    "st johns", "st bonaventure", "st thomas",
    "mount st marys", "saint peters", "st peters",
}

# Keys are normalized Torvik names that the strict matcher
# cannot see through (abbreviations, truncations, renames).
# Same conventions as map_kenpom.py's hand map, since Torvik
# and KenPom shorten names the same way.
HAND_MAP = {
    "fiu": "Florida International Panthers",
    "csun": "Cal State Northridge Matadors",
    "liu": "Long Island University Sharks",
    "siue": "SIU Edwardsville Cougars",
    "iu indy": "IU Indianapolis Jaguars",
    "loyola md": "Loyola Maryland Greyhounds",
    "texas am corpus chris": "Texas A&M-Corpus Christi Islanders",
    "southeastern louisiana": "SE Louisiana Lions",
    "cal state bakersfield": "Cal State Bakersfield Roadrunners",
    "cal state fullerton": "Cal State Fullerton Titans",
    "cal baptist": "California Baptist Lancers",
    "southeast missouri": "Southeast Missouri State Redhawks",
    "mississippi": "Ole Miss Rebels",
    "connecticut": "UConn Huskies",
    "american": "American University Eagles",
    "queens": "Queens University Royals",
    "navy": "Navy Midshipmen",
    "miami fl": "Miami Hurricanes",
    "illinois chicago": "UIC Flames",
    "nebraska omaha": "Omaha Mavericks",
    "albany": "UAlbany Great Danes",
    "appalachian state": "App State Mountaineers",
    "tennessee martin": "UT Martin Skyhawks",
    "louisiana monroe": "UL Monroe Warhawks",
    "usc upstate": "South Carolina Upstate Spartans",
    "penn": "Pennsylvania Quakers",
    "umkc": "Kansas City Roos",
    "kansas city": "Kansas City Roos",
    "central connecticut": "Central Connecticut State Blue Devils",
    "gardner webb": "Gardner-Webb Runnin' Bulldogs",
    "saint francis": "Saint Francis Red Flash",
    "st francis pa": "Saint Francis Red Flash",
    "saint francis pa": "Saint Francis Red Flash",
    "fairleigh dickinson": "Fairleigh Dickinson Knights",
    "north carolina at": "North Carolina A&T Aggies",
    "nc at": "North Carolina A&T Aggies",
    "prairie view am": "Prairie View A&M Panthers",
    "florida am": "Florida A&M Rattlers",
    "alabama am": "Alabama A&M Bulldogs",
    "texas am": "Texas A&M Aggies",
    "army": "Army Black Knights",
    "air force": "Air Force Falcons",
    "the citadel": "Citadel Bulldogs",
    "citadel": "Citadel Bulldogs",
    "vmi": "VMI Keydets",
    "unc asheville": "UNC Asheville Bulldogs",
    "unc greensboro": "UNC Greensboro Spartans",
    "unc wilmington": "UNC Wilmington Seahawks",
    "east tennessee state": "East Tennessee State Buccaneers",
    "etsu": "East Tennessee State Buccaneers",
    "middle tennessee": "Middle Tennessee Blue Raiders",
    "western kentucky": "Western Kentucky Hilltoppers",
    "florida atlantic": "Florida Atlantic Owls",
    "florida gulf coast": "Florida Gulf Coast Eagles",
    "loyola chicago": "Loyola Chicago Ramblers",
    "loyola marymount": "Loyola Marymount Lions",
    "saint marys": "Saint Mary's Gaels",
    "st marys": "Saint Mary's Gaels",
    "san jose state": "San José State Spartans",
    "hawaii": "Hawai'i Rainbow Warriors",
    "southern illinois": "Southern Illinois Salukis",
    "siu edwardsville": "SIU Edwardsville Cougars",
    "illinois state": "Illinois State Redbirds",
    "indiana state": "Indiana State Sycamores",
    "missouri state": "Missouri State Bears",
    "wright state": "Wright State Raiders",
    "youngstown state": "Youngstown State Penguins",
    "cleveland state": "Cleveland State Vikings",
    "green bay": "Green Bay Phoenix",
    "milwaukee": "Milwaukee Panthers",
    "detroit mercy": "Detroit Mercy Titans",
    "purdue fort wayne": "Purdue Fort Wayne Mastodons",
    "fort wayne": "Purdue Fort Wayne Mastodons",
    "robert morris": "Robert Morris Colonials",
    "northern kentucky": "Northern Kentucky Norse",
    "oakland": "Oakland Golden Grizzlies",
    "iupui": "IU Indianapolis Jaguars",
    "iu indianapolis": "IU Indianapolis Jaguars",
    # Dec 11, 2026 first live run: these Torvik names are the
    # exact school name, but they are also a leading-token
    # prefix of a sibling school (Arizona / Arizona State,
    # Utah / Utah State, Southern / Southern Miss...), so the
    # strict matcher left them unmapped when the W-L check
    # could not separate them (local games file was 5 days
    # stale). Each entry below is the school Torvik means by
    # that exact name; the sibling keeps its own full name.
    "arizona": "Arizona Wildcats",
    "colorado": "Colorado Buffaloes",
    "florida": "Florida Gators",
    "iowa": "Iowa Hawkeyes",
    "montana": "Montana Grizzlies",
    "northwestern": "Northwestern Wildcats",
    "tennessee": "Tennessee Volunteers",
    "utah": "Utah Utes",
    "southern": "Southern Jaguars",
    "new orleans": "LSU New Orleans Privateers",
    "grambling state": "Grambling Tigers",
    "mcneese state": "McNeese Cowboys",
    "nicholls state": "Nicholls Colonels",
    "sam houston state": "Sam Houston Bearkats",
    # Same prefix-sibling pattern, caught on the Dec 11
    # daily run when current W-L still could not separate
    # them (Torvik records include non-D1 games ours may
    # not): Alabama / Alabama A&M, Georgia / Georgia State,
    # North Carolina / North Carolina A&T.
    "alabama": "Alabama Crimson Tide",
    "georgia": "Georgia Bulldogs",
    "north carolina": "North Carolina Tar Heels",
}


def _fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c))


def _expand_st(toks):
    out = []
    for i, t in enumerate(toks):
        if t == "st":
            prefix = " ".join(toks[:i + 1])
            if any(s == prefix or s.startswith(prefix + " ")
                   for s in SAINT_NAMES):
                out.append("saint")
            else:
                out.append("state")
        else:
            out.append(t)
    return out


def norm_tokens(name):
    """Normalized word tokens: accents folded, apostrophes and
    dots dropped, & dropped, other punctuation is a word
    break, St. expanded to State or Saint."""
    s = _fold(name).lower().replace(".", "").replace("&", "")
    s = s.replace("'", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return _expand_st(s.split())


def norm(name):
    return " ".join(norm_tokens(name))


def our_teams():
    path = DATA / "ratings_2026_27.csv"
    with open(path, newline="") as f:
        return [r["team"] for r in csv.DictReader(f)]


def our_records():
    """Overall W-L per team from our games file (all games,
    not D1 only, to match Torvik's record column)."""
    wl = {}
    try:
        games = json.loads((DATA / "games_2026_27.json").read_text())
    except (OSError, ValueError):
        return wl
    for g in games:
        hs, as_ = g.get("home_score") or 0, g.get("away_score") or 0
        if hs == 0 and as_ == 0:
            continue
        for team, scored, allowed in ((g["home"], hs, as_),
                                      (g["away"], as_, hs)):
            w, l = wl.get(team, (0, 0))
            if scored > allowed:
                w += 1
            elif allowed > scored:
                l += 1
            wl[team] = (w, l)
    return wl


def _record_ok(torvik_rec, our_rec):
    """Torvik record agrees with ours, allowing one game of
    fetch-timing difference either way, no contradiction."""
    if our_rec is None or torvik_rec is None:
        return False
    tw, tl = torvik_rec
    ow, ol = our_rec
    if (tw, tl) == (ow, ol):
        return True
    if tw + tl == ow + ol + 1 and tw >= ow and tl >= ol:
        return True
    if ow + ol == tw + tl + 1 and ow >= tw and ol >= tl:
        return True
    return False


def map_teams(rows, teams, records):
    """Strict one-to-one mapping Torvik row -> our team name.

    Returns (mapped, unmapped_torvik, unmapped_ours) where
    mapped is {our_name: row}. Anything ambiguous is left
    unmapped and reported, never guessed."""
    our_toks = {t: norm_tokens(t) for t in teams}
    mapped = {}
    used = set()
    unmapped = []
    # Hand map first, then exact leading-token matches, so a
    # hand-mapped team cannot be stolen by a prefix match.
    ordered = sorted(rows, key=lambda r: norm(r["team"]) not in HAND_MAP)
    for row in ordered:
        tname = (row.get("team") or "").strip()
        key = norm(tname)
        target = None
        if key in HAND_MAP and HAND_MAP[key] in our_toks:
            target = HAND_MAP[key]
        else:
            toks = norm_tokens(tname)
            cands = [t for t in teams
                     if our_toks[t][:len(toks)] == toks]
            if len(cands) == 1:
                target = cands[0]
            elif len(cands) > 1:
                rec = row.get("_record")
                ok = [t for t in cands
                      if _record_ok(rec, records.get(t))]
                if len(ok) == 1:
                    target = ok[0]
        if target is None or target in used:
            unmapped.append(tname)
            continue
        used.add(target)
        mapped[target] = row
    unmapped_ours = [t for t in teams if t not in used]
    return mapped, unmapped, unmapped_ours


def parse_csv(text):
    """Parse and validate the Torvik CSV. Raises ValueError
    with a plain message on anything unexpected."""
    if "<html" in text[:500].lower():
        raise ValueError("response is HTML, not CSV (blocked?)")
    reader = csv.DictReader(io.StringIO(text))
    fields = [f.strip().lower() for f in (reader.fieldnames or [])]
    need = {"rank", "team", "conf", "record", "adjoe", "adjde",
            "barthag", "adjt", "wab"}
    if not need.issubset(set(fields)):
        raise ValueError(f"CSV header {fields} missing "
                         f"{sorted(need - set(fields))}")
    rows = []
    for raw in reader:
        r = {(k or "").strip().lower(): (v or "").strip()
             for k, v in raw.items() if k}
        if not r.get("team"):
            continue
        try:
            rank = int(float(r["rank"]))
            adjoe = float(r["adjoe"])
            adjde = float(r["adjde"])
            barthag = float(r["barthag"])
            adjt = float(r["adjt"])
            wab = float(r["wab"]) if r.get("wab") else None
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"unparseable row for {r.get('team')!r}")
        if not (70 <= adjoe <= 150 and 70 <= adjde <= 150):
            raise ValueError(f"{r['team']}: AdjO/AdjD out of range "
                             f"{adjoe}/{adjde}")
        if not (0.0 <= barthag <= 1.0):
            raise ValueError(f"{r['team']}: barthag {barthag} out of range")
        if not (55 <= adjt <= 85):
            raise ValueError(f"{r['team']}: AdjT {adjt} out of range")
        if wab is not None and not (-20 <= wab <= 20):
            raise ValueError(f"{r['team']}: WAB {wab} out of range")
        rec = None
        m = re.match(r"^(\d+)-(\d+)$", r.get("record", ""))
        if m:
            rec = (int(m.group(1)), int(m.group(2)))
        rows.append({
            "rank": rank, "team": r["team"], "conf": r.get("conf", ""),
            "record": r.get("record", ""), "_record": rec,
            "adjoe": adjoe, "adjde": adjde,
            "net": round(adjoe - adjde, 3),
            "barthag": barthag, "adjt": adjt, "wab": wab,
        })
    if not (340 <= len(rows) <= 380):
        raise ValueError(f"expected about 365 D1 rows, got {len(rows)}")
    ranks = sorted(r["rank"] for r in rows)
    if ranks != list(range(1, len(rows) + 1)):
        raise ValueError("ranks are not 1..N with no gaps/dupes")
    names = [norm(r["team"]) for r in rows]
    if len(set(names)) != len(names):
        raise ValueError("duplicate Torvik team names")
    return rows


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default=URL)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    out_path = Path(args.out)
    try:
        rows = parse_csv(fetch(args.url))
        teams = our_teams()
        mapped, unmapped_t, unmapped_o = map_teams(
            rows, teams, our_records())
        if len(mapped) < 340:
            raise ValueError(
                f"only {len(mapped)} of {len(rows)} Torvik teams "
                f"mapped to our names; refusing to overwrite the "
                f"previous file with a mostly-unmapped one")
        now = datetime.now(CHICAGO)
        payload = {
            "source": "Bart Torvik T-Rank, free public CSV",
            "source_url": args.url,
            "season": "2026-27",
            "fetched_at": now.isoformat(),
            "fetched_at_chicago": now.strftime("%b %-d, %Y, %-I:%M %p CT"),
            "note": ("Display/comparison only. Torvik ratings do "
                     "not feed our ratings, predictions, picks, "
                     "betting grade, or paper portfolio."),
            "torvik_rows": len(rows),
            "mapped_count": len(mapped),
            "unmapped_torvik": sorted(unmapped_t),
            "unmapped_ours": sorted(unmapped_o),
            "teams": {
                team: {k: row[k] for k in
                       ("rank", "team", "conf", "record", "adjoe",
                        "adjde", "net", "barthag", "adjt", "wab")}
                for team, row in sorted(mapped.items())
            },
        }
        tmp = out_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=1) + "\n")
        os.replace(tmp, out_path)
        print(f"torvik: fetched {len(rows)} rows, mapped "
              f"{len(mapped)}/{len(teams)} of our teams, "
              f"unmapped Torvik {sorted(unmapped_t)}, "
              f"unmapped ours {sorted(unmapped_o)}")
        top5 = sorted(mapped.items(), key=lambda kv: kv[1]["rank"])[:5]
        print("torvik top 5: " + ", ".join(
            f"{r['rank']}. {t} (net {r['net']:+.1f})" for t, r in top5))
        return 0
    except Exception as e:  # fail-soft, never block the daily update
        print(f"WARNING: Torvik fetch failed ({e}); keeping the "
              f"previous {out_path.name} untouched. The site "
              f"will show the last good Torvik file.",
              file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main())
