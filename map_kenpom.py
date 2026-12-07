"""Map hand-recorded KenPom ranks (kenpom_hand_recorded.py) to our
team names, with validation. Writes data/kenpom_2026_27.json.

Matching: normalized names (accents folded, apostrophes dropped,
St. -> State except a Saint list, N.C. -> NC, & dropped), exact
match on the team short name (name minus mascot), then token-prefix
match either way. Every match is cross-checked against overall
W-L from our games file; conference is only a recorded note,
because KP's conference labels reflect real 2026-27 moves
(Gonzaga/Utah St./San Diego St./Boise St./Colorado St./Fresno St./
Oregon St./Washington St./Texas St. to the Pac-12, Missouri St.
to CUSA, UMass to the MAC, and more) that our ESPN conference
labels lag. Anything ambiguous or mismatched is left unmapped
and reported, never guessed.
"""
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from kenpom_hand_recorded import KP_ROWS  # noqa: E402

KP_CONF = {
    "B12": "Big 12", "B10": "Big Ten", "SEC": "SEC", "ACC": "ACC",
    "BE": "Big East", "P12": "Pac-12", "MWC": "Mountain West",
    "A10": "A-10", "Amer": "American", "WCC": "WCC", "CUSA": "CUSA",
    "MVC": "MVC", "Horz": "Horizon", "MAC": "MAC", "BSky": "Big Sky",
    "BW": "Big West", "CAA": "CAA", "SB": "Sun Belt",
    "Slnd": "Southland", "OVC": "OVC", "MEAC": "MEAC",
    "SWAC": "SWAC", "PL": "Patriot", "Ivy": "Ivy", "NEC": "NEC",
    "MC": "MAAC", "AE": "America East", "ASun": "ASUN",
    "UAC": "WAC", "SC": "SoCon", "Sum": "Summit",
    "BSth": "Big South",
}

SAINT_NAMES = {
    "st johns", "st bonaventure", "st thomas",
    "mount st marys", "saint peters", "st peters",
}

# Keys are normalized KP names. For abbreviations and truncations
# the automatic matcher cannot see through.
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
}


def _fold(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def _expand_st(toks):
    out = []
    for i, t in enumerate(toks):
        if t == "st":
            # "St." is Saint at the start (St. John's) or in a
            # Saint name (Mount St. Mary's); everywhere else it
            # is State (Utah St., Texas St., Cal St. Fullerton).
            # A Saint name is one that starts with the tokens up
            # to and including this "st".
            prefix = " ".join(toks[:i + 1])
            if any(s == prefix or s.startswith(prefix + " ")
                   for s in SAINT_NAMES):
                out.append("saint")
            else:
                out.append("state")
        else:
            out.append(t)
    return out


def norm(name):
    s = _fold(name).lower().replace(".", "").replace("&", "").replace("'", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return " ".join(_expand_st(s.split(" ")))


CONF_ALIAS = {
    # Our ESPN conference label -> KP's label for the same league.
    "UAC": "WAC", "Atlantic Sun": "ASUN",
    "Am. East": "America East", "Metro": "MAAC",
}


def conf_match(kp_label, our_label):
    return kp_label == our_label or CONF_ALIAS.get(our_label) == kp_label


def wl_match(kp_w, kp_l, ow, ol):
    """Exact, or KP exactly one game ahead (a Dec 6 game that
    tipped after our build), with no contradiction."""
    if ow is None:
        return False
    if (kp_w, kp_l) == (ow, ol):
        return True
    return kp_w + kp_l == ow + ol + 1 and kp_w >= ow and kp_l >= ol


def main():
    ratings = list(csv.DictReader(open(DATA / "ratings_2026_27.csv")))
    # Conference per team, from the Ratings page table (the table
    # moved off index.html when the site split into pages Dec 2).
    html = (HERE / "ratings.html").read_text()
    conf_by_team = {}
    for m in re.finditer(
            r'<a class="team-page-link" href="teams/[^"]+">([^<]+)</a></td>'
            r'<td data-v="[^"]*">([^<]+)</td>', html):
        conf_by_team[m.group(1)] = m.group(2)
    games = json.loads((DATA / "games_2026_27.json").read_text())
    wl = {}
    for g in games:
        if g.get("home_score") == 0 and g.get("away_score") == 0:
            continue
        for team, scored, allowed in (
                (g["home"], g["home_score"], g["away_score"]),
                (g["away"], g["away_score"], g["home_score"])):
            w, l = wl.get(team, (0, 0))
            if scored > allowed:
                w += 1
            else:
                l += 1
            wl[team] = (w, l)

    our_names = [r["team"] for r in ratings]
    our_norm = {t: norm(t) for t in our_names}
    used = set()
    mapped = {}
    problems = []
    conf_notes = []
    wl_notes = []

    for rank, kp_name, kp_conf, w, l in KP_ROWS:
        key = norm(kp_name)
        target = HAND_MAP.get(key)
        if target:
            cands = [target] if target in our_norm else []
            if not cands:
                problems.append((rank, kp_name, "hand map target not a team: " + target))
                continue
        else:
            # Candidates: teams whose full normalized name starts
            # with the KP name as a token prefix ("illinois" is a
            # prefix of both Illinois and Illinois State; "texas
            # tech" only of Texas Tech; "sam houston" only of
            # Sam Houston because KP spells it "Sam Houston St."
            # and our name drops the State).
            kt = key.split(" ")
            cands = [t for t in our_names
                     if our_norm[t].split(" ")[:len(kt)] == kt]
            # Reverse direction for names where OUR short form is
            # a prefix of the KP name (Sam Houston, Grambling):
            # those are covered by the prefix rule only when the
            # KP name is longer, so check our name-minus-mascot
            # as a prefix of the KP name.
            if not cands:
                for t in our_names:
                    toks = our_norm[t].split(" ")
                    short = " ".join(toks[:-1])
                    if key.startswith(short + " "):
                        cands.append(t)
            cands = sorted(set(cands))
        if not cands:
            problems.append((rank, kp_name, "0 candidates"))
            continue
        # Disambiguate by W-L, then by name, then by conference.
        ow = {t: wl.get(t, (None, None)) for t in cands}
        by_wl = [t for t in cands if wl_match(w, l, *ow[t])]
        if not by_wl:
            problems.append((rank, kp_name,
                             f"{len(cands)} candidates, none match W-L "
                             f"KP {w}-{l}: {[(t, ow[t]) for t in cands]}"))
            continue
        # Prefer an exact W-L match over a KP-one-game-ahead
        # match: a +1 survivor is only a real alternative when
        # no exact match exists. (KP Arizona 8-2 also survives
        # Arizona State 7-2 as +1, but Arizona 8-2 is exact,
        # and KP's own Arizona St. row is 7-2.)
        exact = [t for t in by_wl if ow[t] == (w, l)]
        pool = exact if exact else by_wl
        if len(pool) == 1:
            team = pool[0]
        else:
            # Prefer the team whose short name (name minus
            # mascot) equals the KP name over a longer prefix
            # match. KP "Montana" is Montana, not Montana
            # State, when both are 4-5 in the same conference.
            short = [t for t in pool
                     if " ".join(our_norm[t].split(" ")[:-1]) == key]
            pool2 = short if len(short) == 1 else pool
            if len(pool2) == 1:
                team = pool2[0]
            else:
                want_conf = KP_CONF.get(kp_conf)
                by_conf = [t for t in pool2
                           if conf_match(want_conf, conf_by_team.get(t))]
                if len(by_conf) == 1:
                    team = by_conf[0]
                else:
                    problems.append((rank, kp_name,
                                     f"{len(by_wl)} W-L survivors, "
                                     f"{len(by_conf)} conf survivors: {by_wl}"))
                    continue
        if team in used:
            problems.append((rank, kp_name, "duplicate team: " + team))
            continue
        used.add(team)
        ow_t, ol_t = wl.get(team, (None, None))
        if (w, l) != (ow_t, ol_t):
            wl_notes.append(f"KP {rank} {kp_name}: KP {w}-{l}, ours {ow_t}-{ol_t} (KP +1 game)")
        # Conference is a note only: KP labels reflect real 2026-27
        # realignment our ESPN labels lag on.
        want_conf = KP_CONF.get(kp_conf)
        got_conf = conf_by_team.get(team)
        if want_conf and got_conf and not conf_match(want_conf, got_conf):
            conf_notes.append(f"KP {rank} {team}: KP conf {want_conf}, ours {got_conf}")
        mapped[team] = rank

    our_unmapped = [t for t in our_names if t not in mapped]
    print(f"mapped: {len(mapped)} of {len(KP_ROWS)} KP rows, "
          f"{len(our_names)} our teams")
    print(f"problems: {len(problems)}")
    for p in problems:
        print("  ", p)
    print(f"W-L +1-game notes: {len(wl_notes)}")
    for n in wl_notes:
        print("  ", n)
    print(f"conf label notes: {len(conf_notes)}")
    for n in conf_notes[:40]:
        print("  ", n)
    print(f"our teams with no KP rank: {len(our_unmapped)}: {our_unmapped}")
    out = {
        "source": "kenpom.com public front page, recorded by hand",
        "kenpom_date": "2026-12-07",
        "kenpom_checked_at": "Dec 7, 2026, 8:27 AM CT (page crawled 14:27 UTC)",
        "our_data_date": "2026-12-06",
        "our_built": "Dec 7, 2026, 8:40 AM CT",
        "note": "KP is KenPom's rank (NetRtg order). Only teams whose "
                "KP name mapped to exactly one of our teams, with "
                "overall W-L agreeing (or KP exactly one game ahead, "
                "a Dec 6 game after our build), carry a KP rank. "
                "Everyone else shows a dash. Do not auto-refresh this "
                "file: update it by hand from the public front page.",
        "ranks": {team: mapped[team] for team in sorted(mapped)},
    }
    (DATA / "kenpom_2026_27.json").write_text(json.dumps(out, indent=2))
    print(f"wrote data/kenpom_2026_27.json, {len(mapped)} ranks")


if __name__ == "__main__":
    main()
