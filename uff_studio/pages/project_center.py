"""Project-owned expected configuration, with inspectable immutable revisions."""

import json
from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QInputDialog, QVBoxLayout, QWidget
from ..files import write_atomic
from ..widgets import Table


class ProjectCenter(QWidget):
    def __init__(self, text, button, workspace, launch, read, details, refresh):
        super().__init__()
        self.text, self.workspace, self.launch, self.read = text, workspace, launch, read
        self.details, self.refresh = details, refresh
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout()
        for key, command in (("profile_import", self.import_file), ("profile_export", self.export_file),
                             ("profile_copy", self.copy), ("profile_diff", self.compare)):
            actions.addWidget(button(key, command))
        actions.addStretch()
        layout.addLayout(actions)
        self.table = Table(["kind", "id", "revision", "digest"], text)
        self.table.activated.connect(self.inspect)
        layout.addWidget(self.table)

    def submit(self, operation):
        self.launch(lambda _: operation(), lambda _: self.refresh())

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, self.text("profile_import"), "", "*.json")
        if path:
            catalog = self.workspace().engineering
            def save():
                with Path(path).open("rb") as stream:
                    contents = stream.read(1024 * 1024 + 1)
                if len(contents) > 1024 * 1024:
                    raise ValueError("PROFILE_SCHEMA")
                return catalog.save(json.loads(contents))
            self.submit(save)

    def export_file(self):
        row = self.table.chosen()
        if row:
            path, _ = QFileDialog.getSaveFileName(self, self.text("profile_export"), row["id"] + ".json", "*.json")
            if path:
                catalog = self.workspace().engineering
                self.read(lambda _: write_atomic(Path(path), json.dumps(catalog.document(row["digest"]),
                                     indent=2, ensure_ascii=False).encode()), lambda _: None)

    def copy(self):
        row = self.table.chosen()
        if row:
            name, ok = QInputDialog.getText(self, self.text("profile_copy"), self.text("id"))
            if ok:
                catalog = self.workspace().engineering
                self.submit(lambda: catalog.save(dict(catalog.document(row["digest"]), id=name, revision=1)))

    def inspect(self, *_):
        row = self.table.chosen()
        if row:
            catalog = self.workspace().engineering
            self.read(lambda _: catalog.document(row["digest"]), self.details)

    def compare(self):
        row = self.table.chosen()
        if row:
            versions = [r for r in self.table.records.rows if (r["kind"], r["id"]) == (row["kind"], row["id"])
                        and r["revision"] < row["revision"]]
            if versions:
                catalog = self.workspace().engineering
                def difference(_):
                    a, b = catalog.document(versions[0]["digest"]), catalog.document(row["digest"])
                    return {key: {"before": a.get(key), "after": b.get(key)} for key in sorted(a.keys() | b.keys())
                            if a.get(key) != b.get(key)}
                self.read(difference, self.details)
            else:
                self.details({"revision": row["revision"], "previous_revision": None})
