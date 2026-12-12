import { describe, it, expect } from 'vitest';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const payroll = require('../src/services/payrollService.gs');

const SAMPLE_RATES = [
  { category: 'NPS', payer_type: 'EMPLOYEE', status: 'ACTIVE', effective_from: '2026-07-01', effective_to: '9999-12-31', rate: 0.045, cap_min: 400000, cap_max: 6370000 },
  { category: 'NPS', payer_type: 'EMPLOYER', status: 'ACTIVE', effective_from: '2026-07-01', effective_to: '9999-12-31', rate: 0.045, cap_min: 400000, cap_max: 6370000 },
  { category: 'NHIS', payer_type: 'EMPLOYEE', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.03545, cap_min: 279266, cap_max: 119150700 },
  { category: 'NHIS', payer_type: 'EMPLOYER', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.03545, cap_min: 279266, cap_max: 119150700 },
  { category: 'LTC', payer_type: 'EMPLOYEE', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.1295 },
  { category: 'LTC', payer_type: 'EMPLOYER', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.1295 },
  { category: 'EI', payer_type: 'EMPLOYEE', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.009 },
  { category: 'EI', payer_type: 'EMPLOYER', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.0115 },
  { category: 'IACI', payer_type: 'EMPLOYER', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: '9999-12-31', rate: 0.007 }
];

const SAMPLE_TAX_TABLE = [
  { effective_from: '2026-03-01', effective_to: '9999-12-31', salary_min: 3000000, salary_max: 4500000, dep_1: 189400, dep_2: 162100, dep_3: 115200, child_deduction_rule: '{"one":12500,"two":29160,"extra":25000}', status: 'ACTIVE' }
];

describe('payrollService.gs — 4대보험 · 원천징수 · 보너스 시뮬레이션 검증', () => {
  it('REGULAR vs CORP_CEO(고용·산재 제외) vs SOLE_OWNER(원장/원천세 제외) 분기를 정확히 계산한다', () => {
    const reg = payroll.calculateEmployeeMonthlyPayroll(
      { emp_id: 'E1', name: '일반직원', employment_type: 'REGULAR', dependents_count: 1, children_8_20_count: 1, base_salary: 4200000, non_tax_meal: 200000 },
      '2026-12-01', SAMPLE_RATES, SAMPLE_TAX_TABLE, 'CORP'
    );
    expect(reg.monthlyTaxable).toBe(4000000);
    expect(reg.employee.nps).toBe(180000);
    expect(reg.employer.ei).toBe(46000);
    expect(reg.employer.iaci).toBe(28000);
    // 간이세액 189,400 - 1자녀 12,500 = 176,900
    expect(reg.employee.incomeTax).toBe(176900);

    const ceo = payroll.calculateEmployeeMonthlyPayroll(
      { emp_id: 'E2', name: '법인대표', employment_type: 'CORP_CEO', dependents_count: 2, children_8_20_count: 0, base_salary: 8200000, non_tax_meal: 200000 },
      '2026-12-01', SAMPLE_RATES, SAMPLE_TAX_TABLE, 'CORP'
    );
    // 월과세 800만 -> 국민연금 상한 637만 적용 (6,370,000 * 0.045 = 286,650)
    expect(ceo.employee.nps).toBe(286650);
    expect(ceo.employee.ei).toBe(0);
    expect(ceo.employer.ei).toBe(0);
    expect(ceo.employer.iaci).toBe(0);

    const sole = payroll.calculateEmployeeMonthlyPayroll(
      { emp_id: 'E3', name: '개인사장', employment_type: 'SOLE_OWNER', base_salary: 6000000, non_tax_meal: 200000 },
      '2026-12-01', SAMPLE_RATES, SAMPLE_TAX_TABLE, 'SOLE'
    );
    expect(sole.employee.totalDeduction).toBe(0);
    expect(sole.employer.totalBurden).toBe(0);
  });

  it('연말 보너스 시뮬레이션: 국민연금 12개월 분할 상한 비교 및 개인사업자 대표자 상여 필요경비 불산입', () => {
    const employees = [
      { emp_id: 'EMP1', name: '김대표', employment_type: 'CORP_CEO', base_salary: 8500000, non_tax_meal: 200000, status: 'ACTIVE' },
      { emp_id: 'EMP2', name: '이직원', employment_type: 'REGULAR', base_salary: 4200000, non_tax_meal: 200000, status: 'ACTIVE' }
    ];

    const corpSim = payroll.simulateYearEndBonus(
      { bonusTotal: 40000000, distributionMode: 'PROPORTIONAL', dateStr: '2026-12-01', targetHeadCount: 2 },
      { entityType: 'CORP', isSme: true, employees, rateRows: SAMPLE_RATES, profitBefore: 235000000 }
    );
    // 법인은 4,000만 전액 손금 인정
    expect(corpSim.deductibleBonus).toBe(40000000);
    // 김대표는 이미 상한(637만) 초과이므로 npsDelta=0
    expect(corpSim.breakdown[0].npsDelta).toBe(0);
    expect(corpSim.breakdown[1].npsDelta).toBeGreaterThan(0);
    expect(corpSim.netCashOut).toBe(corpSim.bonusTotal + corpSim.employerInsDelta - corpSim.taxSavingEst);

    const soleSim = payroll.simulateYearEndBonus(
      { bonusTotal: 40000000, distributionMode: 'PROPORTIONAL', dateStr: '2026-12-01', targetHeadCount: 2 },
      { entityType: 'SOLE', isSme: true, employees, rateRows: SAMPLE_RATES, profitBefore: 235000000 }
    );
    // 개인사업자는 대표자 배분액이 필요경비에서 제외되어야 함
    expect(soleSim.deductibleBonus).toBeLessThan(40000000);
  });
});
