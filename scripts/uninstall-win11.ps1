$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$BackendDir = Join-Path $Root 'backend'
$FrontendDir = Join-Path $Root 'frontend'
$RegKeyPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\JeolsemieinERP'

Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "  절세미인 (Jeolsemiein ERP) - Windows 11 Uninstaller"
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "Install Folder: $Root"
Write-Host ""

$confirm = Read-Host "절세미인 런타임(가상환경·빌드파일·프로그램 등록)을 제거하시겠습니까? [Y/n]"
if ($confirm -match '^[nN]') {
    Write-Host "제거가 취소되었습니다."
    exit 0
}

Write-Host "[1/5] 실행 중인 절세미인 백엔드 프로세스 종료 중..."
$procs = Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'uvicorn.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and ($_.CommandLine -like "*app.main:app*" -or $_.CommandLine -like "*$Root*") }
foreach ($p in $procs) {
    try {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "  - Stopped PID $($p.ProcessId)"
    } catch {}
}

Write-Host "[2/5] 생성된 런타임 파일(.venv, frontend\dist, node_modules, 임시 DB) 삭제 중..."
$pathsToRemove = @(
    (Join-Path $BackendDir '.venv'),
    (Join-Path $BackendDir '__pycache__'),
    (Join-Path $BackendDir 'preview_demo.db'),
    (Join-Path $BackendDir 'test_jeolsemiein.db'),
    (Join-Path $FrontendDir 'dist'),
    (Join-Path $FrontendDir 'node_modules')
)
foreach ($target in $pathsToRemove) {
    if (Test-Path $target) {
        Remove-Item -Path $target -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "  - Removed $target"
    }
}

Write-Host "[3/5] PostgreSQL 'jeolsemiein' 데이터베이스 확인..."
$psqlCmd = Get-Command psql -ErrorAction SilentlyContinue
$psqlExe = if ($psqlCmd) { $psqlCmd.Source } else {
    $cand = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($cand) { $cand.FullName } else { $null }
}

if ($psqlExe) {
    $dropChoice = Read-Host "PostgreSQL의 'jeolsemiein' 데이터베이스와 계정(회계 원장 데이터 포함)도 삭제하시겠습니까? [y/N]"
    if ($dropChoice -match '^[yY]') {
        $pgPw = Read-Host "PostgreSQL 'postgres' 슈퍼유저 비밀번호를 입력하세요" -AsSecureString
        $plainPw = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($pgPw))
        $env:PGPASSWORD = $plainPw
        & $psqlExe -w -U postgres -h localhost -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'jeolsemiein' AND pid <> pg_backend_pid();" 2>$null | Out-Null
        & $psqlExe -w -U postgres -h localhost -c "DROP DATABASE IF EXISTS jeolsemiein;"
        & $psqlExe -w -U postgres -h localhost -c "DROP USER IF EXISTS jeolsemiein;"
        $env:PGPASSWORD = ""
        Write-Host "  - PostgreSQL 'jeolsemiein' DB 및 계정 삭제 완료"
    } else {
        Write-Host "  - PostgreSQL 데이터는 안전하게 보존되었습니다."
    }
}

Write-Host "[4/5] .env 환경설정 파일 확인..."
$envFile = Join-Path $Root '.env'
if (Test-Path $envFile) {
    $rmEnv = Read-Host "설정 파일(.env)도 함께 삭제하시겠습니까? [y/N]"
    if ($rmEnv -match '^[yY]') {
        Remove-Item -Path $envFile -Force -ErrorAction SilentlyContinue
        Write-Host "  - Removed $envFile"
    }
}

Write-Host "[5/5] Windows 제어판 프로그램 제거 항목 삭제 중..."
if (Test-Path $RegKeyPath) {
    Remove-Item -Path $RegKeyPath -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "  - 제어판(프로그램 추가/제거) 등록 해제 완료"
}

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host "  절세미인 (Jeolsemiein ERP) 제거가 완료되었습니다."
Write-Host "  원본 소스 폴더($Root)가 필요 없으면 탐색기에서 직접 삭제하세요."
Write-Host "==============================================================" -ForegroundColor Green
$null = Read-Host "종료하려면 Enter 키를 누르세요"
