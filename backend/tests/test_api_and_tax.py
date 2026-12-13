"""Backend unit and FastAPI integration tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

TEST_DB_FILE = BACKEND_ROOT / "test_jeolsemiein.db"
os.environ["JEOLSEMIEIN_TEST_DB_URL"] = f"sqlite:///{TEST_DB_FILE.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.services.payroll_service import simulate_year_end_bonus  # noqa: E402
from app.services.tax_service import (  # noqa: E402
    calc_entertainment_limit,
    calc_vehicle_limit,
    calculate_income_or_corp_tax,
    calculate_vat_estimate,
)


@pytest.fixture(scope="module", autouse=True)
def cleanup_test_db():
    if TEST_DB_FILE.exists():
        TEST_DB_FILE.unlink()
    yield
    import gc
    from app.database import get_engine

    get_engine().dispose()
    gc.collect()
    if TEST_DB_FILE.exists():
        try:
            TEST_DB_FILE.unlink()
        except PermissionError:
            pass


def test_deterministic_tax_and_caps():
    corp = calculate_income_or_corp_tax(250_000_000, entity_type="CORP", is_sme=True)
    # 2억 * 9% + 5천만 * 19% = 1,800만 + 950만 = 2,750만; 지방세 275만 -> 3,025만
    assert corp["national"] == 27_500_000
    assert corp["local"] == 2_750_000
    assert corp["total"] == 30_250_000

    indiv = calculate_income_or_corp_tax(100_000_000, entity_type="INDIVIDUAL", is_sme=True)
    # 100M * 0.35 - 15.44M = 19.56M
    assert indiv["taxLabel"] == "종합소득세"
    assert indiv["national"] == 19_560_000

    ent_sme = calc_entertainment_limit(1_500_000_000, is_sme=True, months_count=12)
    assert ent_sme["annualLimit"] == 36_000_000 + 4_500_000

    car = calc_vehicle_limit(vehicle_count=2, log_written=False, months_count=12)
    assert car["annualLimit"] == 30_000_000


def test_sme_minimum_tax_floor_and_vat_rules():
    # 중소기업 최저한세 7%: 과세표준 2억 산출세액 1,800만, 최저한세 1,400만 -> 일반 공제 최대 400만 제한
    res_gen = calculate_income_or_corp_tax(200_000_000, entity_type="CORP", is_sme=True, general_credits=10_000_000)
    assert res_gen["calculatedNational"] == 18_000_000
    assert res_gen["minTaxFloor"] == 14_000_000
    assert res_gen["national"] == 14_000_000

    # R&D 등 최저한세 적용 제외 세액공제(exempt_credits)는 1,400만 하한 아래로도 추가 공제 가능
    res_ex = calculate_income_or_corp_tax(200_000_000, entity_type="CORP", is_sme=True, exempt_credits=10_000_000)
    assert res_ex["national"] == 8_000_000

    # 개인 일반과세자(연 10억 이하) 신용카드·현금영수증 매출발행 세액공제 1.3% (연 1,000만 한도)
    vat_indiv = calculate_vat_estimate(
        {"monthsCount": 12, "revenue": 100_000_000, "vatOut": 10_000_000, "vatIn": 2_000_000, "cardSalesGross": 110_000_000, "deductiblePurchaseGross": 0},
        vat_type="GENERAL",
        entity_type="INDIVIDUAL",
    )
    assert vat_indiv["cardCredit"] == 1_430_000
    assert vat_indiv["estVat"] == 10_000_000 - 2_000_000 - 1_430_000

    # 간이과세자 연환산 공급대가 4,800만 미만 납부면제 / 이상 시 30%*10% - 0.5%
    vat_simp_ex = calculate_vat_estimate(
        {"monthsCount": 12, "revenue": 40_000_000, "vatOut": 4_000_000, "vatIn": 0, "cardSalesGross": 0, "deductiblePurchaseGross": 0},
        vat_type="SIMPLIFIED",
        entity_type="INDIVIDUAL",
    )
    assert vat_simp_ex["exempted"] is True and vat_simp_ex["estVat"] == 0

    vat_simp_pay = calculate_vat_estimate(
        {"monthsCount": 12, "revenue": 70_000_000, "vatOut": 0, "vatIn": 0, "cardSalesGross": 0, "deductiblePurchaseGross": 20_000_000},
        vat_type="SIMPLIFIED",
        entity_type="INDIVIDUAL",
    )
    assert vat_simp_pay["exempted"] is False
    assert vat_simp_pay["estVat"] == 2_000_000  # (7,000만*30%*10%)=210만 - (2,000만*0.5%)=10만


def test_bonus_simulator_sole_owner_exclusion():
    emps = [
        {"id": "E1", "name": "대표", "rawType": "CORP_CEO", "base": 6_000_000, "meal": 200_000, "status": "ACTIVE"},
        {"id": "E2", "name": "직원", "rawType": "REGULAR", "base": 4_000_000, "meal": 200_000, "status": "ACTIVE"},
    ]
    res_corp = simulate_year_end_bonus(20_000_000, "PROPORTIONAL", 2, emps, 200_000_000, entity_type="CORP")
    res_sole = simulate_year_end_bonus(20_000_000, "PROPORTIONAL", 2, emps, 200_000_000, entity_type="INDIVIDUAL")
    assert res_corp["deductibleBonus"] == 20_000_000
    assert res_sole["deductibleBonus"] < 20_000_000
    assert res_corp["taxSavingEst"] > 0


def test_api_auth_bootstrap_ledger_and_rate_approval():
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        me_anon = client.get("/api/auth/me")
        assert me_anon.status_code == 200
        assert me_anon.json()["authenticated"] is False

        bad_login = client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "wrong"})
        assert bad_login.status_code == 401

        ok_login = client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"})
        assert ok_login.status_code == 200
        assert ok_login.json()["user"]["email"] == "admin@jeolsemiein.local"

        boot = client.get("/api/bootstrap")
        assert boot.status_code == 200
        data = boot.json()
        assert len(data["ledgerRows"]) > 30
        assert len(data["employees"]) == 6
        assert len(data["draftRates"]) == 2

        add_res = client.post(
            "/api/ledger",
            json={
                "date": "2026-12-13",
                "evidence": "법인카드",
                "type": "비용",
                "vendor": "코레일",
                "desc": "대전 고객사 출장",
                "supply": 80000,
                "vat": 0,
                "acct": "미분류",
                "deduct": "N",
            },
        )
        assert add_res.status_code == 200
        assert add_res.json()["row"]["vendor"] == "코레일"

        cls_res = client.post("/api/ledger/classify")
        assert cls_res.status_code == 200
        assert cls_res.json()["classified"] >= 1

        app_res = client.post("/api/tax-rates/NPS_2026_07/approve")
        assert app_res.status_code == 200
        assert app_res.json()["closedDate"] == "2026-06-30"
