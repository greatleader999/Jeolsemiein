"""1~7차 고도화 데이터 연계·계산 재점검 수정 테스트.

- 2026년 법정 요율(국민연금 9.5%, 건강보험 7.19%, 장기요양 13.14%, 법인세 10/20/22/25%)과 시행 기간별 요율 선택
- 비과세 수당 월 20만원 한도, 퇴직월 급여 포함, 미래 퇴직 발령과 발령 삭제 원복
- 결재 담당자가 아닌 사용자의 결재 처리 차단
- 부분 출하 매출확정 후 추가 출하분 증분 전기, 세금계산서 중복 매출 방지, 문서 연결 전표 삭제 차단
- 정률법 감가상각(기초 장부가 기준)과 잔존가액 0원
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")


def _login(client: TestClient, email: str, password: str) -> None:
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def test_statutory_rates_and_period_selection():
    from app.services.payroll_service import (
        _extract_insurance_rates,
        capped_non_tax,
        is_employee_active_in_month,
        statutory_insurance_defaults,
    )
    from app.services.tax_service import calculate_income_or_corp_tax

    d25 = statutory_insurance_defaults("2025-12")
    d26 = statutory_insurance_defaults("2026-03")
    d26h2 = statutory_insurance_defaults("2026-08")
    assert d25["nps_emp"] == 0.045 and d26["nps_emp"] == 0.0475
    assert d26["nhis_emp"] == 0.03595 and d26["ltc_rate"] == 0.1314
    assert d26["nps_max"] == 6_370_000 and d26h2["nps_max"] == 6_590_000 and d26h2["nps_min"] == 410_000

    rows = [
        {"rule_id": "NPS_RATE_EMP", "rule_key": "NPS", "rate_value": 0.045, "rate_display": "4.5% (상한 637만 / 하한 40만)", "effective_from": "2025-07-01", "effective_to": "2025-12-31"},
        {"rule_id": "NPS_2026_07_STAT", "rule_key": "NPS", "rate_value": 0.0475, "rate_display": "4.75% (상한 659만 / 하한 41만)", "effective_from": "2026-07-01", "effective_to": ""},
    ]
    assert _extract_insurance_rates(rows, "2025-11")["nps_emp"] == 0.045
    r26 = _extract_insurance_rates(rows, "2026-09")
    assert r26["nps_emp"] == 0.0475 and r26["nps_max"] == 6_590_000 and r26["nps_min"] == 410_000

    # 식대·자가운전·연구보조비는 각 월 20만원까지, 보육수당은 한도 없이 입력값
    assert capped_non_tax(300_000, 250_000, 100_000, 0) == 200_000 + 200_000 + 100_000

    # 퇴직자도 퇴직월까지는 급여 대상
    assert is_employee_active_in_month({"status": "RESIGNED", "hireDate": "2024-01-02", "resignDate": "2026-12-10"}, 2026, 12)
    assert not is_employee_active_in_month({"status": "RESIGNED", "hireDate": "2024-01-02", "resignDate": "2026-12-10"}, 2027, 1)
    assert not is_employee_active_in_month({"status": "ON_LEAVE", "hireDate": "2024-01-02"}, 2026, 12)

    # 법인세: 2026 사업연도 과세표준 3억 = 2억×10% + 1억×20% = 4,000만원, 2025년은 9%/19% = 3,700만원
    t26 = calculate_income_or_corp_tax(300_000_000, "CORP", True, tax_year=2026)
    t25 = calculate_income_or_corp_tax(300_000_000, "CORP", True, tax_year=2025)
    assert t26["calculatedNational"] == 40_000_000 and t25["calculatedNational"] == 37_000_000
    assert t26["local"] == 4_000_000


def test_declining_balance_depreciation_uses_year_start_book():
    from app.models import ErpFixedAsset
    from app.services.erp_finance_ops_service import TAX_DECLINING_RATES, _calc_asset_depr

    rate = TAX_DECLINING_RATES[5]
    a = ErpFixedAsset(
        asset_code="FA-T1", name="테스트 설비", category="기계장치", acquired_date="2025-01-01",
        acquisition_cost_krw=10_000_000, salvage_value_krw=0, useful_life_years=5,
        method="DECLINING_BALANCE", accumulated_depr_krw=0.0,
    )
    first = _calc_asset_depr(a, "2025-06")
    assert first["salvageValueKrw"] == 0
    # 같은 해 안에서는 장부가가 줄어도 월 상각액이 같다
    a.accumulated_depr_krw = float(first["estMonthlyDeprKrw"]) * 5
    later = _calc_asset_depr(a, "2025-06")
    assert later["estMonthlyDeprKrw"] == first["estMonthlyDeprKrw"] == round(round(10_000_000 * rate) / 12)
    # 다음 해는 1년치 상각 후 기초 장부가 기준
    a.accumulated_depr_krw = round(10_000_000 * rate)
    nxt = _calc_asset_depr(a, "2026-03")
    assert nxt["estMonthlyDeprKrw"] == round(round(10_000_000 * (1 - rate) * rate) / 12)


def test_linkage_flows(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_session_factory
    from app.models import ConfigTaxRate, ErpWorkflowCaseTask, TxLedger, User
    from app.services.workflow_service import act_on_task

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, *ADMIN)
            db = get_session_factory()()

            # ---- 2026 법정 요율 보정이 시작 시 반영됨 ----
            nps_old = db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == "NPS_RATE_EMP").first()
            nps_new = db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == "NPS_2026_01").first()
            assert nps_new is not None and nps_new.status == "ACTIVE" and float(nps_new.rate_value) == 0.0475
            if nps_old is not None:
                assert nps_old.effective_to == "2025-12-31"
            corp = {r.rule_id: float(r.rate_value) for r in db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id.like("CORP_2026_%")).all()}
            assert corp == {"CORP_2026_1": 0.10, "CORP_2026_2": 0.20, "CORP_2026_3": 0.22, "CORP_2026_4": 0.25}

            # ---- 결재 담당자가 아니면 승인할 수 없다 ----
            task = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.state == "PENDING").first()
            if task is not None:
                other = db.query(User).filter(User.id != (task.assignee_id or -1)).first()
                with pytest.raises(PermissionError):
                    act_on_task(db, case_id=task.case_id, task_id=task.id, actor=other, action="APPROVE", is_admin=False)
                db.rollback()

            # ---- 부분 출하 매출확정 후 추가 출하분은 증분으로 전기 ----
            so = client.post(
                "/api/sales/orders",
                json={"partnerCode": "CUS-001", "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 3, "unitPrice": 100_000}]},
            )
            assert so.status_code == 200, so.text
            so = so.json()["so"]
            line_id = so["lines"][0]["id"]
            s1 = client.post(f"/api/sales/orders/{so['id']}/ship", json={"shipDate": "2026-12-16", "warehouseCode": "WH-FG", "lines": [{"lineId": line_id, "qtyShipped": 1}]})
            assert s1.status_code == 200, s1.text
            b1 = client.post(f"/api/sales/orders/{so['id']}/bill", json={"billDate": "2026-12-16"})
            assert b1.status_code == 200 and b1.json()["so"]["state"] == "PARTIAL_SHIPPED"
            s2 = client.post(f"/api/sales/orders/{so['id']}/ship", json={"shipDate": "2026-12-17", "warehouseCode": "WH-FG", "lines": [{"lineId": line_id, "qtyShipped": 2}]})
            assert s2.status_code == 200, s2.text
            b2 = client.post(f"/api/sales/orders/{so['id']}/bill", json={"billDate": "2026-12-17"})
            assert b2.status_code == 200 and b2.json()["deduplicated"] is False
            db.expire_all()
            so_rows = db.query(TxLedger).filter(TxLedger.source_doc_type == "SO", TxLedger.source_doc_id == so["soNo"]).all()
            assert sorted(int(t.supply_amt) for t in so_rows) == [100_000, 200_000]
            b3 = client.post(f"/api/sales/orders/{so['id']}/bill", json={"billDate": "2026-12-17"})
            assert b3.status_code == 200 and b3.json()["deduplicated"] is True

            # ---- 이미 매출확정한 수주에 세금계산서를 발행해도 매출 전표는 늘지 않는다 ----
            cnt_before = db.query(TxLedger).filter(TxLedger.tx_type == "매출").count()
            inv = client.post(
                "/api/finance/etax-invoices",
                json={"direction": "SALES", "partnerCode": "CUS-001", "issueDate": "2026-12-17", "supplyAmt": 200_000,
                      "sourceDocType": "SO", "sourceDocId": so["soNo"], "useApiConnector": False},
            )
            assert inv.status_code == 200, inv.text
            db.expire_all()
            assert db.query(TxLedger).filter(TxLedger.tx_type == "매출").count() == cnt_before

            # ---- 문서와 연결된 전표는 원장 일괄 삭제에서 막힌다 ----
            dele = client.post("/api/ledger/bulk-action", json={"txIds": [so_rows[0].tx_id], "action": "DELETE"})
            assert dele.status_code == 400
            db.close()
    finally:
        get_settings.cache_clear()
