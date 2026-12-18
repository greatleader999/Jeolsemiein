"""ERP 원장 전기 연계 오류 수정 테스트 (부분 청구·3-Way 매칭·세금계산서·카드 동기화·AS·재고)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

TEST_DB_FILE = BACKEND_ROOT / "test_erp_posting_fixes.db"
os.environ["JEOLSEMIEIN_TEST_DB_URL"] = f"sqlite:///{TEST_DB_FILE.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

D = "2026-12-16"
USER = SimpleNamespace(email="admin@jeolsemiein.local")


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


@pytest.fixture(scope="module")
def db():
    from app.database import get_session_factory

    # 앱 시작(시드 데이터 적재) 후 세션을 연다
    with TestClient(app):
        s = get_session_factory()()
        try:
            yield s
        finally:
            s.close()


def _so(db, partner: str, qty: float, price: float, shipped: float, state: str, total_krw: float | None = None):
    from app.models import ErpSalesOrder, ErpSalesOrderLine

    so = ErpSalesOrder(
        id=str(uuid4()),
        so_no=f"SO-T-{uuid4().hex[:6].upper()}",
        partner_code="CUS-T",
        partner_name=partner,
        order_date=D,
        due_date=D,
        currency="KRW",
        exchange_rate=1.0,
        total_supply=qty * price,
        total_vat=round(qty * price * 0.1),
        total_krw=total_krw if total_krw is not None else round(qty * price * 1.1),
        paid_krw=0.0,
        state=state,
        linked_tx_id="",
    )
    ln = ErpSalesOrderLine(
        id=str(uuid4()), so_id=so.id, item_code="PRD-CTRL-01", qty_ordered=qty, qty_shipped=shipped, unit_price=price
    )
    db.add_all([so, ln])
    db.commit()
    return so, ln


def _tx(db, partner: str, tx_type: str, supply: int, source_type: str = "", source_id: str = ""):
    from app.models import TxLedger

    t = TxLedger(
        tx_id=f"TXT-{uuid4().hex[:8].upper()}",
        tx_date=D,
        evidence_type="전자세금계산서",
        tx_type=tx_type,
        vendor=partner,
        description="테스트",
        supply_amt=supply,
        vat_amt=round(supply * 0.1),
        account_code="용역·상품매출",
        source_doc_type=source_type,
        source_doc_id=source_id,
    )
    db.add(t)
    db.commit()
    return t


def test_so_second_partial_bill_and_etax_link_and_cancel_rebill(db):
    from app.models import TxLedger
    from app.services.finance_connector_service import cancel_etax_invoice, issue_etax_invoice
    from app.services.sales_service import bill_sales_order

    so, ln = _so(db, "(주)부분청구고객", 10, 1000, 5, "PARTIAL_SHIPPED")
    r1 = bill_sales_order(db, so_id=so.id, bill_date=D)
    assert r1["deduplicated"] is False

    # 같은 날 같은 금액의 추가 출하분도 새 전표로 매출 확정돼야 한다 (자기 전표와 중복 처리 금지)
    ln.qty_shipped = 10
    so.state = "SHIPPED"
    db.commit()
    r2 = bill_sales_order(db, so_id=so.id, bill_date=D)
    assert r2["deduplicated"] is False
    rows = db.query(TxLedger).filter(TxLedger.source_doc_type == "SO", TxLedger.source_doc_id == so.so_no).all()
    assert len(rows) == 2 and sum(r.supply_amt for r in rows) == 10000

    # 부분 청구 2건에 세금계산서를 각각 발행하면 각 전표에 연결되고 TXETAX 중복 매출이 생기지 않는다
    base = {"partnerName": so.partner_name, "supplyAmt": 5000, "issueDate": D, "sourceDocType": "SO", "sourceDocId": so.so_no}
    inv1 = issue_etax_invoice(db, dict(base), USER)["invoice"]
    inv2 = issue_etax_invoice(db, dict(base), USER)["invoice"]
    ids = {r.tx_id for r in rows}
    assert inv1["linkedTxId"] in ids and inv2["linkedTxId"] in ids and inv1["linkedTxId"] != inv2["linkedTxId"]
    assert db.query(TxLedger).filter(TxLedger.source_doc_type == "ETAX", TxLedger.vendor == so.partner_name).count() == 0

    # 세금계산서를 취소하면 그 금액만큼 다시 매출 확정할 수 있다
    cancel_etax_invoice(db, inv2["id"])
    r3 = bill_sales_order(db, so_id=so.id, bill_date=D)
    assert r3["deduplicated"] is False
    rows = db.query(TxLedger).filter(TxLedger.source_doc_type == "SO", TxLedger.source_doc_id == so.so_no).all()
    cxl = db.query(TxLedger).filter(TxLedger.source_doc_type == "ETAX_CANCEL", TxLedger.vendor == so.partner_name).all()
    assert sum(r.supply_amt for r in rows) + sum(c.supply_amt for c in cxl) == 10000


def test_po_incremental_match_and_variance_hold_keeps_matched(db):
    from app.models import ErpPurchaseOrder, ErpPurchaseOrderLine, TxLedger
    from app.services.purchasing_service import match_po_invoice_3way

    po = ErpPurchaseOrder(
        id=str(uuid4()),
        po_no=f"PO-T-{uuid4().hex[:6].upper()}",
        partner_code="SUP-T",
        partner_name="(주)부분입고공급사",
        currency="KRW",
        exchange_rate=1.0,
        state="PARTIAL_RECEIVED",
        linked_tx_id="",
    )
    ln = ErpPurchaseOrderLine(id=str(uuid4()), po_id=po.id, item_code="RAW-HSG-04", qty_ordered=10, qty_received=5, unit_price=1000)
    db.add_all([po, ln])
    db.commit()

    m1 = match_po_invoice_3way(db, po_id=po.id, invoice_date=D, invoice_supply_amt=5000, invoice_vat_amt=500)
    assert m1["matched"] is True and m1["deduplicated"] is False

    ln.qty_received = 10
    po.state = "RECEIVED"
    db.commit()
    # 금액 차이로 보류돼도 이미 매칭된 품목·금액은 유지된다
    hold = match_po_invoice_3way(db, po_id=po.id, invoice_date=D, invoice_supply_amt=9000, invoice_vat_amt=900)
    assert hold["varianceHold"] is True and hold["expectedSupply"] == 5000
    db.refresh(ln)
    assert ln.match_state == "MATCHED" and float(ln.invoice_matched_amt) == 5000

    m2 = match_po_invoice_3way(db, po_id=po.id, invoice_date=D, invoice_supply_amt=5000, invoice_vat_amt=500)
    assert m2["matched"] is True and m2["deduplicated"] is False
    rows = db.query(TxLedger).filter(TxLedger.source_doc_type == "PO", TxLedger.source_doc_id == po.po_no).all()
    assert len(rows) == 2 and sum(r.supply_amt for r in rows) == 10000


def test_ar_prepayment_does_not_close_unshipped_so(db):
    from app.services.sales_service import record_ar_payment

    so, _ = _so(db, "(주)선수금고객", 10, 1000, 0, "CONFIRMED")
    res = record_ar_payment(db, so_id=so.id, pay_date=D, amount_krw=11000, method="BANK_TRANSFER", note="", actor_name="t")
    assert res["so"]["state"] == "CONFIRMED" and so.paid_krw == 11000

    so2, _ = _so(db, "(주)완납고객", 10, 1000, 10, "BILLED")
    res2 = record_ar_payment(db, so_id=so2.id, pay_date=D, amount_krw=11000, method="BANK_TRANSFER", note="", actor_name="t")
    assert res2["so"]["state"] == "CLOSED"


def test_card_sync_does_not_rematch_claim_already_linked(db):
    from app.models import ErpFinanceConnectorConfig, TxLedger
    from app.services.finance_connector_service import ensure_default_connectors, sync_external_transactions

    ensure_default_connectors(db)
    conn = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == "CODEF_BANK_CARD").first()
    conn.enabled = True
    conn.mode = "SANDBOX"
    db.commit()
    claim = _tx(db, "(주)카드가맹점", "비용", 30000, "EXPENSE_CLAIM", "EXP-T-1")

    def _item(ext):
        return {"externalTxId": ext, "txDate": D, "vendor": "(주)카드가맹점", "supplyAmt": 30000, "vatAmt": 3000}

    s1 = sync_external_transactions(db, "CODEF_BANK_CARD", {"transactions": [_item("CARD-T-A")]}, USER)
    assert s1["importedCount"] == 0 and s1["duplicateSkipped"] == 1
    db.refresh(claim)
    assert claim.external_tx_id == "CARD-T-A"

    # 같은 금액의 두 번째 실제 카드 결제는 이미 연결된 지출결의에 다시 묶이지 않고 원장에 반영된다
    s2 = sync_external_transactions(db, "CODEF_BANK_CARD", {"transactions": [_item("CARD-T-B")]}, USER)
    assert s2["importedCount"] == 1
    assert db.query(TxLedger).filter(TxLedger.external_tx_id == "CARD-T-B").count() == 1


def test_as_bill_ignores_rows_from_other_documents(db):
    from app.models import ErpAsTicket, TxLedger
    from app.services.as_service import bill_as_ticket

    partner = "(주)AS고객"
    _tx(db, partner, "매출", 20000, "SO", "SO-OTHER")
    other_linked = _tx(db, partner, "매출", 20000)
    db.add(ErpAsTicket(id=str(uuid4()), ticket_no=f"AS-T-{uuid4().hex[:5]}", serial_no="SN-X", partner_name=partner, linked_tx_id=other_linked.tx_id))
    t = ErpAsTicket(
        id=str(uuid4()),
        ticket_no=f"AS-T-{uuid4().hex[:5]}",
        serial_no="SN-1",
        partner_name=partner,
        warranty_type="PAID",
        total_charge_krw=20000,
        state="REPAIRED",
        linked_tx_id="",
    )
    db.add(t)
    db.commit()
    res = bill_as_ticket(db, ticket_id=t.id, bill_date=D)
    assert res["deduplicated"] is False and res["ledgerTxId"].startswith("TXAS-")
    assert db.query(TxLedger).filter(TxLedger.source_doc_type == "AS_RMA", TxLedger.source_doc_id == t.ticket_no).count() == 1

    # 원천 문서 없는 홈택스 수집 전표는 여전히 중복으로 연결한다
    plain = _tx(db, partner, "매출", 33000)
    t2 = ErpAsTicket(
        id=str(uuid4()), ticket_no=f"AS-T-{uuid4().hex[:5]}", serial_no="SN-2", partner_name=partner,
        warranty_type="PAID", total_charge_krw=33000, state="REPAIRED", linked_tx_id="",
    )
    db.add(t2)
    db.commit()
    res2 = bill_as_ticket(db, ticket_id=t2.id, bill_date=D)
    assert res2["deduplicated"] is True and res2["ledgerTxId"] == plain.tx_id


def test_scrap_respects_reserved_and_issue_picks_bin_with_stock(db):
    from app.models import ErpStockLot
    from app.services.inventory_service import record_inventory_txn

    lot_no = f"LOT-T-{uuid4().hex[:5]}"
    db.add(ErpStockLot(id=str(uuid4()), item_code="RAW-HSG-04", warehouse_code="WH-RAW", location_bin="Z-01", lot_no=lot_no, qty_on_hand=10, qty_reserved=8, unit_cost=100))
    db.commit()
    with pytest.raises(ValueError):
        record_inventory_txn(db, {"txnType": "SCRAP", "txnDate": D, "itemCode": "RAW-HSG-04", "warehouseCode": "WH-RAW", "lotNo": lot_no, "qty": 5}, "t")
    db.rollback()
    record_inventory_txn(db, {"txnType": "SCRAP", "txnDate": D, "itemCode": "RAW-HSG-04", "warehouseCode": "WH-RAW", "lotNo": lot_no, "qty": 2}, "t")

    # 같은 로트가 여러 Bin에 있으면 Bin 미지정 출고는 재고 있는 Bin에서 나간다
    lot2 = f"LOT-T-{uuid4().hex[:5]}"
    empty = ErpStockLot(id=str(uuid4()), item_code="RAW-HSG-04", warehouse_code="WH-RAW", location_bin="Z-02", lot_no=lot2, qty_on_hand=0, unit_cost=100)
    full = ErpStockLot(id=str(uuid4()), item_code="RAW-HSG-04", warehouse_code="WH-RAW", location_bin="Z-03", lot_no=lot2, qty_on_hand=5, unit_cost=100)
    db.add_all([empty, full])
    db.commit()
    record_inventory_txn(db, {"txnType": "ISSUE", "txnDate": D, "itemCode": "RAW-HSG-04", "warehouseCode": "WH-RAW", "lotNo": lot2, "qty": 3}, "t")
    db.refresh(full)
    assert float(full.qty_on_hand) == 2


def test_subcontract_complete_backflushes_materials(db):
    from app.models import ErpInvTxn
    from app.services.erp_mfg_ops_service import complete_subcontract_order, create_subcontract_order

    sub = create_subcontract_order(
        db,
        {
            "partnerCode": "SUP-002",
            "productItemCode": "ASM-PWR-02",
            "qtyOrdered": 2,
            "unitFeeKrw": 15000,
            "orderDate": D,
            "dueDate": D,
            "materials": [{"itemCode": "RAW-HSG-04", "qtyPerUnit": 1.0, "issuedQty": 0.0}],
        },
        "t",
    )["subcontract"]
    res = complete_subcontract_order(db, sub["id"], {"receivedDate": D, "qtyReceived": 2}, "t")
    assert res["subcontract"]["state"] == "COMPLETED"
    issued = db.query(ErpInvTxn).filter(ErpInvTxn.ref_doc_type == "SUB", ErpInvTxn.ref_doc_id == sub["subNo"], ErpInvTxn.txn_type == "ISSUE").all()
    assert issued and sum(float(t.qty) for t in issued) == 2
