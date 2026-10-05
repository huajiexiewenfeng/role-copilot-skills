# PDC S1-A Evidence Store Implementation Plan

> For agentic workers: 使用现有正式 Worker 和 `executing-plans`、`test-driven-development`，按任务执行。Manager 保留调度与独立验收；不创建临时 helper 或替代 Manager。本计划给出接口、算法约束和验收用例，产品实现代码由 Worker 编写，不由 Manager 代写。

**Goal:** 将 S0 ContextPack 原始输出保存为项目绑定、可复核、可幂等重试的冻结证据。

**Architecture:** 三个小模块：records 定义记录，evidence 做纯字节校验，store 协调本地 SQLite 与独立正文文件。不开服务，不接模型，不读取历史宿主日志；绑定不是认证，存储不是查询执行证明。

**Tech Stack:** Python 3.11 兼容标准库，sqlite3 / pathlib / hashlib / json / tempfile / unittest；本机实际验证版本单列。

## Global Constraints

- flow_id: `pdc-context-evidence-s1a`；前置需求：[Change Brief](../requirements/pdc-context-evidence-s1a.md)。
- 已验收产品基线：`430c1465551fd7de7e7c9118a687affa4ee3c18f`；保持现有分支，不 reset、切分支、安装或 push。
- 所有产品路径相对 `project-agent-copilot/project-develop-copilot/`；shell 验证 cwd 设为该目录。
- 新增 3 个模块、3 个测试文件；仅给现有 context-observation.md 追加 S1-A 文档。S0 源/CLI/测试不修改。
- create 显式状态目录，目录与所有 checkout 根互不包含；只读 open 不自动创建、迁移或修复。
- SQLite 元数据与独立正文是两个存储面；先完整正文再提交引用，不能宣称跨二者原子事务。
- 单证据默认 65536 字节；支持 create 参数 `max_evidence_bytes`，范围 1..sys.maxsize-1；不是总配额。SQLite 锁等待最多 1 秒，无库内自动重试。
- 所有验证 fixture 在 TemporaryDirectory 中；正常 fixture 写入与清理由测试负责，不向项目中写运行数据库。
- 本段无新 CLI、TraceEvent、ContextRun、任务统计、GC、Judge、Loop、Skill 接入或真实业务试点。
- 本工作区有其他任务修改；不回滚、不暂存、不提交其改动。Manager 文件准备完后移交单一写者。
- 需要本地 commit 时，先核对暂存区不含他人文件，只显式暂存本任务文件；commit 不代表验收或发布。

## 文件与接口地图

| 文件 | 职责 |
|---|---|
| scripts/pdc_context/records.py | ProjectBinding、EvidenceRef、PackDescriptor、EvidenceError；固定版本与边界 |
| scripts/pdc_context/evidence.py | validate_context_pack；不读项目文件，不写状态 |
| scripts/pdc_context/store.py | EvidenceStore、绑定、SQLite 事务、正文发布/读取、稳定错误 |
| scripts/tests/test_context_records.py | 类型、引用和包验证边界 |
| scripts/tests/test_context_store.py | 创建/打开/绑定/锁/只读/SQLite 完整性 |
| scripts/tests/test_context_evidence.py | 原字节往返、幂等/并发、故障、历史读与来源边界 |
| references/context-observation.md | S0 保持不变；追加内部 S1-A API、显式写入与未实现范围 |

依赖：records 不依赖 store；evidence 可复用未修改的 pack.canonical_json 和已有常量；store 依赖 records/evidence。不得改写 pack.py 以迁就新模块，也不重复构建 ContextPack。

### 公共接口合同

以下是签名合同，不是空实现脚手架：

```text
pdc_context.evidence.validate_context_pack(
    emitted: bytes, *, max_bytes: int = 65536
) -> PackDescriptor

pdc_context.store.EvidenceStore.create(
    state_dir: Path, *, project_id: str, checkout_ref: str,
    project_root: Path, max_evidence_bytes: int = 65536
) -> EvidenceStore

EvidenceStore.open(
    state_dir: Path, *, project_id: str, checkout_ref: str,
    read_only: bool = True
) -> EvidenceStore

store.binding -> ProjectBinding
store.bind_checkout(checkout_ref: str, project_root: Path) -> ProjectBinding
store.put_context_pack(evidence_id: str, pack_bytes: bytes) -> EvidenceRef
store.read_context_pack(ref: EvidenceRef) -> bytes
store.close() -> None
```

create 返回可写句柄；open 默认只读。bind_checkout 只允许可写句柄，新增绑定不切换现有句柄的 checkout；使用 open 选择新绑定。close 幂等，支持 with 上下文。open 不访问当前源码根以保证 checkout 移走后仍可读历史证据。

记录字段与固定边界见需求“数据与接口”。ID 复用 S0 ASCII 1–128 字符语法，只作为数据库值。EvidenceRef 不携带可执行路径；正文位置由内部生成与校验。ref 与行记录必须逐字段匹配，项目/checkout 不匹配拒绝。

预期输入/存储故障返回 `EvidenceError.code`，建议固定为：invalid_id、invalid_budget、invalid_pack、pack_digest_mismatch、evidence_too_large、invalid_project_root、invalid_state_dir、state_in_project、binding_conflict、store_missing、store_read_only、store_busy、store_unavailable、store_corrupt、unsupported_schema、invalid_evidence_ref、evidence_conflict、evidence_missing、evidence_corrupt。没有匹配记录与正文缺失都可用 evidence_missing；正文存在但内容不匹配用 evidence_corrupt。不用裸 except Exception 掩盖编程错误。

## Task 1: 记录与纯包校验

**Files:** records.py、evidence.py、test_context_records.py。

**Consumes:** S0 build_pack 的真实 emitted bytes；不修改该接口。

**Produces:** 上述不可变记录与 validate_context_pack。

- [x] 先写有效 S0 包、空包、Unicode/CRLF、重复选择的测试；用真实 build_pack 生成输入，不手写成功包掩盖兼容问题。
- [x] 写无效 bytes/UTF-8、重复 JSON key、额外字段、bool 行号、错误 origin/schema、非规范序列化、错误 payload_sha256、非法 ID/范围与超限预算的失败测试。
- [x] 运行 `$PdcPython -B -m unittest discover -s scripts/tests -p test_context_records.py -v`，保存实际 RED 输出。$PdcPython 由 Worker 预检解释器后设置，具体本机路径在 Manager 任务书。
- [x] 实现严格类型/字段检查、规范字节比较及两个摘要计算；只检查输入可证明的形状/字节，不读取源文件验证 source_sha256，也不从 origin 字段推出真实查询执行。
- [x] 运行同一命令得到 GREEN；对所有公开错误断言 code，而不是只断言抛异常。

测试核心断言：

```python
descriptor = validate_context_pack(emitted)
self.assertEqual(descriptor.content_sha256, hashlib.sha256(emitted).hexdigest())
self.assertEqual(descriptor.content_bytes, len(emitted))
self.assertEqual(descriptor.payload_sha256, json.loads(emitted)["payload_sha256"])
with self.assertRaises(EvidenceError) as caught:
    validate_context_pack(emitted, max_bytes=True)
self.assertEqual(caught.exception.code, "invalid_budget")
```

内部实现不需要向普通用户暴露新的校验协议。Task 1 的 GREEN 不代表存储或 S1 完成。

## Task 2: 项目绑定与 SQLite/正文存储

**Files:** store.py、test_context_store.py；沿用 Task 1 的记录和校验。

**Consumes:** ProjectBinding / EvidenceRef / PackDescriptor 与 validate_context_pack。

**Produces:** EvidenceStore 全部公共方法。

- [x] 先写 create/open/close/with、同绑幂等、不同项目拒绝、checkout 路径冲突、显式新 checkout、默认只读、缺失/非法/不支持 schema 的测试。
- [x] 写状态/项目路径互相包含、非 PDC 非空目录、非法 ID、只读 put/bind、open 不创建文件、checkout 被移走仍可历史读取等负向测试。
- [x] 执行 `$PdcPython -B -m unittest discover -s scripts/tests -p test_context_store.py -v` 并保存 RED。
- [x] 实现受控目录与 schema 标记；最小持久对象为单项目配置、checkout 绑定和唯一 evidence_id 元数据。连接逐次启用外键、固定锁等待；新建与重开明确区分，不执行静默 schema 迁移。
- [x] 实现写入顺序：完整校验 -> 开启串行化写事务 -> 检查既有 ID/绑定 -> 发布完整正文且核验 -> 插入引用 -> commit -> 返回。既有同 ID 必须校验逻辑输入和已存正文后才幂等返回；异内容永不覆盖。
- [x] 实现 read：只读元数据 -> 校验 ref 与当前项目/checkout -> 有界读取内部正文 -> 核对长度与两个摘要 -> 返回原 bytes。不可读取调用方提供的路径。
- [x] 写 SQLite 锁忙、SQL 文件损坏、文件系统失败映射测试并执行 GREEN。锁忙后由调用者决定是否显式重试，库不自行循环。
- [x] 只保留必要的小型内部函数，不创建迁移器、通用 Registry、后台恢复服务或未来 Eval 表。

最小真实存储断言（每个测试自行创建 sibling source/state 临时目录，source 内有 rules.md）：

```python
with EvidenceStore.create(
    state_dir, project_id="trial-project", checkout_ref="checkout:one",
    project_root=source_root,
) as store:
    ref = store.put_context_pack("evidence:one", emitted)
    self.assertEqual(store.put_context_pack("evidence:one", emitted), ref)
with EvidenceStore.open(
    state_dir, project_id="trial-project", checkout_ref="checkout:one",
) as reopened:
    self.assertEqual(reopened.read_context_pack(ref), emitted)
    with self.assertRaises(EvidenceError) as caught:
        reopened.put_context_pack("evidence:two", emitted)
    self.assertEqual(caught.exception.code, "store_read_only")
```

## Task 3: 故障窗口、并发与交付

**Files:** test_context_evidence.py、store.py/evidence.py 的必要修正、context-observation.md。

**Consumes:** Task 1/2 的公开 API，不新增通用 Runtime 接口。

**Produces:** SA01–SA12 对应的原始验证证据、范围内变更和 S1-A 使用文档。

- [x] 添加原 S0 sample 的完整字节往返；使用 build_pack 真实输出，包括 final LF、多来源、重复条目、非 ASCII 文本。
- [x] 先写源文件修改/删除、正文缺失/损坏、跨项目/checkout/伪造引用、非规范包和同 ID 异内容拒绝测试，再修到 GREEN。
- [x] 覆盖发布正文前、完整正文已存在但 metadata commit 前、commit 返回前的异常窗口。允许残留不被引用的正文；断言无假成功、原记录可读、重开和同 ID 重试可判定。故障注入只模拟指定窗口，不声称已通过物理断电认证。
- [x] 用两个独立连接和真实子进程提交同 ID 同内容及异内容：同内容最多一个逻辑记录，已提交后的重试复用；异内容只能保留一个赢家，其余冲突。锁忙可明确返回 store_busy，待赢家完成后进行一次显式重试验证。只用 mock 不能算跨进程测试通过。
- [x] 验证 ref 固定为 input_origin=caller_supplied、observed_scope=stored_pack_bytes_only。即使输入 payload 自称 runtime_observed，仍不能输出真实查询/宿主采用证明。
- [x] 追加 S1-A 文档：接口、显式状态写入、默认只读、预算、错误、历史读、残留、支持环境和排除范围；保留 S0 原文语义。
- [x] 执行新模块测试及全部 S0 回归：`$PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v`。
- [x] 执行 `$PdcPython -B scripts/check_text_quality.py --root .`、`$PdcPython -B scripts/check_doc_integrity.py --root .`，以及仓库根下 scoped `git diff --check`。
- [x] 核对原 S0 五个只读代码/测试文件的指纹、无关 dirty 文件指纹、项目 fixture 前后树及暂存区；保留原有修改。文档是唯一获准变化的原 S0 文件。
- [x] 记录每条实际命令、解释器/平台、exit code、通过/失败/跳过、代码版本和 SA 映射；未运行的 Python 3.11/CI 必须标未验证。若有证据表明影响了其他模块，再扩大相关回归，不机械重跑所有历史检查。
- [x] 在明确暂存范围且无他人暂存时，可本地精确 commit 本任务产品和协作文档；不 push、merge、rebase、安装或发布。
- [x] 本 Flow 开发/测试证据与原始交付已保存；原 Worker 正式再 submit v26，Manager 经台账接收 v27、验收 v28、关轮 v29。原生通知未发送，许可不因验收自动补授；未继续 S1-B。

## 自查与验收映射

Task 1 覆盖 SA04/SA10；Task 2 覆盖 SA01/SA02/SA03/SA06/SA07/SA09；Task 3 补齐 SA05/SA08/SA11/SA12 及真实组合路径。无额外产品目录、重复状态控制面或未来未使用接口。

现有实现未变化时复用 S0 验收基线；本次仍须运行 S0 定向兼容回归，因为新模块与包序列化共享代码。测试通过只是 Worker 提交条件，Manager 必须独立检视实际 diff、关键失败窗口和验证材料。

## Flow Record

本计划只引用 [需求中的唯一 Flow Record](../requirements/pdc-context-evidence-s1a.md)，不维护第二份进度状态表。

## Worker 首轮执行快照（2026-10-04，提交前）

前三任务实现和验证完成；Context 87 项（86 通过、1 项原 S0 跳过），文本/文档检查 exit 0。S0 原文和只读文件、无关改动已核对；未执行 Python 3.11/CI。本文为本地 commit 和正式 submit/notice 前的执行快照，后续动作的实际版本及回执保存在本任务外部交付证据中；Manager acceptance/archive 未完成。

## Worker 返工 1 执行快照（2026-10-04，再提交前）

- [x] 接收原任务 P2，核对 rework v25、96fa34e 基线与文件指纹；原样 Manager 探针复现 6 组非法写入。
- [x] 两项新回归先 RED：覆盖 9 种非 bool 值、无 IO 和不可转换路径；保留原有断言并追加显式 True 对照。
- [x] open 入口只接受真实 bool，其他类型返回 invalid_read_only；store 25 项、原样 Manager 探针和 Context 89 项通过（88 通过、1 项原 S0 跳过）。
- [x] 完成返工文本/文档、指纹、原断言与精确范围检查；本次正式暂存前再次核对索引为空。
- [x] 精确本地 commit ae08a49，由原 Worker 再 submit v26；Manager 独立复审后验收 v28、关轮 v29。通知未发送，不重试旧拒绝记录。

首轮提交为 96fa34e / v23，已接收 v24 并被要求返工 v25；上面的首轮快照保留为历史，不代表当前验收状态。后续实际 commit、submit 与通知回执在本任务外部交付证据包，本文为再次提交前快照。

## Manager 收口（2026-10-04）

以上 Worker 快照保留历史。本次原样探针与两项新增回归由 Manager 独立执行通过；复核提交和日志后完成 S1-A 本地验收与归档。当前状态以[需求 Flow Record](../requirements/pdc-context-evidence-s1a.md)和[交接记录](../handoff/pdc-context-evidence-s1a-handoff.md)为准。未发布，未启动 S1-B/C。
