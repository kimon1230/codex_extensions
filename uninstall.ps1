#requires -Version 5.1
<#
.SYNOPSIS
Remove unchanged Codex instructions and workflow skills installed for this user.
.PARAMETER Components
Limit removal to Instructions or Workflows. The default checks both.
.EXAMPLE
.\uninstall.ps1 -WhatIf
.EXAMPLE
.\uninstall.ps1 -Components Workflows
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('Instructions', 'Workflows')]
    [ValidateNotNullOrEmpty()] [string[]] $Components
)

$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'install.ps1') -Uninstall @PSBoundParameters
