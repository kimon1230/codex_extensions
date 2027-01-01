#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$installer = Join-Path (Split-Path -Parent $PSScriptRoot) 'install.ps1'
$originalProfile = $env:USERPROFILE
$originalCodex = $env:CODEX_HOME
$root = Join-Path ([IO.Path]::GetTempPath()) ("codex test " + [guid]::NewGuid())

function Assert-InstallConflict([string] $Filename, [switch] $Uninstall) {
    try {
        & $installer -Uninstall:$Uninstall
    } catch {
        if (-not $_.Exception.Message.Contains($Filename)) { throw }
        return
    }
    throw "Expected a conflict for $Filename"
}

try {
    $env:USERPROFILE = Join-Path $root 'user'
    $env:CODEX_HOME = $null
    $target = Join-Path $env:USERPROFILE '.codex/AGENTS.md'
    $skills = Join-Path $env:USERPROFILE '.agents/skills'
    & $installer
    & $installer
    $original = [IO.File]::ReadAllText($target)
    if (-not $original.StartsWith('# Global development instructions')) { throw 'Wrong instructions' }
    foreach ($name in 'critical-review', 'code-review', 'security-audit', 'implement-batch') {
        $skill = [IO.File]::ReadAllText((Join-Path $skills "$name/SKILL.md"))
        if (-not $skill.Contains("name: $name")) { throw "Wrong skill: $name" }
        if ($name -ne 'implement-batch') {
            $contract = [IO.File]::ReadAllText((Join-Path $skills "$name/contract.md"))
            if (-not $contract.StartsWith('# Shared review contract')) { throw "Wrong contract: $name" }
        }
    }
    if (Test-Path -LiteralPath (Join-Path $skills 'save')) { throw 'Unexpected save skill' }
    [IO.File]::AppendAllText($target, 'personal')
    Assert-InstallConflict 'AGENTS.md'
    Assert-InstallConflict 'AGENTS.md' -Uninstall
    if ([IO.File]::ReadAllText($target) -cne ($original + 'personal')) { throw 'Lost user edits' }
    [IO.File]::WriteAllText($target, $original)
    & $installer -Uninstall
    & $installer -Uninstall
    if (Test-Path -LiteralPath $target) { throw 'Instructions remain' }
    if (Get-ChildItem -LiteralPath $skills -Recurse -File) { throw 'Skills remain' }

    $env:CODEX_HOME = 'relative'
    Assert-InstallConflict 'absolute'
    $nativeHome = Join-Path $root 'custom home'
    $env:CODEX_HOME = $nativeHome
    [void][IO.Directory]::CreateDirectory($env:CODEX_HOME)
    $override = Join-Path $env:CODEX_HOME 'AGENTS.override.md'
    [IO.File]::WriteAllText($override, 'override')
    Assert-InstallConflict 'AGENTS.override.md'
    [IO.File]::Delete($override)
    $conflict = Join-Path $skills 'implement-batch/SKILL.md'
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($conflict))
    [IO.File]::WriteAllText($conflict, 'mine')
    Assert-InstallConflict 'SKILL.md'
    $custom = Join-Path $env:CODEX_HOME 'AGENTS.md'
    if (Test-Path -LiteralPath $custom) { throw 'Partial installation' }
    if ([IO.File]::ReadAllText($conflict) -cne 'mine') { throw 'Existing skill overwritten' }
    [IO.File]::Delete($conflict)
    $env:CODEX_HOME = $nativeHome.Replace('\', '/')
    & $installer
    if ([IO.File]::ReadAllText($custom) -cne $original) { throw 'Wrong custom home' }
    $env:CODEX_HOME = $nativeHome
    & $installer -Uninstall
    if (Test-Path -LiteralPath $custom) { throw 'Custom instructions remain' }
    Write-Output 'PowerShell installer tests passed'
} finally {
    $env:USERPROFILE = $originalProfile
    $env:CODEX_HOME = $originalCodex
    if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
}
