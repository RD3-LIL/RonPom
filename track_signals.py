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
  sharp_model_agree: sharp spread gap 10+ toward the same
    side as our model pick (effective_edge sign). Added
    Dec 14, 2026 after an 80-cut sweep. Discovery: 13 of
    18, 72.2%.
  move_with_public: Playbook spread moved toward the
    public side (bets% over 50) from first grab to latest
    pregame grab. Discovery: 22 of 34, 64.7%. First grab
    is a median 18h pre-tip, so mostly overnight movement.
  ml_sharp: moneyline splits money% minus bets% gap 10+
    toward one side; that side covers the spread.
    Discovery: 14 of 23, 60.9%. Adjacent 5-10 band was
    35.9%, non-monotonic, tracked with that warning.

Green tracking (Dec 17, 2026, Ron): the *_agree columns
record whether each displayed signal agreed with the model
at the same last grab before tipoff that grades the signal,
so a signal green in the morning but plain by that grab
counts as plain, and one that only turns green at that
grab counts as green. 1 is green, 0 is plain, blank is no
graded signal instance or no model lean. Spread and
moneyline agreement is judged against the effective_edge
sign, total agreement against model_total versus the
Playbook total in that grab, matching the green highlight
in Signal games. The green record for a signal is its wins
where *_agree is 1, the plain record where *_agree is 0.

Dec 8-13 rows are the discovery sample that suggested the
rules, marked phase=discovery. Dec 14, 2026 onward is
phase=forward, the honest test. Judge at 300-500 forward
games per signal, not daily. Splits come from the latest
Playbook grab before tipoff. Rebuilt from scratch each run
from data/prediction_scores.csv plus
data/betting-history/playbook_splits/, so it is safe to
re-run and self-heals. Writes data/signal_scores.csv.

DraftKings source (Dec 29, 2026, Ron approved): the same
six locked rules also run on PropLine DraftKings splits
(one book's customers, collected every grab under
data/betting-history/propline/dk_splits/ since Dec 28,
2026), written as source=draftkings rows, phase=forward
from 20261228, graded by the same rules against the
DraftKings total in that grab. Playbook rows are
source=playbook with unchanged values. The two sources
are never blended into one record. No DK backfill in
this build: rows start at first collection. The
playbook_total column holds the grading total from
whichever source the row came from.
"""
import csv
import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_page as bp

FIELDS = ["game_date", "home", "away", "phase", "source",
          "grab_at",
          "spread_bets_home", "spread_money_home",
          "total_bets_over", "total_money_over",
          "playbook_total", "sharp_spread", "sharp_total",
          "fade_public_total", "sharp_model_agree",
          "move_with_public", "ml_sharp",
          "sharp_spread_agree", "sharp_total_agree",
          "fade_public_total_agree", "ml_sharp_agree"]


def _grab_time(path):
    m = re.search(r"(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})Z",
                  os.path.basename(path))
    return f"{m.group(1)}T{m.group(2)}:{m.group(3)}:00Z"



def _grade_row(r, game, first_game, grab_at, source, phase):
    """Grade the six locked signals for one scored game
    from one source's last pre-tip grab. Same rules and
    thresholds for Playbook and DraftKings."""
    splits = game.get("splits") or {}
    sp = splits.get("spread") or {}
    tp = splits.get("total") or {}
    bets_h = (sp.get("bets") or {}).get("homePercent")
    money_h = (sp.get("money") or {}).get("homePercent")
    bets_o = (tp.get("bets") or {}).get("overPercent")
    money_o = (tp.get("money") or {}).get("overPercent")
    total = (game.get("lines") or {}).get("total")
    row = {"game_date": r["game_date"], "home": r["home"],
           "away": r["away"],
           "phase": phase, "source": source,
           "grab_at": grab_at,
           "spread_bets_home": bets_h,
           "spread_money_home": money_h,
           "total_bets_over": bets_o,
           "total_money_over": money_o,
           "playbook_total": total,
           "sharp_spread": "", "sharp_total": "",
           "fade_public_total": "",
           "sharp_model_agree": "",
           "move_with_public": "", "ml_sharp": "",
           "sharp_spread_agree": "",
           "sharp_total_agree": "",
           "fade_public_total_agree": "",
           "ml_sharp_agree": ""}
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
    # Sharp gap agreeing with our model pick.
    ee = r.get("effective_edge")
    if (row["sharp_spread"] != "" and ee not in (None, "")
            and float(ee) != 0):
        sharp_home = money_h > bets_h
        if sharp_home == (float(ee) > 0):
            row["sharp_model_agree"] = row["sharp_spread"]
    # Line moved with the public, first to latest grab.
    if first_game is not None and bets_h is not None:
        first_line = ((first_game.get("lines") or {})
                      .get("spread") or {}).get("home")
        last_line = ((game.get("lines") or {})
                     .get("spread") or {}).get("home")
        line2 = r.get("close_spread") or r.get("market_spread")
        if (first_line is not None and last_line is not None
                and last_line != first_line
                and bets_h != 50
                and line2 not in (None, "")):
            moved_home = last_line < first_line
            if moved_home == (bets_h > 50):
                v = (float(r["actual_home_margin"])
                     + float(line2))
                if v != 0:
                    home_cover = 1 if v > 0 else 0
                    row["move_with_public"] = (
                        home_cover if moved_home
                        else 1 - home_cover)
    # Moneyline sharp gap, graded on spread cover.
    ml = splits.get("moneyline") or {}
    ml_bets = (ml.get("bets") or {}).get("homePercent")
    ml_money = (ml.get("money") or {}).get("homePercent")
    line3 = r.get("close_spread") or r.get("market_spread")
    if (ml_bets is not None and ml_money is not None
            and abs(ml_money - ml_bets) >= 10
            and line3 not in (None, "")):
        v = float(r["actual_home_margin"]) + float(line3)
        if v != 0:
            home_cover = 1 if v > 0 else 0
            row["ml_sharp"] = (
                home_cover if ml_money > ml_bets
                else 1 - home_cover)
    # Green (model agreement) flags, judged on this same
    # last pre-tip grab. Only graded instances get a flag,
    # so green plus plain denominators match the signal's.
    def spread_agree(home_side):
        if ee in (None, "") or float(ee) == 0:
            return ""
        return 1 if home_side == (float(ee) > 0) else 0

    model_total = r.get("model_total")

    def total_agree(over_side):
        if model_total in (None, "") or not total:
            return ""
        gap = float(model_total) - float(total)
        if gap == 0:
            return ""
        return 1 if over_side == (gap > 0) else 0

    if row["sharp_spread"] != "":
        row["sharp_spread_agree"] = spread_agree(
            money_h > bets_h)
    if row["sharp_total"] != "":
        row["sharp_total_agree"] = total_agree(
            money_o > bets_o)
    if row["fade_public_total"] != "":
        # Fade side is Over when 70%+ of bets are Under.
        row["fade_public_total_agree"] = total_agree(
            bets_o <= 30)
    if row["ml_sharp"] != "":
        row["ml_sharp_agree"] = spread_agree(
            ml_money > ml_bets)
    return row


def _match_game(r, games, source):
    """(game, flipped) matching a scored row in one grab's
    game list, home perspective. Playbook matches on its
    date field. DraftKings commence_time is UTC, so a late
    tip can carry the next UTC date: DK matches on team
    names plus tipoff proximity (commence within 36 hours
    of tipoff, or date within one day when no tipoff)."""
    iso = (f"{r['game_date'][:4]}-{r['game_date'][4:6]}"
           f"-{r['game_date'][6:]}")
    tip = r.get("tipoff") or ""
    for g in games:
        if source == "playbook":
            if g.get("date") != iso:
                continue
        else:
            commence = g.get("startTime") or ""
            if tip and commence:
                try:
                    ct = datetime.fromisoformat(
                        commence.replace("Z", "+00:00"))
                    tt = datetime.fromisoformat(
                        tip.replace("Z", "+00:00"))
                    if abs((ct - tt).total_seconds()) > 36 * 3600:
                        continue
                except ValueError:
                    continue
            else:
                day = datetime.strptime(iso, "%Y-%m-%d").date()
                near = {(day + timedelta(days=d)).isoformat()
                        for d in (-1, 0, 1)}
                if (g.get("date") or "") not in near:
                    continue
        if (bp._betting_name_matches(
                g.get("homeTeamName", ""), r["home"])
                and bp._betting_name_matches(
                    g.get("awayTeamName", ""), r["away"])):
            return g
        if (bp._betting_name_matches(
                g.get("homeTeamName", ""), r["away"])
                and bp._betting_name_matches(
                    g.get("awayTeamName", ""), r["home"])):
            return bp._betting_flip_playbook(g)
    return None


def _source_rows(scores, grabs, source):
    """Graded rows for one source from its timestamped
    grabs, last grab before tipoff, first grab kept for
    the line-move signal."""
    out = []
    for r in scores:
        if source == "draftkings" and r["game_date"] < "20261228":
            continue
        tip = r.get("tipoff") or ""
        game = first_game = None
        grab_at = ""
        for gt, games in grabs:
            if tip and gt >= tip:
                continue
            matched = _match_game(r, games, source)
            if matched is not None:
                if first_game is None:
                    first_game = matched
                game, grab_at = matched, gt
        if game is None:
            continue
        if source == "draftkings":
            phase = "forward"
        else:
            phase = ("discovery" if r["game_date"] < "20261214"
                     else "forward")
        out.append(_grade_row(r, game, first_game, grab_at,
                              source, phase))
    return out


def main():
    scores = list(csv.DictReader(
        open("data/prediction_scores.csv")))
    scores = [r for r in scores
              if r["game_date"] >= "20261208"
              and r.get("home_score") not in (None, "")]
    pb_files = sorted(glob.glob(
        "data/betting-history/playbook_splits/*.json"))
    pb_grabs = [(_grab_time(f),
                 json.load(open(f)).get("data", []))
                for f in pb_files]
    dk_files = sorted(glob.glob(
        "data/betting-history/propline/dk_splits/*.json"))
    dk_grabs = [(_grab_time(f),
                 bp._dk_games(json.load(open(f))))
                for f in dk_files]
    out = (_source_rows(scores, pb_grabs, "playbook")
           + _source_rows(scores, dk_grabs, "draftkings"))
    out.sort(key=lambda r: (r["game_date"], r["source"],
                            r["home"], r["away"]))
    with open("data/signal_scores.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    for source in ("playbook", "draftkings"):
        for key in ("sharp_spread", "sharp_total",
                    "fade_public_total", "sharp_model_agree",
                    "move_with_public", "ml_sharp"):
            for phase in ("discovery", "forward"):
                vals = [int(r[key]) for r in out
                        if r["source"] == source
                        and r["phase"] == phase
                        and r[key] not in (None, "")]
                if vals:
                    print(f"{source} {key} {phase}: "
                          f"{sum(vals)}/{len(vals)} = "
                          f"{sum(vals)/len(vals):.1%}")
        for key in ("sharp_spread", "sharp_total",
                    "fade_public_total", "ml_sharp"):
            for phase in ("discovery", "forward"):
                for agree, label in ((1, "green"), (0, "plain")):
                    vals = [int(r[key]) for r in out
                            if r["source"] == source
                            and r["phase"] == phase
                            and r[key] not in (None, "")
                            and r[key + "_agree"] == agree]
                    if vals:
                        print(f"{source} {key} {phase} {label}: "
                              f"{sum(vals)}/{len(vals)} = "
                              f"{sum(vals)/len(vals):.1%}")
    print(f"signal rows: {len(out)} "
          f"(playbook {sum(1 for r in out if r['source'] == 'playbook')}, "
          f"draftkings {sum(1 for r in out if r['source'] == 'draftkings')})")


if __name__ == "__main__":
    main()
