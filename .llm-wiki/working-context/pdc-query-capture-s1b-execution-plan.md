# S1-B Query Capture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` and `test-driven-development` task-by-task. Existing manager-session owns dispatch and acceptance; no subagents or alternative execution workflow for this assignment.

**Goal:** 将查询选定的来源字节、冻结 EvidenceRef 和有限 ContextRun 关联，保留失败/重发边界，不接管 LLM 查询。

**Architecture:** 新增独立 Trace 存储与 capture 编排，复用 S0 `build_pack` 和 S1-A `EvidenceStore`。薄 CLI 与 Skill 是显式 opt-in 入口；关闭时不触发采集。Trace 不进入 S1-A 状态目录。

**Tech Stack:** Python 标准库、SQLite、unittest、Markdown Skill；维持 Python 3.11 兼容语法，本机实际版本与 CI 支持分开记录。

## Context Handoff / Global Constraints

- flow_id: `pdc-query-capture-s1b`；[已确认需求与 SB01–SB10](../requirements/pdc-query-capture-s1b.md)。
- user_intent: 已确认“默认关闭、单项目选定包采集、最小运行关联、不采完整会话”，由原正式 Worker 开发。
- 基线：`ae08a4936813bcee412834ad2764be2eb4275e0f`；不切换现有分支，不改 S0/S1-A 源码、schema 或旧测试断言。
- Manager 负责此实施拆分、范围及验收；Worker 负责实现与代码级 TDD 细化，不要求 Manager 预写产品实现。接口内部表示可在不改变下述行为的前提下确定，并记录实际签名。
- 不调用 Judge、不引入外部 Runtime/MCP/第三方依赖，不触发安装、push、发布、业务项目遥测或后台任务。
- evidence_state_dir 与 trace_dir 为显式外置目录，互不包含，也都与绑定项目根互不包含；无自动探测、创建或迁移。
- 不同 checkout/项目不能混用。Trace 初始化先用 EvidenceStore 只读打开核对已有绑定；业务根验证只在新捕获时要求存在。
- 保持 S1-A 严格 bool 只读模式；所有新 bool 同样拒绝非 bool。ID、类型、字节预算和输入大小在相关 IO 前检查。
- Run 成功只叫 pack_stored；没有终态则 incomplete。业务成功、宿主接收、模型采用、全查询覆盖与 RSI 收益不由此推出。
- 数据目录按当前项目绑定隔离，不提供抵抗有本机写权限者的安全认证。默认正文上限 64 KiB、来源 1 MiB、选择 64 项；新请求输入 1 MiB、回执/Run 元数据各 16 KiB、SQLite 锁等待 1 秒，无内部重试风暴。字节不是 Token。
- 新 ID 沿用现有 1–128 ASCII 标识规则；新增 metadata 字段采用严格 allowlist，不接受凭据/任意文本过程/原始堆栈。
- 不修改上一阶段 Manager 未提交的 S1-A 文档，不暂存/提交用户的 session-digest、internal-trial-guides、lifecycle-harness-vision 改动。

## 文件所有权

以下产品路径相对 `project-agent-copilot/project-develop-copilot/`，均由同一正式 Worker 负责：

| 文件 | 动作与职责 |
|---|---|
| `scripts/pdc_context/trace.py` | 新增：TraceError、有限 Run/Event 数据、纯校验与 TraceStore |
| `scripts/pdc_context/capture.py` | 新增：CaptureRequest/Result、捕获编排、幂等读取 |
| `scripts/pdc_query_capture_cli.py` | 新增：init/capture/read 薄入口，stdout 包与 stderr 回执隔离 |
| `scripts/tests/test_context_trace.py` | 新增：schema/目录/只读/状态/并发 |
| `scripts/tests/test_context_capture.py` | 新增：真实捕获/历史读取/失败窗口/重发 |
| `scripts/tests/test_context_capture_cli.py` | 新增：子进程与 stdout/stderr 合同 |
| `scripts/tests/test_context_query_contract.py` | 新增：关闭默认、Skill接入及证据边界 |
| `project-query/SKILL.md` | 仅增加 opt-in 步骤、引用与降级说明，保留原流程 |
| `references/context-observation.md` | 保留原 S0/S1-A 全部说明，追加 S1-B API、例子、限制 |

Worker 可更新本计划执行勾选、本需求开发/测试证据；根 index/log 由 Manager 本轮维护，交付阶段需协调后再写。测试所需脱敏 fixture 用临时目录或外部任务证据目录，不新建生产运行数据库。

## Task 1: 独立 Trace 存储和有限记录

**Files:** `scripts/pdc_context/trace.py`、`scripts/tests/test_context_trace.py`。

**Interfaces:**

- 使用 `EvidenceStore.open(evidence_state_dir, project_id=..., checkout_ref=...)` 及 `.binding` 核对现有项目绑定，不调用其私有方法。
- 产出 `TraceStore.create(trace_dir, *, evidence_state_dir, project_id, checkout_ref)`、`TraceStore.open(trace_dir, *, evidence_state_dir, project_id, checkout_ref, read_only=True)`；支持 with/close。
- 产出 `begin_run(request)->bool`（仅本次成功插入起点返回 True，已有同请求返回 False）、`get_run(run_id)`、`finish_run(run_id, *, evidence_ref=None, error_code=None)`。两个终态互斥；缺终态派生 incomplete；终态不可覆盖。
- `request` 为 Task 2 定义的规范请求映射；TraceStore 只使用经过本模块纯校验的结构与请求摘要，不开放任意 append-event 成功声明入口。

- [x] 写 RED：缺模块、非法 ID/bool/预算、未知 schema/字段、错误绑定/包含目录、只读新建与写入、空/损坏数据库；记录实际失败，不以无关环境错误代替。
- [x] 实现纯校验、独立 SQLite 初始化/只读打开、项目与 checkout 表、请求与两个事件。起点与唯一 run_id 在同一事务提交；事件 ID 从 run/seq 确定，seq 为 1 起点、2 终态。不得用墙钟排序多个 Run。
- [x] 同 run_id 不同请求摘要冲突；相同请求不插第二起点。事件和终态事务一致；用 SQLite 参数绑定、有限 timeout，未知状态/schema fail closed。
- [x] 运行 GREEN 与真实子进程并发检查：同请求只有一个 begin_run=True；冲突不覆盖；只读/损坏拒绝不变更磁盘；初始 S1-A create 在增加 Trace 后仍能正常幂等重开。

核心事务约束（Worker 实现并测试，非在文档中直接创建业务库）：

```sql
BEGIN IMMEDIATE;
-- Check existing run_id and its canonical request digest before insert.
-- Insert the run and seq=1 capture_started together, or return existing state.
COMMIT;
```

命令（产品根 cwd，PdcPython 是已核实的本机解释器）：

```powershell
& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_trace.py' -v
```

预期 RED 为针对性失败；GREEN exit 0。覆盖 SB03/04/05/07/08，结束时更新本节证据，不创建中间 Manager 审批等待。

## Task 2: 捕获、冻结、终态与历史重发

**Files:** `scripts/pdc_context/capture.py`、`scripts/tests/test_context_capture.py`。

**Interfaces:**

- 消费原 `build_pack(root, *, project_id, task_ref, selections, max_source_bytes=1048576, max_pack_bytes=65536)->bytes`、`EvidenceStore.put_context_pack(evidence_id, pack_bytes)->EvidenceRef`、`read_context_pack(ref)->bytes` 和 Task 1 API。
- 新 `capture_query(request, *, evidence_state_dir, trace_dir)->CaptureResult`；成功结果包含 pack_bytes、run_id、evidence_ref、replayed；异常为有稳定 code 的 TraceError 或捕获入口统一包装。
- 新 `read_capture(run_id, *, evidence_state_dir, trace_dir, project_id, checkout_ref)->CaptureResult` 仅只读历史，不要求来源存在。`replayed=True`，不追加事件。
- 请求必需字段：schema_version=`pdc.query-capture-request.v0`、run_id、project_id、checkout_ref、task_ref、project_root、selections；可选 task_attempt_ref/retry_of_run_id 默认 null，max_source_bytes/max_pack_bytes 默认上述值，versions 默认空映射（unknown）。只允许版本键 pdc/skill/model 的字符串声明，不保留自由文本。
- 请求摘要覆盖所有有效字段/默认值、绑定根、选择顺序及重复项；版本声明保持 caller_declared。Evidence ID 用 `capture:` 加 run_id 的 SHA-256，固定且不超过既有 ID 长度限制，不直接拼路径。

- [x] RED：真实源 → build_pack → store → trace → result 尚不存在；另写同 run 重发、异请求冲突、task_attempt_ref=null、两 run 同 task、源消失后读取、输入 origin 伪造用例。
- [x] 实现次序：无 IO 输入校验 → 只读绑定预检 → begin_run → 仅 begin 胜者调用 S0 → 原 bytes 入库 → 记录引用/终态 → 返回。新捕获预检验证来源根；已完成重发不得先解析现存来源或重新算摘要。
- [x] 已完成同请求重发必须核验 frozen EvidenceRef/正文完整性，再返回 replayed=True；已失败返回原失败；无终态返回 incomplete，不修补/夺取/重新执行。重试新 ID 可关联原 run，不能变成业务新任务。
- [x] 捕获预期异常记录安全 code；证据保存后、终态前的失败留下 incomplete，不补造终态；终态提交后进程异常的恢复依据持久化记录，不依据异常猜测未提交。未知异常不泄漏原始路径或内容。
- [x] GREEN + 故障注入：起点前、起点后、pack生成中、正文提交后、终态提交前/后；验证引用和正文损坏/缺失不会读当前源码或恢复成功。只保证有界本地故障语义，不声称跨 SQLite/文件原子提交或物理断电认证。

验收核心断言应在真实 fixture 上成立（expected 来自 S0，first/again 来自上述 API）：

```python
assert first.pack_bytes == expected
assert first.evidence_ref.content_sha256 == hashlib.sha256(expected).hexdigest()
assert again.pack_bytes == first.pack_bytes
assert again.replayed is True
assert first.evidence_ref.input_origin == "caller_supplied"
```

```powershell
& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_capture.py' -v
& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_trace.py' -v
```

覆盖 SB02–SB08；保留 RED/GREEN 原始命令、结果和失败窗口说明。

## Task 3: 薄 CLI、Skill 接入与交付验证

**Files:** `scripts/pdc_query_capture_cli.py`、两个剩余测试文件、`project-query/SKILL.md`、`references/context-observation.md`。

**Interfaces:**

- 新 CLI `init --evidence-state-dir ... --trace-dir ... --project-id ... --checkout-ref ...` 仅显式初始化 Trace，EvidenceStore 必须已存在；不隐式建证据库或业务 Wiki。
- `capture --evidence-state-dir ... --trace-dir ...` 从 stdin 读取有界严格 UTF-8 JSON 请求，调用 capture_query；`read` 加 project-id/checkout-ref/run-id，只读调用 read_capture。
- capture/read 成功：stdout 原包 bytes；stderr 一个 JSON 回执（schema_version、run_id、status=pack_stored、replayed、EvidenceRef、观察边界、host_received=unknown），exit 0。init 成功 stdout 空、stderr 初始化回执，不冒充捕获。
- 参数/输入/捕获/存储失败：stdout 空、stderr 安全 JSON code，exit 2；stdout/stderr 断连非零（建议 3），可能部分输出，持久化终态不反推送达。旧 CLI 不改变。

- [x] RED：真实子进程缺入口；超限/重复 key/非 UTF-8/伪造字段/错误参数、stdout 与 stderr 分离、BrokenPipe、缺库不创建、read 来源消失与字节一致断言。
- [x] 实现薄解析和输出，将业务逻辑留在 capture/trace；帮助文本明确目录写入与 body留存权限，无隐式状态目录。
- [x] 在查询 Workflow 选定证据后追加可选采集步骤。未开启时不运行、不依赖 Python；开启前单独确认外置状态和材料留存授权，失败继续原查询并说明观测缺口，不改 Flow Record/业务结果。
- [x] 增加 Skill 合同回归：原查询步骤、只读/跨项目边界保留；自然语言包与所捕获证据子集区分，不能声称模型采用。仅新增相关说明，不重写整个 Skill。
- [x] 运行 CLI/合同定向 GREEN，再组合 Context 回归；保留原测试断言与跳过说明，不因计数目标删改测试。

```powershell
& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_capture_cli.py' -v
& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_query_contract.py' -v
& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v
git diff --check
```

- [x] SB10：在当前正式 Worker 的 Codex 会话显式加载修改后的仓库 query Skill，用获准的纯合成单项目 fixture 真正查询并调用新 CLI；留下原生工具调用/返回、包/回执指纹、项目前后指纹及未知宿主证据。如果宿主记录无法合法取得，交付为 SB10 未验证，不自行开新会话或读私人日志。
- [x] 更新 observation 文档真实签名、两独立外置目录示例、错误/重放/未覆盖范围；运行仓库已有文本/文档 checker。Wiki 链接、UTF-8/无 BOM、无工作站绝对路径检查通过。
- [ ] 提交前检查 `git diff --cached --name-only`；只暂存本任务九个产品文件及本需求/计划，允许精确本地 commit，禁止 add -A/`.`、push、安装、发布或纳入 S1-A/其他用户改动。
- [ ] 交付逐项 SB01–SB10 状态、提交号、文件指纹、raw logs、真实环境与未验证事项。原 Worker 自己 submit，Manager 独立验收；未满足项不得标 passed。

## Self-review / 覆盖核对

- SB01/10：Task 3；SB02/06：Task 2/3；SB03/04/05/07/08：Task 1/2；SB09：Task 3 组合回归和受保护文件指纹。
- S0 字节合同与 S1-A EvidenceRef 未变；独立 Trace 目录避免旧 create 的 allowlist 冲突。
- 本计划定义所有新增跨模块接口与失败行为；实现细节由 Worker 按 TDD 补全，不扩大原需求。具体签名调整须在同计划同步，若影响公开兼容或验收则先报 Manager。
- 本地验证、真实 Skill 接入、提交、通知、Manager 接收、验收分别留证；统计指标与 RSI 效果未进入本任务。

## Worker 代码级细化（2026-10-04）

保持三个任务和九个产品文件范围。内部记录采用不可变 dataclass，规范请求保留为 canonical JSON；不创建另一个 Runtime 或修改既有 API。

### Task 1 细化

- `trace.validate_request(mapping)->dict`：严格 dict/allowlist；补全 null/default；校验所有 ID、版本声明、POSIX 相对来源、摘要、整数范围和预算。规范化 project_root 只做绝对路径词法处理，避免历史重放访问当前来源。请求输入至多 1 MiB，完整 Run 元数据至多 16 KiB；在 IO 前检查可容纳终态的元数据预算。
- `TraceEvent` 保存 run 内 seq、固定事件 ID、事件/记录时间与固定 producer；`ContextRun` 保存规范请求、摘要和不可变事件，派生 incomplete/pack_stored/capture_failed。只有 seq=1 起点和至多一个 seq=2 终态；不生成查询前序事件。
- TraceStore 仅使用公开 EvidenceStore.open/binding/read_context_pack 核对既有绑定和引用；数据库位于独立 trace_dir。显式 create 支持新/空/匹配目录，open 不创建/迁移；严格 bool、1 秒锁等待和事务回滚/连接关闭覆盖正常与失败路径。
- 先测试缺模块 RED；然后真实目录/SQLite 验证 begin 幂等、冲突、不完整、失败终态、非法字段、错误绑定/目录、只读、锁忙、坏 schema 与损坏记录。两个真实子进程竞争同 run，必须仅一个 begin=True。
- 最小断言：

```python
assert trace.begin_run(request) is True
assert trace.begin_run(request) is False
assert trace.get_run(request["run_id"]).status == "incomplete"
trace.finish_run(request["run_id"], error_code="source_changed")
assert trace.get_run(request["run_id"]).status == "capture_failed"
```

### Task 2 细化

- `CaptureRequest.from_mapping(mapping)` 复用纯校验，不接受包/origin/成功标志；`CaptureResult` 含 pack_bytes/run_id/evidence_ref/replayed 和 ContextRun。
- capture_query 先纯校验与只读绑定预检，再检查已有 run；完成重发只核对请求摘要和冻结正文，不解析当前根。新请求才核验现存根，开启起点后只有赢家调用 S0，再原样入 S1-A 和终态。
- 捕获/证据阶段预期错误尝试记录安全 capture_failed；证据已保存后的终态失败保留 incomplete。终态实际提交后的响应异常可通过同请求重放核对，不从异常猜测未提交。
- read_capture 仅默认只读打开两个存储，核验 terminal/ref/body；failed 返回原 code，incomplete 明确拒绝。均不改写当前来源，不自动恢复。
- 真实 S0 bytes 往返、Unicode/CRLF/重复项、源修改/消失、同 task 多 run、可空 attempt、显式 retry、假字段、每个失败窗口及跨进程竞争先 RED 再 GREEN。
- 最小断言：

```python
first = capture_query(request, evidence_state_dir=state, trace_dir=trace_dir)
again = capture_query(request, evidence_state_dir=state, trace_dir=trace_dir)
assert first.pack_bytes == expected_s0_bytes
assert again.pack_bytes == first.pack_bytes and again.replayed
assert first.evidence_ref.input_origin == "caller_supplied"
```

### Task 3 细化

- CLI init/capture/read 只解析/编排/输出。stdin 有界读取；拒绝重复 key、非 UTF-8/非有限 JSON；成功 stdout 原 bytes，stderr 唯一安全 JSON（至多 16 KiB）。init 无正文；预期失败 exit 2，管道断连非零，不改写持久化终态。
- 先真实子进程测试缺入口、参数/输入错误、重复 key、超限、缺库无创建、原 bytes/回执分离、源消失 read 与 stdout/stderr 断连，再实现。
- Skill 只追加选定证据后的 opt-in 步骤；默认未启用不执行工具、不依赖 Python。沿用授权边界：确认项目、checkout、两外置目录与材料留存；失败继续原查询并说明采集缺口。
- 合同回归核对原 Workflow/边界保留、不开关不写入、包子集与自然语言 Project Context Pack 区分。组合回归包含原 S0/S1-A，受保护文件与原文前缀核对。
- SB10 使用本次明确授权的纯合成 fixture，在当前 Worker 加载修改后 query Skill，实际执行检索、选定来源并调用 CLI；保存合法原生工具返回/包与回执摘要，不扫描私有会话日志。
- 最后执行两个既有 checker、Wiki 文本/链接、scoped diff、精确暂存和本地提交；本页只记录实际结果，原 Worker submit 后 Manager 独立验收。

## Worker 实际执行结果（2026-10-04）

- Task 1：worker-task1-red 为缺 Trace 模块的针对性失败；worker-task1-green 16 项通过。后续元数据时长边界 RED 捕获到 16398 > 16384，修复为预留完整时间范围的时长位数后，worker-metadata-boundary-green 17 项通过。
- Task 2：worker-task2-red 为缺 capture 模块的针对性失败。首次 GREEN 的唯一失败是 Windows 文本模式将并发计数夹具 LF 变为 CRLF；只修正该新夹具为 O_BINARY，worker-task2-green-fixed 15 项通过。历史 read 的非法 ID 访问存储问题以 worker-read-id-red 复现，新增 IO 前校验后由最终组合通过验证。
- Task 3：worker-task3-red 为缺新 CLI，保留其大包预算夹具错误并修正；合同 RED 明确缺 opt-in 段。CLI 回执 EvidenceRef 用 asdict 序列化后，worker-task3-cli-green-fixed 8 项通过；worker-task3-contract-green 3 项通过。
- 最终 worker-context-combined-final：Windows / Python 3.12.14，133 项，132 通过、1 项原 S0 符号链接跳过，exit 0。原测试断言和 skip 原因未变；Python 3.11 与 CI 未运行。
- SB10：同一正式 Worker 会话加载修改后的仓库 Skill，先查询索引和两张合成 Wiki 页，再显式初始化两个独立外置存储并调用新 CLI。原生 capture 命令 exit 0；返回 1347 字节，与 S0 和只读历史核验一致；项目来源前后相同。原生工具记录与返回、请求、stdout 原包、stderr 回执、Run 和指纹均在外置 controlled-query 证据目录保存。
- 程序 host_received/model_adoption 仍为 unknown，任务尝试归属 null，模型版本 unknown。原生工具返回可观察，不表示模型采用、全查询覆盖或 RSI 有效。
- 两既有 checker 通过；原 Skill 字节经移除新增段可完整恢复，observation 原 10007 字节前缀完整保留，20 个保护文件不变。根 index/log 与 S1-A/其他用户文件不在 Worker 提交范围。
- 最后交付和正式 submit 的实时状态写入外置 worker-delivery.json；本页不预先声称 Manager 接收、验收或关轮。SB01–SB10 本地证据映射见同 Flow 需求页及外部交付证据。

## Worker 局部返工 1执行证据（2026-10-04）

- 本段沿用原 task pdc-s1b-query-v0、原正式 Worker、原分支和权限；审查对象为 102e369，权威台账 rework v38。范围只包括并发测试与本 Flow 必要执行证据。
- 原样 Manager 探针 RED：worker-rework1-probe-red，exit 1、1 failure/0 errors，在已完成后第二子进程正确重放的调度中复现旧断言 2 != 1。
- 将旧 test_two_processes_only_one_executes_s0_then_history_replays 保留为显式完成后重放调度；新增 test_two_processes_inflight_loser_does_not_capture。两个真实子进程均先到 ready，父进程按状态握手放行，不依靠 200 ms 调度假设。
- 运行中路径：获胜者在真实 S0 内等待 release，已持久化唯一起点；后到者必须完成并返回 run_incomplete 后才释放获胜者。完成路径：先确认获胜子进程完成并持久化终态，再放行后到者，必须返回 pack_stored / replayed=True。
- 两路径严格校验一次实际捕获、原包完整 bytes、历史 bytes、引用、最终两条事件/顺序/唯一 ID、来源不变。所有其他 capture 测试的原 AST 保留；产品、Skill、Manager 探针和旧日志不改。
- worker-rework1-probe-green：原探针 exit 0，1 test passed；worker-rework1-capture-green：17 tests passed。当前环境 Windows / Python 3.12.14；不追加无相关风险的完整回归或 SB10。
- 准确提交号与原任务第二次 submit 以外置 worker-rework1-delivery.json/回执为准。Manager 独立复审、通知的直接用户许可与本地返工分别处理。

## Manager 本地验收收口（2026-10-04）

- `5eac623` 已独立复审通过：原样 Manager 探针 1/1、capture 17/17，31 个返工/保护文件指纹一致。并发测试 P2 已关闭，产品和 Skill 未因返工修改。
- 第二次提交 v39、接收 v40、验收 v41、关轮 v42；状态权威为[需求 Flow Record](../requirements/pdc-query-capture-s1b.md)，范围和原始证据入口见[交接](../handoff/pdc-query-capture-s1b-handoff.md)。
- 信任级别为 manager-reviewed-agent-local。原组合 133 项与 SB10 未重跑，不冒充返工后的全量结果；CI、Python 3.11、生产、模型采用和 RSI 效果未验证。S1-C 留在下一段设计，不随关轮启动。
