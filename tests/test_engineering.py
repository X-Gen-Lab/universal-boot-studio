from dataclasses import replace
import json
from pathlib import Path
import sqlite3

import pytest
from uff_tools.api import ImageRequest, generate_development_key
from uff_studio.application.profiles import board_parameters
from uff_studio.service import Services
from uff_studio.workspace import Workspace


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "engineering"


def sample(kind):
    return json.loads((EXAMPLES / f"{kind}.json").read_text())


def test_project_profiles_are_versioned_isolated_and_trace_exact_build(tmp_path):
    ws = Workspace(tmp_path / "project")
    catalog = ws.engineering
    with pytest.raises(ValueError, match="REFERENCE"):
        catalog.save(sample("product"))
    board = sample("board")
    version = catalog.save(board)
    assert version == catalog.save(board)
    for kind in ("product", "station", "instance"):
        catalog.save(sample(kind))
    with pytest.raises(ValueError, match="REVISION"):
        catalog.save(dict(board, name="changed"))
    catalog.save(dict(board, revision=2, name="revision two"))
    product_digest = catalog.save(sample("product"))
    assert catalog.document(product_digest)["references"]["power"] == version
    assert len(catalog.profiles()) == 5
    assert not Workspace(tmp_path / "other").engineering.profiles()
    source, private = tmp_path / "input.bin", tmp_path / "signer.pem"
    generate_development_key(private, tmp_path / "public.sec1")
    source.write_bytes(b"sample-app")
    parameters = board_parameters(board)
    capacity = parameters.pop("capacity")
    request = ImageRequest(**parameters, version="1.2.3", counter=3)
    services = Services(ws)
    copied = tmp_path / "copy.bin"
    copied.write_bytes(private.read_bytes())
    with pytest.raises(ValueError, match="PRIVATE_INPUT"):
        services.build(copied, private, request, capacity, board=version)
    assert not ws.sources()
    with pytest.raises(ValueError, match="PROFILE_PARAMETERS"):
        services.build(source, private, replace(request, component=2), capacity, board=version)
    artifact = services.build(source, private, request, capacity, board=version)
    receipt, = services.firmware_details(artifact)["build_records"]
    assert (receipt["artifact_digest"], receipt["source_digest"], receipt["board_profile_digest"]) == (
        artifact, ws.sources()[0]["digest"], version)
    assert "signer.pem" not in str(receipt)
    with sqlite3.connect(catalog.path) as db:
        db.execute("PRAGMA user_version=9")
    with pytest.raises(ValueError, match="PROFILE_SCHEMA"):
        catalog.save(board)


def test_builder_pins_template_and_topology_routes_to_registered_target(tmp_path):
    from PySide6.QtWidgets import QApplication
    from uff_studio.widgets import Builder
    from uff_studio.pages.devices import DeviceCenter
    from uff_studio.i18n import tr
    from PySide6.QtWidgets import QPushButton
    from types import SimpleNamespace
    from uff_host.api import Endpoint

    app = QApplication.instance() or QApplication([])
    text = lambda key: tr("en", key)
    catalog = Workspace(tmp_path).engineering
    board = sample("board")
    fingerprint = catalog.save(board)
    catalog.save(sample("product"))
    builder = Builder(text, profiles=[(catalog.profiles("board")[0], board)])
    builder.board.setCurrentIndex(1)
    assert builder.board.currentData() == fingerprint and builder.fields["vendor"].isReadOnly()
    assert builder.values()[2].hw_min == 1
    center = DeviceCenter(text, lambda fn, key: fn(text(key)), lambda *a: QPushButton(),
                          lambda: None, lambda: None, lambda: None, lambda value: None)
    center.configure(SimpleNamespace(native=None, endpoints={"power": Endpoint("serial", "fixture", {})}))
    center.set_topology(catalog.profiles(), catalog)
    center.topology.selectRow(0)
    center.topology.activated.emit(center.topology.currentIndex())
    assert center.current()["target"] == "power"
    center.close()
    builder.close()


def test_product_release_preserves_constraints_and_expires_device_comparison():
    from PySide6.QtWidgets import QApplication
    from uff_studio.release_editor import ReleaseEditor
    from uff_studio.pages.artifact_details import ArtifactDetails
    from uff_studio.application.devices import Observation
    from time import monotonic

    app = QApplication.instance() or QApplication([])
    editor = ReleaseEditor(str, [], ["power", "chassis"])
    editor.apply_product({"id": "robot", "components": [{"id": "power"}, {"id": "chassis"}],
                          "dependencies": [{"from": "chassis", "requires": "power", "minimum_version": "1.2.0"}]})
    spec, _, _ = editor.values()
    assert spec["components"][1]["requires"] == {"power": ">=1.2.0"}
    details = ArtifactDetails(str, lambda fn, key: fn(key), release=True)
    member = {"name": "power", "version": "1.2.0", "security_counter": 2, "manifest_digest": "1" * 64}
    details.members = [member]
    observed = Observation("power", "device_online", "fixture time", monotonic(), {"running_image": member})
    for sample, status in [
        (observed, "image_matches"),
        (replace(observed, data={"running_image": dict(member, manifest_digest="2" * 64)}), "image_differs"),
        (replace(observed, measured=monotonic() - 31), "device_unknown"),
    ]:
        details.refresh_matrix({"power": sample})
        assert details.matrix.records.rows[0]["state"] == status
    editor.close()
    details.close()
