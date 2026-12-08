"""Legacy single-device review and controls over the existing Host transaction API."""

import json

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QProgressBar, QPushButton
from PySide6.QtWidgets import QVBoxLayout, QWidget

from uff_host.api import Rejected

from ..application.devices import conflicting_targets
from .deployment_review import DeploymentReview, single_review


class UpgradePage(QWidget):
    def __init__(self, text, bind, label, button, combo, services, operations, launch, confirm, details, error, message, log):
        super().__init__()
        self.text, self.combo, self.services = text, combo, services
        self.operations, self.launch, self.confirm = operations, launch, confirm
        self.details, self.error, self.message, self.log = details, error, message, log
        self.prechecked = None
        self.pending_records = {}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.target, self.image, self.pending = QComboBox(), QComboBox(), QComboBox()
        for key, box in (("target", self.target), ("image_pick", self.image), ("resume_job", self.pending)):
            form.addRow(label(key), box)
        self.target.currentIndexChanged.connect(self.clear_preflight)
        self.image.currentIndexChanged.connect(self.clear_preflight)
        self.pending.activated.connect(self.select_pending)
        layout.addLayout(form)
        self.binding, self.direct = QCheckBox(), QCheckBox()
        bind(self.binding.setText, "bind")
        bind(self.direct.setText, "direct_ack")
        layout.addWidget(self.binding)
        layout.addWidget(self.direct)
        actions = QHBoxLayout()
        actions.addWidget(button("preflight", self.preflight))
        start = button("start", lambda: self.review_update("start"), True)
        resume = button("resume_action", lambda: self.review_update("resume"))
        actions.addWidget(start)
        actions.addWidget(resume)
        actions.addStretch()
        layout.addLayout(actions)
        self.bars = {}
        for key in ("received", "committed"):
            bar = self.bars[key] = QProgressBar()
            bar.setValue(0)
            layout.addWidget(label(key, "muted"))
            layout.addWidget(bar)
        self.pause_btn = QPushButton()
        bind(self.pause_btn.setText, "pause_action")
        self.pause_btn.clicked.connect(self.operations.pause.set)
        actions = QHBoxLayout()
        actions.addWidget(self.pause_btn)
        abort = button("abort_action", lambda: self.run_update("abort"))
        actions.addWidget(abort)
        self.write_buttons = (start, resume, abort)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addStretch()

    def configure(self, endpoints, artifacts, pending):
        old = self.selection()
        self.pending_records = {row["id"]: row for row in pending if json.loads(row["plan"]).get("kind") != "fleet"}
        self.combo(self.target, [(name, name) for name in endpoints])
        self.combo(self.image, [(row["name"] + "  ·  " + row["digest"][:10], row["digest"])
                                for row in artifacts if row["kind"] == "ufi"])
        self.combo(self.pending, [("—", None)] + [
            (row["target"] + " · " + self.text(row["state"]) + " · " + job[:10], job)
            for job, row in self.pending_records.items()
        ])
        self.update_pause()
        if old != self.selection():
            self.clear_preflight()

    def update_pause(self):
        worker = self.operations.active
        self.pause_btn.setEnabled(bool(worker and worker.request.can_pause))
        station = self.services().station
        reason = "STATION" if station is None else ""
        if station:
            try:
                station.require_legacy_authority()
            except Rejected as exc:
                reason = str(exc)
        for control in self.write_buttons:
            control.setEnabled(not reason and worker is None)
            control.setToolTip(self.text(reason) if reason else "")

    def progress(self, data):
        for key, bar in self.bars.items():
            bar.setValue(int(100 * data[key] / data["total"]))
            bar.setFormat(f"{data[key]:,} / {data['total']:,} B  ·  %p%")

    def observation(self, samples):
        if self.prechecked and any(sample.target == self.prechecked["target"]
                                   and sample.phase != "device_online" for sample in samples):
            self.clear_preflight()

    def selection(self):
        return self.target.currentData(), self.image.currentData(), self.pending.currentData()

    def clear_preflight(self):
        self.prechecked = None
        self.binding.setChecked(False)
        self.direct.setChecked(False)
        for bar in self.bars.values():
            bar.setValue(0)
            bar.setFormat("%p%")

    def select_pending(self):
        job = self.pending.currentData()
        if job in self.pending_records:
            plan = json.loads(self.pending_records[job]["plan"])
            self.target.setCurrentIndex(self.target.findData(plan["target"]))
            self.image.setCurrentIndex(self.image.findData(plan["digest"]))
        self.clear_preflight()

    def preflight(self):
        selection = self.selection()
        target, digest, _ = selection
        if not target or not digest:
            self.error(Rejected("STATION" if not target else "FORMAT"))
            return
        service = self.services()
        if service.station is not None and target in conflicting_targets(service.station):
            self.error(Rejected("DEVICE_ENDPOINT_CONFLICT"))
            return
        self.clear_preflight()

        def ready(data):
            if self.selection() == selection:
                self.prechecked = data
                self.details(data)
                self.log("ready_check")

        self.launch(lambda _: service.host.preview(target, digest), ready)

    def review_update(self, operation):
        expected = self.prechecked
        if not expected:
            self.message(self.text("preflight"), 8000)
            return
        selection = self.selection()
        job = selection[2] if operation == "resume" else None
        if operation == "resume" and not job:
            self.error(Rejected("NO_JOB"))
            return
        review = DeploymentReview(self.text, single_review(expected, operation, job), ask_operator=False, parent=self)
        if review.exec() == QDialog.Accepted and self.prechecked is expected and self.selection() == selection:
            self.run_update(operation)

    def run_update(self, operation):
        expected = self.prechecked
        if not expected:
            self.message(self.text("preflight"), 8000)
            return
        target, digest, pending = self.selection()
        job = None if operation == "start" else pending
        if operation != "start" and not job:
            self.error(Rejected("NO_JOB"))
            return
        if operation == "abort" and not self.confirm("abort_warn"):
            return
        binding, direct = self.binding.isChecked(), self.direct.isChecked()
        if not binding or (expected["capabilities"]["strategy"] == "DIRECT" and not direct):
            self.error(Rejected("BINDING" if not binding else "DIRECT"))
            return
        service = self.services()
        accepted = self.launch(
            lambda notify: service.host.run(
                target, digest, binding=binding, direct=direct, resume=job, expected=expected,
                pause=self.operations.pause.is_set, notify=notify,
                operation="abort" if operation == "abort" else "upgrade",
            ),
            lambda data: self.details({"state": data["state"], "job": data["id"]}),
            can_pause=operation != "abort",
        )
        if accepted:
            self.clear_preflight()
