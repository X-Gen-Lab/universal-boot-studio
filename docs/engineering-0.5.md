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
