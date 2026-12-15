# Project Develop Copilot

**Give Codex the project context it needs before it makes a change.** PDC traces a request back to decisions, code and callers, checks what the current task allows, and helps verify the result.

[简体中文](README.zh.md) · [Install](#install) · [First task](#first-task) · [Skill directory](#skill-directory) · [Reference](REFERENCE.md)

![PDC checks decisions, code and tests to find the cause, scope a fix and verify it.](assets/pdc-flow.svg)

> **“The order page shows a dash for a refund of zero. Did the API omit the value, or did the UI treat zero as missing? Investigate first. Leave the files alone.”**

[Follow the investigation and fix](#first-task).

| Evidence | What it tells you |
| --- | --- |
| One API response contains `refundAmount: 0`. | This response includes a numeric zero. Other API versions remain unverified. |
| The view uses `amount \|\| '—'`. | The fallback also catches zero. Start with the formatter and its callers. |
| Existing tests cover a missing field, `null` and positive values. | A passing suite leaves the reported case open. Check zero, missing values and a normal amount. |

You can do this in a single Codex conversation. A Wiki, a team and prior knowledge of the individual skills are all optional.

## Install

1. Download the [PDC v0.2.0 ZIP](https://github.com/huajiexiewenfeng/role-copilot-skills/releases/download/project-develop-copilot-v0.2.0/project-develop-copilot-v0.2.0.zip) and its [SHA-256 checksum](https://github.com/huajiexiewenfeng/role-copilot-skills/releases/download/project-develop-copilot-v0.2.0/project-develop-copilot-v0.2.0.zip.sha256). Verify the archive and extract it. The archive contains only PDC.
2. Place the entire `project-develop-copilot/` directory under `$CODEX_HOME/skills/`. If `CODEX_HOME` is unset, use `.codex/skills/` in your home directory. Check for an existing installation and back up local edits before replacing it.
3. Open a new conversation and look for `$project-develop-copilot`. Check for this layout.

```text
skills/project-develop-copilot/
├── SKILL.md
├── project-query/SKILL.md
├── project-fix/SKILL.md
├── references/
├── scripts/
└── …
```

Installing from source? Copy the whole `project-agent-copilot/project-develop-copilot/` directory so the child skills can find their shared resources.

> The archive for [v0.2.0](https://github.com/huajiexiewenfeng/role-copilot-skills/releases/tag/project-develop-copilot-v0.2.0) includes `project-docs-organize`. For the same skills from source, check out that tag. The local change, evidence reuse and completion rules below include unreleased work.

## First task

Replace the field and page names with ones in your repository. Try the first request on its own.

**1 · Trace the behavior**

> `$project-develop-copilot` Trace the refund amount from the API to the order page. Show file locations, relevant tests and open questions. Read only.

In this example the API returned `0`. The page treated it as a missing amount and displayed a dash.

When available, PDC uses the project Wiki to locate prior decisions, then checks current code, configuration and tests. With no Wiki, it can still investigate from source. It should flag missing evidence such as the response from production.

**2 · Authorize a focused fix**

> Change only the order page. Show 0 for zero and a dash for missing amounts. Keep the API unchanged. Verify the fix and tell me what changed.

After the fix, zero displays as `0` and missing amounts still show `—`. All four tests passed, including the new zero-value regression test.

A bounded fix can finish after focused verification. A change to a shared format, service contract or permission needs a fresh look at scope. Existing tracked work keeps its original record.

**3 · Check readiness**

> Review the diff against the original requirement. Which cases do the tests prove? Check the remaining gaps.

On a tracked change, `project-finish` records verified outcomes and open questions so another contributor can pick up the work without replaying the conversation.

## Skill directory

Start with the [main skill](SKILL.md) and describe the outcome, or choose a specific entry point.

| Goal | Skills |
| --- | --- |
| Find callers, decisions and supporting evidence | [project-query](project-query/SKILL.md) |
| Build a feature or fix a defect | [project-develop](project-develop/SKILL.md) · [project-fix](project-fix/SKILL.md) |
| Review the change and synchronize project records | [project-review](project-review/SKILL.md) · [project-finish](project-finish/SKILL.md) |
| Set up a project Wiki, import sources or distill a conversation | [project-init](project-init/SKILL.md) · [project-ingest](project-ingest/SKILL.md) · [project-session-extract](project-session-extract/SKILL.md) |
| Organize documents and check for stale knowledge | [project-docs-organize (v0.2.0)](https://github.com/huajiexiewenfeng/role-copilot-skills/blob/project-develop-copilot-v0.2.0/project-agent-copilot/project-develop-copilot/project-docs-organize/SKILL.md) · [llm-wiki-doctor](llm-wiki-doctor/SKILL.md) · [project-maintain](project-maintain/SKILL.md) |

### Project knowledge

`.llm-wiki/` holds a local index and summaries. Module notes capture long-lived decisions. Working notes capture the current scope, evidence and gaps. If an old note conflicts with the source, call out the difference and the affected versions. Read-only inquiries leave the Wiki untouched. Review the files and validation settings in [project-init](project-init/SKILL.md) before authorizing setup.

### Across repositories

To find consumers of the old refund field, check existing references and inspect source in the other repository when needed. The optional [Base Graph](references/base-graph.md) helps maintain those relationships over time.

- [Set up the index](project-base-init/SKILL.md) → [scan candidates](project-graph-candidates-scan/SKILL.md) → [propose edges](project-graph-auto-edge/SKILL.md) → [confirm relationships](project-graph-human-edge/SKILL.md) → [visualize](project-graph-visualize/SKILL.md). Candidates require confirmation before they become recorded relationships.
- To distribute work across saved Codex Projects, explicitly select [project-task-dispatch](project-task-dispatch/SKILL.md). An explicit delivery-only request stops after task creation. Read-only aggregation waits for results. Write, test and acceptance work defaults to Managed Development with a logical Manager responsible for review and acceptance.

### Working with other tools

| Tool | Role in the refund example |
| --- | --- |
| **PDC** | Identify the field contract, affected modules and acceptance criteria. Works on its own. |
| [Superpowers](references/superpowers-bridge.md) | Optionally help with debugging, test-driven development and verification. |
| [Codex Team Runtime](https://github.com/huajiexiewenfeng/codex-team-runtime) | An existing Manager owns scheduling and acceptance. Workers can use PDC locally without starting a second workflow. |

## Further reading

[Reference and glossary](REFERENCE.md) · [Project Graph](references/project-graph.md) · [Acceptance cases](references/acceptance-cases.md) · [Upgrade notes](references/upgrades/README.md) · [Team guide in Chinese](USER-GUIDE.zh.md) · [MIT license](https://github.com/huajiexiewenfeng/role-copilot-skills/blob/project-develop-copilot-v0.2.0/LICENSE)
