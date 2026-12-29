#!/usr/bin/env python3
"""Independent post-build validator for the RonPom Predictions page.

Recomputes the page from the raw source files and fails loudly when
the page disagrees, so a quiet bug never goes live silently.

Why independent: Dec 9, 2026, two bugs shipped that only Ron's eyes
caught. (1) Neutral-site flip: on Duquesne @ Robert Morris the books
list Duquesne as home, the code read the Playbook line backwards, so
the Market tile, the Bets/Money bars, and the Pinnacle
bullet were all wrong. (2) Yesterday card: a 3:32 PM build scored
2 early Dec 9 finals, so "latest scored day" became Dec 9 with n=2
and the card read 50.0%, 1 of 2. Both were fixed in build_page.py,
but the fix for a bug in shared code cannot be checked by that same
code. Dec 10, 2026: the Yesterday fix itself was incomplete,
"latest scored date before today" flipped to Dec 9 again on an
intraday rebuild before the daily update scored it, so the
anchor is now the latest COMPLETE scored day (see check_banner).
This script therefore does NOT import build_page.py: it
re-implements the banner, bullet, bar, and Torvik-tracking rules from scratch
and compares them against what the built HTML actually says.
Team-name matching is also independent and strict (every short-name
token must match in order, initials allowed): the page's loose
substring/first-token matcher is itself a known bug source, so
sharing it would let the validator repeat the page's wrong matches.

Usage:
    python3 validate_predictions.py [--html PATH] [--data DIR]
                                     [--today YYYYMMDD]
Defaults: predictions.html and data/ next to this script, today is
the current Chicago date. Exit 0 only if every check passes,
exit 1 otherwise. Prints one line per failure, plus a final
PASS or FAIL summary. Never prints API keys or secrets; there
are none in these files.
"""

import argparse
import csv
import html as html_lib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

# Team-name matching aliases. Copied from the matching rule's data
# table (build_page.py _BETTING_ALIASES), plus two the Dec 9
# live test showed are missing there: "purdue fw" is the Fort
# Wayne Mastodons, "umass" is Massachusetts. (The page's table
# has "n'western st" with an apostrophe, which its own
# normaliser strips before lookup, so that entry is dead there;
# the key is corrected here.)
ALIASES = {
    "kansas city": "umkc", "long island": "liu",
    "ualbany": "albany", "s dakota st": "south dakota",
    "n dakota st": "north dakota",
    "nwestern st": "northwestern",
    "miss valley st": "mississippi valley",
    "uconn": "connecticut",
    "purdue fw": "fort wayne",
    # Dec 9, 2026 matcher fix (same data as the page's fixed
    # table; the matching LOGIC here stays independent): the
    # books spell these out while our shorts abbreviate them.
    "g washington": "gw",
    "ul monroe": "louisiana monroe",
    "ut martin": "martin",
    "ar pine bluff": "arkansas pine bluff",
    "etsu": "east tennessee",
    "fau": "florida atlantic",
    "lmu": "loyola marymount",
    "fgcu": "florida gulf coast",
    "mtsu": "middle tennessee",
    "umass": "massachusetts",
}
# Leading-word abbreviations, expanded to the words the books
# use. Same data as the page's fixed _BETTING_EXPANSIONS table
# (plus "umass" and "gw", which the page covers with aliases);
# the matching logic here is still the strict token-sequence
# rule below, not the page's substring/token rule.
TOKEN_EXPAND = {"umass": ["massachusetts"],
                "gw": ["george", "washington"],
                "mt": ["mount"],
                "s": ["southern"], "n": ["northern"],
                "e": ["eastern"], "w": ["western"],
                "se": ["southeast"], "ne": ["northeast"],
                "nw": ["northwest"], "sw": ["southwest"],
                "nc": ["north", "carolina"],
                "sc": ["south", "carolina"],
                "sf": ["stephen", "f"],
                "c": ["central"], "ca": ["cal"],
                "ga": ["georgia"], "md": ["maryland"],
                "g": ["george"]}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_NUM = {m: i + 1 for i, m in enumerate(MONTHS)}
FULL_MONTHS = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November",
               "December"]


def fmt_date(ds):
    """'20261209' -> 'Dec 9'."""
    return f"{MONTHS[int(ds[4:6]) - 1]} {int(ds[6:8])}"


def parse_date_token(text):
    """'Dec 9' or 'December 9, 2026' -> (year or None, month, day)."""
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2})(?:,\s*(\d{4}))?", text)
    if not m:
        return None
    name, day, year = m.group(1), int(m.group(2)), m.group(3)
    if name in MONTH_NUM:
        month = MONTH_NUM[name]
    elif name in FULL_MONTHS:
        month = FULL_MONTHS.index(name) + 1
    else:
        return None
    return (int(year) if year else None, month, day)


def raw_tokens(s):
    """Lowercase word tokens: apostrophes and dots dropped
    ("St John's" -> "st johns", "A&T" -> "at"), other
    punctuation becomes a word break ("UT-Arlington" ->
    "ut arlington")."""
    s = (s or "").lower().replace("'", "").replace(".", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return s.split()


def name_tokens(s):
    """Word tokens, with "st", "state", and "saint" collapsed
    to one token: position cannot tell them apart ("Michigan
    St Spartans" is State, "Mount St Marys" is Saint), and
    no two D1 teams differ only on State vs Saint with the
    same other words. "umass" is Massachusetts."""
    out = []
    for t in raw_tokens(s):
        if t in ("st", "state", "saint"):
            out.append("st")
        elif t in TOKEN_EXPAND:
            out.extend(TOKEN_EXPAND[t])
        else:
            out.append(t)
    return out


def _tokens_match(short_toks, full_toks):
    """True if every short token matches a full token, in order.

    A short token matches a full token when it is equal to it
    or a prefix of it ("se" matches "southeast", "e" matches
    "eastern"), or when a two-letter token is the initials of
    two consecutive full tokens ("sc" matches "south carolina",
    "nc" matches "north carolina", "sf" matches "stephen f").
    Every token must match: a single short token on its own is
    never enough, which is what stops "SE Missouri" from
    matching the first team name that merely contains "se".
    """
    i = 0
    for t in short_toks:
        matched = False
        while i < len(full_toks):
            f = full_toks[i]
            if f == t or f.startswith(t):
                i += 1
                matched = True
                break
            # Book abbreviation the other way round: the book
            # writes "Chi" where we write "Chicago", "Mich"
            # where we write "Michigan". A full token of 3 or
            # more letters that is a prefix of the short token
            # counts. (2-letter tokens stay out: "st" is
            # handled by the State/Saint expansion instead.)
            if len(f) >= 3 and t.startswith(f):
                i += 1
                matched = True
                break
            if (len(t) == 2 and i + 1 < len(full_toks)
                    and f[0] == t[0]
                    and full_toks[i + 1][0] == t[1]):
                i += 2
                matched = True
                break
            i += 1
        if not matched:
            return False
    return True


def name_matches(short, full):
    """True if a short name identifies a full team name.

    Deliberately NOT the page's rule. The page matches on a
    substring or the first token alone, which is the bug the
    Dec 9 audit found: "SE Missouri" matched any name
    containing "se", "SC State" matched "USC Upstate", and
    "NC A&T" matched nothing because "nc" is not a substring
    of "north carolina". This validator uses the strict
    token rule above, plus the alias table as an alternative,
    so it catches the page's mis-matches instead of repeating
    them. (The page's matcher is being fixed separately; once
    it lands, page and validator should agree.)
    """
    s_toks, f_toks = name_tokens(short), name_tokens(full)
    if not s_toks or not f_toks:
        return False
    if " ".join(s_toks) in " ".join(f_toks):
        return True
    if _tokens_match(s_toks, f_toks):
        return True
    # Phrase alias, looked up on the raw (unexpanded) tokens,
    # because the table's keys use the "st" spelling.
    alias = ALIASES.get(" ".join(raw_tokens(short)))
    if alias and _tokens_match(name_tokens(alias), f_toks):
        return True
    return False


def flip_playbook(game):
    """Return a copy of a Playbook game with home/away swapped.

    Neutral-site games are often listed swapped in the books
    (Dec 9, 2026, Duquesne @ Robert Morris: both books list
    Duquesne as home). Flipping restores our home perspective:
    the line changes sign and the home/away bet and money
    percentages swap. Totals are symmetric and unchanged.
    """
    g = json.loads(json.dumps(game))
    lines = g.get("lines") or {}
    for key in ("spread", "moneyline"):
        sub = lines.get(key) or {}
        if "home" in sub and "away" in sub:
            sub["home"], sub["away"] = sub["away"], sub["home"]
    splits = g.get("splits") or {}
    for sub in splits.values():
        for part in ("bets", "money"):
            d = (sub or {}).get(part) or {}
            if "homePercent" in d and "awayPercent" in d:
                d["homePercent"], d["awayPercent"] = (
                    d["awayPercent"], d["homePercent"])
    g["homeTeamName"], g["awayTeamName"] = (
        g.get("awayTeamName"), g.get("homeTeamName"))
    return g


def dk_to_playbook_game(g):
    """Independent copy of the DraftKings splits adapter
    (Dec 29, 2026): PropLine DK splits, one book's
    customers, converted to the Playbook game shape so the
    panel checks below recompute from whichever source the
    page should show. Missing pieces become None."""
    if not isinstance(g, dict):
        return None
    markets = g.get("markets") or {}

    def sel(market, side):
        for o in markets.get(market) or []:
            if isinstance(o, dict) and o.get("side") == side:
                return o
        return {}

    def num(v):
        return float(v) if isinstance(v, (int, float)) else None

    def pcts(market, side_a, side_b, key_a, key_b):
        a = num(sel(market, side_a).get("bets_pct"))
        b = num(sel(market, side_b).get("bets_pct"))
        ma = num(sel(market, side_a).get("handle_pct"))
        mb = num(sel(market, side_b).get("handle_pct"))
        if a is None and b is not None:
            a = 100 - b
        if b is None and a is not None:
            b = 100 - a
        if ma is None and mb is not None:
            ma = 100 - mb
        if mb is None and ma is not None:
            mb = 100 - ma
        return {"bets": {key_a: a, key_b: b},
                "money": {key_a: ma, key_b: mb}}

    commence = g.get("commence_time") or ""
    total_point = num(sel("total", "over").get("point"))
    if total_point is None:
        total_point = num(sel("total", "under").get("point"))
    return {
        "source": "draftkings",
        "homeTeamName": g.get("home_team") or "",
        "awayTeamName": g.get("away_team") or "",
        "date": commence[:10],
        "startTime": commence,
        "lines": {
            "spread": {
                "home": num(sel("spread", "home").get("point")),
                "away": num(sel("spread", "away").get("point")),
            },
            "total": total_point,
            "totalPrice": {
                "over": num(sel("total", "over").get("price")),
                "under": num(sel("total", "under").get("price")),
            },
            "moneyline": {
                "home": num(sel("moneyline", "home").get("price")),
                "away": num(sel("moneyline", "away").get("price")),
            },
        },
        "splits": {
            "spread": pcts("spread", "home", "away",
                           "homePercent", "awayPercent"),
            "total": pcts("total", "over", "under",
                          "overPercent", "underPercent"),
            "moneyline": pcts("moneyline", "home", "away",
                              "homePercent", "awayPercent"),
        },
    }


def find_playbook(home_short, away_short, games):
    """(game, flipped) for one prediction row, or (None, False).

    Matches by short name against the book's full team names,
    in either home/away order.
    """
    for g in games:
        ht, at = g.get("homeTeamName", ""), g.get("awayTeamName", "")
        if (name_matches(home_short, ht)
                and name_matches(away_short, at)):
            return g, False
        if (name_matches(home_short, at)
                and name_matches(away_short, ht)):
            return flip_playbook(g), True
    return None, False


def find_propline(home_short, away_short, events):
    """PropLine event for one prediction row, or None."""
    for e in events:
        ht, at = e.get("home_team", ""), e.get("away_team", "")
        if ((name_matches(home_short, ht)
                and name_matches(away_short, at))
                or (name_matches(home_short, at)
                    and name_matches(away_short, ht))):
            return e
    return None


def pinnacle_line(home_short, away_short, event):
    """Pinnacle home spread, flipped to home perspective when
    PropLine lists the teams the other way round."""
    if not event:
        return None
    books = event.get("books") or {}
    if "pinnacle" not in books:
        return None
    pin = books["pinnacle"].get("spread_home")
    if pin is None:
        return None
    if (name_matches(away_short, event.get("home_team", ""))
            and not name_matches(home_short, event.get("home_team", ""))):
        pin = -pin
    return pin


BOOKS = (("pinnacle", "Pinnacle"), ("draftkings", "DraftKings"),
         ("fanduel", "FanDuel"), ("betmgm", "BetMGM"))


def expected_book_lines(home_short, away_short, event):
    """Recompute the four saved PropLine books from scratch:
    {label: (spread, total)}, spread in home perspective
    flipped when PropLine lists the teams the other way
    round. Missing pieces are None. Dec 18, 2026, Ron: all
    four books show in the matchup summary grid (spreads)
    and the over/under grid (totals), not just Pinnacle."""
    out = {label: (None, None) for _key, label in BOOKS}
    if not event:
        return out
    books = event.get("books") or {}
    swapped = (name_matches(away_short, event.get("home_team", ""))
               and not name_matches(home_short,
                                    event.get("home_team", "")))
    for key, label in BOOKS:
        book = books.get(key) or {}
        spread = book.get("spread_home")
        if spread is not None:
            spread = float(spread)
            if swapped:
                spread = -spread
        total = book.get("total")
        total = float(total) if isinstance(total, (int, float)) else None
        out[label] = (spread, total)
    return out


def _fav(val, home, away):
    if val is None:
        return "no line"
    val = float(val)
    if abs(val) < 0.05:
        return "pick'em"
    return f"{home if val < 0 else away} by {abs(val):.1f}"


def expected_bullets(model_h, mkt_h, bets_h, money_h, pin, morning,
                     home_short, away_short):
    """Recompute the good/bad/neutral betting points from
    scratch, in rendered order (Good group, Bad group,
    Neutral group, "None." for an empty Good or Bad group).
    Dec 11, 2026: the betting grade and confidence signal
    are gone, every signal is laid out with its numbers."""
    pts = {"good": [], "bad": [], "neutral": []}
    home, away = home_short, away_short
    if model_h is None or mkt_h is None or abs(model_h - float(mkt_h)) < 1.0:
        pts["neutral"].append(
            "Model and market basically agree, so there is no "
            "clear side to judge the betting data against.")
        if bets_h is not None and money_h is not None:
            pts["neutral"].append(
                f"Bets and money: {max(bets_h, 100 - bets_h):.0f}% "
                f"of bets and {max(money_h, 100 - money_h):.0f}% "
                f"of money on {home if bets_h >= 50 else away}.")
        if pin is not None:
            pts["neutral"].append(
                f"Pinnacle: {_fav(pin, home, away)}, market "
                f"{_fav(mkt_h, home, away)}.")
        else:
            pts["neutral"].append("Pinnacle: no line yet.")
        if morning is not None and mkt_h is not None:
            pts["neutral"].append(
                f"Line move: market was {_fav(morning, home, away)} "
                f"this morning, now {_fav(mkt_h, home, away)}.")
    else:
        our_side = "home" if model_h < float(mkt_h) else "away"
        our = home if our_side == "home" else away
        if bets_h is not None and money_h is not None:
            bets_our = bets_h if our_side == "home" else 100 - bets_h
            money_our = money_h if our_side == "home" else 100 - money_h
            gap = money_our - bets_our
            txt = (f"Sharp money: {money_our:.0f}% of money vs "
                   f"{bets_our:.0f}% of bets on {our} (gap {gap:+.0f}).")
            pts["good" if gap >= 5 else "bad" if gap <= -5
                else "neutral"].append(txt)
            if bets_our >= 70:
                pts["bad"].append(
                    f"Public bets: {bets_our:.0f}% on {our}, crowded "
                    f"on our side.")
            elif bets_our <= 30:
                pts["good"].append(
                    f"Public bets: only {bets_our:.0f}% on {our}, "
                    f"we are not with the public.")
            else:
                pts["neutral"].append(
                    f"Public bets: {bets_our:.0f}% on {our}, not "
                    f"crowded either way.")
        else:
            pts["neutral"].append("Bets and money: no splits yet.")
        if pin is not None:
            d_pin = abs(float(pin) - model_h)
            d_mkt = abs(float(mkt_h) - model_h)
            base = (f"Pinnacle: {_fav(pin, home, away)}, model "
                    f"{_fav(model_h, home, away)}, market "
                    f"{_fav(mkt_h, home, away)}")
            if d_pin < d_mkt - 0.05:
                pts["good"].append(base + ", Pinnacle is closer to our model.")
            elif d_pin > d_mkt + 0.5:
                pts["bad"].append(base + ", Pinnacle is further from our model than the market.")
            else:
                pts["neutral"].append(base + ", Pinnacle is with the market.")
        else:
            pts["neutral"].append("Pinnacle: no line yet.")
        if morning is not None:
            base = (f"market was {_fav(morning, home, away)} "
                    f"this morning, now {_fav(mkt_h, home, away)}, "
                    f"model {_fav(model_h, home, away)}")
            if abs(float(mkt_h) - model_h) < abs(float(morning) - model_h) - 0.5:
                pts["good"].append(f"Line moved toward our model: {base}.")
            elif abs(float(mkt_h) - model_h) > abs(float(morning) - model_h) + 0.5:
                pts["bad"].append(f"Line moved away from our model: {base}.")
            else:
                pts["neutral"].append(f"Line has not moved much today: {base}.")
        else:
            pts["neutral"].append("Line move: no morning line to compare.")
    out = []
    for kind in ("good", "bad", "neutral"):
        if kind == "neutral" and not pts[kind]:
            continue
        for t in (pts[kind] or ["None."]):
            out.append((kind, t))
    return out


def latest_snapshot_rows(rows):
    """One row per game: the latest snapshot row for it.

    Independent reimplementation of the page builder's rule
    (Dec 17, 2026 snapshots: predict.py appends intraday
    snapshots to the daily predictions file, so a game
    appears once per snapshot). Rows order by snapshot_at,
    file position breaks ties, legacy rows with no stamp
    sort first. The page must show the latest snapshot per
    game, so the validator checks panels against that row,
    not against a stale morning snapshot.
    """
    best = {}
    for i, r in enumerate(rows):
        key = (r.get("date", ""), r.get("home", ""),
               r.get("away", ""))
        rank = (r.get("snapshot_at") or "", i)
        if key not in best or rank > best[key][0]:
            best[key] = (rank, i, r)
    return [r for _, _, r in sorted(best.values(),
                                     key=lambda t: t[1])]


def render_tipoff(tipoff_iso):
    """ISO tipoff -> 'Wed 07:30 PM' in Chicago time, as the page shows."""
    try:
        dt = datetime.fromisoformat(tipoff_iso.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    ct = dt.astimezone(ZoneInfo("America/Chicago"))
    return ct.strftime("%a %I:%M %p")


class Validator:
    def __init__(self, html_path, data_dir, today):
        self.html_path = Path(html_path)
        self.data_dir = Path(data_dir)
        self.today = today  # YYYYMMDD
        self.failures = []

    def fail(self, msg):
        self.failures.append(msg)
        print(f"FAIL: {msg}")

    def load(self):
        self.html = self.html_path.read_text()
        self.scores = list(csv.DictReader(
            open(self.data_dir / "prediction_scores.csv")))
        pred_files = sorted((self.data_dir).glob("predictions_*.csv"))
        self.pred_file = pred_files[-1] if pred_files else None
        self.pred_rows = []
        if self.pred_file is not None:
            # Latest snapshot per game only (Dec 17, 2026):
            # the file holds every intraday snapshot, the
            # page shows the newest row per game.
            self.pred_rows = latest_snapshot_rows(
                list(csv.DictReader(open(self.pred_file))))
        # Dec 10, 2026: distinct games predicted per date, from
        # every predictions file dated on or before that date.
        # Independent recomputation of the page's completeness
        # rule (see check_banner): a scored day is complete
        # only when most of its predicted games are scored.
        self.pred_counts = {}
        _by_date = {}
        for _pf in pred_files:
            _m = re.search(r"(\d{4})_(\d{2})_(\d{2})", _pf.name)
            if not _m:
                continue
            _pd = "".join(_m.groups())
            for _r in csv.DictReader(open(_pf)):
                _gd = _r.get("date", "")
                if not _gd or _pd > _gd:
                    continue
                _by_date.setdefault(_gd, set()).add(
                    (_r.get("home", ""), _r.get("away", "")))
        self.pred_counts = {d: len(s) for d, s in _by_date.items()}
        pb_dir = self.data_dir / "betting-history" / "playbook_splits"
        dk_dir = (self.data_dir / "betting-history" / "propline"
                  / "dk_splits")
        pp_dir = self.data_dir / "betting-history" / "propline"
        self.pb_files = sorted(pb_dir.glob("*.json")) if pb_dir.exists() else []
        self.dk_files = sorted(dk_dir.glob("*.json")) if dk_dir.exists() else []
        self.pp_files = sorted(pp_dir.glob("*.json")) if pp_dir.exists() else []
        self.pb_latest = []
        self.pp_latest = []
        self.pb_morning = None  # earliest list for the latest day
        # Freshest splits source wins for display (Dec 29,
        # 2026): DraftKings when its latest grab is newer
        # than Playbook's, else Playbook. pb_latest holds
        # the chosen source's games in Playbook shape;
        # splits_source names it for label checks.
        pb_ts = self.pb_files[-1].stem if self.pb_files else ""
        dk_ts = self.dk_files[-1].stem if self.dk_files else ""
        self.splits_source = ("draftkings"
                              if dk_ts and dk_ts > pb_ts
                              else "playbook")
        self.splits_ts = (dk_ts if self.splits_source == "draftkings"
                          else pb_ts)
        chosen_files = (self.dk_files
                        if self.splits_source == "draftkings"
                        else self.pb_files)

        def _games(path):
            payload = json.loads(path.read_text())
            if self.splits_source == "draftkings":
                out = [dk_to_playbook_game(g)
                       for g in payload.get("games", []) or []]
                return [g for g in out if g]
            games = payload.get("data", []) or []
            for g in games:
                if isinstance(g, dict):
                    g.setdefault("source", "playbook")
            return games

        if chosen_files:
            self.pb_latest = _games(chosen_files[-1])
            # Morning line: earliest file on the day of the latest
            # file, and only when there are at least 2 files that day.
            day = chosen_files[-1].stem[:10]
            day_files = [f for f in chosen_files
                         if f.stem.startswith(day)]
            if len(day_files) >= 2:
                self.pb_morning = _games(day_files[0])
        if self.pp_files:
            self.pp_latest = json.loads(self.pp_files[-1].read_text())
            if not isinstance(self.pp_latest, list):
                self.pp_latest = []
        # Ratings rows for the over/under check (Dec 14,
        # 2026): AdjT display and the model-total fallback
        # when the predictions file predates total columns.
        self.ratings = {}
        ratings_path = self.data_dir / "ratings_2026_27.csv"
        if ratings_path.exists():
            for _r in csv.DictReader(open(ratings_path)):
                self.ratings[_r["team"]] = _r
        # Torvik implied spread (Dec 11, 2026): recomputed
        # here from the stored Torvik JSON, independently of
        # build_page.py. Missing file means every panel must
        # show the dash, never a number.
        self.torvik = {}
        tv_path = self.data_dir / "torvik_2026_27.json"
        if tv_path.exists():
            try:
                self.torvik = json.loads(
                    tv_path.read_text()).get("teams", {}) or {}
            except (OSError, ValueError):
                self.fail("torvik: data/torvik_2026_27.json "
                          "exists but cannot be parsed")

    def check_banner(self):
        def cover(r):
            v = r.get("effective_cover")
            return v if v not in (None, "") else r.get("edge_cover")

        rows = [r for r in self.scores if cover(r) not in (None, "")]
        if not rows:
            self.fail("banner: no scored games with a line in "
                      "prediction_scores.csv")
            return
        wins = sum(int(cover(r)) for r in rows)
        # Anchor: latest COMPLETE scored date strictly before
        # today; fall back to the latest overall. Dec 9, 2026
        # fixed "never today". Dec 10, 2026 showed that was
        # not enough: an intraday rebuild before the daily
        # update scored Dec 9 flipped the anchor to the 2
        # early Dec 9 finals (1 of 2). A date is complete
        # when it is at least 2 days old, or when at least
        # 90% of its predicted games are scored with a line.
        _counts = {}
        for _r in rows:
            _counts[_r["game_date"]] = _counts.get(_r["game_date"], 0) + 1
        _today_dt = datetime.strptime(self.today, "%Y%m%d")
        _complete = []
        for _d in sorted(_counts, reverse=True):
            if _d >= self.today:
                continue
            _d_dt = datetime.strptime(_d, "%Y%m%d")
            if (_today_dt - _d_dt).days >= 2:
                _complete.append(_d)
                continue
            _p = self.pred_counts.get(_d, 0)
            if _p == 0 or _counts[_d] >= 0.9 * _p:
                _complete.append(_d)
        past = {r["game_date"] for r in rows if r["game_date"] < self.today}
        anchor = (max(_complete) if _complete else
                  max(past) if past
                  else max(r["game_date"] for r in rows))
        self.anchor = anchor
        end = datetime.strptime(anchor, "%Y%m%d")
        start = (end - timedelta(days=6)).strftime("%Y%m%d")
        recent = [r for r in rows if start <= r["game_date"] <= anchor]
        recent_wins = sum(int(cover(r)) for r in recent)
        yday = [r for r in rows if r["game_date"] == anchor]
        yday_wins = sum(int(cover(r)) for r in yday)

        cards = {}
        for m in re.finditer(
                r'<(?:div|details) class="stat-card">'
                r'(?:<summary>)?<div class="stat-label">'
                r'([^<]+)</div><div class="stat-value">([^<]+)</div>'
                r'<div class="stat-sub">([^<]+)</div>',
                self.html):
            cards[m.group(1).strip()] = (m.group(2).strip(),
                                          m.group(3).strip())

        # All spread picks.
        exp_rate = f"{wins / len(rows):.1%}"
        card = cards.get("All spread picks")
        if card is None:
            self.fail("banner: 'All spread picks' card missing")
        else:
            if card[0] != exp_rate:
                self.fail(f"banner: All spread picks rate is {card[0]}, "
                          f"recomputed {exp_rate}")
            if card[1] != f"{wins} of {len(rows)} games with a line":
                self.fail(f"banner: All spread picks sub is "
                          f"'{card[1]}', recomputed '{wins} of "
                          f"{len(rows)} games with a line'")

        # Last 7 days.
        exp_recent = (f"{recent_wins / len(recent):.1%}"
                      if recent else None)
        card = cards.get("Last 7 days")
        if card is None:
            self.fail("banner: 'Last 7 days' card missing")
        elif exp_recent is not None:
            if card[0] != exp_recent:
                self.fail(f"banner: Last 7 days rate is {card[0]}, "
                          f"recomputed {exp_recent}")
            exp_sub = (f"{recent_wins} of {len(recent)} games with a "
                       f"line, {fmt_date(start)}-{fmt_date(anchor)}")
            if not card[1].startswith(exp_sub):
                self.fail(f"banner: Last 7 days sub is '{card[1]}', "
                          f"recomputed '{exp_sub}...'")

        # Yesterday.
        yday_label = f"Yesterday, {fmt_date(anchor)}"
        card = cards.get(yday_label)
        if card is None:
            found = [k for k in cards if k.startswith("Yesterday")]
            self.fail(f"banner: Yesterday card is '{found[0]}' "
                      f"instead of '{yday_label}'" if found
                      else f"banner: Yesterday card '{yday_label}' missing")
        else:
            exp_y = f"{yday_wins / len(yday):.1%}" if yday else None
            if exp_y is not None and card[0] != exp_y:
                self.fail(f"banner: Yesterday rate is {card[0]}, "
                          f"recomputed {exp_y}")
            exp_sub = f"{yday_wins} of {len(yday)} games with a line"
            if card[1] != exp_sub:
                self.fail(f"banner: Yesterday sub is '{card[1]}', "
                          f"recomputed '{exp_sub}'")
        if anchor >= self.today:
            self.fail(f"banner: anchor date {anchor} is not before "
                      f"today {self.today}")
        # Dec 15, 2026, Ron: the banner is spread only.
        # The over/under card that sat here Dec 14 is
        # gone; OU record lives in its own scoreboard.
        if "Over/under leans" in cards:
            self.fail("banner: 'Over/under leans' card "
                      "shown, banner is spread only")

    def check_ou_scoreboard(self):
        """Over/under scoreboard cards (Dec 14, 2026;
        Dec 15, 2026, Ron: overall, last 7 days, and
        yesterday only, gap and total-error cards removed):
        recompute those three from effective_ou_cover rows
        in the scores file, and fail if a removed card
        reappears. Empty
        state must show the tracking-starts note and no
        scoreboard cards."""
        ou = [r for r in self.scores
              if r.get("effective_ou_cover") not in (None, "")]
        if "Over/under scoreboard" not in self.html:
            self.fail("ou scoreboard: section heading missing")
            return
        cards = {}
        for m in re.finditer(
                r'<(?:div|details) class="stat-card">'
                r'(?:<summary>)?<div class="stat-label">'
                r'([^<]+)</div><div class="stat-value">([^<]+)</div>'
                r'<div class="stat-sub">([^<]+)</div>',
                self.html):
            cards[m.group(1).strip()] = (m.group(2).strip(),
                                          m.group(3).strip())
        if not ou:
            if "Tracking starts Dec 14, 2026. Every scored " \
                    "game logs" not in self.html:
                self.fail("ou scoreboard: empty-state note "
                          "missing")
            for label in ("All OU leans", "OU last 7 days",
                          "OU gap 3+", "OU gap 7+",
                          "Model total error"):
                if label in cards:
                    self.fail(f"ou scoreboard: {label} card "
                              f"shown with no scored totals")
            return
        # Latest complete day, same rule as the banner: at
        # least 2 days old, or 90% of predicted games scored.
        counts = {}
        for r in ou:
            counts[r["game_date"]] = counts.get(r["game_date"], 0) + 1
        today_dt = datetime.strptime(self.today, "%Y%m%d")
        complete = []
        for d in sorted(counts, reverse=True):
            if d >= self.today:
                continue
            if (today_dt - datetime.strptime(d, "%Y%m%d")).days >= 2:
                complete.append(d)
                continue
            pred = self.pred_counts.get(d, 0)
            if pred == 0 or counts[d] >= 0.9 * pred:
                complete.append(d)
        past = [d for d in complete if d < self.today]
        all_dates = {r["game_date"] for r in ou}
        past_all = [d for d in all_dates if d < self.today]
        latest = (max(past) if past else
                  max(past_all) if past_all
                  else max(all_dates))
        start_ds = (datetime.strptime(latest, "%Y%m%d")
                    - timedelta(days=6)).strftime("%Y%m%d")
        def _exp(label, sub_rows, suffix):
            card = cards.get(label)
            if card is None:
                self.fail(f"ou scoreboard: {label} card missing")
                return
            if not sub_rows:
                if card != ("-", "No games yet"):
                    self.fail(f"ou scoreboard: {label} is "
                              f"{card}, recomputed no games")
                return
            wins = sum(int(r["effective_ou_cover"])
                       for r in sub_rows)
            exp = (f"{wins / len(sub_rows):.1%}",
                   f"{wins} of {len(sub_rows)} {suffix}")
            if card != exp:
                self.fail(f"ou scoreboard: {label} is {card}, "
                          f"recomputed {exp}")
        _exp("All OU leans", ou, "games with a total")
        _exp("OU last 7 days",
             [r for r in ou
              if start_ds <= r["game_date"] <= latest],
             f"games, {fmt_date(start_ds)}-{fmt_date(latest)}")
        _exp(f"OU yesterday, {fmt_date(latest)}",
             [r for r in ou if r["game_date"] == latest],
             "games with a total")
        for label in ("OU gap 3+", "OU gap 7+",
                      "Model total error"):
            if label in cards:
                self.fail(f"ou scoreboard: {label} card "
                          "shown, removed Dec 15, 2026")

    def check_signal_scoreboard(self):
        """Betting signals (Dec 14, 2026 cards; Dec 15,
        2026, Ron: cards off the page for now, Signal
        games stays, track_signals.py keeps scoring in
        data/signal_scores.csv). Fail if the cards section
        reappears or Signal games goes missing. Dec 17,
        2026, Ron: signals agreeing with the model are
        highlighted green in Signal games, so fail if that
        legend or style goes missing."""
        if "Signal games" not in self.html:
            self.fail("signals: signal games heading missing")
        if "Green signals agree with the model" not in self.html:
            self.fail("signals: green model-agreement legend missing")
        # Source label (Dec 29, 2026): when splits are shown,
        # the page must name the source, DraftKings or
        # Playbook, so stale and fresh publics never blur.
        if self.pb_latest and not (
                "DraftKings splits" in self.html
                or "Playbook splits" in self.html):
            self.fail("signals: splits source label missing")
        if ".signal-agree" not in self.html:
            self.fail("signals: signal-agree style missing")
        if "<h3>Betting signals</h3>" in self.html:
            self.fail("signals: Betting signals cards shown, "
                      "removed Dec 15, 2026")
        cards = {}
        for m in re.finditer(
                r'<(?:div|details) class="stat-card">'
                r'(?:<summary>)?<div class="stat-label">'
                r'([^<]+)</div><div class="stat-value">([^<]+)</div>'
                r'<div class="stat-sub">([^<]+)</div>',
                self.html):
            cards[m.group(1).strip()] = (m.group(2).strip(),
                                          m.group(3).strip())
        for label in ("Sharp spread gap 10+",
                      "Sharp total gap 10+",
                      "Fade public total 70%+",
                      "Sharp + model agree",
                      "Line moves with public",
                      "Moneyline sharp gap 10+"):
            if label in cards:
                self.fail(f"signals: {label} card shown, "
                          "removed Dec 15, 2026")

    def check_freshness(self):
        m = re.search(
            r"Ratings through ([A-Z][a-z]{2}) (\d+) games, built "
            r"([A-Za-z]+) (\d+), (\d{4}), (\d+):(\d+) (AM|PM) CT",
            self.html)
        if not m:
            self.fail("freshness: could not parse the 'Ratings through "
                      "... built ...' header line")
            return
        rt_month, rt_day = MONTH_NUM[m.group(1)], int(m.group(2))
        built = parse_date_token(f"{m.group(3)} {m.group(4)}, {m.group(5)}")
        if built is None:
            self.fail("freshness: could not parse the build date")
            return
        built_ds = f"{built[0]:04d}{built[1]:02d}{built[2]:02d}"
        if built_ds != self.today:
            self.fail(f"freshness: page was built {built_ds}, "
                      f"today is {self.today}")
        rt_ds = f"{built[0]:04d}{rt_month:02d}{rt_day:02d}"
        anchor = getattr(self, "anchor", None)
        if anchor and rt_ds < anchor:
            self.fail(f"freshness: ratings through {rt_ds} but the "
                      f"latest complete scored day is {anchor}")

    def parse_panels(self):
        """Yield dicts for every matchup panel in the page."""
        parts = self.html.split('<div class="matchup-detail">')
        panels = []
        for chunk in parts[1:]:
            head = re.search(
                r'<p class="matchup-head"><a href="teams/[^"]+">([^<]+)'
                r'</a> @ <a href="teams/[^"]+">([^<]+)</a> &middot; '
                r'([^<]+)</p>', chunk)
            if not head:
                self.fail("panel: matchup-detail block without a "
                          "parseable matchup head")
                continue
            away_short, home_short = (html_lib.unescape(head.group(1)),
                                      html_lib.unescape(head.group(2)))
            tipoff = head.group(3).strip()
            has_grade = ("grade-letter" in chunk
                         or "Betting grade" in chunk
                         or "more confident" in chunk
                         or "less confident" in chunk)
            cells = {}
            for cm in re.finditer(
                    r'<div class="line-label">([^<]+)</div>'
                    r'<div class="line-value">([^<]+)</div>'
                    r'<div class="line-sub">([^<]*)</div>', chunk):
                # First cell with a label wins: the summary
                # Pinnacle cell comes before the Book lines
                # Pinnacle cell, which is parsed separately
                # below and must not overwrite it.
                cells.setdefault(cm.group(1).strip(), (
                    cm.group(2).strip(), cm.group(3).strip()))
            pick = re.search(
                r"<p><strong>Model has ([^<]+) by ([0-9.]+)\.</strong> "
                r"Model gives ([^<]+) a (\d+)% chance to win\.(.*?)</p>",
                chunk)
            no_betting = ("No betting data yet for this game." in chunk)
            bars = {}
            for bm in re.finditer(
                    r'<span style="width:48px;font-weight:700">'
                    r'(Bets|Money)</span>.*?<b>(\d+)%</b><span>on '
                    r'([^<]+)</span>', chunk, re.DOTALL):
                bars[bm.group(1)] = (int(bm.group(2)),
                                      html_lib.unescape(bm.group(3)))
            bullets = []
            for um in re.finditer(
                    r'<div style="padding:3px 0"><span style="color:'
                    r'#[0-9a-f]+;font-weight:700">(&#10003;|&#10007;|'
                    r'&#8226;)</span> ([^<]+)</div>', chunk):
                kind = {"&#10003;": "good", "&#10007;": "bad",
                        "&#8226;": "neutral"}[um.group(1)]
                bullets.append((kind, html_lib.unescape(um.group(2)).strip()))
            ou = re.search(
                r"<p><strong>Over/under:</strong></p>.*?"
                r'<p class="note">([^<]+)</p>', chunk, re.DOTALL)
            panels.append({
                "ou_note": (html_lib.unescape(ou.group(1)).strip()
                            if ou else None),
                "away_short": away_short, "home_short": home_short,
                "tipoff": tipoff, "has_grade": has_grade,
                "cells": cells, "pick": pick, "no_betting": no_betting,
                "bars": bars, "bullets": bullets,
            })
        return panels

    def match_pred_row(self, panel):
        """Find the predictions CSV row for a panel."""
        cands = []
        for r in self.pred_rows:
            if (r.get("away_short") == panel["away_short"]
                    and r.get("home_short") == panel["home_short"]):
                cands.append(r)
        if not cands:
            return None
        for r in cands:
            if render_tipoff(r.get("tipoff", "")) == panel["tipoff"]:
                return r
        if len(cands) == 1:
            return cands[0]
        return None

    def check_panels(self):
        panels = self.parse_panels()
        if not panels:
            self.fail("panels: no matchup panels found in predictions.html")
            return
        print(f"panels: {len(panels)} matchup panels to check")
        for panel in panels:
            name = (f"{panel['away_short']} @ {panel['home_short']} "
                    f"({panel['tipoff']})")
            row = self.match_pred_row(panel)
            if row is None:
                self.fail(f"{name}: no matching row in "
                          f"{self.pred_file.name if self.pred_file else 'predictions file'}")
                continue
            self.check_pick_text(panel, row, name)
            self.check_torvik(panel, row, name)
            self.check_ou(panel, row, name)
            self.check_betting(panel, row, name)

    def check_pick_text(self, panel, row, name):
        pick = panel["pick"]
        if pick is None:
            self.fail(f"{name}: pick paragraph not parseable")
            return
        try:
            margin = float(row["margin"])
            fav = row["home"] if margin >= 0 else row["away"]
            win_pct = int(round(float(row["home_win_prob"]) * 100))
        except (KeyError, TypeError, ValueError):
            self.fail(f"{name}: predictions row missing margin / "
                      f"home_win_prob")
            return
        if (html_lib.unescape(pick.group(1)) != fav
                or abs(float(pick.group(2)) - abs(margin)) > 0.051):
            self.fail(f"{name}: pick says model has "
                      f"{pick.group(1)} by {pick.group(2)}, row says "
                      f"{fav} by {abs(margin):.1f}")
        if (html_lib.unescape(pick.group(3)) != row["home"]
                or int(pick.group(4)) != win_pct):
            self.fail(f"{name}: pick says {pick.group(3)} "
                      f"{pick.group(4)}% to win, row says {row['home']} "
                      f"{win_pct}%")
        tail = pick.group(5) or ""
        if row.get("market_spread"):
            mm = -float(row["market_spread"])
            m_fav = row["home"] if mm >= 0 else row["away"]
            m = re.search(r"Market has ([^<]+) by ([0-9.]+)\.", tail)
            if not m or html_lib.unescape(m.group(1)) != m_fav \
                    or abs(float(m.group(2)) - abs(mm)) > 0.051:
                self.fail(f"{name}: pick market text is "
                          f"'{tail.strip()[:80]}', row says market has "
                          f"{m_fav} by {abs(mm):.1f}")
            if row.get("edge"):
                edge = float(row["edge"])
                e_team = row["home"] if edge >= 0 else row["away"]
                e = re.search(r"Edge ([0-9.]+) to ([^<]+?)\.(?: Torvik|$)", tail)
                if not e or html_lib.unescape(e.group(2)) != e_team \
                        or abs(float(e.group(1)) - abs(edge)) > 0.051:
                    self.fail(f"{name}: pick edge text is "
                              f"'{tail.strip()[:80]}', row says edge "
                              f"{abs(edge):.1f} to {e_team}")

    def check_torvik(self, panel, row, name):
        """Torvik implied spread: recompute from the stored
        Torvik JSON with the model conversion (net difference
        plus 5.33 home court per 100 poss, 0 neutral, scaled
        by average Torvik AdjT / 100) and compare against the
        Torvik cell and the pick-paragraph sentence. Runs for
        every panel, including no-betting-data panels."""
        home, away = row.get("home"), row.get("away")
        h = self.torvik.get(home)
        a = self.torvik.get(away)
        margin = None
        if h and a:
            try:
                hc = 0.0 if row.get("neutral_site") == "True" else 5.33
                margin = ((float(h["net"]) - float(a["net"]) + hc)
                          * (float(h["adjt"]) + float(a["adjt"]))
                          / 2.0 / 100.0)
            except (KeyError, TypeError, ValueError):
                self.fail(f"{name}: Torvik JSON row for {home} or "
                          f"{away} is missing net/adjt")
                return
        # Summary cell, home perspective like Model/Market.
        cell = panel["cells"].get("Torvik")
        if cell is None:
            self.fail(f"{name}: Torvik cell missing")
        elif margin is None:
            if cell[0] != "-":
                self.fail(f"{name}: Torvik cell shows {cell[0]}, "
                          f"recomputed no Torvik data")
        else:
            try:
                shown = float(cell[0])
            except ValueError:
                self.fail(f"{name}: Torvik cell shows '{cell[0]}', "
                          f"recomputed {-margin:+.1f}")
            else:
                if abs(shown - (-margin)) > 0.051:
                    self.fail(f"{name}: Torvik cell shows {shown:+.1f}, "
                              f"recomputed {-margin:+.1f}")
        # Pick paragraph sentence.
        pick = panel["pick"]
        if pick is None:
            return  # already failed in check_pick_text
        tail = pick.group(5) or ""
        if margin is None:
            if "Torvik implied: -." not in tail:
                self.fail(f"{name}: pick tail '{tail.strip()[:80]}' "
                          f"should say 'Torvik implied: -.'")
        elif abs(margin) < 0.05:
            if "Torvik implied: Pick'em." not in tail:
                self.fail(f"{name}: pick tail '{tail.strip()[:80]}' "
                          f"should say Torvik implied Pick'em")
        else:
            fav_short = (row["home_short"] if margin >= 0
                         else row["away_short"])
            m = re.search(r"Torvik implied: ([^<]+) -([0-9.]+)\.",
                          tail)
            if not m or html_lib.unescape(m.group(1)) != fav_short \
                    or abs(float(m.group(2)) - abs(margin)) > 0.051:
                self.fail(f"{name}: pick Torvik text is "
                          f"'{tail.strip()[:80]}', recomputed "
                          f"Torvik implied: {fav_short} "
                          f"-{abs(margin):.1f}")

    def check_ou(self, panel, row, name):
        """Over/under section (Dec 14, 2026): recompute the
        model total, predicted score, market total, Pinnacle
        total, gap wording, expected possessions, and total
        splits from the predictions row, ratings CSV, and
        latest betting files, independently of build_page.py.
        Model total comes from the predictions CSV when
        predict.py wrote it; the fallback (predictions file
        from before Dec 14) recomputes from ratings with
        league average approximated by mean AdjO, mirroring
        the page's documented fallback so an intraday rebuild
        on the morning file still validates. Runs for every
        panel, including no-betting-data panels, because the
        model total and Pinnacle total can exist without a
        Playbook line."""
        hs, aws = panel["home_short"], panel["away_short"]

        def _f(key):
            try:
                return float(row[key]) if row.get(key) else None
            except (TypeError, ValueError):
                return None

        total, home_pts, away_pts, poss = (
            _f("total"), _f("home_pts"), _f("away_pts"),
            _f("expected_poss"))
        if None in (total, home_pts, away_pts, poss):
            hr = self.ratings.get(row.get("home"))
            ar = self.ratings.get(row.get("away"))
            if hr and ar and self.ratings:
                league_o = (sum(float(x["adj_o"])
                                for x in self.ratings.values())
                            / len(self.ratings))
                poss = (float(hr["adj_t"])
                        + float(ar["adj_t"])) / 2.0
                total = poss / 100.0 * (
                    (float(hr["adj_o"]) + float(ar["adj_d"])
                     - league_o)
                    + (float(ar["adj_o"]) + float(hr["adj_d"])
                       - league_o))
                margin = _f("margin") or 0.0
                home_pts = (total + margin) / 2.0
                away_pts = (total - margin) / 2.0
            else:
                total = home_pts = away_pts = poss = None
        # Predicted score must agree with the model margin.
        margin = _f("margin")
        if None not in (home_pts, away_pts, margin):
            if abs((home_pts - away_pts) - margin) > 0.11:
                self.fail(f"{name}: predicted score gap "
                          f"{home_pts - away_pts:.1f} does not "
                          f"match model margin {margin:.1f}")
            if abs((home_pts + away_pts) - total) > 0.11:
                self.fail(f"{name}: predicted score sum "
                          f"{home_pts + away_pts:.1f} does not "
                          f"match model total {total:.1f}")

        game, _flipped = find_playbook(hs, aws, self.pb_latest)
        event = find_propline(hs, aws, self.pp_latest)
        if not self.pb_latest:
            game, event = None, None
        mkt_total, mkt_source, price_txt = None, "", ""
        if game:
            lines = game.get("lines") or {}
            if isinstance(lines.get("total"), (int, float)):
                mkt_total = float(lines["total"])
                mkt_source = ("DraftKings"
                              if game.get("source") == "draftkings"
                              else "Playbook")
                price = lines.get("totalPrice") or {}
                if price.get("over") is not None \
                        and price.get("under") is not None:
                    price_txt = (f"Over {price['over']:+.0f} / "
                                 f"Under {price['under']:+.0f}")
        if mkt_total is None and _f("market_total") is not None:
            mkt_total = _f("market_total")
            mkt_source = "ESPN"
        pin_total = None
        if event:
            books = event.get("books") or {}
            if "pinnacle" in books and isinstance(
                    books["pinnacle"].get("total"), (int, float)):
                pin_total = float(books["pinnacle"]["total"])
        gap = (total - mkt_total if total is not None
               and mkt_total is not None else None)

        if total is not None:
            model_sub = f"{aws} {away_pts:.1f}, {hs} {home_pts:.1f}"
        else:
            model_sub = "No model total"
        mkt_sub = (price_txt + (f" \u00b7 {mkt_source}"
                                if price_txt else mkt_source)
                   if mkt_total is not None else "No total yet")
        if gap is None:
            gap_sub = "No market total to compare"
        elif abs(gap) < 1.0:
            gap_sub = "Model and market basically agree"
        elif gap > 0:
            gap_sub = f"Model leans Over by {gap:.1f}"
        else:
            gap_sub = f"Model leans Under by {abs(gap):.1f}"
        expected = {
            "Model total": (total, model_sub, False),
            "Market total": (mkt_total, mkt_sub, False),
            "Pinnacle total": (
                pin_total,
                "sharp book" if pin_total is not None
                else "No total yet", False),
            "Total gap": (gap, gap_sub, True),
        }
        for _key, _label in BOOKS[1:]:
            _bt = expected_book_lines(hs, aws, event)[_label][1]
            expected[f"{_label} total"] = (
                _bt, "PropLine" if _bt is not None
                else "No total yet", False)
        for label, (value, exp_sub, signed) in expected.items():
            cell = panel["cells"].get(label)
            if cell is None:
                self.fail(f"{name}: {label} cell missing "
                          f"(over/under section)")
                continue
            if value is None:
                if cell[0] != "-":
                    self.fail(f"{name}: {label} cell shows "
                              f"{cell[0]}, recomputed no total")
            else:
                try:
                    shown = float(cell[0])
                except ValueError:
                    self.fail(f"{name}: {label} cell shows "
                              f"'{cell[0]}', recomputed "
                              f"{value:+.1f}" if signed else
                              f"{name}: {label} cell shows "
                              f"'{cell[0]}', recomputed "
                              f"{value:.1f}")
                    continue
                if abs(shown - value) > 0.051:
                    self.fail(f"{name}: {label} cell shows "
                              f"{cell[0]}, recomputed "
                              f"{value:+.1f}" if signed else
                              f"{name}: {label} cell shows "
                              f"{cell[0]}, recomputed "
                              f"{value:.1f}")
            shown_sub = html_lib.unescape(cell[1]).strip()
            if shown_sub != exp_sub:
                self.fail(f"{name}: {label} sublabel is "
                          f"'{shown_sub}', recomputed "
                          f"'{exp_sub}'")

        note = panel.get("ou_note")
        if note is None:
            self.fail(f"{name}: over/under note missing")
            return
        notes = []
        if poss is not None:
            ar = self.ratings.get(row.get("away"))
            hr = self.ratings.get(row.get("home"))
            tempo_txt = ""
            if ar and hr:
                tempo_txt = (f" (AdjT {aws} "
                             f"{float(ar['adj_t']):.1f}, {hs} "
                             f"{float(hr['adj_t']):.1f})")
            notes.append(f"Expected possessions: {poss:.1f}"
                         f"{tempo_txt}.")
        if game:
            sp = ((game.get("splits") or {}).get("total") or {})
            bets_over = (sp.get("bets") or {}).get("overPercent")
            money_over = (sp.get("money") or {}).get("overPercent")
            if bets_over is not None and money_over is not None:
                side = "Over" if bets_over >= 50 else "Under"
                bets_share = (bets_over if side == "Over"
                              else 100 - bets_over)
                money_share = (money_over if side == "Over"
                               else 100 - money_over)
                src = ("DraftKings"
                       if game.get("source") == "draftkings"
                       else "Playbook")
                notes.append(
                    f"Total splits ({src}): "
                    f"{bets_share:.0f}% of bets "
                    f"and {money_share:.0f}% of money on the "
                    f"{side}.")
        notes.append(
            "Model total is expected possessions times each "
            "offense against the other defense. Home court "
            "cancels out of the total. In last season's "
            "walk-forward test the model total was off by "
            "about 14 points on average and its leans covered "
            "49.8% against the closing total, so a gap of a "
            "few points is well inside the noise. No proven "
            "over/under edge yet.")
        exp_note = " ".join(notes)
        if note != exp_note:
            self.fail(f"{name}: over/under note is "
                      f"'{note[:120]}...', recomputed "
                      f"'{exp_note[:120]}...'")

    def check_betting(self, panel, row, name):
        hs, aws = panel["home_short"], panel["away_short"]
        try:
            model_h = -float(row["margin"]) if row.get("margin") else None
        except (TypeError, ValueError):
            model_h = None
        game, _flipped = find_playbook(hs, aws, self.pb_latest)
        event = find_propline(hs, aws, self.pp_latest)
        in_pb = game is not None
        in_pp = event is not None

        if panel["no_betting"]:
            if in_pb:
                self.fail(f"{name}: panel shows 'No betting data yet' "
                          f"but the game is in the latest splits file")
            elif in_pp:
                # PropLine-only is by design, not a bug: the
                # panel is driven by the Playbook file, and
                # PropLine lists games up to 4 days out while
                # Playbook only covers today and tomorrow. A
                # Friday panel with no Playbook line yet is
                # expected to show no betting data. Not a
                # failure, just noted.
                print(f"INFO: {name}: panel shows 'No betting data "
                      f"yet'; game is in the latest PropLine file "
                      f"only (no splits line yet)")
            return
        if not in_pb:
            self.fail(f"{name}: panel shows betting data but the game "
                      f"is not in the latest splits file, cannot "
                      f"recompute it")
            return

        sp = (game.get("splits") or {}).get("spread") or {}
        bets_h = (sp.get("bets") or {}).get("homePercent")
        money_h = (sp.get("money") or {}).get("homePercent")
        line = (game.get("lines") or {}).get("spread") or {}
        mkt_h = line.get("home")
        pin = pinnacle_line(hs, aws, event)
        morning = None
        if self.pb_morning is not None:
            mgame, _f = find_playbook(hs, aws, self.pb_morning)
            if mgame:
                mline = (mgame.get("lines") or {}).get("spread") or {}
                if mline.get("home") is not None:
                    morning = float(mline["home"])

        # No grade, no confidence call (Dec 11, 2026, Ron).
        if panel["has_grade"]:
            self.fail(f"{name}: betting grade or confidence "
                      f"signal is back on the panel")
        book_spreads = expected_book_lines(hs, aws, event)
        for label, value in (("Model", model_h), ("Market", mkt_h),
                             ("Pinnacle", pin),
                             ("DraftKings",
                              book_spreads["DraftKings"][0]),
                             ("FanDuel", book_spreads["FanDuel"][0]),
                             ("BetMGM", book_spreads["BetMGM"][0])):
            cell = panel["cells"].get(label)
            if cell is None:
                self.fail(f"{name}: {label} cell missing")
                continue
            shown = cell[0]
            if value is None:
                if shown != "-":
                    self.fail(f"{name}: {label} cell shows {shown}, "
                              f"recomputed no line")
            else:
                try:
                    shown_f = float(shown)
                except ValueError:
                    self.fail(f"{name}: {label} cell shows '{shown}', "
                              f"recomputed {value:+.1f}")
                    continue
                if abs(shown_f - value) > 0.051:
                    self.fail(f"{name}: {label} cell shows {shown}, "
                              f"recomputed {value:+.1f}")
            # Dec 11, 2026, Ron: Market/Pinnacle sublabels must
            # state who is favored ("Tennessee by 2.5 ·
            # Playbook"), not a bare signed number. Values are
            # home perspective: negative = home favored.
            if label in ("Market", "Pinnacle", "DraftKings",
                         "FanDuel", "BetMGM"):
                market_src = ("DraftKings"
                              if game.get("source") == "draftkings"
                              else "Playbook")
                source = {"Market": market_src,
                          "Pinnacle": "sharp book"}.get(label, "")
                tail = f" \u00b7 {source}" if source else ""
                if value is None:
                    exp_sub = f"No line yet{tail}"
                elif abs(float(value)) < 0.05:
                    exp_sub = f"Pick'em{tail}"
                else:
                    fav = hs if float(value) < 0 else aws
                    exp_sub = (f"{fav} by {abs(float(value)):.1f}"
                               f"{tail}")
                shown_sub = html_lib.unescape(cell[1]).strip()
                if shown_sub != exp_sub:
                    self.fail(f"{name}: {label} sublabel is "
                              f"'{shown_sub}', recomputed "
                              f"'{exp_sub}'")

        # Bars.
        for label, pct_h in (("Bets", bets_h), ("Money", money_h)):
            bar = panel["bars"].get(label)
            if pct_h is None:
                if bar is not None:
                    self.fail(f"{name}: {label} bar shown but no "
                              f"{label.lower()} splits in the data")
                continue
            exp_share = int(pct_h) if pct_h >= 50 else int(100 - pct_h)
            exp_side = hs if pct_h >= 50 else aws
            if bar is None:
                self.fail(f"{name}: {label} bar missing, recomputed "
                          f"{exp_share}% on {exp_side}")
            elif bar[0] != exp_share or bar[1] != exp_side:
                self.fail(f"{name}: {label} bar shows {bar[0]}% on "
                          f"{bar[1]}, recomputed {exp_share}% on {exp_side}")

        # Bullets.
        exp_bullets = expected_bullets(model_h, mkt_h, bets_h, money_h,
                                       pin, morning, hs, aws)
        if panel["bullets"] != exp_bullets:
            self.fail(f"{name}: bullets are {panel['bullets']}, "
                      f"recomputed {exp_bullets}")

    def check_torvik_card(self):
        """Us vs Torvik card vs data/torvik_spread_log.csv
        joined to finals, recomputed from scratch. Forward
        tracking from Dec 11, 2026: same games, same line."""
        log_path = self.data_dir / "torvik_spread_log.csv"
        m = re.search(
            r'data-torvik-logged="(\d+)" data-torvik-scored="(\d+)" '
            r'data-torvik-ats-n="(\d+)" data-torvik-ats-wins="(\d+)" '
            r'data-model-ats-wins="(\d+)"', self.html)
        if not log_path.exists():
            if m:
                self.fail("torvik card shown but no torvik log file")
            return
        log = list(csv.DictReader(open(log_path)))
        if not log:
            return
        if not m:
            self.fail("torvik log exists but Us vs Torvik card missing")
            return
        scores = {(r.get("game_date"), r.get("home"), r.get("away")): r
                  for r in self.scores}
        scored = ats_n = tv_wins = model_wins = 0
        seen = set()
        for r in log:
            key = (r["game_date"], r["home"], r["away"])
            if key in seen:
                self.fail(f"torvik log: duplicate game {key}")
            seen.add(key)
            sc = scores.get(key)
            if not sc or not sc.get("actual_home_margin"):
                continue
            actual = float(sc["actual_home_margin"])
            scored += 1
            line = r.get("market_spread") or sc.get("market_spread") \
                or sc.get("close_spread")
            if line in (None, "") or actual + float(line) == 0:
                continue
            line = float(line)
            ats_n += 1
            covered_home = (actual + line) > 0
            tv_wins += int(((float(r["torvik_margin"]) + line) > 0)
                           == covered_home)
            model_wins += int(((float(r["model_margin"]) + line) > 0)
                              == covered_home)
        shown = tuple(int(x) for x in m.groups())
        exp = (len(log), scored, ats_n, tv_wins, model_wins)
        if shown != exp:
            self.fail(f"torvik card shows logged/scored/ats-n/"
                      f"torvik-wins/model-wins {shown}, "
                      f"recomputed {exp}")
        # Dec 15, 2026: the card is two boxes, Us and Torvik,
        # big ATS % with the record under it. Check what is
        # actually shown, not just the data attributes.
        for label, wins in (("Us", model_wins),
                            ("Torvik", tv_wins)):
            box = re.search(
                r'<div class="stat-label">' + label +
                r'</div><div class="stat-value">([\d.]+%|-)</div>'
                r'<div class="stat-sub">(\d+) of (\d+) '
                r'against the spread</div>', self.html)
            if not box:
                self.fail(f"torvik card: {label} box missing")
                continue
            pct = f"{wins / ats_n:.1%}" if ats_n else "-"
            shown_box = (box.group(1), int(box.group(2)),
                         int(box.group(3)))
            if shown_box != (pct, wins, ats_n):
                self.fail(f"torvik card: {label} box shows "
                          f"{shown_box}, recomputed "
                          f"{(pct, wins, ats_n)}")
        if shown == exp:
            print(f"torvik card: {exp[0]} logged, {exp[1]} scored, "
                  f"ATS us {model_wins}/{ats_n}, "
                  f"Torvik {tv_wins}/{ats_n}")

    def check_live(self):
        """Live scoreboard page checks (Dec 18, 2026).

        Independent of live_page.py: the embedded fallback payload
        must hold exactly the latest-snapshot games from the
        newest predictions file, recomputed in load(), and the
        page must carry the ESPN endpoint, the 30 second refresh,
        and its own nav link. No grade or confidence language:
        Ron killed both Dec 11, and cover status on Live is plain
        arithmetic only. Both scheduled paths rebuild live.html
        before validating (full build daily, --predictions-only
        intraday), so a missing or stale page here is a real
        failure, not a scheduling artifact.
        """
        live_path = self.html_path.parent / "live.html"
        if not live_path.exists():
            self.fail("live: live.html missing after build")
            return
        live = live_path.read_text()
        if 'href="live.html"' not in live:
            self.fail("live: nav link to live.html missing")
        elif ('href="predictions.html"' in live and
              live.index('href="live.html"') >
              live.index('href="predictions.html"')):
            # Dec 18, 2026, Ron: Live is third in line, before
            # Predictions, in the nav and the hub cards.
            self.fail("live: nav order must put Live before "
                      "Predictions")
        if ("site.api.espn.com/apis/site/v2/sports/basketball/"
                "mens-college-basketball/scoreboard") not in live:
            self.fail("live: ESPN scoreboard endpoint missing")
        if "30000" not in live or "30 seconds" not in live:
            self.fail("live: 30 second refresh missing")
        # Dec 18, 2026, Ron: live recalculated spread and total
        # on in-progress cards, plus tap-in matchup details
        # loaded from the current Predictions page.
        for marker in ("Live model:", "liveProjection",
                       "projected final", "Matchup details",
                       "data-matchup-toggle",
                       "extractMatchupDetail",
                       # Dec 18, 2026, Ron: hide button at the
                       # bottom of an expanded panel too, so
                       # collapsing does not mean scrolling
                       # back to the top of the card.
                       "Hide matchup details",
                       "data-matchup-hide-bottom",
                       "matchup-toggle-bottom",
                       "hideMatchupButton"):
            if marker not in live:
                self.fail(f"live: recalc marker {marker!r} missing")
        # Dec 18, 2026, Ron: in-progress card border follows
        # the spread pace, green on pace and red short, and
        # the Spread and Total pace lines are labeled and
        # each colored by their own pace, so it is clear
        # which pick a color belongs to.
        for marker in ("pace-cover", "pace-short", "paceClass",
                       "green border", "red border",
                       "border follows", "spread pace",
                       "Spread: projected", "Over lean",
                       "Under lean", "totalPaceCushion",
                       # Final cards carry the same two
                       # labeled lines, colored by result,
                       # graded like the record boxes.
                       "Spread: covered by",
                       "Spread: missed covering by",
                       " hit", " missed",
                       "finalSpreadText", "finalTotalText"):
            if marker not in live:
                self.fail(f"live: pace color marker {marker!r} "
                          "missing")
        # Dec 18, 2026, Ron: today record boxes at the top,
        # spread and over/under, finals graded against the
        # saved pregame line, labeled as such so it is never
        # confused with official morning-line scoring.
        for marker in ("Spread today", "Over/under today",
                       "vs saved pregame line", "dailyRecord",
                       "live-record"):
            if marker not in live:
                self.fail(f"live: record box marker {marker!r} "
                          "missing")
        # Dec 21, 2026, Ron: ESPN-style date strip with a
        # calendar jump, the selected date in the URL, record
        # boxes relabeling to the selected date, and matchup
        # details gated to the current Predictions slate, so a
        # rebuild cannot silently drop the date picker.
        for marker in ("live-datestrip", "data-live-date",
                       "live-date-input", "Jump to date",
                       "URLSearchParams", "replaceState",
                       "selectDate", "recordLabel",
                       "matchupAllowed", "showProjected"):
            if marker not in live:
                self.fail(f"live: date strip marker {marker!r} "
                          "missing")
        # Dec 23, 2026, Ron: Live sorts most recent first
        # (in progress, then upcoming, then finals), then by
        # lowest combined team rank inside each group, so a
        # rebuild cannot silently drop back to tip-time order.
        for marker in ("combinedRank", "sortEvents",
                       "fetchRanks", "ratings_2026_27.csv",
                       "combined team rank"):
            if marker not in live:
                self.fail(f"live: sort marker {marker!r} missing")
        if re.search(r"\bgrade\b|\bconfidence\b", live, re.I):
            self.fail("live: grade/confidence language present")
        m = re.search(r"var LIVE_EMBEDDED = (\{.*?\});</script>",
                      live, re.S)
        if not m:
            self.fail("live: embedded predictions payload missing")
            return
        try:
            payload = json.loads(m.group(1))
        except ValueError:
            self.fail("live: embedded payload is not valid JSON")
            return
        games = payload.get("games")
        if not isinstance(games, list):
            self.fail("live: embedded payload has no games list")
            return
        if len(games) != len(self.pred_rows):
            self.fail(
                f"live: embedded payload holds {len(games)} games, "
                f"latest-snapshot predictions recomputed as "
                f"{len(self.pred_rows)}")
            return
        bad = [g for g in games
               if not g.get("home") or not g.get("away")]
        if bad:
            self.fail(f"live: {len(bad)} embedded games missing "
                      "home/away")
            return
        print(f"live: live.html present, {len(games)} embedded "
              "predictions, ESPN refresh wired")

    def run(self):
        self.load()
        self.check_banner()
        self.check_ou_scoreboard()
        self.check_signal_scoreboard()
        self.check_freshness()
        self.check_panels()
        self.check_torvik_card()
        self.check_live()
        if self.failures:
            print(f"VALIDATE FAIL: {len(self.failures)} failure(s)")
            return 1
        print("VALIDATE PASS")
        return 0


def main(argv=None):
    here = Path(__file__).resolve().parent
    today_ct = datetime.now(ZoneInfo("America/Chicago")).strftime("%Y%m%d")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--html", default=str(here / "predictions.html"))
    ap.add_argument("--data", default=str(here / "data"))
    ap.add_argument("--today", default=today_ct,
                    help="Chicago date YYYYMMDD, default today")
    args = ap.parse_args(argv)
    v = Validator(args.html, args.data, args.today)
    return v.run()


if __name__ == "__main__":
    sys.exit(main())
