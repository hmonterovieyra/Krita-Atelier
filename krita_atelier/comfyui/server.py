"""Start and stop the local ComfyUI server that Krita AI Diffusion manages, without modifying it.

Krita AI Diffusion runs ComfyUI from its own virtualenv and terminates it when Krita unloads the
plugin, so after a restart nothing is listening on 127.0.0.1:8188 until its own Start button is
pressed. This module reproduces the same command (venv python, `-su main.py --port <port>`,
`ONEDNN_MAX_CPU_ISA=AVX2`) so the Atelier docker can bring the server back on demand.

Two rules keep this safe:

- only a loopback URL is started; an external or cloud server is never launched from here;
- only the process this module started is ever stopped, and it is stopped when Krita quits, so a
  restart does not leave an orphan holding the port that Krita AI Diffusion would take.
"""
import os
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

from .client import ComfyClient

SERVER_HOME = Path(os.environ.get("ATELIER_COMFY_HOME",
                                 Path.home() / ".local" / "share" / "krita" / "ai_diffusion" / "server"))
CACHE_DIR = Path(os.environ.get("ATELIER_CACHE", Path.home() / ".cache" / "krita-atelier"))
LOG_PATH = CACHE_DIR / "comfyui.log"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
DEFAULT_PORT = 8188
LOG_MAX_BYTES = 2 * 1024 * 1024

_lock = threading.Lock()
_process = None  # the Popen this module started; a server started elsewhere is never ours


def _home(home):
    return Path(home or SERVER_HOME)


def _parts(client):
    """The split base URL, or None when it cannot be parsed at all."""
    try:
        return urllib.parse.urlsplit(getattr(client, "base_url", "") or "")
    except (AttributeError, TypeError, ValueError):
        return None


def _local_port(client):
    """The port of a loopback URL, or None for anything this module must not start."""
    parts = _parts(client)
    if parts is None or parts.hostname not in LOCAL_HOSTS:
        return None
    try:
        port = parts.port or DEFAULT_PORT
    except ValueError:  # e.g. http://127.0.0.1:not-a-port
        return None
    return port if 0 < port < 65536 else None


def command_for(client, home=None):
    """The argv to start the managed server, or None for an external URL, a malformed port or an
    absent install."""
    home = _home(home)
    python = home / "venv" / "bin" / "python"
    comfy_dir = home / "ComfyUI"
    port = _local_port(client)
    if port is None:
        return None
    if not python.is_file() or not (comfy_dir / "main.py").is_file():
        return None
    return [str(python), "-su", "main.py", "--port", str(port)]


def is_startable(client=None, home=None):
    """True when this module can start the server for `client` (loopback URL, install present)."""
    return command_for(client or ComfyClient(), home=home) is not None


def process():
    """The server process this module started and has not stopped, or None."""
    return _process


def _alive(proc):
    return proc is not None and getattr(proc, "poll", None) is not None and proc.poll() is None


def _died(proc):
    return proc is not None and getattr(proc, "poll", None) is not None and proc.poll() is not None


def _rotate(log_path):
    """Keep the start log bounded: one previous file of at most LOG_MAX_BYTES."""
    try:
        if log_path.exists() and log_path.stat().st_size > LOG_MAX_BYTES:
            os.replace(log_path, log_path.with_name(log_path.name + ".1"))
    except OSError:  # an unreadable or replaced log never blocks the start
        pass


def _start(client, spawn=None, home=None, log_path=None):
    """Launch the managed command; False when it cannot be started. A start already in flight is
    reused (a second server on the same port would fail and leave the dock reporting a failure)."""
    global _process
    with _lock:
        if _alive(_process):
            return True
        command = command_for(client, home=home)
        if command is None:
            return False
        log_path = Path(log_path or LOG_PATH)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        _rotate(log_path)
        with open(log_path, "ab") as log:
            environment = dict(os.environ, ONEDNN_MAX_CPU_ISA="AVX2")
            _process = (spawn or subprocess.Popen)(
                command, cwd=str(_home(home) / "ComfyUI"), stdout=log,
                stderr=subprocess.STDOUT, env=environment, start_new_session=True)
        return True


def ensure_server(client=None, wait=120, spawn=None, sleep=time.sleep, home=None, log_path=None):
    """True once the server answers; starts it (managed install) when it is down.

    Returns False for an external URL, a missing install, a child that exits, or a server that
    never answers within `wait` seconds. A start that is already in flight is reused instead of
    spawning a second server."""
    client = client or ComfyClient()
    if client.is_reachable():
        return True
    if not is_startable(client, home=home):
        return False
    if not _start(client, spawn=spawn, home=home, log_path=log_path):
        return False
    started = _process
    deadline = time.monotonic() + max(0, wait)
    while True:
        if client.is_reachable():
            return True
        if _died(started):  # a start that failed is reported now, not after the whole timeout
            return False
        if time.monotonic() >= deadline:
            return False
        sleep(1)


def stop_server(timeout=10, sleep=time.sleep):
    """Terminate the server this module started; True when there was one running.

    A server started by Krita AI Diffusion, by the user or by a previous session is left alone."""
    global _process
    with _lock:
        started, _process = _process, None
    if not _alive(started):
        return False
    started.terminate()
    deadline = time.monotonic() + max(0, timeout)
    while started.poll() is None and time.monotonic() < deadline:
        sleep(0.1)
    if started.poll() is None:
        started.kill()
    return True
