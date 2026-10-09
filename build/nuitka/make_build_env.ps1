param()
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$info = (& conda info --json | Out-String | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0) { throw 'Cannot read conda configuration.' }
$prefix = Join-Path $info.envs_dirs[0] 'crator_build'
$python = Join-Path $prefix 'python.exe'
if (-not (Test-Path -LiteralPath $prefix)) {
    & conda create --yes --name crator_build --file (Join-Path $PSScriptRoot 'conda-win-64.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Creating crator_build failed.' }
    & $python -m pip install --disable-pip-version-check --no-warn-script-location `
        -r (Join-Path $PSScriptRoot 'requirements-build.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Installing the pinned build packages failed.' }
} elseif (-not (Test-Path -LiteralPath $python)) {
    throw 'crator_build exists without Python. Refusing to replace it.'
}
& $python (Join-Path $repo 'tools/nuitka/verify_build_env.py') --prefix $prefix
if ($LASTEXITCODE -ne 0) { throw 'crator_build differs from the lock. It was not modified; repair it explicitly.' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'crator_build has conflicting dependencies.' }
Write-Host "Verified crator_build: $prefix (Python 3.10.22 hc20f281_0_cpython)."
