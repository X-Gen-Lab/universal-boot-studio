# 0.5 Engineering Workbench · 工程工作台

## M0 · Frozen integration

Studio main 33512ba38e0b74cfc19366fbb7b238f758868711 integrates PRs 5–8. Host RC6 0ac1601, Tools RC3 725b8b1 and Core c7710ed are the input pins. Each candidate records its own exact SDK pins in sdk-lock.json.

| Decision / 决策 | Contract / 合同 |
| --- | --- |
| M1 · Execution | Host owns the immutable plan, approval, queue, transaction ID, intents and readback. A single target uses the independent DAG. Legacy recovery keeps its original Job and transaction until the device proves its state. |
| M2 · Identity | Core may expose a bounded read-only identifier. The same connection must report the expected identity before a side effect. A device identifier alone does not authenticate a peer. |
| M3 · Project records | Studio owns versioned expected board, station and product profiles. Build records reference input bytes, exact configuration and resulting artifact. Imported images can have unknown provenance. |
| M4 · Presentation | Show expected profile and actual device readback with their respective sources. Bind topology selection to target IDs. Compare digests as well as versions. |
| M5 · Deployment | Plan → live preflight → immutable digest → explicit approval → Host dispatch → verified readback. A recovery action targets an existing Run or Job. Project switching invalidates asynchronous results. |
| M6 · Station | A transport, bus, power domain and independent safety domain have distinct owners. CAN starts exclusive. File interlocks apply to Native only. |
| M7 · Release | Rebuild locked SDKs, install all three offline bundles, archive qualification and the outstanding physical work orders. |

## Qualification work orders / 分级验收

| Gate | Fixture and evidence required | Initial status |
| --- | --- | --- |
| H0 | Four C Native strategies, process restart, original transaction, final APP readback | 0.4 regression baseline |
| H1 | Serial board revision, USB endpoint, UID readback, exact software pins, APP confirmation | Awaiting board |
| H2 | Approved communication and power interruption points, committed offset, attempt count, safe recovery | Awaiting fault fixture |
| H3 | Independent links, two serial numbers, timeline and sustained ownership | Awaiting multiple boards |
| H4 | Shared CAN interface, address map, exclusive access, worst observed latency and bus-off recovery | Awaiting bus |
| H5 | Power/Chassis supply map, independent voltage feedback and interruption evidence | Awaiting instrumented robot |
| H6 | Independent inhibit feedback through disconnect, lost ACK and controller crash | Awaiting safety controller |
| H7 | Station recipe, batch trace, engineering approvals and long-run results | Awaiting production fixture |

For each work order retain product instance, board and hardware revision, artifact and manifest hashes, station configuration, Core/Host/Tools/Studio revisions, before/after state, approval and raw evidence. Every gate starts closed for a new combination. PTY carries real serial framing against a software peer and has a separate result from H1.

## Recovery and fault injection / 恢复验收

| Fault | Required observation |
| --- | --- |
| Duplicate submit or expired approval | One run for the same request, check expiry before another dangerous action |
| Device exchanged after preview | Detect mismatch before BEGIN or subsequent WRITE |
| Lost WRITE or END reply | Reconcile device transaction, manifest and committed offset |
| Lost ACTIVATE or REBOOT reply | Observe actual phase and recorded intent, retain ownership during ambiguity |
| Interrupted old job | Read original intent and target, refuse an implicit new transaction |
| Loss of group hold or member failure | Block dependent operations and retain whole-system hold |
| Host or GUI process exits | Restore from the station journal, verify APP and installed image before success |


## 操作手册 / Operator guide

1. 在工程中心依次导入 `examples/engineering` 的 board、product、station、instance。导出的模板保留关联修订摘要。复制模板时使用新的 ID，更新已有模板时增加 revision。
2. 在固件页选中源文件，选择板卡模板并指定版本、计数器和本地密钥。固件详情记录原始文件、构建参数、板卡模板、签名标识及 UFI 的摘要。外部导入的 UFI 可能没有构建记录。
3. 在发布编辑器选择产品和各组件制品。每条软件依赖应有明确的最低版本。Tools 验证签名约束。发布矩阵显示设备最后一次观测和目标制品，观测过期时重新查询。
4. 在部署页选择“创建部署”，选择单设备、独立批次或整机。完成实时预检，核对计划摘要后审批。Direct 需要明确维护授权。单设备和批次可使用独立 POSIX PTY 工位。桌面整机执行使用 Native 工位。
5. 在恢复中心打开原 Run，查看 Task、Attempt、事务、已提交偏移和保持状态。按 Host 允许的操作协调。等待 APP 确认时保留设备所有权。最终结果需要 APP 确认和镜像回读。历史报告包含当前工程已知的构建证据。

Import the board, product, station and instance examples in order. Select a board revision when building firmware. Inspect the receipt, compose a signed UFR, then choose **Create deployment**. Preflight binds the selected targets, artifacts, station revision and permissions to the digest shown for approval. Use Recovery to reopen the original run. The signed publication order and final readback govern fleet release.

### Storage and legacy recovery

| Owner | Record and migration |
| --- | --- |
| Studio project | Content-addressed sources and artifacts keep their existing paths. The versioned engineering catalog lives beside project metadata. Unknown schemas reject writes. Existing signed bytes and transaction IDs survive the upgrade. |
| Host RuntimeStore | Historical jobs stay in their original project. Inspect existing history before station adoption. A registered unfinished job fences new ownership. A physical resume requires UID evidence from the original job. |
| Host StationStore | One station database coordinates managed runs, ownership, holds, attempts and observations across projects. A managed station rejects legacy writes. A qualified site integration must use the provider's canonical database. |
| Core | Device status, committed offset, confirmation and installed image are read from the device. A reported UID distinguishes devices and has no credential or attestation semantics. |

旧工位启用统一调度前，备份工程与工位数据，逐个检查曾使用此工位的工程。对仍有活动 Job 的工程，先在原工程按原事务对账。无法核实 UID 的旧物理事务继续阻塞。旧入口保留显式 Abort 与历史恢复。新的托管路径没有等价的活动事务 Abort 时，禁止自动切换旧 Job。

### Support and qualification

| Combination | Scope in this candidate |
| --- | --- |
| POSIX Native | Single, independent batch and Protected Fleet. Four strategies have independent integration coverage. Protected Fleet excludes destructive Direct. |
| POSIX serial PTY | Single and independent managed transactions with repeated UID checks on the open descriptor. Host integration also tests a two-member protected group with a simulated site controller. |
| Windows | Qt, project profiles, artifact signing, release composition, persisted jobs and TCP loopback. The bundled desktop does not offer POSIX fixtures on Windows. |
| Serial/CAN site SDK | A commissioned provider supplies qualification binding, resource mapping, fresh voltage and inhibit feedback. Shared CAN is exclusive. Operations that may cut power are blocked. This release ships no commissioned site controller. |
| Physical H1–H7 | Work orders are open. Every qualification must bind the board revision, scope, route, controller and all software revisions. No reference board or production station has been commissioned in this iteration. |

See `qualification.json` in the release for the exact tested commits and individual JUnit receipts. The HIL archive includes both reference-board plans and the seven open site qualification orders. The offline bundles target CPython 3.11 on their declared platforms.

## 接口与状态 / Public boundaries and state

| Consumer | Public entry point | Durable authority |
| --- | --- | --- |
| Studio deployment and Host CLI | `uff_host.deployment.service.DeploymentAPI.create_plan(policy, selection, **permissions)` compiles from live observations. `inspect_run`, `snapshot` and `journal` scope observations to the project and station. | Host pins the digest, target references, resource graph, permissions and policy. |
| Command session | `api.coordinator(plan)` yields `RunCommands` on its owning thread. Submit with approval and request key, start or attach to the existing run, then poll. Pause, resume, cancel and renew follow Host state checks. | StationStore stores runs, attempts, transaction ownership and evidence. A retry keeps the original device transaction. |
| Legacy recovery | `uff_host.jobs.DeploymentService.run(..., resume=original_job)` | The project's RuntimeStore keeps the historical intent. Station registration fences conflicting projects. |
| Firmware build | `uff_tools.api.build_traced_image` operates on a private input snapshot and produces a receipt for the signed output. | Tools owns the image format, authorization and signing rules. The Studio project records the receipt and board profile revision. |
| Device observation | `uff_service_dispatch_with_uid` accepts an optional board UID provider. Host's `Client.device_uid()` returns bounded opaque bytes as hex or an unsupported result. | The device owns status, UID, capability flags, committed offset, image and APP confirmation. |

```text
Studio pages, project catalog and runtime/dispatch
  ├── Tools API → signed image or release → project artifact catalog
  └── Host DeploymentAPI → scheduler → resource arbiter and station journal
                                └── DeviceTransactionEngine → session → Core
```

The independent execution path is admission → prepare → activate → reset/reconcile → confirmed readback. In a protected group all admissions and all prepared candidates form barriers. Each activation follows the signed UFR order. Final cohort observation and controller evidence precede release. A failed group can remain held.

| Layer | Typical states | What advances it |
| --- | --- | --- |
| Run | created → running → completed; pausing, paused, blocked or failed-held | Durable coordinator transitions and verified group outcome |
| Task/attempt | pending → ready → running → succeeded; resource wait, device wait, blocked, recovery | Dependency evidence, lease, independent observations and bounded retries |
| Device transaction | download → READY → install → trial → confirmed or recovery | Device response and durable status; Host records intent before issuing a mutation |
| Engineering evidence | expected profile → observed identity → verified artifact → confirmed installed state | A profile or an endpoint address alone cannot prove physical identity |

### 实施范围 / Milestone ledger

| Milestone | Delivered in software | Outstanding acceptance |
| --- | --- | --- |
| M0 | Integrated the 0.4 stack, replayed the six-platform baseline, recorded ADRs and qualification gates | Per-candidate pins appear in the SDK lock |
| M1 | Shared admission and reconciliation, common staged execution for managed independent and protected plans, request-key submission | Legacy active Abort remains on its original transaction path |
| M2 | Optional bounded UID, four reported strategy contracts, descriptor-bound serial PTY, reconnect fencing | H1 and H2 need a commissioned physical board and fault fixture |
| M3 | Versioned board, product, station and instance configurations, pinned related revisions, input/parameters/signer/output receipts | External artifacts may have unknown build provenance |
| M4 | Project center, expected topology, observed partition viewer, profile-driven build, digest-aware release matrix | Physical observations require a connected device |
| M5 | Single, batch, fleet and recover workflows, scoped commands, active runs and task/attempt trace | Automatic cutover of ambiguous historical jobs stays blocked |
| M6 | Exclusive CAN resource model, shared power domains, site-provider interface, independent observation checks and two-PTY fleet test | H3–H7 require the corresponding hardware, independent feedback and station evidence |
| M7 | Source-rebuilt SDKs, three offline bundles, JUnit archive and work orders | A signed native installer and production qualification are outside this software RC |

The final Host lock adds identity checks on legacy single-device and fleet sessions. An explicit expected UID must match on the opened link. A physical station declaring qualification, power or safety resources requires managed write admission; users may still inspect observations and historic jobs. 旧设备入口也校验工位明确绑定的 UID。带供电或安全约束的工位须经托管入口准入。

Station-aware assurance covers Studio and Host station commands. The raw transport CLI uses the operating system port directly; commissioning must assign that permission to the station authority. 工位准入适用于 Studio 和工位命令。裸协议工具直接持有端口，现场需按工位职责配置操作系统访问权限。

### Review and reproducibility records

- Core's optional UID query preserves the original C service ABI. The integrated regression runs the C debug, release and ASan presets, protocol consumer, ARM link and emulator checks. [Core UID change](https://github.com/X-Gen-Lab/universal-boot/pull/7)
- The public signing API rejects the signing key, a hard link to it, and a byte-identical copy as firmware inputs. Tests preserve a pre-existing output on rejection. [Tools signer-input review](https://github.com/X-Gen-Lab/universal-boot-tools/pull/3)
- The station-qualified executor checks the controller's evidence again after journaling and before release. The legacy write-session check reads the bound UID on the same open descriptor before yielding it. [Site-provider tests](https://github.com/X-Gen-Lab/universal-boot-host/pull/14) · [Legacy admission review](https://github.com/X-Gen-Lab/universal-boot-host/pull/15)
- The release receipt ties each software qualification result to its source commit and platform. The installed wheel inventory and SHA-256 for each offline bundle are included. [Qualification workflow](../.github/workflows/test.yml) · [Release receipt builder](../scripts/release_receipt.py)

The release qualification uses the standard macOS 15 ARM64 runner for both Python versions. The macOS offline bundle is installed and smoke-tested on that runner. macOS 26 capacity failures during intermediate qualification are recorded separately from software test results.
