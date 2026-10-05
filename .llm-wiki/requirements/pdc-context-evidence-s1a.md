# Change Brief: pdc-context-evidence-s1a

## Summary

- flow_id: `pdc-context-evidence-s1a`
- title: S1-A 项目绑定与冻结证据底座
- status: completed
- owner: 既有 manager-session Manager；正式 Worker 实现，Manager 独立验收。
- 本次授权：项目 Owner 在 S1 三段设计后回复“继续”，推进 S1-A 任务书、实现与验证；S1-B/S1-C 不随本次启动。
- 目的：让已生成的 ContextPack 可以被可靠保存、按版本读取和复核，为后续 Trace/Eval 提供输入；不把“已保存”当作“已查询、已接收或已采用”。

## Sources

- 当前实现基线：`430c1465551fd7de7e7c9118a687affa4ee3c18f`，S0 已经 Manager 独立验收。
- [S0 捕获接口](../../project-agent-copilot/project-develop-copilot/references/context-observation.md)。
- [当前包实现](../../project-agent-copilot/project-develop-copilot/scripts/pdc_context/pack.py)。
- [V3 架构基线](../../project-agent-copilot/project-develop-copilot/references/2026-08-01-project-develop-copilot-llm-first-deterministic-guardrails-v3.zh.md)。
- 已确认的 Trace/Eval 路线与 S1 三段讨论由 Manager 原任务保存；本文承接 S1-A 的具体范围，不恢复旧 Lifecycle Runtime / State Guard 计划。

## Scope

产品路径以下均相对 `project-agent-copilot/project-develop-copilot/`。

- active：新增 `scripts/pdc_context/records.py`、`store.py`、`evidence.py`；新增 `scripts/tests/test_context_records.py`、`test_context_store.py`、`test_context_evidence.py`；仅追加更新 `references/context-observation.md` 的 S1-A 文档。
- 协作文档：本需求、关联执行计划、Wiki 根索引与日志由 Manager 建立；Worker 可记录本 Flow 的开发和测试证据，不能自行批准或归档。
- reference-only：S0 的 `pack.py`、`__init__.py`、CLI 和两个测试文件；现有 checker、blackbox 与 CI。
- excluded：新 CLI、ContextRun/TraceEvent、任务清单、结果/干预统计、query/finish/develop/fix Skill 接入、Judge/Eval/Loop、策略加载、自动清理/保留/项目总配额、默认状态目录探测、外部 Runtime、全局安装、发布、push、PR、真实业务项目写入和长期任务。
- 原有 session-digest 计划、internal-trial-guides 与 lifecycle-harness-vision 改动不属于本 Flow。

## 设计契约

### 项目与工作副本

1. 显式给定 `state_dir`，只操作受控本地文件系统。创建时绑定一个 `project_id`；不同 checkout 使用 `checkout_ref` 与规范化的项目根路径。绑定由调用方明确选择，不从标题、目录名或 Git remote 推断业务身份。
2. 一个状态目录只属于一个项目；同一个 checkout_ref 不能静默改绑到另一个路径。新增 checkout 必须显式调用绑定 API，已有相同绑定幂等返回。
3. 状态目录与每个被绑定项目根必须互不包含；不向源码树、安装目录或 Wiki 写运行数据。ID 不直接拼接为文件路径；SQL 使用参数绑定。
4. 创建只允许新目录、空目录或已匹配的合法本存储；拒绝覆盖已有非本存储文件、冲突绑定或不支持的 schema。open 不创建、不迁移、不修复；默认只读。
5. 只读打开历史证据不要求当前源码文件甚至原 checkout 路径仍存在；读取只依据既存绑定、记录和冻结正文，不重新读取业务源码。
6. 这是应用级绑定和完整性检查，不是认证系统，也不是对抗性并发目录替换的安全沙箱。

### 数据与接口

- `records.py` 定义不可变 `ProjectBinding`、`EvidenceRef`、`PackDescriptor` 及带稳定 `code` 的 `EvidenceError`。
- `ProjectBinding`：project_id、checkout_ref、规范化 project_root。
- `EvidenceRef`：schema_version=`pdc.evidence-ref.v0`、project_id、checkout_ref、evidence_id、kind=`context_pack`、task_ref、content_sha256、content_bytes、payload_sha256，以及下面固定的存储观察边界。
- `PackDescriptor`：project_id、task_ref、content_sha256、content_bytes、payload_sha256。
- `EvidenceRef` 的 `storage_origin=runtime_observed`、`input_origin=caller_supplied`、`observed_scope=stored_pack_bytes_only` 由存储代码固定赋值。包内原有 origin 字段仅作为输入保留，不提升为本次真实查询或宿主接收证据。
- `task_ref` 保留 S0 的调用方引用语义，不在本段实现业务任务身份认证或尝试调度。
- 公共接口和测试入口以[执行计划](../working-context/pdc-context-evidence-s1a-execution-plan.md)为准；不修改 S0 函数、schema 或 CLI。

### 内容验证与持久化

1. 只接收 bytes 格式的 S0 完整输出：严格 UTF-8、唯一 JSON key、精确 schema/字段/类型、有效 ID/摘要/范围、既有 origin 常量、最多 64 个条目，以及规范序列化与最终一个 LF。输入中重复项及顺序不变。
2. 校验 payload 摘要，同时记录覆盖整个输出字节（含 LF）的 content_sha256。验证不访问来源文件，不证明来源语义、完整源码摘要真实性或调用过程。
3. 单条正文默认上限 64 KiB，create 时可显式指定正整数字节上限（拒绝 bool、零、负数及大于等于 sys.maxsize 的值），存入配置；open 沿用既有配置。不是总目录配额，也不是 Token 预算。
4. SQLite 保存元数据与绑定；正文独立保存在受控状态目录。evidence_id 在项目内唯一。同 ID、同 checkout、同正文及同逻辑元数据返回同一引用；同 ID 内容或绑定不同返回 evidence_conflict，不覆盖旧记录。
5. 校验和发布正文后，再提交引用元数据；未完成或损坏的正文不能成为成功返回的可读证据。应用事务串行化同项目元数据写入。
6. 文件与 SQLite 不是一个跨存储原子事务。中途失败允许残留未被引用的正文/临时文件；不自动删除来伪装零残留，不写出虚假的已完成记录。同 ID 重试可核验并复用完整正文，不能覆盖或信任损坏正文。
7. SQLite 锁等待上限 1 秒，不在库内无限重试。明确区分 store_busy、store_unavailable、store_corrupt、unsupported_schema、store_read_only；无副作用的确定性输入错误优先拒绝。
8. read 必须核对绑定、完整引用与元数据、正文存在性、长度及摘要；证据缺失返回 evidence_missing，正文损坏返回 evidence_corrupt。不得回退到当前源文件或静默重建。
9. 本段不承诺抵抗有本机写权限者篡改、不认证网络盘与断电持久性、不实现正文删除、自动 GC、retain/pin 或总配额；这些留待后继切片验证。

## Acceptance

| ID | 可观察行为 | 最少证据 |
|---|---|---|
| SA01 | 创建/重开稳定绑定；同绑幂等，项目/checkout 冲突拒绝 | 两个项目、两个 checkout、冲突和并发创建测试 |
| SA02 | 状态与业务树分离；只读 open 不创建文件、不执行写入 | 项目树指纹；缺失存储、只读句柄及非 PDC 目录测试 |
| SA03 | S0 实际输出按原字节往返，包括 LF、混合换行、Unicode、顺序与重复条目 | build_pack -> put -> 关闭 -> reopen -> read 的真实文件/SQLite 测试 |
| SA04 | 无效包、重复 key、错误摘要、非规范字节、非法 ID/范围/类型和预算拒绝 | 负向单测；原证据与项目树保持不变 |
| SA05 | 同 evidence_id 同请求幂等，异请求冲突 | 串行、两个独立连接、实际子进程并发及重试结果 |
| SA06 | 源文件修改或删除后仍返回历史正文 | 修改/删除源文件后 reopen/read |
| SA07 | 缺失/损坏正文或错误引用不读新源码、不覆盖旧证据 | 故障注入、篡改/删除副本、跨项目与跨 checkout 测试 |
| SA08 | 发布正文前/后、元数据提交前的故障不产生假成功 | 各窗口故障注入及重启/重试；残留明确记录 |
| SA09 | 锁忙、数据库不可用/损坏、未知 schema 返回稳定错误 | SQLite 锁与损坏 fixture、超时上限检查 |
| SA10 | 输入 origin 不会升级为真实查询/宿主证据 | 伪造自报包仍仅标 caller_supplied / stored_pack_bytes_only |
| SA11 | 原 S0 包与 CLI 合同保持兼容 | 原 33 项定向回归，跳过项单列；原文件指纹核对 |
| SA12 | 内容保留、总配额、查询接入与 RSI 均不冒充完成 | 文档与实际文件范围复核；明确支持环境 |

## Plan

- active_plan: [pdc-context-evidence-s1a-execution-plan](../working-context/pdc-context-evidence-s1a-execution-plan.md)
- status: confirmed
- direction：复用 S0 实际接口，按 3 个开发/验证步骤完成同一 S1-A 交付；既有正式 Worker 执行，Manager 独立验收。
- 用户已同意推进本段；任务书细化不授权跨越 excluded scope。

## Routing

- primary_stage: project-finish
- secondary_bridge: writing-plans；正式 Worker 使用 executing-plans 和 test-driven-development。
- orchestration: manager-session；不建立第二个 Dispatch。
- next_gate: S1-A 已验收归档；S1-B 仅为后续候选，确认任务书后再派发。

## Flow Record

| Step | Status | Evidence | Updated |
|---|---|---|---|
| source | done | S0 已验收版本与本页 Sources | 2026-10-04 |
| design | done | 用户确认的 S1 分段与本页设计契约 | 2026-10-04 |
| plan | done | 同 flow_id 的执行计划 | 2026-10-04 |
| development | done | 本地提交 ae08a4936813bcee412834ad2764be2eb4275e0f；原 Worker 再提交 v26，Manager 接收 v27、验收 v28 | 2026-10-04 |
| testing | done | manager-reviewed-agent-local：复核 Context 89 项（88 通过、1 原 S0 跳过）；Manager 原样探针及两项新增回归独立通过，20 文件/3 审查证据指纹一致；3.11/CI 未验证 | 2026-10-04 |
| archive | done | Manager 验收 v28、关轮 v29；[S1-A 交接](../handoff/pdc-context-evidence-s1a-handoff.md)，仅本地切片完成 | 2026-10-04 |

## Worker 首轮执行快照（提交前）

- Task 1：先保存缺少 records 模块的 RED，再运行 11 项纯校验/记录测试得到 GREEN。
- Task 2：先保存缺少 store 模块的 RED。首轮 GREEN 失败包含产品连接释放遗漏和测试夹具连接未关闭；新增真实连接回归重现后修复，22 项通过。补充绑定 API 非法 ID 用例后，本次组合回归包含 23 项 store 测试。
- Task 3：真实子进程并发、冻结历史和故障注入已执行。首轮 18 项暴露正文目录的错误分类及 BLOB 引用元数据被隐式接受，修复后通过；补充多来源历史读取与两个真实项目存储隔离，本次组合回归包含 20 项 evidence 测试。
- 组合命令：以产品根为 cwd，`$PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v`，exit 0；87 项中 86 通过、1 项原 S0 符号链接跳过。新三组共 54 项通过，原 S0 为 32 通过、1 跳过。
- 原始 stdout/stderr 与 RED/GREEN 命令记录保存在本任务的外部交付证据目录，逐条 SA01–SA12 映射由交付 JSON 保存；本页不复制工作站路径。
- 文本质量与文档完整性 checker 均 exit 0；四份 Wiki 文档的 UTF-8/无 BOM、尾随空白、链接与工作站路径检查通过。五个 S0 只读文件、四个无关文件指纹一致，S0 说明原文 4486 字节完整保留；Context 模块/测试通过 Python 3.11 语法解析，但未运行 3.11。
- 以上为首轮提交前快照；首轮已正式 submit v23、接收 v24，并被要求 P2 返工 v25。当前事实见下面返工证据，最终验收和通知以权威台账/回执为准。

## Worker 返工 1 执行证据

- 首轮正式提交 v23 已由 Manager 接收为 v24；独立审查在 `96fa34e` 发现 P2：非 bool 的 read_only 被按真假值解释，6 种 falsy 值可意外写入；原任务进入 rework v25，尚未验收。
- 局部修复：`EvidenceStore.open` 只接受真实 bool；其他类型在路径转换、文件和数据库访问前返回 `invalid_read_only`。省略/True 保持只读，实际 False 保留可写能力，不改变 schema 或 S0。
- 新增两项回归，各覆盖 None、0、0.0、空字符串、空 list/dict、1、1.0、"false"；检查无状态路径/数据库访问、项目和状态树不变，以及无法转换的路径先被模式类型拒绝。原只读用例追加显式 True 对照，原断言保留。
- RED：25 项 store 测试记录 18 个失败子案例；原样 Manager 探针 exit 1，复现 6 组意外写入。GREEN：25 项 store 全通过；原样探针 exit 0，3 组有效模式对照及 6 组非法模式均符合预期。
- 组合回归命令沿用产品根 cwd：`$PdcPython -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v`，exit 0；89 项中 88 通过、1 项原 S0 符号链接跳过。原 87 项断言全部保留。
- 原始审查/探针未修改，RED/GREEN 分别另存本任务外部证据目录。实际环境 Windows / Python 3.12.14；3.11 执行/CI 未验证。
- 文本质量和文档完整性 checker 均 exit 0；7 文件范围、13 个范围外文件指纹、原 Manager 探针及 S0 原文 4486 字节均核对通过。原 23 个 store 测试的完整语句 AST 保留，只有新增断言和两项回归；3.11 语法通过，执行/CI 未验证。
- 这是返工实现/测试快照，本次再次 submit 和 Manager 独立复审待完成；回报权限仍须单独核对，旧 S0 拒绝记录保留。

## Manager 复审与验收

- 原任务 `pdc-s1a-evidence-v0` 第二次正式提交已接收；P2 只读模式问题在 `ae08a49` 关闭，Manager 独立验收 v28，轮次 `pdc-s1a-evidence-20261004` 在 v29 关闭。
- 原样探针 exit 0：省略/True 拒写，False 正常写入；6 组非法模式均返回 invalid_read_only 且存储不变。两项新增 unittest 独立执行 2/2 通过，覆盖 18 个无 IO 子案例。
- 原始组合日志、退出码与 14 份日志指纹已复核；当前 20 个文件及 3 份原审查材料一致。代码测试以本地提交为锚，首轮和返工快照保留历史，不代表当前待审状态。
- 权限与交付仍分开：Worker 通知未发送，Manager 经已授权台账收件并验收；这不表示通知许可被授予。没有重试旧 S0 被拒通知。
- 实现说明、验证来源、原始证据定位和未实现范围见[交接记录](../handoff/pdc-context-evidence-s1a-handoff.md)。未 push、安装或发布，S1-B/S1-C 未启动。

## 验证边界

既有 CI 使用 Python 3.11 / Linux 与 Windows；当前可用本机解释器为 Python 3.12.14。保持 3.11 兼容语法与标准库，不以 3.12 通过冒充 CI/3.11 认证。本段运行存储只在临时测试目录或明确批准的开发证据目录中创建，不开真实业务长期采集。

## Open Questions

本段无阻塞实现的用户选择。实现若发现必须修改 S0、扩大权限、增加依赖或超出文件范围，先提交具体差异给 Manager；一般内部实现细节由 Worker 判断。
