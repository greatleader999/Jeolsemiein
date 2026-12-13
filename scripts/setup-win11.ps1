$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$BackendDir = Join-Path $Root 'backend'
$FrontendDir = Join-Path $Root 'frontend'
$FrontendDist = Join-Path $FrontendDir 'dist'
$EnvFile = Join-Path $Root '.env'
$EnvExample = Join-Path $Root '.env.example'

function New-RandomToken([int]$Len = 24) {
    $chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    $bytes = New-Object byte[] $Len
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

Write-Host "[1/6] Checking .env configuration (zero-password auto setup)..."
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    $autoDbPw = New-RandomToken 24
    $autoSecret = New-RandomToken 32
    $rawEnv = Get-Content $EnvExample -Raw
    $rawEnv = $rawEnv -replace '(?m)^POSTGRES_PASSWORD=.*$', "POSTGRES_PASSWORD=$autoDbPw"
    $rawEnv = $rawEnv -replace '(?m)^DATABASE_URL=.*$', "DATABASE_URL=postgresql+psycopg://jeolsemiein:$autoDbPw@localhost:5432/jeolsemiein"
    $rawEnv = $rawEnv -replace '(?m)^APP_SECRET_KEY=.*$', "APP_SECRET_KEY=$autoSecret"
    [System.IO.File]::WriteAllText($EnvFile, $rawEnv, (New-Object System.Text.UTF8Encoding($false)))
}

if (Test-Path $EnvFile) {
    $rawExisting = (Get-Content $EnvFile -Raw).TrimStart([char]0xFEFF)
    $pwMatch = [regex]::Match($rawExisting, '(?m)^POSTGRES_PASSWORD=(.+)$')
    if ($pwMatch.Success) {
        $existingPw = $pwMatch.Groups[1].Value.Trim().Trim('"', "'")
        if ($existingPw -and ($rawExisting -match '(?m)^DATABASE_URL=postgresql\+psycopg://jeolsemiein:[^@]+@localhost:5432/jeolsemiein\s*$')) {
            $syncedEnv = $rawExisting -replace '(?m)^DATABASE_URL=postgresql\+psycopg://jeolsemiein:[^@]+@localhost:5432/jeolsemiein\s*$', "DATABASE_URL=postgresql+psycopg://jeolsemiein:$existingPw@localhost:5432/jeolsemiein"
            if ($syncedEnv -ne $rawExisting) {
                [System.IO.File]::WriteAllText($EnvFile, $syncedEnv, (New-Object System.Text.UTF8Encoding($false)))
                $rawExisting = $syncedEnv
            }
        }
    }
    ($rawExisting -split "`r?`n") | ForEach-Object {
        if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*?)\s*$') {
            $k = $matches[1].Trim()
            $v = $matches[2].Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                $v = $v.Substring(1, $v.Length - 2)
            }
            [System.Environment]::SetEnvironmentVariable($k, $v, 'Process')
        }
    }
}
$dbPass = if ($env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD } else { "jeolsemiein2026" }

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
        Write-Host "Installing PostgreSQL 16 via winget (automatic background provisioning)..."
        winget install -e --id PostgreSQL.PostgreSQL.16 --accept-source-agreements --accept-package-agreements --override "--mode unattended --superpassword $dbPass --serverport 5432"
        $psqlExe = Find-Psql
    }
    if (-not $psqlExe) {
        Start-Process "https://www.postgresql.org/download/windows/"
        throw "PostgreSQL 16 not found. Install PostgreSQL and re-run Start_Jeolsemiein_Win11.bat."
    }
}

function Provision-LocalPostgresElevated {
    param([string]$PsqlPath, [string]$AppDbPass)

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

    $tmpId = [guid]::NewGuid().ToString("N")
    $tmpProvision = Join-Path $env:TEMP ("jeolsemiein_pg_prov_" + $tmpId + ".ps1")
    $tmpLog = Join-Path $env:TEMP ("jeolsemiein_pg_prov_" + $tmpId + ".log")
    $escPass = $AppDbPass.Replace("'", "''")
    $scriptBody = @"
`$ErrorActionPreference = 'Stop'
`$hba = '$($pgHba.Replace("'", "''"))'
`$bak = "`$hba.jeolsemiein.bak"
`$psql = '$($PsqlPath.Replace("'", "''"))'
`$svc = '$($svcName.Replace("'", "''"))'
`$logFile = '$($tmpLog.Replace("'", "''"))'
`$env:PGPASSWORD = ""

function Invoke-PsqlSafe {
    param([string[]]`$PsqlArgs)
    `$prev = `$ErrorActionPreference
    `$ErrorActionPreference = 'Continue'
    try {
        `$out = & `$psql @PsqlArgs 2>&1
        `$code = `$LASTEXITCODE
        return @{ Code = `$code; Output = ((`$out | Out-String).Trim()) }
    } finally {
        `$ErrorActionPreference = `$prev
    }
}

try {
    if (-not (Test-Path `$bak)) {
        Copy-Item -Path `$hba -Destination `$bak -Force
    }
    `$lines = Get-Content -Path `$hba
    `$updated = `$lines | ForEach-Object {
        if (`$_ -match '^\s*host\s+\S+\s+\S+\s+(127\.0\.0\.1/32|::1/128)\s+\S+') {
            `$_ -replace '\s+(scram-sha-256|md5|password)\s*$', ' trust'
        } else { `$_ }
    }
    [System.IO.File]::WriteAllLines(`$hba, [string[]]`$updated, (New-Object System.Text.UTF8Encoding(`$false)))
    Restart-Service -Name `$svc -Force

    `$ready = `$false
    `$lastProbeOut = ""
    for (`$w = 0; `$w -lt 20; `$w++) {
        `$probe = Invoke-PsqlSafe @('-w', '-U', 'postgres', '-h', '127.0.0.1', '-p', '5432', '-d', 'postgres', '-tAc', 'SELECT 1;')
        if (`$probe.Code -eq 0) {
            `$ready = `$true
            break
        }
        `$lastProbeOut = `$probe.Output
        Start-Sleep -Seconds 1
    }
    if (-not `$ready) {
        throw "PostgreSQL did not become ready on 127.0.0.1:5432 within 20s: `$lastProbeOut"
    }

    `$roleProbe = Invoke-PsqlSafe @('-w', '-U', 'postgres', '-h', '127.0.0.1', '-p', '5432', '-d', 'postgres', '-tAc', "SELECT 1 FROM pg_roles WHERE rolname='jeolsemiein';")
    if (`$roleProbe.Code -ne 0) {
        throw "Failed to query pg_roles: `$(`$roleProbe.Output)"
    }
    if (`$roleProbe.Output.Trim() -ne "1") {
        `$r1 = Invoke-PsqlSafe @('-w', '-U', 'postgres', '-h', '127.0.0.1', '-p', '5432', '-d', 'postgres', '-c', "CREATE USER jeolsemiein WITH PASSWORD '$escPass';")
    } else {
        `$r1 = Invoke-PsqlSafe @('-w', '-U', 'postgres', '-h', '127.0.0.1', '-p', '5432', '-d', 'postgres', '-c', "ALTER USER jeolsemiein WITH PASSWORD '$escPass';")
    }
    if (`$r1.Code -ne 0) {
        throw "Failed to create/alter role jeolsemiein: `$(`$r1.Output)"
    }

    `$dbProbe = Invoke-PsqlSafe @('-w', '-U', 'postgres', '-h', '127.0.0.1', '-p', '5432', '-d', 'postgres', '-tAc', "SELECT 1 FROM pg_database WHERE datname='jeolsemiein';")
    if (`$dbProbe.Code -ne 0) {
        throw "Failed to query pg_database: `$(`$dbProbe.Output)"
    }
    if (`$dbProbe.Output.Trim() -ne "1") {
        `$r2 = Invoke-PsqlSafe @('-w', '-U', 'postgres', '-h', '127.0.0.1', '-p', '5432', '-d', 'postgres', '-c', "CREATE DATABASE jeolsemiein OWNER jeolsemiein;")
        if (`$r2.Code -ne 0) {
            throw "Failed to create database jeolsemiein: `$(`$r2.Output)"
        }
    }
} catch {
    [System.IO.File]::WriteAllText(`$logFile, (`$_ | Out-String), (New-Object System.Text.UTF8Encoding(`$false)))
    exit 1
} finally {
    if (Test-Path `$bak) {
        Copy-Item -Path `$bak -Destination `$hba -Force
        Remove-Item -Path `$bak -Force -ErrorAction SilentlyContinue
    }
    Restart-Service -Name `$svc -Force
    for (`$w = 0; `$w -lt 20; `$w++) {
        `$tcp = New-Object System.Net.Sockets.TcpClient
        try { `$tcp.Connect('127.0.0.1', 5432); if (`$tcp.Connected) { `$tcp.Close(); break } } catch {}
        `$tcp.Dispose()
        Start-Sleep -Seconds 1
    }
}
"@
    [System.IO.File]::WriteAllText($tmpProvision, $scriptBody, (New-Object System.Text.UTF8Encoding($false)))
    try {
        Write-Host "Provisioning local PostgreSQL database automatically (1-time UAC confirmation, no password needed)..." -ForegroundColor Cyan
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $tmpProvision)
        if ($proc.ExitCode -ne 0) {
            $errDetail = ""
            if (Test-Path $tmpLog) {
                $errDetail = (Get-Content -Path $tmpLog -Raw -ErrorAction SilentlyContinue).Trim()
            }
            if ($errDetail) {
                throw "Elevated PostgreSQL provisioning failed (exit $($proc.ExitCode)): $errDetail"
            }
            throw "Elevated PostgreSQL provisioning failed (exit $($proc.ExitCode))."
        }
    } finally {
        Remove-Item -Path $tmpProvision -Force -ErrorAction SilentlyContinue
        Remove-Item -Path $tmpLog -Force -ErrorAction SilentlyContinue
    }
}

# Ensure PostgreSQL Windows service is running (elevate automatically if standard user)
$pgService = Get-Service -Name "postgresql*" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pgService -and $pgService.Status -ne 'Running') {
    Write-Host "Starting service $($pgService.Name)..."
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($isAdmin) {
        Start-Service $pgService.Name
    } else {
        Start-Process powershell -Verb RunAs -Wait -ArgumentList @('-NoProfile', '-Command', "Start-Service -Name '$($pgService.Name.Replace("'", "''"))'") | Out-Null
    }
}

# Provision internal 'jeolsemiein' DB & role automatically without asking user for any DB password
$env:PGPASSWORD = $dbPass
$prevPref = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$null = & $psqlExe -w -U jeolsemiein -h localhost -d jeolsemiein -tAc "SELECT 1;" 2>$null
$pgProbeExit = $LASTEXITCODE
$ErrorActionPreference = $prevPref

if ($pgProbeExit -ne 0) {
    Write-Host "Configuring internal PostgreSQL database 'jeolsemiein'..."
    $prevPref2 = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $null = & $psqlExe -w -U postgres -h localhost -tAc "SELECT 1;" 2>$null
    $superReady = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prevPref2

    if ($superReady) {
        $escPass = $dbPass.Replace("'", "''")
        $prevPrefSuper = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $roleExists = ([string](& $psqlExe -w -U postgres -h 127.0.0.1 -p 5432 -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='jeolsemiein';")).Trim()
            if ($roleExists -ne "1") {
                & $psqlExe -w -U postgres -h 127.0.0.1 -p 5432 -d postgres -c "CREATE USER jeolsemiein WITH PASSWORD '$escPass';" | Out-Null
            } else {
                & $psqlExe -w -U postgres -h 127.0.0.1 -p 5432 -d postgres -c "ALTER USER jeolsemiein WITH PASSWORD '$escPass';" | Out-Null
            }
            $dbExists = ([string](& $psqlExe -w -U postgres -h 127.0.0.1 -p 5432 -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='jeolsemiein';")).Trim()
            if ($dbExists -ne "1") {
                & $psqlExe -w -U postgres -h 127.0.0.1 -p 5432 -d postgres -c "CREATE DATABASE jeolsemiein OWNER jeolsemiein;" | Out-Null
            }
        } finally {
            $ErrorActionPreference = $prevPrefSuper
        }
    } else {
        Provision-LocalPostgresElevated -PsqlPath $psqlExe -AppDbPass $dbPass
    }

    $prevPrefVerify = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $null = & $psqlExe -w -U jeolsemiein -h localhost -d jeolsemiein -tAc "SELECT 1;" 2>$null
    $verifyExit = $LASTEXITCODE
    $ErrorActionPreference = $prevPrefVerify
    if ($verifyExit -ne 0) {
        $env:PGPASSWORD = ""
        throw "PostgreSQL role/database 'jeolsemiein' verification failed on localhost:5432."
    }
}
$env:PGPASSWORD = ""

# 4. Frontend dist check (rebuild if missing or if source files are newer than dist/index.html)
Write-Host "[4/6] Checking frontend bundle..."
$distIndex = Join-Path $FrontendDist 'index.html'
$needsFrontendBuild = -not (Test-Path $distIndex)
if (-not $needsFrontendBuild) {
    $distTime = (Get-Item $distIndex).LastWriteTimeUtc
    $srcItems = @()
    if (Test-Path (Join-Path $FrontendDir 'index.html')) { $srcItems += Get-Item (Join-Path $FrontendDir 'index.html') }
    if (Test-Path (Join-Path $FrontendDir 'src')) { $srcItems += Get-ChildItem (Join-Path $FrontendDir 'src') -Recurse -File -ErrorAction SilentlyContinue }
    foreach ($si in $srcItems) {
        if ($si.LastWriteTimeUtc -gt $distTime) {
            $needsFrontendBuild = $true
            break
        }
    }
}
if ($needsFrontendBuild) {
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
& $VenvPython -m pip install --disable-pip-version-check -q -r (Join-Path $BackendDir 'requirements.txt')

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
    ((Get-Content $EnvFile -Raw).TrimStart([char]0xFEFF) -split "`r?`n") | ForEach-Object {
        if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*?)\s*$') {
            $k = $matches[1].Trim()
            $v = $matches[2].Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                $v = $v.Substring(1, $v.Length - 2)
            }
            [System.Environment]::SetEnvironmentVariable($k, $v, 'Process')
        }
    }
}

# Stop any stale Jeolsemiein process holding port 8000 before launching
Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'uvicorn.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*app.main:app*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$LogDir = Join-Path $BackendDir 'logs'
if (-not (Test-Path $LogDir)) {
    New-Item -Path $LogDir -ItemType Directory -Force | Out-Null
}
$serverOut = Join-Path $LogDir 'server.log'
$serverErr = Join-Path $LogDir 'server.err.log'

Write-Host "  Launching background FastAPI service (logs: $LogDir)..."
$proc = Start-Process -FilePath $VenvPython `
    -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000') `
    -WorkingDirectory $BackendDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $serverOut `
    -RedirectStandardError $serverErr `
    -PassThru

$healthy = $false
for ($i = 0; $i -lt 30; $i++) {
    if ($proc.HasExited) {
        $errTail = if (Test-Path $serverErr) { (Get-Content $serverErr -Tail 20 -ErrorAction SilentlyContinue) -join "`n" } else { "" }
        throw "Jeolsemiein backend exited unexpectedly (code $($proc.ExitCode)):`n$errTail"
    }
    try {
        $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 2
        if ($r.StatusCode -eq 200) {
            $healthy = $true
            break
        }
    } catch {}
    Start-Sleep -Seconds 1
}

if (-not $healthy) {
    $errTail = if (Test-Path $serverErr) { (Get-Content $serverErr -Tail 20 -ErrorAction SilentlyContinue) -join "`n" } else { "" }
    throw "Jeolsemiein backend failed to respond on http://127.0.0.1:8000/api/health within 30s.`n$errTail"
}

Write-Host "  Background server is running silently (PID $($proc.Id)). Opening browser..." -ForegroundColor Green
Start-Process "http://localhost:8000/?login=1"
