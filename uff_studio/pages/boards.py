"""Reference profile selection, validation and partition display."""
from PySide6.QtWidgets import QComboBox, QFileDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from uff_tools.api import board_profile, reference_boards
from ..widgets import Table


class BoardsPage(QWidget):
    def __init__(self, translate, bind, submit, details):
        super().__init__()
        self.translate = translate
        self.submit = submit
        self.details = details
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        controls = QHBoxLayout()
        self.profiles = QComboBox()
        for path in reference_boards():
            self.profiles.addItem(f"{path.parent.name} / {path.stem}", str(path))
        controls.addWidget(self.profiles)
        for key, action in (("layout", self.load_selected), ("board_load", self.choose)):
            button = QPushButton()
            bind(button.setText, key)
            button.clicked.connect(action)
            controls.addWidget(button)
            if key == "layout":
                button.setObjectName("primary")
        controls.addStretch()
        layout.addLayout(controls)
        self.bar = QHBoxLayout()
        self.bar.setSpacing(2)
        layout.addLayout(self.bar)
        self.parts = Table(["partition", "offset", "bytes"], translate)
        layout.addWidget(self.parts)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, self.translate("board_load"), "", "*.toml")
        if path:
            self.load(path)

    def load_selected(self):
        self.load(self.profiles.currentData())

    def load(self, path):
        self.submit(lambda _: board_profile(path), self.show_profile, queueable=True)

    def show_profile(self, profile):
        rows = sorted(profile["partitions"].items(), key=lambda item: item[1][0])
        self.parts.replace([dict(partition=name, offset=hex(offset), bytes=size)
                            for name, (offset, size) in rows])
        while self.bar.count():
            self.bar.takeAt(0).widget().deleteLater()
        colors = ("#237c6d", "#489486", "#79ae8d", "#4d88a1", "#467084", "#8a788f")
        for index, (name, (_, size)) in enumerate(rows):
            segment = QFrame()
            segment.setFixedHeight(25)
            segment.setToolTip(f"{name} · {size:,} B")
            segment.setStyleSheet(f"background:{colors[index % len(colors)]};border-radius:2px;")
            self.bar.addWidget(segment, max(1, round(size * 1000 / profile["total_flash"])))
        self.details({key: profile[key] for key in
                      ("board", "device", "strategy", "addresses", "total_flash", "program_unit")})
