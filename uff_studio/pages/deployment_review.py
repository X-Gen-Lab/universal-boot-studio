"""Review an already-authorized Host candidate without opening device sessions."""

import json

from PySide6.QtWidgets import (
    QCheckBox, QFormLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWizard, QWizardPage,
)


class DeploymentReview(QWizard):
    def __init__(self, text, steps, *, ask_operator, parent=None):
        super().__init__(parent)
        self.setWindowTitle(text("review_deployment"))
        self.resize(630, 430)
        self.setOption(QWizard.NoBackButtonOnStartPage)
        for button, key in ((QWizard.NextButton, "next"), (QWizard.BackButton, "back"),
                            (QWizard.CancelButton, "cancel"), (QWizard.FinishButton, "approve_plan")):
            self.setButtonText(button, text(key))
        titles = ("review_targets", "review_artifacts", "review_preflight", "review_plan")
        for key, value in zip(titles, steps, strict=True):
            page = QWizardPage()
            page.setTitle(text(key))
            box = QPlainTextEdit()
            box.setReadOnly(True)
            box.setPlainText(json.dumps(value, ensure_ascii=False, indent=2))
            QVBoxLayout(page).addWidget(box)
            self.addPage(page)
        page = QWizardPage()
        page.setTitle(text("review_approval"))
        form = QFormLayout(page)
        self.operator = QLineEdit()
        self.operator.setMaxLength(100)
        if ask_operator:
            form.addRow(text("operator_id"), self.operator)
            page.registerField("operator*", self.operator)
        self.approved = QCheckBox(text("approve_review"))
        form.addRow(self.approved)
        page.registerField("approved*", self.approved)
        self.addPage(page)
        self.ask_operator = ask_operator

    def validateCurrentPage(self):
        return not (self.currentId() == 4 and self.ask_operator and not self.operator.text().strip())


def fleet_review(plan):
    data = json.loads(plan.canonical_bytes())
    return (
        {"station": plan.station_id, "station_revision": plan.station_revision, "devices": data["devices"]},
        {"release_digest": plan.release_digest, "release_sequence": plan.release_sequence,
         "signed_order": plan.release_order, "members": data["jobs"]},
        {"verified_devices": len(plan.devices), "preflight": "passed", "admission": "repeat_before_write"},
        {"plan_digest": plan.digest, "configuration_digest": plan.configuration_digest,
         "topology_digest": plan.topology_digest, "policy": plan.policy, "permissions": plan.permissions,
         "tasks": data["tasks"]},
    )


def single_review(snapshot, operation, job):
    return (
        {key: snapshot[key] for key in ("instance", "target", "endpoint", "identity")},
        {"digest": snapshot["digest"], **snapshot["image"]},
        {"observed": snapshot["status"], "capabilities": snapshot["capabilities"]},
        {"operation": operation, "job": job, "strategy": snapshot["capabilities"]["strategy"],
         "candidate": snapshot["image"]["manifest_digest"]},
    )
