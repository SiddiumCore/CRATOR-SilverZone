param(
    [Parameter(Mandatory = $true)]
    [string]$ZipPath,
    [Parameter(Mandatory = $true)]
    [string]$InputPath,
    [int]$ExpectedSheets = 2,
    [int]$ExpectedAnswerFields = 50,
    # Built-in Silverzone template: File + 62 template columns + Status, Review Notes, Folder, File Path.
    [string]$TemplateId = "silverzone-olympiad",
    [int]$ExpectedColumns = 67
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

function Stop-SmokeProcesses {
    # CRATOR.exe is a one-file build: the started process unpacks and runs the
    # app as a child, so stop the whole tree and anything running from the
    # smoke folder (the child keeps CRATOR.exe locked and port 5757 open).
    if ($process -and -not $process.HasExited) {
        & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
    }
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($process) { $process.WaitForExit(10000) | Out-Null }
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
        Add-FormField $form "templateId" $TemplateId
        Add-FormField $form "inputDirPath" $inputDir
        Add-FormField $form "outputDirPath" $outputDir
        # Access is optional and off by default; ask for it so its export is tested too.
        Add-FormField $form "outputFormats" "csv,xlsx,accdb"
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

    if ($status.templateId -ne $TemplateId) {
        throw "Packaged OMR used template '$($status.templateId)' instead of '$TemplateId'."
    }

    # Generic output contract (since the generic platform, October 2026):
    # <output>/<folder>.csv and .xlsx, Access only when asked for; columns
    # File, the template's columns, Status, Review Notes, Folder, File Path.
    $csvFile = Get-ChildItem -LiteralPath $outputDir -File -Filter "*.csv" | Select-Object -First 1
    $xlsxFile = Get-ChildItem -LiteralPath $outputDir -File -Filter "*.xlsx" | Select-Object -First 1
    $accessFile = Get-ChildItem -LiteralPath $outputDir -File -Filter "*.accdb" | Select-Object -First 1
    if (-not $csvFile) { throw "Packaged OMR did not create a CSV file." }
    if (-not $xlsxFile -or $xlsxFile.Length -le 0) { throw "Packaged OMR did not create a valid Excel file." }
    if (-not $accessFile -or $accessFile.Length -le 0) { throw "Packaged OMR did not create a valid Access file." }

    $rows = @(Import-Csv -LiteralPath $csvFile.FullName)
    if ($rows.Count -ne $ExpectedSheets) {
        throw "Expected $ExpectedSheets CSV rows, found $($rows.Count)."
    }
    $header = @($rows[0].PSObject.Properties | ForEach-Object { $_.Name })
    $columns = $header.Count
    if ($columns -ne $ExpectedColumns) { throw "Expected $ExpectedColumns CSV columns, found $columns." }
    if ($header[0] -ne "File") { throw "The first CSV column is '$($header[0])', not 'File'." }
    $tail = ($header[($columns - 4)..($columns - 1)]) -join "|"
    if ($tail -ne "Status|Review Notes|Folder|File Path") { throw "Unexpected last CSV columns: $tail" }

    $expectedNames = @("Input_1.jpeg", "Input_2.jpeg")
    $actualNames = @($rows | ForEach-Object { Split-Path -Leaf $_.File } | Sort-Object)
    if ($ExpectedSheets -eq 2 -and (Compare-Object $expectedNames $actualNames)) {
        throw "Packaged OMR CSV did not contain both expected sample images."
    }
    foreach ($row in $rows) {
        if ($row.Status -ne "OK") {
            throw "Expected status OK for $($row.File), found '$($row.Status)' ($($row.'Review Notes'))."
        }
        $answerCount = @($row.PSObject.Properties | Where-Object {
            $_.Name -match '^F\d{3}$' -and -not [string]::IsNullOrWhiteSpace([string]$_.Value)
        }).Count
        if ($answerCount -ne $ExpectedAnswerFields) {
            throw "Expected $ExpectedAnswerFields populated answer fields for $($row.File), found $answerCount."
        }
        foreach ($contactColumn in @("Parent_Name", "Mobile_No", "Email", "Whatsapp_Username")) {
            if (-not [string]::IsNullOrWhiteSpace([string]$row.$contactColumn)) {
                throw "Gemini-off smoke expected blank $contactColumn for $($row.File)."
            }
        }
    }

    [pscustomobject]@{
        Health = $health.status
        Version = $health.version
        SessionState = $status.state
        Template = $status.templateId
        CsvRows = $rows.Count
        CsvColumns = $columns
        StatusOk = $true
        AnswerFieldsPerSheet = $ExpectedAnswerFields
        ContactColumnsBlank = $true
        ExcelBytes = $xlsxFile.Length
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
    Stop-SmokeProcesses
    Remove-SmokeDirectory $tempRoot
}
