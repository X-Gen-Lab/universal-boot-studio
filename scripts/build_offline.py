"""Assemble an offline wheel bundle for the current Python and operating system."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from install_offline import runtime


def wheel_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--sdk-dir", type=Path, default=Path("build/wheels"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.destination.resolve()
    output.mkdir(parents=True, exist_ok=True)
    lock = json.loads((root / "sdk-lock.json").read_bytes())
    commit, timestamp = subprocess.check_output(
        ["git", "-C", str(root), "show", "-s", "--format=%H %ct", "HEAD"], text=True
    ).split()
    wheels = [args.sdk_dir.resolve() / lock[name]["wheel"] for name in ("host", "tools")]
    for name, wheel in zip(("host", "tools"), wheels, strict=True):
        if wheel_hash(wheel) != lock[name]["sha256"]:
            raise SystemExit(f"{name} wheel disagrees with source lock")
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check"]
    with tempfile.TemporaryDirectory(prefix="uff-offline-") as temp:
        bundle = Path(temp) / "bundle"
        wheelhouse = bundle / "wheels"
        wheelhouse.mkdir(parents=True)
        local = Path(temp) / "local"
        subprocess.run([*pip, "wheel", "--no-deps", "-w", str(local), str(root)],
                       env={**os.environ, "SOURCE_DATE_EPOCH": timestamp}, check=True)
        studio, = local.glob("*.whl")
        subprocess.run([*pip, "download", "--only-binary=:all:", "-d", str(wheelhouse),
                        str(studio), *map(str, wheels)], check=True)
        target = runtime()
        manifest = dict(schema=1, runtime=target, studio=lock["studio"], commit=commit, sdk_lock=lock,
                        wheels={p.name: wheel_hash(p) for p in sorted(wheelhouse.glob("*.whl"))})
        (bundle / "bundle.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        shutil.copyfile(root / "scripts/install_offline.py", bundle / "install.py")
        shutil.copyfile(root / "docs/offline-install.md", bundle / "README.md")
        path = output / ("uff-studio-" + lock["studio"] + "-" + target["platform"] + "-" +
                         target["machine"] + "-py" + "".join(map(str, target["python"])))
        archive = Path(shutil.make_archive(str(path), "zip", bundle))
        archive.with_suffix(".zip.sha256").write_text(f"{wheel_hash(archive)}  {archive.name}\n", encoding="ascii")
        print(archive)


if __name__ == "__main__":
    main()
