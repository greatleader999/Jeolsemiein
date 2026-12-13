## 절세미인 (節稅美人)

> **Perfect Tax and Accounting Solutions for SMEs and Sole Proprietors**  
> 종업원 20명 내외 중소기업(법인) 및 자영업자(개인사업자)를 위한 오픈소스 관리회계·절세 의사결정 시스템입니다.  
> **Python (FastAPI + SQLAlchemy 2.0 + PostgreSQL)** 백엔드 + **HTML · TypeScript · TailwindCSS (Vite)** 프론트엔드로 동작하며, 사내 서버에 설치해 여러 직원이 내부망(LAN) URL로 동시에 접속할 수 있습니다.

**[English Guide ↓](#english-guide)** · [README.en.md](./README.en.md)

---

### 설치 및 실행 방법 (PostgreSQL 단일 DB · 2가지 방식)

사용 환경에 따라 **방법 A (Docker 사용)** 또는 **방법 B (Docker 미사용 · Windows 11)** 중 하나만 실행하면 됩니다.

#### 방법 A. Docker 사용자 (`Start_Jeolsemiein_Docker.bat`)
1. Docker Desktop이 실행 중인지 확인합니다.
2. 압축을 푼 폴더에서 **`Start_Jeolsemiein_Docker.bat`** 을 더블클릭합니다. (macOS/Linux는 `./start-docker.sh`)
3. 별도 비밀번호 입력 없이 내부 DB 자격증명이 자동 생성되며 `PostgreSQL 16`·FastAPI 컨테이너가 기동되고, 브라우저 새 탭에 **`http://localhost:8000/?login=1`** 로그인 화면이 바로 열립니다.

#### 방법 B. Docker 미사용 Windows 11 일반 사용자 (`Start_Jeolsemiein_Win11.bat`)
1. 압축을 푼 폴더에서 **`Start_Jeolsemiein_Win11.bat`** 을 더블클릭합니다.
2. 설치 스크립트가 사용자 비밀번호 입력 없이 자동으로 처리합니다:
   - Python 3.12 · PostgreSQL 16 미설치 시 `winget`으로 무인 자동 설치 (내부 DB 연결 암호는 `.env`에 난수 자동 생성)
   - PostgreSQL `jeolsemiein` DB 및 계정 자동 구성 + 테이블 및 2026년 기본 세율 데이터 적재
   - FastAPI 서버 `0.0.0.0:8000` 기동 및 브라우저 새 탭에 **`http://localhost:8000/?login=1`** 로그인 화면 자동 오픈
   - **프로그램 삭제**: Windows **제어판 → 프로그램 제거**에서 `절세미인 (Jeolsemiein ERP)` 제거 가능

---

### 로그인 및 사내 다중 접속 안내
- **기본 관리자 계정**: `admin@jeolsemiein.local` / `jeolsemiein2026!` *(로그인 화면의 `기본 관리자 채우기` 클릭 가능)*
- **전등(램프) 로그인 & 5회 오류 잠금**: 상단 전등 줄을 클릭해 조명을 켜고 끌 수 있으며, 비밀번호 5회 연속 오류 시 계정을 15분간 보호 잠금합니다. (`Start_Jeolsemiein_Win11.bat` PostgreSQL 비밀번호 입력도 최대 5회 재시도)
- **비밀번호 찾기 (Gmail 재설정)**: 로그인 화면의 `비밀번호 찾기 (Gmail)`에서 6자리 인증코드를 발송해 즉시 재설정할 수 있습니다. (`.env` 또는 `설정` 탭에 `SMTP_GMAIL_USER`와 Google 16자리 앱 비밀번호 `SMTP_GMAIL_APP_PASSWORD` 등록 시 실제 Gmail 발송)
- **Sign in with Google (기본 추천)**: 설치 후 열린 로그인 화면 최상단의 `Sign in with Google`로 바로 로그인하면 해당 Google/Gmail 계정이 기본 관리자(`admin_email`)로 자동 연결됩니다. *(OAuth 2.0은 보안상 Google 비밀번호를 앱에 저장·전달하지 않으며, `.env`에 Client ID 등록 시 실제 Google OAuth 창으로 자동 전환됩니다.)*
- **사내 다중 접속**: 서버 PC 방화벽에서 TCP `8000` 포트를 허용한 뒤, 같은 네트워크 직원들이 브라우저에서 `http://<서버_내부IP>:8000` 으로 접속하면 동일한 PostgreSQL DB를 실시간으로 함께 사용합니다.

---

### 개발 및 기여 가이드 (Local Development & Contributing)

누구나 소스를 자유롭게 살펴보고 기능 개선·세율 업데이트·버그 수정 PR을 보낼 수 있습니다.

#### 1. 백엔드 실행 및 테스트 (`backend/`)
```bash
cd backend
python -m venv .venv
# Windows: .\.venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest tests -v
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 2. 프론트엔드 개발 서버 및 빌드 (`frontend/`)
```bash
cd frontend
npm install
npm run typecheck
npm run dev     # Vite 개발 서버 (http://localhost:5173, /api -> :8000 프록시)
npm run build   # frontend/dist 정적 번들 생성
```

#### 3. 기여 원칙
- 세무·급여·4대보험 계산 수식은 반드시 백엔드 `backend/app/services/`에 결정론적 Python 함수로 작성하고 `backend/tests/`에 단위 테스트를 추가하세요.
- 주민등록번호 등 고유식별정보 컬럼은 DB 스키마에 추가하지 않습니다.
- 라이선스: **Apache-2.0**

---

## English Guide

> **Jeolsemiein (節稅美人) — Open-Source SME & Sole Proprietor Tax ERP**  
> Built with **Python (FastAPI + SQLAlchemy 2.0 + PostgreSQL)** and **HTML + TypeScript + TailwindCSS (Vite)**.  
> Designed for single-server installation with concurrent multi-user LAN access via any web browser.

### Installation & Quick Start (Unified PostgreSQL)

Choose either **Option A (Docker)** or **Option B (Windows 11 without Docker)**.

#### Option A. Docker Users (`Start_Jeolsemiein_Docker.bat`)
1. Make sure Docker Desktop is running.
2. Double-click **`Start_Jeolsemiein_Docker.bat`** in the extracted folder (on macOS/Linux, run `./start-docker.sh`).
3. Internal DB credentials are auto-generated with zero prompts, `PostgreSQL 16` + FastAPI start automatically, and **`http://localhost:8000/?login=1`** opens directly to the login screen.

#### Option B. Windows 11 Without Docker (`Start_Jeolsemiein_Win11.bat`)
1. Double-click **`Start_Jeolsemiein_Win11.bat`** in the extracted folder.
2. Zero-password automatic setup:
   - Installs Python 3.12 and PostgreSQL 16 via `winget` automatically if missing (random internal DB password is generated into `.env` — no DB password prompt!)
   - Provisions the `jeolsemiein` PostgreSQL database/role and seeds initial 2026 tax & payroll tables
   - Starts FastAPI (`uvicorn`) bound to `0.0.0.0:8000` and opens **`http://localhost:8000/?login=1`** directly to the login screen
   - **Uninstall**: Registered in **Windows Control Panel → Programs and Features** (`절세미인 (Jeolsemiein ERP)`)

---

### Sign-In & Multi-User LAN Access
- **Default Admin Account**: `admin@jeolsemiein.local` / `jeolsemiein2026!` *(or click `기본 관리자 채우기` on the login card)*
- **Interactive Lamp Login & 5-Attempt Lockout**: Click the hanging lamp pull-cord to toggle lighting; after 5 failed password attempts, the account temporarily locks for 15 minutes (Win11 PostgreSQL setup prompt also allows 5 retries).
- **Password Reset via Gmail**: Click `비밀번호 찾기 (Gmail)` on the login card to request a 6-digit verification code. Configure `SMTP_GMAIL_USER` and a 16-character Google App Password (`SMTP_GMAIL_APP_PASSWORD`) in `.env` or inside **Settings** to send reset codes over Gmail.
- **Sign in with Google (Recommended)**: Click `Sign in with Google` at the top of the login screen to start immediately and bind your Google/Gmail account as the primary admin (`admin_email`). *(By OAuth security design, Google never exposes your Google password to third-party apps; add `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env` or Settings to enable full Google OAuth 2.0.)*
- **Multi-User Intranet**: Allow inbound TCP port `8000` on the host PC firewall and share `http://<HOST_LAN_IP>:8000` with team members on the same network.

---

### Local Development & Contributing

Contributions (tax-law updates, bug fixes, UI improvements, PRs) are welcome under the **Apache-2.0** license.

```bash
# 1. Backend (FastAPI + SQLAlchemy + pytest)
cd backend
python -m venv .venv
.\.venv\Scripts\activate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest tests -v
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 2. Frontend (Vite + TypeScript + TailwindCSS)
cd frontend
npm install
npm run typecheck
npm run dev     # http://localhost:5173 (proxies /api -> :8000)
npm run build   # builds frontend/dist
```
