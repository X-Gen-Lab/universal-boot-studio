# Universal Boot Studio

面向 Universal Boot 的中英文固件桌面工作台。Studio 调用独立的 Tools 和 Host SDK，支持签名制品构建、验签、板卡分区检查、单设备升级、整机发布和任务报告。版本 0.1.1 已在 Linux 上与 C Native 文件设备完成集成验证。

A bilingual Qt desktop workbench for building signed artifacts, inspecting board layouts, updating devices and reconciling multi-board releases. The Tools and Host SDKs own the artifact and deployment contracts. Version 0.1.1 was verified on Linux with the C Native reference device.

## 安装 / Install

需要 Python 3.11+ 和 PATH 中可执行的 OpenSSL 3。以下命令从仓库根目录运行。Windows 激活虚拟环境使用 `.venv\Scripts\activate`。
Use Python 3.11+ and OpenSSL 3 on PATH. Run these commands at the repository root. On Windows activate the environment with `.venv\Scripts\activate`.

```sh
python -m venv .venv
. .venv/bin/activate
python scripts/sdk.py
python -m pip install --find-links ./build/wheels .
uff-studio --workspace ./boot-workspace --lang zh
```

使用 `--lang en` 启动英文界面，也可在工具栏即时切换语言。安装脚本从 Tools 和 Host 的 GitHub Release 获取匹配 wheel 并核对来源提交和 SHA-256，Qt 和驱动依赖从配置的 Python 包索引安装。

Use `--lang en` for English or switch languages from the toolbar. The SDK fetch step verifies both upstream release wheels against pinned Git revisions and SHA-256 digests. Qt and driver dependencies are installed from the configured Python index. [SDK 来源与校验 / SDK provenance](sdk-lock.json)

## 双板演示 / Two-board Native demo

在 Linux 或 macOS 上构建对应版本的 `uff_native`。需要 CMake 3.22+ 和 C 编译器。下列命令创建临时开发密钥与两块文件型设备，示例目录必须是新目录。

Build the pinned POSIX Native reference device using CMake 3.22+ and a C compiler. The demo creates development keys and two file-backed devices in a new directory.

```sh
git clone https://github.com/X-Gen-Lab/universal-boot.git ../universal-boot
git -C ../universal-boot checkout --detach e7a5cf54965edaff3fca5e5f1eb05e7e45a48a8f
git -C ../universal-boot submodule update --init ext/bearssl
cmake -S ../universal-boot -B ../universal-boot/build-native -DUFF_BUILD_NATIVE=ON
cmake --build ../universal-boot/build-native --target uff_native
uff-studio-demo ./demo
uff-studio --workspace ./demo/workspace --station ./demo/station.json --native ../universal-boot/build-native/ports/native/uff_native
```

在「单设备升级」选择 `power` 和 `power.ufi`，执行预检、核对工位，再开始升级。在「整机发布」选择 `bench.ufr` 并前往「部署调度中心」，预览计划、核对 SHA-256，再确认运行。设备端 APP 确认和镜像身份读回决定升级是否成功。

In **Device update**, select `power` and `power.ufi`, run preflight, confirm the station binding and start the update. In **Fleet releases**, select `bench.ufr`, open **Deployment center**, preview the plan and approve its SHA-256 to run it. Success requires device-side application confirmation and matching image readback.

串口工位示例在 [examples/serial](examples/serial/)。实际使用时填写真实设备端点、身份和已配置的验证公钥。Native 文件设备、伪终端和文件型互锁的验证范围有别于物理硬件验收。

For a physical serial station, supply its actual endpoint, target identity and provisioned public key. See the serial example above. Physical HIL and site interlock qualification are pending.

## 测试 / Testing

```sh
python -m pip install pytest
export UFF_NATIVE_TEST_BINARY="$PWD/../universal-boot/build-native/ports/native/uff_native"
QT_QPA_PLATFORM=offscreen python -m pytest -q tests
```

设置 `UFF_NATIVE_TEST_BINARY` 后可执行全部 30 项工作台验收测试。未配置参考设备时，依赖它的用例会跳过。
Set `UFF_NATIVE_TEST_BINARY` to execute all 30 tests. Native-dependent tests skip when the binary is unavailable.

[0.1.0 中英文架构、阶段验收与已知边界 / Bilingual architecture and qualification](docs/architecture.html)（下载后用浏览器打开 / Download and open locally.）

## 平台覆盖 / Platform coverage

Linux 和 macOS 使用 C Native、PTY 和 TCP。Windows 使用原生 Python 运行桌面、签名、任务持久化和 TCP 回环查询测试；TCP 对端提供固定协议响应。Windows 本地 C Native 及物理硬件测试尚待验收。CI 检查指定范围的测试均实际执行，并归档每个组合的 JUnit 记录。

Linux and macOS exercise C Native, PTY and TCP. Windows exercises desktop, artifact, runtime and loopback TCP with a deterministic protocol peer. Windows C Native and physical qualification remain open. Each platform emits its own JUnit receipt.

离线安装时提前获取两个 SDK wheel 以及本机 Python、Qt 和驱动依赖，再用 `python scripts/sdk.py --verify-only --directory WHEELHOUSE` 核对 SDK。独立复现发布制品使用 `python scripts/rebuild_sdks.py`。

## 0.2 开发分支 / 0.2 development

板卡分区和任务历史各自管理页面、数据展示和导出。任务控制器按照提交顺序处理板卡检查和报告请求。排队期间继续显示任务计数，设备写入需要在当前任务结束后重新发起并确认。设备升级意图继续由 Host 持久化；关闭进程后，桌面只读请求无需恢复。

The board and history pages own their views and actions. A Qt task controller runs board inspections and report requests in submission order. Device actions require an idle workbench and preserve their existing bindings and preflight. Host persists upgrade intent. Pending desktop reads are session-local.

工作空间菜单支持新建和切换项目。默认项目直接读取已有工作空间。每个新增项目使用独立的制品库、任务历史和报告目录。切换后需要重新载入工位并执行预检。

Create and switch projects in the Workspace menu. The default project opens the existing store in place. New projects have independent artifacts, jobs and reports. Load the station and run preflight again after switching projects.

固件制品页可以按文件名或摘要查找镜像，比较两个 UFI1 的版本、清单字段、负载摘要、不同字节数和首个差异偏移。

Filter firmware by name or SHA-256. Compare the version, manifest fields, payload digest, differing byte count and first payload difference of two images.

## 0.3 调度中心 / 0.3 deployment center

Studio 开发版锁定 Host RC5、Tools RC3 和 Core 合成提交。部署页提供依赖图、按目标查看的任务与进度、资源阻塞原因、持有者和可按资源筛选的执行时间线。计划审批有效期为一小时。运行期间可协作暂停批次或任务，并取消从未派发的任务。恢复时选择原 Run，输入核验依据，由 Host 重新观察设备。运行报告可导出为 JSON。

The development build pins Host RC5, Tools RC3 and a matched Core integration revision. The Deployment center shows the signed plan's graph, per-target progress, resource blockers and a resource-filtered attempt timeline. Operators can pause running work, cancel unstarted tasks, resume with reconciliation evidence, and export the run journal. Plan approval is valid for one hour and can be renewed for the same digest.

默认工位库和 Native 互锁文件分别在站点 JSON 所用 Fleet 日志路径后追加 `.sqlite3` 与 `.native-hold.json`。若要接入 Phase 5 CLI 已创建的工位，使用 `--station-store`、`--interlock-file`、`--station-revision` 与 `--deployment-project-id` 指向既有配置。运行期间工作台会禁止切换项目或工位，允许在暂停并保存记录后关闭。

The station database and Native interlock default to the Fleet journal path with `.sqlite3` and `.native-hold.json` suffixes. To resume a Phase 5 CLI deployment, pass its existing `--station-store`, `--interlock-file`, `--station-revision` and `--deployment-project-id`. The workbench holds the project and station binding while its coordinator is active.

调度中心的新设备写入仅在文件型 Native 工位上启用。Windows 验证桌面、项目隔离、双语投影和等待诊断。Linux 与 macOS 另验证实际 C Native 整机调度、任务暂停和同一 Run 的恢复。物理工位、真实供电和独立硬件互锁待 HIL 验收。

Windows exercises the desktop projection, project scope and wait diagnostics. Linux and macOS also exercise staged Native deployment, pause and recovery. Physical safety and power qualification remain pending.

## 生命周期工作台 / Lifecycle workbench

七个入口覆盖工作台、设备、固件、发布、部署、诊断和历史。可从设备页读取已配置目标，从固件页构建并核验签名镜像，并从诊断页按任务或运行分页查询 Host 的持久化事件。部署中心还提供文件型 Native 工位的扫码批次验收。

The seven workbench views cover overview, devices, firmware, releases, deployments, diagnostics and history. Query registered targets, build and verify artifacts, page through Host journal records, and qualify scanned batches on a file-backed Native station.

[交付验收与量产模板 / Qualification and fixture recipes](docs/lifecycle-workbench.md) · [离线安装 / Offline installation](docs/offline-install.md)
