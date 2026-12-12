#!/usr/bin/env node
/**
 * 절세미인 (節稅美人) 원클릭 자동 설치 · 배포 스크립트
 *
 * 1. 개인 Gmail OAuth 로그인 (`clasp login`)
 * 2. 본인 계정에 Google Sheets + Google Apps Script 프로젝트 자동 생성 (`clasp create --type sheets`)
 * 3. `rootDir: "src"` 보정 후 전체 소스 푸시 (`clasp push -f`)
 * 4. 웹 앱 배포(`/exec` URL 발급) — 첫 접속 시 `ensureAutoProvisioned()`가 8개 시트 및 본인 Gmail `admin_email`·`allowed_emails`를 자동 등록
 * 5. 클립보드에 Google Sites 임베드 HTML 복사 + 웹 앱 & 개인 Google Sites(`sites.google.com/new`) 브라우저 자동 실행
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
const claspExamplePath = path.join(projectDir, '.clasp.example.json');
const isWin = process.platform === 'win32';
const npxCmd = isWin ? 'npx.cmd' : 'npx';
const npmCmd = isWin ? 'npm.cmd' : 'npm';

function logStep(step, msg) {
  console.log(`\n[${step}] ${msg}`);
}

function runInherit(cmd, args, cwd = projectDir) {
  const res = spawnSync(cmd, args, {
    cwd,
    stdio: 'inherit',
    shell: isWin
  });
  return res.status === 0;
}

function runCapture(cmd, args, cwd = projectDir) {
  const res = spawnSync(cmd, args, {
    cwd,
    encoding: 'utf8',
    shell: isWin
  });
  return {
    ok: res.status === 0,
    stdout: String(res.stdout || ''),
    stderr: String(res.stderr || '')
  };
}

function openInBrowser(url) {
  try {
    if (isWin) {
      spawnSync('cmd', ['/c', 'start', '', url], { stdio: 'ignore', shell: false });
    } else if (process.platform === 'darwin') {
      spawnSync('open', [url], { stdio: 'ignore' });
    } else {
      spawnSync('xdg-open', [url], { stdio: 'ignore' });
    }
  } catch {
    // non-fatal
  }
}

function copyToClipboard(text) {
  try {
    if (isWin) {
      execSync('clip', { input: text });
      return true;
    }
    if (process.platform === 'darwin') {
      execSync('pbcopy', { input: text });
      return true;
    }
    execSync('xclip -selection clipboard', { input: text });
    return true;
  } catch {
    return false;
  }
}

function hasClaspAuth() {
  const homeRc = path.join(os.homedir(), '.clasprc.json');
  const localRc = path.join(projectDir, '.clasprc.json');
  return fs.existsSync(homeRc) || fs.existsSync(localRc);
}

function readClaspConfig() {
  if (!fs.existsSync(claspJsonPath)) return null;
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

async function main() {
  console.log('==============================================================');
  console.log('  절세미인 (節稅美人) — 개인 Gmail · Google Sites 원클릭 설치');
  console.log('==============================================================');

  const nodeMajor = Number(process.versions.node.split('.')[0] || 0);
  if (nodeMajor < 18) {
    console.error(`Node.js 18 이상이 필요합니다. (현재: ${process.version})`);
    process.exit(1);
  }

  // 1. 의존성 설치 및 브라우저 실행 번들 생성
  logStep('1/6', '필수 패키지 확인 및 웹브라우저 단독 실행 파일 생성 중...');
  if (!fs.existsSync(path.join(projectDir, 'node_modules'))) {
    if (!runInherit(npmCmd, ['install'])) {
      console.error('npm install에 실패했습니다.');
      process.exit(1);
    }
  }
  runInherit(npmCmd, ['run', 'build:preview']);

  // 2. 개인 Gmail 로그인 (clasp login)
  const forceLogin = process.argv.includes('--relogin');
  logStep('2/6', 'Google 계정(개인 Gmail) 인증 확인 중...');
  if (forceLogin || !hasClaspAuth()) {
    console.log('브라우저 창이 열리면 절세미인을 설치할 개인 @gmail.com 계정으로 로그인하고 권한을 허용해 주세요.');
    if (!runInherit(npxCmd, ['clasp', 'login'])) {
      console.error('Google 계정 로그인(clasp login)이 완료되지 않았습니다.');
      process.exit(1);
    }
  } else {
    console.log('기존 clasp 인증(.clasprc.json)이 확인되었습니다. 다른 Gmail로 바꾸려면 --relogin 옵션을 사용하세요.');
  }

  // 3. Google Sheets + Apps Script 프로젝트 자동 생성
  logStep('3/6', '본인 Google Drive에 관리회계 시트 및 Apps Script 생성 중...');
  let claspCfg = readClaspConfig();
  if (!claspCfg || !claspCfg.scriptId || claspCfg.scriptId === 'REPLACE_WITH_GAS_SCRIPT_ID') {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    let created = false;
    for (let attempt = 0; attempt < 2; attempt++) {
      const res = runCapture(npxCmd, [
        'clasp',
        'create',
        '--type',
        'sheets',
        '--title',
        '절세미인 (節稅美人) — 관리회계 DB',
        '--rootDir',
        'src'
      ]);
      const combined = res.stdout + '\n' + res.stderr;
      if (res.ok) {
        created = true;
        break;
      }
      if (combined.includes('Apps Script API') || combined.includes('usersettings')) {
        console.log('\n[안내] Google Apps Script API 스위치가 꺼져 있습니다.');
        console.log('방금 열리는 브라우저 화면에서 "Google Apps Script API"를 [사용]으로 켜신 뒤 Enter를 누르세요.');
        openInBrowser('https://script.google.com/home/usersettings');
        await rl.question('스위치를 켠 뒤 Enter 키를 눌러 계속 진행하세요... ');
      } else {
        console.error(combined);
        break;
      }
    }
    rl.close();

    if (!created) {
      if (fs.existsSync(claspExamplePath) && !fs.existsSync(claspJsonPath)) {
        fs.copyFileSync(claspExamplePath, claspJsonPath);
      }
      console.error('Google Sheets/Apps Script 프로젝트 자동 생성에 실패했습니다. 위 오류를 확인한 뒤 다시 실행해 주세요.');
      process.exit(1);
    }

    // clasp create는 rootDir를 덮어쓰거나 루트 appsscript.json을 만들 수 있으므로 src 기준으로 보정
    claspCfg = readClaspConfig();
    if (claspCfg && claspCfg.scriptId) {
      writeClaspConfig(claspCfg.scriptId, claspCfg.parentId);
    }
    const strayRootManifest = path.join(projectDir, 'appsscript.json');
    const srcManifest = path.join(projectDir, 'src', 'appsscript.json');
    if (fs.existsSync(strayRootManifest) && fs.existsSync(srcManifest)) {
      // rootDir: "src"가 우선 사용되므로 루트에 새로 생긴 기본 매니페스트는 정리하지 않아도 되지만 혼동 방지를 위해 유지/안내
    }
  } else {
    writeClaspConfig(claspCfg.scriptId, claspCfg.parentId);
    console.log(`기존 연결된 Apps Script 프로젝트를 사용합니다 (scriptId: ${claspCfg.scriptId})`);
  }

  // 4. 코드 푸시
  logStep('4/6', '절세미인 백엔드(.gs) 및 6개 탭 UI(.html) 업로드 중...');
  if (!runInherit(npxCmd, ['clasp', 'push', '-f'])) {
    console.error('clasp push에 실패했습니다.');
    process.exit(1);
  }

  // 5. 웹 앱 배포 및 URL 추출
  logStep('5/6', 'Google 웹 앱 배포 및 개인 URL 생성 중...');
  const deployRes = runCapture(npxCmd, ['clasp', 'deploy', '-d', '절세미인 자동 설치 배포']);
  console.log(deployRes.stdout);
  if (!deployRes.ok) {
    console.error(deployRes.stderr);
    console.error('웹 앱 배포에 실패했습니다. Apps Script 편집기에서 직접 배포할 수 있습니다.');
    process.exit(1);
  }

  const depMatch = (deployRes.stdout + '\n' + deployRes.stderr).match(/-\s+([A-Za-z0-9_-]{20,})\s+@/);
  const deploymentId = depMatch ? depMatch[1] : '';
  const webAppUrl = deploymentId
    ? `https://script.google.com/macros/s/${deploymentId}/exec`
    : `https://script.google.com/d/${readClaspConfig()?.scriptId || ''}/edit`;

  const embedHtml = `<iframe src="${webAppUrl}" title="절세미인 (節稅美人) 관리회계·절세 ERP" style="width:100%;min-height:920px;border:0;border-radius:12px;" allow="clipboard-write"></iframe>`;
  const copied = copyToClipboard(embedHtml);

  // 6. 자동 실행 & Google Sites 연결 안내
  logStep('6/6', '설치 완료! 개인 Gmail 자동 등록 및 Google Sites 연결을 실행합니다...');
  console.log('--------------------------------------------------------------');
  console.log(`1) 배포된 내 웹 앱 URL : ${webAppUrl}`);
  console.log(`2) 로컬 브라우저 즉시 실행: ${path.join(repoRoot, '절세미인_웹브라우저_바로실행.html')}`);
  if (copied) {
    console.log('3) Google Sites [임베드 코드]가 클립보드에 자동 복사되었습니다!');
  }
  console.log('--------------------------------------------------------------');
  console.log('[자동 등록 안내]');
  console.log('• 잠시 후 열리는 웹 앱 URL에 본인 Gmail로 최초 1회 권한 승인만 누르면,');
  console.log('  8개 시트 생성 + admin_email + allowed_emails에 본인 Gmail이 자동 등록됩니다.');
  console.log('[개인 Google Sites 마무리 (1회 붙여넣기)]');
  console.log('• 신규 Google Sites는 Google 정책상 외부 API로 위젯을 직접 삽입할 수 없습니다.');
  console.log('• 함께 열리는 Google Sites 창에서 우측 [삽입 → 임베드 → 임베드 코드]에');
  console.log('  Ctrl+V 로 붙여넣고 [게시]를 누르면 내 Google Sites에서 바로 동작합니다.');

  openInBrowser(webAppUrl);
  openInBrowser('https://sites.google.com/new');
}

main().catch((err) => {
  console.error('설치 중 오류가 발생했습니다:', err);
  process.exit(1);
});
