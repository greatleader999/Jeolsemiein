---
name: gas-clasp-workflow
description: Google Apps Script(GAS V8) 및 @google/clasp 기반 절세미인(jeolsemiein-erp) 개발, 배치 I/O, 테스트, 고정 배포 워크플로우
---

# GAS & Clasp Workflow Skill (절세미인)

## 1. GAS V8 코딩 규칙
- `SpreadsheetApp` 접근 시 셀 단위 `getRange(i, j).getValue()` / `setValue()` 루프를 금지하고 반드시 `getDataRange().getValues()` / `setValues()` 배치로 처리한다.
- 모든 `.gs` 파일은 GAS 전역 스코프 호환과 함께 파일 최하단에 `if (typeof module !== 'undefined' && module.exports) { module.exports = { ... }; }`를 유지해 Vitest 로컬 단위 테스트가 가능하도록 한다.
- `UrlFetchApp.fetch(url, { muteHttpExceptions: true })`를 사용해 429/5xx 응답 코드를 직접 검사하고 지수 백오프 재시도를 수행한다.

## 2. 인증 (`clasp login --creds`)
- **`clasp` 기본 OAuth 클라이언트 지원 종료(2027-03-01 예정)**에 대비하여 Google Cloud Console에서 자체 **Desktop OAuth 2.0 Client ID (`client_secret.json`)**를 발급받아 아래 명령으로 인증한다.
  ```bash
  npx clasp login --creds client_secret.json
  ```

## 3. 푸시 및 고정 URL 배포
Google Sites `<iframe>` 임베드 URL(`/exec`)이 버전 업데이트 시에도 변경되지 않도록 최초 배포 이후에는 반드시 **고정 Deployment ID**를 사용한다.
```bash
npm test
npm run typecheck
npx clasp push
# 최초 배포
npx clasp deploy -d "v1.0.0"
# 이후 업데이트 (Deployment ID 유지)
npx clasp deploy -i <DEPLOYMENT_ID> -d "v1.0.1"
```
