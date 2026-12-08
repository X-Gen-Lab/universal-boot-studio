"""Read-only diagnostic journal browser with bounded pages and scoped exports."""

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

from ..application.diagnostics import CATEGORY_FILTERS, PAGE_SIZE, event_page
from ..files import write_atomic
from ..widgets import Table


class DiagnosticsPage(QWidget):
    def __init__(self, text, bind, button, launch, details, inspect_run):
        super().__init__()
        self.text, self.launch, self.details, self.inspect_run = text, launch, details, inspect_run
        self.workspace = self.context = None
        self.generation = 0
        self.before, self.rows, self.older = [None], [], False

        layout = QVBoxLayout(self)
        self.source = QComboBox()
        self.category = QComboBox()
        for box, keys in ((self.source, ("diagnostic_legacy", "diagnostic_managed")),
                          (self.category, CATEGORY_FILTERS)):
            for key in keys:
                index = box.count()
                box.addItem(text(key), key)
                bind(lambda label, box=box, index=index: box.setItemText(index, label), key)
            box.currentIndexChanged.connect(self.clear)
        self.scope, self.target, self.kind, self.since, self.transaction = [QLineEdit() for _ in range(5)]
        for field, key in ((self.scope, "diagnostic_scope"), (self.target, "diagnostic_target"),
                           (self.kind, "diagnostic_kind"), (self.since, "diagnostic_since"),
                           (self.transaction, "diagnostic_transaction")):
            bind(field.setPlaceholderText, key)
            field.textChanged.connect(self.clear)
            field.returnPressed.connect(self.reload)
        filters = QHBoxLayout()
        for widget in (self.source, self.category, self.scope, self.target):
            filters.addWidget(widget, 1)
        layout.addLayout(filters)
        controls = QHBoxLayout()
        self.problems_only = QCheckBox()
        bind(self.problems_only.setText, "diagnostic_problems_only")
        self.problems_only.toggled.connect(self.clear)
        for widget in (self.kind, self.since, self.transaction, self.problems_only, button("refresh", self.reload, True),
                       button("export_diagnostics", self.export)):
            controls.addWidget(widget)
        layout.addLayout(controls)

        self.table = Table(["observed_at", "job", "target", "diagnostic_kind", "sequence", "severity"], text)
        self.table.selectionModel().currentChanged.connect(self.show_detail)
        layout.addWidget(self.table, 1)
        controls = QHBoxLayout()
        self.newer = button("diagnostic_newer", self.newer_page)
        self.more = button("diagnostic_older", self.older_page)
        self.recovery = button("diagnostic_recovery", self.open_run)
        self.status = QLabel()
        for widget in (self.newer, self.more, self.recovery, self.status):
            controls.addWidget(widget)
        controls.addStretch()
        layout.addLayout(controls)
        self.update_controls()

    def configure(self, workspace, context):
        if (self.workspace, self.context) != (workspace, context):
            self.workspace, self.context = workspace, context
            self.clear()

    def clear(self, *_):
        self.generation += 1
        self.rows, self.before, self.older = [], [None], False
        self.table.replace([])
        self.update_controls()

    def reload(self):
        self.clear()
        self.read(self.before)

    def newer_page(self):
        if len(self.before) > 1:
            self.read(self.before[:-1])

    def older_page(self):
        if self.older:
            self.read([*self.before, self.rows[-1]["cursor"]])

    def read(self, before):
        if self.workspace is None:
            return
        workspace, context, generation = self.workspace, self.context, self.generation
        args = (self.source.currentData(), self.scope.text().strip(), self.category.currentData(),
                self.target.text().strip(), self.kind.text().strip(), before[-1], self.since.text().strip(),
                self.transaction.text().strip().casefold(), self.problems_only.isChecked())

        def done(rows):
            if generation != self.generation:
                return
            self.rows, self.before, self.older = rows[:PAGE_SIZE], before, len(rows) > PAGE_SIZE
            self.table.replace([dict(row, observed_at=row["stamp"], job=row["subject"],
                                     diagnostic_kind=self.text(row["kind"]), severity=self.text(row["severity"])) for row in self.rows])
            self.update_controls()

        self.launch(lambda _: event_page(workspace, context, *args), done, queueable=True)

    def update_controls(self):
        self.newer.setEnabled(len(self.before) > 1)
        self.more.setEnabled(self.older)
        self.recovery.setEnabled(self.context is not None and self.table.chosen() is not None
                                 and self.source.currentData() == "diagnostic_managed")
        self.status.setText(self.text("diagnostic_count").format(count=len(self.rows)))

    def show_detail(self, *_):
        self.update_controls()
        row = self.table.chosen()
        if row:
            self.details({key: row[key] for key in ("sequence", "kind", "severity", "target", "task", "attempt", "payload")
                          if row[key] != ""})

    def focus_events(self, managed, subject, target=""):
        self.source.setCurrentIndex(self.source.findData("diagnostic_managed" if managed else "diagnostic_legacy"))
        self.category.setCurrentIndex(0)
        self.scope.setText(subject)
        self.target.setText(target)
        for field in (self.kind, self.since, self.transaction):
            field.clear()
        self.problems_only.setChecked(False)
        self.reload()

    def open_run(self):
        row = self.table.chosen()
        if row and self.source.currentData() == "diagnostic_managed":
            self.inspect_run(row["subject"], row["task"], row["target"], row["attempt"])

    def export(self):
        if not self.rows:
            return
        path, _ = QFileDialog.getSaveFileName(self, self.text("export_diagnostics"), "", "*.json")
        if path:
            rows, workspace, context = self.rows, self.workspace, self.context

            def save(_):
                output = Path(path).resolve()
                if (any(output.is_relative_to(root) for root in (workspace.meta, workspace.root / "artifacts"))
                        or (context and output in {context.database, context.interlock})):
                    raise ValueError("OUTPUT_OVERLAP")
                write_atomic(output, json.dumps({"schema": 1, "events": rows}, indent=2).encode("utf-8"))
                return {"file": str(output)}

            self.launch(save, self.details)
