# 真实设备部署迁移 / Physical deployment migration

## 公开合同 / Public contract

0.4 保留传统单板事务与 Native 托管部署的资格边界。迁移由 Host 负责。Studio 的编译计划、审批、观察、诊断与恢复 UI 采用同一 Run/Task/Attempt 引用。先迁移有既有事务证据的单设备路径，再扩大传输与整机拓扑范围。

In 0.4 the legacy single-device transaction and Native managed deployment still use their qualified Host entry points. Host owns the cutover. Studio links plan approval, observation, history and recovery by the same run, task and attempt references.

| 迁移顺序 | 可进入下一阶段的证据 |
| --- | --- |
| 1. Host 统一执行入口 | 提取事务执行与传输、身份、资源、供电、互锁 Provider。用单目标计划证明已有 bind、pause、resume、abort、正式读回和回滚语义。 |
| 2. 旧 Job 迁移 | 核对项目、工位、镜像摘要、目标、事务、设备提交偏移和重启意图。只有 Host 能复核同一事务后才开放恢复。没有可判定的设备或持久化证据时保持阻塞。 |
| 3. 文件型与真实 Serial | 先在 Native 地域验证同一旧日志的恢复，再验收真实串口重新枚举、设备身份及丢应答。异步读取不得抢占设备写入。 |
| 4. 独立链路与共享总线 | 由可信物理身份统一同设备所有权；共享 CAN 总线先独占。端点重连后重新读取 UID 和事务证据。独立链路并行 Prepare 由资源裁决。 |
| 5. 真实整机 | 站点提供可独立核验的供电和运动禁止状态。签名约束、全板准备屏障、激活顺序、现场安全保持和最终读回在 Host 上闭环。 |
| 6. 工位资格 | 以真实工位、批准配方、操作员授权、已核验硬件身份和可审计批次测试合格作为投产条件。软件安装包及物理环境分项签核。 |

保留稳定事务 ID 和不可变计划摘要。Direct 不具备旧镜像的完整备份能力，需单独声明维护窗口、风险和确认条件。未知命令投递或复位状态需要先协调设备和本地持久化记录。普通进程退出、串口消失或某块设备离开 UI 都不表示安全互锁可以解除。下一阶段提供能验证保持状态的独立 Provider，确认整组镜像已由 APP 确认后再执行受控解除。

## 现场验收矩阵 / Site qualification matrix

开工前记录 Core、Host、Tools、Studio 提交及 wheel/镜像摘要，记录板卡修订、实际路由、唯一身份依据、供电拓扑、独立互锁和批准的故障注入范围。保留设备读回、工位观测、故障时间、原事务 ID 和结果报告。物理工位当前待接入，下表是待执行的验收项目。

Record exact builds, board revisions, physical identity, transport, power and independent safety evidence. For each case retain before/after device readback, timestamps, original transaction identity, observed failures and operator approval. Physical equipment is pending.

| ID | 现场场景 | 验收证据 |
| --- | --- | --- |
| HIL-01 | 单板串口 Direct | 可恢复点、明确维护授权、设备返回的镜像身份 |
| HIL-02 | 单板 Staging Copy | 掉线恢复沿用原事务和持久偏移 |
| HIL-03 | Scratch Swap 掉电 | 已批准故障注入点、设备回滚或恢复证据 |
| HIL-04 | A/B XIP 启动与确认 | 候选槽位、试启动及 APP 确认后回读 |
| HIL-05 | 同链路多设备 | 资源互斥和错误目标拒绝 |
| HIL-06 | 独立链路多设备 | 独立 Prepare 并行，持续保持身份绑定 |
| HIL-07 | Power + Chassis | 全板准备屏障，有序激活，混合版本及供电影响 |
| HIL-08 | 功能安全板 | 普通主机失联时独立保持仍有效 |
| HIL-09 | 网关和供电域故障 | 所影响任务受阻，安全保持及原事务恢复 |
| HIL-10 | 生产工位 | 按工位记录失败、复测、产量和追溯；软件目标 72 小时，现场节拍单独验收 |

放行指标包括零错误设备写入、零无证据解除、零任务跨工程污染、零因恢复隐式新建事务、零未确认误报成功。记录工位环境和完整失败数据，用该配置的实际结果支持资格声明。
