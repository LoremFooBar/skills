import json
from pathlib import Path
import runpy
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.dont_write_bytecode = True
codex = runpy.run_path(str(Path(__file__).with_name("codex-restart")))
import cmux_restart as cmux


class RestartTests(unittest.TestCase):
    def test_flags(self):
        thread = str(uuid4())
        flags = ["--approve-for-me", "--add-dir", "/tmp/a user's repo", "-c", "key=true"]
        with patch("shutil.which", return_value="/bin/codex"):
            result = codex["resume_args"](["/bin/codex", "resume", "--last", *flags], thread)
        self.assertEqual(shlex.split(shlex.join(result)), ["/bin/codex", "resume", *flags, thread])

    def test_resume_workspace(self):
        with tempfile.TemporaryDirectory() as folder, patch("shutil.which", return_value="/bin/codex"):
            home = Path(folder).resolve() / "home"
            home.mkdir()
            (home / "external").symlink_to(home.parent)
            thread = str(uuid4())
            flags = ["--approve-for-me", "-c", "sandbox_workspace_write.network_access=true"]
            dirs = ["--add-dir", str(home / "repos"), f"--add-dir={home}/.config/agent-setup"]
            argv = ["codex", "resume", *flags, *dirs, str(uuid4())]
            expected = ["/bin/codex", "resume", *flags, thread]
            self.assertEqual(codex["resume_args"](argv, thread, home), expected)
            for path in (home / "external", home.parent / "home-other", Path("relative")):
                extra = ["--add-dir", str(path)]
                self.assertEqual(codex["resume_args"](argv + extra, thread, home),
                                 [*expected[:-1], *extra, thread])

    def test_switched_thread(self):
        original, current = str(uuid4()), str(uuid4())
        with patch("shutil.which", return_value="/bin/codex"):
            result = codex["resume_args"](["codex", "resume", "--approve-for-me", original], current)
        self.assertEqual(result, ["/bin/codex", "resume", "--approve-for-me", current])

    def test_uuid_prompt(self):
        thread = str(uuid4())
        for args in ([], ["resume", "--last"], ["resume", str(uuid4())]):
            with self.subTest(args=args), patch("shutil.which", return_value="/bin/codex"):
                with self.assertRaisesRegex(ValueError, "Unsupported launch"):
                    codex["resume_args"](["codex", *args, thread], thread)

    def test_no_prompt_replay(self):
        with self.assertRaises(ValueError):
            codex["resume_args"](["codex", "do it again"], str(uuid4()))

    def test_rollouts(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            sessions = home / "sessions"
            sessions.mkdir()
            paths = []
            for source in ["user", "guardian_review", "user"]:
                path = sessions / f"rollout-{uuid4()}.jsonl"
                paths.append("n" + str(path))
                meta = dict(id=str(uuid4()), thread_source=source, originator="codex-tui")
                path.write_text(json.dumps(dict(payload=meta)) + "\n")
            with patch.dict(codex["rollout"].__globals__, output=lambda *a: "\n".join(paths[:2])):
                self.assertEqual(codex["rollout"](42, home)[0], Path(paths[0][1:]))
            with patch.dict(codex["rollout"].__globals__, output=lambda *a: "\n".join(paths)):
                with self.assertRaises(ValueError):
                    codex["rollout"](42, home)

    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events"
            session = ("tab", path, "thread", "cmd")
            def event(kind, turn):
                return json.dumps(dict(type="event_msg", payload=dict(type=kind, turn_id=turn))) + "\n"
            path.write_text(event("task_complete", "a") + "{}\n" * 30000)
            with patch("time.sleep"), patch.dict(codex["wait_for_turn"].__globals__, inspect=lambda pid: session):
                with patch.dict(codex["perform"].__globals__, restart=lambda *a: self.assertTrue(a[-1]())):
                    codex["wait_for_turn"](42, session, "a")
                for kind in ["task_started", "user_message", "turn_aborted", "task_complete"]:
                    path.write_text(event("task_complete", "a") + event(kind, "b"))
                    with self.assertRaises(ValueError):
                        codex["wait_for_turn"](42, session, "a")

    def test_wrong_tab(self):
        with patch.object(cmux, "process", side_effect=[
            (7, 42, 42, "tty", "codex"), (1, 7, 42, "tty", "zsh")
        ]), patch.object(cmux, "launch", return_value=([], {"CMUX_SURFACE_ID": str(uuid4())})):
            with self.assertRaisesRegex(ValueError, "different tab"):
                cmux.target(42, str(uuid4()))

    def test_terminal(self):
        with patch.object(cmux, "target", return_value=(7, "tty")), patch.object(cmux, "output") as send, \
                patch.object(cmux, "check_surface"), patch.object(cmux, "process") as process, \
                patch("time.sleep"), patch("os.kill") as kill:
            with self.assertRaises(ValueError):
                cmux.restart(42, "tab", "resume", lambda: False)
            kill.assert_not_called()
            kill.side_effect = [None, ProcessLookupError, None, ProcessLookupError]
            process.return_value = (1, 7, 99, "tty", "zsh")
            with self.assertRaises(ValueError):
                cmux.restart(42, "tab", "resume", lambda: True)
            send.assert_not_called()
            process.return_value = (1, 7, 7, "tty", "zsh")
            cmux.restart(42, "tab", "resume", lambda: True)
            self.assertEqual(send.call_args_list[0].args, ("cmux", "send", "--surface", "tab", "resume"))
            self.assertEqual(send.call_args_list[1].args[-1], "enter")


if __name__ == "__main__":
    unittest.main()
