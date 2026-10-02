param(
    [Parameter(Mandatory = $true)]
    [string]$ZipPath,
    [Parameter(Mandatory = $true)]
    [string]$InputPath,
    [int]$ExpectedSheets = 2,
    [int]$ExpectedAnswerFields = 50
)

$ErrorActionPreference = "Stop"
$zip = (Resolve-Path -LiteralPath $ZipPath).Path
$inputDir = (Resolve-Path -LiteralPath $InputPath).Path
$tempBase = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$tempRoot = Join-Path $tempBase ("CRATOR-omr-smoke-" + [guid]::NewGuid().ToString("N"))
$outputDir = Join-Path $tempRoot "release-output"
$process = $null

function Remove-SmokeDirectory([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    $leaf = Split-Path -Leaf $full
    if (-not $full.StartsWith($tempBase, [StringComparison]::OrdinalIgnoreCase) -or
        $leaf -cnotmatch '^CRATOR-omr-smoke-[0-9a-f]{32}$') {
        throw "Refusing to remove unexpected OMR smoke path: $full"
    }
    if (-not (Test-Path -LiteralPath $full)) { return }

    $deadline = [DateTime]::UtcNow.AddSeconds(20)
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

function Wait-ForHealth {
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    while ([DateTime]::UtcNow -lt $deadline) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:5757/health" -TimeoutSec 2
            if ($health.status -eq "ok") { return $health }
        } catch {
            Start-Sleep -Milliseconds 750
        }
    }
    throw "Packaged CRATOR did not become healthy within 90 seconds."
}

function Add-FormField(
    [System.Net.Http.MultipartFormDataContent]$Form,
    [string]$Name,
    [string]$Value
) {
    $Form.Add([System.Net.Http.StringContent]::new($Value), $Name)
}

try {
    if (Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue) {
        throw "Port 5757 is already in use. Close CRATOR before the packaged OMR smoke test."
    }

    Get-ChildItem -LiteralPath $tempBase -Directory -Filter "CRATOR-omr-smoke-*" -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -cmatch '^CRATOR-omr-smoke-[0-9a-f]{32}$' } |
        ForEach-Object { Remove-SmokeDirectory $_.FullName }

    New-Item -ItemType Directory -Path $tempRoot | Out-Null
    New-Item -ItemType Directory -Path $outputDir | Out-Null
    Expand-Archive -LiteralPath $zip -DestinationPath $tempRoot

    $exe = Join-Path $tempRoot "CRATOR.exe"
    $process = Start-Process -FilePath $exe -WorkingDirectory $tempRoot -WindowStyle Hidden -PassThru
    $health = Wait-ForHealth

    $session = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:5757/session" -TimeoutSec 10
    if (-not $session.sessionId) { throw "The packaged agent did not create a session." }

    Add-Type -AssemblyName System.Net.Http
    $client = [System.Net.Http.HttpClient]::new()
    $form = [System.Net.Http.MultipartFormDataContent]::new()
    try {
        Add-FormField $form "inputDirPath" $inputDir
        Add-FormField $form "outputDirPath" $outputDir
        Add-FormField $form "numThreads" "2"
        Add-FormField $form "setLayout" "false"
        Add-FormField $form "extractContactInfo" "false"
        Add-FormField $form "contactInfoOnly" "false"
        Add-FormField $form "reserveForJpg" "false"

        $runUri = "http://127.0.0.1:5757/session/$($session.sessionId)/run"
        $response = $client.PostAsync($runUri, $form).GetAwaiter().GetResult()
        $responseBody = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        if (-not $response.IsSuccessStatusCode) {
            throw "Packaged OMR start failed ($([int]$response.StatusCode)): $responseBody"
        }
    } finally {
        $form.Dispose()
        $client.Dispose()
    }

    $status = $null
    $deadline = [DateTime]::UtcNow.AddMinutes(5)
    while ([DateTime]::UtcNow -lt $deadline) {
        $status = Invoke-RestMethod -Uri "http://127.0.0.1:5757/session/$($session.sessionId)/status" -TimeoutSec 5
        if ($status.state -in @("done", "error", "stopped")) { break }
        Start-Sleep -Seconds 1
    }
    if ($null -eq $status -or $status.state -ne "done") {
        throw "Packaged OMR did not finish successfully. Final state: $($status.state)"
    }

    $csvFile = Get-ChildItem -LiteralPath $outputDir -File -Filter "*.csv" | Select-Object -First 1
    $accessFile = Get-ChildItem -LiteralPath $outputDir -File -Filter "*.accdb" | Select-Object -First 1
    if (-not $csvFile) { throw "Packaged OMR did not create a CSV file." }
    if (-not $accessFile -or $accessFile.Length -le 0) { throw "Packaged OMR did not create a valid Access file." }

    $rows = @(Import-Csv -LiteralPath $csvFile.FullName)
    if ($rows.Count -ne $ExpectedSheets) {
        throw "Expected $ExpectedSheets CSV rows, found $($rows.Count)."
    }
    $columns = @($rows[0].PSObject.Properties).Count
    if ($columns -ne 65) { throw "Expected 65 CSV columns, found $columns." }

    $expectedNames = @("Input_1.jpeg", "Input_2.jpeg")
    $actualNames = @($rows | ForEach-Object { Split-Path -Leaf $_.FILENM } | Sort-Object)
    if ($ExpectedSheets -eq 2 -and (Compare-Object $expectedNames $actualNames)) {
        throw "Packaged OMR CSV did not contain both expected sample images."
    }
    foreach ($row in $rows) {
        if ($row.'Template Used' -ne "Main") {
            throw "Packaged OMR selected an unexpected template for $($row.FILENM): $($row.'Template Used')"
        }
        $answerCount = @($row.PSObject.Properties | Where-Object {
            $_.Name -match '^F\d{3}$' -and -not [string]::IsNullOrWhiteSpace([string]$_.Value)
        }).Count
        if ($answerCount -ne $ExpectedAnswerFields) {
            throw "Expected $ExpectedAnswerFields populated answer fields for $($row.FILENM), found $answerCount."
        }
        foreach ($contactColumn in @("Parent_Name", "Mobile_No", "Email", "Whatsapp_Username")) {
            if (-not [string]::IsNullOrWhiteSpace([string]$row.$contactColumn)) {
                throw "Gemini-off smoke expected blank $contactColumn for $($row.FILENM)."
            }
        }
    }

    [pscustomobject]@{
        Health = $health.status
        SessionState = $status.state
        CsvRows = $rows.Count
        CsvColumns = $columns
        Templates = (($rows.'Template Used' | Sort-Object -Unique) -join ", ")
        AnswerFieldsPerSheet = $ExpectedAnswerFields
        ContactColumnsBlank = $true
        AccessBytes = $accessFile.Length
    } | Format-List

    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:5757/shutdown" -TimeoutSec 5 | Out-Null
    $releaseDeadline = [DateTime]::UtcNow.AddSeconds(30)
    while ([DateTime]::UtcNow -lt $releaseDeadline) {
        if (-not (Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 500
    }
    if (Get-NetTCPConnection -LocalPort 5757 -State Listen -ErrorAction SilentlyContinue) {
        throw "Packaged CRATOR did not release port 5757 after the OMR smoke test."
    }
} finally {
    if ($process -and -not $process.HasExited) {
        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    }
    if ($process) { $process.WaitForExit(10000) | Out-Null }
    Remove-SmokeDirectory $tempRoot
}
