# Lifecycle Gates

Lifecycle Gates are the executable checkpoints that keep Project Develop Copilot from becoming a set of disconnected skills.

A gate is not a ceremonial heading. It is a rule for what must be known, recorded, or explicitly limited before the lifecycle can move forward.

## Gate Principles

- Run the lightest gate that keeps the next action safe.
- Do not silently skip an owned gate.
- If a gate cannot be completed, record the limitation and the next safest action.
- Treat gate outputs as information to retain or recover. Follow [handoff rules](#handoff-rules) when passing it on.
- Gates protect lifecycle state; they should not become long user forms.
- Prefer fewer gates with explicit sub-checks over many overlapping gate names.

## Gate Table

| Gate | Consolidates | Required before | Minimum output | Default owner |
|---|---|---|---|---|
| Lightweight Boundary | Lightweight Answer Boundary | any project-related response | lightweight vs read-only vs full lifecycle decision | router |
| Context Recovery Gate | Context Discovery, Context Enrichment | any full lifecycle, project query, init, ingest, maintenance, review, or scoped work | project root, wiki status, active sources, relevant pages, active/read-only/candidate/excluded scope | router, `project-init`, `project-query`, `project-ingest`, `project-develop`, `project-fix`, `project-maintain`, `project-review` |
| Lifecycle Anchor Gate | Lifecycle Session, Routing Record, Documentation Anchor | feature, bug, finish, review, handoff, or executable lifecycle work | Change Brief, Bug Brief, working-context, routing record, or explicit no-anchor reason | router, `project-develop`, `project-fix` |
| Work Definition Gate | Clarification, Bug Evidence | requirement planning, implementation planning, bug diagnosis, or fix | requirement goal/acceptance/non-goals or bug symptom/evidence/reproduction/severity | `project-develop`, `project-fix` |
| Scope Lock Gate | Context Lock | executing a plan or editing code | locked scope, accepted assumptions, escalation rule | `project-develop`, `project-fix` |
| External Bridge Gate | External Skill Bridge | calling external skills/tools | inherited or transferred context and material results | router, stage skills |
| Session Import Gate | Session Source, Sensitivity, Candidate Digest, Import Confirmation, Session Digest, Lifecycle Promotion | extracting or importing historical chat/session context | source, sensitivity, candidate digest, confirmation, promotion decision | `project-session-extract`, router |
| Verification Gate | Verification, Verification Provenance, Test Integrity | finish, done claim, review readiness, testing status, accepted limitation | command/manual result, raw evidence/provenance, test integrity risk, limitation acceptor, residual risk | `project-finish`, `project-review` |
| Finish Sync Gate | Knowledge Sync, Artifact Sync, Progress Dashboard Sync | finish or accepted state update | Flow Record update, wiki sync, artifact registry update, dashboard projection from evidence | `project-finish`, `project-query`, `project-maintain`, `project-review` |
| Review & Wiki Integrity Gate | Review, Evolution, Maintenance visibility/safety checks | before handoff/commit/PR/merge, lifecycle-quality review, wiki repair, dashboard/artifact drift checks | findings-first review, wiki visibility/safety findings, evaluator decision when needed | `project-review`, `project-maintain`, router |

## Handoff rules

- **Continuity.** Same agent, same task, valid context — inherit the goal, decisions, scope, constraints and acceptance. A Skill switch needs no form. Keep internal fields out of progress messages.
- **Return.** Merge only changes into the owning task — results, evidence, deviations, blockers, risks and next action. Update required records in place. Show the user meaningful changes only.
- **Recovery.** After compaction or a break, verify identity, assignment, version and evidence against current authoritative state. Resolve missing, stale or conflicting facts. Recheck affected gaps and mandatory reruns only.
- **New recipient.** Use the existing assignment, Brief, plan or submission and add only what is missing. The receiver must independently establish owner, role, task ID, goal, authorization, active and excluded scopes, read-only limits, acceptance, progress, evidence locations and unresolved issues. Check access to referenced evidence.
- **Required formats.** Preserve tool fields, identity checks, formal submission and independent acceptance. Supply the complete format where the user, a protocol or a legacy receiver requires it. Do not add a second manual copy.

## Execution authority

Check the actual request and current assignment. Separate design approval from authorization to edit. Discussion, diagnosis and plan-only requests stop at the requested result. A ready plan, an execution method or an existing ticket grants no permission by itself.

For `effective_profile=frontier`, keep decisions from the user or an authorized Manager within their mandate. Verify the repository, revision, dependencies, acceptance and write boundaries before acting. Reuse an executable plan or fix direction. A simple authorized change can proceed without a separate plan. For complex work fill only missing dependencies, order, risks and checks. Honor required planning, review and independent approval. Keep full and high-risk controls intact.

Preserve the assigned executor and method. Routine implementation choices belong to the Worker. When new evidence changes goals, scope, key design, permissions or acceptance, pause the affected part. Continue independent, unaffected work already authorized. The Worker reports evidence and the outstanding decision to the Manager through the existing channel. The Manager resolves it within delegated authority and asks the user only for decisions beyond it. A standalone agent goes directly to the user for those decisions.

## Gate Details

### Lightweight Boundary

Distinguish read-only intent, an authorized local change and work that requires project state. Keep this decision internal for ordinary local work.

For other routes, use the existing decision format. Local edits require no new mode or record.

```markdown
- mode: lightweight-answer | read-only-query | wiki-maintenance | session-context-import | full-lifecycle | dashboard-refresh | lifecycle-quality
- primary_stage:
- reason:
- upgrade_trigger:
```

Rules:

- Do not write this record to disk for ordinary lightweight answers unless the user asks to save the discussion.
- Lightweight answers and read-only queries must not create Change Briefs, Bug Briefs, Flow Records, dashboard updates, or code changes by default.

### Local changes

After checking ownership and the project root, decide internally **before Wiki bootstrap**. This path covers a local requirement or bug fix, including direct invocation, recovery and finish. A question, diagnosis or discussion alone stays read-only.

Use this path only when all hold:

- The change is authorized, with a clear target, write scope and acceptance result. Existing task identity and restrictions still apply.
- Current source, callers, tests and project rules bound the impact and allow a focused check. Inspect relevant Wiki material when available. With a missing Wiki, proceed without initializing it only if existing evidence suffices.
- No new or changed public contract (including environment options), shared format, cross-project or cross-service behavior, substantial new behavior or high risk such as permissions, data loss, release, migration or rollback.
- No existing formal PDC flow for this work, mandatory documentation, separately tracked compatibility risk or actual recipient requiring lifecycle fields. A closed defect needing separate repair and acceptance uses a new linked record.

Honor explicit full workflows and required checks. Never downgrade a resumed task. If required state is inaccessible, preserve the assignment and report the blocker. A missing record does not authorize a new one.

The Manager may specify the route. Otherwise the Worker or standalone session decides from evidence. A small diff or assigned label alone grants no authority. Keep the existing branch policy, coding standards, scope and acceptance constraints.

Recover relevant context and lock scope. For a fix, reproduce or state the limitation and confirm the cause. Edit only the authorized scope. Apply [testing and verification](superpowers-bridge.md#testing-and-verification) to verify affected behavior, boundaries and callers. Keep mandatory and independent checks.

For an independent local change use delivery evidence to close the task. Create no separate Brief or Flow Record and no synthetic `flow_id`. Report the diff, checks, results and gaps. Reuse raw evidence and any relevant issue. Keep Manager-owned formal submission and independent acceptance. On resume or finish recheck the same facts. If a verified finding changes what a future contributor needs to know, apply [knowledge changes](#knowledge-changes) within existing authority before returning.

If impact expands, authority is unclear or evidence conflicts, stop before the affected write. Check the smallest missing fact. Use the full lifecycle when needed within existing authority, preserving ownership, scope and acceptance. Obtain missing authorization before expanding scope.

### Knowledge changes

For local and tracked work, update shared knowledge only when a verified new or corrected fact would prevent a future error, repeated investigation or wrong status claim. A wording fix alone needs no knowledge edit. Keep task progress and check output in delivery or lifecycle evidence.

With maintenance authority, update the most relevant existing page once. Link to the canonical source and record the condition, applicable version and evidence. Distinguish a decision from code behavior and actual deployment. A local test cannot establish site status. Preserve still-valid history when superseding a conclusion.

For read-only work, missing Wiki or insufficient authority, report important findings and limits in the existing delivery without initializing or writing the Wiki. If no suitable page exists, include the finding in delivery. Do not start a lifecycle or create a page just for a local change. Preserve required formal records and checks.

For concurrent edits to one page, follow the Manager's assignment of one writer. Others submit the delta and evidence. Hold overlapping writes until ownership is clear. The writer checks the latest page and integrated result, preserves unrelated edits and verifies disputed facts before merging. Flag unresolved conflicts.

### Context Recovery Gate

For [independent local changes](#local-changes), use the delivery evidence above and skip this formal record. For tracked work, [match the existing record](flow-record.md#matching-existing-records) before creating an anchor.

Minimum output:

```markdown
- project_root:
- wiki_status: exists | missing | stale | unknown
- active_sources:
- relevant_wiki_pages:
- active_scope:
- read_only_scope:
- candidate_scope:
- excluded_scope:
- stale_context:
- limitation:
- next_gate:
```

Rules:

- If project root is unknown and cannot be inferred, ask one minimal question.
- Do not deep-read every document or module by default.
- In degraded mode without shared references, recover only the evidence needed for the current action and report the limitation.
- Cross-project evidence gathering is a Context Recovery sub-check. When a decision depends on a remote contract, pair it with the External Bridge Gate return-handoff rules.

### Cross-Project Boundary Check

Use this Context Recovery / External Bridge sub-check when a bug, requirement, query, or manual registration crosses another project through Feign, MQTT, HTTP, RPC, shared DB, shared config, or another Project Graph edge/candidate/pin.

Minimum output before reading the remote project:

```markdown
- remote_project:
- resolved_path:
- reason:
- scope: read-only
- anchors_to_read:
- verification_required:
```

Rules:

- Read `references/cross-project-refs.md` and `references/project-graph.md` before using this check when available.
- `remote_project` must be a logical project id from a Project Graph edge/candidate or registry prompt, not a local path.
- Resolve local paths from `.llm-wiki/registry.local.json`, then legacy `.llm-wiki/cross-refs/registry.local.json`, then optional `~/.llm-wiki/registry.json`.
- Ask the user for the local path when no registry mapping exists; write only the current project's preferred `.llm-wiki/registry.local.json` after confirmation.
- `remote_anchor` is relative to the remote wiki root and must not start with `.llm-wiki/`.
- Remote wiki and source are read-only.
- Default reads are limited to the `remote_anchor`, one-hop links from that page, and exact source/config anchors named by that page.
- `project-fix` and `project-develop` must use `verification_required: source` when a fix or implementation decision depends on the remote contract.
- `project-query` may use `verification_required: wiki-only-allowed` for ownership or clue-finding answers, but must state that source verification was not performed.
- Manual Project Graph registration starts as `draft`; writing `wiki-checked` or `source-verified` requires this check and matching evidence in the current session.
- Do not persist `stale` as `verification_status`; derive staleness from `last_verified` using the threshold in `cross-project-refs.md`.
- External findings belong in the current project's Bug Brief or Change Brief. Do not write to the remote project unless the user starts a separate lifecycle session there.

### Lifecycle Anchor Gate

Minimum output:

```markdown
- anchor_type: change-brief | bug-brief | working-context | log-only | none
- anchor_path:
- flow_id:
- routing:
  - intent:
  - primary_stage:
  - secondary_bridges:
  - confidence:
  - reason:
  - next_gate:
- reason:
```

Rules:

- In a full lifecycle, require a documentation anchor before changing code, tests, configuration, contracts, schema or behavior unless the user explicitly requests throwaway or exploratory work.
- A full feature or bug lifecycle should not proceed without a Change Brief, Bug Brief, working-context page, or explicit safer temporary record.
- Do not write execution plans before the related Change Brief or Bug Brief exists and links to the same `flow_id`.

### Work Definition Gate

Check [execution authority](#execution-authority) against the current task. Reuse verified decisions. Only unresolved material questions require a new decision.

For requirement work, minimum output:

```markdown
- requirement_summary:
- acceptance_criteria:
- non_goals:
- active_scope:
- open_questions:
- ready_to_plan: yes | no | with-assumptions
```

For bug work, minimum output:

```markdown
- symptom:
- expected:
- evidence:
- reproduction_status: reproduced | not-reproduced | blocked
- likely_scope:
- severity:
- safe_next_action:
```

Rules:

- If the user asks only to discuss, do not force a formal plan.
- Do not make broad code changes when requirement or bug evidence is missing unless the user explicitly accepts the risk.

### Scope Lock Gate

Lock scope even for a local change. Reuse the verified boundary while it remains valid.

Minimum output:

```markdown
- locked_active_scope:
- locked_read_only_scope:
- locked_candidate_scope:
- locked_excluded_scope:
- accepted_assumptions:
- escalation_rule:
```

Rules:

- Changing locked scope, accepted assumptions, or acceptance criteria requires scope escalation or plan deviation.
- Candidate and read-only scopes must not be edited without explicit escalation.

### External Bridge Gate

Apply [handoff rules](#handoff-rules). Use these templates only when a separate exchange requires them.

Context Handoff:

```markdown
## Context Handoff

- lifecycle_session:
- user_intent:
- active_sources:
- active_scope:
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

Rules:

- External skills are bridges, not lifecycle owners.
- External tool output must return through the lifecycle session before finish or dashboard projection.

### Session Import Gate

Minimum output:

```markdown
- session_source:
- source_type:
- sensitivity:
- candidate_digest:
- selected_items:
- not_imported:
- confirmation_status:
- lifecycle_promotion: none | proposed | confirmed
- written_digest:
- next_route:
```

Rules:

- Historical chat/session context becomes a Session Digest first.
- Do not copy raw transcripts by default.
- Do not update requirements, bugs, Flow Records, dashboard, scope, or project truth unless selected digest items are explicitly promoted.
- Sensitive content must be summarized or redacted.

### Verification Gate

Minimum output:

```markdown
- verification_status: passed | failed | partial | blocked | not-run
- executor: agent-local | ci | human | external-reviewer | unknown
- command_or_check:
- raw_output_ref:
- exit_code:
- scope:
- test_integrity:
  - production_changes:
  - test_changes:
  - mocks_or_fixtures_changed:
  - assertions_added_or_removed:
  - expected_behavior_changed:
  - over_mocking_risk: low | medium | high | unknown
- authority: agent-local | ci-backed | human-accepted | reviewer-accepted | none
- limitation_acceptor:
- residual_risk:
```

Rules:

- Do not claim full completion when verification is partial, blocked, or not run.
- Agent-authored summaries alone are not sufficient verification evidence. Prefer raw command output, test report files, CI URLs, review notes, or captured manual-check evidence.
- `accepted limitation` requires a non-agent acceptor: user, project owner, CI policy, or external reviewer.
- If production code and tests changed together, check whether tests still exercise real behavior and record over-mocking or weakened-assertion risk.

### Finish Sync Gate

A confirmed independent [local change](#local-changes) finishes with verified delivery evidence. Do not backfill lifecycle records or project a dashboard status. Apply the following sync to formal work.

Minimum output:

```markdown
- flow_id:
- flow_record_updates:
- wiki_updates:
- artifact_updates:
- dashboard_projection:
- handoff_path:
- unsupported_done_claims_downgraded:
- residual_risk:
```

Rules:

- Flow Record is the lifecycle status authority for a concrete requirement, bug, or working context.
- Artifact registry is the authority for artifact existence, path, owner, status, and discoverability.
- Dashboard is a projection generated from Flow Record, artifact registry, verification evidence, and selected log notes.
- Log is an audit trail, not a lifecycle status authority.
- Handoff is archive/continuation material, not a source that silently rewrites lifecycle status.
- Dashboard refresh must rebuild visible cards from Flow Records and artifact evidence, not create status facts.
- When dashboard or handoff disagrees with Flow Record, repair the projection or flag drift; do not silently change Flow Record to match stale projection.
- When Flow Record disagrees with current code, tests, verification evidence, or user decision, route through finish or review before changing done/verified status.

### Review & Wiki Integrity Gate

Minimum output:

```markdown
- findings:
- verification_gaps:
- context_wiki_gaps:
- artifact_dashboard_gaps:
- session_digest_gaps:
- lifecycle_quality:
- project_skill_improvement:
- residual_risk:
```

Rules:

- Review findings come first and are ordered by severity.
- Maintenance checks must keep repairs narrow and evidence-backed.
- Detect scope drift, wiki drift, artifact drift, dashboard drift, handoff path drift, and Session Digest promotion mistakes.
- Lifecycle-quality review should identify routing/gate failures and suggest the smallest useful project-skill patch or eval case.

## Owner Mapping

| Skill | Owned Gates |
|---|---|
| `project-develop-copilot` | Lightweight Boundary, Context Recovery Gate, Lifecycle Anchor Gate, External Bridge Gate, Session Import Gate, Finish Sync Gate, Review & Wiki Integrity Gate |
| `project-init` | Context Recovery Gate, Finish Sync Gate |
| `project-ingest` | Context Recovery Gate, Finish Sync Gate |
| `project-query` | Lightweight Boundary, Context Recovery Gate, Finish Sync Gate |
| `project-maintain` | Context Recovery Gate, Finish Sync Gate, Review & Wiki Integrity Gate |
| `project-develop` | Context Recovery Gate, Lifecycle Anchor Gate, Work Definition Gate, Scope Lock Gate, External Bridge Gate |
| `project-fix` | Context Recovery Gate, Lifecycle Anchor Gate, Work Definition Gate, Scope Lock Gate, External Bridge Gate, Verification Gate |
| `project-session-extract` | Context Recovery Gate, Session Import Gate, Finish Sync Gate |
| `project-finish` | Verification Gate, Finish Sync Gate |
| `project-review` | Verification Gate, Finish Sync Gate, Review & Wiki Integrity Gate |

## Completion Standard

The consolidated Gate set is complete when:

- the named Gate count is 10 or fewer
- child skill `Owned Gates` use only names from the Gate Table
- verification provenance and test integrity are sub-checks of Verification Gate
- knowledge, artifact, and dashboard sync are sub-checks of Finish Sync Gate
- dashboard is explicitly a projection, not a status source
- P0 evals still pass after the consolidation
