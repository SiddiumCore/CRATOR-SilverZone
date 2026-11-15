param(
    # Bring an existing crator_build to the pip lock (requirements-build.txt), e.g. 2.4.0's onnxruntime-directml in place
    # of onnxruntime. Never creates or replaces the environment, never changes conda's part; without it, an environment
    # that differs from the lock is refused and left as it is (build_release.ps1 only verifies).
    [switch]$Update
)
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
$verify = Join-Path $repo 'tools/nuitka/verify_build_env.py'
if (-not (Test-Path -LiteralPath $prefix)) {
    # --prefix: create exactly here and never touch another environment of the same name.
    & conda create --yes --prefix $prefix --file (Join-Path $PSScriptRoot 'conda-win-64.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Creating crator_build failed.' }
    & $python -m pip install --disable-pip-version-check --no-warn-script-location `
        -r (Join-Path $PSScriptRoot 'requirements-build.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Installing the pinned build packages failed.' }
} elseif (-not (Test-Path -LiteralPath $python)) {
    throw 'crator_build exists without Python. Refusing to replace it.'
} elseif ($Update) {
    # What differs from the lock (refused when conda's Python differs). Distributions the lock does not name are removed
    # FIRST: onnxruntime and onnxruntime-directml are one onnxruntime folder, and removing one after the other was
    # installed deletes files the other needs. Then exactly the pins, without dependencies (the lock names them all).
    $plan = (& $python $verify --prefix $prefix --plan | Out-String | ConvertFrom-Json)
    if ($LASTEXITCODE -ne 0) { throw 'The update of crator_build could not be planned. It was not modified.' }
    Write-Host "Update of crator_build: remove [$($plan.remove -join ', ')], install [$($plan.install -join ', ')]."
    if (@($plan.remove).Count -gt 0) {
        & $python -m pip uninstall --yes --disable-pip-version-check @($plan.remove)
        if ($LASTEXITCODE -ne 0) { throw 'Removing the packages outside the lock failed.' }
    }
    if (@($plan.install).Count -gt 0) {
        & $python -m pip install --no-deps --only-binary=:all: --disable-pip-version-check --no-warn-script-location `
            -r (Join-Path $PSScriptRoot 'requirements-build.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Installing the pinned build packages failed.' }
    }
}
& $python $verify --prefix $prefix
if ($LASTEXITCODE -ne 0) {
    if ($Update) { throw 'crator_build still differs from the lock after the update (see above).' }
    throw 'crator_build differs from the lock. It was not modified; bring it to the lock with -Update or repair it explicitly.'
}
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'crator_build has conflicting dependencies.' }
Write-Host "Verified crator_build: $prefix (Python 3.10.22 hc20f281_0_cpython)."
