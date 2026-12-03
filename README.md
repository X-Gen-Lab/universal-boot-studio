# Universal Boot Studio

面向 Universal Boot 的中英文固件桌面工作台。Studio 调用独立的 Tools 和 Host SDK，支持签名制品构建、验签、板卡分区检查、单设备升级、整机发布和任务报告。版本 0.1.0 已在 Linux 上与 C Native 文件设备完成集成验证。

A bilingual Qt desktop workbench for building signed artifacts, inspecting board layouts, updating devices and reconciling multi-board releases. The Tools and Host SDKs own the artifact and deployment contracts. Version 0.1.0 was verified on Linux with the C Native reference device.

## 安装 / Install

需要 Python 3.11+ 和 PATH 中可执行的 OpenSSL 3。以下命令从仓库根目录运行。Windows 激活虚拟环境使用 `.venv\Scripts\activate`。
Use Python 3.11+ and OpenSSL 3 on PATH. Run these commands at the repository root. On Windows activate the environment with `.venv\Scripts\activate`.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install --find-links ./vendor/wheels .
uff-studio --workspace ./boot-workspace --lang zh
```

使用 `--lang en` 启动英文界面，也可在工具栏即时切换语言。两个配套 SDK 的 wheel 位于仓库中，Qt 和驱动依赖从配置的 Python 包索引安装。

Use `--lang en` for English or switch languages from the toolbar. The two matching SDK wheels are bundled. Qt and driver dependencies are installed from the configured Python index. [SDK 来源与校验 / SDK provenance](vendor/README.md)

## 双板演示 / Two-board Native demo

在 Linux 或 macOS 上构建对应版本的 `uff_native`。需要 CMake 3.22+ 和 C 编译器。下列命令创建临时开发密钥与两块文件型设备，示例目录必须是新目录。

Build the pinned POSIX Native reference device using CMake 3.22+ and a C compiler. The demo creates development keys and two file-backed devices in a new directory.

```sh
git clone https://github.com/X-Gen-Lab/universal-boot.git ../universal-boot
git -C ../universal-boot checkout --detach 464a48da2f87d83e1519ff2682e92b666013a90d
git -C ../universal-boot submodule update --init ext/bearssl
cmake -S ../universal-boot -B ../universal-boot/build-native -DUFF_BUILD_NATIVE=ON
cmake --build ../universal-boot/build-native --target uff_native
uff-studio-demo ./demo
uff-studio --workspace ./demo/workspace --station ./demo/station.json --native ../universal-boot/build-native/ports/native/uff_native
```

在「单设备升级」选择 `power` 和 `power.ufi`，执行预检、核对工位，再开始升级。在「整机发布」选择 `bench.ufr`，可验证先准备全部组件、按依赖激活及全组确认的流程。设备端 APP 确认和镜像身份读回决定升级是否成功。

In **Device update**, select `power` and `power.ufi`, run preflight, confirm the station binding and start the update. In **Fleet releases**, select `bench.ufr` to exercise prepare-all, ordered activation and cohort confirmation. Success requires device-side application confirmation and matching image readback.

串口工位示例在 [examples/serial](examples/serial/)。实际使用时填写真实设备端点、身份和已配置的验证公钥。Native 文件设备、伪终端和文件型互锁的验证范围有别于物理硬件验收。

For a physical serial station, supply its actual endpoint, target identity and provisioned public key. See the serial example above. Physical HIL and site interlock qualification are pending.

## 测试 / Testing

```sh
python -m pip install pytest
export UFF_NATIVE_TEST_BINARY="$PWD/../universal-boot/build-native/ports/native/uff_native"
QT_QPA_PLATFORM=offscreen python -m pytest -q tests
```

设置 `UFF_NATIVE_TEST_BINARY` 后可执行全部 21 项工作台验收测试。未配置参考设备时，依赖它的用例会跳过。
Set `UFF_NATIVE_TEST_BINARY` to execute all 21 tests. Native-dependent tests skip when the binary is unavailable.

[中英文架构、阶段验收与已知边界 / Bilingual architecture and qualification](docs/architecture.html)（下载后用浏览器打开 / Download and open locally.）
