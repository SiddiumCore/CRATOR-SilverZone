[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Package,
    [switch]$Test,
    [string]$Iscc,
    [string]$Publisher = '{{BUSINESS_NAME}}',
    [string]$OutputDirectory,
    [switch]$DefinesOnly
)
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
if (-not $Iscc) { $Iscc = $env:CRATOR_ISCC }
if (-not $Iscc) { $Iscc = Join-Path $env:LOCALAPPDATA 'Programs/Inno Setup 7/ISCC.exe' }
$python = Join-Path $env:USERPROFILE '.conda/envs/omr/python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = (Get-Command python -ErrorAction Stop).Source }
$arguments = @((Join-Path $repo 'tools/installer/build_installer.py'), '--package', $Package, '--iscc', $Iscc,
               '--publisher', $Publisher)
if ($Test) { $arguments += '--test' }
if ($OutputDirectory) { $arguments += @('--output', $OutputDirectory) }
if ($DefinesOnly) { $arguments += '--defines-only' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Installer build failed. See the compiler log in dist/installer.' }
