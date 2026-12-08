"""Qt Widgets desktop. Blocking services run in a single owned worker thread."""

import argparse
import json
from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, Qt, Slot, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QTabWidget,
    QTreeWidgetItem,
    QWidget,
)

from uff_host.api import DeviceError, Rejected, Station
from .application.context import ApplicationController, ProjectInventory
from .application.navigation import ObjectKind, ObjectRef
from .application.devices import conflicting_targets, inspect_serial, scan, serial_ports
from .pages.devices import DeviceCenter
from .pages.diagnostics import DiagnosticsPage
from .pages.production import ProductionPage
from .pages.boards import BoardsPage
from .pages.history import HistoryPage
from .pages.firmware import FirmwarePage
from .pages.artifact_details import ArtifactDetails
from .runtime.operations import Operation, OperationManager
from .i18n import CAT, tr
from .projects import Projects
from .release_editor import ReleaseEditor
from .pages.deployments import DeploymentsPage
from .pages.deployment_review import DeploymentReview, single_review
from .shell import build_shell, add_page
from .style import sheet
from .widgets import Builder, Table
from .workspace import Workspace


class Window(QMainWindow):
    pages = ("overview", "devices", "firmware", "release_page", "deployments", "diagnostics", "history")

    def __init__(self, workspace, station=None, lang=None, native=None, *, deployment_binding=None):
        super().__init__()
        self.application = ApplicationController(workspace, station, native, deployment_binding)
        self.lang = lang or workspace.setting("language", "zh")
        self.dark = workspace.setting("theme", "dark") == "dark"
        self.translations, self.actions = [], {}
        self.operations = OperationManager(self.application, self)
        self.read_tasks = self.operations.queries
        self.tasks = self.operations.work
        self.operations.changed.connect(self.update_activity)
        self.operations.failed.connect(self.error)
        self.tasks.completed.connect(lambda: self.append("done"))
        self.tasks.event.connect(self.live_event)
        self.tasks.idle.connect(self.schedule_refresh)
        self.selection = None
        self.prechecked = None
        self.observation = None
        self.detail_value = None
        self.logs = []
        self.setWindowTitle("Universal Boot Studio")
        self.resize(1380, 860)
        self.objects = {}
        self._compact = False
        build_shell(self)
        for page in self.pages:
            layout = add_page(self, page)
            getattr(self, "make_" + page)(layout)
        self.translate()
        self.refresh()
        self.nav.setCurrentRow(0)
        self.setMinimumSize(850, 540)
        self.details(
            {
                "workspace": str(self.ws.root),
                "station": station.instance if station else "unconfigured",
                "targets": list(station.endpoints) if station else [],
                "inventory": len(self.ws.artifacts()),
            }
        )
        recent = self.ws.rows("select at,kind,data from events order by rowid desc limit 60")
        self.logs = [(e["at"][11:19], e["kind"], json.loads(e["data"])) for e in reversed(recent)]
        self.show_logs()
        for name, restore in (("geometry", self.restoreGeometry), ("layout", self.restoreState)):
            data = workspace.setting(name)
            if data:
                restore(QByteArray.fromBase64(data.encode()))
        self.update_activity()

    @property
    def projects(self):
        return self.application.current.projects

    @property
    def project_id(self):
        return self.application.current.project_id

    @property
    def ws(self):
        return self.application.current.workspace

    @property
    def s(self):
        return self.application.current.services

    def t(self, key):
        return tr(self.lang, key)

    def textbind(self, setter, key):
        self.translations.append((setter, key))
        setter(self.t(key))

    def label(self, key, name=None):
        label = QLabel()
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText)
        self.textbind(label.setText, key)
        if name:
            label.setObjectName(name)
        return label

    def button(self, key, action, primary=False):
        b = QPushButton()
        self.textbind(b.setText, key)
        b.clicked.connect(action)
        if primary:
            b.setObjectName("primary")
        operations = {
            "choose_station": Operation.CHANGE_CONTEXT, "start": Operation.DEVICE,
            "resume_action": Operation.DEVICE, "abort_action": Operation.DEVICE,
            "fleet_run": Operation.DEVICE, "preflight": Operation.DEVICE,
            "build": Operation.PROJECT_WRITE, "build_source": Operation.PROJECT_WRITE,
            "import": Operation.PROJECT_WRITE, "compose": Operation.PROJECT_WRITE,
            "build_release": Operation.PROJECT_WRITE,
        }
        if key in operations:
            self.actions[b] = operations[key]
        return b

    def row(self, layout, *items):
        row = QHBoxLayout()
        for item in items:
            row.addWidget(item)
        row.addStretch()
        layout.addLayout(row)

    def make_overview(self, l):
        self.station_label = QLabel()
        self.station_label.setObjectName("muted")
        l.addWidget(self.station_label)
        cards = QHBoxLayout()
        self.metrics = []
        for title in ("images", "targets", "pending"):
            card = QFrame()
            card.setObjectName("card")
            box = QVBoxLayout(card)
            box.setContentsMargins(15, 13, 15, 12)
            box.addWidget(self.label(title, "muted"))
            value = QLabel("0")
            value.setObjectName("metric")
            box.addWidget(value)
            self.metrics.append(value)
            cards.addWidget(card)
        l.addLayout(cards)
        l.addWidget(self.label("recent", "section"))
        self.recent = Table(["target", "state", "updated"], self.t)
        l.addWidget(self.recent)
        l.addWidget(self.label("inventory", "section"))
        self.library = Table(["name", "kind", "size", "digest"], self.t)
        l.addWidget(self.library)
        self.library.clicked.connect(lambda _: self.details(self.library.chosen()))
        self.recent.clicked.connect(lambda _: self.details(json.loads(self.recent.chosen()["plan"])))

    def make_firmware(self, l):
        self.firmware_page = FirmwarePage(self.t, self.textbind, self.button, lambda: self.s, self.launch_compute,
                                          self.build_dialog, self.import_dialog, self.artifact_view,
                                          self.export_artifact, self.source_builder)
        l.addWidget(self.firmware_page)

    def make_release_page(self, l):
        l.addWidget(self.label("fleet_note", "muted"))
        self.row(
            l,
            self.button("compose", self.compose_release, True),
            self.button("build_release", self.release_dialog),
            self.button("import", self.import_dialog),
        )
        self.releases = Table(["name", "size", "digest"], self.t)
        l.addWidget(self.releases, 1)
        self.release_evidence = ArtifactDetails(self.t, self.textbind, release=True)
        l.addWidget(self.release_evidence, 2)
        self.releases.selectionModel().currentChanged.connect(lambda *_: self.release_evidence.clear_evidence())
        self.fleet_bind = QCheckBox()
        self.textbind(self.fleet_bind.setText, "fleet_ack")
        l.addWidget(self.fleet_bind)
        self.fleet_action = self.button("fleet_run", self.run_fleet)
        self.row(l, self.button("verify_release", self.release_view),
                 self.button("export_manifest", self.export_manifest), self.fleet_action)

    def make_devices(self, layout):
        self.device_tabs = QTabWidget()
        layout.addWidget(self.device_tabs, 1)
        self.device_center = DeviceCenter(self.t, self.textbind, self.button, self.load_station,
                                          self.probe, self.probe_all, self.details)
        self.endpoints = self.device_center.endpoints
        self.add_tab(self.device_tabs, self.device_center, "devices")
        freshness = QTimer(self.device_center)
        freshness.timeout.connect(self.device_center.refresh)
        freshness.start(1000)
        board = QWidget()
        self.make_boards(QVBoxLayout(board))
        self.add_tab(self.device_tabs, board, "boards")

    def add_tab(self, tabs, widget, key):
        index = tabs.addTab(widget, self.t(key))
        self.textbind(lambda title: tabs.setTabText(index, title), key)

    def make_diagnostics(self, layout):
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)
        self.diagnostics_page = DiagnosticsPage(self.t, self.textbind, self.button, self.launch_read,
                                                self.details, self.open_run_diagnostics)
        self.add_tab(tabs, self.diagnostics_page, "diagnostics")
        transport = QWidget()
        self.add_tab(tabs, transport, "diagnostic_transport")
        layout = QVBoxLayout(transport)
        layout.addWidget(self.label("serial", "section"))
        self.port = QComboBox()
        self.port.setEditable(True)
        self.baud = QComboBox()
        self.baud.addItems(["9600", "57600", "115200", "230400", "460800", "921600"])
        self.baud.setCurrentText("115200")
        self.row(layout, self.port, self.baud, self.button("ports", self.list_ports),
                 self.button("serial_probe", self.probe_serial))
        layout.addWidget(self.label("device_hint", "muted"))
        layout.addStretch()

    def make_upgrade(self, l):
        form = QFormLayout()
        self.target, self.image, self.pending = QComboBox(), QComboBox(), QComboBox()
        for key, box in (("target", self.target), ("image_pick", self.image), ("resume_job", self.pending)):
            form.addRow(self.label(key), box)
        self.target.currentIndexChanged.connect(self.clear_preflight)
        self.image.currentIndexChanged.connect(self.clear_preflight)
        self.pending.activated.connect(self.select_pending)
        l.addLayout(form)
        self.bind = QCheckBox()
        self.direct = QCheckBox()
        self.textbind(self.bind.setText, "bind")
        self.textbind(self.direct.setText, "direct_ack")
        l.addWidget(self.bind)
        l.addWidget(self.direct)
        self.row(
            l,
            self.button("preflight", self.preflight),
            self.button("start", lambda: self.review_update("start"), True),
            self.button("resume_action", lambda: self.review_update("resume")),
        )
        for key in ("received", "committed"):
            bar = QProgressBar()
            bar.setValue(0)
            setattr(self, "bar_" + key, bar)
            l.addWidget(self.label(key, "muted"))
            l.addWidget(bar)
        self.pause_btn = QPushButton()
        self.textbind(self.pause_btn.setText, "pause_action")
        self.pause_btn.clicked.connect(self.tasks.pause.set)
        self.row(l, self.pause_btn, self.button("abort_action", lambda: self.run_update("abort")))
        l.addStretch()

    def make_boards(self, l):
        self.boards_page = BoardsPage(self.t, self.textbind, self.launch, self.details)
        l.addWidget(self.boards_page)

    def make_history(self, l):
        self.history_page = HistoryPage(lambda: self.lang, lambda: self.ws, self.textbind,
                                        self.selected, self.launch_read)
        l.addWidget(self.history_page)

    def make_deployments(self, layout):
        self.deployment_tabs = QTabWidget()
        layout.addWidget(self.deployment_tabs, 1)
        self.deployments_page = DeploymentsPage(self.t, self.textbind, self.launch, self.confirm, self.details)
        self.tasks.idle.connect(self.deployments_page.idle)
        self.add_tab(self.deployment_tabs, self.deployments_page, "managed_deployment")
        single = QWidget()
        self.make_upgrade(QVBoxLayout(single))
        self.add_tab(self.deployment_tabs, single, "upgrade")
        self.production_page = ProductionPage(self.t, self.textbind, self.button, self.launch,
                                              self.launch_read, self.run_batch)
        self.add_tab(self.deployment_tabs, self.production_page, "production")

    def run_batch(self, **options):
        self.open_page("deployments", 0)
        self.deployments_page._start_session(**options)

    def navigate_to_row(self, row):
        if row >= 0:
            self.stack.setCurrentIndex(row)
            self.render_objects()

    def open_page(self, page, tab=None):
        self.nav.setCurrentRow(self.pages.index(page))
        if tab is not None:
            (self.device_tabs if page == "devices" else self.deployment_tabs).setCurrentIndex(tab)

    def render_objects(self):
        if not hasattr(self, "objects_tree"):
            return
        self.objects_tree.clear()
        term = self.find_object.text().strip().casefold()
        index = self.nav.currentRow()
        for page, rows in self.objects.items():
            if not term and (index < 0 or page != self.pages[index]):
                continue
            matches = [(title, data, ref) for title, data, ref in rows
                       if term in (title + " " + ref.key).casefold()]
            if not matches:
                continue
            root = QTreeWidgetItem(self.objects_tree, [self.t(page)])
            root.setFlags(root.flags() & ~Qt.ItemIsSelectable)
            for title, data, ref in matches:
                item = QTreeWidgetItem(root, [title])
                item.setData(0, Qt.UserRole, (ref, data))
            root.setExpanded(True)

    def open_first_object(self):
        group = self.objects_tree.topLevelItem(0)
        if group:
            self.open_object(group.child(0), 0)

    def open_object(self, item, _column):
        value = item.data(0, Qt.UserRole) if item is not None else None
        if not value:
            return
        self.route_object(*value)

    def route_object(self, ref, data=None):
        if ref.generation != self.application.current.generation:
            return
        self.selection = ref
        self.open_page(ref.kind.value)
        if ref.kind == ObjectKind.DEVICE:
            self.open_page("devices", 0)
            self.device_center.target(ref.key)
        elif ref.kind == ObjectKind.RUN:
            self.open_run_diagnostics(ref.key)
        elif ref.kind in {ObjectKind.ARTIFACT, ObjectKind.RELEASE, ObjectKind.JOB}:
            table = {ObjectKind.ARTIFACT: self.firmware_page.table,
                     ObjectKind.RELEASE: self.releases, ObjectKind.JOB: self.history_page.table}[ref.kind]
            key = "id" if ref.kind == ObjectKind.JOB else "digest"
            for index, row in enumerate(table.records.rows):
                if row[key] == ref.key:
                    table.selectRow(index)
                    break
            if data is not None:
                self.details(data)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() <= 1300 or event.size().height() <= 740
        if compact and not self._compact and hasattr(self, "events_dock"):
            self.inspect_dock.hide()
            self.events_dock.hide()
        self._compact = compact

    def translate(self):
        for fn, key in self.translations:
            fn(self.t(key))
        for n, key in enumerate(self.pages):
            self.nav.item(n).setText(self.t(key))
            self.nav.item(n).setToolTip(self.t(key))
            self.nav.item(n).setData(Qt.AccessibleTextRole, self.t(key))
        names = {row["id"]: row["name"] for row in self.projects.names()}
        project_name = names.get(self.project_id, self.t("project_default"))
        self.worklabel.setText(f"    {self.projects.root.root.name}   /   {project_name}")
        self.languages.setAccessibleName(self.t("language"))
        self.setStyleSheet(sheet(self.dark))
        from PySide6.QtCore import QLibraryInfo, QTranslator

        app = QApplication.instance()
        if hasattr(self, "qt_translator"):
            app.removeTranslator(self.qt_translator)
        self.qt_translator = QTranslator(self)
        if self.lang == "zh" and self.qt_translator.load(
            "qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)
        ):
            app.installTranslator(self.qt_translator)
        self.render_details()
        self.show_logs()
        self.deployments_page.translate()
        self.device_center.refresh()
        self.update_fleet_action()
        self.render_objects()

    def set_language(self):
        self.lang = self.languages.currentData()
        self.projects.root.configure("language", self.lang)
        self.translate()
        self.apply_inventory(self.inventory)

    def set_theme(self):
        self.dark = not self.dark
        self.projects.root.configure("theme", "dark" if self.dark else "light")
        self.setStyleSheet(sheet(self.dark))

    @property
    def worker(self):
        return self.tasks.active

    def show_activity(self):
        pending = len(self.tasks.waiting)
        message = self.t("working" if self.operations.active else "ready_ui")
        if pending:
            message += " · " + self.t("queued_count").format(count=pending)
        self.activity.setText(message + "   ")

    def update_activity(self):
        for action, operation in self.actions.items():
            action.setEnabled(self.operations.available(operation))
        self.pause_btn.setEnabled(bool(self.worker and self.worker.request.can_pause))
        self.production_page.busy = self.worker is not None
        self.production_page.update_controls()
        self.deployments_page.busy = self.worker is not None
        self.deployments_page.update_controls()
        self.show_activity()

    def launch(self, call, callback=None, *, can_pause=False, queueable=False):
        accepted = self.operations.submit(Operation.DEVICE, call, callback or self.details,
                                          queueable=queueable, can_pause=can_pause)
        if not accepted:
            self.statusBar().showMessage(self.t("close_busy"), 5000)
        return accepted

    def launch_read(self, call, callback=None, *, queueable=False):
        return self.submit_independent(Operation.QUERY, call, callback, queueable=queueable)

    def launch_compute(self, call, callback=None, *, queueable=False):
        return self.submit_independent(Operation.COMPUTE, call, callback, queueable=queueable)

    def submit_independent(self, operation, call, callback=None, *, queueable=False):
        if self.operations.submit(operation, call, callback or self.details, queueable=queueable):
            return True
        self.statusBar().showMessage(self.t("working"), 3000)
        return False

    def open_run_diagnostics(self, run_id):
        from .runtime.dispatch import DispatchSession

        context = self.deployments_page.context
        if context:
            def show(frame):
                if self.deployments_page.context == context and self.deployments_page.session is None:
                    self.deployments_page.accept_frame(frame)
                    self.open_page("deployments", 0)
            self.launch_read(lambda _: DispatchSession.frame(context, run_id), show)

    def append(self, key, data=None):
        from datetime import datetime, timezone

        self.logs.append((datetime.now(timezone.utc).strftime("%H:%M:%S"), key, data or {}))
        self.logs = self.logs[-250:]
        self.show_logs()

    def show_logs(self):
        find = self.search.text().casefold()
        lines = [
            f"{at}   {self.t(k)}   {json.dumps(v, ensure_ascii=False) if v else ''}" for at, k, v in self.logs
        ]
        self.log.setPlainText("\n".join(x for x in lines if find in x.casefold()))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def details(self, value):
        self.detail_value = value
        self.render_details()
        self.inspect_dock.show()

    def render_details(self):
        def format_value(v, level=0):
            prefix = "  " * level
            if isinstance(v, dict):
                lines = []
                for k, x in v.items():
                    if isinstance(x, (dict, list)):
                        lines.extend([prefix + self.t(k), format_value(x, level + 1)])
                    else:
                        lines.append(prefix + self.t(k) + "   " + self.t(str(x)))
                return "\n".join(lines)
            if isinstance(v, list):
                return "\n".join(format_value(x, level) for x in v)
            return prefix + self.t(str(v))

        self.inspector.setPlainText(format_value(self.detail_value) if self.detail_value is not None else "")

    @Slot(str, object)
    def live_event(self, kind, data):
        if kind == "deployment_frame":
            self.deployments_page.accept_frame(data)
            return
        if kind == "deployment_command_error":
            self.error(data)
            return
        if kind in {"progress", "status"} and data.get("total"):
            for key in ("received", "committed"):
                bar = getattr(self, "bar_" + key)
                bar.setValue(int(100 * data[key] / data["total"]))
                bar.setFormat(f"{data[key]:,} / {data['total']:,} B  ·  %p%")
        if kind == "status":
            self.observation = data
        self.append(kind, data)

    @Slot(object)
    def error(self, exc):
        raw = str(exc)
        code = (
            raw
            if raw in CAT
            else "DENIED"
            if isinstance(exc, DeviceError)
            else "IO"
            if isinstance(exc, OSError)
            else "INVALID"
        )
        self.details({"error": code, "details": raw})
        self.append("error", {"code": code, "detail": raw})
        self.statusBar().showMessage(self.t(code), 12000)

    def selected(self, table):
        row = table.chosen()
        if not row:
            self.statusBar().showMessage(self.t("select"), 5000)
        return row

    @staticmethod
    def combo(box, entries):
        current = box.currentData()
        box.blockSignals(True)
        box.clear()
        for title, data in entries:
            box.addItem(title, data)
        index = box.findData(current)
        if index >= 0:
            box.setCurrentIndex(index)
        box.blockSignals(False)

    def refresh(self):
        self.apply_inventory(ProjectInventory.read(self.ws))

    def schedule_refresh(self):
        workspace = self.ws
        self.launch_read(lambda _: ProjectInventory.read(workspace), self.apply_inventory, queueable=True)

    def apply_inventory(self, inventory):
        self.inventory = inventory
        arts, sources, jobs, pending = inventory.artifacts, inventory.sources, inventory.jobs, inventory.pending
        station = self.s.station
        endpoints = station.endpoints if station else {}
        if station:
            self.station_badge.setText(station.instance)
        else:
            self.station_badge.setText(self.t("unconfigured"))
        generation = self.application.current.generation

        def reference(kind, key):
            return ObjectRef(kind, key, generation)

        self.objects = {
            "devices": [(n, None, reference(ObjectKind.DEVICE, n)) for n in endpoints],
            "firmware": [(a["name"], a, reference(ObjectKind.ARTIFACT, a["digest"]))
                         for a in arts if a["kind"] == "ufi"],
            "release_page": [(a["name"], a, reference(ObjectKind.RELEASE, a["digest"]))
                             for a in arts if a["kind"] == "ufr"],
            "history": [(j["target"] + " · " + j["id"][:10], j, reference(ObjectKind.JOB, j["id"])) for j in jobs],
        }
        self.render_objects()
        self.station_label.setText(
            self.t("station") + "   /   " + (station.instance if station else self.t("unconfigured"))
        )
        for widget, value in zip(self.metrics, (len(arts), len(endpoints), len(pending))):
            widget.setText(str(value))
        self.recent.replace(jobs[:8])
        self.history_page.table.replace(jobs)
        self.library.replace(arts[:8])
        self.firmware_page.set_images(arts)
        self.firmware_page.set_sources(sources)
        release_artifacts = [a for a in arts if a["kind"] == "ufr"]
        if release_artifacts != self.releases.records.rows:
            self.releases.replace(release_artifacts)
        context = self.application.dispatch()
        self.deployments_page.configure(context, release_artifacts)
        self.diagnostics_page.configure(self.ws, context)
        self.production_page.configure(context, station, arts)
        self.update_fleet_action()
        self.device_center.configure(station)
        self.combo(self.target, [(n, n) for n in endpoints])
        self.combo(
            self.image,
            [(a["name"] + "  ·  " + a["digest"][:10], a["digest"]) for a in arts if a["kind"] == "ufi"],
        )
        self.combo(
            self.pending,
            [("—", None)]
            + [
                (j["target"] + " · " + self.t(j["state"]) + " · " + j["id"][:10], j["id"])
                for j in pending
                if json.loads(j["plan"]).get("kind") != "fleet"
            ],
        )
        self.show_activity()

    def load_station(self):
        if not self.operations.available(Operation.CHANGE_CONTEXT):
            self.error(Rejected("BUSY"))
            return
        p, _ = QFileDialog.getOpenFileName(self, self.t("choose_station"), "", "*.json")
        if p:
            try:
                self.application.open_station(p)
                self.station_changed()
            except Exception as exc:
                self.error(exc)

    def choose_native(self):
        if not self.operations.available(Operation.CHANGE_CONTEXT):
            self.error(Rejected("BUSY"))
            return
        p, _ = QFileDialog.getOpenFileName(self, self.t("select_native"))
        if p:
            self.application.set_native(p)
            self.station_changed()

    def station_changed(self):
        self.selection = None
        self.detail_value = None
        self.observation = None
        self.inspector.clear()
        self.clear_preflight()
        self.refresh()

    def activate_project(self, projects, project_id):
        if self.worker:
            raise Rejected("BUSY")
        self.application.activate(projects, project_id)
        self.project_changed()

    def project_changed(self):
        recent = self.ws.rows("select at,kind,data from events order by rowid desc limit 60")
        logs = [(e["at"][11:19], e["kind"], json.loads(e["data"])) for e in reversed(recent)]
        self.logs, self.detail_value, self.observation = logs, None, None
        self.selection = None
        self.fleet_bind.setChecked(False)
        self.clear_preflight()
        self.inspector.clear()
        self.translate()
        self.apply_inventory(ProjectInventory([], [], [], []))
        self.schedule_refresh()

    def switch_workspace(self):
        if not self.operations.available(Operation.CHANGE_CONTEXT):
            self.error(Rejected("BUSY"))
            return
        path = QFileDialog.getExistingDirectory(self, self.t("select_workspace"))
        if path:
            try:
                self.application.open_workspace(path)
                self.project_changed()
            except Exception as exc:
                self.error(exc)

    def select_project(self):
        if not self.operations.available(Operation.CHANGE_CONTEXT):
            self.error(Rejected("BUSY"))
            return
        choices = [(Projects.DEFAULT, self.t("project_default"))]
        choices.extend((row["id"], row["name"]) for row in self.projects.names())
        labels = [f"{name} ({project_id})" for project_id, name in choices]
        index = next(i for i, (key, _) in enumerate(choices) if key == self.project_id)
        selected, ok = QInputDialog.getItem(self, self.t("select_project"), self.t("project"),
                                            labels, index, False)
        if ok:
            project_id = choices[labels.index(selected)][0]
            if project_id != self.project_id:
                try:
                    self.activate_project(self.projects, project_id)
                except Exception as exc:
                    self.error(exc)

    def new_project(self):
        if not self.operations.available(Operation.CHANGE_CONTEXT):
            self.error(Rejected("BUSY"))
            return
        name, ok = QInputDialog.getText(self, self.t("new_project"), self.t("project_name"))
        if ok:
            try:
                project_id = self.projects.create(name)
                self.activate_project(self.projects, project_id)
            except Exception as exc:
                self.error(exc)

    def import_dialog(self):
        p, _ = QFileDialog.getOpenFileName(
            self, self.t("import"), "", "*.ufi *.ufr *.bin *.hex *.ihex *.elf *.axf"
        )
        if p:
            importer = self.s.import_artifact if Path(p).suffix.lower() in {".ufi", ".ufr"} else self.ws.import_source
            self.launch(lambda _: {"digest": importer(p)})

    def source_builder(self, source):
        if source is None:
            self.statusBar().showMessage(self.t("select"), 5000)
            return
        self.build_dialog(source)

    def build_dialog(self, source=None):
        dlg = Builder(self.t, self, source_name=source["name"] if source else None)
        if dlg.exec() == QDialog.Accepted:
            try:
                args = dlg.values()
                build = ((lambda: self.s.build_source(source, *args[1:])) if source
                         else (lambda: self.s.build(*args)))
                self.launch(lambda _: {"digest": build()})
            except ValueError as exc:
                self.error(exc)

    def artifact_view(self, auth):
        row = self.selected(self.firmware_page.table)
        if row:
            pub = None
            if auth:
                pub, _ = QFileDialog.getOpenFileName(self, self.t("public"))
                if not pub:
                    return
            def show(data):
                if self.firmware_page.table.chosen() == row:
                    self.firmware_page.evidence.show_data(row, data)
                self.details(data)
            tools = self.s.tools
            self.launch_read(lambda _: tools.firmware_details(row["digest"], pub), show)

    def export_artifact(self):
        row = self.selected(self.firmware_page.table)
        if row:
            dest, _ = QFileDialog.getSaveFileName(self, self.t("export"), row["name"], "*.ufi")
            if dest:
                tools = self.s.tools
                self.launch_read(lambda _: tools.export_image(row["digest"], dest))

    def compose_release(self):
        if not self.s.station:
            self.error(Rejected("STATION"))
            return
        images = [a for a in self.inventory.artifacts if a["kind"] == "ufi"]
        dialog = ReleaseEditor(self.t, images, list(self.s.station.endpoints), self)
        if dialog.exec() == QDialog.Accepted:
            try:
                params = dialog.values()
                self.launch(lambda _: {"digest": self.s.compose(*params)})
            except ValueError as exc:
                self.error(exc)

    def release_dialog(self):
        spec, _ = QFileDialog.getOpenFileName(self, self.t("release_spec"), "", "*.json")
        if not spec:
            return
        key, _ = QFileDialog.getOpenFileName(self, self.t("signing"))
        if key:
            key_id, ok = QInputDialog.getInt(self, self.t("release_key"), self.t("key_id"), 9, 0, 2147483647)
            if ok:
                self.launch(lambda _: {"digest": self.s.release(spec, key_id, key)})

    def release_view(self):
        row = self.selected(self.releases)
        if row:
            def show(data):
                if self.releases.chosen() == row:
                    self.release_evidence.show_data(row, data)
                self.details(data)
            tools = self.s.tools
            self.launch_read(lambda _: tools.inspect(row["digest"], "ufr"), show)

    def export_manifest(self):
        row = self.selected(self.releases)
        if not row:
            return
        dest, _ = QFileDialog.getSaveFileName(self, self.t("export_manifest"), row["name"] + ".json", "*.json")
        if dest:
            tools = self.s.tools
            self.launch_read(lambda _: tools.export_manifest(row["digest"], dest))

    def update_fleet_action(self):
        managed = self.deployments_page.context is not None
        self.fleet_bind.setVisible(not managed)
        self.fleet_action.setText(self.t("open_deployments" if managed else "fleet_run"))

    def run_fleet(self):
        row = self.selected(self.releases)
        if row:
            if self.deployments_page.context is not None:
                self.deployments_page.select_release(row["digest"])
                self.open_page("deployments", 0)
                return
            bound = self.fleet_bind.isChecked()
            self.fleet_bind.setChecked(False)
            self.launch(
                lambda _: {"state": "success" if self.s.fleet(row["digest"], bound, _) else "waiting"}
            )

    def probe(self):
        row = self.selected(self.endpoints)
        if row:
            self.observe_targets((row["target"],))

    def probe_all(self):
        if self.s.station is not None:
            self.observe_targets(tuple(self.s.station.endpoints))

    def observe_targets(self, targets):
        station = self.s.require_station()

        def project(samples):
            self.device_center.apply(station, samples)
            if self.prechecked and any(
                    row.target == self.prechecked["target"] and row.phase != "device_online" for row in samples):
                self.clear_preflight()

        self.launch_read(lambda _: scan(station, targets), project)

    def list_ports(self):
        self.launch_read(lambda _: serial_ports(),
                    lambda ports: self.combo(self.port, [(p, p) for p in ports]))

    def probe_serial(self):
        port, baud = self.port.currentText().strip(), int(self.baud.currentText())
        self.launch_read(lambda _: inspect_serial(port, baud))

    def clear_preflight(self):
        self.prechecked = None
        self.bind.setChecked(False)
        self.direct.setChecked(False)
        for bar in (self.bar_received, self.bar_committed):
            bar.setValue(0)
            bar.setFormat("%p%")

    def select_pending(self):
        job = self.pending.currentData()
        if job:
            plan = json.loads(self.ws.job(job)["plan"])
            self.target.setCurrentIndex(self.target.findData(plan["target"]))
            self.image.setCurrentIndex(self.image.findData(plan["digest"]))
        self.clear_preflight()

    def preflight(self):
        target, digest = self.target.currentData(), self.image.currentData()
        if not target or not digest:
            self.error(Rejected("STATION" if not target else "FORMAT"))
            return
        if self.s.station is not None and target in conflicting_targets(self.s.station):
            self.error(Rejected("DEVICE_ENDPOINT_CONFLICT"))
            return
        self.clear_preflight()

        def ready(data):
            if (self.target.currentData(), self.image.currentData()) != (target, digest):
                return
            self.prechecked = data
            self.details(data)
            self.append("ready_check")

        self.launch(lambda _: self.s.preview(target, digest), ready)

    def confirm(self, key):
        box = QMessageBox(self)
        box.setWindowTitle(self.t("operation"))
        box.setText(self.t(key))
        yes = box.addButton(self.t("yes"), QMessageBox.AcceptRole)
        back = box.addButton(self.t("no"), QMessageBox.RejectRole)
        box.setDefaultButton(back)
        box.exec()
        return box.clickedButton() is yes

    def review_update(self, operation):
        if not self.prechecked:
            self.statusBar().showMessage(self.t("preflight"), 8000)
            return
        job = self.pending.currentData() if operation == "resume" else None
        if operation == "resume" and not job:
            self.error(Rejected("NO_JOB"))
            return
        review = DeploymentReview(self.t, single_review(self.prechecked, operation, job),
                                  ask_operator=False, parent=self)
        if review.exec() == QDialog.Accepted:
            self.run_update(operation)

    def run_update(self, op):
        if not self.prechecked:
            self.statusBar().showMessage(self.t("preflight"), 8000)
            return
        job = None if op == "start" else self.pending.currentData()
        if op != "start" and not job:
            self.error(Rejected("NO_JOB"))
            return
        if op == "abort" and not self.confirm("abort_warn"):
            return
        expected = self.prechecked
        target, digest = self.target.currentData(), self.image.currentData()
        binding, direct = self.bind.isChecked(), self.direct.isChecked()
        if not binding or (expected["capabilities"]["strategy"] == "DIRECT" and not direct):
            self.error(Rejected("BINDING" if not binding else "DIRECT"))
            return
        self.clear_preflight()
        self.launch(
            lambda notify: self.s.run(
                target,
                digest,
                binding=binding,
                direct=direct,
                resume=job,
                expected=expected,
                pause=self.tasks.pause.is_set,
                notify=notify,
                operation="abort" if op == "abort" else "upgrade",
            ),
            lambda data: self.details({"state": data["state"], "job": data["id"]}),
            can_pause=op != "abort",
        )

    def closeEvent(self, event):
        if self.operations.active:
            event.ignore()
            self.statusBar().showMessage(self.t("close_busy"), 10000)
            return
        for key, data in (("geometry", self.saveGeometry()), ("layout", self.saveState())):
            self.projects.root.configure(key, bytes(data.toBase64()).decode())
        event.accept()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Universal Boot Studio")
    parser.add_argument("--workspace", type=Path, default=Path.cwd() / "boot-workspace")
    parser.add_argument("--lang", choices=["zh", "en"])
    parser.add_argument("--station", type=Path, help="Operator-registered station JSON")
    parser.add_argument("--native", type=Path, help="Trusted local Core uff_native executable")
    parser.add_argument("--station-store", type=Path, help="Existing Native deployment Station Store")
    parser.add_argument("--interlock-file", type=Path, help="File-backed Native interlock for this station")
    parser.add_argument("--station-revision", type=int, default=1, help="Registered Native station revision")
    parser.add_argument("--deployment-project-id", help="Project ID used by the prior Native Host CLI run")
    args = parser.parse_args(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Universal Boot Studio")
    try:
        station = Station(args.station, args.native) if args.station else None
        binding = (args.station_store, args.interlock_file, args.station_revision, args.deployment_project_id)
        win = Window(Workspace(args.workspace), station, args.lang, args.native, deployment_binding=binding)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"Universal Boot Studio · {exc}\n")
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
