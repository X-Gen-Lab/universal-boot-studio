"""Replay Host events into a consistent, project-scoped desktop projection."""

from dataclasses import dataclass, field

from uff_host.deployment.models import RunState, TaskState


class ProjectionGap(ValueError):
    def __init__(self):
        super().__init__("DEPLOYMENT_EVENT_GAP")


@dataclass
class RunProjection:
    """One full snapshot plus an incremental event cursor for one run."""
    plan: object
    run_id: str
    cursor: int = 0
    progress: dict = field(default_factory=dict)
    waits: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)
    attempts: set = field(default_factory=set)
    intervals: dict = field(default_factory=dict)
    received: dict = field(default_factory=dict)
    observations: dict = field(default_factory=dict)
    confirmed: set = field(default_factory=set)
    last_attempt: dict = field(default_factory=dict)

    def apply(self, events):
        pending = []
        cursor = self.cursor
        for event in events:
            if event.run_id != self.run_id or event.sequence <= cursor:
                continue
            if event.sequence != cursor + 1:
                raise ProjectionGap()
            cursor = event.sequence
            pending.append(event)
        for event in pending:
            self._event(event)
        self.cursor = cursor

    def _event(self, event):
        data = event.payload
        if event.kind == "device_progress" and event.job_id and data["total"]:
            self.progress[event.job_id] = (data["committed"], data["total"])
            self.received[event.job_id] = data["received"]
        elif event.kind == "device_observation" and event.job_id:
            self.observations[event.job_id] = data
            if data.get("phase") == "READY" and data.get("total") and any(
                    spec.id == event.job_id and spec.manifest_digest == data.get("manifest_digest")
                    for spec in self.plan.jobs):
                self.progress[event.job_id] = (data["committed"], data["total"])
                self.received[event.job_id] = data["received"]
        elif event.kind == "device_verified" and event.job_id:
            self.confirmed.add(event.job_id)
        elif event.kind == "resource_wait":
            self.waits[event.task_id] = data["blockers"]
        elif event.kind == "task_state":
            self.notes[event.task_id] = data["reason"]
            if data["to"] != TaskState.WAITING_RESOURCE:
                self.waits.pop(event.task_id, None)
            if event.attempt_id:
                self.attempts.add(event.task_id)
                self.last_attempt[event.task_id] = event.attempt_id
                _, begin, _ = self.intervals.get(event.attempt_id, (event.task_id, event.recorded_ms, None))
                self.intervals[event.attempt_id] = (
                    event.task_id, begin, None if data["to"] == TaskState.RUNNING else event.recorded_ms
                )

    def frame(self, store):
        state = store.snapshot(self.plan.project_id, self.run_id, after=self.cursor)
        try:
            if state.cursor < self.cursor:
                raise ProjectionGap()
            self.apply(state.events)
            if self.cursor != state.cursor:
                raise ProjectionGap()
        except ProjectionGap:
            state = store.snapshot(self.plan.project_id, self.run_id)
            recovery = type(self)(self.plan, self.run_id)
            recovery.apply(state.events)
            if recovery.cursor != state.cursor:
                raise ProjectionGap()
            self.__dict__.update(recovery.__dict__)
        return RunFrame(
            self.plan, self.run_id, state.state, state.release_state, state.expires_at,
            state.task_states, self.cursor, dict(self.progress), dict(self.waits), dict(self.notes),
            frozenset(self.attempts), tuple(self.intervals.values()), dict(self.received),
            dict(self.observations), frozenset(self.confirmed), dict(self.last_attempt),
        )


@dataclass(frozen=True)
class RunFrame:
    plan: object
    run_id: str
    state: RunState
    fleet: str | None
    expires_at: int
    states: dict
    cursor: int
    progress: dict
    waits: dict
    notes: dict
    attempts: frozenset
    intervals: tuple
    received: dict = field(default_factory=dict)
    observations: dict = field(default_factory=dict)
    confirmed: frozenset = frozenset()
    last_attempt: dict = field(default_factory=dict)
