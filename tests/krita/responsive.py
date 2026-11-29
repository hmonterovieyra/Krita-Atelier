"""Headless check (run with scripts/krita-headless.sh): Krita keeps answering during long work.
Pure work goes to the job's worker thread (ThreadedEngine.offload); work that must stay on the
GUI thread lets Krita handle its pending events now and then (_krita.breathe)."""
import json
import os
import threading
import time
import traceback


def build():
    from PyQt5.QtCore import QTimer
    from krita_atelier.comfyui.client import ComfyError
    from krita_atelier.operations import _krita
    from krita_atelier.ui.worker import ThreadedEngine
    out = {}
    main = threading.get_ident()
    class Lister:  # what ComfyClient answers about the installed models
        def upscalers(self):
            return ["4xNomosWebPhoto_RealPLKSR.safetensors"]

        def loras(self):
            return ["flux-2-klein-4B-object-remove.safetensors"]
    listed = ThreadedEngine(Lister())
    out["listings"] = {"upscalers": listed.upscalers(), "loras": listed.loras(),
                       "off_gui": True}
    engine = ThreadedEngine(object())
    out["offload_thread"] = engine.offload(threading.get_ident) != main
    out["offload_args"] = engine.offload(lambda a, b: a + b, 2, 3)

    def boom():
        raise ValueError("bad pixels")
    try:
        engine.offload(boom)
        out["offload_error"] = None
    except ValueError as exc:
        out["offload_error"] = str(exc)
    out["off_gui_threaded"] = _krita.off_gui(engine, threading.get_ident) != main
    out["off_gui_plain"] = _krita.off_gui(object(), threading.get_ident) == main
    engine.cancel()
    try:
        engine.offload(lambda: 1)
        out["offload_cancelled"] = None
    except ComfyError as exc:
        out["offload_cancelled"] = str(exc)

    fired = []
    QTimer.singleShot(0, lambda: fired.append(1))
    _krita._BREATH[0] = 0.0
    _krita.breathe()  # a queued event is handled now
    out["breathe_handles"] = len(fired)
    QTimer.singleShot(0, lambda: fired.append(2))
    _krita.breathe()  # again at once: too soon, nothing is handled
    out["breathe_paced"] = len(fired)
    time.sleep(_krita.BREATH_S + 0.05)
    _krita.breathe()
    out["breathe_later"] = len(fired)
    return out


def __main__(args):
    try:
        result = {"ok": True, **build()}
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
