"""Krita Atelier plugin package.

Pure-Python modules (prompting, recipes, comfyui) import without Krita, so they can be
unit-tested with the system Python. The Krita docker is registered only when the
`krita` module is available (i.e. when loaded by Krita).
"""

__version__ = "1.0.0"

try:
    import krita  # noqa: F401
except ImportError:  # running outside Krita (tests, CLI)
    krita = None

if krita is not None:
    from .ui.docker import register

    register()
