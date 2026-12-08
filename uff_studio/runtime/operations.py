"""Bounded desktop operations; only Host schedules deployment work."""

from enum import Enum, auto

from PySide6.QtCore import QObject, Signal

from .task_controller import TaskController


class Operation(Enum):
    CHANGE_CONTEXT = auto()
    DEVICE = auto()
    PROJECT_WRITE = auto()
    QUERY = auto()
    COMPUTE = auto()


class OperationManager(QObject):
    changed = Signal()
    failed = Signal(object)

    def __init__(self, application, parent=None):
        super().__init__(parent)
        self.application = application
        self.work = TaskController(self)
        self.queries = TaskController(self)
        self.computations = TaskController(self)
        self.lanes = {
            Operation.CHANGE_CONTEXT: self.work,
            Operation.DEVICE: self.work,
            Operation.PROJECT_WRITE: self.work,
            Operation.QUERY: self.queries,
            Operation.COMPUTE: self.computations,
        }
        for lane in set(self.lanes.values()):
            lane.state_changed.connect(self.changed)
            lane.failed.connect(self.failed)

    def available(self, operation):
        return self.lanes[operation].active is None

    def submit(self, operation, call, completed, *, queueable=False, can_pause=False):
        captured = self.application.current
        return self.lanes[operation].submit(
            call, completed, queueable=queueable, can_pause=can_pause,
            current=lambda: self.application.current is captured,
        )

    @property
    def active(self):
        return any(lane.active is not None for lane in self.lanes.values())
