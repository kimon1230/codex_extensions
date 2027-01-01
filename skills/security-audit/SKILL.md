---
name: security-audit
description: Assess defensive controls in authorized local code and configuration for authentication, input handling, sensitive data, dependencies, CI and integrations.
---

# Defensive security review

Main session only. Read the adjacent contract.md and apply its complete process. In the source checkout use ../review-output-contract.md. Agree on scope from the request. Default to changed code and directly related controls. Identify assets, audiences, trust boundaries, deployment model, privilege levels and applicable compliance requirements. Infer web, PHP and infrastructure scope from actual manifests and configuration. Keep assessment local and defensive. No probing external systems, exploit development, authentication attempts, cryptanalysis, credential extraction or disclosure. Use synthetic inputs for authorized verification.

Run six independent first-round roles plus role 7 for web projects under the shared contract.

1. Input validation and safe handling at parsing, database, command and template boundaries.
2. Authentication, authorization, least privilege, tenant separation and session lifecycle.
3. Data minimization, transport and storage controls and use of established secure libraries.
4. Infrastructure and supply chain. Assess file and network boundaries, dependency provenance and configuration defaults. If infrastructure exists, identify up to 20 relevant files, prioritizing root modules and resources. Disclose the selected scope.
5. Sensitive data protection. Use approved metadata, redacted scanner summaries, exclusion rules and sanitized examples. Check logging, build artifacts and accidental publication paths. Never read restricted files or reproduce values.
6. CI/CD. Review workflow permissions, untrusted input boundaries, dependency pinning, artifact provenance and required checks.
7. Web only. Check browser output encoding, cookies, request integrity, cross-origin controls, headers and upload policy. For PHP include request handling and framework permission checks.

Include this instruction in every reviewer brief, including follow-ups.

> For each finding, add a proportionality assessment. Identify the affected asset, realistic exposure and prerequisites in this deployment. Assess likelihood and impact after accounting for existing safeguards. Recommend the smallest effective mitigation and explain why the risk reduction justifies its implementation, testing, operational and maintenance costs. Omit speculative risks. If costs outweigh benefits, recommend deferral and state what evidence or change in exposure would warrant reconsideration.

The coordinator must independently check these tradeoffs. Separate deferred hardening from required fixes. Keep unresolved risks in the severity counts and verdict regardless of remediation cost. Optional hardening alone does not warrant another round.

Report the boundary, existing safeguard, gap, concrete impact, safe verification and mitigation for each finding. Use critical/high/medium/low, mapping high to major for remediation. Give severity counts and a verdict of `fail` for any critical, `conditional-pass` for remaining high, otherwise `pass`. Distinguish unchecked controls from passing controls. Map requested compliance concerns without certifying compliance. Follow-up roles cover (A) changed controls and (B) adjacent boundaries and regression tests.
