# 离线安装 / Offline installation

发布流程为每个目标平台生成 ZIP。解压后查看 `bundle.json` 核对组合。需要对应版本的 CPython（含 `venv`）。Linux 需要系统提供 Qt 图形与输入库，包括 EGL、OpenGL、XKB 和本地显示插件依赖。制品签名和演示需系统提供 OpenSSL。Native 设备模拟需另行从锁定的 Core 源码构建 `uff_native`。

Each ZIP targets the CPython version, OS and architecture recorded in `bundle.json`. Install CPython with `venv`. Linux also needs desktop Qt libraries, including EGL, OpenGL, XKB and the platform display plugin dependencies. Signing and the demo require OpenSSL on PATH. Build the optional `uff_native` simulator from the recorded Core revision.

```sh
python install.py ./studio-env --smoke
```

安装程序检查 wheel 清单和 SHA-256，在新目录创建环境，离线安装全部 wheel，并检查依赖。按提示运行解释器，或使用生成的 `uff-studio` 入口。工作空间可通过 `--workspace` 指定，删除安装目录即可卸载。保留独立的工作空间目录可继续使用原项目。

The installer verifies the listed wheel digests, creates a new isolated environment, installs the bundled wheels offline and checks the dependency graph. Launch with the printed interpreter command or use the installed `uff-studio` entry point. Choose a workspace with `--workspace`. Uninstall by deleting the environment directory and keep the workspace in its own directory.

通过可信的 CI 或发布渠道获取 ZIP，并核对配套 `.sha256`。独立签名的 OS 安装器尚未发布。

Obtain the ZIP and checksum from the trusted CI or release channel. Signed OS-native installers are pending.


macOS 需将 OpenSSL 3 的 bin 目录置于 PATH 首位。使用 Homebrew 的工位可运行以下命令，再从同一终端启动 Studio。On macOS, select OpenSSL 3 before launching Studio from the same terminal.

```sh
brew install openssl@3
export PATH="$(brew --prefix openssl@3)/bin:$PATH"
openssl version
```
