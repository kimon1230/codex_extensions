#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$installer = Join-Path $repo 'install.ps1'
$uninstaller = Join-Path $repo 'uninstall.ps1'
$originalProfile = $env:USERPROFILE
$originalCodex = $env:CODEX_HOME
$root = Join-Path ([IO.Path]::GetTempPath()) ("codex test " + [guid]::NewGuid())
$marker = "`n<!-- Installed by codex_extensions/install.ps1 -->`n"

function Assert-InstalledText([string] $Content, [string] $Source) {
    $expected = [IO.File]::ReadAllText((Join-Path $repo $Source))
    if ($Source -eq 'skills/save/session.py') { $expected += "`n# Installed by codex_extensions/install.ps1`n" }
    else { $expected += $marker }
    if (-not [string]::Equals($Content, $expected, [StringComparison]::Ordinal)) {
        throw "Installed text doesn't match $Source and the installer marker"
    }
}

function Assert-InstallConflict([string[]] $Expected, [switch] $Uninstall, [switch] $Upgrade, [string[]] $Components) {
    $options = @{}
    if ($Uninstall) { $options.Uninstall = $true }
    if ($Upgrade) { $options.Upgrade = $true }
    if ($Components) { $options.Components = $Components }
    try {
        $null = & $installer @options
    } catch {
        foreach ($part in $Expected) {
            if (-not $_.Exception.Message.Contains($part)) { throw }
        }
        return
    }
    throw "Expected a conflict for $Expected"
}

function New-TestCheckout([string] $Folder) {
    foreach ($relative in 'install.ps1', 'uninstall.ps1', 'security/legacy.json', 'global/AGENTS.md',
        'skills/critical-review/SKILL.md', 'skills/code-review/SKILL.md', 'skills/code-review/languages.md',
        'skills/security-audit/SKILL.md', 'skills/security-audit/web.md', 'skills/security-audit/infrastructure.md',
        'skills/implement-batch/SKILL.md', 'skills/review-output-contract.md', 'skills/save/SKILL.md', 'skills/save/session.py') {
        $path = Join-Path $Folder $relative
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
        [IO.File]::Copy((Join-Path $repo $relative), $path)
    }
}

function Assert-WorkflowGroup([string] $Agents) {
    $record = Join-Path $Agents 'codex_extensions/workflows.json'
    $state = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($record))
    if (@(Get-ChildItem -LiteralPath (Join-Path $Agents 'skills') -Recurse -File).Count -ne 12 -or
        @($state.files.PSObject.Properties).Count -ne 12) { throw 'Expected twelve installed and recorded workflow files' }
    foreach ($key in 'skills/save/SKILL.md', 'skills/save/session.py') {
        $path = Join-Path $Agents $key
        Assert-InstalledText ([IO.File]::ReadAllText($path)) $key
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $state.files.$key) {
            throw "Wrong ownership hash for $key"
        }
    }
}

# Build the earlier layouts independently of the current installer and Git
# history. Match the disposable catalog against LF, then install CRLF copies.
function New-LegacyWorkflows([string] $Agents, $Catalog, [string] $Version) {
    $files = [ordered]@{}
    foreach ($name in 'critical-review', 'code-review', 'security-audit', 'implement-batch') {
        $files["skills/$name/SKILL.md"] = "skills/$name/SKILL.md"
        if ($name -ne 'implement-batch') { $files["skills/$name/contract.md"] = 'skills/review-output-contract.md' }
    }
    if ($Version -ne '187ad11') {
        foreach ($key in 'skills/code-review/languages.md', 'skills/security-audit/web.md', 'skills/security-audit/infrastructure.md') {
            $files[$key] = $key
        }
    }
    $hashes = [ordered]@{}
    foreach ($key in $files.Keys) {
        $path = Join-Path $Agents $key
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
        $source = $files[$key]
        $lf = "# Legacy $Version $source`n"
        if ($Version -ne 'recorded') {
            [IO.File]::WriteAllText($path, $lf)
            $Catalog.$Version.$source = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        [IO.File]::WriteAllText($path, $lf.Replace("`n", "`r`n") + $marker)
        $hashes[$key] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    if ($Version -eq 'recorded') {
        $record = Join-Path $Agents 'codex_extensions/workflows.json'
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($record))
        $state = [ordered]@{ version = 1; component = 'Workflows'; root = $Agents; files = $hashes }
        [IO.File]::WriteAllText($record, ($state | ConvertTo-Json -Compress))
    }
}

function Assert-UpgradeRollback($Applied, $Pending) {
    # Change a pending destination after a real replacement, before the next
    # write. The installer must restore the earlier files and leave ours alone.
    try {
        & $installer -Upgrade -Verbose -WarningAction Stop 4>&1 | ForEach-Object {
            if ("$_" -ceq "Applied $Applied") { [IO.File]::WriteAllText($Pending, 'concurrent edit') }
        }
    } catch {
        if (-not $_.Exception.Message.Contains('File changed during installation')) { throw }
        if ([IO.File]::ReadAllText($Pending) -cne 'concurrent edit') { throw 'Rollback overwrote a concurrent edit' }
        return
    }
    throw 'Expected the interrupted upgrade to stop'
}

try {
    $env:USERPROFILE = Join-Path $root 'user'
    $env:CODEX_HOME = $null
    $target = Join-Path $env:USERPROFILE '.codex/AGENTS.md'
    $skills = Join-Path $env:USERPROFILE '.agents/skills'
    $preview = & $installer -WhatIf
    if (-not ($preview -match 'AGENTS.md') -or -not ($preview -match 'session.py') -or
        (Test-Path -LiteralPath $env:USERPROFILE)) { throw 'Preview wrote files or omitted changes' }
    $null = & $installer -Upgrade
    if (Test-Path -LiteralPath $env:USERPROFILE) { throw 'Upgrade installed absent groups' }
    & $installer
    if ((& $installer) -notcontains 'No changes needed.') { throw 'Repeat install changed files' }
    Assert-WorkflowGroup (Join-Path $env:USERPROFILE '.agents')
    $record = Join-Path $env:USERPROFILE '.codex/codex_extensions/instructions.json'
    $workRecord = Join-Path $env:USERPROFILE '.agents/codex_extensions/workflows.json'
    # No Windows installer shipped save before records. Even exact marked
    # copies cannot be adopted or removed if the record is missing.
    $workState = [IO.File]::ReadAllText($workRecord)
    [IO.File]::Delete($workRecord)
    Assert-InstallConflict 'Unowned file' -Upgrade
    Assert-InstallConflict 'Unowned file' -Uninstall
    if (Test-Path -LiteralPath $workRecord) { throw 'Adopted unowned save files' }
    # An interrupted install can leave ten current files before save and the
    # record are written. Only historical releases owned that layout.
    $save = Join-Path $skills 'save'
    $aside = Join-Path $root 'save aside'
    [IO.Directory]::Move($save, $aside)
    Assert-InstallConflict 'incomplete' -Upgrade
    Assert-InstallConflict 'incomplete' -Uninstall
    if ((Test-Path -LiteralPath $save) -or (Test-Path -LiteralPath $workRecord) -or
        (Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.agents/codex_extensions/backups'))) {
        throw 'Changed an interrupted workflow installation'
    }
    [IO.Directory]::Move($aside, $save)
    [IO.File]::WriteAllText($workRecord, $workState)
    [IO.File]::Delete($record)
    $adoption = & $installer -Upgrade
    if (($adoption -match 'Replace') -or -not (Test-Path -LiteralPath $record) -or
        -not (Test-Path -LiteralPath $workRecord)) { throw 'Current legacy installation not adopted in place' }
    $original = [IO.File]::ReadAllText($target)
    Assert-InstalledText $original 'global/AGENTS.md'
    if (-not $original.StartsWith('# Global development instructions')) { throw 'Wrong instructions' }
    foreach ($name in 'critical-review', 'code-review', 'security-audit', 'implement-batch') {
        $skill = [IO.File]::ReadAllText((Join-Path $skills "$name/SKILL.md"))
        Assert-InstalledText $skill "skills/$name/SKILL.md"
        if (-not $skill.Contains("name: $name")) { throw "Wrong skill: $name" }
        if ($name -ne 'implement-batch') {
            $contract = [IO.File]::ReadAllText((Join-Path $skills "$name/contract.md"))
            Assert-InstalledText $contract 'skills/review-output-contract.md'
            if (-not $contract.StartsWith('# Shared review contract')) { throw "Wrong contract: $name" }
        }
    }
    foreach ($relative in 'code-review/languages.md', 'security-audit/web.md', 'security-audit/infrastructure.md',
        'save/SKILL.md', 'save/session.py') {
        $path = Join-Path $skills $relative
        $reference = [IO.File]::ReadAllText($path)
        Assert-InstalledText $reference "skills/$relative"
        $edit = "mine`n" + $reference
        [IO.File]::WriteAllText($path, $edit)
        $filename = [IO.Path]::GetFileName($path)
        Assert-InstallConflict $filename -Uninstall
        Assert-InstallConflict $filename -Upgrade
        if ([IO.File]::ReadAllText($target) -cne $original) { throw 'Partial removal' }
        $null = & $installer -Components Instructions -Uninstall
        Assert-InstallConflict $filename
        if (Test-Path -LiteralPath $target) { throw 'Partial installation' }
        $null = & $installer -Components Instructions
        $null = & $installer -Components Instructions -Upgrade
        if ([IO.File]::ReadAllText($path) -cne $edit) { throw "Lost edits to $relative" }
        [IO.File]::WriteAllText($path, $reference)
    }
    [IO.File]::Delete($target)
    Assert-InstallConflict 'AGENTS.md' -Upgrade
    [IO.File]::WriteAllText($target, $original)
    [IO.File]::AppendAllText($target, 'personal')
    Assert-InstallConflict @('AGENTS.md', 'Missing or modified file', 'restore the installed copy')
    Assert-InstallConflict 'AGENTS.md' -Uninstall
    try {
        $null = & $uninstaller
        throw 'Uninstaller accepted modified instructions'
    } catch {
        if (-not $_.Exception.Message.Contains('AGENTS.md')) { throw }
    }
    $preview = & $uninstaller -Components Workflows -WhatIf
    if (-not ($preview -match '^Workflows - Remove ') -or -not (Test-Path -LiteralPath $workRecord)) {
        throw 'Expected a preview without removing workflows'
    }
    $removal = & $uninstaller -Components Workflows -Confirm:$false
    $backup = @(($removal -match '^Backup location: ') -replace '^Backup location: ', '')
    if ($backup.Count -ne 1 -or (Test-Path -LiteralPath $workRecord) -or -not (Test-Path -LiteralPath $record)) {
        throw 'Expected only workflows to be removed and backed up'
    }
    Assert-InstalledText ([IO.File]::ReadAllText((Join-Path $backup[0] 'skills/code-review/SKILL.md'))) 'skills/code-review/SKILL.md'
    foreach ($key in 'skills/save/SKILL.md', 'skills/save/session.py') {
        Assert-InstalledText ([IO.File]::ReadAllText((Join-Path $backup[0] $key))) $key
    }
    if ([IO.File]::ReadAllText($target) -cne ($original + 'personal')) { throw 'Lost user edits' }
    [IO.File]::WriteAllText($target, $original)
    $null = & $installer -Uninstall
    if ((& $uninstaller) -notcontains 'No changes needed.') { throw 'Repeat removal changed files' }
    if (Test-Path -LiteralPath $target) { throw 'Instructions remain' }
    if (Get-ChildItem -LiteralPath $skills -Recurse -File) { throw 'Skills remain' }

    $env:CODEX_HOME = 'relative'
    Assert-InstallConflict 'absolute'
    $null = & $installer -Components Workflows
    $nativeHome = Join-Path $root 'custom home'
    $env:CODEX_HOME = $nativeHome
    [void][IO.Directory]::CreateDirectory($env:CODEX_HOME)
    $override = Join-Path $env:CODEX_HOME 'AGENTS.override.md'
    [IO.File]::WriteAllText($override, 'override')
    Assert-InstallConflict 'AGENTS.override.md'
    $null = & $installer -Components Workflows -Upgrade
    $null = & $installer -Components Workflows -Uninstall
    $null = & $installer -Components Workflows
    $null = & $installer -Upgrade
    if ([IO.File]::ReadAllText($override) -cne 'override') { throw 'Touched unrelated override' }
    $null = & $installer -Components Workflows -Uninstall
    [IO.File]::Delete($override)
    # A default upgrade must ignore personal instructions when only the
    # workflows group has ever been installed.
    $personalInstructions = Join-Path $env:CODEX_HOME 'AGENTS.md'
    [IO.File]::WriteAllText($personalInstructions, 'personal instructions')
    $advice = @('AGENTS.md', 'powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1 -Components Workflows -WhatIf',
        'py -3 -I security/instructions.py install --dry-run')
    Assert-InstallConflict $advice
    if (Test-Path -LiteralPath $workRecord) { throw 'Partial installation after instructions conflict' }
    $null = & $installer -Components Workflows
    $null = & $installer -Upgrade -WhatIf
    $null = & $installer -Upgrade
    if ([IO.File]::ReadAllText($personalInstructions) -cne 'personal instructions') { throw 'Changed personal instructions' }
    Assert-InstallConflict $advice
    [IO.File]::WriteAllText($personalInstructions, 'personal instructions', [Text.Encoding]::Unicode)
    $priorBytes = [Convert]::ToBase64String([IO.File]::ReadAllBytes($personalInstructions))
    Assert-InstallConflict $advice -Components Instructions
    $upgradeSource = Join-Path $root 'workflows only'
    New-TestCheckout $upgradeSource
    $updatedSkill = 'skills/implement-batch/SKILL.md'
    [IO.File]::AppendAllText((Join-Path $upgradeSource $updatedSkill), 'new instructions')
    $null = & (Join-Path $upgradeSource 'install.ps1') -Upgrade
    $copy = Join-Path $skills 'implement-batch/SKILL.md'
    if (-not [IO.File]::ReadAllText($copy).Contains('new instructions')) { throw 'Skipped workflow upgrade' }
    $null = & $installer -Uninstall
    if ([Convert]::ToBase64String([IO.File]::ReadAllBytes($personalInstructions)) -cne $priorBytes) {
        throw 'Changed UTF-16 instructions'
    }
    [IO.File]::Delete($personalInstructions)
    $conflict = Join-Path $skills 'implement-batch/SKILL.md'
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($conflict))
    [IO.File]::WriteAllText($conflict, 'mine')
    Assert-InstallConflict 'SKILL.md'
    $custom = Join-Path $env:CODEX_HOME 'AGENTS.md'
    if (Test-Path -LiteralPath $custom) { throw 'Partial installation' }
    if ([IO.File]::ReadAllText($conflict) -cne 'mine') { throw 'Existing skill overwritten' }
    [IO.File]::Delete($conflict)
    $env:CODEX_HOME = $nativeHome.Replace('\', '/')
    $null = & $installer
    if ([IO.File]::ReadAllText($custom) -cne $original) { throw 'Wrong custom home' }
    $env:CODEX_HOME = $nativeHome
    $null = & $installer -Uninstall
    if (Test-Path -LiteralPath $custom) { throw 'Custom instructions remain' }

    # A real checkout update, with an unrelated setting and a personal file.
    $checkout = Join-Path $root 'new checkout'
    New-TestCheckout $checkout
    $installer = Join-Path $checkout 'install.ps1'
    $uninstaller = Join-Path $checkout 'uninstall.ps1'
    $env:USERPROFILE = Join-Path $root 'managed user'
    $env:CODEX_HOME = Join-Path $root 'managed home'
    $target = Join-Path $env:CODEX_HOME 'AGENTS.md'
    $workflow = Join-Path $env:USERPROFILE '.agents/skills/implement-batch/SKILL.md'
    $settings = Join-Path $env:CODEX_HOME 'config.toml'
    $personal = Join-Path $env:USERPROFILE '.agents/skills/implement-batch/personal.md'
    $record = Join-Path $env:CODEX_HOME 'codex_extensions/instructions.json'
    $workRecord = Join-Path $env:USERPROFILE '.agents/codex_extensions/workflows.json'
    $backups = Join-Path $env:CODEX_HOME 'codex_extensions/backups'
    $null = & $installer
    [IO.File]::WriteAllText($settings, '# user settings')
    [IO.File]::WriteAllText($personal, 'mine')
    $oldRecord = [IO.File]::ReadAllText($record)
    $oldWorkflow = [IO.File]::ReadAllText($workflow)
    $newSource = Join-Path $checkout 'global/AGENTS.md'
    [IO.File]::WriteAllText($newSource, 'new instructions')
    [IO.File]::WriteAllText((Join-Path $checkout 'skills/implement-batch/SKILL.md'), 'new workflow')
    Assert-InstallConflict '-Upgrade'
    [IO.File]::WriteAllText($workflow, 'edited' + $marker)
    Assert-InstallConflict 'SKILL.md' -Upgrade
    [IO.File]::WriteAllText($workflow, $oldWorkflow)
    $preview = & $installer -Upgrade -WhatIf
    if (-not ($preview -match 'Replace') -or (Test-Path -LiteralPath $backups) -or
        [IO.File]::ReadAllText($target) -cne $original) { throw 'Conflict or preview mutated instructions' }
    Assert-UpgradeRollback $record $workflow
    if ([IO.File]::ReadAllText($target) -cne $original -or [IO.File]::ReadAllText($record) -cne $oldRecord) {
        throw 'Rollback missed the instructions or ownership record'
    }
    [IO.File]::WriteAllText($workflow, $oldWorkflow)
    $upgrade = & $installer -Upgrade
    if ([IO.File]::ReadAllText($target) -cne ('new instructions' + $marker) -or
        [IO.File]::ReadAllText($workflow) -cne ('new workflow' + $marker)) { throw 'Upgrade missed a component' }
    if ((& $installer -Upgrade) -notcontains 'No changes needed.') { throw 'Upgrade repeated writes' }
    $folders = @(Get-ChildItem -LiteralPath $backups -Directory)
    if ($folders.Count -ne 2) { throw 'Failed and successful updates must keep separate backups' }
    foreach ($folder in $folders) {
        if ([IO.File]::ReadAllText((Join-Path $folder.FullName 'AGENTS.md')) -cne $original -or
            [IO.File]::ReadAllText((Join-Path $folder.FullName 'codex_extensions/instructions.json')) -cne $oldRecord) {
            throw 'Missing or incorrect backup'
        }
    }
    if (-not ($upgrade -match 'Backup location:')) { throw 'Backup path missing' }
    $state = [IO.File]::ReadAllText($workRecord)
    [IO.File]::WriteAllText($workRecord, $state.Replace('skills/implement-batch/SKILL.md', 'skills/implement-batch/personal.md'))
    Assert-InstallConflict 'workflows.json' -Uninstall
    [IO.File]::WriteAllText($workRecord, $state)

    # Retiring one reference changes only the disposable release manifest.
    $scriptText = [IO.File]::ReadAllText($installer)
    $entry = "'skills/code-review/languages.md' = " + '$true'
    if ([regex]::Matches($scriptText, [regex]::Escape($entry)).Count -ne 1) { throw 'Unexpected reference manifest' }
    $retired = $scriptText.Replace($entry, $entry.Replace('$true', '$false'))
    [IO.File]::WriteAllText($installer, $retired)
    $reference = Join-Path $env:USERPROFILE '.agents/skills/code-review/languages.md'
    $previousText = [IO.File]::ReadAllText($reference)
    $retirement = & $installer -Upgrade -Components Workflows
    $backup = @(($retirement -match '^Backup location: ') -replace '^Backup location: ', '')
    if ((Test-Path -LiteralPath $reference) -or
        [IO.File]::ReadAllText((Join-Path $backup[0] 'skills/code-review/languages.md')) -cne $previousText) {
        throw 'Retired file not backed up and removed'
    }
    [IO.File]::WriteAllText($reference, 'personal')
    [IO.File]::WriteAllText($installer, $scriptText)
    Assert-InstallConflict 'languages.md' -Upgrade
    if ([IO.File]::ReadAllText($reference) -cne 'personal') { throw 'New reference replaced an unowned file' }
    [IO.File]::Delete($reference)
    $null = & $installer -Upgrade -Components Workflows
    if ([IO.File]::ReadAllText($reference) -cne $previousText) { throw 'New reference missing' }
    [IO.File]::WriteAllText($newSource, 'another checkout revision')
    $null = & $uninstaller -WhatIf
    if ([IO.File]::ReadAllText($target) -cne ('new instructions' + $marker)) { throw 'Preview removed files' }
    $null = & $uninstaller
    if ((Test-Path -LiteralPath $target) -or (Test-Path -LiteralPath $workflow) -or
        [IO.File]::ReadAllText($settings) -cne '# user settings' -or [IO.File]::ReadAllText($personal) -cne 'mine') {
        throw 'Removal after checkout change failed'
    }

    # The previous ten-file group can have a record or predate records.
    $catalogPath = Join-Path $checkout 'security/legacy.json'
    $catalog = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($catalogPath))
    foreach ($version in 'fe6c3d6', '7db632c', 'recorded') {
        $env:USERPROFILE = Join-Path $root "ten files $version"
        $env:CODEX_HOME = Join-Path $env:USERPROFILE '.codex'
        $agents = Join-Path $env:USERPROFILE '.agents'
        $workRecord = Join-Path $agents 'codex_extensions/workflows.json'
        $recorded = $version -eq 'recorded'
        New-LegacyWorkflows $agents $catalog $version
        [IO.File]::WriteAllText($catalogPath, ($catalog | ConvertTo-Json -Depth 4))
        if (@(Get-ChildItem -LiteralPath (Join-Path $agents 'skills') -Recurse -File).Count -ne 10 -or
            (Test-Path -LiteralPath $workRecord) -ne $recorded) { throw "Wrong legacy fixture for $version" }
        $save = Join-Path $agents 'skills/save'
        [void][IO.Directory]::CreateDirectory($save)
        foreach ($name in 'SKILL.md', 'session.py') {
            $path = Join-Path $save $name
            [IO.File]::WriteAllText($path, 'mine')
            Assert-InstallConflict @('Unowned file', $path) -Upgrade
            if ([IO.File]::ReadAllText($path) -cne 'mine' -or (Test-Path -LiteralPath $workRecord) -ne $recorded) {
                throw "Unowned save file modified during $version migration"
            }
            [IO.File]::Delete($path)
        }
        $preview = & $installer -Upgrade -WhatIf
        if (-not ($preview -match 'Create .*session.py') -or (Get-ChildItem -LiteralPath $save -File)) {
            throw "Bad preview of $version migration"
        }
        if ($recorded) {
            $oldState = [IO.File]::ReadAllText($workRecord)
            Assert-UpgradeRollback (Join-Path $save 'session.py') $workRecord
            if (Get-ChildItem -LiteralPath $save -File) { throw 'Rollback left newly added save files' }
            [IO.File]::WriteAllText($workRecord, $oldState)
        }
        $null = & $installer -Upgrade
        Assert-WorkflowGroup $agents
        if (Test-Path -LiteralPath $env:CODEX_HOME) { throw 'Upgrading workflows created a Codex home' }
        $null = & $installer -Uninstall
    }

    # Recreate a seven-file legacy workflow set with global instructions.
    $fixture = Join-Path $root 'legacy.md'
    $env:USERPROFILE = Join-Path $root 'legacy user'
    $env:CODEX_HOME = Join-Path $env:USERPROFILE '.codex'
    $target = Join-Path $env:CODEX_HOME 'AGENTS.md'
    $skills = Join-Path $env:USERPROFILE '.agents/skills'
    [void][IO.Directory]::CreateDirectory($env:CODEX_HOME)
    $legacyInstructions = "# Legacy instructions`n"
    [IO.File]::WriteAllText($fixture, $legacyInstructions)
    $catalog.'187ad11'.'global/AGENTS.md' = (Get-FileHash -LiteralPath $fixture -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText($target, $legacyInstructions + $marker)
    New-LegacyWorkflows (Join-Path $env:USERPROFILE '.agents') $catalog '187ad11'
    [IO.File]::WriteAllText($catalogPath, ($catalog | ConvertTo-Json -Depth 4))
    $last = Join-Path $skills 'implement-batch/SKILL.md'
    $copy = [IO.File]::ReadAllText($last)
    [IO.File]::WriteAllText($last, 'unknown version' + $marker)
    Assert-InstallConflict 'Unrecognized' -Upgrade
    [IO.File]::Delete($last)
    Assert-InstallConflict 'incomplete' -Upgrade
    [IO.File]::WriteAllText($last, $copy)
    if ([IO.File]::ReadAllText($target) -cne ($legacyInstructions + $marker)) { throw 'Incomplete legacy set changed instructions' }
    $null = & $installer -Upgrade
    Assert-WorkflowGroup (Join-Path $env:USERPROFILE '.agents')
    if ([IO.File]::ReadAllText($last) -cne ('new workflow' + $marker) -or
        [IO.File]::ReadAllText($target) -cne ('another checkout revision' + $marker)) { throw 'Legacy upgrade failed' }
    $null = & $installer -Uninstall

    $redirect = Join-Path $root 'redirect'
    $linkType = if ($env:OS -eq 'Windows_NT') { 'Junction' } else { 'SymbolicLink' }
    $null = New-Item -ItemType $linkType -Path $redirect -Target $env:CODEX_HOME
    try {
        $env:CODEX_HOME = Join-Path $redirect 'nested'
        Assert-InstallConflict 'redirected' -Components Instructions
    } finally { [IO.Directory]::Delete($redirect) }
    Write-Output 'PowerShell installer tests passed'
} finally {
    $env:USERPROFILE = $originalProfile
    $env:CODEX_HOME = $originalCodex
    if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
}
