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

# 2. Check real Python 3.10+ (skip Windows Store AppExecutionAlias stub)
Write-Host "[2/6] Checking Python..."
function Find-RealPython {
    $candidates = @()
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    $candidates += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    $candidates += Get-ChildItem "C:\Program Files\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName }

    foreach ($cand in ($candidates | Select-Object -Unique)) {
        if (-not $cand -or ($cand -like '*\WindowsApps\*')) { continue }
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & $cand -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        $ok = ($LASTEXITCODE -eq 0)
        $ErrorActionPreference = $prevPref
        if ($ok) { return $cand }
    }
    return $null
}

$pythonExe = Find-RealPython
if (-not $pythonExe) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Installing Python 3.12 via winget..."
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
        $env:PATH = "$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts;$env:PATH"
        $pythonExe = Find-RealPython
    }
    if (-not $pythonExe) {
        Start-Process "https://www.python.org/downloads/"
        throw "Python 3.12 is required. Install from https://www.python.org/downloads/ and re-run Start_Jeolsemiein_Win11.bat."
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
        Write-Host "Installing PostgreSQL 16 via winget (initial superuser 'postgres' password: 000000)..."
        winget install -e --id PostgreSQL.PostgreSQL.16 --accept-source-agreements --accept-package-agreements --override "--mode unattended --superpassword 000000 --serverport 5432"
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
$prevPref = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$null = & $psqlExe -U jeolsemiein -h localhost -d jeolsemiein -tAc "SELECT 1;" 2>$null
$pgProbeExit = $LASTEXITCODE
$ErrorActionPreference = $prevPref

if ($pgProbeExit -ne 0) {
    Write-Host "Provisioning PostgreSQL role/database 'jeolsemiein'..."
    $authed = $false
    $usedDefaultSuperPw = $false

    # Check initial default password '000000' automatically first
    $env:PGPASSWORD = "000000"
    $prevPrefDef = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $null = & $psqlExe -U postgres -h localhost -tAc "SELECT 1;" 2>$null
    $defAuthExit = $LASTEXITCODE
    $ErrorActionPreference = $prevPrefDef
    if ($defAuthExit -eq 0) {
        $authed = $true
        $usedDefaultSuperPw = $true
    }

    if (-not $authed) {
        for ($attempt = 1; $attempt -le 5; $attempt++) {
            $superPw = Read-Host "Enter your local PostgreSQL 'postgres' superuser password (attempt $attempt/5, default if fresh: 000000)" -AsSecureString
            $plainPw = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($superPw))
            $env:PGPASSWORD = $plainPw
            $prevPref2 = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            $null = & $psqlExe -U postgres -h localhost -tAc "SELECT 1;" 2>$null
            $pgAuthExit = $LASTEXITCODE
            $ErrorActionPreference = $prevPref2
            if ($pgAuthExit -eq 0) {
                $authed = $true
                break
            }
            Write-Host "[Warning] Could not sign in as PostgreSQL user 'postgres'. Try again." -ForegroundColor Yellow
        }
    }
    if (-not $authed) {
        $env:PGPASSWORD = ""
        throw "PostgreSQL 'postgres' authentication failed 5 times."
    }

    $roleExists = ([string](& $psqlExe -U postgres -h localhost -tAc "SELECT 1 FROM pg_roles WHERE rolname='jeolsemiein';")).Trim()
    if ($roleExists -ne "1") {
        & $psqlExe -U postgres -h localhost -c "CREATE USER jeolsemiein WITH PASSWORD 'jeolsemiein2026';"
    }
    $dbExists = ([string](& $psqlExe -U postgres -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='jeolsemiein';")).Trim()
    if ($dbExists -ne "1") {
        & $psqlExe -U postgres -h localhost -c "CREATE DATABASE jeolsemiein OWNER jeolsemiein;"
    }

    if ($usedDefaultSuperPw) {
        Write-Host ""
        Write-Host "[Security] Local PostgreSQL 'postgres' superuser is using the initial password '000000'." -ForegroundColor Cyan
        $newSuperSecure = Read-Host "Enter a new password for PostgreSQL user 'postgres' (press Enter to keep 000000)" -AsSecureString
        $newSuperPlain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($newSuperSecure))
        if ($newSuperPlain) {
            $escapedPw = $newSuperPlain.Replace("'", "''")
            & $psqlExe -U postgres -h localhost -c "ALTER USER postgres WITH PASSWORD '$escapedPw';"
            Write-Host "[OK] Updated PostgreSQL 'postgres' superuser password." -ForegroundColor Green
        } else {
            Write-Host "[Notice] Keeping initial '000000' password. You can change it later with: ALTER USER postgres WITH PASSWORD '...';" -ForegroundColor Yellow
        }
    }
    $env:PGPASSWORD = ""
}

# 4. Frontend dist check (auto-install Node.js LTS via winget if needed)
Write-Host "[4/6] Checking frontend bundle..."
if (-not (Test-Path (Join-Path $FrontendDist 'index.html'))) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Write-Host "Installing Node.js LTS via winget..."
            winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
            $env:PATH = "$env:ProgramFiles\nodejs;$env:PATH"
        }
    }
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Start-Process "https://nodejs.org/en/download"
        throw "Node.js is required to build frontend/dist. Install Node.js LTS and re-run Start_Jeolsemiein_Win11.bat."
    }
    Push-Location $FrontendDir
    try {
        npm ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) {
            npm install --no-audit --no-fund
        }
        npm run build
    } finally {
        Pop-Location
    }
}

# 5. Python venv
Write-Host "[5/6] Preparing Python FastAPI backend environment..."
$VenvDir = Join-Path $BackendDir '.venv'
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$VenvPip = Join-Path $VenvDir 'Scripts\pip.exe'

if (-not (Test-Path $VenvPython)) {
    & $pythonExe -m venv $VenvDir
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

$browserWaitCmd = @'
for ($i=0; $i -lt 30; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 2
        if ($r.StatusCode -eq 200) {
            Start-Process cmd.exe -ArgumentList '/c','start','','http://localhost:8000' -WindowStyle Hidden
            break
        }
    } catch {}
    Start-Sleep -Seconds 1
}
'@
Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command', $browserWaitCmd | Out-Null

Push-Location $BackendDir
try {
    & $VenvPython -m uvicorn app.main:app --host 0.0.0.0 --port 8000
} finally {
    Pop-Location
}
