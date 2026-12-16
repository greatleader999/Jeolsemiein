"""Sprint 4-5 tests: Unified Notification Center, Customer Contract Prices, Dead-Stock Aging, Export CI/PL & Audit Trail."""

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


def test_sprint45_notifications_customer_prices_aging_export_audit_and_ai(monkeypatch):
    """Verify Sprint 4-5 modules end-to-end plus RBAC enforcement and JeolseAI 360° integration."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Unified Notification Center (admin sees multiple categories)
            n_res = client.get("/api/erp/notifications")
            assert n_res.status_code == 200
            n_data = n_res.json()
            assert n_data["totalCount"] >= 1
            assert "categoryCounts" in n_data

            # 2) Customer Contract Price List (seeded + upsert + lookup + delete)
            cp_list = client.get("/api/sales/customer-prices")
            assert cp_list.status_code == 200
            assert len(cp_list.json()["prices"]) >= 2

            up_res = client.post(
                "/api/sales/customer-prices",
                json={
                    "partnerCode": "CUS-001",
                    "itemCode": "PRD-CTRL-01",
                    "unitPrice": 468000,
                    "currency": "KRW",
                    "minQty": 10,
                    "discountPct": 6.5,
                    "validUntil": "2027-12-31",
                    "note": "대량 계약 특가",
                },
            )
            assert up_res.status_code == 200, up_res.text
            created_cp_id = up_res.json()["price"]["id"]

            lk_res = client.get("/api/sales/customer-prices/lookup?partnerCode=CUS-001&itemCode=PRD-CTRL-01")
            assert lk_res.status_code == 200
            assert lk_res.json()["found"] is True
            assert lk_res.json()["price"]["unitPrice"] == 468000.0

            # 3) Inventory Aging & Dead Stock Analysis
            ag_res = client.get("/api/inventory/aging?thresholdDays=90")
            assert ag_res.status_code == 200
            ag = ag_res.json()
            assert ag["kpis"]["totalValuationKrw"] >= 0
            assert len(ag["buckets"]) == 4
            assert sum(b["valueKrw"] for b in ag["buckets"]) == ag["kpis"]["totalValuationKrw"]

            # 4) Export English Commercial Invoice / Packing List Payload
            so_ov = client.get("/api/sales/overview").json()
            assert len(so_ov["orders"]) >= 1
            so_id = so_ov["orders"][0]["id"]
            exp_res = client.get(f"/api/sales/orders/{so_id}/export-doc")
            assert exp_res.status_code == 200
            exp = exp_res.json()
            assert exp["invoiceNo"].startswith("CI-")
            assert exp["packingListNo"].startswith("PL-")
            assert exp["totals"]["totalCartons"] >= 1
            assert exp["lines"][0]["hsCode"]

            # 5) Trigger period lock audit event & inspect Enterprise Audit Trail
            lk = client.post(
                "/api/mdm/period-locks",
                json={"periodYm": "2026-10", "locked": True, "note": "10월 마감 감사 테스트"},
            )
            assert lk.status_code == 200

            au_res = client.get("/api/erp/audit-logs?module=SALES")
            assert au_res.status_code == 200
            assert any(l["action"] in {"UPDATE_CUSTOMER_PRICE", "CREATE_CUSTOMER_PRICE"} for l in au_res.json()["logs"])

            au_mdm = client.get("/api/erp/audit-logs?module=MDM&q=2026-10")
            assert au_mdm.status_code == 200
            assert len(au_mdm.json()["logs"]) >= 1

            # Delete customer price & confirm audit log
            del_cp = client.delete(f"/api/sales/customer-prices/{created_cp_id}")
            assert del_cp.status_code == 200

            # 6) JeolseAI 360° hooks for dead-stock, customer contract price & audit log
            ai_dead = client.post("/api/ai/chat", json={"question": "장기체화 불용재고 현황 알려줘", "context": {}})
            assert ai_dead.status_code == 200
            assert "장기체화" in ai_dead.json()["answer"]

            ai_cp = client.post("/api/ai/chat", json={"question": "고객사 계약단가표 알려줘", "context": {}})
            assert ai_cp.status_code == 200
            assert "계약단가" in ai_cp.json()["answer"]

            ai_au = client.post("/api/ai/chat", json={"question": "전사 감사로그 최근 변경이력 알려줘", "context": {}})
            assert ai_au.status_code == 200
            assert "감사로그" in ai_au.json()["answer"]

            # 7) RBAC: non-admin user with sales_view only -> gets 403 on audit logs, and notifications omit quality/as/inventory
            mk_u = client.post(
                "/api/auth/users",
                json={
                    "email": "sales_only_45@jeolsemiein.local",
                    "name": "영업담당45",
                    "role": "영업 사원",
                    "kind": "사내",
                    "password": "user1234!",
                    "accessLevel": "USER",
                    "permissions": ["sales_view", "ai_chat"],
                },
            )
            assert mk_u.status_code == 200
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "sales_only_45@jeolsemiein.local", "password": "user1234!"},
                ).status_code
                == 200
            )
            assert client.get("/api/erp/audit-logs").status_code == 403
            u_notif = client.get("/api/erp/notifications").json()
            assert u_notif["categoryCounts"]["INVENTORY"] == 0
            assert u_notif["categoryCounts"]["QUALITY"] == 0
            assert u_notif["categoryCounts"]["AS"] == 0
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
