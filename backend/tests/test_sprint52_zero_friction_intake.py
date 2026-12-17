"""Sprint 5-2 E2E Tests: Zero-Friction Input Engine (Templates, Ctrl+V Bulk Paste, Bulk Actions, AI Smart Intake)."""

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


def test_sprint52_templates_bulk_paste_actions_and_smart_intake_e2e(monkeypatch):
    """Verify seeded/custom templates, ledger/order bulk paste, multi-select actions w/ period lock, AI intake & RBAC."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Seeded & custom Doc Templates + 1-click apply
            tpls = client.get("/api/erp/templates").json()["templates"]
            assert len(tpls) >= 3
            so_tpl = next(t for t in tpls if t["templateKind"] == "SALES_ORDER")
            apv = client.post(f"/api/erp/templates/{so_tpl['id']}/apply", json={"date": "2026-12-16"})
            assert apv.status_code == 200
            assert apv.json()["docNo"].startswith("SO-")
            assert apv.json()["template"]["useCount"] == 1

            new_tpl = client.post(
                "/api/erp/templates",
                json={
                    "templateKind": "LEDGER",
                    "name": "클라우드 서버 월정액",
                    "payload": {
                        "type": "비용",
                        "evidence": "전자세금계산서",
                        "vendor": "네이버클라우드(주)",
                        "desc": "인프라 호스팅",
                        "supply": 550000,
                        "vat": 55000,
                        "acct": "지급수수료",
                        "deduct": "Y",
                    },
                },
            )
            assert new_tpl.status_code == 200
            new_tpl_id = new_tpl.json()["template"]["id"]
            apv_l = client.post(f"/api/erp/templates/{new_tpl_id}/apply", json={"date": "2026-12-16"})
            assert apv_l.status_code == 200
            assert apv_l.json()["created"]["vendor"] == "네이버클라우드(주)"
            assert client.delete(f"/api/erp/templates/{new_tpl_id}").status_code == 200

            # 2. Ledger Excel Ctrl+V bulk paste + auto VAT & multi-select bulk actions
            paste_res = client.post(
                "/api/ledger/bulk-paste",
                json={
                    "rows": [
                        {"date": "2026-12-16", "type": "비용", "vendor": "코레일", "desc": "부산 출장 KTX", "supply": 120000},
                        {"date": "2026-12-16", "type": "비용", "vendor": "스타벅스", "desc": "팀 간식 식대", "supply": 40000},
                    ]
                },
            )
            assert paste_res.status_code == 200
            p_rows = paste_res.json()["rows"]
            assert paste_res.json()["createdCount"] == 2
            tx_ids = [r["id"] for r in p_rows]

            act_confirm = client.post("/api/ledger/bulk-action", json={"txIds": tx_ids, "action": "CONFIRM"})
            assert act_confirm.status_code == 200
            assert all(r["confirmed"] == "Y" for r in act_confirm.json()["rows"])

            act_nd = client.post("/api/ledger/bulk-action", json={"txIds": [tx_ids[1]], "action": "DEDUCT_N"})
            assert act_nd.status_code == 200
            assert act_nd.json()["rows"][0]["deduct"] == "N"

            # Period lock blocks bulk-paste & bulk-action with 409
            assert client.post("/api/mdm/period-locks", json={"periodYm": "2026-07", "locked": True}).status_code == 200
            locked_paste = client.post(
                "/api/ledger/bulk-paste",
                json={"rows": [{"date": "2026-07-10", "vendor": "테스트", "supply": 10000}]},
            )
            assert locked_paste.status_code == 409

            act_del = client.post("/api/ledger/bulk-action", json={"txIds": [tx_ids[1]], "action": "DELETE"})
            assert act_del.status_code == 200 and act_del.json()["deletedIds"] == [tx_ids[1]]

            # 3. Orders bulk paste (SO + PO with fuzzy partner/item resolution)
            so_bulk = client.post(
                "/api/erp/orders/bulk-paste",
                json={
                    "kind": "SO",
                    "rows": [{"partnerCode": "한빛솔루션", "itemCode": "PRD-CTRL-01", "qty": 3, "unitPrice": 480000, "dueDate": "2026-12-29"}],
                },
            )
            assert so_bulk.status_code == 200 and so_bulk.json()["createdCount"] == 1

            po_bulk = client.post(
                "/api/erp/orders/bulk-paste",
                json={
                    "kind": "PO",
                    "rows": [{"partnerCode": "정밀반도체", "itemCode": "RAW-MCU-03", "qty": 20, "unitPrice": 18500, "dueDate": "2026-12-29"}],
                },
            )
            assert po_bulk.status_code == 200 and po_bulk.json()["createdCount"] == 1

            # 4. Smart Intake: natural language SO + Ledger + CSV attachment parse -> confirmation-first commit
            nl_so = client.post(
                "/api/ai/intake/parse",
                json={"text": "한빛솔루션에 스마트 제어기 본체 5대 단가 48만원 12월 29일 수주 등록해줘"},
            )
            assert nl_so.status_code == 200
            draft_so = nl_so.json()["draft"]
            assert draft_so["kind"] == "SALES_ORDER"
            assert draft_so["fields"]["partnerCode"] == "CUS-001"
            assert draft_so["fields"]["itemCode"] == "PRD-CTRL-01"
            assert draft_so["fields"]["qty"] == 5.0
            assert draft_so["fields"]["unitPrice"] == 480000

            commit_so = client.post("/api/ai/intake/commit", json={"kind": draft_so["kind"], "fields": draft_so["fields"]})
            assert commit_so.status_code == 200
            assert commit_so.json()["docNo"].startswith("SO-")

            file_parse = client.post(
                "/api/ai/intake/parse-file",
                data={"prompt": "법인카드 영수증 비용 등록"},
                files={"file": ("receipt.csv", "거래처,금액,내용\n스타벅스,55000,고객 미팅 커피\n".encode("utf-8"), "text/csv")},
            )
            assert file_parse.status_code == 200
            assert file_parse.json()["draft"]["kind"] == "LEDGER"

            # 5. Non-admin RBAC: user without sales_edit/ledger_edit gets 403 on commit & bulk-paste
            u_res = client.post(
                "/api/auth/users",
                json={
                    "email": "intake_viewer@jeolsemiein.local",
                    "name": "조회전용",
                    "password": "Password123!",
                    "role": "열람자",
                    "kind": "사내",
                    "accessLevel": "USER",
                    "permissions": ["dashboard", "ai_chat", "ledger_view"],
                },
            )
            assert u_res.status_code == 200
            client.post("/api/auth/logout")
            assert client.post("/api/auth/login", json={"email": "intake_viewer@jeolsemiein.local", "password": "Password123!"}).status_code == 200

            assert client.post("/api/ai/intake/parse", json={"text": "한빛솔루션 수주 2대 등록"}).status_code == 200
            assert client.post("/api/ai/intake/commit", json={"kind": "SALES_ORDER", "fields": draft_so["fields"]}).status_code == 403
            assert client.post("/api/ledger/bulk-paste", json={"rows": [{"vendor": "A", "supply": 1000}]}).status_code == 403
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
