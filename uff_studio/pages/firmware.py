"""Filter the project firmware inventory and compare two content-addressed artifacts."""
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..widgets import Table
from .artifact_details import ArtifactDetails


class FirmwarePage(QWidget):
    def __init__(self, translate, bind, button, services, launch, build, import_file, inspect, export, build_source):
        super().__init__()
        self.translate, self.services, self.launch = translate, services, launch
        self.images, self.sources = [], []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout()
        actions.addWidget(button("build", build, True))
        actions.addWidget(button("import", import_file))
        actions.addStretch()
        layout.addLayout(actions)
        self.search = QLineEdit()
        bind(self.search.setPlaceholderText, "search_firmware")
        self.search.textChanged.connect(self.filter)
        layout.addWidget(self.search)
        self.inputs = Table(["name", "kind", "size", "digest"], translate)
        actions.addWidget(button("build_source", lambda: build_source(self.inputs.chosen())))
        layout.addWidget(self.inputs, 1)
        self.table = Table(["name", "kind", "size", "digest"], translate)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        for key, action in (("inspect", lambda: inspect(False)), ("verify", lambda: inspect(True)),
                            ("export", export)):
            actions.addWidget(button(key, action))
        self.evidence = ArtifactDetails(translate, bind)
        self.table.selectionModel().currentChanged.connect(lambda *_: self.evidence.clear_evidence())
        self.inputs.clicked.connect(lambda _: self.evidence.show_data(self.inputs.chosen(), {}))
        self.compare = QPushButton()
        bind(self.compare.setText, "compare_images")
        self.compare.clicked.connect(self.choose_comparison)
        actions.addWidget(self.compare)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(self.evidence, 2)

    def set_sources(self, rows):
        if self.sources != rows:
            self.sources = rows
            self.filter()

    def set_images(self, rows):
        images = [row for row in rows if row["kind"] == "ufi"]
        if images != self.images:
            self.images = images
            self.filter()

    def filter(self):
        term = self.search.text().strip().casefold()
        self.table.replace([row for row in self.images if term in row["name"].casefold()
                            or term in row["digest"]])
        self.inputs.replace([row for row in self.sources if term in row["name"].casefold()
                             or term in row["digest"]])
        self.compare.setEnabled(self.table.chosen() is not None and len(self.images) > 1)

    def choose_comparison(self):
        chosen = self.table.chosen()
        if not chosen:
            return
        others = [row for row in self.images if row["digest"] != chosen["digest"]]
        labels = [f"{row['name']} · {row['digest']}" for row in others]
        label, ok = QInputDialog.getItem(self, self.translate("compare_images"),
                                         self.translate("compare_with"), labels, 0, False)
        if ok:
            left, right = chosen["digest"], others[labels.index(label)]["digest"]
            service = self.services()
            self.launch(lambda _: service.compare_images(left, right), queueable=True)
