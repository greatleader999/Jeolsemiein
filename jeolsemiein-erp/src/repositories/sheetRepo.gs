/**
 * @file repositories/sheetRepo.gs
 * @description 8개 표준 Google Sheets 스키마 보장, LockService 동시성 제어, 배치 CRUD 및 유효기간 세율 조회
 * 주의: 주민등록번호·외국인등록번호·계좌 비밀번호 컬럼을 절대 생성하지 않는다.
 */

var SHEET_SCHEMAS = {
  Config_Company: ['key', 'value', 'description', 'updated_at'],
  Config_TaxRates: [
    'rule_id', 'category', 'code', 'effective_from', 'effective_to',
    'bracket_min', 'bracket_max', 'rate', 'deduction', 'cap_min', 'cap_max',
    'payer_type', 'status', 'legal_basis', 'approved_by', 'approved_at'
  ],
  Config_SimplifiedTaxTable: [
    'effective_from', 'effective_to', 'salary_min', 'salary_max',
    'dep_1', 'dep_2', 'dep_3', 'dep_4', 'dep_5', 'dep_6',
    'dep_7', 'dep_8', 'dep_9', 'dep_10', 'dep_11',
    'child_deduction_rule', 'status'
  ],
  Master_Employees: [
    'emp_id', 'name', 'email', 'employment_type', 'hire_date',
    'is_youth', 'dependents_count', 'children_8_20_count',
    'base_salary', 'non_tax_meal', 'status'
  ],
  Tx_Ledger: [
    'tx_id', 'tx_date', 'evidence_type', 'type', 'vendor', 'description',
    'supply_amt', 'vat_amt', 'total_amt', 'account_code',
    'vat_deductible', 'ai_confidence', 'confirmed'
  ],
  Payroll_Bonus_Sim: [
    'sim_id', 'created_at', 'scenario_name', 'bonus_total',
    'employer_ins_delta', 'tax_saving_est', 'net_profit_est',
    'cash_balance_est', 'ai_comment'
  ],
  Grants_Matched: [
    'grant_id', 'source', 'title', 'agency', 'deadline', 'url',
    'fit_score', 'est_cash_benefit', 'tax_treatment', 'min_tax_exempt',
    'summary', 'apply_to_sim', 'notified'
  ],
  Log_LLM_Usage: [
    'timestamp', 'task_type', 'provider', 'model',
    'input_tokens', 'output_tokens', 'status', 'error_msg'
  ]
};

/**
 * 스크립트 잠금(LockService) 내에서 콜백을 실행한다.
 * @param {Function} fn
 * @returns {*}
 */
function withScriptLock(fn) {
  if (typeof LockService === 'undefined') {
    return fn();
  }
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(15000)) {
    throw new Error('LOCK_TIMEOUT: 다른 사용자가 데이터를 수정 중입니다. 잠시 후 다시 시도하세요.');
  }
  try {
    return fn();
  } finally {
    lock.releaseLock();
  }
}

/**
 * 바인딩 또는 PropertiesService.SPREADSHEET_ID 기반 스프레드시트를 반환한다.
 * 독립 웹 앱 최초 실행 시 바인딩된 시트가 없으면 자동으로 새 스프레드시트를 생성해 연결한다.
 * @returns {GoogleAppsScript.Spreadsheet.Spreadsheet}
 */
function getSpreadsheet_() {
  var props = typeof PropertiesService !== 'undefined' ? PropertiesService.getScriptProperties() : null;
  var ssId = props ? props.getProperty('SPREADSHEET_ID') : null;
  if (ssId) {
    return SpreadsheetApp.openById(ssId);
  }
  var active = SpreadsheetApp.getActiveSpreadsheet();
  if (active) {
    if (props) props.setProperty('SPREADSHEET_ID', active.getId());
    return active;
  }
  if (typeof SpreadsheetApp !== 'undefined' && typeof SpreadsheetApp.create === 'function') {
    var created = SpreadsheetApp.create('절세미인 (節稅美人) — 관리회계 DB');
    if (props && created && created.getId) {
      props.setProperty('SPREADSHEET_ID', created.getId());
    }
    return created;
  }
  throw new Error('SPREADSHEET_NOT_FOUND: ScriptProperties에 SPREADSHEET_ID를 설정하거나 시트에 바인딩하세요.');
}

/**
 * 현재 연결된 스프레드시트 ID를 반환한다.
 * @returns {string}
 */
function getSpreadsheetId() {
  var ss = getSpreadsheet_();
  return ss && ss.getId ? ss.getId() : '';
}

/**
 * 8개 시트의 존재와 1행 헤더를 멱등성 있게 보장한다.
 * @returns {{created: string[], verified: string[]}}
 */
function ensureSheetSchemas() {
  return withScriptLock(function () {
    var ss = getSpreadsheet_();
    var created = [];
    var verified = [];

    Object.keys(SHEET_SCHEMAS).forEach(function (name) {
      var headers = SHEET_SCHEMAS[name];
      var sheet = ss.getSheetByName(name);
      if (!sheet) {
        sheet = ss.insertSheet(name);
        sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
        sheet.setFrozenRows(1);
        created.push(name);
      } else {
        var lastCol = Math.max(sheet.getLastColumn(), headers.length);
        var existingHeaders = sheet.getLastRow() >= 1
          ? sheet.getRange(1, 1, 1, lastCol).getValues()[0]
          : [];
        var missing = [];
        headers.forEach(function (h) {
          if (existingHeaders.indexOf(h) === -1) missing.push(h);
        });
        if (sheet.getLastRow() === 0 || missing.length === headers.length) {
          sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
          sheet.setFrozenRows(1);
        } else if (missing.length > 0) {
          var startCol = existingHeaders.filter(function (v) { return v !== ''; }).length + 1;
          sheet.getRange(1, startCol, 1, missing.length).setValues([missing]);
        }
        verified.push(name);
      }
    });

    return { created: created, verified: verified };
  });
}

/**
 * 시트 전체 데이터를 객체 배열로 배치 조회한다.
 * @param {string} sheetName
 * @returns {Array<Object>}
 */
function readSheetAsObjects(sheetName) {
  var ss = getSpreadsheet_();
  var sheet = ss.getSheetByName(sheetName);
  if (!sheet || sheet.getLastRow() < 2) return [];
  var values = sheet.getDataRange().getValues();
  var headers = values[0];
  var rows = [];
  for (var r = 1; r < values.length; r++) {
    var rowArr = values[r];
    var empty = true;
    var obj = {};
    for (var c = 0; c < headers.length; c++) {
      var h = String(headers[c] || '').trim();
      if (!h) continue;
      var cell = rowArr[c];
      if (cell !== '' && cell !== null && cell !== undefined) empty = false;
      if (cell instanceof Date) {
        obj[h] = cell.toISOString().slice(0, 10);
      } else {
        obj[h] = cell;
      }
    }
    if (!empty) rows.push(obj);
  }
  return rows;
}

/**
 * 객체 배열을 시트 말미에 배치 추가한다.
 * @param {string} sheetName
 * @param {Array<Object>} rowObjects
 */
function appendRows(sheetName, rowObjects) {
  if (!rowObjects || rowObjects.length === 0) return;
  withScriptLock(function () {
    var ss = getSpreadsheet_();
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) {
      ensureSheetSchemas();
      sheet = ss.getSheetByName(sheetName);
    }
    var headers = SHEET_SCHEMAS[sheetName] || sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
    var matrix = rowObjects.map(function (obj) {
      return headers.map(function (h) {
        return obj[h] !== undefined && obj[h] !== null ? obj[h] : '';
      });
    });
    var startRow = Math.max(2, sheet.getLastRow() + 1);
    sheet.getRange(startRow, 1, matrix.length, headers.length).setValues(matrix);
  });
}

/**
 * 시트 데이터(2행~끝)를 새 객체 배열로 원자적으로 교체한다.
 * @param {string} sheetName
 * @param {Array<Object>} rowObjects
 */
function replaceSheetData(sheetName, rowObjects) {
  withScriptLock(function () {
    var ss = getSpreadsheet_();
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) {
      ensureSheetSchemas();
      sheet = ss.getSheetByName(sheetName);
    }
    var headers = SHEET_SCHEMAS[sheetName] || sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
    var lastRow = sheet.getLastRow();
    if (lastRow > 1) {
      sheet.getRange(2, 1, lastRow - 1, Math.max(sheet.getLastColumn(), headers.length)).clearContent();
    }
    if (rowObjects && rowObjects.length > 0) {
      var matrix = rowObjects.map(function (obj) {
        return headers.map(function (h) {
          return obj[h] !== undefined && obj[h] !== null ? obj[h] : '';
        });
      });
      sheet.getRange(2, 1, matrix.length, headers.length).setValues(matrix);
    }
  });
}

/**
 * Config_Company 시트를 key->value 맵으로 조회한다.
 * @returns {Object}
 */
function getCompanyConfigMap() {
  var rows = readSheetAsObjects('Config_Company');
  var map = {};
  rows.forEach(function (r) {
    if (r.key) map[String(r.key)] = String(r.value !== undefined ? r.value : '');
  });
  return map;
}

/**
 * Config_Company 시트에 key-value 설정을 병합 저장한다.
 * @param {Object} patchMap
 * @returns {Object}
 */
function saveCompanyConfigMap(patchMap) {
  var rows = readSheetAsObjects('Config_Company');
  var byKey = {};
  rows.forEach(function (r) { byKey[String(r.key)] = r; });
  var now = new Date().toISOString();

  Object.keys(patchMap || {}).forEach(function (k) {
    var existing = byKey[k] || { key: k, description: '', updated_at: now };
    existing.value = String(patchMap[k] !== undefined && patchMap[k] !== null ? patchMap[k] : '');
    existing.updated_at = now;
    byKey[k] = existing;
  });

  var nextRows = Object.keys(byKey).map(function (k) { return byKey[k]; });
  replaceSheetData('Config_Company', nextRows);
  return getCompanyConfigMap();
}

/**
 * 기준일(dateStr)에 유효한 ACTIVE 세율/4대보험 규칙만 필터링한다.
 * @param {string} dateStr YYYY-MM-DD
 * @param {string} [category]
 * @param {Array<Object>} [overrideRows]
 * @returns {Array<Object>}
 */
function getActiveTaxRates(dateStr, category, overrideRows) {
  var d = String(dateStr || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var rows = overrideRows || readSheetAsObjects('Config_TaxRates');
  return rows.filter(function (r) {
    if (String(r.status || '').toUpperCase() !== 'ACTIVE') return false;
    if (category && String(r.category) !== category) return false;
    var from = String(r.effective_from || '1900-01-01').slice(0, 10);
    var to = String(r.effective_to || '9999-12-31').slice(0, 10);
    return from <= d && d <= to;
  });
}

/**
 * 기준일(dateStr)에 유효한 ACTIVE 근로소득 간이세액표 행들을 조회한다.
 * @param {string} dateStr YYYY-MM-DD
 * @param {Array<Object>} [overrideRows]
 * @returns {Array<Object>}
 */
function getSimplifiedTaxRows(dateStr, overrideRows) {
  var d = String(dateStr || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var rows = overrideRows || readSheetAsObjects('Config_SimplifiedTaxTable');
  return rows.filter(function (r) {
    if (String(r.status || '').toUpperCase() !== 'ACTIVE') return false;
    var from = String(r.effective_from || '1900-01-01').slice(0, 10);
    var to = String(r.effective_to || '9999-12-31').slice(0, 10);
    return from <= d && d <= to;
  });
}

/**
 * 초기 시드 데이터(기업 프로필, 2026년 법정 세율·4대보험, 간이세액표, 샘플 임직원/전표/지원사업)를 멱등 적재한다.
 */
function seedInitialDataIfNeeded() {
  var now = new Date().toISOString();

  if (readSheetAsObjects('Config_Company').length === 0) {
    var ownerEmail = '';
    if (typeof Session !== 'undefined' && Session.getEffectiveUser && Session.getEffectiveUser()) {
      ownerEmail = String(Session.getEffectiveUser().getEmail() || '').trim().toLowerCase();
    }
    var defaultAdmin = ownerEmail || 'cfo@perfact-tax.co.kr';
    var defaultAllowed = ownerEmail
      ? (ownerEmail + ':CEO:대표자')
      : 'cfo@perfact-tax.co.kr:CEO:김대표,acc.park@gmail.com:ACCOUNTANT:박경리,tax.lee@gmail.com:TAX_ACCOUNTANT:이세무';

    replaceSheetData('Config_Company', [
      { key: 'entity_type', value: 'CORP', description: '사업자 형태 (CORP | SOLE)', updated_at: now },
      { key: 'company_name', value: '(주)퍼펙트텍', description: '회사명', updated_at: now },
      { key: 'company_logo', value: '', description: '회사 로고 Data URL', updated_at: now },
      { key: 'business_code', value: '722000', description: '업종코드 (소프트웨어 개발)', updated_at: now },
      { key: 'region', value: '서울특별시 강남구', description: '소재지', updated_at: now },
      { key: 'employee_count', value: '20', description: '임직원 수', updated_at: now },
      { key: 'youth_ratio', value: '0.45', description: '청년 근로자 비율', updated_at: now },
      { key: 'certifications', value: '중소기업,벤처기업,기업부설연구소', description: '보유 인증', updated_at: now },
      { key: 'is_sme', value: 'Y', description: '중소기업 여부 (Y | N)', updated_at: now },
      { key: 'tax_type', value: '일반과세자', description: '부가세 과세유형 (일반과세자|간이과세자|면세사업자)', updated_at: now },
      { key: 'target_op_margin_pct', value: '15.0', description: '목표 영업이익률(%)', updated_at: now },
      { key: 'vehicle_count', value: '2', description: '업무용 승용차 보유 대수', updated_at: now },
      { key: 'vehicle_log_written', value: 'N', description: '승용차 운행기록부 작성 여부 (Y | N)', updated_at: now },
      { key: 'strict_workspace_auth', value: 'N', description: '사내 Workspace 도메인 강제 여부 (개인 Google Sites 사용 시 N)', updated_at: now },
      { key: 'admin_email', value: defaultAdmin, description: '관리자 브리핑 수신 이메일', updated_at: now },
      { key: 'allowed_emails', value: defaultAllowed, description: '허용 사내 및 개인 Gmail 화이트리스트', updated_at: now }
    ]);
  }

  if (readSheetAsObjects('Config_TaxRates').length === 0) {
    replaceSheetData('Config_TaxRates', [
      // 법인세 (법인세법 제55조, 2023년 귀속~현행)
      { rule_id: 'CORP_TAX_2026_1', category: 'CORP_TAX', code: 'CORP_BRACKET_1', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 200000000, rate: 0.09, deduction: 0, cap_min: '', cap_max: '', payer_type: 'CORP', status: 'ACTIVE', legal_basis: '법인세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'CORP_TAX_2026_2', category: 'CORP_TAX', code: 'CORP_BRACKET_2', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 200000000, bracket_max: 20000000000, rate: 0.19, deduction: 20000000, cap_min: '', cap_max: '', payer_type: 'CORP', status: 'ACTIVE', legal_basis: '법인세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'CORP_TAX_2026_3', category: 'CORP_TAX', code: 'CORP_BRACKET_3', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 20000000000, bracket_max: 300000000000, rate: 0.21, deduction: 420000000, cap_min: '', cap_max: '', payer_type: 'CORP', status: 'ACTIVE', legal_basis: '법인세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'CORP_TAX_2026_4', category: 'CORP_TAX', code: 'CORP_BRACKET_4', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 300000000000, bracket_max: 999999999999999, rate: 0.24, deduction: 9420000000, cap_min: '', cap_max: '', payer_type: 'CORP', status: 'ACTIVE', legal_basis: '법인세법 제55조', approved_by: 'system', approved_at: now },
      // 종합소득세 8단계 (소득세법 제55조)
      { rule_id: 'INC_TAX_2026_1', category: 'INC_TAX', code: 'INC_BRACKET_1', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 14000000, rate: 0.06, deduction: 0, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_2', category: 'INC_TAX', code: 'INC_BRACKET_2', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 14000000, bracket_max: 50000000, rate: 0.15, deduction: 1260000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_3', category: 'INC_TAX', code: 'INC_BRACKET_3', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 50000000, bracket_max: 88000000, rate: 0.24, deduction: 5760000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_4', category: 'INC_TAX', code: 'INC_BRACKET_4', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 88000000, bracket_max: 150000000, rate: 0.35, deduction: 15440000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_5', category: 'INC_TAX', code: 'INC_BRACKET_5', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 150000000, bracket_max: 300000000, rate: 0.38, deduction: 19940000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_6', category: 'INC_TAX', code: 'INC_BRACKET_6', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 300000000, bracket_max: 500000000, rate: 0.40, deduction: 25940000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_7', category: 'INC_TAX', code: 'INC_BRACKET_7', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 500000000, bracket_max: 1000000000, rate: 0.42, deduction: 35940000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      { rule_id: 'INC_TAX_2026_8', category: 'INC_TAX', code: 'INC_BRACKET_8', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 1000000000, bracket_max: 999999999999999, rate: 0.45, deduction: 65940000, cap_min: '', cap_max: '', payer_type: 'INDIVIDUAL', status: 'ACTIVE', legal_basis: '소득세법 제55조', approved_by: 'system', approved_at: now },
      // 부가세 · 4대보험 (2026년 기준)
      { rule_id: 'VAT_STD_2026', category: 'VAT', code: 'STANDARD_VAT', effective_from: '2020-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.10, deduction: 0, cap_min: '', cap_max: '', payer_type: 'CORP', status: 'ACTIVE', legal_basis: '부가가치세법 제30조', approved_by: 'system', approved_at: now },
      { rule_id: 'NPS_2025_07_EMP', category: 'NPS', code: 'NPS_RATE', effective_from: '2025-07-01', effective_to: '2026-06-30', bracket_min: 0, bracket_max: 999999999999, rate: 0.045, deduction: 0, cap_min: 390000, cap_max: 6170000, payer_type: 'EMPLOYEE', status: 'ACTIVE', legal_basis: '국민연금법 시행령 고시', approved_by: 'system', approved_at: now },
      { rule_id: 'NPS_2025_07_ER', category: 'NPS', code: 'NPS_RATE', effective_from: '2025-07-01', effective_to: '2026-06-30', bracket_min: 0, bracket_max: 999999999999, rate: 0.045, deduction: 0, cap_min: 390000, cap_max: 6170000, payer_type: 'EMPLOYER', status: 'ACTIVE', legal_basis: '국민연금법 시행령 고시', approved_by: 'system', approved_at: now },
      { rule_id: 'NPS_2026_07_EMP', category: 'NPS', code: 'NPS_RATE', effective_from: '2026-07-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.045, deduction: 0, cap_min: 400000, cap_max: 6370000, payer_type: 'EMPLOYEE', status: 'ACTIVE', legal_basis: '국민연금법 시행령 고시 제2026-14호', approved_by: 'system', approved_at: now },
      { rule_id: 'NPS_2026_07_ER', category: 'NPS', code: 'NPS_RATE', effective_from: '2026-07-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.045, deduction: 0, cap_min: 400000, cap_max: 6370000, payer_type: 'EMPLOYER', status: 'ACTIVE', legal_basis: '국민연금법 시행령 고시 제2026-14호', approved_by: 'system', approved_at: now },
      { rule_id: 'NHIS_2026_EMP', category: 'NHIS', code: 'NHIS_RATE', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.03545, deduction: 0, cap_min: 279266, cap_max: 119150700, payer_type: 'EMPLOYEE', status: 'ACTIVE', legal_basis: '국민건강보험법 시행령', approved_by: 'system', approved_at: now },
      { rule_id: 'NHIS_2026_ER', category: 'NHIS', code: 'NHIS_RATE', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.03545, deduction: 0, cap_min: 279266, cap_max: 119150700, payer_type: 'EMPLOYER', status: 'ACTIVE', legal_basis: '국민건강보험법 시행령', approved_by: 'system', approved_at: now },
      { rule_id: 'LTC_2026_EMP', category: 'LTC', code: 'LTC_RATE', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.1295, deduction: 0, cap_min: '', cap_max: '', payer_type: 'EMPLOYEE', status: 'ACTIVE', legal_basis: '노인장기요양보험법 시행령', approved_by: 'system', approved_at: now },
      { rule_id: 'LTC_2026_ER', category: 'LTC', code: 'LTC_RATE', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.1295, deduction: 0, cap_min: '', cap_max: '', payer_type: 'EMPLOYER', status: 'ACTIVE', legal_basis: '노인장기요양보험법 시행령', approved_by: 'system', approved_at: now },
      { rule_id: 'EI_2026_EMP', category: 'EI', code: 'EI_UNEMP', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.009, deduction: 0, cap_min: '', cap_max: '', payer_type: 'EMPLOYEE', status: 'ACTIVE', legal_basis: '고용보험법 시행령', approved_by: 'system', approved_at: now },
      { rule_id: 'EI_2026_ER', category: 'EI', code: 'EI_UNEMP', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.0115, deduction: 0, cap_min: '', cap_max: '', payer_type: 'EMPLOYER', status: 'ACTIVE', legal_basis: '고용보험법 시행령(150인 미만 0.25% 포함)', approved_by: 'system', approved_at: now },
      { rule_id: 'IACI_2026_ER', category: 'IACI', code: 'IACI_SW', effective_from: '2026-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.007, deduction: 0, cap_min: '', cap_max: '', payer_type: 'EMPLOYER', status: 'ACTIVE', legal_basis: '산재보험료율 고시(SW·사무직)', approved_by: 'system', approved_at: now },
      // DRAFT 개정 초안 샘플 (관리자 승인 대기)
      { rule_id: 'NHIS_2027_DRAFT_ER', category: 'NHIS', code: 'NHIS_RATE', effective_from: '2027-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 999999999999, rate: 0.03595, deduction: 0, cap_min: 279266, cap_max: 119150700, payer_type: 'EMPLOYER', status: 'DRAFT', legal_basis: '국민건강보험법 시행령 개정안', approved_by: '', approved_at: '' }
    ]);
  }

  if (readSheetAsObjects('Config_SimplifiedTaxTable').length === 0) {
    replaceSheetData('Config_SimplifiedTaxTable', [
      { effective_from: '2026-03-01', effective_to: '9999-12-31', salary_min: 0, salary_max: 1060000, dep_1: 0, dep_2: 0, dep_3: 0, dep_4: 0, dep_5: 0, dep_6: 0, dep_7: 0, dep_8: 0, dep_9: 0, dep_10: 0, dep_11: 0, child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}', status: 'ACTIVE' },
      { effective_from: '2026-03-01', effective_to: '9999-12-31', salary_min: 1060000, salary_max: 3000000, dep_1: 68200, dep_2: 52100, dep_3: 32500, dep_4: 22100, dep_5: 14500, dep_6: 8200, dep_7: 3200, dep_8: 0, dep_9: 0, dep_10: 0, dep_11: 0, child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}', status: 'ACTIVE' },
      { effective_from: '2026-03-01', effective_to: '9999-12-31', salary_min: 3000000, salary_max: 4500000, dep_1: 189400, dep_2: 162100, dep_3: 115200, dep_4: 91200, dep_5: 72400, dep_6: 54600, dep_7: 39200, dep_8: 25800, dep_9: 15200, dep_10: 6800, dep_11: 0, child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}', status: 'ACTIVE' },
      { effective_from: '2026-03-01', effective_to: '9999-12-31', salary_min: 4500000, salary_max: 6500000, dep_1: 428600, dep_2: 391200, dep_3: 312800, dep_4: 268400, dep_5: 231000, dep_6: 196200, dep_7: 164400, dep_8: 135200, dep_9: 108600, dep_10: 84200, dep_11: 62100, child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}', status: 'ACTIVE' },
      { effective_from: '2026-03-01', effective_to: '9999-12-31', salary_min: 6500000, salary_max: 10000000, dep_1: 892400, dep_2: 834200, dep_3: 721500, dep_4: 662100, dep_5: 608400, dep_6: 557200, dep_7: 508900, dep_8: 463200, dep_9: 420100, dep_10: 379400, dep_11: 341200, child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}', status: 'ACTIVE' }
    ]);
  }

  if (readSheetAsObjects('Master_Employees').length === 0) {
    replaceSheetData('Master_Employees', [
      { emp_id: 'EMP001', name: '김대표', email: 'cfo@perfact-tax.co.kr', employment_type: 'CORP_CEO', hire_date: '2021-01-01', is_youth: 'N', dependents_count: 3, children_8_20_count: 1, base_salary: 8500000, non_tax_meal: 200000, status: 'ACTIVE' },
      { emp_id: 'EMP002', name: '이팀장', email: 'lee.tl@perfact-tax.co.kr', employment_type: 'REGULAR', hire_date: '2022-03-01', is_youth: 'N', dependents_count: 2, children_8_20_count: 0, base_salary: 6200000, non_tax_meal: 200000, status: 'ACTIVE' },
      { emp_id: 'EMP003', name: '박선임', email: 'park.sr@perfact-tax.co.kr', employment_type: 'REGULAR', hire_date: '2023-05-15', is_youth: 'Y', dependents_count: 1, children_8_20_count: 0, base_salary: 4500000, non_tax_meal: 200000, status: 'ACTIVE' },
      { emp_id: 'EMP004', name: '최매니저', email: 'choi.mg@perfact-tax.co.kr', employment_type: 'REGULAR', hire_date: '2024-02-01', is_youth: 'Y', dependents_count: 1, children_8_20_count: 0, base_salary: 3800000, non_tax_meal: 200000, status: 'ACTIVE' },
      { emp_id: 'EMP005', name: '정주임', email: 'jung.jr@perfact-tax.co.kr', employment_type: 'REGULAR', hire_date: '2025-01-10', is_youth: 'Y', dependents_count: 1, children_8_20_count: 0, base_salary: 3400000, non_tax_meal: 200000, status: 'ACTIVE' },
      { emp_id: 'EMP006', name: '한계약', email: 'han.ct@perfact-tax.co.kr', employment_type: 'CONTRACT', hire_date: '2026-01-02', is_youth: 'N', dependents_count: 1, children_8_20_count: 0, base_salary: 3000000, non_tax_meal: 200000, status: 'ACTIVE' }
    ]);
  }

  if (readSheetAsObjects('Grants_Matched').length === 0) {
    replaceSheetData('Grants_Matched', [
      { grant_id: 'BIZ-2026-1042', source: 'BIZINFO', title: '청년일자리 도약장려금 (AI·SW)', agency: '고용노동부', deadline: '2026-12-31', url: 'https://www.bizinfo.go.kr', fit_score: 94, est_cash_benefit: 14400000, tax_treatment: '익금산입_지원금', min_tax_exempt: 'N', summary: '청년 근로자 비율 45% 충족. 정규직 2명 유지 시 연간 지원.', apply_to_sim: 'Y', notified: 'Y' },
      { grant_id: 'KST-2026-0881', source: 'K_STARTUP', title: '연구·인력개발비 세액공제 특례', agency: '중소벤처기업부', deadline: '2027-01-20', url: 'https://www.k-startup.go.kr', fit_score: 89, est_cash_benefit: 18500000, tax_treatment: '세액공제', min_tax_exempt: 'Y', summary: '기업부설연구소 전담인력 인건비 25% 세액공제(최저한세 적용 제외).', apply_to_sim: 'Y', notified: 'Y' },
      { grant_id: 'SBA-2026-312', source: 'LOCAL_RSS', title: '서울시 AI 바우처 수요기업 지원', agency: '서울경제진흥원', deadline: '2027-02-15', url: 'https://www.sba.seoul.kr', fit_score: 78, est_cash_benefit: 20000000, tax_treatment: '비용절감_바우처', min_tax_exempt: 'N', summary: '서울 소재 벤처기업 클라우드·GPU 바우처 지원 (예정 비용 절감).', apply_to_sim: 'N', notified: 'Y' }
    ]);
  }
}

/**
 * 최초 웹 앱 접속 시 스프레드시트 자동 생성 + 8개 시트 스키마 + 본인 Gmail admin/allowed 자동 등록을 멱등 실행한다.
 * @returns {{ok: boolean, spreadsheetId: string, initializedNow: boolean}}
 */
function ensureAutoProvisioned() {
  var props = typeof PropertiesService !== 'undefined' ? PropertiesService.getScriptProperties() : null;
  if (props && props.getProperty('AUTO_PROVISIONED_V1') === 'Y' && props.getProperty('SPREADSHEET_ID')) {
    return {
      ok: true,
      spreadsheetId: props.getProperty('SPREADSHEET_ID'),
      initializedNow: false
    };
  }
  var schemaRes = ensureSheetSchemas();
  seedInitialDataIfNeeded();
  var ssId = getSpreadsheetId();
  if (props && ssId) {
    props.setProperty('AUTO_PROVISIONED_V1', 'Y');
  }
  return {
    ok: true,
    spreadsheetId: ssId,
    initializedNow: true,
    schemas: schemaRes
  };
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    SHEET_SCHEMAS: SHEET_SCHEMAS,
    withScriptLock: withScriptLock,
    getSpreadsheetId: getSpreadsheetId,
    ensureSheetSchemas: ensureSheetSchemas,
    readSheetAsObjects: readSheetAsObjects,
    appendRows: appendRows,
    replaceSheetData: replaceSheetData,
    getCompanyConfigMap: getCompanyConfigMap,
    saveCompanyConfigMap: saveCompanyConfigMap,
    getActiveTaxRates: getActiveTaxRates,
    getSimplifiedTaxRows: getSimplifiedTaxRows,
    seedInitialDataIfNeeded: seedInitialDataIfNeeded,
    ensureAutoProvisioned: ensureAutoProvisioned
  };
}
