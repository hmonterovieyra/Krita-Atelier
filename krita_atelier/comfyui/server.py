"""Start the local ComfyUI server that Krita AI Diffusion manages, without modifying it.

Krita AI Diffusion runs ComfyUI from its own virtualenv and terminates it when Krita unloads the
plugin, so after a restart nothing is listening on 127.0.0.1:8188 until its own Start button is
pressed. This module reproduces the same command (venv python, `-su main.py --port <port>`,
`ONEDNN_MAX_CPU_ISA=AVX2`) so the Atelier docker can bring the server back on demand.

The command is only built for a loopback URL: an external or cloud server is never started here.
"""
import os
import subprocess
import time
import urllib.parse
from pathlib import Path

from .client import ComfyClient

SERVER_HOME = Path(os.environ.get("ATELIER_COMFY_HOME",
                                 Path.home() / ".local" / "share" / "krita" / "ai_diffusion" / "server"))
CACHE_DIR = Path(os.environ.get("ATELIER_CACHE", Path.home() / ".cache" / "krita-atelier"))
LOG_PATH = CACHE_DIR / "comfyui.log"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def command_for(client, home=None):
    """The argv to start the managed server, or None for an external URL or an absent install."""
    home = Path(home or SERVER_HOME)
    python = home / "venv" / "bin" / "python"
    comfy_dir = home / "ComfyUI"
    parts = urllib.parse.urlsplit(client.base_url)
    if parts.hostname not in LOCAL_HOSTS:
        return None
    if not python.is_file() or not (comfy_dir / "main.py").is_file():
        return None
    port = parts.port or 8188
    return [str(python), "-su", "main.py", "--port", str(port)]


def ensure_server(client=None, wait=120, spawn=None, sleep=time.sleep, home=None, log_path=None):
    """True once the server answers; starts it (managed install) when it is down.

    Returns False for an external URL, a missing install, or a server that never comes up."""
    client = client or ComfyClient()
    if client.is_reachable():
        return True
    command = command_for(client, home=home)
    if command is None:
        return False
    log_path = Path(log_path or LOG_PATH)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "ab") as log:
        environment = dict(os.environ, ONEDNN_MAX_CPU_ISA="AVX2")
        (spawn or subprocess.Popen)(command, cwd=str((Path(home or SERVER_HOME) / "ComfyUI")),
                                    stdout=log, stderr=subprocess.STDOUT, env=environment,
                                    start_new_session=True)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if client.is_reachable():
            return True
        sleep(1)
    return client.is_reachable()
