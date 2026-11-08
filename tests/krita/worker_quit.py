"""Headless check (run with scripts/krita-headless.sh): closing Krita while a job waits must not
block the GUI thread until the engine call returns. Writes the timings as JSON to $ATELIER_RESULT."""
import json
import os
import time
import traceback


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    res = {"ok": True}
    try:
        from PyQt5.QtCore import QCoreApplication, QTimer

        from krita_atelier.ui.worker import call_in_thread

        def slow_call():
            time.sleep(4.0)
            return 42

        QTimer.singleShot(100, QCoreApplication.quit)
        started = time.monotonic()
        try:
            res["result"] = call_in_thread(slow_call)
        except Exception as exc:  # noqa: BLE001 - the kind is the evidence
            res["error"] = type(exc).__name__
        res["elapsed_ms"] = int((time.monotonic() - started) * 1000)
    except Exception:
        res = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as fh:
        json.dump(res, fh)
