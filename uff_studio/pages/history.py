"""Browse both Host histories and navigate to their original device evidence."""

from datetime import datetime, timezone
from operator import itemgetter
import json
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from ..application.deployment import export_run, run_report
from ..files import write_atomic
from ..i18n import tr
from ..widgets import Table, report_html
from .inspector import EvidenceKind


class HistoryPage(QWidget):
    def __init__(self, language, button, launch, inspect, open_run, diagnostics, list_runs):
        super().__init__()
        self.language, self.launch, self.inspect = language, launch, inspect
        self.open_run, self.diagnostics, self.list_runs = open_run, diagnostics, list_runs
        self.workspace = self.context = None
        self.jobs = []
        self.runs = ()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = Table(["record_kind", "target", "job", "state", "updated"], self.text)
        self.table.selectionModel().currentChanged.connect(self.update_controls)
        self.table.activated.connect(lambda _: self.detail())
        layout.addWidget(self.table)
        controls = QHBoxLayout()
        self.open = button("open_run", self.open_selected)
        self.events = button("related_events", self.open_events)
        self.report = button("report", self.export)
        for widget in (button("refresh", self.reload), button("detail", self.detail),
                       self.open, self.events, self.report):
            controls.addWidget(widget)
        controls.addStretch()
        layout.addLayout(controls)
        self.update_controls()

    def text(self, key):
        return tr(self.language(), key)

    def configure(self, workspace, context, jobs):
        if (workspace, context) != (self.workspace, self.context):
            self.runs = ()
        self.workspace, self.context, self.jobs = workspace, context, jobs
        self.render()

    def reload(self):
        context = self.context
        if context is not None:
            self.launch(lambda _: context.history(), self.set_runs, queueable=True)

    def set_runs(self, runs):
        self.runs = runs
        self.render()
        self.list_runs(runs)

    def render(self):
        rows = [dict(row, record_kind=self.text("diagnostic_legacy"), managed=False) for row in self.jobs]
        rows.extend(dict(id=run.id, job=run.id, target="—", state=run.state,
                         updated=datetime.fromtimestamp(run.created_at, timezone.utc).isoformat(),
                         record_kind=self.text("managed_deployment"), managed=True) for run in self.runs)
        rows.sort(key=itemgetter("updated"), reverse=True)
        self.table.sync(rows, itemgetter("managed", "id"))
        self.update_controls()

    def update_controls(self, *_):
        selected = self.table.chosen()
        self.open.setEnabled(bool(selected and selected["managed"]))
        self.events.setEnabled(bool(selected))
        self.report.setEnabled(bool(selected))

    def open_selected(self):
        row = self.table.chosen()
        if row and row["managed"]:
            self.open_run(row["id"])

    def open_events(self):
        row = self.table.chosen()
        if row:
            self.diagnostics(row["managed"], row["id"])

    def detail(self):
        row = self.table.chosen()
        if not row:
            return
        workspace, context = self.workspace, self.context
        if row["managed"]:
            self.launch(lambda _: run_report(context, row["id"]),
                        lambda data: self.inspect(data, EvidenceKind.DEPLOYMENT))
        else:
            self.launch(lambda _: workspace.report(row["id"]), self.inspect)

    def export(self):
        row = self.table.chosen()
        if not row:
            return
        workspace, context, job, lang = self.workspace, self.context, row["id"], self.language()
        managed = row["managed"]
        suffix, filters = (".json", "*.json") if managed else (".html", "*.html;;*.json")
        path, _ = QFileDialog.getSaveFileName(self, self.text("report"),
                                             str(workspace.root / "reports" / (job + suffix)), filters)
        if not path:
            return
        if managed:
            self.launch(lambda _: export_run(context, job, path))
        else:
            def write(_):
                output = Path(path).resolve()
                if any(output.is_relative_to(root) for root in (workspace.meta, workspace.root / "artifacts")):
                    raise ValueError("OUTPUT_OVERLAP")
                data = workspace.report(job)
                body = (json.dumps(data, indent=2, ensure_ascii=False)
                        if path.lower().endswith(".json") else report_html(data, lang))
                write_atomic(output, body.encode("utf-8"))
                return {"file": str(output)}

            self.launch(write)
