---
name: setup-daily-worktree-cleanup
description: Set up, change or remove a daily job on this Mac that removes git worktrees that are no longer needed (PR merged or closed, review done, HEAD already on the default branch). The user chooses whether each run opens an interactive cmux tab or runs in the background. macOS only.
disable-model-invocation: true
---

# Set up the daily worktree cleanup

This skill installs the job. It does not clean anything itself. The job starts a Claude session every day that
follows `cleanup.md` and removes worktrees only through the installed `wt-cleanup` script, which never removes a
worktree that has uncommitted changes or that a process uses.

`S` below is this skill's directory.

## Steps

1. Run `S/scripts/setup.py status`. Stop and tell the user what to fix if `github_login` or `claude` is null.
   If `job` is set, the job exists already: say how it runs now, and use its values as the defaults below.
   A `job` with no `config` comes from an older setup. Installing replaces it under the same label.
2. Ask the user, in one AskUserQuestion call:
   - **How should it run?** Always ask this, even when the job exists.
     - Interactive cmux tab: opens a tab in a cmux workspace. The user can watch, answer and take over. The tab
       closes at the end. The day is skipped if cmux is not running.
     - Background: no window. Works without cmux. A macOS notification gives the result. Claude cannot ask
       anything, so unclear worktrees stay and go in the report.
     Offer only Background when `cmux_installed` is false.
   - **What time?** Default 09:30. If the Mac is asleep then, the job runs when it wakes. If it is off, that day
     is skipped.
   - **Which folders hold the repositories?** Default `~/repos` when `repos_dir_exists` is true. Repositories are
     found up to 3 levels down.
3. For a cmux tab, also settle:
   - The workspace title. Offer a few likely titles from `cmux_workspaces`. A title that does not exist is
     created at the first run.
   - `cmux_access_mode`. It must be `automation` or `allowAll`, because the job does not start from inside cmux.
     If it is something else, explain that `automation` lets any program of this macOS user control cmux, and
     change `automation.socketControlMode` in the file from `cmux settings path` only if the user agrees.
     Otherwise use Background.
4. Install. Replaced files are copied to `~/worktree-cleanup/backup/` first.
   ```sh
   S/scripts/setup.py install --mode tab --workspace "<title>" --time 09:30 --roots ~/repos
   S/scripts/setup.py install --mode background --time 09:30 --roots ~/repos
   ```
   `--model` is optional and defaults to `sonnet`.
5. Run `S/scripts/setup.py status` again. `job.loaded` must be true and `config` must match the answers.
6. Offer a dry run, which removes nothing and shows what the first real run would do:
   `~/worktree-cleanup/launch.py --dry-run`. With many worktrees it takes several minutes, so in background mode
   start it with `run_in_background`. Then show the user
   `~/worktree-cleanup/runs/<date>/report-dry-run.md`.

Finish with the mode, the time, where reports go (`~/worktree-cleanup/runs/<date>/report.md`), and how to run it
now (`~/worktree-cleanup/launch.py`).

## Change or remove

- Change the mode, time or folders: run this skill again.
- Remove: `S/scripts/setup.py uninstall`. It removes the launchd job and keeps the reports and scripts.
- A plugin update does not change the installed copy, because the job deletes files with nobody watching. Run
  this skill again to install the new version.

## When a run did not happen

Read `~/worktree-cleanup/launchd.out` and `launchd.err`. `skipped: cmux is not running` is normal in tab mode.
In background mode the file also holds Claude's output.
