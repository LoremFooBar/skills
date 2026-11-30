# session-prs

A Claude Code mod that adds a **Session PRs** pane beside the chat. The pane lists the GitHub pull requests that the current session created, opened or mentioned.

## Install

```
/plugin install session-prs --marketplace LoremFooBar/skills
```

Answer `y` to add the marketplace, then pick a scope. The pane shows in a session started after the install.

## How PRs are found

- `github.com/<owner>/<repo>/pull/<n>` links in your prompts and in Claude's answers (shown as "mentioned").
- The same links in the input or output of any tool call, `gh api repos/<o>/<r>/pulls/<n>`, and `gh pr <verb> <n> --repo <o>/<r>` (shown as "viewed").
- The link that `gh pr create` or a `create_pull_request` tool prints (shown as "created").

Each row shows `repo#number` as a link, the state (open, draft, merged, closed), how the PR was found, and the title on up to 2 lines. Open PRs come first. The state and title come from `gh pr view`, so the `gh` CLI must be installed and logged in. The mod checks them again every 5 minutes.

## Commands

- `/prs` opens the pane. The pane never opens by itself; the mod keeps collecting PRs while it is closed.
- `/prs close` or `/prs x` closes it.
- `/prs refresh` gets the state of every PR again now.
- `/prs clear` empties the list.

## Limits

- `gh pr view 123` without `--repo` is not detected.
- Short references such as `repo#123` with no link are ignored.
