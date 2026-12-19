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
