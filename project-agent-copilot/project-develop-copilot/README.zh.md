# Project Develop Copilot

**让 Codex 在动手前弄清楚项目的来龙去脉。** PDC 帮你找回相关需求和历史决定，对照当前代码找到调用方，圈定这次可以改的范围，再用对应的测试验证结果。

[English](README.md) · [安装](#安装) · [第一次使用](#第一次使用) · [按任务找入口](#按任务找入口) · [技术参考](REFERENCE.zh.md)

![PDC 对照需求、源码和测试定位问题，限定改动范围，再验证修改。](assets/pdc-flow.zh.svg)

> **“订单页把退款金额 0 显示成了横线。是接口没返回，还是页面把 0 当成了空值？先查，不要改。”**

[看看怎么从排查到修复](#第一次使用)

| 看到的证据 | 可以得出的结论 |
| --- | --- |
| 接口样本里有 `refundAmount: 0` | 这个样本返回了数值零。其他版本的返回值仍需单独核对。 |
| 页面使用 `amount \|\| '—'` | 数值零会走到占位符分支。可以先把范围缩到金额展示和它的调用方。 |
| 现有测试只覆盖字段缺失、`null` 和正数 | 测试通过也说明不了零值。修复后需要同时检查 `0`、空值和正常金额。 |

这个问题可以在一个普通 Codex 对话里查清楚。**无需先建 Wiki、组建 Agent 团队，或记住所有子 Skill 的名字。**

## 安装

1. 下载 [PDC v0.2.0 独立包](https://github.com/huajiexiewenfeng/role-copilot-skills/releases/download/project-develop-copilot-v0.2.0/project-develop-copilot-v0.2.0.zip) 和 [SHA-256 校验文件](https://github.com/huajiexiewenfeng/role-copilot-skills/releases/download/project-develop-copilot-v0.2.0/project-develop-copilot-v0.2.0.zip.sha256)，核对后解压。无需下载其他角色的 Skill。
2. 把解压得到的整个 `project-develop-copilot/` 放入 `$CODEX_HOME/skills/`。如果没有设置 `CODEX_HOME`，使用用户主目录下的 `.codex/skills/`。已有同名安装时，先核对版本并备份本地修改。
3. 新开对话，输入 `$project-develop-copilot` 检查入口。正确的目录结构如下。

```text
skills/project-develop-copilot/
├── SKILL.md
├── project-query/SKILL.md
├── project-fix/SKILL.md
├── references/
├── scripts/
└── …
```

从源码安装时，复制仓库里的 `project-agent-copilot/project-develop-copilot/` 整个目录。子 Skill 需要同一份共享资料。

> [v0.2.0](https://github.com/huajiexiewenfeng/role-copilot-skills/releases/tag/project-develop-copilot-v0.2.0) 的独立包包含 `project-docs-organize`。从源码安装时，请选择相同的版本标签。下文的局部修改、证据复用与收尾规则包含尚未发布的开发版改动。

## 第一次使用

把下面的页面和字段换成你项目里的名称。只想查原因时，发第一句就够了。

**1 · 只查原因**

> `$project-develop-copilot` 找出退款金额从接口到页面的路径。给我文件位置、已有测试和还不能确定的地方。只读，不改文件。

示例中，接口返回了数字 `0`，页面却把它当成了空值。问题出在显示逻辑。

有项目 Wiki 时，先用它找到相关资料，再核对当前源码、配置和测试。缺少 Wiki 时，仍可用现有文件回答。查不到线上数据就明确留下缺口。

**2 · 授权局部修复**

> 只改订单页的金额展示。0 显示为 0，缺失时仍显示横线。不要改接口，验证后告诉我改了哪里。

修复后，零元退款显示为 `0`，金额缺失时仍显示 `—`。加上零值回归测试，4 项测试全部通过。

目标、影响和验收条件都清楚时，可以在验证后直接交付。若发现需要改共享格式、跨服务契约或权限，先说明影响和待决定的范围。已登记的正式任务继续沿用原记录。

**3 · 检查是否可以交付**

> 对照原需求评审这次变更。已有测试覆盖了什么？哪些输入仍可能出错？只补查缺少的证据。

正式任务可以用 `project-finish` 记录已验证的变化和剩余问题。下次接手的人能从项目里找到依据，不用重读整段对话。

## 按任务找入口

多数时候直接说目标即可。[主入口](SKILL.md)按你的请求和已有任务选择处理方式。

| 我想做什么 | 可以直接用 |
| --- | --- |
| 找调用链、查旧决定或核实文档 | [project-query](project-query/SKILL.md) |
| 做需求或修缺陷 | [project-develop](project-develop/SKILL.md) · [project-fix](project-fix/SKILL.md) |
| 检查交付风险、同步项目记录 | [project-review](project-review/SKILL.md) · [project-finish](project-finish/SKILL.md) |
| 首次建立项目 Wiki、导入资料、提炼历史讨论 | [project-init](project-init/SKILL.md) · [project-ingest](project-ingest/SKILL.md) · [project-session-extract](project-session-extract/SKILL.md) |
| 整理散落的文档、发现过期知识 | [project-docs-organize (v0.2.0)](https://github.com/huajiexiewenfeng/role-copilot-skills/blob/project-develop-copilot-v0.2.0/project-agent-copilot/project-develop-copilot/project-docs-organize/SKILL.md) · [llm-wiki-doctor](llm-wiki-doctor/SKILL.md) · [project-maintain](project-maintain/SKILL.md) |

### 项目知识怎样保留

`.llm-wiki/` 是项目内的索引和摘要。模块记录解释长期约定，工作记录保存当前范围、已有证据和待验证项。旧结论与代码不符时，应指出差异和适用版本。只读查询和诊断不会主动初始化 Wiki。授权初始化前，先看 [project-init](project-init/SKILL.md) 将写入的资料和校验配置。

### 跨项目时怎么查

想知道谁还在消费旧的退款字段，先查询已有引用，必要时只读核对另一个仓库。需要长期维护这些关系时，再使用可选的 [Base Graph](BASE-GRAPH-GUIDE.zh.md)。

- [建立索引](project-base-init/SKILL.md) → [扫描候选关系](project-graph-candidates-scan/SKILL.md) → [生成提案](project-graph-auto-edge/SKILL.md) → [人工确认](project-graph-human-edge/SKILL.md) → [查看关系图](project-graph-visualize/SKILL.md)。扫描发现的线索需经确认才能作为已登记关系。
- 要给多个已保存的 Codex Project 分派任务，明确点名 [project-task-dispatch](project-task-dispatch/SKILL.md)。明确要求只投递时，创建成功即停止。只读汇总会等待结果。授权开发、测试或需要验收时，默认由逻辑 Manager 跟进到评审和验收。

### 怎样配合其他工具

| 工具 | 在同一个退款任务里负责什么 |
| --- | --- |
| **PDC** | 查出字段约定、受影响模块和交付条件。可以单独使用。 |
| [Superpowers](references/superpowers-bridge.md) | 按需辅助调试、测试驱动开发和验证。 |
| [Codex Team Runtime](https://github.com/huajiexiewenfeng/codex-team-runtime) | 已有团队时，由原 Manager 分配工作并最终验收。Worker 用 PDC 做本地核查，不另起一套调度。 |

## 继续阅读

[团队试用手册](USER-GUIDE.zh.md) · [项目开发指南](PROJECT-DEVELOPMENT-GUIDE.zh.md) · [技术参考与术语](REFERENCE.zh.md) · [图谱指南](PROJECT-GRAPH-GUIDE.zh.md) · [验收场景](references/acceptance-cases.md) · [升级记录](references/upgrades/README.md) · [MIT 许可](https://github.com/huajiexiewenfeng/role-copilot-skills/blob/project-develop-copilot-v0.2.0/LICENSE)
