"""Sprint 5-4 E2E Tests: 10-Step Closing Cockpit, FX Revaluation & One-Click Document Dispatch."""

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


def test_sprint54_closing_cockpit_fx_revaluation_and_doc_dispatch_e2e(monkeypatch):
    """Verify 10-step Closing Cockpit, FX Revaluation idempotency & period-lock, and SME Doc Dispatch."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASS", raising=False)
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. 10-step Closing Cockpit evaluation
            cockpit = client.get("/api/finance/closing-cockpit?periodYm=2026-12")
            assert cockpit.status_code == 200
            c_data = cockpit.json()
            assert c_data["periodYm"] == "2026-12"
            assert c_data["totalSteps"] == 10
            assert len(c_data["steps"]) == 10
            assert 0 <= c_data["readinessPct"] <= 100
            assert c_data["isLocked"] is False

            # Invalid period format -> 400
            assert client.get("/api/finance/closing-cockpit?periodYm=bad").status_code == 400

            # 2. FX Revaluation detects seeded EUR SO-2026-002
            fx = client.get("/api/finance/fx-revaluation?periodYm=2026-12")
            assert fx.status_code == 200
            fx_data = fx.json()
            assert fx_data["openDocCount"] >= 1
            assert any(x["docNo"] == "SO-2026-002" and x["currency"] == "EUR" for x in fx_data["items"])
            assert fx_data["alreadyPostedTxId"] == ""

            # Post FX Revaluation with spot EUR=1550.0 (gain over book 1495.0)
            post_fx = client.post(
                "/api/finance/fx-revaluation/post",
                json={"periodYm": "2026-12", "closingRates": {"EUR": 1550.0}},
            )
            assert post_fx.status_code == 200
            pfx = post_fx.json()
            assert pfx["ok"] is True
            assert pfx["accountCode"] == "외화환산이익"
            assert pfx["netFxDiffKrw"] > 0
            assert pfx["txId"] == "TXFX-202612"

            # Duplicate posting blocked (400)
            dup_fx = client.post(
                "/api/finance/fx-revaluation/post",
                json={"periodYm": "2026-12", "closingRates": {"EUR": 1550.0}},
            )
            assert dup_fx.status_code == 400

            # Locked period (2026-11) returns 409 Conflict
            lock_res = client.post(
                "/api/mdm/period-locks",
                json={"periodYm": "2026-11", "locked": True, "note": "마감 잠금 테스트"},
            )
            assert lock_res.status_code == 200
            locked_fx = client.post(
                "/api/finance/fx-revaluation/post",
                json={"periodYm": "2026-11", "closingRates": {"EUR": 1550.0}},
            )
            assert locked_fx.status_code == 409

            # Cockpit now shows step 6 FX reval as DONE for 2026-12
            cockpit2 = client.get("/api/finance/closing-cockpit?periodYm=2026-12").json()
            fx_step = next(s for s in cockpit2["steps"] if s["key"] == "fx_reval")
            assert fx_step["status"] == "DONE"

            # 3. Document Dispatch Preview + Zero-Config Manual Dispatch + Log Listing
            prev = client.post("/api/erp/doc-dispatch/preview", json={"docType": "SO", "docNo": "SO-2026-002"})
            assert prev.status_code == 200
            p_data = prev.json()
            assert p_data["docNo"] == "SO-2026-002"
            assert p_data["recommendedChannel"] == "MANUAL_PDF_COPY"
            assert "SO-2026-002" in p_data["bodyPreview"]

            send_res = client.post(
                "/api/erp/doc-dispatch",
                json={
                    "docType": "SO",
                    "docNo": "SO-2026-002",
                    "recipientEmail": "k-robotics@example.com",
                    "channel": "AUTO",
                },
            )
            assert send_res.status_code == 200
            s_item = send_res.json()["item"]
            assert s_item["dispatchNo"].startswith("DSP-")
            assert s_item["channel"] == "MANUAL_PDF_COPY"
            assert s_item["status"] == "RECORDED_MANUAL"

            logs = client.get("/api/erp/doc-dispatch?docNo=SO-2026-002").json()
            assert logs["count"] >= 1
            assert logs["items"][0]["docNo"] == "SO-2026-002"

            # 4. RBAC guard: create restricted viewer user & verify 200 read vs 403 write
            reg = client.post(
                "/api/auth/users",
                json={
                    "email": "viewer54@test.local",
                    "name": "열람자",
                    "role": "열람담당",
                    "accessLevel": "USER",
                    "permissions": ["dashboard", "ledger_view", "sales_view"],
                    "password": "Password123!",
                },
            )
            assert reg.status_code == 200
            client.post("/api/auth/logout")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "viewer54@test.local", "password": "Password123!"},
                ).status_code
                == 200
            )
            assert client.get("/api/finance/closing-cockpit?periodYm=2026-12").status_code == 200
            assert client.post("/api/finance/fx-revaluation/post", json={"periodYm": "2026-10"}).status_code == 403
            assert (
                client.post("/api/erp/doc-dispatch", json={"docType": "SO", "docNo": "SO-2026-002"}).status_code
                == 403
            )
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
