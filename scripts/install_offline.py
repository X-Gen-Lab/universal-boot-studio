"""Verify and install a platform Studio bundle into a new virtual environment."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import venv


def runtime():
    return dict(platform=sys.platform, machine=platform.machine().lower(),
                python=list(sys.version_info[:2]), implementation=platform.python_implementation())


def verify(root):
    manifest = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    if manifest["schema"] != 1 or manifest["runtime"] != runtime():
        raise SystemExit("平台或 Python 版本不匹配 / This bundle requires the recorded platform and Python version.")
    paths = sorted((root / "wheels").glob("*.whl"))
    if not paths or {path.name for path in paths} != manifest["wheels"].keys():
        raise SystemExit("安装包缺少文件 / The bundle's wheel inventory is incomplete.")
    for path in paths:
        with path.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if digest != manifest["wheels"][path.name]:
            raise SystemExit("摘要不匹配 / Wheel digest mismatch: " + path.name)
    return paths


def install(root, target):
    paths = verify(root)
    if target.exists():
        raise SystemExit("请选择新安装目录 / Select a new installation directory.")
    target.mkdir(parents=True, exist_ok=False)
    venv.EnvBuilder(with_pip=True).create(target)
    python = target / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    pip = [str(python), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    subprocess.run([*pip, "install", "--no-index", "--no-deps", *map(str, paths)], check=True)
    subprocess.run([*pip, "check"], check=True)
    return python


def smoke(python):
    # Verify the installed files rather than importing from the source checkout.
    source = """
import os
from pathlib import Path
from PySide6.QtWidgets import QApplication
from uff_studio.window import Window
from uff_studio.workspace import Workspace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
app = QApplication([])
window = Window(Workspace(Path.cwd() / "empty"), lang="zh")
window.show()
app.processEvents()
for page in window.pages:
    window.open_page(page)
    app.processEvents()
window.languages.setCurrentIndex(window.languages.findData("en"))
assert window.nav.item(window.pages.index("firmware")).text() == "Firmware artifacts"
assert window.close()
"""
    with tempfile.TemporaryDirectory(prefix="uff-offline-smoke-") as temp:
        subprocess.run([str(python), "-I", "-c", source], cwd=temp, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    python = install(Path(__file__).resolve().parent, args.destination.resolve())
    if args.smoke:
        smoke(python)
    print(f'"{python}" -m uff_studio')


if __name__ == "__main__":
    main()
