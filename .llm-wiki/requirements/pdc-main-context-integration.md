# Change Brief: pdc-main-context-integration

## Summary
- flow_id: `pdc-main-context-integration`
- parent_flow_id: `pdc-global-observable-rsi`
- status: submitted-candidate / pending-manager-review（本地交付待审，非自我验收）
- owner: 原 Manager 分发和独立验收；原「开发-PDC」Worker 实施。
- authorization: 2026-10-04 Owner 对独立工作区内本地合并、限定文档导入和回归验证回复“可以”；2026-10-05 Owner 恢复已暂停的本次整合。
- why: GitHub main 与本地已验收 S0–C1 分叉；在后续 RSI 开发前形成可验证且可回退的统一源码基线。
- plan: [执行计划](../working-context/pdc-main-context-integration-execution-plan.md)
- handoff: [整合交接](../handoff/pdc-main-context-integration-handoff.md)

## Scope
- 基线 main `8e7eeb2edcf4fa371656ebf1bef98ffbd1cd1499`，Tag `project-develop-copilot-pre-rsi-20261004`；合并本地 `87090241dec7595a3956b08746ab16bf82163a84`，保留双方历史。
- 独立分支 `codex/pdc-main-context-integration`；原工作区及21份未提交文件只读。
- 导入已确认17份 Wiki，index/log 合并当前状态，其余15份保留冻结内容；保留2份被 main 删除的历史需求为暂停/否决。
- Query 同时保留只读意图优先及默认关闭的可选采集；不更改产品逻辑。
- 完整白名单、排除的4份无关文档、源hash及权限边界见 Manager 本任务交接和原工作区快照；不导入无关未提交差异。

## Non-goals
不推送、不发布、不安装、不做 RSI/C2/旧 State Guard 实施；不升级 Runtime、不建立新团队、不扩写数据合同、不更换模型、不调用真实 Agent/Judge、不削弱测试。发现必须改代码才能解决的冲突或失败时先报告。

## Acceptance
| ID | 验收依据 |
|---|---|
| INT-01 | 最终 commit 同时包含两个精确基线历史；原分支/HEAD/index/status及21文件hash不变 |
| INT-02 | 两方来源文件保留；仅授权 Wiki 合并、历史文档例外和本整合流程文档发生额外变更 |
| INT-03 | 整合树 Context/Query、初始化、父子 dispatch 相关测试实际结果可核对，失败/跳过明确 |
| INT-04 | 无冲突标记；diff检查、Wiki新增相对链接和编码通过；RSI仍设计、C2仍延期 |
| INT-05 | 原 Worker 提交，Manager 独立验收；本地整合不表述为推送/安装/RSI有效性证明 |

## Flow Record
| Stage | Status | Evidence |
|---|---|---|
| 需求/范围 | approved | Owner 2026-10-04 当前确认，2026-10-05 恢复 |
| 计划 | done | [执行计划](../working-context/pdc-main-context-integration-execution-plan.md)，未扩大范围 |
| 实施 | submitted-candidate | 双基线 merge、限定 Wiki 导入与历史保留；[交接](../handoff/pdc-main-context-integration-handoff.md) |
| 验证 | passed-agent-local / needs-review | Windows Python 3.12.14：四组270项，269通过/1原S0跳过；定向 Query 3/3；原始日志见同轮外部证据 |
| 归档 | handoff-ready | [整合交接](../handoff/pdc-main-context-integration-handoff.md)，外部交付回执记录唯一最终提交 |
| 验收 | pending | 原 Manager 独立接收、审查和验收；Worker 不自我批准 |

本页记录本地交付候选。runtime 正式 submit、原生 transport、Manager 接收/验收各以对应外部回执为准；这些状态不能互相代替。符号链接与换行复现边界仍须 Manager 在独立验收中评估。
