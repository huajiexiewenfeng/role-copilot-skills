# Lifecycle Router

The lifecycle router is the natural entry point for Project Develop Copilot. It decides whether a user request should stay lightweight or enter the full project lifecycle, then chooses one primary stage and optional secondary bridges.

The router does not solve the whole task by itself. It preserves lifecycle continuity.

## Preserve Orchestration Before Routing

Apply the root skill's Orchestration Ownership check before the decision tree or lifecycle writes. Recover the existing assignment's workflow, owner identity, verified state reference, role, and scope from authorized context. Keep one scheduling/final-acceptance owner per assignment; PDC project-local lifecycle records may coexist as execution evidence, not a second team control plane.

Membership alone does not establish task ownership. Keep an independent user request separate from team changes, evidence and acceptance. Once clear of occupancy and conflicts, return results directly to the user. A shared repository alone triggers neither team recovery nor registration. Preserve existing edits and coordinate overlapping writes before proceeding.

Manager-owned work uses PDC stages within its existing delegation contract. An existing user-authorized PDC Dispatch resumes its own manifest and logical Manager. With no established owner, ordinary project stages remain naturally routable, but a new `task-dispatch` or `project-task-dispatch` workflow requires explicit user selection of that named skill. "继续", cross-project wording, and reading a skill for review are not new dispatch activation. Resolve overlapping ownership before creating tasks, manifests, or timers; do not infer a cross-runtime handover.

## Routing Principle

```text
Every natural entry is routed.
Lightweight entries stay light.
Full entries create or resume lifecycle state.
External skills are bridges, not lifecycle owners.
Every full entry returns to finish, review, sync, or an explicit stop.
```

## First Decision: Intent and scope

Use `lightweight-answer` when the user only wants a tiny direct answer. Use `read-only-query` / `project-query` when the user wants to query project `.llm-wiki`, find related requirements, bugs, source proxies, artifacts, or assemble discussion context without starting implementation.

`No skills`, `no child skill`, and `no lifecycle` are aliases for `lightweight-answer` with `primary_stage: none`. This is a deliberate route, not a fallback failure. It means answer directly without invoking a child project skill, without invoking an external bridge, and without writing lifecycle state.

Examples:

- “这个设计文档在哪？”
- “先讨论这个 dashboard 方案，不开发。”
- “解释一下 Gate Stack 是什么。”
- “现在这个 README 大概说了什么？”

Lightweight-answer must not create Change Brief, Bug Brief, working-context, Flow Record, handoff, artifact registry rows, dashboard updates, `.llm-wiki` writes, external bridge calls, child skill calls, or code changes by default.

Before routing an authorized code write, check [local changes](lifecycle-gates.md#local-changes). Reserve `full-lifecycle` for formal development, fixes and lifecycle state changes.

## Initialization Gate

For active document scan/organization requests, resolve the mode before this gate: a scan-only request routes to project-docs-organize Scan Guard with zero writes, even without Wiki; do not initialize or create lifecycle/progress state. Authorized organize uses the normal initialization gate and preserves its original scope. Single-file import, document lookup and ordinary development do not trigger broad discovery.

Read-only intent takes precedence over the bootstrap rules and state-writing steps below. For a query, discussion, diagnosis, or review that does not authorize file/state changes, use existing evidence and return findings in the conversation; do not initialize Wiki, create lifecycle records, or run write-producing steps. Missing Wiki is not authorization: report the missing context and continue source-based work within scope when useful, without claiming Wiki-backed results. If the requested Wiki-only check cannot run, explain that limitation and offer initialization; do not initialize automatically. Apply the remaining bootstrap workflow only to authorized state-changing work, including an existing user-approved lifecycle that covers those writes. Preserve the established owner and scope; a supplemental question does not cancel previously authorized work.

On direct entry or resume, finish eligible [local changes](lifecycle-gates.md#local-changes) with verification and return before bootstrap.

After the routing decision selects a business-project stage, resolve the project root and apply this bootstrap contract before invoking the pending stage and before creating or resuming lifecycle state:

- `wiki_required_for: full-lifecycle-or-wiki-backed`
- `on_missing_wiki: route project-init`
- `excluded_mode: lightweight-answer`
- `missing_wiki_bootstrap_mode: automatic-minimal`
- `explicit_no_write_missing_wiki: confirm-before-init`
- Preserve the user's real goal as `pending_intent` and the selected stage as `pending_primary_stage`.
- If `<project_root>/.llm-wiki/` is absent, hand off to `project-init` first with `bootstrap_mode: automatic-minimal`. Do not let the pending child create a partial wiki or its own lifecycle record as a substitute for initialization.
- Automatic minimal bootstrap writes only under `<project_root>/.llm-wiki/**` and defers `.gitignore`, `.pre-commit-config.yaml`, and `.github/workflows/llm-wiki-doctor.yml`.
- Because the wiki does not exist yet, keep the routing handoff in memory and pass it through the `project-init` Context Handoff. Persist it only after the standard wiki exists.
- After init returns, use `initialization_level`, readiness evidence, and `next_gate` to decide whether to resume, complete scoped context, or stop with a limitation. Do not automatically enter implementation from a Level 1 or Level 2 skeleton.
- Explicit `project-init` and `project-base-init` requests bypass this check because they are bootstrap routes. `lightweight-answer` never triggers it.
- The read-only intent guard applies even without an explicit no-write phrase; preserve the question and report evidence limitations rather than bootstrapping.
- Source-only questions stay `lightweight-answer`. A clearly source/diff-only `quick-diff-review` may run without a wiki, but it must not claim lifecycle or wiki integrity.

## Routing Table

| User signal | Primary route | Notes |
|---|---|---|
| asks where a single file/doc is | lightweight-answer | Tiny read-only lookup. |
| asks to query project `.llm-wiki`, find related requirements/docs/bugs/artifacts, or assemble discussion context | `project-query` | Read-only project wiki query; no lifecycle session by default. |
| asks which service owns an interface/topic/client, or asks for cross-service contract evidence without requesting a change | `project-query` | Cross-project lookup through Project Graph pins/edges/candidates; remote scope is read-only. |
| asks which service owns an interface/topic/client/config/callback, or asks for cross-service contract evidence without requesting a change | `project-query` | Cross-project lookup through Project Graph pins/edges/candidates; remote scope is read-only. |
| asks to register a known cross-project integration point | `project-maintain graph-register` | Manual edge registration; defaults to `draft` unless verified in-session. |
| asks to discover missing upstream/downstream relationships | `project-maintain graph-scan` | Scanner is optional and writes current-project candidates only. |
| asks to register, maintain, or pin a cross-project relationship or integration point | `project-maintain` | Project Graph maintenance; manual edges default to `draft` unless verified in-session. |
| asks for large-scope requirement discussion across services | Base overview -> `project-query` | If Base is discoverable, read `overview.md` and `project-catalog.md` first; otherwise degrade to project-local graph. |
| asks to explain project design, README, reference, or skill | lightweight-answer | Upgrade only if the user asks to save or edit. |
| says “先讨论”, “不开发”, “只是设计” | `project-develop` requirement-discussion | Discuss substantive requirements/design without writing business code; use lightweight-answer only for simple explanations or naming/wording. |
| asks to initialize, create, adopt, or refresh a Base Graph repository, graph-base repo, base-project-graph, platform graph catalog, or platform overview repo | `project-base-init` | Dedicated Base Graph bootstrap; do not route to ordinary business `project-init`. |
| asks init/adopt/refresh project context | `project-init` | Create or refresh `.llm-wiki`. |
| actively asks to scan/list scattered project documents only | `project-docs-organize` scan | Zero writes; Scan Guard precedes initialization and lifecycle state. |
| actively asks to organize/collect scattered project documents | `project-docs-organize` organize | Summary/path-only, originals preserved; bootstrap only for authorized writes. |
| provides PRD/doc/log/PDF/URL/meeting notes to add | `project-ingest` | Attach to lifecycle session if one exists. |
| authorized isolated requirement or fix | `project-develop` or `project-fix` | Apply local checks before any Wiki bootstrap. |
| formal requirement, feature or plan | `project-develop` | Create or resume Change Brief. |
| formal defect or incident | `project-fix` | Create or resume Bug Brief. |
| finish, done, sync, progress or handoff | `project-finish` | Recover the original route and verify. Sync formal flows. |
| asks review/risk/before commit/PR/merge | `project-review` | Findings first; check lifecycle drift. |
| says continue/resume/next step | resume | Find existing Change Brief, Bug Brief, working-context, log, or artifact. |
| asks evaluator/skill failure/flow went wrong | lifecycle-quality | Usually route through `project-review` or evaluator bridge. |
| asks Dolores/conversation self-review | lifecycle-quality | Review lifecycle trace, not ordinary implementation. |

## Routing Decision Tree

Use this order before relying on keyword matching. First resolve explicit document discovery/organization intent: scan-only returns through project-docs-organize Scan Guard without initialization/state writes; organize routes there with authorized Wiki writes. A single-source import stays project-ingest, a lookup stays project-query, and an ordinary bug/feature request never adds a document scan. Continue previous collection by reading its existing batch/scope, not by starting a fresh broad scan:

```text
0. Authorized change or its finish meets the local checks?
   yes -> local change through verification, then return
   no  -> continue

1. Is the user asking to change code, project state, .llm-wiki, dashboard, artifacts, verification status, or lifecycle records?
   yes -> full lifecycle, dashboard-refresh, wiki-maintenance, session-context-import, or lifecycle-quality
   no  -> continue

2. Does the user need project evidence from .llm-wiki or linked project files?
   no  -> lightweight-answer
   yes -> continue

3. Is the request read-only?
   yes -> project-query
      if the answer requires locating or verifying dependencies, ownership, or contracts across services/repositories -> cross-project lookup through Project Graph pins/edges/candidates; protocol keywords alone do not trigger this route
   no  -> continue

4. Is the requested write limited to refreshing visible dashboard/progress from existing evidence?
   yes -> dashboard-refresh via project-query
   no  -> continue

5. Is the requested write about initializing, adopting, or refreshing a dedicated Base Graph repository?
   yes -> project-base-init
   no  -> continue

6. Is the requested write about structure, visibility, broken links, stale indexes, missing cards, artifact registry drift, Project Graph registration/maintenance, graph-register, graph-scan, safety, or consistency?
   yes -> project-maintain
   no  -> continue

7. Is the user asking to evaluate whether the project lifecycle, routing, gate behavior, skill behavior, or prior conversation flow went wrong?
   yes -> lifecycle-quality via project-review or evaluator/conversation-review bridge
   no  -> continue

8. Is the user providing source material to add?
   yes -> project-ingest
   no  -> continue

9. Is the user reporting a bug, failed test, runtime symptom, log, incident, or regression?
   yes -> project-fix
   no  -> continue

10. Is the user asking to finish, sync implementation status, prepare handoff, or claim done?
   yes -> project-finish
   no  -> project-develop for requirement/feature/plan/implementation work
```

If a request matches more than one route, prefer the least state-changing route that still satisfies the user:

```text
lightweight-answer < project-query < dashboard-refresh < project-maintain < full lifecycle
```

Ask one minimal routing question only when this order still leaves two plausible routes with different write behavior.

After the decision tree identifies a route, treat that route as `pending_primary_stage` and run the Initialization Gate before any wiki-backed child handoff.

## Ambiguous Pair Rules

| Ambiguous request | Route | Why |
|---|---|---|
| "What does the wiki say about login?" | `project-query` | Reads project evidence but does not change lifecycle state. |
| "Discuss the login approach first, do not implement" | `project-develop` requirement-discussion or `project-query` | Use requirement-discussion for substantive tradeoffs and acceptance; use query only when project evidence is needed. Do not write business code. |
| "Start developing login" | `project-develop` | User asks to change requirement/implementation state. |
| "Refresh dashboard" | dashboard-refresh via `project-query` | Visible projection update only; does not imply finish. |
| "Finish this and update dashboard" | `project-finish` | Completion/status change requires verification and Flow Record update before projection. |
| "Why is this requirement not visible on dashboard?" | `project-maintain` | Structural visibility or drift problem. |
| "Find related docs for this requirement" | `project-query` | Read-only evidence map. |
| "Review code risk before commit" | `project-review` | Delivery readiness review, not lifecycle-quality by default. |
| "Review whether this workflow went off track" | lifecycle-quality | Process/routing/gate review, not ordinary code review. |
| "Continue" | resume | Recover active session first; ask only if multiple sessions match. |

## Natural Lifecycle Quality Intent

Route to `lifecycle-quality` when the user describes the intent in natural language, even without saying a special alias:

- "evaluate whether this flow went wrong"
- "did the project develop process drift?"
- "review the routing/gates/context recovery we used"
- "find the smallest skill rule or eval gap"
- "先评估流程有没有跑偏"
- "这次 project develop 是不是选错阶段了"

Aliases such as `Dolores`, `skill-evaluator`, `conversation self-review`, `eval gap`, and `golden case` are supported, but they are not required.

Do not route to lifecycle-quality merely because the user says `review`, `continue`, `finish`, `bug`, `next step`, or `summary`. Those are normal delivery routes unless the user asks to evaluate the process itself or review finds high-risk process failure.


## Lifecycle Quality Routing

Lifecycle quality routing is the Project Develop Copilot equivalent of Thinking Skills self-review and evaluator triggers.

| User language | Route | Notes |
|---|---|---|
| "skill-evaluator", "evaluator", "evaluate this skill" | lifecycle-quality -> evaluator bridge | Focused skill behavior analysis. |
| "eval gap", "failure case", "golden case" | lifecycle-quality -> evaluator bridge | Produce abstract eval/case suggestion. |
| "这个 skill 为什么跑偏", "这个 router 是不是选错了" | lifecycle-quality -> evaluator bridge | Diagnose likely source: router, stage skill, bridge, gate, reference, or eval gap. |
| "self-review", "conversation self-review" | lifecycle-quality -> Dolores bridge | Review conversation as lifecycle trace. |
| "Dolores", "用 Dolores 视角复盘" | lifecycle-quality -> Dolores bridge | Check routing, gates, bridges, scope, verification, sync, dashboard, review. |
| "lifecycle trace", "routing trace", "gate trace" | lifecycle-quality -> Dolores bridge | Reconstruct trace rather than summarize normally. |
| "先不要直接改，评估一下" | lifecycle-quality -> evaluator bridge | Do not patch until user asks to apply. |

Non-trigger examples:

| User language | Route |
|---|---|
| "继续" | resume normal lifecycle |
| "下一步做什么" | resume normal lifecycle |
| "帮我修这个 bug" | `project-fix` |
| "review 一下代码" | `project-review` |
| "总结一下改了什么" | normal handoff or `project-finish` |

Do not turn normal work into evaluator or Dolores unless the user explicitly asks for lifecycle-quality review or a review gate finds process-level risk.

## Primary Stage And Secondary Bridge

Choose exactly one primary stage for full lifecycle work.

Secondary bridges are optional and must be scoped:

| Primary stage | Common secondary bridges |
|---|---|
| `project-query` | obsidian-wiki-query style project wiki lookup, optional handoff to develop/fix/review |
| `project-develop` | brainstorming, writing-plans, test-driven-development, executing-plans |
| `project-fix` | systematic-debugging, test-driven-development, verification-before-completion |
| `project-finish` | verification-before-completion |
| `project-review` | requesting-code-review, skill-evaluator, conversation-review / Dolores |

Apply [handoff rules](lifecycle-gates.md#handoff-rules) to secondary bridges. They cannot choose project scope or declare completion.

## Routing Record

For every full lifecycle entry, save a short routing record in the relevant lifecycle session.

For a Wiki-backed route only, keep the routing handoff in memory until initialization succeeds. Never manufacture a lifecycle file before bootstrap.

Requirement / feature:

```text
.llm-wiki/requirements/<change-id>.md
```

Bug / incident:

```text
.llm-wiki/bugs/<bug-id>.md
```

Cross-module work:

```text
.llm-wiki/working-context/<change-id>.md
```

Review-only work without an obvious existing session:

```text
.llm-wiki/log.md
```

Minimal format:

```markdown
## Routing

- intent:
- primary_stage:
- secondary_bridges:
- confidence:
- reason:
- next_gate:
- routed_at:
```

Routing record is a decision trace, not a chain-of-thought log. Keep it short and recoverable.

## Resume Rules

When the user says continue, resume, previous, 上次, 刚刚, or next step:

0. Recover orchestration context first. Continue an established authorized workflow without requiring its skill name again, and do not replace its owner with this router. If ownership is ambiguous, keep read-only progress available and resolve it before conflicting actions.
1. Recover current role, assignment, authorization, scope, versions and raw evidence. Resolve only gaps or conflicts. Resume confirmed [local changes](lifecycle-gates.md#local-changes) from delivery evidence and return. For formal work, use [matching records](flow-record.md#matching-existing-records) and consult the sources below as needed. Check active Change Briefs.
2. Check active Bug Briefs.
3. Check working-context pages.
4. Check `.llm-wiki/log.md` for recent lifecycle entries.
5. Check artifact registry for recent plans, specs, reports, and dashboards.
6. Resume a confirmed match with its existing `flow_id`. A sole candidate still needs confirmation if identity or acceptance is uncertain.
7. If multiple plausible sessions exist, ask one minimal clarification question.

Do not create a duplicate lifecycle session before checking recoverable state.

## Low Confidence Behavior

Ask one minimal routing question when:

- project root is unknown and cannot be inferred
- multiple active lifecycle sessions match
- the request could be lightweight or full lifecycle and the user has not made the intent clear
- the requested scope may be risky or destructive

Avoid long forms. The router should reduce friction, not create ceremony.

## Handoff Contract

Prefer the existing carrier. Use these templates when the recipient or protocol needs them.

Context Handoff:

```markdown
## Context Handoff

- lifecycle_session:
- user_intent:
- active_sources:
- active_scope:
- orchestration_context: <when established: workflow, owner identity, verified state reference, current role, assigned scope, delivery destination>
- read_only_scope:
- candidate_scope:
- excluded_scope:
- current_gate:
- requested_stage_or_bridge:
- constraints:
```

Return Handoff:

```markdown
## Return Handoff

- stage_or_bridge_used:
- result_summary:
- changed_assumptions:
- recommended_scope_changes:
- artifacts:
- verification_notes:
- lifecycle_updates_needed:
- next_gate:
```

## Common Routing Failures

- Treating every project question as full lifecycle instead of `project-query` or lightweight-answer.
- Treating every bug as direct systematic-debugging.
- Treating every feature as direct implementation.
- Skipping Change Brief or Bug Brief.
- Forgetting routing record.
- Letting external skills own project scope.
- Finishing without verification or explicit limitation.
- Updating dashboard without evidence.
- Running evaluator or Dolores when the user only wanted normal delivery.
