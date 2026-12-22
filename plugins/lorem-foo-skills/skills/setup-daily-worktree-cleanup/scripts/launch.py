#!/usr/bin/python3
"""Start the worktree cleanup session.

  launch.py [--dry-run]            start it in the configured mode (launchd runs this)
  launch.py --session [--dry-run]  run Claude in the current terminal (the cmux tab runs this)
"""
import argparse
import datetime as dt
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

DIR = Path(__file__).resolve().parent
CMUX = "/Applications/cmux.app/Contents/Resources/bin/cmux"


def log(text):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {text}", flush=True)


def claude_args(config, dry_run, background):
    kind = "background run" if background else "scheduled run in a cmux tab"
    prompt = f"Read {DIR}/cleanup.md and follow it. This is a {kind}{', dry-run' if dry_run else ''}."
    allowed = [
        f"Bash({DIR}/wt-cleanup:*)",
        f"Read(/{DIR}/**)",
        f"Edit(/{DIR}/runs/**)",
    ]
    if not background:
        allowed += ["Bash(cmux notify:*)", "Bash(cmux close-surface:*)"]
    native = Path.home() / ".local/bin/claude"
    claude = str(native) if native.exists() else shutil.which("claude") or "claude"
    return [claude, *(["-p"] if background else []), "--model", config["model"],
            "--permission-mode", "auto", "--allowedTools", *allowed, "--", prompt]


def cmux(*args):
    env = {**os.environ, "CMUX_QUIET": "1"}
    p = subprocess.run([CMUX, *args], capture_output=True, text=True, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"cmux {args[0]}: {(p.stderr or p.stdout).strip()}")
    return p.stdout


def find_workspace(title):
    for window in json.loads(cmux("--json", "tree", "--all"))["windows"]:
        for ws in window["workspaces"]:
            if ws["title"] == title:
                return ["--window", window["ref"], "--workspace", ws["ref"]]
    return None


def open_tab(config, dry_run):
    try:
        cmux("ping")
    except (OSError, RuntimeError) as e:
        log(f"skipped: cmux is not running or refused the connection ({e})")
        return 0
    title = config["workspace"]
    where = find_workspace(title)
    if not where:
        cmux("new-workspace", "--name", title, "--focus", "false")
        where = find_workspace(title)
        if not where:
            raise RuntimeError(f"could not create the cmux workspace '{title}'")
    out = json.loads(cmux("--json", "new-surface", *where, "--working-directory", str(Path.home()), "--focus", "false"))
    tab = [*where, "--surface", out.get("surface_ref") or out["ref"]]
    cmux("rename-tab", *tab, "Worktree cleanup")
    # The new shell needs a moment to start; text sent before its prompt appears can be lost.
    time.sleep(2)
    command = [str(DIR / "launch.py"), "--session", *(["--dry-run"] if dry_run else [])]
    cmux("send", *tab, shlex.join(command) + "\\n")
    log("started in " + " ".join(tab[1::2]))
    return 0


def notify(body):
    subprocess.run(["osascript", "-e", "on run argv", "-e",
                    'display notification (item 1 of argv) with title "Worktree cleanup"',
                    "-e", "end run", body], capture_output=True)


def run_background(config, dry_run):
    # launchd does not load the shell profile, so PATH and variables such as GITHUB_TOKEN are
    # missing. An interactive login shell reads the same files as a terminal.
    shell = os.environ.get("SHELL", "/bin/zsh")
    command = "exec " + shlex.join(claude_args(config, dry_run, background=True))
    # Set only when a Claude session starts this script; the new session must not see itself as nested.
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    log("started in the background")
    p = subprocess.run([shell, "-lic", command], cwd=Path.home(), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, env=env)
    print(p.stdout + p.stderr, flush=True)
    log(f"finished with exit code {p.returncode}")
    lines = [line for line in p.stdout.splitlines() if line.strip()]
    if p.returncode == 0 and lines:
        notify(lines[-1])
    else:
        notify(f"The run failed. See {DIR}/launchd.out")
    return p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    config = json.loads((DIR / "config.json").read_text())
    if args.session:
        os.chdir(Path.home())
        argv = claude_args(config, args.dry_run, background=False)
        os.execvp(argv[0], argv)
    start = open_tab if config["mode"] == "tab" else run_background
    try:
        return start(config, args.dry_run)
    except Exception as e:
        log(f"failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
