---
name: code-review
description: Review code changes, files, a local branch or a project for design, correctness, performance, maintainability and tests before delivery.
---

# Code review

Main session only. Read the adjacent contract.md and apply its complete process. In the source checkout use ../review-output-contract.md. Respect the specified scope. By default inspect git status, unstaged and staged diffs and relevant untracked source. On an unborn branch use the index and untracked files without assuming HEAD exists. Exclude generated, vendored, build and lock files and fixtures unless specifically in scope. Include relevant tests. Inventory language, manifests, project documentation and CI before judging conventions. Report any exclusions.

Run five independent first-round roles under the shared contract.

1. Architecture and design. Evaluate module boundaries, API compatibility, coupling and necessity.
2. Quality and readability. Check control flow, error handling, naming and language conventions.
3. Correctness and robustness. Trace data and edge cases, concurrency, cleanup and failure behavior.
4. Performance and efficiency. Assess scaling, repeated I/O, memory, resource lifetimes and measurable bottlenecks.
5. Maintainability and tests. Check reachable regressions, contract tests, assertion quality and duplication.

Give each reviewer the language and public interfaces in scope. Require a specific regression check for each behavioral finding. Check applicable language pitfalls such as Python mutable defaults and resource management, JS promise rejection and narrowing, Go error and cancellation paths, and Rust ownership and error propagation.

Include this instruction in every reviewer brief, including follow-ups.

> For each finding, add a proportionality assessment. Identify a realistic trigger, its likelihood and impact. Propose the smallest effective fix and explain why the risk reduction justifies its implementation, testing and maintenance cost. If the cost outweighs the benefit, recommend deferral and say what evidence would change that decision. Omit speculative risks. Require measurements before recommending performance work.

The coordinator must independently check these tradeoffs. Keep deferred findings visible and separate from required repairs. Do not open another review round solely for deferred work.

Report critical, major and minor totals. Verdict is `fail` for any critical, `conditional-pass` for any remaining major, otherwise `pass`. Before and after approved fixes run targeted regression checks, then the project suite, lint and type checks. Follow-up roles cover (A) correctness and regressions and (B) design, performance and tests.
