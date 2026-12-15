---
name: project-develop
description: Use when developing or changing a project requirement, feature, API/protocol behavior, or code path with project-local context; use before implementation whenever a change needs a requirement/doc anchor, scoped context, acceptance criteria, or `.llm-wiki` Flow Record.
---

# Project Develop

## Purpose

Clarify a scoped requirement, plan where needed and implement only with execution authority.

This skill owns the requirement/feature development stage. It does not own top-level routing, bug diagnosis, final finish sync, or merge-readiness review.

## When to Use

Use when the user asks to:

- discuss, clarify, plan, or implement a feature or requirement
- turn PRD/design/source material into scoped project work
- create or update a Change Brief
- bridge to brainstorming, writing-plans, TDD, or executing-plans after project context is scoped
- continue requirement work already represented by a Change Brief or working-context

## When Not to Use

- Do not use for lightweight design discussion when the user explicitly says not to save or implement.
- Do not use for bug symptoms, logs, failed tests, or regressions; use `project-fix`.
- Do not use for final status sync after implementation; use `project-finish`.
- Do not use for findings-first review; use `project-review`.

## Owned Gates

- Context Recovery Gate
- Lifecycle Anchor Gate for Change Brief creation/resume when routed here
- Work Definition Gate
- Scope Lock Gate
- External Bridge Gate

## Initialization Gate

Read-only intent takes precedence over the bootstrap rules and state-writing steps below. For a query, discussion, diagnosis, or review that does not authorize file/state changes, use existing evidence and return findings in the conversation; do not initialize Wiki, create lifecycle records, or run write-producing steps. Missing Wiki is not authorization: report the missing context and continue source-based work within scope when useful, without claiming Wiki-backed results. If the requested Wiki-only check cannot run, explain that limitation and offer initialization; do not initialize automatically. Apply the remaining bootstrap workflow only to authorized state-changing work, including an existing user-approved lifecycle that covers those writes. Preserve the established owner and scope; a supplemental question does not cancel previously authorized work.

If authorization covers only a local discussion note or design HTML, stay with that file and return before bootstrap. Sharing, importing or indexing it and creating formal project artifacts require separate scope.

On direct invocation or resume, complete eligible [local changes](../references/lifecycle-gates.md#local-changes) through verification and return before bootstrap.

For formal work, run after resolving the root and before creating lifecycle state or editing code.

- `wiki_required: true`
- `on_missing_wiki: route project-init`
- `direct_invocation_missing_wiki: dispatch-project-init`
- When directly invoked and no parent router is active, treat the bootstrap handoff as an internal routing message, not a terminal user-facing response.
- Unless an explicit no-write constraint or root-confidence check requires confirmation, continue through `project-init` in the same turn, consume its return handoff, and resume only at a supported next gate.
- `pending_primary_stage: project-develop`
- Preserve the user's original request as `pending_intent`.
- If `<project_root>/.llm-wiki/` is absent, stop and return a Context Handoff to `project-init`; resume only after the router receives initialization readiness and a supported next gate.
- Do not create a partial `.llm-wiki/`, Change Brief, working-context, plan, or code change inside this child as a substitute for initialization.

On the missing-wiki branch, emit this minimal handoff:

```text
bootstrap_handoff:
  project_root: <resolved project root>
  pending_intent: <preserved user request>
  pending_primary_stage: project-develop
  requested_stage_or_bridge: project-init
  bootstrap_mode: automatic-minimal
  current_gate: Initialization Gate
```

## Branch Policy

Follow the shared [branch policy](../references/branch-policy.md) before Git development or fix writes. Derive the stage, base/working branch and target/back-sync from applicable project evidence; check authorization and dirty scope. Reuse verified decisions and existing authorization; clarify only gaps that affect the write.

## Required First Check

1. Resolve project root.
2. Run the Initialization Gate, including the local check. Return on the local path before the formal steps below.
3. Resolve optional shared references from `../references/` or local `references/`. If `change-brief.md` or `flow-record.md` is missing, continue in degraded mode using the minimum rules in this skill; report the missing deep references, keep the Change Brief and Flow Record conservative, and do not invent unsupported lifecycle facts.
4. Confirm this is full lifecycle requirement work, not lightweight-answer.
5. For formal edits, choose the documentation anchor below. Honor explicit throwaway or exploratory scope.
6. Create or resume Change Brief in `.llm-wiki/requirements/<change-id>.md`.
7. Recover relevant `.llm-wiki`, source proxies, modules, and working-context.
8. If the task requires locating or verifying a dependency, ownership boundary, or contract across services or repositories, check Project Graph pins/edges/candidates and perform the cross-project boundary check before relying on external contract behavior. Do not trigger on protocol keywords alone.
9. Identify active, read-only, candidate, and excluded scopes before planning or implementation.
10. Before writing any execution plan, verify the Change Brief exists, contains `flow_id`, acceptance criteria, scope, non-goals, and a `## Flow Record` table. If it does not, create or update the Change Brief first.


## Lifecycle Anchor Gate

Independent [local changes](../references/lifecycle-gates.md#local-changes) use delivery evidence and return before this gate. For formal changes to production code, tests, configuration, behavior or contracts, the Change Brief records:

- why the change exists
- what changes
- what does not change
- acceptance criteria
- active scope
- verification plan
- Flow Record

A small diff or a request to hurry cannot waive a required anchor.

## Change Brief Selection

[Match existing records](../references/flow-record.md#matching-existing-records) before creating a Brief.

- Same active goal and acceptance boundary — continue the existing Brief and `flow_id`. Append only changed facts, decisions and evidence. A commit, new test or rewording alone does not split a flow.
- A new public contract, independent acceptance, compatibility obligation or separately tracked risk warrants its own Brief unless already covered by the confirmed flow.
- For an independently deliverable part of a parent requirement, create a child Brief with `parent_flow_id`. Otherwise create a separate Brief and link related work. Preserve prior outcomes.

Create or update a working-context document before implementation when:

- the change touches multiple files
- TDD steps are needed
- the change affects protocol/API compatibility
- the change has important non-goals
- verification may be blocked or staged

A small formal change may keep its plan inside the required Brief and Flow Record.

## Core Process

Read as needed:

- `../references/north-star.md`
- `../references/lifecycle-gates.md`
- `../references/change-brief.md`
- `../references/project-graph.md`
- `../references/cross-project-refs.md`
- `../references/base-graph.md`
- `../references/flow-record.md`
- `../references/session-digest.md`
- `../references/scoped-working-context.md`
- `../references/tool-bridge.md`
- `../references/superpowers-bridge.md`
- `../references/templates.md`

Reference availability policy:

- Shared references are deep references, not startup requirements.
- Do not stop solely because `../references/` is missing.
- In degraded mode, require a minimal Change Brief anchor before code edits: why, what changes, non-goals, active scope, acceptance, verification plan, and `flow_id`.
- If detailed templates are unavailable, write compact Markdown sections instead of blocking the work.

Authority order:

1. User's current request and explicit decisions.
2. Source code, tests, configuration, build files, and runtime evidence.
3. Original requirement sources such as PRD, issue, design doc, meeting notes, URL, PDF, Word, or Markdown.
4. `.llm-wiki` index and summaries.
5. Legacy `docs/ai-coding` or generated AI docs.

When Session Digests exist for the active discussion, treat them as recall context first. Use them to recover prior requirement discussion, design choices, acceptance criteria, scope decisions, and plan candidates, but do not treat them as source evidence or project truth unless selected items were explicitly promoted through Lifecycle Promotion.

## Project Coding Standards

As part of Context Recovery, use the intended change and active project scope to identify which project conventions could affect the design, plan or implementation. Check the project entry `.llm-wiki/project/coding-standards.md` and read the applicable sections and any authoritative references they link. Recheck applicability when the scope changes. Unrelated sections, read-only quick answers and tasks without a relevant rule do not need a policy sweep.

Before choosing a design or handing off implementation, cite the source page and section, identify the applicable rule, and record the specific decision it shaped in the existing Change Brief or design. Carry the evidence in the Context Handoff when another stage will execute it. A checked box or a link alone does not establish a decision. If the page or relevant source is absent, unreadable, provisional or unclear, record the actual gap and any decision that still needs confirmation. Do not infer a project rule from a placeholder or treat a missing rule as evidence of compliance.

## Anti-Corruption Evidence Rule

Before using a wiki knowledge unit to shape implementation, require it to be source-backed, fresh, directly relevant, and free of unresolved dirty capture. Treat `freshness-expired`, `stale-source-anchor`, `coarse-stale-source-anchor`, `missing-verified-commit`, `unreachable-verified-commit`, `unverifiable-anchor`, `dirty_at_capture`, and `needs_commit_resolution` as clue-only signals.

Do not implement from stale, provisional, wiki-checked, or dirty-captured content. Re-read current source, tests, configuration, or runtime evidence before making implementation decisions. If the user accepts a stale or provisional assumption, record it as an explicit risk, not verified truth.

Workflow:

1. Resolve project root and output language when relevant.
2. Search existing Change Briefs, working-context pages, artifacts, and source indexes for a matching `flow_id`.
3. Search `.llm-wiki/session-digests/` entries for related recall context. Use promoted digest items as evidence only when promotion is explicitly recorded.
4. Create or resume Change Brief.
5. Run Context Recovery Gate before brainstorming, planning, or implementation, including the scoped [Project Coding Standards](#project-coding-standards) check before making design decisions.
6. If the requirement crosses service/project boundaries, check Project Graph evidence in order: `.llm-wiki/cross-refs/index.md` pin -> `.llm-wiki/project-graph/edges.md` -> `.llm-wiki/project-graph/candidates.md`.
   - If a pin matches, follow `edge_id`; do not treat pin fields as contract facts.
   - If only a candidate matches, it is a clue only; perform source verification before using it for an implementation decision.
   - If no edge or candidate exists, suggest manual registration via `project-maintain graph-register` only after the contract evidence is clear enough.
   - If a registry mapping is missing, ask for the local path. With Base Graph available, write Base Graph `.llm-wiki/registry.local.json` after confirmation; without Base, write only current project `.llm-wiki/registry.local.json`.
   - Before reading remote wiki or source, output a cross-project boundary check with `scope: read-only`.
   - If implementation depends on the remote contract, use `verification_required: source`.
   - Use an external edge for implementation decisions only when it is `source-verified`, not stale, and directly relevant to the requirement. If it is stale, `wiki-checked`, `draft`, `blocked`, or candidate-only, re-verify source or treat it as risk.
   - Do not base implementation decisions on `wiki-checked`, `draft`, stale, blocked, or candidate-only evidence.
   - Record remote evidence in the Change Brief `## External Dependencies` section with `project_id`, `edge_id`, dependency, verification status, required contract, implementation impact, and handoff.
   - If Base Graph is discoverable and the requirement is large or cross-service, read Base `base-graph/overview.md` and `base-graph/project-catalog.md` as read-only discussion context before decomposition.
   - Generate Base Handoff/update suggestions when architecture overview or catalog should change; do not write Base tracked files from a business-project session.
7. Recover the scoped context and surface material gaps.
8. Run Work Definition Gate before implementation planning.
9. Clarify only material open requirements. Carry forward confirmed decisions and acceptance criteria.
10. Use brainstorming after scoped context recovery when tradeoffs or acceptance behavior need discussion; treat it as a discussion/design method only, and keep durable project outputs in `.llm-wiki` unless the user explicitly requests Superpowers artifacts.
11. Capture an OpenSpec-style change summary even when no OpenSpec tool is installed.
12. Create or update the Change Brief Flow Record so the source/design document, execution plan, development, testing, and archive steps can be tracked on the dashboard.
13. If a candidate Flow Record match exists, ask one confirmation question before reusing it.
14. Do not create `.llm-wiki/working-context/*execution-plan*.md` until the Change Brief exists and links to the same `flow_id`.
15. If planning reveals a new scope or child deliverable, resolve scope and authorization first. Create the required child Change Brief with `parent_flow_id` before writing its execution plan.
16. Do not enter implementation planning until requirement summary, acceptance criteria, active scope, non-goals, and required source-verified external contracts are confirmed or accepted as assumptions.
17. Inherit or transfer context under the [handoff rules](../references/lifecycle-gates.md#handoff-rules). Choose [testing and verification](../references/superpowers-bridge.md#testing-and-verification) per task before editing.
18. Run Scope Lock Gate before implementation.
19. Check [execution authority](../references/lifecycle-gates.md#execution-authority). In frontier, continue an authorized assignment without asking again. Preserve required approvals. Plan or design approval alone does not authorize edits.
20. Fold changes into the existing Change Brief and working context as required.
21. Return material results, evidence, risks, blockers and next action.

## Mode / Entry Selection

| Mode | Use when |
|---|---|
| `requirement-discussion` | user wants to discuss or clarify before planning |
| `plan-confirmation` | requirement is clarified and a plan should be written or confirmed |
| `execution-handoff` | implementation is authorized, context locked and applicable approvals satisfied |
| `scope-escalation` | implementation needs candidate or excluded scope |
| `resume-change` | an existing Change Brief or working-context should continue |

## Inputs

- user request and explicit decisions
- Change Brief
- PRD/design/source proxy
- `.llm-wiki/README.md` and `.llm-wiki/index.md` when present, modules, ingest index, requirements, working-context
- active/read-only/candidate/excluded scopes
- acceptance criteria and non-goals

## Outputs

- requirement summary
- acceptance criteria
- active sources
- related Session Digests when used
- external dependencies and verification status when cross-project refs are involved
- active, read-only, candidate, and excluded scopes
- non-goals and constraints
- open questions
- OpenSpec-style change summary
- Flow Record status updates
- flow_id reused or created
- Context and return fields when a separate handoff is required
- recommendation: continue discussion, write plan, implement, finish, or review

## Context Handoff

Inherit the verified scope and applicable standards. Use this template only where an independent handoff needs it.

```markdown
## Context Handoff

- lifecycle_session:
- user_intent:
- active_sources:
- applicable_project_standards: <source section, rule and design decision, or a relevant gap>
- active_scope:
- read_only_scope:
- candidate_scope:
- excluded_scope:
- current_gate:
- requested_stage_or_bridge:
- constraints:
```

## Return Handoff

Merge changes into the existing task. Use this template only where required.

```markdown
## Return Handoff

- stage_or_bridge_used: project-develop
- result_summary:
- changed_assumptions:
- recommended_scope_changes:
- artifacts:
- verification_notes:
- external_dependencies:
- lifecycle_updates_needed:
- next_gate:
```

OpenSpec-style summary:

```text
Change:
Why:
Acceptance criteria:
Active sources:
External dependencies:
Active scopes:
Out of scope:
Plan:
Risks:
Verification:
```

Map this summary into the Change Brief and Flow Record. Do not create a separate OpenSpec directory or OpenSpec change unless the repository already uses OpenSpec and the user explicitly asks to operate that toolchain. If this work later needs continuation or archive evidence, prepare the final project handoff under `.llm-wiki/handoff/` through `project-finish`.

## Team-Shared Wiki Rules

`.llm-wiki` is a team-shared project knowledge base, not a workstation scratchpad. When writing requirement, design, working-context, source, index, manifest, or module pages under `.llm-wiki`:

- Use project-relative or `.llm-wiki`-relative paths, such as `../sources/proxies/<batch-id>/<source>.md`, `../modules/<module>/context.md`, or `../../dji-dock3-adapter/...`.
- Do not write workstation-specific absolute paths such as `C:\Users\...`, `D:\workspace\...`, `/Users/...`, or `/home/...` into durable `.llm-wiki` pages.
- For external local files used as evidence, ingest or summarize them through project-ingest first, then cite the wiki-local proxy/original path. If they are only inspected temporarily, describe them as temporary local references and do not persist their absolute paths.
- Do not create new durable requirement/design artifacts under `docs/superpowers/` unless the user explicitly asks for Superpowers output or the repository has an active team convention to keep that feature's source artifacts there.
- If a source exists both in the original repository path and under `.llm-wiki/sources/originals/`, prefer the wiki-local source path when writing team-shared wiki pages; use original paths only as transient investigation context.

## Brainstorming Override

When bridging to brainstorming, project-develop owns durable project outputs. Brainstorming may shape questions, tradeoff analysis, and design review, but its generic instruction to write validated specs under `docs/superpowers/specs/` is overridden unless the user explicitly requested a Superpowers spec or the repository has an active team convention for that feature. In the normal project-local workflow, write requirement and design results to `.llm-wiki/requirements/<change-id>.md`, and create `.llm-wiki/working-context/<change-id>.md` when broader implementation context is needed.

## Boundaries

- Do not pull all services in a monorepo into context by default.
- Do not use candidate or excluded modules as write scopes.
- Evidence can justify proposing a wider scope. Obtain authorization before expanding it.
- Do not let an execution plan be the first durable artifact for a requirement; the Change Brief comes first.
- Do not create an execution plan for a candidate scope that has become active without first adding or updating its parent or child Change Brief.
- Do not update legacy `docs/ai-coding` unless explicitly asked.
- Do not copy secrets or long original content into `.llm-wiki`.
- Begin production edits only after context recovery, required planning and execution authorization.
- Do not generate or require codegraph unless scope is ambiguous, cross-module impact is complex, or the user asks for it.
- Do not force full brainstorming/spec output for every feature. In project-local `.llm-wiki` workflows, do not inherit brainstorming's default `docs/superpowers/specs/` output path.
- Do not edit remote project wiki, source, config, or registry during cross-project evidence gathering. Generate a context handoff if remote project changes are needed.

## Common Mistakes

- Starting implementation during clarification.
- Starting code changes for a small API/protocol gap without first choosing whether to update an existing Change Brief, create a new Change Brief, or create a child Change Brief.
- Creating plans without linking them to Change Brief.
- Creating execution plans without first creating the requirement/Change Brief page.
- Treating a newly added implementation scope as "just part of the plan" instead of giving it a parent-linked child Flow Record.
- Letting brainstorming or writing-plans choose project scope from scratch.
- Letting brainstorming write new durable docs under `docs/superpowers/` when the project target is `.llm-wiki`.
- Persisting local workstation absolute paths in `.llm-wiki` requirement, source, module, or working-context pages.
- Treating a plan or new evidence as authorization to expand scope.
- Treating lightweight design discussion as full lifecycle.
- Making implementation decisions from `wiki-checked` external evidence when the remote contract needs source verification.
- Losing new evidence or scope changes when returning to the owning task.
