"""Phase 5 E2E Integration Tests: PLM <-> BOM <-> Sales <-> MRP <-> Purchasing <-> Production <-> AS <-> Quality <-> Ledger."""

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


def test_phase5_full_closed_loop_plm_to_ledger_and_backup_security(monkeypatch):
    """Verify full closed loop across all 8 ERP modules, Single Posting ledger, Ops Summary RBAC, and Backup redaction."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # Configure secrets to ensure backup snapshot NEVER leaks them
            secret_token = "SUPER-SECRET-PLM-HMAC-999"
            ai_secret = "AIzaSySecretKeyLeakCheck12345"
            assert client.put("/api/plm/binding", json={"sharedSecret": secret_token, "enabled": True}).status_code == 200
            assert client.put("/api/settings/ai", json={"provider": "gemini", "keys": {"gemini": ai_secret}}).status_code == 200

            # 1. TechMentor PLM Inbound BOM Sync -> Derive MBOM -> ECO Release (Outbox)
            inbound_body = json.dumps(
                {
                    "direction": "INBOUND",
                    "payload": {
                        "productItemCode": "PRD-CTRL-01",
                        "viewKind": "EBOM",
                        "baselineLabel": "Rev.E-ClosedLoop",
                        "techmentorBaselineId": "TM-BL-E2E-1",
                        "occurrences": [
                            {"childItemCode": "RAW-MCU-03", "quantity": 2},
                            {"childItemCode": "RAW-HSG-04", "quantity": 1},
                        ],
                    },
                }
            ).encode("utf-8")
            pull = client.post(
                "/api/plm/bom-sync",
                content=inbound_body,
                headers={"Content-Type": "application/json", "X-TechMentor-Signature": sign_plm_payload(secret_token, inbound_body)},
            )
            assert pull.status_code == 200
            ebom_id = pull.json()["bundle"]["baseline"]["id"]

            der = client.post(
                f"/api/bom/baselines/{ebom_id}/derive",
                json={
                    "viewKind": "MBOM",
                    "variantKey": "E2E-LINE",
                    "baselineLabel": "Rev.E-MBOM",
                    "viewOnlyItems": [{"childItemCode": "PKG-BOX-05", "quantity": 1}],
                },
            )
            assert der.status_code == 200

            eco_res = client.post(
                "/api/bom/ecos",
                json={
                    "changeKind": "ECO",
                    "title": "E2E 폐루프 설계변경 배포",
                    "targetItemCode": "RAW-MCU-03",
                    "toBaselineId": ebom_id,
                    "disposition": "USE_UP",
                    "effectivityMode": "DATE",
                    "effectivityValue": "2026-12-15",
                },
            )
            assert eco_res.status_code == 200
            assert client.post(f"/api/bom/ecos/{eco_res.json()['eco']['id']}/release").status_code == 200

            # 2. Sales Quote -> SO -> MRP Check -> Purchasing PO -> GR -> 3-Way Match (+1 purchase ledger row)
            qt = client.post(
                "/api/sales/quotes",
                json={
                    "partnerCode": "CUS-001",
                    "lines": [{"itemCode": "PRD-CTRL-01", "qty": 5, "unitPrice": 500_000}],
                },
            )
            assert qt.status_code == 200
            so_res = client.post("/api/sales/orders", json={"quoteId": qt.json()["quote"]["id"]})
            assert so_res.status_code == 200
            so = so_res.json()["so"]

            assert client.get("/api/production/mrp").status_code == 200

            ledger_cnt_0 = len(client.get("/api/bootstrap").json()["ledgerRows"])
            po_res = client.post(
                "/api/purchasing/pos",
                json={
                    "partnerCode": "SUP-001",
                    "lines": [{"itemCode": "RAW-MCU-03", "qtyOrdered": 20, "unitPrice": 18_500}],
                },
            )
            assert po_res.status_code == 200
            po_id = po_res.json()["po"]["id"]
            assert (
                client.post(f"/api/purchasing/pos/{po_id}/receive", json={"receiptDate": "2026-12-15", "warehouseCode": "WH-RAW"}).status_code
                == 200
            )
            m3 = client.post(
                f"/api/purchasing/pos/{po_id}/match-invoice",
                json={"invoiceDate": "2026-12-15", "invoiceSupplyAmt": 370_000, "invoiceVatAmt": 37_000},
            )
            assert m3.status_code == 200 and m3.json()["matched"] is True
            ledger_cnt_1 = len(client.get("/api/bootstrap").json()["ledgerRows"])
            assert ledger_cnt_1 == ledger_cnt_0 + 1

            # 3. Production WO -> Issue Materials -> MES Report -> Complete -> Ship SO -> Bill SO (+1 sales ledger row) -> AR Pay (CLOSED)
            wo = client.post(
                "/api/production/work-orders",
                json={"productItemCode": "PRD-CTRL-01", "qtyPlanned": 5, "soId": so["id"], "dueDate": "2026-12-20"},
            )
            assert wo.status_code == 200
            wo_id = wo.json()["wo"]["id"]
            assert client.post(f"/api/production/work-orders/{wo_id}/issue-materials", json={"issueDate": "2026-12-15"}).status_code == 200
            assert (
                client.post(
                    f"/api/production/work-orders/{wo_id}/mes-report",
                    json={"workCenterCode": "WC-ASM", "qtyGood": 5, "qtyScrap": 0, "runHours": 2.0},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/production/work-orders/{wo_id}/complete",
                    json={"completeDate": "2026-12-15", "qtyGood": 5, "warehouseCode": "WH-FG"},
                ).status_code
                == 200
            )

            assert client.post(f"/api/sales/orders/{so['id']}/ship", json={"shipDate": "2026-12-15"}).status_code == 200
            sbill = client.post(f"/api/sales/orders/{so['id']}/bill", json={"billDate": "2026-12-15"})
            assert sbill.status_code == 200 and sbill.json()["billed"] is True
            ledger_cnt_2 = len(client.get("/api/bootstrap").json()["ledgerRows"])
            assert ledger_cnt_2 == ledger_cnt_1 + 1

            pay = client.post(
                f"/api/sales/orders/{so['id']}/payments",
                json={"payDate": "2026-12-15", "amountKrw": so["totalKrw"]},
            )
            assert pay.status_code == 200 and pay.json()["so"]["state"] == "CLOSED"

            # 4. AS Serial -> RMA -> S-BOM Repair -> Quality NCR -> CAPA 8D -> Engineering ECR Loop
            assert (
                client.post(
                    "/api/as/assets",
                    json={"serialNo": "SN-E2E-01", "productItemCode": "PRD-CTRL-01", "partnerCode": "CUS-001", "warrantyUntil": "2027-12-31"},
                ).status_code
                == 200
            )
            rma = client.post("/api/as/tickets", json={"serialNo": "SN-E2E-01", "symptom": "E2E 전원 모듈 점검"})
            assert rma.status_code == 200
            tkt_id = rma.json()["ticket"]["id"]
            assert (
                client.post(
                    f"/api/as/tickets/{tkt_id}/repair",
                    json={"issueDate": "2026-12-15", "itemCode": "SVC-KIT-06", "qty": 1},
                ).status_code
                == 200
            )
            esc_ncr = client.post(f"/api/as/tickets/{tkt_id}/escalate-ncr", json={"severity": "MAJOR"})
            assert esc_ncr.status_code == 200
            ncr_id = esc_ncr.json()["ncrId"]
            assert client.post(f"/api/quality/ncrs/{ncr_id}/capa", json={"rootCauseD4": "E2E 원인"}).status_code == 200
            esc_ecr = client.post(f"/api/quality/ncrs/{ncr_id}/escalate-ecr")
            assert esc_ecr.status_code == 200 and esc_ecr.json()["ecoNo"].startswith("ECR-")

            # 5. Unified Ops Summary & DB Backup Snapshot + Secret Redaction Audit
            ops = client.get("/api/erp/ops-summary")
            assert ops.status_code == 200
            ops_json = ops.json()
            for key in ("workflow", "sales", "engineering", "production", "purchasing", "inventory", "quality", "as", "plmSync"):
                assert key in ops_json

            bak = client.get("/api/backup/export")
            assert bak.status_code == 200
            bak_text = bak.text
            assert secret_token not in bak_text
            assert ai_secret not in bak_text
            bak_json = bak.json()
            assert "erpSnapshot" in bak_json
            assert bak_json["erpSnapshot"]["counts"]["ecos"] >= 3
            assert bak_json["erpSnapshot"]["counts"]["asTickets"] >= 3

            # Restricted user ops-summary hides modules without permission
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "readonly.e2e@jeolsemiein.local",
                        "name": "제한사용자",
                        "role": "경리담당",
                        "password": "userpass2026!",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "sales_view"],
                    },
                ).status_code
                == 200
            )
            client.post("/api/auth/logout")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "readonly.e2e@jeolsemiein.local", "password": "userpass2026!"},
                ).status_code
                == 200
            )
            restricted_ops = client.get("/api/erp/ops-summary").json()
            assert "sales" in restricted_ops
            assert "quality" not in restricted_ops
            assert "engineering" not in restricted_ops
            assert client.get("/api/backup/export").status_code == 403
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
