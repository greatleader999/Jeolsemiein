"""Sprint 6-4 E2E Tests: Vehicle Log Business Ratio (1,500만/800만), Trip Settlements, Reimburse Batch & Korean Tax Risk Guard."""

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


def test_sprint64_vehicle_trip_tax_guard_and_bulk_reimburse_e2e(monkeypatch):
    """Verify vehicle log ratio & claim link, trip settlement -> claim, Korean tax risk guard, and bulk CMS reimburse zero-double-count."""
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
                        "email": "s64_usera@test.local",
                        "name": "윤과장",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "workflow_use", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "s64_userb@test.local",
                        "name": "송대리",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # Switch to User A
            client.post("/api/auth/logout")
            _login(client, "s64_usera@test.local", "Password123!")

            # 1. Vehicle logs: 80km business + 20km personal = 80% ratio, with linked VEHICLE claim (deduct N)
            v1 = client.post(
                "/api/expenses/vehicles",
                json={
                    "vehicleNo": "12가3456",
                    "vehicleName": "그랜저 EV",
                    "driveDate": "2026-12-14",
                    "purpose": "BUSINESS",
                    "departure": "본사",
                    "destination": "판교",
                    "distanceKm": 80,
                    "fuelTollKrw": 55000,
                    "createClaim": True,
                },
            )
            assert v1.status_code == 200
            v1_data = v1.json()
            assert v1_data["claimId"]

            v2 = client.post(
                "/api/expenses/vehicles",
                json={
                    "vehicleNo": "12가3456",
                    "vehicleName": "그랜저 EV",
                    "driveDate": "2026-12-15",
                    "purpose": "PERSONAL",
                    "departure": "자택",
                    "destination": "개인용무",
                    "distanceKm": 20,
                    "fuelTollKrw": 0,
                },
            )
            assert v2.status_code == 200

            v_summary = client.get("/api/expenses/vehicles").json()["vehicleSummary"]
            car = next(x for x in v_summary if x["vehicleNo"] == "12가3456")
            assert car["totalDistanceKm"] == 100.0
            assert car["businessDistanceKm"] == 80.0
            assert car["businessRatioPct"] == 80.0
            assert car["depreciationCapKrw"] == 8_000_000
            assert car["estimatedDisallowedKrw"] == 11000  # 20% of 55,000

            # 2. Trip settlement -> 3 days * 50k + 220k + 120k = 490,000 -> submit to PERSONAL_CARD claim
            trp = client.post(
                "/api/expenses/trips",
                json={
                    "title": "창원 협력사 현장 지원",
                    "destination": "창원시",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-12",
                    "perDiemDailyKrw": 50000,
                    "lodgingKrw": 220000,
                    "transportKrw": 120000,
                    "paymentKind": "PERSONAL_CARD",
                    "projectCode": "PRJ-S64",
                },
            )
            assert trp.status_code == 200
            trip_obj = trp.json()["trip"]
            assert trip_obj["daysCount"] == 3
            assert trip_obj["perDiemTotalKrw"] == 150000
            assert trip_obj["totalKrw"] == 490000

            sub = client.post(f"/api/expenses/trips/{trip_obj['id']}/submit-claim")
            assert sub.status_code == 200
            trip_claim = sub.json()["claim"]
            assert trip_claim["isReimbursable"] is True
            assert trip_claim["accountCode"] == "출장비(여비교통비)"
            assert (trip_claim["supplyAmt"] + trip_claim["vatAmt"]) == 490000
            # Duplicate submit blocked cleanly
            assert client.post(f"/api/expenses/trips/{trip_obj['id']}/submit-claim").status_code == 400

            # 3. Weekend + Simple cash > 30k + Non-deduct Risk claim for Tax Guard check (2026-12-12 is Saturday)
            risk_clm = client.post(
                "/api/payroll/expenses",
                json={
                    "claimDate": "2026-12-12",
                    "expenseCategory": "CASH_SIMPLE",
                    "vendor": "골프라운지 23:30",
                    "description": "주말 야간 접대비 23:30 결제",
                    "accountCode": "접대비",
                    "supplyAmt": 100000,
                    "vatAmt": 10000,
                    "deduct": "Y",
                },
            )
            assert risk_clm.status_code == 200

            guard = client.get("/api/expenses/tax-guard").json()
            rule_codes = {f["ruleCode"] for f in guard["flags"]}
            assert "WEEKEND_USAGE" in rule_codes
            assert "LATE_NIGHT" in rule_codes
            assert "NON_DEDUCT_RISK" in rule_codes
            assert "SIMPLE_RECEIPT_30K" in rule_codes
            assert "ENTERTAINMENT_30K" in rule_codes

            # 4. User B isolation: 403 deleting User A's vehicle/trip and executing reimburse batch
            client.post("/api/auth/logout")
            _login(client, "s64_userb@test.local", "Password123!")
            assert len(client.get("/api/expenses/vehicles").json()["logs"]) == 0
            assert len(client.get("/api/expenses/trips").json()["trips"]) == 0
            assert client.delete(f"/api/expenses/vehicles/{v1_data['log']['id']}").status_code == 403
            assert (
                client.post(
                    "/api/expenses/reimburse-batches/execute",
                    json={"payMonth": "2026-12", "payoutMethod": "CMS_TRANSFER"},
                ).status_code
                == 403
            )

            # 5. Admin approves Trip personal-card claim (+1 TxLedger) & executes bulk CMS reimburse batch (+0 TxLedger)
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            before_ledger = len(client.get("/api/bootstrap").json()["ledgerRows"])
            apv = client.post(f"/api/payroll/expenses/{trip_claim['id']}/decide", json={"decision": "APPROVE"})
            assert apv.status_code == 200
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == before_ledger + 1

            rmb = client.post(
                "/api/expenses/reimburse-batches/execute",
                json={"payMonth": "2026-12", "payoutMethod": "CMS_TRANSFER"},
            )
            assert rmb.status_code == 200
            rdata = rmb.json()
            assert rdata["batch"]["totalClaims"] >= 1
            assert rdata["batch"]["totalKrw"] >= 490000
            assert "윤과장" in rdata["bankCsv"]
            # Must NOT double-count cost in TxLedger
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == before_ledger + 1
            # Re-check unpaid count is now 0
            assert client.get("/api/expenses/reimburse-batches").json()["unpaidCount"] == 0
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
