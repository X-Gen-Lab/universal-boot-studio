"""Build the public qualification receipt from JUnit artifacts for a tagged release."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_DEFLATED


def gh(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], text=True))


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def release_tag(version):
    match = re.fullmatch(r"([0-9]+\.[0-9]+\.[0-9]+)(?:rc([1-9][0-9]*))?", version)
    if match is None:
        raise ValueError("Expected a final or release candidate version")
    base, rc = match.groups()
    return f"v{base}-rc.{rc}" if rc else f"v{base}"


def collect_offline(folder, dist, lock, commit):
    assets = []
    platforms = {"ubuntu-24.04": "linux", "macos-latest": "darwin", "windows-latest": "win32"}
    for job, platform in platforms.items():
        archive, = (folder / f"offline-{job}-py3.11").glob("*.zip")
        digest = sha256(archive)
        sums = archive.with_suffix(".zip.sha256").read_text().split()
        if sums != [digest, archive.name]:
            raise ValueError(f"{archive.name}: bundled checksum failed")
        with ZipFile(archive) as bundle:
            manifest = json.loads(bundle.read("bundle.json"))
            runtime = manifest["runtime"]
            if (manifest["schema"], manifest["studio"], manifest["commit"], manifest["sdk_lock"]) != (
                1, lock["studio"], commit, lock,
            ) or (runtime["platform"], runtime["python"], runtime["implementation"]) != (
                platform, [3, 11], "CPython",
            ):
                raise ValueError(f"{archive.name}: offline bundle does not match the release")
            members = manifest["wheels"]
            names = bundle.namelist()
            if (len(names) != len(set(names))
                    or set(names) != {"bundle.json", "README.md", "install.py", "wheels/",
                                          *("wheels/" + name for name in members)}
                    or any(Path(name).name != name or not name.endswith(".whl") for name in members)):
                raise ValueError(f"{archive.name}: invalid wheel inventory")
            studio = f"universal_boot_studio-{lock['studio']}-py3-none-any.whl"
            if studio not in members or any(
                members.get(lock[sdk]["wheel"]) != lock[sdk]["sha256"] for sdk in ("tools", "host")
            ):
                raise ValueError(f"{archive.name}: incomplete Studio SDK inventory")
            for name, expected in members.items():
                with bundle.open("wheels/" + name) as wheel:
                    if hashlib.file_digest(wheel, "sha256").hexdigest() != expected:
                        raise ValueError(f"{archive.name}: invalid digest for {name}")
        if (dist / archive.name).exists():
            raise ValueError(f"Duplicate release asset {archive.name}")
        shutil.copyfile(archive, dist / archive.name)
        assets.append(dict(file=archive.name, sha256=digest, runtime=runtime))
    return assets


def open_hardware_orders(path):
    inventory = json.loads(path.read_text(encoding="utf-8"))
    orders = inventory["orders"]
    expected = [f"H{i}" for i in range(1, 8)]
    if (inventory["schema"] != 1 or [order["id"] for order in orders] != expected
            or any(order["status"] != "open" or not order["evidence"] for order in orders)):
        raise ValueError("Incomplete physical work orders for this software-only candidate")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("run")
    parser.add_argument("repository")
    args = parser.parse_args()
    source = Path("source")
    version = tomllib.loads((source / "pyproject.toml").read_text())["project"]["version"]
    head = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
    if args.tag != release_tag(version):
        raise ValueError("Tag must match the version of the qualified source")
    lock = json.loads((source / "sdk-lock.json").read_text())
    if lock["studio"] != version:
        raise ValueError("Studio version does not match the SDK lock")
    run_path = f"repos/{args.repository}/actions/runs/{int(args.run)}"
    run = gh(run_path)
    if (run["head_sha"], run["conclusion"], run["path"], run["event"]) != (
        head, "success", ".github/workflows/test.yml", "push"
    ):
        raise ValueError("The release commit must have passed Studio qualification")
    jobs = gh(run_path + "/jobs?per_page=100")["jobs"]
    if not any(job["name"] == "Verify both published wheels against upstream source"
               and job["conclusion"] == "success" for job in jobs):
        raise ValueError("Missing SDK rebuild")
    results = []
    for os_name in ("ubuntu-24.04", "macos-latest", "windows-latest"):
        for python in ("3.11", "3.13"):
            name = f"studio ({os_name}, {python})"
            job = next(j for j in jobs if j["name"] == name and j["conclusion"] == "success")
            path = Path("junit") / f"qualification-{os_name}-py{python}" / "qualification.xml"
            cases = ElementTree.parse(path).findall(".//testcase")
            if not cases or any(any(case.find(tag) is not None for tag in ("failure", "error", "skipped"))
                                for case in cases):
                raise ValueError(f"Incomplete JUnit receipt for {name}")
            results.append(dict(name=name, passed=len(cases), url=job["html_url"], junit_sha256=sha256(path)))
    core = lock["core"]
    core_runs = gh(f"repos/{core['repository']}/actions/workflows/verify.yml/runs"
                   f"?head_sha={core['commit']}&branch=main&status=success&per_page=10")
    core_run = next(r for r in core_runs["workflow_runs"] if r["head_sha"] == core["commit"])
    dist = Path("dist")
    offline = collect_offline(Path("offline"), dist, lock, head)
    gate_path = source / "docs/hardware-gates.json"
    receipt = dict(software_gate="H0", open_physical_gates=open_hardware_orders(gate_path),
                   studio=dict(version=version, commit=head, url=run["html_url"]), core=core,
                   tools=lock["tools"], host=lock["host"], jobs=results,
                   core_qualification=core_run["html_url"], offline=offline, physical_hil="plans only")
    (dist / "qualification.json").write_text(json.dumps(receipt, indent=2) + "\n")
    with ZipFile(dist / "qualification-junit.zip", "w", ZIP_DEFLATED) as archive:
        for path in sorted(Path("junit").glob("*/qualification.xml")):
            archive.write(path, path.relative_to("junit"))
    with ZipFile(dist / "hil-work-orders.zip", "w", ZIP_DEFLATED) as archive:
        archive.write(gate_path, "engineering-gates.json")
        for name in ("nucleo-f103rb", "stm32f407g-disc1"):
            path = Path("core/boards") / name / "board.toml"
            plan = subprocess.check_output(["python", "core/tools/hil/qualify.py", "plan", "--board", path])
            archive.writestr(name + ".json", plan)
    sums = [f"{sha256(path)}  {path.name}" for path in sorted(dist.iterdir()) if path.name != "SHA256SUMS"]
    (dist / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    notes = [f"Universal Boot Studio {version} · Qt 桌面工作台 / Qt desktop workbench", "",
             "从标签源码安装 SDK 和工作台的命令见 README。See the tagged README for installation.", "",
             "| 平台 / Platform | 通过 / Passed |", "| --- | ---: |"]
    notes.extend(f"| [{j['name']}]({j['url']}) | {j['passed']} |" for j in results)
    notes.extend(["", "Linux/macOS 覆盖 C Native、PTY、TCP 和桌面。Windows 覆盖 Qt、签名制品、任务持久化及 TCP 回环。",
                  "Linux and macOS exercise C Native, PTY, TCP and Qt. Windows exercises Qt, artifacts, jobs and TCP loopback.",
                  "", "附件含四仓提交、测试原始记录、SHA-256 及两块参考板的物理 HIL 工单。实际硬件验收待执行。",
                  "Assets include the four revisions, JUnit receipts, digests and two board work orders. Physical qualification is pending."])
    notes.extend(["", "## 离线安装 / Offline installation", "",
                  "以下 ZIP 包含 CPython 3.11 对应平台所需 Python wheels。安装步骤位于包内 README。",
                  "The platform ZIPs include the Python wheels for CPython 3.11. See the embedded README.",
                  "", *[f"- `{asset['file']}`" for asset in offline]])
    Path("release-notes.md").write_text("\n".join(notes) + "\n")


if __name__ == "__main__":
    main()
