"""E2E tests for the 4 Conditional Enterprise Modules with SME Manual/Batch Coexistence."""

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


def test_enterprise_wms_transfers_barcode_scan_and_batch_import(monkeypatch):
    """Verify Bin master, INV-02 approval transfer + SME immediate transfer, Barcode scan, and batch CSV import."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Bins seeded & custom Bin creation
            bins_res = client.get("/api/inventory/bins?warehouseCode=WH-RAW").json()
            assert any(b["binCode"] == "R-03" for b in bins_res["bins"])
            new_bin = client.post(
                "/api/inventory/bins",
                json={"warehouseCode": "WH-RAW", "binCode": "Z-99", "zone": "Z", "aisle": "99", "capacityQty": 300},
            )
            assert new_bin.status_code == 200
            assert new_bin.json()["bin"]["binBarcode"] == "BIN:WH-RAW:Z-99"

            # 2. Transfer Order WITH INV-02 workflow approval -> complete workflow -> ship -> receive
            tr_req = client.post(
                "/api/inventory/transfers",
                json={
                    "itemCode": "RAW-MCU-03",
                    "fromWarehouseCode": "WH-RAW",
                    "fromBin": "R-03",
                    "toWarehouseCode": "WH-SEMI",
                    "toBin": "SM-02",
                    "lotNo": "LOT-202611-MCU1",
                    "qty": 5,
                    "requireApproval": True,
                },
            )
            assert tr_req.status_code == 200
            tr = tr_req.json()["transfer"]
            assert tr["state"] == "REQUESTED"
            assert tr["workflowCaseId"]

            # Approve via INV-02 workflow DAG tasks -> automatically sets transfer state to APPROVED!
            cid = tr["workflowCaseId"]
            for key in ("review_1", "approval"):
                case_det = client.get(f"/api/workflow/cases/{cid}").json()["case"]
                node = next(n for n in case_det["nodes"] if n["key"] == key)
                assert client.post(f"/api/workflow/cases/{cid}/tasks/{node['taskId']}/action", json={"action": "APPROVE"}).status_code == 200

            tr_list = client.get("/api/inventory/transfers").json()["transfers"]
            tr_apv = next(x for x in tr_list if x["id"] == tr["id"])
            assert tr_apv["state"] == "APPROVED"

            ship = client.post(f"/api/inventory/transfers/{tr['id']}/ship")
            assert ship.status_code == 200 and ship.json()["transfer"]["state"] == "IN_TRANSIT"

            recv = client.post(f"/api/inventory/transfers/{tr['id']}/receive", json={"receiveDate": "2026-12-15"})
            assert recv.status_code == 200 and recv.json()["transfer"]["state"] == "RECEIVED"

            # 3. SME Immediate manual transfer (requireApproval=False)
            tr_imm = client.post(
                "/api/inventory/transfers",
                json={
                    "itemCode": "RAW-HSG-04",
                    "fromWarehouseCode": "WH-RAW",
                    "toWarehouseCode": "WH-SEMI",
                    "qty": 3,
                    "requireApproval": False,
                },
            )
            assert tr_imm.status_code == 200
            assert tr_imm.json()["transfer"]["state"] == "APPROVED"

            # 4. Barcode Scan LOOKUP & RECEIPT
            scan_lookup = client.post(
                "/api/inventory/barcode-scan",
                json={"barcode": "ERP|LOT:LOT-202611-MCU1|ITEM:RAW-MCU-03|WH:WH-RAW|BIN:R-03", "action": "LOOKUP"},
            )
            assert scan_lookup.status_code == 200
            assert scan_lookup.json()["parsed"]["kind"] == "LOT_LABEL"
            assert len(scan_lookup.json()["matchedLots"]) >= 1

            scan_rcpt = client.post(
                "/api/inventory/barcode-scan",
                json={"barcode": "BIN:WH-RAW:Z-99", "itemCode": "RAW-MCU-03", "lotNo": "LOT-SCAN-01", "action": "RECEIPT", "qty": 10},
            )
            assert scan_rcpt.status_code == 200
            assert scan_rcpt.json()["txn"]["locationBin"] == "Z-99"

            # 5. CSV Batch Inventory Import (SME fallback)
            csv_data = "수불유형,일자,품목코드,창고,로케이션,로트번호,수량\nRECEIPT,2026-12-15,RAW-MCU-03,WH-RAW,Z-99,LOT-BATCH-01,12\n".encode("utf-8")
            batch_res = client.post(
                "/api/inventory/batch-import",
                files={"file": ("inv_batch.csv", csv_data, "text/csv")},
            )
            assert batch_res.status_code == 200
            assert batch_res.json()["importedCount"] == 1
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_enterprise_multilevel_mrp_pegging_and_pop_terminal(monkeypatch):
    """Verify multi-level MRP pegging (with intermediate netting & Sub-WO/PR generation) and POP routing terminal."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Create a CONFIRMED large Sales Order for PRD-CTRL-01 (120 EA in KRW under credit limit + existing SO-2026-002 50 EA -> consumes FG=28 & WO=25 & ASM=43 -> triggers PLANNED_WO, PLANNED_SUB_WO, PLANNED_PR)
            so_res = client.post(
                "/api/sales/orders",
                json={
                    "partnerCode": "CUS-002",
                    "currency": "KRW",
                    "dueDate": "2026-12-30",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 120, "unitPrice": 10000}],
                },
            )
            assert so_res.status_code == 200
            assert so_res.json()["so"]["state"] == "CONFIRMED"

            mrp_run = client.post("/api/production/mrp/pegging")
            assert mrp_run.status_code == 200
            mdata = mrp_run.json()
            assert mdata["runNo"].startswith("MRP-")
            assert len(mdata["peggingTree"]) >= 1
            assert any(p["actionType"] == "PLANNED_PR" for p in mdata["plannedOrders"])

            exec_res = client.post(f"/api/production/mrp/runs/{mdata['runId']}/execute")
            assert exec_res.status_code == 200
            assert exec_res.json()["createdWoCount"] + exec_res.json()["createdPrCount"] >= 1

            # 2. POP Terminal on a new Work Order
            wo_res = client.post(
                "/api/production/work-orders",
                json={"productItemCode": "PRD-CTRL-01", "qtyPlanned": 5, "dueDate": "2026-12-28"},
            ).json()["wo"]
            steps = client.get(f"/api/production/work-orders/{wo_res['id']}/steps").json()["steps"]
            assert len(steps) >= 1
            first_step = steps[0]["stepNo"]

            scan = client.post("/api/production/pop/action", json={"action": "SCAN_WO", "barcode": f"POP|WO:{wo_res['woNo']}|STEP:{first_step}"})
            assert scan.status_code == 200 and scan.json()["wo"]["woNo"] == wo_res["woNo"]

            st1 = client.post("/api/production/pop/action", json={"action": "START_STEP", "woNo": wo_res["woNo"], "stepNo": first_step})
            assert st1.status_code == 200 and st1.json()["steps"][0]["status"] == "RUNNING"

            rep = client.post(
                "/api/production/pop/action",
                json={"action": "COMPLETE_STEP", "woNo": wo_res["woNo"], "stepNo": first_step, "qtyGood": 5, "qtyScrap": 0},
            )
            assert rep.status_code == 200
            assert rep.json()["steps"][0]["status"] == "DONE"
            assert rep.json()["wo"]["qtyGood"] == 5.0
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_enterprise_finance_connector_hub_and_multicompany_consolidation(monkeypatch):
    """Verify Finance Connector encryption/sandbox/manual coexistence, eTax/CMS batch, and Multi-Company Consolidation + NCI."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import ErpFinanceConnectorConfig

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Default connectors start in MANUAL_ONLY mode
            hub = client.get("/api/finance/connectors").json()
            assert len(hub["connectors"]) == 4
            assert all(c["mode"] == "MANUAL_ONLY" for c in hub["connectors"])

            skip_sync = client.post("/api/finance/connectors/CODEF_BANK_CARD/sync", json={}).json()
            assert skip_sync["status"] == "SKIPPED_UNCONFIGURED"

            # 2. Configure CODEF_BANK_CARD in SANDBOX mode with secret -> encrypted in DB & masked in response
            upd = client.put(
                "/api/finance/connectors/CODEF_BANK_CARD",
                json={"mode": "SANDBOX", "enabled": True, "clientId": "codef-demo-client", "secret": "super-api-key-987654"},
            )
            assert upd.status_code == 200
            c_obj = upd.json()["connector"]
            assert c_obj["isConfigured"] is True
            assert c_obj["secretMasked"].startswith("supe****")
            assert "super-api-key-987654" not in str(c_obj)

            with get_session_factory()() as db:
                raw_row = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == "CODEF_BANK_CARD").first()
                assert raw_row is not None
                assert raw_row.encrypted_secret.startswith("enc:v1:")
                assert "super-api-key-987654" not in raw_row.encrypted_secret

            t_res = client.post("/api/finance/connectors/CODEF_BANK_CARD/test").json()
            assert t_res["status"] == "SUCCESS"

            # Sync sandbox transactions twice -> 2nd run skips duplicates via external_tx_id!
            s1 = client.post("/api/finance/connectors/CODEF_BANK_CARD/sync", json={}).json()
            assert s1["importedCount"] == 1
            s2 = client.post("/api/finance/connectors/CODEF_BANK_CARD/sync", json={}).json()
            assert s2["importedCount"] == 0 and s2["duplicateSkipped"] == 1

            # 3. eTax Invoice Manual vs API issue + Payment Batch CSV export vs CMS
            inv1 = client.post(
                "/api/finance/etax-invoices",
                json={"direction": "SALES", "partnerName": "(주)한빛솔루션", "supplyAmt": 500000},
            ).json()["invoice"]
            assert inv1["state"] == "ISSUED_MANUAL"
            assert inv1["linkedTxId"].startswith("TXETAX-")

            # Payment batch CSV always works even when FIRMBANK_CMS is MANUAL_ONLY; CMS execution fails cleanly until enabled
            pb = client.post(
                "/api/finance/payment-batches",
                json={"items": [{"holderName": "(주)실리콘반도체", "bankCode": "004", "accountNo": "110-222-333", "amount": 250000}]},
            ).json()["batch"]
            assert client.post(f"/api/finance/payment-batches/{pb['id']}/process", json={"action": "EXECUTE_CMS"}).status_code == 400
            csv_exp = client.post(f"/api/finance/payment-batches/{pb['id']}/process", json={"action": "EXPORT_CSV"}).json()
            assert "250000" in csv_exp["csvText"]
            assert csv_exp["batch"]["state"] == "EXPORTED_CSV"

            # 4. Multi-Company Consolidated Financials:
            # Initially 0 subsidiaries -> consolidationActive=False
            st_single = client.get("/api/finance/consolidation/statements?year=2026&scope=CONSOLIDATED").json()
            assert st_single["subsidiaryCount"] == 0
            assert st_single["consolidationActive"] is False

            # Register 80%-owned subsidiary SUB-TECH + post 10,000,000 sales on SUB-TECH (2,000,000 IC to HQ + 8,000,000 external)
            sub = client.post(
                "/api/finance/entities",
                json={"entityCode": "SUB-TECH", "name": "아인엑스솔루션(자회사)", "entityRole": "SUBSIDIARY", "ownershipPct": 80.0, "openingCash": 50000000},
            )
            assert sub.status_code == 200
            assert client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-10",
                    "evidence": "전자세금계산서",
                    "type": "매출",
                    "vendor": "외부고객사",
                    "supply": 8_000_000,
                    "vat": 800_000,
                    "acct": "용역·상품매출",
                    "entityCode": "SUB-TECH",
                },
            ).status_code == 200
            assert client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-11",
                    "evidence": "전자세금계산서",
                    "type": "매출",
                    "vendor": "아인엑스(주)",
                    "supply": 2_000_000,
                    "vat": 200_000,
                    "acct": "용역·상품매출",
                    "entityCode": "SUB-TECH",
                    "counterpartyEntityCode": "HQ",
                    "isIntercompany": True,
                },
            ).status_code == 200

            det = client.post("/api/finance/eliminations/auto-detect", json={"year": "2026"}).json()
            assert det["createdCount"] >= 1

            st_cons = client.get("/api/finance/consolidation/statements?year=2026&scope=CONSOLIDATED").json()
            assert st_cons["consolidationActive"] is True
            assert st_cons["subsidiaryCount"] == 1
            assert st_cons["eliminationsSummary"]["icRevenueCogsElimKrw"] == 2_000_000
            # Subsidiary net income is 10,000,000 KRW -> 20% non-controlling interest = 2,000,000 KRW
            assert st_cons["consolidated"]["nciNetIncomeKrw"] == 2_000_000
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
