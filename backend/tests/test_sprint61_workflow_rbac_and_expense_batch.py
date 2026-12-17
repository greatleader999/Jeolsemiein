"""Sprint 6-1 & Phase-1 Security E2E Tests: RBAC Workflow Monitor Scope & Account-Scoped 9-Card CSV Expense Platform."""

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


def test_workflow_rbac_scope_and_sprint61_account_expense_platform_e2e(monkeypatch):
    """Verify RBAC-scoped workflow graphical monitor, account-isolated 9-card CSV import/dedup, and 1:1 company cost consolidation."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            # 1. Seed a workflow check: admin sees ADMIN_ALL including ENG/AS/SAL cases
            admin_radar = client.get("/api/workflow/radar").json()
            assert admin_radar["visibilityScope"] == "ADMIN_ALL"
            all_bp_prefixes = {c["blueprintCode"].split("-")[0] for c in admin_radar["cases"]}
            assert "ENG" in all_bp_prefixes
            eng_case = next(c for c in admin_radar["cases"] if c["blueprintCode"].startswith("ENG-"))

            # Create sales-only workflow user A and another payroll user B
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "usera@test.local",
                        "name": "김대리",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "workflow_use", "sales_view", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "userb@test.local",
                        "name": "박과장",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # Seed a direct TxLedger row matching 1 row of Shinhan CSV for cross-dedup test
            assert (
                client.post(
                    "/api/ledger",
                    json={
                        "date": "2026-12-10",
                        "evidence": "법인카드",
                        "type": "비용",
                        "vendor": "GS칼텍스",
                        "desc": "기존 원장 중복 주유건",
                        "supply": 50000,
                        "vat": 5000,
                        "acct": "차량유지비",
                        "deduct": "N",
                    },
                ).status_code
                == 200
            )

            # Switch to User A (sales_view + workflow_use + payroll_view)
            client.post("/api/auth/logout")
            _login(client, "usera@test.local", "Password123!")

            # Verify Workflow Radar is strictly USER_SCOPED & hides unrelated ENG case (403 on direct get)
            ua_radar = client.get("/api/workflow/radar").json()
            assert ua_radar["visibilityScope"] == "USER_SCOPED"
            ua_bps = {c["blueprintCode"].split("-")[0] for c in ua_radar["cases"]}
            assert "ENG" not in ua_bps
            assert client.get(f"/api/workflow/cases/{eng_case['id']}").status_code == 403

            # Register User A personal card & import Shinhan CSV (1 dup + 2 new rows)
            card_res = client.post(
                "/api/expenses/cards",
                json={"cardIssuer": "신한", "cardKind": "PERSONAL_CARD", "cardLast4": "7788", "monthlyLimitKrw": 3000000},
            )
            assert card_res.status_code == 200

            csv_content = (
                "이용일자,가맹점명,이용금액,승인번호,카드번호,업종,승인상태\n"
                "2026-12-10,GS칼텍스,55000,APP001,1234-****-****-7788,주유소,정상\n"
                "2026-12-11,코레일,66000,APP002,1234-****-****-7788,철도,정상\n"
                "2026-12-12,스타벅스,11000,APP003,1234-****-****-7788,카페,정상\n"
            ).encode("utf-8-sig")
            imp = client.post(
                "/api/expenses/batches/import-file",
                files={"file": ("shinhan_card_dec.csv", csv_content, "text/csv")},
                data={"cardKind": "PERSONAL_CARD", "cardLast4": "7788"},
            )
            assert imp.status_code == 200
            batch = imp.json()["batch"]
            assert batch["cardIssuer"] == "신한"
            assert batch["parsedRows"] == 3
            assert batch["duplicateRows"] == 1
            assert batch["items"][0]["isDuplicate"] is True

            # Edit item inline (vendor note) & commit non-duplicate rows
            items = batch["items"]
            items[1]["description"] = "부산 출장 KTX"
            commit = client.post(
                f"/api/expenses/batches/{batch['id']}/commit",
                json={"items": items, "autoApprove": False},
            )
            assert commit.status_code == 200
            cdata = commit.json()
            assert cdata["createdCount"] == 2
            assert cdata["skippedDuplicates"] == 1
            first_claim_id = cdata["claims"][0]["id"]

            # User B isolation: cannot see User A's cards, batches, or claims, and gets 403 deleting User A's claim
            client.post("/api/auth/logout")
            _login(client, "userb@test.local", "Password123!")
            assert len(client.get("/api/expenses/cards").json()["cards"]) == 0
            assert len(client.get("/api/expenses/batches").json()["batches"]) == 0
            assert len(client.get("/api/payroll/expenses").json()["claims"]) == 0
            assert client.delete(f"/api/payroll/expenses/{first_claim_id}").status_code == 403

            # Admin views all company claims, approves User A's personal-card claim -> consolidates 1:1 into TxLedger, then marks reimbursed
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")
            all_claims = client.get("/api/payroll/expenses").json()
            assert all_claims["kpis"]["scopeMode"] == "ADMIN_ALL"
            assert any(c["id"] == first_claim_id for c in all_claims["claims"])

            before_ledger_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])
            apv = client.post(f"/api/payroll/expenses/{first_claim_id}/decide", json={"decision": "APPROVE"})
            assert apv.status_code == 200
            apv_d = apv.json()
            assert apv_d["claim"]["state"] == "APPROVED"
            assert apv_d["claim"]["isReimbursable"] is True
            assert apv_d["claim"]["reimbState"] == "UNPAID"
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == before_ledger_cnt + 1

            reimb = client.post(f"/api/payroll/expenses/{first_claim_id}/reimburse")
            assert reimb.status_code == 200
            assert reimb.json()["claim"]["reimbState"] == "PAID"
            # Reimbursing cash to employee must NOT create a second TxLedger cost entry
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == before_ledger_cnt + 1
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
