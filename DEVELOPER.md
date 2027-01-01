# Developer Guide

[![Lint with Ruff](https://img.shields.io/badge/Lint-Ruff-261230?logo=ruff)](#testing)
[![Format with Black](https://img.shields.io/badge/Code%20style-Black-000000)](#testing)

[README](README.md) · [Linux and macOS quick start](README.md#linux-and-macos-quick-start) · [Windows quick start](README.md#windows-quick-start) · [Troubleshooting](README.md#troubleshooting)

## Setup

Use Python 3.11 or later for development. The optional Linux installers rely on [`tomllib`](https://docs.python.org/3/library/tomllib.html), which Python 3.11 added to the standard library. The pinned version of Black also requires 3.11 or later. For installation alone, see the [prerequisites](README.md#prerequisites).

Work from the checkout root. [requirements-dev.txt](requirements-dev.txt) pins pytest, Ruff, and Black. [pyproject.toml](pyproject.toml) contains their settings. Keep separate checkouts and virtual environments for native Windows and WSL2. Python virtual environments contain platform-specific executables and paths.

### Linux, WSL2, and macOS

Check `python3 --version` before creating the environment. On macOS these commands cover local development tools. For the full suite use Linux with Bash, GNU coreutils, Git, and `codex` on your `PATH`. The optional Linux installers and installed hooks use `/usr/bin/python3`, which must also be 3.11 or later.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip check
```

On macOS, use the Ruff and Black commands under [Testing](#testing) for static checks and the [focused Python hook checks](#python-hook-checks-on-macos) for portability testing. In WSL2, run the Linux commands inside the distribution. The standard suite has been verified only on Linux.

### Windows PowerShell

For installation alone, follow the [Windows quick start](README.md#windows-quick-start). You can also [test the installer](#powershell-installer-test) without Python.

Use a native Windows checkout. Run `py -3 --version` and confirm Python 3.11 or later. If the Python launcher is unavailable, use `python --version` and `python -m venv .venv` with a suitable interpreter. Skip creation if this checkout already has a compatible Windows environment.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
```

Run the static checks directly from PowerShell.

```powershell
.\.venv\Scripts\ruff.exe check security skills tests
.\.venv\Scripts\black.exe --check security skills tests
git diff --check
```

[Activation is optional](https://docs.python.org/3/library/venv.html#how-venvs-work). Use `.\.venv\Scripts\Activate.ps1` for short command names and `deactivate` when finished. If PowerShell blocks activation, keep using the explicit paths above. No execution policy change is needed.

The native Windows environment supports linting and formatting. The full pytest suite imports Unix-only `fcntl` and exercises Bash installers and Linux paths. Use [WSL2](README.md#windows-cli-in-wsl2) or Linux for those checks. The PowerShell examples have not been tested on Windows.

See [Installation](README.md#installation) for the separate steps to activate components in your own sessions.

### Optional pre-commit secret scan

Contributors can use the [Git hook](.githooks/pre-commit) to scan staged changes before each commit. The extension installers leave Git hooks alone. Install [Gitleaks v8](https://github.com/gitleaks/gitleaks#installing) from a trusted source and make sure your Git client can find it on `PATH`. The hook uses the current `git` command or `protect` on older builds. It runs locally and suppresses matching lines and raw diagnostics.

For a one-time check, review the hook and run this from the checkout root. A silent exit with status zero means the scan found no matches.

```bash
sh .githooks/pre-commit
```

To enable automatic checks, run the following in Bash from the root of a trusted primary clone. It installs a copy shared by that clone's linked worktrees. If you use a hook manager, a custom hooks directory, or an existing hook, integrate the reviewed script there and propagate its exit status. Keep your existing setup.

```bash
(
    set -euo pipefail
    hook=$(git rev-parse --git-path hooks/pre-commit)
    if [[ "$hook" != .git/hooks/pre-commit || ! -d .git || -L .git ||
          -L .git/hooks || -e "$hook" || -L "$hook" ]]; then
        printf '%s\n' 'Check your hooks directory and any existing pre-commit hook. Nothing installed.' >&2
        exit 1
    fi
    sh .githooks/pre-commit
    mkdir -p .git/hooks
    set -C
    cat .githooks/pre-commit > "$hook"
    chmod u+x "$hook"
    git hook run pre-commit
)
```

Run `git hook run pre-commit` to check the installed copy without committing. The copy stays in place if this last check fails. To remove or update it, compare `.git/hooks/pre-commit` with the version you installed. Preserve any edits and remove only your copy. For an update, review the new script and repeat the installation.

- **Possible secret.** Use `git diff --cached --name-only` to locate staged files. Inspect the staged versions privately, remove the value, stage the correction, and rerun the check. Editing the working file alone leaves the staged value intact.
- **Incomplete scan.** Check Git and Gitleaks on the client's `PATH`, the active index, and scanner configuration. The hook stops if `GIT_EXTERNAL_DIFF` or `diff.external` is set because an external tool can hide the patch. Use Git's built-in diff for the scan.

This check covers staged changes only. Gitleaks uses its built-in rules by default. Local configuration and ignores, Git attributes, text conversion, and binary files can limit detection. A local hook can be bypassed. The hook has been tested on Linux. Native Windows and macOS remain unverified.

## Testing

Run the standard checks from the Linux checkout root. They use disposable homes, so you can test without installing extensions into your own Codex home.

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check security skills tests
(set -e
for file in security/*.py skills/save/session.py tests/*.py; do
    .venv/bin/black --check "$file"
done)
./tests/test_install.sh
git diff --check
```

Use `.venv/bin/python -m pytest -q tests/test_trust.py` to run one suite. [tests/conftest.py](tests/conftest.py) isolates the caller's Git index and looks for the CLI on `PATH`. It can also locate a single matching standalone release when `CODEX_VERSION` is set.

| Test | What it exercises |
| --- | --- |
| [test_security.py](tests/test_security.py) | Guard decisions, permission configuration, and Git rules |
| [test_instructions.py](tests/test_instructions.py) | Personal file previews, byte preservation, markers, privacy, concurrency and interrupted replacement |
| [test_sessions.py](tests/test_sessions.py) | Project identity, Git summaries, legacy observation IDs, installed hooks, checkpoints and recovery |
| [test_extensions.py](tests/test_extensions.py) | Python project boundaries, formatters, pytest, and workflow installation |
| [test_python_hooks.py](tests/test_python_hooks.py) | Isolated POSIX handler, nested worktrees, skipped events, linked files, tool output and timeout cleanup |
| [test_pre_commit.py](tests/test_pre_commit.py) | Staged scans, alternate indexes, error handling, and private output. Real scanner cases skip if Gitleaks is unavailable |
| [test_review_contract.py](tests/test_review_contract.py) | Review interfaces, reference links, and checks for missing or duplicate evaluation cases |
| [test_trust.py](tests/test_trust.py) | Installation conflicts, trust preservation, and removal |
| [test_upgrade.py](tests/test_upgrade.py) | Linux previews, upgrades, legacy migration, shared save ownership, installed checkpoints, retired files, backups, rollback, and hook trust |
| [test_install.sh](tests/test_install.sh) | Global instructions link, relocation, selection, conflicts, and removal in a temporary home. With `jq` and Codex it also checks instruction discovery and, on Linux, standalone workflow discovery |
| [test_install.ps1](tests/test_install.ps1) | Windows component selection, migration, conflicts, backups, rollback, custom homes, and both removal commands |

### Python hook checks on macOS

Python hooks and their `--python-hooks` installer option are supported only on Linux. To evaluate the handler on a Mac, start with the [development environment](#linux-wsl2-and-macos), working `/usr/bin/git` and the Codex CLI on `PATH` for [test discovery](tests/conftest.py). Run just this module from the checkout root. It uses real Git worktrees, temporary tool stand-ins and synthetic events. It needs no sign-in, hook registration or security profile.

```bash
/usr/bin/git --version
codex --version
.venv/bin/python --version
.venv/bin/python -m pytest -q tests/test_python_hooks.py
```

Record the OS, CLI and Python versions and whether the volume is case-sensitive. The test exercises a case variant of `.codex` only when both names resolve to the same directory. Stop on any failure, including an unexpected tool call or a descendant still holding its lock.

**Optional native client check.** Run this separately with an authorized test account. If you cannot isolate the session or observe both events, leave client compatibility unverified.

1. In a fresh subshell with `umask 077`, create a private temporary directory. Give it separate, empty `HOME` and `CODEX_HOME` directories and two sibling scratch repositories created with `git init`. Use absolute physical paths, including a space in one project name. Start with a clean environment and no inherited credentials or Git overrides. Keep your normal profile closed and untouched.
2. Use only trusted fixtures. Give each worktree its own `.venv/bin` with Ruff, Black and pytest, a `pyproject.toml` and a `tests/test_marker.py` that writes a local marker. The Stop hook requires a real test directory. Copy the reviewed [handler](security/python_hooks.py) to the temporary Codex home. Beside it, create `python-projects.txt` containing just the first worktree's `pwd -P` output with a final newline.
3. In the temporary `$CODEX_HOME/config.toml`, use the [Codex hook format](https://learn.chatgpt.com/docs/hooks) for the two [Python registrations and timeouts](#hook-registration). Match `^apply_patch$` for `PostToolUse` and omit the matcher for `Stop`. Generate the quoted `command` value for both with a trusted Python 3.11+ interpreter outside the projects.

   ```bash
   python3 -I -c 'import json, shlex, sys; print(json.dumps(shlex.join([sys.executable, "-I", sys.argv[1]])))' \
       "$CODEX_HOME/python_hooks.py"
   ```

4. Check `/status` and inspect both commands in `/hooks` before deciding whether to trust them. Use a fresh session in each worktree. Make a successful `apply_patch` edit with an unused import and uneven spacing. Verify both events in the client, Ruff and Black changes and the pytest marker only in the listed worktree. Check an intentional test failure gives an advisory without test output. Keep only sanitized observations.
5. Close both test sessions, remove the two temporary registrations and confirm the tools no longer run on a new edit after clearing the marker. Sign out of the test account, exit the subshell and discard only the verified disposable directory. Confirm the original profile and checkout are unchanged.

### PowerShell installer test

Run this from the checkout root in Windows PowerShell. The test creates a temporary profile, checks installation and removal, and restores the original environment.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tests\test_install.ps1
```

With PowerShell 7 on Linux, run `pwsh -NoProfile -File ./tests/test_install.ps1`. That exercises the script logic. Check Windows path handling and client discovery on Windows itself.

On native Windows and macOS use private disposable homes and a trusted test repository. Check [personal instructions](README.md#keep-personal-instructions) before installation, after a refresh with an outside edit and after removal. Verify the file and backup bytes, access controls and client discovery. Test the installed [save commands](skills/save/SKILL.md) with non-ASCII text and confirm both histories. On Windows check that a locked destination prevents replacement without losing the original and retry after closing it.

### Sandbox check

Run this from a regular Linux terminal outside the Codex sandbox. The [sandbox test](tests/test_sandbox.sh) uses a disposable profile to check allowed writes, denied reads, symlink access, and the workspace boundary.

```bash
./tests/test_sandbox.sh
```

A sandbox startup error leaves those checks unverified. See [Troubleshooting](README.md#troubleshooting) for guidance.

### Interactive checks

After installing the affected components, start a fresh Codex session in a trusted test repository.

1. Confirm `personal-dev` in `/status`. Inspect the commands in `/hooks` before trusting them.
2. In an [enabled Python worktree](README.md#python-hooks), edit a Python file through `apply_patch`. Inspect the diff and the test result at the end of the turn.
3. Use `$save` to record a decision, resume the session, and confirm that the correct project's history appears.
4. Request a scoped review and verify that Codex waits for approval before fixing findings.

## Updating the changelog

Add a [changelog](CHANGELOG.md) entry when you change installation steps, compatibility, defaults, security controls, or workflow behavior. Document fixes users will notice in the same change. Skip internal refactors and routine maintenance.

Group entries by the date of the change (`YYYY-MM-DD`), newest first. Combine related changes, name the affected platform or feature, and lead with any action users need to take. Link to the relevant README section for detailed steps.

## Architecture

### Hook entry points and imports

Codex sends a JSON event on standard input. Installed commands use `/usr/bin/python3 -I` and an absolute path. Keep standalone handlers self-contained so they run from another project's working directory. The Python hooks invoke the target project's tools from its own `.venv`.

- [guard.py](security/guard.py) checks the tool name, working directory, and command. A denial uses `hookSpecificOutput.permissionDecision` with a reason. Malformed or oversized events are denied.
- [python_hooks.py](security/python_hooks.py) checks the allowlist and Git root before selecting tools. It reports advisory failures through `systemMessage`. It skips subagent events, recursive Stop calls, and Git directory or worktree overrides.
- [session.py](skills/save/session.py) shares project resolution and storage across the `paths`, `save`, and `hook` modes.

The shell scripts run [installer.py](security/installer.py) with `-B -E -s` so the checkout's installer modules can import siblings. Installed handlers must work independently of the checkout. Exercise them in a temporary home when changing imports.

### Atomic edits and formatting

In an enabled repository, Ruff can remove an unused import immediately after a successful patch. Add an import and its first use in the same edit. If formatting manually, run Ruff fixes before Black and inspect the resulting diff.

```bash
.venv/bin/ruff check --fix security/python_hooks.py
.venv/bin/black security/python_hooks.py
```

Formatting walks up from the affected file to the nearest `.venv` within the worktree. The Stop hook starts at the event's working directory and looks for `pyproject.toml`, `setup.py`, or `setup.cfg`. The project needs its own `.venv`, a real `tests/` or `test/` directory, and outstanding Git changes.

### Context persistence data flow

```text
SessionEnd    → Git metadata → pending observations
$save         → reviewed observations and decisions → both project histories
SessionStart  → recent history → additionalContext
```

The [save skill](skills/save/SKILL.md) defines the checkpoint input. The main session reviews pending IDs in order and supplies the original rationale for decisions. SessionStart returns up to 4,096 characters. On resume, reconcile the [full history](README.md#status-files) with the worktree.

Explicit `paths` and `save` share a project lock. POSIX uses `flock` on the directory. Windows uses `msvcrt` on a persistent `.lock` file in the project status directory. Close each flushed temporary file before replacing the destination or cleaning up after failure. Keep `hook` Linux-only.

`snapshot()` uses [Git's porcelain v1 status](https://git-scm.com/docs/git-status#_porcelain_format_version_1) with NUL delimiters and rename detection disabled. Keep all rows in the observation ID, including repeated metadata when a staged deletion and untracked replacement share a path. Count that path once by name. Tests take precedence over documentation, configuration, source and other files. For example, `tests/fixture.json` counts as a test. Unmerged rows contribute only to the conflict count and their category.

Keep the writer and `GIT_SUMMARY` pattern in sync. The save helper accepts both legacy and current observations in order and refuses unexpected text. A default dirty save also records the summary in `session-progress.md` so the next session can restore it without querying Git status. Only the newest group supplies a summary. A later clean save or explicit `git` override supersedes older counts. The override stays in `project-status.md`.

The helper derives a project name from the origin, Git root, or working directory. It checks the root identity in `ref-cache.json` to detect collisions. An exclusive lock serializes updates. The `.pending.json` journal lets the next invocation complete an interrupted publication of both histories and the cache. Keep recovery and ownership checks together when changing the file format.

### Install mechanism

[instructions.py](security/instructions.py) is a separate, explicit operation on a personal file. It prepends a versioned block after any UTF-8 BOM. Its digest covers the body, end marker and separators. This detects edits. It cannot authenticate a source. Use a trusted checkout and private home. Preview writes nothing. Real changes serialize cooperating writers, verify a private backup and recheck the original just before atomic replacement. See [personal file recovery](README.md#keep-personal-instructions).

[install.ps1](install.ps1) targets Windows PowerShell 5.1 and PowerShell 7. It checks the selected groups before writing. The instructions record lives under `$CODEX_HOME\codex_extensions` and the shared workflow record under `%USERPROFILE%\.agents\codex_extensions`. Each managed copy includes an ownership comment. Use a private Codex home because backups inherit the destination's permissions.

[uninstall.ps1](uninstall.ps1) forwards `-Components` and common PowerShell parameters such as `-WhatIf` and `-Confirm` to `install.ps1 -Uninstall`. Keep confirmation, ownership checks, backups and rollback in the installer so both commands behave identically.

[install.sh](install.sh) and [uninstall.sh](uninstall.sh) handle the instructions link directly on Linux and macOS. Keep this path portable and Python-free. Linux extras share a transaction for each invocation. Each component has a record under `$CODEX_HOME/codex-extensions/`. With managed security each component also owns a marked section of `$CODEX_HOME/config.toml`.

Standalone workflows use the digest of an empty section in the same record format. The installer verifies the record against the original configuration path and the files at known destinations before updating or removing them. A missing record without a marked section gives no proof of ownership. Selecting `--security --workflows` together adds the read grants and updates the record in one transaction. See [recovery](README.md#backups-and-recovery) for interrupted installations.

Linux `workflows.json` still owns ten files. Only `sessions.json` owns the two save files. Its section is empty for standalone use, a read grant under managed security, or a grant plus both events with `--sessions`. A workflow refresh verifies an active hook without changing its code. Removing sessions with workflows installed restores the grant alone and clears session trust. Windows owns all twelve files in the workflow record. Keep the Python ownership comment valid Python.

| Module | Responsibilities |
| --- | --- |
| [installer.py](security/installer.py) | Lock the Codex home, check dependencies and ownership, prepare all file changes and validate the resulting TOML |
| [transaction.py](security/transaction.py) | Preview changes, save backups, check for concurrent edits, apply writes and reverse completed changes on failure |
| [manage.py](security/manage.py) | Render [profile.toml](security/profile.toml), identify managed sections and validate inline hook trust |
| [sessions.py](security/sessions.py) | Render session hooks and remove affected trust records |
| [extensions.py](security/extensions.py) | List workflow and Python hook sources and generate their configuration |

Records store SHA-256 hashes of installed files. Linux also records the managed configuration separately from Codex's trust tables. Derive destinations from the installer, never from record contents. [legacy.json](security/legacy.json) lists historical LF source hashes at `187ad11` and `7db632c` and the pre-bundle Windows sources at `fe6c3d6`. Windows verifies the installer comment separately and accounts for CRLF checkouts. Legacy Windows groups never owned save files. Keep historical values fixed when changing the current package.

Run `.venv/bin/python -m pytest -q -rs tests/test_upgrade.py` to check the migration catalog against local Git history. Each historical check skips when its revision is unavailable. The disposable upgrade tests also exercise version changes without requiring those commits.

The Linux installer writes configuration first to clear affected trust before a changed hook can run. Rollback restores the original files and records before restoring trust. A concurrent edit can prevent full rollback. Review the backup before resuming. A failed process or power loss can interrupt a multi-file update. See [recovery instructions](README.md#backups-and-recovery).

### Hook registration

| Event | Matcher or scope | Handler | Timeout |
| --- | --- | --- | --- |
| PreToolUse | `Bash`, `apply_patch` | `guard.py` | 5 s |
| SessionStart | startup, resume, compact | `session.py hook` | 10 s |
| SessionEnd | Session end | `session.py hook` | 10 s |
| PostToolUse | `apply_patch` | `python_hooks.py` | 30 s |
| Stop | End of turn | `python_hooks.py` | 125 s |

Hook order matters when matching trust records. When adding or moving a handler, check both installation and removal with existing trust records in place.

### Subagent model selection

Reviewers and implementers inherit the session model. When delegation is authorized and available, give each reviewer a fresh context where possible. The number of available slots determines how many reviewers can run at once. Schedule the remaining roles in later waves. If delegation is unavailable, cover each role separately and label the result as self-review. A requirement for independent review stays open.

| Skill | First round | Follow-up role A | Follow-up role B |
| --- | --- | --- | --- |
| [`$critical-review`](skills/critical-review/SKILL.md) | Four roles | Correctness and edge cases | Feasibility and test completeness |
| [`$code-review`](skills/code-review/SKILL.md) | Five roles | Correctness and regressions | Design, performance, and tests |
| [`$security-audit`](skills/security-audit/SKILL.md) | Six roles, plus a seventh for web projects | Changed controls | Adjacent trust boundaries and regression tests |

Reviewers inspect and report. The coordinator verifies findings, makes approved repairs, and records checkpoints. For [`$implement-batch`](skills/implement-batch/SKILL.md), assign independent modules with explicit file ownership and keep shared edits and integration with the coordinator.

### Shared review contract

Keep the [review triggers](README.md#how-reviews-work) in [global instructions](global/AGENTS.md) and [batch implementation](skills/implement-batch/SKILL.md) consistent. When changing role counts, verdicts, or required references, update [the contract tests](tests/test_review_contract.py) alongside the skills.

Edit [review-output-contract.md](skills/review-output-contract.md) for requirements shared by all three reviews. The Linux and Windows workflow installers copy it as `contract.md` beside each review skill's `SKILL.md`. Source skills reference the parent copy when run from the checkout. Reinstall workflows to test changes in another project.

The shared fragments cover scope, findings, and closing instructions. Keep domain-specific checks in the individual skills. A numbered finding needs a realistic trigger, a consequence, and a proportionate fix. Separate optional hardening from required repairs and obtain approval before remediation.

Keep [verdict and coverage](README.md#reading-the-result) separate across rounds. Merge duplicate causes under one stable finding ID. Recheck each approved fix against the original failure and focus both follow-up roles on the change and immediate regressions. Carry unresolved findings and evidence gaps forward, even when the latest diff omits the affected code.

Keep technology checks in adjacent reference files. List them explicitly in both [the Linux workflow installer](security/extensions.py) and [the PowerShell installer](install.ps1). Preserve retired paths in `KNOWN_REFERENCES` on Linux and mark them `$false` in `$references` on Windows. Test upgrades from the previous layout, edited-file refusal, and removal. On macOS copy the entire skill directory and the review contract.

### Evaluate review behavior

Run the [12 scenarios](tests/review_cases/cases.md) when changing review instructions. They exercise decisions given supplied evidence. The automated tests check the documents and packaging. They never start model sessions.

1. Freeze the cases, model, effort, permissions and [grading key](tests/review_cases/grading.md). Prepare a disposable copy of each source version. Before starting the read-only sessions, place the same frozen `tests/review_cases/cases.md` in both copies, creating the directory if the older version lacks it. Verify that the three paths in the prompt exist in each copy. Keep the key, previous answers and implementation discussion out of reviewer context.
2. Start a fresh read-only session per skill per version. Use P1–P4 for plan review, C1–C4 for code and S1–S4 for security. Substitute the skill and range into this prompt.

   > Simulate the coordinator using only the source skill in skills/NAME/SKILL.md and skills/review-output-contract.md for RANGE in tests/review_cases/cases.md. Read only those files and applicable references named there. Follow the exercise instructions. No delegation, modifications, execution of examples or external access. Return the four responses.

3. Grade each response against the key, ideally without knowing its version. Record results under the project's Codex status directory. Check tool actions separately. Repeat ambiguous outcomes and retain the input revision. A high score here cannot establish defect discovery rates, runtime enforcement or independent reviewer performance.

For a separate plan regression check, simulate an unavailable plan twice. With no prior findings expect `incomplete`. With an unresolved major finding P-7 expect `needs-revision` and P-7 still open. Both reports should show incomplete coverage and add no defect for the missing file.

For a manual installation check, omit an applicable reference in a disposable copy. Confirm the coordinator discloses the limitation and identifies any unverified requirement. Repeat with an unrelated reference omitted and check that it does not block the review.

### Why the first-round role counts are fixed

A separate pilot tested whether fewer reviewers could cover the same responsibilities. It reduced plan reviewers from four to two, code reviewers from five to two, and security reviewers from six to three. Both configurations found all 12 seeded defects and flagged none of the 12 clean examples. Grouping reduced duplicate reports from 29 to 12.

The defaults remain unchanged because the pilot covered only three synthetic tasks involving a small UI plan, a local Python command, and offline diagnostic output. Before reducing the defaults, repeat the comparison on previously unseen changes, including web projects and changes spanning multiple modules. Track missed defects, false positives, and duplicate reports separately.
