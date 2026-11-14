"""Starting the managed ComfyUI server (no Krita): command, guards and the wait loop."""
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


class ManagedInstall:
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / "venv" / "bin").mkdir(parents=True)
        (self.home / "venv" / "bin" / "python").write_text("")
        (self.home / "ComfyUI").mkdir()
        (self.home / "ComfyUI" / "main.py").write_text("")


class CommandTest(ManagedInstall, unittest.TestCase):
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


class EnsureTest(ManagedInstall, unittest.TestCase):
    def spawn(self, calls):
        def spawn(command, **kwargs):
            calls.append({"command": command, "cwd": kwargs.get("cwd"), "env": kwargs.get("env"),
                          "new_session": kwargs.get("start_new_session")})
        return spawn

    def test_a_reachable_server_is_not_started_twice(self):
        calls = []
        self.assertTrue(server.ensure_server(FakeClient([True]), spawn=self.spawn(calls),
                                             home=self.home, wait=0))
        self.assertEqual(calls, [])

    def test_a_down_server_is_started_and_waited_for(self):
        calls = []
        client = FakeClient([False, False, True])
        self.assertTrue(server.ensure_server(client, wait=2, spawn=self.spawn(calls),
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
        self.assertFalse(server.ensure_server(FakeClient([False]), wait=0, spawn=self.spawn(calls),
                                              sleep=lambda seconds: None, home=self.home,
                                              log_path=self.home / "log"))
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
