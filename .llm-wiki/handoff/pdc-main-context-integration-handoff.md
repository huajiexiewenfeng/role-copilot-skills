# PDC main + S0–C1 本地整合交接

- flow_id: `pdc-main-context-integration`
- task_id: `pdc-main-context-integration-v0`
- round_id: `pdc-main-context-integration-20261004`
- status: accepted-local / round-closed（Manager 接收v63、验收v64、关轮v65）
- executor: 原「开发-PDC」Worker；原Manager独立验收。
- authority: [需求 Flow Record](../requirements/pdc-main-context-integration.md)
- plan: [执行计划](../working-context/pdc-main-context-integration-execution-plan.md)
- verification: manager-reviewed-agent-local；Windows Python 3.12.14；Worker四组269通过/1既有跳过，Manager定向20/20；不是外部CI认证。

## 交付内容

以merge整合main `8e7eeb2edcf4fa371656ebf1bef98ffbd1cd1499`与本地 `87090241dec7595a3956b08746ab16bf82163a84`；merge base为`ec9606ed55c5e71e6dbf8dea6105f226d9e7d471`，分支`codex/pdc-main-context-integration`。第一亲为保留Manager范围锚点的`3233364f95b7935e6aad8beb4bec6d936ea8864e`，第二亲为本地源8709024。唯一最终merge commit记录在本轮外部`integration-commit.json`和`worker-delivery.json`；锚点提交不是最终交付。

实际冲突只有index/log，按授权保留main新增事实与已验收S0–C1证据、全局RSI设计及C2延期。Query自动合并保持只读意图优先、可选采集默认关闭、显式留存授权和采集失败保留原业务结果。

白名单17份来自冻结原输入；index/log允许合并，其余15份逐字节保留。两份历史需求从本地源恢复为[暂停](../requirements/pdc-lifecycle-state-guard-v1.md)/[否决](../requirements/pdc-llm-first-guardrails-contract-integration.md)，不恢复实施。4份无关未提交文档未导入，main已有的已提交版本或缺席保持。原工作区分支/HEAD/index/status及21文件摘要保持；76项两方来源保留核查及206份产品blob/工作字节记录在外部完整性证据中。

## 实际验证

命令cwd均为项目内`project-agent-copilot/project-develop-copilot`；以下`python`对应已核对的现有可执行文件，精确绝对命令、版本、环境、exit code和原始输出均在外部同名JSON/日志。未安装依赖。

| 检查 | 总项 | 通过 | 跳过 | 失败/错误 | 原始记录标识 |
|---|---:|---:|---:|---:|---|
| 整合Context/Query | 183 | 182 | 1 | 0 | `integrated-context-lf` |
| 初始化合同 | 14 | 14 | 0 | 0 | `integrated-initialization` |
| 父dispatch集成 | 3 | 3 | 0 | 0 | `integrated-parent-dispatch` |
| 子dispatch | 70 | 70 | 0 | 0 | `integrated-child-dispatch` |
| 四组汇总 | 270 | 269 | 1 | 0 | 各组exit 0，无重复计入下列定向复跑 |
| 定向Query复跑 | 3 | 3 | 0 | 0 | `integrated-query-lf`，亦包含于183项 |

```text
python -B -m unittest discover -s scripts/tests -p "test_context_*.py" -v
python -B -m unittest discover -s scripts/tests -p "test_skill_initialization_contract.py" -v
python -B -m unittest discover -s scripts/tests -p "test_project_task_dispatch_integration_contract.py" -v
python -B -m unittest discover -s project-task-dispatch/tests -v
python -B -m unittest discover -s scripts/tests -p "test_context_query_contract.py" -v
```

main合并前另执行初始化14、父dispatch3、子dispatch70，87/87通过，只用于前后基线，未混入整合270计数。测试时HEAD为锚点3233364，index含未提交merge；来源frame绑定实际206份产品文件，最终完整性回执把最终Git blob对应到同一验证内容。

## 换行诊断与复现边界

初次Context有183个测试方法：181通过、1失败方法内6条摘要子断言失败、1跳过。已证明六份源码只有`core.autocrlf=true`引起的LF→CRLF物化差异，原工作区字节、源Git blob及原断言摘要相同。只在整合工作区恢复精确源LF字节，Git diff为空、index tree不变，未修改产品blob、测试、断言、Git配置。初次失败及原始日志保留，诊断也纠正了原runner把6条子断言误算为6个失败方法的摘要口径。

六份物化文件位于`project-agent-copilot/project-develop-copilot/scripts/`：`pdc_context/__init__.py`、`pack.py`、`records.py`、`evidence.py`、`store.py`（后四份也在`pdc_context/`）及`pdc_context_cli.py`。它们的字节来自精确源`87090241dec7595a3956b08746ab16bf82163a84`，完整路径和前后SHA在外部`line-ending-diagnosis-and-materialization.json`。

源码摘要断言检查工作区原字节。用默认CRLF物化重新检出时，可能再次触发该断言；本次未修复跨平台检出策略，独立复验应核对物化字节与源blob。不能把当前结果表述为任意checkout配置都通过。

## 完整性与证据入口

外部本轮制品由正式交付回执定位，不把本机绝对路径写入项目Wiki：

- `authorization.json`、`original-baseline.json`：授权及冻结输入。
- `source-trees.json`、`actual-merge.*`：来源树与实际merge。
- `merged-product-frame-lf.json`、`product-resume-20261005.json`：206份产品、76项来源、Query自动合并及原字节绑定。
- `line-ending-diagnosis-and-materialization.json`、`integrated-context.*`：初次失败及精确物化证据。
- `integrated-context-lf.*`、其余`integrated-*.json/stdout.log/stderr.log`：最终四组及Query定向原始执行。
- `text-quality-product.*`、`text-quality-wiki.*`、`final-integrity.json`、`original-before-commit.json`、`original-after-commit.json`：文本、相对链接、编码、冲突标记、来源及原工作区保护。
- `integration-commit.json`、`integration-changes.patch`、`worker-delivery.json`：最终双亲、可达性、精确差异与唯一提交。
- 正式提交与通知操作ID/原生transport结果单独记录，不能用prepared/工具返回代替Manager验收。

## 剩余边界与下一步

符号链接测试`test_symlink_outside_root_is_rejected_when_host_supports_it`因宿主不能创建符号链接跳过；该测试未认证隔离能力。3.11执行、CI、安全隔离、真实Agent/Judge、安装、推送、发布及RSI收益均未由本轮验证。验证和断言直接沿用两方基线，未新增替代性mock或弱化既有断言；本轮额外同步只有授权Wiki。

2026-10-05 原Manager已独立验收实现提交 `f8087f0f3ccb3adf5a5e974ff07de3cd0cf21c4c`：双亲/基线可达性、76来源核查、206产品与测试frame、33份既有测试、15份冻结文档和原工作区21hash/索引均保持；另实际复验Query3、初始化14、父dispatch3共20/20。原始四组270计数未重复加入这20项。验收v64、关轮v65只覆盖本地整合，不替代上述未验证事项。全局RSI仍设计、C2（包括r2只读版）仍延期。

独立核查的首轮Node直接读取Python文件得到TSD二进制视图，不能用该摘要判断源码变更；PowerShell全206文件摘要与Git/Python真实执行核对一致，未修改产品或访问策略。初次诊断记录和纠正依据均保留在本轮外部Manager复审证据。两份冻结C1需求/计划中已有本机绝对路径，按本次原样保留约束未改；后续若发布应另行审查，不能表述成整份Wiki的可移植性已认证。

旧E03通知拒绝记录保持不变；Owner明确允许本次回报后，新原生报告被接受，Manager已实际接收。通知、业务提交、接收、验收分别留证，不以修改旧拒绝账本代替真实授权或送达。
