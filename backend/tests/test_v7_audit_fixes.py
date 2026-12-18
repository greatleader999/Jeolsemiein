"""7차 HR 고도화 정밀 점검 후속 수정 테스트.

- 주 40시간 초과 소정근로의 연장근로 재분류, 휴일 8시간 초과 2.0배, 공휴일 휴일근로
- 퇴직금 월 임금 비과세 이중 합산 제거, 퇴직소득세·실수령액, 2012년 이전 근속분 한도 제외
- 퇴직급여충당부채 보충법 원장 반영과 손금불산입 표시, 퇴직소득 원천징수 신고 체크리스트
- 연차사용촉진 법정 기한, 절세AI 연차·퇴직소득세 질의
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")
PARK = "park.sr@jeolsemiein.local"  # EMP003
PW = "Password123!"


def _login(client: TestClient, email: str, password: str) -> None:
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def test_pure_calculations():
    from app.models import MasterEmployee
    from app.services.enterprise_ops_v5_service import calc_overtime_pay_krw
    from app.services.hr_retire_guard_service import (
        _tax_service_years,
        calc_executive_limits,
        calc_retirement_income_tax,
        calc_severance,
    )
    from app.services.hr_time_52h_service import compute_punch_breakdown, is_paid_holiday

    # 공휴일(추석 2026-09-25)과 대체공휴일 근무는 휴일근로, 평일은 8시간 초과분만 연장
    assert is_paid_holiday("2026-09-25") and is_paid_holiday("2026-03-02") and is_paid_holiday("2026-11-15")
    assert not is_paid_holiday("2026-11-14")
    bd = compute_punch_breakdown("2026-09-25T09:00:00+09:00", "2026-09-25T19:00:00+09:00", "2026-09-25")
    assert bd["holiday"] == 9.0 and bd["regular"] == 0.0

    # 휴일 10시간: 8시간까지 1.5배, 초과 2시간은 2.0배
    base = 2_090_000  # 시급 10,000원
    assert calc_overtime_pay_krw(base, 0, 0, 10, 2) == round(10_000 * (10 * 1.5 + 2 * 0.5))

    # 퇴직소득세: 3,000만원·5년 = 775,000원, 1억·10년 = 3,875,000원 (2023년 이후 근속연수공제)
    t1 = calc_retirement_income_tax(30_000_000, 5)
    assert t1["retirementIncomeTaxKrw"] == 775_000 and t1["localIncomeTaxKrw"] == 77_500
    assert calc_retirement_income_tax(100_000_000, 10)["retirementIncomeTaxKrw"] == 3_875_000
    assert _tax_service_years(date(2022, 3, 1), date(2026, 12, 31)) == 5
    assert _tax_service_years(date(2025, 1, 1), date(2025, 12, 31)) == 1 and _tax_service_years(date(2025, 1, 1), date(2026, 1, 2)) == 2

    # 월 급여(base_salary)는 비과세 포함 지급총액: 식대를 다시 더하지 않는다
    e = MasterEmployee(emp_id="T1", name="t", hire_date="2020-01-01", base_salary=3_000_000, non_tax_meal=200_000, custom_bonus=0)
    sev = calc_severance(e, date(2026, 12, 31), 0.0, annual_bonus=0)
    assert sev["monthlyWageKrw"] == 3_000_000 and sev["threeMonthWageKrw"] == 9_000_000

    # 2012년 이전 근속분은 임원 퇴직소득 한도에서 빠진다 (근속 비율로 안분)
    ex_emp = MasterEmployee(emp_id="X", name="x", hire_date="2008-01-01", base_salary=10_200_000, non_tax_meal=200_000, raw_type="CORP_CEO")
    ex = calc_executive_limits(ex_emp, date(2026, 1, 1), 300_000_000, False, annual_bonus=0)
    assert ex["annualTaxablePayKrw"] == 120_000_000
    assert ex["yearsBefore2012"] == 4.0 and ex["pre2012ExemptKrw"] == round(300_000_000 * 4 / 18)
    assert ex["incomeTaxLimitKrw"] == round(ex["pre2012ExemptKrw"] + 12_000_000 * 8 * 3 + 12_000_000 * 6 * 2)


def test_promotion_schedule():
    from app.services.hr_time_52h_service import _promotion_timing_warning, leave_promotion_schedule

    assert leave_promotion_schedule(2026, date(2026, 7, 5))["phase"] == "STAGE1_WINDOW"
    assert leave_promotion_schedule(2026, date(2026, 9, 1))["phase"] == "STAGE2_WINDOW"
    assert leave_promotion_schedule(2026, date(2026, 12, 18))["phase"] == "CLOSED"
    assert _promotion_timing_warning(1, 2026, date(2026, 7, 8)) == ""
    assert "7/10" not in _promotion_timing_warning(1, 2026, date(2026, 8, 1))
    assert "2026-07-10" in _promotion_timing_warning(1, 2026, date(2026, 8, 1))
    assert _promotion_timing_warning(2, 2026, date(2026, 10, 30)) == ""
    assert "2026-10-31" in _promotion_timing_warning(2, 2026, date(2026, 11, 2))


def test_weekly_cap_accrual_posting_and_copilot(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import ErpAttendanceLog, MasterEmployee, TxLedger, User
    from app.services.erp_ai_search_service import build_erp_ai_intelligence

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, *ADMIN)
            # ---- 주 40시간 초과분 연장 재분류: 2026-11-09(월)~11-14(토) 매일 8시간 ----
            for d in range(9, 15):
                r = client.post(
                    "/api/hr/punches/manual",
                    json={"empId": "EMP003", "workDate": f"2026-11-{d:02d}", "regularHours": 8, "overtimeHours": 0},
                )
                assert r.status_code == 200, r.text
            # 일요일 10시간 휴일근로
            client.post(
                "/api/hr/punches/manual",
                json={"empId": "EMP003", "workDate": "2026-11-15", "regularHours": 0, "holidayHours": 10},
            )
            wk = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-09", "workYm": "2026-11"}).json()
            row = next(e for e in wk["employees"] if e["empId"] == "EMP003")
            assert row["weekRegularHours"] == 40.0 and row["weekOvertimeHours"] == 8.0 and row["weekHolidayHours"] == 10.0
            assert row["weekTotalHours"] == 58.0 and row["riskLevel"] == "VIOLATION"
            db = get_session_factory()()
            att = db.query(ErpAttendanceLog).filter(ErpAttendanceLog.emp_id == "EMP003", ErpAttendanceLog.work_ym == "2026-11").one()
            base3 = int(db.query(MasterEmployee).filter(MasterEmployee.emp_id == "EMP003").one().base_salary)
            assert att.overtime_hours == 8.0 and att.holiday_hours == 10.0
            hourly = base3 / 209.0
            assert att.overtime_pay_krw == round(hourly * (8 * 1.5 + 10 * 1.5 + 2 * 0.5))
            db.close()

            # ---- 퇴직급여충당부채 보충법 원장 반영 ----
            sim = client.get("/api/hr/retirement-simulation", params={"refDate": "2026-11-30"}).json()
            js = sim["journalSuggestion"]
            assert js["method"] == "보충법" and js["bookedBalanceKrw"] == 0
            assert js["debit"]["amountKrw"] == sim["kpis"]["totalSeveranceLiabilityKrw"] and js["postedTxId"] == ""
            posted = client.post("/api/hr/retirement-accrual/post", json={"refDate": "2026-11-30"})
            assert posted.status_code == 200, posted.text
            pj = posted.json()
            assert pj["txId"] == "TXSEV-202611" and pj["amountKrw"] == js["debit"]["amountKrw"]
            assert client.post("/api/hr/retirement-accrual/post", json={"refDate": "2026-11-20"}).status_code == 400
            db = get_session_factory()()
            tx = db.query(TxLedger).filter(TxLedger.tx_id == "TXSEV-202611").one()
            assert tx.tx_date == "2026-11-30" and tx.source_doc_type == "SEVERANCE_ACCRUAL" and "퇴직급여충당" in tx.account_code
            db.close()
            again = client.get("/api/hr/retirement-simulation", params={"refDate": "2026-11-30"}).json()["journalSuggestion"]
            assert again["bookedBalanceKrw"] == pj["amountKrw"] and again["debit"]["amountKrw"] == 0
            assert again["postedTxId"] == "TXSEV-202611"
            # 다음 달은 추계액 - 기설정 잔액만 설정한다
            dec = client.get("/api/hr/retirement-simulation", params={"refDate": "2026-12-31"}).json()
            assert dec["journalSuggestion"]["debit"]["amountKrw"] == max(0, dec["kpis"]["totalSeveranceLiabilityKrw"] - pj["amountKrw"])
            ledger = client.get("/api/bootstrap").json()["ledgerRows"]
            sev_rows = [r for r in ledger if r.get("sourceDocType") == "SEVERANCE_ACCRUAL"]
            assert len(sev_rows) == 1 and sev_rows[0]["supply"] == pj["amountKrw"]

            # ---- 퇴직 발령 시 퇴직소득 원천징수 신고 항목 ----
            assert client.post(
                "/api/hr/appointments",
                json={"empId": "EMP006", "appType": "RESIGN", "effectiveDate": "2026-12-03", "reason": "계약 만료"},
            ).status_code == 200
            comp = client.get("/api/hr/compliance").json()
            wh = next(t for t in comp["insuranceTasks"] if t["empId"] == "EMP006" and t["taskCode"] == "WITHHOLD_RETIRE")
            assert wh["dueDate"] == "2027-01-10"  # 지급기한 12-17이 속한 달의 다음 달 10일

            # ---- 권한: hr_self 사용자는 원장 반영 불가 ----
            client.post(
                "/api/auth/users",
                json={"email": PARK, "name": "박선임", "role": "팀원", "accessLevel": "USER", "permissions": ["hr_self"], "password": PW},
            )
            _login(client, PARK, PW)
            assert client.post("/api/hr/retirement-accrual/post", json={}).status_code == 403
            mine = client.get("/api/hr/retirement-simulation", params={"refDate": "2026-12-31"}).json()
            me = mine["employees"][0]
            assert me["netSeveranceKrw"] == me["severanceKrw"] - me["retirementIncomeTaxKrw"] - me["localIncomeTaxKrw"]

            # ---- 절세AI: 연차는 실시간 HR 데이터, 퇴직금은 세후 실수령까지 ----
            db = get_session_factory()()
            park_u = db.query(User).filter(User.email == PARK).one()
            admin_u = db.query(User).filter(User.email == ADMIN[0]).one()
            a = build_erp_ai_intelligence(db, park_u, "내 연차 며칠 남았어?", {"hr"})
            assert a["hasHighSpecificityAnswer"] and "연차 · 휴가 현황 (본인" in a["deterministicAnswer"]
            assert "박선임" in a["deterministicAnswer"] and "hrExpenses" not in a["domainInsights"]
            b = build_erp_ai_intelligence(db, park_u, "내 퇴직금 실수령액은?", {"hr"})
            assert "예상 실수령" in b["deterministicAnswer"] and "퇴직소득세" in b["deterministicAnswer"]
            c = build_erp_ai_intelligence(db, admin_u, "연차촉진 대상이랑 휴가 결재 대기 알려줘", {"hr", "payroll"})
            assert "연차사용촉진 대상" in c["deterministicAnswer"] and "제61조" in c["deterministicAnswer"]
            d = build_erp_ai_intelligence(db, admin_u, "퇴직충당부채 원장 반영됐어?", {"hr", "ledger"})
            assert "보충법 설정액" in d["deterministicAnswer"] and "손금불산입" in d["deterministicAnswer"]
            db.close()
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
