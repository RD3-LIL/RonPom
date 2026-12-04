"""Build shot-profiles.html: the descriptive use of the mined shot data.

Shot quality does not help predict spreads (v2, v3), but it is a real,
persistent team trait and a good description of how a team plays:
where its shots come from, how well it shoots them, and what it allows.
This page is that description, for 2026-27 to date and for the full
2025-26 season as the stable comparison. Nothing here is a prediction
and nothing changes the ratings, predictions, or live site. The page
is linked from the site topnav and rebuilt by daily_update.sh.

Sources: data/mined/shots_2025_26.jsonl and shots_2026_27.jsonl,
zone FG% from full 2025-26 (the stable table from v2), team names
from data/games_*.json, player names from data/players_2026_27.json,
win-prob series from data/mined/plays_*.jsonl for three notable games.

Usage: python3 build_shot_profiles.py
Writes: shot-profiles.html, and prints reconciliation counts.
"""

import json
import math
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BASE = Path("/home/hatch/workspace/kenpom-clone")
MINED = BASE / "data" / "mined"
ZONES = ["rim", "paint", "mid", "corner3", "above3"]
ZONE_LABEL = {"rim": "Rim", "paint": "Paint", "mid": "Mid",
              "corner3": "Corner 3", "above3": "Above-break 3"}
ZONE_COLOR = {"rim": "#0969da", "paint": "#2da44e", "mid": "#e3b341",
              "corner3": "#8250df", "above3": "#e8590c"}

# Legends that sit directly under a chart, before its Takeaway.
# Real swatches matching the chart colors, not text alone.
COURT_LEGEND = (
    '<p class="legend chart-legend">'
    '<span><span class="dot-swatch make-dot"></span>Make</span>'
    '<span><span class="dot-swatch miss-dot"></span>Miss</span>'
    '</p>')
SCATTER_LEGEND = (
    '<p class="legend chart-legend">'
    '<span><span class="dot-swatch scatter-dot"></span>Each dot is one team</span>'
    '<span>Dashed line: actual points equal shot quality</span>'
    '<span>Above the line: shooting hot (making more than their shots are worth)</span>'
    '<span>Below the line: cold (making less)</span>'
    '</p>')
DEF_BAR_LEGEND = (
    '<p class="legend chart-legend">'
    '<span>Bar length is shot quality allowed: the expected points per shot '
    'opponents get from the shots this team lets them take. Shorter bar is '
    'better, opponents were forced into worse shots.</span>'
    '</p>')


def short_name(name):
    """Short team name for chart labels: Illinois, not Illinois
    Fighting Illini. Strip the mascot (usually the last word,
    or the words from Fighting onward)."""
    if " Fighting " in name:
        return name.split(" Fighting ")[0]
    two_word = (" Tar Heels", " Blue Devils", " Red Storm",
                " Crimson Tide", " Golden Eagles", " Wolf Pack",
                " Sun Devils", " Demon Deacons")
    for suffix in two_word:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name.rsplit(" ", 1)[0] if " " in name else name


def donut_svg(values, center_top, center_bottom):
    """Donut chart as inline SVG, no JS library. values is a list of
    (label, count, color). Slices are drawn as stroked circles with
    dasharray, so there is no arc-path math to get wrong. The same
    zone colors are used in both donuts, so taken vs made can be
    compared at a glance."""
    import math as _math
    total = sum(c for _, c, _ in values)
    if total <= 0:
        return '<p class="note">No shots in this group.</p>'
    circ = 2 * _math.pi * 60
    circles = []
    offset = 0.0
    for _, count, color in values:
        if count <= 0:
            continue
        length = circ * count / total
        circles.append(
            f'<circle cx="90" cy="90" r="60" fill="none" stroke="{color}" '
            f'stroke-width="28" stroke-dasharray="{length:.1f} {circ - length:.1f}" '
            f'stroke-dashoffset="{-offset:.1f}" transform="rotate(-90 90 90)"/>')
        offset += length
    return (
        f'<svg viewBox="0 0 180 180" style="width:180px;height:180px;display:block" '
        f'role="img" aria-label="{center_bottom} donut chart, {total} total">'
        + "".join(circles) +
        f'<text x="90" y="86" font-size="22" font-weight="700" fill="#1f2328" '
        f'text-anchor="middle">{center_top}</text>'
        f'<text x="90" y="106" font-size="12" fill="#656d76" '
        f'text-anchor="middle">{center_bottom}</text></svg>')


def donut_block(title, values, center_top, center_bottom):
    """One donut plus its legend: color swatch, zone, count and share."""
    total = sum(c for _, c, _ in values)
    rows = []
    for label, count, color in values:
        pct = count / total if total else 0.0
        rows.append(
            f'<li><span class="dot-swatch" style="background:{color}"></span>'
            f'{label}: {count} ({pct:.1%})</li>')
    return (
        f'<div class="donut-block"><h4>{title}</h4>'
        f'{donut_svg(values, center_top, center_bottom)}'
        f'<ul class="donut-legend">{"".join(rows)}</ul></div>')


def zone_donuts_html(taken, made):
    """Side panel for a shot chart: two donuts, shots taken by zone
    and shots made by zone. taken and made are dicts zone to count.
    The zones are the same five everywhere on the page, in the same
    order and colors, so the two donuts are directly comparable."""
    taken_vals = [(ZONE_LABEL[z], taken.get(z, 0), ZONE_COLOR[z]) for z in ZONES]
    made_vals = [(ZONE_LABEL[z], made.get(z, 0), ZONE_COLOR[z]) for z in ZONES]
    taken_total = sum(taken.values())
    made_total = sum(made.values())
    return (
        '<div class="shot-donuts">'
        + donut_block("Shots taken", taken_vals, str(taken_total), "taken")
        + donut_block("Shots made", made_vals, str(made_total), "made")
        + '<p class="note donut-note">Same colors in both charts. '
        'A slice that is bigger in Made than in Taken is where the '
        'makes come from.</p></div>')


def load_shots(season):
    path = MINED / f"shots_{season.replace('-', '_')}.jsonl"
    rows = []
    with open(path) as f:
        for line in f:
            rows.append(json.loads(line))
    return rows


def zone_rates(shots):
    agg = {z: [0, 0] for z in ZONES}
    for sh in shots:
        if sh["x"] is None:
            continue
        agg[sh["zone"]][0] += 1 if sh["made"] is True else 0
        agg[sh["zone"]][1] += 1
    return {z: (m / n if n else 0.0, n) for z, (m, n) in agg.items()}


def team_names(season):
    games = json.load(open(BASE / f"data/games_{season.replace('-', '_')}.json"))
    names = {}
    gp = defaultdict(int)
    for g in games:
        names[str(g["home_id"])] = g["home"]
        names[str(g["away_id"])] = g["away"]
        gp[str(g["home_id"])] += 1
        gp[str(g["away_id"])] += 1
    return names, gp


def aggregate(shots, rates, pairs):
    """team_id -> dict with off/def per-zone [fga, made, xpts, pts].
    pairs maps event_id to (home_id, away_id) from the games file, so
    defense is credited to the real opponent even when a game has
    coord-known shots from only one team (236 shots in 2025-26)."""
    teams = defaultdict(lambda: {
        "off": {z: [0, 0, 0.0, 0] for z in ZONES},
        "def": {z: [0, 0, 0.0, 0] for z in ZONES}})
    for sh in shots:
        if sh["x"] is None:
            continue
        z = sh["zone"]
        v = sh["points_value"]
        xpts = rates[z][0] * v
        pts = sh["points"] if sh["made"] is not None else 0
        made = 1 if sh["made"] is True else 0
        t = teams[sh["team_id"]]
        t["off"][z][0] += 1
        t["off"][z][1] += made
        t["off"][z][2] += xpts
        t["off"][z][3] += pts
        pair = pairs.get(str(sh["event_id"]))
        if not pair:
            continue
        opp_id = pair[1] if str(sh["team_id"]) == str(pair[0]) else pair[0]
        d = teams[str(opp_id)]
        d["def"][z][0] += 1
        d["def"][z][1] += made
        d["def"][z][2] += xpts
        d["def"][z][3] += pts
    return teams


def game_pairs(season):
    games = json.load(open(BASE / f"data/games_{season.replace('-', '_')}.json"))
    return {str(g["event_id"]): (str(g["home_id"]), str(g["away_id"])) for g in games}


def summary(t):
    def side(s):
        fga = sum(v[0] for v in s.values())
        made = sum(v[1] for v in s.values())
        xpts = sum(v[2] for v in s.values())
        pts = sum(v[3] for v in s.values())
        return {"fga": fga, "fgpct": made / fga if fga else 0.0,
                "xpps": xpts / fga if fga else 0.0,
                "pps": pts / fga if fga else 0.0,
                "rim_share": s["rim"][0] / fga if fga else 0.0,
                "three_share": (s["corner3"][0] + s["above3"][0]) / fga if fga else 0.0,
                "zones": {z: (v[1] / v[0] if v[0] else 0.0, v[0]) for z, v in s.items()}}
    return {"off": side(t["off"]), "def": side(t["def"])}


def wp_chart(eid, season, home, away, final, note):
    path = MINED / f"plays_{season.replace('-', '_')}.jsonl"
    rec = None
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            if str(r["event_id"]) == str(eid):
                rec = r
                break
    assert rec is not None, f"game {eid} not in plays {season}"
    wp = rec["wp"] or []
    assert len(wp) > 10, f"game {eid} has only {len(wp)} wp points"
    n = len(wp)
    # downsample to at most 120 points, keep first and last
    step = max(1, n // 120)
    pts = wp[::step]
    if pts[-1] != wp[-1]:
        pts.append(wp[-1])
    w, h = 620, 170
    x_max = max(p[0] for p in pts) or 1
    coords = []
    for pi, val in pts:
        x = 8 + (pi / x_max) * (w - 16)
        y = h - 8 - val * (h - 16)
        coords.append(f"{x:.1f},{y:.1f}")
    poly = " ".join(coords)
    wp_min = min(v for _, v in wp)
    wp_max = max(v for _, v in wp)
    half = rec["flow"]["margin_at_half"]
    return (f'<h3>{away} at {home}, {final}</h3>'
            f'<p class="note">{note} Halftime margin (home): {half:+d}. '
            f'Home win prob ranged {wp_min:.3f} to {wp_max:.3f}.</p>'
            f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'style="max-width:{w}px;width:100%;height:auto;display:block" '
            f'role="img" aria-label="Home win probability over the game">'
            f'<rect x="0" y="0" width="{w}" height="{h}" fill="#f6f8fa"/>'
            f'<line x1="8" y1="{h - 8 - 0.5 * (h - 16):.1f}" x2="{w - 8}" '
            f'y2="{h - 8 - 0.5 * (h - 16):.1f}" stroke="#d0d7de" stroke-dasharray="4 4"/>'
            f'<text x="12" y="18" font-size="11" fill="#656d76">Home win prob 1.0</text>'
            f'<text x="12" y="{h - 12}" font-size="11" fill="#656d76">0.0</text>'
            f'<polyline points="{poly}" fill="none" stroke="#0969da" '
            f'stroke-width="2"/></svg>')


def team_zone_counts(shots, team_id):
    """Plotted shots only (heaves past half court left out, matching
    court_chart): per-zone taken and made counts for one team."""
    taken = {z: 0 for z in ZONES}
    made = {z: 0 for z in ZONES}
    for sh in shots:
        if str(sh["team_id"]) != str(team_id) or sh["x"] is None:
            continue
        if sh["y"] is not None and sh["y"] > 47:
            continue
        taken[sh["zone"]] += 1
        if sh["made"] is True:
            made[sh["zone"]] += 1
    return taken, made


def court_chart(shots, team_id, team_name, season_label):
    """Half-court SVG shot chart for one team, from the real x/y coords.
    Court coords: basket at (25, 0), x 0 to 50, y 0 to 47 (half court).
    SVG scale is 10 px per foot, basket at the top. Shots with y below 0
    are clamped to the baseline and counted; shots past half court
    (y over 47, only heaves) are left out and counted. Made shots are
    solid blue dots, missed shots are white dots with a red outline."""
    team_shots = [s for s in shots if str(s["team_id"]) == str(team_id)
                  and s["x"] is not None]
    team_shots.sort(key=lambda s: (s["made"] is True))
    plotted = 0
    made = 0
    clamped = 0
    excluded = 0
    dots = []
    zone_taken = {z: 0 for z in ZONES}
    zone_made = {z: 0 for z in ZONES}
    for sh in team_shots:
        y = sh["y"]
        if y > 47:
            excluded += 1
            continue
        if y < 0:
            y = 0.0
            clamped += 1
        sx = sh["x"] * 10.0
        sy = y * 10.0
        plotted += 1
        zone_taken[sh["zone"]] += 1
        if sh["made"] is True:
            made += 1
            zone_made[sh["zone"]] += 1
            dots.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="3.4" '
                        f'fill="#0969da" fill-opacity="0.7"/>')
        else:
            dots.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="3.4" '
                        f'fill="#ffffff" fill-opacity="0.85" stroke="#d73a49" '
                        f'stroke-width="1.2"/>')
    fgpct = made / plotted if plotted else 0.0
    svg = (
        f'<svg viewBox="0 0 500 470" style="max-width:520px;width:100%;'
        f'height:auto;display:block" role="img" '
        f'aria-label="Shot chart for {team_name}">'
        f'<rect x="0" y="0" width="500" height="470" fill="#ffffff" '
        f'stroke="#1f2328" stroke-width="2"/>'
        f'<rect x="190" y="0" width="120" height="190" fill="#f6f8fa" '
        f'stroke="#656d76"/>'
        f'<circle cx="250" cy="190" r="60" fill="none" stroke="#656d76"/>'
        f'<path d="M 30 0 L 30 21 A 221 221 0 0 0 470 21 L 470 0" '
        f'fill="none" stroke="#656d76" stroke-width="2"/>'
        f'<line x1="0" y1="470" x2="500" y2="470" stroke="#1f2328" '
        f'stroke-width="2"/>'
        f'<circle cx="250" cy="235" r="60" fill="none" stroke="#d0d7de"/>'
        f'<circle cx="250" cy="8" r="8" fill="none" stroke="#e8590c" '
        f'stroke-width="2"/>'
        + "".join(dots) +
        f'</svg>')
    note = (f"{plotted} shots plotted, {made} made ({fgpct:.1%} from the field). "
            f"{clamped} shots were clamped to the baseline (recorded just behind "
            f"the basket); {excluded} heaves past half court were left out.")
    side = zone_donuts_html(zone_taken, zone_made)
    return (f"<h3>{team_name}, {season_label}</h3>"
            f"<p class=\"note\">{note}</p>"
            f'<div class="court-layout"><div class="court-main">{svg}{COURT_LEGEND}</div>'
            f'<div class="court-side">{side}</div></div>')


def scatter_axes(rows):
    """Axis limits from the data, with a small pad, so no team
    plots outside the SVG. The old hardcoded axes (x 0.97-1.12,
    y 0.85-1.35) dropped the coldest teams: Saint Peter's
    (xPPS 0.966, PPS 0.694) plotted outside the 460-tall SVG
    and was invisible, and searching it highlighted nothing."""
    xs = [s["off"]["xpps"] for _, s in rows]
    ys = [s["off"]["pps"] for _, s in rows]
    x0 = math.floor((min(xs) - 0.005) * 100) / 100
    x1 = math.ceil((max(xs) + 0.005) * 100) / 100
    y0 = math.floor((min(ys) - 0.01) * 20) / 20
    y1 = math.ceil((max(ys) + 0.01) * 20) / 20
    return (x0, x1, y0, y1)


def scatter_chart(rows, names, axes=None):
    """Scatter plot: every D1 team, xPPS (selection) vs PPS (making).
    The dashed diagonal is PPS equals xPPS. Teams above it are shooting
    hot, teams below it are shooting cold. Inline SVG, no JS library.
    Mobile fix: short names only, every label is clamped inside the
    plot area, labels near the right edge are anchored to end (text
    runs left from the dot), and Iowa and Notre Dame get opposite
    sides and different heights so they cannot overlap. The searched
    team is highlighted by JS using the empty highlight elements at
    the end of this SVG. Axes come from scatter_axes() (the data
    range), never hardcoded, so the coldest team is always inside
    the plot."""
    w, h = 660, 460
    left, right, top, bottom = 55, 15, 20, 50
    pw, ph = w - left - right, h - top - bottom
    if axes is None:
        axes = scatter_axes(rows)
    x0, x1, y0, y1 = axes

    def px(x):
        return left + (x - x0) / (x1 - x0) * pw

    def py(y):
        return top + ph - (y - y0) / (y1 - y0) * ph

    parts = [f'<svg id="scatter-svg" viewBox="0 0 {w} {h}" '
             f'style="max-width:660px;width:100%;height:auto;display:block" '
             f'role="img" '
             f'aria-label="Scatter plot of shot selection versus actual points per shot">'
             f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff" '
             f'stroke="#d0d7de"/>']
    # Gridlines every 0.05 on x and every 0.1 on y, inside the axes.
    xticks = []
    _xv = math.ceil(x0 / 0.05) * 0.05
    while _xv <= x1 + 1e-9:
        xticks.append(round(_xv, 2))
        _xv += 0.05
    for xv in xticks:
        parts.append(f'<line x1="{px(xv):.1f}" y1="{top}" x2="{px(xv):.1f}" '
                     f'y2="{top + ph}" stroke="#eaeef2"/>'
                     f'<text x="{px(xv):.1f}" y="{top + ph + 16}" font-size="11" '
                     f'fill="#656d76" text-anchor="middle">{xv:.2f}</text>')
    yticks = []
    _yv = math.ceil(y0 / 0.1) * 0.1
    while _yv <= y1 + 1e-9:
        yticks.append(round(_yv, 1))
        _yv += 0.1
    for yv in yticks:
        parts.append(f'<line x1="{left}" y1="{py(yv):.1f}" x2="{left + pw}" '
                     f'y2="{py(yv):.1f}" stroke="#eaeef2"/>'
                     f'<text x="{left - 6}" y="{py(yv) + 4:.1f}" font-size="11" '
                     f'fill="#656d76" text-anchor="end">{yv:.1f}</text>')
    # Diagonal PPS == xPPS, clipped to the plot: from
    # (max(x0, y0), same) to (min(x1, y1), same).
    _d0, _d1 = max(x0, y0), min(x1, y1)
    _dm = (_d0 + _d1) / 2
    parts.append(f'<line x1="{px(_d0):.1f}" y1="{py(_d0):.1f}" '
                 f'x2="{px(_d1):.1f}" y2="{py(_d1):.1f}" stroke="#1f2328" '
                 f'stroke-width="1.5" stroke-dasharray="5 4"/>'
                 f'<text x="{px(_dm):.1f}" y="{py(_dm) - 8:.1f}" font-size="11" '
                 f'fill="#1f2328" text-anchor="middle">Actual equals shot quality</text>')
    for tid, s in rows:
        parts.append(f'<circle id="scatter-dot-{tid}" data-tid="{tid}" '
                     f'cx="{px(s["off"]["xpps"]):.1f}" '
                     f'cy="{py(s["off"]["pps"]):.1f}" r="3" fill="#656d76" '
                     f'fill-opacity="0.55"/>')
    # Default labels: (full name, anchor, dx, dy). Anchor end for every
    # label near the right edge, so no text runs past the plot. Iowa
    # goes right and up, Notre Dame goes left and down, so the two
    # close dots (Iowa 1.076/1.313, Notre Dame 1.036/1.302) cannot
    # overlap. Short names only.
    labels = [
        ("Illinois Fighting Illini", "end", -10, -8),
        ("Iowa Hawkeyes", "start", 10, -10),
        ("Notre Dame Fighting Irish", "end", -10, 18),
        ("Saint Louis Billikens", "end", -10, -8),
        ("South Dakota Coyotes", "end", -10, 16),
    ]
    by_name = {names.get(tid, tid): (tid, s) for tid, s in rows}
    for name, anchor, dx, dy in labels:
        if name not in by_name:
            continue
        tid, s = by_name[name]
        cx, cy = px(s["off"]["xpps"]), py(s["off"]["pps"])
        label = f"{short_name(name)} {s['off']['xpps']:.3f}, {s['off']['pps']:.3f}"
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" '
                     f'fill="#0969da" stroke="#1f2328" stroke-width="1.5"/>'
                     f'<text x="{cx + dx:.1f}" y="{cy + dy:.1f}" font-size="11" '
                     f'font-weight="700" fill="#1f2328" '
                     f'text-anchor="{anchor}">{label}</text>')
    parts.append('<circle id="scatter-highlight-ring" r="11" fill="none" '
                 'stroke="#0969da" stroke-width="2" style="display:none"/>'
                 '<circle id="scatter-highlight" r="6" fill="#0969da" '
                 'stroke="#1f2328" stroke-width="1.5" style="display:none"/>'
                 '<text id="scatter-search-label" font-size="11" '
                 'font-weight="700" fill="#1f2328" style="display:none"></text>')
    parts.append(f'<text x="{left + pw / 2:.1f}" y="{h - 8}" font-size="12" '
                 f'fill="#1f2328" text-anchor="middle">Shot quality '
                 f'(higher is better shots)</text>'
                 f'<text x="14" y="{top + ph / 2:.1f}" font-size="12" '
                 f'fill="#1f2328" text-anchor="middle" '
                 f'transform="rotate(-90 14 {top + ph / 2:.1f})">Actual points '
                 f'per shot</text></svg>')
    return "\n".join(parts)


def def_bar_chart(rows_def, names):
    """Small defensive visual: top 10 shot defenses, 2026-27.
    Horizontal bars, shot quality allowed. Shorter bar is better:
    it means opponents were forced into worse shots. Uses the
    defensive side of aggregate(), already computed."""
    top = rows_def[:10]
    w, row_h = 660, 30
    top_pad, bottom_pad = 8, 8
    label_w = 150
    bar_max = w - label_w - 60
    lo, hi = 0.90, 1.05
    h = top_pad + len(top) * row_h + bottom_pad
    parts = [f'<svg viewBox="0 0 {w} {h}" style="max-width:660px;width:100%;height:auto;display:block" role="img" aria-label="Top 10 shot defenses, shot quality allowed">'
             f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff" stroke="#d0d7de"/>']
    for i, (tid, s) in enumerate(top):
        v = s["def"]["xpps"]
        y = top_pad + i * row_h
        bw = max(4, (v - lo) / (hi - lo) * bar_max)
        parts.append(f'<text x="{label_w - 8}" y="{y + 19}" font-size="12" fill="#1f2328" text-anchor="end">{short_name(names.get(tid, tid))}</text>'
                     f'<rect x="{label_w}" y="{y + 5}" width="{bw:.1f}" height="18" fill="#0969da" fill-opacity="0.75"/>'
                     f'<text x="{label_w + bw + 6:.1f}" y="{y + 19}" font-size="12" fill="#1f2328">{v:.3f}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def d1_ids(season, names):
    """Team ids that are D1 in that season, from the ratings table.
    The shots files also hold non-D1 opponents (one or two games,
    tiny samples); they polluted the first draft of the top lists,
    so the page shows D1 teams only, like the rest of the site."""
    import csv
    rated = set()
    with open(BASE / f"data/ratings_{season.replace('-', '_')}.csv") as f:
        for row in csv.DictReader(f):
            rated.add(row["team"])
    return {tid for tid, name in names.items() if name in rated}


def team_table(rows, names, gp, title, subtitle, table_id="off-table"):
    # Digestible first view: Rank, Team, GP, Shot quality, Actual
    # points per shot, and 3P share. The rest (FGA/G, rim share and
    # FG%, 3P FG%, and the allowed columns) are extra columns, hidden
    # until the reader taps "Show more columns". Hot means actual is
    # well above shot quality (gap of 0.08 or more), cold is the
    # opposite; the Actual cell is coloured green for hot, blue for cold.
    lines = []
    if table_id:
        lines.append('<div class="search-wrap"><input id="filter-' + table_id + '" '
                     'class="search-input" type="search" '
                     'placeholder="Filter teams by name" autocomplete="off"></div>')
    lines.extend([f"<h2>{title}</h2><p class=\"note\">{subtitle}</p>",
             '<p class="legend"><span class="swatch hot-swatch"></span> Green: making more than the shots are worth (hot). '
             '<span class="swatch cold-swatch"></span> Blue: making less than the shots are worth (cold).</p>',
             f'<button type="button" class="toggle-cols" data-table="{table_id}">Show more columns</button>',
             '<div class="table-scroll"><table class="ratings" id="' + table_id + '">',
             "<thead><tr><th>Rank</th><th>Team</th><th>GP*</th>"
             "<th>Shot quality</th><th>Actual pts/shot</th><th>3P share</th>"
             "<th class=\"extra\">FGA/G</th><th class=\"extra\">Rim share</th>"
             "<th class=\"extra\">Rim FG%</th><th class=\"extra\">3P FG%</th>"
             "<th class=\"extra\">Shot quality allowed</th>"
             "<th class=\"extra\">Actual pts allowed</th></tr></thead><tbody>"])
    for rank, (tid, s) in enumerate(rows, 1):
        o, d = s["off"], s["def"]
        three_fg = ((o["zones"]["corner3"][0] * o["zones"]["corner3"][1]
                     + o["zones"]["above3"][0] * o["zones"]["above3"][1])
                    / max(1, o["zones"]["corner3"][1] + o["zones"]["above3"][1]))
        gap = o["pps"] - o["xpps"]
        hot_cold = "hot" if gap >= 0.08 else ("cold" if gap <= -0.08 else "")
        lines.append(
            f"<tr><td>{rank}</td><td>{names.get(tid, tid)}</td><td>{gp.get(tid, 0)}</td>"
            f"<td>{o['xpps']:.3f}</td><td class=\"{hot_cold}\">{o['pps']:.3f}</td>"
            f"<td>{o['three_share']:.1%}</td>"
            f"<td class=\"extra\">{o['fga'] / max(1, gp.get(tid, 1)):.1f}</td>"
            f"<td class=\"extra\">{o['rim_share']:.1%}</td>"
            f"<td class=\"extra\">{o['zones']['rim'][0]:.1%}</td>"
            f"<td class=\"extra\">{three_fg:.1%}</td>"
            f"<td class=\"extra\">{d['xpps']:.3f}</td>"
            f"<td class=\"extra\">{d['pps']:.3f}</td></tr>")
    lines.append("</tbody></table></div>")
    lines.append("<p class=\"footnote\">* GP counts every game in the "
                 "games file, including games against non-D1 opponents; "
                 "the ratings GP counts D1 games only. So a team can "
                 "show 11 GP here and 8 in the ratings.</p>")
    return "\n".join(lines)


def def_team_table(rows, names, gp, title, subtitle, table_id="def-table"):
    """Defensive shot profiles, best (lowest shot quality allowed) at
    the top. Rows are pre-sorted by defensive shot quality ascending,
    rank 1 is best. Zone FG% allowed comes from the defensive side of
    aggregate(). First view shows Rank, Team, GP, Shot quality
    allowed, Actual pts allowed, and Rim share allowed; the rest are
    extra columns behind the toggle."""
    lines = []
    if table_id:
        lines.append('<div class="search-wrap"><input id="filter-' + table_id + '" '
                     'class="search-input" type="search" '
                     'placeholder="Filter teams by name" autocomplete="off"></div>')
    lines.extend([f"<h2>{title}</h2><p class=\"note\">{subtitle}</p>",
             f'<button type="button" class="toggle-cols" data-table="{table_id}">Show more columns</button>',
             '<div class="table-scroll"><table class="ratings" id="' + table_id + '">',
             "<thead><tr><th>Rank</th><th>Team</th><th>GP*</th>"
             "<th>Shot quality allowed</th><th>Actual pts allowed</th>"
             "<th>Rim share allowed</th>"
             "<th class=\"extra\">FGA/G allowed</th>"
             "<th class=\"extra\">3P share allowed</th>"
             "<th class=\"extra\">Rim FG% allowed</th>"
             "<th class=\"extra\">Paint FG% allowed</th>"
             "<th class=\"extra\">Mid FG% allowed</th>"
             "<th class=\"extra\">Corner 3 FG% allowed</th>"
             "<th class=\"extra\">Above-break 3 FG% allowed</th></tr></thead><tbody>"])
    for rank, (tid, s) in enumerate(rows, 1):
        d = s["def"]
        z = d["zones"]
        lines.append(
            f"<tr><td>{rank}</td><td>{names.get(tid, tid)}</td><td>{gp.get(tid, 0)}</td>"
            f"<td>{d['xpps']:.3f}</td><td>{d['pps']:.3f}</td>"
            f"<td>{d['rim_share']:.1%}</td>"
            f"<td class=\"extra\">{d['fga'] / max(1, gp.get(tid, 1)):.1f}</td>"
            f"<td class=\"extra\">{d['three_share']:.1%}</td>"
            f"<td class=\"extra\">{z['rim'][0]:.1%}</td>"
            f"<td class=\"extra\">{z['paint'][0]:.1%}</td>"
            f"<td class=\"extra\">{z['mid'][0]:.1%}</td>"
            f"<td class=\"extra\">{z['corner3'][0]:.1%}</td>"
            f"<td class=\"extra\">{z['above3'][0]:.1%}</td></tr>")
    lines.append("</tbody></table></div>")
    lines.append("<p class=\"footnote\">* GP counts every game in the "
                 "games file, including games against non-D1 opponents; "
                 "the ratings GP counts D1 games only.</p>")
    return "\n".join(lines)


def def_top10_list(rows, names, title):
    """Top 10 by defensive xPPS allowed, lowest first. Rows pre-sorted."""
    out = [f"<h3>{title}</h3><ol>"]
    for tid, s in rows[:10]:
        out.append(f"<li>{names.get(tid, tid)}: {s['def']['xpps']:.3f} shot quality allowed, "
                   f"{s['def']['pps']:.3f} actual pts allowed</li>")
    out.append("</ol>")
    return "\n".join(out)


JS_TEMPLATE = r"""<script>
function $(id) { return document.getElementById(id); }
var TEAMS = __TEAMS__;
var DEFAULT_LABELS = __LABELS__;
var CHART_CACHE = null;
var CHART_FETCH = null;
function pct(x) { return (x * 100).toFixed(1) + "%"; }
function teamStatsText(t) {
  var madePct = t.fga ? (100 * t.made / t.fga).toFixed(1) + "%" : "0%";
  return t.fga + " shots plotted, " + t.made + " made (" + madePct +
    " from the field). Shot quality " + t.xpps.toFixed(3) + ", actual points per shot " + t.pps.toFixed(3) +
    ", rim share " + pct(t.rim) + ", 3P share " + pct(t.three) +
    ", rim FG% " + pct(t.rimfg) + ", 3P FG% " + pct(t.threefg) +
    ". Defense: shot quality allowed " + t.dxpps.toFixed(3) + ", actual points allowed " +
    t.dpps.toFixed(3) + ", rim share allowed " + pct(t.drim) +
    ", 3P share allowed " + pct(t.dthree) + ".";
}
function courtSVG(shots, name) {
  var dots = [];
  var sorted = shots.slice().sort(function (a, b) { return a[2] - b[2]; });
  for (var i = 0; i < sorted.length; i++) {
    var s = sorted[i];
    var sx = s[0] * 10, sy = s[1] * 10;
    if (s[2] === 1) {
      dots.push('<circle cx="' + sx + '" cy="' + sy + '" r="3.4" fill="#0969da" fill-opacity="0.7"/>');
    } else {
      dots.push('<circle cx="' + sx + '" cy="' + sy + '" r="3.4" fill="#ffffff" fill-opacity="0.85" stroke="#d73a49" stroke-width="1.2"/>');
    }
  }
  return '<svg viewBox="0 0 500 470" style="max-width:520px;width:100%;height:auto;display:block" role="img" aria-label="Shot chart for ' + name + '"><rect x="0" y="0" width="500" height="470" fill="#ffffff" stroke="#1f2328" stroke-width="2"/><rect x="190" y="0" width="120" height="190" fill="#f6f8fa" stroke="#656d76"/><circle cx="250" cy="190" r="60" fill="none" stroke="#656d76"/><path d="M 30 0 L 30 21 A 221 221 0 0 0 470 21 L 470 0" fill="none" stroke="#656d76" stroke-width="2"/><line x1="0" y1="470" x2="500" y2="470" stroke="#1f2328" stroke-width="2"/><circle cx="250" cy="235" r="60" fill="none" stroke="#d0d7de"/><circle cx="250" cy="8" r="8" fill="none" stroke="#e8590c" stroke-width="2"/>' + dots.join("") + '</svg>';
}
var ZONE_LABELS = ["Rim", "Paint", "Mid", "Corner 3", "Above-break 3"];
var ZONE_COLORS = ["#0969da", "#2da44e", "#e3b341", "#8250df", "#e8590c"];
function donutSVG(values, centerTop, centerBottom) {
  var total = 0;
  for (var i = 0; i < values.length; i++) { total += values[i].count; }
  if (!total) { return '<p class="note">No shots in this group.</p>'; }
  var circ = 2 * Math.PI * 60;
  var circles = "";
  var offset = 0;
  for (var j = 0; j < values.length; j++) {
    if (!values[j].count) { continue; }
    var len = circ * values[j].count / total;
    circles += '<circle cx="90" cy="90" r="60" fill="none" stroke="' + values[j].color + '" stroke-width="28" stroke-dasharray="' + len.toFixed(1) + ' ' + (circ - len).toFixed(1) + '" stroke-dashoffset="' + (-offset).toFixed(1) + '" transform="rotate(-90 90 90)"/>';
    offset += len;
  }
  return '<svg viewBox="0 0 180 180" style="width:180px;height:180px;display:block" role="img" aria-label="' + centerBottom + ' donut chart, ' + total + ' total">' + circles + '<text x="90" y="86" font-size="22" font-weight="700" fill="#1f2328" text-anchor="middle">' + centerTop + '</text><text x="90" y="106" font-size="12" fill="#656d76" text-anchor="middle">' + centerBottom + '</text></svg>';
}
function donutBlock(title, values, centerTop, centerBottom) {
  var total = 0;
  for (var i = 0; i < values.length; i++) { total += values[i].count; }
  var rows = "";
  for (var j = 0; j < values.length; j++) {
    var v = values[j];
    rows += '<li><span class="dot-swatch" style="background:' + v.color + '"></span>' + v.label + ': ' + v.count + ' (' + (total ? (100 * v.count / total).toFixed(1) : '0.0') + '%)</li>';
  }
  return '<div class="donut-block"><h4>' + title + '</h4>' + donutSVG(values, centerTop, centerBottom) + '<ul class="donut-legend">' + rows + '</ul></div>';
}
function sidePanelsHTML(t) {
  var taken = [], made = [];
  var takenTotal = 0, madeTotal = 0;
  for (var i = 0; i < 5; i++) {
    var z = (t.zones && t.zones[i]) || [0, 0];
    taken.push({ label: ZONE_LABELS[i], count: z[0], color: ZONE_COLORS[i] });
    made.push({ label: ZONE_LABELS[i], count: z[1], color: ZONE_COLORS[i] });
    takenTotal += z[0]; madeTotal += z[1];
  }
  return '<div class="shot-donuts">' + donutBlock("Shots taken", taken, String(takenTotal), "taken") + donutBlock("Shots made", made, String(madeTotal), "made") + '<p class="note donut-note">Same colors in both charts. A slice that is bigger in Made than in Taken is where the makes come from.</p></div>';
}
function loadChartData(cb) {
  if (CHART_CACHE) { cb(CHART_CACHE); return; }
  if (CHART_FETCH) { CHART_FETCH.then(cb); return; }
  CHART_FETCH = fetch("data/shot_charts_2026_27.json").then(function (r) {
    if (!r.ok) { throw new Error("shot data did not load"); }
    return r.json();
  }).then(function (d) { CHART_CACHE = d; return d; });
  CHART_FETCH.then(cb, function () {
    var el = $("team-chart-stats");
    if (el) { el.textContent = "Shot data did not load. Open this page from the site, not as a downloaded file, to load other teams."; }
  });
}
function loadTeamChart(tid) {
  var t = TEAMS[tid];
  if (!t) { return; }
  $("team-chart-title").textContent = t.name + ", 2026-27";
  $("team-chart-stats").textContent = "Loading shots for " + t.name + "...";
  var side = $("team-chart-side");
  if (side) { side.innerHTML = sidePanelsHTML(t); }
  loadChartData(function (data) {
    var entry = data.teams[tid];
    if (!entry) { $("team-chart-stats").textContent = "No shot data for " + t.name + "."; return; }
    $("team-chart").innerHTML = courtSVG(entry.shots, t.name);
    $("team-chart-stats").textContent = teamStatsText(t);
  });
}
function filterList(inputEl, listEl, onPick) {
  var q = inputEl.value.trim().toLowerCase();
  if (q.length < 1) { listEl.style.display = "none"; listEl.innerHTML = ""; return; }
  var matches = [];
  for (var tid in TEAMS) {
    var t = TEAMS[tid];
    if (t.name.toLowerCase().indexOf(q) !== -1) { matches.push({ tid: tid, name: t.name }); }
  }
  matches.sort(function (a, b) { return a.name.localeCompare(b.name); });
  matches = matches.slice(0, 8);
  if (matches.length === 0) { listEl.style.display = "none"; listEl.innerHTML = ""; return; }
  var html = "";
  for (var i = 0; i < matches.length; i++) {
    html += '<li><button type="button" data-tid="' + matches[i].tid + '">' + matches[i].name + '</button></li>';
  }
  listEl.innerHTML = html;
  listEl.style.display = "block";
  var btns = listEl.querySelectorAll("button");
  for (var j = 0; j < btns.length; j++) {
    btns[j].addEventListener("mousedown", function (e) {
      e.preventDefault();
      onPick(this.getAttribute("data-tid"));
    });
  }
}
function scatterXY(t) {
  return { x: 55 + (t.xpps - __SC_X0__) / __SC_XR__ * 590, y: 20 + 390 - (t.pps - __SC_Y0__) / __SC_YR__ * 390 };
}
function highlightScatter(tid) {
  var t = TEAMS[tid];
  if (!t) { return; }
  var p = scatterXY(t);
  var ring = $("scatter-highlight-ring"), dot = $("scatter-highlight"), lab = $("scatter-search-label");
  ring.setAttribute("cx", p.x); ring.setAttribute("cy", p.y); ring.style.display = "block";
  dot.setAttribute("cx", p.x); dot.setAttribute("cy", p.y); dot.style.display = "block";
  var isDefault = false;
  for (var i = 0; i < DEFAULT_LABELS.length; i++) { if (DEFAULT_LABELS[i].tid === tid) { isDefault = true; } }
  $("scatter-readout").textContent = t.name + ": shot quality " + t.xpps.toFixed(3) +
    " (rank " + t.rank + " of 365), actual points per shot " + t.pps.toFixed(3) + ", " + t.fga +
    " shots, " + t.made + " made. Defense: shot quality allowed " + t.dxpps.toFixed(3) +
    ", actual points allowed " + t.dpps.toFixed(3) + ", rim share allowed " + pct(t.drim) +
    ", 3P share allowed " + pct(t.dthree) + ".";
  if (isDefault) { lab.style.display = "none"; return; }
  var text = t.short + " " + t.xpps.toFixed(3) + ", " + t.pps.toFixed(3);
  var w = text.length * 6.4;
  var anchor = "start", lx = p.x + 10;
  if (lx + w > 655) { anchor = "end"; lx = p.x - 10; }
  function overlaps(x0, x1, y) {
    for (var k = 0; k < DEFAULT_LABELS.length; k++) {
      var d = DEFAULT_LABELS[k];
      if (x1 > d.x0 - 4 && x0 < d.x1 + 4 && Math.abs(y - d.y) < 16) { return true; }
    }
    return false;
  }
  var dy = -12;
  var x0 = anchor === "start" ? lx : lx - w;
  var x1 = anchor === "start" ? lx + w : lx;
  if (overlaps(x0, x1, p.y + dy)) { dy = 18; }
  if (overlaps(x0, x1, p.y + dy)) { dy = -24; }
  lab.textContent = text;
  lab.setAttribute("x", lx);
  lab.setAttribute("y", p.y + dy);
  lab.setAttribute("text-anchor", anchor);
  lab.style.display = "block";
}
function pickTeam(tid) {
  var t = TEAMS[tid];
  if (!t) { return; }
  $("team-search").value = t.name;
  $("scatter-search").value = t.name;
  $("team-list").style.display = "none";
  $("scatter-list").style.display = "none";
  loadTeamChart(tid);
  highlightScatter(tid);
}
function selectTeam(tid) { pickTeam(tid); }
function selectScatter(tid) { pickTeam(tid); }
function bindTableFilter(inputId, tableId) {
  var inp = $(inputId);
  if (!inp) { return; }
  inp.addEventListener("input", function () {
    var q = inp.value.trim().toLowerCase();
    var rows = document.querySelectorAll("#" + tableId + " tbody tr");
    for (var i = 0; i < rows.length; i++) {
      var cells = rows[i].getElementsByTagName("td");
      var name = cells.length > 1 ? cells[1].textContent.toLowerCase() : "";
      rows[i].style.display = (q === "" || name.indexOf(q) !== -1) ? "" : "none";
    }
  });
}
(function () {
  var ts = $("team-search"), tl = $("team-list");
  if (ts) {
    ts.addEventListener("input", function () { filterList(ts, tl, selectTeam); });
    ts.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); var first = tl.querySelector("button"); if (first) { selectTeam(first.getAttribute("data-tid")); } }
    });
    ts.addEventListener("blur", function () { setTimeout(function () { tl.style.display = "none"; }, 200); });
  }
  var ss = $("scatter-search"), sl = $("scatter-list");
  if (ss) {
    ss.addEventListener("input", function () { filterList(ss, sl, selectScatter); });
    ss.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); var first = sl.querySelector("button"); if (first) { selectScatter(first.getAttribute("data-tid")); } }
    });
    ss.addEventListener("blur", function () { setTimeout(function () { sl.style.display = "none"; }, 200); });
  }
  bindTableFilter("filter-off-2026-27", "off-2026-27");
  bindTableFilter("filter-def-2026-27", "def-2026-27");
  bindTableFilter("filter-off-2025-26", "off-2025-26");
  bindTableFilter("filter-def-2025-26", "def-2025-26");
  var toggles = document.querySelectorAll(".toggle-cols");
  for (var k = 0; k < toggles.length; k++) {
    toggles[k].addEventListener("click", function () {
      var tbl = document.getElementById(this.getAttribute("data-table"));
      if (!tbl) { return; }
      var showing = tbl.classList.toggle("show-all");
      this.textContent = showing ? "Hide extra columns" : "Show more columns";
    });
  }
})();
</script>
"""


def build_search_js(teams_js, default_labels_js, axes=None):
    js = JS_TEMPLATE.replace("__TEAMS__", json.dumps(teams_js, separators=(",", ":"))).replace("__LABELS__", json.dumps(default_labels_js, separators=(",", ":")))
    if axes is None:
        axes = (0.97, 1.12, 0.85, 1.35)
    x0, x1, y0, y1 = axes
    js = (js.replace("__SC_X0__", repr(x0)).replace("__SC_XR__", repr(round(x1 - x0, 3)))
            .replace("__SC_Y0__", repr(y0)).replace("__SC_YR__", repr(round(y1 - y0, 3))))
    return js


def main():
    shots25 = load_shots("2025-26")
    shots26 = load_shots("2026-27")
    rates = zone_rates(shots25)
    print("zone rates 2025-26:",
          {z: (round(v[0], 3), v[1]) for z, v in rates.items()}, flush=True)
    names25, gp25 = team_names("2025-26")
    names26, gp26 = team_names("2026-27")
    agg25 = aggregate(shots25, rates, game_pairs("2025-26"))
    agg26 = aggregate(shots26, rates, game_pairs("2026-27"))
    sum25 = {t: summary(v) for t, v in agg25.items()}
    sum26 = {t: summary(v) for t, v in agg26.items()}
    # reconciliation: total coord-known FGA in each file
    for label, shots, agg in (("2025-26", shots25, agg25),
                              ("2026-27", shots26, agg26)):
        coord = sum(1 for s in shots if s["x"] is not None)
        agg_fga = sum(sum(v[0] for v in t["off"].values()) for t in agg.values())
        print(f"{label}: shots {len(shots)}, coord-known {coord}, "
              f"aggregated off FGA {agg_fga}, teams {len(agg)}", flush=True)
        assert coord == agg_fga, "offense FGA does not reconcile"
    # Compact per-team shot data for the search selector, 2026-27 only.
    # One JSON file, loaded by the page only when a team is selected,
    # so the page itself stays fast and does not embed 178k dots.
    # Shots are [x, y, made] with x/y as ints and made as 1/0;
    # y is clamped to the baseline and heaves past half court are
    # left out, matching court_chart. D1 teams only.
    d1_25 = d1_ids("2025-26", names25)
    d1_26 = d1_ids("2026-27", names26)
    chart_data = {"season": "2026-27", "teams": {}}
    for sh in shots26:
        if sh["x"] is None or str(sh["team_id"]) not in d1_26:
            continue
        y = sh["y"]
        if y > 47:
            continue
        if y < 0:
            y = 0.0
        entry = chart_data["teams"].setdefault(str(sh["team_id"]), {
            "name": names26.get(str(sh["team_id"]), str(sh["team_id"])),
            "shots": []})
        entry["shots"].append([int(sh["x"]), int(y),
                              1 if sh["made"] is True else 0])
    chart_path = BASE / "data" / "shot_charts_2026_27.json"
    chart_path.write_text(json.dumps(chart_data, separators=(",", ":")))
    n_chart = sum(len(v["shots"]) for v in chart_data["teams"].values())
    print("shot chart JSON:", chart_path, chart_path.stat().st_size,
          "bytes,", len(chart_data["teams"]), "teams,", n_chart, "shots",
          flush=True)
    print(f"D1 teams: 2025-26 {len(d1_25)}, 2026-27 {len(d1_26)}", flush=True)
    rows26 = sorted(((t, s) for t, s in sum26.items() if t in d1_26),
                    key=lambda kv: -kv[1]["off"]["xpps"])
    rows25 = sorted(((t, s) for t, s in sum25.items() if t in d1_25),
                    key=lambda kv: -kv[1]["off"]["xpps"])
    rows26_def = sorted(((t, s) for t, s in sum26.items() if t in d1_26),
                        key=lambda kv: kv[1]["def"]["xpps"])
    rows25_def = sorted(((t, s) for t, s in sum25.items() if t in d1_25),
                        key=lambda kv: kv[1]["def"]["xpps"])
    print(f"defense top 2025-26: {[(names25.get(t, t), round(s['def']['xpps'], 3)) for t, s in rows25_def[:3]]}", flush=True)
    print(f"defense top 2026-27: {[(names26.get(t, t), round(s['def']['xpps'], 3)) for t, s in rows26_def[:3]]}", flush=True)
    # UT Martin note, computed from the data, not hardcoded: the best
    # 2025-26 shot defense, and the league-wide shares it beat.
    utm_tid = next((t for t, n in names25.items() if n.startswith("UT Martin")), None)
    utm_note = ""
    if utm_tid is not None and utm_tid in sum25:
        _ud = sum25[utm_tid]["def"]
        _tot = sum(s["def"]["fga"] for _, s in rows25)
        _rim = sum(s["def"]["zones"]["rim"][1] for _, s in rows25) / max(1, _tot)
        _paint = sum(s["def"]["zones"]["paint"][1] for _, s in rows25) / max(1, _tot)
        _mid = sum(s["def"]["zones"]["mid"][1] for _, s in rows25) / max(1, _tot)
        utm_note = (f"Example: UT Martin had the best shot defense in 2025-26 at "
                    f"{_ud['xpps']:.3f} shot quality allowed. Opponents took only "
                    f"{_ud['rim_share']:.1%} of their shots at the rim, against "
                    f"{_rim:.1%} league wide, and were forced into the paint "
                    f"{_ud['zones']['paint'][1] / max(1, _ud['fga']):.1%} and mid-range "
                    f"{_ud['zones']['mid'][1] / max(1, _ud['fga']):.1%} instead "
                    f"(league paint {_paint:.1%}, mid {_mid:.1%}).")

    # player shot table, 2026-27, min 40 FGA with coordinates
    players = json.load(open(BASE / "data/players_2026_27.json"))["players"]
    pname = {str(p["athlete_id"]): (p["name"], p["team"]) for p in players}
    p_agg = defaultdict(lambda: [0, 0.0, 0, 0, 0])
    for sh in shots26:
        if sh["x"] is None or sh.get("athlete_id") is None:
            continue
        a = p_agg[str(sh["athlete_id"])]
        a[0] += 1
        a[1] += rates[sh["zone"]][0] * sh["points_value"]
        a[2] += sh["points"] if sh["made"] is not None else 0
        if sh["zone"] == "rim":
            a[3] += 1
        if sh["zone"] in ("corner3", "above3"):
            a[4] += 1
    plist = [(aid, v) for aid, v in p_agg.items() if v[0] >= 40]
    plist.sort(key=lambda kv: -kv[1][0])
    print(f"player table: {len(plist)} players with 40+ coord-known FGA "
          f"in 2026-27", flush=True)
    # Data for the search boxes: one small record per 2026-27 D1 team.
    # The shot dots themselves stay out of the page and load from
    # data/shot_charts_2026_27.json only when a team is picked.
    # Per-zone plotted counts for the donuts, one pass over 2026-27
    # shots. Plotted only, heaves left out, so the donut totals match
    # the court chart totals.
    _zone_counts = {}
    for _sh in shots26:
        if _sh["x"] is None or str(_sh["team_id"]) not in d1_26:
            continue
        if _sh["y"] is not None and _sh["y"] > 47:
            continue
        _zc = _zone_counts.setdefault(str(_sh["team_id"]), {
            z: [0, 0] for z in ZONES})
        _zc[_sh["zone"]][0] += 1
        if _sh["made"] is True:
            _zc[_sh["zone"]][1] += 1
    teams_js = {}
    for rank26, (tid26, s26) in enumerate(rows26, 1):
        o26, d26 = s26["off"], s26["def"]
        three_n = o26["zones"]["corner3"][1] + o26["zones"]["above3"][1]
        three_made = (o26["zones"]["corner3"][0] * o26["zones"]["corner3"][1]
                      + o26["zones"]["above3"][0] * o26["zones"]["above3"][1])
        _zc26 = _zone_counts.get(str(tid26), {z: [0, 0] for z in ZONES})
        teams_js[str(tid26)] = {
            "tid": str(tid26),
            "name": names26.get(tid26, str(tid26)),
            "short": short_name(names26.get(tid26, str(tid26))),
            "rank": rank26, "gp": gp26.get(tid26, 0),
            "fga": o26["fga"], "made": int(round(o26["fgpct"] * o26["fga"])),
            "xpps": round(o26["xpps"], 3), "pps": round(o26["pps"], 3),
            "rim": round(o26["rim_share"], 3),
            "three": round(o26["three_share"], 3),
            "rimfg": round(o26["zones"]["rim"][0], 3),
            "threefg": round(three_made / three_n, 3) if three_n else 0.0,
            "dxpps": round(d26["xpps"], 3), "dpps": round(d26["pps"], 3),
            "drim": round(d26["rim_share"], 3),
            "dthree": round(d26["three_share"], 3),
            "zones": [[_zc26[z][0], _zc26[z][1]] for z in ZONES],
        }
    # Default scatter label boxes, in SVG units, for the JS overlap
    # check when a searched team gets a label. Same geometry as
    # scatter_chart: viewBox 660x460, left 55, right 15, top 20,
    # bottom 50, font 11, axes from scatter_axes(rows26).
    axes26 = scatter_axes(rows26)
    print(f"scatter axes 2026-27: x {axes26[0]}-{axes26[1]}, "
          f"y {axes26[2]}-{axes26[3]}", flush=True)
    def _spx(x):
        return 55 + (x - axes26[0]) / (axes26[1] - axes26[0]) * 590
    def _spy(y):
        return 20 + 390 - (y - axes26[2]) / (axes26[3] - axes26[2]) * 390
    default_labels_js = []
    for _name, _anchor, _dx, _dy in [
            ("Illinois Fighting Illini", "end", -10, -8),
            ("Iowa Hawkeyes", "start", 10, -10),
            ("Notre Dame Fighting Irish", "end", -10, 18),
            ("Saint Louis Billikens", "end", -10, -8),
            ("South Dakota Coyotes", "end", -10, 16)]:
        _tid, _s = {names26.get(t, t): (t, s) for t, s in rows26}[_name]
        _cx, _cy = _spx(_s["off"]["xpps"]), _spy(_s["off"]["pps"])
        _txt = (f"{short_name(_name)} {_s['off']['xpps']:.3f}, "
                f"{_s['off']['pps']:.3f}")
        _w = len(_txt) * 6.4
        _x = _cx + _dx if _anchor == "start" else _cx + _dx - _w
        default_labels_js.append({"tid": str(_tid), "x0": round(_x, 1),
                                  "x1": round(_x + _w, 1),
                                  "y": round(_cy + _dy, 1)})

    css = (BASE / "index.html").read_text().split("<style>")[1].split("</style>")[0]
    css += ("\n h2, h3 { scroll-margin-top: 70px; }\n"
            " .chart-wrap { overflow: visible; }\n"
            " .chart-wrap svg { max-width: 100%; height: auto; }\n"
            " .court-layout { display: flex; gap: 24px; align-items: flex-start; flex-wrap: wrap; }\n"
            " .court-main { flex: 1 1 520px; max-width: 520px; min-width: 0; }\n"
            " .court-side { flex: 1 1 260px; min-width: 260px; max-width: 360px; }\n"
            " .shot-donuts { display: flex; flex-direction: column; gap: 16px; }\n"
            " .donut-block h4 { margin: 4px 0 6px; font-size: 15px; }\n"
            " .donut-block svg { margin: 0 auto; }\n"
            " .donut-legend { list-style: none; margin: 6px 0 0; padding: 0; font-size: 13px; }\n"
            " .donut-legend li { margin: 3px 0; }\n"
            " .donut-note { margin-top: 0; }\n"
            " @media (max-width: 700px) { .court-main, .court-side { flex-basis: 100%; max-width: 100%; } }\n"
            " .search-wrap { position: relative; max-width: 480px; margin: 8px 0; }\n"
            " .search-input { width: 100%; padding: 10px 12px; font-size: 16px;\n"
            "   border: 1px solid #d0d7de; border-radius: 6px; box-sizing: border-box; }\n"
            " .search-list { position: absolute; left: 0; right: 0; top: 100%;\n"
            "   background: #fff; border: 1px solid #d0d7de; border-radius: 6px;\n"
            "   margin: 2px 0 0; padding: 0; list-style: none; z-index: 30;\n"
            "   max-height: 240px; overflow-y: auto;\n"
            "   box-shadow: 0 4px 12px rgba(0,0,0,0.12); }\n"
            " .search-list li button { display: block; width: 100%; text-align: left;\n"
            "   padding: 9px 12px; background: none; border: 0; font-size: 15px;\n"
            "   cursor: pointer; }\n"
            " .search-list li button:hover { background: #eef4ff; }\n"
            " .summary-box { background: #f6f8fa; border: 1px solid #d0d7de;\n"
            "   border-radius: 8px; padding: 12px 16px; margin: 12px 0; }\n"
            " .summary-box ul { margin: 6px 0 0; padding-left: 20px; }\n"
            " .summary-box li { margin: 6px 0; font-size: 15px; }\n"
            " .takeaway { background: #fff8e6; border-left: 4px solid #e3b341;\n"
            "   padding: 10px 14px; border-radius: 4px; }\n"
            " .legend { font-size: 13px; color: #656d76; margin: 4px 0; }\n"
            " .chart-legend { font-size: 14px; color: #1f2328; margin: 8px 0;\n"
            "   display: flex; flex-wrap: wrap; gap: 4px 16px; align-items: center; }\n"
            " .dot-swatch { display: inline-block; width: 12px; height: 12px;\n"
            "   border-radius: 50%; vertical-align: middle; margin-right: 4px; }\n"
            " .make-dot { background: #0969da; opacity: 0.7; }\n"
            " .miss-dot { background: #ffffff; border: 1.5px solid #d73a49;\n"
            "   box-sizing: border-box; }\n"
            " .scatter-dot { background: #656d76; opacity: 0.55; }\n"
            " .swatch { display: inline-block; width: 12px; height: 12px;\n"
            "   border-radius: 3px; vertical-align: middle; margin: 0 2px; }\n"
            " .hot-swatch { background: #2da44e; }\n"
            " .cold-swatch { background: #0969da; }\n"
            " td.hot { background: #d1f2d1; font-weight: 700; }\n"
            " td.cold { background: #dbeafe; }\n"
            " .toggle-cols { padding: 6px 12px; font-size: 14px; margin: 4px 0 8px;\n"
            "   border: 1px solid #d0d7de; border-radius: 6px; background: #fff;\n"
            "   cursor: pointer; }\n"
            " table.ratings th.extra, table.ratings td.extra { display: none; }\n"
            " table.ratings.show-all th.extra, table.ratings.show-all td.extra { display: table-cell; }\n"
            " details.more-section { margin-top: 24px; }\n"
            " details.more-section summary { cursor: pointer; font-size: 17px;\n"
            "   font-weight: 700; padding: 10px 0; }\n"
            " .footnote { font-size: 13px; color: #656d76; }\n")
    def _fmt_ds(ds):
        return datetime.strptime(ds, "%Y%m%d").strftime("%b %-d")
    # Datestamp from the mined files themselves, never hardcoded:
    # games mined and shots in each season, and the latest shot
    # date. If the mined files lag the games file, say so plainly
    # instead of leaving the page silently stale.
    _shot_dates26 = sorted({s["date"] for s in shots26})
    _through26 = _shot_dates26[-1] if _shot_dates26 else "20261127"
    _mined_games26 = len({s["event_id"] for s in shots26})
    _mined_games25 = len({s["event_id"] for s in shots25})
    _games26 = json.load(open(BASE / "data/games_2026_27.json"))
    _latest_game26 = max(g["date"] for g in _games26
                         if g["home_score"] or g["away_score"])
    _lag_games = sum(1 for g in _games26
                     if g["date"] > _through26
                     and (g["home_score"] or g["away_score"]))
    _stale_warn = ""
    if _lag_games:
        _stale_warn = (
            f'<p class="warn"><strong>Shot data is behind the ratings.</strong> '
            f'This page is through {_fmt_ds(_through26)} games; the ratings '
            f'are through {_fmt_ds(_latest_game26)} games, so {_lag_games} '
            f'games played since are not in the shot tables or scatter yet.</p>')
    # Shot coverage varies by team: some games have no play-by-play
    # feed, so their shots never enter the mined file. Box FGA here
    # is the players file total (all games, including non-D1
    # opponents, so coverage reads a little low for teams that
    # played non-D1 opponents). Median mined FGA per game and the
    # teams under 40 a game are computed from the current data.
    _box_fga = defaultdict(int)
    for _p in players:
        _box_fga[_p["team"]] += (_p.get("totals") or {}).get("fga", 0)
    _fga_per_g = [(s["off"]["fga"] / max(1, gp26.get(tid, 1)),
                   names26.get(tid, tid)) for tid, s in rows26]
    _med_fga_g = statistics.median(v for v, _ in _fga_per_g)
    _thin_teams = sorted(n for v, n in _fga_per_g if v < 40)
    _cov_bits = []
    _iowa_pct = None
    for _name in ("Iowa Hawkeyes", "North Carolina A&T Aggies",
                  "Illinois Fighting Illini"):
        _tid = next((t for t, n in names26.items() if n == _name), None)
        if _tid is None or _tid not in teams_js:
            continue
        _mined = teams_js[str(_tid)]["fga"]
        _box = _box_fga.get(_name, 0)
        if _box:
            _cov_bits.append(
                f"{short_name(_name)} {_mined} mined vs {_box} box "
                f"({_mined / _box:.0%})")
            if _name == "Iowa Hawkeyes":
                _iowa_pct = _mined / _box
    _coverage_note = (
        f"<p class=\"note\"><strong>Shot coverage varies by team.</strong> "
        f"Median mined field-goal attempts are {_med_fga_g:.1f} per game; "
        f"a team well below that usually had a game or two with no "
        f"play-by-play feed, so those shots are missing, not zero. "
        + ("Coverage, mined vs box-score FGA: " + "; ".join(_cov_bits) + ". "
           if _cov_bits else "")
        + ("Thin coverage (under 40 mined FGA per game): "
           + ", ".join(short_name(n) for n in _thin_teams) + ". " if _thin_teams else "")
        + (f"Iowa is one of the five scatter-labelled hot teams on only about "
           f"{_iowa_pct:.0%} of its shots, so read its hot shooting with that in mind.</p>"
           if _iowa_pct is not None else "</p>"))
    # The three notes below move to the bottom of the page, after
    # the tables, so a first-time visitor sees the scatter and
    # the shot tables first. _in_short is built here because it
    # needs rows26/rows26_def/rows25_def, but it is only appended
    # in the Notes block at the bottom.
    _in_short = (
        "<div class=\"summary-box\"><strong>In short:</strong><ul>"
        f"<li>Shot quality means how good the shots are. Layups and open threes are good shots. Long twos are bad shots.</li>"
        f"<li>Illinois takes good shots and is making far more than they are worth, so expect its scoring per shot to cool off.</li>"
        f"<li>Best shots this season: {names26.get(rows26[0][0], '')}, {rows26[0][1]['off']['xpps']:.3f}. Best at forcing bad shots: {names26.get(rows26_def[0][0], '')}, {rows26_def[0][1]['def']['xpps']:.3f} allowed this season; {names25.get(rows25_def[0][0], '')}, {rows25_def[0][1]['def']['xpps']:.3f} allowed last season.</li>"
        f"<li>This page describes how teams play. It does not predict spreads. The full best-to-worst lists are at the bottom of the page.</li>"
        "</ul></div>\n")
    html = []
    html.append("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
                "<title>Shot Profiles - College Ratings</title>\n<style>" + css + "</style>\n"
                "</head>\n<body>\n<h1>Shot Profiles</h1>\n"
                f"<p class=\"datestamp\">2026-27 through {_fmt_ds(_through26)} games "
                f"({_mined_games26:,} games mined, {len(shots26):,} shots); "
                f"2025-26 full season for comparison ({_mined_games25:,} games, "
                f"{len(shots25):,} shots)</p>\n"
                "<nav class=\"topnav\">\n"
                "<a href=\"index.html\">Home</a>\n"
                "<a href=\"ratings.html\">Ratings</a>\n"
                "<a href=\"players.html\">Players</a>\n"
                "<a href=\"predictions.html\">Predictions</a>\n"
                "<a href=\"distributions.html\">Distributions</a>\n"
                "<a href=\"3season.html\">3-Season</a>\n"
                "<a href=\"shot-profiles.html\">Shot Profiles</a>\n"
                "<a href=\"players/\">Top players</a>\n"
                "<a href=\"history.html\">History</a>\n"
                "<a href=\"how-to-read.html\">How to read</a>\n</nav>\n"
                "<p class=\"lede\">Which teams take good shots, and which make them.</p>\n")
    # First screen, in this order: scatter plot, then the Illinois
    # shot chart, each with a short takeaway underneath. The Saint
    # Louis chart moves further down, after the 2026-27 tables.
    def team_id_by_name(names, want):
        for tid, name in names.items():
            if name == want:
                return tid
        return None
    ill_id = team_id_by_name(names26, "Illinois Fighting Illini")
    slu_id = team_id_by_name(names26, "Saint Louis Billikens")
    html.append("<h2>Every team at a glance, 2026-27</h2>"
                "<p class=\"note\">Each dot is one team. Dots above the dashed line are making more than their shots are worth. Dots below it are making less.</p>"
                '<div class="search-wrap"><input id="scatter-search" class="search-input" '
                'type="search" placeholder="Search a team on the scatter, for example Duke" '
                'autocomplete="off" aria-label="Search a team on the scatter">'
                '<ul id="scatter-list" class="search-list" style="display:none"></ul></div>'
                '<p class="note" id="scatter-readout">Search a team above to highlight it on the scatter and see its shot chart below. '
                "Illinois, Iowa, Notre Dame, Saint Louis, and South Dakota are labelled already.</p>")
    html.append(scatter_chart(rows26, names26, axes26))
    html.append(SCATTER_LEGEND)
    html.append('<p class="takeaway"><strong>Takeaway:</strong> Illinois, Iowa, and Notre Dame sit well above the line. They are making far more than their shots are worth. South Dakota sits almost on the line: the best shots in the country, making about what they should.</p>')
    ill_svg = ""
    ill_side = ""
    ill_stats = ""
    if ill_id is not None:
        ill_chart = court_chart(shots26, ill_id, "Illinois Fighting Illini",
                                "2026-27")
        _s = ill_chart.index("<svg")
        _e = ill_chart.index("</svg>") + len("</svg>")
        ill_svg = ill_chart[_s:_e]
        _taken, _made = team_zone_counts(shots26, ill_id)
        ill_side = zone_donuts_html(_taken, _made)
        ill_rec = teams_js.get(str(ill_id), {})
        ill_stats = (f"{ill_rec.get("fga", 0)} shots plotted, "
                     f"{ill_rec.get("made", 0)} made "
                     f"({ill_rec.get("made", 0) / max(1, ill_rec.get("fga", 1)):.1%} from the field). "
                     f"Shot quality {ill_rec.get("xpps", 0):.3f}, "
                     f"actual points per shot {ill_rec.get("pps", 0):.3f}, "
                     f"rim share {ill_rec.get("rim", 0):.1%}, "
                     f"3P share {ill_rec.get("three", 0):.1%}.")
    html.append("<h3>Find any team: shot chart</h3>"
                "<p class=\"note\">Type a team name and tap it. The chart below swaps "
                "to that team, and the team is highlighted on the scatter above too. "
                "Illinois is the default. Shot dots load only when "
                "you pick a team, so the page stays fast.</p>"
                '<div class="search-wrap"><input id="team-search" class="search-input" '
                'type="search" placeholder="Search a team, for example Duke" '
                'value="Illinois Fighting Illini" autocomplete="off" '
                'aria-label="Search a team for the shot chart">'
                '<ul id="team-list" class="search-list" style="display:none"></ul></div>'
                '<h3 id="team-chart-title">Illinois Fighting Illini, 2026-27</h3>'
                '<p class="note" id="team-chart-stats">' + ill_stats + "</p>"
                '<div class="court-layout"><div class="court-main">'
                '<div id="team-chart" class="chart-wrap">' + ill_svg + "</div>"
                + COURT_LEGEND + '</div>'
                '<div id="team-chart-side" class="court-side">' + ill_side + "</div></div>"
                '<p class="takeaway"><strong>Takeaway:</strong> Illinois lives at the rim and behind the three point line and almost never shoots from mid range. It is making far more than those shots are worth, so expect scoring per shot to fall back.</p>')
    if slu_id is not None:
        html.append("<h2>One more example: Saint Louis</h2>"
                    "<p class=\"note\">Saint Louis takes the second best shots in the country this season. "
                    "Compare its chart with Illinois above.</p>")
        html.append(court_chart(shots26, slu_id, "Saint Louis Billikens",
                                "2026-27"))
    html.append("<h2>Defense at a glance, 2026-27</h2>"
                "<p class=\"note\">The 10 teams that force the worst shots so far. Shorter bar is better: "
                "opponents were forced into worse shots.</p>")
    html.append(def_bar_chart(rows26_def, names26))
    html.append(DEF_BAR_LEGEND)
    html.append(f'<p class="takeaway"><strong>Takeaway:</strong> {names26.get(rows26_def[0][0], "")} forces the worst shots so far, {rows26_def[0][1]["def"]["xpps"]:.3f} shot quality allowed. The best defenses keep opponents away from the rim and push them into long twos.</p>')
    html.append('<details class="more-section"><summary>Full list, best to worst</summary>')
    _gp26_vals = sorted(gp26.get(tid, 0) for tid, _ in rows26)
    _gp26_lo, _gp26_hi = _gp26_vals[0], _gp26_vals[-1]
    html.append(team_table(
        rows26, names26, gp26, "2026-27 team shot profiles, best to worst",
        f"Best shots at the top, rank 1 to 365. Early season: "
        f"{_gp26_lo} to {_gp26_hi} games per team (GP counts non-D1 games "
        f"too), so these numbers will move. The 2025-26 table "
        f"further down is the stable one.", table_id="off-2026-27"))
    html.append("<h2>2026-27 defensive shot profiles</h2>"
                "<p class=\"note\">Best shot defense at the top, ranked by shot quality allowed, "
                "lowest is best. Shot quality allowed is how good the shots are that a team lets opponents take, "
                "not whether opponents make them. A low number means "
                "opponents are forced into bad shots. Use the filter box to find a team, "
                "or search a team above to see its offense and defense together.</p>")
    html.append(def_top10_list(rows26_def, names26,
                               "Best shot defense, 2026-27 (lowest shot quality allowed)"))
    html.append(def_team_table(
        rows26_def, names26, gp26, "2026-27 defensive shot profiles",
        f"Sorted by shot quality allowed, best at the top, rank 1 to 365. Early season: "
        f"{_gp26_lo} to {_gp26_hi} games per team (GP counts non-D1 games too), "
        f"so these numbers will move.", table_id="def-2026-27"))

    html.append("<h2>2026-27 players: most shots</h2>"
                "<p class=\"note\">Players with 40 or more field-goal "
                "attempts in 2026-27, by attempts. Shot quality is expected points per shot "
                "from location; actual points per shot is what went in.</p>"
                '<div class="table-scroll"><table class="ratings">'
                "<thead><tr><th>Player</th><th>Team</th><th>FGA</th><th>Shot quality</th>"
                "<th>Actual pts/shot</th><th>Rim share</th><th>3P share</th></tr></thead><tbody>")
    for aid, v in plist[:25]:
        name, team = pname.get(aid, (aid, ""))
        html.append(f"<tr><td>{name}</td><td>{team}</td><td>{v[0]}</td>"
                    f"<td>{v[1] / v[0]:.3f}</td><td>{v[2] / v[0]:.3f}</td>"
                    f"<td>{v[3] / v[0]:.1%}</td><td>{v[4] / v[0]:.1%}</td></tr>")
    html.append("</tbody></table></div>")

    def top_list(rows, key, title, fmt, n=10, reverse=True):
        srt = sorted(rows, key=lambda kv: key(kv[1]), reverse=reverse)[:n]
        out = [f"<h3>{title}</h3><ol>"]
        for tid, s in srt:
            out.append(f"<li>{names25.get(tid, tid)}: {fmt(s)}</li>")
        out.append("</ol>")
        return "\n".join(out)
    html.append("<h2>2025-26: the stable picture</h2>"
                "<p class=\"note\">Full season, 6,275 games. These are the teams "
                "whose shot profiles held up over a whole season.</p>")
    html.append(top_list(rows25, lambda s: s["off"]["xpps"], "Best shot selection",
                         lambda s: f"{s['off']['xpps']:.3f} shot quality, {s['off']['pps']:.3f} actual pts/shot"))
    html.append(top_list(rows25, lambda s: s["def"]["xpps"], "Best shot defense (lowest shot quality allowed)",
                         lambda s: f"{s['def']['xpps']:.3f} allowed, {s['def']['pps']:.3f} actual pts allowed",
                         reverse=False))
    html.append(top_list(rows25, lambda s: s["off"]["three_share"], "Most three-heavy (3P share)",
                         lambda s: f"{s['off']['three_share']:.1%} of shots, {s['off']['xpps']:.3f} shot quality"))
    html.append(top_list(rows25, lambda s: s["off"]["rim_share"], "Most rim-heavy (rim share)",
                         lambda s: f"{s['off']['rim_share']:.1%} of shots, {s['off']['xpps']:.3f} shot quality"))
    html.append(team_table(
        rows25, names25, gp25, "2025-26 team shot profiles (full season)",
        "Sorted by shot quality, best at the top, rank 1 to 365. "
        "Full-season table, the one to compare 2026-27 against.", table_id="off-2025-26"))

    html.append("<h2>2025-26 defensive shot profiles (full season)</h2>"
                "<p class=\"note\">Best shot defense at the top, ranked by shot quality allowed, "
                "lowest is best. " + utm_note + "</p>")
    html.append(def_top10_list(rows25_def, names25,
                               "Best shot defense, 2025-26 (lowest shot quality allowed)"))
    html.append(def_team_table(
        rows25_def, names25, gp25, "2025-26 defensive shot profiles (full season)",
        "Sorted by shot quality allowed, best at the top, rank 1 to 365. "
        "Full-season table, the one to compare 2026-27 against.", table_id="def-2025-26"))
    html.append("<h2>Win-probability flow: three games</h2>"
                "<p class=\"note\">Home win probability over the game, from the mined "
                "ESPN live series. These are the games the earlier reports kept "
                "citing as examples.</p>")
    html.append(wp_chart("401909566", "2026-27", "Duke Blue Devils",
                         "Illinois Fighting Illini", "Illinois 99, Duke 78",
                         "Illinois at Duke, Nov 17, 2026. The model had Duke about "
                         "70% pregame; Illinois won by 21."))
    html.append(wp_chart("401828464", "2025-26", "Duquesne Dukes",
                         "Richmond Spiders", "Duquesne 79, Richmond 77",
                         "Mar 7, 2026. Duquesne trailed by 30, was down 21 at half, "
                         "and won. Home win prob bottomed at 0.008."))
    html.append(wp_chart("401824361", "2025-26", "New Hampshire Wildcats",
                         "Boston University Terriers", "New Hampshire 88, Boston U 82",
                         "Dec 6, 2025. New Hampshire trailed by 16 with 5:00 left "
                         "and won. Home win prob bottomed at 0.001."))
    html.append("</details>")
    # Notes that used to lead the page, now at the bottom after
    # the tables, so the scatter and shot tables come first.
    html.append('<div class="site-notes"><details><summary>Notes</summary>'
                + _stale_warn + _coverage_note + _in_short
                + "</details></div>")
    html.append("<footer>Built from the mined ESPN play-by-play and shot "
                "coordinates in data/mined/. Zone rates from full 2025-26. "
                "Linked from the site topnav. Rebuilt by daily_update.sh from "
                "the mined shot files.</footer>\n"
                "<p class=\"footnote\">Technical note: shot quality is xPPS, expected points per shot from shot location, using the 2025-26 league rate for each zone. Actual points per shot is PPS, what actually went in. Shot quality allowed is the same idea for opponents.</p>\n")
    html.append(build_search_js(teams_js, default_labels_js, axes26))
    html.append("</body>\n</html>\n")
    out = BASE / "shot-profiles.html"
    out.write_text("\n".join(html))
    print(f"wrote {out} {out.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
    main()
