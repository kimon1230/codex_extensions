# Codex Extensions

[![Tests](https://img.shields.io/badge/Tests-pytest-0A9EDC?logo=pytest&logoColor=white)](DEVELOPER.md#testing)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](DEVELOPER.md#setup)
[![Ruff](https://img.shields.io/badge/Lint-Ruff-261230?logo=ruff)](DEVELOPER.md#testing)
[![Black](https://img.shields.io/badge/Code%20style-Black-000000)](DEVELOPER.md#testing)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

Custom hooks, skills, rules, and a permission profile for Codex.

[Linux quick start](#linux-quick-start) · [Compatibility](#compatibility) · [Installation](#installation) · [Troubleshooting](#troubleshooting) · [Developer Guide](DEVELOPER.md)

## Linux quick start

For **global instructions only**, follow [CLI installation](#cli-installation). For **all components** on a fresh Linux CLI setup, use a regular Bash terminal outside Codex. You need Git, GNU coreutils, `codex` on your `PATH`, and Python 3.11+ at `/usr/bin/python3`. Review the [instructions](global/AGENTS.md) and [security profile](#security) first. The profile becomes the default and disables sandbox network access.

Clone the repository or open your existing checkout. Run each block only after the previous one succeeds.

```bash
git clone https://github.com/kimon1230/codex_extensions.git && cd codex_extensions
```

Run the disposable sandbox check before changing your Codex configuration. Continue only if it prints `Filesystem checks passed` and exits successfully.

```bash
./tests/test_sandbox.sh
```

Close any sessions editing your configuration. Install from the checkout root as your regular user. If a step fails, earlier components stay installed. Check [Troubleshooting](#troubleshooting) before retrying.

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
    ./install.sh --security
    ./install.sh --sessions
    ./install.sh --workflows
    ./install.sh --python-hooks
)
```

Restart Codex, check `/status` for `personal-dev`, and inspect each command in `/hooks` before trusting it. Compare the entries with the [hook registration table](DEVELOPER.md#hook-registration). Start a new session after recording trust.

[Enable Python hooks](#python-hooks) separately for each trusted project. Installing the hooks leaves the project list unchanged.

## Compatibility

| Environment | Installation path | Verification |
| --- | --- | --- |
| Linux x86-64 CLI | [Automated](#linux) | Standard tests and installer checked with Codex CLI 0.180.0 and Python 3.13.5 |
| Windows WSL2 CLI | [Linux installer inside WSL2](#windows-cli-in-wsl2) | Untested in WSL2. Run the sandbox check in the distribution |
| Native Windows | [CLI](#native-windows-cli) and [desktop app](#windows-desktop-app) | Manual instructions and Markdown skills, untested on Windows |
| macOS | [CLI and desktop app](#macos) | Manual instructions and Markdown skills, untested on macOS |
| Linux desktop | CLI installer only | Desktop integration unverified |

The Linux helpers require `/usr/bin/python3` 3.11 or later. After a Codex upgrade, rerun the [sandbox check](DEVELOPER.md#sandbox-check) before relying on the profile.

## Structure

```text
├── global/AGENTS.md             # Global coding and workflow instructions
├── install.sh                   # Install one component at a time
├── uninstall.sh                 # Remove a matching installation
├── security/
│   ├── profile.toml             # personal-dev filesystem and network policy
│   ├── git.rules                # Forbidden Git command prefixes
│   ├── guard.py                 # PreToolUse shell and patch checks
│   ├── python_hooks.py          # PostToolUse formatting and Stop tests
│   ├── manage.py                # Security installation and config updates
│   ├── sessions.py              # Session hook and skill installation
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

Invoke a skill by name in Codex. Install `--sessions` for `$save` and `--workflows` for the four review and implementation skills.

| Skill | Purpose | Example prompt |
| --- | --- | --- |
| [`$save`](skills/save/SKILL.md) | Record decisions, evidence, and next steps | `$save Record the parser decision and remaining rollout check.` |
| [`$critical-review`](skills/critical-review/SKILL.md) | Check a plan before implementation | `$critical-review Check the import plan for missing acceptance tests.` |
| [`$implement-batch`](skills/implement-batch/SKILL.md) | Coordinate one approved batch and validate the combined changes | `$implement-batch Implement batch 1 of the import plan.` |
| [`$security-audit`](skills/security-audit/SKILL.md) | Assess security risks and verify proposed fixes | `$security-audit Review how the importer handles untrusted files.` |
| [`$code-review`](skills/code-review/SKILL.md) | Check correctness, design, performance, and tests | `$code-review Review the current changes, including untracked files.` |

The three review skills share a [review contract](skills/review-output-contract.md). Reviewers assess realistic failure scenarios, impact, and repair costs. Optional hardening stays separate from numbered findings. Reviewers ask for approval before remediation and focus follow-ups on the fixes and potential regressions.

## Rules

[Global instructions](global/AGENTS.md) cover planning, validation, handoffs, and Git publication. Language conventions apply to the files being edited.

- **Python** uses the project virtual environment. Add imports and their first uses together so Ruff keeps them.
- **JavaScript and TypeScript** follow the project's package manager and lockfile, use ES modules where appropriate, and prefer strict TypeScript.
- **Shell** scripts quote expansions, use `"$HOME"`, check tool availability, and check pipeline failures.

The optional `personal-dev` profile adds enforcement. Start Codex at the project root to keep the workspace boundary narrow.

- The profile disables sandbox network access, allows workspace writes, restricts Git and agent metadata, and grants write access to **all** projects under the plans and status directories.
- Standalone installations get read access to the CLI and app-server daemon release directories. Other toolchains and caches may need additional permissions.
- Sensitive-file patterns cover selected names. Linux resolves deny globs at sandbox startup. Newly created files and alternate names can escape those checks. Keep secrets and publishing credentials outside workspaces.
- The Git rules forbid direct `git commit` and `git push` prefixes. The guard examines shell commands and patch paths. It can flag harmless text or miss aliases, scripts, and runtime expansions. Connected apps are outside its scope. Restrictions on merges, tags, and releases rely on the global instructions.

## Status Line

In the Codex CLI, run [`/statusline`](https://learn.chatgpt.com/docs/developer-commands) to choose and reorder footer fields such as model, remaining context, rate limits, and Git branch. Codex saves your selection in `config.toml`. No extension installation is required.

## Context Persistence

| Event | What gets recorded or restored |
| --- | --- |
| Explicit save | Decisions, rationale, validation evidence, and next steps in two project histories |
| Session start, resume, or compaction | Up to 4,096 characters of recent context for Codex to reconcile with the working tree |
| Session end | Counts of staged, unstaged, and untracked paths in a dirty Git worktree. No file contents, diffs, or transcripts |

Automatic summaries can miss changes with identical metadata or an abrupt disconnect. Review pending observations at the next explicit save.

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
| `$CODEX_HOME/AGENTS.md` | Link to this checkout's global instructions |
| `$CODEX_HOME/config.toml` | Default profile, filesystem and network permissions, and hook registrations generated from the [profile template](security/profile.toml) and selected components |
| [`security/git.rules`](security/git.rules) | Copied to `$CODEX_HOME/rules/codex-extensions.rules` |
| `$CODEX_HOME/python-hooks/python-projects.txt` | One trusted Git worktree root per line |

## Installation

Choose the environment where you run Codex. The automated installer targets the Linux CLI. The manual paths below install the global instructions and optional Markdown workflows. They leave the permission profile, Git enforcement, session persistence, and Python hooks uninstalled.

Global instructions and Markdown workflows need no Python environment. For work on this repository, see the [Linux, WSL2, and macOS setup](DEVELOPER.md#setup) or [Windows PowerShell setup](DEVELOPER.md#windows-powershell).

See [Compatibility](#compatibility) for platform-specific installation links and tested versions.

The automated path uses GNU `ln -sT`, absolute Linux executable paths, and Unix file locks. Only the Linux CLI path has been tested for this repository. The other paths use Codex's [global instructions](https://developers.openai.com/codex/guides/agents-md/) and [skill discovery](https://developers.openai.com/codex/skills/).

## Linux

### CLI installation

Install Git and the [Codex CLI](https://developers.openai.com/codex/cli/). Use Bash and GNU coreutils on Linux. Review [the global instructions](global/AGENTS.md) before installing them. Run these commands as your regular user. If you already have a checkout, run just `./install.sh` from its root.

```bash
git clone https://github.com/kimon1230/codex_extensions.git
cd codex_extensions
./install.sh
```

Start a fresh Codex session in a project directory. Keep the checkout in place. The installer refuses to replace an existing instructions file or proceed when `AGENTS.override.md` could shadow it.

**The default install changes only the instructions.** Run optional installers from the checkout root, one flag at a time.

| Option | Adds | Requires |
| --- | --- | --- |
| [`--security`](#security) | Default permission profile, Git rules, and guard | Git, Codex CLI, system Python 3.11+ |
| [`--sessions`](#sessions-and-workflows) | Lifecycle hooks and `$save` | Security |
| [`--workflows`](#sessions-and-workflows) | Review and implementation skills | Security, plus sessions for checkpoints |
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

```bash
./install.sh --workflows
```

Restart Codex and try a [skill](#skills) with a specific scope.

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

### Upgrading

The global instructions are linked. Optional components are **installed copies**. Skills live under `~/.agents/skills/` even with a custom `CODEX_HOME`. Each review skill gets a copy of the shared contract.

Re-running an installer checks for an exact match. If it reports a conflict, compare the installed files and managed configuration with the version used to install them. Avoid overwriting local changes.

### Updating

Changes to the linked instructions apply to future sessions. Before updating the checkout, [uninstall](#uninstalling) affected copies using the matching source version. Then update the checkout, reinstall components in dependency order, restart Codex, and review hook trust.

### Uninstalling

For a full removal, run the applicable commands in this order. Remove dependent components before security.

```bash
./uninstall.sh --python-hooks
./uninstall.sh --workflows
./uninstall.sh --sessions
./uninstall.sh --security
./uninstall.sh
```

Restart Codex. Removal preserves unrelated configuration, project history, and the Python project list. The final command removes only the instructions link pointing to this checkout.

## macOS

### CLI and desktop app

Install the [Codex CLI](https://developers.openai.com/codex/cli/) or [desktop app](https://developers.openai.com/codex/app/). Use Terminal to clone the repository and review [global/AGENTS.md](global/AGENTS.md). Skip the clone if you already have the checkout.

```bash
git clone https://github.com/kimon1230/codex_extensions.git
cd codex_extensions
```

From the checkout root, copy the instructions into the Codex home used by your client. The desktop app may have a different environment from your terminal. Use the default `~/.codex` for clients using the default home.

```bash
codex_home="${CODEX_HOME:-$HOME/.codex}"
target="$codex_home/AGENTS.md"
override="$codex_home/AGENTS.override.md"
if [ -e "$target" ] || [ -L "$target" ] || [ -e "$override" ] || [ -L "$override" ]; then
    printf '%s\n' 'Existing instructions found. Review and merge manually.'
else
    mkdir -p "$codex_home" && cp -n global/AGENTS.md "$target"
fi
```

For the CLI, start a new session in your project. For the desktop app, reopen the app, select a local project, and start a new chat. If both clients use the same home, one copy is enough. Continue with [manual workflows and verification](#manual-workflows-and-verification).

## Windows

### Windows CLI in WSL2

1. Follow [Microsoft's WSL installation guide](https://learn.microsoft.com/en-us/windows/wsl/install). On a new installation, run `wsl --install` in administrator PowerShell and restart if prompted. Confirm the distribution uses version 2 with `wsl --list --verbose`.
2. Open the Linux distribution. Install Git and the [Codex CLI](https://developers.openai.com/codex/cli/) inside it. For optional components, check `/usr/bin/python3 --version` for Python 3.11 or later.
3. Clone into the Linux filesystem and install the global instructions from the WSL shell.

```bash
git clone https://github.com/kimon1230/codex_extensions.git "$HOME/codex_extensions"
cd "$HOME/codex_extensions" && ./install.sh
```

4. Run `codex` from the WSL shell. Keep the Linux Codex home separate from the Windows home. For optional components, follow [Security](#security) in WSL and verify the disposable sandbox check passes before proceeding. Use the [Linux update](#updating) and [removal](#uninstalling) steps inside the same distribution.

### Native Windows CLI

Install [Git for Windows](https://git-scm.com/downloads/win) and the [Codex CLI](https://developers.openai.com/codex/cli/). Follow the [PowerShell installation](#powershell-installation) below. Start a new `codex` session from your project directory.

### Windows desktop app

1. Install the [Windows desktop app](https://developers.openai.com/codex/app/windows/). The native agent runs in PowerShell. The Windows app and native CLI share `%USERPROFILE%\.codex` by default. If you already installed the instructions there, skip the copy.
2. For the default native agent, follow the [PowerShell installation](#powershell-installation). Restart the app, open a local project, and create a new chat.
3. If you prefer a WSL2 agent, open **Settings**, change **Agent environment** to **WSL**, and restart the app. The integrated terminal setting is independent. Opening a WSL folder alone leaves the agent setting unchanged.

The [Windows app and WSL CLI use separate homes by default](https://developers.openai.com/codex/app/windows/). Installing inside WSL alone does not configure the Windows app. Keep the app's instructions in the Windows home. Avoid copying Linux hook registrations into Windows because the commands reference Linux paths. Verify each client separately.

### PowerShell installation

Run PowerShell as your regular Windows user. Install [Git for Windows](https://git-scm.com/downloads/win) to clone the repository or open an existing checkout. Review [global/AGENTS.md](global/AGENTS.md) before copying it.

```powershell
git clone https://github.com/kimon1230/codex_extensions.git
Set-Location .\codex_extensions
```

If you plan to edit or check the Python code, follow the [PowerShell virtual environment steps](DEVELOPER.md#windows-powershell) from this directory. Skip that step for the CLI or desktop instructions alone.

Use the default Windows home below for the desktop app. For a native CLI with a custom home, set `$codexHome = $env:CODEX_HOME` instead of the first line.

```powershell
$codexHome = Join-Path $HOME '.codex'
[System.IO.Directory]::CreateDirectory($codexHome) | Out-Null
$target = Join-Path $codexHome 'AGENTS.md'
$override = Join-Path $codexHome 'AGENTS.override.md'
if ((Test-Path -LiteralPath $target) -or (Test-Path -LiteralPath $override)) {
    Write-Warning 'Existing instructions found. Review and merge manually.'
} else {
    $source = (Resolve-Path -LiteralPath '.\global\AGENTS.md').Path
    [System.IO.File]::Copy($source, $target, $false)
}
```

## Manual workflows and verification

These steps apply to macOS and native Windows. If you already have global instructions, merge the sections you want into your active file. A nonempty `AGENTS.override.md` takes precedence over `AGENTS.md`. Review the planning and checkpoint instructions for your environment because the manual installation omits the Linux `$save` helper.

### Optional workflow skills

Using Finder or File Explorer, create the following directories under your user home. On macOS use **Go → Go to Folder** and enter `~/.agents/skills`. On Windows use `%USERPROFILE%\.agents\skills`. If a skill directory already exists, compare its contents before making changes.

1. Copy the desired directories from [skills/](skills/) into the user skills directory. Choose `critical-review`, `code-review`, `security-audit`, or `implement-batch`. Each directory must contain its own `SKILL.md`.
2. For each of the three review skills you copied, place a copy of [review-output-contract.md](skills/review-output-contract.md) beside its `SKILL.md` and rename the copy to `contract.md`.
3. Restart the client. If a workflow calls for `$save`, ask for an unsaved handoff in chat. Keep the Linux session helper out of native Windows installations.

### Verify, update, and remove

Start a fresh chat in each client. Ask **“Which global instructions did you load, and who is responsible for commits and pushes?”** Expect the instructions to leave both to you. If you installed workflows, confirm the skill appears in the skill picker and try a scoped review.

Manual copies stay unchanged when you update the checkout. Compare and refresh the instructions, selected skills, and matching contracts together. To uninstall, remove only the files you copied or the sections you merged. Preserve existing instructions and unrelated skills. Restart the client and repeat the verification.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Installer refuses to replace `AGENTS.md` or finds an override | Review both files in the active Codex home. Merge the instructions you want into the active file. Keep a backup of your own changes. |
| `Existing sandbox, permissions or hooks configuration` | The security installer stops on conflicting settings. Review the top-level sandbox, permissions, and hooks entries in `config.toml` and check for `hooks.json`. Preserve existing rules while reconciling them. |
| `Unsafe directory` or `Review manually` | Check the reported path for ownership, group or other write access, and symlinks. For a changed installation, compare managed files with the original checkout before following the [update procedure](#updating). |
| Sandbox test warns about PATH aliases or fails to start | Run it from a regular Linux terminal with `codex` on `PATH`. A disposable home can trigger an alias warning. Require exit code zero and `Filesystem checks passed` before proceeding. |
| Wrong profile, missing skills, or inactive hooks | Confirm the installer and client use the same account and Codex home. Restart, check `/status`, and review `/hooks`. Start a fresh session after trusting the expected commands. Windows desktop and the WSL CLI have [different defaults](#windows-desktop-app). |
| Python checks do nothing | Verify the exact worktree root in [the project list](#python-hooks) and the tools in that project's `.venv/bin/`. Formatting requires a successful `apply_patch`. The Stop hook needs a dirty project with a manifest and test directory. |

For focused test commands and a walkthrough of the installed components, see the [Developer Guide](DEVELOPER.md#testing).

## License

[MIT](LICENSE)
