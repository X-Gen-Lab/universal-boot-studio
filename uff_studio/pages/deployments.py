"""Bilingual Protected Fleet plans, runs, controls and reports."""

import json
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
from ..application.deployment import CommandAvailability, export_run
from ..runtime.dispatch import (
    CHANGING, RESUMABLE, RUNNING, UNSTARTED, Command, DispatchSession,
)
from ..widgets import Table
from .recovery import RecoveryCenter
from .create_deployment import CreateDeployment
from .deployment_review import DeploymentReview, plan_review


class DeploymentsPage(QWidget):
    def __init__(self, text, bind, launch, confirm, details, read=None, diagnose=None, history_changed=None):
        super().__init__()
        self.text, self.bind, self.launch = text, bind, launch
        self.confirm, self.details = confirm, details
        self.read = read or launch
        self.diagnose, self.history_changed = diagnose, history_changed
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
        self.new_plan = self.button("create_deployment", self.create_deployment, primary=True)
        self.catalog = ()
        self.targets = ()
        self.selection_epoch = 0
        layout.addWidget(self.station)
        layout.addWidget(self.new_plan)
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
        self.table.activated.connect(lambda _: self.inspect_task())

        self.devices = Table(["target", "received", "run_committed", "milestone", "device_phase", "app_confirmation"], text)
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
        self.recovery = RecoveryCenter(text, self.select_task)
        tabs = self.tabs = QTabWidget()
        for key, page in (("deployment_devices", self.devices), ("tasks_view", self.table), ("dag_view", self.scroll(self.graph)),
                          ("resource_waits", self.resources), ("timeline", timeline_panel), ("recovery_center", self.recovery)):
            index = tabs.addTab(page, "")
            bind(lambda caption, index=index: tabs.setTabText(index, caption), key)
        layout.addWidget(tabs, 1)

        self.pause_task = self.button("pause_task", lambda: self.task_command("pause_task"))
        self.resume_task = self.button("resume_task", lambda: self.task_command("resume_task"))
        self.cancel = self.button("cancel_task", lambda: self.task_command("cancel"))
        self.task_events = self.button("related_events", self.related_events)
        self.row(layout, self.pause_task, self.resume_task, self.cancel, self.task_events)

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

    def set_inputs(self, artifacts, targets):
        inputs = tuple(artifacts), tuple(targets)
        if inputs != (self.catalog, self.targets):
            self.catalog, self.targets = inputs
            self.clear_preview()

    def create_deployment(self):
        context = self.context
        if not context:
            return
        chooser = CreateDeployment(self.text, self.targets, self.catalog, self.runs,
                                   context.transport == "native", self)
        if not chooser.exec() or self.context != context:
            return
        mode, selection, direct = chooser.values()
        self.clear_preview()
        if mode == "recover_run":
            self.read(lambda _: DispatchSession.frame(context, selection), self.accept_frame)
            return
        epoch = self.selection_epoch
        supersede = self.supersede.isChecked()
        def compile_plan(_):
            api = context.api()
            if mode == "protected_fleet":
                return api.create_plan(mode, selection, replace_held=supersede)
            return api.create_plan("independent", selection, direct=direct)
        def ready(plan):
            if self.context == context and epoch == self.selection_epoch:
                self.preview, self.frame = plan, None
                self.translate()
        self.launch(compile_plan, ready)

    def configure(self, context, artifacts):
        if context != self.context:
            self.selection_epoch += 1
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
        self.graph.update()
        self.timeline.update()
        for table in (self.table, self.devices, self.resources):
            table.records.headerDataChanged.emit(Qt.Horizontal, 0, len(table.records.columns) - 1)
            if table.records.rows:
                table.records.changed_rows(0, len(table.records.rows) - 1)

    def render_summary(self):
        if self.frame is not None:
            summary = self.text("run_summary").format(
                run=self.frame.run_id[:12], state=self.text(self.frame.state),
                hold=self.text("fleet_" + self.frame.fleet.lower()) if self.frame.fleet else "—")
            if self.frame.plan.jobs:
                summary += " · " + self.text("confirmed_count").format(
                    confirmed=len(self.frame.confirmed), total=len(self.frame.plan.jobs))
            self.summary.setText(summary)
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
        self.selection_epoch += 1
        if self.preview is not None:
            self.preview = None
        self.translate()

    def preview_selected(self):
        context, release, supersede = self.context, self.releases.currentData(), self.supersede.isChecked()
        if context and release:
            epoch = self.selection_epoch
            def received(plan):
                if self.context == context and self.selection_epoch == epoch:
                    self.set_preview(plan)
            self.launch(lambda _: context.api().create_plan("protected_fleet", release, replace_held=supersede),
                        received)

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
            self.read(lambda _: context.history(), self.set_history)

    def set_history(self, runs):
        self.runs = runs
        self.translate()
        if self.history_changed is not None:
            self.history_changed(runs)

    def open_selected(self):
        context, run_id = self.context, self.history.currentData()
        if context and run_id:
            def received(frame):
                if self.context == context and self.session is None:
                    self.accept_frame(frame)
            self.read(lambda _: DispatchSession.frame(context, run_id), received)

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
            self.read(lambda _: export_run(context, frame.run_id, path))

    def select_task(self, task_id):
        if not task_id:
            return
        self.filter.setCurrentIndex(0)
        for index, row in enumerate(self.table.records.rows):
            if row["id"] == task_id:
                self.tabs.setCurrentIndex(1)
                self.table.selectRow(index)
                self.table.scrollTo(self.table.currentIndex())
                break

    def inspect_task(self):
        item = self.table.chosen()
        if item and self.frame:
            self.details(dict(run_id=self.frame.run_id, plan_digest=self.frame.plan.digest,
                              task=item["id"], device=item["target"], attempt=item["attempt_id"],
                              state=item["state"], hold=self.frame.fleet, reason=item["task_condition"]))

    def related_events(self):
        item = self.table.chosen()
        if self.frame and self.diagnose is not None:
            target = item["target"] if item and item["target"] != "—" else ""
            self.diagnose(True, self.frame.run_id, target)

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
                                      owner=blocker["owner"], reason_code=blocker["reason"],
                                      wait_reason=self.text("wait_" + blocker["reason"])))
        self.recovery.display(frame)
        self.table.sync(rows, itemgetter("id"))
        devices = []
        if plan:
            milestone = {}
            if frame:
                for task in plan.tasks:
                    if task.operation in {"prepare", "activate"} and states.get(task.id) == TaskState.SUCCEEDED:
                        if task.operation == "activate" or task.job_id not in milestone:
                            milestone[task.job_id] = "candidate_activated" if task.operation == "activate" else "candidate_ready"
            for job in plan.jobs:
                if target_filter and target_filter != job.id:
                    continue
                progress = frame.progress.get(job.id) if frame else None
                received = frame.received.get(job.id) if frame else None
                phase = frame.observations.get(job.id, {}).get("phase") if frame else None
                total = progress[1] if progress else 0
                devices.append(dict(target=job.id,
                                    received=f"{received:,} / {total:,} B" if received is not None else "—",
                                    run_committed=f"{progress[0]:,} / {total:,} B" if progress else "—",
                                    milestone=self.text(milestone.get(job.id, "—")),
                                    device_phase=self.text(phase) if phase else "—",
                                    app_confirmation=self.text("confirmed_short")
                                    if frame and job.id in frame.confirmed else "—"))
        self.devices.sync(devices, itemgetter("target"))
        self.resources.sync(waits, itemgetter("task_label", "resource_id", "owner", "reason_code"))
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
        def gate(widget, *conditions):
            decision = CommandAvailability.check(*conditions)
            widget.setEnabled(decision.enabled)
            widget.setToolTip("\n".join(self.text(reason) for reason in decision.missing))

        station_ready = (context is not None, "station_qualification_required")
        work_ready = (not self.busy, "working")
        gate(self.new_plan, station_ready, work_ready)
        release_available = self.releases.currentData() is not None and getattr(context, "transport", "native") == "native"
        gate(self.inspect, station_ready, work_ready, (release_available, "select_signed_release"))
        gate(self.start, station_ready, work_ready, (self.preview is not None, "review_live_required"))
        self.plan_details.setEnabled(self.plan is not None)
        self.supersede.setEnabled(bool(idle and release_available))
        self.releases.setEnabled(bool(idle and release_available))
        self.history.setEnabled(bool(context and self.runs))
        self.reload.setEnabled(context is not None)
        self.open_run.setEnabled(bool(context and not in_session and self.history.currentData()))
        self.export.setEnabled(bool(context and frame))
        self.task_events.setEnabled(bool(frame and self.diagnose))
        self.pause_run.setEnabled(bool(in_session and frame and frame.state == RunState.RUNNING))
        gate(self.continue_run, station_ready, work_ready,
             (frame and frame.state in RUNNING | {RunState.CREATED, RunState.PAUSED}, "select_resumable_run"),
             (not expired, "why_approval_expired"))
        self.renew.setEnabled(bool(idle and frame and frame.state in RUNNING | {RunState.PAUSED, RunState.BLOCKED}))
        self.pause_task.setEnabled(bool(in_session and state in CHANGING))
        self.cancel.setEnabled(bool(in_session and state in UNSTARTED and selected["id"] not in frame.attempts))
        self.resume_task.setEnabled(bool(frame and not expired and (idle or in_session)
                                         and (state in RESUMABLE or (idle and state == TaskState.RUNNING))))
