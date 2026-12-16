"""Sprint 3-5 tests: BOM Inline Edit & CSV/XLSX Import, Production Gantt/CRP & Subcontracting, QC LSL/USL Pareto Cpk, AS PM & Serial Timeline."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook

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


def test_sprint35_bom_prod_qc_as_and_jeolse_ai(monkeypatch):
    """End-to-end verification of Sprint 3-5 Engineering BOM, Production CRP/Subcontract, QC SPC/Pareto, AS PM/Timeline & AI."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) BOM: RELEASED blocked -> clone-draft -> inline add/patch/delete -> CSV export -> XLSX import
            eng_ov = client.get("/api/bom/overview").json()
            rel_bundle = next(b for b in eng_ov["baselines"] if b["baseline"]["state"] == "RELEASED")
            rel_id = rel_bundle["baseline"]["id"]

            blk = client.post(
                f"/api/bom/baselines/{rel_id}/lines",
                json={"childItemCode": "PKG-BOX-05", "quantity": 1},
            )
            assert blk.status_code == 400

            cl = client.post(f"/api/bom/baselines/{rel_id}/clone-draft", json={"label": "Rev.C-DRAFT"})
            assert cl.status_code == 200
            draft_bundle = cl.json()
            assert draft_bundle["baseline"]["state"] == "DRAFT"
            draft_id = draft_bundle["baseline"]["id"]
            base_cost = draft_bundle["totalStandardCost"]

            add_ln = client.post(
                f"/api/bom/baselines/{draft_id}/lines",
                json={"childItemCode": "PKG-BOX-05", "quantity": 2, "positionNo": 80},
            )
            assert add_ln.status_code == 200
            assert add_ln.json()["totalStandardCost"] > base_cost
            new_occ = next(r for r in add_ln.json()["tree"] if r["childItemCode"] == "PKG-BOX-05" and r["positionNo"] == 80)

            upd_ln = client.patch(
                f"/api/bom/baselines/{draft_id}/lines/{new_occ['id']}",
                json={"quantity": 4},
            )
            assert upd_ln.status_code == 200
            assert upd_ln.json()["totalStandardCost"] > add_ln.json()["totalStandardCost"]

            del_ln = client.delete(f"/api/bom/baselines/{draft_id}/lines/{new_occ['id']}")
            assert del_ln.status_code == 200
            assert abs(del_ln.json()["totalStandardCost"] - base_cost) < 1.0

            csv_res = client.get(f"/api/bom/baselines/{draft_id}/export-csv")
            assert csv_res.status_code == 200
            assert "childItemCode" in csv_res.text

            # Test .xlsx BOM upload
            wb = Workbook()
            ws = wb.active
            ws.append(["childItemCode", "quantity", "positionNo"])
            ws.append(["RAW-HSG-04", 1, 95])
            x_buf = io.BytesIO()
            wb.save(x_buf)
            x_buf.seek(0)
            imp_res = client.post(
                f"/api/bom/baselines/{draft_id}/import",
                files={"file": ("bom_add.xlsx", x_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )
            assert imp_res.status_code == 200
            assert imp_res.json()["importedCount"] == 1

            # 2) Production Gantt/CRP + Subcontracting lifecycle + PeriodLock 409
            crp_res = client.get("/api/production/schedule-crp")
            assert crp_res.status_code == 200
            crp = crp_res.json()
            assert len(crp["workCenters"]) >= 2
            assert len(crp["ganttBars"]) >= 1

            sub_list = client.get("/api/production/subcontracts")
            assert sub_list.status_code == 200
            assert len(sub_list.json()["subcontracts"]) >= 1

            sub_new = client.post(
                "/api/production/subcontracts",
                json={
                    "partnerCode": "SUP-002",
                    "productItemCode": "ASM-PWR-02",
                    "qtyOrdered": 2,
                    "unitFeeKrw": 15000,
                    "orderDate": "2026-12-16",
                    "dueDate": "2026-12-26",
                },
            )
            assert sub_new.status_code == 200
            sub_id = sub_new.json()["subcontract"]["id"]

            # Lock 2026-10 and verify PeriodLock 409 on subcontract issue
            lk = client.post("/api/mdm/period-locks", json={"periodYm": "2026-10", "locked": True, "note": "외주 잠금"})
            assert lk.status_code == 200
            blk_sub = client.post(
                f"/api/production/subcontracts/{sub_id}/issue-materials",
                json={"issueDate": "2026-10-15"},
            )
            assert blk_sub.status_code == 409

            iss_ok = client.post(
                f"/api/production/subcontracts/{sub_id}/issue-materials",
                json={"issueDate": "2026-12-16"},
            )
            assert iss_ok.status_code == 200
            assert iss_ok.json()["subcontract"]["state"] == "ISSUED"

            cmp_ok = client.post(
                f"/api/production/subcontracts/{sub_id}/complete",
                json={"receivedDate": "2026-12-16", "qtyReceived": 2},
            )
            assert cmp_ok.status_code == 200
            assert cmp_ok.json()["subcontract"]["state"] == "COMPLETED"
            assert cmp_ok.json()["subcontract"]["linkedTxId"].startswith("TXSUB-")

            # 3) Quality Inspection Specs (LSL/USL), Pareto & Cpk
            an_res = client.get("/api/quality/analytics")
            assert an_res.status_code == 200
            an = an_res.json()
            assert an["kpis"]["specCount"] >= 3
            assert any(s["grade"] == "우수" for s in an["specs"])
            assert any(s["cpk"] < 1.0 for s in an["specs"])
            if an["pareto"]:
                assert an["pareto"][-1]["cumulativePct"] == 100.0

            sp_new = client.post(
                "/api/quality/specs",
                json={
                    "specCode": "SPEC-099",
                    "itemCode": "PRD-CTRL-01",
                    "checkItem": "절연 내압 테스트",
                    "lsl": 9.0,
                    "usl": 11.0,
                    "unit": "MΩ",
                },
            )
            assert sp_new.status_code == 200
            sp_id = sp_new.json()["spec"]["id"]

            sp_meas = client.post(
                f"/api/quality/specs/{sp_id}/measurements",
                json={"values": [9.98, 10.01, 10.02, 9.99, 10.00]},
            )
            assert sp_meas.status_code == 200
            assert sp_meas.json()["spec"]["cpk"] >= 1.33

            sp_del = client.delete(f"/api/quality/specs/{sp_id}")
            assert sp_del.status_code == 200

            # 4) AS Preventive Maintenance & Serial Full Lifecycle Timeline
            pm_list = client.get("/api/as/pm-schedules")
            assert pm_list.status_code == 200
            assert pm_list.json()["kpis"]["totalCount"] >= 2

            pm_new = client.post(
                "/api/as/pm-schedules",
                json={
                    "serialNo": "SN-0850",
                    "title": "안산 물류센터 연말 예방보전",
                    "cycleDays": 90,
                    "nextDueDate": "2026-12-20",
                    "technician": "이서비스",
                },
            )
            assert pm_new.status_code == 200
            pm_id = pm_new.json()["schedule"]["id"]

            pm_done = client.post(
                f"/api/as/pm-schedules/{pm_id}/complete",
                json={"doneDate": "2026-12-16", "checklistNote": "교체 및 점검 양호"},
            )
            assert pm_done.status_code == 200
            assert pm_done.json()["schedule"]["completedCount"] == 1
            assert pm_done.json()["schedule"]["nextDueDate"] == "2027-03-16"

            tl_res = client.get("/api/as/serials/SN-1001/timeline")
            assert tl_res.status_code == 200
            stages = {ev["stage"] for ev in tl_res.json()["events"]}
            assert "DELIVERY" in stages
            assert "PM" in stages
            assert "AS_RMA" in stages

            # 5) JeolseAI cross-module intelligence for Sprint 3-5
            ai_res = client.post(
                "/api/ai/chat",
                json={"question": "설비부하 CRP, 공정능력 Cpk, 정기점검 PM 현황 알려줘", "context": {}},
            )
            assert ai_res.status_code == 200
            ans = ai_res.json()["answer"]
            assert "설비부하(CRP)" in ans
            assert "Cpk" in ans
            assert "정기점검(PM)" in ans
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
