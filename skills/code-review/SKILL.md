---
name: code-review
description: Review code changes, files, a local branch or a project for design, correctness, performance, maintainability and tests before delivery.
---

# Code review

Main session only. Read the adjacent contract.md and apply its complete process. In the source checkout use ../review-output-contract.md. Respect the specified scope. By default inspect git status, unstaged and staged diffs and relevant untracked source. On an unborn branch use the index and untracked files without assuming HEAD exists. Exclude generated, vendored, build and lock files and fixtures unless specifically in scope. Include relevant tests. Inventory language, manifests, project documentation and CI before judging conventions. Report any exclusions.

For change reviews establish the comparison base. Distinguish new regressions, existing issues exposed by the change and unrelated pre-existing behavior. Keep the last outside the change verdict. For a whole-project review include existing behavior and prioritize public entry points and widely used dependencies. Disclose any unreviewed scope.

Run five independent first-round roles under the shared contract.

1. Architecture and design. Evaluate module boundaries, API compatibility, coupling, dependency direction and necessity.
2. Quality and readability. Check control flow, error messages, naming and conventions. For user-facing changes walk discovery, defaults, accessibility, feedback and recovery against the documented experience.
3. Correctness and robustness. Read the enclosing function. Trace the relevant caller, state changes and downstream consumer through success, failure, concurrency and cleanup. Check guards before concluding a failure is reachable.
4. Performance and efficiency. Assess scaling, repeated I/O, memory, resource lifetimes and measurable bottlenecks.
5. Maintainability and tests. Identify the public assertion that would fail if behavior regressed. Check whether mocks bypass the implementation or only confirm setup. Call assertions are appropriate when the call itself is the contract. Check compatibility, documentation and meaningful failure paths. Where CI coverage is relevant, trace the affected test through event and path filters, job conditions, environment and test discovery. Check whether a failure blocks integration when required. A green summary can hide skipped or advisory jobs. Account for equivalent checks elsewhere.

Give each reviewer the language and public interfaces in scope. For Python, JavaScript/TypeScript, Go, Rust, Java, shell or PowerShell, read only the matching sections of adjacent [languages.md](languages.md) and pass applicable checks to the relevant roles. For other languages use project conventions. Apply the shared coverage rule for unavailable guidance. Require a specific regression check for each behavioral finding.

Include this instruction in every reviewer brief, including follow-ups.

> For each finding, add a proportionality assessment. Identify a realistic trigger, its likelihood and impact. Propose the smallest effective fix and explain why the risk reduction justifies its implementation, testing and maintenance cost. If the cost outweighs the benefit, recommend deferral and say what evidence would change that decision. Omit speculative risks. Require measurements before recommending performance work.

The coordinator must independently check these tradeoffs. Keep deferred findings visible and separate from required repairs. Do not open another review round solely for deferred work.

Report critical, major and minor totals. Use `fail` for any critical, then `conditional-pass` for remaining major, then `incomplete` for a material gap, otherwise `pass`. Before and after approved fixes run matched targeted regression checks, then the project suite, lint and type checks. Follow-up roles cover (A) correctness and regressions and (B) design, performance and tests.
