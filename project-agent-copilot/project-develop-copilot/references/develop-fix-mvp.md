# Develop and Fix MVP

Check [local changes](lifecycle-gates.md#local-changes) before formal setup. For eligible changes, recover scoped evidence, implement and verify there. The Wiki and planning steps below apply to formal work.

## Context Recovery Gate

1. Resolve project root.
2. Read `.llm-wiki/index.md` if present.
3. Read `.llm-wiki/modules/index.md` if present.
4. Read `.llm-wiki/ingest/index.md` if present and relevant.
5. Read the current requirement or bug page if the user names one or if one clearly matches the request.
6. Read `.llm-wiki/working-context/<change-id>.md` when it exists for the current work.
7. Detect unindexed source documents in configured source directories.
8. Select active, candidate, and excluded sources.
9. Select active, read-only, and excluded code scopes.
10. Read active module summaries and source proxies.
11. Produce a context summary and gaps.

## Source Directory Discovery

Look for these directories when they exist:

```text
docs/inbox
docs/prd
docs/design
docs/meeting
docs/feedback
requirements
product
docs
```

Do not deep-read everything. Compare discovered files against `.llm-wiki/ingest/index.md` and report unindexed or changed files.

## project develop Flow

1. Run Context Recovery Gate.
2. Summarize current project facts, active sources, active scopes, assumptions, and gaps.
3. Reuse settled decisions under [execution authority](lifecycle-gates.md#execution-authority). Bridge to brainstorming or planning only for open work or required steps.
4. Define requirement scope and acceptance criteria.
5. Choose [testing and verification](superpowers-bridge.md#testing-and-verification) for the agreed behavior before implementation.
6. Create or update `.llm-wiki/requirements/<change-id>.md`.
7. Create or update `.llm-wiki/working-context/<change-id>.md` when the change spans multiple modules, uses multiple services, or needs scope escalation tracking.
8. Hand off to implementation planning.
9. Require execution authority before editing. Preserve delegated decisions within their authorized scope.

## Requirement Page Minimum

```markdown
# Requirement: <change-id>

## Summary

## Source Artifacts

## Scope

## Out of Scope

## Acceptance Criteria

## Active Sources

## Active Scopes

## Candidate Context

## Gaps

## Status
```

## Working Context Page Minimum

Use this for complex or cross-module work:

```markdown
# Working Context: <change-id>

## Purpose

## Active Scopes

## Read-Only Scopes

## Excluded Scopes

## Source Context

## Cross-Scope Contracts

## Scope Escalation Log

## Verification Plan

## Status
```

## project fix Flow

1. Capture bug source or ingest it when external.
2. Run Context Recovery Gate.
3. Summarize symptom, expected behavior, affected scope, evidence, and recent changes.
4. Reproduce the issue or state why reproduction is not possible.
5. Bridge to systematic-debugging after scoped evidence is captured when available.
6. Diagnose likely cause before code changes.
7. Choose [testing and verification](superpowers-bridge.md#testing-and-verification) for the diagnosed regression.
8. Check [execution authority](lifecycle-gates.md#execution-authority) and the approved fix against the diagnosis. Edit only authorized active scopes.
9. Verify the fix.
10. Create or update `.llm-wiki/working-context/<bug-id>.md` when diagnosis or fix crosses modules.
11. Update `.llm-wiki/bugs/<bug-id>.md` after verification.

## Bug Page Minimum

```markdown
# Bug: <bug-id>

## Source

## Symptom

## Expected

## Scope

## Evidence

## Diagnosis

## Fix

## Verification

## Related
```

## Context Summary Output

Before planning or implementation, output:

```text
Project root:
Active sources:
Candidate sources:
Active scopes:
Read-only scopes:
Excluded scopes:
Working context:
Known facts:
Assumptions:
Gaps / questions:
Recommended next step:
```
