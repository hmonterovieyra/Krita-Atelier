"""The vision verdict and the self-verification loop, with a fake Ollama and fake attempts."""
import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from krita_atelier.operations.verified import run_verified
from krita_atelier.vision.verify import Verdict, VisionError, verify_result

PNG = b"\x89PNG\r\n\x1a\n" + b"result"


class Recorder:
    def __init__(self):
        self.bodies = []

    def last(self):
        return self.bodies[-1]


class FakeOllama(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    rec = None
    reply = "{}"

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rec.bodies.append(json.loads(self.rfile.read(length) or b"{}"))
        data = json.dumps({"message": {"role": "assistant", "content": self.reply}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class VerifyTest(unittest.TestCase):
    reply = json.dumps({"met": True, "confidence": 0.9, "reason": "there is a cat",
                        "fix": ""})

    def setUp(self):
        self.rec = Recorder()
        handler = type("Handler", (FakeOllama,), {"rec": self.rec, "reply": self.reply})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        from krita_atelier.prompting.llm import OllamaClient
        self.client = OllamaClient(f"http://127.0.0.1:{self.server.server_port}", timeout=5)

    def verdict(self, reply=None):
        if reply is not None:
            self.server.RequestHandlerClass.reply = reply
        return verify_result(PNG, "a cat on the table", client=self.client)

    def test_parses_a_met_verdict_and_sends_the_image_and_request(self):
        verdict = self.verdict()
        self.assertEqual(verdict, Verdict(met=True, confidence=0.9,
                                          reason="there is a cat", fix=""))
        body = self.rec.last()
        self.assertEqual(body["format"], "json")
        self.assertEqual(body["messages"][-1]["images"], [base64.b64encode(PNG).decode()])
        self.assertIn("a cat on the table", body["messages"][-1]["content"])

    def test_not_met_keeps_the_reason_and_fix(self):
        verdict = self.verdict(json.dumps({"met": False, "confidence": 0.2,
                                           "reason": "no cat", "fix": "use another seed"}))
        self.assertEqual((verdict.met, verdict.reason, verdict.fix), (False, "no cat", "use another seed"))

    def test_confidence_is_clamped_and_defaults(self):
        for value, expected in ((2, 1.0), (-1, 0.0), ("x", 0.5), (None, 0.5)):
            verdict = self.verdict(json.dumps({"met": True, "confidence": value}))
            self.assertEqual(verdict.confidence, expected, value)

    def test_string_booleans_are_accepted(self):
        self.assertTrue(self.verdict(json.dumps({"met": "true"})).met)
        self.assertFalse(self.verdict(json.dumps({"met": "false"})).met)

    def test_a_missing_flag_or_garbage_is_a_vision_error(self):
        for reply in (json.dumps({"confidence": 0.5}), "I see a cat", json.dumps({"met": "maybe"})):
            with self.assertRaises(VisionError, msg=reply):
                self.verdict(reply)

    def test_an_unreachable_model_is_a_vision_error(self):
        from krita_atelier.prompting.llm import OllamaClient
        with self.assertRaises(VisionError):
            verify_result(PNG, "a cat", client=OllamaClient("http://127.0.0.1:9", timeout=1))

    def test_an_empty_request_is_rejected(self):
        with self.assertRaises(ValueError):
            verify_result(PNG, "   ", client=self.client)


class RunVerifiedTest(unittest.TestCase):
    def setUp(self):
        self.calls = {"run": [], "verify": 0, "snapshots": 0}

    def verdict(self, met):
        return Verdict(met=met, confidence=0.8, reason="because", fix="")

    def test_a_met_first_attempt_stops_after_one(self):
        def run(index):
            self.calls["run"].append(index)
            return f"result-{index}"

        seen = []
        result = run_verified(run, lambda: PNG, "a cat", attempts=3,
                              verify=lambda image, request, client=None: self.verdict(True),
                              on_verdict=lambda index, verdict: seen.append(index))
        self.assertEqual((result.met, result.attempts, result.result), (True, 1, "result-0"))
        self.assertEqual(self.calls["run"], [0])
        self.assertEqual(seen, [0])

    def test_it_retries_until_a_verdict_met_the_request(self):
        verdicts = iter([self.verdict(False), self.verdict(True)])

        def run(index):
            self.calls["run"].append(index)
            return f"result-{index}"

        def snapshot():
            self.calls["snapshots"] += 1
            return PNG

        result = run_verified(run, snapshot, "a cat", attempts=2,
                              verify=lambda image, request, client=None: next(verdicts))
        self.assertEqual((result.met, result.attempts, result.result), (True, 2, "result-1"))
        self.assertEqual(self.calls["run"], [0, 1])
        self.assertEqual(self.calls["snapshots"], 2)
        self.assertEqual([v.met for v in result.verdicts], [False, True])

    def test_it_reports_every_verdict_when_nothing_met_the_request(self):
        result = run_verified(lambda index: index, lambda: PNG, "a ferret", attempts=2,
                              verify=lambda image, request, client=None: self.verdict(False))
        self.assertEqual((result.met, result.attempts, result.result), (False, 2, 1))
        self.assertEqual([v.met for v in result.verdicts], [False, False])
        self.assertEqual(result.verdict.reason, "because")

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            run_verified(lambda index: index, lambda: PNG, "a cat", attempts=0)
        with self.assertRaises(ValueError):
            run_verified(lambda index: index, lambda: PNG, "  ")


if __name__ == "__main__":
    unittest.main()
