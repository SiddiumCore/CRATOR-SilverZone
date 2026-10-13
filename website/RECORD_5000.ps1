# Prepared for Claude. Run only after the owner approves the all-core recording.
# No visible windows; isolated user data; loopback ports 18831, 18832 and 18788.
[CmdletBinding()]
param([switch]$OwnerApproved)
$ErrorActionPreference = 'Stop'
if (-not $OwnerApproved) { throw 'The 5,000-sheet all-core run needs owner approval. Re-run with -OwnerApproved only after approval.' }
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskPython = 'C:/Users/Siddh/.conda/envs/omr/python.exe'
$taskWork = Join-Path $PSScriptRoot '.test-runtime/visual-demo'
$taskLogs = Join-Path $PSScriptRoot '.test-runtime/record-5000-logs'
New-Item -ItemType Directory -Path $taskLogs -Force | Out-Null
Set-Location $taskRoot
$env:CRATOR_PYTHON = $taskPython
$env:CRATOR_GUIDE_WORK = $taskWork
$env:CRATOR_GUIDE_AGENT_PORT = '18831'
$env:CRATOR_GUIDE_VITE_PORT = '18832'
$env:CRATOR_DISABLE_UPDATER = '1'
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$taskProcesses = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()
function Invoke-QuietPython([string]$scriptArguments, [string]$label) {
    $taskProcess = Start-Process -FilePath $taskPython -ArgumentList $scriptArguments -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru `
      -RedirectStandardOutput (Join-Path $taskLogs "$label.out.txt") -RedirectStandardError (Join-Path $taskLogs "$label.err.txt")
    # Windows PowerShell reports ExitCode only if the process handle was opened before the process ends.
    $null = $taskProcess.Handle
    $taskProcess.PriorityClass = 'BelowNormal'
    $taskProcess.WaitForExit()
    if ($taskProcess.ExitCode -ne 0) { throw "$label failed. Read $taskLogs/$label.err.txt" }
}
try {
    foreach ($taskPort in 18831,18832) {
        if (Get-NetTCPConnection -LocalPort $taskPort -State Listen -ErrorAction SilentlyContinue) {
            throw "Port $taskPort is occupied. Stop the earlier test helper before starting this run."
        }
    }
    Invoke-QuietPython 'website/capture_demo.py' 'prepare-demo'
    Invoke-QuietPython 'website/make_batch.py --count 5000' 'generate-5000'
    $taskAgent = Start-Process -FilePath $taskPython -ArgumentList 'tools/guide/dev_agent.py --log-opens' -WorkingDirectory $taskRoot `
      -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskLogs 'agent.out.txt') -RedirectStandardError (Join-Path $taskLogs 'agent.err.txt')
    $taskAgent.PriorityClass = 'BelowNormal'
    $taskProcesses.Add($taskAgent)
    $taskVite = Start-Process -FilePath 'node' -ArgumentList 'node_modules/vite/bin/vite.js --port 18832 --strictPort --host 127.0.0.1' `
      -WorkingDirectory (Join-Path $taskRoot 'web') -WindowStyle Hidden -PassThru `
      -RedirectStandardOutput (Join-Path $taskLogs 'vite.out.txt') -RedirectStandardError (Join-Path $taskLogs 'vite.err.txt')
    $taskVite.PriorityClass = 'BelowNormal'
    $taskProcesses.Add($taskVite)
    $taskReady = $false
    for ($taskAttempt=0; $taskAttempt -lt 120; $taskAttempt++) {
        try {
            $taskAgentResponse = Invoke-WebRequest -Uri 'http://127.0.0.1:18831/api/design/schema' -UseBasicParsing -TimeoutSec 2
            $taskViteResponse = Invoke-WebRequest -Uri 'http://127.0.0.1:18832/' -UseBasicParsing -TimeoutSec 2
            if ($taskAgentResponse.StatusCode -eq 200 -and $taskViteResponse.StatusCode -eq 200) { $taskReady=$true; break }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (-not $taskReady) { throw 'The isolated app did not become ready. Read the agent/vite logs.' }
    Invoke-QuietPython 'website/record_videos.py workflow-5000' 'record-5000'
    Invoke-QuietPython 'website/check_recording_timing.py workflow' 'frame-timing'
    Write-Output 'Recording and cadence check passed. Claude must inspect chapter times, update chapters, then rebuild and run the website checks.'
} finally {
    foreach ($taskProcess in $taskProcesses) {
        if (-not $taskProcess.HasExited) { Stop-Process -Id $taskProcess.Id }
    }
}
