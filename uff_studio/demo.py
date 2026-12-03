"""Create an isolated two-board Native development station."""

import argparse
import json
from pathlib import Path
import sys

from uff_tools.api import ImageRequest, RELOCATABLE, build_image, build_release, generate_development_key
from .workspace import Workspace
from .service import Services
from uff_host.api import Station


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def create(directory):
    root = Path(directory).absolute()
    root.mkdir(parents=True, exist_ok=False)
    keys = root / "dev-keys"
    keys.mkdir(mode=0o700)
    for key in ("image", "release"):
        generate_development_key(keys / (key + ".pem"), root / (key + ".sec1"))
    policy = {
        "fleet": "bench",
        "release_keys": {"9": {"public": "release.sec1", "revoked": False}},
        "targets": {},
    }
    station = {"instance": "native-" + root.name, "policy": "policy.json", "endpoints": {}}
    # This fixture models an interlock for file-backed devices only.
    fixture = Path(__file__).with_name("native_interlock.py").absolute()
    station["interlock"] = [sys.executable, str(fixture), str(root / "native.hold")]
    spec = {"fleet": "bench", "version": "1.2.0", "sequence": 1, "components": []}
    for component, target in enumerate(("power", "chassis"), 1):
        (root / (target + ".bin")).write_bytes(bytes(range(256)) * (35 + component))
        request = ImageRequest(1, 1, component, 1, "1.2.0", 7, RELOCATABLE)
        build_image(root / (target + ".bin"), root / (target + ".ufi"), keys / "image.pem", request)
        policy["targets"][target] = dict(
            vendor_id=1,
            product_id=1,
            component_id=component,
            keys={"1": {"public": "image.sec1", "revoked": False}},
        )
        station["endpoints"][target] = dict(
            kind="native",
            address=target + ".nor",
            options=dict(
                strategy="swap" if component == 1 else "copy",
                component=component,
                public="image.sec1",
                self_test="pass",
            ),
        )
        spec["components"].append(
            dict(
                name=target,
                image=target + ".ufi",
                encoding={"compression": "zlib"},
                requires={} if component == 1 else {"power": ">=1.2.0"},
            )
        )
    save(root / "policy.json", policy)
    save(root / "station.json", station)
    save(root / "release.json", spec)
    build_release(root / "release.json", root / "policy.json", 9, keys / "release.pem", root / "bench.ufr")
    services = Services(Workspace(root / "workspace"), Station(root / "station.json"))
    for name in ("power.ufi", "chassis.ufi", "bench.ufr"):
        services.import_artifact(root / name)
    return root


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("new_directory")
    args = p.parse_args()
    print(create(args.new_directory))
