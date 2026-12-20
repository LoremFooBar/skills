---
name: quota-guarded-stages
description: Run or resume a queue of expensive shell commands under Claude Code or Codex CLI plan limits. Use when a user wants to spread token-heavy work over time, pause at a usage threshold, or stop a batch before it uses up a weekly allowance.
---

# Quota-guarded stages

## Choose the plan

Set `QUOTA_PROVIDER` explicitly for the CLI **the stages use**. For example, use
`codex` for a queue of `codex exec` jobs even when Claude starts the queue.
If unspecified, use the current agent. Keep separate queue files for each plan.
The setting selects the quota check. It does not change what the commands run.

| Provider | Usage source | Default state directory |
| --- | --- | --- |
| `claude` (shell default) | Claude subscription usage via the macOS Keychain or `~/.claude/.credentials.json`. Requires curl. | `~/.claude/quota-guard` |
| `codex` | The signed-in Codex CLI's [app server](https://developers.openai.com/codex/app-server/) via `account/rateLimits/read`. Requires a ChatGPT sign-in. | `$CODEX_HOME/quota-guard` (normally `~/.codex/quota-guard`) |

Both need Bash, Python 3 and jq. Codex checks the `codex` plan's 300-minute
and 10,080-minute windows. Some plans report only one. A dash means the
window is absent. Other Codex limit IDs and credit balances are outside this
check. Claude also checks per-model weekly limits.

## Run the queue

1. Split the work into small stages that save results to disk. The guard only
   checks **between** stages. Leave enough room below the limit for one stage
   to finish. Put one trusted shell command per line in a queue file. Use
   distinct lines because identical commands share a completion record.
   Blank lines and lines starting with `#` are ignored.
2. Set `S` to the absolute path of the `scripts` directory beside this file.
   Run a preflight with the same provider, account, thresholds and permissions
   as the queue. Report the effective settings and resolve missing access or
   unsupported windows before launching. If sandboxed, request the access
   required by the actual command.
3. Run the queue from the stages' working directory. For example, for Codex
   with a user-requested 80% weekly stop, run these commands in the same shell.

   ```bash
   export QUOTA_PROVIDER=codex QUOTA_STOP_WEEKLY=80
   "$S/usage-check.sh"
   "$S/run-queue.sh" work.queue > work.launch.log 2>&1
   ```

4. Use a persistent terminal or a managed background process for long work.
   In a shell that keeps detached jobs alive, use
   `nohup "$S/run-queue.sh" work.queue > work.launch.log 2>&1 < /dev/null &`.
   Check that the runner started. Give the user the log and state paths.
   Use a completion notification or wait on the process when available.
5. Report the last logged usage, the current stage and whether it is running,
   paused, stopped or finished. Convert available UTC reset times to local time.
   Review outputs before dependent stages. The runner re-reads unfinished
   lines before selecting each stage. For work that needs a decision, queue
   only the stages up to that decision.

## Limits and recovery

| Variable | Default | Effect |
| --- | --- | --- |
| `QUOTA_PAUSE_5H` | 90 | Pause at or above this percentage. |
| `QUOTA_RESUME_5H` | 5 | Once paused, resume at or below this percentage. |
| `QUOTA_CHECK_INTERVAL` | 1800 | Seconds to wait while paused or usage is unknown. |
| `QUOTA_STOP_WEEKLY` | 85 | Stop at or above this percentage for any watched weekly window. |
| `QUOTA_STOP_7D`, `QUOTA_STOP_MODEL` | weekly stop | Override the plan and Claude per-model weekly stops separately. |
| `QUOTA_MODEL` | all | Filter Claude per-model windows by display name, e.g. `Fable`. The plan limit still applies. |
| `QUOTA_STATE_DIR` | above | Override the directory for `guard.log`, `STOP` and `usage.json`. With an override Codex uses its `codex/` subdirectory. |
| `QUOTA_CACHE_TTL` | 60 | Seconds to reuse a reading before fetching again. |
| `QUOTA_STALE_MAX` | 7200 | Maximum age in seconds of a cached reading after a failed fetch. |

- `usage-check.sh` returns 0 to proceed, 2 to pause, 3 to stop or 4 for unknown
  usage. For offline tests, set `QUOTA_USAGE_JSON` to a Claude usage response
  or a Codex rate limits result file. Never use fixtures for real work.
- `guard.sh <command...>` waits on 2 or 4 and runs the command once allowed.
  Check `guard.log` if usage stays unknown. Verify login, network access and
  the reported window durations. Cached readings can lag recent work.
- On a weekly stop, the guard writes `STOP` and exits 3. Report the window
  and reset time if available. Leave the marker in place until the user
  authorizes clearing it. Raising a threshold alone does not clear it.
- `run-queue.sh <queue-file>` stops on stage failure by default. Rerun the
  same queue to skip lines in `<queue-file>.done`. With
  `QUOTA_CONTINUE_ON_FAIL=1` failed stages also count as done.
