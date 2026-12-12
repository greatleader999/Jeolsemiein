# 절세미인 (節稅美人) — 관리회계 · 절세 의사결정 시스템

> 종업원 20명 내외의 중소기업(법인) 및 자영업자(개인사업자)를 위한 **Google Workspace (Google Sites + GAS + Google Sheets) 기반 능동형 관리회계·절세 의사결정 시스템**

## 핵심 기능
1. **경영 대시보드 (`taxService.gs`)**: 월별·분기·반기·기말 조회, 클릭 가능한 KPI 카드 + 마우스 리사이즈 슬라이딩 상세 창, 목표 영업이익률 수정 가능 3연장 계기판, K-GAAP/IFRS 표준 5종 재무보고서(요약·재무상태표·포괄손익·자본변동·현금흐름 + 항목별 설명/산식 툴팁), 7종 확장형 한도·세무조정 점검(중소·일반기업 접대비, 대수·운행기록별 업무용 승용차, 과세구간, 적격증빙, 불공제, 가지급금/성실신고, 기부금).
2. **매입·매출·비용 원장 (`ledgerService.gs`)**: 세금계산서·법인카드·현금영수증·간이영수증 수동 입력 및 CSV/엑셀 가져오기, `CLASSIFY_TX` 30~50건 배치 자동 분류, 불공제 매입세액 원가·비용 자동 산입.
3. **급여·보너스 시뮬레이터 (`payrollService.gs`)**: 주민등록번호 미수집 원칙 준수, 국민연금 상여 12개월 분할 기준소득월액 환산, `CORP_CEO`/`SOLE_OWNER` 고용·산재·필요경비 분기, 간이세액표 원천세 조회.
4. **정부·지자체 지원사업 매칭 (`grantService.gs`)**: 주 1회 공공 API/RSS 수집, 4분 30초 청크 이어받기(6분 실행 제한 방어), 4종 세무처리(익금산입·세액공제·비용절감 바우처·비과세) 대시보드 반영.
5. **세율·4대보험 버전 관리 (`taxRateUpdateService.gs`)**: `effective_from` ~ `effective_to` 유효기간 관리, `validateDraftRates` 수학적 검산 게이트, `LockService` 하의 `DRAFT` → `ACTIVE` 원자적 승인 전환.
6. **절세AI 챗봇 (`llm/router.gs` + `client/app.html`)**: Gemini·OpenAI·Claude·OpenAI 호환 어댑터, 429/5xx 지수 백오프 재시도 및 자동 폴백, 실시간 손익·재무보고서·세율·용어·메뉴·지원사업 통합 질의.

---

## 로컬 개발 및 검증

```bash
cd jeolsemiein-erp
npm install
npm test              # Vitest 단위 테스트 (세무·급여·세율검산·LLM 라우터)
npm run typecheck     # TypeScript 타입 검사
npm run build:preview # dist/index.html 단일 미리보기 번들 생성 & JS 문법 검사
```

## 개인 Google Sites · 개인 Gmail 5분 설치 가이드 (비개발자용)

이 프로젝트를 GitHub에서 포크하거나 ZIP으로 내려받은 일반 사용자는 **개발 도구(`node`, `clasp`) 설치 없이도** 본인의 개인 Google 계정만으로 개인 Google Sites 포털을 즉시 구축할 수 있습니다.

1. **내 개인 Google Sheets 생성**: [Google Sheets](https://sheets.google.com)에서 새 스프레드시트를 만듭니다 (제목 예: `절세미인_원장_DB`).
2. **Apps Script 코드 붙여넣기**: 시트 상단 메뉴 **`확장 프로그램` → `Apps Script`** 클릭 후 [`src/`](./src/) 폴더의 `.gs` 파일과 [`src/client/`](./src/client/)의 `.html` 파일(`client/index`, `client/styles`, `client/app` 이름으로 HTML 파일 생성) 및 `appsscript.json`을 그대로 추가합니다.
3. **초기 시트 및 본인 계정 자동 등록**: Apps Script 편집기 상단 함수 드롭다운에서 **`initSheets`** 를 선택하고 **`▶ 실행`** 을 누릅니다.
   - 8개 시트와 2026년 기준 법정 세율·4대보험 시드가 자동 생성되며, **실행한 본인의 `@gmail.com` 계정이 자동으로 대표자(`CEO`) 권한으로 등록**됩니다.
4. **웹 앱 배포 URL 받기**: 우측 상단 **`배포` → `새 배포` → 유형: 웹 앱** 선택 → 다음 사용자 권한으로 실행: **`나`** / 액세스 권한이 있는 사용자: **`모든 사용자`** 선택 후 배포하고 `/exec` URL을 복사합니다. *(비인가 외부인은 `assertAuthorizedUser()`가 차단합니다.)*
5. **내 개인 Google Sites에 연결**: [Google Sites](https://sites.google.com)에서 본인 사이트를 새로 만들고 **`공유` 설정을 본인·직원 Gmail 계정으로만 제한**한 뒤, 본문에 **`삽입 → URL 기준`** 으로 복사한 `/exec` URL을 전체 너비로 붙여넣고 게시합니다.

---

## Google Apps Script (`clasp`) 개발자 CLI 배포 및 Google Sites 연동

1. Google Cloud Console에서 **Desktop OAuth 2.0 Client ID (`client_secret.json`)** 발급 (`clasp` 기본 OAuth 클라이언트 2027-03-01 종료 대비):
   ```bash
   npx clasp login --creds client_secret.json
   ```
2. `.clasp.json`의 `scriptId`를 본인의 Google Apps Script 프로젝트 ID로 변경 후 푸시:
   ```bash
   npm run gas:push
   ```
3. GAS 편집기에서 `initSheets()`를 최초 1회 실행해 8개 시트 스키마와 2026년 기준 요율 시드를 생성하고, `installTriggers()`로 주간/월간 자동 배치를 등록합니다.
4. 웹 앱 배포 (최초 배포 후에는 Google Sites 임베드 URL 유지를 위해 `-i <DEPLOYMENT_ID>` 고정):
   ```bash
   npx clasp deploy -d "v1.0.0"
   ```
5. Google Sites에 접속해 새 사이트를 생성하고 공유 권한을 사내 사용자 또는 허용된 개인 Gmail 화이트리스트(`Config_Company.allowed_emails`)로 제한한 뒤 `/exec` URL을 전체 너비로 임베드합니다.
