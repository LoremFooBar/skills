import json
import os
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
                with patch.dict(codex["perform"].__globals__, restart=lambda *a, **kw: self.assertTrue(a[-1]())):
                    codex["wait_for_turn"](42, session, "a")
                for kind in ["task_started", "user_message", "turn_aborted", "task_complete"]:
                    path.write_text(event("task_complete", "a") + event(kind, "b"))
                    with self.assertRaises(ValueError):
                        codex["wait_for_turn"](42, session, "a")

    def test_caller(self):
        def proc(pid):
            return {11: (8, 11, 0, "??", "python"), 8: (1, 8, 0, "??", "codex"),
                    22: (7, 22, 22, "ttys01", "codex")}[pid]
        with patch.dict(codex["caller"].__globals__, process=proc,
                        launch=lambda pid: (["codex", "app-server"], {})):
            with patch("os.getppid", return_value=11):
                self.assertEqual(codex["caller"](), (None, 8))
            with patch("os.getppid", return_value=22):
                self.assertEqual(codex["caller"](), (22, None))

    def test_daemon_rollouts(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            sessions = home / "sessions"
            sessions.mkdir()
            thread = str(uuid4())
            files = []
            for tid in (str(uuid4()), thread):
                path = sessions / f"rollout-date-{tid}.jsonl"
                path.write_text(json.dumps({"payload": {"id": tid, "originator": "codex-tui"}}) + "\n")
                files.append("n" + str(path))
            with patch.dict(codex["rollout"].__globals__, output=lambda *a: "\n".join(files)):
                self.assertEqual(codex["rollout"](8, home, thread), (path, thread, None))
                with self.assertRaises(ValueError):
                    codex["rollout"](8, home, str(uuid4()))
                path.write_text(json.dumps({"payload": {"id": str(uuid4()), "originator": "codex-tui"}}))
                with self.assertRaises(ValueError):
                    codex["rollout"](8, home, thread)

    def test_ambiguous_or_stale_marker(self):
        turn = str(uuid4())
        line = "• Checking restart tab " + codex["tab_code"](turn) + "."
        screen = {"first": line, "other": ""}
        with patch.dict(codex["visible_client"].__globals__,
                        clients=lambda: [(42, "a"), (43, "b")],
                        terminals=lambda: [("w", "first", "a"), ("w", "other", "b")],
                        output=lambda *args: screen[args[-1]]):
            self.assertEqual(codex["visible_client"](turn), (42, "first"))
            with self.assertRaises(ValueError):
                codex["visible_client"](str(uuid4()))
            with self.assertRaises(ValueError):
                codex["visible_client"](turn, True)
            screen["other"] = line
            with self.assertRaises(ValueError):
                codex["visible_client"](turn)

    def test_daemon_lifecycle(self):
        thread, turn, tab = str(uuid4()), str(uuid4()), str(uuid4())
        code = codex["tab_code"](turn)
        screen = {tab: "• Checking restart tab " + code + ".", "old": ""}
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            path = home / "sessions" / ("rollout-" + thread + ".jsonl")
            path.parent.mkdir()
            def event(kind):
                return json.dumps(dict(type="event_msg", payload=dict(type=kind, turn_id=turn))) + "\n"
            path.write_text(json.dumps({"payload": {"id": thread, "originator": "codex-tui"}}) +
                            "\n" + event("task_started"))
            def launch(pid):
                if pid == 8:
                    return ["codex", "app-server"], {"CMUX_SURFACE_ID": "old", "CODEX_HOME": str(home)}
                return ["codex", "resume", "--approve-for-me", str(uuid4())], {"CODEX_HOME": str(home)}
            def output(*args):
                if args[0] == "lsof":
                    self.assertIn("8", args)
                    return "n" + str(path)
                return screen[args[-1]]
            def restart(pid, surface, command, ready, **kwargs):
                self.assertEqual((pid, surface), (42, tab))
                self.assertEqual(shlex.split(command)[-3:], ["resume", "--approve-for-me", thread])
                self.assertTrue(ready())
            with patch.dict(os.environ, CODEX_THREAD_ID=thread), patch("time.sleep"), \
                    patch("shutil.which", return_value="/bin/codex"), \
                    patch.dict(codex["inspect"].__globals__, launch=launch, output=output,
                               process=lambda pid: (1, 8, 0, "??", "codex"),
                               clients=lambda: [(42, "a"), (43, "b")],
                               terminals=lambda: [("w", tab, "a"), ("w", "old", "b")],
                               target=lambda *a, **kw: None, restart=restart):
                session = codex["inspect"](42, 8, turn)
                with path.open("a") as f:
                    f.write(event("task_complete"))
                screen[tab] = "• Restart scheduled " + code + "."
                codex["wait_for_turn"](42, session, turn, 8)
                screen["old"], screen[tab] = screen[tab], ""
                with self.assertRaisesRegex(ValueError, "client changed"):
                    codex["wait_for_turn"](42, session, turn, 8)

    def test_missing_surface_env_requires_exact_tty(self):
        tab = str(uuid4())
        def proc(pid):
            return (7, 42, 42, "tty", "codex") if pid == 42 else (1, 7, 42, "tty", "zsh")
        with patch.object(cmux, "process", side_effect=proc), \
                patch.object(cmux, "launch", return_value=([], {})), \
                patch.object(cmux, "terminals", return_value=[("w", tab, "tty")]) as terminals:
            self.assertEqual(cmux.target(42, tab, by_tty=True), (7, "tty"))
            with self.assertRaises(ValueError):
                cmux.target(42, tab)
            for tty in ("other", ""):
                terminals.return_value = [("w", tab, tty)]
                with self.assertRaises(ValueError):
                    cmux.target(42, tab, by_tty=True)

    def test_standalone_without_tab_env(self):
        thread, tab = str(uuid4()), str(uuid4())
        with patch("shutil.which", return_value="/bin/codex"), \
                patch.dict(codex["inspect"].__globals__,
                           launch=lambda pid: (["codex", "--no-daemon", "--approve-for-me"], {}),
                           process=lambda pid: (7, 42, 42, "tty", "codex"),
                           terminals=lambda: [("workspace", tab, "tty")],
                           rollout=lambda *a: (Path("/session"), thread, None),
                           target=lambda *a, **kw: None):
            surface, _, tid, command = codex["inspect"](42)
            self.assertEqual((surface, tid), (tab, thread))
            self.assertEqual(shlex.split(command), ["/bin/codex", "resume", "--no-daemon",
                                                   "--approve-for-me", thread])

    def test_wrong_tab(self):
        with patch.object(cmux, "process", side_effect=[
            (7, 42, 42, "tty", "codex"), (1, 7, 42, "tty", "zsh")
        ]), patch.object(cmux, "launch", return_value=([], {"CMUX_SURFACE_ID": str(uuid4())})):
            with self.assertRaisesRegex(ValueError, "different tab"):
                cmux.target(42, str(uuid4()))

    def test_terminal(self):
        with patch.object(cmux, "target", return_value=(7, "tty")), patch.object(cmux, "output") as send, \
                patch.object(cmux, "check_surface", return_value="ws"), patch.object(cmux, "process") as process, \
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
            self.assertEqual(send.call_args_list[0].args, ("cmux", "send", "--workspace", "ws", "--surface", "tab", "resume"))
            self.assertEqual(send.call_args_list[1].args[-1], "enter")


if __name__ == "__main__":
    unittest.main()
