"""Minimal HTTP client for the ComfyUI API (stdlib only, so it runs inside Krita)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

DEFAULT_URL = "http://127.0.0.1:8188"


class ComfyError(RuntimeError):
    pass


class ComfyClient:
    def __init__(self, base_url=DEFAULT_URL, poll_interval=0.5, request_timeout=30):
        self.base_url = base_url.rstrip("/")
        self.poll_interval = poll_interval
        self.request_timeout = request_timeout
        self.client_id = uuid.uuid4().hex

    def _request(self, method, path, body=None, headers=None):
        req = urllib.request.Request(self.base_url + path, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=self.request_timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            try:
                detail = json.loads(detail)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                pass
            raise ComfyError(f"ComfyUI rejected {path}: {detail}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ComfyError(f"ComfyUI not reachable at {self.base_url}: {exc}") from exc

    def _json(self, method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if body else {}
        return json.loads(self._request(method, path, body, headers) or b"{}")

    def queue(self, graph):
        return self._json("POST", "/prompt", {"prompt": graph, "client_id": self.client_id})["prompt_id"]

    def wait(self, prompt_id, timeout=600):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            entry = self._json("GET", f"/history/{prompt_id}").get(prompt_id)
            if entry and entry.get("status", {}).get("status_str"):
                status = entry["status"]
                if status["status_str"] != "success":
                    errors = [m[1].get("exception_message", "") for m in status.get("messages", [])
                              if m[0] == "execution_error"]
                    raise ComfyError("ComfyUI job failed: " + ("; ".join(errors) or status["status_str"]))
                return [img for out in entry.get("outputs", {}).values() for img in out.get("images", [])]
            time.sleep(self.poll_interval)
        raise ComfyError(f"ComfyUI job {prompt_id} did not finish within {timeout}s")

    def run(self, graph, timeout=600):
        return self.wait(self.queue(graph), timeout)

    def interrupt(self):
        """Stop the job ComfyUI is running now; a waiting `run` then raises ComfyError."""
        self._json("POST", "/interrupt", {})

    def is_reachable(self):
        try:
            self._json("GET", "/system_stats")
        except (ComfyError, ValueError):
            return False
        return True

    def upload(self, path, name=None):
        name = name or Path(path).name
        boundary = uuid.uuid4().hex
        data = Path(path).read_bytes()
        body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n"
        ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
        reply = self._request("POST", "/upload/image", body,
                              {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        return json.loads(reply)["name"]

    def download(self, image):
        query = urllib.parse.urlencode({k: image.get(k, "") for k in ("filename", "subfolder", "type")})
        return self._request("GET", f"/view?{query}")
