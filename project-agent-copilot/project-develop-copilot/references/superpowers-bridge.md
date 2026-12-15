# Superpowers Bridge

Use this reference to combine Project Develop Copilot with Superpowers-style skills without mixing responsibilities.

For the broader bridge contract across tools such as OpenSpec-style mechanisms and codegraph, see `tool-bridge.md`. Project-coding-skills is not bridged; its proven ideas are internalized as this collection's predecessor.

## Boundary

Project Develop Copilot initialization and lifecycle gates take precedence over Superpowers advisory workflow routing.

Do not resolve or invoke an advisory workflow Skill before the Initialization Gate and Context Recovery Gate allow it.

For [local changes](lifecycle-gates.md#local-changes), scope recovery uses the relevant rules and source evidence. Once scoped, use the testing guidance below. This path alone triggers neither brainstorming nor a written plan. Preserve explicitly required steps. The lifecycle handoffs below apply to formal work.

When PDC selects `lightweight-answer` for a simple answer, lookup, naming, or wording request, do not invoke brainstorming and do not create any Superpowers artifact. A substantive design discussion is routed to `project-develop` requirement-discussion even when implementation is deferred, so it may bridge to brainstorming after context recovery without writing business code.

Project skills own:

- project root resolution
- `.llm-wiki` indexes and summaries
- source ingestion and source proxies
- scoped working context
- active, read-only, candidate, and excluded code scopes
- finish sync and wiki drift checks

Superpowers-style skills own:

- brainstorming
- writing plans
- test-driven development discipline
- systematic debugging
- executing implementation plans
- verification before completion
- requesting or receiving code review

Do not let Superpowers-style skills choose project scope from scratch. Run project context recovery first, then invoke Superpowers inside the active scope.

## Bridge Points

| Project entry | Superpowers bridge |
|---|---|
| `project-develop` | After Context Recovery Gate and during Work Definition Gate, naturally use brainstorming for unresolved requirement or design questions. Carry forward settled decisions. See [planning and execution](#planning-and-execution) and choose [testing and verification](#testing-and-verification) before editing. |
| `project-fix` | After bug evidence and scoped context are captured, use systematic-debugging. After diagnosis, choose [testing and verification](#testing-and-verification) before editing. |
| `project-finish` | Use verification-before-completion when available. Sync verified facts on the formal path only. |
| `project-review` | Use code-review stance. When requesting-code-review is available, use it as an additional quality pass, then report findings in project-review format. |

## Planning and execution

Apply [execution authority](lifecycle-gates.md#execution-authority) to both features and fixes. In frontier, reuse the agreed approach. Invoke `writing-plans` for an actual planning need, not to restate the assignment. Use `executing-plans` only for an executable written plan with authorized inline execution. Otherwise keep the existing workflow. A written plan alone never selects an executor.

For full or unresolved profiles, preserve the existing planning and review process. Keep PDC ownership of project scope, tracking and approvals in every profile.

## Testing and verification

After PDC allows the bridge, follow the effective profile resolved by Superpowers.
Keep user, project and approved task requirements, including explicit TDD and independent reruns.

- For `effective_profile=frontier`, use `using-superpowers/references/frontier-checks.md` to choose TDD and test scope per task. Invoke `test-driven-development` only when selected or required. Otherwise, with sufficient existing coverage, verify directly without duplicate tests. For fixes, reproduce and check the corrected behavior and boundaries, or disclose any gap.
- For `full`, high risk, an unresolved profile or an older installation missing that policy, keep the original bridge. Use `test-driven-development` when available before code-facing implementation in `project-develop` and when regression coverage is feasible in `project-fix`. Follow the invoked Skill through completion, including its test scope. In particular, full TDD retains the project suite requirement.
- For effective `off`, skip inferred advisory Skills. Keep PDC gates and mandatory checks.

Apply `verification-before-completion` when available. Inspect raw results against the actual changes and inputs. Reuse matching evidence and check affected gaps, including callers and interactions after integration. Respect explicit test limits. Report unmet requirements to the PDC Verification Gate. A summary alone cannot establish a pass.

## Brainstorming Modes

Brainstorming is a requirement clarification capability. It is not the project state system.

Change Brief is the project state system. Brainstorming outputs must be summarized back into `.llm-wiki/requirements/<change-id>.md`.

Use two modes:

### Light Mode

Default mode for `project-develop`.

Use brainstorming's discipline:

- understand user intent
- ask one high-value question at a time
- explore 2-3 viable approaches when useful
- discuss tradeoffs
- reuse valid decisions and seek confirmation only for open issues or required approvals

But do not force a separate `docs/superpowers/specs/` file or git commit.

Write the result into Change Brief:

- summary
- scope
- acceptance
- non-goals
- plan status
- open questions

### Full Spec Mode

Use only when:

- the requirement is complex enough to need a standalone design spec
- the user asks for a spec
- the team has explicitly adopted `docs/superpowers/specs/`
- multiple subsystems need a reviewed design before planning

When full spec mode writes `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md`, register that spec as a source or plan-related artifact in the Change Brief. Do not let the spec become an unlinked parallel documentation track.

## Context Handoff

Apply [handoff rules](lifecycle-gates.md#handoff-rules). Inherit valid context within one task. When a separate transfer needs this format, provide it at that boundary.

```text
Project root:
Requirement or bug:
Active sources:
Active scopes:
Read-only scopes:
Excluded scopes:
Working context:
Acceptance criteria or expected behavior:
Known facts:
Gaps:
```

## Return Handoff

Merge new facts, verification evidence, risks and deviations into the original task. Update only affected formal records, without a second report.

- requirement or bug summary status
- working-context status and scope escalation log
- module summaries when behavior or contracts changed
- source proxy status when source interpretation changed
- `.llm-wiki/log.md` for meaningful lifecycle events

## Safety

- Do not invoke implementation planning before project context recovery.
- Check requirement clarity after ingest. After scope recovery, use brainstorming for questions that remain open.
- Do not make the user name Superpowers or brainstorming explicitly; bridge it when the discussion needs requirement exploration, tradeoff analysis, or scope clarification.
- Do not let brainstorming create unlinked parallel docs; summarize outputs into Change Brief.
- Do not force full spec mode for every feature.
- Do not use Superpowers output to override source code, tests, user decisions, or original requirement sources.
- Evidence may warrant a scope change. Obtain any missing authority through the existing owner before acting on it.
- Do not write long Superpowers reasoning transcripts into `.llm-wiki`; store summaries, decisions, status, and gaps.
