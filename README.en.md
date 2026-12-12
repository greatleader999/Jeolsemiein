# Jeolsemiein (節稅美人, "Tax-Smart Beauty")

> **Perfect Tax and Accounting Solutions for SMEs and Sole Proprietors**
> Management accounting and tax-saving decision support for small businesses (about 20 employees) and sole proprietors.
> It runs only inside your own Google account (Google Sheets + Google Apps Script).

**한국어 설명서 → [README.md](./README.md)**

> **Note:** The app screens and the tax rules (Korean corporate tax, income tax, VAT, 4 social insurances) are designed for **businesses in Korea**. The installer and this guide are in English so you can install it from anywhere.

---

## Installation (one-click installer)

You need only a **Windows PC** and a **personal Gmail account**. The installer does everything else.

### Step 1. Download the code
1. On this repository page, click the green **`<> Code`** button.
2. Click **`Download ZIP`** at the bottom.
   - `Jeolsemiein-main.zip` is saved to your Downloads folder.

### Step 2. Extract it to any folder
1. Choose a folder for the app (for example `C:\Jeolsemiein`).
2. Right-click the ZIP file → **`Extract All...`** → choose that folder.
   - A folder named **`Jeolsemiein-main`** is created inside it.
   - You can rename it to `Jeolsemiein`. The name does not matter.
   - ⚠ Do not run the installer from inside the ZIP window. **Extract first.**

### Step 3. Run the installer
1. Double-click **`Jeolsemiein_Install.bat`** in the extracted folder.
2. If a blue **"Windows protected your PC"** window appears:
   - Click **`More info`** → **`Run anyway`**.
   - This appears once because the file was downloaded from the internet.
3. A black installer window opens and continues automatically.
   - If Node.js is missing, it is **installed automatically** (click `Yes` if Windows asks).
   - Required tools are downloaded (first run only, about 1 minute).

### Step 4. Sign in with your personal Gmail
1. When the browser opens, choose your **personal `@gmail.com` account**.
2. On the permission screen, click **`Allow`**.
3. When the browser shows that sign-in is complete, go back to the installer window.

### Step 5. Automatic setup (just wait)
The installer does the following by itself:
- Creates a Google Sheets file named **`Jeolsemiein DB`** in your Google Drive
- Uploads the app and creates **your own Web App link (`/exec`)**
- Copies the link to your clipboard and saves it in **`MY_JEOLSEMIEIN_LINKS.txt`** in the same folder

> **If you see `[Action needed]` in the installer window** (new accounts only)
> 1. On the page that opens, turn the **`Google Apps Script API`** switch **ON**.
> 2. Wait about 1 minute, then press **`Enter`** in the installer window to continue.

### Step 6. Approve permissions (first time only)
When installation finishes, your Web App opens in the browser.
1. Click **`Review permissions`** and choose the same Gmail account.
2. If you see **"Google hasn't verified this app"**:
   - Click **`Advanced`** (bottom left) → **`Go to Jeolsemiein (unsafe)`** → **`Allow`**.
   - This appears because the app is your own private copy, not a published app.
3. When the app opens, it sets itself up automatically:
   - Creates 8 sheets with default 2026 tax and social insurance rates
   - Registers your Gmail as **admin (`admin_email`)** and **allowed user (`allowed_emails`)**

### Step 7. Add it to your Google Sites (optional)
You can use the Web App link directly. To use it as a company portal:
1. Go to [sites.google.com](https://sites.google.com) → click **`Blank site`**.
2. On the right, open the **`Insert`** tab → **`Embed`** (`<>` icon) → **`By URL`** tab.
3. Paste the Web App link with **`Ctrl+V`** and click **`Insert`**.
   - If you lost the link, open `MY_JEOLSEMIEIN_LINKS.txt`.
4. Drag the corners of the box to make it large.
5. Click **`Publish`** (top right) → enter a site address → **`Publish`**.
6. Security: click **▼ next to `Publish` → `Publish settings`** and limit viewers to **you and your staff only**.

> New Google Sites does not let outside programs insert page content, so this one step must be done by hand.

---

## FAQ

| Problem | What to do |
|---|---|
| I want to install with a different Gmail | Run `Jeolsemiein_Install.bat --relogin` from a command prompt |
| The installer stopped with an error | Read the message, then run `Jeolsemiein_Install.bat` again. Finished steps are skipped. |
| Node.js could not be installed automatically | Install the LTS version from [nodejs.org](https://nodejs.org), then run again |
| I use macOS / Linux | Run `./install.sh` in a terminal (Node.js 18+ required) |

---

## Security and license
- This repository contains **no** API keys, credential files, personal sheet IDs, or national ID numbers.
- All data is stored only in **your own Google Sheets in your own Google Drive**.
- API keys for the AI features are entered by you in the app's **Settings** (BYOK).
- License: **Apache-2.0**

## For developers
```bash
cd jeolsemiein-erp
npm install
npm test            # unit tests
npm run typecheck   # type check
```
