"""Paper-trading totals experiment tracker (Dec 17, 2026).

Pre-registered in docs/paper_totals_experiment.md before any
forward results existed. Paper only: no real money, no site
display, no model change. Hypothesis: early totals in
low-major conferences are priced lazily, so when the model
total disagrees with the market total at least 3 hours before
tip, the closing total moves toward the model (positive
closing line value, CLV).

Reads append-only snapshots in data/predictions_*.csv plus
final scores and conference ids from
data/games_2026_27.json (prediction_scores.csv as a score
fallback), and rebuilds data/paper_totals.csv deterministically
from scratch each run, like track_signals.py. Idempotent:
same inputs give byte-identical output. Entered games appear
once per group as soon as the entry rule fires; close_total,
clv, result, and roi_units stay blank until the game is final,
so a premature close is never recorded.
"""
import csv
import glob
import json
import math
import os
import statistics
from datetime import datetime, timezone

START_DATE = "20261218"  # games tipping on/after Dec 18, 2026
MIN_HOURS_TO_TIP = 3.0
PRIMARY_GAP = 5.0
CONTROL_GAP_LOW = 3.0

# ESPN conference ids (verified against the Torvik conf labels
# in data/torvik_2026_27.json, Dec 17, 2026). Low-major means
# the conferences outside the power leagues and the strong
# mid-majors (AAC, Mountain West, A10, WCC, MVC, CUSA, MAC,
# Sun Belt, Ivy, Pac-12), where books plausibly spend the
# least effort pricing totals. A game is low-major only when
# BOTH teams are in this set: a low-major team visiting a
# power team gets power-game market attention.
LOW_MAJOR_CONFS = {
    "1": "America East",
    "5": "Big Sky",
    "6": "Big South",
    "9": "Big West",
    "10": "CAA",
    "13": "MAAC",
    "16": "MEAC",
    "19": "NEC",
    "20": "OVC",
    "22": "Patriot",
    "24": "SoCon",
    "25": "Southland",
    "26": "SWAC",
    "30": "UAC",
    "45": "Horizon",
    "46": "ASUN",
    "49": "Summit",
}

FIELDS = ["game_id", "game_date", "tipoff", "home", "away",
          "home_conf_id", "away_conf_id", "tier", "group",
          "side", "entry_total", "entry_at", "hours_to_tip",
          "model_total", "gap", "close_total", "clv",
          "actual_total", "result", "roi_units"]


def _float(value):
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_time(value):
    """ISO timestamp to aware datetime, or None."""
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def tier_for(home_conf_id, away_conf_id):
    home = str(home_conf_id) if home_conf_id not in (None, "") else None
    away = str(away_conf_id) if away_conf_id not in (None, "") else None
    if home is None or away is None:
        return "unknown"
    if home in LOW_MAJOR_CONFS and away in LOW_MAJOR_CONFS:
        return "low_major"
    return "non_low_major"


def _game_key(row):
    return (row.get("date") or row.get("game_date") or "",
            row.get("tipoff") or "",
            row.get("home") or "", row.get("away") or "")


def load_snapshots(paths):
    """All prediction snapshot rows, deduped across files.

    The same snapshot can appear in two daily files when a
    game rolls into the next day's slate; identical
    (game, snapshot_at, totals) rows count once.
    """
    seen = set()
    rows = []
    for path in sorted(paths):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                key = (_game_key(row), row.get("snapshot_at") or "",
                       row.get("total") or "",
                       row.get("market_total") or "")
                if key in seen:
                    continue
                seen.add(key)
                rows.append(row)
    return rows


def load_games(path):
    """(date, home, away) -> game dict, plus team -> conf id."""
    games = {}
    team_conf = {}
    if not path or not os.path.exists(path):
        return games, team_conf
    with open(path) as f:
        for g in json.load(f):
            games[(g.get("date") or "", g.get("home") or "",
                   g.get("away") or "")] = g
            if g.get("home_conf_id") not in (None, ""):
                team_conf.setdefault(g["home"],
                                     str(g["home_conf_id"]))
            if g.get("away_conf_id") not in (None, ""):
                team_conf.setdefault(g["away"],
                                     str(g["away_conf_id"]))
    return games, team_conf


def load_scores(path):
    """(game_date, home, away) -> actual total, fallback only."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            total = _float(row.get("actual_total"))
            if total is not None:
                out[(row.get("game_date") or "",
                     row.get("home") or "",
                     row.get("away") or "")] = total
    return out


def _final_total(game, scores, key):
    if game is not None:
        home = _float(game.get("home_score"))
        away = _float(game.get("away_score"))
        status = str(game.get("status") or "").lower()
        if (home is not None and away is not None
                and status.startswith("final")):
            return home + away
    return scores.get(key)


def build_entries(snapshots, games, team_conf, scores):
    """One row per (game, group) entry, sorted deterministically.

    Groups, each entered at its own first qualifying snapshot
    at least 3 hours before tip (a game can appear in primary
    and in control_low_gap, never in both tier groups):
      primary: low-major, abs gap >= 5.0
      control_non_low: non-low-major, abs gap >= 5.0
      control_low_gap: low-major, abs gap 3.0 to 4.9
      control_unknown: unknown tier, abs gap >= 5.0
    """
    by_game = {}
    for row in snapshots:
        by_game.setdefault(_game_key(row), []).append(row)

    entries = []
    for key in sorted(by_game):
        date, tipoff, home, away = key
        if date < START_DATE:
            continue
        tip = _parse_time(tipoff)
        if tip is None:
            continue
        game = games.get((date, home, away))
        if game is not None:
            home_conf = game.get("home_conf_id")
            away_conf = game.get("away_conf_id")
            if home_conf in (None, ""):
                home_conf = team_conf.get(home)
            if away_conf in (None, ""):
                away_conf = team_conf.get(away)
            game_id = str(game.get("event_id") or "")
        else:
            home_conf = team_conf.get(home)
            away_conf = team_conf.get(away)
            game_id = ""
        tier = tier_for(home_conf, away_conf)
        if not game_id:
            game_id = f"{date}|{home}|{away}"

        snaps = []
        for row in by_game[key]:
            snap_at = _parse_time(row.get("snapshot_at"))
            model = _float(row.get("total"))
            market = _float(row.get("market_total"))
            if snap_at is None or model is None or market is None:
                continue
            if snap_at >= tip:
                continue
            snaps.append((snap_at, model, market))
        if not snaps:
            continue
        snaps.sort()
        close_total = snaps[-1][2]
        actual = _final_total(game, scores, (date, home, away))

        def group_for(gap):
            if tier == "low_major" and gap >= PRIMARY_GAP:
                return "primary"
            if tier == "non_low_major" and gap >= PRIMARY_GAP:
                return "control_non_low"
            if tier == "unknown" and gap >= PRIMARY_GAP:
                return "control_unknown"
            if (tier == "low_major"
                    and CONTROL_GAP_LOW <= gap < PRIMARY_GAP):
                return "control_low_gap"
            return None

        entered = {}
        for snap_at, model, market in snaps:
            hours = (tip - snap_at).total_seconds() / 3600.0
            if hours < MIN_HOURS_TO_TIP:
                continue
            gap = model - market
            group = group_for(abs(gap))
            if group is None or group in entered:
                continue
            entered[group] = (snap_at, model, market, gap, hours)

        for group in sorted(entered):
            snap_at, model, market, gap, hours = entered[group]
            side = "over" if gap > 0 else "under"
            row = {
                "game_id": game_id,
                "game_date": date,
                "tipoff": tipoff,
                "home": home,
                "away": away,
                "home_conf_id": ("" if home_conf in (None, "")
                                 else str(home_conf)),
                "away_conf_id": ("" if away_conf in (None, "")
                                 else str(away_conf)),
                "tier": tier,
                "group": group,
                "side": side,
                "entry_total": f"{market:.1f}",
                "entry_at": snap_at.astimezone(
                    timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "hours_to_tip": f"{hours:.2f}",
                "model_total": f"{model:.2f}",
                "gap": f"{gap:.2f}",
                "close_total": "",
                "clv": "",
                "actual_total": "",
                "result": "",
                "roi_units": "",
            }
            if actual is not None:
                clv = ((close_total - market) if side == "over"
                       else (market - close_total))
                if actual == market:
                    result, roi = "push", 0.0
                elif (actual > market) == (side == "over"):
                    result, roi = "win", 100.0 / 110.0
                else:
                    result, roi = "loss", -1.0
                row["close_total"] = f"{close_total:.1f}"
                row["clv"] = f"{clv:.2f}"
                row["actual_total"] = f"{actual:.0f}"
                row["result"] = result
                row["roi_units"] = f"{roi:.4f}"
            entries.append(row)
    entries.sort(key=lambda r: (r["game_date"], r["tipoff"],
                                r["home"], r["away"], r["group"]))
    return entries


def summarize(entries):
    """Per-group counts, mean CLV, record, ROI. For reports."""
    out = {}
    for group in sorted({r["group"] for r in entries}):
        rows = [r for r in entries if r["group"] == group]
        graded = [r for r in rows if r["result"]]
        clvs = [float(r["clv"]) for r in graded]
        wins = sum(1 for r in graded if r["result"] == "win")
        losses = sum(1 for r in graded if r["result"] == "loss")
        pushes = sum(1 for r in graded if r["result"] == "push")
        summary = {
            "entries": len(rows),
            "graded": len(graded),
            "wins": wins, "losses": losses, "pushes": pushes,
            "mean_clv": (statistics.mean(clvs) if clvs else None),
            "roi_units": sum(float(r["roi_units"]) for r in graded),
        }
        if len(clvs) >= 2:
            sd = statistics.stdev(clvs)
            summary["clv_se"] = sd / math.sqrt(len(clvs))
            summary["clv_t"] = (summary["mean_clv"]
                                / summary["clv_se"]
                                if summary["clv_se"] else None)
        out[group] = summary
    return out


def main():
    snapshots = load_snapshots(
        glob.glob("data/predictions_*.csv"))
    games, team_conf = load_games("data/games_2026_27.json")
    scores = load_scores("data/prediction_scores.csv")
    entries = build_entries(snapshots, games, team_conf, scores)
    with open("data/paper_totals.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(entries)
    summary = summarize(entries)
    for group in sorted(summary):
        s = summary[group]
        mean = ("n/a" if s["mean_clv"] is None
                else f"{s['mean_clv']:+.2f}")
        print(f"paper totals {group}: {s['entries']} entries, "
              f"{s['graded']} graded, {s['wins']}-{s['losses']}"
              f"-{s['pushes']}, mean CLV {mean}, "
              f"ROI {s['roi_units']:+.2f}u")
    if not summary:
        print("paper totals: no entries yet")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
