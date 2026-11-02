param(
    [Parameter(Mandatory)][string]$ZipPath,
    [string]$ExpectedVersion = '2.3.1',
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
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Release smoke failed. See the evidence directory.' }
