#!/bin/bash
# College Ratings daily updater.
#
# Fetches the last few days of 2026-27 games, validates the
# fetched games (fails without pushing on a bad D1 stat row),
# rebuilds player profiles, the returning-minutes prior, the
# team ratings, then generates fresh predictions for the next
# 3 days and scores finished predictions, then builds the site
# (index.html plus one page per team under teams/), and pushes
# all of those files to GitHub: the two rebuilt CSVs, the
# prior, the index, the fresh predictions file, the prediction
# scores, and every teams/*.html page. Predictions and scoring
# run BEFORE the site build on purpose: build_page.py embeds
# the newest predictions file and the live scorecard, so
# generating them after the build left the index showing
# yesterday's predictions labelled stale (Nov 21, 2026).
# Predictions run on EVERY morning run, even when no new
# games finished (Dec 2, 2026 fix, Ron's ask): predict.py
# pulls the ESPN scoreboard live for the next 3 days and
# reads the market line from each event's odds, and lines
# usually appear only close to tipoff, so the 6 AM pull is
# what gets today's lines. The no-new-games branch of the
# hash gate below refreshes the predictions file first and
# only exits early if it is unchanged too; a fresh line
# still rebuilds and pushes. Intraday pull (Dec 8, 2026,
# Ron: three times a day): .github/workflows/market-lines.yml
# re-runs predict.py at noon and 5:30 PM Chicago and pushes
# only the predictions file when lines changed.
# The sync record lists exactly the paths in the manifest, so
# it never lies about what a push contained.
#
# Rebuild trigger: the sha256 of data/games_2026_27.json
# before and after the fetch, not the game count, so a
# corrected game (same count, different content) still
# triggers a rebuild. The Torvik file (fetched fresh each
# run, Dec 11, 2026) and the players CSV are hashed the
# same way, so a Torvik refresh
# with no new games still rebuilds and pushes (the players
# CSV itself is rebuilt after this gate, so its hash can only
# change if a future step moves that rebuild earlier).
#
# Why the last 3 days, not just yesterday: a date fetched in
# the morning is marked done, but games played that evening
# are not in yet. Each run re-fetches the last 3 days of
# scoreboards fresh (cached scoreboard files for those dates
# are deleted first, and the dates are removed from
# done_dates), so evening games land on the next morning's
# run. Raw summaries are cached per event and reused, so the
# re-fetch is cheap.
#
# Dates are Chicago dates (TZ=America/Chicago). ESPN's
# scoreboard is keyed by date the same way the original pull
# was done, and a 3-day window absorbs late west-coast games
# that roll to the next date.
#
# Push: github push-files needs Ron's approval on a card each
# time it runs. A scheduled run therefore prepares everything
# and then waits for his one tap to push. If nothing changed
# (no new games), it exits without pushing.
#
# GitHub Actions path (Dec 2, 2026, Ron's decision, reversing
# the Nov 20, 2026 decision to stay Muse-only): --push-git (or
# DAILY_UPDATE_PUSH=git) runs the exact same fetch, validation
# and rebuild, then pushes with plain git instead of the Muse
# push-files batches, and never touches the sync record. The
# workflow file is .github/workflows/daily-update.yml; it must
# be added by hand in the GitHub web UI (the Muse connector
# returns 403 for anything under .github/). The Muse batch path
# stays the default for manual runs.
# CRON ORDER (Dec 2, 2026 fix): disable the Muse 6 AM cron
# BEFORE the first Actions run, never after it succeeds: the
# two runners must never both be live. The schedules are
# staggered on purpose and must stay staggered: Muse fires at
# 6:00 AM Chicago (12:00 UTC in winter, 11:00 UTC in summer),
# Actions fires at 12:30 UTC (6:30 AM CST, 7:30 AM CDT), so
# they are 30 minutes apart in either season and never fire at
# the same instant. Do NOT disable the Muse cron while Actions
# is still not loaded: disabling now would stop daily updates.
#
# Usage:
#   daily_update.sh [--no-push]
#   daily_update.sh --push-only   (push already-built batches, no fetch/rebuild)
#   daily_update.sh --resume-push (same as --push-only: push only the
#                                  batches in the state file that have
#                                  no confirmed SHA yet)
#   daily_update.sh --plan-push   (dry run: print the batch plan only,
#                                  write manifests to /tmp, push nothing)
#   daily_update.sh --push-git    (fetch/rebuild as usual, then push
#                                  with plain git: explicit add list,
#                                  commit "Daily update YYYY-MM-DD:
#                                  N games", git push origin main.
#                                  No Muse push-files calls, no sync
#                                  record. For GitHub Actions.)
#   DAILY_UPDATE_PUSH=0 daily_update.sh
#   DAILY_UPDATE_PUSH=git daily_update.sh
# No `set -e` here on purpose: the validation gate below
# checks `$?` after its python heredoc, and several steps use
# intentional `||` fallbacks, so `set -e` would exit before
# those checks run. `pipefail` is safe and is on.
set -uo pipefail
# Repo-relative paths (Dec 2, 2026 fix: was a hard-coded
# `cd /home/hatch/workspace/kenpom-clone`). The script works
# from any checkout of the repo. SYNC_RECORD / BATCH_STATE
# live in the workspace directory that contains the repo
# checkout, not inside the repo, so they stay out of git.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$SCRIPT_DIR"
WORKSPACE_DIR="$(dirname "$REPO_DIR")"
export REPO_DIR
cd "$REPO_DIR" || exit 1

NO_PUSH=0
PUSH_ONLY=0
PLAN_PUSH=0
PUSH_GIT=0
for arg in "$@"; do
  case "$arg" in
    --no-push) NO_PUSH=1 ;;
    --push-only|--resume-push) PUSH_ONLY=1 ;;
    --plan-push) PLAN_PUSH=1 ;;
    --push-git) PUSH_GIT=1 ;;
  esac
done
if [ "${DAILY_UPDATE_PUSH:-1}" = "0" ]; then
  NO_PUSH=1
fi
if [ "${DAILY_UPDATE_PUSH:-}" = "git" ]; then
  PUSH_GIT=1
fi
SYNC_RECORD="$WORKSPACE_DIR/kenpom-clone.muse-github-snapshot-sync.json"
BATCH_STATE="$WORKSPACE_DIR/ronpom-push-batches.json"
export SYNC_RECORD BATCH_STATE

export TZ=America/Chicago
TODAY=$(date +%Y%m%d)
START=$(date -d "$TODAY -3 days" +%Y%m%d)
echo "$(date -Iseconds) daily update: window $START..$TODAY"

GAMES_BEFORE=0
HASH_BEFORE=""
TORVIK_HASH_BEFORE=""
PLAYERS_HASH_BEFORE=""
if [ -f data/games_2026_27.json ]; then
  GAMES_BEFORE=$(python3 -c "import json; print(len(json.load(open('data/games_2026_27.json'))))")
  HASH_BEFORE=$(sha256sum data/games_2026_27.json | cut -d' ' -f1)
fi
if [ -f data/torvik_2026_27.json ]; then
  TORVIK_HASH_BEFORE=$(sha256sum data/torvik_2026_27.json | cut -d' ' -f1)
fi
if [ -f data/players_2026_27.csv ]; then
  PLAYERS_HASH_BEFORE=$(sha256sum data/players_2026_27.csv | cut -d' ' -f1)
fi

# --- Batched push (Nov 23, 2026) -------------------------------------
# A single push-files call for the whole manifest (~730 files /
# ~19 MB, now ~840 files with the top-150 player pages) already
# failed with HTTP 413 on Nov 20 and again Nov 22-23. The push
# is therefore split into batches of at most 90 files and about
# 1.7 MB each, index + data first, then team pages, then player
# pages. A single file may exceed 1.7 MB on its own (index.html
# is ~2.4 MB); it goes in a batch by itself, never split.
# Each batch is one push-files call, so one approval tap per
# batch, in order. The confirmed SHA for a batch is recorded
# in the sync record AND in $BATCH_STATE before the next batch
# starts, so a timed-out approval resumes from the next
# unpushed batch with --resume-push instead of restarting.
# Never retry a failed push as the same single snapshot.
#
# _plan_batches <outdir> <pred_file>: write one
#   ronpom-push-batch-N.bin manifest per batch (NUL-separated
#   paths, as push-files expects) and a state JSON listing
#   each batch's paths, bytes and sha (null until pushed).
#   Prints "batches: N, files: F, bytes: B" plus one line per
#   batch. Exits non-zero if a listed file is missing.
_plan_batches() {
  local outdir="$1" pred_file="$2"
  mkdir -p "$outdir"
  python3 - "$outdir" "$pred_file" <<'PYEOF'
import json, os, sys
from pathlib import Path
outdir, pred_file = Path(sys.argv[1]), sys.argv[2]
repo = Path(os.environ["REPO_DIR"])
ordered = ["index.html", "ratings.html", "players.html",
           "predictions.html", "live.html", "paper-portfolio.html", "history.html", "how-to-read.html",
           "distributions.html", "3season.html",
           "data/shot_charts_2026_27.json",
           "data/torvik_2026_27.json", "data/torvik_spread_log.csv",
           "data/haslametrics_trial.json", "data/signal_scores.csv",
           "data/players_2026_27.csv", "data/ratings_2026_27.csv",
           "data/prior_2026_27.json", "data/cap20_2026_27.json",
           "data/skipped_games.json",
           pred_file, "data/prediction_scores.csv"]
# Paper totals experiment (Dec 17, 2026): tracker creates the
# CSV on its first run, so include it only when present; a
# plan-only run before that must not fail on a missing file.
if (repo / "data/paper_totals.csv").exists():
    ordered.append("data/paper_totals.csv")
ordered += sorted(str(p) for p in (repo / "teams").glob("*.html"))
ordered += sorted(str(p) for p in (repo / "players").glob("*.html"))
# Ordered paths are repo-relative; teams/players globs above
# are absolute, so relativise them.
ordered = [str(Path(x).relative_to(repo)) if os.path.isabs(x) else x
           for x in ordered]
missing = [x for x in ordered if not (repo / x).exists()]
if missing:
    print(f"batch plan: missing files: {missing[:10]}", file=sys.stderr)
    sys.exit(1)
MAX_FILES, MAX_BYTES = 90, 1700000
batches, cur, cur_bytes = [], [], 0
for rel in ordered:
    size = (repo / rel).stat().st_size
    if cur and (len(cur) >= MAX_FILES or cur_bytes + size > MAX_BYTES):
        batches.append((cur, cur_bytes)); cur, cur_bytes = [], 0
    cur.append(rel); cur_bytes += size
if cur:
    batches.append((cur, cur_bytes))
state = {"batches": []}
total = 0
for i, (paths, nbytes) in enumerate(batches, 1):
    manifest = outdir / f"ronpom-push-batch-{i}.bin"
    manifest.write_bytes(b"\0".join(paths.encode() for paths in paths) + b"\0")
    state["batches"].append({"n": i, "paths": paths, "bytes": nbytes,
                             "sha": None, "manifest": str(manifest)})
    total += nbytes
    print(f"  batch {i}: {len(paths)} files, {nbytes} bytes, "
          f"first {paths[0]}, last {paths[-1]}")
print(f"batches: {len(batches)}, files: {sum(len(b['paths']) for b in state['batches'])}, bytes: {total}")
(outdir / "ronpom-push-batches.json").write_text(json.dumps(state, indent=2))
PYEOF
}

# _push_batches: push every batch in $BATCH_STATE with no SHA yet,
# in order, recording each confirmed SHA before the next batch.
# $1 is the commit-message prefix, e.g. "Daily update: 1244 games".
_push_batches() {
  local msg_prefix="$1"
  local state_file="$BATCH_STATE"
  if [ ! -f "$state_file" ]; then
    echo "no batch state at $state_file; run without --resume-push to plan and push"
    exit 1
  fi
  python3 - "$state_file" <<'PYEOF'
import json, sys
state = json.loads(open(sys.argv[1]).read())
print(f"pushing {len(state['batches'])} batches, "
      f"{sum(1 for b in state['batches'] if b['sha'])} already pushed")
PYEOF
  local n_batches
  n_batches=$(python3 -c "import json; print(len(json.load(open('$state_file'))['batches']))")
  local i
  for i in $(seq 1 "$n_batches"); do
    local sha manifest nfiles nbytes
    sha=$(python3 -c "import json; print(json.load(open('$state_file'))['batches'][$((i-1))].get('sha') or '')")
    if [ -n "$sha" ]; then
      echo "batch $i/$n_batches already pushed ($sha), skipping"
      continue
    fi
    manifest=$(python3 -c "import json; print(json.load(open('$state_file'))['batches'][$((i-1))]['manifest'])")
    nfiles=$(python3 -c "import json; print(len(json.load(open('$state_file'))['batches'][$((i-1))]['paths']))")
    nbytes=$(python3 -c "import json; print(json.load(open('$state_file'))['batches'][$((i-1))]['bytes'])")
    echo "batch $i/$n_batches: $nfiles files, $nbytes bytes - waiting for approval tap"
    # Sync-base check per batch: the branch head must match the
    # last sync record entry (the previous batch's SHA on a
    # resumed run), or someone else pushed since, and we stop
    # rather than pushing blind over an unknown head.
    local last_sha live_sha
    last_sha=$(python3 -c "import json; print(json.load(open('$SYNC_RECORD'))[-1]['commit_sha'])")
    live_sha=$(/opt/hatch/bin/github call-read-tool --name list_commits --arguments-json '{"owner":"RD3-LIL","repo":"RonPom","branch":"main","perPage":1}' 2>/dev/null | python3 -c "import sys, json; d = json.load(sys.stdin); print(json.loads(d['result']['content'][0]['text'])[0]['sha'])")
    if [ "$live_sha" != "$last_sha" ]; then
      echo "branch head moved ($last_sha -> $live_sha) before batch $i, stopping without pushing"
      echo "resume later with: daily_update.sh --resume-push"
      exit 1
    fi
    local push_out new_sha
    push_out=$(/opt/hatch/bin/github push-files --owner RD3-LIL --repo RonPom --branch main \
      --message "$msg_prefix (batch $i/$n_batches)" \
      --source-dir "$REPO_DIR" \
      --paths-file "$manifest" 2>&1) || {
      echo "batch $i push failed or was not approved; files are rebuilt locally"
      echo "$push_out"
      echo "resume later with: daily_update.sh --resume-push"
      exit 1
    }
    new_sha=$(echo "$push_out" | python3 -c "import sys, json; d = json.load(sys.stdin); print(json.loads(d['result']['content'][0]['text'])['object']['sha'])" 2>/dev/null)
    if [ -z "$new_sha" ]; then
      echo "batch $i push output did not include a commit SHA; sync record NOT updated"
      echo "$push_out"
      exit 1
    fi
    python3 - "$new_sha" "$i" "$manifest" <<'PYEOF'
import json, os, sys, uuid
from pathlib import Path
new_sha, batch_n, manifest = sys.argv[1], int(sys.argv[2]), sys.argv[3]
rec_path = os.environ['SYNC_RECORD']
records = json.load(open(rec_path))
paths = [p for p in Path(manifest).read_bytes().decode('utf-8').split('\0') if p]
records.append({
    'owner': 'RD3-LIL', 'repo': 'RonPom', 'branch': 'main',
    'source_dir': os.environ['REPO_DIR'],
    'commit_sha': new_sha, 'paths': paths,
})
tmp = rec_path + '.tmp-' + uuid.uuid4().hex[:8]
with open(tmp, 'w') as f:
    json.dump(records, f, indent=2)
os.replace(tmp, rec_path)
state_path = os.environ['BATCH_STATE']
state = json.loads(open(state_path).read())
state['batches'][batch_n - 1]['sha'] = new_sha
tmp2 = state_path + '.tmp-' + uuid.uuid4().hex[:8]
with open(tmp2, 'w') as f:
    json.dump(state, f, indent=2)
os.replace(tmp2, state_path)
print(f'batch {batch_n} pushed, head {new_sha[:8]}, sync record + batch state updated')
PYEOF
  done
  echo "all batches pushed"
}

# _predictions_canon_hash <file>: sha256 of a predictions CSV
# with the timestamp columns stripped. predict.py stamps a
# fresh capture time on every run, so a raw file hash differs
# on every run even when no game or market line changed; the
# no-change gate must compare substance (games + lines), not
# timestamps, or it would rebuild and push every morning
# regardless. Dec 17, 2026 snapshots: predict.py now appends
# a snapshot only when substance changed and otherwise leaves
# the file byte-identical, so this hash is a second guard;
# strip snapshot_at, first_seen_at, and market_coverage too,
# matching predict.py's substance rule. Prints "missing"
# when the file does not exist.
_predictions_canon_hash() {
  python3 - "$1" <<'PYEOF'
import csv, hashlib, sys
from pathlib import Path
p = Path(sys.argv[1])
if not p.exists():
    print('missing')
    sys.exit(0)
rows = list(csv.DictReader(open(p)))
for r in rows:
    for k in ('market_captured_at', 'snapshot_at',
              'first_seen_at', 'market_coverage'):
        r.pop(k, None)
canon = '\n'.join(','.join(str(r.get(k, '')) for k in sorted(r))
                  for r in rows)
print(hashlib.sha256(canon.encode()).hexdigest())
PYEOF
}

# _check_predictions <file> <yyyymmdd>: predict.py always
# exits 0, even when every scoreboard fetch failed (it writes
# a header-only file), so verify the file actually has
# predictions before anything is built or pushed from it.
# Fails on an empty file (a total ESPN outage, or a broken
# parse); warns only if today has no rows (a genuinely
# game-less day, e.g. Christmas Day) or no market lines yet
# (lines often are not out at 6 AM), since neither of those
# is an error.
_check_predictions() {
  local file="$1" today="$2"
  if [ ! -s "$file" ]; then
    echo "PREDICTIONS CHECK FAILED: $file is missing or empty; refusing to build or push from it"
    return 1
  fi
  python3 - "$file" "$today" <<'PYEOF'
import csv, sys
path, today = sys.argv[1], sys.argv[2]
all_rows = list(csv.DictReader(open(path)))
# Dec 17, 2026 snapshots: the file holds every intraday
# snapshot, so count games from the latest snapshot row per
# game (snapshot_at order, file position breaks ties), not
# raw rows, or the log counts one game once per snapshot.
best = {}
for i, r in enumerate(all_rows):
    key = (r.get('date', ''), r.get('home', ''), r.get('away', ''))
    rank = (r.get('snapshot_at') or '', i)
    if key not in best or rank > best[key][0]:
        best[key] = (rank, r)
rows = [r for _, r in best.values()]
n_today = sum(1 for r in rows if r.get('date') == today)
n_market = sum(1 for r in rows if r.get('market_spread'))
print(f'predictions check: {len(rows)} games '
      f'({len(all_rows)} snapshot rows), {n_today} for today '
      f'({today}), {n_market} with a market line')
if not rows:
    print('PREDICTIONS CHECK FAILED: no upcoming games at all in '
          'the next 3 days; the ESPN scoreboard pull probably '
          'failed for every date', file=sys.stderr)
    sys.exit(1)
if n_today == 0:
    print('WARNING: no predictions for today; likely a genuinely '
          'game-less day, continuing with the next days\' games')
if n_market == 0:
    print('WARNING: no market lines in this file yet (coverage 0); '
          'lines usually appear close to tipoff')
PYEOF
}

# _push_git <pred_file> <games> <today>: plain-git push for
# the Actions path. Explicit add list only, never `git add -A`,
# so data/raw/, data/mined/, kenpom.db, .venv and the other
# local-only files can never be committed. Commits only if
# something actually changed, message "Daily update YYYY-MM-DD:
# N games", then git push origin main with the default
# GITHUB_TOKEN. No Muse push-files calls, no sync record.
# NOTE: data/players_2026_27.json is in the list below, but
# .gitignore excludes data/players_*.json, so plain `git add`
# skips it unless that ignore is lifted; the staged list is
# printed so the log shows the truth. Do not force-add it.
_push_git() {
  local pred_file="$1" games="$2" today="$3"
  git config user.name "github-actions"
  git config user.email "github-actions@github.com"
  git add index.html ratings.html players.html predictions.html live.html \
    paper-portfolio.html history.html how-to-read.html distributions.html 3season.html \
    data/ratings_2026_27.csv data/players_2026_27.csv \
    data/players_2025_26.csv data/players_2024_25.csv \
    data/sharp_2026_27.json data/sharp_2026_27.csv \
    data/players_2026_27.json data/prior_2026_27.json \
    data/cap20_2026_27.json data/torvik_2026_27.json \
    data/torvik_spread_log.csv data/haslametrics_trial.json \
    data/signal_scores.csv \
    data/shot_charts_2026_27.json data/skipped_games.json \
    "$pred_file" data/prediction_scores.csv \
    FETCH_STATUS.md teams/*.html players/*.html
  # Separate add: if the paper tracker failed before creating
  # its CSV, a missing pathspec must not sink the whole add.
  git add data/paper_totals.csv 2>/dev/null || true
  echo "staged for commit:"
  git diff --cached --name-only
  if git diff --cached --quiet; then
    echo "no changes to commit, nothing pushed"
    return 0
  fi
  git commit -m "Daily update $today: $games games"
  # Dec 9, 2026 push race fix: Betting data runs at the same
  # 6:30 AM cron and pushed first, so this push was rejected
  # and the whole build was discarded. Pull with rebase and
  # retry, up to 3 attempts, before giving up. The files this
  # job touches are disjoint from betting history, so a rebase
  # should be clean.
  local attempt
  attempt=1
  while [ $attempt -le 3 ]; do
    if git push origin main; then
      return 0
    fi
    if [ $attempt -eq 3 ]; then
      echo "git push failed after 3 attempts, stopping"
      return 1
    fi
    echo "push attempt $attempt failed, pulling with rebase and retrying"
    # Dec 9, 2026 #15 fix: plain rebase refuses when the build leaves
    # unstaged changes behind (data/players_2026_27.json is gitignored,
    # so it is never staged). --autostash stashes them, rebases, pops.
    git pull --rebase --autostash origin main || { echo "rebase failed, stopping"; return 1; }
    sleep 10
    attempt=$((attempt + 1))
  done
  return 1
}

if [ "$PLAN_PUSH" -eq 1 ]; then
  # Dry run only: plan batches from the files on disk now,
  # write manifests to /tmp, push nothing, touch no repo file.
  LATEST_PRED=$(ls data/predictions_*.csv 2>/dev/null | sort | tail -1)
  _plan_batches /tmp/ronpom-push-plan "$LATEST_PRED" || {
    echo "batch plan failed (a listed file is missing, for example"
    echo "data/cap20_2026_27.json before write_ratings.py has run)"
    exit 1
  }
  echo "plan only, nothing pushed"
  exit 0
fi

if [ "$PUSH_ONLY" -eq 1 ]; then
  # Resume a previous run: push only batches with no SHA yet.
  # The message prefix comes from the state file if present.
  _push_batches "Daily update (resumed push)"
  exit 0
fi

# Clear the window's cached scoreboards and done_dates so the
# fetch re-pulls those dates fresh. Summaries stay cached.
python3 - "$START" "$TODAY" <<'PYEOF'
import json, os, sys
from datetime import date, timedelta
from pathlib import Path
start = date(int(sys.argv[1][:4]), int(sys.argv[1][4:6]), int(sys.argv[1][6:8]))
end = date(int(sys.argv[2][:4]), int(sys.argv[2][4:6]), int(sys.argv[2][6:8]))
days = []
d = start
while d <= end:
    days.append(d.strftime('%Y%m%d'))
    d += timedelta(days=1)
for ds in days:
    p = Path(f'data/raw/scoreboard/2026-27/{ds}.json')
    if p.exists():
        p.unlink()
        print(f'  cleared cached scoreboard {ds}')
state_path = Path('data/fetch_state.json')
# Guarded read + atomic write (Dec 2, 2026 fix): a missing
# file starts empty (cold cache), a corrupt file fails loudly
# instead of dying mid-run on a bare json.loads traceback,
# and the write goes through a temp file + os.replace so a
# crash can never leave a half-written fetch_state.json.
if not state_path.exists():
    print('  data/fetch_state.json missing, starting with empty state')
    state = {}
else:
    try:
        state = json.loads(state_path.read_text())
    except (OSError, ValueError) as e:
        print(f'ERROR: data/fetch_state.json is unreadable: {e}', file=sys.stderr)
        print('Fix or delete it before re-running; refusing to guess.', file=sys.stderr)
        sys.exit(1)
sstate = state.get('season_2026-27', {})
done = set(sstate.get('done_dates', []))
removed = sorted(set(days) & done)
sstate['done_dates'] = sorted(done - set(days))
state['season_2026-27'] = sstate
tmp_path = state_path.with_suffix('.json.tmp')
tmp_path.write_text(json.dumps(state, indent=2))
os.replace(tmp_path, state_path)
print(f'  removed {len(removed)} dates from done_dates: {removed}')
PYEOF

python3 fetch_full.py --season 2026-27 --start "$START" --end "$TODAY" || {
  echo "fetch failed, stopping (state is checkpointed, retry tomorrow)"
  exit 1
}

# Validation gate: validate_full.py prints the per-season
# summary and now exits non-zero itself on a gate-bad row
# (Dec 2, 2026 fix: it used to print "bad stat rows: 12"
# and exit 0, so its `|| exit 1` never fired). The inline
# gate below is the second check, same rules, and is the one
# that knows the skipped-games allowlist. A bad row is a
# D1 game that is not flagged stats_missing but has bad
# fga/fta/orb/tov, or a played D1 game (not 0-0) that is
# flagged stats_missing, which is the Nov 10, 2026 bug
# recurring. Postponed 0-0 D1 games are expected to have no
# stats, so they do not fail the gate. Dec 7, 2026: fta may
# be 0 in a played game (Purdue 0-0 FT at Iowa State, Dec 5,
# event 401909777), so fga must be >0 and fta >=0, not >0.
python3 validate_full.py 2026-27 || exit 1

# Skipped-games re-check (Dec 2, 2026 fix): a skipped game
# is NOT picked back up automatically. The daily fetch only
# re-fetches the last 3 days, so a Nov 30 skip leaves the
# window on Dec 4 and is never re-fetched after that. Once
# a skip has gone 7 days without a re-check, this block
# re-fetches its ESPN summary directly: if the box score is
# now published the run FAILS loudly (remove the entry from
# data/skipped_games.json and re-run so the game enters the
# ratings); if it is still empty, last_checked is refreshed
# to today and the run continues. If the re-check itself
# cannot reach ESPN, the run fails rather than silently
# letting a stale skip ride: verify it by hand and update
# last_checked in data/skipped_games.json.
python3 - "$TODAY" <<'PYEOF'
import json, os, sys
from datetime import date
from pathlib import Path
sys.path.insert(0, '.')
import fetch_full  # noqa: E402

def _parse(ds):
    return date(int(ds[:4]), int(ds[4:6]), int(ds[6:8]))

today = _parse(sys.argv[1])
path = Path('data/skipped_games.json')
try:
    skipped = json.loads(path.read_text())
    if not isinstance(skipped, list):
        raise ValueError('top level is not a list')
    for s in skipped:
        str(s['event_id'])
        _parse(s['date'])
except (OSError, ValueError, KeyError, TypeError) as e:
    print(f'SKIPPED-GAMES RE-CHECK FAILED: data/skipped_games.json '
          f'cannot be parsed ({e}); refusing to run with an '
          f'unknown allowlist', file=sys.stderr)
    sys.exit(1)
changed = False
for s in skipped:
    last = s.get('last_checked') or s['date']
    age = (today - _parse(last)).days
    if age <= 7:
        continue
    eid = str(s['event_id'])
    print(f'SKIPPED-GAMES RE-CHECK: event {eid} last checked '
          f'{last} ({age} days ago), re-fetching ESPN summary ...')
    try:
        summary = fetch_full.get_json(f'{fetch_full.SUM_BASE}?event={eid}')
    except Exception as e:
        print(f'SKIPPED-GAMES RE-CHECK FAILED: event {eid} could '
              f'not be re-checked ({e}); failing the run rather '
              f'than letting a stale skip ride. Verify it by hand '
              f'and update last_checked in data/skipped_games.json.',
              file=sys.stderr)
        sys.exit(1)
    if fetch_full.is_usable_summary(summary):
        print(f'SKIPPED-GAMES RE-CHECK: event {eid} NOW HAS A BOX '
              f'SCORE on ESPN. Remove it from '
              f'data/skipped_games.json and re-run so the game '
              f'enters the ratings.', file=sys.stderr)
        sys.exit(1)
    s['last_checked'] = today.strftime('%Y%m%d')
    changed = True
    print(f'SKIPPED-GAMES RE-CHECK: event {eid} still has no box '
          f'score, last_checked refreshed to {s["last_checked"]}')
if changed:
    tmp_path = path.with_suffix('.json.tmp')
    tmp_path.write_text(json.dumps(skipped, indent=2))
    os.replace(tmp_path, path)
PYEOF
if [ "$?" -ne 0 ]; then
  echo "skipped-games re-check failed, stopping without pushing"
  exit 1
fi

python3 - <<'PYEOF'
import json, sys
from datetime import date
games = json.load(open('data/games_2026_27.json'))
# Hardened skipped-games gate (Dec 2, 2026 fix): the old code
# caught every parse error and carried on with an empty set,
# so a corrupt or missing allowlist silently un-skipped the
# game and failed the run for the wrong reason, or a stale
# allowlist rode forever. Now a missing/unparsable file, more
# than 2 skipped games, or a skip not re-checked in 7 days
# all fail loudly. There is no automatic pickup: see the
# re-check block above.
try:
    skipped_list = json.load(open('data/skipped_games.json'))
    if not isinstance(skipped_list, list):
        raise ValueError('top level is not a list')
    skipped = {str(s['event_id']): s for s in skipped_list}
except (OSError, ValueError, KeyError, TypeError) as e:
    print(f'SKIPPED-GAMES GATE FAILED: data/skipped_games.json '
          f'cannot be parsed ({e}); refusing to run with an '
          f'unknown allowlist', file=sys.stderr)
    sys.exit(1)
if len(skipped) > 2:
    print(f'SKIPPED-GAMES GATE FAILED: {len(skipped)} skipped '
          f'games, cap is 2; each one needs a human decision, '
          f'not a growing allowlist', file=sys.stderr)
    sys.exit(1)
today = date.today()
stale = []
for eid, s in skipped.items():
    last = s.get('last_checked') or s.get('date')
    try:
        age = (today - date(int(last[:4]), int(last[4:6]),
                            int(last[6:8]))).days
    except (ValueError, TypeError):
        print(f'SKIPPED-GAMES GATE FAILED: event {eid} has an '
              f'unparsable last_checked/date ({last!r})',
              file=sys.stderr)
        sys.exit(1)
    if age > 7:
        stale.append((eid, last, age))
if stale:
    print(f'SKIPPED-GAMES GATE FAILED: skipped game(s) not '
          f're-checked in >7 days: {stale}; re-check them (the '
          f're-check block above does this when due) or remove '
          f'them from data/skipped_games.json', file=sys.stderr)
    sys.exit(1)
bad = []
n_missing = 0
n_skipped = 0
for g in games:
    if not (g.get('home_conf_id') and g.get('away_conf_id')):
        continue
    if g.get('stats_missing'):
        n_missing += 1
        # Known-skipped game: ESPN never published a box score
        # (see data/skipped_games.json). It is excluded from the
        # ratings, so it must not fail the gate either.
        if str(g['event_id']) in skipped:
            n_skipped += 1
            continue
        if not (g.get('home_score') == 0 and g.get('away_score') == 0):
            bad.append((g['event_id'], 'stats_missing but played'))
        continue
    for side in ('home_stats', 'away_stats'):
        s = g[side]
        # Dec 7, 2026: fta may be 0 (Purdue 0-0 FT at Iowa
        # State, Dec 5, event 401909777, blocked runs 9 and 10).
        # fga must be >0, fta must be an int >=0, not >0.
        if not (isinstance(s.get('fga'), int) and s['fga'] > 0
                and isinstance(s.get('fta'), int) and s['fta'] >= 0):
            bad.append((g['event_id'], side, 'bad fga/fta'))
        if s.get('orb') is None or s.get('tov') is None:
            bad.append((g['event_id'], side, 'missing orb/tov'))
print(f'validation gate: {len(bad)} bad D1 rows, '
      f'{n_missing} stats_missing D1 games '
      f'({n_skipped} known-skipped, see data/skipped_games.json)')
if bad:
    print(f'bad D1 rows: {bad[:10]}')
    sys.exit(1)
PYEOF
if [ "$?" -ne 0 ]; then
  echo "validation gate failed, stopping without pushing"
  exit 1
fi

# Torvik comparison ratings (Dec 11, 2026, Ron: Torvik
# replaces the hand-recorded KP column because it refreshes
# daily). Fail-soft: fetch_torvik.py exits 0 and keeps the
# previous JSON on any failure, so Torvik can never block
# the morning update. Runs before the hash gate so a
# Torvik-only change still triggers a rebuild, and before
# build_page.py, which reads the JSON from disk.
python3 fetch_torvik.py || echo "WARNING: fetch_torvik.py exited non-zero; keeping previous Torvik file"

# Haslametrics trial (Dec 14, 2026, Ron: at minimum his
# rankings, for a column next to Torvik if feasible). The
# site timed out from Muse's environment, so this one polite
# fetch a day from the Actions runner is the test. It writes
# data/haslametrics_trial.json (status, row counts, candidate
# rankings) and always exits 0; nothing on the site reads it
# yet, so it can never block or break the update.
python3 fetch_haslametrics.py || echo "WARNING: fetch_haslametrics.py exited non-zero; trial only, site unaffected"

GAMES_AFTER=$(python3 -c "import json; print(len(json.load(open('data/games_2026_27.json'))))")
HASH_AFTER=$(sha256sum data/games_2026_27.json | cut -d' ' -f1)
TORVIK_HASH_AFTER=""
PLAYERS_HASH_AFTER=""
if [ -f data/torvik_2026_27.json ]; then
  TORVIK_HASH_AFTER=$(sha256sum data/torvik_2026_27.json | cut -d' ' -f1)
fi
if [ -f data/players_2026_27.csv ]; then
  PLAYERS_HASH_AFTER=$(sha256sum data/players_2026_27.csv | cut -d' ' -f1)
fi
D1_AFTER=$(python3 -c "import json; print(sum(1 for g in json.load(open('data/games_2026_27.json')) if g.get('home_conf_id') and g.get('away_conf_id')))")
STATS_MISSING=$(python3 -c "import json; print(sum(1 for g in json.load(open('data/games_2026_27.json')) if g.get('stats_missing')))")
echo "games: $GAMES_BEFORE -> $GAMES_AFTER (D1: $D1_AFTER, stats_missing: $STATS_MISSING) hash ${HASH_BEFORE:0:8} -> ${HASH_AFTER:0:8} torvik ${TORVIK_HASH_BEFORE:0:8} -> ${TORVIK_HASH_AFTER:0:8}"
# Games-count sanity check (Dec 2, 2026 fix): a fetch that
# silently returns a near-empty games file (bad season
# window, broken scoreboard parse, lost parsed files) must
# fail the run, not rebuild the site from a stub. Through
# Dec 2 the file holds about 1,716 events / 1,360 D1 games;
# the thresholds below are deliberately far under that, so
# they only catch a broken fetch, never a slow day.
if [ "$GAMES_AFTER" -lt 1500 ] || [ "$D1_AFTER" -lt 1200 ]; then
  echo "games-count sanity check FAILED: $GAMES_AFTER events / $D1_AFTER D1 games, expected at least 1500 / 1200; stopping without pushing"
  exit 1
fi
# Hash gate, not length only: a corrected game (same count,
# different content, e.g. a re-fetched boxscore) must still
# trigger a rebuild, so compare the file hash, not the count.
# A Torvik refresh (or players CSV change) with no new games
# also triggers a rebuild, via the torvik/players hashes.
# BUT the gate does not skip the predictions pull (Dec 2,
# 2026 fix, Ron's ask): predict.py fetches the ESPN
# scoreboard live and reads each market line from the event's
# odds, and lines usually appear only close to tipoff, so a
# morning with no newly finished games can still have fresh
# lines for today's games. The branch below refreshes the
# predictions file first and only exits early if it is
# unchanged too; if it changed, the run falls through to the
# full rebuild (which re-runs predict.py once more with the
# fresh prior, so the shipped file is from one code path).
PRED_FILE="data/predictions_$(date +%Y_%m_%d).csv"
if [ "$GAMES_AFTER" -eq "$GAMES_BEFORE" ] && [ "$HASH_AFTER" = "$HASH_BEFORE" ] && [ "$TORVIK_HASH_AFTER" = "$TORVIK_HASH_BEFORE" ] && [ "$PLAYERS_HASH_AFTER" = "$PLAYERS_HASH_BEFORE" ]; then
  echo "no changes to games file, Torvik file, or players CSV; still refreshing today's predictions (fresh market lines can appear even with no new finished games)"
  PRED_HASH_BEFORE=$(_predictions_canon_hash "$PRED_FILE")
  python3 predict.py --days 3 --date "$TODAY" --out "$PRED_FILE" || exit 1
  _check_predictions "$PRED_FILE" "$TODAY" || exit 1
  python3 score_predictions.py || {
    echo "prediction scoring failed, stopping without pushing"
    exit 1
  }
  python3 track_signals.py || echo "signal tracking failed, continuing"
  python3 track_paper_totals.py || echo "paper totals tracking failed, continuing"
  if [ "$(_predictions_canon_hash "$PRED_FILE")" = "$PRED_HASH_BEFORE" ]; then
    echo "today's predictions unchanged too (same games and lines, only the capture timestamp moved), nothing to rebuild"
    # Dec 14, 2026: the Haslametrics trial fetch and the
    # scorer above may still have produced new files (trial
    # result, new score columns) even on a no-change day.
    # Commit just those instead of discarding them, which is
    # what swallowed the first trial result.
    if [ "$PUSH_GIT" -eq 1 ]; then
      git config user.name "github-actions"
      git config user.email "github-actions@github.com"
      git add data/haslametrics_trial.json data/prediction_scores.csv data/signal_scores.csv
      git add data/paper_totals.csv 2>/dev/null || true
      if git diff --cached --quiet; then
        echo "no trial or scores changes either, nothing to push"
      else
        git commit -m "Daily update $TODAY: no new games, trial and scores only"
        attempt=1
        while [ $attempt -le 3 ]; do
          if git push origin main; then
            break
          fi
          if [ $attempt -eq 3 ]; then
            echo "git push failed after 3 attempts, stopping"
            exit 1
          fi
          echo "push attempt $attempt failed, pulling with rebase and retrying"
          git pull --rebase --autostash origin main || { echo "rebase failed, stopping"; exit 1; }
          sleep 10
          attempt=$((attempt + 1))
        done
      fi
    fi
    exit 0
  fi
  echo "today's predictions changed (fresh market lines), rebuilding the site to ship them"
fi

python3 player_profiles.py --season 2026-27 || exit 1
python3 build_prior_2026.py || exit 1
python3 write_ratings.py 2026-27 || exit 1

# Fresh predictions for the next 3 days, from the ratings
# just built, plus scoring of any predictions whose games
# have now finished. These run BEFORE build_page.py: the
# index embeds the newest predictions file and the live
# scorecard, so generating them after the build left the
# index a day stale. A scoring failure stops the run without
# pushing, so a stale or broken predictions file never goes
# live. The predictions file is dated by run date, matching
# the existing data/predictions_YYYY_MM_DD.csv names.
# PRED_FILE is defined above the hash gate (the no-change
# branch uses it too); this block re-runs predict.py with
# the fresh prior when falling through from that branch, so
# the shipped file always comes from this one code path.
python3 predict.py --days 3 --date "$TODAY" --out "$PRED_FILE" || exit 1
_check_predictions "$PRED_FILE" "$TODAY" || exit 1
python3 score_predictions.py || {
  echo "prediction scoring failed, stopping without pushing"
  exit 1
}
python3 track_signals.py || echo "signal tracking failed, continuing"
python3 track_paper_totals.py || echo "paper totals tracking failed, continuing"

python3 build_page.py || exit 1
python3 sharp_rating.py || exit 1
# Ask is parked (Dec 2, 2026): build_chat_data.py, ask.js,
# ask.html, and data/chat-data.json stay local in the workspace
# and are NOT rebuilt or pushed, so the live site has no Ask
# until Ron asks for it back. Do not re-add the build step
# below without his go-ahead.
# python3 build_chat_data.py || exit 1
# Player pages: top-25 teams plus top 150 by RPR plus the
# qualified top 25 by RPR (min 5 games, 40% of minutes), all
# selected inside build_player_pages.py, so a player entering
# the qualified top 25 gains a page on the next daily run
# with no change here. _plan_batches below globs
# players/*.html into the push manifest, so the new pages
# are pushed with the rest of the player pages.
python3 build_player_pages.py || exit 1
python3 build_distributions.py || exit 1
# 3-season ranking: reads the three ratings CSVs, so it must run
# after write_ratings.py rebuilds 2026-27. It is in the push
# manifest via _plan_batches (3season.html, index + data batch).
python3 build_3season.py || exit 1
# Shot profiles: REMOVED Dec 11, 2026 (Ron: remove the page for
# now until we figure it out). The refresh workflow failed three
# straight runs on the cache restore (data/raw/summary missing),
# leaving the live page stuck through Dec 2. The page and its
# links are gone; build_shot_profiles.py, the mined data, and
# data/shot_charts_2026_27.json stay for the eventual fix. To
# bring it back: restore the build step below, re-add
# shot-profiles.html to _plan_batches and _push_git, restore the
# nav/hub links, and fix the workflow to fetch raw summaries
# itself instead of trusting the cache.
# if [ "$PUSH_GIT" -eq 1 ] && [ ! -f data/mined/shots_2026_27.jsonl ]; then
#   echo "no data/mined/ on this machine, skipping build_shot_profiles.py"
# else
#   python3 build_shot_profiles.py || exit 1
# fi
echo "shot profiles page removed Dec 11, 2026, skipping build_shot_profiles.py"

# Dec 9, 2026, Ron: auto-check after every build, before any
# push. validate_predictions.py recomputes predictions.html
# from the raw files (banner, bars, bullets, Torvik log,
# freshness) without importing build_page.py, so it cannot
# share its bugs. A failure stops the run here, so a bad
# build never goes live.
python3 validate_predictions.py || {
  echo "predictions validation failed, stopping without pushing"
  exit 1
}

if [ "$NO_PUSH" -eq 1 ]; then
  echo "push skipped (--no-push), files rebuilt locally"
  exit 0
fi

if [ "$PUSH_GIT" -eq 1 ]; then
  _push_git "$PRED_FILE" "$GAMES_AFTER" "$TODAY" || {
    echo "git push failed, stopping"
    exit 1
  }
  echo "pushed daily update via git ($GAMES_AFTER games through $TODAY)"
  exit 0
fi

# Batched push: plan the batches from the files just built
# (index + data first, then team pages, then player pages),
# then push them one at a time, recording each confirmed SHA
# before the next batch. See _plan_batches / _push_batches
# above. The old single push-files call is gone: it failed
# with HTTP 413 on Nov 20 and Nov 22-23 at ~730 files / 15 MB.
_plan_batches "$WORKSPACE_DIR" "$PRED_FILE" || {
  echo "batch planning failed, stopping without pushing"
  exit 1
}
cp "$WORKSPACE_DIR/ronpom-push-batches.json" "$BATCH_STATE"
_push_batches "Daily update: $GAMES_AFTER games through $TODAY"
echo "pushed daily update ($GAMES_AFTER games through $TODAY)"
