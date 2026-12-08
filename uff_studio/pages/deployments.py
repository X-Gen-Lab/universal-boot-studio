"""Bilingual Protected Fleet plans, runs, controls and reports."""

import json
from pathlib import Path
from operator import itemgetter
import sys
from time import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QPushButton,
    QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from uff_host.deployment.models import RunState, TaskState
from .deployment_views import AttemptTimeline, PlanGraph
from ..files import write_atomic
from ..runtime.dispatch import (
    CHANGING, RESUMABLE, RUNNING, UNSTARTED, Command, DispatchSession, RunProjection,
)
from ..widgets import Table
from .deployment_review import DeploymentReview, plan_review


class DeploymentsPage(QWidget):
    def __init__(self, text, bind, launch, confirm, details):
        super().__init__()
        self.text, self.bind, self.launch = text, bind, launch
        self.confirm, self.details = confirm, details
        self.context = self.preview = self.frame = self.session = None
        self.busy = False
        self.runs = ()
        self.artifacts = ()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.station = QLabel()
        self.summary = QLabel()
        for label in (self.station, self.summary):
            label.setWordWrap(True)
            label.setTextFormat(Qt.PlainText)

        self.releases = QComboBox()
        bind(self.releases.setPlaceholderText, "select_signed_release")
        self.releases.currentIndexChanged.connect(self.clear_preview)
        self.supersede = QCheckBox()
        bind(self.supersede.setText, "supersede_release")
        self.supersede.toggled.connect(self.clear_preview)
        self.inspect = self.button("preview_deployment", self.preview_selected)
        self.start = self.button("approve_deployment", self.approve_selected, primary=True)
        self.plan_details = self.button("detail", self.show_details)
        layout.addWidget(self.station)
        self.row(layout, self.releases, self.inspect, self.start, self.plan_details)
        layout.addWidget(self.supersede)

        self.history = QComboBox()
        bind(self.history.setPlaceholderText, "select_recorded_run")
        self.reload = self.button("refresh_runs", self.reload_history)
        self.open_run = self.button("open_run", self.open_selected)
        self.export = self.button("export_run", self.export_run)
        self.history.currentIndexChanged.connect(self.update_controls)
        self.row(layout, self.history, self.reload, self.open_run, self.export)
        layout.addWidget(self.summary)

        self.filter = QComboBox()
        self.filter.currentIndexChanged.connect(self.render_tables)
        self.pause_run = self.button("pause_run", lambda: self.command("pause_run"))
        self.continue_run = self.button("continue_run", lambda: self.command("continue"))
        self.renew = self.button("renew_approval", self.renew_approval)
        self.row(layout, self.filter, self.pause_run, self.continue_run, self.renew)
        self.table = Table(["task_label", "target", "state", "transfer", "task_dependencies", "task_condition"], text)
        self.table.selectionModel().currentChanged.connect(self.update_controls)

        self.devices = Table(["target", "received", "committed", "device_phase", "app_confirmation"], text)
        self.resources = Table(["task_label", "resource_id", "owner", "wait_reason"], text)
        self.graph = PlanGraph(text)
        self.timeline = AttemptTimeline(text)
        self.timeline_resource = QComboBox()
        self.timeline_resource.currentIndexChanged.connect(self.render_tables)
        timeline_panel = QWidget()
        timeline_layout = QVBoxLayout(timeline_panel)
        timeline_layout.setContentsMargins(6, 6, 6, 6)
        timeline_layout.addWidget(self.timeline_resource)
        timeline_layout.addWidget(self.scroll(self.timeline), 1)
        tabs = QTabWidget()
        for key, page in (("deployment_devices", self.devices), ("tasks_view", self.table), ("dag_view", self.scroll(self.graph)),
                          ("resource_waits", self.resources), ("timeline", timeline_panel)):
            index = tabs.addTab(page, "")
            bind(lambda caption, index=index: tabs.setTabText(index, caption), key)
        layout.addWidget(tabs, 1)

        self.pause_task = self.button("pause_task", lambda: self.task_command("pause_task"))
        self.resume_task = self.button("resume_task", lambda: self.task_command("resume_task"))
        self.cancel = self.button("cancel_task", lambda: self.task_command("cancel"))
        self.row(layout, self.pause_task, self.resume_task, self.cancel)

    def button(self, key, callback, primary=False):
        button = QPushButton()
        self.bind(button.setText, key)
        button.clicked.connect(callback)
        if primary:
            button.setObjectName("primary")
        return button

    @staticmethod
    def scroll(widget):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(widget)
        return area

    @staticmethod
    def row(layout, *widgets):
        row = QHBoxLayout()
        for widget in widgets:
            row.addWidget(widget, int(isinstance(widget, QComboBox)))
        layout.addLayout(row)

    @staticmethod
    def combo(widget, entries):
        current = widget.currentData()
        widget.blockSignals(True)
        widget.clear()
        for title, key in entries:
            widget.addItem(title, key)
        index = widget.findData(current)
        widget.setCurrentIndex(index if index >= 0 else (0 if widget.count() else -1))
        widget.blockSignals(False)

    def configure(self, context, artifacts):
        if context != self.context:
            self.context, self.preview, self.frame = context, None, None
            self.runs = ()
        if artifacts != self.artifacts:
            self.artifacts = artifacts
            before = self.releases.currentData()
            self.combo(self.releases, [(r["name"], r["digest"]) for r in artifacts])
            if before != self.releases.currentData():
                self.clear_preview()
        self.translate()

    def translate(self):
        unconfigured = "native_dispatch_unsupported" if sys.platform == "win32" else "native_station_required"
        self.station.setText(self.context.station_id if self.context else self.text(unconfigured))
        if self.context and hasattr(self.context, "database"):
            self.station.setToolTip(f"{self.context.database}\n{self.context.interlock}")
        else:
            self.station.setToolTip("")
        self.combo(self.history, [(f"{r.id[:12]} · {self.text(r.state)}", r.id) for r in self.runs])
        plan = self.plan
        self.combo(self.filter, [(self.text("all_targets"), None)] +
                   [(job.id, job.id) for job in (plan.jobs if plan else ())])
        self.combo(self.timeline_resource, [(self.text("all_resources"), None)] +
                   [(entry.id, entry.id) for entry in (plan.resources if plan else ())])
        self.render_summary()
        self.render_tables()
        for table in (self.table, self.devices, self.resources):
            table.records.headerDataChanged.emit(Qt.Horizontal, 0, len(table.records.columns) - 1)
            if table.records.rows:
                table.records.changed_rows(0, len(table.records.rows) - 1)

    def render_summary(self):
        if self.frame is not None:
            self.summary.setText(self.text("run_summary").format(
                run=self.frame.run_id[:12], state=self.text(self.frame.state),
                hold=self.text("fleet_" + self.frame.fleet.lower()) if self.frame.fleet else "—"))
        elif self.preview is not None:
            self.summary.setText(self.text("plan_summary").format(
                sequence=self.preview.release_sequence, digest=self.preview.digest
            ))
        else:
            self.summary.setText(self.text("deployment_hint"))

    @property
    def plan(self):
        return self.frame.plan if self.frame else self.preview

    def select_release(self, digest):
        self.releases.setCurrentIndex(self.releases.findData(digest))

    def clear_preview(self):
        if self.preview is not None:
            self.preview = None
        self.translate()

    def preview_selected(self):
        context, release, supersede = self.context, self.releases.currentData(), self.supersede.isChecked()
        if context and release:
            self.launch(lambda _: context.executor().plan(release, replace_held=supersede), self.set_preview)

    def set_preview(self, plan):
        if (self.context is None or plan.project_id != self.context.project_id
                or plan.release_digest != self.releases.currentData()):
            return
        self.preview, self.frame = plan, None
        self.translate()

    def approve_selected(self):
        plan = self.preview
        if plan is None:
            return
        operator = self.review(plan)
        if operator and self.preview is plan:
            self._start_session(plan=plan, operator=operator)

    def review(self, plan):
        wizard = DeploymentReview(self.text, plan_review(plan), ask_operator=True, parent=self)
        return wizard.operator.text().strip() if wizard.exec() else ""

    def operator(self):
        operator, ok = QInputDialog.getText(self, self.text("operator"), self.text("operator_id"))
        return operator.strip() if ok else ""

    def _start_session(self, **options):
        session = DispatchSession(self.context)
        if self.launch(lambda notify: session.run(notify, **options), self.session_finished):
            self.session = session
            self.update_controls()

    def session_finished(self, frame):
        self.accept_frame(frame)
        self.session = None
        self.update_controls()

    def idle(self):
        self.session = None
        self.update_controls()

    def accept_frame(self, frame):
        if (self.context is None or frame.plan.project_id != self.context.project_id
                or frame.plan.station_id != self.context.station_id):
            return
        if self.frame and self.frame.run_id == frame.run_id and frame.cursor < self.frame.cursor:
            return
        changed_plan = self.frame is None or self.frame.run_id != frame.run_id
        self.preview, self.frame = None, frame
        if changed_plan:
            self.translate()
        else:
            self.render_summary()
            self.render_tables()

    def reload_history(self):
        context = self.context
        if context:
            self.launch(lambda _: context.history(), self.set_history)

    def set_history(self, runs):
        self.runs = runs
        self.translate()

    def open_selected(self):
        context, run_id = self.context, self.history.currentData()
        if context and run_id:
            self.launch(lambda _: DispatchSession.frame(context, run_id), self.accept_frame)

    def show_details(self):
        if self.plan is not None:
            self.details(json.loads(self.plan.canonical_bytes()))

    def export_run(self):
        frame, context = self.frame, self.context
        if frame is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, self.text("export_run"),
                                              str(context.workspace.root / "reports" / (frame.run_id + ".json")),
                                              "*.json")
        if path:
            def report(_):
                store = context.monitor()
                current = RunProjection(store.plan(frame.run_id), frame.run_id).frame(store)
                data = {"run_id": current.run_id, "state": current.state, "hold": current.fleet,
                        "plan_digest": current.plan.digest, "plan": json.loads(current.plan.canonical_bytes()),
                        "tasks": current.states,
                        "events": [{"sequence": e.sequence, "task": e.task_id, "job": e.job_id,
                                    "attempt": e.attempt_id, "kind": e.kind, "recorded_ms": e.recorded_ms,
                                    "payload": e.payload} for e in store.events(current.run_id)[:current.cursor]]}
                write_atomic(Path(path), json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"))
                return {"file": path}
            self.launch(report)

    def command(self, name, task_id=None, note=""):
        if self.frame is None:
            return
        command = Command(name, task_id, note)
        if self.session:
            self.session.commands.put(command)
        else:
            self._start_session(run_id=self.frame.run_id, first=command)

    def task_command(self, name):
        selected = self.table.chosen()
        if not selected:
            return
        note = ""
        if name == "resume_task" and selected["state"] in {TaskState.RECOVERING, TaskState.BLOCKED, TaskState.RUNNING}:
            note, ok = QInputDialog.getText(self, self.text("resume_task"), self.text("recovery_evidence"))
            if not ok or not note.strip():
                return
        self.command(name, selected["id"], note.strip())

    def renew_approval(self):
        if self.confirm("approve_plan_prompt"):
            operator = self.operator()
            if operator:
                self.command("renew", note=operator)

    def render_tables(self):
        plan, frame = self.plan, self.frame
        states = frame.states if frame else {}
        target_filter = self.filter.currentData()
        rows, waits = [], []
        for task in plan.tasks if plan else ():
            if target_filter and target_filter != task.job_id:
                continue
            state = states.get(task.id, TaskState.PENDING)
            progress = frame.progress.get(task.job_id) if frame and task.operation == "prepare" else None
            operation = "stage_release" if task.operation == "release" else task.operation
            rows.append(dict(id=task.id, task_label=self.text(operation), target=task.job_id or "—",
                             state=state, transfer=f"{progress[0] * 100 // progress[1]}%" if progress else "—",
                             task_dependencies=", ".join(dep.task_id for dep in task.dependencies) or "—",
                             task_condition=self.condition(task.id, state),
                             attempt_id=frame.last_attempt.get(task.id) if frame else None))
            if frame:
                for blocker in frame.waits.get(task.id, ()):
                    waits.append(dict(task_label=task.id, resource_id=blocker["resource_id"],
                                      owner=blocker["owner"], wait_reason=self.text("wait_" + blocker["reason"])))
        self.table.sync(rows, itemgetter("id"))
        devices = []
        if plan:
            for job in plan.jobs:
                if target_filter and target_filter != job.id:
                    continue
                progress = frame.progress.get(job.id) if frame else None
                received = frame.received.get(job.id) if frame else None
                phase = frame.observations.get(job.id, {}).get("phase") if frame else None
                total = progress[1] if progress else 0
                devices.append(dict(target=job.id,
                                    received=f"{received:,} / {total:,} B" if received is not None else "—",
                                    committed=f"{progress[0]:,} / {total:,} B" if progress else "—",
                                    device_phase=self.text(phase) if phase else "—",
                                    app_confirmation=self.text("verified_readback")
                                    if frame and job.id in frame.confirmed else "—"))
        self.devices.sync(devices, itemgetter("target"))
        self.resources.sync(waits, itemgetter("task_label", "resource_id", "owner", "wait_reason"))
        if plan:
            self.graph.show_plan(plan, states)
        else:
            self.graph.clear()
        resource = self.timeline_resource.currentData()
        visible = {row["id"] for row in rows}
        if plan and resource:
            visible &= {task.id for task in plan.tasks if any(claim.resource_id == resource for claim in task.claims)}
        self.timeline.show_intervals(frame.intervals if frame else (), visible)
        self.update_controls()

    def condition(self, task_id, state):
        if state == TaskState.PENDING:
            return self.text("why_prerequisite")
        if self.frame is None or state not in {
                TaskState.BLOCKED, TaskState.BLOCKED_SAFETY, TaskState.RECOVERING, TaskState.FAILED}:
            return "—"
        reason = self.frame.notes.get(task_id, "")
        key = {"retry limit reached": "why_retry_limit", "resource wait expired": "why_resource_expired",
               "reset_delivery_uncertain": "why_uncertain_reset",
               "deployment approval expired": "why_approval_expired"}.get(reason)
        return self.text(key) if key else reason

    def update_controls(self, *_):
        context, frame, in_session = self.context, self.frame, self.session is not None
        idle = context is not None and not self.busy
        selected = self.table.chosen()
        state = selected["state"] if selected and frame else None
        expired = bool(frame and frame.expires_at <= time())
        release_available = self.releases.currentData() is not None
        self.inspect.setEnabled(bool(idle and release_available))
        self.start.setEnabled(bool(idle and self.preview))
        self.plan_details.setEnabled(self.plan is not None)
        self.supersede.setEnabled(bool(idle and release_available))
        self.releases.setEnabled(bool(idle and release_available))
        self.history.setEnabled(bool(idle and self.runs))
        self.reload.setEnabled(bool(idle))
        self.open_run.setEnabled(bool(idle and self.history.currentData()))
        self.export.setEnabled(bool(idle and frame))
        self.pause_run.setEnabled(bool(in_session and frame and frame.state == RunState.RUNNING))
        self.continue_run.setEnabled(bool(idle and frame and frame.state in RUNNING | {RunState.CREATED, RunState.PAUSED}
                                          and not expired))
        self.renew.setEnabled(bool(idle and frame and frame.state in RUNNING | {RunState.PAUSED, RunState.BLOCKED}))
        self.pause_task.setEnabled(bool(in_session and state in CHANGING))
        self.cancel.setEnabled(bool(in_session and state in UNSTARTED and selected["id"] not in frame.attempts))
        self.resume_task.setEnabled(bool(frame and not expired and (idle or in_session)
                                         and (state in RESUMABLE or (idle and state == TaskState.RUNNING))))
