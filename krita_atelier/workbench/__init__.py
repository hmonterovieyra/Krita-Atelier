"""Krita workbench adapter: edits made with Krita's own tools (layers, groups, blend modes,
inherit alpha, filter masks, transparency masks, Krita filters, save/export).

`geometry` and `options` are pure Python. `nodes` and `compose` need Krita and PyQt5 and are
imported explicitly by callers running inside Krita; this package imports neither at import time.
"""
