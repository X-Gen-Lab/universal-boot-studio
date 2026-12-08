"""Keyboard-wedge intake and outcomes from the Host Native scheduler."""

from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

from ..application.production import Batch, Recipe, trace_rows
from ..widgets import Table
from .deployment_review import DeploymentReview, plan_review


class ProductionPage(QWidget):
    def __init__(self, text, bind, button, launch, read, dispatch):
        super().__init__()
        self.text, self.launch, self.read, self.dispatch = text, launch, read, dispatch
        self.context = self.station = self.recipe = self.plan = None
        self.images, self.labels, self.busy = set(), {}, False
        layout = QVBoxLayout(self)
        note = QLabel()
        bind(note.setText, "production_native_note")
        note.setWordWrap(True)
        layout.addWidget(note)
        intake = QHBoxLayout()
        self.load = button("production_recipe", self.load_recipe)
        self.target = QComboBox()
        self.scan = QLineEdit()
        bind(self.scan.setPlaceholderText, "production_scan")
        self.scan.returnPressed.connect(self.bind_scan)
        self.take = button("production_bind", self.bind_scan)
        for widget in (self.load, self.target, self.scan, self.take):
            intake.addWidget(widget)
        layout.addLayout(intake)
        self.fixtures = Table(["target", "serial_label", "digest"], text)
        layout.addWidget(self.fixtures, 1)
        actions = QHBoxLayout()
        self.preview = button("preview_deployment", self.preflight)
        self.start = button("approve_deployment", self.start_batch, True)
        for widget in (self.preview, self.start, button("refresh", self.refresh)):
            actions.addWidget(widget)
        actions.addStretch()
        layout.addLayout(actions)
        self.stats = QLabel()
        layout.addWidget(self.stats)
        self.results = Table(["name", "target", "serial_label", "state", "operator", "job"], text)
        layout.addWidget(self.results, 2)
        self.set_rows([])
        self.update_controls()

    def configure(self, context, station, artifacts):
        if (context, station) != (self.context, self.station):
            self.context, self.station = context, station
            self.recipe = self.plan = None
            self.labels = {}
            self.target.clear()
            self.scan.clear()
            self.fixtures.replace([])
            self.set_rows([])
        self.images = {entry["digest"] for entry in artifacts if entry["kind"] == "ufi"}
        self.update_controls()

    def update_controls(self):
        ready = self.context is not None and not self.busy
        self.load.setEnabled(ready)
        self.scan.setEnabled(ready and self.recipe is not None)
        self.take.setEnabled(self.scan.isEnabled())
        self.preview.setEnabled(bool(ready and self.labels))
        self.start.setEnabled(ready and self.plan is not None)

    def load_recipe(self):
        file, _ = QFileDialog.getOpenFileName(self, self.text("production_recipe"), "", "*.json")
        if file:
            station, images = self.station, self.images
            self.launch(lambda _: Recipe.load(file, station, images), self.apply_recipe)

    def apply_recipe(self, recipe):
        self.recipe, self.plan = recipe, None
        self.labels = {}
        self.target.clear()
        self.target.addItems([target for target, _ in recipe.fixtures])
        self.render_fixtures()

    def bind_scan(self):
        if self.recipe is None or self.busy:
            return
        pending = {**self.labels, self.target.currentText(): self.scan.text()}
        try:
            labels = self.recipe.scanned(pending)
        except ValueError:
            recipe = self.recipe
            self.launch(lambda _: recipe.scanned(pending))
            return
        self.labels, self.plan = labels, None
        self.scan.clear()
        self.target.setCurrentIndex(min(self.target.currentIndex() + 1, self.target.count() - 1))
        self.render_fixtures()

    def render_fixtures(self):
        self.fixtures.replace([dict(target=t, serial_label=self.labels.get(t, "—"), digest=d)
                               for t, d in self.recipe.fixtures])
        self.update_controls()

    def preflight(self):
        context, recipe, labels = self.context, self.recipe, dict(self.labels)
        if not context or not labels:
            return
        images = {target: digest for target, digest in recipe.fixtures if target in labels}
        self.plan = None

        def ready(plan):
            if (self.context, self.recipe, self.labels) == (context, recipe, labels):
                self.plan = plan
                self.update_controls()

        self.launch(lambda _: context.api().create_plan("independent", images), ready)

    def start_batch(self):
        plan = self.plan
        if plan is None:
            return
        batch = Batch.prepare(self.recipe, self.labels, plan)
        steps = plan_review(plan)
        review = DeploymentReview(self.text, ({**steps[0], "fixture_labels": self.labels}, *steps[1:]),
                                  ask_operator=True, parent=self)
        if review.exec():
            self.plan = None
            self.update_controls()
            self.dispatch(plan=plan, operator=review.operator.text().strip(), batch=batch)

    def refresh(self):
        context = self.context

        def done(rows):
            if self.context == context:
                self.set_rows(rows)

        self.read(lambda _: trace_rows(context), done)

    def set_rows(self, rows):
        self.results.replace([dict(row, job=row["run"]) for row in rows])
        self.stats.setText(self.text("production_summary").format(
            total=len(rows), ok=sum(r["state"] == "succeeded" for r in rows),
            failed=sum(r["state"] in {"failed", "skipped", "blocked", "blocked_safety"} for r in rows),
        ))
