"""A read-only index of tasks whose original transaction needs attention."""
from operator import itemgetter
from uff_host.deployment.models import TaskState
from ..widgets import Table


class RecoveryCenter(Table):
    def __init__(self, text, focus):
        super().__init__(["target", "state", "task_label", "transaction", "committed", "hold", "task_condition"], text)
        self.focus = focus
        self.activated.connect(self.open_task)

    def display(self, frame):
        rows = []
        if frame:
            for task in frame.plan.tasks:
                state = frame.states.get(task.id)
                if state not in {TaskState.RECOVERING, TaskState.BLOCKED, TaskState.BLOCKED_SAFETY,
                                 TaskState.FAILED, TaskState.WAITING_DEVICE, TaskState.PAUSED}:
                    continue
                last = frame.observations.get(task.job_id, {})
                rows.append(dict(id=task.id, target=task.job_id or "—", task_label=task.id, state=state,
                                 transaction=last.get("transaction", "—"), committed=last.get("committed", "—"),
                                 hold=frame.fleet or "—", task_condition=frame.notes.get(task.id, "—")))
        self.sync(rows, itemgetter("id"))

    def open_task(self, *_):
        row = self.chosen()
        if row:
            self.focus(row["id"])
