param()
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$info = (& conda info --json | Out-String | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0) { throw 'Cannot read conda configuration.' }
# The environment "conda activate crator_build" (build_release.ps1) will use: the first folder in conda's
# environment folders that holds one. 29 October 2026: it was in ProgramData while the user folder came first,
# this script looked only in the first folder, and "conda create --name" over the existing one began replacing it.
$prefix = $null
foreach ($folder in $info.envs_dirs) {
    $candidate = Join-Path $folder 'crator_build'
    if (Test-Path -LiteralPath (Join-Path $candidate 'conda-meta')) { $prefix = $candidate; break }
}
if (-not $prefix) { $prefix = Join-Path $info.envs_dirs[0] 'crator_build' }
$python = Join-Path $prefix 'python.exe'
if (-not (Test-Path -LiteralPath $prefix)) {
    # --prefix: create exactly here and never touch another environment of the same name.
    & conda create --yes --prefix $prefix --file (Join-Path $PSScriptRoot 'conda-win-64.txt')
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
