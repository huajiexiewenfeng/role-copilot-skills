# PDC main + S0–C1 本地整合计划

- flow_id: `pdc-main-context-integration`
- parent_flow_id: `pdc-global-observable-rsi`
- Change Brief: [需求](../requirements/pdc-main-context-integration.md)
- status: approved-scope / pending-execution
- 文档模式：独立子需求；仅整合，不新建产品能力。

## Steps
1. 核对冻结来源与原工作区保护条件。在独立工作区创建指定分支，运行 main 相关最小基线检查，不安装依赖。
2. 保留 Manager 范围锚点，merge 精确本地提交。合并 index/log；从本地来源保留两个暂停/否决历史需求。Query 自动合并必须保留双侧行为。
3. 按 Manager 白名单导入17份已确认 Wiki（index/log 合并，其余15份保留冻结内容），排除4份无关未提交文档。原工作区只读。
4. 对实际整合树执行 Context 测试、初始化合同、父 dispatch 集成及子 dispatch 测试；检查来源blob、相对链接、编码、冲突标记、diff及原工作区无变化。
5. 本地提交并交付确切 commit、实际测试结果和边界，由原 Worker 正式提交、通知 Manager，等待独立验收。

## Stop / Scope Lock
产品代码冲突、必须改代码的测试失败、冻结输入漂移、原工作区变更、未授权文件差异均须报告，不自动扩围；不 rebase/cherry-pick、不 push、无发布安装或真实模型实验。旧 C1 handoff 中 C2 后续建议是历史；当前 C2 延期、全局 RSI仅设计。

## Evidence
- 预检 merge-tree 只有 index/log 冲突，不代表真实整合或测试完成。
- 已创建的基线 Tag 只是源码快照，不等于发布认证。
- 历史验收结果不能当成新整合树通过；普通测试通过不能证明 RSI收益。

## Execution Record
等待 Worker 实施；不得提前填充完成或验收结论。
