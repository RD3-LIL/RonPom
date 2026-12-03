#!/bin/bash
# RonPom fetch, foreground chunk version.
# Runs fetch_full.py in the foreground for at most SECONDS (default 600),
# then exits cleanly. Progress is checkpointed per date, so a kill or a
# timeout loses at most the in-flight date's parsed file; summaries
# already downloaded are on disk and reused on the next run.
# Never run two fetches at once: if one is already running, exit quietly.
# Usage: fetch_chunk.sh [seconds]
#
# Exit code (Dec 2, 2026 fix: the script used to capture rc and then
# exit 0, so a failed fetch looked like a clean chunk to any caller):
# timeout (124) is a clean stop and exits 0; any other non-zero
# fetch exit code is propagated.
set -uo pipefail
cd "$(dirname "$0")" || exit 1
SECONDS_TO_RUN="${1:-600}"
if pgrep -f "^python3 -u fetch_full\.py$" > /dev/null; then
  echo "$(date -Iseconds) fetch already running, chunk skipped"
  exit 0
fi
if [ -f data/games_2026_27.json ] && [ -f data/games_2025_26.json ] && [ -f data/games_2024_25.json ]; then
  echo "$(date -Iseconds) all three seasons have games files, pull looks complete, nothing to do"
  exit 0
fi
echo "$(date -Iseconds) starting foreground chunk, up to ${SECONDS_TO_RUN}s"
timeout "$SECONDS_TO_RUN" python3 -u fetch_full.py >> fetch_full.log 2>&1
rc=$?
if [ "$rc" -eq 124 ]; then
  echo "$(date -Iseconds) chunk time limit reached, stopped cleanly, next run resumes"
else
  echo "$(date -Iseconds) fetch_full.py exited with code $rc"
fi
if [ -f data/fetch_state.json ]; then
  python3 -c "import json; d=json.load(open('data/fetch_state.json')); [print(k, v.get('fetched'), 'fetched,', len(v.get('done_dates',[])), 'dates, last', v.get('done_dates',[])[-1] if v.get('done_dates') else None) for k,v in sorted(d.items())]"
else
  echo "$(date -Iseconds) no data/fetch_state.json yet (fetch never got a date done)"
fi
if [ "$rc" -eq 124 ]; then
  exit 0
fi
exit "$rc"
