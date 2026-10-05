# Role Copilot Skills LLM Wiki

本目录记录 `role-copilot-skills` 的项目生命周期状态。项目事实仍以当前用户决定、源码、测试和原始需求材料为准。

## Active Flow

- [pdc-main-context-integration](requirements/pdc-main-context-integration.md)：本地整合已提交待审；四组270项（269通过、1原S0跳过），Query定向3/3。两方来源和原工作区保护已核对；换行复现边界见[交接](handoff/pdc-main-context-integration-handoff.md)，原Manager独立验收待定；见[计划](working-context/pdc-main-context-integration-execution-plan.md)。
- [pdc-global-observable-rsi](requirements/pdc-global-observable-rsi.md)：Owner 确认 PDC 本身的全局改进、事前指标、专项 + 通用基准前后新执行、独立评估及批准应用。[单轮合同设计](working-context/pdc-global-observable-rsi-contract-design.md)已细化输入/证据/报告和两个批准点；CLI 参数级核验完成，真实隔离/调用未验证。S2/S3/S4 纵向闭环仍在设计，无产品实现、实验或安装授权。
- [pdc-context-eval-s2](requirements/pdc-context-eval-s2.md)：全局 RSI 的测量子需求，四核心指标与缺失口径待校准。原 S2-A 离线报告仅作内部计算切片建议，不能代表整个 RSI 交付；真实 Judge、新执行和受控 Loop 不因计算器完成而视为可省略。
- [pdc-observation-foundation-s1c](requirements/pdc-observation-foundation-s1c.md)：C1 已本地验收并关轮；Owner 同意本期不做 [C2](requirements/pdc-evidence-retention-s1c2.md)，包括 r2 只读缩减版。父 S1-C 保持部分交付、余项延期，无在途实现；不将延期算作通过，不阻塞 S2 设计。
- 历史 Lifecycle State Guard 升级保持暂停，不随本 Flow 恢复。

## Sources

- [`20260715-001-001`](sources/proxies/20260715-001/001-project-develop-copilot-problems-and-improvements.md)：外部改进建议稿的校准摘要。

## Durable Design

- [`project-develop-copilot-improvement-plan.zh.md`](../project-agent-copilot/project-develop-copilot/references/project-develop-copilot-improvement-plan.zh.md)
- [`LLM-first Deterministic Guardrails V3`](../project-agent-copilot/project-develop-copilot/references/2026-08-01-project-develop-copilot-llm-first-deterministic-guardrails-v3.zh.md)：Skill/LLM 保留语义与流程自主权；Python Guardrail 只能由真实、高风险、重复且不可稳定自纠正的机械故障触发。

## Historical Design

- [`pdc-lifecycle-state-guard-v1`](requirements/pdc-lifecycle-state-guard-v1.md)：只读 State Guard 候选设计；因净收益尚未被真实使用证据证明而暂停，不得生成或执行 implementation plan。
- [`pdc-llm-first-guardrails-contract-integration`](requirements/pdc-llm-first-guardrails-contract-integration.md)：书面设计被项目 Owner 否决；哲学不应被当成显式 Skill 功能，未生成执行计划或产品实现。
- [`Runtime-first Architecture V2`](../project-agent-copilot/project-develop-copilot/references/2026-08-01-project-develop-copilot-runtime-first-architecture-v2.zh.md)：被 V3 替代，未实现 Runtime。
- [`pdc-runtime-p0-contract-baseline`](working-context/pdc-runtime-p0-contract-baseline.md)：未执行的 P0 候选计划，已标记 `SUPERSEDED — DO NOT EXECUTE`。

## Implemented Plan

- [pdc-task-evidence-s1c1](requirements/pdc-task-evidence-s1c1.md)：独立任务清单、Run 关联、结果/干预锚点和固定快照；本地 8709024，Manager 复审验收 v54、关轮 v55，原样探针 4/4 与新增回归 11/11 独立通过。范围仅测量底座，无 RSI 效果结论；见[计划](working-context/pdc-task-evidence-s1c1-execution-plan.md)和[交接](handoff/pdc-task-evidence-s1c1-handoff.md)。
- [pdc-query-capture-s1b](requirements/pdc-query-capture-s1b.md)：查询选定包采集与运行关联，本地提交 `5eac623`；Manager 独立验收 v41、关轮 v42，探针 1/1 与 capture 17/17 通过。默认关闭，仅本地验证，未发布或证明 RSI 收益；见[计划](working-context/pdc-query-capture-s1b-execution-plan.md)和[交接](handoff/pdc-query-capture-s1b-handoff.md)。
- [pdc-context-evidence-s1a](requirements/pdc-context-evidence-s1a.md)：项目绑定与冻结证据底座，本地提交 `ae08a49`；Manager 独立验收 v28、关轮 v29，Context 89 项（88 通过、1 项原 S0 跳过）。仅本机验证，未发布；见 [handoff](handoff/pdc-context-evidence-s1a-handoff.md)。
- [`pdc-llm-first-deterministic-guardrails-v3`](requirements/pdc-llm-first-deterministic-guardrails-v3.md)：项目 Owner 已批准当前架构基线；V2/P0 作为历史保留，未实现 Runtime，详见 [`handoff`](handoff/pdc-llm-first-deterministic-guardrails-v3-handoff.md)。
- [`pdc-project-task-dispatch-control-plane`](requirements/pdc-project-task-dispatch-control-plane.md)：为 `project-task-dispatch` 增加有限状态、严格子任务回执、主线程权威归约和确定性任务投影；本地 25/25 子测试、3/3 定向父集成与 177/177 父集合回归通过，详见 [`handoff`](handoff/pdc-project-task-dispatch-control-plane-handoff.md)。
- [`pdc-phase0-repository-integrity`](working-context/pdc-phase0-repository-integrity.md)：8 个 TDD/验证任务已执行；修复后 whole-branch re-review 为 Critical 0、Important 0、`Ready to merge: Yes`，Wiki Integrity Gate 已归档。GitHub 托管 CI 仍待运行。
- [`pdc-initialization-contract-hardening`](requirements/pdc-initialization-contract-hardening.md)：补齐初始化 Gate、子 Skill 初始化策略覆盖和 `project-graph-visualize` mechanical-artifact 路由；本地回归完成并已提交 GitHub，详见 [`handoff`](handoff/pdc-initialization-contract-hardening-handoff.md) 与 [`升级复盘`](../project-agent-copilot/project-develop-copilot/references/upgrades/2026-07-25-project-develop-copilot-upgrade-retrospective.zh.md)。
- [`pdc-current-codex-initialization-certification`](requirements/pdc-current-codex-initialization-certification.md)：完成 Eval 33–35 当前 Codex 认证、初始化边界修复与 file-only 可观测性收口；顺序/内部 gate 断言以 `MANUAL_CHECK_REQUIRED` 保留，详见 [`handoff`](handoff/pdc-current-codex-initialization-certification-handoff.md)。
