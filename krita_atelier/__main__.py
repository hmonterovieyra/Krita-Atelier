"""`python -m krita_atelier doctor`: a support report that needs neither Krita nor PyQt5.

It answers the questions a support request starts with: which version, which settings file, is
ComfyUI reachable and can this installation start it, and is the local model ready.
"""
import argparse
import platform
import sys

from . import __version__, config
from .comfyui import server
from .comfyui.client import ComfyClient
from .prompting.llm import OllamaClient


def _line(label, value):
    return f"{label:<16} {value}"


def _safe(probe, fallback):
    """Run one probe; any failure becomes a readable value instead of a traceback."""
    try:
        return probe()
    except Exception:  # noqa: BLE001 - a support report must never fail on a probe
        return fallback


def report(settings=None, client=None, ollama=None, config_file=None):
    """The report lines, in order; every dependency is injectable for tests."""
    settings = settings or config.load(config_file)
    client = client or ComfyClient(base_url=settings.server_url)
    ollama = ollama or OllamaClient()
    config_file = config.path(config_file)
    install = server.SERVER_HOME
    installed = ((install / "venv" / "bin" / "python").is_file()
                 and (install / "ComfyUI" / "main.py").is_file())
    return [
        _line("version", __version__),
        _line("python", platform.python_version()),
        _line("settings", "%s (%s)" % (config_file,
                                       "present" if config_file.exists() else "defaults")),
        _line("comfyui url", settings.server_url),
        _line("comfyui", "reachable" if _safe(client.is_reachable, False) else "not reachable"),
        _line("comfyui install", "%s (%s)" % (install, "found" if installed else "missing")),
        _line("start server", "possible" if _safe(lambda: server.is_startable(client), False)
              else "not possible"),
        _line("start log", str(server.LOG_PATH)),
        _line("local model", _safe(lambda: "%s (%s)" % (ollama.status(), ollama.model), "unknown")),
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m krita_atelier",
        description="Krita Atelier command line: diagnostics that run without Krita.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("doctor", help="report versions, paths and whether each dependency answers")
    args = parser.parse_args(argv)
    if args.command != "doctor":
        parser.print_help()
        return 0
    print("\n".join(report()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
