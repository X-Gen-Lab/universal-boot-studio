from types import SimpleNamespace

from uff_host.api import Endpoint
from uff_studio.application.devices import Observation, conflicting_targets


def test_observation_freshness_and_overlapping_can_routes():
    sample = Observation("power", "device_online", "", 10, {})
    assert sample.state(40) == "device_online"
    assert sample.state(41) == "device_stale"
    station = SimpleNamespace(endpoints={
        "power": Endpoint("can", "can0", {"tx": 12, "rx": 13}),
        "chassis": Endpoint("can", "can0", {"tx": 14, "rx": 13}),
        "sensor": Endpoint("can", "can0", {"tx": 15, "rx": 16}),
        "lift": Endpoint("can", "can1", {"tx": 12, "rx": 13}),
    })
    assert conflicting_targets(station) == {"power", "chassis"}


def test_source_catalog_verifies_snapshot_and_keeps_kinds(tmp_path):
    import hashlib
    import pytest
    from uff_host.api import Rejected
    from uff_studio.workspace import Workspace

    ws = Workspace(tmp_path / "project")
    for kind in ("bin", "elf"):
        source = tmp_path / f"app.{kind}"
        source.write_bytes(b"firmware")
        digest = ws.import_source(source)
        assert digest == hashlib.sha256(source.read_bytes()).hexdigest()
        with ws.source_snapshot(digest, kind) as snap:
            assert snap.name == source.name and snap.read_bytes() == b"firmware"
    assert {row["kind"] for row in ws.sources()} == {"bin", "elf"}
    assert ws.artifacts() == []
    ws.source_path(digest, "bin").write_bytes(b"corrupt")
    with pytest.raises(Rejected, match="DIGEST"):
        with ws.source_snapshot(digest, "bin"):
            pytest.fail("a corrupt snapshot was published")


def test_diagnostics_page_uses_bounded_cursor_over_large_journal(tmp_path):
    from uff_studio.application.diagnostics import PAGE_SIZE, event_page
    from uff_studio.workspace import Workspace

    ws = Workspace(tmp_path / "diagnostics")
    job = ws.create_job("device/power", {"target": "power"})
    with ws.connection() as db:
        db.execute(
            """WITH RECURSIVE seq(n) AS (VALUES(2) UNION ALL SELECT n+1 FROM seq WHERE n<100000)
               INSERT INTO events SELECT ?,n,'2026-12-06T00:00:00.000+00:00',
               CASE n%2 WHEN 0 THEN 'frame' ELSE 'status' END,
               '{"command":2,"secret":"sensitive","received":24}' FROM seq""", (job,),
        )
    rows = event_page(ws, None, "diagnostic_legacy", job, "diagnostic_protocol", "power")
    assert len(rows) == PAGE_SIZE + 1
    assert rows[0]["sequence"] == 100000
    assert rows[0]["payload"] == {"command": 2, "received": 24}
    cursor = rows[PAGE_SIZE - 1]["cursor"]
    ws.record(job, "frame", {"command": 3})
    older = event_page(ws, None, "diagnostic_legacy", job, "diagnostic_protocol", "power", before=cursor)
    assert older[0]["sequence"] == 100000 - PAGE_SIZE * 2
    assert event_page(ws, None, "diagnostic_legacy", job, "diagnostic_protocol", "other") == []
    ws.record(job, "blocked", {"transaction": 36, "detail": "/key-path"})
    warning, = event_page(ws, None, "diagnostic_legacy", job, transaction="0x24", problems_only=True)
    assert warning["payload"] == {"transaction": 36}
    assert warning["severity"] == "diagnostic_warning"


def test_managed_diagnostics_scope_isolated(tmp_path):
    from uff_host.deployment.models import Approval, DeploymentPlan, Task
    from uff_host.persistence.station import StationStore
    from uff_studio.application.diagnostics import event_page

    database = tmp_path / "station.sqlite3"
    store = StationStore(database, "test-station")
    runs = []
    for project in ("test-a", "test-b"):
        plan = DeploymentPlan(project, "test-station", 1, "1" * 64, "2" * 64, "v1", "independent",
                              (), (), (), (Task("hold", "hold"),))
        approval = Approval(plan.digest, 1, "operator", (), store.now() + 60)
        runs.append(store.submit(plan, approval, "test").id)
    context = SimpleNamespace(database=database, project_id="test-a", station_id="test-station")
    events = event_page(None, context, "diagnostic_managed")
    assert [event["subject"] for event in events] == [runs[0]]
    assert event_page(None, context, "diagnostic_managed", runs[1]) == []


def test_production_recipe_checks_fixture_and_unique_scans(bench):
    import json
    import pytest
    from uff_studio.application.production import Recipe

    root, service = bench
    files = {a["name"]: a["digest"] for a in service.ws.artifacts()}
    path = root / "batch.json"
    fixtures = {target: files[target + ".ufi"] for target in service.station.endpoints}
    recipe = {"schema": 1, "name": "assembly", "station": service.station.instance, "fixtures": fixtures}
    path.write_text(json.dumps(recipe))
    loaded = Recipe.load(path, service.station, set(files.values()))
    assert loaded.scanned({"power": " UNIT-01 "}) == {"power": "UNIT-01"}
    with pytest.raises(ValueError, match="PRODUCTION_SCAN"):
        loaded.scanned({"power": "UNIT-01", "chassis": "UNIT-01"})
    path.write_text(json.dumps(dict(recipe, fixtures={"wrong-device": files["power.ufi"]})))
    with pytest.raises(ValueError, match="PRODUCTION_RECIPE"):
        Recipe.load(path, service.station, set(files.values()))


def test_native_production_batch_links_labels_to_verified_targets(native):
    import json
    from uff_host.deployment.models import RunState
    from uff_studio.application.production import Batch, Recipe, trace_rows
    from uff_studio.runtime.dispatch import DispatchContext, DispatchSession

    root, service = native
    files = {a["name"]: a["digest"] for a in service.ws.artifacts()}
    fixtures = {t: files[t + ".ufi"] for t in service.station.endpoints}
    context = DispatchContext.from_station(service.ws, service.station)
    path = root / "batch.json"
    path.write_text(json.dumps({"schema": 1, "name": "assembly", "station": context.station_id,
                                "fixtures": fixtures}))
    recipe = Recipe.load(path, service.station, set(files.values()))
    executor = context.executor("independent")
    plan = executor.plan(fixtures)
    labels = {"power": "POWER-01", "chassis": "CHASSIS-02"}
    batch = Batch.prepare(recipe, labels, plan)
    frame = DispatchSession(context).run(lambda *_: None, plan=plan, operator="operator", batch=batch)
    assert frame.state == RunState.COMPLETED
    assert frame.confirmed == set(labels)
    trace = trace_rows(context)
    assert {row["target"]: row["serial_label"] for row in trace} == labels
    assert {(row["run"], row["state"]) for row in trace} == {(frame.run_id, "succeeded")}


def test_deployment_review_requires_final_approval_and_operator():
    from PySide6.QtWidgets import QApplication, QWizard
    from uff_studio.pages.deployment_review import DeploymentReview

    app = QApplication.instance() or QApplication([])
    wizard = DeploymentReview(str, ({"station": "fixture"}, {}, {}, {}), ask_operator=True)
    from uff_studio.pages.inspector import EvidenceView
    first = wizard.page(0).findChild(EvidenceView)
    assert first.structure.topLevelItemCount() == 1
    assert "fixture" in first.toPlainText()
    assert '"station": "fixture"' in first.raw.toPlainText()
    wizard.show()
    for page in range(4):
        assert wizard.currentId() == page
        wizard.next()
    assert not wizard.button(QWizard.FinishButton).isEnabled()
    wizard.approved.setChecked(True)
    wizard.operator.setText("   ")
    assert not wizard.validateCurrentPage()
    wizard.operator.setText("operator-1")
    app.processEvents()
    assert wizard.button(QWizard.FinishButton).isEnabled()
    assert wizard.validateCurrentPage()
    wizard.close()


def test_candidate_release_binds_offline_assets_to_source_and_sdk_lock(tmp_path):
    from hashlib import sha256
    import json
    from zipfile import ZipFile

    import pytest
    from scripts.release_receipt import collect_offline, release_tag

    from pathlib import Path
    from scripts.release_receipt import open_hardware_orders
    gates = Path(__file__).resolve().parents[1] / "docs/hardware-gates.json"
    assert open_hardware_orders(gates) == [f"H{i}" for i in range(1, 8)]
    unverified = json.loads(gates.read_text())
    unverified["orders"][0]["status"] = "passed"
    draft = tmp_path / "incorrect-gates.json"
    draft.write_text(json.dumps(unverified))
    with pytest.raises(ValueError, match="physical work orders"):
        open_hardware_orders(draft)
    assert release_tag("0.5.0rc1") == "v0.5.0-rc.1"
    assert release_tag("0.3.0rc1") == "v0.3.0-rc.1"
    assert release_tag("0.1.1") == "v0.1.1"
    with pytest.raises(ValueError):
        release_tag("0.3.0.dev0")
    wheels = {"universal_boot_studio-0.3.0rc1-py3-none-any.whl": b"studio",
              "host-locked.whl": b"host", "tools-locked.whl": b"tools"}
    digests = {name: sha256(content).hexdigest() for name, content in wheels.items()}
    lock = {"studio": "0.3.0rc1",
            "host": {"wheel": "host-locked.whl", "sha256": digests["host-locked.whl"]},
            "tools": {"wheel": "tools-locked.whl", "sha256": digests["tools-locked.whl"]}}
    folder = tmp_path / "offline"
    dist = tmp_path / "dist"
    dist.mkdir()
    for runner, platform in (("ubuntu-24.04", "linux"), ("macos-latest", "darwin"), ("windows-latest", "win32")):
        archive = folder / f"offline-{runner}-py3.11" / f"uff-studio-{platform}.zip"
        archive.parent.mkdir(parents=True)
        with ZipFile(archive, "w") as bundle:
            bundle.writestr("bundle.json", json.dumps(
                dict(schema=1, studio=lock["studio"], commit="a" * 40, sdk_lock=lock, wheels=digests,
                     runtime=dict(platform=platform, python=[3, 11], implementation="CPython"))))
            bundle.writestr("README.md", "Install")
            bundle.writestr("install.py", "")
            bundle.writestr("wheels/", "")
            for name, wheel in wheels.items():
                bundle.writestr("wheels/" + name, wheel)
        archive.with_suffix(".zip.sha256").write_text(
            f"{sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
        )
    with pytest.raises(ValueError, match="does not match the release"):
        collect_offline(folder, dist, lock, "b" * 40)
    assets = collect_offline(folder, dist, lock, "a" * 40)
    assert {item["runtime"]["platform"] for item in assets} == {"linux", "darwin", "win32"}
    assert len(list(dist.glob("*.zip"))) == 3


def test_application_context_discards_a_to_b_to_a_callback_and_clears_station(bench):
    from uff_studio.application.context import ApplicationController
    from uff_studio.projects import Projects

    _, service = bench
    controller = ApplicationController(service.ws, service.station, service.station.native)
    original = controller.current
    delivered = []
    delayed = controller.capture(delivered.append)
    delayed("first")
    projects = original.projects
    other = projects.create("Other")
    controller.activate(projects, other)
    controller.activate(projects, Projects.DEFAULT)
    delayed("stale")
    assert delivered == ["first"]
    assert controller.current.generation == original.generation + 2
    assert controller.current.station is None
    assert original.station is service.station
    assert controller.current.workspace.root == original.workspace.root


def test_projection_gap_replays_authoritative_snapshot_without_partial_delta():
    from types import SimpleNamespace
    from uff_host.deployment.models import DeploymentEvent, RunState
    from uff_studio.runtime.projections import RunProjection

    def progress(sequence, value):
        payload = f'{{"committed":{value},"received":{value},"total":10}}'.encode()
        return DeploymentEvent("run", sequence, "device_progress", "prepare", "device", None, payload)

    class Journal:
        requested = []

        def snapshot(self, project_id, run_id, *, after=0):
            assert (project_id, run_id) == ("project", "run")
            self.requested.append(after)
            entries = (progress(3, 7),) if after else (
                progress(1, 2), progress(2, 5), progress(3, 7),
            )
            return SimpleNamespace(cursor=3, events=entries, state=RunState.RUNNING,
                                   expires_at=1000, release_state=None, task_states={})

    projection = RunProjection(SimpleNamespace(project_id="project"), "run")
    projection.apply((progress(1, 2), progress(1, 2)))
    journal = Journal()
    frame = projection.frame(journal)
    assert journal.requested == [1, 0]
    assert frame.cursor == 3 and frame.progress == {"device": (7, 10)}
    assert not frame.confirmed


def test_task_table_keeps_persistent_selection_during_updates_and_reordering():
    from PySide6.QtCore import QPersistentModelIndex
    from PySide6.QtWidgets import QApplication
    from uff_studio.widgets import Table

    app = QApplication.instance() or QApplication([])
    view = Table(["id", "state"], str)
    resets, changes = [], []
    view.records.modelReset.connect(lambda: resets.append(True))
    view.records.dataChanged.connect(lambda *_: changes.append(True))
    view.sync([{"id": "a", "state": "pending"}, {"id": "b", "state": "pending"}], lambda row: row["id"])
    view.selectRow(1)
    tracked = QPersistentModelIndex(view.currentIndex())
    view.sync([{"id": "b", "state": "running"}, {"id": "c", "state": "pending"}], lambda row: row["id"])
    app.processEvents()
    assert tracked.isValid() and tracked.row() == 0
    assert view.chosen()["id"] == "b" and view.chosen()["state"] == "running"
    assert not resets and changes
    view.close()
