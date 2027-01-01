# Codex Extensions

[![OpenAI Codex](https://img.shields.io/badge/OpenAI-Codex-116B59)](https://openai.com/codex/)
[![Linux, macOS, and Windows compatibility](https://img.shields.io/badge/Platforms-Linux%20%2F%20macOS%20%2F%20Windows-2764A4)](#compatibility)
[![5 skills](https://img.shields.io/badge/Skills-5-6842A0)](#skills)
[![Hooks for Linux](https://img.shields.io/badge/Hooks-Linux-B45309)](#hooks)
[![Quick start requires no Python](https://img.shields.io/badge/Quick%20start-No%20Python%20required-0F6B68)](#prerequisites)
[![MIT license](https://img.shields.io/badge/License-MIT-green)](LICENSE)

Codex Extensions gives OpenAI Codex an opinionated workflow for planning, implementing, and reviewing changes across your repositories. It builds on Codex's native support for instructions, skills, and hooks. Optional [Linux extras](#linux-extras) add guardrails for file and network access, carry project context between sessions, and automate Python checks.

Install the [global instructions](global/AGENTS.md) once for your user account. They ask Codex to preserve your work, follow each project's conventions, plan substantial changes, and report which checks passed, failed, or were skipped. You keep control of commits and pushes.

The five [skills](#skills) review plans, implement approved changes, review code, audit security and save checkpoints. You can install them separately from global instructions.

**Already have a personal `AGENTS.md`?** Follow [Keep personal instructions](#keep-personal-instructions) to add a removable section or install just the skills. The regular installers leave your file alone.

[Linux and macOS](#linux-and-macos-quick-start) · [Windows](#windows-quick-start) · [Using the skills](#skills) · [Updates](#updating) · [Changelog](CHANGELOG.md) · [How reviews work](#how-reviews-work) · [Compatibility](#compatibility) · [Troubleshooting](#troubleshooting) · [Developer Guide](DEVELOPER.md)

## Linux and macOS quick start

With Git and Codex installed, run these commands in Terminal as your regular user. You can link the global instructions without Python. For just the skills on Linux, stop after `cd codex_extensions` and follow [Linux workflows](#linux-workflows).

```bash
git clone https://github.com/kimon1230/codex_extensions.git
cd codex_extensions
./install.sh
```

Start a new Codex session. The installer links [global instructions](global/AGENTS.md) into your Codex home. Keep the checkout in place. For more features, see [Linux extras](#linux-extras) or [macOS workflows](#macos-workflows).

## Windows quick start

For the native [Codex CLI](https://developers.openai.com/codex/cli/) and [Windows desktop app](https://developers.openai.com/codex/app/windows/), install [Git for Windows](https://git-scm.com/downloads/win) and run these commands in PowerShell as your regular user.

```powershell
git clone https://github.com/kimon1230/codex_extensions.git
Set-Location .\codex_extensions
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1
```

Restart Codex and open a new chat. One installation covers both clients using the default Windows home. It copies the global instructions and five [skills](#skills). Installation needs no Python, WSL, or administrator access. Running `$save` requires [Python and Git](#prerequisites). See [Windows details](#windows) for updates and removal.

## Compatibility

| Environment | Installation path | Verification |
| --- | --- | --- |
| Linux x86-64 CLI | [Automated](#linux) | Standard tests and installer checked with Codex CLI 0.180.0 and Python 3.13.5 |
| Windows WSL2 CLI | [Linux installer inside WSL2](#windows-cli-in-wsl2) | Untested in WSL2. Run the sandbox check in the distribution |
| Native Windows | [PowerShell for CLI and desktop](#windows-quick-start) | Tested with PowerShell 7 on Linux. Native Windows unverified |
| macOS | [CLI and desktop app](#linux-and-macos-quick-start) | Bash installer for global instructions. Native macOS unverified |
| Linux desktop | CLI installer only | Desktop integration unverified |

### Prerequisites

Both quick starts require Git and Codex. Linking or copying the full global instructions and copying the skills on Windows and macOS work without Python.

- **Personal instructions** use a separate [helper](#keep-personal-instructions) with Python 3.11 or later.
- **Manual checkpoints** use Python 3.11 or later and Git. The [save helper](skills/save/session.py) uses `/usr/bin/git` on Linux and macOS or `C:\Program Files\Git\cmd\git.exe` on Windows. Check that the interpreter and Git are available to Codex.

[![Linux extras and development require Python 3.11 or later](https://img.shields.io/badge/Linux%20extras%20and%20development-Python%203.11%2B-3776AB?logo=python&logoColor=white)](DEVELOPER.md#setup)

- **[Linux extras](#linux-extras)**, including [standalone workflows](#linux-workflows), use the system interpreter. Check that `/usr/bin/python3 --version` reports 3.11 or later. Activating a virtual environment won't change which interpreter the installer uses.
- **[Development](DEVELOPER.md#setup)** uses a project virtual environment with Python 3.11 or later. The compatibility table lists the version used for testing.

## Structure

```text
├── global/AGENTS.md             # Global coding and workflow instructions
├── install.sh                   # Linux and macOS instructions, optional Linux components
├── install.ps1                  # Windows installation and upgrades
├── uninstall.sh                 # Linux and macOS removal
├── uninstall.ps1                # Windows removal
├── security/
│   ├── profile.toml             # personal-dev filesystem and network policy
│   ├── git.rules                # Forbidden Git command prefixes
│   ├── guard.py                 # PreToolUse shell and patch checks
│   ├── python_hooks.py          # PostToolUse formatting and Stop tests
│   ├── installer.py             # Linux component selection and upgrade checks
│   ├── instructions.py          # Optional section in a personal AGENTS.md
│   ├── transaction.py           # Backups, writes and rollback
│   ├── legacy.json              # Recognized files from older installations
│   ├── manage.py                # Permission profile and hook trust checks
│   ├── sessions.py              # Session hook configuration
│   └── extensions.py            # Workflow and Python hook packages
├── skills/
│   ├── save/                    # Checkpoints and session.py lifecycle helper
│   ├── critical-review/         # Plan review
│   ├── implement-batch/         # Coordinated implementation
│   ├── security-audit/          # Security review
│   ├── code-review/             # Code review
│   └── review-output-contract.md
├── tests/                       # Python, installer, and sandbox checks
├── pyproject.toml               # pytest, Ruff, and Black settings
└── requirements-dev.txt         # Pinned development tools
```

## Hooks

### `guard.py` (PreToolUse)

The [guard](security/guard.py) checks `Bash` commands and `apply_patch` paths for protected files. It also checks shell commands for restricted Git operations. See [Rules](#rules) for what the profile and guard can enforce.

### `session.py` (SessionStart and SessionEnd)

The [session helper](skills/save/session.py) restores recent project context on startup, resume, and compaction. At session end it records a summary of outstanding Git changes. See [Context Persistence](#context-persistence) for what gets saved.

### `python_hooks.py` (PostToolUse and Stop)

The [Python hooks](security/python_hooks.py) run only in [explicitly enabled repositories](#python-hooks).

- After a successful `apply_patch`, Ruff applies fixes and Black formats affected Python files using the nearest project `.venv`. Edits made in a shell skip this hook.
- At the end of a turn, pytest runs in a dirty Python project with a manifest, a local virtual environment, and a test directory. Failures produce a warning. Missing tools are skipped. Run checks explicitly when you need verified results.

## Skills

In the Codex CLI, use [`/skills`](https://learn.chatgpt.com/docs/developer-commands?surface=cli) to browse installed skills or type `$` to select one. Tell Codex what to work on and what success looks like. You can request a review directly, even when the [review rules](#how-reviews-work) wouldn't trigger one.

The [Windows quick start](#windows-quick-start) includes all five skills. The Linux and macOS quick start installs global instructions only. Both `$critical-review` and `$implement-batch` require `$save` for project discovery and handoffs. Only the main session saves checkpoints.

- On [macOS](#macos-workflows), copy the skill directories and their required files together.
- On [Linux](#linux-workflows), `--workflows` includes `$save`. The optional [session hooks](#sessions-and-workflows) automate capture and resume.
- If a skill is missing after installation, [check the active account and Codex home](#troubleshooting).

### Choosing a skill

These examples use a file importer that must leave existing records intact if any row fails.

**Check a plan with [`$critical-review`](skills/critical-review/SKILL.md).** Name the plan or use the one you just wrote. The [verdict](#reading-the-result) tells you whether anything blocks implementation. Codex asks before revising the plan.

```text
$critical-review Does the import plan prevent partial writes if the last row fails?
```

**Build one approved batch with [`$implement-batch`](skills/implement-batch/SKILL.md).** Once the plan review is clean, approve the work and specify the plan and batch number. Codex coordinates the changes, runs checks and reports what passed, what remains open and whether the batch is complete.

```text
$implement-batch Implement batch 1 of the approved import plan.
```

**Review code with [`$code-review`](skills/code-review/SKILL.md).** By default Codex checks staged and unstaged changes and relevant untracked source. Name a file, branch or the whole project for a different scope. Findings explain the failure and how to test for it.

```text
$code-review Check the importer changes and tests for partial writes on failure.
```

**Check safeguards with [`$security-audit`](skills/security-audit/SKILL.md).** Start with the changed code and related controls, or name a specific boundary. The report identifies who controls the input, what needs protection and which safeguards Codex could verify.

```text
$security-audit Review file imports. Can a user overwrite another team's records?
```

**Save a handoff with [`$save`](skills/save/SKILL.md).** Record decisions, checks and next steps in the [project histories](#status-files). Leave out secrets and private data. In a new session, ask Codex to read the full histories and decisions and compare them with the checkout before continuing.

```text
$save Record why we chose rollback, which tests passed and what's left to verify.
```

### Requesting a framework assessment

Ask `$security-audit` to check a specific operation against a named standard or regulation. Include the edition or effective date if you know it. You can also use this approach for other questions, such as access to health records under HIPAA or data collection under GDPR.

```text
$security-audit Check payment logs against applicable PCI DSS requirements.
Use synthetic transactions and identify anything we still need to verify.
```

```text
$security-audit Review release approvals against the SOC 2 Trust Services
Criteria for our assessment. Separate pipeline settings from proof of enforcement.
```

Codex verifies requirements with the issuer or regulator and cites the applicable version and section alongside the local evidence. When public lookup is permitted, searches use public framework terms only. For offline work, provide an authorized copy of the relevant requirements and sanitized evidence.

A pipeline file may show an approval step. If you also need proof that it blocked an unapproved release, coverage stays incomplete until Codex can verify that behavior. A redacted run record can help close the gap. A technical review cannot certify compliance.

### Continuous integration

When you start a project or change how it builds, runs tests, or supports a platform, Codex checks whether your CI covers the change. For example, if you add Windows support to a library, Codex can suggest a native installation test or confirm that a shared job already covers it. You can also ask for a CI assessment directly.

The [global instructions](global/AGENTS.md#continuous-integration) work without the optional skills and respect projects that use local checks only. Asking for an assessment leaves workflows and remote settings untouched. Codex distinguishes local results, checks run for the relevant change, and evidence that a failure blocks merging.

### How reviews work

You can request any review directly. The [global instructions](global/AGENTS.md) also tell Codex when to use each review during development.

- **Plan review** checks each plan before Codex presents it to you.
- **Code review** applies when more than three source files change. Generated and vendored files, build outputs, lockfiles, and fixtures don't count.
- **Security review** applies to authentication, input handling, or external integrations, even in a single file. It also applies when adding CI or changing pipeline triggers, job commands, control scripts, runners, or trust boundaries such as permissions. Adding a test to an existing suite doesn't by itself require a security review. A change can require both code and security review.

If a review skill is unavailable, the instructions ask Codex to say so, perform the checks it can, and label the result as self-review.

The three reviews share a [review contract](skills/review-output-contract.md). Codex checks whether each reported problem can occur in practice, weighs the impact against the cost of fixing it, and merges duplicate reports. Optional hardening stays separate from numbered findings.

Code and security reviewers consult [language](skills/code-review/languages.md), [web and PHP](skills/security-audit/web.md), and [infrastructure and CI](skills/security-audit/infrastructure.md) checks only when applicable. The [Developer Guide](DEVELOPER.md#subagent-model-selection) describes the reviewer roles.

Codex asks for approval before making repairs. That approval covers fixes and follow-up checks within the agreed scope. Changes to the design, scope, or public behavior need separate approval.

### Reading the result

Read the **verdict** and **coverage** together. The verdict tells you whether anything blocks progress. Coverage tells you whether Codex could complete the required checks for the agreed scope.

| Verdict | What it means |
| --- | --- |
| `clean` (plan) or `pass` (code or security) | Coverage is complete and no blocking findings remain. Check any residual risks before proceeding. |
| `incomplete` | No blocker was confirmed, but required evidence is missing. The report identifies the next check. |
| `needs-revision` | The plan has a critical or major finding. |
| `conditional-pass` | **Blocking findings remain.** At least one major code issue or high-severity security issue remains open, with no critical finding. |
| `fail` | The code or security review found a critical issue that remains open. |

If a required import test stops before it checks for partial data, coverage is incomplete. With no confirmed blocker, the verdict is `incomplete`. If a separate check confirms critical data loss, the report says `fail` with `coverage incomplete`.

`$implement-batch` pauses when a required review has open blockers or incomplete coverage. A passing review alone doesn't authorize implementation.

## Rules

[Global instructions](global/AGENTS.md) put UX, accessibility, and industry best practices at the center of design and review. They also cover planning, validation, handoffs, and Git publication. Language conventions apply to the files being edited.

- **Python** uses the project virtual environment. Add imports and their first uses together so Ruff keeps them.
- **JavaScript and TypeScript** follow the project's package manager and lockfile, use ES modules where appropriate, and prefer strict TypeScript.
- **Shell** scripts quote expansions, use `"$HOME"`, check tool availability, and check pipeline failures.

The optional `personal-dev` profile adds enforcement. Start Codex at the project root to keep the workspace boundary narrow.

- The profile disables sandbox network access, allows workspace writes, restricts Git and agent metadata, and grants write access to **all** projects under the plans and status directories.
- Standalone installations get read access to the CLI and app-server daemon release directories. Other toolchains and caches may need additional permissions.
- Sensitive-file patterns cover selected names. Linux resolves deny globs at sandbox startup. Newly created files and alternate names can escape those checks. Keep secrets and publishing credentials outside workspaces.
- The Git rules forbid direct `git commit` and `git push` prefixes. The guard examines shell commands and patch paths. It can flag harmless text or miss aliases, scripts, and runtime expansions. Connected apps are outside its scope. Restrictions on merges, tags, and releases rely on the global instructions.

## Status Line

The Codex CLI has a built-in status line. Try this layout for the current session without changing your saved settings.

```text
/statusline model-with-reasoning git-branch context-remaining five-hour-limit weekly-limit
```

The footer shows the model and reasoning level, Git branch, remaining context, and how much of each available usage limit you have left. Append `permissions` to see the active permission profile or sandbox settings, or `task-progress` to track the latest plan checklist when available.

To save a layout, run [`/statusline`](https://learn.chatgpt.com/docs/developer-commands?surface=cli) without arguments. Choose and reorder the fields, then confirm. Codex saves your selection in `config.toml`.

## Context Persistence

Use `$save` with [workflows](#skills) for manual checkpoints. Automatic start and end events require the [Linux session hooks](#sessions-and-workflows). Installing workflows alone grants no write access. If permissions or a missing runtime prevent saving, Codex should explain the problem and give you an unsaved summary in chat.

| Event | What gets recorded or restored |
| --- | --- |
| Explicit save | Decisions, rationale, validation evidence, next steps and a Git summary in the project histories |
| Session start, resume, or compaction | Up to 4,096 characters of recent context, including the latest checkpoint or pending Git summary when available |
| Session end | A pending observation for outstanding Git changes that haven't already been captured |

For example, a session that ends with a staged source file, an unresolved conflict in a test and a new document might leave this summary.

```text
Git paths — 1 staged, 0 unstaged, 1 untracked, 1 unmerged, 0 deleted. By name — tests 1, docs 1, config 0, source 1, other 0. Verify with git status.
```

Git can count a path as both staged and unstaged. Deleted paths also count toward those totals. Conflicts count separately as unmerged. The helper estimates one category per distinct path from its name and directory. Automatic summaries omit changed filenames, file contents, diffs and transcripts.

Treat these counts as historical. An abrupt disconnect or an edit with identical metadata can escape capture. Check `git status` and review pending observations at the next `$save`.

### Status files

```text
$CODEX_HOME/status/<project>/
├── session-progress.md    # Detailed decisions and observations
├── project-status.md      # Milestones, validation, and next steps
└── ref-cache.json         # Project identity and capture metadata
```

Plans live under `$CODEX_HOME/plans/<project>/`. Checkpoints live under `$CODEX_HOME/status/<project>/`. Keep both histories and `ref-cache.json` together and private.

The helper derives the project name from the Git origin, falling back to the repository or current directory name. Separate checkouts sharing a name require reconciliation. If ownership information is missing, verify the original checkout and restore its matching cache from backup. Interrupted saves are checked for recovery on the next invocation.

## Settings Reference

`CODEX_HOME` defaults to `$HOME/.codex`. Leave it unset unless you use a custom location. Use the same location for installation, Codex sessions, and removal. Skills always live under `~/.agents/skills/`.

| Setting or file | Purpose |
| --- | --- |
| `$CODEX_HOME/AGENTS.md` | Linked on Linux and macOS, copied on Windows, or a [personal file with a managed section](#keep-personal-instructions) |
| `$CODEX_HOME/config.toml` | Default profile, filesystem and network permissions, and hook registrations generated from the [profile template](security/profile.toml) and selected components |
| [`security/git.rules`](security/git.rules) | Copied to `$CODEX_HOME/rules/codex-extensions.rules` |
| `$CODEX_HOME/python-hooks/python-projects.txt` | One trusted Git worktree root per line |

## Installation

Use the [Linux and macOS quick start](#linux-and-macos-quick-start) or the [Windows quick start](#windows-quick-start). Already cloned the repository? Run just the installer from its root. For an existing installation, follow [Updating](#updating).

Preview changes with `./install.sh --dry-run` or `.\install.ps1 -WhatIf`. Both installers check for conflicts with existing [global instructions](https://developers.openai.com/codex/guides/agents-md/) when installing instructions. If you set `CODEX_HOME`, use an absolute path to a private directory. Use the physical path because the installers refuse redirected destinations.

The security profile, automatic session hooks, and Python hooks require Linux. For Python development on this repository, see the [Developer Guide](DEVELOPER.md#setup).

### Keep personal instructions

**For skills alone**, skip the instructions installer. See [Linux workflows](#linux-workflows) or [macOS workflows](#macos-workflows). On Windows, review the files with this command, then repeat it without `-WhatIf` to install.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1 -Components Workflows -WhatIf
```

**To use both sets of instructions**, preview the [personal file helper](security/instructions.py). Codex [selects one global file](https://learn.chatgpt.com/docs/agent-configuration/agents-md). In CLI 0.180.0, `#include`, `@path` and Markdown links stayed literal. The helper copies [the global text](global/AGENTS.md) into a marked section at the top of your existing `AGENTS.md`, leaving your personal instructions last. Read both for conflicting guidance first.

Close Codex and editors that might save the file. From a trusted checkout, use Python 3.11+ and the same private `CODEX_HOME` as your client. The default is `~/.codex`. Use an existing writable UTF-8 file with no links or `AGENTS.override.md`. On Linux and macOS only you may write the file and Codex home. On Windows use a private local volume with access controls.

| Action | Linux and macOS | Windows PowerShell |
| --- | --- | --- |
| Preview initial setup | `python3 -I security/instructions.py install --dry-run` | `py -3 -I security/instructions.py install --dry-run` |
| Preview an update after pulling changes | `python3 -I security/instructions.py refresh --dry-run` | `py -3 -I security/instructions.py refresh --dry-run` |
| Preview removal of the section | `python3 -I security/instructions.py remove --dry-run` | `py -3 -I security/instructions.py remove --dry-run` |

Check the target and action, then repeat without `--dry-run` to apply. Start a new Codex session. Ordinary installs, upgrades and uninstalls leave this section alone. Run `refresh` explicitly after updating the checkout. Edit your own text below the section and leave the markers, section contents and separating blank line intact.

Before each change the helper verifies a private copy of the original bytes at `$CODEX_HOME/AGENTS.md.backup.<unique>/AGENTS.md` and prints its path. It checks the file again before replacing it. Avoid concurrent edits, which can still race the final replacement. Your text, line endings and UTF-8 byte order mark survive removal. Replacement can tighten access permissions and does not preserve custom file metadata. Keep backups private.

If verification fails, preserve the current file separately and compare it with the backup before restoring anything. Reconcile your later edits. A missing or damaged section cannot be refreshed. A PowerShell-managed whole file or a link uses its [original installer](#installation). The personal helper changes no skills, settings or hook approvals.

## Linux

### Linux workflows

Without the [security profile](#security), `--workflows` installs five skills in `~/.agents/skills/`, including `save/SKILL.md` and `save/session.py`, and leaves Codex settings unchanged. You can skip the global instructions, `plans/`, `status/` and `config.toml` during installation. An existing `config.toml` must be a regular file you own and contain valid TOML.

Close Codex. From the checkout root, use Bash, GNU coreutils and [system Python 3.11+](#prerequisites). Your Codex home must be a [private directory you own](#linux-directory-permissions) with an absolute path free of symlinks. If it's missing, create it with `(umask 077 && mkdir -p -- "${CODEX_HOME:-$HOME/.codex}")`.

Preview the files, review the list, then install.

```bash
./install.sh --dry-run --workflows
./install.sh --workflows
```

You can also select only workflows in `./install.sh --interactive`. If [security](#security) is already installed, the installer adds read access to the five skill directories for `personal-dev`.

Start a new session and check `/skills`. For plan review or implementation, name a plan Codex can read. Current permissions must allow Codex to read each review skill's adjacent `contract.md` and applicable references. If missing access or unavailable reviewers prevent required checks, [coverage is incomplete](#reading-the-result).

Check that Codex can read the save helper and write to the project's [status directory](#status-files) before relying on a checkpoint. Keep plans and checkpoints out of the repository.

### Linux extras

For the five skills alone, follow [Linux workflows](#linux-workflows).

To install all components, use a regular Bash terminal outside Codex. You need GNU coreutils, Git, `codex` on your `PATH`, and Python 3.11+ at `/usr/bin/python3`. Review the [security profile](#security) first. It becomes the default and disables sandbox network access.

Run the disposable [sandbox check](DEVELOPER.md#sandbox-check) before changing your Codex configuration and after each Codex upgrade. Continue only if it prints `Filesystem checks passed` and exits successfully.

```bash
./tests/test_sandbox.sh
```

Close Codex and run the following from the checkout root as your regular user. This prepares the Codex home, links the instructions, then lets you choose extras. If keeping [personal instructions](#keep-personal-instructions), omit the standalone `./install.sh` line. Press Enter to skip an option or `q` to cancel the selection. Previously installed components stay in place.

```bash
(
    set -e
    umask 077
    codex_home="${CODEX_HOME:-$HOME/.codex}"
    mkdir -p "$codex_home/plans" "$codex_home/status"
    if [ ! -e "$codex_home/config.toml" ]; then
        touch "$codex_home/config.toml"
    fi
    ./install.sh
    ./install.sh --interactive
)
```

For a scripted installation, replace `./install.sh --interactive` with the flags you need. For example, preview all four components together and review the output before running the second command.

```bash
./install.sh --dry-run --security --sessions --workflows --python-hooks
./install.sh --security --sessions --workflows --python-hooks
```

Restart Codex, check `/status` for `personal-dev`, and inspect each command in `/hooks` before trusting it. Compare the entries with the [hook registration table](DEVELOPER.md#hook-registration). Start a new session after recording trust.

[Enable Python hooks](#python-hooks) separately for each trusted project. Installing the hooks leaves the project list unchanged.

### Individual components

**The default install changes only the instructions.** You can combine optional flags in any order. The installer checks all selected components before writing. Sessions and Python hooks require security installed previously or in the same command. Run `./install.sh --help` for the full command list.

| Option | Adds | Requires |
| --- | --- | --- |
| [`--security`](#security) | Default permission profile, Git rules, and guard | Git, Codex CLI, system Python 3.11+ |
| [`--sessions`](#sessions-and-workflows) | Lifecycle hooks and `$save` | Security |
| [`--workflows`](#linux-workflows) | Review and implementation skills with `$save` | Private Codex home and system Python 3.11+ |
| [`--python-hooks`](#python-hooks) | Formatting and tests | Security and a trusted project |

### Security

Review the [permission profile](security/profile.toml), [Git rules](security/git.rules), and [guard](security/guard.py). The installer makes `personal-dev` the default profile and registers a `PreToolUse` hook in `config.toml`.

Use a regular Linux terminal with Git and `codex` on your `PATH`. The security helpers use the standard library and require Python 3.11 or later at `/usr/bin/python3`. The development environment is separate.

Close other sessions editing your Codex configuration. The following commands create missing directories and an empty configuration file if needed. Existing configuration is preserved.

```bash
codex_home="${CODEX_HOME:-$HOME/.codex}"
mkdir -p -m 700 "$codex_home" "$codex_home/plans" "$codex_home/status"
if [ ! -e "$codex_home/config.toml" ]; then
    (umask 077 && touch "$codex_home/config.toml")
fi
```

The optional installers check that installation directories belong to your user and disallow group or other write access. They leave existing permissions unchanged. Review shared directories and any conflicting sandbox, permission, or hook settings before proceeding.

Run the disposable sandbox check from a normal terminal, outside a Codex sandbox. It uses synthetic files and a temporary Codex home. It checks workspace writes, access to plans and status, denied reads, a symlink, and writes outside the workspace.

**Already using standalone workflows?** After the setup above, run `./tests/test_sandbox.sh` first. Once it passes, preview with `./install.sh --dry-run --security --workflows` and apply with `./install.sh --security --workflows`. Select both together so the profile includes the skill directories.

For security alone, run the check and install in sequence.

```bash
./tests/test_sandbox.sh && ./install.sh --security
```

If the check fails, investigate the reported error before relying on the profile. A failure during sandbox startup leaves the filesystem checks unverified.

After installing, start a new Codex session in a project directory. Check `/status` for the effective profile. Open `/hooks`, inspect the `PreToolUse` command, and trust it only if it runs the expected `codex-extensions-guard.py` in your Codex home. Repeat this review for each optional hook you install.

### Sessions and workflows

```bash
./install.sh --sessions
```

Restart Codex and review `SessionStart` and `SessionEnd` in `/hooks`. Both invoke the [session helper](skills/save/session.py) installed under `~/.agents/skills/save/`. Start or resume a session after trusting the commands.

For an existing installation, follow the [upgrade steps](#updating) and review both hooks again. The updated helper accepts older pending observations. Before downgrading, use `$save` to review any pending summaries with categories. If an older helper refuses them, switch back to the updated helper and complete the review there.

Both [workflows](#linux-workflows) and session hooks use the same save skill. Removing `--sessions` while workflows remain disables automatic events and keeps manual saves available. Removing `--workflows` first keeps the hooks and save skill. Removing the last component that uses it removes the managed skill files and preserves your history.

### Python hooks

```bash
./install.sh --python-hooks
```

Restart Codex and review `PostToolUse` and `Stop` in `/hooks`. Both run `python_hooks.py` under `$CODEX_HOME/python-hooks/`.

**Enable only repositories you trust.** Formatting tools and tests execute project-controlled code. Each target Python project needs its own `.venv/bin/` with `ruff`, `black`, and `pytest`. Install the project's development dependencies using its normal setup. A virtual environment in this extensions checkout supplies tools only for this checkout.

From the root of each trusted Git worktree, add its canonical path on a line of its own.

```bash
pwd -P >> "${CODEX_HOME:-$HOME/.codex}/python-hooks/python-projects.txt"
```

Nested Git repositories need their own entry and session root. The Python hooks skip Git directory and worktree overrides. Both Python and session hooks reject Git roots containing carriage returns or newlines.

Remove a repository's line to disable its hooks. Run checks explicitly when you need verified results.

### Updating

**Close Codex, update the checkout, then upgrade the installed copies in place.** Use the same user account and Codex home. The installer leaves unselected components alone. On [Windows](#update-or-uninstall-on-windows) use `-Upgrade`. On [macOS](#macos-workflows) refresh any manually copied skills.

Linked instructions on Linux and macOS apply to new sessions immediately. For a [personal file](#keep-personal-instructions), run the separate `refresh` command. If you installed Linux extras, preview the upgrade, review the proposed changes, then apply it.

```bash
./install.sh --upgrade --dry-run
./install.sh --upgrade
```

An upgrade refreshes installed extras, including standalone workflows. All Codex homes for your account share `~/.agents/skills/`. Use the original `CODEX_HOME` for updates and removal because it holds the installation record. If that home has no managed extras, `--upgrade` reports this and leaves shared skills alone.

To refresh or install just the workflow bundle, run `./install.sh --workflows`. It adds `$save` to older installations. If managed session hooks already use the helper, a workflow-only refresh verifies that copy and leaves it in place. Use `--upgrade` to update both together. Restart Codex and review `/hooks` when commands or hook code change. The installer clears affected managed approvals before replacing executable code.

If you maintain your own `SessionStart` or `SessionEnd` hook, check which script it runs. The Linux installer stops before changing the save helper when a personal command in the active Codex home's `config.toml` or `hooks.json` directly references it. Review the hook and its approval before retrying. Check wrappers and other Codex homes yourself because they can also use the shared file.

If you moved the checkout and left a broken instructions link, run these commands from the **new** checkout. Substitute the exact absolute path of the previous checkout. A live link or mismatched target stops the repair. The original link is saved in a unique `AGENTS.md.backup.*` directory in your Codex home.

```bash
./install.sh --dry-run --repair-link "/absolute/path/to/old/checkout"
./install.sh --repair-link "/absolute/path/to/old/checkout"
```

### Backups and recovery

The installers compare managed files with records from the last installation. They also recognize complete, unchanged copies from the two earlier workflow layouts. A local edit, missing file, or unrecognized managed configuration stops the operation. Save your edits separately, restore the affected files from a matching backup or their original installation, and preview again.

Before replacing or removing managed files, the installer prints the backup location. Keep backups private. The Linux backup can contain your full `config.toml`.

- **Linux** stores backups under `$CODEX_HOME/codex-extensions/backups/`. The `codex/` subtree mirrors the Codex home and `skills/` mirrors `~/.agents/skills/`. Each backup includes a `.gitignore` to help prevent accidental staging.
- **Windows** stores backups under `codex_extensions\backups\` in the Codex home for instructions and in `%USERPROFILE%\.agents` for workflows. The folders share a run ID.

**Unverified Linux workflows without a backup.** The installer refuses to adopt, overwrite or remove unverified skills. Check the original `CODEX_HOME` and verify who owns the files and which installation manages them. Leave installation records intact. If the copies are orphaned, move those skill directories with all edits to a private location where Codex won't discover them. Preview a [fresh install](#linux-workflows) and retry after checking the file list.

If a write fails, the installer tries to roll back completed changes. After an interruption, keep Codex closed. Compare the listed changes with the matching backup, preserve newer edits and review any newly created files. Restore files and installation records together, then restore the configuration last. Preview again before restarting Codex. Backups remain after removal.

### Uninstalling

Close Codex. To remove just the workflows, use the original `CODEX_HOME`. Removal affects every Codex home sharing those skills. You can repeat the command safely. Before downgrading to a version without bundled save, remove workflows with the current installer and [review pending summaries](#sessions-and-workflows).

```bash
./uninstall.sh --dry-run --workflows
./uninstall.sh --workflows
```

To switch from the security profile to [standalone workflows](#linux-workflows), remove security and all its installed dependents together, then reinstall just the workflows. For a full removal, also remove the instructions link with the final command.

```bash
./uninstall.sh --dry-run --python-hooks --workflows --sessions --security
./uninstall.sh --python-hooks --workflows --sessions --security
./uninstall.sh
```

Restart Codex. Removal preserves unrelated configuration, project history, and the Python project list. The final command removes only the instructions link pointing to this checkout.

## macOS workflows

The [quick start](#linux-and-macos-quick-start) links the global instructions for the CLI and desktop app when both use the same home. Run `./uninstall.sh` from this checkout to remove the link.

To add optional [skills](https://developers.openai.com/codex/skills/), use Finder's **Go → Go to Folder** to open your home folder. Create `~/.agents/skills/` if needed.

1. Copy the desired directories from [skills/](skills/) into `~/.agents/skills/`. For `implement-batch` include all three reviews. For either `critical-review` or `implement-batch` also copy the entire `save` directory, including `SKILL.md` and `session.py`. Preserve existing skills. Keep `languages.md` beside `code-review/SKILL.md` and both `web.md` and `infrastructure.md` beside `security-audit/SKILL.md`.
2. For each review skill, copy [review-output-contract.md](skills/review-output-contract.md) beside its `SKILL.md` and name the copy `contract.md`.
3. Restart Codex. Refresh these copies after updating the checkout. To uninstall, remove only the files you copied.

## Windows

The [PowerShell installer](install.ps1) copies instructions to `%USERPROFILE%\.codex\AGENTS.md` and workflows to `%USERPROFILE%\.agents\skills`. It respects an absolute `CODEX_HOME` for instructions. Skills are shared across Codex homes for the same Windows user. The command's [execution policy](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_powershell_exe?view=powershell-5.1) applies only to that PowerShell process. It leaves your system policy and Codex configuration unchanged.

### Update or uninstall on Windows

Close Codex, update the checkout and preview the changes in PowerShell. Review the output before applying the upgrade. Any component you haven't installed is skipped. Upgrading workflows adds the save skill to older bundles. If you already have your own save files, preserve them outside skill discovery and reconcile them first. Before downgrading to a version without bundled save, uninstall workflows with the current installer.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1 -Upgrade -WhatIf
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1 -Upgrade
```

To uninstall, close Codex and preview the files [uninstall.ps1](uninstall.ps1) will remove. Run it again without `-WhatIf` to apply the changes. Both `.\uninstall.ps1` and `.\install.ps1 -Uninstall` check instructions and workflows by default. Removing shared workflows affects all Codex homes for the account.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\uninstall.ps1 -WhatIf
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\uninstall.ps1
```

Append `-Components Instructions` or `-Components Workflows` to limit installation, upgrade or removal to one group. For example, `.\uninstall.ps1 -Components Workflows -WhatIf` previews removal of just the workflows.

See [Backups and recovery](#backups-and-recovery) for conflicts. Restart Codex and open a new chat after changes.

### Windows CLI in WSL2

If you run the CLI inside [WSL2](https://learn.microsoft.com/en-us/windows/wsl/install), follow the [Linux quick start](#linux-and-macos-quick-start) in your distribution's home directory. The [Windows app and WSL CLI use separate homes by default](https://developers.openai.com/codex/app/windows/). Use the Windows installer for the native app.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Installer refuses to replace `AGENTS.md` or finds an override | Review the active file and any override. See [Keep personal instructions](#keep-personal-instructions) for a removable section or skills alone. |
| `$save` is missing or incomplete | [Upgrade](#updating) the workflow bundle or refresh both [manual files](#macos-workflows). Restart Codex, then check `/skills`, [prerequisites](#prerequisites) and status directory access. |
| `Existing sandbox, permissions or hooks configuration` | The security installer stops on conflicting settings. Review the top-level sandbox, permissions, and hooks entries in `config.toml` and check for `hooks.json`. Preserve existing rules while reconciling them. |
| `Unsafe directory` | Follow the [Linux permission checks](#linux-directory-permissions) below. |
| `Unverified workflow files` or unexpected `No managed extras` | Check the original `CODEX_HOME` and follow [Backups and recovery](#backups-and-recovery) before retrying. |
| `Review manually` after editing an installed file | Preserve your changes and see [Backups and recovery](#backups-and-recovery). |
| Sandbox test warns about PATH aliases or fails to start | Run it from a regular Linux terminal with `codex` on `PATH`. A disposable home can trigger an alias warning. Require exit code zero and `Filesystem checks passed` before proceeding. |
| Wrong profile, missing skills, or inactive hooks | Confirm the installer and client use the same account and Codex home. Restart, check `/status`, and review `/hooks`. Start a fresh session after trusting the expected commands. Windows desktop and the WSL CLI have [different defaults](#windows-cli-in-wsl2). |
| Python checks do nothing | Verify the exact worktree root in [the project list](#python-hooks) and the tools in that project's `.venv/bin/`. Formatting requires a successful `apply_patch`. The Stop hook needs a dirty project with a manifest and test directory. |

For focused test commands and a walkthrough of the installed components, see the [Developer Guide](DEVELOPER.md#testing).

### Linux directory permissions

The Linux extras installer stops if someone else could replace files or directories that Codex uses. It leaves existing permissions unchanged. For example, a workflow upgrade can report group write access on both `~/.agents` and `~/.agents/skills`.

1. Start with the parent directory. Verify that you own it, that its path has no symlinks, and that you trust its contents. If another user or tool needs write access, review the sharing arrangement before proceeding.
2. If the write access is unintended, run only that directory's suggested Bash command. Stop on error. The installer suggests `g-w` to remove group write access, `o-w` for other users, or `go-w` for both. It never runs these commands for you.
3. Repeat the original command with `--dry-run`. A child directory may have changed while its parent was writable. Before acting on the new preview, check again that the child is a directory you own, that its path has no symlinks, and that you trust its contents.
4. Repeat for any remaining directories. Once the preview succeeds, review the proposed changes and retry without `--dry-run`.

If the installer reports a symlink, a different owner, or a path that isn't a directory, verify the installation location and resolve that conflict first. Changing permissions alone won't fix it.

## License

[MIT](LICENSE)
