"""Standalone Expense Menu Permission, Bulk Actions & Edit/Resubmit E2E Tests."""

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


def test_expense_standalone_permission_edit_resubmit_and_bulk_actions(monkeypatch):
    """Verify 'expense' standalone RBAC permission isolation and bulk actions (request/edit/approve/reject/delete)."""
    assert "expense" in ALL_ASSIGNABLE_PERM_KEYS
    assert "expense" in DEFAULT_USER_PERMISSIONS

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            # Create user granted ONLY "expense" permission (no payroll, no ledger, no dashboard)
            create_user_res = client.post(
                "/api/auth/users",
                json={
                    "email": "expuser@test.local",
                    "name": "최사원",
                    "role": "경리담당",
                    "accessLevel": "USER",
                    "permissions": ["expense"],
                    "password": "Password123!",
                },
            )
            assert create_user_res.status_code == 200

            client.post("/api/auth/logout")
            _login(client, "expuser@test.local", "Password123!")

            # Self-service expense access allowed, payroll attendance & employee endpoints forbidden (403)
            assert client.get("/api/payroll/expenses").status_code == 200
            assert client.get("/api/payroll/attendance").status_code == 403
            assert (
                client.post(
                    "/api/payroll/post-ledger",
                    json={"year": 2026, "month": 12, "bonusMode": "PROPORTIONAL", "bonusTotal": 0},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/expenses/cards",
                    json={"cardIssuer": "신한", "cardKind": "CORP_CARD", "cardLast4": "4321", "monthlyLimitKrw": 2000000},
                ).status_code
                == 200
            )

            c1 = client.post(
                "/api/payroll/expenses",
                json={
                    "claimDate": "2026-12-16",
                    "vendor": "코레일 KTX",
                    "supplyAmt": 50000,
                    "vatAmt": 5000,
                    "accountCode": "출장비(여비교통비)",
                    "expenseCategory": "CORP_CARD",
                    "description": "고객사 미팅 출장",
                },
            )
            assert c1.status_code == 200
            id1 = c1.json()["claim"]["id"]

            c2 = client.post(
                "/api/payroll/expenses",
                json={
                    "claimDate": "2026-12-16",
                    "vendor": "스타벅스",
                    "supplyAmt": 12000,
                    "vatAmt": 1200,
                    "accountCode": "직원복지(복리후생비)",
                    "expenseCategory": "PERSONAL_CARD",
                    "description": "회의 다과",
                },
            )
            assert c2.status_code == 200
            id2 = c2.json()["claim"]["id"]

            # Regular expense-only user cannot approve or reject in bulk
            assert (
                client.post(
                    "/api/payroll/expenses/bulk-action",
                    json={"claimIds": [id1], "action": "APPROVE"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/payroll/expenses/bulk-action",
                    json={"claimIds": [id1], "action": "REJECT"},
                ).status_code
                == 403
            )

            # Admin bulk rejects claim 1
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")
            rej = client.post(
                "/api/payroll/expenses/bulk-action",
                json={"claimIds": [id1], "action": "REJECT", "rejectReason": "출장 목적 상세 기재"},
            )
            assert rej.status_code == 200
            assert rej.json()["processedCount"] == 1

            # Owner edits rejected claim and calls bulk REQUEST_APPROVAL to re-submit
            client.post("/api/auth/logout")
            _login(client, "expuser@test.local", "Password123!")
            upd = client.put(
                f"/api/payroll/expenses/{id1}",
                json={"vendor": "코레일 KTX", "supplyAmt": 54000, "vatAmt": 5400, "description": "창원 협력사 검수 KTX"},
            )
            assert upd.status_code == 200
            assert upd.json()["claim"]["supplyAmt"] == 54000

            req = client.post(
                "/api/payroll/expenses/bulk-action",
                json={"claimIds": [id1], "action": "REQUEST_APPROVAL"},
            )
            assert req.status_code == 200
            assert req.json()["processedCount"] == 1

            # Owner creates 3rd claim to test bulk delete later (1 approved + 1 submitted)
            c3 = client.post(
                "/api/payroll/expenses",
                json={
                    "claimDate": "2026-12-16",
                    "vendor": "오피스디포",
                    "supplyAmt": 30000,
                    "vatAmt": 3000,
                    "accountCode": "소모품비",
                    "expenseCategory": "CORP_CARD",
                },
            )
            assert c3.status_code == 200
            id3 = c3.json()["claim"]["id"]

            # Admin bulk approves id1 and id2 -> 1:1 TxLedger rows posted
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")
            app_res = client.post(
                "/api/payroll/expenses/bulk-action",
                json={"claimIds": [id1, id2], "action": "APPROVE"},
            )
            assert app_res.status_code == 200
            app_body = app_res.json()
            assert app_body["processedCount"] == 2
            assert len(app_body["postedTxIds"]) == 2

            # Bulk delete on [id1 (APPROVED), id3 (SUBMITTED)] deletes only id3 and skips id1
            del_res = client.post(
                "/api/payroll/expenses/bulk-action",
                json={"claimIds": [id1, id3], "action": "DELETE"},
            )
            assert del_res.status_code == 200
            del_body = del_res.json()
            assert del_body["processedCount"] == 1
            assert del_body["skippedCount"] == 1
            assert del_body["processedIds"] == [id3]
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
