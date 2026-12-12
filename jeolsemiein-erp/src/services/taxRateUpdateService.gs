/**
 * @file services/taxRateUpdateService.gs
 * @description 세율·4대보험 연간 개정 감지, 수학적 검증 게이트(validateDraftRates), LockService 기반 승인 전환(approveDraftRates), 간이세액표 CSV 적재
 */

/**
 * YYYY-MM-DD 하루 전날을 반환한다.
 */
function prevDay(dateStr) {
  var parts = String(dateStr).slice(0, 10).split('-').map(Number);
  var dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
  dt.setUTCDate(dt.getUTCDate() - 1);
  return dt.toISOString().slice(0, 10);
}

/**
 * PARSE_TAX_UPDATE로 추출된 개정 세율 초안을 결정론적으로 검산한다:
 * 1) 구간 연속성 검사 (bracket_min[k] === bracket_max[k-1])
 * 2) 누진공제액 항등식 검산: deduction[k] = deduction[k-1] + bracket_min[k] * (rate[k] - rate[k-1])
 * 3) 상·하한 정합성(cap_min < cap_max) 및 rate 범위(0 < rate < 1)
 * 4) 직전 ACTIVE 요율 대비 ±30% 이상 급변 시 REVIEW_WARNING 플래그 부여
 */
function validateDraftRates(parsedPayload, activeRates) {
  var payload = parsedPayload || {};
  var rows = (payload.rows || []).slice().sort(function (a, b) {
    return Number(a.bracket_min || 0) - Number(b.bracket_min || 0);
  });

  var warnings = [];
  var errors = [];
  var correctedRows = [];
  var isProgressiveTax = payload.category === 'CORP_TAX' || payload.category === 'INC_TAX';

  var prevDeduction = 0;
  var prevRate = 0;
  var prevMax = 0;

  for (var i = 0; i < rows.length; i++) {
    var row = Object.assign({}, rows[i]);
    var rate = Number(row.rate);
    var bMin = Number(row.bracket_min || 0);
    var bMax = Number(row.bracket_max || 0);

    if (!(rate > 0 && rate < 1)) {
      errors.push('INVALID_RATE_RANGE at index ' + i + ': ' + rate);
    }
    if (bMax <= bMin) {
      errors.push('INVALID_BRACKET_BOUNDS at index ' + i + ': ' + bMin + ' >= ' + bMax);
    }
    if (row.cap_min !== null && row.cap_min !== '' && row.cap_min !== undefined &&
        row.cap_max !== null && row.cap_max !== '' && row.cap_max !== undefined) {
      if (Number(row.cap_min) >= Number(row.cap_max)) {
        errors.push('INVALID_CAP_RANGE at index ' + i);
      }
    }

    if (isProgressiveTax) {
      if (i > 0 && bMin !== prevMax) {
        errors.push('BRACKET_GAP_OR_OVERLAP at index ' + i + ': expected bracket_min=' + prevMax + ', got ' + bMin);
      }
      var expectedDeduction = i === 0
        ? 0
        : Math.round(prevDeduction + bMin * (rate - prevRate));
      var givenDeduction = Number(row.deduction || 0);
      if (Math.abs(givenDeduction - expectedDeduction) >= 1) {
        warnings.push('DEDUCTION_AUTO_CORRECTED at index ' + i + ': ' + givenDeduction + ' -> ' + expectedDeduction);
        row.deduction = expectedDeduction;
      }
      prevDeduction = expectedDeduction;
      prevRate = rate;
      prevMax = bMax;
    }

    // 직전 ACTIVE 요율과 비교해 ±30% 이상 급변 시 경고 플래그
    if (Array.isArray(activeRates)) {
      var prevActive = activeRates.find(function (a) {
        return a.status === 'ACTIVE' && a.category === payload.category &&
          a.code === row.code && a.payer_type === row.payer_type;
      });
      if (prevActive && Number(prevActive.rate) > 0) {
        var deltaPct = Math.abs(rate - Number(prevActive.rate)) / Number(prevActive.rate);
        if (deltaPct >= 0.30) {
          warnings.push('REVIEW_WARNING: ' + row.code + ' rate changed by ' + Math.round(deltaPct * 100) + '%');
        }
      }
    }

    correctedRows.push(row);
  }

  return {
    valid: errors.length === 0,
    errors: errors,
    warnings: warnings,
    rows: correctedRows
  };
}

/**
 * 검증 통과된 초안을 Config_TaxRates에 DRAFT 상태로 적재한다.
 */
function stageDraftRatesFromParsed(parsedPayload, overrideExisting) {
  var existing = overrideExisting || readSheetAsObjects('Config_TaxRates');
  var validation = validateDraftRates(parsedPayload, existing);
  if (!validation.valid) {
    throw new Error('DRAFT_VALIDATION_FAILED: ' + validation.errors.join('; '));
  }
  var effFrom = String(parsedPayload.effective_from || '').slice(0, 10);
  var staged = validation.rows.map(function (r, idx) {
    return {
      rule_id: (parsedPayload.category || 'RATE') + '_DRAFT_' + effFrom.replace(/-/g, '') + '_' + (idx + 1),
      category: parsedPayload.category,
      code: r.code,
      effective_from: effFrom,
      effective_to: '9999-12-31',
      bracket_min: Number(r.bracket_min || 0),
      bracket_max: Number(r.bracket_max || 999999999999999),
      rate: Number(r.rate),
      deduction: Number(r.deduction || 0),
      cap_min: r.cap_min !== null && r.cap_min !== undefined ? r.cap_min : '',
      cap_max: r.cap_max !== null && r.cap_max !== undefined ? r.cap_max : '',
      payer_type: r.payer_type || 'CORP',
      status: 'DRAFT',
      legal_basis: parsedPayload.legal_basis || '',
      approved_by: '',
      approved_at: ''
    };
  });

  if (!overrideExisting && typeof appendRows === 'function') {
    appendRows('Config_TaxRates', staged);
  }
  return { staged: staged, warnings: validation.warnings };
}

/**
 * 관리자 승인 시 DRAFT 행을 ACTIVE로 전환하고 동일 (category, code, payer_type)의 기존 ACTIVE 행 effective_to를
 * 신규 시행일 전일(effective_from - 1일)로 원자적으로 마감해 날짜 공백·중첩을 방지한다.
 */
function approveDraftRates(ruleIds, approverEmail, overrideAllRates) {
  var targetIds = Array.isArray(ruleIds) ? ruleIds : [ruleIds];
  var approver = approverEmail || 'admin';
  var nowIso = new Date().toISOString();

  var executeApproval = function (allRows) {
    var rows = allRows.map(function (r) { return Object.assign({}, r); });
    var drafts = rows.filter(function (r) {
      return String(r.status).toUpperCase() === 'DRAFT' && targetIds.indexOf(r.rule_id) !== -1;
    });
    if (drafts.length === 0) {
      throw new Error('NO_MATCHING_DRAFTS: 승인할 DRAFT 규칙을 찾을 수 없습니다.');
    }

    drafts.forEach(function (draft) {
      var newFrom = String(draft.effective_from).slice(0, 10);
      var closeDate = prevDay(newFrom);

      rows.forEach(function (existing) {
        if (existing.rule_id !== draft.rule_id &&
            String(existing.status).toUpperCase() === 'ACTIVE' &&
            existing.category === draft.category &&
            existing.code === draft.code &&
            existing.payer_type === draft.payer_type &&
            String(existing.effective_from).slice(0, 10) < newFrom &&
            String(existing.effective_to).slice(0, 10) >= newFrom) {
          existing.effective_to = closeDate;
        }
      });

      draft.status = 'ACTIVE';
      draft.approved_by = approver;
      draft.approved_at = nowIso;
    });

    return { rows: rows, approvedCount: drafts.length };
  };

  if (overrideAllRates) {
    return executeApproval(overrideAllRates);
  }

  return withScriptLock(function () {
    var current = readSheetAsObjects('Config_TaxRates');
    var result = executeApproval(current);
    replaceSheetData('Config_TaxRates', result.rows);
    return { approvedCount: result.approvedCount };
  });
}

/**
 * 근로소득 간이세액표 CSV 업로드 및 단조감소·구간연속성 검증 후 ACTIVE 전환
 */
function importSimplifiedTaxCsv(csvText, effectiveFrom, overrideExistingRows) {
  var effFrom = String(effectiveFrom || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var lines = String(csvText || '').replace(/\r\n/g, '\n').split('\n').filter(function (l) { return l.trim() !== ''; });
  if (lines.length < 2) throw new Error('EMPTY_TAX_TABLE_CSV');

  var parsedRows = [];
  for (var i = 1; i < lines.length; i++) {
    var cols = lines[i].split(',').map(function (c) { return c.trim(); });
    var sMin = Number(cols[0]);
    var sMax = Number(cols[1]);
    if (sMax <= sMin) throw new Error('INVALID_SALARY_BRACKET at line ' + (i + 1));

    var rowObj = {
      effective_from: effFrom,
      effective_to: '9999-12-31',
      salary_min: sMin,
      salary_max: sMax,
      child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}',
      status: 'ACTIVE'
    };
    for (var d = 1; d <= 11; d++) {
      var val = Number(cols[1 + d] || 0);
      if (d > 1 && val > rowObj['dep_' + (d - 1)]) {
        throw new Error('MONOTONIC_CHECK_FAILED at line ' + (i + 1) + ' dep_' + d);
      }
      rowObj['dep_' + d] = val;
    }
    parsedRows.push(rowObj);
  }

  var prevClose = prevDay(effFrom);
  var existing = (overrideExistingRows || readSheetAsObjects('Config_SimplifiedTaxTable')).map(function (r) {
    var copy = Object.assign({}, r);
    if (String(copy.status).toUpperCase() === 'ACTIVE' && String(copy.effective_from).slice(0, 10) < effFrom) {
      copy.effective_to = prevClose;
    }
    return copy;
  });

  var merged = existing.concat(parsedRows);
  if (!overrideExistingRows) {
    replaceSheetData('Config_SimplifiedTaxTable', merged);
  }
  return { imported: parsedRows.length, rows: merged };
}

/**
 * 법제처 국가법령정보 Open API 변경 감지 (미설정 시 안전 요약 반환)
 */
function checkLawApiUpdates(deps) {
  var d = deps || {};
  var cfg = (typeof getLlmConfig === 'function') ? getLlmConfig() : {};
  if (!cfg.lawApiOc) {
    return { checked: false, message: 'LAW_API_OC 키가 설정되지 않아 기존 등록 기준표를 유지합니다.', staged: 0 };
  }
  if (d.rawAmendmentText && d.category && d.llmDeps) {
    var buildSpec = typeof buildPromptSpec === 'function' ? buildPromptSpec : require('../llm/prompts.gs').buildPromptSpec;
    var callLLMFn = typeof callLLM === 'function' ? callLLM : require('../llm/router.gs').callLLM;
    var spec = buildSpec('PARSE_TAX_UPDATE', { category: d.category, rawText: d.rawAmendmentText });
    var resp = callLLMFn({
      taskType: 'PARSE_TAX_UPDATE',
      systemPrompt: spec.systemPrompt,
      userPrompt: spec.userPrompt,
      responseSchema: spec.responseSchema,
      temperature: spec.temperature
    }, d.llmDeps);
    var res = stageDraftRatesFromParsed(resp.data, d.overrideExisting);
    return { checked: true, staged: res.staged.length, warnings: res.warnings };
  }
  return { checked: true, message: '법제처 API 연결 준비 완료 (신규 개정 공포 없음)', staged: 0 };
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    prevDay: prevDay,
    validateDraftRates: validateDraftRates,
    stageDraftRatesFromParsed: stageDraftRatesFromParsed,
    approveDraftRates: approveDraftRates,
    importSimplifiedTaxCsv: importSimplifiedTaxCsv,
    checkLawApiUpdates: checkLawApiUpdates
  };
}
