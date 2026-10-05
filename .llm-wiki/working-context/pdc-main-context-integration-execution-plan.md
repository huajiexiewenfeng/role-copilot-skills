# PDC main + S0–C1 本地整合计划

- flow_id: `pdc-main-context-integration`
- parent_flow_id: `pdc-global-observable-rsi`
- Change Brief: [需求](../requirements/pdc-main-context-integration.md)
- status: accepted-local / round-closed（Manager v64/v65）
- 文档模式：独立子需求；仅整合，不新建产品能力。
- handoff: [整合交接](../handoff/pdc-main-context-integration-handoff.md)

## Steps
1. 核对冻结来源与原工作区保护条件。在独立工作区创建指定分支，运行 main 相关最小基线检查，不安装依赖。
2. 保留 Manager 范围锚点，merge 精确本地提交。合并 index/log；从本地来源保留两个暂停/否决历史需求。Query 自动合并必须保留双侧行为。
3. 按 Manager 白名单导入17份已确认 Wiki（index/log 合并，其余15份保留冻结内容），排除4份无关未提交文档。原工作区只读。
4. 对实际整合树执行 Context 测试、初始化合同、父 dispatch 集成及子 dispatch 测试；检查来源blob、相对链接、编码、冲突标记、diff及原工作区无变化。
5. 本地提交并交付确切 commit、实际测试结果和边界，由原 Worker 正式提交、通知 Manager，等待独立验收。

## Stop / Scope Lock
产品代码冲突、必须改代码的测试失败、冻结输入漂移、原工作区变更、未授权文件差异均须报告，不自动扩围；不 rebase/cherry-pick、不 push、无发布安装或真实模型实验。旧 C1 handoff 中 C2 后续建议是历史；当前 C2 延期、全局 RSI仅设计。

## Evidence
- 预检 merge-tree 只有 index/log 冲突；实际 merge 也仅这两份 Wiki 冲突，已按授权合并双方事实。
- 已创建的基线 Tag 只是源码快照，不等于发布认证。
- 历史验收结果未替代整合树测试；本轮普通测试通过不能证明 RSI收益。
- 原始执行、来源blob、冻结输入、最终commit和transport回执均保存在同一轮外部制品目录，文件标识见[交接](../handoff/pdc-main-context-integration-handoff.md)。

## Execution Record
| Step | 实际结果 | 验证依据 |
|---|---|---|
| 1 | main基线初始化14/14、父dispatch3/3、子dispatch70/70 | `baseline-*.json`及原始stderr；原工作区21hash/索引字节匹配 |
| 2 | 范围锚点先提交`3233364f95b7935e6aad8beb4bec6d936ea8864e`；以merge保留两方历史；Query自动合并保持双侧合同 | `anchor-commit.json`、`actual-merge.json`、来源树 |
| 3 | 17份白名单按冻结来源导入；15份逐字节保留；两份历史为暂停/否决；4份无关未提交内容未导入 | `merged-product-frame-lf.json`、最终完整性回执 |
| 4 | 四组270项：269通过、1原S0符号链接跳过；定向Query3/3 | `integrated-context-lf`、`integrated-initialization`、`integrated-parent-dispatch`、`integrated-child-dispatch`原始日志 |
| 5 | 本地merge `f8087f0` 已由Manager独立验收v64并关轮v65 | [Flow Record](../requirements/pdc-main-context-integration.md)、[handoff](../handoff/pdc-main-context-integration-handoff.md)；提交v62、接收v63，transport单独留证 |

初次Context运行的源码摘要失败是六份LF源文件被`core.autocrlf=true`物化为CRLF。只在整合工作区恢复了精确源字节，Git blob、index tree、产品逻辑、测试断言及配置均未改。随后定向Query和完整Context实际复跑通过；初次失败日志仍保留。没有以改测试或逻辑绕过失败。

测试执行时HEAD仍是锚点提交，merge尚未提交；整合来源和产品内容由完整206文件frame绑定。Manager已独立核对最终提交中的206份产品blob和实际工作字节均匹配测试frame，另复验Query3、初始化14及父dispatch3，共20/20通过。后续验收状态同步仅修改本整合5份Wiki，不修改产品或测试；原工作区仍只读。
