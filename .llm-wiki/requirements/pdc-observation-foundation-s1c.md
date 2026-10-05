# Change Brief: pdc-observation-foundation-s1c

## Summary

- flow_id: `pdc-observation-foundation-s1c`
- title: S1-C 可测量的任务与证据基础
- status: planned（部分交付；余项延期，不是父范围全部完成）
- scheduling: C1 已验收；C2 整体延期，无活跃 S1-C 实现任务。
- owner: 原 manager-session Manager 负责范围、分发和独立验收；原正式 Worker 承接后续明确获准的开发。
- authorization: 项目 Owner 在四项交付和两个开发小段的讨论后回复“可以 继续”（2026-10-04），本轮固化需求与分段验收计划；不把该回复解释为已派发实现、真实长期采集或删除现有证据的许可。
- implementation_authorization: Owner 随后对 S1-C1 精确范围回复“按上述范围开始实现”。仅批准 C1 本地开发与验证；C2 清理、Eval、Loop、安装、发布和真实长期采集不在授权内。
- scope_revision: 2026-10-04 Owner 要求有大面积改造风险时缩小范围；C2 设计改为 `r2-read-only` 盘点/提示/候选预览，原保留写入、配额拦截、清理及 v2 建议延期，未批准 C2 实现。
- current_decision: Owner 随后同意“本期不做 C2，转向 S2 Eval／指标设计”；r2 只读版也延期。C1 验收保持有效，不追认 C2 或父 S1-C 完整交付。
- predecessor: [S1-B 交接](../handoff/pdc-query-capture-s1b-handoff.md)，已本地验收关轮；不重开 S0/S1-A/S1-B。
- goal: 让后续评估知道任务总体、尝试归属、结果依据、人工干预及证据可用性；不是提前给出知识准确率、召回率或 RSI 提升。

## Sources

- 初始设计源码基线 `5eac6234173b36c5d35cf88845d89bd1aad28dce`；C1 已验收基线及本次收缩核对点为 `87090241dec7595a3956b08746ab16bf82163a84`，既有未提交修改保持原样。
- [当前 V3 架构规则](../../project-agent-copilot/project-develop-copilot/references/2026-08-01-project-develop-copilot-llm-first-deterministic-guardrails-v3.zh.md)：LLM 主导语义和流程，观测组件不接管生命周期。
- [S1-B 需求](pdc-query-capture-s1b.md)、[S1-A 需求](pdc-context-evidence-s1a.md)及[现有实现说明](../../project-agent-copilot/project-develop-copilot/references/context-observation.md)。
- [trace.py](../../project-agent-copilot/project-develop-copilot/scripts/pdc_context/trace.py)：事件限定 seq 1/2，仅采集起点与一个终态；task_ref/task_attempt_ref 仍是调用方声明。
- [records.py](../../project-agent-copilot/project-develop-copilot/scripts/pdc_context/records.py)、[store.py](../../project-agent-copilot/project-develop-copilot/scripts/pdc_context/store.py)：EvidenceRef 仅支持 context_pack；没有正文保留时间、pin、删除状态和项目总配额。
- 临时参考原 Manager 任务中的《PDC 项目上下文 Trace / Eval 设计》（2026-09-07，第 3.2、5、6 节）与《交付路线》（2026-09-08，S1/S2 及 A14–A19）。本页承接本次确认的范围，不将旧设计中的“建议初值”提升为已实现或已授权运行参数。

## Why / Change

S1-B 记录了发生捕获的 Run，却不能枚举所有应观察的任务；Run 数不是任务数。采集成功也不等于业务成功，无干预记录不等于零纠正。C1 已补齐这部分测量输入。存储治理曾收缩为只读盘点与维护建议，现按 Owner 决策整体延期。后续 Eval 可使用既有冻结证据，不以存储改造为前置；父记录保留“部分交付、余项延期”，不将延期转成验收通过。

| 子段 | 独立交付 | 边界 |
|---|---|---|
| [S1-C1](pdc-task-evidence-s1c1.md) | 独立任务清单、任务/尝试/Run 关联、结果与干预证据接点 | 不调度任务，不自动判业务成功，不实现正式质量评分 |
| [S1-C2](pdc-evidence-retention-s1c2.md) | 整体延期，包括只读盘点、阈值提示和候选预览 | 未派发、未实现、未验收；既有证据写入链路不动 |

## Scope

- active: 本父需求、两个子需求、同 Flow 分段验收计划、Wiki 根索引与日志。
- planned implementation: C1 已交付；C2 无本期实现计划。新 [S2](pdc-context-eval-s2.md) 是独立设计 Flow，不属于本父需求的隐含实现。
- reference-only: 当前 S0/S1-A/S1-B/C1 代码、旧测试、其他 Flow；C2 保持现有 API/schema、写入链路和历史语义不变。
- deferred: C2 全部只读能力及原完整保留策略、pin、硬配额、跨库写入协议、删除恢复、新建受管 v2。
- excluded: 新 Knowledge Layer、统一 Runtime/MCP、业务任务状态机、全会话扫描、Judge/Eval Runner、Metrics 平台、自动知识修补、Loop、模型调用、安装、push、发布、真实试点、自动调度及本轮任何证据删除。
- 不要求普通用户填写 JSON、运行脚本或维护测量表。Agent 仅在获准试点中使用局部工具；观测缺失不阻断正常 query/develop/fix。

## Acceptance

1. C1 的 C1-01–C1-10 全部有实测证据；未采集任务保留，未知归属、未成熟、未知结果和未知干预分别可见。
2. C2 的 C2-RO-01–C2-RO-06 和原 C2-01–C2-09 整体延期，均未通过。若未来恢复，再独立确定范围与验证，不阻塞当前 S2 设计。
3. 各段均保留原始命令/退出码/环境、定向测试和相应旧接口回归；合成样本与真实试点分列，不以 fixtures 证明实际收益。
4. Parent 保持部分交付；C1 通过不得投影为 C2、整个 S1 或 RSI 已完成。未来收口需明确余项处置，不能凭下一阶段启动自动改为完成。

## Plan

- active_plan: [S1-C 分段验收计划](../working-context/pdc-observation-foundation-s1c-acceptance-plan.md)
- status: candidate（C1 已验收；余下 C2 计划整体延期，不可执行）
- 当前下一步为独立的 S2 Eval／指标设计，不细化或派发 C2。该文件保留分段验收历史，不是可直接执行的逐步编码计划。
- C1 已获实现确认，其[执行计划](../working-context/pdc-task-evidence-s1c1-execution-plan.md)已形成；原 Manager 按现有团队准入和任务书派发，不创建第二套调度流程。C2 仍需独立确认。

## External Dependencies

无新的跨项目执行依赖。参考 agent-runtime 的职责分离思想，不接入其服务或格式。现有本地 Team Runtime 只负责开发协作，不成为 PDC 产品依赖。

## Flow Record

| Step | Status | Evidence | Updated |
|---|---|---|---|
| source | done | Owner 本次确认；5eac623、S1-B 交接及 Sources | 2026-10-04 |
| design | pending | C1 设计已落地；剩余 C2 r1/r2 均延期，保留草案不继续设计 | 2026-10-04 |
| plan | pending | C1 计划已执行；剩余 C2 无活跃计划，下一阶段另建 S2 Flow | 2026-10-04 |
| development | pending | 部分交付：C1 8709024 已本地验收 v54、关轮 v55；剩余 C2 未实现且延期 | 2026-10-04 |
| testing | pending | 部分验证：C1 原样探针 4/4 与新增回归 11/11 独立通过，相关 49 项日志核对；C2 延期未验证 | 2026-10-04 |
| archive | pending | C1 [交接](../handoff/pdc-task-evidence-s1c1-handoff.md)已归档；父范围未全部验收，不自动关闭 | 2026-10-04 |

## 下一步与风险

下一步仅推进 [S2 Eval／指标设计](pdc-context-eval-s2.md)，不派发 C2 或 S2 实现。没有 C2 就没有新配额、pin 或清理保证；S2 必须核对具体输入是否仍完整，缺失时输出证据不足，不能以当前源码补历史。C1 仅补齐测量材料，真正验证上下文准确度和召回改善仍需后续评估与可比实验。
