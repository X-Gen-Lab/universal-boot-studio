"""Run desktop operations in submission order and deliver results on the Qt thread."""

from collections import deque
from dataclasses import dataclass
from threading import Event
from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal, Slot


@dataclass
class Request:
    call: Callable
    completed: Callable
    can_pause: bool


class Worker(QThread):
    result = Signal(object)
    failed = Signal(object)
    event = Signal(str, object)

    def __init__(self, request, parent):
        super().__init__(parent)
        self.request = request

    def run(self):
        try:
            value = self.request.call(self.event.emit)
        except Exception as exc:
            self.failed.emit(exc)
        else:
            self.result.emit(value)


class TaskController(QObject):
    state_changed = Signal()
    event = Signal(str, object)
    failed = Signal(object)
    completed = Signal()
    idle = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active = None
        self.waiting = deque()
        self.pause = Event()

    def submit(self, call, completed, *, queueable=False, can_pause=False):
        """Only work independent of device state may wait behind another operation."""
        if self.active is not None and not queueable:
            return False
        self.waiting.append(Request(call, completed, can_pause))
        if self.active is None:
            self._start_next()
        else:
            self.state_changed.emit()
        return True

    def _start_next(self):
        self.pause.clear()
        worker = Worker(self.waiting.popleft(), self)
        self.active = worker
        worker.event.connect(self.event)
        worker.failed.connect(self.failed)
        worker.result.connect(self._deliver)
        worker.finished.connect(self._finished)
        self.state_changed.emit()
        worker.start()

    @Slot(object)
    def _deliver(self, value):
        try:
            self.active.request.completed(value)
        except Exception as exc:
            self.failed.emit(exc)
        else:
            self.completed.emit()

    @Slot()
    def _finished(self):
        self.active.deleteLater()
        self.active = None
        if self.waiting:
            self._start_next()
        else:
            self.state_changed.emit()
            self.idle.emit()
