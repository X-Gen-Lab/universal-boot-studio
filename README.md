# Universal Boot Studio

**0.5.0 RC1 · 统一部署与工程工作台**。可以从板卡模板构建签名固件，查看构建来源与发布版本矩阵，通过同一个入口提交单设备、独立批次及受保护整机计划，并从原事务恢复。设备写入和最终镜像核验由 Host 执行。 [操作手册与资格矩阵](docs/engineering-0.5.md) · [SDK 锁](sdk-lock.json)

**Unified Deployment & Engineering Workbench.** Build from versioned board profiles, inspect provenance, compose signed releases, submit Host-managed plans and reopen their original transactions. [Release assets](https://github.com/X-Gen-Lab/universal-boot-studio/releases/tag/v0.5.0-rc.1) · [Operator guide](docs/engineering-0.5.md)

## 安装 / Install

需要 Python 3.11+。制品签名和演示还需要 PATH 中的 OpenSSL 3。Windows 使用 `.venv\Scripts\activate` 激活环境。发布版的离线 ZIP 包含对应平台的 Python 依赖与安装说明。

Use Python 3.11+. Signing and the demo require OpenSSL 3 on PATH. On Windows, activate with `.venv\Scripts\activate`. Platform release ZIPs include the Python dependencies and offline installation instructions.

```sh
python -m venv .venv
. .venv/bin/activate
python scripts/sdk.py
python -m pip install --find-links ./build/wheels .
uff-studio --workspace ./boot-workspace --lang zh
```

使用 `--lang en` 启动英文界面，也可在工具栏实时切换。下载脚本核对 Host、Tools 的发布提交与 wheel SHA-256。

Use `--lang en` for English, or switch languages from the toolbar. The SDK fetch step verifies the Host and Tools release commits and wheel hashes. [离线安装 / Offline installation](docs/offline-install.md)

## Native 双板演示 / Two-board Native demo

Linux 或 macOS 使用 CMake 3.22+ 和 C 编译器构建锁定的 Core。演示目录须是新目录。下列命令创建临时开发密钥和文件型 Flash。

Build the pinned Core on Linux or macOS with CMake 3.22+ and a C compiler. The demo creates development keys and file-backed flash in a new directory.

```sh
core_revision=$(python -c 'import json; print(json.load(open("sdk-lock.json"))["core"]["commit"])')
git clone https://github.com/X-Gen-Lab/universal-boot.git ../universal-boot
git -C ../universal-boot checkout --detach "$core_revision"
git -C ../universal-boot submodule update --init ext/bearssl
cmake -S ../universal-boot -B ../universal-boot/build-native -DUFF_BUILD_NATIVE=ON
cmake --build ../universal-boot/build-native --target uff_native
uff-studio-demo ./demo
uff-studio --workspace ./demo/workspace --station ./demo/station.json --native ../universal-boot/build-native/ports/native/uff_native
```

在「单设备升级」选择 `power` 和 `power.ufi` 并预检。在「版本发布」选择 `bench.ufr`，进入「计划与运行」生成并审查计划。已有 Host 运行可通过 `--station-store`、`--interlock-file`、`--station-revision` 和 `--deployment-project-id` 使用同一工位记录。

Run single-device preflight against `power` and `power.ufi`. Select `bench.ufr` in Releases to review a signed fleet plan. Existing Host runs can be reopened with the same station database, interlock file, station revision and project ID.

## 测试与支持范围 / Testing and support

```sh
python -m pip install pytest
export UFF_NATIVE_TEST_BINARY="$PWD/../universal-boot/build-native/ports/native/uff_native"
QT_QPA_PLATFORM=offscreen python -m pytest -q --junitxml=qualification.xml tests
python scripts/check_results.py qualification.xml
```

CI 在 Linux、macOS 和 Windows 上验证 Python 3.11、3.13。Linux/macOS 另执行 C Native 与 PTY 集成测试。Windows 覆盖桌面、SDK、持久化及 TCP 回环。带物理端点的传统单设备工位可参照示例。新调度中心支持文件型 Native，以及 POSIX 下核验 UID 的软件 PTY 独立计划。实际设备身份、物理供电及独立安全互锁资格待现场验收。

CI tests Python 3.11 and 3.13 on Linux, macOS and Windows. The POSIX matrix also covers C Native and PTY integration. Windows covers desktop behavior, SDKs, journals and TCP loopback. See the serial example for the legacy single-device path. Managed runs use file-backed Native devices or an explicitly identified software PTY for independent plans. Physical identity, power and interlock qualification remain open. [串口示例 / Serial example](examples/serial/)

## 文档 / Documentation

- [0.5 工程对象、部署、恢复和硬件工单 / Project, deployment, recovery and qualification](docs/engineering-0.5.md)
- [0.4 架构决策、版本说明与功能矩阵 / Architecture, changes and qualification](docs/studio-0.4.md)
- [真实工位迁移与资格计划 / Physical deployment migration and qualification](docs/physical-deployment.md)
- [量产模板与 0.3 验收记录 / Fixture recipes and 0.3 qualification](docs/lifecycle-workbench.md)
- [0.1.0 历史架构记录 / Archived 0.1.0 architecture](docs/architecture.html)
