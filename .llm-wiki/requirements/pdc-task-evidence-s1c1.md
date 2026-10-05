# Change Brief: pdc-task-evidence-s1c1

## Summary

- flow_id: `pdc-task-evidence-s1c1`
- parent_flow_id: `pdc-observation-foundation-s1c`
- title: S1-C1 任务清单与结果/干预证据接点
- status: done（本地验收）
- owner: 原 Manager 设计和独立验收；原正式 Worker 按本次获准交接实现。
- 授权、总体边界和当前源码依据见[父需求](pdc-observation-foundation-s1c.md)。Owner 于 2026-10-04 对 S1-C1 精确范围明确回复“按上述范围开始实现”；仅本地开发和验证。最终代码 `8709024` 经 Manager 复审验收 v54、关轮 v55；不表示安装、发布、CI 或 RSI 效果验证。

## 选择与兼容性

采用独立、显式开启的测量记录，通过引用关联 ContextRun，不扩展 S1-B 的采集事件序列，不修改业务 Flow Record 或 Manager 台账。task_ref 是项目内稳定身份，不是由标题自动推断的名称。

建议局部 ObservationStore 使用一个显式外置目录，与业务根、EvidenceStore、TraceStore 互不包含，避免破坏既有 create 目录 allowlist。仅使用 Python 标准库和 SQLite；新状态不自动发现、创建或迁移。只读打开不能写入，错误不改变原查询或业务结果。物理表及函数签名在首段编码计划中冻结，不先建通用事件总线。

## 最小数据契约

名称是本段概念合同，不是现有 Python API。

| 记录 | 最小信息 | 权威边界 |
|---|---|---|
| TaskRosterRevision | 项目、清单 ID/版本、任务集合、纳入/排除规则、观察窗口、登记时间、前版引用 | 独立于 Trace；先登记再观察，事后补录必须标为 retrospective |
| TaskDefinition | task_ref、验收目标版本/摘要、任务族、适用范围及来源 | 目标语义由人/Agent 判断；工具不判 MyBatis 是否适用 |
| TaskAttempt | task_attempt_ref、task_ref、目标版本、尝试来源、时间 | 同目标重试新增尝试；实质改目标另建任务并保留关系 |
| RunAssociation | Run 的不可变引用、清单版本、任务/尝试、归属来源及确定程度 | 一个尝试可以有多个 Run；共享或无法拆分时明确 shared/unknown |
| OutcomeObservation | 目标和产物版本、提出的结果、成熟依据、证据锚点、提出者/来源、事件及记录时间 | 声明不等于外部验收；不从 pack_stored 或 Judge 意见推导成功 |
| InterventionObservation | 任务/尝试、类别、来源锚点、发生及记录时间 | 纠正、澄清、范围扩展、必要审批/接管、无法分类分开 |
| ObservationCoverage | 适用任务及时间范围、观察方式、complete/partial/unknown、依据 | complete 是有来源的声明，不是工具认证；无记录默认 unknown |

共同约束：记录有版本、稳定 ID、内容摘要和有界输入；同 ID 同内容幂等，同 ID 异内容冲突。记录不可原地覆盖，修订追加并引用前项；event_time 未知允许显式 unknown，recorded_at 由写入侧记录。不用墙钟判断语义优先级。

### 1. 总体、归属与重试

- 清单可以存在而没有任何 Trace；未捕获、未启用、失败和来源无法读取的任务不从清单消失。新清单版本保留变更理由，不能看完结果后重写原总体。
- 已识别 Run 的 project_id、checkout_ref、run_id、task_ref 和已知 task_attempt_ref 必须与实际 Trace 核对；跨项目、不存在的尝试或明确矛盾拒绝关联，不修改原 Run。
- 原 Run 的尝试为 null 时，可追加有来源的归属标注，但保留原 null 和标注来源；它不变成 runtime_observed 身份认证。未知/共享归属不得复制成多个独立成功任务。
- Eval Attempt 不作为业务 TaskAttempt；本段不创建实验配对、任务调度状态或自动重试。
- 采集有无起点、是否 pack_stored、正文是否仍可用分别导出。未绑定 Trace 不擅自归因为“未调用”，只有清单或观察依据可支持该判断。

### 2. 结果与干预

- 结果必须绑定验收目标和对应产物指纹/版本，测试通过仅证明其检查范围。无可复核依据的成功声明保留为声明，不转为 verified_success。
- 有来源的人工确认可作为人工确认；工具保存该文本不认证确认者身份。不因 producer 字段写了 human_confirmed 就提升可信度。
- 成熟状态独立于结果：未到判定点、成熟但证据不足、证据冲突分别可见。成熟由预先声明的任务族规则及有来源标注确定，不默认统一等待天数。
- 相反结论同时保留；不按最新时间自动覆盖。显式复核记录可列出处理的冲突和依据，未解决的冲突仍不可判定。
- 纠正与最终成功可以并存；正常澄清或审批不算纠正。没有干预条目只有在完整观察声明及对应依据成立时才支持零纠正，否则为未知。
- 没有因果证据，不把人工干预自动归因于 PDC；此段没有自动分类器或 Judge。

### 3. 证据锚点与导出

- 不复用 kind=context_pack 的 EvidenceRef 包装测试日志、代码产物或人工确认。
- 使用独立的有界证据锚点，至少记录种类、项目、目标/产物版本、来源标识、可得的字节摘要、来源声明及当前可用性。不可取得正文的外部标识只作未核验线索，不能冒充冻结正文。
- 程序只校验获准的明确本地片段；不沿 URL 自动联网、不扫描会话、不执行证据正文中的命令、不复制整份仓库或私密日志。受管正文的具体保存接口和预算须在 C1 执行计划中与上述类型一并冻结。
- 导出选定清单版本及截止点下的任务逐行明细、关联和缺失原因，保留事件时间与记录时间；迟到记录不得混入旧截止点。导出不产生知识分数、召回率、成功率曲线或 RSI 判定。
- 后续 S2 才按冻结口径算比例；本段仅以可手算样本验证输入分类、集合与去重。不能将 caller-declared 验收类别升级为独立质量评估。

## Scope

- active: 本需求及 [C1 执行计划](../working-context/pdc-task-evidence-s1c1-execution-plan.md)；已批准原 Worker 在正式派发后实现其中七个产品文件，并更新本需求/计划的开发测试证据。
- planned: 独立测量记录、外置存储、薄入口与定向测试；追加 context-observation 说明。精确文件、接口和预算已在执行计划锁定。
- reference-only: pack/records/evidence/store/trace/capture 及已有两个 CLI、所有现有 Skill 和旧测试；C1 不修改其 API/schema，不接入普通任务路径。
- excluded: 结果自动裁决、指标聚合器、任务调度、业务状态更新、全部历史导入、清理/配额执行、生产试点、安装/push/发布。

## Acceptance

| ID | 必须验证的行为 |
|---|---|
| C1-01 | 默认关闭；创建独立清单无需 Trace；普通查询和业务树不变 |
| C1-02 | 原总体/规则版本不可覆盖；补录、排除、取消及范围变更有理由，旧清单可复核 |
| C1-03 | 单任务多尝试/多 Run 去重；null、shared、unknown 不猜测；Eval Attempt 不混入 |
| C1-04 | 真实 Trace 绑定核对；错项目、错 checkout、明确任务冲突拒绝；原库不变 |
| C1-05 | 采集成功不产生业务成功；结果绑定目标/产物，未成熟、未知、冲突及追加复核可区分 |
| C1-06 | 五类干预和观察完整性分离；澄清/审批不算纠正；未观察不等于零纠正 |
| C1-07 | 锚点类型不冒充 ContextPack；缺正文、摘要错误、来源未知正确降级，无自动联网/执行 |
| C1-08 | 同 ID 幂等/冲突、真实并发唯一写入、锁忙有界、只读与未授权路径拒绝；无不明副作用 |
| C1-09 | 冻结清单/截止点导出稳定；迟到记录只在新截止点出现；合成样本分类和去重符合手算 |
| C1-10 | 原 S0/S1-A/S1-B 相关回归、业务树与保护文件指纹；真实本地 CLI 集成验证且无 Judge/生产调用 |

## Plan

- active_plan: [C1 执行计划](../working-context/pdc-task-evidence-s1c1-execution-plan.md)
- status: completed；三个工作包与一次同任务返工已完成，承接[父 Flow 分段验收计划](../working-context/pdc-observation-foundation-s1c-acceptance-plan.md)。
- next_gate: 本地交接已归档；C2 仍需技术计划与独立实现确认，不随本任务启动。

## Flow Record

| Step | Status | Evidence | Updated |
|---|---|---|---|
| source | done | 父需求当前源码及 Owner 对范围的确认 | 2026-10-04 |
| design | done | 独立存储、有界文本锚点、真实 Run 关联、时间与序号双约束快照已冻结 | 2026-10-04 |
| plan | done | 三工作包执行计划、七产品文件所有权；Owner 明确批准实现 | 2026-10-04 |
| development | done | 8709024 修复 coverage P2；三个初始工作包加一次返工，七产品文件；Manager 验收 v54 | 2026-10-04 |
| testing | done | manager-reviewed-agent-local；原样探针 4/4、新增回归 11/11 独立通过，核对相关 49/49 日志；原组合 172 证据保留，非新全量/CI | 2026-10-04 |
| archive | done | 原任务关轮 v55；[本地交接](../handoff/pdc-task-evidence-s1c1-handoff.md)，无安装/push/发布 | 2026-10-04 |

## Manager review 2 与本地验收

2026-10-04：复审 `8709024`，原样四项探针与新增十一项回归全部独立通过，review-1 P2 关闭。核对返工五文件、五十四保护文件及一百一十六历史证据摘要均一致；原二十九测试方法未删改，说明原前缀保留。相关 Observation/CLI 49/49 的原始日志已核对；原 Context 172（171 通过、1 原 S0 symlink 跳过）保留，本次未声称重跑全量。第二次提交 v52、接收 v53、验收 v54、关轮 v55。信任级别仅 manager-reviewed-agent-local，实际运行 Windows Python 3.12.14；3.11 执行、CI、生产及 RSI 效果未验证。详细原始证据：原 Manager 任务 S1-C1 的 manager-review-2.md、manager-review2-verification.json。

## Manager review 1

2026-10-04：独立检查发现 P2：导出仅检查存在任意 complete 干预声明，不核对当前清单窗口或该声明已被 partial 显式修订，导致 intervention_coverage_unknown 被错误消除。要求原 Worker 在 C1 范围内修正并补定向回归；保留全部原声明、冻结快照及来源边界，不增加 Judge/指标。Manager 已核对九个交付、五十保护文件和四十原始日志摘要，另八项关键抽验通过。本结论覆盖 C1-06/09，尚未通过验收；详细证据为原 Manager 任务 S1-C1 的 manager-review-1.md 和 manager-review1-verification.json。

## Worker execution evidence: Task 1

2026-10-04: record/anchor/store implemented; 16 focused tests passed on Windows Python 3.12.14 after recorded RED. Task 2/3 and independent Manager acceptance remain pending. Evidence directory: `C:/Users/admin/Documents/New project 2/artifacts/pdc-team-01a06518/s1c1/`.

## Worker execution evidence: Task 2

2026-10-04: Run associations and snapshot/export implemented; 28 focused tests passed, including the six-task fixture and real export budgets. Material roster changes require retained basis. Task 3 and Manager acceptance remain pending.

## Worker execution evidence: Task 3 and handoff

CLI 9 tests pass; complete Context 172 (171 pass, 1 original symlink skip), text/doc/scoped checks pass. Final affected snapshot checks 5 pass and valid foreign-checkout binding check 1 pass. Six-task declarations, real capture/link, immutable snapshots, safe broken-pipe behavior and source/three-library fingerprints verified. Product work locally verified; Flow remains active pending independent Manager review. Detailed C1-01 through C1-10 mapping and raw logs: `C:/Users/admin/Documents/New project 2/artifacts/pdc-team-01a06518/s1c1/worker-delivery.json`.

## Worker 定向返修证据（2026-10-04，待 Manager 复审）

- 针对 Manager review-1 的 P2，仅修复 `observation_export.py` 的干预观察缺口诊断：核对选定清单完整窗口，处理可见的显式 supersedes，并对窗口内仍存的 partial/unknown 保守保留缺口。全部 coverage 历史和来源标签保留，不按 latest 裁决，不新增指标。
- C1-06：新增窗口、显式 partial/unknown 修订、修订链/分叉、无关系相反声明及跨域控制等 11 项。RED 11 项中 9 失败、2 控制通过；GREEN 11/11。Manager 原样 4 项探针 RED 2 失败、2 通过；GREEN 4/4。
- C1-09：显式修订后，原 snapshot 重复导出保持原字节；当前 snapshot 保留全部历史并恢复 unknown。受影响 Observation/CLI 合计 49/49 通过（原 Observation 29、新回归 11、CLI 9）。
- 实测为 Windows Python 3.12.14。原组合 172 项记录继续保留（171 通过、原 S0 symlink 跳过 1）；本次没有重跑完整 Context 或 Python 3.11/CI。原测试方法、旧文档全文及保护文件/历史证据的校验随返修交付保存。
- 本地日志和提交凭据：`C:/Users/admin/Documents/New project 2/artifacts/pdc-team-01a06518/s1c1/worker-rework1-*.json` 及对应 stdout/stderr。保持 Manager 的 rework/partial 验收状态；第二次提交等待独立复审。
