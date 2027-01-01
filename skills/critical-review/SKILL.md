---
name: critical-review
description: Review a plan or design before implementation, including assumptions, feasibility, edge cases, acceptance criteria and test coverage.
---

# Critical review

Main session only. Read the adjacent contract.md and apply its complete review process. In the source checkout use ../review-output-contract.md. Use the named plan or the plan just created. Otherwise resolve the project as for $save, list Markdown plans in the corresponding Codex plans directory, exclude decision logs and confirm the inferred target. Report missing plans.

Run four independent first-round roles under the shared contract.

1. Correctness and logic. Check requirements, assumptions, contradictions, interfaces and data shapes against the implementation.
2. Robustness. Check boundaries, malformed inputs, failure recovery, concurrency, portability and data preservation.
3. Feasibility and performance. Check dependency availability, sequencing, complexity, cost and simpler alternatives.
4. Completeness and tests. Map each requirement to an observable acceptance check, identify missing integration cases, rollout and rollback steps.

Include this instruction in every reviewer brief, including follow-ups.

> For each finding, add a proportionality assessment. Identify the requirement at risk, a realistic failure scenario, its likelihood and impact. Recommend the smallest effective plan change or acceptance check. Explain why its benefit justifies the implementation, testing and maintenance cost. Consider simplifying or removing work first. Omit speculative risks. Require measurements or a documented performance constraint before proposing optimization. If costs outweigh benefits, recommend deferral and state what evidence would change that judgment.

The coordinator must independently check these tradeoffs. Separate deferred improvements from required revisions. Keep unmet requirements visible in the verdict. Deferred improvements alone do not warrant another round.

Include the document section, violated requirement and proposed text or acceptance test in each finding. Report the plan path and verdict `clean` or `needs-revision`. Upon approval, revise the plan in place, preserve prior decisions and append the rationale for accepted and rejected findings to decision-log.md under the project plans directory. Track revision numbers. For subsequent rounds review (A) correctness and edge cases and (B) feasibility and test completeness. Summarize approved changes. Plan review alone does not authorize implementation.
