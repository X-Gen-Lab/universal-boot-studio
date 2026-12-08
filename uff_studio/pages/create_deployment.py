"""Collect a mode and its inputs before Host preflight and immutable review."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)


class CreateDeployment(QDialog):
    def __init__(self, text, targets, artifacts, runs, fleet_available, parent=None):
        super().__init__(parent)
        self.setWindowTitle(text("create_deployment"))
        self.resize(560, 370)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.mode = QComboBox()
        for key in ("single_device", "independent_batch", "protected_fleet", "recover_run"):
            if key != "protected_fleet" or fleet_available:
                self.mode.addItem(text(key), key)
        form.addRow(text("deploy_mode"), self.mode)
        self.release, self.history = QComboBox(), QComboBox()
        for row in artifacts:
            if row["kind"] == "ufr":
                self.release.addItem(row["name"] + " · " + row["digest"][:12], row["digest"])
        for run in runs:
            self.history.addItem(run.id + " · " + text(run.state), run.id)
        form.addRow(text("release_page"), self.release)
        form.addRow(text("recover_run"), self.history)
        self.targets = QTableWidget(len(targets), 2)
        self.targets.setHorizontalHeaderLabels([text("target"), text("firmware")])
        self.targets.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.targets)
        for i, target in enumerate(targets):
            item = QTableWidgetItem(target)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if i == 0 else Qt.Unchecked)
            self.targets.setItem(i, 0, item)
            images = QComboBox()
            for row in artifacts:
                if row["kind"] == "ufi":
                    images.addItem(row["name"] + " · " + row["digest"][:12], row["digest"])
            self.targets.setCellWidget(i, 1, images)
        self.direct = QCheckBox(text("direct_ack"))
        layout.addWidget(self.direct)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(self.buttons)
        self.buttons.button(QDialogButtonBox.Ok).setText(text("next"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(text("cancel"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.targets.itemChanged.connect(self.refresh)
        self.refresh()

    def values(self):
        mode = self.mode.currentData()
        if mode == "protected_fleet":
            return mode, self.release.currentData(), False
        if mode == "recover_run":
            return mode, self.history.currentData(), False
        targets = {self.targets.item(i, 0).text(): self.targets.cellWidget(i, 1).currentData()
                   for i in range(self.targets.rowCount()) if self.targets.item(i, 0).checkState() == Qt.Checked}
        return mode, targets, self.direct.isChecked()

    def refresh(self, *_):
        mode, selection, _ = self.values()
        independent = mode in {"single_device", "independent_batch"}
        self.targets.setVisible(independent)
        self.direct.setVisible(independent)
        self.history.setEnabled(mode == "recover_run")
        self.release.setEnabled(mode == "protected_fleet")
        ok = bool(selection)
        if independent:
            ok = ok and all(selection.values()) and (mode != "single_device" or len(selection) == 1)
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(ok))
