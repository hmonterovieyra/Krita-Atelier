"""Minimal stdlib websocket client and ComfyUI progress over it, against a local fake server."""
import base64
import hashlib
import io
import json
import socketserver
import struct
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from krita_atelier.comfyui import websocket as ws
from krita_atelier.comfyui.client import ComfyClient

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def server_frame(opcode, payload):
    """Unmasked server frame (what ComfyUI sends)."""
    return ws.encode_frame(opcode, payload)


def read_client_frame(rfile):
    return ws.read_frame(lambda n: rfile.read(n))


def handshake(handler):
    """Answer the HTTP Upgrade like aiohttp does; returns the request headers."""
    key = handler.headers["Sec-WebSocket-Key"]
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    handler.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                         f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    handler.wfile.flush()
    return dict(handler.headers)


class Recorder:
    def __init__(self):
        self.headers, self.path, self.client_frames = None, None, []
        self.done, self.queued = threading.Event(), threading.Event()


class FakeComfyWs(BaseHTTPRequestHandler):
    """/ws streams status, a binary preview, a ping, progress (one with a 64-bit length) and
    executing frames, then closes; /prompt and /history answer like ComfyUI."""
    protocol_version = "HTTP/1.1"
    rec = None
    prompt_id = "p1"
    script = "full"
    wait_queue = False  # stream only after /prompt, like ComfyUI runs a job after queueing it
    early_progress = False  # stream progress of another prompt right after the upgrade
    queue_delay = 0.0  # answer /prompt slowly, so the early frames are read before the id is known

    def log_message(self, *args):
        pass

    def _json(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.rec.queued.set()
        if self.queue_delay:
            time.sleep(self.queue_delay)
        self._json({"prompt_id": self.prompt_id})

    def do_GET(self):
        if self.path.startswith("/history/"):
            if not self.rec.done.wait(5):
                return self._json({})
            return self._json({self.prompt_id: {"status": {"status_str": "success"},
                                                "outputs": {"9": {"images": [{"filename": "a.png"}]}}}})
        if not self.path.startswith("/ws"):
            return self._json({})
        rec = self.rec
        rec.path, rec.headers = self.path, handshake(self)
        out = self.wfile
        if self.early_progress:
            out.write(server_frame(ws.OP_TEXT, json.dumps(
                {"type": "progress", "data": {"value": 9, "max": 10, "prompt_id": "other"}}).encode()))
            out.flush()
        if self.wait_queue:
            rec.queued.wait(5)
        try:
            if self.script == "full":
                out.write(server_frame(ws.OP_TEXT, json.dumps(
                    {"type": "status", "data": {"status": {"exec_info": {"queue_remaining": 1}}}}).encode()))
                out.write(server_frame(ws.OP_BINARY, b"\x00\x00\x00\x01" + b"J" * 300))  # 16-bit length
                out.write(server_frame(ws.OP_PING, b"hi"))
                out.flush()
                rec.client_frames.append(read_client_frame(self.rfile))  # the pong
                out.write(server_frame(ws.OP_TEXT, json.dumps(
                    {"type": "executing", "data": {"node": "3", "prompt_id": self.prompt_id}}).encode()))
                out.write(server_frame(ws.OP_TEXT, json.dumps(
                    {"type": "progress", "data": {"value": 1, "max": 4, "prompt_id": "other"}}).encode()))
                for value in (1, 2):
                    out.write(server_frame(ws.OP_TEXT, json.dumps(
                        {"type": "progress", "data": {"value": value, "max": 4,
                                                      "prompt_id": self.prompt_id}}).encode()))
                big = json.dumps({"type": "progress", "data": {"value": 4, "max": 4, "prompt_id": self.prompt_id,
                                                               "pad": "x" * 70000}}).encode()
                out.write(server_frame(ws.OP_TEXT, big))  # 64-bit length
                out.write(server_frame(ws.OP_TEXT, json.dumps(
                    {"type": "executing", "data": {"node": None, "prompt_id": self.prompt_id}}).encode()))
            out.write(server_frame(ws.OP_CLOSE, struct.pack(">H", 1000)))
            out.flush()
            rec.client_frames.append(read_client_frame(self.rfile))  # the close reply
        except (OSError, ws.WebSocketError):
            pass
        finally:
            rec.done.set()
        self.close_connection = True


class FrameTest(unittest.TestCase):
    def roundtrip(self, payload, mask):
        data = ws.encode_frame(ws.OP_BINARY, payload, mask=mask)
        stream = io.BytesIO(data)
        return data, ws.read_frame(stream.read)

    def test_lengths_7_16_and_64_bit_roundtrip(self):
        for size, header in ((0, 2), (125, 2), (126, 4), (65535, 4), (65536, 10)):
            payload = bytes(range(256)) * (size // 256) + bytes(size % 256)
            data, (fin, opcode, back) = self.roundtrip(payload, None)
            self.assertEqual(len(data), header + size, size)
            self.assertEqual((fin, opcode, back), (True, ws.OP_BINARY, payload), size)

    def test_client_frames_are_masked(self):
        data, (_, _, back) = self.roundtrip(b"hello", b"\x01\x02\x03\x04")
        self.assertTrue(data[1] & 0x80)
        self.assertEqual(data[2:6], b"\x01\x02\x03\x04")
        self.assertNotEqual(data[6:], b"hello")
        self.assertEqual(back, b"hello")

    def test_truncated_frame_raises(self):
        with self.assertRaises(ws.WebSocketError):
            ws.read_frame(io.BytesIO(b"\x81\x05he").read)

    def test_accept_key_matches_rfc_example(self):
        self.assertEqual(ws.accept_key("dGhlIHNhbXBsZSBub25jZQ=="), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")

    def test_url_from_http_base(self):
        self.assertEqual(ws.progress_url("http://127.0.0.1:8188", "abc"), "ws://127.0.0.1:8188/ws?clientId=abc")
        self.assertEqual(ws.progress_url("https://h/x/", "c"), "wss://h/x/ws?clientId=c")


class ServerMixin:
    script = "full"
    wait_queue = False
    early_progress = False
    queue_delay = 0.0

    def setUp(self):
        self.rec = Recorder()
        handler = type("Handler", (FakeComfyWs,), {"rec": self.rec, "script": self.script,
                                                  "wait_queue": self.wait_queue,
                                                  "early_progress": self.early_progress,
                                                  "queue_delay": self.queue_delay})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"


class WebSocketClientTest(ServerMixin, unittest.TestCase):
    def test_handshake_messages_ping_and_close(self):
        sock = ws.WebSocket.connect(f"ws://127.0.0.1:{self.server.server_port}/ws?clientId=c1", timeout=5)
        messages = []
        while True:
            message = sock.recv()
            if message is None:
                break
            messages.append(message)
        sock.close()
        self.assertTrue(self.rec.done.wait(5))
        self.assertEqual(self.rec.path, "/ws?clientId=c1")
        headers = {k.lower(): v for k, v in self.rec.headers.items()}
        self.assertEqual(headers["upgrade"].lower(), "websocket")
        self.assertEqual(headers["sec-websocket-version"], "13")
        self.assertEqual(len(base64.b64decode(headers["sec-websocket-key"])), 16)
        kinds = [(op, json.loads(p)["type"] if op == ws.OP_TEXT else len(p)) for op, p in messages]
        self.assertEqual(kinds, [(ws.OP_TEXT, "status"), (ws.OP_BINARY, 304), (ws.OP_TEXT, "executing"),
                                 (ws.OP_TEXT, "progress"), (ws.OP_TEXT, "progress"), (ws.OP_TEXT, "progress"),
                                 (ws.OP_TEXT, "progress"), (ws.OP_TEXT, "executing")])
        pong, close = self.rec.client_frames
        self.assertEqual(pong[1:], (ws.OP_PONG, b"hi"))
        self.assertEqual(close[1], ws.OP_CLOSE)

    def test_connect_to_closed_port_raises(self):
        with socketserver.TCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler) as tmp:
            port = tmp.server_address[1]
        with self.assertRaises(ws.WebSocketError):
            ws.WebSocket.connect(f"ws://127.0.0.1:{port}/ws", timeout=2)

    def test_non_upgrade_answer_raises(self):
        with self.assertRaises(ws.WebSocketError):
            ws.WebSocket.connect(f"ws://127.0.0.1:{self.server.server_port}/plain", timeout=2)


class ComfyProgressTest(ServerMixin, unittest.TestCase):
    wait_queue = True

    def test_run_reports_progress_of_its_prompt_only(self):
        client = ComfyClient(self.base, poll_interval=0.01)
        seen = []
        images = client.run({"1": {}}, timeout=10, progress=lambda v, m: seen.append((v, m)))
        self.assertEqual(images, [{"filename": "a.png"}])
        self.assertEqual(self.rec.path, f"/ws?clientId={client.client_id}")
        self.assertEqual(seen, [(1, 4), (2, 4), (4, 4)])

    def test_run_without_progress_does_not_open_a_websocket(self):
        self.rec.done.set()
        client = ComfyClient(self.base, poll_interval=0.01)
        self.assertEqual(client.run({"1": {}}, timeout=10), [{"filename": "a.png"}])
        self.assertIsNone(self.rec.path)

    def test_progress_callback_errors_do_not_break_the_job(self):
        client = ComfyClient(self.base, poll_interval=0.01)
        self.assertEqual(client.run({"1": {}}, timeout=10, progress=lambda v, m: 1 / 0),
                         [{"filename": "a.png"}])


class ProgressReplayTest(unittest.TestCase):
    def test_a_raising_callback_never_escapes_the_buffered_replay(self):
        """The buffered events are replayed on the caller's thread; the callback may raise there."""
        from krita_atelier.comfyui.client import _ProgressListener
        listener = _ProgressListener(None, lambda value, maximum: 1 / 0)
        listener._pending = [("p1", 1, 4), ("other", 2, 4)]
        listener.set_prompt_id("p1")
        listener._progress({"prompt_id": "p1", "value": 3, "max": 4})


class ComfyProgressBeforeQueueTest(ServerMixin, unittest.TestCase):
    """Another client's progress can arrive between connecting and knowing our prompt id."""
    early_progress = True
    queue_delay = 0.3

    def test_progress_of_other_prompts_before_queueing_is_not_reported(self):
        client = ComfyClient(self.base, poll_interval=0.01)
        seen = []
        images = client.run({"1": {}}, timeout=10, progress=lambda v, m: seen.append((v, m)))
        self.assertEqual(images, [{"filename": "a.png"}])
        self.assertEqual(seen, [(1, 4), (2, 4), (4, 4)])


class ComfyProgressFallbackTest(unittest.TestCase):
    def test_unreachable_websocket_falls_back_to_polling(self):
        class NoWs(FakeComfyWs):
            rec = Recorder()

            def do_GET(self):
                if self.path.startswith("/ws"):
                    self.send_error(404)
                    return
                self.rec.done.set()
                super().do_GET()

        server = ThreadingHTTPServer(("127.0.0.1", 0), NoWs)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        seen = []
        client = ComfyClient(f"http://127.0.0.1:{server.server_port}", poll_interval=0.01)
        self.assertEqual(client.run({"1": {}}, timeout=10, progress=lambda v, m: seen.append((v, m))),
                         [{"filename": "a.png"}])
        self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()
