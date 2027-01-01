# Codex Extensions

A set of Linux tools for the Codex CLI that brings consistent development practices to your repositories. Start with shared coding instructions, then add a restricted permission profile, project checkpoints, review skills, or automatic Python checks.

## Choose what to install

| Component | What it adds | Requires |
| --- | --- | --- |
| [Global instructions](#quick-start) | Coding conventions, validation steps, and rules that leave Git publication to you | Bash and GNU coreutils |
| [Security](#security) | The `personal-dev` permission profile, Git rules, and a shell and patch guard | Codex CLI and system Python 3.11+ |
| [Session persistence](#session-persistence) | The `$save` skill, recent context at startup, and Git summaries at session end | Security |
| [Review and implementation skills](#review-and-implementation-skills) | Plan reviews, code reviews, security audits, and coordinated implementation | Security. Install sessions for checkpoint support |
| [Python hooks](#python-hooks) | Ruff and Black after edits, plus pytest at the end of a turn | Security and an explicitly enabled Git repository |

## Quick start

Review [the global instructions](global/AGENTS.md) before installing them. Run these commands as your regular user. If you already have a checkout, run just `./install.sh` from its root.

```bash
git clone https://github.com/kimon1230/codex_extensions.git
cd codex_extensions
./install.sh
```

Start a fresh Codex session in a project directory. The instructions cover Python, JavaScript, TypeScript, and shell scripts. They also guide planning, testing, reviews, and handoffs across projects.

The default command creates a symbolic link from `$CODEX_HOME/AGENTS.md` to this checkout's `global/AGENTS.md`. Keep the checkout in place. Changes to the linked file apply to future sessions. If you already have an instructions file or an override, the installer stops so you can reconcile them.

**The default install changes only the instructions.** Install the optional components below for enforced permissions, executable hooks, and named skills. Run installer commands from the checkout root.

## Security

Review the [permission profile](security/profile.toml), [Git rules](security/git.rules), and [guard](security/guard.py). The installer makes `personal-dev` the default profile and registers a `PreToolUse` hook in `config.toml`.

### Prepare your environment

Use a regular Linux terminal with Git and `codex` on your `PATH`. The installed helpers use the standard library and require Python 3.11 or later at `/usr/bin/python3`. The development environment is separate.

`CODEX_HOME` defaults to `$HOME/.codex`. Leave it unset unless you use a custom location. Use the same location for installation, Codex sessions, and removal.

Close other sessions editing your Codex configuration. The following commands create missing directories and an empty configuration file if needed. Existing configuration is preserved.

```bash
codex_home="${CODEX_HOME:-$HOME/.codex}"
mkdir -p -m 700 "$codex_home" "$codex_home/plans" "$codex_home/status"
if [ ! -e "$codex_home/config.toml" ]; then
    (umask 077 && touch "$codex_home/config.toml")
fi
```

The optional installers check that installation directories belong to your user and disallow group or other write access. They leave existing permissions unchanged. Review shared directories and any conflicting sandbox, permission, or hook settings before proceeding.

### Test and enable the profile

Run the disposable sandbox check from a normal terminal, outside a Codex sandbox. It uses synthetic files and a temporary Codex home. It checks workspace writes, access to plans and status, denied reads, a symlink, and writes outside the workspace.

```bash
./tests/test_sandbox.sh && ./install.sh --security
```

If the check fails, investigate the reported error before relying on the profile. A failure during sandbox startup leaves the filesystem checks unverified.

After installing, start a new Codex session in a project directory. Check `/status` for the effective profile. Open `/hooks`, inspect the `PreToolUse` command, and trust it only if it runs the expected `codex-extensions-guard.py` in your Codex home. Repeat this review for each optional hook you install.

### Scope and limits

- The profile disables sandbox network access, allows workspace writes, restricts Git and agent metadata, and grants write access to **all** projects under the plans and status directories. Open Codex at a project root to keep the workspace boundary narrow.
- Standalone installations get read access to the CLI and app-server daemon release directories. Other toolchains and caches may need additional permissions.
- Sensitive-file patterns cover selected names. Linux resolves deny globs at sandbox startup. Newly created files and alternate names can escape those checks. Keep secrets and publishing credentials outside workspaces.
- The Git rules forbid direct `git commit` and `git push` prefixes. The guard examines shell commands and patch paths. It can flag harmless text or miss aliases, scripts, and runtime expansions. Connected apps are outside its scope. Restrictions on merges, tags, and releases rely on the global instructions.

## Session persistence

```bash
./install.sh --sessions
```

Restart Codex and review `SessionStart` and `SessionEnd` in `/hooks`. Both invoke the [session helper](skills/save/session.py) installed under `~/.agents/skills/save/`. Start or resume a session after trusting the commands.

Use [`$save`](skills/save/SKILL.md) at a milestone or before disconnecting. For example, enter this in Codex.

```text
$save Record the parser decision, the tests that passed, and the remaining rollout check.
```

| Event | What gets recorded or restored |
| --- | --- |
| Explicit save | Decisions, rationale, validation evidence, and next steps in two project histories |
| Session start, resume, or compaction | Up to 4,096 characters of recent context for Codex to reconcile with the working tree |
| Session end | Counts of staged, unstaged, and untracked paths in a dirty Git worktree. No file contents, diffs, or transcripts |

Automatic summaries can miss changes with identical metadata or an abrupt disconnect. Review pending observations at the next explicit save.

Plans live under `$CODEX_HOME/plans/<project>/`. Checkpoints live under `$CODEX_HOME/status/<project>/`. Read `session-progress.md` for details and `project-status.md` for summaries. Keep both histories and `ref-cache.json` together and private.

The helper derives the project name from the Git origin, falling back to the repository or current directory name. Separate checkouts sharing a name require reconciliation. If ownership information is missing, verify the original checkout and restore its matching cache from backup. Interrupted saves are checked for recovery on the next invocation.

## Review and implementation skills

```bash
./install.sh --workflows
```

Restart Codex. Invoke a skill by name and give it a scope. These examples are prompts for Codex.

| Skill | Example prompt |
| --- | --- |
| [`$critical-review`](skills/critical-review/SKILL.md) | `$critical-review Check the proposed import plan for missing acceptance tests.` |
| [`$code-review`](skills/code-review/SKILL.md) | `$code-review Review the current changes, including untracked files.` |
| [`$security-audit`](skills/security-audit/SKILL.md) | `$security-audit Review how the importer handles untrusted files.` |
| [`$implement-batch`](skills/implement-batch/SKILL.md) | `$implement-batch Implement batch 1 of the approved import plan.` |

The three review skills share a [review contract](skills/review-output-contract.md). Reviewers assess realistic failure scenarios, impact, and repair costs. Optional hardening stays separate from numbered findings. Reviewers ask for approval before remediation and focus follow-ups on the fixes and potential regressions.

The batch skill coordinates work from an approved plan, validates the combined changes, and uses `$save` for handoff.

## Python hooks

```bash
./install.sh --python-hooks
```

Restart Codex and review `PostToolUse` and `Stop` in `/hooks`. Both run `python_hooks.py` under `$CODEX_HOME/python-hooks/`.

**Enable only repositories you trust.** Formatting tools and tests execute project-controlled code. From the root of each trusted Git worktree, add its canonical path on a line of its own.

```bash
pwd -P >> "${CODEX_HOME:-$HOME/.codex}/python-hooks/python-projects.txt"
```

- After a successful `apply_patch` edit, the hook runs Ruff fixes and then Black on affected Python files using the nearest project `.venv`. Shell edits do not trigger formatting.
- At the end of a turn, the hook runs local pytest for a dirty Python project with a manifest and test directory. Failures produce a warning. Missing tools are skipped.
- Nested Git repositories need their own entry and session root. The Python hooks skip Git directory and worktree overrides. Both Python and session hooks reject Git roots containing carriage returns or newlines.

Remove a repository's line to disable its hooks. Run checks explicitly when you need verified results.

## Updates and removal

The global instructions are linked. Optional components are **installed copies**. Skills live under `~/.agents/skills/` even with a custom `CODEX_HOME`. Each review skill gets a copy of the shared contract.

Before updating the checkout, remove affected copies using the matching source version. Then update the checkout, reinstall the components, restart Codex, and review hook trust. If installed files or managed configuration differ, inspect the differences before replacing anything.

For a full removal, run the applicable commands in this order. Remove dependent components before security.

```bash
./uninstall.sh --python-hooks
./uninstall.sh --workflows
./uninstall.sh --sessions
./uninstall.sh --security
./uninstall.sh
```

Restart Codex. Removal preserves unrelated configuration, project history, and the Python project list. The final command removes only the instructions link pointing to this checkout.

## Development and verification

Use Python 3.11 or later and a local virtual environment. Run these commands from the checkout root with Git and Codex CLI available.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/ruff check security skills tests
.venv/bin/black --check security skills tests
./tests/test_install.sh
```

The installer test uses a temporary home. With `jq` and Codex CLI available it also verifies that the complete instructions appear in an isolated prompt. Run the [sandbox check](#test-and-enable-the-profile) separately.

For a live check, start a fresh session in a trusted test repository. Confirm the profile and hooks, edit a Python file through Codex, and inspect the formatting and test results. Save a checkpoint, resume, and confirm the correct project history appears. Try a scoped review and verify that Codex waits for approval before making repairs.

## License

[MIT](LICENSE)
