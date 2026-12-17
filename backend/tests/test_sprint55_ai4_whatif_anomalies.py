"""Sprint 5-5 E2E Tests: JeolseAI 4.0 12-Domain Pulse, RBAC Anomaly Detection & Deterministic What-If Simulator."""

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


def test_sprint55_ai4_12domain_whatif_and_anomaly_detection_e2e(monkeypatch):
    """Verify deterministic What-If simulator, 12-domain RBAC anomaly detection, and JeolseAI 4.0 answers."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Deterministic What-If Simulation: Sales +20%, Cost -5%, +2 Employees, FX +10%, CAPEX 100M/5yr
            wi = client.post(
                "/api/ai/what-if",
                json={
                    "year": 2026,
                    "salesDeltaPct": 20,
                    "costDeltaPct": -5,
                    "extraHeadcount": 2,
                    "avgMonthlySalaryKrw": 4_000_000,
                    "fxShockPct": 10,
                    "capexKrw": 100_000_000,
                    "capexLifeYears": 5,
                },
            )
            assert wi.status_code == 200
            w = wi.json()
            assert w["year"] == 2026
            assert w["simulated"]["salesKrw"] > w["baseline"]["salesKrw"]
            # Hiring 2 * 4,000,000 * 12 * 1.105 = 106,080,000
            assert w["breakdown"]["annualHiringCostKrw"] == 106_080_000
            # Annual CAPEX depreciation 100M / 5 = 20,000,000
            assert w["breakdown"]["annualCapexDeprKrw"] == 20_000_000
            # Seeded EUR SO-2026-002 responds positively to +10% FX shock
            assert w["simulated"]["fxDeltaKrw"] > 0
            assert len(w["highlights"]) >= 3

            # 2. Enterprise 12-domain Anomaly Detection (Admin sees all permitted domains)
            anom = client.get("/api/ai/anomalies?periodYm=2026-12")
            assert anom.status_code == 200
            ad = anom.json()
            assert set(ad["domainsChecked"]) >= {"ledger", "mdm", "payroll", "inventory", "purchasing", "quality", "as", "workflow"}
            assert ad["totalCount"] == ad["highCount"] + ad["mediumCount"] + ad["lowCount"]
            assert isinstance(ad["anomalies"], list)

            # 3. JeolseAI 4.0 conversational tests across Sprint 5-3 / 5-4 / 5-5 domains (builtin deterministic engine)
            q_anom = client.post("/api/ai/chat", json={"question": "전사 12개 도메인 이상탐지 알려줘"})
            assert q_anom.status_code == 200
            assert "이상 탐지" in q_anom.json()["answer"]

            q_wi = client.post("/api/ai/chat", json={"question": "매출이 15% 오르고 직원 2명 채용하면 순이익과 법인세는?"})
            assert q_wi.status_code == 200
            ans_wi = q_wi.json()["answer"]
            assert "What-If" in ans_wi
            assert "세후순이익" in ans_wi

            q_close = client.post("/api/ai/chat", json={"question": "12월 결산 콕핏 준비율과 외화평가 알려줘"})
            assert q_close.status_code == 200
            assert "결산 마감 콕핏" in q_close.json()["answer"]

            q_bva = client.post("/api/ai/chat", json={"question": "부서별 예산 초과 BVA와 프로젝트 손익 알려줘"})
            assert q_bva.status_code == 200
            ans_bva = q_bva.json()["answer"]
            assert "예산 실적(BVA)" in ans_bva
            assert "프로젝트" in ans_bva

            # 4. RBAC isolation: sales-only user cannot see ledger/mdm/payroll anomalies or run What-If
            reg = client.post(
                "/api/auth/users",
                json={
                    "email": "sales55@test.local",
                    "name": "영업전용",
                    "role": "영업담당",
                    "accessLevel": "USER",
                    "permissions": ["sales_view", "ai_chat"],
                    "password": "Password123!",
                },
            )
            assert reg.status_code == 200
            client.post("/api/auth/logout")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "sales55@test.local", "password": "Password123!"},
                ).status_code
                == 200
            )
            anom_s = client.get("/api/ai/anomalies?periodYm=2026-12")
            assert anom_s.status_code == 200
            assert anom_s.json()["domainsChecked"] == []
            assert client.post("/api/ai/what-if", json={"salesDeltaPct": 10}).status_code == 403
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
