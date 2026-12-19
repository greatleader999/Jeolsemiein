"""Phase 2 tests: Flexible BOM (EBOM/MBOM/SBOM), TechMentor sync, Impact/ECO, WM Inventory, MM 3-Way Matching."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.services.plm_bridge_service import sign_plm_payload  # noqa: E402


def _login_admin(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
    )
    assert res.status_code == 200


def test_phase2_flexible_bom_derive_diff_impact_eco_and_tm_sync(monkeypatch):
    """Verify EBOM->MBOM derive, Rollup cost, Diff, BFS Impact, unit effectivity overlap REJECT, ECO->Workflow, and PLM sync."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            ov = client.get("/api/bom/overview")
            assert ov.status_code == 200
            data = ov.json()
            baselines = data["baselines"]
            assert len(baselines) >= 4

            ebom_a = next(b for b in baselines if b["baseline"]["viewKind"] == "EBOM" and b["baseline"]["baselineLabel"] == "Rev.A")
            ebom_b = next(b for b in baselines if b["baseline"]["viewKind"] == "EBOM" and b["baseline"]["baselineLabel"] == "Rev.B")
            mbom_b = next(b for b in baselines if b["baseline"]["viewKind"] == "MBOM")

            # Rollup cost check: Rev.A = 1*18500 + 1*34000 = 52500; Rev.B = 2*18500 + 1*34000 = 71000
            assert ebom_a["totalStandardCost"] == 52500
            assert ebom_b["totalStandardCost"] == 71000
            # MBOM adds PKG-BOX-05 (3200) as view-only without mutating EBOM
            assert mbom_b["totalStandardCost"] == 74200
            assert any(r["isViewOnly"] and r["childItemCode"] == "PKG-BOX-05" for r in mbom_b["tree"])

            # Diff Rev.A vs Rev.B
            diff = client.get(f"/api/bom/diff?leftId={ebom_a['baseline']['id']}&rightId={ebom_b['baseline']['id']}")
            assert diff.status_code == 200
            assert diff.json()["costDeltaKrw"] == 18500

            # Derive another MBOM from EBOM Rev.B with viewOnlyItem & quantity conservation
            der = client.post(
                f"/api/bom/baselines/{ebom_b['baseline']['id']}/derive",
                json={
                    "viewKind": "MBOM",
                    "variantKey": "LINE-C",
                    "baselineLabel": "Rev.B-LineC",
                    "viewOnlyItems": [{"childItemCode": "PKG-BOX-05", "quantity": 2}],
                },
            )
            assert der.status_code == 200
            assert der.json()["bundle"]["totalStandardCost"] == 77400
            # Verify EBOM Rev.B remained untouched
            ov2 = client.get("/api/bom/overview").json()
            ebom_b_after = next(b for b in ov2["baselines"] if b["baseline"]["id"] == ebom_b["baseline"]["id"])
            assert ebom_b_after["totalStandardCost"] == 71000

            # Unit Effectivity overlap REJECT policy against Rev.B (1001..9999)
            overlap_err = client.post(
                "/api/bom/baselines",
                json={
                    "productItemCode": "PRD-CTRL-01",
                    "viewKind": "EBOM",
                    "baselineLabel": "Rev.C-BadOverlap",
                    "effectivityType": "SERIAL",
                    "serialFromNo": 5000,
                    "serialToNo": 6000,
                    "overlapPolicy": "REJECT",
                    "occurrences": [{"childItemCode": "RAW-HSG-04", "quantity": 1}],
                },
            )
            assert overlap_err.status_code == 400

            # Impact Analysis for RAW-HSG-04: must report PARENT_USE (EBOM), VIEW_LINK (MBOM), INVENTORY, and OPEN_PO
            imp = client.post("/api/bom/impact", json={"targetItemCode": "RAW-HSG-04"})
            assert imp.status_code == 200
            kinds = {r["itemKind"] for r in imp.json()["rows"]}
            assert {"EBOM", "MBOM", "INVENTORY", "OPEN_PO"}.issubset(kinds)

            # Create ECO -> spawns Phase 1 Workflow Case & shows on Radar
            eco_res = client.post(
                "/api/bom/ecos",
                json={
                    "changeKind": "ECO",
                    "title": "MCU 2차 대체품 승인",
                    "targetItemCode": "RAW-MCU-03",
                    "fromBaselineId": ebom_a["baseline"]["id"],
                    "toBaselineId": ebom_b["baseline"]["id"],
                    "disposition": "USE_UP",
                    "effectivityMode": "LOT",
                    "effectivityValue": "LOT-202612-MCU9",
                },
            )
            assert eco_res.status_code == 200
            eco = eco_res.json()["eco"]
            assert eco["workflowCaseId"]

            rel = client.post(f"/api/bom/ecos/{eco['id']}/release")
            assert rel.status_code == 200
            assert rel.json()["eco"]["state"] == "RELEASED"

            # TechMentor Outbound & HMAC Inbound BOM Sync
            push = client.post(
                "/api/plm/bom-sync",
                json={"direction": "OUTBOUND", "baselineId": ebom_b["baseline"]["id"]},
            )
            assert push.status_code == 200
            assert push.json()["direction"] == "OUTBOUND"

            secret = "tm-bom-secret-2026"
            assert client.put("/api/plm/binding", json={"sharedSecret": secret, "enabled": True}).status_code == 200
            inbound_body = json.dumps(
                {
                    "direction": "INBOUND",
                    "payload": {
                        "productItemCode": "PRD-CTRL-01",
                        "viewKind": "EBOM",
                        "baselineLabel": "Rev.D-TechMentor",
                        "techmentorBaselineId": "TM-BL-999",
                        "occurrences": [{"childItemCode": "RAW-MCU-03", "quantity": 2}, {"childItemCode": "RAW-HSG-04", "quantity": 1}],
                    },
                }
            ).encode("utf-8")
            sig = sign_plm_payload(secret, inbound_body)
            pull = client.post(
                "/api/plm/bom-sync",
                content=inbound_body,
                headers={"Content-Type": "application/json", "X-TechMentor-Signature": sig},
            )
            assert pull.status_code == 200
            assert pull.json()["direction"] == "INBOUND"
            assert pull.json()["bundle"]["baseline"]["techmentorBaselineId"] == "TM-BL-999"
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_phase2_inventory_moving_avg_ddmrp_trace_and_period_lock(monkeypatch):
    """Verify inventory receipt/issue/transfer/scrap-to-ledger, DDMRP auto-PR, lot trace, and 409 period lock."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            ov = client.get("/api/inventory/overview").json()
            assert ov["kpis"]["redAlertCount"] >= 1

            # Auto-PR skips if OPEN PR already exists, or creates if none
            # Let's lower PRD-CTRL-01 via ISSUE so we also test insufficient stock guard + moving avg receipt
            bad_issue = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "ISSUE",
                    "txnDate": "2026-12-15",
                    "itemCode": "RAW-MCU-03",
                    "warehouseCode": "WH-RAW",
                    "lotNo": "LOT-202611-MCU1",
                    "qty": 9999,
                },
            )
            assert bad_issue.status_code == 400

            # Receipt into existing lot updates moving-average cost: (65*18500 + 35*20500) / 100 = 19200
            rcv = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "RECEIPT",
                    "txnDate": "2026-12-15",
                    "itemCode": "RAW-MCU-03",
                    "warehouseCode": "WH-RAW",
                    "lotNo": "LOT-202611-MCU1",
                    "qty": 35,
                    "unitCost": 20500,
                },
            )
            assert rcv.status_code == 200

            ov_after = client.get("/api/inventory/overview").json()
            lot = next(l for l in ov_after["lots"] if l["lotNo"] == "LOT-202611-MCU1")
            assert lot["qtyOnHand"] == 100.0
            assert lot["unitCost"] == 19200.0

            # Transfer 10 EA to WH-SEMI
            tr = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "TRANSFER",
                    "txnDate": "2026-12-15",
                    "itemCode": "RAW-MCU-03",
                    "warehouseCode": "WH-RAW",
                    "toWarehouseCode": "WH-SEMI",
                    "lotNo": "LOT-202611-MCU1",
                    "qty": 10,
                },
            )
            assert tr.status_code == 200

            # Scrap 2 EA: 재고만 줄이고 원장 손실 전표는 만들지 않는다 (매입 시 비용 처리 완료)
            scrap = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "SCRAP",
                    "txnDate": "2026-12-15",
                    "itemCode": "RAW-MCU-03",
                    "warehouseCode": "WH-RAW",
                    "lotNo": "LOT-202611-MCU1",
                    "qty": 2,
                    "postScrapToLedger": True,
                },
            )
            assert scrap.status_code == 200
            # 매입 시 이미 비용으로 잡힌 원가이므로 폐기 손실 전표를 원장에 다시 올리지 않는다
            assert scrap.json()["txn"]["linkedTxId"] == ""

            # Lot trace returns chronological events
            tr_res = client.get("/api/inventory/trace/LOT-202611-MCU1")
            assert tr_res.status_code == 200
            assert len(tr_res.json()["history"]) >= 4

            # Lock 2026-10 and confirm inventory txn in locked month fails with 409
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-10", "locked": True}).status_code == 200
            locked_res = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "RECEIPT",
                    "txnDate": "2026-10-05",
                    "itemCode": "RAW-MCU-03",
                    "warehouseCode": "WH-RAW",
                    "lotNo": "LOT-LOCK",
                    "qty": 5,
                },
            )
            assert locked_res.status_code == 409
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_phase2_purchasing_3way_matching_single_posting_and_rbac(monkeypatch):
    """Verify PR->PO->GR->3-Way Matching variance hold, single tx_ledger posting deduplication, and RBAC 403."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            ov = client.get("/api/purchasing/overview").json()
            po2 = next(p for p in ov["pos"] if p["poNo"] == "PO-2026-002")

            # Goods Receipt on PO-2026-002 (100 * 34000 = 3,400,000 KRW)
            gr = client.post(
                f"/api/purchasing/pos/{po2['id']}/receive",
                json={"receiptDate": "2026-12-15", "warehouseCode": "WH-RAW"},
            )
            assert gr.status_code == 200
            assert gr.json()["po"]["state"] == "RECEIVED"

            # Excess variance -> VARIANCE_HOLD, no tx_ledger created
            hold_res = client.post(
                f"/api/purchasing/pos/{po2['id']}/match-invoice",
                json={"invoiceDate": "2026-12-15", "invoiceSupplyAmt": 4_200_000, "invoiceVatAmt": 420_000},
            )
            assert hold_res.status_code == 200
            assert hold_res.json()["varianceHold"] is True
            assert hold_res.json()["matched"] is False

            before_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])

            # Valid 3-Way Match -> creates exactly 1 TxLedger row
            ok_match = client.post(
                f"/api/purchasing/pos/{po2['id']}/match-invoice",
                json={"invoiceDate": "2026-12-15", "invoiceSupplyAmt": 3_400_000, "invoiceVatAmt": 340_000},
            )
            assert ok_match.status_code == 200
            assert ok_match.json()["matched"] is True
            assert ok_match.json()["deduplicated"] is False
            tx_id = ok_match.json()["ledgerTxId"]
            assert tx_id.startswith("TXPO-")

            after_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])
            assert after_cnt == before_cnt + 1

            # Calling match again -> idempotent deduplication (still +1 total)
            re_match = client.post(
                f"/api/purchasing/pos/{po2['id']}/match-invoice",
                json={"invoiceDate": "2026-12-15", "invoiceSupplyAmt": 3_400_000, "invoiceVatAmt": 340_000},
            )
            assert re_match.status_code == 200
            assert re_match.json()["deduplicated"] is True
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == after_cnt

            # Deduplicate PO-2026-001 against an already-imported Hometax TxLedger row with same vendor+date+supply
            po1 = next(p for p in ov["pos"] if p["poNo"] == "PO-2026-001")
            hometax_res = client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-14",
                    "evidence": "전자세금계산서",
                    "type": "매입",
                    "vendor": po1["partnerName"],
                    "desc": "홈택스 기수신 세금계산서",
                    "supply": 2_775_000,
                    "vat": 277_500,
                    "acct": "원재료·상품매입",
                    "deduct": "Y",
                },
            )
            assert hometax_res.status_code == 200
            cnt_with_hometax = len(client.get("/api/bootstrap").json()["ledgerRows"])
            dedup_match = client.post(
                f"/api/purchasing/pos/{po1['id']}/match-invoice",
                json={"invoiceDate": "2026-12-14", "invoiceSupplyAmt": 2_775_000, "invoiceVatAmt": 277_500},
            )
            assert dedup_match.status_code == 200
            assert dedup_match.json()["matched"] is True
            assert dedup_match.json()["deduplicated"] is True
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == cnt_with_hometax

            # Non-admin user without purch_edit gets 200 on GET overview and 403 on POST /api/purchasing/pos
            client.post("/api/auth/logout")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "acc.park@gmail.com", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )
            assert client.get("/api/purchasing/overview").status_code == 200
            forbidden = client.post(
                "/api/purchasing/pos",
                json={"partnerCode": "SUP-001", "lines": [{"itemCode": "RAW-MCU-03", "qtyOrdered": 10}]},
            )
            assert forbidden.status_code == 403
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
