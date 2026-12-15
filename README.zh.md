# Role Copilot Skills

面向企业团队提效的角色型 Agent Copilot Skills 集合。

[English](./README.md) | 简体中文

**项目开发**　[Project Develop Copilot (PDC)](project-agent-copilot/project-develop-copilot/README.zh.md) · 查调用链、恢复项目决策、修复缺陷和验证交付。[只安装 PDC](project-agent-copilot/project-develop-copilot/README.zh.md#安装)

## 这是什么？

Role Copilot Skills 是一组按企业角色组织的 Agent Copilot skills。

这个仓库不是把所有 prompt 平铺在一起，而是按实际岗位和团队流程来组织。每个一级目录是一个 Agent Copilot 角色容器。角色容器下面可以放一个或多个 skill 集合，真正可安装的 Codex skill 位于集合内部。

```text
角色 Copilot
-> 角色下的具体 skills
-> 项目本地规则和工具
-> 经确认的执行动作或结构化结果
```

目标是把团队里的高频流程沉淀成可复用的 AI 辅助能力，同时保留真实业务规则、现有脚本和安全边界。

## 为什么需要它？

企业团队里已经有很多稳定流程：

- HR 团队要筛简历、写候选人详情报告、准备面试问题。
- DevOps 团队要打包服务、诊断 CI 失败、整理发布说明。
- 研发团队要初始化项目上下文、开发功能、做代码审查。

通用 AI 可以帮忙，但 Agent 需要知道自己当前扮演什么角色：

- 这个角色负责什么？
- 应该收集哪些信息？
- 哪些本地文档或脚本是事实来源？
- 哪些动作必须确认？
- 最终结果应该怎么汇报？

Role Copilot Skills 就是把这些角色工作流沉淀成可安装、可复用的 skills。

## 仓库结构

```text
role-copilot-skills/
  devops-agent-copilot/
    devops-package-copilot/
  project-agent-copilot/
    project-develop-copilot/
      SKILL.md
      references/
      scripts/
      …
  hr-agent-copilot/
    hr-resume-screening-copilot/
    hr-candidate-detail-report-copilot/
    hr-interview-question-generator-copilot/
  visual-agent-copilot/
    technical-visual-companion/
```

## 当前 Skills

### DevOps Agent Copilot

[角色 README](./devops-agent-copilot/README.zh.md) | [English](./devops-agent-copilot/README.md)

| Skill | 使用场景 |
|---|---|
| `devops-package-copilot` | 用户用自然语言要求打包项目时，读取项目本地 `docs/docker-build-*.md` 规则，复用当前会话里的打包上下文，生成真实脚本命令，并调用已有打包脚本。 |

计划中的 DevOps skills：

- `devops-ci-diagnose-copilot`
- `devops-release-copilot`

### Project Agent Copilot

[Project Develop Copilot](project-agent-copilot/project-develop-copilot/README.zh.md) · [English](project-agent-copilot/project-develop-copilot/README.md) · [角色目录](project-agent-copilot/README.zh.md)

从 `project-develop-copilot` 开始。单个会话可以查找项目依据、实现变更和验证结果。已有团队时沿用原有分工。

| 工作 | 常用入口 |
| --- | --- |
| 查项目与资料 | `project-query`、`project-ingest`、[project-docs-organize (v0.2.0)](https://github.com/huajiexiewenfeng/role-copilot-skills/blob/project-develop-copilot-v0.2.0/project-agent-copilot/project-develop-copilot/project-docs-organize/SKILL.md)、`project-session-extract` |
| 实现与交付 | `project-develop`、`project-fix`、`project-review`、`project-finish` |
| 维护项目知识 | `project-init`、`llm-wiki-doctor`、`project-maintain` |
| 维护跨仓依赖 | `project-base-init`、`project-graph-candidates-scan`、`project-graph-auto-edge`、`project-graph-human-edge`、`project-graph-visualize` |
| 明确指定跨项目派工 | `project-task-dispatch` 按目标选择仅投递、等待只读结果或跟进开发与验收。 |

计划中的 Project skills：

- `project-prd-copilot`
- `project-ui-copilot`
- `project-test-copilot`
- `project-release-copilot`

### HR Agent Copilot

[角色 README](./hr-agent-copilot/README.zh.md) | [English](./hr-agent-copilot/README.md)

| Skill | 使用场景 |
|---|---|
| `hr-resume-screening-copilot` | 根据 JD 对简历做第一轮筛选、排序和 100 分制评分。 |
| `hr-candidate-detail-report-copilot` | 输出候选人明细报告，解释得分原因、优势、短板、风险点和面试验证点。 |
| `hr-interview-question-generator-copilot` | 为候选人生成定制化面试题、参考答案要点、追问和弱回答信号。 |

### Visual Agent Copilot

[角色 README](./visual-agent-copilot/README.zh.md) | [English](./visual-agent-copilot/README.md)

| Skill | 使用场景 |
|---|---|
| `technical-visual-companion` | 将已确认技术方案转化为一份经过离线、响应式和浏览器验收的 Visual Companion HTML。 |

## 安装

安装单个 skill：

```bash
npx skills add huajiexiewenfeng/role-copilot-skills/devops-agent-copilot/devops-package-copilot
```

安装一个 HR skill：

```bash
npx skills add huajiexiewenfeng/role-copilot-skills/hr-agent-copilot/hr-resume-screening-copilot
```

安装完整的 [Project Develop Copilot](project-agent-copilot/project-develop-copilot/README.zh.md#安装)，保留子 Skill 和共享资料。

安装 Visual Companion skill：

```bash
npx skills add huajiexiewenfeng/role-copilot-skills/visual-agent-copilot/technical-visual-companion
```

本地开发时，在仓库根目录执行：

```bash
npx skills add .
```

安装后重启 Codex 或你的 Agent Runtime，让 skill 被重新发现。

## 使用示例

自然地使用 DevOps 打包 skill：

```text
打包 smart-go-file 项目，路径 D:\workspace\drone\develop\smartghub\drone-cloud-api，版本 v1.3.0
```

```text
再打一次
```

```text
这次打 dock-api
```

```text
换成 v1.3.1 再打一次
```

把已确认技术方案生成视觉说明：

```text
把这份已确认的部署方案生成一个静态 HTML，自动选择最合适的图。
```

skill 会读取项目本地打包文档：

```text
<project-root>/docs/docker-build-*.md
```

它不会猜测打包参数。真实命令必须来自项目文档。

## 设计原则

- **先有角色，再有 skill**：按企业角色组织能力，例如 DevOps、HR。
- **一个 skill 解决一个高频流程**：避免做成泛泛的大 prompt。
- **项目文档是事实来源**：Agent 读取本地文档，不猜命令。
- **复用会话上下文**：同一个打包 session 里，不把重复操作变成问卷。
- **高风险动作必须确认**：首次执行、切换项目、release、deploy、push、删除等动作需要确认。
- **不替代已有脚本**：skill 负责编排现有工具和脚本，不重写已有流程。
- **输出结构化**：结果要方便交接、审计，也方便后续 skill 复用。

## 项目状态

当前仓库处于早期阶段。

第一颗已实现的 skill 是 `devops-package-copilot`。它面向已有本地打包脚本和 `docs/docker-build-*.md` 文档的企业项目，负责把自然语言打包请求转换为真实、可执行的脚本命令。

后续会继续补充 CI 诊断、发布助手，以及更多角色型 Copilot skills。
