"""Starting and stopping the managed ComfyUI server (no Krita): command, guards, wait, lifecycle."""
import shutil
import tempfile
import unittest
from pathlib import Path

from krita_atelier.comfyui import server


class FakeClient:
    def __init__(self, statuses, base_url="http://127.0.0.1:8188"):
        self.statuses, self.base_url, self.calls = list(statuses), base_url, 0

    def is_reachable(self):
        self.calls += 1
        return self.statuses[min(self.calls - 1, len(self.statuses) - 1)]


class FakeProcess:
    def __init__(self, returncode=None):
        self.returncode = returncode
        self.terminated = self.killed = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def kill(self):
        self.killed = True
        self.returncode = -9


class ManagedInstall(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / "venv" / "bin").mkdir(parents=True)
        (self.home / "venv" / "bin" / "python").write_text("")
        (self.home / "ComfyUI").mkdir()
        (self.home / "ComfyUI" / "main.py").write_text("")
        server._process = None
        self.addCleanup(setattr, server, "_process", None)

    def spawner(self, calls, process=None):
        def spawn(command, **kwargs):
            calls.append({"command": command, "cwd": kwargs.get("cwd"), "env": kwargs.get("env"),
                          "new_session": kwargs.get("start_new_session")})
            return process
        return spawn


class CommandTest(ManagedInstall):
    def test_the_managed_command_matches_ai_diffusion(self):
        command = server.command_for(FakeClient([]), home=self.home)
        self.assertEqual(command, [str(self.home / "venv/bin/python"), "-su", "main.py",
                                   "--port", "8188"])

    def test_a_custom_port_is_kept(self):
        command = server.command_for(FakeClient([], base_url="http://127.0.0.1:8190"), home=self.home)
        self.assertEqual(command[-1], "8190")

    def test_external_urls_or_missing_installs_are_not_started(self):
        self.assertIsNone(server.command_for(FakeClient([], base_url="http://example.com:8188"),
                                             home=self.home))
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(server.command_for(FakeClient([]), home=Path(empty)))

    def test_a_malformed_url_or_port_is_not_started(self):
        for url in ("http://127.0.0.1:not-a-port", "http://127.0.0.1:99999", "", "not a url"):
            self.assertIsNone(server.command_for(FakeClient([], base_url=url), home=self.home), url)

    def test_is_startable_matches_the_command(self):
        self.assertTrue(server.is_startable(FakeClient([]), home=self.home))
        self.assertFalse(server.is_startable(FakeClient([], base_url="http://10.0.0.5:8188"),
                                             home=self.home))


class EnsureTest(ManagedInstall):
    def test_a_reachable_server_is_not_started_twice(self):
        calls = []
        self.assertTrue(server.ensure_server(FakeClient([True]), spawn=self.spawner(calls),
                                             home=self.home, wait=0))
        self.assertEqual(calls, [])

    def test_a_down_server_is_started_and_waited_for(self):
        calls = []
        client = FakeClient([False, False, True])
        self.assertTrue(server.ensure_server(client, wait=2, spawn=self.spawner(calls),
                                             sleep=lambda seconds: None, home=self.home,
                                             log_path=self.home / "comfyui.log"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["command"][1:], ["-su", "main.py", "--port", "8188"])
        self.assertEqual(calls[0]["cwd"], str(self.home / "ComfyUI"))
        self.assertEqual(calls[0]["env"]["ONEDNN_MAX_CPU_ISA"], "AVX2")
        self.assertTrue(calls[0]["new_session"])
        self.assertTrue((self.home / "comfyui.log").exists())

    def test_a_server_that_never_answers_fails(self):
        calls = []
        self.assertFalse(server.ensure_server(FakeClient([False]), wait=0, spawn=self.spawner(calls),
                                              sleep=lambda seconds: None, home=self.home,
                                              log_path=self.home / "log"))
        self.assertEqual(len(calls), 1)

    def test_a_child_that_exits_fails_without_waiting_for_the_timeout(self):
        calls, slept = [], []
        dead = FakeProcess(returncode=1)
        self.assertFalse(server.ensure_server(FakeClient([False]), wait=600,
                                              spawn=self.spawner(calls, dead),
                                              sleep=slept.append, home=self.home,
                                              log_path=self.home / "log"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(slept, [])

    def test_a_start_already_in_flight_is_reused(self):
        calls = []
        live = FakeProcess()
        self.assertTrue(server.ensure_server(FakeClient([False, True]), wait=2,
                                             spawn=self.spawner(calls, live),
                                             sleep=lambda seconds: None, home=self.home,
                                             log_path=self.home / "log"))
        self.assertTrue(server.ensure_server(FakeClient([False, True]), wait=2,
                                             spawn=self.spawner(calls, live),
                                             sleep=lambda seconds: None, home=self.home,
                                             log_path=self.home / "log"))
        self.assertEqual(len(calls), 1)
        self.assertIs(server.process(), live)

    def test_an_external_url_is_never_started(self):
        calls = []
        self.assertFalse(server.ensure_server(FakeClient([False], base_url="http://example.com"),
                                              spawn=self.spawner(calls), home=self.home,
                                              log_path=self.home / "log"))
        self.assertEqual(calls, [])

    def test_an_oversized_log_is_rotated(self):
        log = self.home / "comfyui.log"
        log.write_bytes(b"x" * (server.LOG_MAX_BYTES + 1))
        server.ensure_server(FakeClient([False, True]), wait=2, spawn=self.spawner([], FakeProcess()),
                             sleep=lambda seconds: None, home=self.home, log_path=log)
        self.assertTrue(log.with_name("comfyui.log.1").exists())
        self.assertLess(log.stat().st_size, server.LOG_MAX_BYTES)


class StopTest(ManagedInstall):
    def test_the_started_server_is_terminated_once(self):
        live = FakeProcess()
        server.ensure_server(FakeClient([False, True]), wait=2, spawn=self.spawner([], live),
                             sleep=lambda seconds: None, home=self.home,
                             log_path=self.home / "log")
        self.assertTrue(server.stop_server(sleep=lambda seconds: None))
        self.assertTrue(live.terminated)
        self.assertIsNone(server.process())
        self.assertFalse(server.stop_server(sleep=lambda seconds: None))

    def test_a_server_this_plugin_did_not_start_is_left_alone(self):
        self.assertFalse(server.stop_server(sleep=lambda seconds: None))

    def test_an_already_dead_process_is_forgotten(self):
        server._process = FakeProcess(returncode=0)
        self.assertFalse(server.stop_server(sleep=lambda seconds: None))
        self.assertIsNone(server.process())

    def test_a_process_that_ignores_terminate_is_killed(self):
        class Stubborn(FakeProcess):
            def terminate(self):
                self.terminated = True  # keeps running until killed

        stubborn = Stubborn()
        server._process = stubborn
        self.assertTrue(server.stop_server(timeout=0, sleep=lambda seconds: None))
        self.assertTrue(stubborn.terminated)
        self.assertTrue(stubborn.killed)


if __name__ == "__main__":
    unittest.main()
