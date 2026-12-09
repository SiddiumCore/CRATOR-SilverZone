# Publishes the in-house (SilverZone) CRATOR release build that Claude compiled:
#   1. signs it with your release key (asks for the passphrase once; nothing you type is shown or saved),
#   2. checks the signed copy (signature, hashes, and the app starts and its pages load),
#   3. waits for you to press Enter,
#   4. uploads it to the private GitHub repository SiddiumCore/CRATOR-SilverZone.
# It never touches the CRATOR product feed (SiddiumCore/CRATOR-releases) or the website.
# Company PCs update from inside CRATOR only while that repository is public (see the end).
# Run: right-click this file > Run with PowerShell
#  or: powershell -ExecutionPolicy Bypass -File "D:\AI_Models\OMR_SILVERZONE\OMR_launch\build\nuitka\Publish-CRATOR.ps1"
# Unattended (the owner asleep, 9 December 2026): add -Unattended. Then nothing is asked and nothing waits for Enter (also
# not on success or failure); the passphrase comes from the user environment variable CRATOR_Signing (required) and only
# the signing step's process gets it; everything this window shows is also written to publish-unattended-<time>.log next
# to the build's evidence (the passphrase is never written there). Every check below runs the same way.
param(
    [switch]$Unattended
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$key = Join-Path $env:USERPROFILE 'Documents\CRATOR-secrets\release-keys\rel-2026a.pem'
$releases = 'SiddiumCore/CRATOR-SilverZone'
$python = 'C:\Users\Siddh\.conda\envs\omr\python.exe'
$secret = $null
$log = $null

function Step([string]$text) { Write-Host ''; Write-Host "== $text" -ForegroundColor Cyan }
function Test-Quiet([scriptblock]$command) {
    # Windows PowerShell turns a silenced program's error text (e.g. "release not found") into a fatal error
    # under 'Stop', so these checks run under 'Continue' and look only at the exit code.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $command *> $null } finally { $ErrorActionPreference = $previous }
    return $LASTEXITCODE -eq 0
}
function Invoke-Logged([scriptblock]$command) {
    # Unattended only: a program's output and errors pass through this window, so the log (a transcript) holds them too.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $command 2>&1 | ForEach-Object { "$_" } | Out-Host } finally { $ErrorActionPreference = $previous }
}
function Close-Log {
    if (-not $Unattended -or -not $log) { return }
    try { Stop-Transcript | Out-Null } catch { }
    # The passphrase is never written to the log; should a program ever print it, it is taken out here.
    if ($secret -and (Test-Path $log)) {
        $text = [IO.File]::ReadAllText($log)
        if ($text.Contains($secret)) { [IO.File]::WriteAllText($log, $text.Replace($secret, '[passphrase removed]')) }
    }
}
function Stop-Publish([string]$text) {
    Write-Host ''
    Write-Host "STOPPED: $text" -ForegroundColor Red
    Write-Host 'Nothing after this point was published. Tell Claude what this window says.'
    if ($Unattended) {
        Close-Log
    } else {
        Read-Host 'Press Enter to close'
    }
    exit 1
}

try {
    if ($Unattended) {
        # This process's copy first, then the one saved for the user (a window opened before it was saved lacks it).
        $secret = $env:CRATOR_Signing
        if (-not $secret) { $secret = [Environment]::GetEnvironmentVariable('CRATOR_Signing', 'User') }
        Remove-Item Env:CRATOR_Signing -ErrorAction SilentlyContinue  # only the signing step's process gets it
        $logFolder = Join-Path $repo 'dist\nuitka'
        New-Item -ItemType Directory -Force $logFolder | Out-Null
        $log = Join-Path $logFolder ('publish-unattended-{0:yyyyMMdd-HHmmss}.log' -f (Get-Date))
        Start-Transcript -Path $log | Out-Null
        Write-Host 'Unattended: nothing is asked and nothing waits; this log is kept next to the build''s evidence.'
        if (-not $secret) { Stop-Publish 'Unattended publishing needs the release-key passphrase in the user environment variable CRATOR_Signing, and it is not set.' }
    }
    if (-not (Test-Path $key)) { Stop-Publish "The release key is not at $key" }
    $pending = Get-ChildItem (Join-Path $repo 'dist\nuitka') -Recurse -Filter 'pending-signature.json' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $pending) { Stop-Publish 'No unsigned release build was found. Ask Claude to build it first.' }
    $state = Get-Content $pending.FullName -Raw | ConvertFrom-Json
    $version = $state.version
    $evidence = $pending.DirectoryName
    if ($Unattended) {
        # The log goes next to the build's evidence from here on.
        Stop-Transcript | Out-Null
        $moved = Join-Path $evidence (Split-Path $log -Leaf)
        Move-Item $log $moved -Force
        $log = $moved
        Start-Transcript -Path $log -Append | Out-Null
    }
    if (-not (Test-Quiet { gh auth status })) { Stop-Publish 'GitHub is not signed in on this PC (gh auth login).' }
    if (Test-Quiet { gh release view "v$version" --repo $releases }) {
        Stop-Publish "CRATOR $version is already published on GitHub. A new version number is needed."
    }

    Write-Host "CRATOR $version, build $($state.build)" -ForegroundColor Green

    if ($Unattended) {
        Step "1/4  Sign CRATOR $version with the passphrase saved in CRATOR_Signing"
    } else {
        Step "1/4  Sign CRATOR $version - type or paste your release-key passphrase and press Enter (it stays hidden)"
    }
    $env:CRATOR_PUBLISHER = 'Eleway'
    if ($Unattended) { $env:CRATOR_Signing = $secret }
    try {
        if ($Unattended) {
            # A child PowerShell: in this one, 2>&1 would turn the first warning a program prints on stderr (conda, Python,
            # ISCC) into a fatal error under build_release.ps1's 'Stop'. The child gets CRATOR_Signing from this process.
            Invoke-Logged { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'build\nuitka\build_release.ps1') -SignPending $pending.FullName -ReleaseKeyFile $key -Installer }
        } else {
            & (Join-Path $repo 'build\nuitka\build_release.ps1') -SignPending $pending.FullName -ReleaseKeyFile $key -Installer
        }
    } finally {
        if ($Unattended) { Remove-Item Env:CRATOR_Signing -ErrorAction SilentlyContinue }
    }
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'Signing or packaging failed (see above).' }
    $zip = Join-Path $repo "dist\nuitka\CRATOR-$version-win-x64.zip"
    $installer = Join-Path $repo "dist\installer\CRATOR-Setup-$version-win-x64.exe"
    $release = Join-Path $evidence 'release.json'
    foreach ($file in @($zip, $installer, "$installer.sha256", $release, "$release.sig")) {
        if (-not (Test-Path $file)) { Stop-Publish "Missing after signing: $file" }
    }

    Step '2/4  Check the signed copy'
    if ($Unattended) {
        Invoke-Logged { & $python (Join-Path $repo 'tools\release\publish_checks.py') verify --release $release --zip $zip --installer $installer --version $version }
    } else {
        & $python (Join-Path $repo 'tools\release\publish_checks.py') verify --release $release --zip $zip --installer $installer --version $version
    }
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'The signed files did not pass the checks.' }
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start(); $port = $listener.LocalEndpoint.Port; $listener.Stop()
    Write-Host 'Starting the signed copy in a private test folder (about a minute)...'
    & $python (Join-Path $repo 'tools\nuitka\smoke_release.py') --zip $zip --version $version --port $port --evidence (Join-Path $evidence 'publish-smoke') | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Publish "The signed copy did not start cleanly. Details: $evidence\publish-smoke" }
    Write-Host 'The signed copy starts and its pages load.' -ForegroundColor Green
    $hash = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [math]::Round((Get-Item $installer).Length / 1MB, 1)

    Step '3/4  Ready to publish'
    Write-Host "Installer: CRATOR-Setup-$version-win-x64.exe ($size MB)"
    Write-Host "SHA-256:   $hash"
    if ($Unattended) {
        Write-Host 'Unattended: uploading without waiting for Enter.'
    } else {
        Read-Host 'Press Enter to upload it (or close this window to stop)'
    }

    Step '4/4  Upload to GitHub'
    if (-not (Test-Quiet { gh repo view $releases })) { Stop-Publish "$releases is not reachable with this GitHub sign-in." }
    $alias = Join-Path ([IO.Path]::GetTempPath()) "CRATOR-publish-$version"
    New-Item -ItemType Directory -Force $alias | Out-Null
    Copy-Item $zip (Join-Path $alias 'CRATOR.zip') -Force
    $notes = "CRATOR $version, in-house (SilverZone) edition, for Windows. No licence key is needed.`n`nNew PC: run CRATOR-Setup-$version-win-x64.exe. Installed PCs update from inside CRATOR (Check for updates, in the sidebar under the version number) while this repository is public.`n`nInstaller SHA-256: $hash`n`nThe ZIP, release.json and release.json.sig files are used by CRATOR's own updater."
    if ($Unattended) {
        Invoke-Logged {
            & gh release create "v$version" $installer "$installer.sha256" $zip (Join-Path $alias 'CRATOR.zip') $release "$release.sig" `
                --repo $releases --title "CRATOR $version" --notes $notes --latest
        }
    } else {
        & gh release create "v$version" $installer "$installer.sha256" $zip (Join-Path $alias 'CRATOR.zip') $release "$release.sig" `
            --repo $releases --title "CRATOR $version" --notes $notes --latest
    }
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'The GitHub upload failed.' }
    Remove-Item $alias -Recurse -Force
    # The repository is usually private, so check through the signed-in GitHub CLI instead of the public link.
    $served = Join-Path ([IO.Path]::GetTempPath()) "CRATOR-served-release-$version"
    Remove-Item $served -Recurse -Force -ErrorAction SilentlyContinue
    if ($Unattended) {
        Invoke-Logged { & gh release download "v$version" --repo $releases --pattern 'release.json' --dir $served }
    } else {
        & gh release download "v$version" --repo $releases --pattern 'release.json' --dir $served
    }
    $same = ($LASTEXITCODE -eq 0) -and ((Get-FileHash (Join-Path $served 'release.json')).Hash -eq (Get-FileHash $release).Hash)
    Remove-Item $served -Recurse -Force -ErrorAction SilentlyContinue
    if (-not $same) { Stop-Publish 'GitHub does not hold the new release.json yet.' }
    Write-Host 'Uploaded.' -ForegroundColor Green

    Write-Host ''
    Write-Host "Done. CRATOR $version (in-house edition) is in $releases." -ForegroundColor Green
    Write-Host 'To update the company PCs:'
    Write-Host "  1. gh repo edit $releases --visibility public --accept-visibility-change-consequences"
    Write-Host '  2. On each PC: in CRATOR''s sidebar, under the version number at the bottom: Check for updates, then install.'
    Write-Host "  3. gh repo edit $releases --visibility private --accept-visibility-change-consequences"
    Write-Host 'A new PC: copy the installer from the release page and run it.'
} catch {
    Stop-Publish "Unexpected error: $($_.Exception.Message)"
} finally {
    Remove-Item Env:CRATOR_PUBLISHER -ErrorAction SilentlyContinue
    if ($Unattended) { Remove-Item Env:CRATOR_Signing -ErrorAction SilentlyContinue }
}
if ($Unattended) {
    Close-Log
    exit 0
}
Read-Host 'Press Enter to close'
