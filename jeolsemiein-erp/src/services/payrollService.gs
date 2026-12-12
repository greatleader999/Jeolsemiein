/**
 * @file services/payrollService.gs
 * @description 100% 결정론적 4대보험·간이세액표 원천징수·연말 보너스 시뮬레이션 엔진
 * 주의: 주민등록번호 컬럼은 절대 사용하지 않으며, 개인사업자(SOLE) 대표자 상여는 필요경비 불산입 처리한다.
 */

function clampVal_(val, minVal, maxVal) {
  var v = Number(val || 0);
  if (minVal !== '' && minVal !== null && minVal !== undefined) {
    v = Math.max(Number(minVal), v);
  }
  if (maxVal !== '' && maxVal !== null && maxVal !== undefined) {
    v = Math.min(Number(maxVal), v);
  }
  return v;
}

function floor10Payroll_(v) {
  return Math.floor(Number(v || 0) / 10) * 10;
}

function findSingleActiveRule_(rateRows, category, payerType, dateStr) {
  var d = String(dateStr || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var matches = (rateRows || []).filter(function (r) {
    if (String(r.status || '').toUpperCase() !== 'ACTIVE') return false;
    if (String(r.category) !== category) return false;
    if (payerType && String(r.payer_type) !== payerType) return false;
    var from = String(r.effective_from || '1900-01-01').slice(0, 10);
    var to = String(r.effective_to || '9999-12-31').slice(0, 10);
    return from <= d && d <= to;
  });
  return matches.length > 0 ? matches[0] : null;
}

/**
 * 근로소득 간이세액표 조회 및 8~20세 자녀 세액공제 차감
 */
function lookupWithholdingTax(monthlyTaxable, dependentsCount, children8To20Count, tableRows) {
  var sal = Math.max(0, Number(monthlyTaxable || 0));
  var deps = Math.max(1, Math.min(11, Number(dependentsCount || 1)));
  var children = Math.max(0, Number(children8To20Count || 0));

  var row = null;
  var rows = tableRows || [];
  for (var i = 0; i < rows.length; i++) {
    var sMin = Number(rows[i].salary_min || 0);
    var sMax = Number(rows[i].salary_max || 999999999);
    if (sal >= sMin && sal < sMax) {
      row = rows[i];
      break;
    }
  }
  if (!row && rows.length > 0) {
    var sorted = rows.slice().sort(function (a, b) { return Number(a.salary_max) - Number(b.salary_max); });
    if (sal >= Number(sorted[sorted.length - 1].salary_max || 0)) {
      row = sorted[sorted.length - 1];
    }
  }
  if (!row) return 0;

  var baseTax = Number(row['dep_' + deps] || 0);
  var childCredit = 0;
  if (children > 0) {
    var rule = { one: 12500, two: 29160, extra: 25000 };
    if (row.child_deduction_rule) {
      try {
        rule = typeof row.child_deduction_rule === 'string'
          ? JSON.parse(row.child_deduction_rule)
          : row.child_deduction_rule;
      } catch (e) { /* 기본 규칙 유지 */ }
    }
    if (children === 1) childCredit = Number(rule.one || 12500);
    else if (children === 2) childCredit = Number(rule.two || 29160);
    else childCredit = Number(rule.two || 29160) + (children - 2) * Number(rule.extra || 25000);
  }

  return Math.max(0, floor10Payroll_(baseTax - childCredit));
}

/**
 * 개별 직원/대표의 월별 4대보험(근로자·사업주 분리) 및 근로소득 원천징수 계산
 * - base_salary는 비과세 식대 포함 월 급여총액 기준 (이중 차감 금지)
 */
function calculateEmployeeMonthlyPayroll(emp, dateStr, rateRows, taxTableRows, companyEntityType) {
  var empType = String(emp.employment_type || emp.rawType || 'REGULAR').toUpperCase();
  if (String(companyEntityType || '').toUpperCase() === 'SOLE' && empType === 'CORP_CEO') {
    empType = 'SOLE_OWNER';
  }

  var baseSalary = Number(emp.base_salary !== undefined ? emp.base_salary : emp.base) || 0;
  var nonTaxMeal = Number(emp.non_tax_meal !== undefined ? emp.non_tax_meal : emp.meal) || 0;
  var monthlyTaxable = Math.max(0, baseSalary - nonTaxMeal);

  if (empType === 'SOLE_OWNER') {
    return {
      emp_id: emp.emp_id || emp.id,
      name: emp.name,
      employment_type: empType,
      monthlyTaxable: monthlyTaxable,
      employee: { nps: 0, nhis: 0, ltc: 0, ei: 0, incomeTax: 0, localTax: 0, totalDeduction: 0 },
      employer: { nps: 0, nhis: 0, ltc: 0, ei: 0, iaci: 0, totalBurden: 0 },
      netPay: baseSalary,
      taxNote: '개인사업자 대표는 급여원장 경비 및 원천징수 대상 제외'
    };
  }

  var npsEmpRule = findSingleActiveRule_(rateRows, 'NPS', 'EMPLOYEE', dateStr) || { rate: 0.045, cap_min: 400000, cap_max: 6370000 };
  var npsErRule = findSingleActiveRule_(rateRows, 'NPS', 'EMPLOYER', dateStr) || npsEmpRule;
  var nhisEmpRule = findSingleActiveRule_(rateRows, 'NHIS', 'EMPLOYEE', dateStr) || { rate: 0.03545, cap_min: 279266, cap_max: 119150700 };
  var nhisErRule = findSingleActiveRule_(rateRows, 'NHIS', 'EMPLOYER', dateStr) || nhisEmpRule;
  var ltcEmpRule = findSingleActiveRule_(rateRows, 'LTC', 'EMPLOYEE', dateStr) || { rate: 0.1295 };
  var ltcErRule = findSingleActiveRule_(rateRows, 'LTC', 'EMPLOYER', dateStr) || ltcEmpRule;
  var eiEmpRule = findSingleActiveRule_(rateRows, 'EI', 'EMPLOYEE', dateStr) || { rate: 0.009 };
  var eiErRule = findSingleActiveRule_(rateRows, 'EI', 'EMPLOYER', dateStr) || { rate: 0.0115 };
  var iaciErRule = findSingleActiveRule_(rateRows, 'IACI', 'EMPLOYER', dateStr) || { rate: 0.007 };

  var isCeo = empType === 'CORP_CEO';
  var empNps = floor10Payroll_(clampVal_(monthlyTaxable, npsEmpRule.cap_min, npsEmpRule.cap_max) * Number(npsEmpRule.rate));
  var erNps = floor10Payroll_(clampVal_(monthlyTaxable, npsErRule.cap_min, npsErRule.cap_max) * Number(npsErRule.rate));

  var empNhis = floor10Payroll_(clampVal_(monthlyTaxable, nhisEmpRule.cap_min, nhisEmpRule.cap_max) * Number(nhisEmpRule.rate));
  var erNhis = floor10Payroll_(clampVal_(monthlyTaxable, nhisErRule.cap_min, nhisErRule.cap_max) * Number(nhisErRule.rate));

  var empLtc = floor10Payroll_(empNhis * Number(ltcEmpRule.rate));
  var erLtc = floor10Payroll_(erNhis * Number(ltcErRule.rate));

  var empEi = isCeo ? 0 : floor10Payroll_(monthlyTaxable * Number(eiEmpRule.rate));
  var erEi = isCeo ? 0 : floor10Payroll_(monthlyTaxable * Number(eiErRule.rate));
  var erIaci = isCeo ? 0 : floor10Payroll_(monthlyTaxable * Number(iaciErRule.rate));

  var incomeTax = lookupWithholdingTax(monthlyTaxable, emp.dependents_count || 1, emp.children_8_20_count || 0, taxTableRows);
  var localTax = floor10Payroll_(incomeTax * 0.1);

  var totalDeduction = empNps + empNhis + empLtc + empEi + incomeTax + localTax;
  var totalBurden = erNps + erNhis + erLtc + erEi + erIaci;

  return {
    emp_id: emp.emp_id || emp.id,
    name: emp.name,
    employment_type: empType,
    monthlyTaxable: monthlyTaxable,
    employee: {
      nps: empNps,
      nhis: empNhis,
      ltc: empLtc,
      ei: empEi,
      incomeTax: incomeTax,
      localTax: localTax,
      totalDeduction: totalDeduction
    },
    employer: {
      nps: erNps,
      nhis: erNhis,
      ltc: erLtc,
      ei: erEi,
      iaci: erIaci,
      totalBurden: totalBurden
    },
    netPay: Math.max(0, baseSalary - totalDeduction),
    taxNote: isCeo ? '법인 대표이사(고용·산재 제외)' : ''
  };
}

/**
 * 연말 보너스 시뮬레이션:
 * - 국민연금 상여 12개월 기준소득월액(월과세 + B_i/12) 분할 반영
 * - 건강보험·장기요양·고용(대표제외)·산재(대표제외) 사업주 추가부담(ΔI) 계산
 * - 법인세/종소세+지방소득세(10%) 절감(ΔT) 및 순현금유출(B + ΔI - ΔT) 산출
 * - 개인사업자(SOLE)일 경우 대표자 본인 배분 상여는 필요경비(손금) 불산입 처리
 */
function simulateYearEndBonus(input, context) {
  var inp = input || {};
  var ctx = context || {};
  var B = Math.max(0, Number(inp.bonusTotal || 0));
  var mode = String(inp.distributionMode || 'PROPORTIONAL').toUpperCase();
  var dateStr = String(inp.dateStr || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var entityType = String(ctx.entityType || 'CORP').toUpperCase();
  var isSole = entityType === 'SOLE' || entityType === 'INDIVIDUAL';
  var isSme = ctx.isSme !== false;

  var employees = (ctx.employees || []).filter(function (e) { return String(e.status || 'ACTIVE') === 'ACTIVE'; });
  var rateRows = ctx.rateRows || [];
  var profitBefore = Math.max(0, Number(ctx.profitBefore || 0));

  var npsErRule = findSingleActiveRule_(rateRows, 'NPS', 'EMPLOYER', dateStr) || { rate: 0.045, cap_min: 400000, cap_max: 6370000 };
  var nhisErRule = findSingleActiveRule_(rateRows, 'NHIS', 'EMPLOYER', dateStr) || { rate: 0.03545, cap_min: 279266, cap_max: 119150700 };
  var ltcErRule = findSingleActiveRule_(rateRows, 'LTC', 'EMPLOYER', dateStr) || { rate: 0.1295 };
  var eiErRule = findSingleActiveRule_(rateRows, 'EI', 'EMPLOYER', dateStr) || { rate: 0.0115 };
  var iaciErRule = findSingleActiveRule_(rateRows, 'IACI', 'EMPLOYER', dateStr) || { rate: 0.007 };

  var headCount = Math.max(employees.length, Number(inp.targetHeadCount || employees.length || 1));
  var isOwnerFn = function (e) {
    var t = String(e.employment_type || e.rawType || '').toUpperCase();
    return t === 'CORP_CEO' || t === 'SOLE_OWNER';
  };
  var sampleStaff = employees.filter(function (e) { return !isOwnerFn(e); });
  var ownerCount = employees.length - sampleStaff.length;
  var staffHeadCount = Math.max(1, headCount - ownerCount);
  var scaleAll = employees.length > 0 ? (headCount / employees.length) : 1;
  var scaleStaff = sampleStaff.length > 0 ? (staffHeadCount / sampleStaff.length) : 1;
  var totalBase = employees.reduce(function (s, e) { return s + (Number(e.base_salary !== undefined ? e.base_salary : e.base) || 0); }, 0);

  var weightedInsDelta = 0;
  var ownerBonusSum = 0;
  var breakdown = employees.map(function (e) {
    var owner = isOwnerFn(e);
    var baseSalary = Number(e.base_salary !== undefined ? e.base_salary : e.base) || 0;
    var meal = Number(e.non_tax_meal !== undefined ? e.non_tax_meal : e.meal) || 0;
    var share = 0;
    if (mode === 'PROPORTIONAL' && totalBase > 0) {
      share = (B / scaleAll) * (baseSalary / totalBase);
    } else if (mode === 'STAFF_ONLY') {
      share = owner ? 0 : (B / staffHeadCount);
    } else {
      share = B / headCount;
    }
    share = Math.round(share);
    if (owner) ownerBonusSum += share;

    var monthlyTaxable = Math.max(0, baseSalary - meal);
    var skipIns = isSole && owner;

    var npsBefore = clampVal_(monthlyTaxable, npsErRule.cap_min, npsErRule.cap_max);
    var npsAfter = clampVal_(monthlyTaxable + (share / 12), npsErRule.cap_min, npsErRule.cap_max);
    var npsDelta = skipIns ? 0 : floor10Payroll_(12 * Math.max(0, npsAfter - npsBefore) * Number(npsErRule.rate));

    var annualMaxNhis = nhisErRule.cap_max ? Number(nhisErRule.cap_max) * 12 : 999999999999;
    var eligibleNhisShare = Math.max(0, Math.min(share, annualMaxNhis - monthlyTaxable * 12));
    var nhisBaseDelta = skipIns ? 0 : floor10Payroll_(eligibleNhisShare * Number(nhisErRule.rate));
    var ltcDelta = skipIns ? 0 : floor10Payroll_(nhisBaseDelta * Number(ltcErRule.rate));
    var nhisDelta = nhisBaseDelta + ltcDelta;

    var eiIaci = owner ? 0 : (floor10Payroll_(share * Number(eiErRule.rate)) + floor10Payroll_(share * Number(iaciErRule.rate)));
    var empDelta = npsDelta + nhisDelta + eiIaci;

    weightedInsDelta += mode === 'STAFF_ONLY' ? (owner ? 0 : empDelta * scaleStaff) : (empDelta * scaleAll);

    return {
      emp_id: e.emp_id || e.id,
      name: e.name,
      employment_type: (isSole && owner) ? 'SOLE_OWNER' : (e.employment_type || e.rawType),
      bonusShare: share,
      npsDelta: npsDelta,
      nhisDelta: nhisDelta,
      eiIaciDelta: eiIaci,
      employerInsDelta: empDelta
    };
  });

  var insDelta = floor10Payroll_(weightedInsDelta);
  var deductibleBonus = isSole ? Math.max(0, B - ownerBonusSum) : B;
  var profitAfter = Math.max(0, profitBefore - deductibleBonus - insDelta);

  var taxFn = typeof calculateIncomeOrCorpTax === 'function'
    ? calculateIncomeOrCorpTax
    : require('./taxService.gs').calculateIncomeOrCorpTax;
  var taxBefore = taxFn(profitBefore, entityType, dateStr, rateRows, { isSme: isSme }).total;
  var taxAfter = taxFn(profitAfter, entityType, dateStr, rateRows, { isSme: isSme }).total;
  var taxSaving = Math.max(0, taxBefore - taxAfter);
  var netCashOut = B + insDelta - taxSaving;

  return {
    bonusTotal: B,
    deductibleBonus: deductibleBonus,
    employerInsDelta: insDelta,
    profitBefore: profitBefore,
    profitAfter: profitAfter,
    taxBefore: taxBefore,
    taxAfter: taxAfter,
    taxSavingEst: taxSaving,
    netCashOut: netCashOut,
    breakdown: breakdown
  };
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    lookupWithholdingTax: lookupWithholdingTax,
    calculateEmployeeMonthlyPayroll: calculateEmployeeMonthlyPayroll,
    simulateYearEndBonus: simulateYearEndBonus
  };
}
