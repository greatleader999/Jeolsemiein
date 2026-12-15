"""Phase 1 tests: MDM, Period Close Lock, DAG Workflow & Bottleneck Radar, and TechMentor PLM Bridge."""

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


def test_phase1_mdm_crud_and_period_close_lock(monkeypatch):
    """Verify MDM item/partner/currency CRUD and 409 period lock enforcement on tx_ledger."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )

            summary = client.get("/api/mdm/summary")
            assert summary.status_code == 200
            data = summary.json()
            assert len(data["items"]) >= 6
            assert len(data["partners"]) >= 4
            assert any(c["currency"] == "USD" for c in data["currencies"])

            # Create & delete MDM item
            item_res = client.post(
                "/api/mdm/items",
                json={
                    "itemCode": "RAW-CAP-99",
                    "name": "고내압 필름 콘덴서",
                    "itemType": "RAW",
                    "uom": "EA",
                    "standardCost": 1800,
                    "techmentorPartId": "TM-PART-9999",
                },
            )
            assert item_res.status_code == 200
            item_id = item_res.json()["item"]["id"]
            assert client.delete(f"/api/mdm/items/{item_id}").status_code == 200

            # Lock 2026-11 period -> posting ledger to 2026-11 returns 409; unlocked month succeeds; unlock restores
            lock_res = client.post(
                "/api/mdm/period-locks",
                json={"periodYm": "2026-11", "locked": True, "note": "11월 부가세·원가 마감"},
            )
            assert lock_res.status_code == 200
            assert lock_res.json()["periodLock"]["locked"] is True

            blocked = client.post(
                "/api/ledger",
                json={
                    "date": "2026-11-15",
                    "evidence": "전자세금계산서",
                    "type": "비용",
                    "vendor": "마감테스트상사",
                    "supply": 100000,
                    "vat": 10000,
                },
            )
            assert blocked.status_code == 409

            unlock_res = client.post(
                "/api/mdm/period-locks",
                json={"periodYm": "2026-11", "locked": False, "note": "잠금 해제"},
            )
            assert unlock_res.status_code == 200
            allowed = client.post(
                "/api/ledger",
                json={
                    "date": "2026-11-15",
                    "evidence": "전자세금계산서",
                    "type": "비용",
                    "vendor": "해제후거래처",
                    "supply": 100000,
                    "vat": 10000,
                },
            )
            assert allowed.status_code == 200
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_phase1_workflow_dag_bottleneck_and_resubmit(monkeypatch):
    """Verify seeded bottleneck radar, DAG unlocking, HOLD/RESUME, REJECT -> REWORK -> RESUBMIT -> SUCCEEDED."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )

            radar = client.get("/api/workflow/radar")
            assert radar.status_code == 200
            rdata = radar.json()
            assert rdata["kpis"]["bottleneckCases"] >= 1
            assert len(rdata["blueprints"]) >= 12

            # Seeded ENG-02 ECO case has OVERDUE + STRAGGLER bottleneck on erp_purch
            eco_case = next(c for c in rdata["cases"] if c["blueprintCode"] == "ENG-02")
            assert eco_case["hasBottleneck"] is True
            purch_node = next(n for n in eco_case["nodes"] if n["key"] == "erp_purch")
            assert "OVERDUE" in purch_node["bottleneckReasons"]
            assert "STRAGGLER" in purch_node["bottleneckReasons"]
            assert purch_node["visualState"] == "BOTTLENECK"

            # Create a fresh ENG-01 ECR case -> parallel review_1/review_2/review_3 -> HOLD/RESUME -> REJECT -> RESUBMIT -> complete
            created = client.post(
                "/api/workflow/cases",
                json={
                    "blueprintCode": "ENG-01",
                    "title": "방열판 알루미늄 두께 개선 ECR",
                    "priority": "HIGH",
                    "body": "발열 테스트 기준 방열핀 +0.5mm 변경 요청",
                },
            )
            assert created.status_code == 200
            c = created.json()["case"]
            cid = c["id"]
            r1 = next(n for n in c["nodes"] if n["key"] == "review_1")
            r2 = next(n for n in c["nodes"] if n["key"] == "review_2")
            r3 = next(n for n in c["nodes"] if n["key"] == "review_3")
            assert r1["state"] == "PENDING" and r2["state"] == "PENDING" and r3["state"] == "PENDING"

            # HOLD -> RESUME -> APPROVE review_1 & review_3
            assert (
                client.post(
                    f"/api/workflow/cases/{cid}/tasks/{r1['taskId']}/action",
                    json={"action": "HOLD", "comment": "도면 검토 대기", "expectedVersion": 1},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/workflow/cases/{cid}/tasks/{r1['taskId']}/action",
                    json={"action": "RESUME", "comment": "재개"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/workflow/cases/{cid}/tasks/{r1['taskId']}/action",
                    json={"action": "APPROVE", "comment": "설계 OK"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/workflow/cases/{cid}/tasks/{r3['taskId']}/action",
                    json={"action": "APPROVE", "comment": "생산 OK"},
                ).status_code
                == 200
            )

            # Reject review_2 -> REWORK
            rej = client.post(
                f"/api/workflow/cases/{cid}/tasks/{r2['taskId']}/action",
                json={"action": "REJECT", "comment": "열충격 시험서 추가 필요"},
            )
            assert rej.status_code == 200
            assert rej.json()["case"]["state"] == "REWORK"

            # Resubmit with ONLY_REJECTORS -> review_1 & review_3 stay APPROVED, review_2 resets to PENDING
            resub = client.post(
                f"/api/workflow/cases/{cid}/resubmit",
                json={"strategy": "ONLY_REJECTORS", "body": "열충격 시험 결과 첨부 완료"},
            )
            assert resub.status_code == 200
            rc = resub.json()["case"]
            assert rc["cycle"] == 2
            assert rc["state"] == "ACTIVE"
            rc_nodes = {n["key"]: n for n in rc["nodes"]}
            assert rc_nodes["review_1"]["state"] == "APPROVED"
            assert rc_nodes["review_3"]["state"] == "APPROVED"
            assert rc_nodes["review_2"]["state"] == "PENDING"

            # Approve review_2 -> approval unlocks -> approve approval -> SUCCEEDED + reference CC becomes REFERENCE
            after_r2 = client.post(
                f"/api/workflow/cases/{cid}/tasks/{rc_nodes['review_2']['taskId']}/action",
                json={"action": "APPROVE", "comment": "시험 통과"},
            ).json()["case"]
            app_node = next(n for n in after_r2["nodes"] if n["key"] == "approval")
            assert app_node["state"] == "PENDING"

            done_case = client.post(
                f"/api/workflow/cases/{cid}/tasks/{app_node['taskId']}/action",
                json={"action": "APPROVE", "comment": "최종 승인"},
            ).json()["case"]
            assert done_case["state"] == "SUCCEEDED"
            cc_node = next(n for n in done_case["nodes"] if n["key"] == "reference")
            assert cc_node["state"] == "REFERENCE"

            # JeolseAI live workflowBottlenecks check
            ai_ans = client.post("/api/ai/chat", json={"question": "현재 병목인 워크플로우 알려줘"})
            assert ai_ans.status_code == 200
            assert "병목 감지 케이스" in ai_ans.json()["answer"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_phase1_techmentor_hmac_handoff_idempotency_and_safety_evidence_outbox(monkeypatch):
    """Verify HMAC-signed TechMentor ECO handoff, idempotent replay, and SafetyEvidence outbox callback."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )

            # Configure TechMentor binding + shared secret
            bind = client.put(
                "/api/plm/binding",
                json={
                    "baseUrl": "http://localhost:8001",
                    "ownerTenantId": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                    "technicalFieldId": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                    "collectionId": "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
                    "packageScopeKey": "core:",
                    "sharedSecret": "tm-erp-hmac-secret-2026",
                    "enabled": True,
                },
            )
            assert bind.status_code == 200
            assert bind.json()["binding"]["hasSharedSecret"] is True

            # Simulate incoming S2S signed ECO handoff from TechMentor (as external service without session cookie)
            client.post("/api/auth/logout")
            payload = {
                "external_case_id": "TM-ECO-S2S-777",
                "blueprint_code": "ENG-02",
                "title": "[TechMentor ECO-777] 메인보드 커넥터 변경",
                "manifest_hash": "a" * 64,
                "completed_nodes": ["review_1"],
                "facts": {"disposition": "USE_UP", "bom_diff": {"added": 1, "removed": 1}},
            }
            raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

            # Bad signature -> 403
            bad_sig = client.post(
                "/api/plm/handoff",
                content=raw_bytes,
                headers={"Content-Type": "application/json", "X-TechMentor-Signature": "sha256=deadbeef"},
            )
            assert bad_sig.status_code == 403

            # Valid signature -> 200 & created=True; Replay -> idempotent created=False
            sig = sign_plm_payload("tm-erp-hmac-secret-2026", raw_bytes)
            ok1 = client.post(
                "/api/plm/handoff",
                content=raw_bytes,
                headers={"Content-Type": "application/json", "X-TechMentor-Signature": sig},
            )
            assert ok1.status_code == 200
            assert ok1.json()["created"] is True
            case_obj = ok1.json()["case"]
            cid = case_obj["id"]

            ok2 = client.post(
                "/api/plm/handoff",
                content=raw_bytes,
                headers={"Content-Type": "application/json", "X-TechMentor-Signature": sig},
            )
            assert ok2.status_code == 200
            assert ok2.json()["created"] is False
            assert ok2.json()["case"]["id"] == cid

            # Log back in as admin, approve all ERP parallel nodes -> CCB -> approval -> Verify SafetyEvidence Outbox queued!
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
                ).status_code
                == 200
            )
            for key in ("erp_inv", "erp_prod", "erp_purch", "erp_cost", "ccb", "approval"):
                cur_case = client.get(f"/api/workflow/cases/{cid}").json()["case"]
                t = next(n for n in cur_case["nodes"] if n["key"] == key)
                assert t["state"] == "PENDING"
                res = client.post(
                    f"/api/workflow/cases/{cid}/tasks/{t['taskId']}/action",
                    json={"action": "APPROVE", "comment": f"{key} 완료"},
                )
                assert res.status_code == 200

            final_case = client.get(f"/api/workflow/cases/{cid}").json()["case"]
            assert final_case["state"] == "SUCCEEDED"

            plm_status = client.get("/api/plm/status").json()
            outbox_events = plm_status["outbox"]
            assert any(ev["direction"] == "OUTBOUND" and ev["eventType"] == "ECO_SAFETY_EVIDENCE" and ev["entityId"] == cid for ev in outbox_events)
            assert any(ev["direction"] == "INBOUND" and ev["eventType"] == "ECO_HANDOFF" and ev["entityId"] == cid for ev in outbox_events)
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
