"""Read and export the selected persisted job in the current workspace."""
import json
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..files import write_atomic
from ..i18n import tr
from ..widgets import Table, report_html


class HistoryPage(QWidget):
    def __init__(self, language, workspace, bind, select, submit):
        super().__init__()
        self.language = language
        self.workspace = workspace
        self.select = select
        self.submit = submit
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = Table(["target", "job", "state", "updated"], lambda key: tr(language(), key))
        layout.addWidget(self.table)
        controls = QHBoxLayout()
        for key, action in (("detail", self.detail), ("report", self.export)):
            button = QPushButton()
            bind(button.setText, key)
            button.clicked.connect(action)
            controls.addWidget(button)
        controls.addStretch()
        layout.addLayout(controls)

    def detail(self):
        row = self.select(self.table)
        if row:
            store, job = self.workspace(), row["id"]
            self.submit(lambda _: store.report(job), queueable=True)

    def export(self):
        row = self.select(self.table)
        if not row:
            return
        store, job, lang = self.workspace(), row["id"], self.language()
        path, _ = QFileDialog.getSaveFileName(self, tr(lang, "report"),
                                              str(store.root / "reports" / (job + ".html")),
                                              "*.html;;*.json")
        if path:
            def write(_):
                data = store.report(job)
                text = (json.dumps(data, indent=2, ensure_ascii=False)
                        if path.lower().endswith(".json") else report_html(data, lang))
                write_atomic(Path(path), text.encode("utf-8"))
                return {"file": path}

            self.submit(write, queueable=True)
