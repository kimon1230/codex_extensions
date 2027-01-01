# Changelog

Notable changes on `main`, newest first. See [Compatibility](README.md#compatibility) for the platforms and clients tested.

## 2027-01-01

**Upgrading an existing installation.** Close Codex and update the checkout. Then preview and apply the in-place upgrade for [Linux extras](README.md#updating) or [Windows](README.md#update-or-uninstall-on-windows). On Linux and macOS, new sessions pick up linked instructions automatically. Refresh [manually copied macOS skills](README.md#macos-workflows) separately.

- **Linux sessions.** After upgrading, restart Codex and review `SessionStart` and `SessionEnd` again in `/hooks`. Git summaries now show conflict and deletion counts plus estimated totals for tests, documentation, and other categories. Before downgrading, [review pending summaries](README.md#sessions-and-workflows) with `$save`.
- **Linux and Windows installers.** Both installers now [back up managed files](README.md#backups-and-recovery) before replacing or removing them. Windows also has a dedicated [uninstall.ps1](uninstall.ps1) command alongside `install.ps1 -Uninstall`.
- **Reviews.** [Plan, code, and security reviews](README.md#reading-the-result) now report whether all required checks were completed. If evidence is missing, the report identifies the next check.
- **Contributors.** You can now [scan staged changes for secrets](DEVELOPER.md#optional-pre-commit-secret-scan) with an opt-in Git hook that runs Gitleaks locally.

## 2026-12-31

- **Linux and macOS.** The [Bash installer](README.md#linux-and-macos-quick-start) links shared instructions into your Codex home. Optional [Linux extras](README.md#linux-extras) add a security profile, session checkpoints, review and implementation skills, and Python formatting and test hooks.
- **Windows.** The [PowerShell installer](README.md#windows-quick-start) installs shared instructions and four workflow skills without Python or WSL. It also supports removal with `-Uninstall`.
