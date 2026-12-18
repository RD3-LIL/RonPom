"""Synthetic tests for validate_full.py data-quality checks.

No real data files are read: every test builds a tiny season
file and raw summaries in a temp directory. Run:
    python3 test_validate_full.py
"""
import contextlib
import io
import json
import tempfile
from pathlib import Path

import validate_full as vf


def make_game(event_id, home='Home Team', away='Away Team',
              home_id='1', away_id='2', home_score=70,
              away_score=60, stats_missing=False):
    stats = {'fga': 55, 'fta': 12, 'orb': 8, 'tov': 11}
    return {
        'event_id': event_id, 'date': '20261102',
        'home': home, 'away': away,
        'home_id': home_id, 'away_id': away_id,
        'home_conf_id': '1', 'away_conf_id': '2',
        'home_score': home_score, 'away_score': away_score,
        'home_stats': dict(stats), 'away_stats': dict(stats),
        'stats_missing': stats_missing,
        'spread': None, 'home_win_prob_final': None,
        'overtime': False, 'neutral_site': False,
    }


def make_summary(home_id, home_points, away_id, away_points,
                 boxscore_first=True):
    """Raw ESPN summary shape: boxscore.players, one statistics
    group per team, PTS at index 1. home_points / away_points
    are lists of per-player points."""
    def entry(team_id, points):
        return {
            'team': {'id': team_id, 'displayName': f'Team {team_id}'},
            'statistics': [{
                'names': vf.DEFAULT_STAT_NAMES,
                'athletes': [
                    {'didNotPlay': False,
                     'stats': ['30', str(p)] + ['0'] * 11}
                    for p in points] + [
                    # A DNP row with points must not count.
                    {'didNotPlay': True,
                     'stats': ['0', '99'] + ['0'] * 11}],
            }],
        }
    boxscore = {'players': [entry(home_id, home_points),
                            entry(away_id, away_points)]}
    if boxscore_first:
        # json.dumps keeps insertion order, boxscore first,
        # like a real ESPN summary.
        return json.dumps({'boxscore': boxscore,
                           'plays': [{'text': 'bulk'}]})
    return json.dumps({'plays': [{'text': 'bulk'}],
                       'boxscore': boxscore})


def write_season(data_dir, season, games, summaries=None):
    data_dir = Path(data_dir)
    (data_dir / f"games_{season.replace('-', '_')}.json").write_text(
        json.dumps(games))
    (data_dir / 'skipped_games.json').write_text('[]')
    raw_dir = data_dir / 'raw' / 'summary'
    raw_dir.mkdir(parents=True, exist_ok=True)
    for event_id, text in (summaries or {}).items():
        (raw_dir / f'{event_id}.json').write_text(text)
    return raw_dir


def quiet_check(*args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        result = vf.check_season(*args, **kwargs)
    return result, out.getvalue()


def test_clean_game_passes():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100')]
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [40, 30],
                                          '2', [35, 25])})
        result, out = quiet_check('2026-27', data_dir=tmp)
        assert result is not None
        assert result['gate_bad'] == 0, result
        assert result['structural_bad'] == [], result
        assert result['duplicate_event_ids'] == []
        pp = result['player_points']
        assert pp['checked'] == 1 and pp['team_checks'] == 2, pp
        assert pp['mismatches'] == [], pp
        assert 'DQ player points: checked 1 games' in out, out


def test_player_points_mismatch_warns_not_fails():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100', home_score=70, away_score=60)]
        # Home players sum to 68, team score says 70.
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [40, 28],
                                          '2', [35, 25])})
        result, out = quiet_check('2026-27', data_dir=tmp)
        assert result['gate_bad'] == 0, result
        assert result['structural_bad'] == [], result
        pp = result['player_points']
        assert pp['mismatches'] == [('100', 'Home Team', 68, 70)], pp
        assert 'DQ WARNING' in out and 'Quarantined' in out, out


def test_missing_raw_is_unchecked_not_failed():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100'), make_game('101')]
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [70], '2', [60])})
        result, _ = quiet_check('2026-27', data_dir=tmp)
        pp = result['player_points']
        assert pp['checked'] == 1, pp
        assert pp['missing_raw'] == 1, pp
        assert pp['mismatches'] == [], pp
        assert result['gate_bad'] == 0
        assert result['structural_bad'] == []


def test_unparsable_and_no_player_data():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100'), make_game('101')]
        write_season(tmp, '2026-27', games, {
            '100': 'this is not json',
            '101': json.dumps({'boxscore': {'players': []}}),
        })
        result, _ = quiet_check('2026-27', data_dir=tmp)
        pp = result['player_points']
        assert pp['checked'] == 0, pp
        assert pp['unparsable_raw'] == 1, pp
        assert pp['no_player_data'] == 2, pp
        assert result['structural_bad'] == []


def test_boxscore_not_first_falls_back():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100')]
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [70], '2', [60],
                                          boxscore_first=False)})
        result, _ = quiet_check('2026-27', data_dir=tmp)
        pp = result['player_points']
        assert pp['checked'] == 1 and pp['mismatches'] == [], pp


def test_duplicate_event_ids_hard_fail():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100'), make_game('100'),
                 make_game('101')]
        write_season(tmp, '2026-27', games)
        assert vf.duplicate_event_ids(games) == ['100']
        result, out = quiet_check('2026-27', data_dir=tmp,
                                  player_points=False)
        assert result['duplicate_event_ids'] == ['100'], result
        assert result['structural_bad'] == [
            ('duplicate event_id', '100')], result
        assert 'DQ duplicate event IDs: 1' in out, out


def test_missing_file_returns_none():
    with tempfile.TemporaryDirectory() as tmp:
        result, out = quiet_check('2026-27', data_dir=tmp)
        assert result is None
        assert 'MISSING' in out, out


def test_d1_team_count_warning_only():
    # Current season expects 365; a tiny synthetic season is
    # under, which warns but must not fail the gate.
    assert vf.d1_team_count_warning('2026-27', 365) is None
    assert vf.d1_team_count_warning('2025-26', 365) is None
    assert vf.d1_team_count_warning('2024-25', 364) is None
    under = vf.d1_team_count_warning('2026-27', 2)
    assert under and 'under the expected 365' in under, under
    over = vf.d1_team_count_warning('2026-27', 366)
    assert over and 'OVER the expected 365' in over, over
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100')]
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [70], '2', [60])})
        result, out = quiet_check('2026-27', data_dir=tmp)
        assert result['d1_teams'] == 2
        assert result['d1_team_warning'] is not None
        assert result['gate_bad'] == 0
        assert result['structural_bad'] == []
        assert 'DQ WARNING' in out, out


def test_no_player_points_flag_skips():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100')]
        # Deliberate mismatch, but the check is off.
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [1], '2', [2])})
        result, out = quiet_check('2026-27', data_dir=tmp,
                                  player_points=False)
        assert result['player_points'] is None
        assert 'skipped (--no-player-points)' in out, out


def test_postponed_and_stats_missing_not_checked():
    with tempfile.TemporaryDirectory() as tmp:
        games = [
            make_game('100', home_score=0, away_score=0),
            make_game('101', stats_missing=True),
        ]
        write_season(tmp, '2026-27', games, {
            '100': make_summary('1', [70], '2', [60]),
            '101': make_summary('1', [70], '2', [60]),
        })
        pp = vf.player_points_check(
            games, Path(tmp) / 'raw' / 'summary')
        assert pp['checked'] == 0, pp
        assert pp['missing_raw'] == 0, pp
        assert pp['mismatches'] == [], pp


def test_unmatched_boxscore_team_counted():
    with tempfile.TemporaryDirectory() as tmp:
        games = [make_game('100')]
        # Away entry carries a team id that matches neither side.
        write_season(tmp, '2026-27', games,
                     {'100': make_summary('1', [70], '999', [60])})
        result, _ = quiet_check('2026-27', data_dir=tmp)
        pp = result['player_points']
        assert pp['checked'] == 1, pp
        assert pp['team_checks'] == 1, pp
        assert pp['unmatched_teams'] == 1, pp
        assert pp['mismatches'] == [], pp


if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items())
             if k.startswith('test_') and callable(v)]
    for test in tests:
        test()
        print(f'ok {test.__name__}')
    print(f'{len(tests)} tests passed')
