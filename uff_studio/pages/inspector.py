"""Structured evidence shared by the object inspector and the deployment review."""

from dataclasses import dataclass
from enum import Enum
import json
from collections.abc import Mapping

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QPlainTextEdit, QTabWidget, QTreeWidget, QTreeWidgetItem


class EvidenceKind(str, Enum):
    GENERAL = "detail"
    DEVICE = "device_overview"
    ARTIFACT = "artifact_overview"
    RELEASE = "release_page"
    DEPLOYMENT = "managed_deployment"
    TARGETS = "review_targets"
    PREFLIGHT = "review_preflight"


@dataclass(frozen=True, slots=True)
class Inspection:
    kind: EvidenceKind
    evidence: object

    def sections(self):
        fields = self.evidence
        if not isinstance(fields, Mapping):
            return ((self.kind.value, fields),)
        groups = {
            EvidenceKind.DEVICE: (("registered_target", ("registered_target", "connection_state", "observed_at")),
                                  ("device_security", ("observation_scope", "reason")),
                                  ("device_observation", ("observation",))),
            EvidenceKind.ARTIFACT: (("artifact_overview", ("name", "digest", "kind", "size", "version")),
                                    ("artifact_verification", ("verification", "manifest_digest", "key_id"))),
            EvidenceKind.RELEASE: (("artifact_verification", ("manifest_digest", "verification")),
                                   ("manifest", ("manifest",)), ("signed_dependencies", ("order",))),
            EvidenceKind.DEPLOYMENT: (("run_identity", ("run_id", "plan_digest", "station_id", "task", "device", "attempt")),
                                      ("run_evidence", ("state", "hold", "review", "policy", "permissions")),
                                      ("tasks_view", ("tasks",))),
            EvidenceKind.TARGETS: (("station", ("station", "station_revision", "instance", "endpoint")),
                                   ("devices", ("devices", "target", "identity", "uid", "fixture_labels"))),
            EvidenceKind.PREFLIGHT: (("review_preflight", ("preflight", "verified_devices", "admission")),
                                    ("run_evidence", ("observed", "capabilities"))),
        }.get(self.kind, ())
        result, remaining = [], dict(fields)
        for title, keys in groups:
            values = {key: remaining.pop(key) for key in keys if key in remaining and remaining[key] is not None}
            if values:
                result.append((title, values))
        if remaining:
            result.append(("additional_evidence" if result else self.kind.value, remaining))
        return tuple(result)


class EvidenceView(QTabWidget):
    def __init__(self):
        super().__init__()
        self.structure = QTreeWidget()
        self.structure.setHeaderLabels(["", ""])
        self.structure.setAlternatingRowColors(True)
        self.structure.setUniformRowHeights(True)
        self.structure.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.structure.setColumnWidth(0, 185)
        self.structure.header().setStretchLastSection(True)
        self.raw = QPlainTextEdit()
        self.raw.setReadOnly(True)
        self.addTab(self.structure, "")
        self.addTab(self.raw, "")
        self.summary = ""

    def display(self, document, text):
        self.clear_evidence()
        self.setTabText(0, text("evidence_fields"))
        self.setTabText(1, text("evidence_raw"))
        self.structure.setHeaderLabels([text("field"), text("value")])
        if document.evidence is None:
            return
        lines = []

        def add(parent, label, value):
            title = text(str(label))
            is_group = isinstance(value, (Mapping, list, tuple)) and bool(value)
            display = "" if is_group else text(str(value)) if value is not None else "—"
            item = QTreeWidgetItem(parent, [title, display])
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            item.setToolTip(1, display)
            lines.append(f"{title}  {display}")
            if isinstance(value, Mapping):
                for child_key, child in value.items():
                    add(item, child_key, child)
            elif isinstance(value, (tuple, list)):
                for index, child in enumerate(value, start=1):
                    if isinstance(child, Mapping):
                        name = child.get("name") or child.get("id") or child.get("device_id") or index
                        add(item, name, child)
                    else:
                        add(item, child if child is not None else index, None)

        self.structure.setUpdatesEnabled(False)
        try:
            for title, values in document.sections():
                add(self.structure, title, values[title] if isinstance(values, Mapping)
                    and list(values) == [title] else values)
            self.structure.expandToDepth(1)
        finally:
            self.structure.setUpdatesEnabled(True)
        self.summary = "\n".join(lines)
        self.raw.setPlainText(json.dumps(document.evidence, indent=2, ensure_ascii=False, default=str))

    def clear_evidence(self):
        self.structure.clear()
        self.raw.clear()
        self.summary = ""

    def toPlainText(self):
        return self.summary
