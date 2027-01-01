#requires -Version 5.1
<#
.SYNOPSIS
Install the Codex global instructions and four Markdown workflows for this user.
.PARAMETER Uninstall
Remove only unchanged copies installed from this checkout version.
#>
[CmdletBinding()]
param([switch] $Uninstall)

$ErrorActionPreference = 'Stop'
$profileRoot = $env:USERPROFILE
if (-not $profileRoot) { throw 'Run this installer from Windows PowerShell.' }
$codexHome = $env:CODEX_HOME
if (-not $codexHome) { $codexHome = Join-Path $profileRoot '.codex' }
# Match the separators GetFullPath uses before comparing absolute paths.
$codexHome = $codexHome.Replace([IO.Path]::AltDirectorySeparatorChar, [IO.Path]::DirectorySeparatorChar)
$skills = Join-Path $profileRoot '.agents/skills'

function Assert-CodexDestination([string] $Path, [switch] $File) {
    if (Test-Path -LiteralPath $Path) {
        $item = Get-Item -LiteralPath $Path -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Refusing redirected path: $Path"
        }
        if ($item.PSIsContainer -eq $File.IsPresent) {
            throw "Unexpected file or directory at $Path. Check the destination and try again."
        }
    }
}

# Only write to absolute filesystem paths. PowerShell and .NET can have
# different working directories when the script is invoked from another drive.
foreach ($root in @($profileRoot, $codexHome)) {
    if (-not [IO.Path]::IsPathRooted($root) -or [IO.Path]::GetFullPath($root) -ne $root) {
        throw "Use an absolute profile or CODEX_HOME path: $root"
    }
}
Assert-CodexDestination $codexHome
Assert-CodexDestination (Join-Path $profileRoot '.agents')
Assert-CodexDestination $skills
if (-not $Uninstall -and (Test-Path -LiteralPath (Join-Path $codexHome 'AGENTS.override.md'))) {
    throw "Review $codexHome/AGENTS.override.md first. It can shadow global instructions."
}

$files = [ordered]@{}
$files[(Join-Path $codexHome 'AGENTS.md')] = 'global/AGENTS.md'
$workflows = [ordered]@{
    'critical-review' = @('SKILL.md')
    'code-review' = @('SKILL.md', 'languages.md')
    'security-audit' = @('SKILL.md', 'web.md', 'infrastructure.md')
    'implement-batch' = @('SKILL.md')
}
foreach ($name in $workflows.Keys) {
    $folder = Join-Path $skills $name
    Assert-CodexDestination $folder
    foreach ($file in $workflows[$name]) {
        $files[(Join-Path $folder $file)] = "skills/$name/$file"
    }
    if ($name -ne 'implement-batch') {
        $files[(Join-Path $folder 'contract.md')] = 'skills/review-output-contract.md'
    }
}

# Check every destination before changing anything. The comment distinguishes
# installed files from plain copies the user may have made by hand.
$pending = [ordered]@{}
foreach ($path in $files.Keys) {
    $source = Join-Path $PSScriptRoot $files[$path]
    $text = [IO.File]::ReadAllText($source)
    $text += "`n<!-- Installed by codex_extensions/install.ps1 -->`n"
    Assert-CodexDestination $path -File
    if (Test-Path -LiteralPath $path) {
        if (-not [string]::Equals([IO.File]::ReadAllText($path), $text, [StringComparison]::Ordinal)) {
            throw "Existing or modified file: $path. Back it up and reconcile it before retrying. No files changed."
        }
        if ($Uninstall) { $pending[$path] = $text }
    } elseif (-not $Uninstall) {
        $pending[$path] = $text
    }
}

foreach ($path in $pending.Keys) {
    if ($Uninstall) {
        [IO.File]::Delete($path)
        Write-Output "Removed $path"
    } else {
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
        $stream = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
        try {
            $bytes = [Text.Encoding]::UTF8.GetBytes($pending[$path])
            $stream.Write($bytes, 0, $bytes.Length)
        } finally {
            $stream.Dispose()
        }
        Write-Output "Installed $path"
    }
}
if ($pending.Count -eq 0) { Write-Output 'No changes needed.' }
else { Write-Output 'Restart Codex and open a new chat.' }
