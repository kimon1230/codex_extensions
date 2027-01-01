#requires -Version 5.1
<#
.SYNOPSIS
Install global Codex instructions and five workflow skills for this user.
.PARAMETER Upgrade
Update only installed components after updating the checkout.
.PARAMETER Uninstall
Remove only unchanged, owned files. Backups are retained.
.PARAMETER Components
Limit this operation to Instructions or Workflows. The default checks both.
.EXAMPLE
.\install.ps1 -Upgrade -Components Workflows -WhatIf
#>
[CmdletBinding(SupportsShouldProcess, DefaultParameterSetName = 'Install')]
param(
    [Parameter(ParameterSetName = 'Upgrade')] [switch] $Upgrade,
    [Parameter(ParameterSetName = 'Uninstall')] [switch] $Uninstall,
    [ValidateSet('Instructions', 'Workflows')]
    [ValidateNotNullOrEmpty()] [string[]] $Components = @('Instructions', 'Workflows')
)

$ErrorActionPreference = 'Stop'
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$backupId = [guid]::NewGuid().ToString('N')
$changes = [Collections.Generic.List[object]]::new()
$observed = @{}

function Get-CodexMarker([string] $Key) {
    if ($Key -like '*.py') { return "`n# Installed by codex_extensions/install.ps1`n" }
    return "`n<!-- Installed by codex_extensions/install.ps1 -->`n"
}

function Get-CodexRoot([string] $Path) {
    if (-not $Path) { throw 'Set USERPROFILE or use an absolute CODEX_HOME for instructions.' }
    $Path = $Path.Replace([IO.Path]::AltDirectorySeparatorChar, [IO.Path]::DirectorySeparatorChar)
    if (-not [IO.Path]::IsPathRooted($Path) -or [IO.Path]::GetFullPath($Path) -ne $Path) {
        throw "Use an absolute profile or CODEX_HOME path: $Path"
    }
    if ($Path -ne [IO.Path]::GetPathRoot($Path)) { $Path = $Path.TrimEnd([IO.Path]::DirectorySeparatorChar) }
    return $Path
}

# Check the whole path, including the private records and backup directories.
# GetAttributes also sees dangling links. Only absent files are safe to create.
function Test-CodexFile([string] $Path) {
    $found = $false
    for ($item = $Path; $item; $item = [IO.Path]::GetDirectoryName($item)) {
        try { $attributes = [IO.File]::GetAttributes($item) }
        catch [IO.FileNotFoundException] { continue }
        catch [IO.DirectoryNotFoundException] { continue }
        if ($attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Refusing redirected path: $item"
        }
        $isFile = $item -eq $Path
        if ([bool]($attributes -band [IO.FileAttributes]::Directory) -eq $isFile) {
            throw "Unexpected file or directory at $item. Check the destination and try again."
        }
        if ($isFile) { $found = $true }
    }
    return $found
}

function Read-CodexFile([string] $Path) {
    if (Test-CodexFile $Path) {
        # Preserve every byte, including a user-added BOM.
        return $utf8.GetString([IO.File]::ReadAllBytes($Path))
    }
}

function Get-CodexHash([string] $Text) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($utf8.GetBytes($Text))).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

# Older installers had no record. Require one coherent release, including all
# three copies of the shared review contract. Git may have checked out CRLF.
function Assert-CodexLegacy($Files, $Before, $After, $Root) {
    $legacy = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'security/legacy.json')))
    $actual = @{}
    $legacyKeys = @()
    foreach ($key in $Files.Keys) {
        # Older Windows installers never delivered save. The shared catalog
        # includes Linux save hashes, which cannot establish Windows ownership.
        $copy = $Before[$key]
        if ($key -like 'skills/save/*') {
            if ($null -ne $copy) { throw "Unowned file: $(Join-Path $Root $key). Move it aside before retrying." }
            continue
        }
        $legacyKeys += $key
        $marker = Get-CodexMarker $key
        if ($null -eq $copy) { continue }
        if (-not $copy.EndsWith($marker, [StringComparison]::Ordinal)) {
            throw "Existing or modified file: $(Join-Path $Root $key). Back it up and reconcile it before retrying."
        }
        $body = $copy.Substring(0, $copy.Length - $marker.Length)
        $lf = $body.Replace("`r`n", "`n")
        if ($body -cne $lf -and $body -cne $lf.Replace("`n", "`r`n")) {
            throw "Mixed line endings in $(Join-Path $Root $key). Restore the original file before retrying."
        }
        # Only instructions can match the checkout directly. Ten current
        # workflow files could be an interrupted install.
        if ($key -eq 'AGENTS.md') {
            $text = $After[$key]
            $source = $text.Substring(0, $text.Length - $marker.Length)
            if ([string]::Equals($lf, $source.Replace("`r`n", "`n"), [StringComparison]::Ordinal)) { return }
        }
        $actual[$key] = Get-CodexHash $lf
    }
    foreach ($release in $legacy.'fe6c3d6', $legacy.'7db632c', $legacy.'187ad11') {
        $matchesRelease = $true
        foreach ($key in $legacyKeys) {
            $source = $Files[$key]
            if ($actual[$key] -cne $release.$source) { $matchesRelease = $false; break }
        }
        if ($matchesRelease) { return }
    }
    throw "Unrecognized or incomplete installation at $Root. Preserve edits and restore the complete original set before retrying."
}

function Add-CodexChange($Name, $Root, $Key, $Before, $After) {
    $path = Join-Path $Root $Key
    $observed[$path] = $Before
    if ([object]::Equals($Before, $After)) { return }
    $backup = $backupRoot = $null
    if ($null -ne $Before) {
        $backupRoot = Join-Path $Root "codex_extensions/backups/$backupId"
        $backup = Join-Path $backupRoot $Key
        if (Test-CodexFile $backup) { throw "Backup already exists: $backup" }
    }
    $changes.Add([pscustomobject]@{
        Name = $Name; Path = $path; Before = $Before; After = $After; Backup = $backup; BackupRoot = $backupRoot
    })
}

function Read-CodexRecord($Path, $Text, $Name, $Root, $Files, $References) {
    try { $state = ConvertFrom-Json -InputObject $Text }
    catch { throw "Invalid record at $Path. Restore it from backup before retrying." }
    if ($state -isnot [pscustomobject] -or @($state.PSObject.Properties).Count -ne 4 -or
        ($state.version -isnot [int] -and $state.version -isnot [long]) -or $state.version -ne 1 -or
        $state.component -isnot [string] -or $state.component -cne $Name -or
        $state.root -isnot [string] -or $state.root -ne $Root -or $state.files -isnot [pscustomobject]) {
        throw "Unexpected record at $Path. Check the installation and restore its original record."
    }
    foreach ($item in $state.files.PSObject.Properties) {
        if (($Files.Keys -cnotcontains $item.Name -and $References.Keys -cnotcontains $item.Name) -or
            $item.Value -isnot [string] -or $item.Value -cnotmatch '^[0-9a-f]{64}$') {
            throw "Unexpected entry in $Path. Restore the original record before retrying."
        }
    }
    return $state
}

function Add-CodexComponent([string] $Name, [string] $Root, $Files, $References = @{}) {
    $recordKey = "codex_extensions/$($Name.ToLowerInvariant()).json"
    $recordPath = Join-Path $Root $recordKey
    $record = Read-CodexFile $recordPath
    # A record supplies hashes only. Neither its keys nor its root supply paths.
    $state = if ($null -ne $record) { Read-CodexRecord $recordPath $record $Name $Root $Files $References }
    foreach ($key in $References.Keys) {
        if (-not $state -or $state.files.$key -or ($References[$key] -and -not $Uninstall)) {
            $Files[$key] = $key
        }
    }
    $installedOnly = $Upgrade -or $Uninstall
    if ($null -eq $record -and ($installedOnly -or $Name -eq 'Instructions')) {
        # Personal files can use other encodings. Identify the ASCII marker
        # before requiring strict UTF-8 for an entire legacy group.
        $marked = $false
        foreach ($key in $Files.Keys) {
            $path = Join-Path $Root $key
            if (-not (Test-CodexFile $path)) { continue }
            $marker = Get-CodexMarker $key
            if ([Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($path)).Contains($marker.Trim())) {
                $marked = $true
                break
            }
            if (-not $installedOnly) {
                throw ("Personal instructions at $path. Preview just the skills with " +
                    "powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1 -Components Workflows -WhatIf. " +
                    "For a UTF-8 file, preview adding a marked section with py -3 -I security/instructions.py install --dry-run.")
            }
        }
        if ($installedOnly -and -not $marked) {
            Write-Output "$Name - not installed. Skipping."
            return
        }
    }
    $before = @{}
    $installed = $null -ne $record
    foreach ($key in $Files.Keys) {
        $before[$key] = Read-CodexFile (Join-Path $Root $key)
        if ($null -ne $before[$key]) { $installed = $true }
    }
    if ($Name -eq 'Instructions' -and -not $Uninstall) {
        $override = Join-Path $Root 'AGENTS.override.md'
        if (Test-CodexFile $override) { throw "Review $override first. It can shadow global instructions." }
        $observed[$override] = $null
    }

    if ($state) {
        foreach ($key in $Files.Keys) {
            $copy = $before[$key]
            if ($References.Contains($key) -and -not $state.files.$key) {
                if ($null -ne $copy) { throw "Unowned file: $(Join-Path $Root $key). Move it aside before retrying." }
                continue
            }
            $marker = Get-CodexMarker $key
            if ($null -eq $copy -or -not $copy.EndsWith($marker, [StringComparison]::Ordinal) -or
                (Get-CodexHash $copy) -cne $state.files.$key) {
                throw "Missing or modified file: $(Join-Path $Root $key). Preserve edits and restore the installed copy before retrying."
            }
        }
    }

    $after = @{}
    $hashes = [ordered]@{}
    if (-not $Uninstall -or $null -eq $record) {
        foreach ($key in $Files.Keys) {
            if ($References.Contains($key) -and -not $References[$key]) { continue }
            $after[$key] = [IO.File]::ReadAllText((Join-Path $PSScriptRoot $Files[$key])) + (Get-CodexMarker $key)
            $hashes[$key] = Get-CodexHash $after[$key]
        }
        if ($installed -and $null -eq $record) { Assert-CodexLegacy $Files $before $after $Root }
    }
    $start = $changes.Count
    foreach ($key in $Files.Keys) {
        $desired = if (-not $Uninstall) { $after[$key] }
        Add-CodexChange $Name $Root $key $before[$key] $desired
    }
    if ($installed -and -not ($Upgrade -or $Uninstall) -and $changes.Count -gt $start) {
        throw "$Name differs from the checkout. Preview with -Upgrade -WhatIf, then rerun with -Upgrade."
    }
    $next = if (-not $Uninstall) {
        if ($changes.Count -eq $start -and $null -ne $record) { $record }
        else {
            [ordered]@{ version = 1; component = $Name; root = $Root; files = $hashes } | ConvertTo-Json -Compress
        }
    }
    Add-CodexChange $Name $Root $recordKey $record $next
    if ($changes.Count -eq $start) { Write-Output "$Name - up to date." }
}

function Assert-CodexUnchanged($Path, $Expected) {
    if (-not [object]::Equals((Read-CodexFile $Path), $Expected)) {
        throw "File changed during installation: $Path. Preserve your work and retry."
    }
}

function Set-CodexFile($Path, $Before, $After) {
    Assert-CodexUnchanged $Path $Before
    if ($null -eq $After) {
        [IO.File]::Delete($Path)
        return
    }
    $folder = [IO.Path]::GetDirectoryName($Path)
    [void][IO.Directory]::CreateDirectory($folder)
    $temp = Join-Path $folder ([IO.Path]::GetRandomFileName())
    $stream = [IO.File]::Open($temp, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try {
        try {
            $bytes = $utf8.GetBytes($After)
            $stream.Write($bytes, 0, $bytes.Length)
        } finally { $stream.Dispose() }
        Assert-CodexUnchanged $Path $Before
        if ($null -eq $Before) { [IO.File]::Move($temp, $Path) }
        else { [IO.File]::Replace($temp, $Path, [NullString]::Value) }
        $temp = $null
    } finally {
        if ($temp) { [IO.File]::Delete($temp) }
    }
}

# Plan all selected components before creating even a backup directory.
if ($Components -contains 'Instructions') {
    $homePath = if ($env:CODEX_HOME) { Get-CodexRoot $env:CODEX_HOME }
                else { Join-Path (Get-CodexRoot $env:USERPROFILE) '.codex' }
    Add-CodexComponent 'Instructions' $homePath ([ordered]@{ 'AGENTS.md' = 'global/AGENTS.md' })
}
if ($Components -contains 'Workflows') {
    $agents = Join-Path (Get-CodexRoot $env:USERPROFILE) '.agents'
    $files = [ordered]@{}
    foreach ($name in 'critical-review', 'code-review', 'security-audit', 'implement-batch') {
        $files["skills/$name/SKILL.md"] = "skills/$name/SKILL.md"
        if ($name -ne 'implement-batch') {
            $files["skills/$name/contract.md"] = 'skills/review-output-contract.md'
        }
    }
    # Additions to the original group may be absent from older records.
    # Keep retired paths here with $false so only their owned copies can be removed.
    $references = [ordered]@{
        'skills/code-review/languages.md' = $true
        'skills/security-audit/web.md' = $true
        'skills/security-audit/infrastructure.md' = $true
        'skills/save/SKILL.md' = $true
        'skills/save/session.py' = $true
    }
    Add-CodexComponent 'Workflows' $agents $files $references
}

if (-not $changes.Count) { Write-Output 'No changes needed.'; return }
$backups = @($changes | Where-Object { $_.Backup })
foreach ($change in $changes) {
    $action = if ($null -eq $change.After) { 'Remove' } elseif ($change.Backup) { 'Replace' } else { 'Create' }
    Write-Output "$($change.Name) - $action $($change.Path)"
}
foreach ($folder in ($backups.BackupRoot | Sort-Object -Unique)) { Write-Output "Backup location: $folder" }
if (-not $PSCmdlet.ShouldProcess("$($changes.Count) files", $PSCmdlet.ParameterSetName)) { return }

foreach ($path in $observed.Keys) { Assert-CodexUnchanged $path $observed[$path] }
foreach ($change in $backups) { Set-CodexFile $change.Backup $null $change.Before }

$applied = [Collections.Generic.Stack[object]]::new()
try {
    foreach ($change in $changes) {
        Set-CodexFile $change.Path $change.Before $change.After
        $applied.Push($change)
        Write-Verbose "Applied $($change.Path)"
    }
} catch {
    # A caller's -WarningAction Stop must not interrupt recovery.
    Write-Warning -WarningAction Continue "Installation stopped. Rolling back completed changes. Keep any backups listed above."
    while ($applied.Count) {
        $change = $applied.Pop()
        try { Set-CodexFile $change.Path $change.After $change.Before }
        catch { Write-Warning -WarningAction Continue "Could not roll back $($change.Path). Reconcile it manually. $_" }
    }
    throw
}
Write-Output 'Restart Codex and open a new chat.'
