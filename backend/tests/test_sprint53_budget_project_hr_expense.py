"""Sprint 5-3 E2E Tests: Budgeting BVA, Project Job Costing P&L, HR Attendance/Annual Leave & Expense Claims."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login_admin(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
    )
    assert res.status_code == 200


def test_sprint53_budget_bva_project_pnl_hr_leave_and_expense_claim_e2e(monkeypatch):
    """Verify Budgeting BVA, Project Job Costing, HR overtime/legal leave, and Expense Claim single-posting."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Budgeting & BVA
            bva = client.get("/api/erp/budgets?year=2026").json()
            assert len(bva["budgets"]) >= 5
            assert bva["kpis"]["totalBudgetKrw"] > 0

            new_b = client.post(
                "/api/erp/budgets",
                json={"budgetYear": 2026, "dept": "연구개발", "accountCode": "소모품비", "annualBudgetKrw": 100000, "warnThresholdPct": 80},
            )
            assert new_b.status_code == 200
            b_id = new_b.json()["budget"]["id"]

            # 2. Project P&L + Expense Claim approval -> auto-posts to TxLedger & triggers Project cost + Budget OVER alert
            prj_res = client.post(
                "/api/erp/projects",
                json={
                    "name": "차세대 제어기 국내 양산 1차",
                    "projectType": "CUSTOMER_ORDER",
                    "linkedSoNo": "SO-2026-002",
                    "budgetCostKrw": 15_000_000,
                },
            )
            assert prj_res.status_code == 200
            prj_code = prj_res.json()["project"]["projectCode"]
            assert prj_code.startswith("PRJ-")

            exp_sub = client.post(
                "/api/payroll/expenses",
                json={
                    "claimDate": "2026-12-16",
                    "empId": "EMP002",
                    "dept": "연구개발",
                    "projectCode": prj_code,
                    "vendor": "디바이스마트",
                    "description": "테스트 소모품 긴급 구매",
                    "accountCode": "소모품비",
                    "evidenceType": "법인카드",
                    "supplyAmt": 150000,
                    "vatAmt": 15000,
                },
            )
            assert exp_sub.status_code == 200
            assert exp_sub.json()["budgetCheck"]["isOver"] is True
            clm_id = exp_sub.json()["claim"]["id"]

            # Approve expense claim -> creates linked TxLedger row
            apv_exp = client.post(f"/api/payroll/expenses/{clm_id}/decide", json={"decision": "APPROVE"})
            assert apv_exp.status_code == 200
            assert apv_exp.json()["claim"]["state"] == "APPROVED"
            tx_id = apv_exp.json()["ledgerRow"]["id"]
            assert tx_id

            # Duplicate approval fails (400)
            dup_exp = client.post(f"/api/payroll/expenses/{clm_id}/decide", json={"decision": "APPROVE"})
            assert dup_exp.status_code == 400

            # Project P&L reflects direct expense WITHOUT double-counting linked_tx_id
            prjs = client.get("/api/erp/projects").json()["projects"]
            target_prj = next(p for p in prjs if p["projectCode"] == prj_code)
            assert target_prj["directExpKrw"] == 150000
            assert target_prj["revenueKrw"] == 26_910_000

            # Over-budget account appears in unified notifications
            notifs = client.get("/api/erp/notifications").json()["notifications"]
            assert any(n["categoryLabel"] == "예산 초과" and n["docCode"] == "소모품비" for n in notifs)

            assert client.delete(f"/api/erp/budgets/{b_id}").status_code == 200
            # 전표가 연결된 프로젝트는 지우지 않는다 (프로젝트 손익에서 원가가 사라지므로)
            assert client.delete(f"/api/erp/projects/{target_prj['id']}").status_code == 409

            # 3. HR Attendance overtime pay + Legal Annual Leave request/approval & balance guard
            att_res = client.post(
                "/api/payroll/attendance",
                json={"empId": "EMP002", "workYm": "2026-12", "workDays": 22, "overtimeHours": 10, "nightHours": 2, "holidayHours": 0},
            )
            assert att_res.status_code == 200
            assert att_res.json()["overtimePayKrw"] > 0

            hr_ov = client.get("/api/payroll/attendance?workYm=2026-12").json()
            emp2 = next(e for e in hr_ov["employees"] if e["empId"] == "EMP002")
            assert emp2["annualQuotaDays"] >= 11.0
            assert emp2["remainingLeaveDays"] <= emp2["annualQuotaDays"]

            lv_req = client.post(
                "/api/payroll/leaves",
                json={"empId": "EMP002", "leaveType": "HALF_AM", "startDate": "2026-12-28", "endDate": "2026-12-28", "reason": "오전 병원 예약"},
            )
            assert lv_req.status_code == 200
            assert lv_req.json()["leave"]["days"] == 0.5
            lv_id = lv_req.json()["leave"]["id"]

            lv_apv = client.post(f"/api/payroll/leaves/{lv_id}/decide", json={"decision": "APPROVE"})
            assert lv_apv.status_code == 200 and lv_apv.json()["state"] == "APPROVED"

            # 기간 내 근무일보다 많은 일수, 연도를 넘는 연차는 신청 단계에서 막힌다
            bad_days = client.post(
                "/api/payroll/leaves",
                json={"empId": "EMP002", "leaveType": "ANNUAL", "startDate": "2026-12-29", "endDate": "2027-01-30", "days": 40},
            )
            assert bad_days.status_code == 400
            bad_range = client.post(
                "/api/payroll/leaves",
                json={"empId": "EMP002", "leaveType": "ANNUAL", "startDate": "2026-12-10", "endDate": "2026-12-11", "days": 5},
            )
            assert bad_range.status_code == 400
            # 일수를 비우면 기간 내 근무일로 계산한다 (12월 근무일 22일, 성탄절 제외). 잔여 연차를 넘어 승인 단계에서 막힌다.
            too_much = client.post(
                "/api/payroll/leaves",
                json={"empId": "EMP002", "leaveType": "ANNUAL", "startDate": "2026-12-01", "endDate": "2026-12-31"},
            )
            assert too_much.status_code == 200 and too_much.json()["leave"]["days"] == 22
            bad_apv = client.post(f"/api/payroll/leaves/{too_much.json()['leave']['id']}/decide", json={"decision": "APPROVE"})
            assert bad_apv.status_code == 400

            # 4. Period Lock blocks Expense Claim approval (409 Conflict)
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-08", "locked": True}).status_code == 200
            locked_exp = client.post(
                "/api/payroll/expenses",
                json={"claimDate": "2026-08-10", "empId": "EMP002", "vendor": "A", "accountCode": "관리비", "supplyAmt": 10000},
            ).json()["claim"]["id"]
            assert client.post(f"/api/payroll/expenses/{locked_exp}/decide", json={"decision": "APPROVE"}).status_code == 409

            # 5. RBAC: read-only viewer cannot approve expense claims or save budgets
            client.post(
                "/api/auth/users",
                json={
                    "email": "v53_viewer@jeolsemiein.local",
                    "name": "열람사용자53",
                    "password": "Password123!",
                    "role": "직원",
                    "kind": "사내",
                    "accessLevel": "USER",
                    "permissions": ["dashboard", "payroll_view", "ledger_view"],
                },
            )
            client.post("/api/auth/logout")
            assert client.post("/api/auth/login", json={"email": "v53_viewer@jeolsemiein.local", "password": "Password123!"}).status_code == 200
            assert client.post("/api/erp/budgets", json={"budgetYear": 2026, "accountCode": "관리비", "annualBudgetKrw": 1000}).status_code == 403
            assert client.post(f"/api/payroll/expenses/{locked_exp}/decide", json={"decision": "APPROVE"}).status_code == 403
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
