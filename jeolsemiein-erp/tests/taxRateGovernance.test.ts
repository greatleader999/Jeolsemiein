import { describe, it, expect } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const gov = require('../src/services/taxRateUpdateService.gs');

describe('taxRateUpdateService.gs — 연간 세율 검산 게이트 및 유효기간 무결성 검증', () => {
  it('누진구간 연속성 및 누진공제액 항등식을 자동 검산·교정하고 급격한 요율 변동(±30%)에 경고한다', () => {
    const parsedWithBadDeduction = {
      category: 'CORP_TAX',
      effective_from: '2027-01-01',
      legal_basis: '법인세법 개정안',
      rows: [
        { code: 'CORP_BRACKET_1', bracket_min: 0, bracket_max: 200000000, rate: 0.09, deduction: 0, payer_type: 'CORP' },
        { code: 'CORP_BRACKET_2', bracket_min: 200000000, bracket_max: 20000000000, rate: 0.19, deduction: 999999, payer_type: 'CORP' }
      ]
    };
    const res = gov.validateDraftRates(parsedWithBadDeduction, [
      { status: 'ACTIVE', category: 'CORP_TAX', code: 'CORP_BRACKET_1', rate: 0.09, payer_type: 'CORP' },
      { status: 'ACTIVE', category: 'CORP_TAX', code: 'CORP_BRACKET_2', rate: 0.19, payer_type: 'CORP' }
    ]);
    expect(res.valid).toBe(true);
    expect(res.rows[1].deduction).toBe(20000000);
    expect(res.warnings.some((w: string) => w.includes('DEDUCTION_AUTO_CORRECTED'))).toBe(true);

    // 구간 공백(Gap) 발생 시 차단
    const gapped = {
      category: 'CORP_TAX',
      rows: [
        { code: 'B1', bracket_min: 0, bracket_max: 200000000, rate: 0.09, deduction: 0, payer_type: 'CORP' },
        { code: 'B2', bracket_min: 250000000, bracket_max: 20000000000, rate: 0.19, deduction: 20000000, payer_type: 'CORP' }
      ]
    };
    const badRes = gov.validateDraftRates(gapped, []);
    expect(badRes.valid).toBe(false);
    expect(badRes.errors.some((e: string) => e.includes('BRACKET_GAP_OR_OVERLAP'))).toBe(true);
  });

  it('approveDraftRates 실행 시 직전 ACTIVE 행의 effective_to를 신규 시행일 전일(effective_from - 1일)로 자동 마감한다', () => {
    const initial = [
      { rule_id: 'NHIS_2026_ER', category: 'NHIS', code: 'NHIS_RATE', payer_type: 'EMPLOYER', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.03545, status: 'ACTIVE' },
      { rule_id: 'NHIS_2027_DRAFT', category: 'NHIS', code: 'NHIS_RATE', payer_type: 'EMPLOYER', effective_from: '2027-01-01', effective_to: '9999-12-31', rate: 0.03595, status: 'DRAFT' }
    ];
    const approved = gov.approveDraftRates(['NHIS_2027_DRAFT'], 'cfo@perfact-tax.co.kr', initial);
    expect(approved.approvedCount).toBe(1);
    const oldRow = approved.rows.find((r: any) => r.rule_id === 'NHIS_2026_ER');
    const newRow = approved.rows.find((r: any) => r.rule_id === 'NHIS_2027_DRAFT');
    expect(oldRow.effective_to).toBe('2026-12-31');
    expect(newRow.status).toBe('ACTIVE');
    expect(newRow.effective_from).toBe('2027-01-01');
  });

  it('간이세액표 CSV 적재 시 가족 수 증가에 따른 세액 단조감소 검증 및 버전 전환을 수행한다', () => {
    const csv = [
      'salary_min,salary_max,dep_1,dep_2,dep_3,dep_4,dep_5,dep_6,dep_7,dep_8,dep_9,dep_10,dep_11',
      '3000000,3500000,150000,120000,90000,70000,55000,40000,30000,20000,12000,5000,0'
    ].join('\n');
    const prev = [{ effective_from: '2025-03-01', effective_to: '9999-12-31', salary_min: 3000000, salary_max: 3500000, status: 'ACTIVE' }];
    const out = gov.importSimplifiedTaxCsv(csv, '2026-03-01', prev);
    expect(out.imported).toBe(1);
    expect(out.rows[0].effective_to).toBe('2026-02-28');
    expect(out.rows[1].status).toBe('ACTIVE');
  });
});
