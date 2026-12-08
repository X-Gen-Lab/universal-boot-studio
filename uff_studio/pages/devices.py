"""Registered targets, current observations, and last-known device evidence."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QTabWidget, QPushButton, QVBoxLayout, QWidget

from ..application.devices import conflicting_targets
from ..widgets import Table


class DeviceCenter(QWidget):
    def __init__(self, text, bind, button, load, inspect, inspect_all, details):
        super().__init__()
        self.text, self.details = text, details
        self.station, self.native, self.observed, self.last = None, None, {}, {}
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        controls = QHBoxLayout()
        for key, action in (("choose_station", load), ("probe", inspect), ("probe_all", inspect_all)):
            controls.addWidget(button(key, action, key == "probe"))
        controls.addStretch()
        self.layout.addLayout(controls)
        self.endpoints = Table(["target", "kind", "address", "state", "observed_at"],
                               lambda key: text("connection_state" if key == "state" else key))
        self.layout.addWidget(self.endpoints, 2)
        self.pages = QTabWidget()
        columns = {
            "device_overview": ("field", "value"),
            "live_slots": ("role", "size", "program_unit", "writable"),
            "device_transaction": ("field", "value"),
            "device_security": ("field", "value"),
        }
        self.tables = {}
        self.profile_key = None
        for key, fields in columns.items():
            table = Table(fields, text)
            self.tables[key] = table
            index = self.pages.addTab(table, "")
            bind(lambda title, index=index: self.pages.setTabText(index, title), key)
        self.topology = Table(["profile_id", "relation", "target", "requires"], text)
        index = self.pages.addTab(self.topology, "")
        bind(lambda title, i=index: self.pages.setTabText(i, title), "expected_topology")
        self.topology.activated.connect(lambda _: self.target((self.topology.chosen() or {}).get("target")))
        self.flash = QHBoxLayout()
        self.layout.addLayout(self.flash)
        self.slot_values = None
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        self.layout.addWidget(self.pages, 3)
        self.layout.addWidget(self.note)
        self.endpoints.selectionModel().currentChanged.connect(self.render_detail)
        self.endpoints.activated.connect(lambda _: self.inspect_selected())

    def set_topology(self, profiles, catalog):
        key = (catalog.path, tuple(row["digest"] for row in profiles), self.text("power_graph"))
        if key == self.profile_key:
            return
        self.profile_key = key
        rows = []
        for row in profiles:
            if row["kind"] not in {"station", "product"}:
                continue
            document = catalog.document(row["digest"])
            profile = f"{row['id']} · r{row['revision']}"
            for member in document.get("components", []):
                rows.append(dict(profile_id=profile, relation=self.text("board_profile"),
                                 target=member["id"], requires=member["board"]))
            for edge_type in ("communication", "power", "safety", "dependencies"):
                for edge in document.get(edge_type, []):
                    rows.append(dict(profile_id=profile, relation=self.text(edge_type + "_graph"),
                                     target=edge["from"], requires=edge["requires"]))
        self.topology.replace(rows)

    def render_slots(self, slots):
        if slots == self.slot_values:
            return
        self.slot_values = slots
        while self.flash.count():
            self.flash.takeAt(0).widget().deleteLater()
        for i, slot in enumerate(slots):
            part = QPushButton(f"{slot['role']} · {slot['size']:,} B")
            part.setToolTip(self.text("live_slots"))
            def select(_checked, index=i):
                self.pages.setCurrentWidget(self.tables["live_slots"])
                self.tables["live_slots"].selectRow(index)
            part.clicked.connect(select)
            self.flash.addWidget(part, max(1, int(1000 * slot["size"] / max(1, sum(s["size"] for s in slots)))))

    def configure(self, station):
        native = station.native if station else None
        if (station, native) != (self.station, self.native):
            self.station, self.native, self.observed, self.last = station, native, {}, {}
        self.refresh(force=True)

    def apply(self, station, observations):
        if self.station is not station:
            return
        for observation in observations:
            self.observed[observation.target] = observation
            if observation.data:
                self.last[observation.target] = observation
        self.refresh(force=True)
        self.inspect_selected()

    def target(self, value):
        for index, row in enumerate(self.endpoints.records.rows):
            if row["target"] == value:
                self.endpoints.selectRow(index)
                self.inspect_selected()
                break

    def current(self):
        return self.endpoints.chosen()

    def refresh(self, *, force=False):
        selected = self.current()
        rows = []
        if self.station:
            conflicts = conflicting_targets(self.station)
            for name, endpoint in self.station.endpoints.items():
                sample = self.observed.get(name)
                state = ("device_conflict" if name in conflicts
                         else sample.state() if sample else "device_unknown")
                history = self.last.get(name)
                rows.append(dict(target=name, kind=endpoint.kind, address=endpoint.address, state=state,
                                 observed_at=(history.at if history else "—")))
        if rows != self.endpoints.records.rows:
            self.endpoints.replace(rows)
            if selected:
                for index, row in enumerate(rows):
                    if row["target"] == selected["target"]:
                        self.endpoints.selectRow(index)
                        break
            force = True
        if force:
            self.render_detail()

    def _record(self):
        row = self.current()
        if not row:
            return None, None, {}
        observation = self.last.get(row["target"])
        return row, observation, observation.data if observation else {}

    def render_detail(self, *_):
        row, sample, data = self._record()
        view = self.tables
        self.render_slots(data.get("slots", []))
        if row is None:
            self.note.setText(self.text("device_choose"))
            for table in view.values():
                table.replace([])
            return
        state = row["state"]
        self.note.setText(self.text("device_live_evidence" if state == "device_online"
                                    else "device_cached_evidence" if sample else "device_no_evidence"))
        image = data.get("running_image") or {}
        identity = data.get("identity") or {}
        caps = data.get("capabilities") or {}
        tx = data.get("status") or {}
        overview = dict(target=row["target"], kind=row["kind"], address=row["address"],
                        uid=data.get("device_uid") or self.text("uid_unavailable"), **identity, **caps)
        if image:
            overview["running_version"] = image["version"]
        security = {key: tx[key] for key in ("security_floor", "confirmed_manifest_digest") if key in tx}
        view["device_overview"].replace(self.fields(overview))
        view["live_slots"].replace(data.get("slots", []))
        view["device_transaction"].replace(self.fields(tx))
        view["device_security"].replace(self.fields(security))

    def fields(self, values):
        return [{"field": self.text(key), "value": self.text(str(value))} for key, value in values.items()]

    def inspect_selected(self):
        row, _, data = self._record()
        if not row:
            return
        self.details({"registered_target": {key: row[key] for key in ("target", "kind", "address")},
                      "connection_state": row["state"], "observed_at": row["observed_at"],
                      "observation_scope": ("device_live_evidence" if row["state"] == "device_online"
                                            else "device_cached_evidence"),
                      "observation": data, "reason": self.observed[row["target"]].error
                      if row["target"] in self.observed else ""})
