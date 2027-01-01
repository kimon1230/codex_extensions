---
name: implement-batch
description: Implement one numbered batch from an existing approved development plan. Coordinate independent tasks, resolve dependencies, validate the integrated changes and checkpoint progress.
---

# Implement a batch

Main session only. Accept a plan path and optional positive batch number. Preserve user work, leave Git publication to the user and honor project approval gates. Never delegate this workflow recursively.

## 1. Establish scope

$save is required. Check for its SKILL.md and session.py before starting. If missing, pause and report the incomplete installation. Explain how to upgrade the workflows group or restore both files for a manual installation, then restart Codex.

Use the named readable plan or the active plan in the latest checkpoint. Otherwise follow $save's `paths` step to identify the project and list Markdown plans by recency under its Codex plans directory. Exclude decision logs. If discovery fails or the plan is ambiguous, explain why and ask for a readable plan. If inferring the next unfinished batch, confirm it unless the user already authorized the sequence. Verify prior batches on disk, mandatory $critical-review and required approvals before implementation.

Do not advance on a required plan review with unresolved blockers or incomplete coverage. Identify the outstanding decision or missing evidence and resume once resolved.

Extract deliverables, affected paths, acceptance tests and dependencies. Check status including untracked files and record baseline failures. Read relevant source and CI. Flag a task meeting two or more criteria below and recommend splitting it. The user can override the recommendation.

- More than five files
- More than three acceptance criteria
- Cross-module dependencies

At setup, on request or when builds, dependency installation, test needs, supported environments or delivery change, assess CI against project policy. Respect local-only choices and account for shared or external jobs. Implement approved CI work alongside the feature, reusing project commands. Propose the smallest check for newly uncovered risks without expanding scope. Assessment alone authorizes no workflow edits, uploads, remote runs, spending, permission changes or deployments.

## 2. Assign the work

Map each task to an owner and list its input and output files. Run independent modules in parallel through subagents where authorized and available. Use the inherited model and fresh context where supported. Keep shared files with the coordinator. Serialize overlapping work and dependent modules. For small tasks or unavailable delegation, identify direct execution and cover the same checks. Report permission and capability failures immediately.

Give each worker the full task text, exact owned paths, relevant interfaces and project conventions, acceptance criteria and validation commands. Include the following directions.

> Implement only your assigned module. Preserve concurrent edits and respect project conventions. Add meaningful tests for each public behavior and reachable failure. Do not edit shared progress, delegate, commit or push. Report created and modified files, test counts, commands, evidence, open questions and one status.
>
> - STATUS: DONE — complete and validated.
> - STATUS: DONE_WITH_CONCERNS — tests pass, explain remaining concerns.
> - STATUS: NEEDS_CONTEXT — identify missing information.
> - STATUS: BLOCKED — describe the technical blocker and remaining work.

## 3. Integrate and verify

Read every report and inspect actual changes. Resolve concerns explicitly. Supply missing context once, then treat repeated requests as blocked. Check for contradictory completion claims, placeholders, deferred work or skipped validation. Re-read the relevant files and mark unresolved items as failures. Check integration boundaries, naming, duplicated logic, imports and test discovery.

Run documented full tests, formatting checks, lint without fixes and type checks. Verify hook results before relying on them. Use the project virtual environment. Handle failures in the main session. After three failed attempts on a problem stop and explain the evidence. Count a cascade strike when a distinct repair breaks a previously passing module, excluding shared fixture failures. Report the running count on failures and stop at three strikes per batch for a design reassessment.

For CI changes, check configuration and trusted commands locally where possible. Trace both success and failure without running untrusted code. Report local results separately from a run for the intended event and revision and from evidence that failure prevents merging. Missing required proof blocks completion. Give the smallest safe next check. Local-only acceptance needs no remote run.

Apply $code-review for more than three changed source files and $security-audit for input handling, authentication or external integrations. Also run $security-audit when adding CI or changing pipeline triggers, job commands, control scripts, runners or trust boundaries such as permissions. Ordinary source or test edits under unchanged jobs do not by themselves trigger an audit. Follow the review approval gates. Avoid claiming independent validation if unavailable.

A required review with unresolved blockers or incomplete coverage leaves the batch blocked. Preserve confirmed findings alongside any gaps and give the smallest next check. A `conditional-pass` still has blockers.

## 4. Hand off

Report batch number, complete or blocked status, file changes, test counts, measured coverage if available, decisions, unresolved risks and the next batch or blocker. Invoke $save from the main session. Verify both histories before confirming a save. If the helper fails or lacks permission, identify the failure and provide the unsaved checkpoint in chat. Keep it out of the repository. Advance only if authorized.
