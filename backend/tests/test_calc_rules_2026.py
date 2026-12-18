"""2026-12 점검에서 반영한 급여·세무 계산 규칙 단위 테스트 (DB 없이 순수 함수만 검사)."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.enterprise_ops_v5_service import calc_legal_annual_leave, calc_overtime_pay_krw  # noqa: E402
from app.services.payroll_service import calculate_monthly_payroll_settlement, capped_non_tax  # noqa: E402
from app.services.tax_service import calculate_income_or_corp_tax, calculate_vat_estimate  # noqa: E402


def test_overtime_without_premium_pays_plain_hours():
    # 통상시급 10,000원, 연장 10시간: 가산 시 150,000원, 5인 미만 가산 없음 100,000원 (야간 가산도 없음)
    assert calc_overtime_pay_krw(2_090_000, 10, 0, 0) == 150_000
    assert calc_overtime_pay_krw(2_090_000, 10, 4, 0, premium=False) == 100_000
    # 휴일 10시간 중 8시간 초과 2시간은 2.0배
    assert calc_overtime_pay_krw(2_090_000, 0, 0, 10, 2) == 160_000


def test_childcare_nontax_capped_per_child():
    assert capped_non_tax(200_000, 0, 500_000, 0, 1) == 400_000
    assert capped_non_tax(200_000, 0, 500_000, 0, 2) == 600_000
    assert capped_non_tax(200_000, 0, 500_000, 0, 0) == 200_000


def _emp(**kw):
    base = {"id": "E1", "name": "A", "rawType": "REGULAR", "base": 3_000_000, "meal": 0, "carAllowance": 0,
            "childcareAllowance": 0, "researchAllowance": 0, "customBonus": 0, "hireDate": "2020-01-01", "resignDate": "", "status": "ACTIVE"}
    base.update(kw)
    return base


def test_mid_month_hire_has_no_pension_health_and_resign_month_is_not_prorated():
    full = calculate_monthly_payroll_settlement([_emp()], "PROPORTIONAL", 0, year=2026, month=6)
    hired_16th = calculate_monthly_payroll_settlement([_emp(hireDate="2026-06-16")], "PROPORTIONAL", 0, year=2026, month=6)
    hired_1st = calculate_monthly_payroll_settlement([_emp(hireDate="2026-06-01")], "PROPORTIONAL", 0, year=2026, month=6)
    resign_15th = calculate_monthly_payroll_settlement([_emp(resignDate="2026-06-15", status="RESIGNED")], "PROPORTIONAL", 0, year=2026, month=6)
    assert hired_1st["employerIns"] == full["employerIns"]
    # 16일 입사: 국민연금·건강·장기요양 없이 고용·산재(일할 급여 기준)만 남는다
    assert 0 < hired_16th["employerIns"] < full["employerIns"] * 0.3
    # 15일 퇴사: 급여는 일할이지만 연금·건강보험은 월 전액 기준이라 사업주 부담이 절반보다 크다
    assert resign_15th["grossPay"] < full["grossPay"]
    assert resign_15th["employerIns"] > full["employerIns"] * 0.6


def test_annual_leave_as_of_reference_date():
    # 2025-09-01 입사, 2026-03-31 기준: 만근 6개월 = 6일 (연말 기준이면 15일)
    assert calc_legal_annual_leave("2025-09-01", 2026) == 15.0
    assert calc_legal_annual_leave("2025-09-01", 2026, as_of=date(2026, 3, 31)) == 6.0


def test_non_sme_minimum_tax_limits_credits():
    sme = calculate_income_or_corp_tax(1_000_000_000, entity_type="CORP", is_sme=True, general_credits=500_000_000, tax_year=2026)
    big = calculate_income_or_corp_tax(1_000_000_000, entity_type="CORP", is_sme=False, general_credits=500_000_000, tax_year=2026)
    assert sme["minTaxFloor"] == 70_000_000
    assert big["minTaxFloor"] == 100_000_000


def test_vat_refund_is_negative_and_threshold_uses_supply():
    st = {"revenue": 10_000_000, "vatOut": 1_000_000, "vatIn": 3_000_000, "monthsCount": 12, "cardSalesGross": 0}
    assert calculate_vat_estimate(st, "GENERAL", "CORP")["estVat"] == -2_000_000
    # 공급가액 9.5억(부가세 포함 10.45억) 개인사업자도 카드 발행세액공제 대상
    st2 = {"revenue": 950_000_000, "vatOut": 95_000_000, "vatIn": 0, "monthsCount": 12, "cardSalesGross": 100_000_000}
    assert calculate_vat_estimate(st2, "GENERAL", "INDIVIDUAL")["cardCredit"] == 1_300_000
