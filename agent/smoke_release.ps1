param(
    [Parameter(Mandatory = $true)]
    [string]$ZipPath,
    [Parameter(Mandatory = $true)]
    [string]$ExpectedVersion
)

$ErrorActionPreference = "Stop"
$zip = (Resolve-Path -LiteralPath $ZipPath).Path
$tempBase = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$tempRoot = Join-Path $tempBase ("CRATOR-smoke-" + [guid]::NewGuid().ToString("N"))
$process = $null

function Remove-SmokeDirectory([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    $leaf = Split-Path -Leaf $full
    if (-not $full.StartsWith($tempBase, [StringComparison]::OrdinalIgnoreCase) -or -not $leaf.StartsWith("CRATOR-smoke-")) {
        throw "Refusing to remove unexpected smoke path: $full"
    }
    if (Test-Path -LiteralPath $full) {
        $deadline = [DateTime]::UtcNow.AddSeconds(15)
        while ($true) {
            try {
                Remove-Item -LiteralPath $full -Recurse -Force
                break
            } catch [System.UnauthorizedAccessException] {
                if ([DateTime]::UtcNow -ge $deadline) { throw }
                Start-Sleep -Milliseconds 500
            }
        }
    }
}

try {
    if (Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue) {
        throw "Port 5757 is already in use. Close CRATOR before the packaged smoke test."
    }
    Get-ChildItem -LiteralPath $tempBase -Directory -Filter "CRATOR-smoke-*" -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -cmatch '^CRATOR-smoke-[0-9a-f]{32}$' } |
        ForEach-Object { Remove-SmokeDirectory $_.FullName }
    New-Item -ItemType Directory -Path $tempRoot | Out-Null
    Expand-Archive -LiteralPath $zip -DestinationPath $tempRoot
    $exe = Join-Path $tempRoot "CRATOR.exe"

    # Self-test of both packaged executables (src/utils/self_test.py): every bundled module imports,
    # reportlab barcodes and fonts, designer layout/PDF/raster with barcodes read back, Excel, zxing,
    # pdfium, ICR and offline handwriting models. Catches modules a frozen build can miss.
    $selfTests = @()
    foreach ($target in @(@{ Name = "agent"; Exe = $exe }, @{ Name = "runner"; Exe = (Join-Path $tempRoot "CRATOR_Files\CRATORRunner.exe") })) {
        $report = Join-Path $tempRoot ("selftest_" + $target.Name + ".json")
        $run = Start-Process -FilePath $target.Exe -ArgumentList @("--self-test", "`"$report`"") -WorkingDirectory $tempRoot -WindowStyle Hidden -PassThru -Wait
        if (-not (Test-Path -LiteralPath $report)) {
            throw "Packaged $($target.Name) self-test wrote no report (exit code $($run.ExitCode))."
        }
        $result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
        $failed = @($result.checks | Where-Object { -not $_.ok })
        if ($run.ExitCode -ne 0 -or -not $result.ok -or $failed.Count -gt 0) {
            throw ("Packaged $($target.Name) self-test failed: " + (($failed | ForEach-Object { "$($_.check): $($_.detail)" }) -join " | "))
        }
        $selfTests += "$($target.Name) $(@($result.checks).Count) checks"
    }

    $process = Start-Process -FilePath $exe -WorkingDirectory $tempRoot -WindowStyle Hidden -PassThru

    $health = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    while ([DateTime]::UtcNow -lt $deadline) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:5757/health" -TimeoutSec 2
            if ($health.status -eq "ok") { break }
        } catch {
            Start-Sleep -Milliseconds 750
        }
    }
    if ($null -eq $health -or $health.status -ne "ok") {
        throw "Packaged CRATOR did not become healthy within 90 seconds."
    }
    if ($health.appId -ne "crator-omr" -or $health.version -ne $ExpectedVersion) {
        throw "Health identity/version mismatch: $($health.appId) $($health.version)"
    }

    $updater = Invoke-RestMethod -Uri "http://127.0.0.1:5757/updater/status" -TimeoutSec 5
    $gemini = Invoke-RestMethod -Uri "http://127.0.0.1:5757/gemini/settings" -TimeoutSec 5
    $ui = Invoke-WebRequest -Uri "http://127.0.0.1:5757/" -UseBasicParsing -TimeoutSec 5
    $openApi = Invoke-RestMethod -Uri "http://127.0.0.1:5757/openapi.json" -TimeoutSec 5
    $requiredRoutes = @("/updater/status", "/updater/check", "/updater/install", "/shutdown")
    $routeNames = @($openApi.paths.PSObject.Properties.Name)
    $missingRoutes = @($requiredRoutes | Where-Object { $_ -notin $routeNames })
    if ($missingRoutes.Count -gt 0) {
        throw "Packaged OpenAPI is missing: $($missingRoutes -join ', ')"
    }
    if (-not $updater.packaged -or $updater.currentVersion -ne $ExpectedVersion) {
        throw "Packaged updater status is incorrect."
    }
    if ($ui.StatusCode -ne 200) {
        throw "Packaged UI did not return HTTP 200."
    }
    $jsMatch = [regex]::Match($ui.Content, 'src="\./(?<path>assets/index-[A-Za-z0-9_-]+\.js)"')
    $cssMatch = [regex]::Match($ui.Content, 'href="\./(?<path>assets/index-[A-Za-z0-9_-]+\.css)"')
    if (-not $jsMatch.Success -or -not $cssMatch.Success) {
        throw "Packaged UI HTML did not declare hashed production JS and CSS assets."
    }
    $jsAsset = Invoke-WebRequest -Uri ("http://127.0.0.1:5757/" + $jsMatch.Groups['path'].Value) -UseBasicParsing -TimeoutSec 10
    $cssAsset = Invoke-WebRequest -Uri ("http://127.0.0.1:5757/" + $cssMatch.Groups['path'].Value) -UseBasicParsing -TimeoutSec 10
    if ($jsAsset.StatusCode -ne 200 -or $cssAsset.StatusCode -ne 200 -or
        [string]::IsNullOrWhiteSpace($jsAsset.Content) -or [string]::IsNullOrWhiteSpace($cssAsset.Content)) {
        throw "Packaged UI production assets were not served correctly."
    }

    [pscustomobject]@{
        Health = $health.status
        AppId = $health.appId
        Version = $health.version
        UiStatus = $ui.StatusCode
        UpdaterPackaged = $updater.packaged
        UpdaterState = $updater.state
        GeminiConfigured = $gemini.configured
        GeminiModel = $gemini.model
        RequiredRoutesPresent = $true
        SelfTests = ($selfTests -join "; ")
    } | Format-List

    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:5757/shutdown" -TimeoutSec 5 | Out-Null
    $releaseDeadline = [DateTime]::UtcNow.AddSeconds(30)
    while ([DateTime]::UtcNow -lt $releaseDeadline) {
        if (-not (Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 500
    }
    if (Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue) {
        throw "Packaged CRATOR did not release port 5757 after shutdown."
    }
} finally {
    # CRATOR.exe is a one-file build: the started process runs the app as a child, so stop the
    # whole tree and anything still running from the smoke folder (it keeps files and port 5757).
    if ($process -and -not $process.HasExited) {
        & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
    }
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($process) {
        $process.WaitForExit(10000) | Out-Null
    }
    Remove-SmokeDirectory $tempRoot
}
