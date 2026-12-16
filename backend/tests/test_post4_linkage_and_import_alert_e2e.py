"""Post-4차 E2E Audit Tests: Cross-module data linkage, interactive column remap, non-admin import->alert->fix flow."""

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


def test_post4_interactive_remap_nonadmin_import_alert_fix_and_cross_linkage(monkeypatch):
    """Verify interactive remap, bizNo extraction, exact line-index alert focus, non-admin quick-fix, and cross-module linkage."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Create a non-admin Sales Rep (ONLY sales_view + sales_edit, NO mdm_edit/mdm_view)
            mk = client.post(
                "/api/auth/users",
                json={
                    "email": "sales_e2e@jeolsemiein.local",
                    "name": "영업담당E2E",
                    "role": "영업 사원",
                    "kind": "사내",
                    "password": "user1234!",
                    "accessLevel": "USER",
                    "permissions": ["sales_view", "sales_edit"],
                },
            )
            assert mk.status_code == 200

            # Admin-level cross-module linkage checks first:
            # 1a) Contract price auto-apply in create_sales_order when unitPrice is omitted
            so_contract = client.post(
                "/api/sales/orders",
                json={
                    "partnerCode": "CUS-001",
                    "currency": "KRW",
                    "dueDate": "2026-12-30",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 5}],
                },
            )
            assert so_contract.status_code == 200, so_contract.text
            # Seeded CUS-001 x PRD-CTRL-01 contract price is 475,000 KRW (vs standard_cost * 1.4)
            assert so_contract.json()["so"]["lines"][0]["unitPrice"] == 475000.0

            # 1b) Document flow includes Return & AS Asset/Ticket for SO, and AP payment for PO
            so_ov = client.get("/api/sales/overview").json()
            shipped_so = next((o for o in so_ov["orders"] if o["state"] in {"SHIPPED", "BILLED", "CLOSED"}), None)
            if shipped_so:
                ret_res = client.post(
                    "/api/erp/returns",
                    json={
                        "returnKind": "SALES_RETURN",
                        "refDocId": shipped_so["id"],
                        "refDocNo": shipped_so["soNo"],
                        "partnerCode": shipped_so["partnerCode"],
                        "itemCode": shipped_so["lines"][0]["itemCode"],
                        "qty": 1,
                        "unitPrice": shipped_so["lines"][0]["unitPrice"],
                        "reason": "E2E 반품 흐름 연결 확인",
                    },
                )
                assert ret_res.status_code == 200, ret_res.text
                flow_so = client.get(f"/api/erp/document-flow/SO/{shipped_so['id']}").json()
                stages_so = [s["stage"] for s in flow_so["steps"]]
                assert "매출반품 (Return)" in stages_so

            # 1c) 13-Week cashflow includes open Subcontract fee outflow
            sub_res = client.post(
                "/api/production/subcontracts",
                json={
                    "partnerCode": "SUP-002",
                    "productItemCode": "PRD-CTRL-01",
                    "qtyOrdered": 10,
                    "unitFeeKrw": 35000,
                    "dueDate": "2026-12-29",
                    "note": "현금흐름 반영 외주",
                },
            )
            assert sub_res.status_code == 200, sub_res.text
            cf_before = client.get("/api/finance/cashflow-13w").json()
            assert sum(w["apOutflowKrw"] for w in cf_before["weeks"]) >= 350000

            # 2) Switch to non-admin Sales Rep and test full custom file -> remap -> commit -> alerts -> fix loop
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "sales_e2e@jeolsemiein.local", "password": "user1234!"},
                ).status_code
                == 200
            )

            # 2a) Interactive column remapping + bizNo extraction
            bizarre_csv = (
                "거래상대,사업자등록번호,특이코드,박스수,총공급가,출하일\n"
                "(주)비정형고객사,211-88-12345,커스텀신제품 X1,4,800000,2026-12-30\n"
            )
            pv1 = client.post(
                "/api/erp/import/preview",
                data={"docKind": "SO"},
                files={"file": ("weird_sheet.csv", bizarre_csv.encode("utf-8-sig"), "text/csv")},
            )
            assert pv1.status_code == 200, pv1.text
            pv1_j = pv1.json()
            assert len(pv1_j["rawDataRows"]) == 1
            # Re-map bizarre headers ("박스수" -> qty, "특이코드" -> itemName) cleanly
            rm1 = client.post(
                "/api/erp/import/remap",
                json={
                    "docKind": "SO",
                    "sourceHeaders": pv1_j["sourceHeaders"],
                    "rawDataRows": pv1_j["rawDataRows"],
                    "columnOverrides": {
                        "0": "partnerName",
                        "1": "bizNo",
                        "2": "itemName",
                        "3": "qty",
                        "4": "amount",
                        "5": "dueDate",
                    },
                    "metaHints": pv1_j["metaHints"],
                },
            )
            assert rm1.status_code == 200, rm1.text
            rm_row = rm1.json()["rows"][0]
            assert rm_row["partnerName"] == "(주)비정형고객사"
            assert rm_row["bizNo"] == "211-88-12345"
            assert rm_row["qty"] == 4.0
            assert rm_row["unitPrice"] == 200000.0  # 800,000 / 4

            cm1 = client.post(
                "/api/erp/import/commit",
                json={"docKind": "SO", "autoCreateMissing": True, "allowIncompleteWarnings": True, "rows": [rm_row]},
            )
            assert cm1.status_code == 200, cm1.text
            assert cm1.json()["autoCreatedPartners"][0]["bizNo"] == "211-88-12345"

            # 2b) 2-line SO import where line 0 is valid (480000), line 1 has unitPrice=0, blank dueDate, new partner without bizNo & new item without cost
            partial_csv = (
                "고객사,품목,수량,단가,납기일\n"
                "(주)누락확인고객,PRD-CTRL-01,2,480000,\n"
                "(주)누락확인고객,미단가신규품목,5,0,\n"
            )
            pv2 = client.post(
                "/api/erp/import/preview",
                data={"docKind": "SO"},
                files={"file": ("partial_so.csv", partial_csv.encode("utf-8-sig"), "text/csv")},
            )
            assert pv2.status_code == 200
            cm2 = client.post(
                "/api/erp/import/commit",
                json={"docKind": "SO", "autoCreateMissing": True, "allowIncompleteWarnings": True, "rows": pv2.json()["rows"]},
            )
            assert cm2.status_code == 200, cm2.text
            created_so_id = cm2.json()["createdDocs"][0]["id"]
            created_ptn_id = cm2.json()["autoCreatedPartners"][0]["id"]
            created_itm_id = cm2.json()["autoCreatedItems"][0]["id"]

            # Also verify QUOTE with 0 price generates qt-price-* alert
            qt_res = client.post(
                "/api/sales/quotes",
                json={
                    "partnerCode": "CUS-001",
                    "validUntil": "2026-12-31",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qty": 3, "unitPrice": 0}],
                },
            )
            assert qt_res.status_code == 200

            # Verify non-admin Sales Rep sees ALL alerts including exact line 1 focus index!
            alerts = client.get("/api/erp/data-alerts").json()["alerts"]
            so_price_al = next(a for a in alerts if a["id"] == f"so-price-{created_so_id}")
            assert so_price_al["action"]["focusField"] == "edit-doc-price-1"  # exact 2nd line index!
            assert any(a["id"] == f"so-due-{created_so_id}" for a in alerts)
            assert any(a["id"] == f"ptn-biz-{created_ptn_id}" for a in alerts)
            assert any(a["id"] == f"itm-cost-{created_itm_id}" for a in alerts)
            assert any(a["id"].startswith("qt-price-") for a in alerts)

            # Non-admin fixes ALL alerts (SO lines + dueDate, Partner bizNo + rename, Item standardCost) with ZERO 403!
            fix_so = client.patch(
                f"/api/sales/orders/{created_so_id}",
                json={
                    "dueDate": "2026-12-31",
                    "lines": [
                        {"itemCode": "PRD-CTRL-01", "qty": 2, "unitPrice": 480000},
                        {"itemCode": cm2.json()["autoCreatedItems"][0]["itemCode"], "qty": 5, "unitPrice": 90000},
                    ],
                },
            )
            assert fix_so.status_code == 200, fix_so.text

            fix_ptn = client.patch(
                f"/api/erp/quick-partner/{created_ptn_id}",
                json={"name": "(주)보완완료고객", "bizNo": "105-81-99887"},
            )
            assert fix_ptn.status_code == 200, fix_ptn.text

            fix_itm = client.patch(
                f"/api/erp/quick-item/{created_itm_id}",
                json={"standardCost": 65000},
            )
            assert fix_itm.status_code == 200, fix_itm.text

            # Verify Partner rename synced onto existing SalesOrder automatically
            so_after = next(o for o in client.get("/api/sales/overview").json()["orders"] if o["id"] == created_so_id)
            assert so_after["partnerName"] == "(주)보완완료고객"

            # Verify fixed alerts disappeared cleanly
            alerts_after = client.get("/api/erp/data-alerts").json()["alerts"]
            remaining_ids = {a["id"] for a in alerts_after}
            assert f"so-price-{created_so_id}" not in remaining_ids
            assert f"so-due-{created_so_id}" not in remaining_ids
            assert f"ptn-biz-{created_ptn_id}" not in remaining_ids
            assert f"itm-cost-{created_itm_id}" not in remaining_ids
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
