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

Progress: the engine reports sampler steps from a worker or websocket thread; `ThreadedEngine`
hands them to the GUI thread through a queued signal (`_ProgressRelay`), so the callback that
updates widgets always runs on the GUI thread (during the local event loop).

Pure work an operation does between engine calls (refining a mask pixel by pixel, writing a
large PNG) goes the same way through `ThreadedEngine.offload`; Krita calls stay on the GUI
thread, which lets Krita handle its events now and then (operations._krita.breathe).

`start_async` runs a call in a worker thread without blocking and hands the outcome to a
callback on the GUI thread (used for the server reachability check).
"""
import threading

from PyQt5.QtCore import QEventLoop, QObject, Qt, QThread, pyqtSignal, pyqtSlot

from ..comfyui.client import ComfyError

_RUNNING = set()  # async calls alive; kept referenced so Qt never destroys a running QThread
_ABANDONED = set()  # calls still running after Krita quit, kept referenced until they end
WAIT_ON_EXIT_MS = 200  # a quit must not freeze Krita for the whole in-flight engine call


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


class _ProgressRelay(QObject):
    """Created on the GUI thread; `report` may be called from any thread, `callback` runs on
    the GUI thread. Pending reports are dropped if the relay is deleted first."""
    reported = pyqtSignal(int, int)

    def __init__(self, callback, active):
        super().__init__()
        self._callback, self._active = callback, active
        self.reported.connect(self._deliver, Qt.QueuedConnection)

    def report(self, value, maximum):
        self.reported.emit(int(value), int(maximum))

    @pyqtSlot(int, int)
    def _deliver(self, value, maximum):
        if self._active():
            self._callback(value, maximum)


def call_in_thread(fn, *args, **kwargs):
    """Run fn in a worker QThread; the caller's thread runs a local event loop until it ends.

    `QCoreApplication.quit()` (closing Krita) also ends that loop while fn still runs: rather than
    blocking the GUI thread until the engine call returns, the call is abandoned (its thread is
    kept referenced until it ends) and reported as interrupted."""
    thread = _Call(fn, args, kwargs)
    loop = QEventLoop()
    thread.finished.connect(loop.quit)
    thread.start()
    if not thread.isFinished():
        loop.exec_()
    if not thread.wait(WAIT_ON_EXIT_MS):
        _ABANDONED.add(thread)
        thread.finished.connect(lambda: _ABANDONED.discard(thread))
        raise ComfyError("job interrupted: Krita is closing")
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
        self._relays = []  # kept alive for the job, so queued progress reports are delivered

    def _call(self, fn, *args, **kwargs):
        if self.cancelled:
            raise ComfyError("job cancelled")
        result = self._runner(fn, *args, **kwargs)
        if self.cancelled:  # cancelled during the last call: its result must not reach the document
            raise ComfyError("job cancelled")
        return result

    def upload(self, path, name=None):
        return self._call(self._engine.upload, path, name)

    def run(self, graph, timeout=600, progress=None):
        """`progress(value, maximum)` is called on the GUI thread (never after cancel)."""
        if progress is None:
            return self._call(self._engine.run, graph, timeout=timeout)
        relay = _ProgressRelay(progress, lambda: not self.cancelled)
        self._relays.append(relay)
        return self._call(self._engine.run, graph, timeout=timeout, progress=relay.report)

    def download(self, image):
        return self._call(self._engine.download, image)

    def run_nodes(self, graph, timeout=600):
        return self._call(self._engine.run_nodes, graph, timeout=timeout)

    def upscalers(self):
        """The engine's installed upscale models (an HTTP call, off the GUI thread). Without it
        the operations saw none from the panel: Upscale never used RealPLKSR or 1xDeJPG."""
        return self._call(self._engine.upscalers)

    def loras(self):
        """The engine's installed LoRAs (Klein's object-remove LoRA), off the GUI thread."""
        return self._call(self._engine.loras)

    def inpaint_models(self):
        """The engine's installed fill models (LaMa for Clean up), off the GUI thread."""
        return self._call(self._engine.inpaint_models)

    def has_node(self, node):
        """Whether ComfyUI has `node` (BiRefNet's for Follow the photo), off the GUI thread."""
        return self._call(self._engine.has_node, node)

    def iclight_missing(self):
        """The IC-Light files the engine lacks (Light Lab), off the GUI thread."""
        return self._call(self._engine.iclight_missing)

    def depth3_models(self):
        """The engine's Depth Anything 3 files (Depth of field), off the GUI thread."""
        return self._call(self._engine.depth3_models)

    def run_text(self, graph, key, timeout=600):
        return self._call(self._engine.run_text, graph, key, timeout=timeout)

    def offload(self, fn, *args):
        """Run pure work (no Krita calls: pixels, QImage, PNG files) off the GUI thread like an
        engine call, so a long stretch of it never holds the window (operations._krita.off_gui)."""
        return self._call(fn, *args)

    def cancel(self):
        if self.cancelled:  # one interrupt per job: a second one could stop a later job
            return
        self.cancelled = True
        threading.Thread(target=self._interrupt, daemon=True).start()

    def close(self):
        """Drop the progress relays on the GUI thread once the job ended, so their QObjects are
        destroyed by their own thread and late queued reports are discarded."""
        self._relays.clear()

    def _interrupt(self):
        try:
            self._engine.interrupt()
        except Exception:  # noqa: BLE001 - nothing to interrupt or server gone: the job fails anyway
            pass
