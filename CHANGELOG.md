# Changelog

Notable changes on `main`, newest first. See [Compatibility](README.md#compatibility) for the platforms and clients tested.

## 2027-01-01

**Upgrading an existing installation.** Close Codex and update the checkout. Then preview and apply the in-place upgrade for [Linux extras](README.md#updating) or [Windows](README.md#update-or-uninstall-on-windows). On Linux and macOS, new sessions pick up linked instructions automatically. Refresh [manually copied macOS skills](README.md#macos-workflows) separately.

- **Linux workflows.** `./install.sh --workflows` can now [install the four skills](README.md#linux-workflows) without enabling security or changing Codex settings. To add security later, [select both together](README.md#security). Before downgrading, [remove standalone workflows](README.md#uninstalling) with the current installer.
- **Linux sessions.** After upgrading, restart Codex and review `SessionStart` and `SessionEnd` again in `/hooks`. Git summaries now show conflict and deletion counts plus estimated totals for tests, documentation, and other categories. Before downgrading, [review pending summaries](README.md#sessions-and-workflows) with `$save`.
- **Linux and Windows installers.** Both installers now [back up managed files](README.md#backups-and-recovery) before replacing or removing them. Windows also has a dedicated [uninstall.ps1](uninstall.ps1) command alongside `install.ps1 -Uninstall`.
- **Linux permissions.** The installer now explains [unsafe directory permissions](README.md#linux-directory-permissions) and suggests targeted commands for removing unwanted write access. You decide whether to apply them.
- **Reviews.** [Plan, code, and security reviews](README.md#reading-the-result) now report whether all required checks were completed. If evidence is missing, the report identifies the next check.
- **Security audits.** Ask for a [framework assessment](README.md#requesting-a-framework-assessment) to see which requirements apply, what local evidence supports them and what remains unverified.
- **Continuous integration.** Codex now [assesses CI coverage](README.md#continuous-integration) at project setup and when requirements change. Adding CI or changing how a pipeline runs or what it can access triggers security review.
- **Contributors.** You can now [scan staged changes for secrets](DEVELOPER.md#optional-pre-commit-secret-scan) with an opt-in Git hook that runs Gitleaks locally.

## 2026-12-31

- **Linux and macOS.** The [Bash installer](README.md#linux-and-macos-quick-start) links shared instructions into your Codex home. Optional [Linux extras](README.md#linux-extras) add a security profile, session checkpoints, review and implementation skills, and Python formatting and test hooks.
- **Windows.** The [PowerShell installer](README.md#windows-quick-start) installs shared instructions and four workflow skills without Python or WSL. It also supports removal with `-Uninstall`.
