param(
    [Parameter(Mandatory)][string]$ZipPath,
    [string]$ExpectedVersion = '2.0.0',
    [Parameter(Mandatory)][string]$InputPath,
    [Parameter(Mandatory)][string]$LicenceKey,
    [int]$ExpectedSheets = 2,
    [int]$ExpectedAnswerFields = 50,
    [int]$ExpectedColumns = 67,
    [string]$TemplateId = 'silverzone-olympiad',
    [switch]$RequireAccess,
    [int]$Port = 18796,
    [Parameter(Mandatory)][string]$EvidenceDirectory
)
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$info = (& conda info --json | Out-String | ConvertFrom-Json)
$python = Join-Path $info.envs_dirs[0] 'crator_build/python.exe'
$arguments = @(
    (Join-Path $repo 'tools/nuitka/smoke_release.py'), '--zip', $ZipPath,
    '--version', $ExpectedVersion, '--port', $Port, '--evidence', $EvidenceDirectory
)
if ($InputPath) { $arguments += @('--input', $InputPath, '--licence-key', $LicenceKey) }
$arguments += @('--sheets', $ExpectedSheets, '--columns', $ExpectedColumns, '--answers', $ExpectedAnswerFields)
$arguments += @('--template', $TemplateId)
if ($RequireAccess) { $arguments += '--access' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Release smoke failed. See the evidence directory.' }
