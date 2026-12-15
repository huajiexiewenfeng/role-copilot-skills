# PDC technical reference

[Back to Project Develop Copilot](README.md)

## Document discovery and organization

Use [project-docs-organize (v0.2.0)](https://github.com/huajiexiewenfeng/role-copilot-skills/blob/project-develop-copilot-v0.2.0/project-agent-copilot/project-develop-copilot/project-docs-organize/SKILL.md) for an active request to discover/collect scattered project documents. Typical requests:

- “Only scan the project documents and list candidates.” Scan writes nothing, even without Wiki.
- “Organize project documents into Wiki; preserve originals.” Text gets summaries and source navigation; PDF/Office get paths and reading status, not extracted knowledge.
- “Continue batch 20261029-001.” Reconcile actual sources and proxies, refresh changes and resume missing steps without duplicate identities.
- “Move only docs/guide.md, its listed flow.svg and necessary Markdown references.” Review the exact source/target/hash/link impact and matching authorization first. Fixed entries, collisions and complex/code references remain in place.

A single-source import still uses project-ingest; lookup uses project-query. Default organize preserves original paths/bytes and does not change ordinary ingest defaults. These are source-tree capabilities, not a claim of global installation or measured RSI benefit.

## LLM Wiki Doctor And Validators

Installing this collection includes `llm-wiki-doctor`, `scripts/llm_wiki_doctor.py`, tests, and consuming-project scaffold templates under `assets/llm-wiki-doctor-scaffold/`. `project-init` installs the vendored doctor into a business project's `.llm-wiki/tools/` directory and offers pre-commit / CI workflow files for that project.

The current validators focus on machine-checkable hygiene:

- `orphan-design-doc`: design, requirement, bug, or plan documents outside `.llm-wiki` should either be registered as a source or explicitly ignored.
- `missing-graph-evidence`: docs that mention known project ids should carry a Project Graph Evidence / Gaps block when cross-project reasoning is involved.
- `unresolved-project-id`: project ids are matched only against configured registry names and aliases, with word-boundary style matching and warning-level behavior.
- `invalid-edge-id`, `dangling-cross-ref`, `duplicate-edge-fingerprint`, and `leaked-local-path`: deterministic ERROR checks for CI/pre-commit/project-finish.
- `missing-module-context` and `incomplete-module-context`: WARN when root Maven modules lack `.llm-wiki/modules/<module>/` scoped context coverage or standard files.
- `thin-module-context` and `missing-module-evidence`: WARN when the module directory exists but still contains placeholder/thin content or lacks source anchors.
- `contradictory-module-context`: ERROR when the module index claims ready/source-backed context that the module files or content do not support.
- `missing-origin`, `missing-source-refs`, `missing-verified-commit`, `freshness-expired`, `unreachable-verified-commit`, `stale-source-anchor`, `coarse-stale-source-anchor`, `unverifiable-anchor`, `suspicious-confidence`, and `unresolved-dirty-capture`: anti-corruption checks that keep stale or dirty-captured wiki knowledge from being treated as current source-backed fact.
- `missing-edge-detail-id`, `invalid-edge-detail-id`, and `duplicated-edge-detail-fact`: edge detail checks that keep Project Graph detail pages linked to a canonical edge instead of becoming a second source of truth.

The expected rollout posture is P0 blocking in local pre-commit and CI for structural errors via `validate --phase normal`, while `project-finish` runs `validate --phase finish` before archiving handoff state. `report` and `score` stay advisory and Chinese-first. See [Doctor CLI](scripts/README.llm-wiki-doctor.md) for commands, configuration, and scaffold examples.

## Historical Session Extraction

Use `project-session-extract` when a teammate already discussed useful project context with an AI assistant. The copilot first produces a brief candidate list, lets the user choose what to keep, drafts a Session Digest, and writes it only after confirmation.

Session Digests are recall context by default. They do not update requirements, bugs, Flow Records, dashboard, scope, or project truth. Selected digest items enter the lifecycle only through explicit Lifecycle Promotion. Raw transcripts are not copied by default.

## Read-Only Project Query

Use `project-query` when the user wants to discuss the project from its `.llm-wiki` without starting implementation. Typical prompts include:

```text
Based on this project's llm wiki, find the requirements and development notes related to payment callback. Do not develop yet; let's discuss first.
Find the related requirement docs, bug notes, and previous decisions for notification retries.
What does the project wiki say about this module and its current risks?
What APIs or integration points exist for this feature, and how should they be called?
这个项目里面，大疆 API 适配，直播相关的内容有哪些？如何通过 API 调用
```

For "what exists here" or "how do I call this API" questions, `project-query` should recover `.llm-wiki` evidence first, then inspect source code only to verify current endpoints, topics, service behavior, or examples. Do not route these questions directly to implementation, debugging, or review unless the user explicitly asks to change, fix, or assess code.

The expected response is a Project Context Pack:

- Answer
- Relevant requirements, bugs, source proxies, artifacts, and working-context pages
- Evidence vs inference
- Confidence and missing or stale context
- Possible next routes, such as ingesting missing docs, creating a Change Brief, creating a Bug Brief, starting review, or running Lifecycle Quality Review

`project-query` is different from `lightweight-answer`: it actively searches project `.llm-wiki` and assembles evidence. It is also different from full lifecycle work: it stays read-only unless the user explicitly asks to continue into development, fixing, ingest, review, or skill evolution.

## Project Graph And Cross-Project Refs

Project Graph is a `.llm-wiki` evidence lifecycle with three explicit maintenance child skills plus one deterministic visualization child skill. `project-init` creates `project-graph/edges.md`, `project-graph/candidates.md`, `project-graph/proposals.md`, `project-graph/scan-report.md`, and pin-only `cross-refs/index.md` for business projects; `project-base-init` creates only the independent Base Graph structure for catalog and overview coordination; `project-query` uses pin -> edge -> candidate/proposal lookup for read-only questions like "which service owns this topic"; `project-develop` records source-verified external dependencies in Change Briefs; `project-fix` records external findings in Bug Briefs; `project-maintain` audits and repairs graph consistency.

Project Graph maintenance skills:

- `project-graph-candidates-scan`: scan the current project and maintain candidates.
- `project-graph-auto-edge`: resolve candidates into proposals through Base Graph and source evidence.
- `project-graph-human-edge`: accept, reject, or manually register confirmed edges and cross-ref pins.
- `project-graph-visualize`: mechanically generate and validate `<base-root>/.llm-wiki/base-graph/graph.html` from an initialized Base Graph.

Facts live only in `project-graph/edges.md` after human confirmation. `cross-refs/index.md` is a pin layer that references `edge_id`; local paths live in ignored registry files. Remote project wiki and source are read-only by default.

## Context Model

The shared project context layer is `.llm-wiki`:

```text
.llm-wiki/
  index.md
  log.md
  AGENTS.md
  ingest/
  sources/
  requirements/
  bugs/
  working-context/
  modules/
  artifacts/
  cross-refs/
  project-graph/
  dashboard/
  handoff/
  session-digests/
  migration/
  registry.local.json   (gitignored, local paths only)
```

The wiki is the internalized project subset of the LLM Wiki idea: an index and summary layer, not a replacement for source files, PRDs, issues, design docs, tests, or code. It records where important material is, what it means, which module or requirement it relates to, and what gaps remain.

Use `working-context/` only for complex or cross-module work that needs active scopes, read-only scopes, excluded scopes, contracts, escalation, and verification to stay together.

Legacy `docs/ai-coding/` directories are migration sources. New project context should be written to `.llm-wiki`.

## Glossary

| Term | Short meaning | Main file | Similar concept |
|---|---|---|---|
| Change Brief / Bug Brief | Requirement or bug lifecycle page maintained by the agent. | `requirements/`, `bugs/`, `references/change-brief.md`, `references/bug-brief.md` | mini-RFC / bug report |
| Flow Record | Evidence-backed lifecycle status rows for one deliverable. | `references/flow-record.md` | lifecycle status + evidence index |
| Session Digest | Confirmed summary of historical chat/session context; recall context by default. | `session-digests/`, `references/session-digest.md` | conversation digest |
| Scoped Working Context | Active/read-only/candidate/excluded context for complex or cross-module work. | `working-context/`, `references/scoped-working-context.md` | monorepo sparse context |
| Lifecycle Gate | Lightweight checkpoint before a risky lifecycle transition. | `references/lifecycle-gates.md` | readiness checklist |
| Project Graph edge | Verified or draft cross-project relationship fact. | `project-graph/edges.md`, `references/project-graph.md` | service dependency edge |
| candidate | Suspected cross-project relationship that is not yet a fact. | `project-graph/candidates.md` | discovery finding |
| proposal | Human-review queue row generated from a candidate before it becomes a confirmed edge. | `project-graph/proposals.md` | auto-edge review item |
| pin | Team navigation bookmark that references an `edge_id`; it stores no facts. | `cross-refs/index.md` | curated link |
| fingerprint | Stable de-duplication key for graph edges or candidates. | `references/project-graph.md` | relationship identity key |
| verification_status / derived staleness | Verification level stored on an edge; freshness derived from `last_verified`. | `project-graph/edges.md`, `references/cross-project-refs.md` | contract confidence / freshness |
| registry.local.json | Local-only project path resolver; must be gitignored. | `.llm-wiki/registry.local.json` | local workspace mapping |
| cross-project boundary check | Read-only remote evidence check under Context Recovery / External Bridge rules. | `references/cross-project-refs.md` | remote evidence access guard |
| Base Graph | Optional machine-level registry plus architecture overview/catalog for large cross-service discussions. | `references/base-graph.md` | platform graph overview |

## Project Graph Quick Use

- Ask “这个接口/topic/配置/回调对面是谁” to query pins, edges, candidates, and read-only remote evidence.
- Ask “帮我登记这个跨项目调用” or “确认这个 proposal” to run `project-graph-human-edge`; human edge writes update `edges.md` and upsert `cross-refs/index.md` by default.
- Ask “扫一下未登记上下游” or “做一次 project-graph candidates.md 的扫描” to run `project-graph-candidates-scan`.
- Ask “通过 base-graph 找到对应项目，生成 edge proposal” to run `project-graph-auto-edge`.
- Ask “生成 / 刷新 Project Graph 可视化” to run `project-graph-visualize`; it only writes the standalone Base Graph HTML artifact.
- Ask "initialize this Base Graph repository" to run `project-base-init`; use ordinary `project-init` only for business project repositories.
- Base Graph is optional and discovered through `LLM_WIKI_BASE_GRAPH_PATH` or `~/.llm-wiki/base-graph.local.json`.
- Base Graph `registry.local.json` is a local-config exception; business-project sessions may write it after confirmation, but must not write Base tracked files such as `overview.md`, `project-catalog.md`, `decisions/`, or `handoff/`.
- `~/.llm-wiki/registry.json` is legacy read-only compatibility. New implementations should not create or prefer it.
