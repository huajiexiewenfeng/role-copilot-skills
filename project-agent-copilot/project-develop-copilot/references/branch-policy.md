# Branch Policy

## Applicability and discovery

Use this reference for relevant Git development, fixes, integration, release or branch operations. Read-only tasks and non-Git projects do not require a branch decision or Git initialization; continue with available evidence.

First check repository instructions, explicit policy pointers and the relevant existing knowledge entry. Follow their links to the applicable policy before Git writes; do not treat a remembered workflow or an example branch name as current policy. Record the source path/section, applicability and version evidence (commit, content hash, revision or date; unknown when unavailable). Check current repository/worktree, branch, HEAD and dirty scope using read-only Git evidence.

If no applicable policy is found, do not invent branch rules; continue unaffected work and ask only when the gap changes a write decision. A policy is context for the authorized task, not authority to start additional branch, release or deployment work.

## Compact decision

Keep one short decision in the existing plan, handoff or conversation; no extra file is required:

- Policy: source path/section; applicability; version evidence.
- Stage: daily development / selective testing / release freeze / released hotfix.
- Current branch / dirty: repository/worktree; branch/HEAD; affected and unrelated changes.
- Base / working branch: verified starting point; current or proposed working branch.
- Target / back-sync: intended integration/release target; return path or not applicable.
- Authorization / gaps: actions already authorized; unresolved evidence that affects a write.

Reuse a verified decision, not on every tool call. Recheck when relevant policy, stage, branch, dirty scope, authorization or baseline changes; refresh only the affected facts.

## Derive the stage decision

No global branch names, naming patterns, or base-branch defaults apply. Derive the workflow from the applicable project policy and explicit user decisions.

| Stage | Required decision |
| --- | --- |
| Daily development | derive the base and working branch from the applicable policy and task; existing authorized work may continue on its selected branch. |
| Selective testing | Identify selected changes and source/target evidence; exclude unrelated commits. Choose any integration action from the applicable policy and authorization, not a default full-branch merge. |
| Release freeze | Verify the release baseline, included changes, release target and freeze rules. A tag/move or publishing action needs its separate authorization. |
| Released hotfix | Verify the deployed release baseline, patch target and required back-sync; do not guess an unknown production baseline. |

If sources conflict, state the specific conflict and record the explicit user choice under the applicable instruction precedence. Continue an already authorized choice when the needed evidence and host permissions are present; do not silently switch branches. If evidence is insufficient for a safe write, hold that affected action and continue unaffected work.

## Before a write

Before a write, recheck authorization, target and relevant dirty changes. Reuse authorization already given for the same action and scope; do not request it again. Preserve the user's selected worktree/branch and preserve unrelated and concurrent changes, including changes in a file you also edit. Resolve overlapping edits from their current content; do not overwrite them with a clean-HEAD copy.

Do not automatically create/switch/reset branches or move tags. Scope authorization to the operation: commit does not authorize push; push does not authorize deployment. A policy recommendation or decision card is not an execution receipt or an authorization grant.

## Review and delivery facts

Review the applicable policy, decision and actual evidence together. Report facts as suggested / changed / committed / pushed / deployed, with unknown or not performed where evidence is absent. Include the tested scope and residual gaps. Local verification is not acceptance, and a generated package is not deployment proof. Keep read-only review read-only; a review finding does not authorize a fix or a branch operation.
