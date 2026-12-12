# 절세미인 (節稅美人)

> **Perfect Tax and Accounting Solutions for SMEs and Sole Proprietors**  
> 종업원 20명 내외의 중소기업(법인) 및 자영업자(개인사업자)를 위한 **Google Workspace(개인 Google Sites · Google Apps Script · Google Sheets) 기반 관리회계 및 절세 의사결정 시스템**

---

## 주요 구성
- **[`jeolsemiein-erp/`](./jeolsemiein-erp/)**: Google Apps Script 백엔드·세무/급여 엔진·6개 탭 프론트엔드 SPA 및 Vitest 단위 테스트
- **[`jeolsemiein-erp/README.md`](./jeolsemiein-erp/README.md)**: 개인 Google Sites 5분 무설치 배포 가이드, 개발자용 `clasp` CLI 배포 및 전체 기능 안내

## 개인 Google Sites로 바로 사용하기 (내 Google 계정 전용)
이 저장소는 제작자의 개인 Google Sites나 시트 ID가 전혀 하드코딩되어 있지 않습니다. GitHub에서 포크·다운로드하신 뒤:
1. **본인 Google Drive**에 새 Google Sheets 생성 → **확장 프로그램 → Apps Script** 열기
2. [`jeolsemiein-erp/src/`](./jeolsemiein-erp/src/) 파일 복사 후 `initSheets()` 1회 실행(본인 Gmail 자동 CEO 등록)
3. **배포 → 새 배포(웹 앱)** URL(`/exec`)을 **본인의 개인 Google Sites(`sites.google.com`)** 에 `삽입 → URL 기준`으로 붙여넣어 사용 ([상세 5분 설치 가이드](./jeolsemiein-erp/README.md#개인-google-sites--개인-gmail-5분-설치-가이드-비개발자용))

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
