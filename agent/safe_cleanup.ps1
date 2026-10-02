param(
    [switch]$RemoveKnownTestOutputs
)

$ErrorActionPreference = "Stop"
$workspace = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$workspacePrefix = $workspace + [IO.Path]::DirectorySeparatorChar
$nodeModules = [IO.Path]::GetFullPath((Join-Path $workspace "web\node_modules"))
$protectedRoots = @(
    $nodeModules,
    [IO.Path]::GetFullPath((Join-Path $workspace "dist")),
    [IO.Path]::GetFullPath((Join-Path $workspace "macos\dist")),
    [IO.Path]::GetFullPath((Join-Path $workspace "macos\build")),
    [IO.Path]::GetFullPath((Join-Path $workspace "macos\access_export\runtime")),
    [IO.Path]::GetFullPath((Join-Path $workspace "macos\access_export\lib")),
    [IO.Path]::GetFullPath((Join-Path $workspace "macos\access_export\java\target")),
    [IO.Path]::GetFullPath((Join-Path $workspace ".git")),
    [IO.Path]::GetFullPath((Join-Path $workspace ".venv")),
    [IO.Path]::GetFullPath((Join-Path $workspace "venv"))
)
$removedBytes = 0L
$removedItems = 0

function Assert-WorkspacePath([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    if ($full -eq $workspace -or -not $full.StartsWith($workspacePrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing cleanup outside the CRATOR workspace: $full"
    }
    return $full
}

function Get-ItemBytes([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return 0L }
    $item = Get-Item -LiteralPath $Path -Force
    if (-not $item.PSIsContainer) { return [long]$item.Length }
    $sum = (Get-ChildItem -LiteralPath $Path -File -Recurse -Force -ErrorAction SilentlyContinue |
        Measure-Object -Property Length -Sum).Sum
    if ($null -eq $sum) { return 0L }
    return [long]$sum
}

function Test-ProtectedPath([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    foreach ($protectedRoot in $protectedRoots) {
        $protectedPrefix = $protectedRoot + [IO.Path]::DirectorySeparatorChar
        if ($full -eq $protectedRoot -or $full.StartsWith($protectedPrefix, [StringComparison]::OrdinalIgnoreCase)) {
            return $true
        }
    }
    return $false
}

function Remove-SafeItem([string]$Path) {
    $full = Assert-WorkspacePath $Path
    if (-not (Test-Path -LiteralPath $full)) { return }
    $script:removedBytes += Get-ItemBytes $full
    Remove-Item -LiteralPath $full -Recurse -Force
    $script:removedItems += 1
    Write-Host "  removed $($full.Substring($workspacePrefix.Length))"
}

Write-Host "CRATOR safe cleanup"
Write-Host "Workspace: $workspace"

$listener = Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    throw "CRATOR is listening on port 5757. Close it before cleanup/build so runtime files are not touched."
}

# PyInstaller recreates this directory on every release build.
Remove-SafeItem (Join-Path $workspace "build")

# ZIPs created on macOS may carry a redundant AppleDouble metadata tree. It is
# never source or a release artifact and can make later audits appear to contain
# duplicate files.
Remove-SafeItem (Join-Path $workspace "__MACOSX")
Remove-SafeItem (Join-Path $workspace "macos\dist\.DS_Store")
Remove-SafeItem (Join-Path $workspace "dist\.DS_Store")

# The broad upstream regression suite writes only to these deterministic sample
# paths. Keep deletion opt-in so ordinary cleanup never guesses about user output.
if ($RemoveKnownTestOutputs) {
    foreach ($relative in @("outputs\answer-key", "outputs\community", "outputs\src\tests")) {
        Remove-SafeItem (Join-Path $workspace $relative)
    }
}

# Remove only generated Python/test caches outside dependency, runtime, and
# release-artifact trees. In particular, never mutate a verified CRATOR.app.
$cacheDirectories = Get-ChildItem -LiteralPath $workspace -Directory -Recurse -Force -ErrorAction SilentlyContinue |
    Where-Object {
        $_.Name -in @("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "htmlcov") -and
        -not (Test-ProtectedPath $_.FullName)
    } |
    Sort-Object { $_.FullName.Length } -Descending
foreach ($directory in $cacheDirectories) {
    Remove-SafeItem $directory.FullName
}

# Finder metadata is never part of the Windows source/package. Preserve any
# metadata already sealed inside a protected Mac artifact; the Mac build and
# verifier own that tree.
$finderMetadata = Get-ChildItem -LiteralPath $workspace -File -Recurse -Force -ErrorAction SilentlyContinue |
    Where-Object {
        ($_.Name -eq ".DS_Store" -or $_.Name.StartsWith("._", [StringComparison]::Ordinal)) -and
        -not (Test-ProtectedPath $_.FullName)
    }
foreach ($metadataFile in $finderMetadata) {
    Remove-SafeItem $metadataFile.FullName
}

foreach ($relative in @("web\tsconfig.tsbuildinfo", ".coverage")) {
    Remove-SafeItem (Join-Path $workspace $relative)
}

# Local agent logs and their numbered rotations are generated runtime diagnostics.
$agentDirectory = Join-Path $workspace "agent"
Get-ChildItem -LiteralPath $agentDirectory -File -Filter "CRATOR.log*" -ErrorAction SilentlyContinue |
    ForEach-Object { Remove-SafeItem $_.FullName }

Write-Host ("Safe cleanup complete: {0} item(s), {1:N2} MB removed." -f $removedItems, ($removedBytes / 1MB))
Write-Host "Preserved Windows/Mac release artifacts, inputs, outputs, templates, configs, docs, samples, runtimes, and dependencies."
