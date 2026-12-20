---
name: restart
description: Restart this Claude Code or Codex CLI session in its cmux tab and resume the same conversation. Also use for restarting all Claude sessions, all Codex sessions, both, or applying an installed CLI update.
---

# Restart sessions in cmux on macOS

Run the bundled scripts from this skill's directory. They require Python 3.9+, cmux, and access to process metadata and the cmux socket. Claude also needs jq, Perl and the native ~/.local/bin/claude installation. If sandboxed, request the required access for the specific restart command.

## This session

Start with the command for the current runtime. Do not infer the target from tab focus.

- Codex CLI (CODEX_THREAD_ID) — `scripts/codex-restart --self`
- Claude Code — `scripts/claude-restart --self`

The script schedules the restart after this turn. Keep the printed log path for troubleshooting. If scheduling fails, report the reason. Never send /exit, guess a tab, or resume with --last.

### Codex tab check

With the shared app server, the server owns the conversation and can inherit a different tab’s cmux environment. The helper reads the visible text of cmux terminals running Codex to find a code for this turn. It never restarts the server.

1. If the helper prints `Tab check required`, nothing has been scheduled. Send the exact `Checking restart tab ….` sentence it supplies as a standalone **commentary** message. Use the printed code and period, without quotes or formatting.
2. Immediately repeat the same command with `--tab-check` added. Keep `--dry-run` during a preview. If a later command asks for another tab check, use the newly printed sentence.
3. After scheduling, if the helper prints `Reply exactly`, send only the supplied `Restart scheduled ….` sentence as the **final** answer. The worker checks that line on the same terminal after this turn ends. In other cases, give one short reply and end the turn.

Standalone Codex sessions, including `--no-daemon`, use the terminal process and its own open conversation. They need no code. Both modes preserve the original supported flags, including `--approve-for-me`.

## Multiple sessions

Preview the requested scope first. Show the targets and skipped sessions. Remove --dry-run to carry out the request. For both CLIs run the other CLI first and the current CLI last.

| Requested scope | Preview |
|---|---|
| Apply an installed Claude update | `scripts/claude-restart --dry-run` |
| All Claude sessions | `scripts/claude-restart --all-versions --dry-run` |
| All Codex sessions | `scripts/codex-restart --all --dry-run` |
| All sessions | Both all-session previews |

Claude supports --surface UUID. Only use Claude's --include-busy when the user explicitly accepts losing work in progress. Codex skips busy peers, ambiguous threads, unsupported launch arguments and terminals without a direct shell parent. A peer using the shared server has no tab check for this turn and is skipped if its thread cannot be verified. To restart that peer, run this skill in its own tab. Both defer the calling session until its turn ends. Unsubmitted drafts can be lost.

## Recovery

Claude reads ~/.claude/sessions and cmux resume metadata. Codex verifies the open thread and waits for the exact turn’s task_complete event. If the tab check disappears or matches multiple clients, the helper stops before closing the tab. The helper checks that the original shell regains the same terminal before sending the resume command. If the agent exited but the shell did not resume it, use the printed ID with `codex resume <id>` or `claude --resume <id>` in the original tab and restore the original flags. For Codex, omit `--add-dir` paths already inside the saved workspace. Codex can reject these flags before resuming. If a thread already has an active writer, locate the existing session before retrying.
