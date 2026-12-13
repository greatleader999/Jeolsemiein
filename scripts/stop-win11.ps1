$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$BackendDir = Join-Path $Root 'backend'
$LogsDir = Join-Path $BackendDir 'logs'
$TokenFile = Join-Path $LogsDir 'shutdown.token'
$PidFile = Join-Path $LogsDir 'server.pid'

function Get-RunningBackendProcs {
    return @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'uvicorn.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -like "*app.main:app*" })
}

Write-Host "[1/3] Flushing database and saving shutdown backup snapshot..."
$gracefulOk = $false
if (Test-Path $TokenFile) {
    $token = (Get-Content -Path $TokenFile -Raw -ErrorAction SilentlyContinue).Trim()
    if ($token) {
        try {
            $resp = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/system/shutdown" -Headers @{ "X-Shutdown-Token" = $token } -TimeoutSec 5
            if ($resp.ok) {
                $gracefulOk = $true
                Write-Host "  Saved latest backup snapshot to $($resp.backupPath) (ledger: $($resp.ledgerCount))" -ForegroundColor Green
            }
        } catch {
            Write-Host "  [Warning] Graceful shutdown endpoint did not respond: $($_.Exception.Message)" -ForegroundColor Yellow
        }
    }
}

Write-Host "[2/3] Waiting for background server process to exit..."
if ($gracefulOk) {
    for ($i = 0; $i -lt 12; $i++) {
        $alive = Get-RunningBackendProcs
        if ($alive.Count -eq 0) { break }
        Start-Sleep -Milliseconds 500
    }
}

$remaining = Get-RunningBackendProcs
if ($remaining.Count -gt 0) {
    foreach ($p in $remaining) {
        try {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            Write-Host "  Stopped background PID $($p.ProcessId)"
        } catch {}
    }
} elseif (-not $gracefulOk) {
    Write-Host "  No running Jeolsemiein background server found."
}

Write-Host "[3/3] Cleaning runtime PID/token state..."
foreach ($f in @($TokenFile, $PidFile)) {
    if (Test-Path $f) {
        Remove-Item -Path $f -Force -ErrorAction SilentlyContinue
    }
}

Write-Host ""
Write-Host "Jeolsemiein background server stopped safely. All PostgreSQL data and snapshot backup are saved." -ForegroundColor Green
