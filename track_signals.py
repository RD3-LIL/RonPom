"""Track locked betting-signal rules forward (Dec 14, 2026).

Ron approved tracking three signals found in the Dec 8-13,
2026 betting data, thresholds locked that day before any
forward results existed:

  sharp_spread: Playbook spread money% minus bets% gap of
    10+ points toward one side; that side covers the
    effective line (morning ESPN, DraftKings close backfill).
    Discovery sample: 20 of 32, 62.5%.
  sharp_total: same 10+ gap on the total; money side vs
    the Playbook total. Discovery: 24 of 36, 66.7%.
  fade_public_total: 70%+ of total bets on one side; fade
    it vs the Playbook total. Discovery: 13 of 16, 81.2%.

Dec 8-13 rows are the discovery sample that suggested the
rules, marked phase=discovery. Dec 14, 2026 onward is
phase=forward, the honest test. Judge at 300-500 forward
games per signal, not daily. Splits come from the latest
Playbook grab before tipoff. Rebuilt from scratch each run
from data/prediction_scores.csv plus
data/betting-history/playbook_splits/, so it is safe to
re-run and self-heals. Writes data/signal_scores.csv.
"""
import csv
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_page as bp

FIELDS = ["game_date", "home", "away", "phase", "grab_at",
          "spread_bets_home", "spread_money_home",
          "total_bets_over", "total_money_over",
          "playbook_total", "sharp_spread", "sharp_total",
          "fade_public_total"]


def _grab_time(path):
    m = re.search(r"(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})Z",
                  os.path.basename(path))
    return f"{m.group(1)}T{m.group(2)}:{m.group(3)}:00Z"


def main():
    scores = list(csv.DictReader(
        open("data/prediction_scores.csv")))
    scores = [r for r in scores
              if r["game_date"] >= "20261208"
              and r.get("home_score") not in (None, "")]
    files = sorted(glob.glob(
        "data/betting-history/playbook_splits/*.json"))
    grabs = [(_grab_time(f),
              json.load(open(f)).get("data", []))
             for f in files]
    out = []
    for r in scores:
        iso = (f"{r['game_date'][:4]}-{r['game_date'][4:6]}"
               f"-{r['game_date'][6:]}")
        tip = r.get("tipoff") or ""
        pb = None
        grab_at = ""
        for gt, games in grabs:
            if tip and gt >= tip:
                continue
            for g in games:
                if g.get("date") != iso:
                    continue
                if (bp._betting_name_matches(
                        g.get("homeTeamName", ""), r["home"])
                        and bp._betting_name_matches(
                            g.get("awayTeamName", ""),
                            r["away"])):
                    pb, grab_at = g, gt
                elif (bp._betting_name_matches(
                        g.get("homeTeamName", ""), r["away"])
                        and bp._betting_name_matches(
                            g.get("awayTeamName", ""),
                            r["home"])):
                    pb = bp._betting_flip_playbook(g)
                    grab_at = gt
        if pb is None:
            continue
        splits = pb.get("splits") or {}
        sp = splits.get("spread") or {}
        tp = splits.get("total") or {}
        bets_h = (sp.get("bets") or {}).get("homePercent")
        money_h = (sp.get("money") or {}).get("homePercent")
        bets_o = (tp.get("bets") or {}).get("overPercent")
        money_o = (tp.get("money") or {}).get("overPercent")
        total = (pb.get("lines") or {}).get("total")
        row = {"game_date": r["game_date"], "home": r["home"],
               "away": r["away"],
               "phase": ("discovery"
                         if r["game_date"] < "20261214"
                         else "forward"),
               "grab_at": grab_at,
               "spread_bets_home": bets_h,
               "spread_money_home": money_h,
               "total_bets_over": bets_o,
               "total_money_over": money_o,
               "playbook_total": total,
               "sharp_spread": "", "sharp_total": "",
               "fade_public_total": ""}
        # Sharp spread vs effective line.
        line = r.get("close_spread") or r.get("market_spread")
        if (bets_h is not None and money_h is not None
                and abs(money_h - bets_h) >= 10
                and line not in (None, "")):
            v = float(r["actual_home_margin"]) + float(line)
            if v != 0:
                home_cover = 1 if v > 0 else 0
                row["sharp_spread"] = (
                    home_cover if money_h > bets_h
                    else 1 - home_cover)
        # Totals vs Playbook total.
        if total and r.get("home_score") not in (None, ""):
            actual = (float(r["home_score"])
                      + float(r["away_score"]))
            if actual != float(total):
                over = 1 if actual > float(total) else 0
                if (bets_o is not None and money_o is not None
                        and abs(money_o - bets_o) >= 10):
                    row["sharp_total"] = (
                        over if money_o > bets_o else 1 - over)
                if bets_o is not None and (
                        bets_o >= 70 or bets_o <= 30):
                    row["fade_public_total"] = (
                        1 - over if bets_o >= 70 else over)
        out.append(row)
    with open("data/signal_scores.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    for key in ("sharp_spread", "sharp_total",
                "fade_public_total"):
        for phase in ("discovery", "forward"):
            vals = [int(r[key]) for r in out
                    if r["phase"] == phase
                    and r[key] not in (None, "")]
            if vals:
                print(f"{key} {phase}: {sum(vals)}/"
                      f"{len(vals)} = "
                      f"{sum(vals)/len(vals):.1%}")
    print(f"signal rows: {len(out)}")


if __name__ == "__main__":
    main()
