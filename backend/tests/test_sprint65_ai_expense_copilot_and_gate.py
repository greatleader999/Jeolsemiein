"""Sprint 6-5 E2E Tests: JeolseAI 5.0 Expense Audit Copilot, RBAC Global Search/Alerts & v6 Commercial Gate."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


def test_sprint65_jeolse_ai_expense_copilot_search_anomalies_and_rbac_e2e(monkeypatch):
    """Verify JeolseAI 5.0 expense/vehicle/trip/tax-guard copilot, RBAC global search, anomalies, and notifications."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "s65_usera@test.local",
                        "name": "오대리",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "ai_chat", "workflow_use", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "s65_userb@test.local",
                        "name": "백과장",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "ai_chat", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # User A data: card + personal claim + weekend/non-deduct risk claim + vehicle log + trip settlement
            client.post("/api/auth/logout")
            _login(client, "s65_usera@test.local", "Password123!")

            assert (
                client.post(
                    "/api/expenses/cards",
                    json={"cardIssuer": "신한", "cardKind": "PERSONAL_CARD", "cardLast4": "1111"},
                ).status_code
                == 200
            )
            clm_a1 = client.post(
                "/api/payroll/expenses",
                json={
                    "claimDate": "2026-12-12",  # Saturday
                    "expenseCategory": "PERSONAL_CARD",
                    "vendor": "알파가맹점A",
                    "description": "주말 접대 지출 테스트",
                    "accountCode": "접대비",
                    "supplyAmt": 80000,
                    "vatAmt": 8000,
                    "deduct": "Y",
                },
            )
            assert clm_a1.status_code == 200
            clm_a1_id = clm_a1.json()["claim"]["id"]

            assert (
                client.post(
                    "/api/expenses/vehicles",
                    json={
                        "vehicleNo": "77나8899",
                        "vehicleName": "카니발 하이브리드",
                        "driveDate": "2026-12-15",
                        "purpose": "BUSINESS",
                        "departure": "본사",
                        "destination": "오창공장",
                        "distanceKm": 120,
                        "fuelTollKrw": 44000,
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/expenses/trips",
                    json={
                        "title": "대전 연구소 현장 점검",
                        "destination": "대전광역시",
                        "startDate": "2026-12-15",
                        "endDate": "2026-12-16",
                        "perDiemDailyKrw": 40000,
                        "lodgingKrw": 110000,
                        "transportKrw": 50000,
                        "paymentKind": "PERSONAL_CARD",
                    },
                ).status_code
                == 200
            )

            # User B confidential data
            client.post("/api/auth/logout")
            _login(client, "s65_userb@test.local", "Password123!")
            assert (
                client.post(
                    "/api/payroll/expenses",
                    json={
                        "claimDate": "2026-12-15",
                        "expenseCategory": "CORP_CARD",
                        "vendor": "시크릿벤더B",
                        "description": "임원 비공개 미팅",
                        "accountCode": "접대비",
                        "supplyAmt": 200000,
                        "vatAmt": 20000,
                        "deduct": "Y",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/expenses/vehicles",
                    json={
                        "vehicleNo": "11다2233",
                        "vehicleName": "제네시스 G80",
                        "driveDate": "2026-12-15",
                        "purpose": "PERSONAL",
                        "departure": "자택",
                        "destination": "주말골프",
                        "distanceKm": 50,
                        "fuelTollKrw": 30000,
                    },
                ).status_code
                == 200
            )

            # Admin approves User A's personal-card claim so unpaidCount >= 1
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")
            assert client.post(f"/api/payroll/expenses/{clm_a1_id}/decide", json={"decision": "APPROVE"}).status_code == 200

            # 1. Verify User A's JeolseAI 5.0 Expense Copilot is strictly PERSONAL-scoped
            client.post("/api/auth/logout")
            _login(client, "s65_usera@test.local", "Password123!")

            ai_a = client.post(
                "/api/ai/chat",
                json={"question": "내 경비, 개인카드 미환급, 차량운행일지, 불공제 세무리스크 점검해줘"},
            )
            assert ai_a.status_code == 200
            a_data = ai_a.json()
            assert "알파가맹점A" in a_data["answer"]
            assert "77나8899" in a_data["answer"]
            assert "시크릿벤더B" not in a_data["answer"]
            assert "11다2233" not in a_data["answer"]
            assert any(act.get("subTab") in {"EXPENSE_GUARD", "EXPENSE_VEHICLE"} for act in a_data["actions"])

            # 2. Verify Ctrl+K Global Search RBAC isolation for expenses & vehicles
            s_secret = client.get("/api/search", params={"q": "시크릿벤더B"}).json()
            assert s_secret["total"] == 0
            s_veh = client.get("/api/search", params={"q": "77나8899"}).json()
            assert any((r.get("action") or {}).get("subTab") == "EXPENSE_VEHICLE" for r in s_veh["results"])

            # User B sees only own confidential claim
            client.post("/api/auth/logout")
            _login(client, "s65_userb@test.local", "Password123!")
            s_b = client.get("/api/search", params={"q": "시크릿벤더B"}).json()
            assert any(r["title"].startswith("시크릿벤더B") for r in s_b["results"])
            n_b = client.get("/api/erp/notifications").json()
            assert not any("알파가맹점A" in n["title"] for n in n_b["notifications"])

            # 3. Verify Admin JeolseAI 5.0 sees enterprise-wide audit + 12-domain anomalies + notifications
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            ai_adm = client.post(
                "/api/ai/chat",
                json={"question": "전사 법인카드·개인카드 미환급, 차량운행일지 업무비율, 불공제 세무리스크 전체 점검해줘"},
            )
            assert ai_adm.status_code == 200
            adm_ans = ai_adm.json()["answer"]
            assert "전사 기준" in adm_ans
            assert "시크릿벤더B" in adm_ans
            assert "알파가맹점A" in adm_ans

            anom = client.get("/api/ai/anomalies").json()
            anom_codes = {a["code"] for a in anom["anomalies"]}
            assert "EXP-TAX-GUARD" in anom_codes
            assert "EXP-REIMB" in anom_codes

            notif = client.get("/api/erp/notifications").json()
            n_titles = " ".join(n["title"] for n in notif["notifications"])
            assert "개인카드 미환급" in n_titles
            assert "알파가맹점A" in n_titles or "시크릿벤더B" in n_titles
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
