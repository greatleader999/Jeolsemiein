import { describe, it, expect } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const tax = require('../src/services/taxService.gs');

describe('taxService.gs — 중소기업 · 자영업 세무/회계 정밀 검증', () => {
  it('법인세 2억원 경계 누진세율 + 10원 미만 절사 + 지방소득세 10%를 정확히 계산한다', () => {
    const r1 = tax.calculateIncomeOrCorpTax(200000000, 'CORP', '2026-12-31');
    expect(r1.national).toBe(18000000);
    expect(r1.local).toBe(1800000);
    expect(r1.total).toBe(19800000);

    const r2 = tax.calculateIncomeOrCorpTax(235000000, 'CORP', '2026-12-31');
    expect(r2.national).toBe(24650000);
    expect(r2.local).toBe(2465000);
    expect(r2.total).toBe(27115000);
  });

  it('개인사업자(SOLE) 8단계 종합소득세 누진세율 및 지방소득세를 계산한다', () => {
    const r50 = tax.calculateIncomeOrCorpTax(50000000, 'SOLE', '2026-12-31');
    expect(r50.taxLabel).toBe('종합소득세');
    expect(r50.national).toBe(6240000);
    expect(r50.local).toBe(624000);

    const r235 = tax.calculateIncomeOrCorpTax(235000000, 'SOLE', '2026-12-31');
    expect(r235.national).toBe(69360000);
    expect(r235.local).toBe(6936000);
  });

  it('중소기업 최저한세(7%)를 일반 세액공제와 최저한세 제외 R&D 세액공제로 분리 적용한다', () => {
    // 과세표준 2억 -> 산출세액 1,800만, 최저한세 7% = 1,400만 -> 일반 공제는 최대 400만까지만 적용
    const resGeneral = tax.calculateIncomeOrCorpTax(200000000, 'CORP', '2026-12-31', [], {
      isSme: true,
      generalCredits: 10000000,
      exemptCredits: 0
    });
    expect(resGeneral.minTaxFloor).toBe(14000000);
    expect(resGeneral.generalCreditsApplied).toBe(4000000);
    expect(resGeneral.national).toBe(14000000);

    // R&D 특례(exemptCredits)는 최저한세 하한 아래로도 공제 가능
    const resExempt = tax.calculateIncomeOrCorpTax(200000000, 'CORP', '2026-12-31', [], {
      isSme: true,
      generalCredits: 4000000,
      exemptCredits: 10000000
    });
    expect(resExempt.national).toBe(4000000);
    expect(resExempt.local).toBe(400000);
  });

  it('기준일(effective_from ~ effective_to)에 따라 과거/현재 ACTIVE 세율만 적용한다', () => {
    const rateRows = [
      { category: 'CORP_TAX', status: 'ACTIVE', effective_from: '2020-01-01', effective_to: '2022-12-31', bracket_min: 0, bracket_max: 200000000, rate: 0.10, deduction: 0 },
      { category: 'CORP_TAX', status: 'ACTIVE', effective_from: '2023-01-01', effective_to: '9999-12-31', bracket_min: 0, bracket_max: 200000000, rate: 0.09, deduction: 0 }
    ];
    const oldRes = tax.calculateIncomeOrCorpTax(100000000, 'CORP', '2022-06-01', rateRows);
    const newRes = tax.calculateIncomeOrCorpTax(100000000, 'CORP', '2026-06-01', rateRows);
    expect(oldRes.national).toBe(10000000);
    expect(newRes.national).toBe(9000000);
  });

  it('접대비(중소/일반·매출 3구간) 및 업무용 승용차(대수·운행기록) 법정 한도를 정확히 계산한다', () => {
    expect(tax.calcEntertainmentLimit(1480000000, true, 12).annualLimit).toBe(40440000);
    expect(tax.calcEntertainmentLimit(1480000000, false, 12).annualLimit).toBe(16440000);
    expect(tax.calcEntertainmentLimit(20000000000, true, 12).annualLimit).toBe(86000000);

    expect(tax.calcVehicleLimit(2, false, 12).annualLimit).toBe(30000000);
    expect(tax.calcVehicleLimit(3, false, 12).annualLimit).toBe(45000000);
    expect(tax.calcVehicleLimit(2, true, 12).annualLimit).toBe(16000000);
  });

  it('불공제 매입세액의 비용 산입 및 간이과세 4,800만원 미만 면제·일반/개인 카드발행공제를 검증한다', () => {
    const txs = [
      { tx_date: '2026-03-01', evidence_type: 'CORP_CARD', type: '매출', supply_amt: 20000000, vat_amt: 2000000, account_code: '용역·상품매출', vat_deductible: 'Y' },
      { tx_date: '2026-03-05', evidence_type: 'TAX_INVOICE', type: '매입', supply_amt: 5000000, vat_amt: 500000, account_code: '원재료·상품매입', vat_deductible: 'Y' },
      { tx_date: '2026-03-08', evidence_type: 'CORP_CARD', type: '비용', supply_amt: 1000000, vat_amt: 100000, account_code: '접대비', vat_deductible: 'N' }
    ];
    const stats = tax.aggregatePeriodLedger(txs, [2]);
    // 비용 = 5,000,000 + (1,000,000 + 불공제 VAT 100,000) = 6,100,000
    expect(stats.totalCost).toBe(6100000);
    expect(stats.opProfit).toBe(13900000);

    // 간이과세자 4,800만 미만 납부 면제
    const smallTxs = [
      { tx_date: '2026-01-10', evidence_type: 'CASH_RECEIPT', type: '매출', supply_amt: 30000000, vat_amt: 3000000, account_code: '용역·상품매출', vat_deductible: 'Y' }
    ];
    const smallStats = tax.aggregatePeriodLedger(smallTxs);
    const vatSimpExempt = tax.calculateVatEstimate(smallStats, { tax_type: '간이과세자', entity_type: 'SOLE' });
    expect(vatSimpExempt.simplifiedExempt).toBe(true);
    expect(vatSimpExempt.estVat).toBe(0);

    // 법인 일반과세는 카드발행세액공제 미적용, 개인사업자(10억 이하)는 적용
    const vatCorp = tax.calculateVatEstimate(stats, { tax_type: '일반과세자', entity_type: 'CORP' });
    const vatSole = tax.calculateVatEstimate(stats, { tax_type: '일반과세자', entity_type: 'SOLE' });
    expect(vatCorp.cardIssuanceCredit).toBe(0);
    expect(vatSole.cardIssuanceCredit).toBeGreaterThan(0);
  });

  it('지원사업 4종 세무처리 반영 및 5종 재무보고서 대차·현금·자본 일치를 검증한다', () => {
    const txs = [
      { tx_date: '2026-06-01', evidence_type: 'TAX_INVOICE', type: '매출', supply_amt: 1480000000, vat_amt: 148000000, account_code: '용역·상품매출', vat_deductible: 'Y' },
      { tx_date: '2026-06-05', evidence_type: 'TAX_INVOICE', type: '매입', supply_amt: 520000000, vat_amt: 52000000, account_code: '원재료·상품매입', vat_deductible: 'Y' },
      { tx_date: '2026-06-10', evidence_type: 'CONTRACT_ETC', type: '비용', supply_amt: 725000000, vat_amt: 0, account_code: '인건비', vat_deductible: 'N' }
    ];
    const grants = [
      { apply_to_sim: 'Y', est_cash_benefit: 14400000, tax_treatment: '익금산입_지원금', min_tax_exempt: 'N' },
      { apply_to_sim: 'Y', est_cash_benefit: 18500000, tax_treatment: '세액공제', min_tax_exempt: 'Y' },
      { apply_to_sim: 'Y', est_cash_benefit: 10000000, tax_treatment: '비용절감_바우처', min_tax_exempt: 'N' },
      { apply_to_sim: 'Y', est_cash_benefit: 5000000, tax_treatment: '비과세보조금', min_tax_exempt: 'N' }
    ];
    const summary = tax.calculateDashboardSummary({
      companyConfig: { entity_type: 'CORP', tax_type: '일반과세자', is_sme: 'Y', vehicle_count: '2', vehicle_log_written: 'N' },
      txRows: txs,
      grants: grants,
      includeGrants: true,
      dateStr: '2026-12-31'
    });
    expect(summary.grants.appliedCount).toBe(4);
    expect(summary.financialReport.isBalanced).toBe(true);
    expect(summary.financialReport.totalAsset).toBe(summary.financialReport.totalLiab + summary.financialReport.totalEquity);
    expect(summary.checks).toHaveLength(7);
  });
});
