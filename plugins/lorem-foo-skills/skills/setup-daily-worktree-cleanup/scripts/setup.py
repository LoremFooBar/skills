#!/usr/bin/python3
"""Install the daily worktree cleanup job (macOS launchd).

  setup.py status      show what is installed and what this machine supports, as JSON
  setup.py install --mode tab|background --time HH:MM --roots DIR... [--workspace TITLE] [--model NAME]
  setup.py uninstall   remove the launchd job; reports and scripts stay
"""
import argparse
import datetime as dt
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
DIR = Path.home() / "worktree-cleanup"
AGENTS = Path.home() / "Library/LaunchAgents"
LABEL = "com.loremfoobar.worktree-cleanup"
CMUX = "/Applications/cmux.app/Contents/Resources/bin/cmux"
FILES = {"wt-cleanup": "scripts/wt-cleanup", "launch.py": "scripts/launch.py", "cleanup.md": "cleanup.md"}
DOMAIN = f"gui/{os.getuid()}"


def output(*args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def find_job():
    """The launchd job that runs a script from DIR, whatever its label, so a second job is never added."""
    for path in sorted(AGENTS.glob("*.plist")):
        try:
            job = plistlib.loads(path.read_bytes())
        except Exception:
            continue
        if any(str(a).startswith(f"{DIR}/") for a in job.get("ProgramArguments", [])):
            return path, job
    return None, None


def cmux_access_mode():
    out = output(CMUX, "capabilities")
    return json.loads(out).get("access_mode") if out else None


def read_config():
    path = DIR / "config.json"
    return json.loads(path.read_text()) if path.exists() else None


def cmd_status(_args):
    path, job = find_job()
    tree = output(CMUX, "--json", "tree", "--all")
    print(json.dumps({
        "config": read_config(),
        "job": job and {"plist": str(path), "label": job["Label"], "time": job.get("StartCalendarInterval"),
                        "runs": job["ProgramArguments"],
                        "loaded": output("launchctl", "print", f"{DOMAIN}/{job['Label']}") is not None},
        "github_login": output("gh", "api", "user", "--jq", ".login"),
        "claude": shutil.which("claude"),
        "cmux_installed": Path(CMUX).exists(),
        "cmux_access_mode": cmux_access_mode(),
        "cmux_workspaces": [ws["title"] for w in json.loads(tree)["windows"] for ws in w["workspaces"]] if tree else [],
        "repos_dir_exists": (Path.home() / "repos").is_dir(),
    }, indent=2))


def back_up(paths):
    folder = DIR / "backup" / f"{dt.datetime.now():%Y-%m-%d-%H%M%S}"
    for path in paths:
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, folder / path.name)
        print(f"backed up {path} to {folder}")


def load(path, label):
    subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{label}"], capture_output=True)
    # bootout returns before launchd has finished removing the job, and bootstrap fails until it has.
    for _ in range(10):
        p = subprocess.run(["launchctl", "bootstrap", DOMAIN, str(path)], capture_output=True, text=True)
        if p.returncode == 0:
            return
        time.sleep(0.5)
    sys.exit(f"launchctl bootstrap failed: {p.stderr.strip()}")


def cmd_install(args):
    at = dt.datetime.strptime(args.time, "%H:%M")
    roots = [Path(r).expanduser().resolve() for r in args.roots]
    missing = [str(r) for r in roots if not r.is_dir()]
    if missing:
        sys.exit(f"not a directory: {', '.join(missing)}")
    login = output("gh", "api", "user", "--jq", ".login")
    if not login:
        sys.exit("gh is missing or not logged in; run `gh auth login` first")
    if args.mode == "tab":
        if not args.workspace:
            sys.exit("--mode tab needs --workspace")
        access = cmux_access_mode()
        # In these modes cmux refuses a launchd job, which is not a child of a cmux tab and has no password.
        if access is None or access in ("off", "cmuxOnly", "password"):
            sys.exit(f"cmux does not accept commands from a launchd job (access mode: {access}); "
                     "set automation.socketControlMode to \"automation\" or use --mode background")

    config = {"mode": args.mode, "workspace": args.workspace, "roots": [str(r) for r in roots],
              "github_login": login, "model": args.model}
    old_plist, old_job = find_job()
    label = old_job["Label"] if old_job else LABEL
    plist = old_plist or AGENTS / f"{LABEL}.plist"
    job = plistlib.dumps({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", str(DIR / "launch.py")],
        "StartCalendarInterval": {"Hour": at.hour, "Minute": at.minute},
        "StandardOutPath": str(DIR / "launchd.out"),
        "StandardErrorPath": str(DIR / "launchd.err"),
    })
    new = {DIR / name: (SKILL / source).read_bytes() for name, source in FILES.items()}
    new[DIR / "config.json"] = (json.dumps(config, indent=2) + "\n").encode()
    new[plist] = job

    back_up([p for p, data in new.items() if p.exists() and p.read_bytes() != data])
    DIR.mkdir(exist_ok=True)
    AGENTS.mkdir(parents=True, exist_ok=True)
    for path, data in new.items():
        path.write_bytes(data)
    for name in ("wt-cleanup", "launch.py"):
        (DIR / name).chmod(0o755)
    load(plist, label)
    print(f"installed: {label} runs every day at {args.time}, mode {args.mode}")


def cmd_uninstall(_args):
    path, job = find_job()
    if not job:
        sys.exit("no worktree cleanup job is installed")
    subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{job['Label']}"], capture_output=True)
    path.unlink()
    print(f"removed {path}. Reports and scripts are still in {DIR}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    i = sub.add_parser("install")
    i.add_argument("--mode", required=True, choices=["tab", "background"])
    i.add_argument("--time", required=True)
    i.add_argument("--roots", required=True, nargs="+")
    i.add_argument("--workspace")
    i.add_argument("--model", default="sonnet")
    sub.add_parser("uninstall")
    args = ap.parse_args()
    {"status": cmd_status, "install": cmd_install, "uninstall": cmd_uninstall}[args.cmd](args)


if __name__ == "__main__":
    main()
