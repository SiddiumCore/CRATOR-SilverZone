# Publishes the in-house (SilverZone) CRATOR release build that Claude compiled:
#   1. signs it with your release key (asks for the passphrase once; nothing you type is shown or saved),
#   2. checks the signed copy (signature, hashes, and the app starts and its pages load),
#   3. waits for you to press Enter,
#   4. uploads it to the private GitHub repository SiddiumCore/CRATOR-SilverZone.
# It never touches the CRATOR product feed (SiddiumCore/CRATOR-releases) or the website.
# Company PCs update from inside CRATOR only while that repository is public (see the end).
# Run: right-click this file > Run with PowerShell
#  or: powershell -ExecutionPolicy Bypass -File "D:\AI_Models\OMR_SILVERZONE\OMR_launch\build\nuitka\Publish-CRATOR.ps1"
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$key = Join-Path $env:USERPROFILE 'Documents\CRATOR-secrets\release-keys\rel-2026a.pem'
$releases = 'SiddiumCore/CRATOR-SilverZone'
$python = 'C:\Users\Siddh\.conda\envs\omr\python.exe'

function Step([string]$text) { Write-Host ''; Write-Host "== $text" -ForegroundColor Cyan }
function Test-Quiet([scriptblock]$command) {
    # Windows PowerShell turns a silenced program's error text (e.g. "release not found") into a fatal error
    # under 'Stop', so these checks run under 'Continue' and look only at the exit code.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $command *> $null } finally { $ErrorActionPreference = $previous }
    return $LASTEXITCODE -eq 0
}
function Stop-Publish([string]$text) {
    Write-Host ''
    Write-Host "STOPPED: $text" -ForegroundColor Red
    Write-Host 'Nothing after this point was published. Tell Claude what this window says.'
    Read-Host 'Press Enter to close'
    exit 1
}

try {
    if (-not (Test-Path $key)) { Stop-Publish "The release key is not at $key" }
    $pending = Get-ChildItem (Join-Path $repo 'dist\nuitka') -Recurse -Filter 'pending-signature.json' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $pending) { Stop-Publish 'No unsigned release build was found. Ask Claude to build it first.' }
    $state = Get-Content $pending.FullName -Raw | ConvertFrom-Json
    $version = $state.version
    $evidence = $pending.DirectoryName
    if (-not (Test-Quiet { gh auth status })) { Stop-Publish 'GitHub is not signed in on this PC (gh auth login).' }
    if (Test-Quiet { gh release view "v$version" --repo $releases }) {
        Stop-Publish "CRATOR $version is already published on GitHub. A new version number is needed."
    }

    Write-Host "CRATOR $version, build $($state.build)" -ForegroundColor Green

    Step "1/4  Sign CRATOR $version - type or paste your release-key passphrase and press Enter (it stays hidden)"
    $env:CRATOR_PUBLISHER = 'Eleway'
    & (Join-Path $repo 'build\nuitka\build_release.ps1') -SignPending $pending.FullName -ReleaseKeyFile $key -Installer
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'Signing or packaging failed (see above).' }
    $zip = Join-Path $repo "dist\nuitka\CRATOR-$version-win-x64.zip"
    $installer = Join-Path $repo "dist\installer\CRATOR-Setup-$version-win-x64.exe"
    $release = Join-Path $evidence 'release.json'
    foreach ($file in @($zip, $installer, "$installer.sha256", $release, "$release.sig")) {
        if (-not (Test-Path $file)) { Stop-Publish "Missing after signing: $file" }
    }

    Step '2/4  Check the signed copy'
    & $python (Join-Path $repo 'tools\release\publish_checks.py') verify --release $release --zip $zip --installer $installer --version $version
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
    Read-Host 'Press Enter to upload it (or close this window to stop)'

    Step '4/4  Upload to GitHub'
    if (-not (Test-Quiet { gh repo view $releases })) { Stop-Publish "$releases is not reachable with this GitHub sign-in." }
    $alias = Join-Path ([IO.Path]::GetTempPath()) "CRATOR-publish-$version"
    New-Item -ItemType Directory -Force $alias | Out-Null
    Copy-Item $zip (Join-Path $alias 'CRATOR.zip') -Force
    $notes = "CRATOR $version, in-house (SilverZone) edition, for Windows. No licence key is needed.`n`nNew PC: run CRATOR-Setup-$version-win-x64.exe. Installed PCs update from inside CRATOR (Check for updates, in the sidebar under the version number) while this repository is public.`n`nInstaller SHA-256: $hash`n`nThe ZIP, release.json and release.json.sig files are used by CRATOR's own updater."
    & gh release create "v$version" $installer "$installer.sha256" $zip (Join-Path $alias 'CRATOR.zip') $release "$release.sig" `
        --repo $releases --title "CRATOR $version" --notes $notes --latest
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'The GitHub upload failed.' }
    Remove-Item $alias -Recurse -Force
    # The repository is usually private, so check through the signed-in GitHub CLI instead of the public link.
    $served = Join-Path ([IO.Path]::GetTempPath()) "CRATOR-served-release-$version"
    Remove-Item $served -Recurse -Force -ErrorAction SilentlyContinue
    & gh release download "v$version" --repo $releases --pattern 'release.json' --dir $served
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
}
Read-Host 'Press Enter to close'
