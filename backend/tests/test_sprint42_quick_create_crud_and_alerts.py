"""Sprint 4-2 tests: Inline Quick-Create Partner/Item, Full ERP Doc CRUD (Edit/Safe Delete/Duplicate), and Cross-ERP Data Alerts."""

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


def test_sprint42_quick_create_crud_duplicate_and_data_alerts(monkeypatch):
    """Verify inline quick-create (including non-admin sales user), SO/QUOTE/PO/WO/FA/PM edit/delete/duplicate, and jump-to-fix data alerts."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Create a non-admin user with sales_edit + sales_view only (no mdm_edit) and verify quick-create works
            mk = client.post(
                "/api/auth/users",
                json={
                    "email": "sales_rep@jeolsemiein.local",
                    "name": "영업대리",
                    "role": "영업 담당",
                    "kind": "사내",
                    "password": "user1234!",
                    "accessLevel": "USER",
                    "permissions": ["sales_view", "sales_edit"],
                },
            )
            assert mk.status_code == 200
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "sales_rep@jeolsemiein.local", "password": "user1234!"},
                ).status_code
                == 200
            )

            qp = client.post(
                "/api/erp/quick-partner",
                json={"name": "(주)신규고객테스트", "partnerType": "CUSTOMER", "currency": "KRW", "creditLimit": 80_000_000},
            )
            assert qp.status_code == 200
            new_p_code = qp.json()["partner"]["partnerCode"]
            assert new_p_code.startswith("CUS-")

            qi = client.post(
                "/api/erp/quick-item",
                json={"name": "스마트밸브 V2", "itemType": "FINISHED", "uom": "EA", "standardCost": 120_000},
            )
            assert qi.status_code == 200
            new_i_code = qi.json()["item"]["itemCode"]
            assert new_i_code.startswith("PRD-")

            # Create SO with missing dueDate & 0 unitPrice (after switching back to admin for full domain checks)
            _login_admin(client)

            # 2) SO create -> PATCH multi-line -> Duplicate -> Delete unshipped -> Block delete on shipped SO
            so_c = client.post(
                "/api/sales/orders",
                json={
                    "partnerCode": new_p_code,
                    "dueDate": "",
                    "currency": "KRW",
                    "lines": [{"itemCode": new_i_code, "qtyOrdered": 3, "unitPrice": 0}],
                },
            )
            assert so_c.status_code == 200
            so_id = so_c.json()["so"]["id"]

            # Data alerts must surface missing bizNo on new_p_code, 0 unitPrice & missing dueDate on so_id
            al1 = client.get("/api/erp/data-alerts")
            assert al1.status_code == 200
            alerts1 = al1.json()["alerts"]
            assert any(a["action"]["entityId"] == so_id and a["action"]["editKind"] == "SO" for a in alerts1)
            assert any(a["docCode"] == new_p_code and a["action"]["editKind"] == "PARTNER" for a in alerts1)

            # Fix SO via PATCH
            so_patch = client.patch(
                f"/api/sales/orders/{so_id}",
                json={
                    "dueDate": "2026-12-30",
                    "note": "단가 보완 완료",
                    "lines": [
                        {"itemCode": new_i_code, "qty": 5, "unitPrice": 220_000},
                        {"itemCode": "PKG-BOX-05", "qty": 5, "unitPrice": 5_000},
                    ],
                },
            )
            assert so_patch.status_code == 200
            assert so_patch.json()["order"]["totalSupply"] == 1_125_000.0

            # Duplicate SO -> delete both copy and unshipped SO cleanly
            so_dup = client.post(f"/api/sales/orders/{so_id}/duplicate")
            assert so_dup.status_code == 200
            dup_id = so_dup.json()["order"]["id"]
            assert dup_id != so_id
            assert client.delete(f"/api/sales/orders/{dup_id}").status_code == 200
            assert client.delete(f"/api/sales/orders/{so_id}").status_code == 200

            # Alerts for that deleted SO should be gone
            al2 = client.get("/api/erp/data-alerts").json()["alerts"]
            assert not any(a["action"]["entityId"] == so_id for a in al2)

            # Shipped SO cannot be deleted (safety guard)
            seeded_orders = client.get("/api/sales/overview").json()["orders"]
            shipped = next(s for s in seeded_orders if s["linkedTxId"] or s["state"] == "SHIPPED")
            assert client.delete(f"/api/sales/orders/{shipped['id']}").status_code == 400

            # 3) Quote PATCH & DELETE
            qt_c = client.post(
                "/api/sales/quotes",
                json={"partnerCode": new_p_code, "validUntil": "2026-12-31", "lines": [{"itemCode": new_i_code, "qty": 2, "unitPrice": 250_000}]},
            )
            assert qt_c.status_code == 200
            qt_id = qt_c.json()["quote"]["id"]
            qt_p = client.patch(
                f"/api/sales/quotes/{qt_id}",
                json={"validUntil": "2027-01-15", "lines": [{"itemCode": new_i_code, "qty": 4, "unitPrice": 260_000}]},
            )
            assert qt_p.status_code == 200
            assert client.delete(f"/api/sales/quotes/{qt_id}").status_code == 200

            # 4) PO PATCH, Duplicate, Delete
            po_c = client.post(
                "/api/purchasing/pos",
                json={"partnerCode": "SUP-001", "expectedDate": "2026-12-28", "lines": [{"itemCode": "RAW-MCU-03", "qtyOrdered": 10, "unitPrice": 18_500}]},
            )
            assert po_c.status_code == 200
            po_id = po_c.json()["po"]["id"]
            po_p = client.patch(
                f"/api/purchasing/pos/{po_id}",
                json={"expectedDate": "2026-12-29", "lines": [{"itemCode": "RAW-MCU-03", "qty": 20, "unitPrice": 18_000}]},
            )
            assert po_p.status_code == 200
            assert po_p.json()["po"]["totalSupply"] == 360_000.0
            po_dup = client.post(f"/api/purchasing/pos/{po_id}/duplicate")
            assert po_dup.status_code == 200
            assert client.delete(f"/api/purchasing/pos/{po_dup.json()['po']['id']}").status_code == 200
            assert client.delete(f"/api/purchasing/pos/{po_id}").status_code == 200

            # 5) WO, Fixed Asset, and AS PM PATCH & DELETE
            wo_c = client.post("/api/production/work-orders", json={"productItemCode": "PRD-CTRL-01", "qtyPlanned": 2, "dueDate": "2026-12-28"})
            assert wo_c.status_code == 200
            wo_id = wo_c.json()["wo"]["id"]
            assert client.patch(f"/api/production/work-orders/{wo_id}", json={"qtyPlanned": 4, "dueDate": "2026-12-29"}).status_code == 200
            assert client.delete(f"/api/production/work-orders/{wo_id}").status_code == 200

            fa_c = client.post("/api/finance/fixed-assets", json={"assetCode": "FA-DEL-01", "name": "임시자산", "acquisitionCostKrw": 5_000_000})
            assert fa_c.status_code == 200
            fa_id = fa_c.json()["asset"]["id"]
            fa_u = client.patch(f"/api/finance/fixed-assets/{fa_id}", json={"location": "수원 공장"})
            assert fa_u.status_code == 200
            assert fa_u.json()["asset"]["location"] == "수원 공장"
            assert client.delete(f"/api/finance/fixed-assets/{fa_id}").status_code == 200

            pm_c = client.post("/api/as/pm-schedules", json={"serialNo": "SN-1001", "title": "임시 PM", "cycleDays": 60, "nextDueDate": "2026-12-29"})
            assert pm_c.status_code == 200
            pm_id = pm_c.json()["schedule"]["id"]
            pm_u = client.patch(f"/api/as/pm-schedules/{pm_id}", json={"title": "수정된 PM"})
            assert pm_u.status_code == 200
            assert pm_u.json()["schedule"]["title"] == "수정된 PM"
            assert client.delete(f"/api/as/pm-schedules/{pm_id}").status_code == 200
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
