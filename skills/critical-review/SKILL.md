---
name: critical-review
description: Review a plan or design before implementation, including assumptions, feasibility, edge cases, acceptance criteria and test coverage.
---

# Critical review

Main session only. Read the adjacent contract.md and apply its complete review process. In the source checkout use ../review-output-contract.md.

$save is required. Check for its SKILL.md and session.py before starting. If missing, pause and report the incomplete installation. Explain how to upgrade the workflows group or restore both files for a manual installation, then restart Codex.

Use the named readable plan or the plan just created. Otherwise follow $save's `paths` step to identify the project, list Markdown plans in the corresponding Codex plans directory, exclude decision logs and confirm the inferred target. If discovery fails, explain why and ask for a readable plan. If a checkpoint cannot be written, give the unsaved summary in chat. Keep it out of the repository.

If the plan is unavailable, mark coverage incomplete, identify the missing input and retain unresolved findings by ID and severity. Apply the verdict rule below and pause until the plan is available.

First extract the user outcome, non-negotiable constraints and success criteria from the request. Compare them with the plan. Label assumptions and distinguish design choices from requirements. Give each reviewer that context.

Run four independent first-round roles under the shared contract.

1. Correctness and logic. Check requirements, assumptions, contradictions, interfaces and data shapes against the implementation.
2. Robustness. Check boundaries, malformed inputs, retries, concurrency, portability and data preservation. What remains after a partial failure? Can the user recover safely?
3. Feasibility and performance. Challenge the assumption most likely to invalidate the approach. Check dependencies, sequencing, cost and simpler alternatives, including doing less or reusing existing behavior.
4. Completeness and tests. Map each requirement to observable success and relevant failure checks. Walk the primary user journey, including defaults, accessibility, feedback and recovery. For integrations or persistent changes check rollout, failure signals and rollback where applicable. At setup or when CI needs change, identify which automated check would catch a realistic regression, where it runs and how failure surfaces. Accept equivalent shared coverage and respect local-only scope. Keep suggestions separate from unmet requirements or demonstrated risks.

Include this instruction in every reviewer brief, including follow-ups.

> For each finding, add a proportionality assessment. Identify the requirement at risk, a realistic failure scenario, its likelihood and impact. Recommend the smallest effective plan change or acceptance check. Explain why its benefit justifies the implementation, testing and maintenance cost. Consider simplifying or removing work first. Omit speculative risks. Require measurements or a documented performance constraint before proposing optimization. If costs outweigh benefits, recommend deferral and state what evidence would change that judgment.

The coordinator must independently check these tradeoffs. Separate deferred improvements from required revisions. Keep unmet requirements visible in the verdict. Deferred improvements alone do not warrant another round.

Include the document section, violated requirement and proposed text or acceptance test in each finding. Report the plan path and revision. Use `needs-revision` for any critical or major finding, otherwise `incomplete` for a material gap or `clean` for complete coverage.

Revise the plan in place only upon approval. Increment the revision and summarize the changes. Preserve prior decisions. Where logging is authorized, append accepted, rejected and deferred decisions to the project's decision-log.md after each decision. Include plan revision, finding ID, disposition, actual rationale, alternatives discussed and any condition for reconsideration. Never invent a reason. Honor no-write requests and report unsaved decisions in chat. Revisit deferred options only with relevant new evidence.

For subsequent rounds review (A) correctness and edge cases and (B) feasibility and test completeness. Plan review alone does not authorize implementation.
