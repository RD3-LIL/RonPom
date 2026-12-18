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
  - data-quality summary (Dec 17, 2026):
    * duplicate event IDs inside a season file: structural
      corruption, hard fail. A duplicated game would be counted
      twice by every downstream step.
    * a missing games file for a requested season: hard fail.
      (Before Dec 17 this printed MISSING and still exited 0,
      so a daily gate pointed at a missing file passed silently.)
    * summed player points vs the team score, per game, where
      the raw ESPN summary is on disk
      (data/raw/summary/{event_id}.json, boxscore.players).
      Mismatches are reported with a count and examples and
      quarantined as a warning, never a hard fail: ESPN
      occasionally publishes a box score whose player rows do
      not add to the team score, and one such game must not
      stop the daily build. Games with no raw summary on disk
      (a fresh Actions checkout, a game not fetched yet) are
      counted as unchecked, not failed. Use
      --no-player-points to skip this check.
    * D1 team count: 365 expected for the current season
      (2026-27; 2025-26 also 365, 2024-25 was 364). This is a
      warning only, never a hard fail. Early in a season some
      D1 teams have not played a D1 game yet, so a count under
      the expected number is normal in November, and historical
      seasons legitimately differ. A count over the expected
      number is also only a warning here, but read it: it can
      mean a non-D1 team leaked in or a team name split in two.
    * solver convergence is NOT checked here. It is checked
      where the solve happens: write_ratings.py and predict.py
      both refuse to publish or predict from unconverged
      ratings (info["converged"] from solver.solve).
  - runs the EXISTING one-pass ratings.compute on the D1-vs-D1 subset
    and prints top 10 by Net plus Illinois, if present. That
    one-pass computation is DIAGNOSTIC ONLY: the live ratings
    come from the iterative solver v2 via write_ratings.py,
    not from ratings.py. Do not read the top 10 here as the
    site's ratings.
  - for 2026-27, cross-checks the two Illinois games from the original
    prototype (120-45 vs Fairleigh Dickinson, 112-70 vs Penn)

Speed: the player-points check parses only the boxscore object
of each raw summary (ESPN puts "boxscore" first in the summary
JSON, so a raw_decode of that one value avoids parsing the
plays and win-probability bulk; any other layout falls back to
a full parse). Measured Dec 17, 2026 on the local checkout:
about 6.5 seconds for the full 2026-27 season to that date,
which is fine inside the daily gate (daily_update.sh runs
`python3 validate_full.py 2026-27`). Checking all three
seasons takes proportionally longer; pass one season, or
--no-player-points, for a quick standalone run.

Usage:
    python3 validate_full.py
    python3 validate_full.py 2026-27
    python3 validate_full.py 2026-27 --no-player-points
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
sys.path.insert(0, str(HERE))
from ratings import compute, possessions  # noqa: E402

# Expected D1 team counts by season. Update the current-season
# entry when a new season starts. Warning only, see docstring.
EXPECTED_D1_TEAMS = {
    '2024-25': 364,
    '2025-26': 365,
    '2026-27': 365,
}
CURRENT_SEASON = '2026-27'
DEFAULT_EXPECTED_D1_TEAMS = 365

# ESPN summary box-score stat order when a statistics group
# carries no "names" list (same order player_profiles.py uses).
DEFAULT_STAT_NAMES = ['MIN', 'PTS', 'FG', '3PT', 'FT', 'REB',
                      'AST', 'TO', 'STL', 'BLK', 'OREB', 'DREB', 'PF']


def _skipped_event_ids(data_dir=DATA):
    """Event ids in data/skipped_games.json, or empty with a
    warning if the file is missing/unparsable. The strict
    fail-on-bad-allowlist check lives in daily_update.sh's
    gate; this validator must stay runnable standalone."""
    try:
        skipped = json.loads((Path(data_dir) / 'skipped_games.json').read_text())
        return {str(s['event_id']) for s in skipped}
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'   WARNING: data/skipped_games.json unreadable ({e}); '
              f'treating the allowlist as empty')
        return set()


def duplicate_event_ids(games):
    """Sorted event IDs that appear more than once in a season
    file, as strings. Empty list means clean."""
    counts = Counter(str(g.get('event_id')) for g in games)
    return sorted(eid for eid, n in counts.items() if n > 1)


def d1_team_count_warning(season, d1_team_count):
    """Warning text if the D1 team count differs from the
    expected count for the season, else None. Never a failure:
    early-season and historical counts legitimately differ."""
    expected = EXPECTED_D1_TEAMS.get(season,
                                     DEFAULT_EXPECTED_D1_TEAMS)
    if d1_team_count == expected:
        return None
    if d1_team_count < expected:
        return (f'D1 team count {d1_team_count} is under the '
                f'expected {expected} for {season} (normal early '
                f'in a season, before every team has played a '
                f'D1 game; warning only)')
    return (f'D1 team count {d1_team_count} is OVER the '
            f'expected {expected} for {season}; check for a '
            f'non-D1 leak or a split team name (warning only, '
            f'not a gate failure)')


def _parse_points(value):
    """Player PTS cell to int, or None if not a number."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _load_boxscore(raw_path):
    """The boxscore object from a raw ESPN summary file.

    ESPN summaries put "boxscore" first, so raw_decode that
    one value and skip the plays/win-probability bulk (the
    boxscore is roughly 30 KB of a roughly 480 KB file). Any
    other layout falls back to a full parse. Raises OSError
    or ValueError on an unreadable file, like json.loads."""
    text = raw_path.read_text()
    prefix = '{"boxscore":'
    if text.startswith(prefix):
        boxscore, _ = json.JSONDecoder().raw_decode(
            text[len(prefix):].lstrip())
        return boxscore if isinstance(boxscore, dict) else {}
    summary = json.loads(text)
    boxscore = summary.get('boxscore', {}) if isinstance(
        summary, dict) else {}
    return boxscore if isinstance(boxscore, dict) else {}


def player_points_check(games, raw_dir):
    """Summed player points vs team score, per played game.

    Only games with a raw summary on disk and a usable player
    box score are checked. Returns a dict:
      checked: games where at least one team was checked
      team_checks: team-games checked
      mismatches: list of (event_id, team_name, summed, score)
      missing_raw: played games with no raw summary on disk
      no_player_data: raw summary present but no usable player
        rows for either team (or the file was unparsable)
      unparsable_raw: raw summaries that failed to parse
      unmatched_teams: box-score team entries whose team id
        matches neither the home nor the away team id
    Mismatches are data to report, not a failure verdict; the
    caller decides what to do with them."""
    raw_dir = Path(raw_dir)
    result = {'checked': 0, 'team_checks': 0, 'mismatches': [],
              'missing_raw': 0, 'no_player_data': 0,
              'unparsable_raw': 0, 'unmatched_teams': 0}
    for g in games:
        if g.get('stats_missing'):
            continue
        if g.get('home_score') == 0 and g.get('away_score') == 0:
            continue  # postponed / not played yet
        raw_path = raw_dir / f"{g['event_id']}.json"
        if not raw_path.exists():
            result['missing_raw'] += 1
            continue
        try:
            boxscore = _load_boxscore(raw_path)
        except (OSError, ValueError):
            result['unparsable_raw'] += 1
            result['no_player_data'] += 1
            continue
        checked_this_game = False
        for entry in boxscore.get('players', []) or []:
            team = entry.get('team', {}) or {}
            team_id = str(team.get('id', ''))
            if team_id == str(g.get('home_id')):
                side = 'home'
            elif team_id == str(g.get('away_id')):
                side = 'away'
            else:
                result['unmatched_teams'] += 1
                continue
            total = 0
            seen = False
            for group in entry.get('statistics', []) or []:
                names = group.get('names') or DEFAULT_STAT_NAMES
                if 'PTS' not in names:
                    continue
                idx = names.index('PTS')
                for row in group.get('athletes', []) or []:
                    if row.get('didNotPlay'):
                        continue
                    stats = row.get('stats') or []
                    if idx >= len(stats):
                        continue
                    pts = _parse_points(stats[idx])
                    if pts is None:
                        continue
                    seen = True
                    total += pts
            if not seen:
                continue
            checked_this_game = True
            result['team_checks'] += 1
            score = g.get(f'{side}_score')
            if score is not None and total != score:
                result['mismatches'].append(
                    (str(g['event_id']),
                     g.get(side) or team.get('displayName', ''),
                     total, score))
        if checked_this_game:
            result['checked'] += 1
        else:
            result['no_player_data'] += 1
    return result


def check_season(season, data_dir=DATA, player_points=True,
                 raw_dir=None):
    """Validate one season. Returns a result dict, or None if
    the games file is missing (a hard failure for the caller).
    Result keys include gate_bad (bad D1 stat rows),
    structural_bad (duplicate event IDs), and the DQ summary
    fields. Player-points mismatches and the D1 team count are
    warnings in the result, never gate failures."""
    data_dir = Path(data_dir)
    path = data_dir / f"games_{season.replace('-', '_')}.json"
    if not path.exists():
        print(f'{season}: MISSING {path}')
        return None
    games = json.loads(path.read_text())
    teams = {g['home'] for g in games} | {g['away'] for g in games}
    d1 = [g for g in games if g.get('home_conf_id') and g.get('away_conf_id')
          and not g.get('stats_missing')]
    d1_teams = {g['home'] for g in d1} | {g['away'] for g in d1}
    skipped = _skipped_event_ids(data_dir)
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
    duplicates = duplicate_event_ids(games)
    structural_bad = [('duplicate event_id', eid) for eid in duplicates]
    team_warning = d1_team_count_warning(season, len(d1_teams))
    if player_points:
        pp = player_points_check(
            games, raw_dir or (data_dir / 'raw' / 'summary'))
    else:
        pp = None
    print(f'\n== {season}: {len(games)} games, {len(teams)} teams; '
          f'D1-vs-D1: {len(d1)} games, {len(d1_teams)} teams')
    if games:
        print(f'   dates: {min(g["date"] for g in games)} .. {max(g["date"] for g in games)}')
    if poss_range:
        print(f'   possessions per game: min {min(poss_range):.1f}, max {max(poss_range):.1f}')
    print(f'   with spread: {sum(1 for g in games if g.get("spread") is not None)}, '
          f'with win prob: {sum(1 for g in games if g.get("home_win_prob_final") is not None)}, '
          f'OT games: {sum(1 for g in games if g.get("overtime"))}, '
          f'neutral site: {sum(1 for g in games if g.get("neutral_site"))}')
    print(f'   bad stat rows: {len(bad)} {bad[:5]} '
          f'(gate-bad D1 rows, excluding postponed 0-0 and '
          f'skipped games: {len(gate_bad)} {gate_bad[:5]})')
    # Data-quality summary. Hard failures are gate_bad (above)
    # and structural_bad (duplicate IDs, missing file).
    # Everything in this block is report-and-quarantine.
    print(f'   DQ duplicate event IDs: {len(duplicates)}'
          f'{duplicates[:5] if duplicates else ""} '
          f'(structural corruption, hard fail if any)')
    if team_warning:
        print(f'   DQ WARNING: {team_warning}')
    else:
        print(f'   DQ D1 team count: {len(d1_teams)} '
              f'(expected {EXPECTED_D1_TEAMS.get(season, DEFAULT_EXPECTED_D1_TEAMS)}, ok)')
    if pp is None:
        print('   DQ player points: skipped (--no-player-points)')
    else:
        print(f'   DQ player points: checked {pp["checked"]} games '
              f'({pp["team_checks"]} team-games), '
              f'{len(pp["mismatches"])} mismatch(es) '
              f'{pp["mismatches"][:5]}, '
              f'{pp["missing_raw"]} played game(s) with no raw '
              f'summary on disk (unchecked), '
              f'{pp["no_player_data"]} with no usable player rows '
              f'({pp["unparsable_raw"]} unparsable), '
              f'{pp["unmatched_teams"]} unmatched box-score '
              f'team entries')
        if pp['mismatches']:
            print('   DQ WARNING: summed player points differ '
                  'from the team score in the game(s) above. '
                  'Quarantined as a warning, not a gate failure: '
                  'an isolated ESPN box-score mismatch must not '
                  'stop the daily build. Investigate if the '
                  'count grows or clusters on one date or team.')
    if d1:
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
            'gate_bad': len(gate_bad), 'gate_bad_rows': gate_bad,
            'duplicate_event_ids': duplicates,
            'structural_bad': structural_bad,
            'd1_team_warning': team_warning,
            'player_points': pp}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Validate consolidated games files and '
                    'report data-quality warnings.')
    parser.add_argument('seasons', nargs='*',
                        default=['2024-25', '2025-26', '2026-27'],
                        help='seasons to check, e.g. 2026-27 '
                             '(default: all three)')
    parser.add_argument('--player-points', dest='player_points',
                        action='store_true', default=True,
                        help='check summed player points vs team '
                             'score where raw summaries are on '
                             'disk (default)')
    parser.add_argument('--no-player-points', dest='player_points',
                        action='store_false',
                        help='skip the player-points check')
    args = parser.parse_args(argv)
    failed = False
    for season in args.seasons:
        result = check_season(season,
                              player_points=args.player_points)
        if result is None:
            print(f'VALIDATION FAILED: {season} games file is '
                  f'missing; exiting non-zero so daily_update.sh '
                  f'stops without pushing')
            failed = True
        elif result['gate_bad'] or result['structural_bad']:
            failed = True
    if failed:
        print('\nVALIDATION FAILED: gate-bad D1 rows, duplicate '
              'event IDs, or a missing games file (see above); '
              'exiting non-zero so daily_update.sh stops '
              'without pushing')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
