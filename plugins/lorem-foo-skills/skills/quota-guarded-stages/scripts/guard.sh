#!/usr/bin/env bash
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
source "$HERE/state.sh"
LOG="$STATE/guard.log"
RESUME=${QUOTA_RESUME_5H:-5}
INTERVAL=${QUOTA_CHECK_INTERVAL:-1800}
[ $# -gt 0 ] || { echo "usage: guard.sh <command...>" >&2; exit 64; }

paused=false
while true; do
  if [ -f "$STATE/STOP" ]; then
    echo "$(date '+%F %T') refusing to run: $STATE/STOP exists ($(cat "$STATE/STOP"))" | tee -a "$LOG" >&2
    exit 3
  fi
  u=$("$HERE/usage-check.sh"); rc=$?
  echo "$(date '+%F %T') $u rc=$rc next: $*" >> "$LOG"
  case $rc in
    0|2)
      h5=${u#5h=}; h5=${h5%% *}
      if [ "$rc" -eq 0 ]; then
        [ "$paused" = false ] && break
        if [[ "$h5" =~ ^[0-9]+$ ]] && [ "$h5" -le "$RESUME" ]; then break; fi
      fi
      paused=true
      echo "$(date '+%F %T') paused: 5h window at ${h5}%, re-check in ${INTERVAL}s" >> "$LOG" ;;
    3)
      echo "$(date '+%F %T') STOP: weekly limit reached ($u)" | tee -a "$LOG" > "$STATE/STOP"
      exit 3 ;;
    4) echo "$(date '+%F %T') usage unknown ($u); waiting ${INTERVAL}s rather than running blind" >> "$LOG" ;;
    *) echo "$(date '+%F %T') usage-check exited $rc unexpectedly; waiting ${INTERVAL}s" >> "$LOG" ;;
  esac
  sleep "$INTERVAL" || exit 1
done
"$@"; code=$?
u=$("$HERE/usage-check.sh" 2>/dev/null); echo "$(date '+%F %T') $u after: $* (exit $code)" >> "$LOG"
exit $code
