import json
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def read_limits():
    def timeout(*_):
        raise TimeoutError("Codex did not respond within 20 seconds")

    with subprocess.Popen(
        ["codex", "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as server:
        def send(**message):
            print(json.dumps(message), file=server.stdin, flush=True)
            if "id" in message:
                for line in server.stdout:
                    reply = json.loads(line)
                    if reply.get("id") == message["id"]:
                        if "error" in reply:
                            raise ValueError(f"{message['method']} failed. Check codex login status")
                        return reply["result"]
                raise ValueError("Codex exited without a response")

        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(20)
        try:
            send(id=1, method="initialize", params={
                "clientInfo": {"name": "quota_guarded_stages", "version": "1.0"}
            })
            send(method="initialized")
            return send(id=2, method="account/rateLimits/read")
        finally:
            signal.alarm(0)
            server.stdin.close()
            try:
                server.wait(timeout=1)
            except subprocess.TimeoutExpired:
                server.kill()


def normalize(result):
    buckets = result.get("rateLimitsByLimitId") or {}
    limits = buckets.get("codex") or result.get("rateLimits")
    if not limits or limits.get("limitId") not in (None, "codex"):
        raise ValueError("no Codex plan limits")

    usage = {}
    # A weekly-only plan can put its weekly window in primary.
    for slot in ("primary", "secondary"):
        window = limits.get(slot)
        if window is None:
            continue
        name = {300: "five_hour", 10080: "seven_day"}.get(window.get("windowDurationMins"))
        if not name or name in usage:
            raise ValueError("unsupported or duplicate Codex quota window")
        percent = window["usedPercent"]
        if type(percent) is not int or percent < 0:
            raise ValueError("invalid Codex usage percentage")
        usage[name] = {"utilization": percent}
        reset = window.get("resetsAt")
        if reset is not None:
            usage[name]["resets_at"] = datetime.fromtimestamp(reset, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not usage:
        raise ValueError("no Codex quota windows")
    return usage


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            data = json.loads(Path(sys.argv[1]).read_text())
            data = data.get("result", data)
        else:
            data = read_limits()
        print(json.dumps(normalize(data)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
        sys.exit(f"usage-check: {error}")
