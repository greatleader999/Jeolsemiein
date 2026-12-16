"""E2E verification for ERP <-> PLM relational integrity, BOM/ECO versioning, traceability, and RBAC/period-lock hardening."""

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


def test_plm_erp_bom_versioning_eco_cascade_and_handoff(monkeypatch):
    """Verify BOM immutability/optimistic lock/cycle check/grandchild delete, ECO cascade to Item+MBOM+WO, and TechMentor roundtrip."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Circular BOM rejection
            cyc = client.post(
                "/api/bom/baselines",
                json={
                    "productItemCode": "PRD-CTRL-01",
                    "viewKind": "EBOM",
                    "baselineLabel": "Rev.Cycle",
                    "occurrences": [{"childItemCode": "PRD-CTRL-01", "quantity": 1}],
                },
            )
            assert cyc.status_code == 400
            assert "순환" in cyc.json()["detail"]

            cyc2 = client.post(
                "/api/bom/baselines",
                json={
                    "productItemCode": "PRD-CTRL-01",
                    "viewKind": "EBOM",
                    "baselineLabel": "Rev.Cycle2",
                    "occurrences": [
                        {"occurrenceKey": "K1", "parentKey": "K2", "childItemCode": "RAW-MCU-03", "quantity": 1},
                        {"occurrenceKey": "K2", "parentKey": "K1", "childItemCode": "RAW-HSG-04", "quantity": 1},
                    ],
                },
            )
            assert cyc2.status_code == 400

            # 2. Create DRAFT with 2-level hierarchy & test optimistic expectedVersion + recursive grandchild delete
            draft_res = client.post(
                "/api/bom/baselines",
                json={
                    "productItemCode": "PRD-CTRL-01",
                    "viewKind": "EBOM",
                    "baselineLabel": "Rev.E-Test",
                    "state": "DRAFT",
                    "occurrences": [
                        {"occurrenceKey": "P-ROOT", "childItemCode": "ASM-PWR-02", "quantity": 1},
                        {"occurrenceKey": "P-CHILD", "parentKey": "P-ROOT", "childItemCode": "RAW-MCU-03", "quantity": 2},
                        {"occurrenceKey": "P-GRAND", "parentKey": "P-CHILD", "childItemCode": "RAW-HSG-04", "quantity": 1},
                    ],
                },
            )
            assert draft_res.status_code == 200
            draft_bl = draft_res.json()["bundle"]["baseline"]
            root_occ = next(r for r in draft_res.json()["bundle"]["tree"] if r["occurrenceKey"] == "P-ROOT")
            assert draft_bl["version"] == 1

            # Wrong expectedVersion -> 409 conflict
            bad_ver = client.patch(
                f"/api/bom/baselines/{draft_bl['id']}/lines/{root_occ['id']}",
                json={"quantity": 2, "expectedVersion": 99},
            )
            assert bad_ver.status_code == 409

            # Deleting P-ROOT removes P-ROOT, P-CHILD, and P-GRAND recursively
            del_root = client.delete(f"/api/bom/baselines/{draft_bl['id']}/lines/{root_occ['id']}?expectedVersion=1")
            assert del_root.status_code == 200
            assert len(del_root.json()["tree"]) == 0

            # 3. ECO Release cascade: find seeded RELEASED EBOM Rev.B, derive MBOM from it, open a WO on MBOM, then release ECO to Rev.F -> MBOM & WO marked stale, Item rev updated!
            ov = client.get("/api/bom/overview").json()
            ebom_b = next(b for b in ov["baselines"] if b["baseline"]["viewKind"] == "EBOM" and b["baseline"]["baselineLabel"] == "Rev.B")
            der = client.post(
                f"/api/bom/baselines/{ebom_b['baseline']['id']}/derive",
                json={"viewKind": "MBOM", "variantKey": "CASCADE-V1", "baselineLabel": "Rev.B-Cascade"},
            )
            assert der.status_code == 200
            derived_mbom = der.json()["bundle"]["baseline"]
            assert derived_mbom["parentSourceHash"] == ebom_b["baseline"]["sourceHash"]

            wo_res = client.post(
                "/api/production/work-orders",
                json={"productItemCode": "PRD-CTRL-01", "qtyPlanned": 5, "dueDate": "2026-12-29"},
            )
            assert wo_res.status_code == 200
            wo_obj = wo_res.json()["wo"]
            assert wo_obj["bomVersion"] >= 1
            assert wo_obj["isBomStale"] is False

            to_ebom = client.post(
                "/api/bom/baselines",
                json={
                    "productItemCode": "PRD-CTRL-01",
                    "viewKind": "EBOM",
                    "baselineLabel": "Rev.F-New",
                    "state": "DRAFT",
                    "occurrences": [{"childItemCode": "RAW-MCU-03", "quantity": 3}],
                },
            ).json()["bundle"]["baseline"]

            eco = client.post(
                "/api/bom/ecos",
                json={
                    "changeKind": "ECO",
                    "title": "Rev.F 양산 적용",
                    "targetItemCode": "PRD-CTRL-01",
                    "fromBaselineId": ebom_b["baseline"]["id"],
                    "toBaselineId": to_ebom["id"],
                    "disposition": "REWORK",
                },
            ).json()["eco"]

            rel = client.post(f"/api/bom/ecos/{eco['id']}/release")
            assert rel.status_code == 200
            assert rel.json()["eco"]["state"] == "RELEASED"

            # Verify fromBaseline became SUPERSEDED & cannot be inline edited
            ov_after = client.get("/api/bom/overview").json()
            ebom_b_after = next(b["baseline"] for b in ov_after["baselines"] if b["baseline"]["id"] == ebom_b["baseline"]["id"])
            assert ebom_b_after["state"] == "SUPERSEDED"
            edit_sup = client.post(
                f"/api/bom/baselines/{ebom_b['baseline']['id']}/lines",
                json={"childItemCode": "RAW-MCU-03", "quantity": 1},
            )
            assert edit_sup.status_code == 400

            # Derived MBOM from ebom_b is flagged stale
            der_after = next(b["baseline"] for b in ov_after["baselines"] if b["baseline"]["id"] == derived_mbom["id"])
            assert der_after["isStale"] is True

            # Open WO pinned to SUPERSEDED MBOM (if its baseline was superseded) -> let's also release an ECO from wo_obj's bomBaselineId to test WO staleness directly
            eco_wo = client.post(
                "/api/bom/ecos",
                json={
                    "changeKind": "ECO",
                    "title": "MBOM 직접 개정",
                    "targetItemCode": "PRD-CTRL-01",
                    "fromBaselineId": wo_obj["bomBaselineId"],
                    "toBaselineId": to_ebom["id"],
                },
            ).json()["eco"]
            assert client.post(f"/api/bom/ecos/{eco_wo['id']}/release").status_code == 200
            prod_ov = client.get("/api/production/overview").json()
            wo_after = next(w for w in prod_ov["workOrders"] if w["id"] == wo_obj["id"])
            assert wo_after["isBomStale"] is True

            # Product item rev_label updated to Rev.F-New
            mdm_ov = client.get("/api/mdm/summary").json()
            prd_item = next(i for i in mdm_ov["items"] if i["itemCode"] == "PRD-CTRL-01")
            assert prd_item["revLabel"] == "Rev.F-New"

            # 4. TechMentor Idempotent BOM Sync + Handoff auto-creates ECO & real SafetyEvidence
            secret = "tm-int-secret"
            assert client.put("/api/plm/binding", json={"sharedSecret": secret, "enabled": True}).status_code == 200
            sync_payload = {
                "direction": "INBOUND",
                "payload": {
                    "productItemCode": "PRD-CTRL-01",
                    "viewKind": "EBOM",
                    "baselineLabel": "Rev.G-TM",
                    "techmentorBaselineId": "TM-IDEM-01",
                    "occurrences": [{"childItemCode": "RAW-MCU-03", "quantity": 2}],
                },
            }
            raw_sync = json.dumps(sync_payload).encode("utf-8")
            s1 = client.post("/api/plm/bom-sync", content=raw_sync, headers={"Content-Type": "application/json", "X-TechMentor-Signature": sign_plm_payload(secret, raw_sync)})
            assert s1.status_code == 200 and s1.json()["alreadySynced"] is False
            s2 = client.post("/api/plm/bom-sync", content=raw_sync, headers={"Content-Type": "application/json", "X-TechMentor-Signature": sign_plm_payload(secret, raw_sync)})
            assert s2.status_code == 200 and s2.json()["alreadySynced"] is True

            handoff = {
                "external_case_id": "TM-PKG-555",
                "blueprint_code": "ENG-02",
                "title": "[TM] 전원 커넥터 개정",
                "targetItemCode": "PRD-CTRL-01",
                "disposition": "SCRAP",
                "facts": {"estCostDeltaKrw": 12500},
                "manifest_hash": "b" * 64,
                "completed_nodes": ["review_1", "erp_inv", "erp_prod", "erp_purch", "erp_cost", "ccb"],
            }
            raw_h = json.dumps(handoff).encode("utf-8")
            h1 = client.post("/api/plm/handoff", content=raw_h, headers={"Content-Type": "application/json", "X-TechMentor-Signature": sign_plm_payload(secret, raw_h)})
            assert h1.status_code == 200
            cid = h1.json()["case"]["id"]
            eng_with_tm = client.get("/api/bom/overview").json()
            assert any(e["techmentorPackageId"] == "TM-PKG-555" for e in eng_with_tm["ecos"])

            # Complete final approval node -> SafetyEvidence outbox must carry real policy="SCRAP" & costDelta=12500
            cur_case = client.get(f"/api/workflow/cases/{cid}").json()["case"]
            app_node = next(n for n in cur_case["nodes"] if n["key"] == "approval")
            act = client.post(f"/api/workflow/cases/{cid}/tasks/{app_node['taskId']}/action", json={"action": "APPROVE"})
            assert act.status_code == 200
            from app.database import get_session_factory
            from app.models import ErpPlmSyncOutbox

            with get_session_factory()() as db:
                ev = db.query(ErpPlmSyncOutbox).filter(ErpPlmSyncOutbox.event_type == "ECO_SAFETY_EVIDENCE", ErpPlmSyncOutbox.entity_id == cid).first()
                assert ev is not None
                assert ev.payload_json["disposition_summary"]["policy"] == "SCRAP"
                assert ev.payload_json["disposition_summary"]["estimatedCostDeltaKrw"] == 12500.0
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_traceability_quarantine_stock_ledger_and_security_hardening(monkeypatch):
    """Verify DocFlow ref_doc_id, negative ADJUST sign, WH-QUAR exclusion, MDM 409, monotonic numbering, AS lineage, and RBAC/period lock."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Negative ADJUST decreases monthly stock ledger instead of adding
            adj = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "ADJUST",
                    "txnDate": "2026-12-15",
                    "itemCode": "PKG-BOX-05",
                    "warehouseCode": "WH-FG",
                    "lotNo": "LOT-202612-PKG1",
                    "qty": -20,
                    "note": "실사 손실 차감",
                },
            )
            assert adj.status_code == 200
            mledger = client.get("/api/inventory/monthly-ledger?periodYm=2026-12").json()
            pkg_row = next(r for r in mledger["rows"] if r["itemCode"] == "PKG-BOX-05")
            assert pkg_row["outQty"] >= 20.0
            assert pkg_row["closingQty"] == 400.0

            # 2. WH-QUAR stock cannot be shipped or issued normally, and is excluded from availableQty
            q_rec = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "RECEIPT",
                    "txnDate": "2026-12-15",
                    "itemCode": "PKG-BOX-05",
                    "warehouseCode": "WH-QUAR",
                    "lotNo": "LOT-QUAR-99",
                    "qty": 50,
                },
            )
            assert q_rec.status_code == 200
            bad_quar_issue = client.post(
                "/api/inventory/txns",
                json={
                    "txnType": "ISSUE",
                    "txnDate": "2026-12-15",
                    "itemCode": "PKG-BOX-05",
                    "warehouseCode": "WH-QUAR",
                    "lotNo": "LOT-QUAR-99",
                    "qty": 5,
                },
            )
            assert bad_quar_issue.status_code == 400
            inv_ov = client.get("/api/inventory/overview").json()
            pkg_sum = next(i for i in inv_ov["itemSummary"] if i["itemCode"] == "PKG-BOX-05")
            assert pkg_sum["qtyQuarantine"] >= 50.0
            assert pkg_sum["availableQty"] == 400.0

            # 3. Document Flow ref_doc_id matching on live SO + Shipment & seeded WO-2026-001 (QC inspection)
            so_live = client.post(
                "/api/sales/orders",
                json={
                    "partnerCode": "CUS-001",
                    "dueDate": "2026-12-28",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 2, "unitPrice": 480000}],
                },
            ).json()["so"]
            ship_res = client.post(f"/api/sales/orders/{so_live['id']}/ship", json={"shipDate": "2026-12-15"})
            assert ship_res.status_code == 200
            fl_so = client.get(f"/api/erp/document-flow/SO/{so_live['id']}").json()
            stages_so = [s["stage"] for s in fl_so["steps"]]
            assert "출하 (Shipment)" in stages_so

            prd_ov = client.get("/api/production/overview").json()
            wo1 = next(w for w in prd_ov["workOrders"] if w["woNo"] == "WO-2026-001")
            fl_wo = client.get(f"/api/erp/document-flow/WO/{wo1['id']}").json()
            stages_wo = [s["stage"] for s in fl_wo["steps"]]
            assert any("품질검사" in st for st in stages_wo)

            # ECO doc flow works too
            eng_ov = client.get("/api/bom/overview").json()
            if eng_ov["ecos"]:
                fl_eco = client.get(f"/api/erp/document-flow/ECO/{eng_ov['ecos'][0]['id']}")
                assert fl_eco.status_code == 200

            # 4. MDM Delete / Code-rename protection -> 409 Conflict for referenced item/partner
            mdm_ov = client.get("/api/mdm/summary").json()
            prd_item = next(i for i in mdm_ov["items"] if i["itemCode"] == "PRD-CTRL-01")
            cus_ptn = next(p for p in mdm_ov["partners"] if p["partnerCode"] == "CUS-001")
            assert client.delete(f"/api/mdm/items/{prd_item['id']}").status_code == 409
            assert client.delete(f"/api/mdm/partners/{cus_ptn['id']}").status_code == 409

            # 5. Monotonic next_doc_no after delete
            s_new1 = client.post("/api/sales/orders", json={"partnerCode": "CUS-001", "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 1}]}).json()["so"]
            s_new2 = client.post("/api/sales/orders", json={"partnerCode": "CUS-001", "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 1}]}).json()["so"]
            assert client.delete(f"/api/sales/orders/{s_new2['id']}").status_code == 200
            s_new3 = client.post("/api/sales/orders", json={"partnerCode": "CUS-001", "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 1}]}).json()["so"]
            assert s_new3["soNo"] > s_new1["soNo"]
            assert s_new3["soNo"] > s_new2["soNo"]

            # 6. AS S-BOM lineage & real serial timeline
            as_reg = client.post(
                "/api/as/assets",
                json={
                    "serialNo": "SN-LINEAGE-01",
                    "productItemCode": "PRD-CTRL-01",
                    "partnerCode": "CUS-001",
                    "woNo": "WO-2026-001",
                },
            )
            assert as_reg.status_code == 200
            asset_obj = as_reg.json()["asset"]
            assert asset_obj["woNo"] == "WO-2026-001"
            assert asset_obj["sbomBaselineId"] or asset_obj["bomVersion"] >= 1
            tl_res = client.get("/api/as/serials/SN-LINEAGE-01/timeline")
            assert tl_res.status_code == 200
            tl = tl_res.json()
            assert tl["asset"]["woNo"] == "WO-2026-001"
            assert any(e["code"] == "WO-2026-001" for e in tl["events"])

            # 7. Period lock enforced on /api/ledger/import-csv and AR payment
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-06", "locked": True}).status_code == 200
            imp_locked = client.post(
                "/api/ledger/import-csv",
                json={"sourceType": "BANK", "csvText": "거래일자,적요,거래처,출금액\n2026-06-10,테스트송금,테스트사,50000\n"},
            )
            assert imp_locked.status_code == 409
            pay_locked = client.post(
                f"/api/sales/orders/{s_new1['id']}/payments",
                json={"payDate": "2026-06-15", "amountKrw": 100000},
            )
            assert pay_locked.status_code == 409

            # 8. RBAC: non-admin user with mdm_view cannot see auditLogs in AI chat, and without purch_view gets 403 on PO doc-flow
            u_res = client.post(
                "/api/auth/users",
                json={
                    "email": "mdm_only_audit@jeolsemiein.local",
                    "name": "기준정보담당",
                    "password": "Password123!",
                    "role": "자재·구매담당",
                    "kind": "사내",
                    "accessLevel": "USER",
                    "permissions": ["dashboard", "ai_chat", "mdm_view", "sales_view"],
                },
            )
            assert u_res.status_code == 200
            client.post("/api/auth/logout")
            assert client.post("/api/auth/login", json={"email": "mdm_only_audit@jeolsemiein.local", "password": "Password123!"}).status_code == 200

            ai_au = client.post("/api/ai/chat", json={"question": "최근 감사로그 내역 보여줘", "context": {}}).json()
            assert "auditLogs" not in ai_au.get("erpData", {})

            po1_id = client.get("/api/purchasing/overview")
            assert po1_id.status_code == 403
            po_flow_403 = client.get("/api/erp/document-flow/PO/PO-2026-001")
            assert po_flow_403.status_code == 403
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
