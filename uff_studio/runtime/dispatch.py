"""Route operator commands and Host events without making Qt a scheduler."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import sys
from queue import Empty, Queue
from time import monotonic
from uuid import uuid4

from uff_host.deployment.executor import NativeDeviceExecutor, SerialDeviceExecutor
from uff_host.deployment.service import DeploymentAPI
from uff_host.deployment.fleet import NativeFleetExecutor
from uff_host.deployment.interlock import NativeInterlock
from uff_host.deployment.models import Approval, RunState, TaskState
from uff_host.persistence.station import StationStore

from ..application.production import recover_batch_link
from .projections import RunFrame, RunProjection

RUNNING = {RunState.RUNNING, RunState.PAUSING}
RESUMABLE = {TaskState.PAUSED, TaskState.RECOVERING, TaskState.BLOCKED}
UNSTARTED = {TaskState.PENDING, TaskState.READY, TaskState.WAITING_RESOURCE}
CHANGING = UNSTARTED | {TaskState.RUNNING, TaskState.WAITING_DEVICE}


@dataclass(frozen=True)
class DispatchContext:
    workspace: object
    station_file: Path
    native: Path | None
    station_id: str
    database: Path
    interlock: Path
    project_id: str
    revision: int
    transport: str = "native"

    @classmethod
    def from_station(cls, workspace, station, binding=None):
        if sys.platform == "win32" or station is None or not station.endpoints:
            return None
        kinds = {ep.kind for ep in station.endpoints.values()}
        if kinds == {"native"} and station.native:
            transport = "native"
        elif kinds == {"serial"} and all(ep.options.get("qualification") == "pty"
                                         for ep in station.endpoints.values()):
            transport = "serial"
        else:
            return None
        base = str(station.journal.resolve())
        database, interlock, revision, project_id = binding or (None, None, 1, None)
        project = project_id or sha256(str(workspace.root.resolve()).encode("utf-8")).hexdigest()
        return cls(workspace, station.config_path, Path(station.native) if station.native else None, station.instance,
                   Path(database or base + ".sqlite3").resolve(),
                   Path(interlock or base + ".native-hold.json").resolve(), project, revision, transport)

    def executor(self, policy="protected_fleet"):
        if policy == "independent":
            provider = NativeDeviceExecutor if self.transport == "native" else SerialDeviceExecutor
            return provider(self.project_id, self.workspace, self.station_file,
                                        self.native, revision=self.revision)
        if policy != "protected_fleet" or self.transport != "native":
            raise ValueError("DEPLOYMENT_PLAN")
        return NativeFleetExecutor(self.project_id, self.workspace, self.station_file,
                                   self.native, revision=self.revision, interlock=NativeInterlock(self.interlock))

    def api(self):
        return DeploymentAPI(self.project_id, self.store(), self.executor)

    def store(self):
        return StationStore(self.database, self.station_id)

    def monitor(self):
        return StationStore.open_readonly(self.database, self.station_id)

    def history(self):
        if not self.database.exists():
            return ()
        return self.monitor().runs(self.project_id)


@dataclass(frozen=True)
class Command:
    name: str
    task_id: str | None = None
    note: str = ""


class DispatchSession:
    """Run the Host coordinator in the existing desktop background worker."""

    def __init__(self, context):
        self.context = context
        self.commands = Queue()

    def run(self, notify, *, plan=None, operator=None, run_id=None, first=None, batch=None):
        api = self.context.api()
        store = api.store
        if plan is None:
            plan = api.inspect_run(run_id)
        with api.coordinator(plan) as scheduler:
            if run_id is None:
                approval = self._approval(plan, store, operator)
                if batch:
                    if batch.plan_digest != plan.digest or plan.policy != "independent":
                        raise ValueError("PRODUCTION_BINDING")
                    batch.register(self.context.workspace, plan.project_id, operator)
                run_id = scheduler.submit(approval, batch.id if batch else uuid4().hex)
                if batch:
                    batch.link(self.context.workspace, run_id)
                scheduler.start()
            else:
                if plan.policy == "independent":
                    recover_batch_link(self.context.workspace, store, plan, run_id)
                scheduler.attach(run_id)
            projection = RunProjection(plan, run_id)
            if first is not None:
                self._command(scheduler, store, run_id, plan, first)
            previous, last_sent = None, 0.0
            while True:
                for _ in range(32):
                    try:
                        command = self.commands.get_nowait()
                    except Empty:
                        break
                    try:
                        self._command(scheduler, store, run_id, plan, command)
                    except (ValueError, OSError, KeyError) as exc:
                        notify("deployment_command_error", str(exc))
                scheduler.poll(timeout=0.04)
                now = monotonic()
                if now - last_sent < 0.15 and store.run(run_id).state in RUNNING:
                    continue
                frame = projection.frame(store)
                if frame != previous:
                    notify("deployment_frame", frame)
                    previous, last_sent = frame, now
                if frame.state not in RUNNING or self._awaits_operator(frame):
                    return frame

    @staticmethod
    def _approval(plan, store, operator):
        return Approval(plan.digest, plan.station_revision, operator, plan.permissions, store.now() + 3600)

    @staticmethod
    def _awaits_operator(frame):
        values = set(frame.states.values())
        # A running journal with a paused device can be left open for later continuation.
        return bool(values & RESUMABLE) and not values & {
            TaskState.RUNNING, TaskState.READY, TaskState.WAITING_RESOURCE, TaskState.WAITING_DEVICE,
        }

    def _command(self, scheduler, store, run_id, plan, command):
        if command.name == "pause_run":
            scheduler.pause()
        elif command.name == "pause_task":
            scheduler.pause(command.task_id)
        elif command.name == "cancel":
            scheduler.cancel(command.task_id)
        elif command.name in {"continue", "resume_task"}:
            if command.task_id:
                scheduler.resume(command.task_id, evidence=command.note or None)
            mode = store.run(run_id).state
            if mode == RunState.PAUSED and command.name == "continue":
                batch_paused = set()
                states = store.task_states(run_id)
                for event in store.events(run_id):
                    if event.kind == "run_state" and event.payload["to"] == RunState.PAUSING:
                        batch_paused.clear()
                    elif (event.kind == "task_state" and event.payload["to"] == TaskState.PAUSED
                          and event.attempt_id is not None):
                        batch_paused.add(event.task_id)
                for task_id in sorted(batch_paused):
                    if states[task_id] == TaskState.PAUSED:
                        scheduler.resume(task_id)
            if mode in {RunState.CREATED, RunState.PAUSED, RunState.BLOCKED}:
                scheduler.start()
        elif command.name == "renew":
            scheduler.renew(self._approval(plan, store, command.note))
        else:
            raise ValueError("DEPLOYMENT_COMMAND")

    @staticmethod
    def frame(context, run_id):
        store = context.monitor()
        plan = store.plan(run_id)
        if plan.project_id != context.project_id:
            raise ValueError("DEPLOYMENT_PROJECT")
        return RunProjection(plan, run_id).frame(store)
