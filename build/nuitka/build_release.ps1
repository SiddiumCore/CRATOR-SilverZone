[CmdletBinding(DefaultParameterSetName = 'Test')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Test')][switch]$Test,
    [Parameter(Mandatory, ParameterSetName = 'Production')][switch]$Production,
    # Sign and package a build made with -Production -Unsigned (asks for the passphrase once).
    [Parameter(Mandatory, ParameterSetName = 'Sign')][string]$SignPending,
    [ValidateSet('free', 'paid')][string]$Entitlement = 'paid',
    [string]$Version,
    [string]$WorkDirectory = (Join-Path ([IO.Path]::GetTempPath()) 'CRATOR-nuitka'),
    [string]$EvidenceDirectory,
    [string]$ReleaseKeyFile,
    [string]$ReleaseKeyId,
    [switch]$Installer,
    # Production only: compile unattended and stop before signing.
    [Parameter(ParameterSetName = 'Production')][switch]$Unsigned,
    # Ship a changed launcher on purpose: installed copies then need the installer once (inspection U5).
    [switch]$NewLauncher
)
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
& (Join-Path $PSScriptRoot 'make_build_env.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Build environment verification failed.' }
$condaRoot = (& conda info --base | Out-String).Trim()
. (Join-Path $condaRoot 'shell/condabin/conda-hook.ps1')
conda activate crator_build
if ($LASTEXITCODE -ne 0) { throw 'Activating crator_build failed.' }
try {
    if ($PSCmdlet.ParameterSetName -eq 'Sign') {
        if (-not $ReleaseKeyFile) { throw 'Signing needs -ReleaseKeyFile.' }
        $arguments = @((Join-Path $repo 'tools/nuitka/release_build.py'), '--sign', $SignPending)
    } else {
        $arguments = @(
            (Join-Path $repo 'tools/nuitka/release_build.py'),
            '--mode', $PSCmdlet.ParameterSetName.ToLowerInvariant(), '--entitlement', $Entitlement,
            '--work', $WorkDirectory
        )
        if ($Unsigned) { $arguments += '--unsigned' }
    }
    if ($Version) { $arguments += @('--version', $Version) }
    if ($EvidenceDirectory) { $arguments += @('--evidence', $EvidenceDirectory) }
    if ($ReleaseKeyFile) { $arguments += @('--release-key', $ReleaseKeyFile) }
    if ($ReleaseKeyId) { $arguments += @('--release-kid', $ReleaseKeyId) }
    if ($Installer) { $arguments += '--installer' }
    if ($NewLauncher) { $arguments += '--new-launcher' }
    & (Join-Path $env:CONDA_PREFIX 'python.exe') @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Release build failed. See the timed step logs.' }
} finally {
    conda deactivate
}
