"""Compose UFR1 member dependencies from content-addressed workspace images."""

import json
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)
from .widgets import picker


class ReleaseEditor(QDialog):
    def __init__(self, text, images, targets, parent=None):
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
        for k, fn in (("add_member", self.add_row), ("remove_member", self.remove_row)):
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
