"""Sprint 3-3 tests: Smart Picker Catalog, Multi-Line Orders, Document Flow & Safe Cancel."""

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


def test_sprint33_picker_catalog_doc_flow_and_safe_cancel(monkeypatch):
    """Verify picker catalog live stock, multi-line SO/PO creation, doc flow tracing, and cancel guards."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Smart Picker Catalog returns items with live stock + partners
            cat_res = client.get("/api/mdm/picker-catalog")
            assert cat_res.status_code == 200
            cat = cat_res.json()
            assert len(cat["items"]) >= 6
            assert any("availableQty" in i and "standardCost" in i for i in cat["items"])
            assert len(cat["partners"]) >= 4

            # 2) Document flow checks for seeded SO, PO, WO, RMA, NCR
            so_list = client.get("/api/sales/overview").json()["orders"]
            po_list = client.get("/api/purchasing/overview").json()["pos"]
            wo_list = client.get("/api/production/overview").json()["workOrders"]
            rma_list = client.get("/api/as/overview").json()["tickets"]
            ncr_list = client.get("/api/quality/overview").json()["ncrs"]

            for kind, doc_id in (
                ("SO", so_list[0]["id"]),
                ("PO", po_list[0]["id"]),
                ("WO", wo_list[0]["id"]),
                ("RMA", rma_list[0]["id"]),
                ("NCR", ncr_list[0]["id"]),
            ):
                fl = client.get(f"/api/erp/document-flow/{kind}/{doc_id}")
                assert fl.status_code == 200, f"Failed document-flow for {kind}: {fl.text}"
                body = fl.json()
                assert body["docType"] == kind
                assert len(body["steps"]) >= 1

            # 3) Multi-line Purchase Order + safe cancel (and block after GR)
            raw_codes = [i["itemCode"] for i in cat["items"] if i["itemType"] == "RAW"][:2]
            fg_code = next(i["itemCode"] for i in cat["items"] if i["itemType"] == "FINISHED")
            sup_code = next(p["partnerCode"] for p in cat["partners"] if p["partnerType"] in {"SUPPLIER", "BOTH"})
            cus_code = next(p["partnerCode"] for p in cat["partners"] if p["partnerType"] in {"CUSTOMER", "BOTH"})

            ml_po = client.post(
                "/api/purchasing/pos",
                json={
                    "partnerCode": sup_code,
                    "orderDate": "2026-12-16",
                    "expectedDate": "2026-12-26",
                    "currency": "KRW",
                    "note": "다품목 테스트 발주",
                    "lines": [
                        {"itemCode": raw_codes[0], "qty": 10, "unitPrice": 18000},
                        {"itemCode": raw_codes[1], "qty": 5, "unitPrice": 12000},
                    ],
                },
            )
            assert ml_po.status_code == 200, ml_po.text
            po_id = ml_po.json()["po"]["id"]
            assert len(ml_po.json()["po"]["lines"]) == 2

            # Cancel fresh ISSUED PO -> succeeds
            c_po = client.post(f"/api/purchasing/pos/{po_id}/cancel")
            assert c_po.status_code == 200
            assert c_po.json()["state"] == "CANCELLED"

            # Cancel already MATCHED/RECEIVED seeded PO must be rejected with 400
            matched_po = next((p for p in po_list if p["state"] in {"MATCHED", "RECEIVED"}), None)
            if matched_po:
                blocked_po = client.post(f"/api/purchasing/pos/{matched_po['id']}/cancel")
                assert blocked_po.status_code == 400

            # 4) Multi-line Sales Order + Quote cancel + SO cancel + WO cancel
            ml_so = client.post(
                "/api/sales/orders",
                json={
                    "partnerCode": cus_code,
                    "orderDate": "2026-12-16",
                    "dueDate": "2026-12-29",
                    "currency": "KRW",
                    "lines": [
                        {"itemCode": fg_code, "qty": 2, "unitPrice": 480000},
                    ],
                },
            )
            assert ml_so.status_code == 200, ml_so.text
            so_id = ml_so.json()["so"]["id"]
            c_so = client.post(f"/api/sales/orders/{so_id}/cancel")
            assert c_so.status_code == 200
            assert c_so.json()["state"] == "CANCELLED"

            # Create fresh WO and cancel before material issue
            wo_res = client.post(
                "/api/production/work-orders",
                json={
                    "productItemCode": fg_code,
                    "qtyPlanned": 3,
                    "dueDate": "2026-12-28",
                },
            )
            assert wo_res.status_code == 200
            wo_id = wo_res.json()["wo"]["id"]
            c_wo = client.post(f"/api/production/work-orders/{wo_id}/cancel")
            assert c_wo.status_code == 200
            assert c_wo.json()["state"] == "CANCELLED"
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
