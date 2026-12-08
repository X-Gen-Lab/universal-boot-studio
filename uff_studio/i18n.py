"""Stable machine codes stay in reports. Human-facing strings switch live."""

ROWS = """
recovery_center|恢复中心|Recovery center
create_deployment|创建部署|Create deployment
single_device|单设备|Single device
independent_batch|独立批次|Independent batch
protected_fleet|受保护整机|Protected fleet
recover_run|恢复已有运行|Recover existing run
deploy_mode|部署模式|Deployment mode
review_live_required|请先生成实时预检计划。|Generate a live preflight plan first.
select_resumable_run|请选择可继续的部署运行。|Select a run that can continue.
station_qualification_required|需要登记可用工位及对应传输资格|Requires a registered station and qualified transport
revision|修订|Revision
id|标识|Identifier
profile_id|配置模板|Profile
profile_import|导入模板|Import profile
profile_export|导出模板|Export profile
profile_copy|复制模板|Copy profile
profile_diff|比较上一修订|Compare previous revision
board_profile|板卡模板|Board profile
profile_release_minimum|请为每个软件依赖指定最低版本，再创建签名发布。|Set a minimum version for every software dependency before composing a signed release.
product_profile|产品模板|Product profile
manual_parameters|手动参数|Manual parameters
expected_topology|工程预期拓扑|Expected topology
communication_graph|通信依赖|Communication dependency
power_graph|供电依赖|Power dependency
safety_graph|安全依赖|Safety dependency
dependencies_graph|软件依赖|Software dependency
relation|关系|Relation
release_matrix|发布版本矩阵|Release matrix
image_matches|镜像与计数器匹配|Image and counter match
image_differs|镜像有差异|Image differs
previous_revision|上一修订|Previous revision
build_records|构建记录|Build records
board_profile_digest|板卡模板摘要|Board profile digest
source_digest|输入摘要|Source digest
PROFILE_REFERENCE|缺少引用的模板或工位目标|A referenced profile or station target is missing
PROFILE_SCHEMA|不支持的模板结构|Unsupported profile schema
PROFILE_REVISION|模板修订冲突|Conflicting profile revision
PROFILE_PARAMETERS|构建参数与选定模板不符|Build settings differ from the selected profile
run_committed|已持久化|Committed
confirmed_short|已确认|Confirmed
station_revision|工位修订|Station revision
device_observation|设备观测|Device observation
observation|观测字段|Observed fields
slots|槽位|Slots
running_image|运行镜像|Running image
milestone|候选阶段|Milestone
candidate_ready|准备完成|Ready
candidate_activated|激活已受理|Activation accepted
confirmed_count|APP 确认 {confirmed}/{total}|APP confirmed {confirmed}/{total}
record_kind|记录类型|Record type
related_events|关联事件|Related events
evidence_fields|证据字段|Evidence fields
evidence_raw|原始证据|Raw evidence
additional_evidence|其他证据|Additional evidence
artifact_verification|制品验证|Artifact verification
run_identity|运行标识|Run identity
run_evidence|流程与安全证据|Execution and safety evidence
review_targets_hint|核对工位、目标设备和身份匹配范围。|Review the station, target devices and scope of identity matching.
review_artifacts_hint|核对固件来源、完整摘要及已签名发布顺序。|Review firmware sources, full digests and signed release order.
review_preflight_hint|查看预检证据及写入前的准入条件。|Review preflight evidence and the admission checks before writes.
review_plan_hint|检查计划、执行顺序、依赖和授权范围。|Review the plan, execution order, dependencies and permissions.
verified_devices|角色匹配的目标数|Role-matched targets
repeat_before_write|写入前再次核验|Recheck before writing
DEPLOYMENT_EVENT_GAP|运行日志存在缺口，无法同步权威快照。|The deployment journal has a gap and the authoritative snapshot could not be synchronized.
diagnostic_transaction|事务 ID|Transaction ID
diagnostic_problems_only|仅警告|Warnings only
diagnostic_warning|警告|Warning
diagnostic_info|信息|Info
severity|级别|Severity
managed_deployment|计划与运行|Plans and runs
production|量产工位|Production
production_native_note|仅用于 Native 工位软件验收。扫码标签用于追溯，实际硬件身份和互锁需要独立验证。|Native software qualification only. Scanned labels support traceability. Physical identity and interlocks require independent validation.
production_recipe|载入工位模板…|Load fixture recipe…
production_scan|输入序列号或扫码后按回车|Enter or scan a serial label
production_bind|绑定标签|Bind label
production_summary|最近 100 批次 · {total} 件 · {ok} 件已确认 · {failed} 件失败或阻塞|Latest 100 batches · {total} units · {ok} confirmed · {failed} failed or blocked
serial_label|扫码标签|Serial label
PRODUCTION_RECIPE|工位模板无效，或目标和镜像不在当前项目中。|Invalid fixture recipe or unavailable station targets or images.
PRODUCTION_SCAN|扫码标签必须有效，每批每件产品的标签须唯一。|Use valid and unique serial labels for each unit in a batch.
PRODUCTION_BINDING|扫码绑定与已核对的部署计划不一致。|The scanned binding disagrees with the reviewed deployment plan.
diagnostic_legacy|单机任务日志|Device job journal
diagnostic_managed|调度日志|Deployment journal
diagnostic_events|全部事件|All events
diagnostic_protocol|协议元数据|Protocol metadata
diagnostic_transactions|事务事件|Transaction events
diagnostic_problems|故障与阻塞|Failures and blockers
diagnostic_scope|完整任务或运行 ID|Full job or run ID
diagnostic_target|目标名（精确）|Target (exact)
diagnostic_kind|事件类型|Event kind
diagnostic_since|起始时间 ISO 8601|Start time ISO 8601
diagnostic_transport|串口诊断|Serial diagnostics
export_diagnostics|导出本页证据…|Export page evidence…
diagnostic_newer|较新|Newer
diagnostic_older|较早|Older
diagnostic_recovery|打开运行和恢复|Open run and recovery
diagnostic_count|本页 {count} 条|{count} events on this page
deployment_devices|设备进度|Device progress
device_phase|读回阶段|Device phase
app_confirmation|APP 确认|APP confirmation
verified_readback|已确认并回读|Confirmed and read back
review_deployment|审查部署|Review deployment
review_targets|1 · 工位与设备绑定|1 · Station and device binding
review_artifacts|2 · 签名制品|2 · Signed artifacts
review_preflight|3 · 预检结果|3 · Preflight results
review_plan|4 · 执行计划|4 · Execution plan
review_approval|5 · 确认|5 · Approval
approve_review|我已核对工位、设备和制品，并批准上述部署。|I reviewed the station, devices and artifacts and approve this deployment.
approve_plan|批准并提交|Approve and submit
build_source|从所选原始固件构建…|Build from selected source…
artifact_overview|制品概览|Artifact overview
payload_preview|负载预览（前 256 字节）|Payload preview (first 256 bytes)
signed_dependencies|签名组件与依赖|Signed components and dependencies
release_verified|发布签名及组件验证通过|Release signature and members verified
open_draft|打开发布草稿…|Open release draft…
save_draft|保存发布草稿…|Save release draft…
export_manifest|导出已验证清单…|Export verified manifest…
RELEASE_DRAFT|草稿格式无效，或引用了此项目中缺失的目标或镜像。|Invalid draft or an unavailable target or image in this project.
objects|对象导航|Objects
object_search|搜索设备、制品或任务|Search devices, artifacts or jobs
diagnostics|诊断中心|Diagnostics
probe_all|读取全部注册目标|Query registered targets
device_overview|设备概览|Device overview
live_slots|设备读回槽位|Device slot readback
device_transaction|当前事务|Device transaction
device_security|安全状态|Security state
device_choose|选择注册目标查看详细信息。|Select a registered target to inspect it.
device_live_evidence|显示最近 30 秒内的设备读回。|Device readback is less than 30 seconds old.
device_cached_evidence|显示最后一次观测，当前设备状态未确认。|Last observed evidence. Current device state is unverified.
device_no_evidence|已载入配置。尚无设备读回。|Configuration loaded. Device readback is unavailable.
device_online|● 已读回|● Observed
device_offline|○ 失联|○ Unreachable
device_unknown|○ 未读取|○ Unobserved
device_stale|◷ 观测过期|◷ Observation stale
device_busy|◷ 资源忙|◷ Resource busy
device_conflict|⚠ 绑定冲突|⚠ Binding conflict
observed_at|观测时间 UTC|Observed at UTC
uid|设备 UID|Device UID
uid_unavailable|当前设备协议未提供唯一 UID|Unique UID unavailable from the device protocol
running_version|已确认运行版本|Confirmed version
registered_target|注册配置|Registered configuration
connection_state|连接状态|Connection state
observation_scope|读回范围|Readback scope
field|字段|Field
value|值|Value
DEVICE_ENDPOINT_CONFLICT|多个逻辑目标指向同一通信端点。|Multiple logical targets select the same communication endpoint.
DEVICE_IDENTITY_MISMATCH|设备读回身份不符合工位策略。|The observed identity disagrees with the station policy.
fleet_tab|整机部署|Fleet deployment
deployments|部署中心|Deployment center
native_dispatch_unsupported|Windows 可查看调度界面。Native 设备执行在 Linux 或 macOS 上运行。|Windows supports the deployment views. Native execution runs on Linux or macOS.
select_signed_release|选择签名发布包|Select signed release
select_recorded_run|选择已记录的运行|Select recorded run
native_station_required|载入文件型 Native 工位以计划或恢复部署。|Load a file-backed Native station to plan or resume a deployment.
deployment_hint|选择已签整机发布包生成计划，或刷新该项目的运行记录。|Preview a signed fleet release or refresh this project's deployment history.
open_deployments|前往部署调度|Open deployment center
preview_deployment|生成部署计划|Preview deployment
approve_deployment|确认计划并运行|Approve and run
approve_plan_prompt|确认当前计划摘要与工位配置，授予该计划 1 小时执行权限。|Approve this plan digest and station binding for execution for one hour.
supersede_release|申请以新发布替代当前互锁中的发布|Authorize superseding the held release
refresh_runs|刷新运行记录|Refresh runs
open_run|查看运行|Open run
export_run|导出部署报告…|Export run report…
all_targets|所有目标|All targets
pause_run|暂停整批|Pause deployment
continue_run|继续调度|Continue deployment
renew_approval|续签计划授权|Renew plan approval
pause_task|暂停所选任务|Pause selected task
resume_task|恢复所选任务|Resume selected task
cancel_task|取消未执行任务|Cancel unstarted task
tasks_view|任务|Tasks
dag_view|依赖图|Dependency graph
resource_waits|资源等待|Resource waits
timeline|执行时间线|Attempt timeline
all_resources|所有资源|All resources
no_attempts|暂无带时间戳的执行记录。|No timestamped attempts yet.
task_label|任务阶段|Task stage
transfer|已提交进度|Committed progress
task_condition|当前原因|Current reason
task_dependencies|前置任务|Prerequisites
resource_id|资源标识|Resource identifier
owner|持有者|Owner
wait_reason|等待原因|Wait reason
operator|操作员|Operator
operator_id|操作员标识|Operator ID
recovery_evidence|输入此次核验的依据。Host 会重新读取设备状态。|Enter the reconciliation note. Host will recheck device state.
plan_summary|发布序号 {sequence} · 计划 SHA-256 {digest}|Release sequence {sequence} · Plan SHA-256 {digest}
run_summary|运行 {run} · {state} · 互锁 {hold}|Run {run} · {state} · Interlock {hold}
hold|获取互锁|Hold
admit|准入|Admission
prepare|准备|Prepare
activate|激活|Activate
reset|复位|Reset
confirm|确认与回读|Confirm and read back
stage_release|全组回读与解除|Cohort readback and release
pausing|正在暂停|Pausing
recovering|等待恢复核验|Recovery required
waiting_resource|等待资源|Waiting for resources
blocked_safety|安全条件阻塞|Blocked by safety gate
succeeded|已成功|Succeeded
failed_held|失败并保持互锁|Failed with hold retained
skipped|依赖未满足|Skipped
cancelled|已取消|Cancelled
completed|已完成|Completed
fleet_hold_pending|正在验证互锁|Verifying hold
fleet_held|已保持|Held
fleet_unlocking|解除待确认|Release pending
fleet_complete|已解除|Released
fleet_superseded|已被替代|Superseded
wait_lease|执行租约|Execution lease
wait_transaction|持久设备事务|Durable device transaction
wait_hazard|供电预约|Power reservation
wait_reservation|优先队列预约|Queued reservation
why_prerequisite|等待前置任务|Waiting for prerequisites
why_retry_limit|重试达到上限|Retry limit reached
why_resource_expired|资源等待已超时|Resource wait expired
why_uncertain_reset|无法核实复位是否已发送|Reset delivery is uncertain
why_approval_expired|计划授权已到期|Plan approval expired
DEPLOYMENT_PROJECT|此运行属于其他项目。|This run belongs to another project.
DEPLOYMENT_COMMAND|调度器未识别此操作。|The deployment command is unknown.
search_firmware|按文件名或 SHA-256 筛选|Filter by filename or SHA-256
compare_images|比较镜像…|Compare images…
compare_with|与以下镜像比较|Compare with
left_image|所选镜像|Selected image
right_image|比较镜像|Comparison image
changed_fields|已变化的清单字段|Changed manifest fields
different_payload_bytes|负载差异字节数|Different payload bytes
first_payload_difference|负载首个差异偏移|First differing payload offset
project|项目|Project
project_default|默认项目|Default project
new_project|新建项目…|New project…
select_project|切换项目…|Switch project…
project_name|项目名称|Project name
PROJECT_NAME|请输入唯一的项目名称（1 至 100 个字符）。|Enter a unique project name (1–100 characters).
PROJECT_VERSION|无法打开此项目的配置。|Cannot open this project configuration.
queued_count|排队中 {count} 项|{count} queued
overview|工作台|Overview
firmware|固件制品|Firmware artifacts
release_page|版本发布|Releases
devices|设备中心|Device center
upgrade|单设备升级|Device update
boards|板卡与分区|Boards & partitions
history|历史记录|History
studio|固件工作台|Firmware workbench
inspector|检查器|Inspector
log|事件日志|Event log
workspace|工作空间|Workspace
station|工位|Station
unconfigured|未配置工位|No station configured
settings|设置|Settings
light|浅色|Light
dark|深色|Dark
theme|主题|Theme
language|语言|Language
nav|导航|Navigation
recent|最近任务|Recent jobs
inventory|制品库|Artifact library
targets|已注册目标|Registered targets
pending|待处理任务|Open jobs
images|已导入制品|Stored artifacts
refresh|刷新|Refresh
choose|选择文件…|Browse…
import|导入制品…|Import artifact…
build|新建签名镜像…|Build signed image…
inspect|检查结构|Inspect structure
verify|选择公钥并验签…|Verify with public key…
export|导出所选制品…|Export artifact…
name|名称|Name
kind|类型|Type
size|大小|Size
digest|文件 SHA-256|File SHA-256
added|导入时间|Imported
created|创建时间|Created
updated|更新时间|Updated
state|任务状态|Job state
target|目标板卡|Target
job|任务 ID|Job ID
detail|详细记录|Details
empty|暂无记录|No entries
select|请先选中一条记录。|Select an entry first.
choose_station|载入工位配置…|Load station…
register_hint|工位文件包含目标端点和产品信任策略。可在源码包的示例中找到配置格式。|A station file defines endpoints and product trust policy. See the example station in the source bundle.
probe|查询身份、能力与状态|Query identity, capabilities & status
serial_probe|查询串口|Probe serial port
serial|串口 / USB CDC|Serial / USB CDC
ports|刷新端口|Refresh ports
baud|波特率|Baud rate
address|端点|Endpoint
image_pick|待升级镜像|Candidate image
preflight|执行预检|Run preflight
start|开始升级|Start update
resume_action|核对并恢复|Reconcile and resume
abort_action|中止设备事务|Abort transaction
pause_action|暂停后续写入|Pause writes
resume_job|待处理任务|Open job
bind|我已核对工位、物理目标和现场维护授权。|I verified the station, physical target and maintenance authorization.
direct_ack|我接受 Direct 从 BEGIN 起撤销旧应用启动资格。|I accept that Direct revokes the old application's boot eligibility at BEGIN.
abort_warn|设备将中止当前事务。Direct 设备可能进入救援。|The device will abort the active transaction. Direct devices may enter recovery.
yes|确认|Confirm
no|返回|Back
done|已完成|Done
compose|编排发布包…|Compose release…
fleet_name|策略中的整机产品名|Fleet product in policy
sequence|发布序列号|Release sequence
requires|依赖约束（JSON）|Dependencies (JSON)
compression|压缩|Compression
add_member|添加组件|Add component
remove_member|移除组件|Remove component
elapsed|事件时间（UTC）|Event time (UTC)
search|筛选事件|Filter events
received|已接收|Received
committed|已持久化|Durably committed
snapshot|最近一次设备观测|Last device observation
no_snapshot|尚未查询设备|No device observation yet
select_native|选择本地 Native 模拟器…|Select local Native simulator…
file|输入文件|Input file
signing|开发签名私钥|Development signing key
public|验证公钥|Verification key
version|固件版本|Firmware version
vendor|厂商 ID|Vendor ID
product|产品 ID|Product ID
component|组件 ID|Component ID
key_id|密钥 ID|Key ID
counter|安全计数器|Security counter
link|负载链接地址|Payload link address
capacity|负载容量（字节）|Payload capacity (bytes)
envelope|封套大小（字节）|Envelope size (bytes)
hw_min|最低硬件修订|Minimum hardware revision
hw_max|最高硬件修订|Maximum hardware revision
min_boot|最低 Boot 版本|Minimum boot version
image_params|镜像配置|Image parameters
input_step|固件输入|Firmware input
sign_step|开发签名|Development signing
review|复核并打包|Review & build
next|下一步|Next
back|上一步|Back
cancel|取消|Cancel
finish|签名并入库|Sign and store
sign_note|选择工作空间以外的开发私钥。生产签名由独立签名环境负责。|Select a development key outside the workspace. Production signing belongs in a dedicated signing environment.
build_release|从发布清单构建…|Build from release spec…
release_spec|发布描述 JSON|Release spec JSON
release_key|发布密钥 ID|Release key ID
release|发布包|Release package
verify_release|验签并查看依赖顺序|Verify and inspect dependencies
fleet_run|执行 / 恢复整机部署|Deploy / reconcile fleet
fleet_ack|已确认整机实例、工位和现场互锁。|I verified the fleet instance, station and site interlock.
fleet_note|整机部署先准备全部组件，再按签名依赖顺序激活。现场互锁由启动时登记的工位程序提供。|Fleet deployment prepares all components before activation in signed dependency order. The station registered at launch supplies the interlock.
board_load|校验板卡配置…|Validate board profile…
profile|参考板卡|Reference board
layout|Flash 分区|Flash partitions
partition|分区|Partition
offset|相对偏移|Offset
bytes|字节|Bytes
report|导出任务报告…|Export job report…
operation|操作|Operation
status|设备状态|Device status
ready_ui|就绪|Ready
working|后台任务运行中|Worker active
close_busy|后台操作仍在执行。下载可暂停，其他步骤请等待设备应答。|A task is active. Downloads can be paused. Other phases must await the device response.
running|执行中|Running
success|应用已确认|Application confirmed
failed|设备报告失败|Device reported failure
blocked|需处理|Blocked
waiting|等待设备确认|Awaiting device confirmation
waiting_device|等待重新连接|Awaiting reconnection
aborted|设备已中止|Device aborted
recovery|需救援|Recovery required
rolled_back|设备已回滚|Device rolled back
paused|传输已暂停|Transfer paused
progress|下载进度|Download progress
reboot_intent|已记录复位意图|Reset intent recorded
error|操作未完成|Operation incomplete
IO|无法访问文件或设备。请核对路径、驱动和端口占用。|Check the file path, device driver and endpoint ownership.
INVALID|输入或设备应答未通过校验，请检查详细记录。|Input or device response failed validation. Review the details.
DENIED|设备拒绝请求，请核对事务、维护授权和设备阶段。|The device rejected the request. Check transaction, maintenance authorization and device phase.
LEGACY_UID_REQUIRED|旧事务没有原设备 UID。请保留记录并进入受控恢复。|The original device UID was not recorded. Preserve the job for controlled recovery.
STATION_PROVIDER_REQUIRED|此工位要求托管部署和工位准入。请在部署中心核对资格。|This station requires managed admission. Check its qualification in Deployment.
STATION|请选择有效的工位配置。Native 端点还需要指定本地模拟器。|Select a valid station. Native endpoints also require a local simulator binary.
TARGET|镜像身份与目标策略或设备不匹配。|Image identity does not match the policy or device.
HARDWARE|硬件修订超出镜像支持范围。|Hardware revision is outside the image range.
BOOT|设备 Boot 版本低于镜像要求。|Device boot version is below the image requirement.
COUNTER|镜像安全计数器低于设备下限。|Image counter is below the device security floor.
CAPACITY|固件超出允许容量或为空。|Firmware exceeds capacity or is empty.
CONFLICT|事务或候选镜像已改变，请重新查询设备。|Transaction or candidate changed. Query the device again.
BINDING|请重新核对物理设备与工位绑定。|Verify the physical device and station binding again.
DIRECT|Direct 策略需要在开始前确认停机。|Acknowledge Direct downtime before starting.
PENDING_JOB|请从历史任务恢复现有事务。|Resume the existing transaction from the job list.
NO_JOB|请选择要恢复的任务。|Select an open job.
FINISHED|该任务已结束。|This job has finished.
ABORT_PHASE|当前设备阶段不允许中止。|Abort is unavailable in this device phase.
CONFIRMATION|设备结果与目标镜像不一致，无法确认成功。|Device evidence differs from the requested image.
BUSY|目标资源正被另一个任务使用。|Another task owns this endpoint.
DIGEST|制品内容已改变，请检查制品库。|Artifact bytes changed. Inspect the artifact store.
FORMAT|请选择 UFI1 或 UFR1 文件。|Select a UFI1 or UFR1 file.
POLICY|发布包需要工位信任策略。|A station trust policy is required for releases.
INTERLOCK|未登记现场互锁，或启动时未授权该执行器。|The site interlock is missing or was not registered at launch.
PRIVATE_LOCATION|请使用工作空间以外的私钥。|Use a private key outside the workspace.
ADDRESS_REQUIRED|HEX / ELF 需要显式负载链接地址。|HEX / ELF requires an explicit payload link address.
ADDRESS_RANGE|固件段与声明的 Flash 地址范围不匹配。|Firmware segments do not match the declared flash range.
OVERLAP|固件段存在重叠。|Firmware segments overlap.
PUBLIC_KEY|公钥须为 65 字节 P-256 SEC1 点。|Use a 65-byte SEC1 P-256 public point.
format_valid|结构已检查|Structure inspected
signature_valid|签名与负载已验证|Signature and payload verified
IDLE|空闲|Idle
DOWNLOADING|下载中|Downloading
READY|镜像就绪|Image ready
INSTALLING|安装中|Installing
TRIAL|试运行|Trial
REVERTING|正在回滚|Reverting
CONFIRMING|正在确认|Confirming
RECOVERY|救援模式|Recovery
phase|设备阶段|Device phase
transaction|事务号|Transaction
strategy|安装策略|Install strategy
identity|设备身份|Device identity
capabilities|设备能力|Capabilities
verification|验证结果|Verification
last_result|上次结果|Last result
manifest_digest|清单摘要|Manifest digest
payload_digest|负载摘要|Payload digest
security_floor|安全下限|Security floor
preserves_active_during_download|下载时保留旧应用|Preserves active image during download
rollback|支持回滚|Rollback supported
order|组件激活顺序|Activation order
device_hint|设备状态以最后一次查询为准。|Device state reflects the last query.
event|事件|Event
details|技术详情|Technical details
flow|打开工作流|Open workflow
report_title|固件升级记录|Firmware update record
journal|任务事件|Job events
plan|事务意图|Transaction intent
ready_check|预检通过|Preflight passed
select_workspace|切换工作空间…|Switch workspace…
fleet_checkpoint|整机日志检查点|Fleet journal checkpoint
FLEET_HELD|整机事务持有维护互锁，请先恢复该整机发布。|A fleet transaction holds the interlock. Reconcile the fleet release first.
OUTPUT_OVERLAP|输出路径与输入或制品库冲突。|Output overlaps an input or artifact store.
frame|协议帧|Protocol frame
True|是|Yes
False|否|No
None|未知|Unknown
NONE|无|None
CONFIRMED|已确认|Confirmed
ABORTED|已中止|Aborted
ROLLED_BACK|已回滚|Rolled back
FAILED|失败|Failed
vendor_id|厂商 ID|Vendor ID
product_id|产品 ID|Product ID
component_id|组件 ID|Component ID
hardware_revision|硬件修订|Hardware revision
boot_version|Boot 版本|Boot version
hardware_min|最低硬件修订|Minimum hardware revision
hardware_max|最高硬件修订|Maximum hardware revision
security_counter|安全计数器|Security counter
link_address|链接地址|Link address
envelope_size|封套大小|Envelope size
payload_size|负载大小|Payload size
minimum_boot|最低 Boot 版本|Minimum boot version
max_chunk|最大分块|Maximum chunk
max_image|最大镜像|Maximum image size
max_attempts|最多试运行次数|Maximum trial attempts
resume|支持续传|Resume supported
confirmed_slot|已确认槽|Confirmed slot
download_slot|下载槽|Download slot
attempts|试运行次数|Trial attempts
total|总字节数|Total bytes
install_offset|安装偏移|Install offset
confirmed_manifest_digest|已确认清单摘要|Confirmed manifest digest
instance|工位实例|Station instance
endpoint|通讯端点|Endpoint
image|镜像|Image
manifest|发布清单|Release manifest
board|板卡|Board
device|芯片|Device
addresses|负载链接地址|Payload link addresses
total_flash|Flash 总容量|Total flash
program_unit|写入粒度|Program unit
interrupted|主机已退出，等待对账|Host exited, reconciliation required
"""
CAT = {a: (b, c) for a, b, c in (line.split("|", 2) for line in ROWS.strip().splitlines())}


def tr(language, key):
    return CAT[key][0 if language == "zh" else 1] if key in CAT else key
