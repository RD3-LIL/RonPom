"""Build the Ask page data: data/chat-data.json and ask.html.

Reads the same files the site is built from (ratings CSV,
players CSV, SHARP JSON, latest predictions CSV, games JSON)
and writes one slim JSON the browser can load fast, plus the
ask.html page itself (site CSS extracted from build_page.py,
ask.js inlined). No full players JSON is shipped: teams carry
only their top 5 players by RPR, and the player list is the
top 200 qualified players by RPR.

Run directly, or from daily_update.sh after sharp_rating.py:
    python3 build_chat_data.py
"""
import csv
import glob
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
DATA = HERE / "data"
CHICAGO = ZoneInfo("America/Chicago")

DEFS = {
    "Net": "AdjO minus AdjD. The overall rating: points per 100 possessions better than an average team. The Rk column is the Net rank.",
    "AdjO": "Points scored per 100 possessions, adjusted for opponent strength and tempo. Higher is better.",
    "AdjD": "Points allowed per 100 possessions, adjusted for opponent strength and tempo. Lower is better, rank 1 is the best defense.",
    "AdjT": "Adjusted tempo: possessions per 40 minutes. Higher is a faster team.",
    "Luck": "Actual winning percentage minus the Pythagorean expected winning percentage from AdjO and AdjD (exponent 11.5). Positive Luck means the record is better than the play, usually close wins and blowout losses; negative means the reverse.",
    "SOS": "Strength of schedule: the average Net rating of a team's opponents. Positive means a harder schedule than average.",
    "NCSOS": "SOS over non-conference games only, where a team chooses its own difficulty.",
    "RPR": "Our own single-number player rating, not KenPom's proprietary kPOY. A star is about +6 to +10, an average rotation player about +1 to +3. Leaderboards only include players with at least 40% of their team's minutes.",
    "SHARP": "Extra points per game from threes and free throws above the league average. Positive means a better shooter than average. It is a rate, not a percent.",
    "ORtg": "A simplified approximation: points per 100 possessions used, with no assist credit, so it underrates playmakers. Read it with %Poss.",
    "Exp W%": "Expected winning percentage from AdjO and AdjD.",
    "KP": "KenPom's own rank from his public front page, checked Dec 2, 2026. A comparison column only; it does not feed our ratings.",
}


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def team_slug(name):
    norm = unicodedata.normalize("NFKD", name)
    ascii_name = norm.encode("ascii", "ignore").decode("ascii")
    s = ascii_name.lower().replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def player_slug(name, athlete_id, team):
    norm = unicodedata.normalize("NFKD", name)
    ascii_name = norm.encode("ascii", "ignore").decode("ascii")
    s = ascii_name.lower().replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return f"{s}-{athlete_id}-{team_slug(team)}"


def fmt_date(yyyymmdd):
    return datetime.strptime(yyyymmdd, "%Y%m%d").strftime("%B %-d, %Y")


def fmt_date_short(yyyymmdd):
    return datetime.strptime(yyyymmdd, "%Y%m%d").strftime("%b %-d, %Y")


def competition_ranks(values, reverse=True):
    """1, 2, 2, 4 ranks for a list of values (None sorts last)."""
    order = sorted(range(len(values)),
                   key=lambda i: (values[i] is None, values[i]),
                   reverse=reverse)
    ranks = [0] * len(values)
    prev, rank = None, 0
    for pos, i in enumerate(order):
        if values[i] is None:
            ranks[i] = None
            continue
        if values[i] != prev:
            rank = pos + 1
            prev = values[i]
        ranks[i] = rank
    return ranks


def main():
    ratings = read_csv(DATA / "ratings_2026_27.csv")
    players = read_csv(DATA / "players_2026_27.csv")
    games = json.loads((DATA / "games_2026_27.json").read_text())
    try:
        skipped = json.loads((DATA / "skipped_games.json").read_text())
    except (OSError, ValueError):
        skipped = []

    d1_teams = {r["team"] for r in ratings}

    # --- cutoff, same derivation as build_page._rated_cutoff:
    # latest date where the cumulative played D1 games with a
    # box score equals sum(GP) / 2 in the ratings CSV.
    target = sum(int(r["gp"]) for r in ratings) // 2
    used = [g for g in games
            if not (g.get("home_score") == 0 and g.get("away_score") == 0)
            and g.get("home_conf_id") and g.get("away_conf_id")
            and not g.get("stats_missing")]
    by_date = {}
    for g in used:
        by_date[g["date"]] = by_date.get(g["date"], 0) + 1
    cum, cutoff = 0, ""
    for d in sorted(by_date):
        if cum + by_date[d] > target:
            break
        cum += by_date[d]
        cutoff = d
    d1_used = cum

    # W-L per team from the same game set, on or before cutoff.
    wl = {}
    for g in used:
        if g["date"] > cutoff:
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

    # Top-150 profile rule, same as build_page.py: top 150 by
    # RPR among D1 players with 2+ GP and 40%+ of team minutes.
    qualified = [p for p in players
                 if p["team"] in d1_teams and int(p["gp"]) >= 2
                 and p["rpr"] and p["min_pct"]
                 and float(p["min_pct"]) >= 40]
    top150 = {(p["athlete_id"], p["team"]) for p in
              sorted(qualified, key=lambda p: float(p["rpr"]),
                     reverse=True)[:150]}
    top25_teams = {r["team"] for r in
                   sorted(ratings, key=lambda r: float(r["net"]),
                          reverse=True)[:25]}

    def profile_page(p):
        if p["team"] in top25_teams or \
                (p["athlete_id"], p["team"]) in top150:
            return player_slug(p["name"], p["athlete_id"], p["team"])
        return None

    # SHARP by athlete id.
    sharp = {}
    sharp_path = DATA / "sharp_2026_27.json"
    if sharp_path.exists():
        sj = json.loads(sharp_path.read_text())
        for p in sj.get("players", []):
            sharp[str(p["athlete_id"])] = p.get("sharp")

    # Per-team top 5 by RPR (2+ games, 10%+ of team minutes, so
    # a one-game cameo cannot top a roster).
    by_team = {}
    for p in players:
        if p["team"] not in d1_teams or not p["rpr"]:
            continue
        if int(p["gp"]) < 2 or not p["min_pct"] or float(p["min_pct"]) < 10:
            continue
        by_team.setdefault(p["team"], []).append(p)
    top_by_team = {}
    for team, ps in by_team.items():
        ps.sort(key=lambda p: float(p["rpr"]), reverse=True)
        top_by_team[team] = [
            [p["name"], round(float(p["rpr"]), 2),
             round(float(p["pts_pg"]), 1), profile_page(p)]
            for p in ps[:5]]

    # Ranks per metric (competition ranks).
    adj_o = [float(r["adj_o"]) for r in ratings]
    adj_d = [float(r["adj_d"]) for r in ratings]
    adj_t = [float(r["adj_t"]) for r in ratings]
    luck = [float(r["luck"]) for r in ratings]
    sos = [float(r["sos"]) for r in ratings]
    r_o = competition_ranks(adj_o, reverse=True)
    r_d = competition_ranks(adj_d, reverse=False)
    r_t = competition_ranks(adj_t, reverse=True)
    r_k = competition_ranks(luck, reverse=True)
    r_u = competition_ranks(sos, reverse=True)

    # KenPom rank per team, from the hand-recorded file
    # (see map_kenpom.py). Missing file or team means null.
    kp_map = {}
    try:
        kp_map = json.loads(
            (DATA / "kenpom_2026_27.json").read_text()).get("ranks", {})
    except (OSError, ValueError):
        kp_map = {}

    teams = []
    for i, r in enumerate(ratings):
        w, l = wl.get(r["team"], (0, 0))
        teams.append({
            "r": int(r["rank"]), "n": r["team"],
            "s": team_slug(r["team"]),
            "kp": kp_map.get(r["team"]),
            "w": w, "l": l, "g": int(r["gp"]),
            "o": round(float(r["adj_o"]), 1),
            "d": round(float(r["adj_d"]), 1),
            "e": round(float(r["net"]), 1),
            "t": round(float(r["adj_t"]), 1),
            "k": round(float(r["luck"]), 3),
            "u": round(float(r["sos"]), 1),
            "v": round(float(r["ncsos"]), 1) if r.get("ncsos") not in (None, "") else None,
            "x": round(float(r["exp_wpct"]), 3),
            "ro": r_o[i], "rd": r_d[i], "rt": r_t[i],
            "rk": r_k[i], "ru": r_u[i],
            "tp": top_by_team.get(r["team"], []),
        })
    teams.sort(key=lambda t: t["r"])

    # Player list: top 200 qualified by RPR.
    plist = sorted(qualified, key=lambda p: float(p["rpr"]),
                   reverse=True)[:200]
    players_out = []
    for p in plist:
        gp = int(p["gp"])
        players_out.append({
            "n": p["name"], "i": str(p["athlete_id"]),
            "t": p["team"], "s": team_slug(p["team"]),
            "p": profile_page(p),
            "r": round(float(p["rpr"]), 2),
            "h": (round(sharp[str(p["athlete_id"])], 2)
                  if sharp.get(str(p["athlete_id"])) is not None else None),
            "g": round(float(p["pts_pg"]), 1),
            "b": round(float(p["reb_pg"]), 1),
            "a": round(float(p["ast_pg"]), 1),
            "o": round(float(p["ortg"]), 1) if p["ortg"] else None,
            "m": round(float(p["min"]) / gp, 1),
            "gp": gp,
        })

    # Predictions: latest file, for "who wins X vs Y". The file
    # holds append-only intraday snapshots, so keep only the
    # latest snapshot per game (legacy rows have no snapshot_at
    # and sort first).
    pred_files = sorted(glob.glob(str(DATA / "predictions_*.csv")))
    preds = []
    if pred_files:
        best = {}
        for i, row in enumerate(read_csv(pred_files[-1])):
            key = (row.get("date"), row.get("home"), row.get("away"))
            rank = (row.get("snapshot_at") or "", i)
            if key not in best or rank > best[key][0]:
                best[key] = (rank, i, row)
        latest = [r for _, _, r in sorted(best.values(),
                                          key=lambda t: t[1])]
        for row in latest:
            try:
                preds.append({
                    "d": row["date"], "h": row["home"],
                    "a": row["away"],
                    "m": round(float(row["margin"]), 1),
                    "w": round(float(row["home_win_prob"]), 3),
                    "n": row["neutral_site"].lower() == "true",
                })
            except (KeyError, ValueError):
                continue

    gps = sorted(int(r["gp"]) for r in ratings)
    median_gp = gps[len(gps) // 2]
    now = datetime.now(CHICAGO)
    built = now.strftime("%B %-d, %Y, %-I:%M %p CT")
    meta = {
        "built": built,
        "through": fmt_date(cutoff) if cutoff else "",
        "events": len(games),
        "d1": d1_used,
        "median_gp": median_gp,
        "provisional": median_gp < 12,
        "kp_checked": "Dec 2, 2026" if kp_map else None,
        "kp_teams": len(kp_map),
        "skipped": [{
            "date": fmt_date_short(s["date"]),
            "game": f"{s['away']} {s['away_score']}, "
                    f"{s['home']} {s['home_score']}",
        } for s in skipped],
    }
    out = {"meta": meta, "teams": teams, "players": players_out,
           "preds": preds, "defs": DEFS}
    (DATA / "chat-data.json").write_text(
        json.dumps(out, separators=(",", ":")))
    print(f"wrote data/chat-data.json, "
          f"{(DATA / 'chat-data.json').stat().st_size:,} bytes, "
          f"{len(teams)} teams, {len(players_out)} players, "
          f"{len(preds)} predictions, through {meta['through']}")

    # --- ask.html: same CSS as the index, ask.js inlined.
    src = (HERE / "build_page.py").read_text()
    start = src.index('CSS = """') + len('CSS = """')
    end = src.index('"""', start)
    css = src[start:end]
    js = (HERE / "ask.js").read_text()
    prov_note = ("Provisional: early season, the median team has played "
                 f"{median_gp} games so far, so the top of the table is "
                 "still mostly noise, not a real ranking.")
    chips = ["Who is number 1?",
             "Bring up Michigan State and its players",
             "Compare Illinois vs Houston",
             "Best offense", "Best defense",
             "Jeremy Fears Jr.", "What is Luck?", "Top 10 teams"]
    chips_html = "\n".join(
        f'<button type="button" data-q="{c}">{c}</button>' for c in chips)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ask the Ratings | College Ratings</title>
<style>{css}
#ask-form {{ display: flex; gap: 8px; flex-wrap: wrap; margin: 16px 0 8px; }}
#ask-form input {{ flex: 1; min-width: 200px; padding: 10px 12px; font-size: 16px;
  border: 1px solid #d0d7de; border-radius: 6px; }}
#ask-form button {{ padding: 10px 18px; font-size: 16px; font-weight: 600;
  background: #1f2328; color: #fff; border: 1px solid #1f2328; border-radius: 6px; cursor: pointer; }}
#chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 16px; }}
#chips button {{ padding: 5px 12px; font-size: 13px; border: 1px solid #d0d7de;
  border-radius: 999px; background: #fff; cursor: pointer; }}
#chips button:hover {{ background: #eaeef2; }}
#answer {{ border: 1px solid #d0d7de; border-radius: 6px; padding: 4px 16px 12px; min-height: 120px; }}
#answer h3 {{ margin-top: 12px; }}
#ask-skipped {{ display: none; }}
</style>
</head>
<body>
<h1>College Ratings</h1>
<nav class="topnav">
<a href="index.html">Ratings</a>
<a href="distributions.html">Distributions</a>
<a href="3season.html">3-Season</a>
<a href="shot-profiles.html">Shot Profiles</a>
<a href="players/">Top-25 players</a>
</nav>

<h2>Ask the Ratings</h2>
<p class="datestamp" id="ask-meta">Loading ratings data...</p>
<p id="ask-prov" style="display:none"><span class="prov-tag">Provisional</span> {prov_note}</p>
<p id="ask-skipped" class="warn"></p>
<p class="subtitle">Ask in plain English and get the numbers straight from the
ratings, players, and predictions already on this site. It is a search
over the data, not a chatbot that makes things up: if it cannot answer
from the numbers, it says so.</p>

<form id="ask-form">
<input id="q" type="search" placeholder="Ask about a team, a player, or a matchup..." autocomplete="off" aria-label="Ask about the ratings">
<button type="submit">Ask</button>
</form>
<div id="chips">
{chips_html}
</div>

<div id="answer"><p class="note">Try a question above, or type your own. For example:
&ldquo;Bring up Michigan State and its players&rdquo;, &ldquo;Compare Illinois vs
Houston&rdquo;, or &ldquo;Who wins Duke vs North Carolina?&rdquo;</p></div>

<section><h2>What the numbers mean</h2>
<div id="ask-defs"><p class="note">Loading definitions...</p></div>
<p class="note">Full explanations, with the honest limits, are on the
<a href="index.html#how-to-read">ratings page</a>.</p></section>

<footer>
<p>Data: ESPN public scoreboard and box scores. Code and full CSVs:
<a href="https://github.com/RD3-LIL/RonPom">RD3-LIL/RonPom on GitHub</a>. Built {built}.
Not affiliated with KenPom.</p>
<p>Disclaimer: This site is for informational and entertainment purposes only. Nothing here is financial, investment, or betting advice, or a recommendation to place any wager. Predictions are statistical estimates, have no proven edge, and can be wrong. You are solely responsible for your own decisions. If you choose to bet, do so responsibly, only where legal, and never with money you cannot afford to lose.</p>
</footer>
<script>
{js}
</script>
</body>
</html>
"""
    (HERE / "ask.html").write_text(html)
    print(f"wrote ask.html, {(HERE / 'ask.html').stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
