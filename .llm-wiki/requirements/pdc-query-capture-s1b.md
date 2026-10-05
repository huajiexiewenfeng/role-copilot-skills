# Change Brief: pdc-query-capture-s1b

## Summary

- flow_id: `pdc-query-capture-s1b`
- title: S1-B 查询选定上下文的采集与运行关联
- status: done（manager-reviewed-agent-local，仅本地 S1-B）
- owner: 既有 manager-session Manager 负责设计、分发和独立验收；正式 Worker 负责获准后的实现。
- predecessor: [S1-A](pdc-context-evidence-s1a.md)，已本地验收并关轮，不重开该任务。
- 用户在本草案及“让原开发-PDC Worker 进入 S1-B 开发”的明确问题后回复“可以”（2026-10-04），批准本段实现。Manager 细化计划并执行正式入队/派发；真实业务长期采集仍不在授权范围。
- 目标：把一次实际调用产生的选定 ContextPack 与冻结证据、任务引用、采集结果关联，供后续 Eval 读取；不是构建完整 Agent Runtime，也不证明 RSI 已有效。

## Sources

- 源码基线：`ae08a4936813bcee412834ad2764be2eb4275e0f`。
- [V3 架构规则](../../project-agent-copilot/project-develop-copilot/references/2026-08-01-project-develop-copilot-llm-first-deterministic-guardrails-v3.zh.md)：LLM 保留选择和语义判断，小工具只执行明确的机械操作。
- [project-query](../../project-agent-copilot/project-develop-copilot/project-query/SKILL.md)：现有流程先恢复 Wiki、按需查源码，再返回回答和 Project Context Pack；没有统一查询运行器。
- [S0/S1-A 接口与边界](../../project-agent-copilot/project-develop-copilot/references/context-observation.md)、[S1-A 交接](../handoff/pdc-context-evidence-s1a-handoff.md)。
- Manager 原任务保存的《PDC 项目上下文 Trace / Eval 设计》（2026-09-07），本次核对第 3.2、5、6、9 节。其目标是知识准确与上下文召回改善；任务分母、运行事实、Judge 意见及业务结果不能混同。本文只细化查询采集子集，不替代总体设计。

## 方案选择

| 方式 | 能得到什么 | 判断 |
|---|---|---|
| 只由 Agent 填写 Trace JSON | 自报过程，不能证明采集调用真实执行 | 不作为正式采集链路 |
| 在现有 Skill 增加显式、轻量的捕获并保存步骤 | 程序观察到的选定字节、证据引用与采集边界 | 本段建议 |
| 拦截所有宿主事件或引入通用 Agent Runtime | 更广观测面，同时增加宿主依赖与流程改造 | 超出本段，暂不采用 |

保留自然语言 Project Context Pack。S0 的字节包是其中有来源锚点的选定证据子集，不自动等同于整个回答、所有读过的材料或模型上下文。

## Scope

- active：本文、同 Flow 执行计划、Wiki 根索引和日志；PDC 内部查询采集编排、有限 ContextRun/TraceEvent、薄 CLI、`project-query` 可选调用约定、对应定向测试与说明。
- reference-only：已验收的 S0 捕获与 S1-A 存储接口；原测试与已有 blackbox。新步骤组合现有公开接口，不提升 EvidenceRef 的来源强度。
- excluded：自动修改知识、其他生命周期 Skill 接入、Judge/Eval Runner、Loop、Metrics Runtime、业务任务调度、全会话扫描、宿主事件拦截、跨项目合包、后台服务、安装/发布/push、真实业务长期试点。
- 保留策略、自动 GC、总配额、独立试点任务清单与完整统计报告仍是后继工作，不因本段预留字段而宣称完成。
- 普通查询和跨项目查询仍可按现有流程运行；本段仅为明确授权的单项目根捕获建立正式证据，不为未捕获的远端材料伪造覆盖。

## 建议契约

### 1. 开关与查询采集点

1. 默认关闭；未开启时不导入或调用采集入口，不创建状态目录、不产生遥测文件，不改变原查询路由。
2. 开启须显式声明观测写入授权、项目与 checkout 绑定、业务根、外置状态目录及字节预算。状态写入权限不由“允许读取项目”推导；也不暗中自动初始化存储。
3. 接入点位于查询已选定证据之后、返回所选字节包之时。Agent 继续决定检索、范围、选择原因和最终回答；工具按精确行范围与完整来源摘要捕获。
4. 本段 ContextRun 的 `operation=query_pack_capture`、`observed_scope=selected_source_capture_and_storage`。起点是采集调用，不补造之前的 query_started，不拿采集时长当整个查询时长。
5. 未经过本步骤的调用是未观测，不记为成功、失败或零次读取。Skill 指令本身不能保证所有自然语言查询必经采集。
6. 无法提供可靠来源锚点、权限或版本时不扩大扫描范围，不事后以新版本替换旧引用；正常查询可继续，但明确该部分未捕获。

### 2. 一条真实的字节链路

建议顺序：校验输入与绑定 → 持久化采集起点 → 直接调用 `build_pack` → 原 bytes 交给 `put_context_pack` → 保存终态及 EvidenceRef → 返回同一包。

- 新采集入口只接受选择清单，不接受调用者粘贴的包、成功标志或 runtime_observed 声明作为捕获证明。
- 原 S1-A API 仍允许存储合法的外来包，但只能保持 `caller_supplied / stored_pack_bytes_only`。新 ContextRun 关联记录才描述本次编排实际执行的范围；不改写原 EvidenceRef。
- 建议新增独立薄入口，保留旧 `pdc_context_cli.py` 的参数、stdout、stderr 和退出码行为。新入口成功时 stdout 为 S0 原包 bytes，stderr 为有界结构化采集回执；诊断不混入包正文。
- 回执至少包含 run_id、状态、EvidenceRef、包的完整字节摘要和观察边界。机器消费者直接读取，不要求手工复制 answer 或 judge 文件。
- 持久化终态叫 `pack_stored`，不叫 `query_success` 或 `model_received`。stdout 断连时返回非零；已保存的终态不能证明输出送达，宿主接收与模型采用默认 unknown。
- 对拥有本机写权限的人不提供防伪认证；“runtime_observed”是可信本地执行前提下的生产者边界，不是数字签名证明。

### 3. 最小记录与任务关联

| 信息 | 建议最小字段 | 来源与限制 |
|---|---|---|
| 采集身份 | schema_version、run_id、project_id、checkout_ref、operation | run_id 由调用者生成并跨同请求重发复用；程序验证绑定，不认证业务身份 |
| 任务关系 | task_ref、可空 task_attempt_ref、可空 retry_of_run_id | 调用方声明；不知道尝试归属就 null，不按标题猜测、不自行创建业务任务 |
| 输入条件 | 选择清单摘要、范围、来源/包字节预算、可得的 PDC/Skill/模型版本及来源 | 版本未知就 unknown；声明的模型版本不冒充宿主实测版本 |
| 执行事件 | event_id、run_id、run 内 seq、事件时间、记录时间、producer、类型 | 程序写起点与一个终态；不生成未经观察的搜索或读取事件 |
| 结果 | pack_stored 或 capture_failed、EvidenceRef 或安全错误码 | 仅是采集结果；无终态派生为 incomplete，不是业务失败 |

- 一次业务任务尝试允许多个 ContextRun；一次 Eval Attempt 不能替代 task_attempt_ref。两者身份不复用。
- 选择原因若保留，独立标记 agent_reported，不写入程序观测字段；首版不要求自由文本过程说明。
- schema 严格版本化，元数据有大小上限，不保存凭据、完整会话、思维链或任意异常堆栈。正文沿用 S0 的授权材料边界；本段不提供自动脱敏能力。
- 只有完整的来源/包记录可进入相应包级评估；语义覆盖、适用规范和选择是否正确由后续 Eval 判断。

### 4. 存储、重发与失败

- Trace 元数据使用独立外置 `trace_dir/trace.sqlite3`，与 S1-A 的 `evidence_state_dir` 互不包含，两个目录也都与业务根互不包含。不要把 Trace 文件放入 S1-A 状态目录：当前 `EvidenceStore.create` 会拒绝额外文件，破坏原有幂等重开行为。此为源码核对后的兼容性细化，不迁移或改写 S1-A 的数据库/schema。显式初始化与普通只读打开分离，缺失、未知 schema、项目/checkout 冲突拒绝。
- 必须校验 Trace 与 EvidenceStore 的项目及 checkout 一致，不能只相信输入字符串。历史只读复核不重读源文件；新捕获必须验证当前业务根与既有绑定一致。
- 起点记录请求摘要；相同 run_id、不同请求报冲突，原记录保持不变。事件 ID 固定，run 内 seq 由事务分配；不靠墙钟构造跨进程全序。
- 相同已完成请求重发，核验历史引用与正文后返回冻结包，不读取当前源码、不新增一次采集事件；回执标记历史重放。独立实验运行必须换 run_id，不能把幂等重放当重新执行。
- 已失败请求重发保持原失败。已开始但缺终态返回 incomplete，不自动夺取、重跑或修补；需要新采集时显式换 run_id，可关联 retry_of_run_id，同一目标可保持 task_ref/task_attempt_ref。
- 两个进程同时提交同一请求最多一个执行捕获，另一方返回既有结果或明确的未完成状态；不得通过重试生成两个相互矛盾的终态。
- Trace、证据元数据与正文不是一个原子事务。写包后、写终态前失败可能留下证据或正文，而 Run 为 incomplete；不反向推断完成、不静默清理。
- 若连起点都无法写入，只向调用方返回安全错误，不能承诺这类失败已被 Trace 记录。已有起点后失败尽力记录 capture_failed；记录终态也失败则保留 incomplete。
- 锁等待有界，不内置无限重试；不把异常描述或业务原文泄漏到 stderr。
- 任一采集错误不改写业务任务结果、不触发改知识或 Flow Record 失败。查询可使用原有可读证据继续回答；正式采集回执失败，不能伪造成功 Trace 兜底。

## 与 Metrics / RSI 的关系

本段补齐的是测量所需的关联和输入，不交付效果分数。

| 后续要回答的问题 | S1-B 提供 | 仍需补齐 |
|---|---|---|
| 项目知识是否更准确 | 本次选中证据与不可变版本 | 知识快照/变更、必要事实标注、知识 Eval |
| 必要上下文是否召回得更好 | 实际选定包、预算、任务/尝试关联 | 必要集合 R、可用集合 A、Profile/Judge 与前后可比运行 |
| MyBatis 等规范是否正确落实 | 可核对规范是否进入选定包 | 代码产物版本、适用性及验收证据；选中规范不等于实现遵循 |
| 采集覆盖了多少任务 | 已记录的 Run 与归属声明 | 独立任务清单/宿主计数；仅有 Trace 无法得到全部任务分母 |

捕获成功数、写入成功率和运行次数是机制诊断，不是知识准确率、召回率或 RSI 增益。来源选择无效、未启用、未留起点等缺口不能从存储内记录反推为零。

后续沿用已讨论的 `pdc.knowledge.evidence_fidelity`、`pdc.knowledge.available_coverage`、`pdc.context.required_coverage` 和 `pdc.context.available_recall` 口径；本段不凭空填基线或提升比例。

## Acceptance

以下是已确认的实现验收要求，不是当前已通过的结果。

| ID | 可观察要求 | 验证方式 |
|---|---|---|
| SB01 | 默认关闭保持原查询行为，无遥测写入 | Skill 合同检查及关闭路径测试；项目/状态树前后对比 |
| SB02 | 显式开启后，实际来源 → S0 bytes → EvidenceRef → ContextRun → 返回 bytes 一致 | 真实文件、SQLite、薄 CLI 子进程端到端；Unicode/换行/重复项保留 |
| SB03 | 自报或外来包不能升级成新入口的捕获证据 | 非法输入、伪造 origin 与原 S1-A API 对照 |
| SB04 | 项目/checkout/目录边界保持，业务项目和安装树不写入 | 错绑、跨根、缺存储、只读打开和前后指纹测试 |
| SB05 | 同请求幂等、异请求冲突；同 run 并发不重复执行 | 独立连接/子进程，完成/失败/未完成三种重发，当前源文件改变后仍读历史 |
| SB06 | 部分失败不造成虚假完成或业务失败 | 起点前、捕获中、保存后、终态前故障注入；锁忙、缺失/损坏正文、stdout 断连 |
| SB07 | 多 Run 不产生多业务任务；未知归属不猜测 | 同 task/attempt 多 run、空 attempt、显式重试、历史重放 fixtures |
| SB08 | 观测边界与返回回执可机器核对 | 未观测前序查询、宿主接收 unknown、采集时长限定及有界错误输出断言 |
| SB09 | 原 S0/S1-A 接口、schema 和断言保留 | 受影响定向回归及原文件/测试差异审查；跳过与支持环境单列 |
| SB10 | Skill 接入的实测与程序测试分开 | 获准后用脱敏单项目 fixture 做一次 Codex 查询；保留实际工具调用/返回证据，未实测则明确仅程序链路验证 |

SB10 不授权安装、生产试点或扫描对话；需在可加载仓库 Skill 的受控会话完成。若该会话或执行证据不可用，应报告缺口，不以读过 Skill 代替真实接入验收。

## Plan

- active_plan: [S1-B 执行计划](../working-context/pdc-query-capture-s1b-execution-plan.md)
- status: confirmed
- 本范围已获准实现；派发与实际开工以 Manager 权威台账及原生任务证据为准，不由本页 ready 推断。
- 建议实现落点为新增内部采集/Trace 模块与薄 CLI、查询 Skill 的可选步骤及对应测试；不在本草案承诺具体函数签名。
- S0/S1-A 兼容性、只读模式严格 bool 校验和来源强度不能退让。若实施需要改变已验收公开 API 或迁移存储，先反馈设计差异。

## Routing

- primary_stage: project-finish
- current_gate: finish-sync
- orchestration: manager-session；复用原团队和正式 Worker，不创建临时 Agent。
- next_gate: S1-C 范围与设计确认；本轮不派发后续开发。

## Flow Record

| Step | Status | Evidence | Updated |
|---|---|---|---|
| source | done | 当前源码 ae08a49、S1-A 交接及 Sources | 2026-10-04 |
| design | done | Owner 对 SB01–SB10 范围及原 Worker 实现回复“可以”；外置目录布局按源码兼容性细化 | 2026-10-04 |
| plan | done | 同 Flow 执行计划与 Manager 派发任务书；没有扩大验收范围 | 2026-10-04 |
| development | done | 实现 102e369、测试返工 5eac623；Manager 接收 v40、独立本地验收 v41 | 2026-10-04 |
| testing | done | manager-reviewed-agent-local：Manager 原样探针 1/1、capture 17/17；复核首轮 133 项（132 通过、1 原 S0 skip）及 SB10 原生证据；非 CI/3.11 认证 | 2026-10-04 |
| archive | done | 关轮 v42；[S1-B 交接](../handoff/pdc-query-capture-s1b-handoff.md)，仅已验证本地范围 | 2026-10-04 |

## Open Questions

本段无剩余阻断发现；SB10 受控查询原生命令与包摘要已经独立核对。通知权限与开发授权单独处理，验收不补授通知许可。下列 Worker 记录保留当时状态，当前状态以 Flow Record 与 Manager 复审为准。

## Worker 实现与测试证据（2026-10-04）

- 已在基线 ae08a49 上完成计划限定的九个产品文件：独立 Trace、实际 S0/S1-A 捕获编排、薄 CLI、四个新测试文件和默认关闭的查询 Skill 说明。原 S0/S1-A 源码、schema 和旧测试均未修改。
- Windows / Python 3.12.14：最终 Context 组合实际执行 133 项，132 通过、1 项原 S0 符号链接测试跳过；原始命令、stdout/stderr、退出码与环境保存在本轮外置证据目录的 worker-context-combined-final.*。
- Task 1 首轮 16 项通过，元数据时长边界修复后 17 项通过；Task 2 首轮 15 项通过，历史读取 ID 的 IO 前校验由新增 RED 和最终组合验证；CLI 8 项、Skill 合同 3 项通过。RED、夹具修正和失败日志全部保留。
- SB10 已在当前正式 Worker 的 Codex 会话显式读取修改后的仓库 query Skill，查询获准的纯合成单项目 Wiki，并实际调用新 CLI。默认关闭查询未创建证据/Trace；开启后返回 1347 字节原包，SHA-256 为 f67bdba5629537da3fe02749dd4876239329bd8966abff81772b11728bdcfe8d，与 S0 expected 和历史正文完全一致，来源文件前后指纹相同。
- controlled-query/native-tool-evidence.json 保存原生 Skill/查询/CLI 命令记录及实际工具返回；controlled-query/verification.json 保存引用、Run 和字节核验。程序仍记录 host_received=unknown、model_adoption=unknown；原生工具返回被当前会话看见，不被改写成持久化宿主采用证明。
- 20 个受保护预检文件指纹未变；query Skill 仅新增段落，context-observation 保留原 10007 字节前缀。已有文本/文档 checker 均 exit 0。提交号、精确文件清单、SB01–SB10 对照和正式 submit 回执以本轮外置 worker-delivery.json 为准。
- 这是 Worker 本地实现/测试交付，尚待 Manager 独立验收。Python 3.11、CI、生产试点、全查询观测、模型采用及 RSI 效果未验证；没有安装、push 或发布。

| 验收 | Worker 本地证据与边界 |
|---|---|
| SB01 | Skill 默认关闭合同、CLI 无命令不写入；真实合成查询关闭阶段来源不变且无证据/Trace 目录 |
| SB02 | 真实 Unicode/换行/重复选择、API/CLI 字节和引用一致；SB10 原包与 S0/history 一致 |
| SB03 | 新请求拒绝包、成功或 origin 伪造；原 EvidenceRef 强度保持不变 |
| SB04 | 错绑/包含目录/缺库/严格只读模式测试；20 个保护指纹及合成来源前后不变 |
| SB05 | 真正双进程只捕获一次；完成/失败/incomplete 重发、请求冲突和源消失历史读取 |
| SB06 | 起点前后、捕获/证据/终态前后故障；锁忙、缺损正文、真实 stdout/stderr 断连无虚假送达 |
| SB07 | 同任务/尝试多个 Run、可空归属、显式新 ID 重试；不推导或创建业务任务 |
| SB08 | 固定 operation/scope、unknown 宿主/模型、capture-only 时长、安全单行回执；元数据临界时长预算回归 |
| SB09 | 原文件和旧测试指纹保留；最终 133 项组合、两现有 checker；原跳过和未测环境明确 |
| SB10 | 当前正式 Worker 的仓库 Skill 加载、索引检索、选段、实际新 CLI 与原生记录；仅纯合成 fixture |

## Worker 局部返工 1（2026-10-04）

- Manager 对 102e369 / v36 的首次提交接收至 v37，独立审查后将原任务转为 rework v38：旧并发测试的 200 ms 等待不能保证后到者在首次采集完成前进入。
- Worker 原样执行 manager-review1-concurrency-probe.py，RED exit 1，1 个失败、0 个错误，复现 2 != 1。该探针与旧结果、日志均完整保留。
- 只修 test_context_capture.py 的并发测试。以有界文件握手控制运行中后到者和完成后后到者，保留真实子进程、实际 S0 调用计数、完整返回/历史字节、引用、事件数量/顺序及来源不变断言。原产品代码和查询 Skill 保持原样。
- GREEN：未修改的 Manager 探针 exit 0，1 项通过；受影响 capture 组 17 项全部通过。两个调度结果分别为 fresh + run_incomplete、fresh + replayed，实际捕获次数均为 1，最终事件均为 capture_started / pack_stored 两条。
- 原 133 项组合记录对应首次提交已观察到的调度；本次验证为上述定向组和原样探针。完整组合与 SB10 未重跑，产品/Skill 无行为变化。Python 3.11/CI、生产及模型采用的未验证范围继续保留。
- 返工提交、指纹、原样 RED/GREEN、受保护证据与正式第二次 submit 回执保存到本轮外置 worker-rework1-delivery.json。最终仍由 Manager 独立复审，不在本页预称验收。

## Manager 独立复审与收口（2026-10-04）

- 审查版本 `5eac6234173b36c5d35cf88845d89bd1aad28dce`；第二次 submit v39、接收 v40、验收 v41、关轮 v42。
- 原样 Manager 探针独立执行 1 项通过，capture 组独立执行 17 项通过，exit 0。in-flight 与 completed-replay 均保留单次实际捕获、完整原包/历史字节、引用、两条事件/顺序及来源不变断言；首轮调度假设 P2 已关闭。
- 返工仅修改一个测试文件与两张本 Flow Wiki 页。独立核对 3 个返工文件和 28 个受保护文件，共 31 个指纹均一致；没有产品或 Skill 行为改动。
- 首轮 133 项组合记录继续作为未改产品的原有验证证据，不声称返工后重跑了完整组合。SB10 的 Skill 读取与新 capture CLI 两条实际原生命令均 completed/exit 0，1347 字节正文摘要再次核对一致；仍不证明模型采用。
- 原始输出和审查结论存于原 Manager 任务的 `manager-review2-verification.json`、`manager-review-2.md` 和 `manager-review2-closure-receipt.json`；定位及未验证边界见[交接](../handoff/pdc-query-capture-s1b-handoff.md)。本轮没有安装、push、发布或 RSI 效果结论。
