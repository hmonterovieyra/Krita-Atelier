"""Minimal HTTP client for the ComfyUI API (stdlib only, so it runs inside Krita)."""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import websocket
from .workflows import ICLIGHT_FILES, KLEIN_FILES

DEFAULT_URL = "http://127.0.0.1:8188"


class ComfyError(RuntimeError):
    pass


OUT_OF_MEMORY = ("out of memory", "would exceed allowed memory")
INTERRUPTED = "ComfyUI job was interrupted"


def is_out_of_memory(message):
    """True when ComfyUI failed because the GPU (or RAM) ran out of memory."""
    text = (message or "").lower()
    return any(marker in text for marker in OUT_OF_MEMORY)


@dataclass
class NodeResults:
    outputs: dict  # output node id -> image dicts
    error: tuple = None  # (node id, message) when the run stopped at a failed node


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

    def _finished(self, prompt_id, timeout):
        """The history entry of a finished prompt; ComfyError when it does not finish in time."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            entry = self._json("GET", f"/history/{prompt_id}").get(prompt_id)
            if entry and entry.get("status", {}).get("status_str"):
                return entry
            time.sleep(self.poll_interval)
        raise ComfyError(f"ComfyUI job {prompt_id} did not finish within {timeout}s")

    @staticmethod
    def _errors(entry):
        return [m[1] for m in entry["status"].get("messages", []) if m[0] == "execution_error"]

    @staticmethod
    def _interrupted(entry):
        return any(m[0] == "execution_interrupted" for m in entry["status"].get("messages", []))

    def wait(self, prompt_id, timeout=600):
        entry = self._finished(prompt_id, timeout)
        status = entry["status"]
        if status["status_str"] != "success" and self._interrupted(entry):
            raise ComfyError(INTERRUPTED)  # Cancel here, or another program using the server
        if status["status_str"] != "success":
            errors = [error.get("exception_message", "") for error in self._errors(entry)]
            raise ComfyError("ComfyUI job failed: " + ("; ".join(errors) or status["status_str"]))
        return [img for out in entry.get("outputs", {}).values() for img in out.get("images", [])]

    def run_text(self, graph, key, timeout=600):
        """Queue a graph and return the texts its output nodes show under `key` (a node of
        Krita Atelier's own that returns {"ui": {key: [...]}}); ComfyError when it fails."""
        entry = self._finished(self.queue(graph), timeout)
        if entry["status"]["status_str"] != "success":
            errors = [error.get("exception_message", "") for error in self._errors(entry)]
            raise ComfyError("ComfyUI job failed: " + ("; ".join(errors)
                                                       or entry["status"]["status_str"]))
        return [text for out in entry.get("outputs", {}).values() for text in out.get(key, [])]

    def free(self):
        """Unload ComfyUI's cached models and free the GPU memory they hold."""
        self._json("POST", "/free", {"unload_models": True, "free_memory": True})

    def run_nodes(self, graph, timeout=600):
        """`_run_nodes`, run once more after freeing the GPU when it ran out of memory."""
        result = self._run_nodes(graph, timeout)
        if result.error is not None and is_out_of_memory(result.error[1]):
            self.free()
            result = self._run_nodes(graph, timeout)
        return result

    def _run_nodes(self, graph, timeout):
        """Run a graph and return its images per output node, without raising on an execution
        error: ComfyUI stops at the failed node, so `outputs` holds what finished before it and
        `error` is (node id, message). A graph with many independent outputs then loses only the
        failed one, and the caller decides whether that failure matters."""
        entry = self._finished(self.queue(graph), timeout)
        outputs = {node: out.get("images", []) for node, out in entry.get("outputs", {}).items()
                   if out.get("images")}
        error = None
        if entry["status"]["status_str"] != "success":
            first = (self._errors(entry) or [{}])[0]
            error = (str(first.get("node_id", "")), first.get("exception_message", "")
                     or (INTERRUPTED if self._interrupted(entry) else entry["status"]["status_str"]))
        return NodeResults(outputs, error)

    def run(self, graph, timeout=600, progress=None):
        """Queue a graph and wait for its images. `progress(value, maximum)` receives the sampler
        steps from ComfyUI's websocket (called on a listener thread); when the websocket cannot
        connect, the job still finishes by polling and `progress` is never called. When the GPU
        runs out of memory (often models another job left loaded), ComfyUI frees it and the
        graph runs once more."""
        try:
            return self._run(graph, timeout, progress)
        except ComfyError as exc:
            if not is_out_of_memory(str(exc)):
                raise
        self.free()
        return self._run(graph, timeout, progress)

    def _run(self, graph, timeout, progress):
        if progress is None:
            return self.wait(self.queue(graph), timeout)
        listener = _ProgressListener.start(self, progress)
        try:
            prompt_id = self.queue(graph)
            if listener is not None:
                listener.set_prompt_id(prompt_id)
            return self.wait(prompt_id, timeout)
        finally:
            if listener is not None:
                listener.stop()

    def interrupt(self):
        """Stop the job ComfyUI is running now; a waiting `run` then raises ComfyError."""
        self._json("POST", "/interrupt", {})

    def is_reachable(self):
        try:
            self._json("GET", "/system_stats")
        except (ComfyError, ValueError):
            return False
        return True

    def _choices(self, node, field):
        info = self._json("GET", f"/object_info/{node}")
        try:
            spec = info[node]["input"]["required"][field]
            if spec[0] == "COMBO":  # ComfyUI's new node schema: ["COMBO", {"options": [...]}]
                return list(spec[1]["options"])
            return list(spec[0])
        except (KeyError, IndexError, TypeError) as exc:
            raise ComfyError(f"ComfyUI did not list the {field} of {node}") from exc

    def checkpoints(self):
        """The checkpoint files the server can load, as CheckpointLoaderSimple lists them."""
        return self._choices("CheckpointLoaderSimple", "ckpt_name")

    def controlnets(self):
        """The ControlNet files the server can load, as ControlNetLoader lists them."""
        return self._choices("ControlNetLoader", "control_net_name")

    def face_swappers(self):
        """The face swap models ReActor lists, or [] when its node is not installed."""
        try:
            return self._choices("ReActorFaceSwap", "swap_model")
        except ComfyError:
            return []

    def upscalers(self):
        """The upscale model files the server can load, or [] when it cannot list them."""
        try:
            return self._choices("UpscaleModelLoader", "model_name")
        except ComfyError:
            return []

    def inpaint_models(self):
        """The fill models comfyui-inpaint-nodes can load (MAT, LaMa), or [] when it cannot list
        them."""
        try:
            return self._choices("INPAINT_LoadInpaintModel", "model_name")
        except ComfyError:
            return []

    def has_node(self, node):
        """True when ComfyUI knows `node` (an unknown node is answered with {}); False when it
        does not or cannot be reached."""
        try:
            return node in self._json("GET", f"/object_info/{node}")
        except (ComfyError, ValueError):
            return False

    def depth3_models(self):
        """The Depth Anything 3 files ComfyUI can load (models/geometry_estimation), or [] when
        it cannot list them (an older ComfyUI without the DA3 nodes)."""
        try:
            return self._choices("LoadDA3Model", "model_name")
        except ComfyError:
            return []

    def loras(self):
        """The LoRA files the server can load, or [] when it cannot list them."""
        try:
            return self._choices("LoraLoaderModelOnly", "lora_name")
        except ComfyError:
            return []

    def klein_missing(self):
        """The FLUX.2 Klein files (workflows.KLEIN_FILES) the server cannot load; [] when it can
        edit with Klein. A missing loader node (ComfyUI-GGUF not installed) counts as missing."""
        missing = []
        for node, (field, name) in KLEIN_FILES.items():
            try:
                listed = self._choices(node, field)
            except ComfyError:
                listed = []
            if name not in listed:
                missing.append(name)
        return missing

    def iclight_missing(self):
        """The IC-Light files (workflows.ICLIGHT_FILES) the server cannot load; [] when the Light
        Lab can relight with IC-Light. A missing node (ComfyUI-IC-Light not installed) counts as
        missing."""
        missing = []
        for node, field, name in ICLIGHT_FILES:
            try:
                listed = self._choices(node, field)
            except ComfyError:
                listed = []
            if name not in listed:
                missing.append(name)
        return missing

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


class _ProgressListener(threading.Thread):
    """Reads ComfyUI's websocket for one job and forwards its `progress` messages.

    The websocket is open before the prompt is queued, so progress of other clients can arrive
    while our prompt id is still unknown: those events are buffered and only the ones of our
    prompt are delivered once `set_prompt_id` is called."""

    MAX_PENDING = 64

    def __init__(self, sock, callback):
        super().__init__(daemon=True, name="atelier-comfy-progress")
        self._sock, self._callback = sock, callback
        self._lock = threading.Lock()
        self._prompt_id = None
        self._pending = []  # (prompt_id, value, maximum) seen before our id was known

    @classmethod
    def start(cls, client, callback):
        url = websocket.progress_url(client.base_url, client.client_id)
        try:
            sock = websocket.WebSocket.connect(url, timeout=min(5, client.request_timeout))
        except websocket.WebSocketError:
            return None
        listener = cls(sock, callback)
        threading.Thread.start(listener)
        return listener

    def set_prompt_id(self, prompt_id):
        """Our prompt id is known: deliver the buffered events of this prompt, drop the rest."""
        with self._lock:
            self._prompt_id = prompt_id
            pending, self._pending = self._pending, []
        for other, value, maximum in pending:
            if other == prompt_id:
                self._deliver(value, maximum)

    def _progress(self, data):
        prompt_id = data.get("prompt_id")
        value, maximum = int(data["value"]), int(data["max"])
        with self._lock:
            known = self._prompt_id
            if known is None:
                self._pending.append((prompt_id, value, maximum))
                del self._pending[:-self.MAX_PENDING]
                return
        if prompt_id is None or prompt_id == known:
            self._deliver(value, maximum)

    def _deliver(self, value, maximum):
        """One progress report; a callback that raises never breaks the job (a closed panel does)."""
        try:
            self._callback(value, maximum)
        except Exception:  # noqa: BLE001 - progress is best effort
            pass

    def run(self):
        while True:
            message = self._sock.recv()
            if message is None:
                return
            opcode, payload = message
            if opcode != websocket.OP_TEXT:
                continue  # binary frames are previews
            try:
                event = json.loads(payload)
                if event.get("type") != "progress":
                    continue
                self._progress(event.get("data") or {})
            except Exception:  # noqa: BLE001 - progress is best effort, never breaks the job
                continue

    def stop(self):
        self._sock.close()
        self.join(2)
