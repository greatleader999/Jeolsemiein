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

## 설치

일반 사용자 설치는 **원클릭 자동 설치** 한 가지만 지원합니다. 상위 폴더의 설명서를 따라 주세요.

- 한국어: [../README.md](../README.md)
- English: [../README.en.md](../README.en.md)

설치 파일 `Jeolsemiein_Install.bat` 은 내부적으로 [`scripts/auto-install.mjs`](./scripts/auto-install.mjs) (`npm run setup`) 를 실행합니다. 웹 앱 첫 접속 시 `main.gs` 의 `ensureAutoProvisioned()` 가 8개 시트 생성과 로그인한 Gmail의 `admin_email` · `allowed_emails` 등록을 자동으로 처리합니다.
