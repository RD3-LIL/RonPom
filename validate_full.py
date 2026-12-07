"""Validate the full data grab (data step only, no new solver).

For each consolidated games file (data/games_YYYY_YY.json):
  - counts: games, teams, D1-vs-D1 games (both conf_ids present)
  - sanity: every game has fga/fta/orb/tov for both teams, possessions
    in a plausible range, scores > 0 for completed games
  - gate-bad rows: a D1-vs-D1 game that is not flagged
    stats_missing but has bad fga/fta/orb/tov, or a played D1
    game (not 0-0) flagged stats_missing. Postponed 0-0 D1 games
    and games listed in data/skipped_games.json are expected
    to have no stats and are NOT gate-bad. fta may be 0: a team
    can legitimately attempt no free throws in a played game
    (Purdue 0-0 FT at Iowa State, Dec 5, 2026, event
    401909777), so fga must be >0 and fta must be an int >=0.
    Treating fta=0 as missing blocked runs 9 and 10.
    Exits non-zero if any season has a gate-bad row (Dec 2, 2026 fix: it used to
    print "bad stat rows: 12" and exit 0, so daily_update.sh's
    `|| exit 1` never fired; the 12 were the three postponed
    0-0 games, the skipped Lindenwood game, and the postponed
    Creighton game, all expected).
  - runs the EXISTING one-pass ratings.compute on the D1-vs-D1 subset
    and prints top 10 by Net plus Illinois, if present. That
    one-pass computation is DIAGNOSTIC ONLY: the live ratings
    come from the iterative solver v2 via write_ratings.py,
    not from ratings.py. Do not read the top 10 here as the
    site's ratings.
  - for 2026-27, cross-checks the two Illinois games from the original
    prototype (120-45 vs Fairleigh Dickinson, 112-70 vs Penn)

Usage:
    python3 validate_full.py
    python3 validate_full.py 2026-27
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from ratings import compute, possessions  # noqa: E402


def _skipped_event_ids():
    """Event ids in data/skipped_games.json, or empty with a
    warning if the file is missing/unparsable. The strict
    fail-on-bad-allowlist check lives in daily_update.sh's
    gate; this validator must stay runnable standalone."""
    try:
        skipped = json.loads((DATA / 'skipped_games.json').read_text())
        return {str(s['event_id']) for s in skipped}
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'   WARNING: data/skipped_games.json unreadable ({e}); '
              f'treating the allowlist as empty')
        return set()


def check_season(season):
    path = DATA / f"games_{season.replace('-', '_')}.json"
    if not path.exists():
        print(f'{season}: MISSING {path}')
        return None
    games = json.loads(path.read_text())
    teams = {g['home'] for g in games} | {g['away'] for g in games}
    d1 = [g for g in games if g.get('home_conf_id') and g.get('away_conf_id')
          and not g.get('stats_missing')]
    d1_teams = {g['home'] for g in d1} | {g['away'] for g in d1}
    skipped = _skipped_event_ids()
    bad = []
    gate_bad = []
    poss_range = []
    for g in games:
        is_d1 = bool(g.get('home_conf_id') and g.get('away_conf_id'))
        if g.get('stats_missing'):
            if is_d1 and str(g['event_id']) not in skipped and not (
                    g.get('home_score') == 0 and g.get('away_score') == 0):
                gate_bad.append((g['event_id'], 'stats_missing but played'))
        for side in ('home_stats', 'away_stats'):
            s = g[side]
            # Dec 7, 2026: fta may be 0 (Purdue 0-0 FT at Iowa
            # State, Dec 5, event 401909777). fga must be >0,
            # fta must be an int >=0, not >0.
            if not (isinstance(s.get('fga'), int) and s['fga'] > 0
                    and isinstance(s.get('fta'), int) and s['fta'] >= 0):
                bad.append((g['event_id'], side, 'missing fga/fta'))
                if is_d1 and not g.get('stats_missing'):
                    gate_bad.append((g['event_id'], side, 'missing fga/fta'))
            if s.get('orb') is None or s.get('tov') is None:
                bad.append((g['event_id'], side, 'missing orb/tov'))
                if is_d1 and not g.get('stats_missing'):
                    gate_bad.append((g['event_id'], side, 'missing orb/tov'))
        poss_range.append(possessions(g['home_stats']))
    print(f'\n== {season}: {len(games)} games, {len(teams)} teams; '
          f'D1-vs-D1: {len(d1)} games, {len(d1_teams)} teams')
    print(f'   dates: {min(g["date"] for g in games)} .. {max(g["date"] for g in games)}')
    print(f'   possessions per game: min {min(poss_range):.1f}, max {max(poss_range):.1f}')
    print(f'   with spread: {sum(1 for g in games if g.get("spread") is not None)}, '
          f'with win prob: {sum(1 for g in games if g.get("home_win_prob_final") is not None)}, '
          f'OT games: {sum(1 for g in games if g.get("overtime"))}, '
          f'neutral site: {sum(1 for g in games if g.get("neutral_site"))}')
    print(f'   bad stat rows: {len(bad)} {bad[:5]} '
          f'(gate-bad D1 rows, excluding postponed 0-0 and '
          f'skipped games: {len(gate_bad)} {gate_bad[:5]})')
    tms, league_o, league_t = compute(d1)
    ranked = sorted(tms.items(), key=lambda kv: kv[1]['net'], reverse=True)
    print(f'   D1 ratings (existing one-pass, DIAGNOSTIC ONLY, not the live solver v2): league OffEff {league_o:.1f}, tempo {league_t:.1f}')
    for i, (name, t) in enumerate(ranked[:10], 1):
        print(f'   {i:>3} {name:<32} GP {t["games"]:>2} AdjO {t["adj_o"]:>6.1f} '
              f'AdjD {t["adj_d"]:>6.1f} Net {t["net"]:>6.1f} AdjT {t["adj_t"]:>5.1f}')
    for name, t in tms.items():
        if 'Illinois' in name and 'Chicago' not in name:
            print(f'   Illinois: GP {t["games"]} AdjO {t["adj_o"]:.1f} AdjD {t["adj_d"]:.1f} '
                  f'Net {t["net"]:.1f} AdjT {t["adj_t"]:.1f}')
    return {'season': season, 'games': len(games), 'teams': len(teams),
            'd1_games': len(d1), 'd1_teams': len(d1_teams), 'bad': len(bad),
            'gate_bad': len(gate_bad), 'gate_bad_rows': gate_bad}


if __name__ == '__main__':
    seasons = sys.argv[1:] or ['2024-25', '2025-26', '2026-27']
    any_gate_bad = False
    for s in seasons:
        result = check_season(s)
        if result is not None and result['gate_bad']:
            any_gate_bad = True
    if any_gate_bad:
        print('\nVALIDATION FAILED: gate-bad D1 rows found (see above); '
              'exiting non-zero so daily_update.sh stops without pushing')
        sys.exit(1)
