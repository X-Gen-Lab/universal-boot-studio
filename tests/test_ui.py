import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import time

from PySide6.QtWidgets import QApplication
from uff_studio.window import Window
from uff_studio.widgets import Builder, report_html
from uff_studio.i18n import tr
from conftest import artifact


def wait(app, window):
    end = time.monotonic() + 20
    while window.operations.active and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.004)
    assert not window.operations.active


def test_live_language_worker_and_restore(bench):
    root, s = bench
    app = QApplication.instance() or QApplication([])
    w = Window(s.ws, s.station, "zh")
    w.show()
    app.processEvents()
    assert w.nav.item(w.pages.index("firmware")).text() == "固件制品"
    w.open_page("firmware")
    w.artifact_view(False)
    wait(app, w)
    assert w.detail_value["verification"] == "format_valid"
    w.languages.setCurrentIndex(w.languages.findData("en"))
    assert w.nav.item(w.pages.index("firmware")).text() == "Firmware artifacts"
    assert "Structure inspected" in w.inspector.toPlainText()
    assert w.ws.setting("language") == "en"
    dlg = Builder(w.t, w)
    assert dlg.page(0).title() == "Firmware input"
    w.boards_page.load_selected()
    wait(app, w)
    assert w.boards_page.parts.records.rowCount() > 2
    w.set_theme()
    w.close()
    assert w.ws.setting("layout") and w.ws.setting("theme") == "light"
    w.deleteLater()


def test_gui_update_preflight_and_confirmation(native):
    _, s = native
    app = QApplication.instance() or QApplication([])
    w = Window(s.ws, s.station, "en")
    w.open_page("deployments", 1)
    page = w.upgrade_page
    page.target.setCurrentIndex(page.target.findData("power"))
    page.image.setCurrentIndex(page.image.findData(artifact(s, "power.ufi")))
    page.preflight()
    wait(app, w)
    assert page.prechecked and page.prechecked["identity"]["component_id"] == 1
    page.binding.setChecked(True)
    page.run_update("start")
    wait(app, w)
    row = s.ws.jobs()[0]
    assert w.detail_value["state"] == "success" and page.bars["committed"].value() == 100
    for language in ("zh", "en"):
        assert tr(language, "success") in report_html(s.ws.report(row["id"]), language)
    w.close()
    w.deleteLater()


def test_queued_reads_preserve_order_and_run_after_errors(bench):
    from threading import Event

    _, services = bench
    app = QApplication.instance() or QApplication([])
    window = Window(services.ws, services.station, "en")
    unblock = Event()
    results = []

    def wait_for_release(_):
        if not unblock.wait(10):
            raise RuntimeError("Test did not release worker")
        return "first"

    def fail(_):
        raise ValueError("unexpected profile")

    try:
        window.launch(wait_for_release, results.append, can_pause=True)
        assert window.upgrade_page.pause_btn.isEnabled()
        assert not window.tasks.submit(lambda _: "device write", results.append)
        window.launch(fail, queueable=True)
        window.boards_page.load_selected()
        window.launch(lambda _: "last", results.append, queueable=True)
        assert len(window.tasks.waiting) == 3
        assert "3 queued" in window.activity.text()
        window.languages.setCurrentIndex(window.languages.findData("zh"))
        assert "排队中 3 项" in window.activity.text()
        assert not window.close()
        unblock.set()
        wait(app, window)
        assert results == ["first", "last"]
        assert window.boards_page.parts.records.rowCount() > 2
        assert any(kind == "error" for _, kind, _ in window.logs)
        assert not window.upgrade_page.pause_btn.isEnabled()
    finally:
        unblock.set()
        wait(app, window)
        window.close()
        window.deleteLater()


def test_project_switch_isolates_artifacts_station_and_intent(bench):
    import pytest

    from uff_host.api import Rejected
    from uff_studio.projects import Projects

    _, services = bench
    app = QApplication.instance() or QApplication([])
    window = Window(services.ws, services.station, "en")
    catalog = window.projects
    try:
        assert window.ws.artifacts()
        project = catalog.create("主控 / Controller")
        with pytest.raises(Rejected, match="PROJECT_NAME"):
            catalog.create("主控 / Controller")
        window.activate_project(catalog, project)
        assert window.ws.artifacts() == [] and window.ws.jobs() == []
        with pytest.raises(Rejected, match="PRIVATE_LOCATION"):
            window.s.build("unused", catalog.root.root / "test.pem", None, 1)
        assert window.s.station is None and window.upgrade_page.prechecked is None
        assert "主控 / Controller" in window.worklabel.text()
        window.languages.setCurrentIndex(window.languages.findData("zh"))
        reopened = Window(services.ws)
        try:
            assert reopened.project_id == project
            assert reopened.lang == "zh" and reopened.s.station is None
            reopened.activate_project(reopened.projects, Projects.DEFAULT)
            assert reopened.ws.artifacts() == services.ws.artifacts()
            assert reopened.s.station is None
        finally:
            reopened.close()
            reopened.deleteLater()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_firmware_inventory_filter_and_compare_dialog(bench, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    _, service = bench
    app = QApplication.instance() or QApplication([])
    window = Window(service.ws, service.station, "en")
    page = window.firmware_page
    try:
        page.search.setText("POWER")
        assert [row["name"] for row in page.table.records.rows] == ["power.ufi"]
        page.search.setText(page.table.chosen()["digest"][:18].upper())
        assert page.table.chosen()["name"] == "power.ufi"
        monkeypatch.setattr(QInputDialog, "getItem", lambda parent, title, prompt, labels, *rest: (labels[0], True))
        page.compare.click()
        wait(app, window)
        assert "component_id" in window.detail_value["changed_fields"]
        page.search.setText("missing")
        assert not page.compare.isEnabled()
    finally:
        window.close()
        window.deleteLater()


def test_deployment_center_filters_projects_and_localizes_resource_wait(bench, monkeypatch):
    from time import time
    from uff_host.deployment.models import DeploymentPlan, DeploymentEvent, RunState, Task, TaskState
    from uff_studio.runtime.dispatch import RunFrame, RunProjection

    _, service = bench
    service.station.native = None
    app = QApplication.instance() or QApplication([])
    window = Window(service.ws, service.station, "en")
    page = window.deployments_page
    assert page.context is None
    assert not page.start.isEnabled()
    assert window.nav.item(window.pages.index("deployments")).text() == "Deployment center"
    window.languages.setCurrentIndex(window.languages.findData("zh"))
    assert window.nav.item(window.pages.index("deployments")).text() == "部署中心"

    # Exercise routing on Windows without provisioning any Native device.
    from types import SimpleNamespace
    from uff_studio.runtime.dispatch import DispatchContext
    fake = SimpleNamespace(project_id="test", station_id="station", transport="native")
    monkeypatch.setattr(DispatchContext, "from_station", lambda *args: fake)
    window.refresh()
    plan = DeploymentPlan("test", "station", 1, "1" * 64, "2" * 64, "v1", "independent",
                          (), (), (), (Task("hold", "hold"),))
    projection = RunProjection(plan, "first")
    other = DeploymentEvent("other", 1, "resource_wait", "hold", None, None, b'{"blockers":[]}')
    waiting = DeploymentEvent("first", 1, "resource_wait", "hold", None, None,
                              b'{"blockers":[{"resource_id":"bus/can0","owner":"chassis","reason":"lease"}]}')
    projection.apply((other, waiting, waiting))
    assert projection.cursor == 1
    frame = RunFrame(plan, "first", RunState.RUNNING, "HELD", int(time()) + 100,
                     {"hold": TaskState.WAITING_RESOURCE}, 1, {}, projection.waits, {}, frozenset(), ())
    page.accept_frame(frame)
    assert page.resources.records.rows[0]["owner"] == "chassis"
    assert page.resources.records.rows[0]["wait_reason"] == "执行租约"
    window.languages.setCurrentIndex(window.languages.findData("en"))
    assert page.resources.records.rows[0]["wait_reason"] == "Execution lease"
    window.close()
    window.deleteLater()


def test_deployment_center_native_runs_reopens_and_exports(native, monkeypatch):
    import json
    from PySide6.QtWidgets import QFileDialog
    from uff_host.deployment.models import RunState

    root, service = native
    app = QApplication.instance() or QApplication([])
    binding = (root / "custom.sqlite3", root / "hold.json", 2, "phase5-workspace")
    window = Window(service.ws, service.station, "zh", deployment_binding=binding)
    # The normal release page routes Native packages into the same deployment center.
    window.nav.setCurrentRow(window.pages.index("release_page"))
    window.fleet_action.click()
    page = window.deployments_page
    assert window.nav.currentRow() == window.pages.index("deployments")
    assert page.inspect.isEnabled()
    # A late result from before a supersession permission change cannot be approved.
    with monkeypatch.context() as edits:
        pending = []
        edits.setattr(page, "launch", lambda work, callback: pending.append((work, callback)))
        page.preview_selected()
        page.supersede.toggle()
        work, callback = pending.pop()
        callback(work(None))
        assert page.preview is None and not page.start.isEnabled()
        page.supersede.toggle()
    page.inspect.click()
    wait(app, window)
    plan = page.preview
    assert plan.release_order == ("power", "chassis")
    assert (plan.project_id, plan.station_revision) == ("phase5-workspace", 2)
    assert plan.digest in page.summary.text()
    assert page.graph.points["power/prepare"].x() < page.graph.points["power/activate"].x()
    monkeypatch.setattr(page, "review", lambda _plan: "operator")
    page.start.click()
    wait(app, window)
    assert page.frame.state == RunState.COMPLETED
    assert page.frame.fleet == "COMPLETE"
    assert page.frame.cursor > 20
    assert page.timeline.rows
    resource = next(entry.id for entry in plan.resources if entry.id.startswith("native/"))
    page.timeline_resource.setCurrentIndex(page.timeline_resource.findData(resource))
    allowed = {task.id for task in plan.tasks if any(claim.resource_id == resource for claim in task.claims)}
    assert page.timeline.rows and {row[0] for row in page.timeline.rows} <= allowed
    assert page.frame.progress["power"][0] == page.frame.progress["power"][1]
    assert page.frame.confirmed == {"power", "chassis"}
    assert page.frame.received["power"] == page.frame.progress["power"][1]
    run_id = page.frame.run_id
    window.close()
    window.deleteLater()

    reopened = Window(service.ws, service.station, "en", deployment_binding=binding)
    page = reopened.deployments_page
    page.reload.click()
    wait(app, reopened)
    assert page.history.currentData() == run_id
    page.open_run.click()
    wait(app, reopened)
    assert page.frame.run_id == run_id and "Released" in page.summary.text()
    out = root / "dispatch-report.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(out), "*.json"))
    page.export.click()
    wait(app, reopened)
    report = json.loads(out.read_text())
    assert report["plan_digest"] == plan.digest
    assert report["events"][-1]["sequence"] == page.frame.cursor
    assert any(e["kind"] == "fleet_release_intent" for e in report["events"])
    assert report["latest_attempts"]["power/prepare"]
    reopened.open_page("history")
    wait(app, reopened)
    assert reopened.history_page.table.chosen()["id"] == run_id
    reopened.history_page.open_events()
    wait(app, reopened)
    diagnostics = reopened.diagnostics_page
    assert diagnostics.scope.text() == run_id
    index = next(i for i, row in enumerate(diagnostics.table.records.rows)
                 if row["task"] == "power/prepare" and row["attempt"])
    diagnostics.table.selectRow(index)
    expected = diagnostics.table.chosen()
    diagnostics.open_run()
    wait(app, reopened)
    assert reopened.selection.attempt == expected["attempt"]
    assert page.table.chosen()["id"] == expected["task"]
    assert reopened.detail_value["run_id"] == run_id

    reopened.close()
    reopened.deleteLater()


def test_deployment_center_native_pauses_and_resumes_same_run(native, monkeypatch):
    from uff_host.deployment.models import RunState, TaskState
    from uff_host.update import Client, TransferPaused

    _, service = native
    app = QApplication.instance() or QApplication([])
    window = Window(service.ws, service.station, "en")
    page = window.deployments_page
    window.nav.setCurrentRow(window.pages.index("deployments"))
    page.inspect.click()
    wait(app, window)
    monkeypatch.setattr(page, "review", lambda _plan: "operator")
    original = Client.prepare
    holding = True

    def hold_prepare(client, path, transaction):
        if holding:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if client.pause_requested():
                    raise TransferPaused()
                time.sleep(0.005)
            raise AssertionError("GUI did not send the pause command")
        return original(client, path, transaction)

    monkeypatch.setattr(Client, "prepare", hold_prepare)
    page.start.click()
    end = time.monotonic() + 10
    while time.monotonic() < end:
        app.processEvents()
        if page.frame and any(k.endswith("/prepare") and state == TaskState.RUNNING
                              for k, state in page.frame.states.items()):
            break
        time.sleep(0.004)
    assert page.pause_run.isEnabled()
    assert not window.close()
    page.pause_run.click()
    wait(app, window)
    run_id = page.frame.run_id
    assert page.frame.state == RunState.PAUSED
    assert any(state == TaskState.PAUSED for state in page.frame.states.values())
    holding = False
    page.continue_run.click()
    wait(app, window)
    assert page.frame.state == RunState.COMPLETED
    assert page.frame.run_id == run_id
    window.close()
    window.deleteLater()


def test_independent_queries_and_compute_complete_during_a_deployment_lane(bench):
    from threading import Event
    from uff_studio.runtime.operations import Operation

    _, service = bench
    app = QApplication.instance() or QApplication([])
    window = Window(service.ws, service.station, "en")
    gate = Event()
    results = []

    def hold(_):
        assert gate.wait(10)

    try:
        assert window.launch(hold, lambda _: None)
        assert not window.operations.available(Operation.CHANGE_CONTEXT)
        assert window.launch_read(lambda _: "journal", results.append)
        assert window.launch_compute(lambda _: "compare", results.append)
        deadline = time.monotonic() + 6
        while len(results) < 2 and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.004)
        assert set(results) == {"journal", "compare"} and window.worker is not None
        assert not window.launch(lambda _: "second write")
    finally:
        gate.set()
        wait(app, window)
        window.close()
        window.deleteLater()


def test_background_failure_does_not_leak_after_project_switch(bench):
    from threading import Event

    _, service = bench
    app = QApplication.instance() or QApplication([])
    window = Window(service.ws, service.station, "en")
    projects = window.projects
    other = projects.create("Other")
    gate = Event()

    def stale(_):
        assert gate.wait(10)
        raise RuntimeError("old project evidence")

    try:
        assert window.launch_read(stale)
        window.activate_project(projects, other)
        gate.set()
        wait(app, window)
        assert not any(kind == "error" for _, kind, _ in window.logs)
        assert window.project_id == other
    finally:
        gate.set()
        wait(app, window)
        window.close()
        window.deleteLater()


def test_deployment_center_native_unified_single_creates_one_managed_run(native, monkeypatch):
    from uff_host.deployment.models import RunState
    from uff_studio.pages.create_deployment import CreateDeployment

    _, service = native
    app = QApplication.instance() or QApplication([])
    window = Window(service.ws, service.station, "en")
    page = window.deployments_page
    image = next(a["digest"] for a in service.ws.artifacts() if a["name"] == "power.ufi")
    monkeypatch.setattr(CreateDeployment, "exec", lambda dialog: 1)
    monkeypatch.setattr(CreateDeployment, "values", lambda dialog: ("single_device", {"power": image}, False))
    page.new_plan.click()
    wait(app, window)
    assert page.preview.policy == "independent" and len(page.preview.jobs) == 1
    assert not page.context.history()
    monkeypatch.setattr(page, "review", lambda plan: "engineer")
    page.start.click()
    wait(app, window)
    assert page.frame.state == RunState.COMPLETED and page.frame.confirmed == {"power"}
    assert len(page.context.history()) == 1
    window.close()


def test_site_authority_disables_legacy_write_controls(bench):
    from uff_host.api import Endpoint

    _, service = bench
    app = QApplication.instance() or QApplication([])
    service.station.endpoints["power"] = Endpoint("serial", "test-route", {"power_domain": "main"})
    window = Window(service.ws, service.station, "en")
    window.upgrade_page.update_pause()
    for button in window.upgrade_page.write_buttons:
        assert not button.isEnabled()
        assert "managed" in button.toolTip().lower()
    window.close()
