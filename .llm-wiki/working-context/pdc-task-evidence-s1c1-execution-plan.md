# S1-C1 Task Evidence Implementation Plan

> For agentic workers: 按 `executing-plans` 逐工作包实施，先失败测试再最小实现；既有 manager-session 是唯一分发/验收方。本计划不授权 Manager 编写产品代码或创建临时 Agent，也不改变原 Worker 的配置。

**Goal:** 在默认关闭、单项目范围内形成独立任务清单、可验证的 Run 关联及带来源的结果/干预记录，输出可复核明细供 S2 使用。

**Architecture:** 新增独立 ObservationStore，不修改 S0/S1-A/S1-B。使用一个外置 SQLite 保存追加记录和有界文本锚点；只在显式关联时读取已有 Trace。快照导出不重读业务源文件，不推断业务成功，不自动评估或清理。

**Tech Stack:** Python 标准库、SQLite、unittest；兼容项目 Python 3.11，已验证本机解释器 3.12.14。实际测试环境在交付中注明。

- flow_id: `pdc-task-evidence-s1c1`
- requirement: [C1 Change Brief](../requirements/pdc-task-evidence-s1c1.md)
- status: completed-local，最终代码 8709024 经 Manager 独立验收 v54、关轮 v55；见[交接](../handoff/pdc-task-evidence-s1c1-handoff.md)。范围仍限本地开发与验证，不代表 CI/安装/发布或 RSI 收益。
- 基线：`5eac6234173b36c5d35cf88845d89bd1aad28dce`，执行前重新核对实际 HEAD/分支/已有修改；不自行切换分支。

## Global Constraints

- C1 不修改原 pack/records/evidence/store/trace/capture、原两条 CLI、任何 Skill、CI、原测试；只有本计划列出的新文件和说明追加属于产品范围。
- 不实现 C2 保留/配额/清理、正式指标聚合、Judge、Loop、自动重试、任务调度、业务状态更新或全部历史导入。
- 不安装、push、发布，不联网取证，不扫描会话，不执行证据文本。真实集成只使用新建纯合成临时项目。
- 没有新 Knowledge Layer。任务结果、成熟与人工干预都是有来源声明，保存/校验字节不提升为身份认证或独立业务裁决。
- 普通查询没有新增必经步骤。未启用时不调用新 CLI，不写状态；观测失败不改变业务结果。
- 你并非独自在仓库工作：保留其他任务修改，不回滚、暂存、提交或格式化范围外文件。
- 主观语义判断留给 Agent/人，确定性程序只校验格式、引用、存储和时间/版本边界。已有公开函数可以复用，不为去重修改原模块或依赖其私有函数。

## 1. 精确文件所有权

路径相对 `project-agent-copilot/project-develop-copilot/`，不是安装副本。

| 文件 | 责任 |
|---|---|
| 新建 `scripts/pdc_context/observation.py` | 记录/锚点输入验证、固定版本/限额、ObservationError、安全错误码 |
| 新建 `scripts/pdc_context/observation_store.py` | 独立绑定、SQLite、幂等追加/只读读取、锚点、真实 Run 关联、快照 |
| 新建 `scripts/pdc_context/observation_export.py` | 固定快照的任务逐行明细和缺失诊断；无评分或成功率 |
| 新建 `scripts/pdc_observation_cli.py` | 显式 init/append/anchor/link/snapshot/export，薄参数解析与有界 I/O |
| 新建 `scripts/tests/test_context_observation.py` | 记录、真实数据库、并发、关联、快照及六任务夹具 |
| 新建 `scripts/tests/test_context_observation_cli.py` | 真实子进程、错误/管道断连、受控端到端 |
| 追加 `references/context-observation.md` | 默认关闭、CLI 使用、声明边界、快照与不支持范围 |

Worker 另可更新本 C1 需求及本计划中的实际执行证据；不代写父/C2 Flow 完成状态，不改根 index/log。需要额外源文件或旧接口改动时先说明依据，请 Manager 扩围，不自行重构。

## 2. 可执行合同

### 2.1 类型、限额与来源

- ID 沿用 S0 `ID_PATTERN`；摘要为小写 SHA-256。时间为 UTC 毫秒 ISO 字符串；event_time 可为 null，recorded_at 由存储生成。
- 新记录 schema 为 `pdc.observation-record.v0`，锚点为 `pdc.observation-anchor.v0`，快照为 `pdc.observation-snapshot.v0`，导出为 `pdc.observation-export.v0`；名称不表示已经存在接口。
- 固定首版限额：单记录 canonical UTF-8 64 KiB，单锚点正文 64 KiB，单 CLI 输入 1 MiB，每清单最多 64 个任务，每记录引用列表最多 64 项；完整导出最多 1024 条相关记录、8 MiB。超限显式拒绝，不截断或丢行。这是输入/输出边界，不是 C2 总存储配额。
- 严格拒绝重复 JSON key、非有限数、浮点冒充整数、bool 冒充整数、未知字段/类型/版本、无效 UTF-8、无界嵌套、NUL 路径和非法 ID。校验能在 I/O 前完成的部分必须先完成。
- 公共 source 精确形状为 `{kind, ref}`，kind 只接受 agent_reported/human_confirmed/host_observed，ref 为 1–512 字符的来源标识。三者均按 caller_declared 存储，不靠标签认证来源。runtime_observed 不允许由输入声明。
- 共同记录精确字段：schema_version、record_id、kind、event_time、source、supersedes、payload。supersedes 是旧记录 ID 或 null；引用必须存在且类型/所属实体一致，不能用新记录悄悄覆盖历史。

### 2.2 记录 payload

下列字段全部显式出现；可空字段写 null，数组可空除非另有限制。无任意扩展对象或额外字段。

| kind | payload 精确字段与约束 |
|---|---|
| task | task_ref、goal_version、goal_text（1–4096 字符）、task_family（ID）、applicability（applicable/not_applicable/unknown）、basis_anchor_ids、predecessor_task_ref（可空）；record_id=task_ref，目标不可覆盖，实质改目标新建任务 |
| roster | cohort_ref、revision（从 1 开始的整数）、previous_roster_id（可空）、rule_text（1–4096 字符）、window_start/window_end、registration（prospective/retrospective）、entries；entry 为 `{task_ref,inclusion,reason_anchor_ids}`，inclusion 为 included/cancelled/not_applicable/duplicate/scope_changed/unknown，任务不重复 |
| attempt | task_ref、goal_version、retry_of_attempt_ref（可空）、basis_anchor_ids；record_id 即 task_attempt_ref，重试须指向同任务/目标，工具不创建 Eval Attempt |
| outcome | task_ref、task_attempt_ref（可空）、goal_version、artifact_anchor_ids、assertion（success/failure/insufficient/conflict/unknown）、maturity（due/not_due/unknown）、basis_anchor_ids、resolves（旧 outcome ID 列表）；全部为声明，工具不输出 verified_success |
| intervention | task_ref、task_attempt_ref（可空）、category（project_correction/clarification/scope_change/approval_or_takeover/unclassified）、basis_anchor_ids；纠正原因只能由材料说明，不推断 PDC 因果 |
| coverage | task_ref、domain（capture/intervention/outcome）、window_start/window_end、completeness（complete/partial/unknown）、basis_anchor_ids；complete 需要非空依据引用，仍不是工具认证 |

时间窗口起点不得晚于终点。所有任务、尝试、锚点、前版引用必须在同一项目/checkout 内先存在。TaskDefinition 与 goal_version 的组合不可被后续观察改写；roster 旧版完整保留，新版记录纳入/排除变化依据。程序不根据 event_time 自动判断是否事前登记，registration 保持调用方声明，存储时间可供复核。

task 的 supersedes 必须为 null，实质改目标使用新 task_ref 和 predecessor_task_ref。roster 首版 revision=1 且 previous_roster_id=null；后版必须引用同 cohort 的上一版并递增 1，禁止同 cohort/revision 重复或分叉；修订、排除和取消的依据随新记录保留，不能回写旧版。

run_association 不经通用 append 写入，只能由下述 link_run 捕获已有 Trace 后生成。请求字段：record_id、run_id、roster_id、association（exclusive/shared/unknown）、task_refs、task_attempt_ref（可空）、source、event_time、supersedes。

- exclusive：恰好一个任务，必须匹配 Run 中的 task_ref；Run 已声明 attempt 时必须完全匹配，同一个尝试不可归给另一任务。
- shared：至少两个不同的清单任务、attempt 为 null；不把共享 Run 的成功复制到各任务。若 Run 声明的主任务属于该清单，必须保留在 task_refs 中。
- unknown：task_refs 为空、attempt 为 null，仍须引用一个真实存在的 Run；不猜测归属。
- 原 Run attempt 为 null 时，exclusive 可追加有来源的人工/Agent 归属；同时保留原 null 与 annotation_origin，不提升为运行时身份。

### 2.3 锚点正文

`put_anchor(anchor_id, metadata, body)` 的 metadata 精确字段：kind（goal/artifact/test_output/human_feedback/host_event/other）、source、locator（1–512 字符不透明定位符）、declared_sha256（可空）。body 为 bytes 或 None；首版只接收严格 UTF-8 文本片段，不捕获二进制产物。

有正文时校验预算/可选声明摘要，原 bytes 存入 BLOB 并由程序计算摘要和长度；无正文时保留 external_reference/unknown，不伪造摘要。input_origin 固定 caller_supplied，observed_scope 为 stored_text_bytes_only 或 reference_only。测试输出、人工确认等语义来源仍需复核；不会因存入 BLOB 获得 runtime_observed 行为证明。

CLI anchor 只接收 stdin JSON `{anchor_id,metadata,body_text}`，body_text 可为 null，按 UTF-8 编码调用 put_anchor；不自动读取 locator 指向的文件或 URL。调用者负责在现有授权内提供片段。正文与元数据在一次 SQLite 事务保存，C1 不预建独立文件正文池。

### 2.4 存储与公开 API

以下签名是 Worker 实现合同，不是在 Manager 任务执行的代码：

```python
class ObservationError(ValueError):
    code: str

def validate_record(value: dict) -> dict:
    """Validate exact schema/limits and return a canonical deep copy, without IO."""

class ObservationStore:
    @classmethod
    def create(cls, observation_dir, *, project_id, checkout_ref, project_root,
               evidence_state_dir, trace_dir): ...
    @classmethod
    def open(cls, observation_dir, *, project_id, checkout_ref, read_only=True): ...
    def append_record(self, value: dict) -> dict: ...
    def put_anchor(self, anchor_id: str, metadata: dict, body: bytes | None) -> dict: ...
    def read_anchor(self, anchor_id: str) -> tuple[dict, bytes | None]: ...
    def link_run(self, request: dict) -> dict: ...
    def get_record(self, record_id: str) -> dict: ...
    def snapshot(self, *, data_cutoff: str | None = None) -> dict: ...
    def read_snapshot_records(self, snapshot: dict) -> tuple[dict, ...]: ...
    def close(self) -> None: ...
    # 同时支持 with；退出关闭连接，不吞掉业务异常。

def export_roster(store: ObservationStore, *, roster_id: str, snapshot: dict) -> bytes:
    """Return canonical JSON plus one LF, with no semantic verdict or score."""
```

创建只写 observation_dir，绑定项目 ID、checkout、真实业务根及另外两个外置状态位置；四者互不包含。Evidence/Trace 路径允许尚未创建，创建清单不要求已有 Run；link 时再只读验证真实绑定。create 仅接受空目录或完全匹配的既有本库，拒绝杂项。open 默认只读，仅真实 bool 能指定模式，缺库不创建；历史读取不要求业务根当前仍存在。

状态仅包含 observation.sqlite3 及 SQLite 自身临时事务文件，application_id 使用 0x50444333、user_version=1；未知版本/结构拒绝，不迁移。内部至少分 config、records、anchors：records 和 anchors 均采用单调提交序号的统一追加序列，保证快照可以同时约束二者；内容/输入摘要、时间、项目绑定可复核。具体 SQL 列实现由 Worker 负责，但不能减少下述事务合同。

- append/link/anchor 的 ID 在本库统一不重复；同 ID 同输入返回第一次的原记录/序号/recorded_at，不追加；异输入返回 record_conflict 或 anchor_conflict。
- 先校验类型/预算再访问数据库；事务中校验引用和 ID 唯一性。写事务使用 BEGIN IMMEDIATE，锁等待至多 1 秒，不内置重试；异常 rollback，不留下半条记录或独立正文。
- link_run 使用绑定的 TraceStore.open(read_only=True) 和 get_run，核对项目/checkout/root/归属，存储当时 Run 的 canonical 快照及其摘要。缺 Trace/Run 不造新库、不伪造关联；同 ID 重发先读取既有记录，不依赖如今 Trace 是否仍可用。新观察用新 ID，可引用旧关联；incomplete 后来结束不覆盖旧快照。
- 只允许 get_run 捕获的程序字段进入运行快照；不能让 append 接受伪造的 request_sha256、TraceEvent、capture origin 或终态。
- 普通读取不访问 Trace 或业务源，不以当前内容修补历史。API 不返回可变的内部缓存对象；caller 修改返回值不改变存储。
- SQLite 结构、绑定、序号和摘要损坏要拒绝；不承诺抵抗具有本机写权限的人篡改、网络盘或物理断电。

稳定错误码至少包含 invalid_record、record_too_large、invalid_anchor、anchor_too_large、invalid_id、invalid_read_only、missing_reference、record_conflict、anchor_conflict、binding_conflict、invalid_state_dir、state_in_project、store_missing、store_busy、store_corrupt、store_unavailable、unsupported_schema、trace_unavailable、invalid_snapshot、export_too_large、invalid_arguments、output_unavailable。外层 CLI 不输出原始异常堆栈或任意路径；库不要用 blanket catch 掩盖编程错误。

### 2.5 快照与明细导出

snapshot 在一次读事务内取得 store_id（初始化生成并持久化）、project/checkout、data_cutoff 和 high_water_seq；字段计算 canonical 摘要。data_cutoff 默认当时 UTC，指定值必须合法且不在调用时的未来。调用方复制快照不是权限认证。

导出同时约束 `seq <= high_water_seq` 与 `recorded_at <= data_cutoff`，不按 event_time 纳入。旧快照即使遇到时钟回拨后的新增记录仍不变；新增引用的依赖在选定快照不可见时拒绝该导出，不偷偷引用未来记录。

输出固定清单/规则、任务逐行明细、去重后的独立 Run 引用及原关联声明、结果/干预/coverage 原记录、锚点元数据与缺口原因。没有记录输出 unknown，不制造 0 次纠正；不按最后一条 outcome 自动裁决。取消/不适用/未成熟仍可见。shared/unknown 在单列集合保留，不复制为多个成功。

锚点正文不放入明细 JSON；可用性仅描述快照时已保存的正文/外部引用，不声称现在仍可读。当前 read_anchor 的损坏/缺失单独报错，不能改变旧报告 JSON。导出不再次打开 Trace、不读当前源文件、不附生成时刻等易变字段；同一快照/清单原字节一致。超限先失败再输出，stdout 不留下半个 JSON。

## 3. Task 1：记录、锚点与独立存储

### Worker 代码级细化（2026-10-04，实施前）

- record 返回 envelope 精确字段：`schema_version=pdc.observation-envelope.v0, project_id, checkout_ref, seq, recorded_at, input_sha256, content_sha256, source_origin=caller_declared, record`。record 是验证后的原输入；摘要分别约束输入及 record canonical bytes，返回值为重新解码的副本。
- anchor 返回字段：`schema_version=pdc.observation-anchor.v0, anchor_id, project_id, checkout_ref, seq, recorded_at, input_sha256, content_sha256, metadata, input_origin=caller_supplied, source_origin=caller_declared, observed_scope, availability, body_sha256, body_bytes`。有正文 availability=stored_text，scope=stored_text_bytes_only；无正文 external_reference/reference_only，计算摘要和字节数为 null。content_sha256 约束除自身/seq/recorded_at/input_sha256 外的 anchor 元数据；正文另验其摘要。
- SQLite 使用 config 加统一 entries 序列、records 和 anchors。entries 保存唯一 ID、类型、输入 canonical JSON、两个摘要、提交时刻；锚点 BLOB 与 entries 同事务。统一序列是连续正整数，读时检查 schema/config/序列及元数据摘要，read_anchor 再验 BLOB；导出只取已保存的元数据，不用当前 BLOB 重新判断历史可用性。
- snapshot 精确字段：`schema_version=pdc.observation-snapshot.v0, store_id, project_id, checkout_ref, data_cutoff, high_water_seq, snapshot_sha256`；摘要不含自身。创建时拒绝未来 cutoff；读取旧 snapshot 不拿当前时钟再裁决。读事务内使用序号与提交时刻两个条件筛选 records/anchors。
- link 的生成 record payload：`run_id, roster_id, association, task_refs, task_attempt_ref, annotation_origin=caller_declared, run_snapshot, run_snapshot_sha256, body_availability`。run_snapshot 只能来自公开 get_run/as_dict；body_availability 在关联时通过公开 EvidenceStore 读取确认，为 available/unavailable/not_stored，单独保存，不改变原 Run 状态；后续导出不再读取旧库。
- export 精确字段：`schema_version=pdc.observation-export.v0, snapshot, roster, tasks, runs, associations, shared_associations, unknown_associations, anchors`。tasks 每行含 task、inclusion、reason_anchor_ids、attempts、exclusive_associations、outcomes、interventions、coverage、gaps；这些集合保存原 envelope。runs 以 run_id/快照摘要去重，保留各时刻原快照。gaps 仅表示缺失 outcome/intervention coverage、未存正文、自报缺少 artifact 等可见材料情况，没有评分/裁决。store 的内部 _snapshot_view 供新 exporter 取同一可见窗口的 records 与 anchor metadata，不扩大旧公开接口。
- 单元测试先验证无 IO 的严格输入，再实库幂等、引用、只读、正文、rollback、两个真实子进程和锁忙；Task 2 增加真实 capture、迟到/回拨、不可见依赖、六任务、矛盾 outcome 与 resolves；Task 3 用真实 CLI bytes 与断连检查及端到端三库指纹。原失败输出保存到本次 s1c1 外置证据目录。

Files: observation.py、observation_store.py、test_context_observation.py。

- [x] 先写以下最小失败测试，并逐项扩展到严格输入、统一序号、只读及路径边界。首次运行应因为新模块不存在而失败；保留原始 RED。

```python
import copy
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc_context.observation import ObservationError, validate_record
from pdc_context.observation_store import ObservationStore

def task_record():
    return {"schema_version": "pdc.observation-record.v0", "record_id": "task:t1",
            "kind": "task", "event_time": None,
            "source": {"kind": "agent_reported", "ref": "fixture:t1"},
            "supersedes": None,
            "payload": {"task_ref": "task:t1", "goal_version": "goal:v1",
                        "goal_text": "CRUD follows MyBatis", "task_family": "crud",
                        "applicability": "applicable", "basis_anchor_ids": [],
                        "predecessor_task_ref": None}}

class ObservationContractTest(unittest.TestCase):
    def test_input_copy_and_untrusted_observation_fields(self):
        original = task_record()
        validated = validate_record(original)
        original["payload"]["goal_text"] = "changed"
        self.assertEqual(validated["payload"]["goal_text"], "CRUD follows MyBatis")
        forged = task_record()
        forged["recorded_at"] = "2026-10-04T00:00:00.000Z"
        with self.assertRaises(ObservationError):
            validate_record(forged)

    def test_roster_store_needs_no_trace_and_retries_are_immutable(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            root = base / "project"
            root.mkdir()
            with ObservationStore.create(base / "obs", project_id="project:p",
                    checkout_ref="checkout:c", project_root=root,
                    evidence_state_dir=base / "evidence", trace_dir=base / "trace") as store:
                first = store.append_record(task_record())
                self.assertEqual(first, store.append_record(task_record()))
                changed = copy.deepcopy(task_record())
                changed["payload"]["goal_text"] = "different goal"
                with self.assertRaises(ObservationError) as caught:
                    store.append_record(changed)
                self.assertEqual(caught.exception.code, "record_conflict")
            self.assertFalse((base / "trace").exists())
            self.assertFalse((base / "evidence").exists())
            self.assertEqual(list(root.iterdir()), [])
```

- [x] 实现本计划 2.1–2.4 的局部合同；以 task、roster、attempt 和锚点的真实事务为最小可交付切面，再覆盖 outcome/intervention/coverage 引用。不提供语义评分或抽象插件体系。
- [x] 测试 ID/布尔/超限/重复 key、所有 payload 类型、引用和目标冲突、锚点原 bytes/摘要、缺正文、同 ID 重试、rollback、两进程唯一追加和锁忙。并发使用有界握手，不靠固定 sleep 推断先后。
- [x] 在产品根执行 `& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_observation.py' -v`；预期全部实际用例通过，记录数量，不预写固定通过数。
- [x] 精确暂存本 Task 文件，提交 `feat(pdc): add task observation records and local store`；再次核对暂存范围，无其他用户修改。

## 4. Task 2：真实 Run 关联与固定快照

Files: observation_store.py、新 observation_export.py、test_context_observation.py。

- [x] 先写 RED：通用 append 伪造 run_association 被拒绝；真实 S1-B Run 独占关联匹配，错项目/尝试拒绝；shared/unknown 不冒充独占。保留原有测试断言。
- [x] 使用现有公开 EvidenceStore.create、TraceStore.create、capture_query 构造真实合成 Run，不通过手填 as_dict 冒充采集。首次 link 返回保存的程序快照；随后 source 删除、Trace 缺失时原 ID 重发仍读旧记录，新 ID 必须实际核验。
- [x] 新增快照时间/序号 RED。下面测试在同一 store 中先追加 task:t1、取得快照，再追加有更早 event_time 的 task:t2；即使测试将写入时钟回拨，新 seq 仍不能进入旧快照。

```python
before = store.snapshot()
first_view = store.read_snapshot_records(before)
later = task_record()
later["record_id"] = later["payload"]["task_ref"] = "task:t2"
later["event_time"] = "2020-01-01T00:00:00.000Z"
store.append_record(later)
self.assertEqual(store.read_snapshot_records(before), first_view)
self.assertGreater(store.snapshot()["high_water_seq"], before["high_water_seq"])
```

- [x] 实现 2.4 的 link 和 2.5 的快照/导出；将新 outcome 与旧 outcome 同时返回，不按 latest 判成功；resolves 只记录声明关系而非独立评审。
- [x] 按[六任务 Fixture](pdc-observation-foundation-s1c-acceptance-plan.md)构造清单及有来源预置标注，断言 6 个任务全部存在、T1 单计、T2 未采集仍存在、T3 的自报成功不转换成 verified_success、T4/T5/T6 分类保留；输出没有任何 RSI/召回/成功率字段。
- [x] 覆盖锚点/依赖超出快照、无效 high_water_seq、错 store_id、导出超限、历史源变化、迟到记录、回拨、当前证据损坏不会悄悄替换旧版本。重复运行同快照输出 SHA-256 相同。
- [x] 运行上述同一 unittest 命令，检查 Task 1 与新增负向全部通过后，精确提交 `feat(pdc): link trace runs and export frozen task evidence`。

## 5. Task 3：薄 CLI、说明与端到端交付

Files: 新 pdc_observation_cli.py、test_context_observation_cli.py；追加 context-observation.md。

- [x] 先写真实 subprocess RED：init/append/anchor/link/snapshot/export 子命令尚不存在。无子命令、未知参数、输入太大、重复 key、非 UTF-8 及缺库都不得产生状态。
- [x] CLI 所有子命令接受 --observation-dir、--project-id、--checkout-ref；init 另要求 --project-root、--evidence-state-dir、--trace-dir。append/anchor/link/export 从 stdin 接收单个 JSON；snapshot 可用 --data-cutoff；其余不接受任意 JSON 批处理。
- [x] export 的输入精确为 `{roster_id,snapshot}`；append/link/anchor 按前述合同。成功 stdout 是完整 canonical JSON 加 LF；stderr 一条有界 `pdc.observation-receipt.v0`，只含 action/status 与安全 ID/摘要，不能混入正文。init 成功输出绑定摘要，不输出业务正文。
- [x] 预期输入/存储错误 exit 2、stdout 为空、安全 JSON；stdout/stderr 断连非零，不回滚已提交记录、不声称送达。可复用既有 CLI 的边界思路，但不导入其私有函数或改变其行为。
- [x] CLI 入口守护 `if __name__ == '__main__'`；模块导入、--help 和不开启观测不创建任何目录。库异常与安全诊断分层，禁止输出任意异常文本。
- [x] 使用 sys.executable 而不是系统 python 别名启动子进程；真实 stdin/stdout/stderr bytes 比较，不能只 mock main。
- [x] 执行 `& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_observation_cli.py' -v`；逐项覆盖正式入口及管道断连。
- [x] 在纯合成临时项目执行清单登记→真实 S1-B capture→link→结果/干预→snapshot/export；关闭路径没有新状态，开启路径项目树不变。保存原命令、返回 bytes/摘要及三类库的前后指纹，不运行真实业务或 Judge。
- [x] 追加说明，明确 caller_supplied 锚点、声明/观测分离、默认关闭、使用示例、快照口径及 C2/Eval/Loop 未实现。原说明前缀完整保留。
- [x] 执行相关组合 `& $PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v`、`& $PdcPython -B scripts/check_text_quality.py`、`& $PdcPython -B scripts/check_doc_integrity.py` 和 scoped `git diff --check`；出现不相关基线故障保留日志并向 Manager 报告，不擅自修范围外。
- [x] 精确提交 `feat(pdc): expose opt-in task observation CLI`；保存实际计数/skip/环境及 C1-01–C1-10 映射，正式 submit 后等待 Manager 验收。不因提交就修改父 Flow 为 done。

## 6. 任务书与验收交接

- `$PdcPython` 在外置任务书中记录已经确认的解释器绝对路径；执行前核对版本。以上命令的 cwd 必须为产品根，不能在仓库根直接假定 scripts 存在。
- Manager 独立检查至少包括：任务总体不由 Trace 反推、原 ID 幂等/冲突、伪造运行字段拒绝、原样快照在迟到/回拨后不变、明确的 outcome 自报不等于成功、管道断连不冒充送达。
- 原始交付必须含源码提交、7 个产品文件及两张 C1 Wiki 的精确清单、实际测试/集成日志、保护文件指纹、未满足项。测试与实现一起改动时说明断言是否削弱。
- 对应验收：Task 1 覆盖 C1-01/02/03/05/06/07/08，Task 2 覆盖 C1-03/04/05/06/09，Task 3 覆盖 C1-01/07/08/10 并完成整链路。
- 仅计划自检或文档检查不满足任何产品验收项。Owner 于 2026-10-04 明确批准本段实现；原 Manager 可按既有团队准入正式派发，Worker 收到获准交接后实施。C2、Eval、Loop、安装和发布仍未获准。

## Worker Task 1 evidence (2026-10-04)

- Initial missing-module RED: worker-task1-red, exit 1. Unknown structure RED: worker-task1-structure-red, 16 tests, one failing assertion. Final GREEN: worker-task1-green, 16/16 passed, Windows Python 3.12.14.
- Real two-process handshake, unified IDs/sequence, lock timeout, mid-transaction rollback, declared sources, strict JSON, root isolation, metadata/body corruption, no Trace requirement verified. Logs: `C:/Users/admin/Documents/New project 2/artifacts/pdc-team-01a06518/s1c1/`.
- Only Task 1 product files and the two owned C1 Wiki pages enter this local commit. Manager acceptance pending.

## Worker Task 2 evidence (2026-10-04)

- RED worker-task2-red: 25 tests, 9 new missing-method/module errors. Canonical Run comparison correction: tuple/list serialization normalized by comparing full canonical bytes plus SHA; no field/semantic assertion removed.
- Added actual 8 MiB and 1024-item budget rejection, shared-primary-task, missing Run, empty-frame cases. Material roster revision needs retained anchor basis: worker-task2-roster-red fails as expected.
- Final worker-task2-final-green: 28/28 pass. Full real capture, immutable replay after Trace removal, binding/attempt conflict, original-null attribution, incomplete/complete versions, stored-body availability, cutoff/high-water, rollback, anchor damage, opposing/resolves and six-task material verified.
- Source changes and current body damage do not alter previous report bytes. No semantic verdict/rate produced. Local commit and independent Manager acceptance are separate.

## Worker Task 3 and delivery evidence (2026-10-04)

- CLI RED worker-cli-red: entry file absent, 9 tests with expected failures/subcase errors. CLI GREEN worker-cli-green: 9/9 pass with real stdin/stdout/stderr bytes and both broken pipes.
- Full worker-context-all: 172 total, 171 pass, one original S0 symlink skip. Module counts: observation 29, CLI 9; old Context 134. Windows Python 3.12.14 executed; Python 3.11 syntax only, CI/3.11 execution unverified.
- End-to-end contains ordinary query with observation disabled, then independent roster/anchor, real S1-B CLI capture, link, outcome/intervention/coverage, snapshot and repeated export. Raw bytes/base64 commands plus source and three-store fingerprints are retained in stdout and worker-e2e.json. Evidence/Trace/source unchanged by observation; replay/export leave all three libraries unchanged.
- Final review found four SQLite TEXT columns could be BLOB-corrupted and leak AttributeError. Added one regression with four actual corruption subcases, recorded RED then GREEN; local correction is confined to the owned observation_store and test file within C1. No original Task 1 assertion removed.
- Snapshot clock now selected inside the same read transaction; relevant five existing snapshot/CLI tests passed afterward (worker-final-snapshot-check). Binding test strengthened for root, project, valid foreign-checkout Run and Observation checkout. The public Trace API rejects foreign-checkout reads as trace_corrupt, safely exposed as trace_unavailable; original attempt/refusal checks remain. worker-final-binding-green passed after replacing an initially corrupted-FK fixture with valid public API creation.
- Text/doc checks exit 0; scoped diff and Python 3.11 syntax checks pass. Original documentation prefix 17559 bytes and all 50 protected fingerprints preserved. Exactly seven product and two C1 Wiki files belong to the combined three local commits.
- Current direct human S1-C1 reporting grant verified in Worker reply 01a1067b-0ab8-7800-807e-98cf2ef9e93c; original S0 denial retained. Formal submit/notice receipts follow in the external evidence directory; Manager acceptance remains pending.

## Worker rework-1 evidence（2026-10-04）

- 同一 `pdc-s1c1-task-evidence-v0` 定向返修，承接 Manager review-1/rework-1；没有重新派发、新需求或业务 TaskAttempt。Manager 已交还该任务 observe/submit 的写权限，返修提交使用实时 state.version。
- 根因：旧导出把任意 complete 当作当前清单的完整干预观察，未核对窗口或显式 supersedes。修复限定在既有 gap 诊断；全部原 coverage 记录继续导出，来源仍 caller_declared。
- C1-06 定向回归 11 项 RED 9 失败/2 通过，GREEN 11/11；包含无交集和子窗口、完整窗口控制、显式 partial/unknown 修订、完整修订链、未关联相反声明、分叉、跨域/无交集 partial 控制以及更改窗口撤回原声明。Manager 原样探针 RED 2 失败/2 通过，GREEN 4/4。
- C1-09 覆盖旧 snapshot 的两次逐字节重放，时钟回拨后追加修订仍受 high-water 约束；新 snapshot 保留完整声明历史。受影响 Observation/CLI 49/49 通过，含原 29 项、新 11 项和原 CLI 9 项。
- 原组合 172 项证据及所有原始日志继续保留；本次限定运行相关用例和文档检查。运行环境 Windows Python 3.12.14；Python 3.11 仅作语法检查，CI/3.11 执行未验证。
- 文档仅追加本次窗口和修订政策；旧全文保持原字节。C1 两页在 Manager 已有内容后追加返修事实，不改父 Flow、index/log 或验收结论。具体保护摘要和提交凭据保存于 `C:/Users/admin/Documents/New project 2/artifacts/pdc-team-01a06518/s1c1/worker-rework1-integrity.json`、`worker-rework1-commit.json`。
- 第二次提交后由原 Manager 独立复审。当前 S1-C1 回报授权仍有效；通过既有 submission-notice 回传实际提交号、测试与本地证据路径。
