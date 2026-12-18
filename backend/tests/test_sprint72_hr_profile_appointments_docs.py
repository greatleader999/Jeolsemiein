"""Sprint 7-2 E2E Tests: Core HR Profile Card, Account Sync, Appointments & Electronic Certificates/Contracts."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


def test_sprint72_hr_profile_appointments_and_electronic_documents(monkeypatch):
    """Verify profile 1:1 account mapping, ESS/Admin RBAC, appointment->payroll sync, and e-signed contracts."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            roles = client.get("/api/auth/roles").json()["roles"]
            depts = client.get("/api/hr/departments").json()["departments"]
            team_lead_role = next(r for r in roles if r["name"] == "팀장")
            member_role = next(r for r in roles if r["name"] == "팀원")
            rnd_dept = next(d for d in depts if d["deptCode"] == "DEPT-RND")

            # Create user mapped to EMP002 ("lee.tl@jeolsemiein.local") with hr_self only
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "lee.tl@jeolsemiein.local",
                        "name": "이팀장",
                        "role": "팀원",
                        "accessLevel": "USER",
                        "permissions": ["hr_self"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # Admin assigns EMP002 to DEPT-RND & member_role first
            prof_put = client.put(
                "/api/hr/employees/EMP002/profile",
                json={
                    "deptId": rnd_dept["id"],
                    "roleId": member_role["id"],
                    "jobGrade": "과장",
                    "workScheduleType": "FLEX_CORE",
                    "syncUserRole": True,
                },
            )
            assert prof_put.status_code == 200
            assert prof_put.json()["profile"]["deptName"] == rnd_dept["name"]

            # Appointment: PROMOTION + SALARY raises salary -> updates MasterEmployee & syncs User.role to "팀장"
            appt_prom = client.post(
                "/api/hr/appointments",
                json={
                    "empId": "EMP002",
                    "appType": "PROMOTION",
                    "effectiveDate": "2026-12-17",
                    "toDeptId": rnd_dept["id"],
                    "toRoleId": team_lead_role["id"],
                    "toJobGrade": "팀장",
                    "newSalaryKrw": 7200000,
                    "reason": "연구소 팀장 보임 및 연봉 인상",
                    "syncUserRole": True,
                },
            )
            assert appt_prom.status_code == 200
            assert appt_prom.json()["profile"]["baseSalary"] == 7200000

            # Verify Payroll bootstrap & Users table reflect the promotion automatically
            boot = client.get("/api/bootstrap").json()
            emp2 = next(e for e in boot["employees"] if e["id"] == "EMP002")
            assert emp2["base"] == 7200000
            assert emp2["jobGrade"] == "팀장"
            u_emp2 = next(u for u in client.get("/api/auth/users").json()["users"] if u["email"] == "lee.tl@jeolsemiein.local")
            assert u_emp2["role"] == "팀장"

            # RESIGN appointment on EMP006 updates resignDate & status for Payroll proration
            appt_res = client.post(
                "/api/hr/appointments",
                json={
                    "empId": "EMP006",
                    "appType": "RESIGN",
                    "effectiveDate": "2026-12-20",
                    "reason": "계약 기간 만료",
                },
            )
            assert appt_res.status_code == 200
            assert appt_res.json()["profile"]["resignDate"] == "2026-12-20"
            # 퇴직일(12/20) 전까지는 재직자로 남아 12월 급여·52시간·연차 집계에 포함된다
            from datetime import date as _d

            expect = "RESIGNED" if "2026-12-20" < _d.today().isoformat() else "ACTIVE"
            assert appt_res.json()["profile"]["status"] == expect
            # 최근 발령이 아니면 삭제할 수 없고, 최근 발령을 지우면 퇴직 정보가 되돌려진다
            resign_id = appt_res.json()["appointment"]["id"]
            del_res = client.delete(f"/api/hr/appointments/{resign_id}")
            assert del_res.status_code == 200 and del_res.json()["employeeReverted"] is True
            boot_after = client.get("/api/bootstrap").json()
            e6 = next(e for e in boot_after["employees"] if e["id"] == "EMP006")
            assert e6["status"] == "ACTIVE" and not e6.get("resignDate")
            # 과거 날짜 퇴직은 바로 RESIGNED, 퇴직월 급여는 여전히 계산 대상
            past = client.post(
                "/api/hr/appointments",
                json={"empId": "EMP006", "appType": "RESIGN", "effectiveDate": "2026-12-01", "reason": "계약 기간 만료"},
            )
            assert past.status_code == 200 and past.json()["profile"]["status"] == "RESIGNED"
            from app.services.payroll_service import is_employee_active_in_month

            p6 = past.json()["profile"]
            assert is_employee_active_in_month({"status": "RESIGNED", "hireDate": p6.get("hireDate") or "2026-01-01", "resignDate": "2026-12-01"}, 2026, 12)
            assert not is_employee_active_in_month({"status": "RESIGNED", "hireDate": "2026-01-01", "resignDate": "2026-12-01"}, 2027, 1)

            # Admin issues LABOR_CONTRACT (PENDING_SIGN) for EMP002
            ctr = client.post(
                "/api/hr/documents",
                json={"empId": "EMP002", "docType": "LABOR_CONTRACT", "purpose": "2027 승진 근로계약"},
            )
            assert ctr.status_code == 200
            ctr_id = ctr.json()["document"]["id"]
            assert ctr.json()["document"]["state"] == "PENDING_SIGN"
            assert ctr.json()["document"]["body"]["baseSalaryKrw"] == 7200000

            # Switch to EMP002 (hr_self user): edit own phone/bank, self-issue cert, sign contract, blocked from EMP003 & issuing contract
            client.post("/api/auth/logout")
            _login(client, "lee.tl@jeolsemiein.local", "Password123!")

            assert (
                client.put(
                    "/api/hr/employees/EMP002/profile",
                    json={"phone": "010-5555-7777", "bankName": "신한", "bankAccountMasked": "110-***-889900"},
                ).status_code
                == 200
            )
            assert client.get("/api/hr/employees/EMP003/profile").status_code == 403
            assert client.put("/api/hr/employees/EMP003/profile", json={"phone": "010-1111-2222"}).status_code == 403

            # Self-service cert allowed; issuing LABOR_CONTRACT or another employee cert forbidden (403)
            self_cert = client.post("/api/hr/documents", json={"docType": "EMPLOYMENT_CERT", "purpose": "은행 제출"})
            assert self_cert.status_code == 200
            assert self_cert.json()["document"]["state"] == "ISSUED"
            assert client.post("/api/hr/documents", json={"empId": "EMP003", "docType": "EMPLOYMENT_CERT"}).status_code == 403
            assert client.post("/api/hr/documents", json={"docType": "LABOR_CONTRACT"}).status_code == 403

            # Sign own labor contract -> SHA-256 hash stored, state == SIGNED
            signed = client.post(f"/api/hr/documents/{ctr_id}/sign")
            assert signed.status_code == 200
            signed_doc = signed.json()["document"]
            assert signed_doc["state"] == "SIGNED"
            assert len(signed_doc["signatureHash"]) == 64

            # Admin cannot delete a SIGNED contract (400)
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")
            assert client.delete(f"/api/hr/documents/{ctr_id}").status_code == 400
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
