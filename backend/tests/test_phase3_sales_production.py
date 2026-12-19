"""Phase 3 tests: Sales (SD) Quotes/Orders/Credit/AR & Production (PP) MRP/WorkOrders/MES."""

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


def test_phase3_sales_quote_credit_ship_bill_dedup_and_ar(monkeypatch):
    """Verify low-margin Quote SAL-01 workflow, Credit Hold guard, Shipment, Single-Posting Billing dedup, and AR payment."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            ov = client.get("/api/sales/overview").json()
            assert ov["kpis"]["openQuoteCount"] >= 1
            assert len(ov["orders"]) >= 2

            # 1. Low-margin Quote (< 15%) auto-spawns SAL-01 workflow case
            low_qt = client.post(
                "/api/sales/quotes",
                json={
                    "partnerCode": "CUS-001",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qty": 10, "unitPrice": 78_000}],
                },
            )
            assert low_qt.status_code == 200
            assert low_qt.json()["quote"]["workflowCaseId"]

            # Convert seeded QT-2026-001 (19.2M + VAT 1.92M = 21.12M) + SO-2026-001 (10.56M) < credit 100M
            qt1 = next(q for q in ov["quotes"] if q["quoteNo"] == "QT-2026-001")
            conv = client.post("/api/sales/orders", json={"quoteId": qt1["id"]})
            assert conv.status_code == 200
            assert conv.json()["so"]["state"] == "CONFIRMED"

            # 2. Huge order on CUS-001 exceeding 100M credit_limit -> HOLD_CREDIT + SAL-01 workflow
            hold_so_res = client.post(
                "/api/sales/orders",
                json={
                    "partnerCode": "CUS-001",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 200, "unitPrice": 500_000}],
                },
            )
            assert hold_so_res.status_code == 200
            hold_so = hold_so_res.json()["so"]
            assert hold_so["state"] == "HOLD_CREDIT"
            assert hold_so["workflowCaseId"]

            # Shipment blocked while HOLD_CREDIT
            blocked_ship = client.post(
                f"/api/sales/orders/{hold_so['id']}/ship",
                json={"shipDate": "2026-12-15"},
            )
            assert blocked_ship.status_code == 400

            # Approve credit hold -> CONFIRMED
            apv = client.post(f"/api/sales/orders/{hold_so['id']}/approve-credit")
            assert apv.status_code == 200
            assert apv.json()["so"]["state"] == "CONFIRMED"

            # 복제로 다시 한도를 넘으면 여신 보류가 되고 새 여신 결재가 올라간다
            dup = client.post(f"/api/sales/orders/{hold_so['id']}/duplicate")
            assert dup.status_code == 200
            dup_so = dup.json().get("so") or dup.json().get("order")
            assert dup_so["state"] == "HOLD_CREDIT"
            assert dup_so["workflowCaseId"] and dup_so["workflowCaseId"] != hold_so["workflowCaseId"]

            # 보류 수주를 취소하면 진행 중인 여신 결재도 닫힌다
            assert client.post(f"/api/sales/orders/{dup_so['id']}/cancel").status_code == 200
            from app.database import get_session_factory
            from app.models import ErpWorkflowCase

            _db = get_session_factory()()
            try:
                assert _db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == dup_so["workflowCaseId"]).first().state == "CANCELLED"
            finally:
                _db.close()

            # 3. Single Posting Rule on SO-2026-001 (SHIPPED 20 EA @ 480,000 = 9,600,000)
            so1 = next(o for o in ov["orders"] if o["soNo"] == "SO-2026-001")
            before_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])
            bill1 = client.post(
                f"/api/sales/orders/{so1['id']}/bill",
                json={"billDate": "2026-12-15", "invoiceNo": "NTS-2026-9001"},
            )
            assert bill1.status_code == 200
            assert bill1.json()["billed"] is True
            assert bill1.json()["deduplicated"] is False
            assert bill1.json()["ledgerTxId"].startswith("TXSO-")
            after_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])
            assert after_cnt == before_cnt + 1

            # Calling bill again is idempotent (still +1)
            re_bill = client.post(
                f"/api/sales/orders/{so1['id']}/bill",
                json={"billDate": "2026-12-15"},
            )
            assert re_bill.status_code == 200
            assert re_bill.json()["deduplicated"] is True
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == after_cnt

            # 4. AR Partial & Full Payment -> CLOSED
            p1 = client.post(
                f"/api/sales/orders/{so1['id']}/payments",
                json={"payDate": "2026-12-15", "amountKrw": 5_000_000},
            )
            assert p1.status_code == 200
            assert p1.json()["so"]["arBalanceKrw"] == 5_560_000
            p2 = client.post(
                f"/api/sales/orders/{so1['id']}/payments",
                json={"payDate": "2026-12-16", "amountKrw": 5_560_000},
            )
            assert p2.status_code == 200
            assert p2.json()["so"]["state"] == "CLOSED"
            assert p2.json()["so"]["arBalanceKrw"] == 0

            # 5. Deduplicate Sales Order billing against existing Hometax sales entry
            # First ship 5 EA of converted QT-2026-001 (5 * 480k = 2,400,000) & match existing Hometax sales row
            conv_so = conv.json()["so"]
            ship_ok = client.post(
                f"/api/sales/orders/{conv_so['id']}/ship",
                json={
                    "shipDate": "2026-12-15",
                    "warehouseCode": "WH-FG",
                    "lines": [{"lineId": conv_so["lines"][0]["id"], "qtyShipped": 5}],
                },
            )
            assert ship_ok.status_code == 200
            assert ship_ok.json()["so"]["state"] == "PARTIAL_SHIPPED"

            ht_sale = client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-15",
                    "evidence": "전자세금계산서",
                    "type": "매출",
                    "vendor": conv_so["partnerName"],
                    "desc": "홈택스 기발행 매출세금계산서",
                    "supply": 2_400_000,
                    "vat": 240_000,
                    "acct": "용역·상품매출",
                    "deduct": "Y",
                },
            )
            assert ht_sale.status_code == 200
            cnt_ht = len(client.get("/api/bootstrap").json()["ledgerRows"])
            dedup_bill = client.post(
                f"/api/sales/orders/{conv_so['id']}/bill",
                json={"billDate": "2026-12-15"},
            )
            assert dedup_bill.status_code == 200
            assert dedup_bill.json()["deduplicated"] is True
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == cnt_ht

            # 6. Locked month 2026-09 blocks shipment on a CONFIRMED order (hold_so) with 409
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-09", "locked": True}).status_code == 200
            locked_ship = client.post(
                f"/api/sales/orders/{hold_so['id']}/ship",
                json={
                    "shipDate": "2026-09-10",
                    "lines": [{"lineId": hold_so["lines"][0]["id"], "qtyShipped": 1}],
                },
            )
            assert locked_ship.status_code == 409
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_phase3_production_mrp_wo_mes_completion_and_rbac(monkeypatch):
    """Verify MRP explosion & auto-PR, WO material issue, MES scrap quarantine, completion FG receipt, and RBAC 403."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. MRP Explosion
            mrp = client.get("/api/production/mrp")
            assert mrp.status_code == 200
            mrp_data = mrp.json()
            assert any(p["productItemCode"] == "PRD-CTRL-01" for p in mrp_data["productPlans"])
            assert len(mrp_data["materialRequirements"]) >= 2

            pr_res = client.post("/api/production/mrp/create-prs")
            assert pr_res.status_code == 200
            assert "createdCount" in pr_res.json()

            # 2. Ensure RAW-MCU-03 & RAW-HSG-04 & PKG-BOX-05 have enough stock, then create WO for 10 EA
            # Seeded RAW-HSG-04 has 55 (enough for 10), RAW-MCU-03 has 65 (enough for 20), PKG-BOX-05 has 420
            wo_res = client.post(
                "/api/production/work-orders",
                json={"productItemCode": "PRD-CTRL-01", "qtyPlanned": 10, "dueDate": "2026-12-26"},
            )
            assert wo_res.status_code == 200
            wo = wo_res.json()["wo"]
            assert wo["stdMaterialCost"] == 742_000
            assert wo["stdLaborCost"] > 0

            # Lock 2026-08 and confirm material issue in locked month raises 409
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-08", "locked": True}).status_code == 200
            locked_iss = client.post(
                f"/api/production/work-orders/{wo['id']}/issue-materials",
                json={"issueDate": "2026-08-10"},
            )
            assert locked_iss.status_code == 409

            # Issue materials on 2026-12-15 -> actualMaterialCost populated & stock reduced
            iss = client.post(
                f"/api/production/work-orders/{wo['id']}/issue-materials",
                json={"issueDate": "2026-12-15"},
            )
            assert iss.status_code == 200
            assert iss.json()["wo"]["materialsIssued"] is True
            assert iss.json()["wo"]["actualMaterialCost"] == 742_000

            # MES Report: 9 good, 1 scrap, 3.5 run_hours on WC-ASM -> WH-QUAR receives 1 scrap
            mes = client.post(
                f"/api/production/work-orders/{wo['id']}/mes-report",
                json={
                    "workCenterCode": "WC-ASM",
                    "reportDate": "2026-12-15",
                    "qtyGood": 9,
                    "qtyScrap": 1,
                    "runHours": 3.5,
                    "defectReason": "케이스 스크래치",
                },
            )
            assert mes.status_code == 200
            assert mes.json()["wo"]["actualLaborCost"] == round(3.5 * 42_000)
            assert mes.json()["wo"]["qtyScrap"] == 1.0

            inv_ov = client.get("/api/inventory/overview").json()
            assert any(l["warehouseCode"] == "WH-QUAR" and l["qtyOnHand"] == 1.0 for l in inv_ov["lots"])

            # Complete Work Order (9 good -> WH-FG auto receipt)
            fg_before = next(i["qtyOnHand"] for i in inv_ov["itemSummary"] if i["itemCode"] == "PRD-CTRL-01")
            comp = client.post(
                f"/api/production/work-orders/{wo['id']}/complete",
                json={"completeDate": "2026-12-15", "qtyGood": 9, "warehouseCode": "WH-FG"},
            )
            assert comp.status_code == 200
            assert comp.json()["wo"]["state"] == "COMPLETED"
            inv_after = client.get("/api/inventory/overview").json()
            fg_after = next(i["qtyOnHand"] for i in inv_after["itemSummary"] if i["itemCode"] == "PRD-CTRL-01")
            assert fg_after == fg_before + 9.0

            # 3. RBAC: non-admin user acc.park@gmail.com has view (200) but not edit (403)
            client.post("/api/auth/logout")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "acc.park@gmail.com", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )
            assert client.get("/api/sales/overview").status_code == 200
            assert client.get("/api/production/overview").status_code == 200
            assert (
                client.post(
                    "/api/sales/orders",
                    json={"partnerCode": "CUS-001", "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 1}]},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/production/work-orders",
                    json={"productItemCode": "PRD-CTRL-01", "qtyPlanned": 5},
                ).status_code
                == 403
            )
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
