# 절세미인 (節稅美人) 에이전트 구현 제약 규칙 (AGENTS.md)

본 프로젝트(`jeolsemiein-erp/`)의 모든 코드 수정·추가 시 아래 6대 원칙을 절대 위반할 수 없다.

1. **결정론적 세무·회계 연산과 AI 추론의 엄격한 분리**
   - 세율 구간, 4대보험 상·하한, 근로소득 간이세액표, 부가가치세(일반·간이·면세), 법인세/종합소득세, 최저한세(7%), 접대비·승용차 한도, 5종 재무제표 산출은 **100% 결정론적 JS/GAS 함수(`taxService.gs`, `payrollService.gs`)**로만 처리한다.
   - LLM(`llm/router.gs`)은 `CLASSIFY_TX`, `EVALUATE_GRANT`, `ADVISORY_BONUS`, `PARSE_TAX_UPDATE`, `CHAT_JEOLSE_AI`에만 사용한다.

2. **고유식별정보(주민등록번호 등) 미수집 원칙**
   - `Master_Employees` 및 모든 Google Sheets·로그·클라이언트 코드에 주민등록번호, 외국인등록번호, 계좌 비밀번호 컬럼을 생성하거나 수집하지 않는다.

3. **API 키 서버측 격리 및 마스킹 강제**
   - `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `CUSTOM_API_KEY`, `BIZINFO_API_KEY`, `LAW_API_OC`는 반드시 `PropertiesService.getScriptProperties()`에만 저장한다.
   - `getMaskedSettings()`를 포함한 어떠한 클라이언트 응답이나 시트 셀에도 평문 키를 반환하지 않는다.

4. **유효기간 기반 세율 관리 + Human-in-the-Loop 승인**
   - 모든 세율·4대보험 요율은 `effective_from` ~ `effective_to`와 `status`(`DRAFT` | `ACTIVE` | `ARCHIVED`)로 관리한다.
   - `PARSE_TAX_UPDATE`로 추출된 요율은 `validateDraftRates()` 수학적 검산 후 `DRAFT`로만 적재하며, 관리자가 UI에서 승인(`approveDraftRates`)할 때만 `ACTIVE`로 전환한다.

5. **동시성 제어(`LockService`) 및 GAS 6분 실행 제한 방어**
   - 모든 시트 변경(행 추가/교체, 전표 확정, `DRAFT` 승인)은 `LockService.getScriptLock()` (`tryLock(15000)` + `finally { releaseLock() }`)으로 보호한다.
   - 대량 API/LLM 배치는 4분 30초 경과 또는 청크 상한 도달 시 상태를 `PropertiesService`에 저장하고 후속 트리거로 이어받는다.

6. **인가 사용자 검증 (`assertAuthorizedUser`)**
   - `doGet()` 및 모든 공개 API 함수는 사내 Workspace 도메인 또는 `Config_Company.allowed_emails` 화이트리스트(개인 `@gmail.com` 포함)와 RBAC 역할을 검증해야 한다.
