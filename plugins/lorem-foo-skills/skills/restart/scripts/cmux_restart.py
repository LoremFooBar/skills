"""Terminal checks shared by the macOS cmux restart commands."""
import ctypes
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import time
from uuid import UUID


def output(*args):
    return subprocess.check_output(args, text=True, timeout=10).strip()


def process(pid):
    row = output("ps", "-p", str(pid), "-o", "ppid=,pgid=,tpgid=,tty=,comm=")
    parent, group, foreground, tty, exe = row.split(None, 4)
    return int(parent), int(group), int(foreground), tty, Path(exe).name.lstrip("-")


def launch(pid):
    # KERN_PROCARGS2 retains argument boundaries that ps flattens.
    libc = ctypes.CDLL(None, use_errno=True)
    mib = (ctypes.c_int * 3)(1, 49, pid)
    buf = ctypes.create_string_buffer(1024 * 1024)
    size = ctypes.c_size_t(len(buf))
    if libc.sysctl(mib, 3, buf, ctypes.byref(size), None, 0):
        raise OSError(ctypes.get_errno(), "Cannot read launch arguments")
    data = buf.raw[:size.value]
    count = struct.unpack_from("i", data)[0]
    fields = data[4:].split(b"\0", 1)[1].lstrip(b"\0").split(b"\0")
    env = {}
    for field in fields[count:]:
        key, _, value = field.partition(b"=")
        if key in (b"CMUX_SURFACE_ID", b"CODEX_HOME"):
            env[key.decode()] = os.fsdecode(value)
    return [os.fsdecode(a) for a in fields[:count]], env


def terminals():
    tree = json.loads(output("cmux", "tree", "--all", "--json", "--id-format", "both"))
    for window in tree["windows"]:
        for workspace in window["workspaces"]:
            for pane in workspace["panes"]:
                for tab in pane["surfaces"]:
                    yield workspace["id"], tab["id"], Path(tab.get("tty") or "").name


def check_surface(surface, tty, *, require_tty=False):
    for workspace, tab, current in terminals():
        if tab.lower() == surface.lower():
            if (require_tty or current) and current != tty:
                raise ValueError("cmux tty changed")
            return workspace
    raise ValueError("cmux tab disappeared")


def target(pid, surface, *, by_tty=False):
    UUID(surface)
    parent, group, fg, tty, exe = process(pid)
    if by_tty and exe != "codex":
        raise ValueError("Not a Codex terminal client")
    if tty == "??" or group != fg or group != pid:
        raise ValueError("Agent is not the foreground job")
    shell = process(parent)
    if shell[4] not in ("zsh", "bash", "fish") or shell[3] != tty:
        raise ValueError("No direct parent shell on the same terminal")
    bound = launch(pid)[1].get("CMUX_SURFACE_ID")
    if (bound or not by_tty) and (bound or "").lower() != surface.lower():
        raise ValueError("Process belongs to a different tab")
    check_surface(surface, tty, require_tty=by_tty)
    return parent, tty


def restart(pid, surface, command, ready, *, by_tty=False):
    if any(ord(c) < 32 or ord(c) == 127 for c in command):
        raise ValueError("Unsafe terminal input")
    parent, tty = target(pid, surface, by_tty=by_tty)
    if not ready():
        raise ValueError("Session changed or became busy")
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        time.sleep(.25)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
    else:
        raise TimeoutError("Agent still running")
    time.sleep(.5)
    workspace = check_surface(surface, tty, require_tty=by_tty)
    _, group, fg, current, shell = process(parent)
    if (group, fg, current) != (parent, parent, tty) or shell not in ("zsh", "bash", "fish"):
        raise ValueError("Original shell did not regain the terminal")
    dest = ["--workspace", workspace, "--surface", surface]
    output("cmux", "send", *dest, command)
    output("cmux", "send-key", *dest, "enter")


if __name__ == "__main__":
    pid, surface, session, busy, command = sys.argv[1:]

    def claude_ready():
        path = Path.home() / ".claude/sessions" / (pid + ".json")
        info = json.loads(path.read_text())
        return (info["sessionId"] == session and info["kind"] == "interactive"
                and (busy == "1" or info["status"] == "idle"))

    restart(int(pid), surface, command, claude_ready)
