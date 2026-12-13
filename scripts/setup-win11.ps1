$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$BackendDir = Join-Path $Root 'backend'
$FrontendDir = Join-Path $Root 'frontend'
$FrontendDist = Join-Path $FrontendDir 'dist'
$EnvFile = Join-Path $Root '.env'
$EnvExample = Join-Path $Root '.env.example'

Write-Host "[1/6] Checking .env configuration..."
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
}

# 2. Check Python 3.12+
Write-Host "[2/6] Checking Python..."
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Installing Python 3.12 via winget..."
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agr
        $env:PATH = "$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts;$env:PATH"
    } else {
        throw "Python 3.12 is required. Install from https://www.python.org/downloads/"
    }
}

# 3. Check PostgreSQL 16 (Non-Docker Windows 11)
Write-Host "[3/6] Checking PostgreSQL..."
function Find-Psql {
    $cmd = Get-Command psql -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending
    if ($candidates) { return $candidates[0].FullName }
    return $null
}

$psqlExe = Find-Psql
if (-not $psqlExe) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Installing PostgreSQL 16 via winget..."
        winget install -e --id PostgreSQL.PostgreSQL.16 --accept-source-agreements --accept-package-agreements
        $psqlExe = Find-Psql
    }
    if (-not $psqlExe) {
        Start-Process "https://www.postgresql.org/download/windows/"
        throw "PostgreSQL 16 not found. Install PostgreSQL and re-run Start_Jeolsemiein_Win11.bat."
    }
}

# Ensure PostgreSQL Windows service is running
$pgService = Get-Service -Name "postgresql*" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pgService -and $pgService.Status -ne 'Running') {
    Write-Host "Starting service $($pgService.Name)..."
    Start-Service $pgService.Name
}

# Create DB & role idempotently if needed
$env:PGPASSWORD = if ($env:PGPASSWORD) { $env:PGPASSWORD } else { "jeolsemiein2026" }
$testAppUser = & $psqlExe -U jeolsemiein -h localhost -d jeolsemiein -tAc "SELECT 1;" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Provisioning PostgreSQL role/database 'jeolsemiein'..."
    $superPw = Read-Host "Enter your local PostgreSQL 'postgres' superuser password (only needed once)" -AsSecureString
    $plainPw = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($superPw))
    $env:PGPASSWORD = $plainPw
    $roleExists = & $psqlExe -U postgres -h localhost -tAc "SELECT 1 FROM pg_roles WHERE rolname='jeolsemiein';"
    if ($roleExists -ne "1") {
        & $psqlExe -U postgres -h localhost -c "CREATE USER jeolsemiein WITH PASSWORD 'jeolsemiein2026';"
    }
    $dbExists = & $psqlExe -U postgres -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='jeolsemiein';"
    if ($dbExists -ne "1") {
        & $psqlExe -U postgres -h localhost -c "CREATE DATABASE jeolsemiein OWNER jeolsemiein;"
    }
    $env:PGPASSWORD = ""
}

# 4. Frontend dist check
Write-Host "[4/6] Checking frontend bundle..."
if (-not (Test-Path (Join-Path $FrontendDist 'index.html'))) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw "frontend/dist is missing and Node.js is not installed."
    }
    Push-Location $FrontendDir
    npm ci --no-audit --no-fund
    npm run build
    Pop-Location
}

# 5. Python venv
Write-Host "[5/6] Preparing Python FastAPI backend environment..."
$VenvDir = Join-Path $BackendDir '.venv'
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$VenvPip = Join-Path $VenvDir 'Scripts\pip.exe'

if (-not (Test-Path $VenvPython)) {
    python -m venv $VenvDir
}
& $VenvPip install -q -r (Join-Path $BackendDir 'requirements.txt')

# 6. Open browser & start Uvicorn on 0.0.0.0:8000 for LAN multi-user access
$lanIp = (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias "Wi-Fi*","Ethernet*","이더넷*" -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "169.254.*" -and $_.IPAddress -ne "127.0.0.1" } |
    Select-Object -First 1 -ExpandProperty IPAddress)
if (-not $lanIp) { $lanIp = "localhost" }

Write-Host "[6/6] Starting Jeolsemiein ERP Server..."
Write-Host "  Local URL : http://localhost:8000"
Write-Host "  LAN URL   : http://${lanIp}:8000 (share within company network)"
Write-Host "  Backend   : $BackendDir"

$env:JEOLSEMIEIN_FRONTEND_DIR = $FrontendDist
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*)\s*$') {
            [System.Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
        }
    }
}

Start-Job -ScriptBlock {
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 2
            if ($r.StatusCode -eq 200) {
                Start-Process "http://localhost:8000"
                break
            }
        } catch {}
        Start-Sleep -Seconds 1
    }
} | Out-Null

Push-Location $BackendDir
try {
    & $VenvPython -m uvicorn app.main:app --host 0.0.0.0 --port 8000
} finally {
    Pop-Location
}
