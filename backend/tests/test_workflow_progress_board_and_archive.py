"""E2E Tests: Participation-Scoped Work Progress Board, 1-Month Completion Window & Completed Workflow Archive."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


def test_workflow_participation_scope_1month_window_and_completed_archive_e2e(monkeypatch):
    """Verify strict participation RBAC, 30-day completion retention, search, and admin-only archive edit/delete."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import ErpWorkflowCase, ErpWorkflowCaseTask

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "wf_usera@test.local",
                        "name": "김참여",
                        "role": "영업담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "workflow_use", "sales_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "wf_userb@test.local",
                        "name": "이타인",
                        "role": "AS담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "workflow_use", "as_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # Admin creates a SAL case WITHOUT User A participating -> User A must NOT see it despite having sales_view!
            adm_sal = client.post(
                "/api/workflow/cases",
                json={"blueprintCode": "SAL-01", "title": "관리자 단독 영업예외건", "body": "비참여 영업건"},
            )
            assert adm_sal.status_code == 200
            adm_sal_id = adm_sal.json()["case"]["id"]

            # Switch to User A: creates 3 cases (1 active, 1 completed 10d ago, 1 completed 45d ago)
            client.post("/api/auth/logout")
            _login(client, "wf_usera@test.local", "Password123!")

            c_active = client.post(
                "/api/workflow/cases",
                json={"blueprintCode": "SAL-01", "title": "UserA 진행중 수주승인", "body": "진행건"},
            ).json()["case"]
            c_recent = client.post(
                "/api/workflow/cases",
                json={"blueprintCode": "SAL-01", "title": "UserA 최근10일 완료건", "body": "최근완료"},
            ).json()["case"]
            c_old = client.post(
                "/api/workflow/cases",
                json={"blueprintCode": "SAL-01", "title": "UserA 45일전 완료이관건", "body": "구형완료본문"},
            ).json()["case"]

            # Switch to User B: creates 1 completed 45d ago case
            client.post("/api/auth/logout")
            _login(client, "wf_userb@test.local", "Password123!")
            c_userb_old = client.post(
                "/api/workflow/cases",
                json={"blueprintCode": "AS-01", "title": "UserB 45일전 AS완료", "body": "타인AS기록"},
            ).json()["case"]

            # Mark c_recent (10d ago), c_old (45d ago), c_userb_old (45d ago) as SUCCEEDED with backdated completed_at
            now = datetime.now(timezone.utc)
            db = get_session_factory()()
            try:
                for cid, days_ago in [
                    (c_recent["id"], 10),
                    (c_old["id"], 45),
                    (c_userb_old["id"], 45),
                ]:
                    dt = now - timedelta(days=days_ago)
                    row = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == cid).first()
                    assert row is not None
                    row.state = "SUCCEEDED"
                    row.updated_at = dt
                    for t in db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.case_id == cid).all():
                        t.state = "APPROVED"
                        t.completed_at = dt
                db.commit()
            finally:
                db.close()

            # 1. User A radar/progress board check:
            # - Sees ONLY participated cases (c_active + c_recent within 30d)
            # - Excludes non-participated SAL case (adm_sal_id -> 403 on GET)
            # - Excludes >1 month archived c_old from active board (archivedCompletedCount >= 1)
            client.post("/api/auth/logout")
            _login(client, "wf_usera@test.local", "Password123!")

            ua_radar = client.get("/api/workflow/radar").json()
            assert ua_radar["visibilityScope"] == "USER_SCOPED"
            vis_ids = {c["id"] for c in ua_radar["cases"]}
            assert c_active["id"] in vis_ids
            assert c_recent["id"] in vis_ids
            assert c_old["id"] not in vis_ids
            assert adm_sal_id not in vis_ids
            assert c_userb_old["id"] not in vis_ids
            assert ua_radar["kpis"]["archivedCompletedCount"] == 1
            assert client.get(f"/api/workflow/cases/{adm_sal_id}").status_code == 403

            # 2. User A Completed Workflow Archive: search, filter OVER_1M, read-only (403 on PUT/DELETE)
            comp_all = client.get("/api/workflow/completed").json()
            assert comp_all["isAdmin"] is False
            assert comp_all["total"] == 2
            comp_over = client.get(
                "/api/workflow/completed",
                params={"archiveScope": "OVER_1M", "q": "45일전"},
            ).json()
            assert comp_over["total"] == 1
            assert comp_over["items"][0]["id"] == c_old["id"]

            assert (
                client.put(
                    f"/api/workflow/completed/{c_old['id']}",
                    json={"title": "무단수정"},
                ).status_code
                == 403
            )
            assert client.delete(f"/api/workflow/completed/{c_old['id']}").status_code == 403

            # 3. Admin views all completed workflows, edits c_userb_old, and deletes it
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            adm_comp = client.get("/api/workflow/completed", params={"archiveScope": "OVER_1M"}).json()
            assert adm_comp["isAdmin"] is True
            adm_ids = {x["id"] for x in adm_comp["items"]}
            assert c_old["id"] in adm_ids
            assert c_userb_old["id"] in adm_ids

            upd = client.put(
                f"/api/workflow/completed/{c_userb_old['id']}",
                json={
                    "title": "UserB AS완료 (관리자 검증수정)",
                    "priority": "HIGH",
                    "archiveNote": "무상보증 종료 확인완료",
                    "body": "수정된 보관 본문",
                },
            )
            assert upd.status_code == 200
            assert upd.json()["case"]["title"] == "UserB AS완료 (관리자 검증수정)"
            assert upd.json()["case"]["archiveNote"] == "무상보증 종료 확인완료"

            dele = client.delete(f"/api/workflow/completed/{c_userb_old['id']}")
            assert dele.status_code == 200
            after_search = client.get("/api/workflow/completed", params={"q": "관리자 검증수정"}).json()
            assert after_search["total"] == 0
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
