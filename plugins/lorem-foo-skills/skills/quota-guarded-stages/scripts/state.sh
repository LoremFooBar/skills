case ${QUOTA_PROVIDER:-claude} in
  claude) STATE=${QUOTA_STATE_DIR:-$HOME/.claude/quota-guard} ;;
  codex)
    STATE=${CODEX_HOME:-$HOME/.codex}/quota-guard
    if [ -n "${QUOTA_STATE_DIR:-}" ]; then STATE=$QUOTA_STATE_DIR/codex; fi ;;
  *) echo "QUOTA_PROVIDER must be claude or codex" >&2; exit 64 ;;
esac
mkdir -p "$STATE" || exit 1
