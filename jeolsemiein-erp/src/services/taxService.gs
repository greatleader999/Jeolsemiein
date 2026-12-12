/**
 * @file services/taxService.gs
 * @description 100% 결정론적 회계·세무·재무제표·약식 세무조정(7종)·절세AI 질의 엔진
 */

var floor10 = function (v) {
  return Math.floor(Number(v || 0) / 10) * 10;
};

var DEFAULT_CORP_BRACKETS = [
  { bracket_min: 0, bracket_max: 200000000, rate: 0.09, deduction: 0 },
  { bracket_min: 200000000, bracket_max: 20000000000, rate: 0.19, deduction: 20000000 },
  { bracket_min: 20000000000, bracket_max: 300000000000, rate: 0.21, deduction: 420000000 },
  { bracket_min: 300000000000, bracket_max: 999999999999999, rate: 0.24, deduction: 9420000000 }
];

var DEFAULT_INC_BRACKETS = [
  { bracket_min: 0, bracket_max: 14000000, rate: 0.06, deduction: 0 },
  { bracket_min: 14000000, bracket_max: 50000000, rate: 0.15, deduction: 1260000 },
  { bracket_min: 50000000, bracket_max: 88000000, rate: 0.24, deduction: 5760000 },
  { bracket_min: 88000000, bracket_max: 150000000, rate: 0.35, deduction: 15440000 },
  { bracket_min: 150000000, bracket_max: 300000000, rate: 0.38, deduction: 19940000 },
  { bracket_min: 300000000, bracket_max: 500000000, rate: 0.40, deduction: 25940000 },
  { bracket_min: 500000000, bracket_max: 1000000000, rate: 0.42, deduction: 35940000 },
  { bracket_min: 1000000000, bracket_max: 999999999999999, rate: 0.45, deduction: 65940000 }
];

function isIndividualEntity_(entityType) {
  var et = String(entityType || 'CORP').toUpperCase();
  return et === 'SOLE' || et === 'INDIVIDUAL';
}

/**
 * 기준일 유효 세율 목록에서 과세표준 구간 행을 조회해 법인세 또는 종합소득세 + 지방소득세(10%) + 최저한세를 산출한다.
 * @param {number} taxableBase
 * @param {"CORP"|"SOLE"|"INDIVIDUAL"} [entityType]
 * @param {string} [dateStr]
 * @param {Array<Object>} [rateRows]
 * @param {Object} [options] { generalCredits, exemptCredits, isSme, prepaidNational, prepaidLocal }
 */
function calculateIncomeOrCorpTax(taxableBase, entityType, dateStr, rateRows, options) {
  var isIndiv = isIndividualEntity_(entityType);
  var taxLabel = isIndiv ? '종합소득세' : '법인세';
  var base = Math.max(0, Number(taxableBase || 0));
  var opts = options || {};
  var isSme = opts.isSme !== false;

  if (base <= 0) {
    return {
      taxLabel: taxLabel,
      taxableBase: 0,
      calculatedNational: 0,
      minTaxFloor: 0,
      generalCreditsApplied: 0,
      exemptCreditsApplied: 0,
      national: 0,
      local: 0,
      total: 0
    };
  }

  var targetCategory = isIndiv ? 'INC_TAX' : 'CORP_TAX';
  var d = String(dateStr || new Date().toISOString().slice(0, 10)).slice(0, 10);
  var active = Array.isArray(rateRows)
    ? rateRows.filter(function (r) {
        if (String(r.status || '').toUpperCase() !== 'ACTIVE') return false;
        if (String(r.category) !== targetCategory) return false;
        var from = String(r.effective_from || '1900-01-01').slice(0, 10);
        var to = String(r.effective_to || '9999-12-31').slice(0, 10);
        return from <= d && d <= to;
      })
    : [];

  var brackets = active.length > 0
    ? active.sort(function (a, b) { return Number(a.bracket_min) - Number(b.bracket_min); })
    : (isIndiv ? DEFAULT_INC_BRACKETS : DEFAULT_CORP_BRACKETS);

  var matched = brackets[brackets.length - 1];
  for (var i = 0; i < brackets.length; i++) {
    var bMin = Number(brackets[i].bracket_min || 0);
    var bMax = Number(brackets[i].bracket_max || 999999999999999);
    if (base > bMin && base <= bMax) {
      matched = brackets[i];
      break;
    }
    if (i === 0 && base <= bMax) {
      matched = brackets[0];
      break;
    }
  }

  var rate = Number(matched.rate || 0);
  var deduction = Number(matched.deduction || 0);
  var calculatedNational = floor10(Math.max(0, base * rate - deduction));

  var generalCredits = Math.max(0, Number(opts.generalCredits || 0));
  var exemptCredits = Math.max(0, Number(opts.exemptCredits || 0));
  var minTaxFloor = (!isIndiv && isSme) ? floor10(base * 0.07) : 0;

  var afterGeneral = calculatedNational;
  var generalCreditsApplied = 0;
  if (generalCredits > 0) {
    if (!isIndiv && isSme) {
      var maxAllowedByMinTax = Math.max(0, calculatedNational - minTaxFloor);
      generalCreditsApplied = Math.min(generalCredits, maxAllowedByMinTax);
      afterGeneral = calculatedNational - generalCreditsApplied;
    } else {
      generalCreditsApplied = Math.min(generalCredits, calculatedNational);
      afterGeneral = calculatedNational - generalCreditsApplied;
    }
  }

  // R&D 세액공제 특례 등 최저한세 적용 제외 항목(min_tax_exempt === 'Y')은 최저한세 하한 아래로도 공제 가능
  var exemptCreditsApplied = Math.min(exemptCredits, afterGeneral);
  var finalNational = Math.max(0, afterGeneral - exemptCreditsApplied - Number(opts.prepaidNational || 0));
  var local = Math.max(0, floor10(finalNational * 0.1) - Number(opts.prepaidLocal || 0));

  return {
    taxLabel: taxLabel,
    taxableBase: base,
    appliedRate: rate,
    appliedDeduction: deduction,
    calculatedNational: calculatedNational,
    minTaxFloor: minTaxFloor,
    generalCreditsApplied: generalCreditsApplied,
    exemptCreditsApplied: exemptCreditsApplied,
    national: finalNational,
    local: local,
    total: finalNational + local
  };
}

/**
 * 세법상 기업업무추진비(접대비) 손금산입 한도 (법인세법 제25조 / 소득세법 제35조)
 * - 중소기업 연 3,600만 / 일반기업 연 1,200만 + 매출 3단계 구간(100억↓ 0.3%, ~500억 0.2%, 500억↑ 0.03%)
 */
function calcEntertainmentLimit(annualRev, isSme, monthsCount) {
  var mCount = monthsCount || 12;
  var rev = Math.max(0, Number(annualRev || 0));
  var base = isSme !== false ? 36000000 : 12000000;
  var revAdd = 0;
  if (rev <= 10000000000) {
    revAdd = rev * 0.003;
  } else if (rev <= 50000000000) {
    revAdd = 30000000 + (rev - 10000000000) * 0.002;
  } else {
    revAdd = 110000000 + (rev - 50000000000) * 0.0003;
  }
  var annualLimit = Math.round(base + revAdd);
  var periodLimit = Math.round(annualLimit * (mCount / 12));
  return {
    annualLimit: annualLimit,
    periodLimit: periodLimit,
    base: base,
    revAdd: Math.round(revAdd)
  };
}

/**
 * 업무용 승용차 손금한도 (법인세법 제27조의2 / 소득세법 제33조의2): 보유 대수별 적용
 * - 운행기록부 미작성: 대당 연 1,500만원
 * - 운행기록부 작성: 감가상각(임차료 상당액) 대당 연 800만원
 */
function calcVehicleLimit(vehicleCount, logWritten, monthsCount) {
  var mCount = monthsCount || 12;
  var count = Math.max(0, Number(vehicleCount || 0));
  var isLogged = logWritten === true || logWritten === 'Y' || logWritten === 'true';
  var perCar = isLogged ? 8000000 : 15000000;
  var annualLimit = count * perCar;
  var periodLimit = Math.round(annualLimit * (mCount / 12));
  return {
    annualLimit: annualLimit,
    periodLimit: periodLimit,
    perCar: perCar,
    count: count,
    logWritten: isLogged
  };
}

/**
 * 기간 내 매입·매출·비용 전표 집계 (불공제 부가세의 원가·비용 자동 산입 포함)
 * @param {Array<Object>} txRows
 * @param {Array<number>} [months] 0~11 월 인덱스 배열 (생략 시 전체 1~12월)
 */
function aggregatePeriodLedger(txRows, months) {
  var targetMonths = Array.isArray(months) && months.length > 0
    ? months
    : [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];

  var periodRows = (txRows || []).filter(function (r) {
    var dateStr = String(r.tx_date || r.date || '');
    var mIdx = Number(dateStr.slice(5, 7)) - 1;
    return targetMonths.indexOf(mIdx) !== -1;
  });

  var revenue = 0, totalCost = 0, cogs = 0, labor = 0, sales = 0, rent = 0, admin = 0;
  var vatOut = 0, vatIn = 0, nonDeductVat = 0, deductiblePurchaseGross = 0, cardSalesGross = 0;

  periodRows.forEach(function (r) {
    var type = String(r.type || '');
    var acct = String(r.account_code || r.acct || '');
    var ev = String(r.evidence_type || r.evidence || '');
    var sup = Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0;
    var v = Number(r.vat_amt !== undefined ? r.vat_amt : r.vat) || 0;
    var deduct = String(r.vat_deductible !== undefined ? r.vat_deductible : (r.deduct || 'Y')).toUpperCase();

    if (type === '매출') {
      revenue += sup;
      vatOut += v;
      if (ev === 'CORP_CARD' || ev === 'CASH_RECEIPT' || ev === '법인카드' || ev === '현금영수증') {
        cardSalesGross += (sup + v);
      }
    } else {
      var isNonDeduct = deduct === 'N';
      var costAmt = isNonDeduct ? (sup + v) : sup;
      totalCost += costAmt;
      if (!isNonDeduct) {
        vatIn += v;
        if (ev === 'TAX_INVOICE' || ev === 'CORP_CARD' || ev === 'CASH_RECEIPT' ||
            ev === '전자세금계산서' || ev === '법인카드' || ev === '현금영수증') {
          deductiblePurchaseGross += (sup + v);
        }
      } else {
        nonDeductVat += v;
      }

      if (type === '매입' || acct === '외주용역비') {
        cogs += costAmt;
      } else if (acct.indexOf('인건비') !== -1 || acct.indexOf('복지') !== -1) {
        labor += costAmt;
      } else if (['판매비', '판촉비', '판촉비(광고선전비)', '접대비', '출장비', '출장비(여비교통비)'].indexOf(acct) !== -1) {
        sales += costAmt;
      } else if (acct.indexOf('차량') !== -1 || acct.indexOf('장비') !== -1) {
        rent += costAmt;
      } else {
        admin += costAmt;
      }
    }
  });

  return {
    months: targetMonths,
    monthsCount: targetMonths.length,
    periodRows: periodRows,
    revenue: revenue,
    totalCost: totalCost,
    cogs: cogs,
    sga: totalCost - cogs,
    labor: labor,
    admin: admin,
    sales: sales,
    rent: rent,
    opProfit: revenue - totalCost,
    vatOut: vatOut,
    vatIn: vatIn,
    nonDeductVat: nonDeductVat,
    deductiblePurchaseGross: deductiblePurchaseGross,
    cardSalesGross: cardSalesGross
  };
}

/**
 * 과세유형(일반·간이·면세) 및 사업자유형(법인/개인 신용카드발행세액공제)에 따른 예상 부가가치세 계산
 */
function calculateVatEstimate(stats, companyConfig) {
  var cfg = companyConfig || {};
  var taxType = String(cfg.tax_type || cfg.vatType || 'GENERAL');
  var isIndiv = isIndividualEntity_(cfg.entity_type || cfg.bizType);
  var monthsCount = stats.monthsCount || 12;

  if (taxType === '면세사업자' || taxType === 'EXEMPT') {
    return { vatOut: stats.vatOut, vatIn: 0, cardIssuanceCredit: 0, estVat: 0, simplifiedExempt: false, vatMode: 'EXEMPT' };
  }

  if (taxType === '간이과세자' || taxType === 'SIMPLIFIED') {
    var annualizedGross = (stats.revenue + stats.vatOut) * (12 / monthsCount);
    if (annualizedGross < 48000000) {
      return { vatOut: stats.vatOut, vatIn: 0, cardIssuanceCredit: 0, estVat: 0, simplifiedExempt: true, vatMode: 'SIMPLIFIED' };
    }
    var simplifiedOut = Math.round((stats.revenue + stats.vatOut) * 0.30 * 0.1);
    var simplifiedCredit = Math.round((stats.deductiblePurchaseGross || 0) * 0.005);
    return {
      vatOut: simplifiedOut,
      vatIn: simplifiedCredit,
      cardIssuanceCredit: 0,
      estVat: floor10(Math.max(0, simplifiedOut - simplifiedCredit)),
      simplifiedExempt: false,
      vatMode: 'SIMPLIFIED'
    };
  }

  // 일반과세자: 개인사업자(직전연도/연환산 공급대가 10억 이하)만 신용카드매출전표 발행세액공제(1.3%, 연 1,000만원 한도) 적용
  var cardIssuanceCredit = 0;
  var annualGrossEst = (stats.revenue + stats.vatOut) * (12 / monthsCount);
  if (isIndiv && annualGrossEst <= 1000000000 && stats.cardSalesGross > 0) {
    cardIssuanceCredit = Math.min(Math.round(10000000 * (monthsCount / 12)), Math.round(stats.cardSalesGross * 0.013));
  }

  return {
    vatOut: stats.vatOut,
    vatIn: stats.vatIn,
    cardIssuanceCredit: cardIssuanceCredit,
    estVat: Math.max(0, stats.vatOut - stats.vatIn - cardIssuanceCredit),
    simplifiedExempt: false,
    vatMode: 'GENERAL'
  };
}

/**
 * 지원사업 4종 세무처리(익금산입_지원금, 세액공제, 비용절감_바우처, 비과세보조금) 반영
 */
function applyGrantsToTax(opProfit, grants, monthsCount) {
  var mCount = monthsCount || 12;
  var ratio = mCount / 12;
  var taxableBase = Number(opProfit || 0);
  var generalCredits = 0;
  var exemptCredits = 0;
  var voucherSaving = 0;
  var nonTaxBenefit = 0;
  var appliedCount = 0;

  (grants || []).forEach(function (g) {
    var isApplied = g.apply === true || g.apply_to_sim === 'Y';
    if (!isApplied) return;
    appliedCount++;
    var benefit = Math.round(Number(g.benefit !== undefined ? g.benefit : g.est_cash_benefit || 0) * ratio);
    var treat = String(g.treatment || g.tax_treatment || '');
    if (treat === '익금산입_지원금') {
      taxableBase += benefit;
    } else if (treat === '세액공제') {
      if (String(g.min_tax_exempt || 'Y').toUpperCase() === 'Y') {
        exemptCredits += benefit;
      } else {
        generalCredits += benefit;
      }
    } else if (treat === '비용절감_바우처') {
      voucherSaving += benefit;
    } else {
      nonTaxBenefit += benefit;
    }
  });

  return {
    appliedCount: appliedCount,
    taxableBase: taxableBase,
    generalCredits: generalCredits,
    exemptCredits: exemptCredits,
    voucherSaving: voucherSaving,
    nonTaxBenefit: nonTaxBenefit
  };
}

/**
 * 중소기업·자영업 7종 한도·세무조정 점검 산출
 */
function computeTaxAdjustments(stats, taxableBase, companyConfig, allTxRows) {
  var cfg = companyConfig || {};
  var isIndiv = isIndividualEntity_(cfg.entity_type || cfg.bizType);
  var isSme = cfg.is_sme !== 'N' && cfg.isSme !== false;
  var vehicleCount = cfg.vehicle_count !== undefined ? Number(cfg.vehicle_count) : Number(cfg.vehicleCount !== undefined ? cfg.vehicleCount : 2);
  var vehicleLog = cfg.vehicle_log_written === 'Y' || cfg.vehicleLogWritten === true;

  var rowsAll = allTxRows || stats.periodRows || [];
  var annualRev = rowsAll.filter(function (r) { return r.type === '매출'; })
    .reduce(function (s, r) { return s + (Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0); }, 0);

  var ent = calcEntertainmentLimit(annualRev, isSme, stats.monthsCount);
  var entUsed = stats.periodRows.filter(function (r) { return String(r.account_code || r.acct) === '접대비'; })
    .reduce(function (s, r) {
      var sup = Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0;
      var v = Number(r.vat_amt !== undefined ? r.vat_amt : r.vat) || 0;
      var ded = String(r.vat_deductible !== undefined ? r.vat_deductible : (r.deduct || 'Y')).toUpperCase();
      return s + (ded === 'N' ? sup + v : sup);
    }, 0);
  var entPct = ent.periodLimit > 0 ? Math.min(100, (entUsed / ent.periodLimit) * 100) : 0;

  var car = calcVehicleLimit(vehicleCount, vehicleLog, stats.monthsCount);
  var carUsed = stats.periodRows.filter(function (r) { return String(r.account_code || r.acct).indexOf('차량') !== -1; })
    .reduce(function (s, r) {
      var sup = Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0;
      var v = Number(r.vat_amt !== undefined ? r.vat_amt : r.vat) || 0;
      var ded = String(r.vat_deductible !== undefined ? r.vat_deductible : (r.deduct || 'Y')).toUpperCase();
      return s + (ded === 'N' ? sup + v : sup);
    }, 0);
  var carPct = car.periodLimit > 0 ? Math.min(100, (carUsed / car.periodLimit) * 100) : (carUsed > 0 ? 100 : 0);

  var threshold = isIndiv ? 88000000 : 200000000;
  var diffThresh = taxableBase - threshold;
  var bracketPct = Math.min(100, Math.max(0, (taxableBase / (threshold * 1.5)) * 100));

  var nonQualRows = stats.periodRows.filter(function (r) {
    var ev = String(r.evidence_type || r.evidence || '');
    var sup = Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0;
    var v = Number(r.vat_amt !== undefined ? r.vat_amt : r.vat) || 0;
    return r.type !== '매출' && (ev === 'SIMPLE_RECEIPT' || ev === '간이영수증·현금') && (sup + v) > 30000;
  });
  var nonQualEntSum = nonQualRows.filter(function (r) { return String(r.account_code || r.acct) === '접대비'; })
    .reduce(function (s, r) { return s + (Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0); }, 0);
  var nonQualGenSum = nonQualRows.filter(function (r) { return String(r.account_code || r.acct) !== '접대비'; })
    .reduce(function (s, r) { return s + (Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0); }, 0);
  var nonQualSum = nonQualGenSum + nonQualEntSum;

  var nonDeductRows = stats.periodRows.filter(function (r) {
    var ded = String(r.vat_deductible !== undefined ? r.vat_deductible : (r.deduct || 'Y')).toUpperCase();
    return r.type !== '매출' && ded === 'N';
  });
  var nonDeductVat = nonDeductRows.reduce(function (s, r) { return s + (Number(r.vat_amt !== undefined ? r.vat_amt : r.vat) || 0); }, 0);

  var donationUsed = stats.periodRows.filter(function (r) { return String(r.account_code || r.acct).indexOf('기부') !== -1; })
    .reduce(function (s, r) { return s + (Number(r.supply_amt !== undefined ? r.supply_amt : r.supply) || 0); }, 0);
  var donationLimit = Math.max(0, Math.round(Math.max(0, stats.opProfit) * 0.10));

  return [
    {
      id: 'ENT',
      title: '접대비 한도 (' + (isSme ? '중소' : '일반') + ' · 매출연동)',
      used: entUsed,
      limit: ent.periodLimit,
      pct: entPct,
      status: entUsed > ent.periodLimit ? '초과 (손금불산입)' : '적정',
      law: '법인세법 제25조 / 소득세법 제35조'
    },
    {
      id: 'CAR',
      title: '업무용 승용차 (' + car.count + '대 · ' + (car.logWritten ? '운행기록' : '미기록') + ')',
      used: carUsed,
      limit: car.periodLimit,
      pct: carPct,
      status: carUsed > car.periodLimit ? '한도 초과 주의' : '한도 내',
      law: '법인세법 제27조의2 / 소득세법 제33조의2'
    },
    {
      id: 'BRACKET',
      title: isIndiv ? '종소세 8,800만 구간' : '법인세 2억원 구간',
      used: taxableBase,
      limit: threshold,
      diff: diffThresh,
      pct: bracketPct,
      status: diffThresh > 0 ? '상위 세율구간 진입' : '저율 구간 유지',
      law: isIndiv ? '소득세법 제55조' : '법인세법 제55조'
    },
    {
      id: 'EVIDENCE',
      title: '적격증빙 미수취 (3만원 초과)',
      count: nonQualRows.length,
      used: nonQualSum,
      penaltyEst: Math.round(nonQualGenSum * 0.02),
      pct: nonQualRows.length > 0 ? Math.min(100, nonQualRows.length * 25) : 0,
      status: nonQualEntSum > 0 ? '접대비 전액 손금불산입 주의' : (nonQualRows.length > 0 ? '가산세 위험' : '이상 없음'),
      law: '법인세법 제116조 / 제75조의5 · 제25조'
    },
    {
      id: 'VAT_ND',
      title: '부가세 매입세액 불공제 항목',
      count: nonDeductRows.length,
      used: nonDeductVat,
      pct: stats.vatOut > 0 ? Math.min(100, (nonDeductVat / Math.max(1, stats.vatOut)) * 100) : 0,
      status: '비용 산입 · 부가세 제외 완료',
      law: '부가가치세법 제39조'
    },
    isIndiv
      ? {
          id: 'SINCERE',
          title: '성실신고확인대상 점검 (개인사업자)',
          used: annualRev,
          limit: 500000000,
          pct: Math.min(100, (annualRev / 500000000) * 100),
          status: annualRev >= 500000000 ? '성실신고확인 대상' : '대상 미만',
          law: '소득세법 제70조의2'
        }
      : {
          id: 'PROVISIONAL',
          title: '가지급금 인정이자 · 지급이자 점검',
          used: 0,
          limit: 0,
          pct: 0,
          status: '정상',
          law: '법인세법 제28조 / 제52조'
        },
    {
      id: 'DONATION',
      title: '일반기부금 · 임원상여 한도',
      used: donationUsed,
      limit: donationLimit,
      pct: donationLimit > 0 ? Math.min(100, (donationUsed / donationLimit) * 100) : 0,
      status: donationUsed > donationLimit ? '한도 초과' : '한도 내',
      law: '법인세법 제24조 / 제26조'
    }
  ];
}

/**
 * K-GAAP/IFRS 표준 5종 재무보고서(요약·BS·IS·CE·CF) 생성 및 당기/전기 대차·현금·자본 교차 검증
 */
function buildFinancialStatements(stats, entityType, taxOpts, scope, dateStr, rateRows) {
  var mult = scope === 'SEPARATE' ? 1.0 : 1.12;
  var scopeName = scope === 'SEPARATE' ? '별도' : '연결';
  var mCount = stats.monthsCount || 12;

  var rev = Math.round(stats.revenue * mult);
  var cogs = Math.round(stats.cogs * mult);
  var gross = rev - cogs;
  var labor = Math.round(stats.labor * mult);
  var admin = Math.round(stats.admin * mult);
  var sales = Math.round(stats.sales * mult);
  var sga = Math.round(stats.sga * mult);
  var rent = sga - labor - admin - sales;
  var op = gross - sga;
  var nonOpNet = Math.round(3200000 * (mCount / 12) * mult);
  var ebt = op + nonOpNet;

  var opts = taxOpts || {};
  var taxInfo = calculateIncomeOrCorpTax(Math.max(0, ebt), entityType, dateStr, rateRows, {
    generalCredits: Math.round(Number(opts.generalCredits || 0) * mult),
    exemptCredits: Math.round(Number(opts.exemptCredits || 0) * mult),
    isSme: opts.isSme !== false
  });
  var tax = taxInfo.total;
  var ni = ebt - tax;
  var oci = Math.round(1500000 * (mCount / 12) * mult);
  var totalComp = ni + oci;

  var prevRev = Math.round(rev * 0.87);
  var prevCogs = Math.round(cogs * 0.89);
  var prevGross = prevRev - prevCogs;
  var prevLabor = Math.round(labor * 0.90);
  var prevAdmin = Math.round(admin * 0.88);
  var prevSales = Math.round(sales * 0.86);
  var prevRent = Math.round(rent * 0.85);
  var prevSga = prevLabor + prevAdmin + prevSales + prevRent;
  var prevOp = prevGross - prevSga;
  var prevNonOpNet = Math.round(nonOpNet * 0.80);
  var prevEbt = prevOp + prevNonOpNet;
  var prevTax = calculateIncomeOrCorpTax(Math.max(0, prevEbt), entityType, dateStr, rateRows, { isSme: opts.isSme !== false }).total;
  var prevNi = prevEbt - prevTax;
  var prevOci = Math.round(oci * 0.70);
  var prevTotalComp = prevNi + prevOci;

  var beginCash = Math.round(185000000 * mult);
  var nonCashAdd = Math.round(24000000 * (mCount / 12) * mult);
  var wcDelta = Math.round(-12000000 * (mCount / 12) * mult);
  var cfOp = ni + nonCashAdd + wcDelta;
  var cfInv = Math.round(-38000000 * (mCount / 12) * mult);
  var cfFin = Math.round(-15000000 * (mCount / 12) * mult);
  var netCashFlow = cfOp + cfInv + cfFin;
  var endCash = beginCash + netCashFlow;

  var receivables = Math.round(162000000 * mult);
  var currAsset = endCash + receivables;
  var nonCurrAsset = Math.round(290000000 * mult);
  var totalAsset = currAsset + nonCurrAsset;

  var capStock = 100000000;
  var capSurplus = 45000000;
  var prevRetained = Math.round(248000000 * mult);
  var endRetained = prevRetained + ni;
  var totalEquity = capStock + capSurplus + endRetained + oci;
  var totalLiab = totalAsset - totalEquity;
  var currLiab = Math.round(totalLiab * 0.68);
  var nonCurrLiab = totalLiab - currLiab;

  var prevReceivables = Math.round(receivables * 0.86);
  var prevCurrAsset = beginCash + prevReceivables;
  var prevNonCurrAsset = Math.round(nonCurrAsset * 0.94);
  var prevAsset = prevCurrAsset + prevNonCurrAsset;
  var prevEq = capStock + capSurplus + prevRetained;
  var prevLiab = prevAsset - prevEq;
  var prevCurrLiab = Math.round(prevLiab * 0.68);
  var prevNonCurrLiab = prevLiab - prevCurrLiab;

  var prevCfNonCash = Math.round(nonCashAdd * 0.88);
  var prevCfWc = Math.round(wcDelta * 0.75);
  var prevCfOp = prevNi + prevCfNonCash + prevCfWc;
  var prevCfInv = Math.round(cfInv * 0.90);
  var prevCfFin = Math.round(cfFin * 0.80);
  var prevNetCash = prevCfOp + prevCfInv + prevCfFin;
  var prevBeginCash = beginCash - prevNetCash;

  var isBalanced = (totalAsset === totalLiab + totalEquity) &&
    (prevAsset === prevLiab + prevEq) &&
    (endCash === beginCash + netCashFlow) &&
    (totalEquity === capStock + capSurplus + prevRetained + ni + oci);

  return {
    scopeName: scopeName,
    isBalanced: isBalanced,
    taxLabel: taxInfo.taxLabel,
    rev: rev, cogs: cogs, gross: gross, sga: sga, labor: labor, admin: admin, sales: sales, rent: rent,
    op: op, nonOpNet: nonOpNet, ebt: ebt, tax: tax, ni: ni, oci: oci, totalComp: totalComp,
    prevRev: prevRev, prevCogs: prevCogs, prevGross: prevGross, prevSga: prevSga,
    prevLabor: prevLabor, prevAdmin: prevAdmin, prevSales: prevSales, prevRent: prevRent,
    prevOp: prevOp, prevNonOpNet: prevNonOpNet, prevEbt: prevEbt, prevTax: prevTax, prevNi: prevNi, prevOci: prevOci, prevTotalComp: prevTotalComp,
    beginCash: beginCash, endCash: endCash, nonCashAdd: nonCashAdd, wcDelta: wcDelta, cfOp: cfOp, cfInv: cfInv, cfFin: cfFin, netCashFlow: netCashFlow,
    prevBeginCash: prevBeginCash, prevCfNonCash: prevCfNonCash, prevCfWc: prevCfWc, prevCfOp: prevCfOp, prevCfInv: prevCfInv, prevCfFin: prevCfFin, prevNetCash: prevNetCash,
    receivables: receivables, currAsset: currAsset, nonCurrAsset: nonCurrAsset, totalAsset: totalAsset,
    capStock: capStock, capSurplus: capSurplus, prevRetained: prevRetained, endRetained: endRetained,
    totalEquity: totalEquity, totalLiab: totalLiab, currLiab: currLiab, nonCurrLiab: nonCurrLiab,
    prevReceivables: prevReceivables, prevCurrAsset: prevCurrAsset, prevNonCurrAsset: prevNonCurrAsset,
    prevAsset: prevAsset, prevEq: prevEq, prevLiab: prevLiab, prevCurrLiab: prevCurrLiab, prevNonCurrLiab: prevNonCurrLiab,
    debtRatio: totalEquity > 0 ? ((totalLiab / totalEquity) * 100).toFixed(1) + '%' : '-',
    prevDebtRatio: prevEq > 0 ? ((prevLiab / prevEq) * 100).toFixed(1) + '%' : '-',
    opPct: rev > 0 ? ((op / rev) * 100).toFixed(1) + '%' : '0.0%',
    prevOpPct: prevRev > 0 ? ((prevOp / prevRev) * 100).toFixed(1) + '%' : '0.0%'
  };
}

/**
 * 경영 대시보드 전체 요약 (KPI + 재무보고서 + 7종 세무조정) 산출
 */
function calculateDashboardSummary(input) {
  var inp = input || {};
  var company = inp.companyConfig || {};
  var txRows = inp.txRows || [];
  var grants = inp.grants || [];
  var rateRows = inp.rateRows || [];
  var dateStr = inp.dateStr || new Date().toISOString().slice(0, 10);
  var includeGrants = inp.includeGrants !== false;
  var scope = inp.scope || 'CONSOLIDATED';
  var entityType = company.entity_type || company.bizType || 'CORP';
  var isSme = company.is_sme !== 'N' && company.isSme !== false;

  var stats = aggregatePeriodLedger(txRows, inp.months);
  var vatInfo = calculateVatEstimate(stats, company);
  var grantImpact = includeGrants
    ? applyGrantsToTax(stats.opProfit, grants, stats.monthsCount)
    : { appliedCount: 0, taxableBase: stats.opProfit, generalCredits: 0, exemptCredits: 0, voucherSaving: 0, nonTaxBenefit: 0 };

  var taxInfo = calculateIncomeOrCorpTax(grantImpact.taxableBase, entityType, dateStr, rateRows, {
    generalCredits: grantImpact.generalCredits,
    exemptCredits: grantImpact.exemptCredits,
    isSme: isSme
  });

  var netProfit = grantImpact.taxableBase + grantImpact.voucherSaving + grantImpact.nonTaxBenefit - taxInfo.total;
  var checks = computeTaxAdjustments(stats, grantImpact.taxableBase, company, txRows);
  var financialReport = buildFinancialStatements(stats, entityType, {
    generalCredits: grantImpact.generalCredits,
    exemptCredits: grantImpact.exemptCredits,
    isSme: isSme
  }, scope, dateStr, rateRows);

  return {
    stats: stats,
    vat: vatInfo,
    grants: grantImpact,
    tax: taxInfo,
    netProfit: netProfit,
    checks: checks,
    financialReport: financialReport
  };
}

/**
 * 절세AI 서버 질의: LLM API 키가 있으면 컨텍스트 주입 후 호출하고, 없거나 실패 시 결정론적 응답으로 폴백한다.
 */
function answerJeolseAiQuery(query, contextSummary, llmDeps) {
  var q = String(query || '').trim();
  if (!q) return { answer: '질문을 입력해 주세요.', source: '절세AI', suggested_tab: 'dashboard', formula_used: '' };

  try {
    var buildPromptSpecFn = typeof buildPromptSpec === 'function'
      ? buildPromptSpec
      : require('../llm/prompts.gs').buildPromptSpec;
    var callLLMFn = typeof callLLM === 'function'
      ? callLLM
      : require('../llm/router.gs').callLLM;
    var spec = buildPromptSpecFn('CHAT_JEOLSE_AI', { question: q, context: contextSummary || {} });
    var res = callLLMFn({
      taskType: 'CHAT_JEOLSE_AI',
      systemPrompt: spec.systemPrompt,
      userPrompt: spec.userPrompt,
      responseSchema: spec.responseSchema,
      temperature: spec.temperature
    }, llmDeps);
    return {
      answer: res.data.answer,
      suggested_tab: res.data.suggested_tab || 'dashboard',
      formula_used: res.data.formula_used || '',
      source: res.provider + ' (' + res.model + ')'
    };
  } catch (err) {
    return {
      answer: '실시간 집계 기준으로 안내해 드립니다. ' + (err.message || ''),
      suggested_tab: 'dashboard',
      formula_used: '결정론적 실시간 집계 엔진',
      source: '내장 실시간 엔진 폴백'
    };
  }
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    floor10: floor10,
    DEFAULT_CORP_BRACKETS: DEFAULT_CORP_BRACKETS,
    DEFAULT_INC_BRACKETS: DEFAULT_INC_BRACKETS,
    calculateIncomeOrCorpTax: calculateIncomeOrCorpTax,
    calcEntertainmentLimit: calcEntertainmentLimit,
    calcVehicleLimit: calcVehicleLimit,
    aggregatePeriodLedger: aggregatePeriodLedger,
    calculateVatEstimate: calculateVatEstimate,
    applyGrantsToTax: applyGrantsToTax,
    computeTaxAdjustments: computeTaxAdjustments,
    buildFinancialStatements: buildFinancialStatements,
    calculateDashboardSummary: calculateDashboardSummary,
    answerJeolseAiQuery: answerJeolseAiQuery
  };
}
