"""Sales & Distribution (SD) service: Quotes, Sales Orders, Credit Guard, ATP, Shipments, Billing (Single Posting), AR."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpArPayment,
    ErpBomBaseline,
    ErpCurrencyRate,
    ErpCustomerPriceList,
    ErpItem,
    ErpPartner,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesQuote,
    ErpStockLot,
    TxLedger,
    User,
)
from app.services.bom_service import compute_baseline_rollup
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn
from app.services.workflow_service import create_workflow_case


def _resolve_customer_contract_price(
    db: Session, partner_code: str, item_code: str, currency: str
) -> float | None:
    today_s = date.today().isoformat()
    row = (
        db.query(ErpCustomerPriceList)
        .filter(
            ErpCustomerPriceList.partner_code == partner_code,
            ErpCustomerPriceList.item_code == item_code,
            ErpCustomerPriceList.currency == currency,
            ErpCustomerPriceList.valid_until >= today_s,
        )
        .order_by(ErpCustomerPriceList.updated_at.desc())
        .first()
    )
    if not row:
        row = (
            db.query(ErpCustomerPriceList)
            .filter(
                ErpCustomerPriceList.partner_code == partner_code,
                ErpCustomerPriceList.item_code == item_code,
                ErpCustomerPriceList.valid_until >= today_s,
            )
            .order_by(ErpCustomerPriceList.updated_at.desc())
            .first()
        )
    return float(row.unit_price) if row and float(row.unit_price or 0) > 0 else None


def _item_std_unit_cost(db: Session, item_code: str, fallback: float = 0.0) -> float:
    bl = (
        db.query(ErpBomBaseline)
        .filter(
            ErpBomBaseline.product_item_code == item_code,
            ErpBomBaseline.state == "RELEASED",
            ErpBomBaseline.view_kind.in_(["MBOM", "EBOM"]),
        )
        .order_by(ErpBomBaseline.view_kind.desc(), ErpBomBaseline.version.desc())
        .first()
    )
    if bl:
        rollup = compute_baseline_rollup(db, bl.id)
        if rollup["totalStandardCost"] > 0:
            return float(rollup["totalStandardCost"])
    return float(fallback)


def _serialize_order(so: ErpSalesOrder, lines: list[ErpSalesOrderLine], payments: list[ErpArPayment]) -> dict[str, Any]:
    remaining_krw = max(0.0, round(float(so.total_krw) - float(so.paid_krw)))
    return {
        "id": so.id,
        "soNo": so.so_no,
        "quoteId": so.quote_id,
        "partnerCode": so.partner_code,
        "partnerName": so.partner_name,
        "orderDate": so.order_date,
        "dueDate": so.due_date,
        "currency": so.currency,
        "exchangeRate": float(so.exchange_rate),
        "totalSupply": round(float(so.total_supply), 2),
        "totalVat": round(float(so.total_vat), 2),
        "totalKrw": round(float(so.total_krw)),
        "paidKrw": round(float(so.paid_krw)),
        "arBalanceKrw": remaining_krw,
        "state": so.state,
        "linkedTxId": so.linked_tx_id,
        "billedDate": so.billed_date,
        "workflowCaseId": so.workflow_case_id,
        "note": so.note,
        "createdBy": so.created_by,
        "lines": [
            {
                "id": ln.id,
                "itemCode": ln.item_code,
                "itemName": ln.item_name,
                "qtyOrdered": float(ln.qty_ordered),
                "qtyShipped": float(ln.qty_shipped),
                "uom": ln.uom,
                "unitPrice": float(ln.unit_price),
                "supplyAmt": round(float(ln.supply_amt), 2),
                "vatAmt": round(float(ln.vat_amt), 2),
                "stdUnitCost": float(ln.std_unit_cost),
            }
            for ln in lines
        ],
        "payments": [
            {
                "id": p.id,
                "payDate": p.pay_date,
                "amountKrw": round(float(p.amount_krw)),
                "method": p.method,
                "note": p.note,
            }
            for p in payments
        ],
    }


def get_sales_overview(db: Session) -> dict[str, Any]:
    quotes = db.query(ErpSalesQuote).order_by(ErpSalesQuote.quote_date.desc(), ErpSalesQuote.created_at.desc()).all()
    orders = db.query(ErpSalesOrder).order_by(ErpSalesOrder.order_date.desc(), ErpSalesOrder.created_at.desc()).all()
    all_lines = db.query(ErpSalesOrderLine).all()
    all_pays = db.query(ErpArPayment).order_by(ErpArPayment.pay_date.desc()).all()

    lines_by_so: dict[str, list[ErpSalesOrderLine]] = {}
    for ln in all_lines:
        lines_by_so.setdefault(ln.so_id, []).append(ln)
    pays_by_so: dict[str, list[ErpArPayment]] = {}
    for p in all_pays:
        pays_by_so.setdefault(p.so_id, []).append(p)

    ser_orders = [_serialize_order(so, lines_by_so.get(so.id, []), pays_by_so.get(so.id, [])) for so in orders]

    # ATP (Available-to-Promise) per finished/service item
    fg_items = db.query(ErpItem).filter(ErpItem.item_type.in_(["FINISHED", "SERVICE", "SEMI"])).all()
    lots = db.query(ErpStockLot).all()
    open_so_qty: dict[str, float] = {}
    for so in orders:
        if so.state in {"HOLD_CREDIT", "CONFIRMED", "PARTIAL_SHIPPED"}:
            for ln in lines_by_so.get(so.id, []):
                rem = max(0.0, float(ln.qty_ordered) - float(ln.qty_shipped))
                open_so_qty[ln.item_code] = open_so_qty.get(ln.item_code, 0.0) + rem

    atp_list: list[dict[str, Any]] = []
    for it in fg_items:
        it_lots = [l for l in lots if l.item_code == it.item_code and l.warehouse_code != "WH-QUAR"]
        on_hand = sum(float(l.qty_on_hand) for l in it_lots)
        reserved = sum(float(l.qty_reserved) + float(l.qty_quarantine) for l in it_lots)
        avail = max(0.0, round(on_hand - reserved, 4))
        committed = round(open_so_qty.get(it.item_code, 0.0), 4)
        atp_list.append(
            {
                "itemCode": it.item_code,
                "itemName": it.name,
                "onHand": round(on_hand, 4),
                "reserved": round(reserved, 4),
                "availableStock": avail,
                "openOrderDemand": committed,
                "netAtp": round(avail - committed, 4),
            }
        )

    # AR Aging buckets based on billed_date or due_date vs today
    today = date.today()
    aging = {"bucket0_30": 0, "bucket31_60": 0, "bucket61Plus": 0}
    ar_outstanding = 0
    # 매출채권은 원장에 매출 확정한 금액(부가세 포함)에서 입금액을 뺀 값이다. 부분 출하 후 청구한 수주도 포함한다.
    billed_gross: dict[str, int] = {}
    linked_ids = {o["linkedTxId"]: o["soNo"] for o in ser_orders if o.get("linkedTxId")}
    for t in db.query(TxLedger).filter(TxLedger.tx_type == "매출").all():
        so_no = t.source_doc_id if t.source_doc_type == "SO" else linked_ids.get(t.tx_id)
        if t.source_doc_type == "ETAX_CANCEL" and t.tx_id.endswith("-CXL"):
            so_no = linked_ids.get(t.tx_id[: -len("-CXL")]) or so_no
        if so_no:
            billed_gross[so_no] = billed_gross.get(so_no, 0) + int(t.supply_amt or 0) + int(t.vat_amt or 0)
    for so_dict in ser_orders:
        bal = max(0, billed_gross.get(so_dict["soNo"], 0) - int(so_dict["paidKrw"] or 0))
        if bal > 0:
            ar_outstanding += bal
            ref_str = so_dict["billedDate"] or so_dict["dueDate"] or so_dict["orderDate"]
            try:
                days = (today - date.fromisoformat(ref_str[:10])).days
            except Exception:
                days = 0
            if days <= 30:
                aging["bucket0_30"] += bal
            elif days <= 60:
                aging["bucket31_60"] += bal
            else:
                aging["bucket61Plus"] += bal

    open_backlog = sum(
        round(
            sum(max(0.0, ln["qtyOrdered"] - ln["qtyShipped"]) * ln["unitPrice"] for ln in o["lines"])
            * o["exchangeRate"]
        )
        for o in ser_orders
        if o["state"] in {"HOLD_CREDIT", "CONFIRMED", "PARTIAL_SHIPPED"}
    )
    avg_margin = round(sum(float(q.margin_pct) for q in quotes) / max(1, len(quotes)), 1)

    return {
        "kpis": {
            "openQuoteCount": sum(1 for q in quotes if q.state == "OPEN"),
            "openOrderBacklogKrw": round(open_backlog),
            "arOutstandingKrw": round(ar_outstanding),
            "avgMarginPct": avg_margin,
        },
        "arAging": aging,
        "atp": atp_list,
        "quotes": [
            {
                "id": q.id,
                "quoteNo": q.quote_no,
                "partnerCode": q.partner_code,
                "partnerName": q.partner_name,
                "quoteDate": q.quote_date,
                "validUntil": q.valid_until,
                "currency": q.currency,
                "exchangeRate": float(q.exchange_rate),
                "totalSupply": round(float(q.total_supply), 2),
                "totalVat": round(float(q.total_vat), 2),
                "totalKrw": round((float(q.total_supply) + float(q.total_vat)) * float(q.exchange_rate or 1.0)),
                "estCostKrw": round(float(q.est_cost_krw)),
                "marginPct": float(q.margin_pct),
                "lines": list(q.lines_json or []),
                "state": q.state,
                "workflowCaseId": q.workflow_case_id,
                "note": q.note,
            }
            for q in quotes
        ],
        "orders": ser_orders,
    }


def create_sales_quote(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    partner_code = str(payload.get("partnerCode") or "").strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first()
    if not partner:
        raise ValueError(f"고객사 거래처코드 '{partner_code}' 를 찾을 수 없습니다.")

    raw_lines = list(payload.get("lines") or [])
    if not raw_lines:
        raise ValueError("최소 1개 이상의 견적 품목을 입력하세요.")

    currency = str(payload.get("currency") or partner.currency or "KRW").strip().upper()
    rate_row = db.query(ErpCurrencyRate).filter(ErpCurrencyRate.currency == currency).first()
    fx_rate = float(payload.get("exchangeRate") or (rate_row.krw_rate if rate_row else 1.0))
    quote_date = str(payload.get("quoteDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    valid_until = str(payload.get("validUntil") or quote_date)[:10]

    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    norm_lines: list[dict[str, Any]] = []
    tot_supply = 0.0
    tot_vat = 0.0
    tot_cost_krw = 0.0

    for raw in raw_lines:
        c_code = str(raw.get("itemCode") or "").strip().upper()
        it = item_map.get(c_code)
        if not it:
            raise ValueError(f"품목코드 '{c_code}' 를 찾을 수 없습니다.")
        qty = float(raw.get("qty") or 0.0)
        if qty <= 0:
            raise ValueError("견적 수량은 0보다 커야 합니다.")
        if raw.get("unitPrice") is not None:
            unit_price = float(raw.get("unitPrice"))
        else:
            contract_p = _resolve_customer_contract_price(db, partner.partner_code, c_code, currency)
            unit_price = contract_p if contract_p is not None else float(round(it.standard_cost * 1.4))
        supply = round(qty * unit_price, 2)
        vat = round(supply * 0.1) if currency == "KRW" else 0.0
        std_cost = _item_std_unit_cost(db, c_code, float(it.standard_cost))
        tot_supply += supply
        tot_vat += vat
        tot_cost_krw += qty * std_cost
        norm_lines.append(
            {
                "itemCode": c_code,
                "itemName": it.name,
                "qty": qty,
                "uom": it.uom,
                "unitPrice": unit_price,
                "supplyAmt": supply,
                "vatAmt": vat,
                "stdUnitCost": std_cost,
            }
        )

    krw_supply = tot_supply * fx_rate
    margin_pct = round(((krw_supply - tot_cost_krw) / krw_supply) * 100.0, 1) if krw_supply > 0 else 0.0

    from app.services.erp_crud_service import next_doc_no

    quote_no = next_doc_no(db, ErpSalesQuote, ErpSalesQuote.quote_no, "QT")

    wf_case_id = ""
    if margin_pct < 15.0:
        wf = create_workflow_case(
            db=db,
            blueprint_code="SAL-01",
            title=f"[{quote_no}] {partner.name} 목표 마진 미달({margin_pct}%) 특수가 승인",
            author=actor,
            body=str(payload.get("note") or "목표 영업마진 15% 미만 특수가 견적 예외 승인"),
            facts={"quoteNo": quote_no, "partner": partner.name, "marginPct": margin_pct, "krwSupply": round(krw_supply)},
            priority="HIGH",
        )
        wf_case_id = wf.id

    q = ErpSalesQuote(
        id=str(uuid4()),
        quote_no=quote_no,
        partner_code=partner.partner_code,
        partner_name=partner.name,
        quote_date=quote_date,
        valid_until=valid_until,
        currency=currency,
        exchange_rate=fx_rate,
        total_supply=round(tot_supply, 2),
        total_vat=round(tot_vat, 2),
        est_cost_krw=round(tot_cost_krw, 2),
        margin_pct=margin_pct,
        lines_json=norm_lines,
        state="OPEN",
        workflow_case_id=wf_case_id,
        note=str(payload.get("note") or ""),
        created_by=actor.email,
    )
    db.add(q)
    db.commit()
    return {
        "quote": {
            "id": q.id,
            "quoteNo": q.quote_no,
            "partnerName": q.partner_name,
            "marginPct": q.margin_pct,
            "workflowCaseId": q.workflow_case_id,
            "state": q.state,
        }
    }


def create_sales_order(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    quote_id = str(payload.get("quoteId") or "").strip()
    q_row: ErpSalesQuote | None = None
    if quote_id:
        q_row = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == quote_id).first()
        if not q_row:
            raise ValueError("견적서(Quote)를 찾을 수 없습니다.")
        if q_row.state == "CONVERTED":
            raise ValueError("이미 수주서(SO)로 전환된 견적서입니다.")
        if q_row.state != "OPEN":
            raise ValueError("진행 중인 견적서만 수주로 전환할 수 있습니다.")
        if q_row.workflow_case_id:
            from app.models import ErpWorkflowCase

            qcase = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == q_row.workflow_case_id).first()
            if qcase is not None and qcase.state != "SUCCEEDED":
                raise ValueError("견적 결재(특별 단가·마진 미달)가 승인된 뒤에 수주로 전환할 수 있습니다.")

    partner_code = str(payload.get("partnerCode") or (q_row.partner_code if q_row else "")).strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first()
    if not partner:
        raise ValueError(f"고객사 거래처코드 '{partner_code}' 를 찾을 수 없습니다.")

    raw_lines = list(payload.get("lines") or (q_row.lines_json if q_row else []))
    if not raw_lines:
        raise ValueError("최소 1개 이상의 수주 품목을 입력하세요.")

    currency = str(payload.get("currency") or (q_row.currency if q_row else partner.currency) or "KRW").strip().upper()
    rate_row = db.query(ErpCurrencyRate).filter(ErpCurrencyRate.currency == currency).first()
    fx_rate = float(payload.get("exchangeRate") or (q_row.exchange_rate if q_row else (rate_row.krw_rate if rate_row else 1.0)))
    order_date = str(payload.get("orderDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    due_date = str(payload.get("dueDate") or order_date)[:10]

    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    so_id = str(uuid4())
    from app.services.erp_crud_service import next_doc_no

    so_no = next_doc_no(db, ErpSalesOrder, ErpSalesOrder.so_no, "SO")

    built_lines: list[ErpSalesOrderLine] = []
    tot_supply = 0.0
    tot_vat = 0.0
    for raw in raw_lines:
        c_code = str(raw.get("itemCode") or "").strip().upper()
        it = item_map.get(c_code)
        if not it:
            raise ValueError(f"품목코드 '{c_code}' 를 찾을 수 없습니다.")
        qty = float(raw.get("qtyOrdered") if raw.get("qtyOrdered") is not None else (raw.get("qty") or 0.0))
        if qty <= 0:
            raise ValueError("수주 수량은 0보다 커야 합니다.")
        if raw.get("unitPrice") is not None:
            unit_price = float(raw.get("unitPrice"))
        else:
            contract_p = _resolve_customer_contract_price(db, partner.partner_code, c_code, currency)
            unit_price = contract_p if contract_p is not None else float(round(it.standard_cost * 1.4))
        supply = round(qty * unit_price, 2)
        vat = round(supply * 0.1) if currency == "KRW" else 0.0
        tot_supply += supply
        tot_vat += vat
        std_cost = _item_std_unit_cost(db, c_code, float(it.standard_cost))
        built_lines.append(
            ErpSalesOrderLine(
                id=str(uuid4()),
                so_id=so_id,
                item_code=c_code,
                item_name=it.name,
                qty_ordered=qty,
                qty_shipped=0.0,
                uom=it.uom,
                unit_price=unit_price,
                supply_amt=supply,
                vat_amt=vat,
                std_unit_cost=std_cost,
            )
        )

    total_krw = round((tot_supply + tot_vat) * fx_rate)

    # Credit Limit check against unpaid orders for this customer
    existing_ar = sum(
        max(0.0, float(o.total_krw) - float(o.paid_krw))
        for o in db.query(ErpSalesOrder).filter(
            ErpSalesOrder.partner_code == partner.partner_code,
            ErpSalesOrder.state.notin_(["CANCELLED", "CLOSED"]),
        ).all()
    )
    credit_limit = float(partner.credit_limit or 0.0)
    over_credit = credit_limit > 0 and (existing_ar + total_krw) > credit_limit

    so_state = "HOLD_CREDIT" if over_credit else "CONFIRMED"
    wf_case_id = ""
    if over_credit:
        wf = create_workflow_case(
            db=db,
            blueprint_code="SAL-01",
            title=f"[{so_no}] {partner.name} 여신한도 초과 수주 승인 ({round(existing_ar + total_krw):,}원)",
            author=actor,
            body=f"여신한도 {round(credit_limit):,}원 대비 누적 채권+신규수주 {round(existing_ar + total_krw):,}원",
            facts={"soNo": so_no, "partner": partner.name, "creditLimit": round(credit_limit), "exposure": round(existing_ar + total_krw)},
            priority="URGENT",
        )
        wf_case_id = wf.id

    so = ErpSalesOrder(
        id=so_id,
        so_no=so_no,
        quote_id=quote_id,
        partner_code=partner.partner_code,
        partner_name=partner.name,
        order_date=order_date,
        due_date=due_date,
        currency=currency,
        exchange_rate=fx_rate,
        total_supply=round(tot_supply, 2),
        total_vat=round(tot_vat, 2),
        total_krw=total_krw,
        paid_krw=0.0,
        state=so_state,
        workflow_case_id=wf_case_id,
        note=str(payload.get("note") or (q_row.note if q_row else "")),
        created_by=actor.email,
    )
    db.add(so)
    db.add_all(built_lines)
    if q_row:
        q_row.state = "CONVERTED"
    db.commit()
    db.refresh(so)
    return {"so": _serialize_order(so, built_lines, [])}


def approve_so_credit_hold(db: Session, so_id: str) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서(SO)를 찾을 수 없습니다.")
    if so.state != "HOLD_CREDIT":
        raise ValueError("여신 보류 상태의 수주서만 해제할 수 있습니다.")
    from app.services.workflow_service import cancel_workflow_case

    # 관리자가 결재 없이 직접 해제하면 남은 여신 결재는 닫는다
    cancel_workflow_case(db, so.workflow_case_id, f"수주 {so.so_no} 여신 보류를 관리자가 직접 해제해 결재를 닫았습니다.")
    so.state = "CONFIRMED"
    db.commit()
    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    pays = db.query(ErpArPayment).filter(ErpArPayment.so_id == so.id).all()
    return {"so": _serialize_order(so, lines, pays)}


def ship_sales_order(
    db: Session,
    *,
    so_id: str,
    ship_date: str,
    warehouse_code: str,
    line_ships: list[dict[str, Any]] | None,
    actor_name: str,
) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서(SO)를 찾을 수 없습니다.")
    if so.state == "HOLD_CREDIT":
        raise ValueError("여신한도를 넘어 보류된 수주입니다. 여신 결재가 승인된 뒤 출하할 수 있습니다.")
    if so.state in {"CANCELLED", "CLOSED", "BILLED"}:
        raise ValueError("현재 상태에서는 출하할 수 없습니다.")

    s_date = str(ship_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, s_date)

    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    req_map = {str(r.get("lineId")): float(r.get("qtyShipped") or 0.0) for r in (line_ships or []) if r.get("lineId")}
    shipped_any = False

    for ln in lines:
        rem = max(0.0, float(ln.qty_ordered) - float(ln.qty_shipped))
        ship_qty = req_map.get(ln.id, rem) if not req_map else req_map.get(ln.id, 0.0)
        if ship_qty <= 0:
            continue
        if ship_qty > rem + 1e-6:
            raise ValueError(f"{ln.item_code} 출하 수량({ship_qty:g})이 미출하 잔량({rem:g})을 초과합니다.")

        # Allocate from matching lots (excluding WH-QUAR, preferring specified warehouse)
        lots = (
            db.query(ErpStockLot)
            .filter(
                ErpStockLot.item_code == ln.item_code,
                ErpStockLot.warehouse_code != "WH-QUAR",
                ErpStockLot.qty_on_hand > 0,
            )
            .order_by(ErpStockLot.received_date.asc())
            .all()
        )
        preferred = [l for l in lots if l.warehouse_code == (warehouse_code or "WH-FG")] + [
            l for l in lots if l.warehouse_code != (warehouse_code or "WH-FG")
        ]
        avail_sum = sum(max(0.0, float(l.qty_on_hand) - float(l.qty_reserved) - float(l.qty_quarantine)) for l in preferred)
        if avail_sum < ship_qty - 1e-6:
            raise ValueError(f"출하 재고 부족: {ln.item_code} 보유 {avail_sum:g}, 요청 {ship_qty:g}")

        to_issue = ship_qty
        for lot in preferred:
            if to_issue <= 1e-6:
                break
            lot_avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved) - float(lot.qty_quarantine))
            take = min(to_issue, lot_avail)
            if take <= 0:
                continue
            record_inventory_txn(
                db,
                {
                    "txnType": "ISSUE",
                    "txnDate": s_date,
                    "itemCode": ln.item_code,
                    "warehouseCode": lot.warehouse_code,
                    "lotNo": lot.lot_no,
                    "locationBin": lot.location_bin,
                    "qty": take,
                    "refDocType": "SO",
                    "refDocId": so.so_no,
                    "note": f"{so.so_no} 고객 출하 ({so.partner_name})",
                },
                actor_name=actor_name,
                auto_commit=False,
            )
            to_issue = round(to_issue - take, 4)
        if to_issue > 1e-6:
            raise ValueError(f"출하 재고 부족: {ln.item_code} {to_issue:g}개를 출고할 Lot이 없습니다.")

        ln.qty_shipped = round(float(ln.qty_shipped) + ship_qty, 4)
        shipped_any = True

    if not shipped_any:
        raise ValueError("출하할 수량이 없습니다.")

    all_shipped = all(float(ln.qty_shipped) >= float(ln.qty_ordered) - 1e-6 for ln in lines)
    so.state = "SHIPPED" if all_shipped else "PARTIAL_SHIPPED"
    db.commit()
    pays = db.query(ErpArPayment).filter(ErpArPayment.so_id == so.id).all()
    return {"so": _serialize_order(so, lines, pays)}


def bill_sales_order(db: Session, *, so_id: str, bill_date: str, invoice_no: str = "") -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서(SO)를 찾을 수 없습니다.")
    if so.state not in {"PARTIAL_SHIPPED", "SHIPPED", "BILLED", "CLOSED"}:
        raise ValueError("출하 완료 또는 부분 출하된 수주서만 매출 확정(세금계산서 발행)을 실행할 수 있습니다.")

    b_date = str(bill_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, b_date)

    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    pays = db.query(ErpArPayment).filter(ErpArPayment.so_id == so.id).all()
    shipped_total_krw = round(
        sum(float(ln.qty_shipped) * float(ln.unit_price) for ln in lines) * float(so.exchange_rate or 1.0)
    )
    # 이미 매출 확정한 금액 (부분 출하분을 먼저 청구한 경우). 추가 출하분만 새로 청구한다.
    billed_rows = (
        db.query(TxLedger)
        .filter(TxLedger.tx_type == "매출", TxLedger.source_doc_type == "SO", TxLedger.source_doc_id == so.so_no)
        .all()
    )
    billed_supply = sum(int(t.supply_amt or 0) for t in billed_rows)
    billed_ids = {t.tx_id for t in billed_rows}
    if so.linked_tx_id and so.linked_tx_id not in billed_ids:
        linked = db.query(TxLedger).filter(TxLedger.tx_id == so.linked_tx_id).first()
        billed_supply += int(linked.supply_amt or 0) if linked else 0
        billed_ids.add(so.linked_tx_id)
    # 연결된 세금계산서를 취소한 금액(-CXL 전표)은 청구액에서 빼서 다시 매출 확정할 수 있게 한다
    if billed_ids:
        cxl_rows = (
            db.query(TxLedger)
            .filter(TxLedger.source_doc_type == "ETAX_CANCEL", TxLedger.tx_id.in_([f"{i}-CXL" for i in billed_ids]))
            .all()
        )
        billed_supply += sum(int(t.supply_amt or 0) for t in cxl_rows)
    if so.linked_tx_id and shipped_total_krw - billed_supply <= 10:
        return {"billed": True, "deduplicated": True, "ledgerTxId": so.linked_tx_id, "so": _serialize_order(so, lines, pays)}

    shipped_supply_krw = shipped_total_krw - (billed_supply if so.linked_tx_id else 0)
    shipped_vat_krw = round(shipped_supply_krw * 0.1) if so.currency == "KRW" else 0
    if shipped_supply_krw <= 0:
        raise ValueError("출하된 금액이 0원이어서 매출 확정할 수 없습니다.")
    first_link = so.linked_tx_id

    existing = (
        db.query(TxLedger)
        .filter(
            TxLedger.tx_type == "매출",
            TxLedger.vendor == so.partner_name,
        )
        .all()
    )
    # 같은 날 직접 입력한 전표, 또는 매출확정 전에 먼저 발행한 세금계산서 전표(날짜 무관)를 같은 매출로 본다
    existing = [t for t in existing if t.tx_date == b_date or t.source_doc_type == "ETAX"]
    # 다른 수주에 이미 연결됐거나 다른 원천 문서가 있는 전표는 이 수주의 중복 전표로 보지 않는다
    linked_elsewhere = {
        x.linked_tx_id for x in db.query(ErpSalesOrder).filter(ErpSalesOrder.id != so.id, ErpSalesOrder.linked_tx_id != "").all()
    }
    # AS 티켓·발주에 연결된 전표와 취소된 세금계산서 전표도 뺀다 (자기 수주 연결은 아래에서 다시 넣는다)
    from app.services.ledger_service import tx_ids_unavailable_for_dedupe

    linked_elsewhere |= tx_ids_unavailable_for_dedupe(db) - ({so.linked_tx_id} if so.linked_tx_id else set())
    # 이 수주로 이미 매출 확정한 전표는 추가 청구분의 중복 후보에서 뺀다
    linked_elsewhere |= {t.tx_id for t in billed_rows}
    if so.linked_tx_id:
        linked_elsewhere.add(so.linked_tx_id)
    matched = next(
        (
            t
            for t in existing
            if abs(int(t.supply_amt) - shipped_supply_krw) <= 10
            and t.tx_id not in linked_elsewhere
            and (t.source_doc_type == "ETAX" or not (t.source_doc_type and str(t.source_doc_id or "") != so.so_no))
        ),
        None,
    )
    deduplicated = False

    if matched:
        so.linked_tx_id = first_link or matched.tx_id
        deduplicated = True
    else:
        tx_id = f"TXSO-{so.so_no}"
        if db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
            tx_id = f"TXSO-{so.so_no}-{str(uuid4())[:4].upper()}"
        db.add(
            TxLedger(
                tx_id=tx_id,
                tx_date=b_date,
                evidence_type="전자세금계산서" if so.currency == "KRW" else "영세율세금계산서",
                tx_type="매출",
                vendor=so.partner_name,
                description=f"{so.so_no} 매출확정{' (추가 출하분)' if first_link else ''}{' · ' + invoice_no if invoice_no else ''}",
                supply_amt=shipped_supply_krw,
                vat_amt=shipped_vat_krw,
                account_code="용역·상품매출",
                vat_deductible="Y",
                ai_confidence=1.0,
                confirmed="Y",
                source_doc_type="SO",
                source_doc_id=so.so_no,
            )
        )
        so.linked_tx_id = first_link or tx_id

    so.billed_date = b_date
    fully_shipped = all(float(ln.qty_shipped) >= float(ln.qty_ordered) - 1e-6 for ln in lines)
    if not fully_shipped:
        # 남은 수량을 계속 출하할 수 있도록 부분 출하 상태를 유지한다
        so.state = "PARTIAL_SHIPPED"
    elif so.paid_krw >= so.total_krw - 1:
        so.state = "CLOSED"
    else:
        so.state = "BILLED"
    db.commit()
    return {"billed": True, "deduplicated": deduplicated, "ledgerTxId": so.linked_tx_id, "so": _serialize_order(so, lines, pays)}


def record_ar_payment(
    db: Session,
    *,
    so_id: str,
    pay_date: str,
    amount_krw: float,
    method: str,
    note: str,
    actor_name: str,
) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서(SO)를 찾을 수 없습니다.")
    if amount_krw <= 0:
        raise ValueError("수금 금액은 0보다 커야 합니다.")
    remaining = max(0.0, float(so.total_krw) - float(so.paid_krw))
    if amount_krw > remaining + 100:
        raise ValueError(f"수금 금액({round(amount_krw):,}원)이 미수 잔액({round(remaining):,}원)을 초과합니다.")

    p_date = str(pay_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, p_date)
    db.add(
        ErpArPayment(
            id=str(uuid4()),
            so_id=so.id,
            so_no=so.so_no,
            partner_code=so.partner_code,
            partner_name=so.partner_name,
            pay_date=p_date,
            amount_krw=round(amount_krw),
            method=method or "BANK_TRANSFER",
            note=note,
            created_by=actor_name,
        )
    )
    so.paid_krw = round(float(so.paid_krw) + amount_krw)
    # 전량 출하·매출 확정(BILLED)된 수주만 종결한다. 선수금이면 상태를 유지해 출하·청구를 이어간다.
    if so.paid_krw >= so.total_krw - 1 and so.state == "BILLED":
        so.state = "CLOSED"
    db.commit()
    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    pays = db.query(ErpArPayment).filter(ErpArPayment.so_id == so.id).order_by(ErpArPayment.pay_date.desc()).all()
    return {"so": _serialize_order(so, lines, pays)}
