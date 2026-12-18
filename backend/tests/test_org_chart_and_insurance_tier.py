"""그래픽 조직도 배치(부서 이동·리더·보고라인·역할 동기화)와 4대보험 규모별 요율 테스트."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.services.payroll_service import (  # noqa: E402
    apply_company_insurance_settings,
    calculate_monthly_payroll_settlement,
    resolve_ei_tier,
)

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")


def test_org_assign_moves_leader_and_reporting_lines(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            client.post("/api/auth/logout")
            assert client.post("/api/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]}).status_code == 200

            ov = client.get("/api/hr/overview").json()
            roles = {r["roleCode"]: r for r in ov["roles"]}
            assert all("employeeCount" in r for r in ov["roles"])
            staff = [e for e in ov["employees"] if e.get("status") != "RESIGNED"]
            assert len(staff) >= 2
            a, b = staff[-1], staff[-2]

            top = client.post("/api/hr/departments", json={"name": "테스트본부"})
            assert top.status_code in (200, 201), top.text
            team = client.post("/api/hr/departments", json={"name": "테스트팀"})
            assert team.status_code in (200, 201), team.text
            depts = {d["name"]: d for d in client.get("/api/hr/overview").json()["departments"]}
            top_id, team_id = depts["테스트본부"]["id"], depts["테스트팀"]["id"]

            # 팀을 본부 아래로 끌어다 놓기
            assert client.put(f"/api/hr/departments/{team_id}", json={"parentId": top_id}).status_code == 200
            # 자기 하위로 옮기면 순환이라 거부
            assert client.put(f"/api/hr/departments/{top_id}", json={"parentId": team_id}).status_code == 400

            # A는 본부 리더(본부장 역할), B는 팀원
            r1 = client.post("/api/hr/org/assign", json={"empId": a["empId"], "deptId": top_id, "makeLeader": True, "roleId": roles["ROLE_DIV_HEAD"]["id"]})
            assert r1.status_code == 200, r1.text
            r2 = client.post("/api/hr/org/assign", json={"empId": b["empId"], "deptId": team_id})
            assert r2.status_code == 200, r2.text

            ov2 = client.get("/api/hr/overview").json()
            emps = {e["empId"]: e for e in ov2["employees"]}
            d2 = {d["id"]: d for d in ov2["departments"]}
            assert d2[top_id]["managerEmpId"] == a["empId"]
            assert emps[a["empId"]]["deptId"] == top_id and emps[a["empId"]]["roleId"] == roles["ROLE_DIV_HEAD"]["id"]
            # 팀장이 없는 팀원은 상위 본부 리더에게 보고한다
            assert emps[b["empId"]]["deptId"] == team_id and emps[b["empId"]]["managerEmpId"] == a["empId"]
            role_counts = {r["roleCode"]: r["employeeCount"] for r in ov2["roles"]}
            assert role_counts["ROLE_DIV_HEAD"] >= 1

            # 미배정으로 빼면 부서가 비고, 리더였다면 리더도 해제된다
            assert client.post("/api/hr/org/assign", json={"empId": a["empId"], "deptId": ""}).status_code == 200
            ov3 = client.get("/api/hr/overview").json()
            d3 = {d["id"]: d for d in ov3["departments"]}
            assert d3[top_id]["managerEmpId"] in ("", None)
            assert {e["empId"]: e for e in ov3["employees"]}[a["empId"]]["deptId"] in ("", None)

            # 없는 부서는 400
            assert client.post("/api/hr/org/assign", json={"empId": b["empId"], "deptId": "nope"}).status_code == 400

            # 회사 설정에 고용보험 규모·산재요율 저장
            assert client.put("/api/company", json={"insSizeTier": "TO999", "iaciRatePct": 0.86}).status_code == 200
            comp = client.get("/api/bootstrap").json()["companyProfile"]
            assert comp["insSizeTier"] == "TO999" and abs(comp["iaciRatePct"] - 0.86) < 1e-9
    finally:
        get_settings.cache_clear()


def test_employment_insurance_size_tiers_and_exec_exclusion():
    assert resolve_ei_tier("AUTO", 10) == "UNDER150"
    assert resolve_ei_tier("AUTO", 300) == "PRIORITY150"
    assert resolve_ei_tier("OVER1000", 5) == "OVER1000"

    rates = apply_company_insurance_settings({"ei_emp": 0.009, "ei_er": 0.0115, "iaci_er": 0.0147}, {"ins_size_tier": "TO999", "iaci_rate_pct": "0.86"}, 400)
    assert abs(rates["ei_er"] - 0.0155) < 1e-9  # 실업급여 0.9% + 고용안정 0.65%
    assert abs(rates["iaci_er"] - 0.0086) < 1e-9

    emps = [
        {"name": "임원", "rawType": "EXECUTIVE", "base": 5_000_000, "status": "ACTIVE"},
        {"name": "직원", "rawType": "REGULAR", "base": 3_000_000, "status": "ACTIVE"},
    ]
    cfg = {"ins_size_tier": "UNDER150", "iaci_rate_pct": "1.47"}
    res = calculate_monthly_payroll_settlement(emps, "EQUAL", 0, company=cfg)
    ins = res["insuranceRates"]
    assert abs(ins["ei_er"] - 0.0115) < 1e-9 and abs(ins["iaci_er"] - 0.0147) < 1e-9
    # 임원을 일반 직원으로 바꾸면 그 사람 몫의 고용·산재 사업주 부담만큼 늘어난다
    as_staff = [dict(emps[0], rawType="REGULAR"), emps[1]]
    res2 = calculate_monthly_payroll_settlement(as_staff, "EQUAL", 0, company=cfg)
    assert res2["employerIns"] - res["employerIns"] == 57_500 + 73_500
