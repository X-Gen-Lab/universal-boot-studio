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
