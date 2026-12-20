#!/usr/bin/env bash
# Claude can return 429 on bursts. A failed refresh must leave the last good reading intact.
set -uo pipefail
PAUSE=${QUOTA_PAUSE_5H:-90}
STOP=${QUOTA_STOP_WEEKLY:-85}
STOP7D=${QUOTA_STOP_7D:-$STOP}
STOPMODEL=${QUOTA_STOP_MODEL:-$STOP}
MODEL=${QUOTA_MODEL:-}
HERE=$(cd "$(dirname "$0")" && pwd)
source "$HERE/state.sh"
CACHE="$STATE/usage.json"; TTL=${QUOTA_CACHE_TTL:-60}; STALE_MAX=${QUOTA_STALE_MAX:-7200}

age() { local now m; now=$(date +%s); m=$(stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || echo 0); echo $((now - m)); }

fetch_claude() {
  local token
  token=$(python3 - "$HOME/.claude/.credentials.json" <<'PY'
import json, subprocess, sys, time
def token(raw):
    try:
        oauth = json.loads(raw)["claudeAiOauth"]
    except Exception:
        return None
    if oauth.get("expiresAt", 0) / 1000 <= time.time():
        return None
    return oauth.get("accessToken")
def keychain():
    try:
        return subprocess.run(["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
                              capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ""
def credfile():
    try:
        return open(sys.argv[1]).read()
    except Exception:
        return ""
for raw in (keychain(), credfile()):
    t = token(raw)
    if t:
        print(t); break
PY
  )
  [ -n "$token" ] || { echo "usage-check: no OAuth token (Keychain or ~/.claude/.credentials.json)" >&2; return 1; }
  curl -fsS --max-time 10 "https://api.anthropic.com/api/oauth/usage?at_wall=1" \
       -H "Authorization: Bearer $token" -H "anthropic-beta: oauth-2025-04-20"
}

fetch() {
  case ${QUOTA_PROVIDER:-claude} in
    claude) fetch_claude ;;
    codex) python3 -I "$HERE/codex_usage.py" ;;
  esac
}

refresh() {
  local tmp; tmp=$(mktemp "$CACHE.XXXXXX") || return 1
  if fetch > "$tmp" && jq -e '.five_hour.utilization != null or .seven_day.utilization != null' "$tmp" >/dev/null; then
    mv "$tmp" "$CACHE"
  else
    rm -f "$tmp"
    echo "usage-check: fetch failed" >&2
  fi
}

if [ -n "${QUOTA_USAGE_JSON:-}" ]; then
  case ${QUOTA_PROVIDER:-claude} in
    claude) data=$(cat "$QUOTA_USAGE_JSON") ;;
    codex) data=$(python3 -I "$HERE/codex_usage.py" "$QUOTA_USAGE_JSON") ;;
  esac
else
  if [ ! -f "$CACHE" ] || [ "$(age "$CACHE")" -gt "$TTL" ]; then refresh; fi
  if [ ! -f "$CACHE" ]; then echo "5h=? 7d=? (no usage data)"; exit 4; fi
  if [ "$(age "$CACHE")" -gt "$STALE_MAX" ]; then echo "5h=? 7d=? (usage data $(age "$CACHE")s old)"; exit 4; fi
  [ "$(age "$CACHE")" -gt "$TTL" ] && echo "usage-check: using cached reading $(age "$CACHE")s old" >&2
  data=$(cat "$CACHE")
fi

summary=$(jq -er --arg m "$MODEL" '
  def percent:
    if . == null then "-"
    elif type == "number" and . >= 0 then floor
    else error("invalid percentage") end;
  (.five_hour.utilization | percent) as $h5 |
  (.seven_day.utilization | percent) as $d7 |
  select($h5 != "-" or $d7 != "-") |
  [.limits[]? | select(.kind=="weekly_scoped" and ($m=="" or .scope.model.display_name==$m))
    | {name: (.scope.model.display_name | ascii_downcase), value: (.percent | percent)}] as $models |
  ([$models[] | "\(.name)=\(.value)"] +
   ["5h_resets_at=\(.five_hour.resets_at // "")", "7d_resets_at=\(.seven_day.resets_at // "")"]) as $details |
  [$h5, $d7, ([$models[].value] | max // 0), ($details | join(" "))] | @tsv' <<< "$data") || { echo "5h=? 7d=? (unexpected usage shape)"; exit 4; }

IFS=$'\t' read -r h5 d7 maxscoped details <<< "$summary"
[[ "$maxscoped" =~ ^[0-9]+$ ]] || { echo "5h=? 7d=? (invalid model usage)"; exit 4; }
echo "5h=$h5 7d=$d7 $details"
if [ "$d7" != "-" ] && [ "$d7" -ge "$STOP7D" ]; then exit 3; fi
if [ "$maxscoped" -ge "$STOPMODEL" ]; then exit 3; fi
if [ "$h5" != "-" ] && [ "$h5" -ge "$PAUSE" ]; then exit 2; fi
exit 0
