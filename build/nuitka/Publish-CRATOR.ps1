# Publishes the CRATOR release build that Claude compiled:
#   1. signs it with your release key (asks for the passphrase once; nothing you type is shown or saved),
#   2. checks the signed copy (signature, hashes, and the app starts and passes its own integrity check),
#   3. waits for you to press Enter,
#   4. uploads it to GitHub (SiddiumCore/CRATOR-releases),
#   5. switches on the website download and deploys the website.
# Run: right-click this file > Run with PowerShell
#  or: powershell -ExecutionPolicy Bypass -File "D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch\build\nuitka\Publish-CRATOR.ps1"
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$site = Join-Path $repo 'website'
$key = Join-Path $env:USERPROFILE 'Documents\CRATOR-secrets\release-keys\rel-2026a.pem'
$releases = 'SiddiumCore/CRATOR-releases'
$python = 'C:\Users\Siddh\.conda\envs\omr\python.exe'
$wrangler = Join-Path $repo 'licensing\worker\node_modules\.bin\wrangler.cmd'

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

    Step "1/5  Sign CRATOR $version - type or paste your release-key passphrase and press Enter (it stays hidden)"
    $env:CRATOR_PUBLISHER = 'Eleway'
    & (Join-Path $repo 'build\nuitka\build_release.ps1') -SignPending $pending.FullName -ReleaseKeyFile $key -Installer
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'Signing or packaging failed (see above).' }
    $zip = Join-Path $repo "dist\nuitka\CRATOR-$version-win-x64.zip"
    $installer = Join-Path $repo "dist\installer\CRATOR-Setup-$version-win-x64.exe"
    $release = Join-Path $evidence 'release.json'
    foreach ($file in @($zip, $installer, "$installer.sha256", $release, "$release.sig")) {
        if (-not (Test-Path $file)) { Stop-Publish "Missing after signing: $file" }
    }

    Step '2/5  Check the signed copy'
    & $python (Join-Path $repo 'tools\release\publish_checks.py') verify --release $release --zip $zip --installer $installer --version $version
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'The signed files did not pass the checks.' }
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $listener.Start(); $port = $listener.LocalEndpoint.Port; $listener.Stop()
    Write-Host 'Starting the signed copy in a private test folder (about a minute)...'
    & $python (Join-Path $repo 'tools\nuitka\smoke_release.py') --zip $zip --version $version --port $port --evidence (Join-Path $evidence 'publish-smoke') | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Publish "The signed copy did not start cleanly. Details: $evidence\publish-smoke" }
    Write-Host 'The signed copy starts, its pages load and its integrity check says ok.' -ForegroundColor Green
    $hash = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [math]::Round((Get-Item $installer).Length / 1MB, 1)

    Step '3/5  Ready to publish'
    Write-Host "Installer: CRATOR-Setup-$version-win-x64.exe ($size MB)"
    Write-Host "SHA-256:   $hash"
    Read-Host 'Press Enter to upload it and switch on the website download (or close this window to stop)'

    Step '4/5  Upload to GitHub'
    if (-not (Test-Quiet { gh repo view $releases })) {
        & gh repo create $releases --public --add-readme --description 'CRATOR for Windows: installers and signed update files'
        if ($LASTEXITCODE -ne 0) { Stop-Publish "Could not create $releases on GitHub." }
    }
    $alias = Join-Path ([IO.Path]::GetTempPath()) "CRATOR-publish-$version"
    New-Item -ItemType Directory -Force $alias | Out-Null
    Copy-Item $zip (Join-Path $alias 'CRATOR.zip') -Force
    $notes = "CRATOR $version for Windows.`n`nDownload CRATOR-Setup-$version-win-x64.exe and start the free demo, or activate your licence key.`n`nAlready using CRATOR 2.0.0 on Windows? Close CRATOR, then run this installer once: CRATOR 2.0.0 cannot install this version by itself and asks you to. Your licence and settings stay. Later updates install from inside CRATOR again.`n`nInstaller SHA-256: $hash`n`nThe ZIP, release.json and release.json.sig files are used by CRATOR's own updater."
    & gh release create "v$version" $installer "$installer.sha256" $zip (Join-Path $alias 'CRATOR.zip') $release "$release.sig" `
        --repo $releases --title "CRATOR $version" --notes $notes --latest
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'The GitHub upload failed. The website was not changed.' }
    Remove-Item $alias -Recurse -Force
    $served = Join-Path ([IO.Path]::GetTempPath()) "CRATOR-served-release-$version.json"
    $same = $false
    foreach ($attempt in 1..10) {
        try {
            Invoke-WebRequest "https://github.com/$releases/releases/latest/download/release.json" -UseBasicParsing -OutFile $served
            $same = (Get-FileHash $served).Hash -eq (Get-FileHash $release).Hash
            if ($same) { break }
        } catch { }
        Start-Sleep -Seconds 3
    }
    Remove-Item $served -ErrorAction SilentlyContinue
    if (-not $same) { Stop-Publish 'GitHub does not serve the new release.json as the latest release yet. The website was not changed.' }
    Write-Host 'Uploaded. CRATOR updates now see this release.' -ForegroundColor Green

    Step '5/5  Switch on the website download'
    $url = "https://github.com/$releases/releases/download/v$version/CRATOR-Setup-$version-win-x64.exe"
    & $python (Join-Path $repo 'tools\release\publish_checks.py') website --config (Join-Path $site 'config.json') --url $url --sha256 $hash
    if ($LASTEXITCODE -ne 0) { Stop-Publish 'Could not update the website settings.' }
    Push-Location $site
    try {
        & npm.cmd run build:staging
        if ($LASTEXITCODE -ne 0) { Stop-Publish 'The website build failed. The live website was not changed.' }
        & npm.cmd test
        if ($LASTEXITCODE -ne 0) { Stop-Publish 'The website tests failed. The live website was not changed.' }
        & $wrangler deploy
        if ($LASTEXITCODE -ne 0) { Stop-Publish 'The website deploy failed.' }
    } finally { Pop-Location }
    $page = (Invoke-WebRequest 'https://crator.eleway.in/download/' -UseBasicParsing).Content
    if (-not $page.Contains($url)) { Stop-Publish 'The live Download page does not show the new installer link yet.' }

    Write-Host ''
    Write-Host "Done. CRATOR $version is published and the website download is on." -ForegroundColor Green
    Write-Host "Download page: https://crator.eleway.in/download/"
    Write-Host 'Tell Claude "published" so it can commit the website change and check everything.'
} catch {
    Stop-Publish "Unexpected error: $($_.Exception.Message)"
} finally {
    Remove-Item Env:CRATOR_PUBLISHER -ErrorAction SilentlyContinue
}
Read-Host 'Press Enter to close'
