"""Read-only signed and raw artifact evidence rendered as explicit views."""

import json

from PySide6.QtWidgets import QPlainTextEdit, QTabWidget

from ..widgets import Table


class ArtifactDetails(QTabWidget):
    def __init__(self, text, bind, *, release=False):
        super().__init__()
        self.text, self.release = text, release
        self.manifest = QPlainTextEdit()
        self.manifest.setReadOnly(True)
        self.summary = Table(["field", "value"], text)
        if release:
            self.secondary = Table(["name", "version", "requires", "digest"], text)
        else:
            self.secondary = QPlainTextEdit()
            self.secondary.setReadOnly(True)
        for widget, key in ((self.summary, "artifact_overview"),
                            (self.secondary, "signed_dependencies" if release else "payload_preview"),
                            (self.manifest, "manifest")):
            index = self.addTab(widget, "")
            bind(lambda label, i=index: self.setTabText(i, label), key)

    def show_data(self, row, data):
        if self.release:
            manifest = data["manifest"]
            components = {item["name"]: item for item in manifest["components"]}
            ordered = [components[name] for name in data["order"]]
            self.secondary.replace([dict(c, digest=c["sha256"],
                                         requires=json.dumps(c["requires"], ensure_ascii=False))
                                    for c in ordered])
            summary = {**row, **{k: manifest[k] for k in ("fleet", "version", "sequence")},
                       "manifest_digest": data["manifest_digest"], "verification": "release_verified"}
        else:
            manifest = {k: v for k, v in data.items() if k not in {"payload_preview", "verification"}}
            self.secondary.setPlainText(data.get("payload_preview", ""))
            summary = {**row, **{k: data[k] for k in ("verification", "version", "payload_size") if k in data}}
        self.summary.replace([{"field": self.text(k), "value": self.text(str(v))} for k, v in summary.items()])
        self.manifest.setPlainText(json.dumps(manifest, indent=2, ensure_ascii=False) if manifest else "")

    def clear_evidence(self):
        self.summary.replace([])
        self.manifest.clear()
        if self.release:
            self.secondary.replace([])
        else:
            self.secondary.clear()
