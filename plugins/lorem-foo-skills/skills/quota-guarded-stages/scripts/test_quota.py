import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent


def window(minutes, used):
    return {"windowDurationMins": minutes, "usedPercent": used, "resetsAt": 1893456000}


class QuotaTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = {"HOME": directory.name, "PATH": f"{directory.name}:{os.environ['PATH']}",
                    "QUOTA_STATE_DIR": str(self.root / "state")}

    def invoke(self, script, *args, status=0, **env):
        result = subprocess.run([SCRIPTS / script, *args], cwd=self.root, env={**self.env, **env},
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout

    def fixture(self, data):
        path = self.root / "usage.json"
        path.write_text(json.dumps(data))
        self.env["QUOTA_USAGE_JSON"] = str(path)

    def stub(self, command, body):
        path = self.root / command
        path.write_text(body)
        path.chmod(0o755)

    def test_claude_default_and_scoped_limits(self):
        self.fixture({"five_hour": {"utilization": 90.2}, "seven_day": {"utilization": 45},
                      "limits": [{"kind": "weekly_scoped", "scope": {"model": {"display_name": "Fable"}},
                                  "percent": 85}]})
        self.assertIn("5h=90 7d=45 fable=85", self.invoke("usage-check.sh", status=3))
        self.invoke("usage-check.sh", QUOTA_PROVIDER="claude", QUOTA_MODEL="Opus", status=2)
        self.invoke("usage-check.sh", QUOTA_STOP_MODEL="86", QUOTA_PAUSE_5H="91")

    def test_codex_windows_by_duration(self):
        self.env["QUOTA_PROVIDER"] = "codex"
        self.fixture({"result": {"rateLimitsByLimitId": {
            "other": {"primary": window(300, 100)},
            "codex": {"primary": window(10080, 84), "secondary": window(300, 90)}}}})
        result = self.invoke("usage-check.sh", status=2)
        self.assertIn("5h=90 7d=84", result)
        self.assertIn("5h_resets_at=2030-01-01T00:00:00Z", result)
        self.invoke("usage-check.sh", status=3, QUOTA_STOP_7D="84")

    def test_missing_or_invalid_usage(self):
        self.fixture({})
        self.invoke("usage-check.sh", status=4)
        self.invoke("usage-check.sh", QUOTA_PROVIDER="typo", status=64)
        for limits in ({}, {"primary": window(15, 9)}, {"primary": window(300, None)},
                       {"limitId": "other", "primary": window(300, 1)}):
            with self.subTest(limits=limits):
                self.fixture({"rateLimits": limits})
                self.invoke("usage-check.sh", QUOTA_PROVIDER="codex", status=4)

    def test_pause_survives_intermediate_usage_and_unavailable_reading(self):
        self.fixture({"five_hour": {"utilization": 90}})
        self.stub("sleep", """#!/bin/sh
echo wait >> waits
case $(wc -l < waits | tr -d ' ') in
  1) echo '{}' ;;
  2) echo '{"five_hour":{"utilization":6}}' ;;
  *) echo '{"five_hour":{"utilization":5}}' ;;
esac > "$QUOTA_USAGE_JSON"
""")
        self.invoke("guard.sh", "touch", "ran")
        self.assertEqual((self.root / "waits").read_text().splitlines(), ["wait"] * 3)
        self.assertTrue((self.root / "ran").exists())

    def test_weekly_only_stop_is_persistent_and_provider_specific(self):
        queue = self.root / "work.queue"
        queue.write_text("echo done >> results\n")
        self.fixture({"rateLimits": {"primary": window(10080, 85), "secondary": None}})
        self.invoke("run-queue.sh", queue, QUOTA_PROVIDER="codex", QUOTA_CONTINUE_ON_FAIL="1", status=3)
        marker = self.root / "state/codex/STOP"
        self.assertIn("5h=- 7d=85", marker.read_text())
        self.fixture({"rateLimits": {"primary": window(10080, 0)}})
        self.invoke("run-queue.sh", queue, QUOTA_PROVIDER="codex", status=3)
        self.assertFalse((self.root / "results").exists())
        self.fixture({"five_hour": {"utilization": 0}, "seven_day": {"utilization": 25}})
        self.invoke("guard.sh", "true")
        marker.unlink()
        self.fixture({"rateLimits": {"primary": window(10080, 0)}})
        for _ in range(2):
            self.invoke("run-queue.sh", queue, QUOTA_PROVIDER="codex")
        self.assertEqual((self.root / "results").read_text(), "done\n")

    def test_codex_protocol_cache_and_expiry(self):
        self.env["QUOTA_PROVIDER"] = "codex"
        self.stub("codex", """#!/usr/bin/env python3
import json, sys
assert sys.argv[1:] == ["app-server"]
request = json.loads(input())
assert request["method"] == "initialize"
print(json.dumps({"id": request["id"], "result": {}}), flush=True)
assert json.loads(input())["method"] == "initialized"
request = json.loads(input())
assert request["method"] == "account/rateLimits/read"
print(json.dumps({"method": "notification"}))
limits = {"primary": {"windowDurationMins": 300, "usedPercent": 21}}
print(json.dumps({"id": request["id"], "result": {"rateLimits": limits}}), flush=True)
""")
        self.assertIn("5h=21 7d=-", self.invoke("usage-check.sh"))
        cache = self.root / "state/codex/usage.json"
        self.stub("codex", "#!/bin/sh\ntouch attempted\nexit 1\n")
        self.invoke("usage-check.sh")
        self.assertFalse((self.root / "attempted").exists())
        ts = cache.stat().st_mtime - 120
        os.utime(cache, (ts, ts))
        self.assertIn("5h=21", self.invoke("usage-check.sh"))
        self.assertTrue((self.root / "attempted").exists())
        self.invoke("usage-check.sh", QUOTA_STALE_MAX="100", status=4)


if __name__ == "__main__":
    unittest.main()
