"""Sprint 7-4 E2E Tests: Severance Simulator, Executive Limits, Insurance/Youth Guards & Org-Based Workflow Approvers."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")
MEMBER = ("park.sr@jeolsemiein.local", "Password123!")  # EMP003 · 기술연구소
PW = "Password123!"


def _login(client: TestClient, email: str, password: str) -> None:
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def _create_user(client: TestClient, email: str, name: str, role: str, perms: list[str]) -> None:
    res = client.post(
        "/api/auth/users",
        json={"email": email, "name": name, "role": role, "accessLevel": "USER", "permissions": perms, "password": PW},
    )
    assert res.status_code == 200, res.text


def test_sprint74_severance_executive_limits_and_compliance(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import MasterEmployee
    from app.services.hr_retire_guard_service import annual_bonus_by_employee

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, *ADMIN)
            _create_user(client, MEMBER[0], "박선임", "팀원", ["hr_self"])
            db = get_session_factory()()
            bonuses = annual_bonus_by_employee(db)
            emp1 = db.query(MasterEmployee).filter(MasterEmployee.emp_id == "EMP001").one()
            non_tax1 = int(emp1.non_tax_meal or 0) + int(emp1.non_tax_car or 0) + int(emp1.non_tax_childcare or 0) + int(emp1.non_tax_research or 0)
            base1 = int(emp1.base_salary)
            db.close()
            # 기본 보너스 지급 조건(12월 PROPORTIONAL 4,000만)을 기본급 비율로 나눈 금액이 연간 상여다
            assert sum(bonuses.values()) in range(40_000_000 - 10, 40_000_000 + 10)

            sim = client.get("/api/hr/retirement-simulation", params={"refDate": "2026-12-31"}).json()
            assert sim["scopeMode"] == "ADMIN_ALL"
            rows = {r["empId"]: r for r in sim["employees"]}

            # EMP002: 2022-03-01 입사, 월 지급총액 620만(비과세 식대 포함, 다시 더하지 않음), 잔여 연차는 근태 화면 값 그대로
            e2 = rows["EMP002"]
            ov = client.get("/api/hr/weekly-hours", params={"workYm": "2026-12"}).json()
            remain = next(e for e in ov["employees"] if e["empId"] == "EMP002")["remainingLeaveDays"]
            ordinary = round(6_200_000 / 209 * 8)
            leave_allow = round(remain * ordinary)
            wage_3m = 6_200_000 * 3 + round(bonuses["EMP002"] * 3 / 12) + round(leave_allow * 3 / 12)
            assert e2["monthlyWageKrw"] == 6_200_000 and e2["annualBonusKrw"] == bonuses["EMP002"]
            avg_daily = round(wage_3m / 92)  # 2026-10-01 ~ 2026-12-31
            days = (date(2026, 12, 31) - date(2022, 3, 1)).days
            assert e2["eligible"] and e2["serviceDays"] == days
            assert e2["avgDailyWageKrw"] == avg_daily
            # 달력일수로 나눈 평균임금이 통상임금(8시간분)보다 낮아 통상임금을 적용한다
            assert e2["dailyWageBasis"] == ("AVERAGE" if avg_daily >= ordinary else "ORDINARY")
            assert e2["severanceKrw"] == round(max(avg_daily, ordinary) * 30 * days / 365)
            # 퇴직소득세: 근속 2022-03-01 ~ 2026-12-31 → 5년(1년 미만 끝수 1년)
            assert e2["serviceYearsForTax"] == 5
            assert e2["netSeveranceKrw"] == e2["severanceKrw"] - e2["retirementIncomeTaxKrw"] - e2["localIncomeTaxKrw"]
            assert e2["retirementIncomeTaxKrw"] > 0

            # 1년 미만 EMP006 은 퇴직금 대상이 아니다
            assert rows["EMP006"]["eligible"] is False and rows["EMP006"]["severanceKrw"] == 0
            assert sim["kpis"]["totalSeveranceLiabilityKrw"] == sum(r["severanceKrw"] for r in sim["employees"])
            assert sim["journalSuggestion"]["credit"]["account"] == "퇴직급여충당부채"

            # 대표(EMP001, 2021-01-01 입사): 총급여(비과세 제외 월급 × 12 + 연간 상여) 기준, 2020년 이후 6년
            e1 = rows["EMP001"]
            assert e1["isExecutive"]
            ex = e1["executive"]
            taxable1 = (base1 - non_tax1) * 12 + bonuses["EMP001"]
            income_limit = round(taxable1 * 0.1 * 6 * 2)
            corp_limit = round(taxable1 * 0.1 * 6)
            assert ex["annualTaxablePayKrw"] == taxable1
            assert ex["yearsSince2020"] == 6.0 and ex["yearsBefore2020"] == 0.0 and ex["pre2012ExemptKrw"] == 0
            assert ex["incomeTaxLimitKrw"] == income_limit
            assert ex["corpTaxLimitKrw"] == corp_limit
            assert ex["flags"] == []  # 법정 퇴직금 수준이면 한도 이내

            sim3 = client.get(
                "/api/hr/retirement-simulation", params={"refDate": "2026-12-31", "execMultiplier": 3}
            ).json()
            ex3 = next(r for r in sim3["employees"] if r["empId"] == "EMP001")["executive"]
            assert ex3["plannedPayKrw"] == round(e1["severanceKrw"] * 3)
            assert ex3["overCorpLimitKrw"] == max(0, ex3["plannedPayKrw"] - corp_limit)
            assert ex3["overIncomeLimitKrw"] == max(0, ex3["plannedPayKrw"] - income_limit)
            assert len(ex3["flags"]) == 2 and sim3["kpis"]["executiveAlertCount"] == 1
            sim3a = client.get(
                "/api/hr/retirement-simulation", params={"refDate": "2026-12-31", "execMultiplier": 3, "articlesRule": True}
            ).json()
            ex3a = next(r for r in sim3a["employees"] if r["empId"] == "EMP001")["executive"]
            assert ex3a["corpTaxLimitKrw"] is None and len(ex3a["flags"]) == 1

            # 퇴직 발령 → 건강보험 상실(14일), 국민연금 등 상실(다음 달 15일), 퇴직금 지급(14일) 체크리스트
            eff = date.today() - timedelta(days=20)
            assert client.post(
                "/api/hr/appointments",
                json={"empId": "EMP006", "appType": "RESIGN", "effectiveDate": eff.isoformat(), "reason": "계약 만료"},
            ).status_code == 200
            comp = client.get("/api/hr/compliance").json()
            tasks = {t["taskCode"]: t for t in comp["insuranceTasks"] if t["empId"] == "EMP006"}
            assert set(tasks) == {"LOSS_HEALTH", "LOSS_OTHERS", "SEVERANCE_PAY", "WITHHOLD_RETIRE"}
            assert tasks["LOSS_HEALTH"]["dueDate"] == (eff + timedelta(days=14)).isoformat()
            assert tasks["LOSS_HEALTH"]["status"] == "OVERDUE"
            nm = date(eff.year + (eff.month // 12), eff.month % 12 + 1, 15)
            assert tasks["LOSS_OTHERS"]["dueDate"] == nm.isoformat()
            assert comp["kpis"]["overdueTaskCount"] >= 2
            # 다시 조회해도 체크리스트가 중복 생성되지 않는다
            again = client.get("/api/hr/compliance").json()
            assert len([t for t in again["insuranceTasks"] if t["empId"] == "EMP006"]) == 4

            notifs = client.get("/api/erp/notifications").json()
            assert any(n["categoryLabel"] == "4대보험·퇴직 신고" for n in notifs["notifications"])

            done = client.post(f"/api/hr/insurance-tasks/{tasks['LOSS_HEALTH']['id']}/done", json={"done": True})
            assert done.status_code == 200 and done.json()["task"]["status"] == "DONE"
            youth_ids = {y["empId"] for y in comp["youthReductions"]}
            assert {"EMP003", "EMP004", "EMP005"} <= youth_ids

            # ESS 사용자: 본인 퇴직금만, 가드 화면은 403
            _login(client, *MEMBER)
            mine = client.get("/api/hr/retirement-simulation", params={"refDate": "2026-12-31"}).json()
            assert mine["scopeMode"] == "SELF_ONLY" and [r["empId"] for r in mine["employees"]] == ["EMP003"]
            assert mine["journalSuggestion"] is None
            assert client.get("/api/hr/compliance").status_code == 403
            assert client.post(f"/api/hr/insurance-tasks/{tasks['LOSS_OTHERS']['id']}/done", json={}).status_code == 403
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()


def test_sprint74_org_based_dynamic_workflow_approvers(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, *ADMIN)
            depts = client.get("/api/hr/departments").json()["departments"]
            rnd = next(d for d in depts if d["deptCode"] == "DEPT-RND")
            hq = next(d for d in depts if d["deptCode"] == "DEPT-HQ")
            for emp_id in ("EMP002", "EMP003", "EMP005"):
                assert client.put(f"/api/hr/employees/{emp_id}/profile", json={"deptId": rnd["id"]}).status_code == 200
            # 기술연구소를 경영지원본부 아래로 두고, 팀장은 EMP002, 본부장은 대표(EMP001)
            assert client.put(f"/api/hr/departments/{rnd['id']}", json={"parentId": hq["id"], "managerEmpId": "EMP002"}).status_code == 200
            assert client.put(f"/api/hr/departments/{hq['id']}", json={"managerEmpId": "EMP001"}).status_code == 200

            _create_user(client, "park.sr@jeolsemiein.local", "박선임", "팀원", ["hr_self", "workflow_use"])
            _create_user(client, "lee.tl@jeolsemiein.local", "이팀장", "팀장", ["hr_team", "workflow_use"])
            _create_user(client, "jung.jr@jeolsemiein.local", "정주임", "팀장", ["hr_team", "workflow_use"])
            _create_user(client, "choi.mg@jeolsemiein.local", "최매니저", "인사담당", ["hr_admin", "workflow_use"])

            bad = client.post(
                "/api/workflow/blueprints",
                json={"code": "HR-BAD", "name": "잘못된 규칙", "nodes": [{"key": "a", "title": "A", "assignee_rule": "BOSS"}]},
            )
            assert bad.status_code == 400
            no_role = client.post(
                "/api/workflow/blueprints",
                json={"code": "HR-BAD2", "name": "역할명 누락", "nodes": [{"key": "a", "title": "A", "assignee_rule": "ROLE_NAME"}]},
            )
            assert no_role.status_code == 400

            bp = client.post(
                "/api/workflow/blueprints",
                json={
                    "code": "HR-ORG",
                    "name": "조직도 결재선",
                    "publishNow": True,
                    "nodes": [
                        {"key": "lead", "title": "팀장 1차", "type": "APPROVE", "assignee_rule": "REQUESTER_TEAM_LEAD"},
                        {"key": "head", "title": "본부장", "type": "APPROVE", "after": ["lead"], "assignee_rule": "DEPT_HEAD"},
                        {"key": "hr", "title": "HR 확인", "type": "REVIEW", "after": ["head"], "assignee_rule": "HR_ADMIN"},
                        {"key": "ceo", "title": "대표 승인", "type": "APPROVE", "after": ["hr"], "assignee_rule": "ROLE_NAME", "assignee_role": "대표자"},
                    ],
                },
            )
            assert bp.status_code == 200, bp.text
            assert bp.json()["blueprint"]["definition"]["nodes"][0]["assignee_rule"] == "REQUESTER_TEAM_LEAD"

            _login(client, "park.sr@jeolsemiein.local", PW)
            case = client.post("/api/workflow/cases", json={"blueprintCode": "HR-ORG", "title": "시험장비 구매"}).json()["case"]
            names = {n["key"]: n["assigneeName"] for n in case["nodes"]}
            assert names == {"lead": "이팀장", "head": "김대표", "hr": "최매니저", "ceo": "김대표"}

            # 팀장 변경(EMP005) 후 새 기안은 블루프린트 수정 없이 새 팀장에게 간다
            _login(client, *ADMIN)
            assert client.put(f"/api/hr/departments/{rnd['id']}", json={"managerEmpId": "EMP005"}).status_code == 200
            _login(client, "park.sr@jeolsemiein.local", PW)
            case2 = client.post("/api/workflow/cases", json={"blueprintCode": "HR-ORG", "title": "시험장비 구매 2"}).json()["case"]
            assert next(n for n in case2["nodes"] if n["key"] == "lead")["assigneeName"] == "정주임"

            # 팀장이 직접 기안하면 본인을 건너뛰고 상위 본부장에게 간다
            _login(client, "jung.jr@jeolsemiein.local", PW)
            case3 = client.post("/api/workflow/cases", json={"blueprintCode": "HR-ORG", "title": "팀장 기안"}).json()["case"]
            assert next(n for n in case3["nodes"] if n["key"] == "lead")["assigneeName"] == "김대표"
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()


def test_sprint74_youth_reduction_and_service_years():
    from app.models import MasterEmployee
    from app.services.hr_retire_guard_service import _years_between, youth_reduction_status

    emp = MasterEmployee(emp_id="T1", name="청년", hire_date="2023-05-15", is_youth="Y")
    st = youth_reduction_status(emp, date(2028, 4, 10))
    assert st["expiryDate"] == "2028-05-31" and st["status"] == "D60" and st["daysLeft"] == 51
    assert youth_reduction_status(emp, date(2028, 6, 1))["status"] == "EXPIRED"
    assert youth_reduction_status(MasterEmployee(emp_id="T2", name="일반", hire_date="2023-05-15", is_youth="N"), date(2028, 1, 1)) is None

    assert _years_between(date(2021, 1, 1), date(2026, 12, 31)) == 6.0
    assert _years_between(date(2020, 1, 1), date(2020, 1, 20)) == round(1 / 12, 4)  # 1개월 미만은 1개월
    assert _years_between(date(2020, 3, 1), date(2021, 3, 1)) == 1.0
