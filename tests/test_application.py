from concurrent.futures import ThreadPoolExecutor
import struct

import pytest
from uff_tools.api import (
    ImageRequest,
    RELOCATABLE,
    board_profile,
    build_with_provider,
    reference_boards,
    verify_image,
)
from uff_tools.formats import payload
from uff_tools.signing import DevelopmentSigner
from uff_host.api import resource_lock
from uff_studio.workspace import Workspace
from conftest import artifact


def test_concurrent_import_and_crash_recovery(bench):
    root, s = bench
    with ThreadPoolExecutor(4) as executor:
        assert len(set(executor.map(s.import_artifact, [root / "power.ufi"] * 12))) == 1
    assert len(s.ws.artifacts()) == 3
    with resource_lock("test-crash"):
        j = s.ws.create_job("test-crash", {"target": "local"})
        s.ws.record(j, "running", state="running")
        assert Workspace(s.ws.root).job(j)["state"] == "running"
    assert Workspace(s.ws.root).job(j)["state"] == "interrupted"


def test_hex_gaps_bounds_checksum_and_elf(tmp_path):
    from intelhex import IntelHex

    src = tmp_path / "test.hex"
    h = IntelHex({0x800: 1, 0x801: 2, 0x806: 3})
    h.write_hex_file(str(src))
    with payload(src, 0x800, 7) as p:
        assert p.read_bytes() == b"\x01\x02\xff\xff\xff\xff\x03"
    with pytest.raises(ValueError, match="ADDRESS_RANGE"), payload(src, 0x800, 6):
        pass
    src.write_text(":010800000100\n:00000001FF\n")
    with pytest.raises(Exception), payload(src, 0x800, 6):
        pass
    # ELF64 ET_EXEC with a file-backed PT_LOAD and a larger zero-init RAM extent.
    hdr = struct.pack(
        "<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01" + b"\0" * 9, 2, 62, 1, 0x800, 64, 0, 0, 64, 56, 1, 0, 0, 0
    )
    ph = struct.pack("<IIQQQQQQ", 1, 5, 120, 0x800, 0x800, 3, 15, 1)
    elf = tmp_path / "app.elf"
    elf.write_bytes(hdr + ph + b"abc")
    with payload(elf, 0x800, 3) as p:
        assert p.read_bytes() == b"abc"
    with pytest.raises(ValueError), payload(elf, RELOCATABLE, 3):
        pass


def test_provider_verifies_before_publication(bench):
    root, s = bench
    req = ImageRequest(1, 1, 1, 1, "1.2.0", 7, RELOCATABLE)
    key = root / "dev-keys/image.pem"
    pub = (root / "image.sec1").read_bytes()
    dst = root / "new.ufi"
    build_with_provider(root / "power.bin", dst, DevelopmentSigner(key), pub, req)
    good = dst.read_bytes()
    assert verify_image(dst, pub)["version"] == "1.2.0"
    with pytest.raises(ValueError):
        build_with_provider(
            root / "power.bin", dst, DevelopmentSigner(root / "dev-keys/release.pem"), pub, req
        )
    assert dst.read_bytes() == good


def test_reference_geometry_rejects_overlap(tmp_path):
    profiles = reference_boards()
    assert len(profiles) >= 2
    for p in profiles:
        r = board_profile(p)
        assert (
            r["addresses"]["primary"] == r["flash_base"] + r["partitions"]["primary"][0] + r["envelope_size"]
        )
    p = profiles[0]
    import re

    broken = tmp_path / "broken.toml"
    broken.write_text(re.sub(r"(primary\s*=\s*\[)[^,]+", r"\g<1>0", p.read_text()))
    with pytest.raises(ValueError):
        board_profile(broken)


def test_release_compose_uses_snapshot_and_validates_dependencies(bench):
    root, s = bench
    members = [
        dict(name=n, digest=artifact(s, n + ".ufi"), requires={}, encoding={}) for n in ("power", "chassis")
    ]
    spec = dict(fleet="bench", version="2.0.0", sequence=2, components=members)
    members[0]["requires"] = {"chassis": ">=1.0.0"}
    key = root / "dev-keys/release.pem"
    digest = s.compose(spec, 9, key)
    assert s.inspect(digest, "ufr")["order"] == ["chassis", "power"]
    members[1]["requires"] = {"power": ">=1.0.0"}
    with pytest.raises(ValueError):
        s.compose(spec, 9, key)


def test_headless_sdk_imports_no_qt_and_cli_matches_workspace(bench):
    from uff_host.cli import main
    import subprocess
    import sys

    root, s = bench
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from uff_host.jobs import DeploymentService; "
            "import sys; assert not any(k.startswith('PySide') for k in sys.modules)",
        ],
        check=True,
    )
    assert (
        main(
            [
                "--workspace",
                str(s.ws.root),
                "--station",
                str(root / "station.json"),
                "import",
                str(root / "power.ufi"),
            ]
        )
        == 0
    )
    assert len(s.ws.artifacts()) == 3


def test_compare_payload_differences_and_signed_metadata(bench, tmp_path):
    root, service = bench
    req = ImageRequest(1, 1, 1, 1, "1.2.0", 7, RELOCATABLE)
    key = root / "dev-keys/image.pem"
    content = tmp_path / "app.bin"
    content.write_bytes(b"a" * 65537)
    left = service.build(content, key, req, 70000)
    content.write_bytes(b"a" * 65536 + b"bc")
    right = service.build(content, key, req, 70000)
    result = service.compare_images(left, right)
    assert result["first_payload_difference"] == 65536
    assert result["different_payload_bytes"] == 2
    assert "payload_digest" in result["changed_fields"]
    assert result["left_image"]["version"] == "1.2.0"
    same = service.compare_images(right, right)
    assert same["different_payload_bytes"] == 0 and same["first_payload_difference"] is None


def test_static_ui_keys_have_unique_translations():
    import ast
    from pathlib import Path
    from uff_studio import i18n

    rows = [row.split("|", 2) for row in i18n.ROWS.strip().splitlines()]
    assert len(rows) == len({key for key, _, _ in rows})
    assert all(zh.strip() and en.strip() for _, zh, en in rows)
    positions = {"t": 0, "translate": 0, "tr": 1, "textbind": 1, "bind": 1, "label": 0, "button": 0}
    for path in Path(i18n.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            index = positions.get(name)
            if index is None or index >= len(node.args):
                continue
            arg = node.args[index]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert arg.value in i18n.CAT, (path.name, node.lineno, arg.value)
