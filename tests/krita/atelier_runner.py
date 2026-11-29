"""Run one headless Krita test module ($ATELIER_MODULE) and record every uncaught exception.

Krita reports an exception raised inside a Qt slot (a clicked button) in a modal "Script error"
dialog and goes on: the test never sees it, and on a hidden display nobody closes the dialog, so
the run hangs. This runner replaces the hook: each exception is written to $ATELIER_ERRORS (the
test fails on any) and no dialog is shown.
"""
import importlib
import os
import sys
import traceback


def __main__(args):
    errors = []

    def record(kind, value, tb):
        errors.append("".join(traceback.format_exception(kind, value, tb)))

    sys.excepthook = record
    try:
        importlib.import_module(os.environ["ATELIER_MODULE"]).__main__(args)
    except Exception:  # noqa: BLE001 - the module itself failed: recorded like the others
        record(*sys.exc_info())
    finally:
        with open(os.environ["ATELIER_ERRORS"], "w") as f:
            f.write("\n".join(errors))
