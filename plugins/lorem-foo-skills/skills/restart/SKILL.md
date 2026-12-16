---
name: restart
description: Restart this Claude Code or Codex CLI session in its cmux tab and resume the same conversation. Also use for restarting all Claude sessions, all Codex sessions, both, or applying an installed CLI update.
---

# Restart sessions in cmux on macOS

Run the bundled scripts from this skill's directory. They require Python 3.9+, cmux, and access to process metadata and the cmux socket. Claude also needs jq, Perl and the native ~/.local/bin/claude installation. If sandboxed, request the required access for the specific restart command.

## This session

Use the current runtime to choose exactly one command. Do not infer the target from tab focus.

- Codex CLI (CODEX_THREAD_ID) — `scripts/codex-restart --self`
- Claude Code — `scripts/claude-restart --self`

The script schedules the restart after this turn. On success give one short reply and end the turn. Keep the printed log path for troubleshooting. If scheduling fails, report the reason. Never send /exit, guess a tab, or resume with --last.

## Multiple sessions

Preview the requested scope first. Show the targets and skipped sessions. Remove --dry-run to carry out the request. For both CLIs run the other CLI first and the current CLI last.

| Requested scope | Preview |
|---|---|
| Apply an installed Claude update | `scripts/claude-restart --dry-run` |
| All Claude sessions | `scripts/claude-restart --all-versions --dry-run` |
| All Codex sessions | `scripts/codex-restart --all --dry-run` |
| All sessions | Both all-session previews |

Claude supports --surface UUID. Only use Claude's --include-busy when the user explicitly accepts losing work in progress. Codex skips busy peers, ambiguous threads, unsupported launch arguments and terminals without a direct shell parent. Both defer the calling session until its turn ends. Unsubmitted drafts can be lost.

## Recovery

Claude reads ~/.claude/sessions and cmux resume metadata. Codex uses the open interactive rollout and waits for the exact turn's task_complete event. The helper checks that the original shell regains the same terminal before sending the resume command. If the agent exited but the shell did not resume it, use the printed ID with `codex resume <id>` or `claude --resume <id>` in the original tab and restore the original flags. For Codex, omit `--add-dir` paths already inside the saved workspace. Codex can reject these flags before resuming. If a thread already has an active writer, locate the existing session before retrying.
