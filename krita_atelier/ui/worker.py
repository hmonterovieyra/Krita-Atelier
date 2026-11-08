"""Keep Krita responsive while an operation waits on ComfyUI.

Design: Krita's Python API must only be called from the GUI thread, and every operation mixes
Krita calls (read the projection, add layers) with engine calls (upload, run: an HTTP wait of
10-90 s, download) in one function. So the operation itself runs on the GUI thread, and only
the engine calls move off it: `ThreadedEngine` runs each `upload`/`run`/`download` in a worker
`QThread` while the GUI thread spins a local `QEventLoop` until that thread finishes. Krita keeps
repainting and handling input meanwhile; the panel disables its action buttons so no second job
starts re-entrantly, and leaves Cancel enabled. `cancel()` marks the job cancelled (later engine
calls raise ComfyError without running) and interrupts ComfyUI from a short-lived Python thread,
so a slow or unreachable server never blocks the GUI. Note: ComfyUI's /interrupt stops whatever
job the server runs now, including one queued by another client.

`start_async` runs a call in a worker thread without blocking and hands the outcome to a
callback on the GUI thread (used for the server reachability check).
"""
import threading

from PyQt5.QtCore import QEventLoop, QObject, QThread, pyqtSlot

from ..comfyui.client import ComfyError

_RUNNING = set()  # async calls alive; kept referenced so Qt never destroys a running QThread


class _Call(QThread):
    def __init__(self, fn, args, kwargs):
        super().__init__()
        self._fn, self._args, self._kwargs = fn, args, kwargs
        self.result, self.error = None, None

    def run(self):
        try:
            self.result = self._fn(*self._args, **self._kwargs)
        except BaseException as exc:  # noqa: BLE001 - re-raised on the GUI thread
            self.error = exc


class _Relay(QObject):
    """Lives on the GUI thread, so the queued `finished` delivery runs the callback there."""

    def __init__(self, thread, callback):
        super().__init__()
        self._thread, self._callback = thread, callback

    @pyqtSlot()
    def deliver(self):
        self._thread.wait()
        _RUNNING.discard(self)
        self._callback(self._thread.result, self._thread.error)


def call_in_thread(fn, *args, **kwargs):
    """Run fn in a worker QThread; the caller's thread runs a local event loop until it ends."""
    thread = _Call(fn, args, kwargs)
    loop = QEventLoop()
    thread.finished.connect(loop.quit)
    thread.start()
    if not thread.isFinished():
        loop.exec_()
    thread.wait()
    if thread.error is not None:
        raise thread.error
    return thread.result


def start_async(fn, callback):
    """Run fn() in a worker QThread; callback(result, error) runs on the GUI thread afterwards."""
    thread = _Call(fn, (), {})
    relay = _Relay(thread, callback)
    _RUNNING.add(relay)
    thread.finished.connect(relay.deliver)
    thread.start()
    return thread


class ThreadedEngine:
    """Engine port wrapper for one job: each engine call runs off the GUI thread."""

    def __init__(self, engine, runner=call_in_thread):
        self._engine, self._runner = engine, runner
        self.cancelled = False

    def _call(self, fn, *args, **kwargs):
        if self.cancelled:
            raise ComfyError("job cancelled")
        return self._runner(fn, *args, **kwargs)

    def upload(self, path, name=None):
        return self._call(self._engine.upload, path, name)

    def run(self, graph, timeout=600):
        return self._call(self._engine.run, graph, timeout=timeout)

    def download(self, image):
        return self._call(self._engine.download, image)

    def cancel(self):
        self.cancelled = True
        threading.Thread(target=self._interrupt, daemon=True).start()

    def _interrupt(self):
        try:
            self._engine.interrupt()
        except Exception:  # noqa: BLE001 - nothing to interrupt or server gone: the job fails anyway
            pass
