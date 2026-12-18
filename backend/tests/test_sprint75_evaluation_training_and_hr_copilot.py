"""Sprint 7-5 E2E Tests: Lightweight Evaluation with Bonus Recommendation, Statutory Training, Certificates & HR Copilot."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")
PW = "Password123!"
PARK = "park.sr@jeolsemiein.local"  # EMP003 박선임
LEE = "lee.tl@jeolsemiein.local"  # EMP002 이팀장
KST = timezone(timedelta(hours=9))


def _login(client: TestClient, email: str, password: str) -> None:
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def _create_user(client: TestClient, email: str, name: str, role: str, perms: list[str]) -> None:
    res = client.post(
        "/api/auth/users",
        json={"email": email, "name": name, "role": role, "accessLevel": "USER", "permissions": perms, "password": PW},
    )
    assert res.status_code == 200, res.text


def test_sprint75_evaluation_bonus_training_and_copilot(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import MasterEmployee, User
    from app.services.erp_ai_search_service import build_erp_ai_intelligence

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, *ADMIN)
            depts = client.get("/api/hr/departments").json()["departments"]
            rnd = next(d for d in depts if d["deptCode"] == "DEPT-RND")
            for emp_id in ("EMP002", "EMP003"):
                assert client.put(f"/api/hr/employees/{emp_id}/profile", json={"deptId": rnd["id"]}).status_code == 200
            assert client.put(f"/api/hr/departments/{rnd['id']}", json={"managerEmpId": "EMP002"}).status_code == 200
            _create_user(client, PARK, "박선임", "팀원", ["hr_self"])
            _create_user(client, LEE, "이팀장", "팀장", ["hr_self", "hr_team"])

            # ---- 성과평가: 목표 → 자기평가 → 팀장평가 → 승인 ----
            _login(client, PARK, PW)
            goals = [{"title": "시험장비 국산화", "weight": 60}, {"title": "특허 출원 2건", "weight": 40}]
            bad = client.post("/api/hr/evaluations", json={"period": "2026-H2", "goals": [{"title": "A", "weight": 50}]})
            assert bad.status_code == 400
            assert client.post("/api/hr/evaluations", json={"period": "2026-Q4", "goals": goals}).status_code == 400
            assert client.post("/api/hr/evaluations", json={"period": "2026-H2", "empId": "EMP004", "goals": goals}).status_code == 403
            ev = client.post("/api/hr/evaluations", json={"period": "2026-H2", "goals": goals}).json()["evaluation"]
            assert ev["empId"] == "EMP003" and ev["state"] == "GOALS" and ev["evalNo"].startswith("EVL-")
            assert client.post(f"/api/hr/evaluations/{ev['id']}/self", json={"grade": "X"}).status_code == 400
            ev = client.post(f"/api/hr/evaluations/{ev['id']}/self", json={"grade": "A", "comment": "목표 초과"}).json()["evaluation"]
            assert ev["state"] == "SELF_DONE" and ev["selfGrade"] == "A"
            assert client.post(f"/api/hr/evaluations/{ev['id']}/lead", json={"grade": "S"}).status_code == 403
            mine = client.get("/api/hr/evaluations", params={"period": "2026-H2"}).json()
            assert mine["scopeMode"] == "SELF_ONLY" and [e["empId"] for e in mine["evaluations"]] == ["EMP003"]

            _login(client, LEE, PW)
            team = client.get("/api/hr/evaluations", params={"period": "2026-H2"}).json()
            assert team["scopeMode"] == "TEAM_SCOPE" and team["kpis"]["awaitingLeadCount"] == 1
            assert "EMP002" in {x["empId"] for x in team["notStarted"]}
            assert client.post(f"/api/hr/evaluations/{ev['id']}/self", json={"grade": "S"}).status_code == 403
            ev = client.post(f"/api/hr/evaluations/{ev['id']}/lead", json={"grade": "S", "comment": "탁월"}).json()["evaluation"]
            assert ev["state"] == "LEAD_DONE" and ev["leadBy"] == "이팀장"
            assert client.post(f"/api/hr/evaluations/{ev['id']}/approve", json={}).status_code == 403
            own = client.post("/api/hr/evaluations", json={"period": "2026-H2", "goals": goals}).json()["evaluation"]
            assert client.post(f"/api/hr/evaluations/{own['id']}/lead", json={"grade": "S"}).status_code == 403
            # 팀 범위 밖(EMP004) 평가는 볼 수도 매길 수도 없다
            _login(client, *ADMIN)
            other = client.post("/api/hr/evaluations", json={"period": "2026-H2", "empId": "EMP004", "goals": goals}).json()["evaluation"]
            _login(client, LEE, PW)
            assert client.post(f"/api/hr/evaluations/{other['id']}/lead", json={"grade": "A"}).status_code == 403

            _login(client, *ADMIN)
            assert client.post(f"/api/hr/evaluations/{own['id']}/approve", json={}).status_code == 400  # 팀장 평가 전
            assert client.post(f"/api/hr/evaluations/{own['id']}/lead", json={"grade": "B"}).status_code == 200
            assert client.post(f"/api/hr/evaluations/{own['id']}/approve", json={}).json()["evaluation"]["finalGrade"] == "B"
            appr = client.post(f"/api/hr/evaluations/{ev['id']}/approve", json={}).json()["evaluation"]
            assert appr["state"] == "APPROVED" and appr["finalGrade"] == "S"
            # 승인 후에는 목표·팀장평가를 바꿀 수 없다
            assert client.post(f"/api/hr/evaluations/{ev['id']}/lead", json={"grade": "C"}).status_code == 400
            dist = client.get("/api/hr/evaluations", params={"period": "2026-H2"}).json()["gradeDistribution"]
            assert dist["S"] == 1 and dist["B"] == 1

            # ---- 보너스 추천: S 1.5 · B 1.0 × 기본급 비율, 1,000원 절사 ----
            db = get_session_factory()()
            base = {e.emp_id: int(e.base_salary) for e in db.query(MasterEmployee).filter(MasterEmployee.emp_id.in_(["EMP002", "EMP003"]))}
            db.close()
            pool = 10_000_000
            s3, s2 = 1.5 * base["EMP003"], 1.0 * base["EMP002"]
            rec = client.get("/api/hr/evaluations/bonus-recommendation", params={"period": "2026-H2", "poolKrw": pool}).json()
            got = {r["empId"]: r["recommendedKrw"] for r in rec["rows"]}
            assert got == {
                "EMP003": int(pool * s3 / (s2 + s3) // 1000 * 1000),
                "EMP002": int(pool * s2 / (s2 + s3) // 1000 * 1000),
            }
            assert rec["allocatedKrw"] + rec["unallocatedKrw"] == pool and 0 <= rec["unallocatedKrw"] < 2000
            assert "EMP004" in {x["empId"] for x in rec["excludedEmployees"]}  # 팀장 평가만 있고 승인 전
            applied = client.post("/api/hr/evaluations/bonus-recommendation/apply", json={"period": "2026-H2", "poolKrw": pool}).json()
            assert applied["appliedCount"] == 2
            db = get_session_factory()()
            assert int(db.query(MasterEmployee).filter(MasterEmployee.emp_id == "EMP003").one().custom_bonus) == got["EMP003"]
            db.close()

            # ---- 법정교육 · 자격증 ----
            today = datetime.now(KST).date()
            _login(client, PARK, PW)
            assert client.post("/api/hr/trainings", json={"kind": "STATUTORY", "courseCode": "ETHICS", "completedDate": "2026-03-02"}).status_code == 400
            assert client.post("/api/hr/trainings", json={"empId": "EMP004", "kind": "STATUTORY", "courseCode": "PRIVACY", "completedDate": "2026-03-02"}).status_code == 403
            t1 = client.post(
                "/api/hr/trainings", json={"kind": "STATUTORY", "courseCode": "PRIVACY", "completedDate": f"{today.year}-03-02"}
            ).json()["training"]
            assert t1["title"] == "개인정보보호교육" and t1["empId"] == "EMP003"
            assert client.post("/api/hr/trainings", json={"kind": "CERT", "title": "ISO 내부심사원"}).status_code == 400

            _login(client, *ADMIN)
            soon = client.post(
                "/api/hr/trainings",
                json={"empId": "EMP005", "kind": "CERT", "title": "전기기능사", "completedDate": "2020-01-10", "expiryDate": (today + timedelta(days=10)).isoformat()},
            ).json()["training"]
            assert soon["status"] == "DUE_SOON" and soon["daysLeft"] == 10
            client.post(
                "/api/hr/trainings",
                json={"empId": "EMP003", "kind": "CERT", "title": "ISO 9001 내부심사원", "expiryDate": (today - timedelta(days=1)).isoformat()},
            )
            tr = client.get("/api/hr/trainings").json()
            assert tr["scopeMode"] == "ADMIN_ALL" and len(tr["courses"]) == 5
            n = tr["kpis"]["employeeCount"]
            assert tr["kpis"]["statutoryMissingCount"] == n * 5 - 1
            row3 = next(m for m in tr["statutoryMatrix"] if m["empId"] == "EMP003")
            assert row3["courses"]["PRIVACY"]["done"] and row3["doneCount"] == 1
            assert tr["kpis"]["certDueSoonCount"] == 1 and tr["kpis"]["certExpiredCount"] == 1

            labels = {x["categoryLabel"] for x in client.get("/api/erp/notifications").json()["notifications"]}
            assert "자격증 만료" in labels
            assert ("법정의무교육" in labels) == (today.month >= 10)

            # 본인 범위: 박선임은 본인 자격증만 보고, 남의 기록은 지울 수 없다
            _login(client, PARK, PW)
            own_tr = client.get("/api/hr/trainings").json()
            assert own_tr["scopeMode"] == "SELF_ONLY" and {c["empId"] for c in own_tr["certificates"]} == {"EMP003"}
            assert client.delete(f"/api/hr/trainings/{soon['id']}").status_code == 403
            assert client.delete(f"/api/hr/trainings/{t1['id']}").status_code == 200
            assert client.get("/api/hr/evaluations/bonus-recommendation", params={"period": "2026-H2"}).status_code == 403

            # ---- 절세AI HR 코파일럿: 권한 범위 그대로 답한다 ----
            db = get_session_factory()()
            admin_u = db.query(User).filter(User.email == ADMIN[0]).one()
            park_u = db.query(User).filter(User.email == PARK).one()
            all_domains = {"hr", "payroll", "ledger"}
            a = build_erp_ai_intelligence(db, admin_u, "이번 주 52시간 초과 위험 직원 누구야?", all_domains)
            assert a["hasHighSpecificityAnswer"] and "주 52시간 현황 (전사" in a["deterministicAnswer"]
            assert a["domainInsights"]["hrCopilot"]["weekly52h"]["scopeMode"] == "ADMIN_ALL"
            assert any(x.get("tab") == "hr" or (x.get("action") or {}).get("tab") == "hr" for x in a["actions"])
            r = build_erp_ai_intelligence(db, admin_u, "퇴직금 충당부채랑 4대보험 상실신고 확인해줘", all_domains)
            assert "퇴직급여충당부채 추계" in r["deterministicAnswer"] and "4대보험 신고" in r["deterministicAnswer"]
            t = build_erp_ai_intelligence(db, admin_u, "법정교육 이수율이랑 자격증 만료 알려줘", all_domains)
            assert "자격증: 30일 이내 만료 **1건**" in t["deterministicAnswer"]
            p = build_erp_ai_intelligence(db, park_u, "내 퇴직금 얼마야?", {"hr"})
            assert "내 예상 퇴직금" in p["deterministicAnswer"] and "충당부채" not in p["deterministicAnswer"]
            assert p["domainInsights"]["hrCopilot"]["retirement"]["scopeMode"] == "SELF_ONLY"
            none = build_erp_ai_intelligence(db, park_u, "주 52시간 현황", {"payroll"})
            assert "hrCopilot" not in none["domainInsights"]
            db.close()
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
