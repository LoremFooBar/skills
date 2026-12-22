# Worktree cleanup

`~/worktree-cleanup/wt-cleanup` makes every decision that facts can settle.
Your job is to run it, decide the cases it marks CHECK, and report.

The prompt that sent you here says how this run was started:

- `scheduled run in a cmux tab`: the session has its own cmux tab.
- `background run`: no terminal and nobody to answer questions.
- `dry-run`: do not remove anything; report what you would do.

"The user" below is the GitHub account in `github_login` in `~/worktree-cleanup/config.json`.

## Rules that never change

- Never remove a worktree that has uncommitted or untracked changes. Never use `git worktree remove --force`,
  `git clean`, `git checkout -- .`, `git reset --hard`, or `rm -rf` on a worktree.
- Remove worktrees only with `~/worktree-cleanup/wt-cleanup apply` or `~/worktree-cleanup/wt-cleanup remove`.
  These commands check again that the worktree is clean, not in use, and unchanged since the plan.
- Never remove a main clone (the first entry of `git worktree list`).
- When you are not sure, keep the worktree and list it for the user.

## Steps

1. Run `~/worktree-cleanup/wt-cleanup plan`. It writes `~/worktree-cleanup/runs/<date>/plan.json` and prints
   every worktree with a verdict:
   - REMOVE: the PR is merged or closed, the user approved someone else's PR, HEAD is already on the default
     branch, or the directory is gone. Every commit at HEAD exists on GitHub.
   - KEEP: an open PR, a worktree that a running process uses, or a worktree with no PR and uncommitted changes.
   - CHECK: the script could not decide.
2. Read the REMOVE list. If an entry looks wrong, for example a worktree that lives inside another worktree you
   keep, change its `verdict` to `CHECK` in `plan.json` and say why.
   Then, unless this is a dry run, run `~/worktree-cleanup/wt-cleanup apply ~/worktree-cleanup/runs/<date>/plan.json`
   once. Its last line counts the results (removed, pruned, skipped, failed). Do not run `apply` again; every
   `skipped` or `failed` line already says why, and those entries go in the report.
3. Decide each CHECK entry. Use read-only `git` and `gh` commands in the worktree.
   - "HEAD has commits that are not on GitHub": list the local-only commits
     (`git log --oneline <PR head or default branch>..HEAD`) and find out if their changes are already on the
     default branch or in the PR (`git diff origin/main HEAD -- <files>`, `git show <commit>`). If nothing would
     be lost, remove the worktree. Otherwise keep it and name the commits that would be lost.
   - "no PR found" for a detached review or snapshot worktree: find the PR from the path or ticket ID
     (for example `gh pr list -R <repo> --search "ABC-1402" --state all`, or PR #426 for a path that ends in
     `pr426`). If that PR is merged, closed, or approved by the user, and HEAD is on GitHub, remove it.
   - "uncommitted change(s)": do not remove. Look at `git status` and `git diff --stat` and write one line about
     what the changes are, so the user can decide quickly.
   - To remove: `~/worktree-cleanup/wt-cleanup remove <path>`. Add `--delete-branch` only when every commit on the
     branch exists on GitHub.
   In a dry run, only write what you would do.
4. Take the counts in the report from the `apply` and `remove` output, not from the plan. Before you write it,
   check that each removed path no longer exists.
   Write `~/worktree-cleanup/runs/<date>/report.md` with three short sections: Removed (path, reason),
   Needs you (path, what is uncommitted or would be lost, the PR link), Kept (count only, by reason).
   In a dry run, name the file `report-dry-run.md` and the first section "Would remove".
5. Finish, depending on how the run was started:
   - Background run: end with one line and nothing after it, because that line becomes the macOS notification:
     `<removed> removed, <needs you> need you. Report: <report path>`
   - cmux tab: run `cmux notify --title "Worktree cleanup" --body "<the same line>"`, then
     `cmux close-surface --force` as the last step. It closes this tab and ends this session. Without `--force`
     cmux refuses, because this session is a running process. In a dry run, leave the tab open.
   - Started by the user in their own session: give the same line. Do not close the tab.
