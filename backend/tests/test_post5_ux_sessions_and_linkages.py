"""Post-Sprint-5 UX & Cross-Module Linkage E2E Tests (AI Session Auto-Save/Sort, Budget/Project/Overtime Linkages, Notifications & Global Search)."""

from __future__ import annotations

import sys
import time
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


def test_post5_ai_session_autosave_sort_and_broken_linkages_e2e(monkeypatch):
    """Verify server-side AI session auto-persist, desc/asc sort, ledger projectCode/budget, overtime payroll linkage, notifications & global search."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Server-side AI chat auto-saves & appends AiChatSession + sort desc/asc
            c1 = client.post("/api/ai/chat", json={"question": "첫번째 대화 질문입니다"})
            assert c1.status_code == 200
            sid1 = c1.json()["sessionId"]
            assert sid1

            # Follow-up on same sessionId appends messages cleanly
            c1b = client.post("/api/ai/chat", json={"question": "이어서 두번째 질문", "sessionId": sid1})
            assert c1b.status_code == 200
            assert c1b.json()["sessionId"] == sid1
            assert c1b.json()["session"]["messageCount"] == 4

            time.sleep(0.02)
            # Second distinct session (newer)
            c2 = client.post("/api/ai/chat", json={"question": "두번째 새 대화"})
            assert c2.status_code == 200
            sid2 = c2.json()["sessionId"]
            assert sid2 != sid1

            list_desc = client.get("/api/ai/sessions?sort=desc").json()["sessions"]
            assert [s["id"] for s in list_desc[:2]] == [sid2, sid1]

            list_asc = client.get("/api/ai/sessions?sort=asc").json()["sessions"]
            assert [s["id"] for s in list_asc[:2]] == [sid1, sid2]

            # 2. Ledger projectCode persistence + Budget check / block on POST /api/ledger
            prj = client.post(
                "/api/erp/projects",
                json={"name": "연계테스트 프로젝트", "projectType": "INTERNAL", "budgetCostKrw": 1_000_000},
            ).json()["project"]
            prj_code = prj["projectCode"]

            # Create tight budget with blockOverBudget=True
            assert (
                client.post(
                    "/api/erp/budgets",
                    json={
                        "budgetYear": 2026,
                        "dept": "개발팀",
                        "accountCode": "도서인쇄비",
                        "annualBudgetKrw": 50_000,
                        "warnThresholdPct": 80,
                        "blockOverBudget": True,
                    },
                ).status_code
                == 200
            )
            blocked = client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-16",
                    "evidence": "법인카드",
                    "type": "비용",
                    "vendor": "기술서점",
                    "desc": "예산 초과 차단 테스트",
                    "supply": 80_000,
                    "vat": 8_000,
                    "acct": "도서인쇄비",
                    "deduct": "Y",
                    "projectCode": prj_code,
                },
            )
            assert blocked.status_code == 400

            # Normal expense under projectCode feeds Project P&L immediately
            ok_tx = client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-16",
                    "evidence": "법인카드",
                    "type": "비용",
                    "vendor": "부품상사",
                    "desc": "프로젝트 직과 경비",
                    "supply": 120_000,
                    "vat": 12_000,
                    "acct": "소모품비",
                    "deduct": "Y",
                    "projectCode": prj_code,
                },
            )
            assert ok_tx.status_code == 200
            assert ok_tx.json()["row"]["projectCode"] == prj_code
            prj_list = client.get("/api/erp/projects").json()["projects"]
            matched_prj = next(p for p in prj_list if p["projectCode"] == prj_code)
            assert matched_prj["directExpKrw"] >= 120_000

            # 3. Attendance overtime -> Monthly Payroll Ledger Posting linkage
            ot_res = client.post(
                "/api/payroll/attendance",
                json={"workYm": "2026-10", "empId": "EMP002", "workDays": 22, "overtimeHours": 10},
            )
            assert ot_res.status_code == 200
            ot_krw = int(ot_res.json()["overtimePayKrw"])
            assert ot_krw > 0

            post_pay = client.post(
                "/api/payroll/post-ledger",
                json={"year": 2026, "month": 10, "bonusMode": "PROPORTIONAL", "bonusTotal": 0},
            )
            assert post_pay.status_code == 200
            pp_data = post_pay.json()
            assert pp_data["overtimePayKrw"] == ot_krw
            assert pp_data["rows"][0]["supply"] >= ot_krw

            # 4. Unified Notifications include FINANCE_OPS (deficit project / unposted FX)
            notifs = client.get("/api/erp/notifications").json()
            assert "FINANCE_OPS" in notifs["categoryCounts"]
            assert notifs["categoryCounts"]["FINANCE_OPS"] >= 1
            assert any(n["docCode"] == prj_code for n in notifs["notifications"])

            # 5. Global Search (Ctrl+K) indexes Sprint 5-3/5-4 entities (ErpProject / ErpDocDispatchLog)
            search_prj = client.get(f"/api/search?q={prj_code}").json()["results"]
            assert any(r["code"] == prj_code and r["action"]["subTab"] == "PROJECT" for r in search_prj)

            disp = client.post(
                "/api/erp/doc-dispatch",
                json={"docType": "SO", "docNo": "SO-2026-002", "channel": "MANUAL_PDF_COPY"},
            ).json()["item"]
            search_dsp = client.get(f"/api/search?q={disp['dispatchNo']}").json()["results"]
            assert any(r["code"] == disp["dispatchNo"] and r["action"]["subTab"] == "CLOSING" for r in search_dsp)
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
