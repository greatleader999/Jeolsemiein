/**
 * @file main.gs
 * @description GAS V8 웹 앱 진입점(doGet), 템플릿 include, 시트 초기화(initSheets), 트리거 설치, 클라이언트 google.script.run API
 */

function doGet(e) {
  ensureAutoProvisioned();
  var user = assertAuthorizedUser();
  var tmpl = HtmlService.createTemplateFromFile('client/index');
  tmpl.activeUserJson = JSON.stringify(user);
  return tmpl.evaluate()
    .setTitle('절세미인 (節稅美人) — 관리회계·절세 데스크')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function include(filename) {
  return HtmlService.createHtmlOutputFromFile(filename).getContent();
}

/**
 * 8개 Google Sheets 스키마 생성 및 2026년 기준 초기 데이터 적재 (멱등성 보장)
 */
function initSheets() {
  var schemaRes = ensureSheetSchemas();
  seedInitialDataIfNeeded();
  return { ok: true, schemas: schemaRes };
}

/**
 * 주간 지원사업 동기화 + 법령 개정 감지 자동 트리거 등록
 */
function installTriggers() {
  var triggers = ScriptApp.getProjectTriggers();
  triggers.forEach(function (t) {
    var fn = t.getHandlerFunction();
    if (fn === 'runWeeklyGrantSync' || fn === 'checkLawApiUpdates') {
      ScriptApp.deleteTrigger(t);
    }
  });
  ScriptApp.newTrigger('runWeeklyGrantSync')
    .timeBased()
    .onWeekDay(ScriptApp.WeekDay.MONDAY)
    .atHour(8)
    .create();
  ScriptApp.newTrigger('checkLawApiUpdates')
    .timeBased()
    .onMonthDay(1)
    .atHour(7)
    .create();
  return { ok: true, message: '주간 지원사업(월 08:00) 및 법령 개정(매월 1일 07:00) 트리거가 등록되었습니다.' };
}

/**
 * 등록된 LLM 공급자별 JSON 응답 연결 검증
 */
function testAllProviders() {
  assertAuthorizedUser();
  var cfg = getLlmConfig();
  var results = {};
  var providers = ['gemini', 'openai', 'claude', 'openai_compat'];
  var spec = buildPromptSpec('ADVISORY_BONUS', {
    profitBefore: 235000000,
    bonusTotal: 40000000,
    employerInsDelta: 4000000,
    taxSavingEst: 8400000,
    netCashOut: 35600000
  });
  providers.forEach(function (p) {
    if (!cfg.keys[p]) {
      results[p] = { ok: false, reason: 'API_KEY_NOT_CONFIGURED' };
      return;
    }
    try {
      var resp = callLLM({
        taskType: 'ADVISORY_BONUS',
        provider: p,
        systemPrompt: spec.systemPrompt,
        userPrompt: spec.userPrompt,
        responseSchema: spec.responseSchema,
        temperature: 0.1
      });
      results[p] = { ok: true, model: resp.model };
    } catch (err) {
      results[p] = { ok: false, reason: String(err.message || err) };
    }
  });
  return results;
}

// ==================== 클라이언트(google.script.run) 노출 API ====================

function apiGetBootstrapData() {
  var prov = ensureAutoProvisioned();
  var user = assertAuthorizedUser();
  var company = getCompanyConfigMap();
  var ssId = prov && prov.spreadsheetId ? prov.spreadsheetId : '';
  var webAppUrl = '';
  try { webAppUrl = ScriptApp.getService().getUrl() || ''; } catch (err) { webAppUrl = ''; }
  return {
    user: user,
    webAppUrl: webAppUrl,
    spreadsheetId: ssId,
    spreadsheetUrl: ssId ? ('https://docs.google.com/spreadsheets/d/' + ssId) : '',
    settings: getMaskedSettings(company),
    txRows: readSheetAsObjects('Tx_Ledger'),
    employees: readSheetAsObjects('Master_Employees'),
    grants: readSheetAsObjects('Grants_Matched'),
    taxRates: readSheetAsObjects('Config_TaxRates'),
    simplifiedTaxTable: readSheetAsObjects('Config_SimplifiedTaxTable')
  };
}

function apiAddManualTransaction(tx) {
  assertAuthorizedUser();
  return addManualTransaction(tx);
}

function apiImportTransactionsCsv(csvText, sourceType) {
  assertAuthorizedUser();
  return importTransactionsCsv(csvText, sourceType);
}

function apiRunAiClassification(batchSize) {
  assertAuthorizedUser();
  return classifyPendingTransactions(batchSize || 30);
}

function apiConfirmTransaction(txId, accountCode, vatDeductible) {
  assertAuthorizedUser();
  return confirmTransaction(txId, accountCode, vatDeductible);
}

function apiSimulateBonus(input) {
  assertAuthorizedUser();
  var company = getCompanyConfigMap();
  var txRows = readSheetAsObjects('Tx_Ledger');
  var annualStats = aggregatePeriodLedger(txRows);
  return simulateYearEndBonus(input, {
    entityType: company.entity_type || 'CORP',
    isSme: company.is_sme !== 'N',
    employees: readSheetAsObjects('Master_Employees'),
    rateRows: readSheetAsObjects('Config_TaxRates'),
    profitBefore: Math.max(0, annualStats.opProfit)
  });
}

function apiToggleGrantSim(grantId, applyFlag) {
  assertAuthorizedUser();
  return toggleGrantSimulation(grantId, applyFlag);
}

function apiTriggerManualGrantSync() {
  assertAuthorizedUser();
  return runWeeklyGrantSync();
}

function apiApproveDraftRates(ruleIds) {
  var user = assertAuthorizedUser();
  return approveDraftRates(ruleIds, user.email);
}

function apiSaveCompanyProfile(profilePatch) {
  assertAuthorizedUser();
  return saveCompanyConfigMap(profilePatch);
}

function apiSaveApiSecrets(secretsPayload) {
  assertAuthorizedUser();
  return saveSecrets(secretsPayload);
}

function apiAskJeolseAi(question, contextSummary) {
  assertAuthorizedUser();
  return answerJeolseAiQuery(question, contextSummary);
}
