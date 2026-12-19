"""계정 관리: 로그인 계정과 인사 임직원 연결, 퇴사 시 계정 잠금."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

TEST_DB_FILE = BACKEND_ROOT / "test_account_link.db"
os.environ["JEOLSEMIEIN_TEST_DB_URL"] = f"sqlite:///{TEST_DB_FILE.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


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


def test_account_employee_link_and_resign_lock():
    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"}).status_code == 200
        res = client.get("/api/auth/users").json()
        assert res["isAdmin"] is True
        emps = res["employees"]
        assert emps and "accountMatch" in res
        free = [e for e in emps if e["status"] == "ACTIVE" and not e["linkedUserId"]]
        assert free
        target = free[0]

        # 임직원을 골라 계정을 만들면 그 임직원과 연결된다
        made = client.post(
            "/api/auth/users",
            json={"email": "linked.staff@example.com", "name": "x", "role": "팀원", "password": "abcd1234", "empId": target["id"]},
        )
        assert made.status_code == 200, made.text
        uid = made.json()["user"]["id"]
        rows = {u["id"]: u for u in client.get("/api/auth/users").json()["users"]}
        assert rows[uid]["empId"] == target["id"]

        # 이미 연결된 임직원을 다른 계정에 연결하면 거절
        other = client.post("/api/auth/users", json={"email": "other@example.com", "name": "y", "role": "팀원", "password": "abcd1234"})
        oid = other.json()["user"]["id"]
        assert client.patch(f"/api/auth/users/{oid}", json={"empId": target["id"]}).status_code == 409

        # 연결 해제
        assert client.patch(f"/api/auth/users/{uid}", json={"empId": ""}).status_code == 200
        rows = {u["id"]: u for u in client.get("/api/auth/users").json()["users"]}
        assert rows[uid]["empId"] == ""

        # 다시 연결한 뒤 퇴사일이 지나면 계정이 잠긴다
        assert client.patch(f"/api/auth/users/{uid}", json={"empId": target["id"]}).status_code == 200
        from app.database import get_session_factory
        from app.models import MasterEmployee, User
        from app.services.hr_profile_doc_service import refresh_employee_status

        db = get_session_factory()()
        try:
            emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == target["id"]).first()
            emp.resign_date = "2026-01-10"
            db.commit()
            refresh_employee_status(db, today="2026-02-01")
            u = db.query(User).filter(User.id == uid).first()
            assert u.is_active is False
        finally:
            db.close()

        # 일반 사용자는 계정 관리 목록·자동 연결을 쓸 수 없다
        client.post("/api/auth/logout")
        assert client.post("/api/auth/login", json={"email": "other@example.com", "password": "abcd1234"}).status_code == 200
        mine = client.get("/api/auth/users").json()
        assert mine["isAdmin"] is False and len(mine["users"]) == 1 and mine["employees"] == []
        assert client.post("/api/auth/users/auto-link-employees").status_code == 403


def test_ledger_row_edit_and_delete():
    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"}).status_code == 200
        made = client.post(
            "/api/ledger",
            json={"date": "2026-12-15", "evidence": "법인카드", "type": "비용", "vendor": "테스트상점", "desc": "a", "supply": 100000, "vat": 10000, "acct": "소모품비"},
        )
        assert made.status_code == 200, made.text
        tid = made.json()["row"]["id"]
        assert made.json()["row"]["lockReason"] == ""
        res = client.patch(f"/api/ledger/{tid}", json={"vendor": "바뀐상점", "supply": 200000, "vat": 20000, "date": "2026-12-16", "confirmed": "Y"})
        assert res.status_code == 200, res.text
        row = res.json()["row"]
        assert (row["vendor"], row["supply"], row["vat"], row["date"], row["confirmed"]) == ("바뀐상점", 200000, 20000, "2026-12-16", "Y")
        assert client.delete(f"/api/ledger/{tid}").status_code == 200
        assert client.patch(f"/api/ledger/{tid}", json={"desc": "x"}).status_code == 404

        # 원천 문서와 연결된 전표는 금액을 못 바꾸고 삭제도 막는다
        from app.database import get_session_factory
        from app.models import TxLedger

        db = get_session_factory()()
        try:
            db.add(TxLedger(tx_id="TX-LOCK-1", tx_date="2026-12-10", evidence_type="전자세금계산서", tx_type="매출", vendor="고객사", description="", supply_amt=1000, vat_amt=100, source_doc_type="SO", source_doc_id="SO-1"))
            db.commit()
        finally:
            db.close()
        assert client.patch("/api/ledger/TX-LOCK-1", json={"supply": 2000}).status_code == 409
        assert client.patch("/api/ledger/TX-LOCK-1", json={"acct": "상품매출", "supply": 1000}).status_code == 200
        assert client.delete("/api/ledger/TX-LOCK-1").status_code == 409


def test_ledger_erp_pending_lists_unposted_documents():
    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"}).status_code == 200
        res = client.get("/api/ledger/erp-pending")
        assert res.status_code == 200
        body = res.json()
        assert body["count"] == len(body["items"])
        for it in body["items"]:
            assert it["kind"] in {"SO", "PO", "AS"} and it["amountKrw"] >= 0 and it["tab"]


def test_linkage_audit_locks_cancel_and_payroll_months():
    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"}).status_code == 200

        # 급여 결산 전표(PAY)는 일괄 삭제로도 지울 수 없다
        assert client.post("/api/payroll/post-ledger", json={"year": 2026, "month": 11}).status_code == 200
        bulk = client.post("/api/ledger/bulk-action", json={"txIds": ["PAY-2026-11"], "action": "DELETE"})
        assert bulk.status_code in (400, 409)
        from app import database
        from app.models import TxLedger

        chk = database.get_session_factory()()
        try:
            assert chk.query(TxLedger).filter(TxLedger.tx_id == "PAY-2026-11").first() is not None
        finally:
            chk.close()

        # 연간 일괄 반영은 이미 반영한 달을 덮어쓰지 않는다
        ann = client.post("/api/payroll/post-year-ledger", json={"year": 2026}).json()
        assert "2026-11" in ann["skippedPostedMonths"]

        # 전표 유형을 매출취소로 고치면 매출의 마이너스 금액으로 저장된다
        add = client.post(
            "/api/ledger",
            json={"date": "2026-12-03", "type": "매출", "evidence": "전자세금계산서", "vendor": "감사테스트", "desc": "x", "supply": 100000, "vat": 10000, "acct": "용역·상품매출", "deduct": "Y"},
        )
        assert add.status_code == 200, add.text
        tid = add.json()["row"]["id"]
        p = client.patch(f"/api/ledger/{tid}", json={"type": "매출취소"})
        assert p.status_code == 200, p.text
        row = p.json()["row"]
        assert row["type"] == "매출" and row["supply"] == -100000 and row["vat"] == -10000

        # 없는 법인 코드는 받지 않는다
        bad = client.post(
            "/api/ledger",
            json={"date": "2026-12-03", "type": "비용", "evidence": "법인카드", "vendor": "x", "desc": "x", "supply": 1000, "vat": 100, "acct": "관리비", "deduct": "Y", "entityCode": "HQ2"},
        )
        assert bad.status_code == 400

        # 승인된 지출결의는 승인 취소로 원장 전표를 지우고 반려 상태로 돌린다
        c = client.post(
            "/api/payroll/expenses",
            json={"vendor": "감사식당", "supplyAmt": 50000, "vatAmt": 5000, "claimDate": "2026-12-04", "accountCode": "직원복지(복리후생비)", "description": "회식"},
        )
        assert c.status_code == 200, c.text
        cid = c.json()["claim"]["id"]
        ap = client.post(f"/api/payroll/expenses/{cid}/decide", json={"decision": "APPROVE"})
        assert ap.status_code == 200, ap.text
        tx = ap.json()["claim"]["linkedTxId"]
        assert tx
        cx = client.post(f"/api/payroll/expenses/{cid}/decide", json={"decision": "CANCEL"})
        assert cx.status_code == 200, cx.text
        assert cx.json()["claim"]["state"] == "REJECTED" and cx.json()["removedTxId"] == tx


def test_iqc_fail_quarantines_and_ncr_scrap_reduces_stock():
    from app import database
    from app.models import ErpStockLot

    def qty(wh: str) -> float:
        s = database.get_session_factory()()
        try:
            return sum(float(l.qty_on_hand) for l in s.query(ErpStockLot).filter(ErpStockLot.item_code == "RAW-MCU-03", ErpStockLot.lot_no == "LOT-202611-MCU1", ErpStockLot.warehouse_code == wh).all())
        finally:
            s.close()

    with TestClient(app) as client:
        assert client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"}).status_code == 200
        raw0, quar0 = qty("WH-RAW"), qty("WH-QUAR")
        insp = client.post(
            "/api/quality/inspections",
            json={"inspType": "IQC", "itemCode": "RAW-MCU-03", "lotNo": "LOT-202611-MCU1", "sampleQty": 20, "defectQty": 2, "inspDate": "2026-12-15"},
        )
        assert insp.status_code == 200, insp.text
        assert qty("WH-RAW") == raw0 - 2 and qty("WH-QUAR") == quar0 + 2
        ncr_id = insp.json()["inspection"]["ncrId"]
        sc = client.post(f"/api/quality/ncrs/{ncr_id}/dispose", json={"disposition": "SCRAP", "scrapDate": "2026-12-15"})
        assert sc.status_code == 200, sc.text
        assert qty("WH-QUAR") == quar0
        again = client.post(f"/api/quality/ncrs/{ncr_id}/dispose", json={"disposition": "SCRAP", "scrapDate": "2026-12-15"})
        assert again.status_code in (400, 409)
