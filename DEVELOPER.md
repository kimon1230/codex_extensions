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

On macOS, use the Ruff and Black commands under [Testing](#testing) for static checks. In WSL2, run the Linux commands inside the distribution. The standard suite has been verified only on Linux.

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
| [test_sessions.py](tests/test_sessions.py) | Project identity, checkpoints, lifecycle events, and recovery |
| [test_extensions.py](tests/test_extensions.py) | Python project boundaries, formatters, pytest, and workflow installation |
| [test_review_contract.py](tests/test_review_contract.py) | Review interfaces, reference links, and checks for missing or duplicate evaluation cases |
| [test_trust.py](tests/test_trust.py) | Installation conflicts, trust preservation, and removal |
| [test_install.sh](tests/test_install.sh) | Global instructions link, conflicts, and removal in a temporary home. With `jq` and Codex it also checks instruction discovery |
| [test_install.ps1](tests/test_install.ps1) | Windows instructions and workflows, conflicts, custom homes, repeat runs, and removal |

### PowerShell installer test

Run this from the checkout root in Windows PowerShell. The test creates a temporary profile, checks installation and removal, and restores the original environment.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tests\test_install.ps1
```

With PowerShell 7 on Linux, run `pwsh -NoProfile -File ./tests/test_install.ps1`. That exercises the script logic. Check Windows path handling and client discovery on Windows itself.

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

## Architecture

### Hook entry points and imports

Codex sends a JSON event on standard input. Installed commands use `/usr/bin/python3 -I` and an absolute path. Keep standalone handlers self-contained so they run from another project's working directory. The Python hooks invoke the target project's tools from its own `.venv`.

- [guard.py](security/guard.py) checks the tool name, working directory, and command. A denial uses `hookSpecificOutput.permissionDecision` with a reason. Malformed or oversized events are denied.
- [python_hooks.py](security/python_hooks.py) checks the allowlist and Git root before selecting tools. It reports advisory failures through `systemMessage`. It skips subagent events, recursive Stop calls, and Git directory or worktree overrides.
- [session.py](skills/save/session.py) shares project resolution and storage across the `paths`, `save`, and `hook` modes.

The checkout's installer modules can import siblings. The shell scripts run `sessions.py` and `extensions.py` with `-B -E -s` so the script directory remains available for imports such as `from manage import replace_config`. Adding a checkout-only import to an installed handler breaks that separation. Exercise the installed copy in a temporary home when changing imports.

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

The helper derives a project name from the origin, Git root, or working directory. It checks the root identity in `ref-cache.json` to detect collisions. An exclusive lock serializes updates. The `.pending.json` journal lets the next invocation complete an interrupted publication of both histories and the cache. Keep recovery and ownership checks together when changing the file format.

### Install mechanism

[install.ps1](install.ps1) uses the Windows user profile for skills and honors `CODEX_HOME` for global instructions. It checks all destinations before writing and adds an ownership comment to the Markdown copies. The `-Uninstall` switch compares each file with its expected content before removal. Keep the script compatible with Windows PowerShell 5.1 and PowerShell 7.

[install.sh](install.sh) and [uninstall.sh](uninstall.sh) handle the global instructions link directly on Linux and macOS. Use portable utility options for this path. On Linux, each optional flag selects a Python installer and a marked section of `$CODEX_HOME/config.toml`.

| Module | Responsibilities |
| --- | --- |
| [manage.py](security/manage.py) | Render [profile.toml](security/profile.toml) with resolved paths, install the guard and Git rules, and select the default profile |
| [sessions.py](security/sessions.py) | Copy the save skill and helper, register session events, and handle trust records during removal |
| [extensions.py](security/extensions.py) | Build file and configuration snapshots for workflows and Python hooks |

`replace_config()` parses the proposed TOML, writes a temporary file in the same directory, checks that the original bytes still match, and replaces the file. Keep unrelated settings and trust records intact. Never add trust on installation.

Changing a packaged file or generated block can make an older installation fail its exact-match check. Test installation, repeated installation, refusal on conflicting edits, and removal with a disposable home. For a live upgrade, follow the [update order](README.md#updating) before changing checkout versions.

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

Keep technology checks in adjacent reference files. List them explicitly in both [the Linux workflow installer](security/extensions.py) and [the PowerShell installer](install.ps1) and cover both installation and removal tests. Include the entire skill directory on macOS. Use the original source revision to uninstall existing snapshots before updating.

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
