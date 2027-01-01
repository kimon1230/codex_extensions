# Infrastructure and delivery checks

Use scoped local declarations, sanitized examples and existing policy tests. Distinguish intended configuration from verified deployment state.

## Infrastructure

- Follow module defaults and environment overrides to the effective network rules. For a private service, compare access from the intended workload with access from an unrelated network, accounting for upstream filters.
- Trace a workload's permissions through inherited grants and resource policies. Look for evidence that it can write its assigned storage path and cannot modify another tenant's files.
- If a volume is shared, compare the mounts and file permissions of readers and writers. Check whether a reader can alter data trusted by the writer.

## CI and dependencies

- Trace event filters, job conditions and approval gates. Check which failures block integration and which changes can publish. Distinguish configured jobs from verified enforcement, including when CI is managed elsewhere.
- Follow untrusted contributions, event data, caches and artifacts into commands and privileged jobs. Check that job permissions are limited to what each job needs and that untrusted code cannot access secrets, privileged runners or protected outputs.
- Check the origin and integrity of external actions, shared workflows and build images. Where a trusted revision is required, verify what the job resolves and whether an unexpected replacement would be rejected.
- For promoted artifacts, follow the originating revision and build identity through verification. Look for acceptance of a matching build and rejection of an unrelated artifact before deployment.
- Where the build depends on pinned inputs, compare resolved versions and integrity metadata with the installer's enforcement settings. Check that a valid lockfile works and an unexpected mismatch blocks the build.
