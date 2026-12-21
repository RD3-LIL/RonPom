"""
KenPom-like ratings, solver v2: a proper linear-system solve.

Model
-----
For a game between offense team i and defense team j, with
possessions p and points per 100 possessions y_ij:

    y_ij = AdjO_i + AdjD_j - L + h * s_ij

where L is the league average efficiency, h is the home court
parameter (points per 100 possessions, see below), and s_ij is
+1 when i is at home, -1 when i is away. If the opponent defense
is league average (AdjD_j = L), team i is expected to score at
its own AdjO. If the opponent defense is better than average
(AdjD_j < L), team i is expected to score less.

Tempo uses the same shape, with no home court term:

    p_ij = AdjT_i + AdjT_j - L_t

where L_t is league average tempo (possessions per game).

Solve method
------------
Gauss-Seidel sweeps with damping, not a direct matrix inverse
and not the one-pass additive adjustment in ratings.py (v1).
Each sweep updates each team's AdjO, AdjD, and AdjT in place
from its opponents' current values, then damps the move:

    new = (1 - omega) * old + omega * target

with omega = damping (default 0.5). Damping is what keeps the
sweeps stable on 1-2 game samples: without it, a blowout can
whipsaw a team's rating from one sweep to the next.

Each target is a possession-weighted average of the game-implied
values, shrunk toward a prior:

    target_Oi = (sum_p p * (y_ij - AdjD_j + L - h*s_ij)
                 + w * prior_Oi) / (sum_p p + w)

where w is prior_weight, in possessions. A team with 2 games
has about 140 possessions of data, so the default w = 300
means the prior carries about two thirds of the weight early
in the season and fades as games accumulate (30 games is about
2100 possessions, so the prior is then about 12 percent of the
weight). That is the point of a prior: early-season ratings
should mostly say "we do not know yet", and the data should
take over as the season goes on.

The prior defaults to the league average for every team. Pass a
prior dict (see prior.py) to use last season's ratings instead.
Without any prior anchor the system is not identified: adding a
constant c to every AdjO and subtracting c from every AdjD
leaves every prediction unchanged, and on this sparse early
season data the game graph is disconnected (57 games, 84 teams,
so several components have no path between them). The prior is
what anchors each component. If prior_weight is 0, the solver
instead recenters mean AdjO and mean AdjD to L after each sweep,
which fixes the shift but does nothing for disconnected
components, so prior_weight 0 is not recommended on sparse data
and is only kept for full-season tests.

Home court
----------
home_court is a documented parameter, default 0.0 (off). It is
not estimated from the data here. If you enable it, a value
around 1.0 to 2.0 points per 100 possessions per side is the
usual range in the literature, meaning a home team is expected
to score about h more and allow about h less, per 100. h is
per side, so a home game swings the expected margin by 2h:
a 5.33-point total home court is h=2.665 in the solver, not
h=5.33 (the Nov 20 solver-HC experiment ran h=5.33, a 10.66
total swing, and was re-run at h=2.665; see the comment at
DEFAULT_HOME_COURT). The
default is 0.0 because the prototype data cannot identify it
(1-2 games per team, almost every team at home in its first
games) and a hidden nonzero value would silently tilt every
rating. Pass it explicitly if you want it on. Neutral-site
games (neutral_site true) get no home-court term even when
home_court is nonzero, same as predict.py: the designated
"home" team on a neutral floor is usually the better seed,
not a team with a floor advantage.

What v2 fixes vs v1, and what it does not fix
---------------------------------------------
v1 (ratings.py, one pass) treats each opponent's RAW efficiency
as truth. That breaks two ways on 1-2 games: a team that beats
a 1-game opponent by 40 gets its whole blowout discounted,
because that opponent's raw defense looks terrible; and a team
that loses to a 1-game opponent gets boosted to the top of the
table, because that opponent's raw offense looks great. On this
prototype, v1 ranks Chattanooga 1st (Net +25.9) even though it
lost its only game, and ties 17 teams at exactly Net 0. v2
solves the coupled system with a prior, so Chattanooga falls
to about league average and the Net 0 ties disappear.

v2 does NOT fix small samples. Two blowouts against weak teams
still look great, just shrunk toward the prior. Illinois is
rank 1 in v2 on this prototype, which says more about the
opponents (Fairleigh Dickinson, Penn) and the league-average
prior than about Illinois. A real preseason prior (prior.py)
would anchor Illinois to last season instead of to the league
average, and would pull that rank down.

One more small-sample quirk, found while testing: a prior on a
single team in a tiny component does not simply pull that team
toward the prior. Giving Illinois a prior of Net +8.5 raises
its solved Net from +20.9 to +26.9, because the prior also
moves its opponents (FDU and Penn AdjD fall), which feeds back
into Illinois AdjO. That is component feedback on 3 games, not
a solver bug, and it disappears on a connected full season,
where a true prior improves recovery (see test_solver.py).

Usage:
    python3 solver.py
    python3 solver.py Illinois
    python3 solver.py --home-court 1.5
"""

import json, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
GAMES = HERE / "data" / "games.json"

NON_D1 = {
    "Framingham State Rams", "Regent Regent Royals", "Virginia Lynchburg Dragons",
    "Concordia Chicago Cougars", "Erskine Flying Fleet", "Christendom Crusaders",
    "Central College Dutch", "Blue Mountain Christian Toppers", "Webster Gorloks",
    "Bob Jones Bruins", "Champion Christian Tigers", "Saint Mary of the Woods Pomeroys",
    "West Coast Baptist Eagles", "Grace University Lancers", "Salish Kootenai Bison",
}

DEFAULT_PRIOR_WEIGHT = 300.0  # possessions, about 4.3 games at 70 poss/game
DEFAULT_DAMPING = 0.5
# Home court stays 0.0 (off) in the solver. Nov 20, 2026: the
# re-estimated home court (5.33 pts/100 poss, neutral-site and
# OT games excluded) was tested inside the solver against the
# 0.0 baseline on the 2024-25 fit / 2025-26 test backtest and
# lost on Brier and log loss (0.2124 / 0.6132 vs 0.2102 /
# 0.6074), the same verdict as the Nov 10 test at every value
# tried. Correction, Dec 2, 2026: that Nov 20 run passed
# h=5.33 to the solver, but h is per side (a home game swings
# the margin by 2h), so it tested a 10.66-point total swing,
# not 5.33. Re-run at h=2.665 (5.33 total) still loses on all
# three win/loss metrics (0.669 / 0.2111 / 0.6099 vs 0.670 /
# 0.2102 / 0.6074) and on spread MAE (10.44 vs 10.39, edge
# cover 50.5% vs 50.6% at 3+ pts), so the HC-off decision
# stands, now tested at the right dose. Consequence, stated
# plainly: published ratings are
# home-schedule-biased early in the season, because teams play
# most of their first games at home and no home-court effect
# is removed from the ratings. Home court lives only in the
# prediction step (predict.py), not in the ratings.
DEFAULT_HOME_COURT = 0.0
DEFAULT_MAX_ITER = 500
DEFAULT_TOL = 1e-6


def possessions(stats):
    return stats["fga"] - stats["orb"] + stats["tov"] + 0.44 * stats["fta"]


def is_d1_game(g):
    """True if both teams are D1. Full-season files carry
    conferenceId (a team is D1 iff it has one); KenPom excludes
    non-D1 games entirely. Prototype games carry no conference
    fields, so they fall back to the NON_D1 name list."""
    if "home_conf_id" in g or "away_conf_id" in g:
        return g.get("home_conf_id") is not None and g.get("away_conf_id") is not None
    return g["home"] not in NON_D1 and g["away"] not in NON_D1


def load_games():
    """Same filter as ratings.py: played games only, D1 vs D1 only."""
    games = json.loads(GAMES.read_text())
    out = []
    for g in games:
        if g["home_score"] == 0 and g["away_score"] == 0:
            continue  # not played yet
        if not is_d1_game(g):
            continue
        if g.get("stats_missing"):
            continue  # final score but empty boxscore, possessions would be 0
        out.append(g)
    return out


def _normalize_prior_entry(entry):
    """Accept a prior entry in any of the shapes prior.py produces.

    Returns (prior_o, prior_d, prior_t, prior_weight_or_None) with
    missing values as None. Accepts snake_case (prior_o, adj_o),
    the ratings.py keys (adj_o, adj_d, adj_t), and the CamelCase
    keys (AdjO, AdjD, AdjT).
    """
    if not isinstance(entry, dict):
        return None, None, None, None
    def pick(*keys):
        for k in keys:
            if k in entry and entry[k] is not None:
                return float(entry[k])
        return None
    prior_o = pick("prior_o", "adj_o", "AdjO", "off", "offense")
    prior_d = pick("prior_d", "adj_d", "AdjD", "def", "defense")
    prior_t = pick("prior_t", "adj_t", "AdjT", "tempo")
    weight = pick("prior_weight", "weight")
    return prior_o, prior_d, prior_t, weight


def cap_game_margins(games, cap):
    """Games with final margins capped at +/-cap points.

    A blowout carries less information about the true quality
    gap than the score suggests: benches clear, teams stop
    trying. So a win by more than cap counts as a win by cap,
    with the adjustment split evenly between the two teams
    (winner's score down by half the excess, loser's up by
    half), keeping total points and the winner unchanged.
    Possessions come from the boxscore stats, so they are
    untouched; only the efficiencies move. Returns new game
    dicts; the caller's games are never modified.

    Experiment Nov 20, 2026 (comparisons/cap_experiment_
    2026-11-20.md): caps of 20, 15, and a per-possession cap
    of 0.30 were tested on the 2024-25 fit / 2025-26 test
    backtest. All three lost to no-cap on Brier and log loss
    and won only spread MAE by 0.04 points, so no cap is live.
    """
    if cap <= 0:
        raise ValueError("margin cap must be > 0")
    out = []
    for g in games:
        margin = g["home_score"] - g["away_score"]
        if abs(margin) <= cap:
            out.append(g)
            continue
        excess = (abs(margin) - cap) / 2.0
        capped = dict(g)
        if margin > 0:
            capped["home_score"] = g["home_score"] - excess
            capped["away_score"] = g["away_score"] + excess
        else:
            capped["home_score"] = g["home_score"] + excess
            capped["away_score"] = g["away_score"] - excess
        out.append(capped)
    return out


def cap_game_margins_per_poss(games, cap_pp):
    """Games with final margins capped at +/-cap_pp points per
    possession.

    Same idea as cap_game_margins, but the cap scales with the
    game's pace: a 25-point win in a 60-possession grinder is
    a bigger statement than the same margin in an 85-possession
    track meet, so the cap is cap_pp * poss points. The
    adjustment is split evenly between the two teams, keeping
    total points and the winner unchanged, and possessions
    (from the boxscore stats) are untouched. Returns new game
    dicts; the caller's games are never modified. Games with
    no usable possessions are returned unchanged.
    """
    if cap_pp <= 0:
        raise ValueError("per-possession margin cap must be > 0")
    out = []
    for g in games:
        margin = g["home_score"] - g["away_score"]
        try:
            poss = (possessions(g["home_stats"])
                    + possessions(g["away_stats"])) / 2
        except (KeyError, TypeError):
            poss = 0
        if poss <= 0:
            out.append(g)
            continue
        cap = cap_pp * poss
        if abs(margin) <= cap:
            out.append(g)
            continue
        excess = (abs(margin) - cap) / 2.0
        capped = dict(g)
        if margin > 0:
            capped["home_score"] = g["home_score"] - excess
            capped["away_score"] = g["away_score"] + excess
        else:
            capped["home_score"] = g["home_score"] + excess
            capped["away_score"] = g["away_score"] - excess
        out.append(capped)
    return out


def solve(games, prior=None, prior_weight=DEFAULT_PRIOR_WEIGHT,
          home_court=DEFAULT_HOME_COURT, damping=DEFAULT_DAMPING,
          max_iter=DEFAULT_MAX_ITER, tol=DEFAULT_TOL,
          margin_cap=None, margin_cap_per_poss=None,
          decay_half_life=None, as_of=None,
          defense_prior_weight_mult=1.0,
          tempo_prior_mult=0.5,
          return_info=False):
    """Solve AdjO/AdjD/AdjT by damped Gauss-Seidel with a prior.

    games: records with home/away, home_score/away_score,
        home_stats/away_stats (fga/fta/orb/tov). The conf fields
        home_conf_id/away_conf_id are accepted when present and
        ignored otherwise; the prototype games.json has none.
    prior: optional dict team -> prior entry (see
        _normalize_prior_entry). Teams missing from it use the
        league average as their prior. Pass None for a pure
        league-average prior for every team.
    prior_weight: global prior strength, in possessions.
        A per-team "prior_weight" in a prior entry overrides it
        for that team.
    margin_cap: cap final margins at +/-cap points before
        solving (see cap_game_margins). None (default) means
        no cap: every point counts at full value.
    margin_cap_per_poss: cap final margins at +/-cap points
        per possession before solving (see
        cap_game_margins_per_poss). None (default) means no
        per-possession cap. If both caps are given, the point
        cap applies first, then the per-possession cap.
    decay_half_life: when set (days), with as_of as a
        "YYYYMMDD" date, each game's observations are weighted
        by 0.5 ** (age_days / decay_half_life), so recent games
        count more. Games after as_of get weight 1.0. None
        (default) means no decay: every game counts at full
        weight, exactly the published behavior. Added Dec 2026
        for the within-season recency test (deep review,
        recommendation 1); no shipped code passes it.
    as_of: "YYYYMMDD" cutoff date for decay_half_life.
        Ignored unless decay_half_life is set.
    defense_prior_weight_mult: multiplier on the prior weight
        in the defense update only (default 1.0, symmetric
        with offense). Values above 1.0 shrink AdjD toward
        its prior more strongly than AdjO. Added Dec 2026
        for the defense-specific prior test (deep review,
        recommendation 2); no shipped code passes it.
    tempo_prior_mult: multiplier on the prior weight in the
        tempo update only. Each game contributes one tempo
        observation per team. The default 0.5 is deliberate,
        not a leftover: until Dec 21, 2026 the home/away loop
        appended each game twice per team, which halved the
        effective tempo prior (about 3.3 games instead of
        6.6). The Dec 21, 2026 walk-forward backtest over
        10,895 games found counting each game once at full
        prior weight (tempo_prior_mult=1.0) left margin MAE
        unchanged but made total MAE worse by 0.058 points,
        so the weaker tempo prior is kept on purpose and the
        double count is gone. One observation at half prior
        weight is mathematically identical to the old double
        count, so no rating, margin, or total changes. See
        comparisons/adjt_fix_2026-12-21.md.
    home_court: points per 100 possessions, default 0.0 (off).
    damping: relaxation factor, 0 < damping <= 1. 0.5 is the
        default; 1.0 is plain Gauss-Seidel and can oscillate
        on sparse blowout data.
    return_info: when True, return a 4-tuple
        (teams, league_o, league_t, info) with iterations,
        convergence, and settings. When False (default), return
        the same 3-tuple shape as ratings.compute():
        (teams, league_o, league_t).

    teams values carry: games, poss, pts, opp_pts, opponents,
        raw_o, raw_d, raw_t, adj_o, adj_d, adj_t, net, plus the
        prior_o/prior_d/prior_t and prior_weight actually used.
    """
    if prior_weight < 0:
        raise ValueError("prior_weight must be >= 0")
    if not 0 < damping <= 1:
        raise ValueError("damping must be in (0, 1]")
    if margin_cap is not None:
        games = cap_game_margins(games, margin_cap)
    if margin_cap_per_poss is not None:
        games = cap_game_margins_per_poss(games, margin_cap_per_poss)

    # Per-team raw totals, same definitions as ratings.py.
    teams = {}
    off_obs = {}    # team -> [(opp, eff, poss, home_sign)]
    def_obs = {}    # team -> [(opp, eff, poss, home_sign_of_opp)]
    tempo_obs = {}  # team -> [(opp, game_poss)]
    skipped_zero_poss = 0
    skipped_non_d1 = 0
    skipped_unplayed = 0
    for g in games:
        if g["home_score"] == 0 and g["away_score"] == 0:
            # Not played yet (scheduled, postponed): no result
            # and no efficiency information, even if a stats
            # block is present. Skip before possessions, so a
            # 0-0 record with stale stats can never inject
            # zero-efficiency observations.
            skipped_unplayed += 1
            continue
        if not is_d1_game(g):
            # KenPom rates D1 teams only; non-D1 games are excluded.
            skipped_non_d1 += 1
            continue
        poss = (possessions(g["home_stats"]) + possessions(g["away_stats"])) / 2
        if poss <= 0:
            # Final score but empty boxscore (stats_missing): no
            # possessions to divide by, so the game carries no
            # efficiency information. Skip it, never crash on it.
            skipped_zero_poss += 1
            continue
        # Recency weight for this game (1.0 unless decay is on).
        w_game = 1.0
        if decay_half_life is not None and as_of is not None:
            try:
                g_date = datetime.strptime(str(g.get("date")), "%Y%m%d").date()
                as_of_date = datetime.strptime(str(as_of), "%Y%m%d").date()
            except (ValueError, TypeError):
                g_date = as_of_date = None
            if g_date is not None:
                age = max(0, (as_of_date - g_date).days)
                w_game = 0.5 ** (age / decay_half_life)
        # Neutral-site games have no home floor: the home-court
        # term is zero for them, same as predict.py does. This
        # only matters when home_court is nonzero (default 0.0).
        neutral = bool(g.get("neutral_site"))
        for side, opp_side, s in (("home", "away", 1), ("away", "home", -1)):
            s_eff = 0 if neutral else s
            name = g[side]
            opp_name = g[opp_side]
            pts = g[f"{side}_score"]
            opp_pts = g[f"{opp_side}_score"]
            eff = 100 * pts / poss
            t = teams.setdefault(name, {
                "games": 0, "games_w": 0.0, "poss": 0.0, "pts": 0,
                "opp_pts": 0, "opponents": [],
            })
            t["games"] += 1
            t["games_w"] += w_game
            t["poss"] += poss * w_game
            t["pts"] += pts * w_game
            t["opp_pts"] += opp_pts * w_game
            t["opponents"].append(opp_name)
            off_obs.setdefault(name, []).append(
                (opp_name, eff, poss * w_game, s_eff))
            def_obs.setdefault(opp_name, []).append(
                (name, eff, poss * w_game, s_eff))
            # One tempo observation per team per game: this
            # side's entry here, the opponent's entry when the
            # loop reaches the other side.
            tempo_obs.setdefault(name, []).append((opp_name, poss, w_game))

    if not teams:
        info = {"iterations": 0, "converged": False, "max_change": 0.0,
                "prior_weight": prior_weight, "home_court": home_court,
                "damping": damping, "n_games": 0, "n_teams": 0,
                "n_skipped_zero_poss": skipped_zero_poss,
                "n_skipped_non_d1": skipped_non_d1,
                "n_skipped_unplayed": skipped_unplayed}
        if return_info:
            return teams, 0.0, 0.0, info
        return teams, 0.0, 0.0

    for t in teams.values():
        t["raw_o"] = 100 * t["pts"] / t["poss"]
        t["raw_d"] = 100 * t["opp_pts"] / t["poss"]
        # games_w is the decay-weighted game count, so raw_t is
        # the decay-weighted possessions per game; with no decay
        # games_w equals games, exactly the old behavior.
        t["raw_t"] = t["poss"] / t["games_w"]
    league_o = sum(t["raw_o"] for t in teams.values()) / len(teams)
    league_t = sum(t["raw_t"] for t in teams.values()) / len(teams)

    # Priors: explicit entry wins, otherwise league average.
    prior_o, prior_d, prior_t, prior_w = {}, {}, {}, {}
    for name in teams:
        po, pd, pt, pw = None, None, None, None
        if prior is not None and name in prior:
            po, pd, pt, pw = _normalize_prior_entry(prior[name])
        prior_o[name] = league_o if po is None else po
        prior_d[name] = league_o if pd is None else pd
        prior_t[name] = league_t if pt is None else pt
        prior_w[name] = prior_weight if pw is None else pw

    adj_o = dict(prior_o)
    adj_d = dict(prior_d)
    adj_t = dict(prior_t)

    names = sorted(teams)
    iterations = 0
    max_change = 0.0
    converged = False
    for it in range(1, max_iter + 1):
        iterations = it
        max_change = 0.0
        for name in names:
            w = prior_w[name]
            # Offense: implied AdjO from each game, shrunk to prior.
            num = w * prior_o[name]
            den = w
            for opp, eff, poss, s in off_obs.get(name, []):
                num += poss * (eff - adj_d[opp] + league_o - home_court * s)
                den += poss
            target = num / den
            new = (1 - damping) * adj_o[name] + damping * target
            max_change = max(max_change, abs(new - adj_o[name]))
            adj_o[name] = new
            # Defense: implied AdjD from opponents' scoring vs us.
            # defense_prior_weight_mult scales the prior weight
            # here only, so AdjD can be shrunk toward its prior
            # more strongly than AdjO (default 1.0, symmetric).
            w_def = w * defense_prior_weight_mult
            num = w_def * prior_d[name]
            den = w_def
            for opp, eff, poss, s in def_obs.get(name, []):
                num += poss * (eff - adj_o[opp] + league_o - home_court * s)
                den += poss
            target = num / den
            new = (1 - damping) * adj_d[name] + damping * target
            max_change = max(max_change, abs(new - adj_d[name]))
            adj_d[name] = new
            # Tempo: one observation per game, prior in games,
            # scaled by tempo_prior_mult (default 0.5, see the
            # parameter note: the weaker tempo prior tested
            # better for totals on Dec 21, 2026).
            w_games = (w / league_t * tempo_prior_mult
                       if league_t else 0.0)
            num = w_games * prior_t[name]
            den = w_games
            for opp, p, gw in tempo_obs.get(name, []):
                num += gw * (p - adj_t[opp] + league_t)
                den += gw
            target = num / den
            new = (1 - damping) * adj_t[name] + damping * target
            max_change = max(max_change, abs(new - adj_t[name]))
            adj_t[name] = new
        if prior_weight == 0:
            # No prior anchor: remove the global shift degeneracy
            # by recentering both means on the league average.
            mean_o = sum(adj_o.values()) / len(adj_o)
            mean_d = sum(adj_d.values()) / len(adj_d)
            for name in names:
                adj_o[name] += league_o - mean_o
                adj_d[name] += league_o - mean_d
        if max_change < tol:
            converged = True
            break

    for name, t in teams.items():
        t["adj_o"] = adj_o[name]
        t["adj_d"] = adj_d[name]
        t["adj_t"] = adj_t[name]
        t["net"] = adj_o[name] - adj_d[name]
        t["prior_o"] = prior_o[name]
        t["prior_d"] = prior_d[name]
        t["prior_t"] = prior_t[name]
        t["prior_weight"] = prior_w[name]

    info = {"iterations": iterations, "converged": converged,
            "max_change": max_change, "prior_weight": prior_weight,
            "decay_half_life": decay_half_life, "as_of": as_of,
            "defense_prior_weight_mult": defense_prior_weight_mult,
            "tempo_prior_mult": tempo_prior_mult,
            "home_court": home_court, "damping": damping,
            "league_o": league_o, "league_t": league_t,
            "n_games": len(games) - skipped_zero_poss - skipped_non_d1
                         - skipped_unplayed,
            "n_teams": len(teams),
            "n_skipped_zero_poss": skipped_zero_poss,
            "n_skipped_non_d1": skipped_non_d1,
            "n_skipped_unplayed": skipped_unplayed}
    if return_info:
        return teams, league_o, league_t, info
    return teams, league_o, league_t


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    home_court = DEFAULT_HOME_COURT
    filt = None
    i = 0
    while i < len(argv):
        if argv[i] == "--home-court" and i + 1 < len(argv):
            home_court = float(argv[i + 1])
            i += 2
        else:
            filt = argv[i]
            i += 1
    games = load_games()
    teams, league_o, league_t, info = solve(
        games, home_court=home_court, return_info=True)
    ranked = sorted(teams.items(), key=lambda kv: kv[1]["net"], reverse=True)
    print(f"{info['n_games']} games, {info['n_teams']} teams, "
          f"league avg OffEff {league_o:.1f}, tempo {league_t:.1f}")
    print(f"solver v2: damped Gauss-Seidel, prior_weight "
          f"{info['prior_weight']:.0f} poss, home_court {home_court}, "
          f"damping {info['damping']}, {info['iterations']} iterations, "
          f"converged={info['converged']}")
    print("Early season only, 1-2 games per team, league-average prior, "
          "so take the order with a grain of salt.")
    print(f"{'Rk':>3} {'Team':<32} {'GP':>2} {'AdjO':>6} {'AdjD':>6} {'Net':>6} {'AdjT':>5}")
    for rank, (name, t) in enumerate(ranked, 1):
        if filt and filt.lower() not in name.lower():
            continue
        print(f"{rank:>3} {name:<32} {t['games']:>2} {t['adj_o']:>6.1f} "
              f"{t['adj_d']:>6.1f} {t['net']:>6.1f} {t['adj_t']:>5.1f}")
    if not filt:
        print("\nIllinois check:")
        for name, t in teams.items():
            if "Illinois" in name:
                rank = [n for n, _ in ranked].index(name) + 1
                print(f"  {name}: AdjO {t['adj_o']:.1f}, AdjD {t['adj_d']:.1f}, "
                      f"Net {t['net']:.1f}, AdjT {t['adj_t']:.1f}, rank {rank}")


if __name__ == "__main__":
    main()
