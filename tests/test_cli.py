"""`python -m krita_atelier doctor`: the support report, with every dependency faked."""
import io
import unittest
from contextlib import redirect_stdout

import krita_atelier
from krita_atelier import __main__ as cli
from krita_atelier import config


class FakeClient:
    def __init__(self, reachable=True):
        self.base_url, self.reachable = "http://127.0.0.1:8188", reachable

    def is_reachable(self):
        return self.reachable


class FakeOllama:
    model = "gemma3:4b"

    def __init__(self, status="ready"):
        self._status = status

    def status(self):
        return self._status


class ReportTest(unittest.TestCase):
    def lines(self, **kwargs):
        kwargs.setdefault("settings", config.Settings())
        kwargs.setdefault("client", FakeClient())
        kwargs.setdefault("ollama", FakeOllama())
        return "\n".join(cli.report(**kwargs))

    def test_the_report_names_the_version_and_the_settings_file(self):
        text = self.lines()
        self.assertIn(krita_atelier.__version__, text)
        self.assertIn(str(config.path()), text)
        self.assertIn("python", text)

    def test_the_server_state_comes_from_the_client(self):
        self.assertIn("reachable", self.lines())
        text = self.lines(client=FakeClient(reachable=False))
        self.assertIn("not reachable", text)

    def test_the_configured_url_is_reported(self):
        settings = config.Settings(server_url="https://gpu.example.com:8188")
        self.assertIn("https://gpu.example.com:8188", self.lines(settings=settings))

    def test_the_local_model_states_are_readable(self):
        for status, expected in (("ready", "ready (gemma3:4b)"), ("missing", "missing (gemma3:4b)"),
                                 ("down", "down (gemma3:4b)")):
            self.assertIn(expected, self.lines(ollama=FakeOllama(status)))

    def test_a_failing_probe_never_raises(self):
        class Broken:
            model = "gemma3:4b"

            def status(self):
                raise RuntimeError("boom")

            def is_reachable(self):
                raise RuntimeError("boom")

        text = self.lines(client=Broken(), ollama=Broken())
        self.assertIn("unknown", text)
        self.assertIn("not reachable", text)

    def test_the_command_prints_the_report(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(["doctor"]), 0)
        self.assertIn(krita_atelier.__version__, output.getvalue())

    def test_without_a_command_it_prints_the_help(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main([]), 0)
        self.assertIn("doctor", output.getvalue())


if __name__ == "__main__":
    unittest.main()
