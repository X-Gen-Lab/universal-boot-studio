"""Compose UFR1 member dependencies from content-addressed workspace images."""

import json
from pathlib import Path
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFileDialog,
    QMessageBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)
from .files import write_atomic
from .widgets import picker


class ReleaseEditor(QDialog):
    def __init__(self, text, images, targets, parent=None, *, products=()):
        super().__init__(parent)
        self.setWindowTitle(text("compose"))
        self.resize(720, 440)
        self.t = text
        self.images = images
        self.targets = targets
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.fleet = QLineEdit()
        self.version = QLineEdit("1.0.0")
        self.sequence = QLineEdit("1")
        self.key_id = QLineEdit("9")
        key_widget, self.key = picker(text, "signing", "*")
        for k, w in (
            ("fleet_name", self.fleet),
            ("version", self.version),
            ("sequence", self.sequence),
            ("release_key", self.key_id),
            ("signing", key_widget),
        ):
            form.addRow(text(k), w)
        layout.addLayout(form)
        self.members = QTableWidget(0, 4)
        self.members.setHorizontalHeaderLabels(
            [text(k) for k in ("target", "image", "requires", "compression")]
        )
        self.members.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.members)
        row = QHBoxLayout()
        for k, fn in (("add_member", self.add_row), ("remove_member", self.remove_row),
                      ("open_draft", self.open_draft), ("save_draft", self.save_draft)):
            button = QPushButton(text(k))
            button.clicked.connect(fn)
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox()
        buttons.addButton(text("finish"), QDialogButtonBox.AcceptRole)
        buttons.addButton(text("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.add_row()
        if products:
            choice = QComboBox()
            choice.addItem(text("manual_parameters"), None)
            for profile in products:
                choice.addItem(f"{profile['id']} · r{profile.get('revision', 1)}", profile)
            form.insertRow(0, text("product_profile"), choice)
            choice.activated.connect(lambda _: self.apply_product(choice.currentData()))

    def apply_product(self, profile):
        if not profile:
            return
        members = profile["components"]
        if any(member["id"] not in self.targets for member in members):
            QMessageBox.warning(self, self.t("product_profile"), self.t("PROFILE_REFERENCE"))
            return
        if any("minimum_version" not in edge for edge in profile.get("dependencies", [])):
            QMessageBox.warning(self, self.t("product_profile"), self.t("profile_release_minimum"))
            return
        self.members.setRowCount(0)
        self.fleet.setText(profile["id"])
        for index, member in enumerate(members):
            self.add_row()
            self.members.cellWidget(index, 0).setCurrentText(member["id"])
            requirements = {edge["requires"]: ">=" + edge["minimum_version"] for edge in profile.get("dependencies", [])
                            if edge["from"] == member["id"] and "minimum_version" in edge}
            self.members.item(index, 2).setText(json.dumps(requirements))

    def open_draft(self):
        path, _ = QFileDialog.getOpenFileName(self, self.t("open_draft"), "", "*.json")
        if not path:
            return
        try:
            with Path(path).open("rb") as stream:
                draft = json.loads(stream.read(65537))
            spec, key_id = self.validate_draft(draft)
        except (OSError, TypeError, KeyError, ValueError):
            QMessageBox.warning(self, self.t("open_draft"), self.t("RELEASE_DRAFT"))
            return
        self.fleet.setText(spec["fleet"])
        self.version.setText(spec["version"])
        self.sequence.setText(str(spec["sequence"]))
        self.key_id.setText(str(key_id))
        self.key.clear()
        self.members.setRowCount(0)
        for index, item in enumerate(spec["components"]):
            self.add_row()
            self.members.cellWidget(index, 0).setCurrentText(item["name"])
            images = self.members.cellWidget(index, 1)
            images.setCurrentIndex(images.findData(item["digest"]))
            self.members.item(index, 2).setText(json.dumps(item["requires"]))
            self.members.cellWidget(index, 3).setCurrentText(item["encoding"]["compression"])

    def validate_draft(self, draft):
        if draft["schema"] != 1:
            raise ValueError("RELEASE_DRAFT")
        spec, key_id = draft["spec"], draft["key_id"]
        if not isinstance(spec["fleet"], str) or not isinstance(spec["version"], str):
            raise ValueError("RELEASE_DRAFT")
        if type(spec["sequence"]) is not int or type(key_id) is not int:
            raise ValueError("RELEASE_DRAFT")
        items = spec["components"]
        available = {row["digest"] for row in self.images}
        if not isinstance(items, list) or len(items) > len(self.targets):
            raise ValueError("RELEASE_DRAFT")
        for item in items:
            if (item["name"] not in self.targets or item["digest"] not in available
                    or not isinstance(item["requires"], dict)
                    or item["encoding"]["compression"] not in {"none", "zlib"}):
                raise ValueError("RELEASE_DRAFT")
        return spec, key_id

    def save_draft(self):
        try:
            spec, key_id, _ = self.values()
            draft = {"schema": 1, "spec": spec, "key_id": key_id}
            self.validate_draft(draft)
            path, _ = QFileDialog.getSaveFileName(self, self.t("save_draft"), "", "*.json")
            if path:
                write_atomic(Path(path), json.dumps(draft, indent=2).encode("utf-8"))
        except (OSError, TypeError, KeyError, ValueError):
            QMessageBox.warning(self, self.t("save_draft"), self.t("RELEASE_DRAFT"))

    def add_row(self):
        n = self.members.rowCount()
        self.members.insertRow(n)
        target = QComboBox()
        target.addItems(self.targets)
        target.setCurrentIndex(min(n, len(self.targets) - 1))
        images = QComboBox()
        for row in self.images:
            images.addItem(row["name"] + " · " + row["digest"][:8], row["digest"])
        codecs = QComboBox()
        codecs.addItems(["none", "zlib"])
        self.members.setCellWidget(n, 0, target)
        self.members.setCellWidget(n, 1, images)
        self.members.setItem(n, 2, QTableWidgetItem("{}"))
        self.members.setCellWidget(n, 3, codecs)

    def remove_row(self):
        n = self.members.currentRow()
        if n >= 0:
            self.members.removeRow(n)

    def values(self):
        items = []
        for n in range(self.members.rowCount()):
            widget = lambda c: self.members.cellWidget(n, c)
            items.append(
                dict(
                    name=widget(0).currentText(),
                    digest=widget(1).currentData(),
                    requires=json.loads(self.members.item(n, 2).text()),
                    encoding={"compression": widget(3).currentText()},
                )
            )
        spec = dict(
            fleet=self.fleet.text().strip(),
            version=self.version.text().strip(),
            sequence=int(self.sequence.text(), 0),
            components=items,
        )
        return spec, int(self.key_id.text(), 0), self.key.text()
