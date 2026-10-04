# ContextPack S0：内部捕获工具

这是开发者显式调用的只读工具，不是普通任务的强制步骤，也不是完整 Trace / Eval。

入口为 `scripts/pdc_context_cli.py`。参数要求 `--project-root`、`--project-id`、`--task-ref`；stdin 输入 UTF-8 JSON 选择数组。每项只含 `source_path`、`start_line`、`end_line`、`expected_sha256`。路径必须是声明根内的相对 POSIX 路径，不能包含反斜杠、冒号、空段、`.` 或 `..` 段；来源必须为 UTF-8 常规文件。行号从 1 开始且包含终止行，摘要为完整来源字节的 SHA-256 小写十六进制值。来源指纹不符时拒绝捕获，不自动改用新版本。

`project-id` 与 `task-ref` 透传调用者声明的引用，不提供业务身份认证。两者要求 1–128 个 ASCII 字符，以字母或数字开头，其余字符为字母、数字、`.`、`_`、`:` 或 `-`。

默认最多 64 项、每个来源 1 MiB、stdout 完整包 64 KiB，stdin 上限为 1 MiB。可用 `--max-source-bytes`、`--max-pack-bytes` 声明正整数字节预算。同一解析后来源路径在一包内只读取一次，各范围共享这次内容；不保证整个多文件来源树具有原子快照。工具不扫描项目、不自动补选、不改写文件、不连接模型、不写入状态数据库。请只输入已获授权且适合进入当前任务上下文的材料；工具不提供自动敏感内容识别或脱敏。

来源预算支持 `1..sys.maxsize-1`，上限取当前 Python 平台的可索引整数范围并预留 1 字节读取余量；超出范围返回 `invalid_budget`。单次读取按已观测文件大小限制请求长度，小文件不会因声明大预算而申请对应大小的缓冲区。

成功返回 `payload` 与 `payload_sha256`，退出码为 0。payload 的 `schema_version` 为 `pdc.context-pack.v0`。摘要覆盖按 UTF-8、键排序、紧凑分隔符序列化的 payload，不包含外层 JSON 或 stdout 的终止换行。entries 内保留所选文本的原始换行、选择顺序和重复选择。空选择数组返回空包，不证明知识缺失或质量合格。

捕获或输入错误时 stdout 为空，stderr 包含 `status=capture_error` 与稳定 reason，退出码为 2；参数错误由 argparse 报告，stdout 断连返回非零，可能为退出码 3。退出成功不证明模型接收或采用了内容。

`capture_origin=runtime_observed` 只表明程序捕获字节，`selection_origin=caller_declared` 表明清单由调用者声明，`observed_scope=selected_source_bytes_only` 限定捕获范围。来源摘要不证明语义正确；本工具不证明宿主全部读取顺序、全量上下文或召回质量。没有持久化的 stdout 不等于已保存的历史 Trace。

来源树应受控且不处于对抗性并发替换中。路径解析和指纹复核不能代替宿主权限或隔离。普通 query / develop / fix / finish 路由不因本工具存在而改变。

## 显式调用示例

以下 Python 片段以选定源码的 PDC 根为 cwd，选择已授权来源根内 `rules.md` 的第一行。先读取完整来源字节建立版本指纹，再用同一个解释器调用 CLI；若两次读取之间来源变化，CLI 会拒绝。调整来源根和范围属于调用者的选择。

```python
import hashlib
import json
import subprocess
import sys
from pathlib import Path

source_root = Path("/path/to/authorized-project")
raw = (source_root / "rules.md").read_bytes()
selections = [{
    "source_path": "rules.md",
    "start_line": 1,
    "end_line": 1,
    "expected_sha256": hashlib.sha256(raw).hexdigest(),
}]
result = subprocess.run(
    [sys.executable, "-B", "scripts/pdc_context_cli.py",
     "--project-root", str(source_root), "--project-id", "trial-project",
     "--task-ref", "task:trial-1"],
    input=json.dumps(selections, ensure_ascii=False).encode("utf-8"),
    capture_output=True, check=False,
)
sys.stdout.buffer.write(result.stdout)
sys.stderr.buffer.write(result.stderr)
raise SystemExit(result.returncode)
```

运行 `scripts/tests/test_context_pack.py` 与 `scripts/tests/test_context_pack_cli.py` 可验证库和无模型子进程输入输出。使用 `python -B -m unittest discover -s scripts/tests -p 'test_context_pack*.py' -v`；无法创建符号链接而跳过的测试必须单列，不能作为隔离通过证据。Python 3.11 的 Linux / Windows 支持仍需对应环境的真实测试，其他版本的本机通过结果不能代替它。

## S1-A：项目绑定与冻结证据底座

S1-A 提供内部 Python API，保存 S0 已生成的完整输出 bytes。它使用显式状态目录、SQLite 元数据和独立正文文件。以下说明仅覆盖本地证据存储；包已保存不能推出查询已执行、宿主已接收或模型已采用。

### 记录与纯包校验

`pdc_context.records` 提供不可变的 `ProjectBinding`、`EvidenceRef`、`PackDescriptor`，以及带稳定 `code` 的 `EvidenceError`。`pdc_context.evidence.validate_context_pack(emitted, max_bytes=65536)` 严格检查 bytes、UTF-8、唯一 JSON key、精确字段/类型/schema/origin、ID、范围、规范 JSON 和最终一个 LF；不读取来源文件，也不验证来源摘要的语义真实性。

`payload_sha256` 校验 S0 payload；`content_sha256` 覆盖完整输出字节，包括最后的 LF。条目顺序、重复项、Unicode 和原文本换行均保留。存储返回的引用固定标记：

- `storage_origin=runtime_observed`：存储程序观察到保存的包字节。
- `input_origin=caller_supplied`：包来自调用方。
- `observed_scope=stored_pack_bytes_only`：观察范围仅限冻结包字节。

输入包保留原有 origin 字段，不升级为真实查询、完整上下文或宿主采用证据。`task_ref` 沿用调用方引用语义。

### 显式创建、绑定与读取

以 PDC 产品根为 cwd，将 `scripts` 加入 Python 模块搜索路径。以下 `pack_bytes` 为 S0 的实际完整输出；状态目录与项目根必须互不包含：

```python
from pathlib import Path
from pdc_context.store import EvidenceStore

state_dir = Path("/path/to/explicit-state")
project_root = Path("/path/to/authorized-project")

with EvidenceStore.create(
    state_dir, project_id="trial-project", checkout_ref="checkout:one",
    project_root=project_root,
) as store:
    ref = store.put_context_pack("evidence:one", pack_bytes)

with EvidenceStore.open(
    state_dir, project_id="trial-project", checkout_ref="checkout:one",
) as history:
    frozen_bytes = history.read_context_pack(ref)
```

一个状态目录属于一个项目。create 只接受新目录、空目录或匹配的合法本存储；已有项目、checkout、规范化根路径和字节预算必须一致。ID 只作为数据库值，不拼接为文件路径。项目根保存为规范化字符串。

`store.bind_checkout(checkout_ref, project_root)` 显式新增工作副本；相同绑定幂等，路径冲突拒绝。它不会切换当前句柄的 checkout；用 open 选择已绑定的工作副本。open 的 `read_only` 仅接受真实 bool；省略或 True 保持只读，实际 False 返回可写句柄。其他类型在任何状态路径/文件/数据库访问前以 `invalid_read_only` 拒绝，不按真假值或与 bool 的相等关系放行。open 不创建、迁移或修复。close 幂等，支持 with。历史读取不要求当前源码或原项目根仍存在，也不会重新捕获源码。

单条证据默认上限为 65536 字节。create 的 `max_evidence_bytes` 支持 `1..sys.maxsize-1`，拒绝 bool、零、负数和更大的值；预算存入配置，open 沿用它，create 重开时须匹配。这不是 Token 预算或总目录配额。SQLite 锁等待最多 1 秒；锁忙后的重试由调用方明确决定。

### 持久化顺序与失败边界

写入先校验完整输入，再开启 SQLite 写事务；已有 evidence_id 必须核对引用和正文。新正文完整写入、flush/fsync、发布并复核后，才插入并提交引用元数据。同 ID、同 checkout、同字节和同逻辑元数据返回相同引用；同 ID 异内容或异绑定返回 `evidence_conflict`，不覆盖原记录。

文件与 SQLite 不属于同一个跨存储原子事务。发布前失败可残留临时文件；完整正文发布后、元数据提交前失败可留下未被引用的正文。同 ID 重试会复核并复用完整正文；损坏正文不会被覆盖或信任。若提交实际完成后返回路径发生异常，该次调用仍失败；调用方重开并显式重试可幂等核对既存记录，不从异常推断“未提交”。

read 核对完整引用、当前项目/checkout、行元数据、正文类型、长度、完整字节摘要和 payload 摘要。缺失或损坏不会回退到当前源码，也不会静默修复。预期输入及存储故障通过 `EvidenceError.code` 返回：

`invalid_id`、`invalid_budget`、`invalid_read_only`、`invalid_pack`、`pack_digest_mismatch`、`evidence_too_large`、`invalid_project_root`、`invalid_state_dir`、`state_in_project`、`binding_conflict`、`store_missing`、`store_read_only`、`store_busy`、`store_unavailable`、`store_corrupt`、`unsupported_schema`、`invalid_evidence_ref`、`evidence_conflict`、`evidence_missing`、`evidence_corrupt`。

### 验证与支持范围

`python -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v` 包含原 S0 回归和三个 S1-A 测试文件。测试使用 TemporaryDirectory 中的真实文件、SQLite、独立连接与子进程；故障注入只验证指定写入窗口。当前实际结果为 Windows / Python 3.12.14 下 89 项，88 通过、1 项原 S0 符号链接测试跳过；Python 3.11 执行与 CI 尚未验证。

本段未接入查询，没有 ContextRun/TraceEvent、任务统计、Judge/Eval/Loop、GC、保留策略或项目总配额，也不能证明 RSI 收益。受控本地文件系统的绑定与完整性检查，不构成对抗性安全沙箱、网络盘或物理断电认证。


## S1-B: optional query capture and independent Trace

Capture is opt-in and disabled by default. Ordinary queries do not import the new entrypoint, depend on Python or write telemetry. Explicit retention and state-write authorization must cover the selected body and both external directories. Reuse applicable authorization for controlled fixtures.

### Layout and explicit initialization

evidence_state_dir is an existing S1-A store. trace_dir/trace.sqlite3 is separate: these directories must not contain each other or the project root, and the project root must not contain either directory. Trace files inside S1-A state would break the original create allowlist. capture/read never initialize missing state.

With the PDC scripts directory on the Python import path, explicitly initialize a new authorized fixture:

```python
from pathlib import Path
from pdc_context.store import EvidenceStore
from pdc_context.trace import TraceStore

project_root = Path("<authorized-project-root>")
evidence_state_dir = Path("<external-evidence-dir>")
trace_dir = Path("<separate-external-trace-dir>")
with EvidenceStore.create(evidence_state_dir, project_id="project:example",
                          checkout_ref="checkout:example", project_root=project_root):
    pass
with TraceStore.create(trace_dir, evidence_state_dir=evidence_state_dir,
                       project_id="project:example", checkout_ref="checkout:example"):
    pass
```

Reuse matching existing S1-A state in normal use. CLI init only creates Trace; it never implicitly creates EvidenceStore or the business Wiki:

```text
python -B scripts/pdc_query_capture_cli.py init --evidence-state-dir <external-evidence-dir> --trace-dir <separate-external-trace-dir> --project-id project:example --checkout-ref checkout:example
python -B scripts/pdc_query_capture_cli.py capture --evidence-state-dir <external-evidence-dir> --trace-dir <separate-external-trace-dir>
python -B scripts/pdc_query_capture_cli.py read --evidence-state-dir <external-evidence-dir> --trace-dir <separate-external-trace-dir> --project-id project:example --checkout-ref checkout:example --run-id run:example
```

### Public interfaces and bounded request

Old S0/S1-A interfaces and schema remain unchanged. New interfaces:

- validate_request(mapping) -> dict: pure strict validation/normalization before IO.
- TraceStore.create(trace_dir, *, evidence_state_dir, project_id, checkout_ref): explicit initialization after verifying existing S1-A binding.
- TraceStore.open(trace_dir, *, evidence_state_dir, project_id, checkout_ref, read_only=True): no creation, migration or repair; read_only must be a real bool.
- trace.begin_run(request) -> bool: atomically persist a unique Run and capture_started; True identifies the one capture winner.
- trace.finish_run(run_id, *, evidence_ref=None, error_code=None): exactly one success reference or safe code; immutable terminal.
- trace.get_run(run_id) -> ContextRun: immutable validated history; missing terminal is incomplete.
- CaptureRequest.from_mapping(request) and capture_query(request, *, evidence_state_dir, trace_dir) -> CaptureResult.
- read_capture(run_id, *, evidence_state_dir, trace_dir, project_id, checkout_ref) -> CaptureResult: read-only frozen body verification without current sources.

capture receives a pdc.query-capture-request.v0 JSON object on stdin. Required: schema_version, run_id, project_id, checkout_ref, task_ref, absolute project_root and selections. Each selection has exactly source_path (POSIX relative), start_line, end_line, expected_sha256 (full source file digest). Order and duplicates remain significant. Supplied packs, success flags and origin assertions are rejected.

Optional task_attempt_ref/retry_of_run_id default to null; max_source_bytes/max_pack_bytes default to 1048576/65536. versions defaults to {} (unknown); only pdc/skill/model ID strings are accepted as caller_declared. IDs use the existing ASCII 1..128 contract. Input is at most 1 MiB, selections at most 64, complete Run metadata and each CLI receipt at most 16 KiB. Validation reserves the terminal reference and duration digits before IO. SQLite lock waiting is at most one second, without internal retry.

Order: validate and read-only binding preflight, unique Run start, actual S0 build_pack, original bytes into S1-A put_context_pack, terminal reference, then return the same bytes. Evidence ID is capture: plus SHA-256 of run_id. EvidenceRef retains caller_supplied / stored_pack_bytes_only; the separate producer record describes actual local orchestration and selected_source_capture_and_storage. Trusted local execution is assumed; writable local records are not authenticated signatures.

### Output, history and failure boundaries

capture/read success: stdout is the exact S0 byte pack; stderr is one pdc.query-capture-receipt.v0 JSON line with status=pack_stored, run_id, EvidenceRef, replayed and observation boundaries; exit 0. The full byte digest is evidence_ref.content_sha256. init has empty stdout and status=trace_initialized, without a capture reference.

Expected argument/input/capture/storage errors: empty stdout, safe JSON code and status=capture_error, exit 2. Exception text, source body and paths are excluded. Broken stdout/stderr returns nonzero (3), may partially emit bytes, and never rewrites the stored terminal. pack_stored does not establish output receipt.

ContextRun has operation=query_pack_capture. Events are capture_started (seq 1) and pack_stored or capture_failed (seq 2), with fixed IDs and producer pdc.query-capture. It does not record preceding query_started or fabricated model-use events. host_received/model_adoption stay unknown. capture_duration_ms covers this capture interval only; a backward clock gives null. Declared versions do not become host measurements.

Same run_id and identical normalized request replays history: completed runs verify frozen reference/body without current sources; failed runs return the original error; incomplete returns run_incomplete. Changed requests return run_conflict. Retry requires an explicit new run_id and may declare retry_of_run_id; it does not create another business task. Concurrent processes have at most one S0 capture winner.

Files, S1-A SQLite and Trace SQLite are not one atomic transaction. Failure before Run start has no recorded Run. After start, capture/storage failure attempts a safe failure terminal; failed terminal persistence leaves incomplete. Stored bytes followed by a failed success-terminal write also leave incomplete. No automatic repair or cleanup occurs. If a terminal committed before a response error, explicit replay reconciles stored history.

Trace codes include invalid_request, request_too_large, metadata_too_large, invalid_terminal, trace_missing, trace_read_only, trace_busy, trace_unavailable, trace_corrupt, run_missing, run_conflict and run_incomplete. Existing safe PackError/EvidenceError codes propagate; unexpected errors become capture_unavailable. CLI argument errors use invalid_arguments; broken stdout uses output_unavailable.

Capture failure does not change the business query result or write a Flow Record failure. The Skill continues ordinary query and reports the gap. The natural-language Project Context Pack can include synthesis or uncaptured evidence; associate a receipt only with the captured subset. This slice adds no Eval, RSI scores, task counts, services, retention policy, GC or production collection. Program tests and the controlled Codex Skill query are reported separately.

## S1-C1：显式任务观测

新增独立 ObservationStore 和 pdc_observation_cli.py。普通查询不会自动调用它，模块导入、--help 不创建状态。任务总体来自独立清单，不能由 Run/Attempt 数反推。

### 来源、绑定与历史

- Observation、Evidence、Trace 和业务根两两互不包含。Observation 只创建 observation.sqlite3 及 SQLite 临时事务文件；登记任务/清单无需已有 Trace，link 时才只读验证真实 Run、项目、checkout、业务根。
- task/roster/attempt/outcome/intervention/coverage 及 source 全是 caller_declared。source 精确为 kind/ref；agent_reported、human_confirmed、host_observed 是声明标签，不认证提交者身份。成功、成熟、纠正因果都需人/Agent 根据材料复核。
- 锚点输入是 caller_supplied。metadata 精确为 kind/source/locator/declared_sha256；locator 是不透明定位符，不读取文件、URL 或执行文本。正文为 bytes 或 CLI body_text，只验证严格 UTF-8 原字节、长度、可选声明摘要。有正文 observed_scope=stored_text_bytes_only、availability=stored_text；无正文 reference_only/external_reference，程序计算的摘要和长度为 null。
- generic append 拒绝 run_association 和伪造的程序字段。link 保存公开 TraceStore.get_run/as_dict 的完整 canonical 快照及摘要，body_availability 单列 available/unavailable/not_stored。capture_started、pack_stored、正文可读、宿主收到、模型采用是不同事实，关联不提升为业务成功。
- exclusive 恰好一个清单任务，匹配原 task 和已知 attempt；shared 至少两个清单任务，保留原主任务且 attempt=null；unknown 不猜归属。原 Run attempt=null 时补充归属保持 annotation_origin=caller_declared。
- 同 ID 同输入返回首次 seq/recorded_at，不追加；异输入冲突。supersedes/resolves 保留历史关系，不裁决最后一条。实质目标变化新建 task_ref/predecessor；roster 逐版递增不分叉，实质修订保留 reason_anchor_ids。取消、不适用、未成熟和相反 outcome 均可见。
- ID 在记录/锚点之间统一；统一单调序列，BEGIN IMMEDIATE、最多一秒锁等待、失败 rollback、无自动重试。open 默认只读，仅真实 bool 可指定模式；缺库不创建，历史读取不要求当前业务根存在。未知库版本/结构和摘要损坏报错，不自动迁移。

### PowerShell 使用示例

确认业务根已经存在，且已获准保存证据。示例四个目录各自独立；解释器和 CLI 路径应按当前环境核实：

```powershell
$PdcPython = 'C:/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
$PdcCli = 'D:/tmp/github/role-copilot-skills/project-agent-copilot/project-develop-copilot/scripts/pdc_observation_cli.py'
$PdcObsArgs = @('--observation-dir', 'D:/pdc-observation-demo/observation',
                '--project-id', 'project:demo', '--checkout-ref', 'checkout:demo')
& $PdcPython -B $PdcCli init @PdcObsArgs --project-root D:/pdc-observation-demo/project --evidence-state-dir D:/pdc-observation-demo/evidence --trace-dir D:/pdc-observation-demo/trace
@'
{"schema_version":"pdc.observation-record.v0","record_id":"task:t1","kind":"task","event_time":null,"source":{"kind":"agent_reported","ref":"demo:goal"},"supersedes":null,"payload":{"task_ref":"task:t1","goal_version":"goal:v1","goal_text":"CRUD follows MyBatis","task_family":"crud","applicability":"applicable","basis_anchor_ids":[],"predecessor_task_ref":null}}
'@ | & $PdcPython -B $PdcCli append @PdcObsArgs
@'
{"schema_version":"pdc.observation-record.v0","record_id":"roster:r1","kind":"roster","event_time":null,"source":{"kind":"human_confirmed","ref":"demo:rule"},"supersedes":null,"payload":{"cohort_ref":"cohort:c","revision":1,"previous_roster_id":null,"rule_text":"Independent task roster","window_start":"2026-10-01T00:00:00.000Z","window_end":"2026-10-31T23:59:59.999Z","registration":"prospective","entries":[{"task_ref":"task:t1","inclusion":"included","reason_anchor_ids":[]}]}}
'@ | & $PdcPython -B $PdcCli append @PdcObsArgs
@'
{"anchor_id":"anchor:check","metadata":{"kind":"test_output","source":{"kind":"human_confirmed","ref":"demo:check"},"locator":"opaque:provided-excerpt","declared_sha256":null},"body_text":"Caller supplied excerpt"}
'@ | & $PdcPython -B $PdcCli anchor @PdcObsArgs
```

link 前应已存在真实 S1-B Run，不自动采集或创建旧库。stdin 示例：

```json
{"record_id":"association:l1","run_id":"run:r1","roster_id":"roster:r1","association":"exclusive","task_refs":["task:t1"],"task_attempt_ref":null,"source":{"kind":"agent_reported","ref":"demo:link"},"event_time":null,"supersedes":null}
```

将该 JSON 传给 link @PdcObsArgs。所有子命令 init/append/anchor/link/snapshot/export 均要求 observation-dir/project-id/checkout-ref。append/anchor/link/export 从 stdin 接收一个 JSON，不支持批处理；init/snapshot 不接收记录。snapshot 可指定 --data-cutoff（UTC 毫秒，创建时不得在未来）。

snapshot @PdcObsArgs 输出 pdc.observation-snapshot.v0：store_id、project_id、checkout_ref、data_cutoff、high_water_seq、snapshot_sha256。保存原对象，并将精确输入 `{"roster_id":"roster:r1","snapshot":...}` 传给 export @PdcObsArgs，不能重取最新快照冒充原版本。

### 固定快照与导出

快照在同一读事务取得统一 high_water_seq。所有记录、锚点和历史依赖同时受 seq <= high_water_seq 与 recorded_at <= data_cutoff 约束。event_time 更早的迟到记录和时钟回拨后的新增序号不进入旧窗口；不可见依赖报 missing_reference，不取未来材料补齐。

导出字段为 schema_version、snapshot、roster、tasks、runs、associations、shared_associations、unknown_associations、anchors。每个任务保留纳入分类/依据、原 attempt/outcome/intervention/coverage 和关联；Run 按 run_id/快照摘要去重，共享与未知归属单列，不复制为多个成功。缺 outcome 输出 outcome_unknown，缺完整干预观察声明输出 intervention_coverage_unknown；自报缺产物标注 success_without_artifact；相反声明标注 opposing_outcome_declarations。工具不按 latest 裁决、不制造零纠正或成功率。

anchor 正文不进入导出，availability 仅描述窗口保存的元数据。当前 read_anchor 正文损坏报 store_corrupt，不改变旧导出、不重读 Trace/源文件，不附易变生成时间。同一库/roster/snapshot 的 canonical JSON+LF 原字节一致。

| 预算 | 上限 |
|---|---|
| record canonical UTF-8 | 64 KiB |
| anchor 正文 | 64 KiB 严格 UTF-8 文本 |
| CLI 单个输入 | 1 MiB |
| roster 任务、各引用列表 | 各 64 |
| 一次导出相关记录及锚点 | 1024 |
| 完整导出含 LF | 8 MiB |

拒绝未知字段、重复 key、非有限数、浮点/bool 代替整数、过深嵌套、NUL、不合法 ID/UTF-8 和未知 schema。超预算整体失败，不输出截断 JSON。

成功 stdout 为完整 canonical JSON+LF；stderr 一条 pdc.observation-receipt.v0，仅含 action/status/output_sha256，不含正文。init stdout 仅含项目标识和绑定摘要。预期错误 exit 2、stdout 为空、stderr 安全 code；stdout/stderr 断连非零，已提交记录保留，不声明宿主送达。错误不输出任意异常、路径或堆栈。

错误码包括 invalid_record、record_too_large、invalid_anchor、anchor_too_large、invalid_id、invalid_read_only、missing_reference、record_conflict、anchor_conflict、binding_conflict、invalid_state_dir、state_in_project、store_missing、store_busy、store_corrupt、store_unavailable、unsupported_schema、trace_unavailable、invalid_snapshot、export_too_large、invalid_arguments、output_unavailable；补充 read_only、input_too_large、observation_unavailable。

C1 尚未实现 C2 配额/保留/清理、正式指标、Eval/Judge、Loop、自动重试和调度。不承诺对本机写权限攻击的抵抗、跨库原子性、网络盘或物理断电恢复。纯合成六任务 Fixture 验证材料和历史重现，不代表真实长期效果评估。

### C1 复审修订：覆盖声明的适用窗口

- `intervention_coverage_unknown` 针对选定 roster 的整个观察窗口。只有同任务、intervention 域的可见 complete 声明覆盖完整窗口，才具备消除该缺口的候选资格。无交集、仅覆盖子窗口或只接触端点的 complete 不够；不把多个子窗口拼成完整观察。
- 先处理当前快照内显式 `supersedes`，再检查窗口。被明确修订的原声明不参与当前诊断，但所有原记录和关系继续原样导出；后继改变窗口仍撤回原整项声明。链式修订可以恢复 complete；分叉不按时间或序号择优。
- 当前窗口内仍有未被修订的 partial/unknown 时保留缺口，即使同时存在 complete。不同域或不相交窗口的 partial/unknown 不影响本窗口。没有显式关系的较晚 complete 不覆盖相反声明。
- 缺口消除仅表示存在适用的 caller_declared complete 材料；不认证完整观察，不产生零纠正、成功率或语义裁决。旧快照仍只使用原 cutoff/high-water 内的材料，后来追加的修订不改变其原导出字节。
