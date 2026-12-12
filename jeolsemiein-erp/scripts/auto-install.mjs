#!/usr/bin/env node
/**
 * Jeolsemiein one-click installer.
 *
 * 1. Installs npm dependencies (clasp).
 * 2. Signs in with the user's personal Gmail (`clasp login`).
 * 3. Creates a Google Sheets file + bound Apps Script project in the user's own Drive.
 * 4. Pushes the source and deploys it as a Web App (`/exec` URL).
 * 5. Copies the Google Sites embed code to the clipboard and opens the Web App and Google Sites.
 *
 * On the first visit to the Web App, `ensureAutoProvisioned()` creates the 8 sheets and registers
 * the signed-in Gmail as `admin_email` and `allowed_emails` automatically.
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline/promises';
import { execSync, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const projectDir = path.resolve(__dirname, '..');
const repoRoot = path.resolve(projectDir, '..');
const claspJsonPath = path.join(projectDir, '.clasp.json');
const srcManifestPath = path.join(projectDir, 'src', 'appsscript.json');
const installInfoPath = path.join(repoRoot, 'MY_JEOLSEMIEIN_LINKS.txt');
const isWin = process.platform === 'win32';
const npxCmd = isWin ? 'npx.cmd' : 'npx';
const npmCmd = isWin ? 'npm.cmd' : 'npm';
const PLACEHOLDER_ID = 'REPLACE_WITH_GAS_SCRIPT_ID';

function step(n, total, msg) {
  console.log(`\n[${n}/${total}] ${msg}`);
}

function runInherit(cmd, args) {
  const res = spawnSync(cmd, args, { cwd: projectDir, stdio: 'inherit', shell: isWin });
  return res.status === 0;
}

function runCapture(cmd, args) {
  const res = spawnSync(cmd, args, { cwd: projectDir, encoding: 'utf8', shell: isWin });
  return { ok: res.status === 0, out: String(res.stdout || '') + '\n' + String(res.stderr || '') };
}

function openInBrowser(url) {
  try {
    if (isWin) spawnSync('cmd', ['/c', 'start', '', url], { stdio: 'ignore' });
    else if (process.platform === 'darwin') spawnSync('open', [url], { stdio: 'ignore' });
    else spawnSync('xdg-open', [url], { stdio: 'ignore' });
  } catch {
    // Opening the browser is optional.
  }
}

function copyToClipboard(text) {
  try {
    if (isWin) execSync('clip', { input: text });
    else if (process.platform === 'darwin') execSync('pbcopy', { input: text });
    else execSync('xclip -selection clipboard', { input: text });
    return true;
  } catch {
    return false;
  }
}

function hasClaspAuth() {
  return fs.existsSync(path.join(os.homedir(), '.clasprc.json'));
}

function readClaspConfig() {
  try {
    return JSON.parse(fs.readFileSync(claspJsonPath, 'utf8'));
  } catch {
    return null;
  }
}

function writeClaspConfig(scriptId, parentId) {
  const cfg = { scriptId, rootDir: 'src' };
  if (parentId) cfg.parentId = parentId;
  fs.writeFileSync(claspJsonPath, JSON.stringify(cfg, null, 2) + '\n', 'utf8');
}

function isApiDisabledError(text) {
  return /Apps Script API|usersettings/i.test(text);
}

async function main() {
  const TOTAL = 5;
  console.log('Jeolsemiein installer started.');

  const nodeMajor = Number(process.versions.node.split('.')[0] || 0);
  if (nodeMajor < 18) {
    console.error(`Node.js 18 or newer is required. Current version: ${process.version}`);
    process.exit(1);
  }

  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

  // 1. Dependencies
  step(1, TOTAL, 'Installing required tools (first run only, about 1 minute)...');
  if (!fs.existsSync(path.join(projectDir, 'node_modules', '@google', 'clasp'))) {
    if (!runInherit(npmCmd, ['install', '--no-audit', '--no-fund'])) {
      console.error('Could not install the required tools. Check your internet connection and try again.');
      process.exit(1);
    }
  }

  // 2. Google sign-in
  step(2, TOTAL, 'Signing in to Google with your personal Gmail...');
  if (process.argv.includes('--relogin') || !hasClaspAuth()) {
    console.log('A browser window will open. Choose your personal @gmail.com account and click "Allow".');
    if (!runInherit(npxCmd, ['clasp', 'login'])) {
      console.error('Google sign-in was not completed. Run the installer again.');
      process.exit(1);
    }
  } else {
    console.log('Already signed in. To use a different Gmail, run: Jeolsemiein_Install.bat --relogin');
  }

  // 3. Create Google Sheets + Apps Script project
  step(3, TOTAL, 'Creating your Google Sheets file and Apps Script project in your Google Drive...');
  let cfg = readClaspConfig();
  if (!cfg || !cfg.scriptId || cfg.scriptId === PLACEHOLDER_ID) {
    if (fs.existsSync(claspJsonPath)) fs.unlinkSync(claspJsonPath);
    // `clasp create` may overwrite src/appsscript.json, so keep our manifest and restore it afterwards.
    const manifestBackup = fs.readFileSync(srcManifestPath, 'utf8');
    let created = false;
    for (let attempt = 1; attempt <= 3 && !created; attempt++) {
      const res = runCapture(npxCmd, [
        'clasp', 'create', '--type', 'sheets', '--title', 'Jeolsemiein DB', '--rootDir', 'src'
      ]);
      if (res.ok) {
        created = true;
        break;
      }
      if (isApiDisabledError(res.out)) {
        console.log('\n[Action needed] The "Google Apps Script API" switch is OFF in your Google account.');
        console.log('A browser page will open. Turn "Google Apps Script API" ON, wait 1 minute, then come back here.');
        openInBrowser('https://script.google.com/home/usersettings');
        await rl.question('Press Enter after you turn it ON... ');
      } else {
        console.error(res.out);
        break;
      }
    }
    fs.writeFileSync(srcManifestPath, manifestBackup, 'utf8');
    if (!created) {
      console.error('Could not create the Google Sheets / Apps Script project. Read the message above and run the installer again.');
      process.exit(1);
    }
    cfg = readClaspConfig();
    if (!cfg || !cfg.scriptId) {
      console.error('The project was created, but .clasp.json is missing. Run the installer again.');
      process.exit(1);
    }
  } else {
    console.log(`Using your existing project (scriptId: ${cfg.scriptId}).`);
  }
  writeClaspConfig(cfg.scriptId, cfg.parentId);

  // 4. Push + deploy
  step(4, TOTAL, 'Uploading the app and publishing it as your private Web App...');
  let pushed = runInherit(npxCmd, ['clasp', 'push', '-f']);
  if (!pushed) {
    console.log('Upload failed once. If the "Google Apps Script API" switch was just turned on, it can take a minute.');
    openInBrowser('https://script.google.com/home/usersettings');
    await rl.question('Make sure the switch is ON, then press Enter to retry... ');
    pushed = runInherit(npxCmd, ['clasp', 'push', '-f']);
  }
  if (!pushed) {
    console.error('Could not upload the app. Run the installer again.');
    process.exit(1);
  }

  const dep = runCapture(npxCmd, ['clasp', 'deploy', '-d', 'Jeolsemiein auto install']);
  const depMatch = dep.out.match(/-\s+(AKfy[A-Za-z0-9_-]+)\s+@/) || dep.out.match(/-\s+([A-Za-z0-9_-]{30,})\s+@/);
  if (!dep.ok || !depMatch) {
    console.error(dep.out);
    console.error('Could not publish the Web App. Run the installer again.');
    process.exit(1);
  }
  const webAppUrl = `https://script.google.com/macros/s/${depMatch[1]}/exec`;
  const editorUrl = `https://script.google.com/d/${cfg.scriptId}/edit`;
  const sheetUrl = cfg.parentId ? `https://docs.google.com/spreadsheets/d/${cfg.parentId}/edit` : '';

  // 5. Save links, copy embed code, open browser
  step(5, TOTAL, 'Finishing up...');
  const embedHtml = `<iframe src="${webAppUrl}" title="Jeolsemiein" style="width:100%;min-height:920px;border:0;" allow="clipboard-write"></iframe>`;
  const copied = copyToClipboard(webAppUrl);

  const info = [
    'Jeolsemiein - My links',
    `Created: ${new Date().toISOString()}`,
    '',
    `Web App (open this):      ${webAppUrl}`,
    sheetUrl ? `Google Sheets (database): ${sheetUrl}` : '',
    `Apps Script editor:       ${editorUrl}`,
    '',
    'Google Sites embed code (Insert > Embed > Embed code):',
    embedHtml,
    ''
  ].filter((l) => l !== null).join(os.EOL);
  fs.writeFileSync(installInfoPath, info, 'utf8');

  console.log('==============================================================');
  console.log(' INSTALLATION COMPLETE');
  console.log('==============================================================');
  console.log(` Web App URL : ${webAppUrl}`);
  if (sheetUrl) console.log(` Sheets      : ${sheetUrl}`);
  console.log(` Saved to    : ${installInfoPath}`);
  if (copied) console.log(' The Web App URL is copied to your clipboard.');
  console.log('');
  console.log(' Next (one time only, in the browser that opens now):');
  console.log('  1. Click "Review permissions" and choose the same Gmail.');
  console.log('  2. If you see "Google hasn\'t verified this app": click "Advanced"');
  console.log('     > "Go to Jeolsemiein (unsafe)" > "Allow". This app is your own copy.');
  console.log('  3. The app opens. Your sheets are created and your Gmail is registered');
  console.log('     as admin automatically.');
  console.log('  4. In Google Sites: Insert > Embed > By URL > paste (Ctrl+V) > Insert > Publish.');
  console.log('==============================================================');

  rl.close();
  openInBrowser(webAppUrl);
}

main().catch((err) => {
  console.error('Unexpected error during installation:', err);
  process.exit(1);
});
