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

function Reset-LocalPostgresToInitialPassword {
    param([string]$PsqlPath)

    $pgBinDir = Split-Path $PsqlPath -Parent
    $pgRootDir = Split-Path $pgBinDir -Parent
    $pgHba = Join-Path $pgRootDir 'data\pg_hba.conf'
    if (-not (Test-Path $pgHba)) {
        $candHba = Get-ChildItem "C:\Program Files\PostgreSQL\*\data\pg_hba.conf" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
        if ($candHba) { $pgHba = $candHba.FullName }
    }
    if (-not $pgHba -or -not (Test-Path $pgHba)) {
        throw "Could not locate PostgreSQL pg_hba.conf."
    }
    $pgSvc = Get-Service -Name "postgresql*" -ErrorAction SilentlyContinue | Select-Object -First 1
    $svcName = if ($pgSvc) { $pgSvc.Name } else { "postgresql-x64-16" }

    $tmpResetScript = Join-Path $env:TEMP ("jeolsemiein_pg_init_" + [guid]::NewGuid().ToString("N") + ".ps1")
    $scriptBody = @"
`$ErrorActionPreference = 'Stop'
`$hba = '$($pgHba.Replace("'", "''"))'
`$bak = "`$hba.jeolsemiein.bak"
`$psql = '$($PsqlPath.Replace("'", "''"))'
`$svc = '$($svcName.Replace("'", "''"))'
Copy-Item -Path `$hba -Destination `$bak -Force
try {
    `$lines = Get-Content -Path `$hba
    `$updated = `$lines | ForEach-Object {
        if (`$_ -match '^\s*host\s+\S+\s+\S+\s+(127\.0\.0\.1/32|::1/128)\s+\S+') {
            `$_ -replace '\s+(scram-sha-256|md5|password)\s*$', ' trust'
        } else { `$_ }
    }
    Set-Content -Path `$hba -Value `$updated -Encoding ASCII
    Restart-Service -Name `$svc -Force
    Start-Sleep -Seconds 2
    & `$psql -w -U postgres -h localhost -c "ALTER USER postgres WITH PASSWORD '000000';" | Out-Null
} finally {
    if (Test-Path `$bak) {
        Copy-Item -Path `$bak -Destination `$hba -Force
        Remove-Item -Path `$bak -Force -ErrorAction SilentlyContinue
    }
    Restart-Service -Name `$svc -Force
    Start-Sleep -Seconds 2
}
"@
    Set-Content -Path $tmpResetScript -Value $scriptBody -Encoding UTF8
    try {
        Write-Host "Requesting Administrator approval once to initialize local PostgreSQL 'postgres' password to '000000'..." -ForegroundColor Cyan
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $tmpResetScript)
        if ($proc.ExitCode -ne 0) {
            throw "Elevated PostgreSQL initialization failed (exit $($proc.ExitCode))."
        }
    } finally {
        Remove-Item -Path $tmpResetScript -Force -ErrorAction SilentlyContinue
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
$null = & $psqlExe -w -U jeolsemiein -h localhost -d jeolsemiein -tAc "SELECT 1;" 2>$null
$pgProbeExit = $LASTEXITCODE
$ErrorActionPreference = $prevPref

if ($pgProbeExit -ne 0) {
    Write-Host "Provisioning PostgreSQL role/database 'jeolsemiein'..."
    $authed = $false
    $isInitialZero = $false

    function Test-PostgresAuth([string]$pw) {
        $env:PGPASSWORD = $pw
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $null = & $psqlExe -w -U postgres -h localhost -tAc "SELECT 1;" 2>$null
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        return ($code -eq 0)
    }

    if (Test-PostgresAuth "000000") {
        $isInitialZero = $true
    } else {
        Write-Host ""
        Write-Host "[Notice] Local PostgreSQL already exists with an unset or custom 'postgres' password (so '000000' was not accepted)." -ForegroundColor Yellow
        $choice = Read-Host "Press [R] (or Enter) to initialize 'postgres' password to '000000', or [M] to enter your existing password manually"
        if (-not $choice -or $choice -match '^[rR]') {
            Reset-LocalPostgresToInitialPassword -PsqlPath $psqlExe
            if (Test-PostgresAuth "000000") {
                $isInitialZero = $true
                Write-Host "[OK] Local PostgreSQL 'postgres' initial password is now set to '000000'." -ForegroundColor Green
            }
        }
    }

    if ($isInitialZero) {
        for ($attempt = 1; $attempt -le 5; $attempt++) {
            $initPw = Read-Host "Enter initial PostgreSQL 'postgres' password (000000) [attempt $attempt/5]" -AsSecureString
            $initPlain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($initPw))
            if ($initPlain -eq "000000" -and (Test-PostgresAuth "000000")) {
                $authed = $true
                break
            }
            Write-Host "[Warning] Initial password is '000000'. Please enter 000000 to verify and continue." -ForegroundColor Yellow
        }
        if (-not $authed) {
            $env:PGPASSWORD = ""
            throw "Initial PostgreSQL password verification failed 5 times."
        }

        Write-Host ""
        Write-Host "[Security] Please change the initial PostgreSQL 'postgres' password ('000000') now." -ForegroundColor Cyan
        $newSuperPlain = ""
        while ($true) {
            $s1 = Read-Host "Enter NEW password for PostgreSQL 'postgres' superuser (cannot stay 000000)" -AsSecureString
            $p1 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s1))
            if ([string]::IsNullOrWhiteSpace($p1) -or $p1 -eq "000000") {
                Write-Host "[Warning] Please enter a new password different from '000000'." -ForegroundColor Yellow
                continue
            }
            $s2 = Read-Host "Confirm NEW PostgreSQL 'postgres' password" -AsSecureString
            $p2 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s2))
            if ($p1 -ne $p2) {
                Write-Host "[Warning] Passwords did not match. Try again." -ForegroundColor Yellow
                continue
            }
            $newSuperPlain = $p1
            break
        }
        $escapedPw = $newSuperPlain.Replace("'", "''")
        $null = & $psqlExe -w -U postgres -h localhost -c "ALTER USER postgres WITH PASSWORD '$escapedPw';"
        $env:PGPASSWORD = $newSuperPlain
        Write-Host "[OK] PostgreSQL 'postgres' password updated." -ForegroundColor Green
    } else {
        for ($attempt = 1; $attempt -le 5; $attempt++) {
            $superPw = Read-Host "Enter your existing PostgreSQL 'postgres' superuser password [attempt $attempt/5]" -AsSecureString
            $plainPw = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($superPw))
            if (Test-PostgresAuth $plainPw) {
                $authed = $true
                break
            }
            Write-Host "[Warning] Could not sign in as PostgreSQL user 'postgres'. Try again." -ForegroundColor Yellow
        }
        if (-not $authed) {
            $env:PGPASSWORD = ""
            throw "PostgreSQL 'postgres' authentication failed 5 times."
        }
    }

    $roleExists = ([string](& $psqlExe -w -U postgres -h localhost -tAc "SELECT 1 FROM pg_roles WHERE rolname='jeolsemiein';")).Trim()
    if ($roleExists -ne "1") {
        & $psqlExe -w -U postgres -h localhost -c "CREATE USER jeolsemiein WITH PASSWORD 'jeolsemiein2026';"
    }
    $dbExists = ([string](& $psqlExe -w -U postgres -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='jeolsemiein';")).Trim()
    if ($dbExists -ne "1") {
        & $psqlExe -w -U postgres -h localhost -c "CREATE DATABASE jeolsemiein OWNER jeolsemiein;"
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

# Register uninstaller in Windows Control Panel -> Programs and Features (HKCU)
$uninstallRegPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\JeolsemieinERP'
$uninstallScript = Join-Path $Root 'scripts\uninstall-win11.ps1'
try {
    New-Item -Path $uninstallRegPath -Force | Out-Null
    Set-ItemProperty -Path $uninstallRegPath -Name 'DisplayName' -Value '절세미인 (Jeolsemiein ERP)'
    Set-ItemProperty -Path $uninstallRegPath -Name 'DisplayVersion' -Value '2.0.0'
    Set-ItemProperty -Path $uninstallRegPath -Name 'Publisher' -Value 'Jeolsemiein Open Source'
    Set-ItemProperty -Path $uninstallRegPath -Name 'InstallLocation' -Value $Root
    Set-ItemProperty -Path $uninstallRegPath -Name 'UninstallString' -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$uninstallScript`""
    Set-ItemProperty -Path $uninstallRegPath -Name 'NoModify' -Value 1 -Type DWord
    Set-ItemProperty -Path $uninstallRegPath -Name 'NoRepair' -Value 1 -Type DWord
} catch {}

# 6. Open browser to login screen & start Uvicorn on 0.0.0.0:8000 for LAN multi-user access
$lanIp = (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias "Wi-Fi*","Ethernet*","이더넷*" -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "169.254.*" -and $_.IPAddress -ne "127.0.0.1" } |
    Select-Object -First 1 -ExpandProperty IPAddress)
if (-not $lanIp) { $lanIp = "localhost" }

Write-Host "[6/6] Starting Jeolsemiein ERP Server..."
Write-Host "  Local Login : http://localhost:8000/?login=1"
Write-Host "  LAN URL     : http://${lanIp}:8000 (share within company network)"
Write-Host "  Uninstall   : Windows 제어판 > 프로그램 제거 -> '절세미인 (Jeolsemiein ERP)'"
Write-Host "  Backend     : $BackendDir"

$env:JEOLSEMIEIN_FRONTEND_DIR = $FrontendDist
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*)\s*$') {
            [System.Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
        }
    }
}

$browserWaitCmd = @'
for ($i=0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 2
        if ($r.StatusCode -eq 200) {
            Start-Process "http://localhost:8000/?login=1"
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
