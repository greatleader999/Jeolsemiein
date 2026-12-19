"""Sprint 3-4 tests: Fixed Assets & Depreciation, AP Aging & Payments, 13W Cashflow, Returns, Vendor Scorecard, Stock Count INV-01 & Monthly Ledger."""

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


def test_sprint34_fixed_assets_ap_cashflow_returns_vendor_stock_count_and_ai(monkeypatch):
    """End-to-end verification of all Sprint 3-4 Finance, Purchasing, Inventory, Return & AI capabilities."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Fixed Assets + Korean Tax Vehicle Cap Alert + Idempotent Monthly Depreciation + PeriodLock 409
            fa_res = client.get("/api/finance/fixed-assets")
            assert fa_res.status_code == 200
            fa_body = fa_res.json()
            assert fa_body["kpis"]["assetCount"] >= 3
            car = next(a for a in fa_body["assets"] if a["assetCode"] == "FA-2026-002")
            assert car["vehicleTaxCapExceeded"] is True
            assert car["vehicleAnnualExcessKrw"] > 0

            add_fa = client.post(
                "/api/finance/fixed-assets",
                json={
                    "assetCode": "FA-2026-099",
                    "name": "테스트 정밀측정기",
                    "category": "기계장치",
                    "acquisitionCostKrw": 12_000_000,
                    "usefulLifeYears": 5,
                    "method": "DECLINING_BALANCE",
                },
            )
            assert add_fa.status_code == 200
            assert add_fa.json()["asset"]["assetCode"] == "FA-2026-099"

            dep1 = client.post("/api/finance/fixed-assets/depreciate", json={"periodYm": "2026-12"})
            assert dep1.status_code == 200
            d1 = dep1.json()
            assert d1["alreadyPosted"] is False
            assert d1["txId"] == "TXDEPR-202612"
            assert d1["postedAmountKrw"] > 0

            dep2 = client.post("/api/finance/fixed-assets/depreciate", json={"periodYm": "2026-12"})
            assert dep2.status_code == 200
            assert dep2.json()["alreadyPosted"] is True

            # Verify PeriodLock blocks depreciation posting on locked month
            lk = client.post("/api/mdm/period-locks", json={"periodYm": "2026-11", "locked": True, "note": "감가상각 테스트 잠금"})
            assert lk.status_code == 200
            dep_locked = client.post("/api/finance/fixed-assets/depreciate", json={"periodYm": "2026-11"})
            assert dep_locked.status_code == 409

            # 2) AP Aging + Partial Payment + Over-payment 400 guard
            ap_res = client.get("/api/purchasing/ap")
            assert ap_res.status_code == 200
            ap = ap_res.json()
            assert "bucket0_30" in ap["aging"]
            assert len(ap["openBills"]) >= 1
            bill = ap["openBills"][0]
            part_amt = max(1000, int(bill["balanceKrw"] // 4))
            pay_ok = client.post(
                "/api/purchasing/ap/payments",
                json={"poId": bill["poId"], "payDate": "2026-12-16", "amountKrw": part_amt},
            )
            assert pay_ok.status_code == 200
            assert pay_ok.json()["remainingKrw"] < bill["balanceKrw"]

            over_pay = client.post(
                "/api/purchasing/ap/payments",
                json={"poId": bill["poId"], "payDate": "2026-12-16", "amountKrw": bill["balanceKrw"] * 10},
            )
            assert over_pay.status_code == 400

            # 3) 13-Week Integrated Cash Flow Forecast
            cf_res = client.get("/api/finance/cashflow-13w")
            assert cf_res.status_code == 200
            cf = cf_res.json()
            assert len(cf["weeks"]) == 13
            assert cf["weeks"][0]["week"] == "W1"
            assert cf["weeks"][-1]["week"] == "W13"
            assert cf["kpis"]["liquidityRisk"] in {"안정", "주의", "위험"}
            assert any(w["payrollOutflowKrw"] > 0 for w in cf["weeks"])

            # 4) Sales & Purchase Returns -> stock update + negative 수정세금계산서(취소) in TxLedger
            so_list = client.get("/api/sales/overview").json()["orders"]
            # 반품은 출하된 수량 안에서만 가능하다
            shipped_so = next(s for s in so_list if any(float(l.get("qtyShipped") or 0) >= 1 for l in (s.get("lines") or [])))
            so_item = next(l for l in shipped_so["lines"] if float(l.get("qtyShipped") or 0) >= 1)["itemCode"]
            s_ret = client.post(
                "/api/erp/returns",
                json={
                    "returnKind": "SALES_RETURN",
                    "refDocId": shipped_so["id"],
                    "refDocNo": shipped_so["soNo"],
                    "itemCode": so_item,
                    "qty": 1,
                    "returnDate": "2026-12-16",
                    "reason": "고객 사양 변경 반품",
                },
            )
            assert s_ret.status_code == 200
            assert s_ret.json()["returnOrder"]["linkedTxId"].startswith("TXRET-")

            po_list = client.get("/api/purchasing/overview").json()["pos"]
            # 매입 반품은 해당 발주로 입고된 수량·Lot 안에서 처리한다 (Lot 미지정 시 발주 입고 Lot 자동 선택)
            recv_po = next(
                (p for p in po_list if any(float(l.get("qtyReceived") or 0) >= 1 for l in (p.get("lines") or []))), None
            )
            if recv_po:
                po_line = next(l for l in recv_po["lines"] if float(l.get("qtyReceived") or 0) >= 1)
                p_ret = client.post(
                    "/api/erp/returns",
                    json={
                        "returnKind": "PURCHASE_RETURN",
                        "refDocId": recv_po["id"],
                        "refDocNo": recv_po["poNo"],
                        "itemCode": po_line["itemCode"],
                        "qty": 1,
                        "returnDate": "2026-12-16",
                        "reason": "입고 자재 외관 불량 반품",
                    },
                )
                assert p_ret.status_code == 200, p_ret.text
                # 3-Way 매칭 전 반품은 원장 전표 없이 처리하고 매칭 때 입고 금액에서 뺀다. 매칭 후 반품만 마이너스 매입 전표
                if recv_po.get("linkedTxId"):
                    assert p_ret.json()["returnOrder"]["linkedTxId"].startswith("TXRET-")
                else:
                    assert p_ret.json()["returnOrder"]["linkedTxId"] == ""
                # 누적 반품은 입고 수량을 넘을 수 없다
                over = client.post(
                    "/api/erp/returns",
                    json={
                        "returnKind": "PURCHASE_RETURN",
                        "refDocId": recv_po["id"],
                        "itemCode": po_line["itemCode"],
                        "qty": float(po_line["qtyReceived"]),
                        "returnDate": "2026-12-16",
                    },
                )
                assert over.status_code == 400

            ret_list = client.get("/api/erp/returns")
            assert ret_list.status_code == 200
            assert len(ret_list.json()["returns"]) >= 1

            # 5) Vendor Scorecard & Upsert Price List
            vs_res = client.get("/api/purchasing/vendors/scorecard")
            assert vs_res.status_code == 200
            vs = vs_res.json()
            assert len(vs["scorecards"]) >= 1
            assert all(s["grade"] in {"A", "B", "C"} for s in vs["scorecards"])
            assert len(vs["priceList"]) >= 1

            up_res = client.post(
                "/api/purchasing/vendors/prices",
                json={
                    "partnerCode": vs["scorecards"][0]["partnerCode"],
                    "itemCode": (po_line["itemCode"] if recv_po else so_item),
                    "unitPrice": 17500,
                    "moq": 30,
                    "leadTimeDays": 8,
                    "note": "연간 단가 인하 합의",
                },
            )
            assert up_res.status_code == 200

            # 6) Physical Stock Count (INV-01 workflow on discrepancy) & Monthly Stock Ledger
            inv_sum = client.get("/api/inventory/overview").json()["lots"]
            target_lot = next(l for l in inv_sum if l["warehouseCode"] == "WH-RAW")
            sc_post = client.post(
                "/api/inventory/stock-counts",
                json={
                    "countDate": "2026-12-16",
                    "warehouseCode": target_lot["warehouseCode"],
                    "itemCode": target_lot["itemCode"],
                    "lotNo": target_lot["lotNo"],
                    "countedQty": max(0.0, float(target_lot["qtyOnHand"]) - 2.0),
                    "note": "연말 실사 손실 차이 테스트",
                },
            )
            assert sc_post.status_code == 200
            sc_body = sc_post.json()["count"]
            assert sc_body["diffQty"] != 0
            assert sc_body["workflowCaseId"]

            sc_list = client.get("/api/inventory/stock-counts")
            assert sc_list.status_code == 200
            assert any(c["countNo"] == sc_body["countNo"] for c in sc_list.json()["counts"])

            ml_res = client.get("/api/inventory/monthly-ledger?periodYm=2026-12")
            assert ml_res.status_code == 200
            assert len(ml_res.json()["rows"]) >= 5

            # 7) JeolseAI live ERP intelligence for Sprint 3-4 domains
            ai_res = client.post(
                "/api/ai/chat",
                json={"question": "고정자산 감가상각과 매입채무 AP 및 공급사 평가 현황 알려줘", "context": {}},
            )
            assert ai_res.status_code == 200
            ans = ai_res.json()["answer"]
            assert "고정자산" in ans
            assert "매입채무" in ans or "AP" in ans
            assert "공급사" in ans
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
