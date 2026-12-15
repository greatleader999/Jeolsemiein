"""Phase 4 tests: Quality (QM) IQC/IPQC/OQC, NCR, CAPA 8D, Gauge Calibration & AS (CS) Serial/RMA/S-BOM/Billing."""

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


def test_phase4_quality_inspection_ncr_capa_ecr_scrap_and_gauge(monkeypatch):
    """Verify IQC FAIL -> NCR + QUA-02 workflow, CAPA 8D, ECR escalation, SCRAP w/ 409 period lock, and Gauge calibration."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            ov = client.get("/api/quality/overview").json()
            assert ov["kpis"]["overdueGaugeCount"] >= 1
            assert len(ov["ncrs"]) >= 1

            # 1. Fail IQC inspection -> auto-creates NCR + QUA-02 workflow case
            insp = client.post(
                "/api/quality/inspections",
                json={
                    "inspType": "IQC",
                    "itemCode": "RAW-MCU-03",
                    "lotNo": "LOT-202611-MCU1",
                    "sampleQty": 20,
                    "defectQty": 2,
                    "severity": "CRITICAL",
                    "notes": "리드 핀 벤딩 불량",
                },
            )
            assert insp.status_code == 200
            assert insp.json()["inspection"]["result"] == "FAIL"
            ncr_id = insp.json()["inspection"]["ncrId"]
            assert ncr_id

            # 2. Create CAPA 8D -> QUA-03 workflow & close CAPA
            capa_res = client.post(
                f"/api/quality/ncrs/{ncr_id}/capa",
                json={"rootCauseD4": "공급사 트레이 포장 압력 불균일"},
            )
            assert capa_res.status_code == 200
            capa_id = capa_res.json()["capa"]["id"]
            assert capa_res.json()["capa"]["workflowCaseId"]

            patch_capa = client.patch(
                f"/api/quality/capas/{capa_id}",
                json={"verificationD8": "트레이 변경 후 무결점 검증 완료", "state": "CLOSED"},
            )
            assert patch_capa.status_code == 200
            assert patch_capa.json()["capa"]["state"] == "CLOSED"

            # 3. Escalate NCR -> ECR in Phase 2 Engineering + ENG-01 workflow
            ecr_res = client.post(f"/api/quality/ncrs/{ncr_id}/escalate-ecr")
            assert ecr_res.status_code == 200
            assert ecr_res.json()["ecoNo"].startswith("ECR-")
            eng_ov = client.get("/api/bom/overview").json()
            assert any(e["ecoNo"] == ecr_res.json()["ecoNo"] for e in eng_ov["ecos"])

            # 4. Quarantine 2 EA of RAW-MCU-03 in WH-QUAR, verify 409 Period Lock on SCRAP, then SCRAP on unlocked month -> tx_ledger
            assert (
                client.post(
                    "/api/inventory/txns",
                    json={
                        "txnType": "RECEIPT",
                        "txnDate": "2026-12-15",
                        "itemCode": "RAW-MCU-03",
                        "warehouseCode": "WH-QUAR",
                        "lotNo": "LOT-202611-MCU1",
                        "qty": 5,
                        "unitCost": 18500,
                    },
                ).status_code
                == 200
            )
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-07", "locked": True}).status_code == 200
            locked_scrap = client.post(
                f"/api/quality/ncrs/{ncr_id}/dispose",
                json={
                    "disposition": "SCRAP",
                    "scrapDate": "2026-07-10",
                    "warehouseCode": "WH-QUAR",
                    "postScrapToLedger": True,
                },
            )
            assert locked_scrap.status_code == 409

            ok_scrap = client.post(
                f"/api/quality/ncrs/{ncr_id}/dispose",
                json={
                    "disposition": "SCRAP",
                    "scrapDate": "2026-12-15",
                    "warehouseCode": "WH-QUAR",
                    "postScrapToLedger": True,
                },
            )
            assert ok_scrap.status_code == 200
            assert ok_scrap.json()["ncr"]["linkedTxId"].startswith("TXSCRAP-")

            # 5. Calibrate overdue gauge -> status becomes VALID
            overdue_g = next(g for g in ov["gauges"] if g["status"] == "OVERDUE")
            cal_res = client.post(
                f"/api/quality/gauges/{overdue_g['id']}/calibrate",
                json={"calibratedDate": "2026-12-15", "nextDueDate": "2027-12-15", "certNo": "KOLAS-2026-OK"},
            )
            assert cal_res.status_code == 200
            assert cal_res.json()["gauge"]["status"] == "VALID"
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_phase4_as_serial_goodwill_sbom_repair_paid_billing_and_rbac(monkeypatch):
    """Verify AS Goodwill AS-01 workflow, Warranty S-BOM repair (WH-AS), Paid Single-Posting Billing dedup, NCR link, and RBAC 403."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            ov = client.get("/api/as/overview").json()
            assert ov["kpis"]["installedAssetCount"] >= 3
            assert any(p["itemCode"] == "SVC-KIT-06" and p["whAsStock"] == 22.0 for p in ov["sbomParts"])

            # 1. Warranty repair on RMA-2026-001 (SN-1001): consumes 1 SVC-KIT-06 from WH-AS, totalChargeKrw == 0
            rma1 = next(t for t in ov["tickets"] if t["ticketNo"] == "RMA-2026-001")
            rep1 = client.post(
                f"/api/as/tickets/{rma1['id']}/repair",
                json={
                    "issueDate": "2026-12-15",
                    "itemCode": "SVC-KIT-06",
                    "qty": 1,
                    "warehouseCode": "WH-AS",
                    "laborFeeKrw": 80000,
                    "diagnosis": "무상 보증 키트 교체 완료",
                },
            )
            assert rep1.status_code == 200
            assert rep1.json()["ticket"]["state"] == "REPAIRED"
            assert rep1.json()["ticket"]["totalChargeKrw"] == 0
            assert rep1.json()["ticket"]["partsCostKrw"] == 105_000

            ov2 = client.get("/api/as/overview").json()
            assert any(p["itemCode"] == "SVC-KIT-06" and p["whAsStock"] == 21.0 for p in ov2["sbomParts"])

            # Escalate RMA-2026-001 to Quality NCR -> QUA-02 workflow
            esc = client.post(f"/api/as/tickets/{rma1['id']}/escalate-ncr", json={"severity": "MAJOR"})
            assert esc.status_code == 200
            assert esc.json()["ncrNo"].startswith("NCR-")

            # 2. Goodwill RMA on expired SN-0850 -> auto-spawns AS-01 workflow
            gw = client.post(
                "/api/as/tickets",
                json={
                    "serialNo": "SN-0850",
                    "warrantyType": "GOODWILL",
                    "symptom": "장기 고객 특별 무상 점검 요청",
                },
            )
            assert gw.status_code == 200
            assert gw.json()["ticket"]["workflowCaseId"]

            # Period Lock 409 check on AS repair
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-06", "locked": True}).status_code == 200
            locked_rep = client.post(
                f"/api/as/tickets/{gw.json()['ticket']['id']}/repair",
                json={"issueDate": "2026-06-15", "itemCode": "SVC-KIT-06", "qty": 1},
            )
            assert locked_rep.status_code == 409

            # 3. Paid AS Billing on RMA-2026-002 (255,000 KRW) -> Single Posting Rule tx_ledger
            rma2 = next(t for t in ov["tickets"] if t["ticketNo"] == "RMA-2026-002")
            before_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])
            bill = client.post(
                f"/api/as/tickets/{rma2['id']}/bill",
                json={"billDate": "2026-12-15", "invoiceNo": "NTS-AS-001"},
            )
            assert bill.status_code == 200
            assert bill.json()["billed"] is True
            assert bill.json()["deduplicated"] is False
            assert bill.json()["ledgerTxId"].startswith("TXAS-")
            after_cnt = len(client.get("/api/bootstrap").json()["ledgerRows"])
            assert after_cnt == before_cnt + 1

            # Calling bill again -> idempotent deduplication
            re_bill = client.post(
                f"/api/as/tickets/{rma2['id']}/bill",
                json={"billDate": "2026-12-15"},
            )
            assert re_bill.status_code == 200
            assert re_bill.json()["deduplicated"] is True
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == after_cnt

            # 4. RBAC: non-admin acc.park@gmail.com gets 200 on overview, 403 on write endpoints
            client.post("/api/auth/logout")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "acc.park@gmail.com", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )
            assert client.get("/api/quality/overview").status_code == 200
            assert client.get("/api/as/overview").status_code == 200
            assert (
                client.post(
                    "/api/quality/inspections",
                    json={"inspType": "IQC", "itemCode": "RAW-MCU-03", "sampleQty": 5, "defectQty": 0},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/as/tickets",
                    json={"serialNo": "SN-1001", "symptom": "권한 테스트"},
                ).status_code
                == 403
            )
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
