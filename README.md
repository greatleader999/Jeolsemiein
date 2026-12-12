# 절세미인 (節稅美人)

> **Perfect Tax and Accounting Solutions for SMEs and Sole Proprietors**  
> 종업원 20명 내외의 중소기업(법인) 및 자영업자(개인사업자)를 위한 **Google Workspace(개인 Google Sites · Google Apps Script · Google Sheets) 기반 관리회계 및 절세 의사결정 시스템**

---

## 주요 구성
- **[`jeolsemiein-erp/`](./jeolsemiein-erp/)**: Google Apps Script 백엔드·세무/급여 엔진·6개 탭 프론트엔드 SPA 및 Vitest 단위 테스트
- **[`jeolsemiein-erp/README.md`](./jeolsemiein-erp/README.md)**: 개인 Google Sites 5분 무설치 배포 가이드, 개발자용 `clasp` CLI 배포 및 전체 기능 안내

## 가장 쉬운 시작 방법 (2가지 중 선택)

이 저장소에는 제작자의 개인 Google Sites나 시트 ID가 전혀 하드코딩되어 있지 않습니다. 포크·다운로드 후 아래 **방법 A** 또는 **방법 B**로 바로 사용하실 수 있습니다.

### 방법 A. 원클릭 자동 설치 · 내 Google Sheets + 개인 Google Sites 연동
- **Windows**: 루트의 [`절세미인_자동설치_실행하기.bat`](./절세미인_자동설치_실행하기.bat) 더블클릭
- **macOS / Linux**: `./install.sh` 실행 (또는 `cd jeolsemiein-erp && npm run setup`)
- **자동으로 처리되는 작업**:
  1. 개인 `@gmail.com` 로그인 (`clasp login`)
  2. 본인 Google Drive에 **`절세미인 (節稅美人) — 관리회계 DB`** Google Sheets 및 Apps Script 자동 생성
  3. 전체 소스 푸시 및 웹 앱(`/exec`) 자동 배포 + 첫 접속 시 8개 시트와 **`admin_email`·`allowed_emails`에 본인 Gmail 자동 등록**
  4. **Google Sites 임베드 HTML**을 클립보드에 자동 복사하고 개인 Google Sites 편집기(`sites.google.com/new`) 열기 → 우측 **삽입 → 임베드 코드**에 `Ctrl+V` 후 게시하면 완료!
  > *(참고: 최신 Google Sites(2016+)는 외부 API로 페이지 위젯을 직접 삽입하는 기능을 제공하지 않아 최초 1회 `Ctrl+V` 붙여넣기로 연결합니다.)*

### 방법 B. 웹브라우저 즉시 실행 · GitHub Pages로 Google Sites에 바로 넣기 (Apps Script 설치 없음)
- **로컬 PC에서 바로 실행**: [`절세미인_웹브라우저_바로실행.html`](./절세미인_웹브라우저_바로실행.html) 파일을 웹브라우저로 열면 서버·계정 설정 없이 바로 동작하며, 입력한 전표·직원·회사 설정은 브라우저(`localStorage`)에 자동 저장됩니다.
- **GitHub Pages + 내 Google Sites 연결**: 이 저장소를 포크한 뒤 **GitHub `Settings → Pages` → Source: `Deploy from a branch` (`main` / `/docs`)** 를 선택하면 즉시 전용 웹 URL이 생성됩니다. 앱 내 **환경설정 → `Sites 임베드 HTML 복사` / `URL 복사`** 버튼으로 본인 Google Sites에 바로 삽입할 수 있습니다. ([상세 가이드](./jeolsemiein-erp/README.md))

## 빠른 시작 (로컬 테스트 & 미리보기)
```bash
cd jeolsemiein-erp
npm install
npm test              # Vitest 단위 테스트 실행
npm run typecheck     # TypeScript 타입 검증
npm run build:preview # dist/index.html 생성
```

## 보안 및 무상(Apache-2.0) 배포 안내 (BYOK)
- 본 저장소에는 API 키, OAuth 인증 파일(`client_secret*.json`), 주민등록번호 등 개인식별정보가 **전혀 포함되어 있지 않습니다**.
- 사용자는 본인의 Google 계정(Apps Script + Google Sheets)과 본인의 Gemini/OpenAI/Claude 및 공공데이터/법제처 API 키를 GAS `ScriptProperties` 또는 설정 탭에 직접 등록하여 사용합니다.
