"""Qt Widgets desktop. Blocking services run in a single owned worker thread."""

import argparse
import json
from pathlib import Path
import sys
import threading

from PySide6.QtCore import QByteArray, Qt, QThread, Signal, Slot
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from uff_host.api import DeviceError, Endpoint, Rejected, Station, query, resource_lock
from uff_tools.api import board_profile, reference_boards
from .i18n import CAT, tr
from .release_editor import ReleaseEditor
from .service import Services
from .style import sheet
from .widgets import Builder, Table, report_html
from .workspace import Workspace


class Task(QThread):
    result = Signal(object)
    failed = Signal(object)
    event = Signal(str, object)

    def __init__(self, call, parent):
        super().__init__(parent)
        self.call = call

    def run(self):
        try:
            value = self.call(self.event.emit)
        except Exception as exc:
            self.failed.emit(exc)
        else:
            self.result.emit(value)


class Window(QMainWindow):
    pages = ("overview", "firmware", "release_page", "devices", "upgrade", "boards", "history")

    def __init__(self, workspace, station=None, lang=None, native=None):
        super().__init__()
        self.ws, self.s = workspace, Services(workspace, station)
        self.native = native
        self.lang = lang or workspace.setting("language", "zh")
        self.dark = workspace.setting("theme", "light") == "dark"
        self.translations, self.actions = [], []
        self.worker = self.callback = None
        self.pause = threading.Event()
        self.prechecked = None
        self.observation = None
        self.detail_value = None
        self.logs = []
        self.setWindowTitle("Universal Boot Studio")
        self.resize(1380, 860)
        self._shell()
        for page in self.pages:
            layout = self.page(page)
            getattr(self, "make_" + page)(layout)
        self.translate()
        self.refresh()
        self.nav.setCurrentRow(0)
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
        self.busy(False)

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
        self.actions.append(b)
        return b

    def row(self, layout, *items):
        row = QHBoxLayout()
        for item in items:
            row.addWidget(item)
        row.addStretch()
        layout.addLayout(row)

    def _shell(self):
        center = QWidget()
        root = QHBoxLayout(center)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(188)
        left = QVBoxLayout(rail)
        left.setContentsMargins(11, 24, 11, 15)
        brand = QLabel("Universal Boot")
        brand.setObjectName("brand")
        left.addWidget(brand)
        left.addWidget(self.label("studio", "brandSub"))
        left.addSpacing(22)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.addItems(list(self.pages))
        left.addWidget(self.nav)
        self.stack = QStackedWidget()
        root.addWidget(rail)
        root.addWidget(self.stack, 1)
        self.setCentralWidget(center)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)

        bar = QToolBar()
        bar.setObjectName("workspaceBar")
        bar.setMovable(False)
        self.addToolBar(bar)
        self.worklabel = QLabel()
        bar.addWidget(self.worklabel)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bar.addWidget(spacer)
        self.languages = QComboBox()
        self.languages.addItem("简体中文", "zh")
        self.languages.addItem("English", "en")
        self.languages.setCurrentIndex(self.languages.findData(self.lang))
        self.languages.currentIndexChanged.connect(self.set_language)
        bar.addWidget(self.languages)
        theme = QPushButton()
        self.textbind(theme.setText, "theme")
        theme.clicked.connect(self.set_theme)
        bar.addWidget(theme)

        self.inspect_dock = QDockWidget()
        self.inspect_dock.setObjectName("inspector")
        self.textbind(self.inspect_dock.setWindowTitle, "inspector")
        self.inspector = QPlainTextEdit()
        self.inspector.setReadOnly(True)
        self.inspect_dock.setWidget(self.inspector)
        self.addDockWidget(Qt.RightDockWidgetArea, self.inspect_dock)
        self.resizeDocks([self.inspect_dock], [300], Qt.Horizontal)

        dock = QDockWidget()
        dock.setObjectName("events")
        self.textbind(dock.setWindowTitle, "log")
        holder = QWidget()
        body = QVBoxLayout(holder)
        self.search = QLineEdit()
        self.textbind(self.search.setPlaceholderText, "search")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(250)
        body.addWidget(self.search)
        body.addWidget(self.log)
        self.search.textChanged.connect(self.show_logs)
        dock.setWidget(holder)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)
        self.resizeDocks([dock], [146], Qt.Vertical)
        menu = self.menuBar().addMenu("")
        self.textbind(menu.setTitle, "workspace")
        for key, fn in (
            ("select_workspace", self.switch_workspace),
            ("choose_station", self.load_station),
            ("select_native", self.choose_native),
        ):
            a = menu.addAction("")
            self.textbind(a.setText, key)
            a.triggered.connect(fn)
            self.actions.append(a)
        self.refresh_action = menu.addAction("")
        self.textbind(self.refresh_action.setText, "refresh")
        self.refresh_action.setShortcut(QKeySequence.Refresh)
        self.refresh_action.triggered.connect(self.refresh)
        view = self.menuBar().addMenu("")
        self.textbind(view.setTitle, "settings")
        view.addAction(self.inspect_dock.toggleViewAction())
        view.addAction(dock.toggleViewAction())
        self.activity = QLabel()
        self.statusBar().addPermanentWidget(self.activity)
        self.setDockNestingEnabled(True)

    def page(self, name):
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 19, 24, 16)
        layout.setSpacing(12)
        layout.addWidget(self.label(name, "title"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(page)
        self.stack.addWidget(scroll)
        return layout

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
        self.row(l, self.button("build", self.build_dialog, True), self.button("import", self.import_dialog))
        self.artifacts = Table(["name", "kind", "size", "digest"], self.t)
        l.addWidget(self.artifacts, 1)
        self.row(
            l,
            self.button("inspect", lambda: self.artifact_view(False)),
            self.button("verify", lambda: self.artifact_view(True)),
            self.button("export", self.export_artifact),
        )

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
        self.fleet_bind = QCheckBox()
        self.textbind(self.fleet_bind.setText, "fleet_ack")
        l.addWidget(self.fleet_bind)
        self.row(
            l, self.button("verify_release", self.release_view), self.button("fleet_run", self.run_fleet)
        )

    def make_devices(self, l):
        self.endpoints = Table(["target", "kind", "address"], self.t)
        self.row(l, self.button("choose_station", self.load_station), self.button("probe", self.probe, True))
        l.addWidget(self.endpoints, 1)
        l.addWidget(self.label("serial", "section"))
        self.port = QComboBox()
        self.port.setEditable(True)
        self.baud = QComboBox()
        self.baud.addItems(["9600", "57600", "115200", "230400", "460800", "921600"])
        self.baud.setCurrentText("115200")
        self.row(
            l,
            self.port,
            self.baud,
            self.button("ports", self.list_ports),
            self.button("serial_probe", self.probe_serial),
        )
        l.addWidget(self.label("device_hint", "muted"))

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
            self.button("start", lambda: self.run_update("start"), True),
            self.button("resume_action", lambda: self.run_update("resume")),
        )
        for key in ("received", "committed"):
            bar = QProgressBar()
            bar.setValue(0)
            setattr(self, "bar_" + key, bar)
            l.addWidget(self.label(key, "muted"))
            l.addWidget(bar)
        self.pause_btn = QPushButton()
        self.textbind(self.pause_btn.setText, "pause_action")
        self.pause_btn.clicked.connect(self.pause.set)
        self.row(l, self.pause_btn, self.button("abort_action", lambda: self.run_update("abort")))
        l.addStretch()

    def make_boards(self, l):
        self.profiles = QComboBox()
        for p in reference_boards():
            self.profiles.addItem(p.parent.name + " / " + p.stem, str(p))
        self.row(
            l,
            self.profiles,
            self.button("layout", lambda: self.load_board(self.profiles.currentData()), True),
            self.button("board_load", self.choose_board),
        )
        self.board_bar = QHBoxLayout()
        self.board_bar.setSpacing(2)
        l.addLayout(self.board_bar)
        self.parts = Table(["partition", "offset", "bytes"], self.t)
        l.addWidget(self.parts)

    def make_history(self, l):
        self.history = Table(["target", "job", "state", "updated"], self.t)
        l.addWidget(self.history)
        self.row(l, self.button("detail", self.history_detail), self.button("report", self.report))

    def translate(self):
        for fn, key in self.translations:
            fn(self.t(key))
        for n, key in enumerate(self.pages):
            self.nav.item(n).setText(self.t(key))
        self.worklabel.setText("    " + self.t("workspace") + "   /   " + self.ws.root.name)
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

    def set_language(self):
        self.lang = self.languages.currentData()
        self.ws.configure("language", self.lang)
        self.translate()
        self.refresh()

    def set_theme(self):
        self.dark = not self.dark
        self.ws.configure("theme", "dark" if self.dark else "light")
        self.setStyleSheet(sheet(self.dark))

    def busy(self, on):
        for a in self.actions:
            a.setEnabled(not on)
        self.pause_btn.setEnabled(False)
        self.activity.setText(self.t("working" if on else "ready_ui") + "   ")

    def launch(self, call, callback=None, *, can_pause=False):
        if self.worker:
            return
        self.callback = callback or self.details
        self.worker = Task(call, self)
        self.worker.result.connect(self.completed)
        self.worker.failed.connect(self.error)
        self.worker.event.connect(self.live_event)
        self.worker.finished.connect(self.finished)
        self.busy(True)
        self.pause.clear()
        self.pause_btn.setEnabled(can_pause)
        self.worker.start()

    @Slot(object)
    def completed(self, value):
        try:
            self.callback(value)
            self.append("done")
        except Exception as exc:
            self.error(exc)

    @Slot()
    def finished(self):
        old = self.worker
        self.worker = None
        old.deleteLater()
        self.busy(False)
        self.refresh()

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
        arts = self.ws.artifacts()
        jobs = [dict(r, job=r["id"], target=json.loads(r["plan"])["target"]) for r in self.ws.jobs()]
        pending = [
            j for j in jobs if j["state"] not in {"success", "failed", "aborted", "rolled_back", "recovery"}
        ]
        station = self.s.station
        endpoints = station.endpoints if station else {}
        self.station_label.setText(
            self.t("station") + "   /   " + (station.instance if station else self.t("unconfigured"))
        )
        for widget, value in zip(self.metrics, (len(arts), len(endpoints), len(pending))):
            widget.setText(str(value))
        self.recent.replace(jobs[:8])
        self.history.replace(jobs)
        self.library.replace(arts[:8])
        self.artifacts.replace([a for a in arts if a["kind"] == "ufi"])
        self.releases.replace([a for a in arts if a["kind"] == "ufr"])
        self.endpoints.replace([dict(target=n, kind=e.kind, address=e.address) for n, e in endpoints.items()])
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
        self.activity.setText(self.t("working" if self.worker else "ready_ui") + "   ")

    def load_station(self):
        p, _ = QFileDialog.getOpenFileName(self, self.t("choose_station"), "", "*.json")
        if p:
            try:
                station = Station(p, self.native)
                station.interlock = None  # Runtime-loaded data cannot register executables.
                self.s.station = station
                self.clear_preflight()
                self.refresh()
            except Exception as exc:
                self.error(exc)

    def choose_native(self):
        p, _ = QFileDialog.getOpenFileName(self, self.t("select_native"))
        if p:
            self.native = p
            if self.s.station:
                self.s.station.native = p
            self.clear_preflight()

    def switch_workspace(self):
        p = QFileDialog.getExistingDirectory(self, self.t("select_workspace"))
        if p:
            try:
                self.ws = Workspace(p)
                self.s = Services(self.ws, self.s.station)
                self.logs.clear()
                self.detail_value = None
                self.clear_preflight()
                self.translate()
                self.refresh()
            except OSError as exc:
                self.error(exc)

    def import_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, self.t("import"), "", "*.ufi *.ufr")
        if p:
            self.launch(lambda _: {"digest": self.s.import_artifact(p)})

    def build_dialog(self):
        dlg = Builder(self.t, self)
        if dlg.exec() == QDialog.Accepted:
            try:
                args = dlg.values()
                self.launch(lambda _: {"digest": self.s.build(*args)})
            except ValueError as exc:
                self.error(exc)

    def artifact_view(self, auth):
        row = self.selected(self.artifacts)
        if row:
            pub = None
            if auth:
                pub, _ = QFileDialog.getOpenFileName(self, self.t("public"))
                if not pub:
                    return
            self.launch(lambda _: self.s.inspect(row["digest"], "ufi", pub))

    def export_artifact(self):
        row = self.selected(self.artifacts)
        if row:
            dest, _ = QFileDialog.getSaveFileName(self, self.t("export"), row["name"], "*.ufi")
            if dest:

                def save(_):
                    if Path(dest).resolve().is_relative_to(self.ws.store):
                        raise Rejected("OUTPUT_OVERLAP")
                    with self.ws.snapshot(row["digest"]) as p:
                        from .files import copy_atomic

                        copy_atomic(p, Path(dest))
                    return {"file": dest, "digest": row["digest"]}

                self.launch(save)

    def compose_release(self):
        if not self.s.station:
            self.error(Rejected("STATION"))
            return
        images = [a for a in self.ws.artifacts() if a["kind"] == "ufi"]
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
            self.launch(lambda _: self.s.inspect(row["digest"], "ufr"))

    def run_fleet(self):
        row = self.selected(self.releases)
        if row:
            bound = self.fleet_bind.isChecked()
            self.fleet_bind.setChecked(False)
            self.launch(
                lambda _: {"state": "success" if self.s.fleet(row["digest"], bound, _) else "waiting"}
            )

    def probe(self):
        row = self.selected(self.endpoints)
        if row:

            def read(_):
                with self.s.station.session(row["target"]) as c:
                    return query(c)

            self.launch(read)

    def list_ports(self):
        from serial.tools.list_ports import comports

        self.launch(
            lambda _: [p.device for p in comports()],
            lambda ports: self.combo(self.port, [(p, p) for p in ports]),
        )

    def probe_serial(self):
        endpoint = Endpoint("serial", self.port.currentText().strip(), {"baud": int(self.baud.currentText())})

        def read(_):
            with resource_lock(endpoint.resource()), endpoint.connect() as client:
                return query(client)

        self.launch(read)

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
        self.clear_preflight()

        def ready(data):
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
                pause=self.pause.is_set,
                notify=notify,
                operation="abort" if op == "abort" else "upgrade",
            ),
            lambda data: self.details({"state": data["state"], "job": data["id"]}),
            can_pause=op != "abort",
        )

    def choose_board(self):
        path, _ = QFileDialog.getOpenFileName(self, self.t("board_load"), "", "*.toml")
        if path:
            self.load_board(path)

    def load_board(self, path):
        def show(profile):
            rows = sorted(profile["partitions"].items(), key=lambda kv: kv[1][0])
            self.parts.replace([dict(partition=n, offset=hex(v[0]), bytes=v[1]) for n, v in rows])
            while self.board_bar.count():
                self.board_bar.takeAt(0).widget().deleteLater()
            colors = ["#237c6d", "#489486", "#79ae8d", "#4d88a1", "#467084", "#8a788f"]
            for i, (name, (_, size)) in enumerate(rows):
                col = QFrame()
                col.setFixedHeight(25)
                col.setToolTip(f"{name} · {size:,} B")
                col.setStyleSheet("background:" + colors[i % len(colors)] + ";border-radius:2px;")
                self.board_bar.addWidget(col, max(1, round(size * 1000 / profile["total_flash"])))
            self.details(
                {
                    k: profile[k]
                    for k in ("board", "device", "strategy", "addresses", "total_flash", "program_unit")
                }
            )

        self.launch(lambda _: board_profile(path), show)

    def history_detail(self):
        job = self.selected(self.history)
        if job:
            self.launch(lambda _: self.ws.report(job["id"]))

    def report(self):
        job = self.selected(self.history)
        if job:
            p, _ = QFileDialog.getSaveFileName(
                self,
                self.t("report"),
                str(self.ws.root / "reports" / (job["id"] + ".html")),
                "*.html;;*.json",
            )
            lang = self.lang
            if p:

                def write(_):
                    data = self.ws.report(job["id"])
                    text = (
                        json.dumps(data, indent=2, ensure_ascii=False)
                        if p.lower().endswith(".json")
                        else report_html(data, lang)
                    )
                    from .files import write_atomic

                    write_atomic(Path(p), text.encode("utf-8"))
                    return {"file": p}

                self.launch(write)

    def closeEvent(self, event):
        if self.worker is not None:
            event.ignore()
            self.statusBar().showMessage(self.t("close_busy"), 10000)
            return
        for key, data in (("geometry", self.saveGeometry()), ("layout", self.saveState())):
            self.ws.configure(key, bytes(data.toBase64()).decode())
        event.accept()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Universal Boot Studio")
    parser.add_argument("--workspace", type=Path, default=Path.cwd() / "boot-workspace")
    parser.add_argument("--lang", choices=["zh", "en"])
    parser.add_argument("--station", type=Path, help="Operator-registered station JSON")
    parser.add_argument("--native", type=Path, help="Trusted local Core uff_native executable")
    args = parser.parse_args(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Universal Boot Studio")
    try:
        station = Station(args.station, args.native) if args.station else None
        win = Window(Workspace(args.workspace), station, args.lang, args.native)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"Universal Boot Studio · {exc}\n")
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
