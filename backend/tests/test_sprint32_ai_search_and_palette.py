"""Sprint 3-2 tests: Enterprise Global Search (Ctrl+K), RBAC Isolation, and Cross-Module JeolseAI."""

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


def test_sprint32_global_search_across_erp_and_rbac_isolation(monkeypatch):
    """Verify GET /api/search finds records across all ERP modules and enforces RBAC domain filtering."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # Empty query returns operational highlights
            hi = client.get("/api/search?q=")
            assert hi.status_code == 200
            assert len(hi.json()["results"]) >= 3

            # Specific domain lookups for seeded data
            for q, expected_domain in (
                ("SO-", "sales"),
                ("PO-", "purchasing"),
                ("ECO-", "engineering"),
                ("NCR-", "quality"),
                ("SN-", "as"),
                ("PRD-", "mdm"),
                ("WF-", "workflow"),
            ):
                res = client.get(f"/api/search?q={q}")
                assert res.status_code == 200
                rows = res.json()["results"]
                assert any(r["domain"] == expected_domain for r in rows), f"Missing {expected_domain} for query {q}"
                first = next(r for r in rows if r["domain"] == expected_domain)
                assert first["action"]["tab"]
                assert first["action"]["entityId"]

            # Create sales-only restricted user and verify purchasing/quality/ledger are excluded
            mk = client.post(
                "/api/auth/users",
                json={
                    "email": "sales_only@jeolsemiein.local",
                    "name": "영업전용",
                    "role": "영업 담당",
                    "kind": "사내",
                    "password": "user1234!",
                    "accessLevel": "USER",
                    "permissions": ["sales_view", "ai_chat"],
                },
            )
            assert mk.status_code == 200

            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "sales_only@jeolsemiein.local", "password": "user1234!"},
                ).status_code
                == 200
            )

            so_only = client.get("/api/search?q=SO-")
            assert so_only.status_code == 200
            assert all(r["domain"] == "sales" for r in so_only.json()["results"])
            assert len(so_only.json()["results"]) >= 1

            po_blocked = client.get("/api/search?q=PO-")
            assert po_blocked.status_code == 200
            assert not any(r["domain"] == "purchasing" for r in po_blocked.json()["results"])

            ncr_blocked = client.get("/api/search?q=NCR-")
            assert ncr_blocked.status_code == 200
            assert not any(r["domain"] == "quality" for r in ncr_blocked.json()["results"])
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_sprint32_jeolse_ai_cross_module_intelligence_and_deep_links(monkeypatch):
    """Verify JeolseAI returns deterministic SQL-grounded ERP answers and actionable deep-link cards."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # Find a real seeded serial number first
            sn_hits = client.get("/api/search?q=SN-").json()["results"]
            assert len(sn_hits) >= 1
            serial_no = sn_hits[0]["code"]

            # 1) Serial lifecycle query
            r1 = client.post(
                "/api/ai/chat",
                json={"question": f"{serial_no} 시리얼 이력 전부 찾아줘", "context": {}},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert serial_no in d1["answer"]
            assert any(a["tab"] == "as" for a in d1.get("actions") or [])

            # 2) Product true profitability query
            r2 = client.post(
                "/api/ai/chat",
                json={"question": "제품별 실제 공헌이익(진마진)과 무상 AS 비용 분석해줘", "context": {}},
            )
            assert r2.status_code == 200
            d2 = r2.json()
            assert "공헌이익" in d2["answer"]
            assert len(d2.get("actions") or []) >= 1

            # 3) Cash-flow liquidity forecast query
            r3 = client.post(
                "/api/ai/chat",
                json={"question": "향후 30일 자금수지와 유동성 부족 위험 분석해줘", "context": {}},
            )
            assert r3.status_code == 200
            d3 = r3.json()
            assert "자금수지" in d3["answer"]
            assert any(a["tab"] == "sales" and a["subTab"] == "AR" for a in d3.get("actions") or [])

            # 4) Workflow bottleneck query returns workflow GRAPH deep-link actions
            r4 = client.post(
                "/api/ai/chat",
                json={"question": "현재 워크플로우 병목 발생 위치 알려줘", "context": {}},
            )
            assert r4.status_code == 200
            d4 = r4.json()
            assert "병목" in d4["answer"]
            assert any(a["tab"] == "workflow" for a in d4.get("actions") or [])
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
