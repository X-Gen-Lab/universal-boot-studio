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
    context = SimpleNamespace(database=database, project_id="test-a")
    events = event_page(None, context, "diagnostic_managed")
    assert [event["subject"] for event in events] == [runs[0]]
    assert event_page(None, context, "diagnostic_managed", runs[1]) == []
