# Studio 0.4 架构与资格 / Architecture and qualification

## 基线 / Baseline

此次迭代从 Studio `v0.3.0-rc.1` 启动。2026 年 12 月 8 日核验的默认分支如下。0.4 开发线固定 Host RC6 的公开查询 API、Tools RC3 和匹配的 Core 集成提交。wheel 摘要、源码提交与构建记录由 SDK 锁维护。

The iteration starts from Studio `v0.3.0-rc.1`. These are the default-branch baselines checked on 2026-12-08. The 0.4 development line pins Host RC6, Tools RC3 and the matching Core integration revision. [SDK lock](../sdk-lock.json)

| 仓库 / Repository | 审查基线 / Reviewed baseline |
| --- | --- |
| Studio | `27db48712ec39893092cd7e52af5058f394c8332` |
| Host | `179f12a537e5c0bce06775ba44f4a9fcd738e0f5` |
| Tools | `725b8b160444912ac27a2ff9d6c75f51fb8444c9` |
| Core | `122d3964a32140d423069f8fd3676b8f4eacd691` |

## 架构决策 / Architecture decisions

| 决策 / Decision | 合同与实现 / Contract and implementation |
| --- | --- |
| ADR Studio 04-01 上下文 | `ApplicationController` 是当前工程和工位的组合根。变更产生新的代际。后台操作捕获提交时的上下文，结果、错误和排队请求在上下文失效后丢弃。重新切回同一个工程也会产生新代际。 |
| ADR Studio 04-02 SDK 边界 | Workspace 组合 Host RuntimeStore，沿用已有工作空间路径和格式。Tools 负责构建、验证和签名规则。Host 负责旧事务和托管部署的执行。Studio 使用 RC6 的公开 journal、request lookup、snapshot 和只读打开接口。 |
| ADR Studio 04-03 命令与导航 | 设备写入与项目变更使用排他 Qt 操作通道。独立读取和本地计算分别使用有界通道。物理查询仍由 Host 端点租约裁决。对象路由使用有代际的设备、制品、发布、Job 或 Run 引用。 |
| ADR Studio 04-04 投影与证据 | 工位状态、审批、任务状态及游标来自同一 Host 读事务。遇到缺口时从权威日志重放，再以稳定行标识更新 Qt 模型。持久化字节、准备、激活与 APP 确认分别展示。 |
| ADR Studio 04-05 设备写入 | 传统设备升级继续使用既有 Host 事务，托管整机和 Native 批次继续使用 Host Scheduler。Studio 维护工作流和视图，Host 维护设备事务、资源所有权及安全保持。 |

The Qt shell and pages render application state. The single-device page owns review inputs and progress presentation. Its commands still use Host admission and transaction APIs. Context-captured queries and computations can complete while deployment owns the mutation lane. A managed view consumes one consistent Host snapshot and repairs a cursor gap by replay. Persistent Qt indexes survive progress updates.

### 权威数据 / Data ownership

| 数据 | Ownership |
| --- | --- |
| 工程、外观、已导入源文件、批次标签 | Studio project metadata and source catalog |
| UFI/UFR、签名验证和发布约束 | Tools SDK and the immutable artifact |
| 传统 Job、意图、进度、状态恢复 | Host RuntimeStore |
| Run、Task、Attempt、租约、审批和互锁 | Host StationStore |
| 当前运行镜像、APP 确认、已提交偏移 | Device evidence checked by Host |

## 版本说明与功能矩阵 / Changes and feature matrix

| 功能 | 软件 / Software | 验证范围 / Evidence |
| --- | --- | --- |
| 中英文工作台、对象导航 | 原有七入口，新增运行与诊断互链 | Qt 软件测试 |
| 上下文与操作可用性 | 代际隔离、部署期间读取与固件比较 | Qt 并发与切换回归 |
| 高速更新 | 增量任务、设备与资源表格，重放缺口并保留选择 | 权威快照与 Qt 模型回归 |
| 部署审批及检查器 | 类型化证据视图，保留原始数据，五步审批 | Qt、C Native |
| 历史和诊断 | 旧 Job 与托管 Run 共用入口，关联目标、任务与 Attempt | Host 日志查询、C Native/UI 端到端 |
| 单设备写入 | 既有 Host 事务、预检与恢复 | C Native、PTY；TCP 回环观测 |
| 托管整机与生产 | 已有签名 DAG、Native 工位批次及文件型保持 | C Native 软件验证 |
| 生产现场 | 物理 UID、真实总线、供电、安全硬件、现场权限、72 小时和签名安装器需要资格 | 实板与现场工位待验证 |

交付分为上下文/SDK 适配、命令/路由、快照/增量模型、证据/历史四个可审查增量。测试通过项目安装入口执行，CI 为每个平台归档 JUnit 并拒绝声明范围内的跳过。0.3 的发行证据保持可复核。0.4 的最新测试执行数以当前提交的 CI 记录为准。

The four review increments cover context and SDK adapters, commands and routing, snapshots and incremental models, then evidence and history. CI archives platform JUnit receipts and rejects skips inside the declared scope. Current 0.4 results are tied to the tested commit. [0.3 release evidence](https://github.com/X-Gen-Lab/universal-boot-studio/releases/tag/v0.3.0-rc.1)
