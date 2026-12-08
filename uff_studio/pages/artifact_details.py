"""Read-only signed and raw artifact evidence rendered as explicit views."""

import json
from types import SimpleNamespace
from operator import itemgetter

from PySide6.QtWidgets import QPlainTextEdit, QScrollArea, QTabWidget
from uff_host.deployment.models import Task, TaskDependency

from ..widgets import Table
from .deployment_views import PlanGraph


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
        tabs = [(self.summary, "artifact_overview"),
                (self.secondary, "signed_dependencies" if release else "payload_preview")]
        if release:
            self.members = ()
            self.matrix = Table(["target", "running_version", "version", "security_counter", "state", "observed_at"], text)
            tabs.append((self.matrix, "release_matrix"))
            self.graph = PlanGraph(text)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(self.graph)
            tabs.append((scroll, "dag_view"))
        tabs.append((self.manifest, "manifest"))
        for widget, key in tabs:
            index = self.addTab(widget, "")
            bind(lambda label, i=index: self.setTabText(i, label), key)

    def show_data(self, row, data, *, observations=None):
        if self.release:
            manifest = data["manifest"]
            components = {item["name"]: item for item in manifest["components"]}
            ordered = [components[name] for name in data["order"]]
            self.members = ordered
            self.refresh_matrix(observations or {})
            self.secondary.replace([dict(c, digest=c["sha256"],
                                         requires=json.dumps(c["requires"], ensure_ascii=False))
                                    for c in ordered])
            tasks = tuple(Task(c["name"], c["name"], dependencies=tuple(
                TaskDependency(target) for target in c["requires"])) for c in ordered)
            self.graph.show_plan(SimpleNamespace(tasks=tasks), {task.id: "release_verified" for task in tasks})
            summary = {**row, **{k: manifest[k] for k in ("fleet", "version", "sequence")},
                       "manifest_digest": data["manifest_digest"], "verification": "release_verified"}
        else:
            manifest = {k: v for k, v in data.items() if k not in {"payload_preview", "verification"}}
            self.secondary.setPlainText(data.get("payload_preview", ""))
            summary = {**row, **{k: data[k] for k in ("verification", "version", "payload_size") if k in data}}
        self.summary.replace([{"field": self.text(k), "value": self.text(str(v))} for k, v in summary.items()])
        self.manifest.setPlainText(json.dumps(manifest, indent=2, ensure_ascii=False) if manifest else "")

    def refresh_matrix(self, observations):
        rows = []
        for member in self.members:
            sample = observations.get(member["name"])
            live = sample.data.get("running_image") if sample and sample.state() == "device_online" else None
            state = "device_unknown"
            if live:
                fields = ("version", "manifest_digest", "security_counter")
                state = "image_matches" if all(live.get(k) == member[k] for k in fields) else "image_differs"
            rows.append(dict(target=member["name"], running_version=live["version"] if live else "—",
                             version=member["version"], security_counter=member["security_counter"],
                             state=state, observed_at=sample.at if sample else "—"))
        self.matrix.sync(rows, itemgetter("target"))

    def clear_evidence(self):
        self.summary.replace([])
        self.manifest.clear()
        if self.release:
            self.members = ()
            self.matrix.replace([])
            self.secondary.replace([])
            self.graph.clear()
        else:
            self.secondary.clear()
