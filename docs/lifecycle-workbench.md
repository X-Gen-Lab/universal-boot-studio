# 0.3 候选版交付验收 / 0.3 release candidate qualification

本分支基于 Studio `5fc419b`，依赖 Host RC5、Tools RC3 与 `sdk-lock.json` 中的 Core Native。Studio 管理工作空间、操作输入、呈现和报告。Tools 验证 UFI/UFR，Host 管理计划、写入、资源和恢复，设备提供实际状态与确认。软件候选版本为 `0.3.0rc1`，各里程碑编号用于工作跟踪。

This branch builds on Studio `5fc419b` and uses the Host RC5, Tools RC3 and Core Native revisions pinned in `sdk-lock.json`. The Studio owns the workspace and presentation, Tools authenticates artifacts, Host controls deployment and recovery, and the device supplies observed state. Milestone numbers track work on the development branch.

| 阶段 | 软件验收 |
| --- | --- |
| M1 | 七个入口、对象树、检查器和日志 Dock 已接入。验证工作空间、工具栏语言和布局恢复。 |
| M2 | 注册端点与现场读回分别展示。测试覆盖观测有效期、CAN 地址冲突。Core INFO 可核对产品角色，唯一物理 UID 尚无协议证据。 |
| M3 | 原始源文件与签名制品分库，SHA-256 快照经复核后才能构建。使用 Tools 检查镜像、验签、比较负载、签名发布及查询发布依赖。 |
| M4 | 单设备和整机采用同一五步审查界面。单设备由 Host 事务 API 执行，整机由 Host DAG 执行。更改制品或目标会使原预检失效。 |
| M5 | Native 两板任务、资源等待、时序、暂停恢复，以及接收、持久化提交、APP 确认分别验证。工位与硬件供电域仍需要真实站点验证。 |
| M6 | 诊断中心读取单设备与调度日志，按运行、目标、类别和时间分页，并导出当前页的允许字段。协议页使用旧版单设备路径已有的帧元数据。调度日志包含事务和状态记录。 |
| M7 | Native 工位支持 JSON 模板、扫码标签、批次审批、设备级读回结果和统计。设备标签用于生产追溯。生产账户与角色、物理身份绑定、独立硬件互锁和现场节拍需真实站点。 |
| M8 | CI 覆盖 Linux、macOS、Windows，额外构建对应平台的 CPython 3.11 离线安装包。现场 HIL、长期工位稳定性、签名原生安装器和 1.0 正式发布待验收。 |

当前开发线的边界见 [0.4 架构与资格](studio-0.4.md)。Current development status is in the [0.4 qualification record](studio-0.4.md).

## 量产模板 / Fixture recipe

Native 工位中的每个槽位对应工位配置中的一个目标。模板绑定当前工位和项目已经导入的镜像摘要。按回车录入扫码枪键盘模式发送的标签。生成计划时 Host 对已录入的槽位重新核验签名和设备读回，审批后开始批次。结果页可查看最近 100 批次的标签、操作员、确认结果和 Run ID。可用 Run ID 在计划与运行页打开原批次和继续此前事务。

Each fixture is a registered Native target. Set its imported UFI file digest in the recipe, then enter its serial label with a keyboard-wedge scanner or keyboard. Live preflight runs on the scanned targets. The batch receipt links the operator and labels to the Host run and device confirmation stages.

```json
{
  "schema": 1,
  "name": "engineering-bench",
  "station": "native-bench",
  "fixtures": {
    "power": "<Power UFI SHA-256>",
    "chassis": "<Chassis UFI SHA-256>"
  }
}
```

填入实际工位 `instance` 和制品库摘要。Native 独立批次沿用 Host 既有工位权属规则。用于 Protected Fleet 的托管工位可使用另外一套 Native 工位与 Flash 文件来验证独立批次。

Use the actual station instance and the digest from the artifact library. Use a separate configured Native bench for independent fixture runs when the existing station is managed by Protected Fleet.

## 独立硬件资格 / Physical qualification

实板到位后，先用 Core 的 HIL 工单覆盖单板 Flash、掉电、回滚和本地 APP 确认，再对现场的每个拓扑与工位记录板卡、通信链路、供电合同和独立互锁反馈。生产验收还需核验错误设备绑定、工装插拔、跨槽位串扰、生产权限、批次报告及现场持续运行。

The hardware record should identify the exact boards, firmware and fixture revisions, transport, power and independent safety evidence. Qualify single-device recovery first, then physical concurrency and production operation on the actual station. Stop a hardware qualification run immediately if independent safety feedback is lost.
