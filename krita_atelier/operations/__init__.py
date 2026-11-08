"""Use cases that run inside Krita on the active document: generate, remove_object,
expand_canvas, upscale and add_object. Each adds new named layers made with Krita's tools,
never modifies existing layers, and saves a recipe next to the document.

`plan` and `jobs` are pure Python. The use-case modules need Krita and PyQt5 and are imported
explicitly by callers running inside Krita; this package imports neither at import time.
"""
