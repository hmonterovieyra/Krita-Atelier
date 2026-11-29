"""User settings for the docker: the generation parameters and the ComfyUI address.

Pure Python (no Krita, no PyQt5), so the file can be read, validated and tested anywhere. It lives
in `$XDG_CONFIG_HOME/krita-atelier/settings.json` (default `~/.config`), is written atomically, and
every field is validated on load: a hand-edited file with a bad value falls back to the documented
default instead of failing a job.
"""
import json
import os
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path

from .comfyui.client import DEFAULT_URL
from .comfyui.workflows import SAMPLER_NAMES, SCHEDULER_NAMES
from .operations.jobs import OperationSettings

APP_DIR = "krita-atelier"
FILE_NAME = "settings.json"
STEPS_RANGE = (1, 150)
CFG_RANGE = (0.0, 30.0)
TIMEOUT_RANGE = (30, 3600)
_DEFAULTS = OperationSettings()


@dataclass(frozen=True)
class Settings:
    """Every generation parameter the operations share, plus the server address."""

    checkpoint: str = _DEFAULTS.checkpoint
    auto_model: bool = True  # choose the installed checkpoint by the requested style
    steps: int = _DEFAULTS.steps
    cfg: float = _DEFAULTS.cfg
    sampler_name: str = _DEFAULTS.sampler_name
    scheduler: str = _DEFAULTS.scheduler
    timeout: int = _DEFAULTS.timeout
    server_url: str = DEFAULT_URL
    save_recipes: bool = True  # a recipe next to the document after each job
    start_llm: bool = True  # start the local model (Ollama) when Krita opens and it is down

    def operation_settings(self):
        """The `jobs.OperationSettings` the operations take."""
        return OperationSettings(checkpoint=self.checkpoint, steps=self.steps, cfg=self.cfg,
                                 sampler_name=self.sampler_name, scheduler=self.scheduler,
                                 timeout=self.timeout, save_recipes=self.save_recipes)


def path(custom=None):
    """The settings file: `custom` when given, else `$XDG_CONFIG_HOME/krita-atelier/settings.json`."""
    if custom:
        return Path(custom)
    root = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(root) / APP_DIR / FILE_NAME


def valid_url(url):
    """True for an http(s) URL with a host and a usable port."""
    try:
        parts = urllib.parse.urlsplit((url or "").strip())
        parts.port
    except (AttributeError, TypeError, ValueError):
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def _number(value, low, high, cast):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = cast(value)
    return value if low <= value <= high else None


def validated(data):
    """The known, well-typed, in-range fields of `data`; the rest is dropped so its default holds."""
    if not isinstance(data, dict):
        return {}
    out = {}
    checkpoint = data.get("checkpoint")
    if isinstance(checkpoint, str) and checkpoint.strip():
        out["checkpoint"] = checkpoint.strip()
    for key in ("auto_model", "save_recipes", "start_llm"):
        if isinstance(data.get(key), bool):
            out[key] = data[key]
    for key, (low, high), cast in (("steps", STEPS_RANGE, int), ("cfg", CFG_RANGE, float),
                                   ("timeout", TIMEOUT_RANGE, int)):
        value = _number(data.get(key), low, high, cast)
        if value is not None:
            out[key] = value
    if data.get("sampler_name") in SAMPLER_NAMES:
        out["sampler_name"] = data["sampler_name"]
    if data.get("scheduler") in SCHEDULER_NAMES:
        out["scheduler"] = data["scheduler"]
    if isinstance(data.get("server_url"), str) and valid_url(data["server_url"]):
        out["server_url"] = data["server_url"].strip()
    return out


def load(custom=None):
    """The settings from the file; a missing, unreadable or malformed file means the defaults."""
    try:
        data = json.loads(path(custom).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    return Settings(**validated(data))


def save(settings, custom=None):
    """Write `settings` atomically (temporary file, then rename); returns the written path."""
    target = path(custom)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(asdict(settings), indent=2, sort_keys=True) + "\n",
                         encoding="utf-8")
    os.replace(temporary, target)
    return target
