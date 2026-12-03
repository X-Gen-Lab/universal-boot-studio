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
    w.load_board(w.profiles.currentData())
    wait(app, w)
    assert w.parts.records.rowCount() > 2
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
