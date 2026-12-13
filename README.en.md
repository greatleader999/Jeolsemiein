# Jeolsemiein (節稅美人)

> **Perfect Tax and Accounting Solutions for SMEs and Sole Proprietors**  
> Open-source management accounting and tax-saving ERP powered by **Python (FastAPI + SQLAlchemy 2.0 + PostgreSQL)** and **HTML + TypeScript + TailwindCSS (Vite)**.  
> Designed for single-server installation with multi-user LAN access via browser.

**한국어 설명서 → [README.md](./README.md)**

---

## Two Deployment Modes (Unified PostgreSQL Database)

### Option A. Docker Users (`Start_Jeolsemiein_Docker.bat`)
1. Ensure Docker Desktop is running.
2. Double-click **`Start_Jeolsemiein_Docker.bat`** (or run `./start-docker.sh` on macOS/Linux).
3. `PostgreSQL 16` and the FastAPI app container start automatically and open **`http://localhost:8000`** in a new browser tab.

### Option B. Windows 11 Without Docker (`Start_Jeolsemiein_Win11.bat`)
1. Double-click **`Start_Jeolsemiein_Win11.bat`** in the extracted folder.
2. The setup script automatically:
   - Installs Python 3.12 and PostgreSQL 16 via `winget` if missing *(fresh PostgreSQL uses initial `postgres` password `000000` and prompts you to change it)*
   - Provisions the `jeolsemiein` database/user and seeds default data
   - Launches FastAPI (`uvicorn`) bound to `0.0.0.0:8000`
   - Opens **`http://localhost:8000/?login=1`** directly to the login screen
   - **Uninstall**: Registered in **Windows Control Panel → Programs and Features** (`절세미인 (Jeolsemiein ERP)`)

---

## Sign-In & LAN Multi-User Access
- **Default Admin**: `admin@jeolsemiein.local` / `jeolsemiein2026!`
- **Interactive Lamp Login & 5-Attempt Lockout**: Click the hanging lamp cord to toggle the light. Accounts lock for 15 minutes after 5 consecutive wrong password attempts (the Windows 11 PostgreSQL setup prompt also allows 5 retries).
- **Password Reset via Gmail**: Use `비밀번호 찾기 (Gmail)` on the login screen to receive a 6-digit reset code. Set `SMTP_GMAIL_USER` and a 16-character Google App Password (`SMTP_GMAIL_APP_PASSWORD`) in `.env` or the **Settings** tab for real Gmail delivery.
- **Sign in with Google**: Works immediately on fresh local installs by entering your `@gmail.com`, or upgrades automatically to full OAuth 2.0 once `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are configured.
- **Multi-user LAN**: Allow inbound TCP port `8000` on the host machine and share `http://<HOST_LAN_IP>:8000`.

---

## Local Development & Contributing

Contributions (tax-law updates, bug fixes, UI improvements, PRs) are welcome under **Apache-2.0**.

```bash
# Backend (FastAPI + SQLAlchemy + pytest)
cd backend
python -m venv .venv
.\.venv\Scripts\activate   # or: source .venv/bin/activate
pip install -r requirements.txt
pytest tests -v
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Frontend (Vite + TypeScript + TailwindCSS)
cd frontend
npm install
npm run typecheck
npm run dev     # http://localhost:5173 (proxies /api to :8000)
npm run build   # builds frontend/dist
```
