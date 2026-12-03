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
    while window.worker is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.004)
    assert window.worker is None


def test_live_language_worker_and_restore(bench):
    root, s = bench
    app = QApplication.instance() or QApplication([])
    w = Window(s.ws, s.station, "zh")
    w.show()
    app.processEvents()
    assert w.nav.item(1).text() == "固件制品"
    w.nav.setCurrentRow(1)
    w.artifact_view(False)
    wait(app, w)
    assert w.detail_value["verification"] == "format_valid"
    w.languages.setCurrentIndex(w.languages.findData("en"))
    assert w.nav.item(1).text() == "Firmware artifacts"
    assert "Structure inspected" in w.inspector.toPlainText()
    assert w.ws.setting("language") == "en"
    dlg = Builder(w.t, w)
    assert dlg.page(0).title() == "Firmware input"
    w.boards_page.load_selected()
    wait(app, w)
    assert w.boards_page.parts.records.rowCount() > 2
    w.set_theme()
    w.close()
    assert w.ws.setting("layout") and w.ws.setting("theme") == "dark"
    w.deleteLater()


def test_gui_update_preflight_and_confirmation(native):
    _, s = native
    app = QApplication.instance() or QApplication([])
    w = Window(s.ws, s.station, "en")
    w.nav.setCurrentRow(w.pages.index("upgrade"))
    w.target.setCurrentIndex(w.target.findData("power"))
    w.image.setCurrentIndex(w.image.findData(artifact(s, "power.ufi")))
    w.preflight()
    wait(app, w)
    assert w.prechecked and w.prechecked["identity"]["component_id"] == 1
    w.bind.setChecked(True)
    w.run_update("start")
    wait(app, w)
    row = s.ws.jobs()[0]
    assert w.detail_value["state"] == "success" and w.bar_committed.value() == 100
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
        assert window.pause_btn.isEnabled()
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
        assert not window.pause_btn.isEnabled()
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
        assert window.s.station is None and window.prechecked is None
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
