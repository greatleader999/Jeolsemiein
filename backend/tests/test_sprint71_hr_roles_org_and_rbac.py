"""Sprint 7-1 E2E Tests: Dynamic Company Job Roles Editor, Department Org Tree & 3-Tier HR RBAC."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.services.auth_service import ALL_ASSIGNABLE_PERM_KEYS, DEFAULT_USER_PERMISSIONS  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


def test_sprint71_dynamic_job_roles_departments_and_hr_rbac(monkeypatch):
    """Verify company-customizable roles (add/edit/delete+reassign), department hierarchy, and 3-tier HR RBAC."""
    for key in ("hr_self", "hr_team", "hr_admin"):
        assert key in ALL_ASSIGNABLE_PERM_KEYS
    assert "hr_self" in DEFAULT_USER_PERMISSIONS

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            # 1. Default seeded job roles & departments via /api/bootstrap and /api/auth/roles
            boot = client.get("/api/bootstrap").json()
            role_names = {r["name"] for r in boot["jobRoles"]}
            assert {"대표자", "팀장", "팀원", "경리담당", "인사담당"}.issubset(role_names)

            # 2. Admin creates a custom company role "공장장" (USER tier 3 + hr_team + prod_view)
            cr = client.post(
                "/api/auth/roles",
                json={
                    "name": "공장장",
                    "category": "리더·관리직",
                    "defaultAccessLevel": "USER",
                    "defaultPermissions": ["hr_team", "prod_view", "expense"],
                    "approvalTier": 3,
                    "description": "생산현장 총괄 관리자",
                },
            )
            assert cr.status_code == 200
            plant_role = cr.json()["role"]
            assert plant_role["name"] == "공장장"
            assert plant_role["approvalTier"] == 3

            # Assign custom role to a new user (inherits USER + defaultPermissions including hr_team)
            u_mgr = client.post(
                "/api/auth/users",
                json={
                    "email": "plantmgr@test.local",
                    "name": "박공장",
                    "role": "공장장",
                    "password": "Password123!",
                },
            )
            assert u_mgr.status_code == 200
            assert "hr_team" in u_mgr.json()["user"]["permissions"]

            # Rename custom role -> cascades User.role automatically
            upd = client.put(
                f"/api/auth/roles/{plant_role['id']}",
                json={"name": "제조공장장", "approvalTier": 3},
            )
            assert upd.status_code == 200
            users_list = client.get("/api/auth/users").json()["users"]
            mgr_row = next(u for u in users_list if u["email"] == "plantmgr@test.local")
            assert mgr_row["role"] == "제조공장장"

            # Deleting role in use without reassignToRoleId must fail (400)
            assert client.delete(f"/api/auth/roles/{plant_role['id']}").status_code == 400

            # Deleting system CEO role must fail (400)
            ceo_role = next(r for r in boot["jobRoles"] if r["name"] == "대표자")
            assert client.delete(f"/api/auth/roles/{ceo_role['id']}").status_code == 400

            # Safe delete with reassignToRoleId -> migrates user cleanly to "팀장"
            team_lead_role = next(r for r in boot["jobRoles"] if r["name"] == "팀장")
            del_ok = client.delete(
                f"/api/auth/roles/{plant_role['id']}?reassignToRoleId={team_lead_role['id']}"
            )
            assert del_ok.status_code == 200
            assert del_ok.json()["reassignedUsers"] == 1
            users_after = client.get("/api/auth/users").json()["users"]
            mgr_after = next(u for u in users_after if u["email"] == "plantmgr@test.local")
            assert mgr_after["role"] == "팀장"

            # 3. Department tree CRUD & cycle prevention
            depts_res = client.get("/api/hr/departments").json()
            assert len(depts_res["departments"]) >= 4
            hq = next(d for d in depts_res["departments"] if d["deptCode"] == "DEPT-HQ")

            d_new = client.post(
                "/api/hr/departments",
                json={
                    "deptCode": "DEPT-QA",
                    "name": "품질혁신팀",
                    "parentId": hq["id"],
                    "costCenterCode": "CC-QA",
                },
            )
            assert d_new.status_code == 200
            qa_id = d_new.json()["department"]["id"]

            # Self-parent cycle must fail (400)
            assert (
                client.put(f"/api/hr/departments/{qa_id}", json={"parentId": qa_id}).status_code == 400
            )
            # Parent with children cannot be deleted (400), leaf can be deleted (200)
            assert client.delete(f"/api/hr/departments/{hq['id']}").status_code == 400
            assert client.delete(f"/api/hr/departments/{qa_id}").status_code == 200

            # 4. 3-tier HR RBAC checks: hr_self user vs hr_admin user
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "member@test.local",
                        "name": "이팀원",
                        "role": "팀원",
                        "accessLevel": "USER",
                        "permissions": ["hr_self"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "hrlead@test.local",
                        "name": "김인사",
                        "role": "인사담당",
                        "accessLevel": "USER",
                        "permissions": ["hr_admin"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # Member (hr_self only) -> SELF_ONLY overview without baseSalary, forbidden from modifying roles/depts (403)
            client.post("/api/auth/logout")
            _login(client, "member@test.local", "Password123!")
            ov_self = client.get("/api/hr/overview")
            assert ov_self.status_code == 200
            assert ov_self.json()["scopeMode"] == "SELF_ONLY"
            for emp_item in ov_self.json()["employees"]:
                assert "baseSalary" not in emp_item
            assert client.post("/api/auth/roles", json={"name": "무단역할"}).status_code == 403
            assert client.post("/api/hr/departments", json={"name": "무단부서"}).status_code == 403

            # HR manager (hr_admin) -> ADMIN_ALL overview and allowed to manage company roles & depts
            client.post("/api/auth/logout")
            _login(client, "hrlead@test.local", "Password123!")
            ov_hr = client.get("/api/hr/overview")
            assert ov_hr.status_code == 200
            assert ov_hr.json()["scopeMode"] == "ADMIN_ALL"
            assert client.post("/api/auth/roles", json={"name": "책임연구원", "approvalTier": 1}).status_code == 200
            assert client.post("/api/hr/departments", json={"name": "고객지원팀"}).status_code == 200
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
