"""Sprint 4-2 Service: Inline Quick-Create (Partner/Item), ERP Document CRUD (Edit/Safe Delete/Duplicate), and Cross-ERP Data Alerts."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ErpApPayment,
    ErpArPayment,
    ErpAsAsset,
    ErpAsPmSchedule,
    ErpAsTicket,
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpCurrencyRate,
    ErpCustomerPriceList,
    ErpEtaxInvoice,
    ErpFixedAsset,
    ErpItem,
    ErpNcrReport,
    ErpPartner,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpReturnOrder,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesQuote,
    ErpSubcontractOrder,
    ErpVendorPriceList,
    ErpWarehouseTransferOrder,
    ErpWorkOrder,
    ErpWorkflowBlueprint,
    ErpWorkflowVersion,
)
from app.services.erp_finance_ops_service import _calc_asset_depr
from app.services.erp_mfg_ops_service import _serialize_pm
from app.services.purchasing_service import _serialize_po
from app.services.sales_service import _item_std_unit_cost, _serialize_order


def next_doc_no(db: Session, model: Any, no_col: Any, prefix: str, year: str | int | None = None, width: int = 3) -> str:
    """Generate a strictly monotonic, collision-safe document number even after deletions."""
    yr = str(year or datetime.now(timezone.utc).year)
    head = f"{prefix}-{yr}-"
    rows = db.query(no_col).filter(no_col.like(f"{head}%")).all()
    max_seq = 0
    for (val,) in rows:
        s = str(val or "")
        tail = s[len(head) :]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    seq_key = f"doc_seq:{head}"
    seq_row = db.query(CompanyConfig).filter(CompanyConfig.key == seq_key).first()
    stored_seq = 0
    if seq_row and str(seq_row.value or "").strip().isdigit():
        stored_seq = int(str(seq_row.value).strip())
    seq = max(max_seq, stored_seq) + 1
    cand = f"{head}{seq:0{width}d}"
    while db.query(model).filter(no_col == cand).first():
        seq += 1
        cand = f"{head}{seq:0{width}d}"
    if seq_row:
        seq_row.value = str(seq)
    else:
        db.add(CompanyConfig(key=seq_key, value=str(seq), description=f"Monotonic sequence for {head}"))
    db.flush()
    return cand


def _next_partner_code(db: Session, partner_type: str) -> str:
    prefix = "CUS-" if partner_type == "CUSTOMER" else "SUP-" if partner_type == "SUPPLIER" else "PTN-"
    existing = {p.partner_code for p in db.query(ErpPartner).all()}
    idx = 1
    while f"{prefix}{idx:03d}" in existing:
        idx += 1
    return f"{prefix}{idx:03d}"


def _next_item_code(db: Session, item_type: str) -> str:
    prefix_map = {
        "FINISHED": "PRD-",
        "SEMI": "ASM-",
        "RAW": "RAW-",
        "SERVICE": "SVC-",
        "CONSUMABLE": "PKG-",
    }
    prefix = prefix_map.get(item_type, "ITM-")
    existing = {i.item_code for i in db.query(ErpItem).all()}
    idx = 1
    while f"{prefix}{idx:03d}" in existing:
        idx += 1
    return f"{prefix}{idx:03d}"


# ==================== 1. Inline Quick-Create Partner / Item ====================


def quick_create_partner(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("거래처명을 입력하세요.")
    p_type = str(payload.get("partnerType") or "CUSTOMER").strip().upper()
    if p_type not in {"CUSTOMER", "SUPPLIER", "BOTH"}:
        p_type = "CUSTOMER"
    code = str(payload.get("partnerCode") or "").strip().upper() or _next_partner_code(db, p_type)
    if db.query(ErpPartner).filter(ErpPartner.partner_code == code).first():
        raise ValueError(f"거래처코드 '{code}'가 이미 존재합니다.")

    row = ErpPartner(
        partner_code=code,
        name=name,
        biz_no=str(payload.get("bizNo") or "").strip(),
        partner_type=p_type,
        contact_name=str(payload.get("contactName") or "").strip(),
        contact_email=str(payload.get("contactEmail") or "").strip(),
        contact_phone=str(payload.get("contactPhone") or "").strip(),
        payment_terms=str(payload.get("paymentTerms") or "NET30").strip().upper(),
        currency=str(payload.get("currency") or "KRW").strip().upper(),
        credit_limit=max(0, int(round(float(payload.get("creditLimit") or 0.0)))),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "partner": {
            "id": row.id,
            "partnerCode": row.partner_code,
            "name": row.name,
            "bizNo": row.biz_no,
            "partnerType": row.partner_type,
            "contactName": row.contact_name,
            "contactEmail": row.contact_email,
            "contactPhone": row.contact_phone,
            "paymentTerms": row.payment_terms,
            "currency": row.currency,
            "creditLimit": float(row.credit_limit or 0),
        }
    }


def quick_create_item(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("품목명을 입력하세요.")
    i_type = str(payload.get("itemType") or "FINISHED").strip().upper()
    if i_type not in {"FINISHED", "SEMI", "RAW", "CONSUMABLE", "SERVICE"}:
        i_type = "FINISHED"
    code = str(payload.get("itemCode") or "").strip().upper() or _next_item_code(db, i_type)
    if db.query(ErpItem).filter(ErpItem.item_code == code).first():
        raise ValueError(f"품목코드 '{code}'가 이미 존재합니다.")

    row = ErpItem(
        item_code=code,
        name=name,
        item_type=i_type,
        spec=str(payload.get("spec") or "").strip(),
        uom=str(payload.get("uom") or "EA").strip().upper(),
        standard_cost=max(0, int(round(float(payload.get("standardCost") or 0.0)))),
        currency=str(payload.get("currency") or "KRW").strip().upper(),
        lead_time_days=max(0, int(payload.get("leadTimeDays") or 5)),
        safety_stock=max(0.0, float(payload.get("safetyStock") or 10.0)),
        rev_label="Rev.A",
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "item": {
            "id": row.id,
            "itemCode": row.item_code,
            "name": row.name,
            "itemType": row.item_type,
            "spec": row.spec,
            "uom": row.uom,
            "standardCost": float(row.standard_cost or 0),
            "currency": row.currency,
            "safetyStock": float(row.safety_stock or 0),
        }
    }


def sync_partner_name_references(db: Session, partner_code: str, new_name: str) -> None:
    if not partner_code or not new_name:
        return
    for so in db.query(ErpSalesOrder).filter(ErpSalesOrder.partner_code == partner_code).all():
        so.partner_name = new_name
    for qt in db.query(ErpSalesQuote).filter(ErpSalesQuote.partner_code == partner_code).all():
        qt.partner_name = new_name
    for po in db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.partner_code == partner_code).all():
        po.partner_name = new_name
    for cp in db.query(ErpCustomerPriceList).filter(ErpCustomerPriceList.partner_code == partner_code).all():
        cp.partner_name = new_name
    for vp in db.query(ErpVendorPriceList).filter(ErpVendorPriceList.partner_code == partner_code).all():
        vp.partner_name = new_name
    for ret in db.query(ErpReturnOrder).filter(ErpReturnOrder.partner_code == partner_code).all():
        ret.partner_name = new_name
    for sub in db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.partner_code == partner_code).all():
        sub.partner_name = new_name
    for ast in db.query(ErpAsAsset).filter(ErpAsAsset.partner_code == partner_code).all():
        ast.partner_name = new_name
    for tkt in db.query(ErpAsTicket).filter(ErpAsTicket.partner_code == partner_code).all():
        tkt.partner_name = new_name
    for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.partner_code == partner_code).all():
        pm.partner_name = new_name
    for inv in db.query(ErpEtaxInvoice).filter(ErpEtaxInvoice.partner_code == partner_code).all():
        inv.partner_name = new_name


def sync_item_name_references(db: Session, item_code: str, new_name: str) -> None:
    if not item_code or not new_name:
        return
    for ln in db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.item_code == item_code).all():
        ln.item_name = new_name
    for ln in db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.item_code == item_code).all():
        ln.item_name = new_name
    for cp in db.query(ErpCustomerPriceList).filter(ErpCustomerPriceList.item_code == item_code).all():
        cp.item_name = new_name
    for vp in db.query(ErpVendorPriceList).filter(ErpVendorPriceList.item_code == item_code).all():
        vp.item_name = new_name
    for bl in db.query(ErpBomBaseline).filter(ErpBomBaseline.product_item_code == item_code).all():
        bl.product_name = new_name
    for occ in db.query(ErpBomOccurrence).filter(ErpBomOccurrence.child_item_code == item_code).all():
        occ.child_item_name = new_name
    for pr in db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.item_code == item_code).all():
        pr.item_name = new_name
    for wo in db.query(ErpWorkOrder).filter(ErpWorkOrder.product_item_code == item_code).all():
        wo.product_name = new_name
    for ret in db.query(ErpReturnOrder).filter(ErpReturnOrder.item_code == item_code).all():
        ret.item_name = new_name
    for sub in db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.product_item_code == item_code).all():
        sub.product_name = new_name
    for ast in db.query(ErpAsAsset).filter(ErpAsAsset.product_item_code == item_code).all():
        ast.product_name = new_name
    for tkt in db.query(ErpAsTicket).filter(ErpAsTicket.product_item_code == item_code).all():
        tkt.product_name = new_name
    for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.product_item_code == item_code).all():
        pm.product_name = new_name
    for ncr in db.query(ErpNcrReport).filter(ErpNcrReport.item_code == item_code).all():
        ncr.item_name = new_name
    for wtr in db.query(ErpWarehouseTransferOrder).filter(ErpWarehouseTransferOrder.item_code == item_code).all():
        wtr.item_name = new_name


def quick_update_partner(db: Session, partner_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.query(ErpPartner).filter(ErpPartner.id == partner_id).first()
    if not row:
        raise ValueError("거래처를 찾을 수 없습니다.")
    old_name = row.name
    if payload.get("name") is not None:
        new_name = str(payload.get("name") or "").strip()
        if not new_name:
            raise ValueError("거래처명은 비울 수 없습니다.")
        row.name = new_name
    if payload.get("bizNo") is not None:
        row.biz_no = str(payload.get("bizNo") or "").strip()
    if payload.get("contactName") is not None:
        row.contact_name = str(payload.get("contactName") or "").strip()
    if payload.get("contactEmail") is not None:
        row.contact_email = str(payload.get("contactEmail") or "").strip()
    if payload.get("contactPhone") is not None:
        row.contact_phone = str(payload.get("contactPhone") or "").strip()
    if payload.get("paymentTerms") is not None:
        row.payment_terms = str(payload.get("paymentTerms") or "NET30").strip().upper()
    if payload.get("creditLimit") is not None:
        row.credit_limit = max(0, int(round(float(payload.get("creditLimit") or 0.0))))

    if row.name != old_name:
        sync_partner_name_references(db, row.partner_code, row.name)

    db.commit()
    db.refresh(row)
    return {
        "partner": {
            "id": row.id,
            "partnerCode": row.partner_code,
            "name": row.name,
            "bizNo": row.biz_no,
            "partnerType": row.partner_type,
            "contactName": row.contact_name,
            "contactEmail": row.contact_email,
            "contactPhone": row.contact_phone,
            "paymentTerms": row.payment_terms,
            "currency": row.currency,
            "creditLimit": float(row.credit_limit or 0),
        }
    }


def quick_update_item(db: Session, item_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.query(ErpItem).filter(ErpItem.id == item_id).first()
    if not row:
        raise ValueError("품목을 찾을 수 없습니다.")
    old_name = row.name
    if payload.get("name") is not None:
        new_name = str(payload.get("name") or "").strip()
        if not new_name:
            raise ValueError("품목명은 비울 수 없습니다.")
        row.name = new_name
    if payload.get("spec") is not None:
        row.spec = str(payload.get("spec") or "").strip()
    if payload.get("standardCost") is not None:
        row.standard_cost = max(0, int(round(float(payload.get("standardCost") or 0.0))))
    if payload.get("safetyStock") is not None:
        row.safety_stock = max(0.0, float(payload.get("safetyStock") or 0.0))
    if payload.get("leadTimeDays") is not None:
        row.lead_time_days = max(0, int(payload.get("leadTimeDays") or 5))

    if row.name != old_name:
        sync_item_name_references(db, row.item_code, row.name)

    db.commit()
    db.refresh(row)
    return {
        "item": {
            "id": row.id,
            "itemCode": row.item_code,
            "name": row.name,
            "itemType": row.item_type,
            "spec": row.spec,
            "uom": row.uom,
            "standardCost": float(row.standard_cost or 0),
            "currency": row.currency,
            "safetyStock": float(row.safety_stock or 0),
            "leadTimeDays": int(row.lead_time_days or 5),
        }
    }


# ==================== 2. Sales Order & Quote CRUD ====================


def _apply_credit_hold(db: Session, so: ErpSalesOrder, actor: Any = None) -> None:
    """수주 금액·거래처가 바뀌거나 복제될 때도 여신한도를 다시 확인해 넘으면 여신 보류로 돌린다.

    보류가 되면 여신 결재(SAL-01)를 올린다. 진행 중인 결재가 이미 있으면 그대로 쓴다.
    """
    if so.state not in {"CONFIRMED", "HOLD_CREDIT"}:
        return
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == so.partner_code).first()
    limit = float(partner.credit_limit or 0.0) if partner else 0.0
    if limit <= 0:
        return
    exposure = sum(
        max(0.0, float(o.total_krw) - float(o.paid_krw))
        for o in db.query(ErpSalesOrder)
        .filter(ErpSalesOrder.partner_code == so.partner_code, ErpSalesOrder.state.notin_(["CANCELLED", "CLOSED"]), ErpSalesOrder.id != so.id)
        .all()
    )
    if exposure + float(so.total_krw or 0) > limit:
        so.state = "HOLD_CREDIT"
        from app.models import ErpWorkflowCase
        from app.services.workflow_service import create_workflow_case

        cur = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == so.workflow_case_id).first() if so.workflow_case_id else None
        if cur is not None and cur.state in {"ACTIVE", "REWORK"}:
            return
        total = exposure + float(so.total_krw or 0)
        wf = create_workflow_case(
            db=db,
            blueprint_code="SAL-01",
            title=f"[{so.so_no}] {partner.name} 여신한도 초과 수주 승인 ({round(total):,}원)",
            author=actor,
            body=f"여신한도 {round(limit):,}원 대비 누적 채권+수주 {round(total):,}원 (수주 수정·복제)",
            facts={"soNo": so.so_no, "partner": partner.name, "creditLimit": round(limit), "exposure": round(total)},
            priority="URGENT",
        )
        so.workflow_case_id = wf.id


def update_sales_order(db: Session, so_id: str, payload: dict[str, Any], actor: Any = None) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서(SO)를 찾을 수 없습니다.")
    if so.state == "CANCELLED":
        raise ValueError("취소된 수주서는 수정할 수 없습니다.")

    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    has_shipment_or_bill = any(float(ln.qty_shipped or 0) > 0 for ln in lines) or bool(so.linked_tx_id) or float(so.paid_krw or 0) > 0

    if "dueDate" in payload and payload["dueDate"] is not None:
        so.due_date = str(payload["dueDate"]).strip()[:10]
    if "note" in payload and payload["note"] is not None:
        so.note = str(payload["note"])

    wants_structural = any(k in payload and payload[k] is not None for k in ("partnerCode", "currency", "lines"))
    if wants_structural:
        if has_shipment_or_bill:
            raise ValueError("이미 출하·매출확정·수금이 진행된 수주서는 거래처/품목/금액을 수정할 수 없습니다. 반품 또는 신규 수주를 이용하세요.")

        if payload.get("partnerCode"):
            p_code = str(payload["partnerCode"]).strip().upper()
            partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first()
            if not partner:
                raise ValueError(f"고객사 '{p_code}'를 찾을 수 없습니다.")
            so.partner_code = partner.partner_code
            so.partner_name = partner.name

        if payload.get("currency"):
            so.currency = str(payload["currency"]).strip().upper()
            rate_row = db.query(ErpCurrencyRate).filter(ErpCurrencyRate.currency == so.currency).first()
            so.exchange_rate = float(rate_row.krw_rate) if rate_row else 1.0
            if payload.get("lines") is None:
                # 통화만 바꿔도 부가세(수출은 0)와 원화 합계를 다시 계산한다
                for ln in lines:
                    ln.vat_amt = round(float(ln.supply_amt or 0) * 0.1, 2) if so.currency == "KRW" else 0.0
                so.total_supply = round(sum(float(ln.supply_amt or 0) for ln in lines), 2)
                so.total_vat = round(sum(float(ln.vat_amt or 0) for ln in lines), 2)
                so.total_krw = round((so.total_supply + so.total_vat) * float(so.exchange_rate or 1.0))

        if payload.get("lines") is not None:
            raw_lines = list(payload["lines"])
            if not raw_lines:
                raise ValueError("최소 1개 이상의 수주 품목 행이 필요합니다.")
            item_map = {it.item_code: it for it in db.query(ErpItem).all()}
            db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).delete(synchronize_session=False)
            tot_supply = 0.0
            tot_vat = 0.0
            new_lines: list[ErpSalesOrderLine] = []
            for raw in raw_lines:
                c_code = str(raw.get("itemCode") or "").strip().upper()
                it = item_map.get(c_code)
                if not it:
                    raise ValueError(f"품목코드 '{c_code}'를 찾을 수 없습니다.")
                qty = float(raw.get("qty") or 0)
                if qty <= 0:
                    raise ValueError("수주 수량은 0보다 커야 합니다.")
                u_price = float(raw.get("unitPrice") if raw.get("unitPrice") is not None else it.standard_cost)
                if u_price < 0:
                    raise ValueError("단가는 0 이상이어야 합니다.")
                supply = round(qty * u_price, 2)
                vat = round(supply * 0.1, 2) if so.currency == "KRW" else 0.0
                std_cost = _item_std_unit_cost(db, it.item_code, it.standard_cost)
                ln = ErpSalesOrderLine(
                    id=str(uuid4()),
                    so_id=so.id,
                    item_code=it.item_code,
                    item_name=it.name,
                    qty_ordered=qty,
                    qty_shipped=0.0,
                    uom=it.uom,
                    unit_price=u_price,
                    supply_amt=supply,
                    vat_amt=vat,
                    std_unit_cost=std_cost,
                )
                db.add(ln)
                new_lines.append(ln)
                tot_supply += supply
                tot_vat += vat
            so.total_supply = round(tot_supply, 2)
            so.total_vat = round(tot_vat, 2)
            so.total_krw = round((tot_supply + tot_vat) * float(so.exchange_rate or 1.0))
            lines = new_lines
        _apply_credit_hold(db, so, actor)

    db.commit()
    db.refresh(so)
    pays = db.query(ErpArPayment).filter(ErpArPayment.so_id == so.id).all()
    return {"order": _serialize_order(so, lines, pays)}


def delete_sales_order(db: Session, so_id: str) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("삭제할 수주서(SO)를 찾을 수 없습니다.")
    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    if any(float(ln.qty_shipped or 0) > 0 for ln in lines) or so.linked_tx_id or float(so.paid_krw or 0) > 0:
        raise ValueError("출하·매출확정·수금이 진행된 수주서는 삭제할 수 없습니다.")
    linked_wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.so_id == so.id, ErpWorkOrder.state != "CANCELLED").first()
    if linked_wo:
        raise ValueError(f"작업지시({linked_wo.wo_no})가 연결된 수주서는 삭제할 수 없습니다.")
    if so.quote_id:
        qt = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == so.quote_id).first()
        if qt and qt.state == "CONVERTED":
            qt.state = "OPEN"

    so_no = so.so_no
    from app.services.workflow_service import cancel_workflow_case

    cancel_workflow_case(db, so.workflow_case_id, f"수주 {so_no} 삭제로 결재를 닫았습니다.")
    db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).delete(synchronize_session=False)
    db.delete(so)
    db.commit()
    return {"ok": True, "deletedSoNo": so_no}


def duplicate_sales_order(db: Session, so_id: str, actor_email: str) -> dict[str, Any]:
    src = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not src:
        raise ValueError("복제할 수주서(SO)를 찾을 수 없습니다.")
    src_lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == src.id).all()

    so_no = next_doc_no(db, ErpSalesOrder, ErpSalesOrder.so_no, "SO")

    today_s = datetime.now(timezone.utc).date().isoformat()
    copy_id = str(uuid4())
    copy_so = ErpSalesOrder(
        id=copy_id,
        so_no=so_no,
        quote_id="",
        partner_code=src.partner_code,
        partner_name=src.partner_name,
        order_date=today_s,
        due_date=src.due_date or today_s,
        currency=src.currency,
        exchange_rate=src.exchange_rate,
        total_supply=src.total_supply,
        total_vat=src.total_vat,
        total_krw=src.total_krw,
        paid_krw=0.0,
        state="CONFIRMED",
        linked_tx_id="",
        billed_date="",
        workflow_case_id="",
        note=f"{src.so_no} 복제 수주",
        created_by=actor_email,
    )
    db.add(copy_so)
    new_lines: list[ErpSalesOrderLine] = []
    for ln in src_lines:
        cln = ErpSalesOrderLine(
            id=str(uuid4()),
            so_id=copy_id,
            item_code=ln.item_code,
            item_name=ln.item_name,
            qty_ordered=ln.qty_ordered,
            qty_shipped=0.0,
            uom=ln.uom,
            unit_price=ln.unit_price,
            supply_amt=ln.supply_amt,
            vat_amt=ln.vat_amt,
            std_unit_cost=ln.std_unit_cost,
        )
        db.add(cln)
        new_lines.append(cln)
    db.flush()
    from app.models import User as _User

    _apply_credit_hold(db, copy_so, db.query(_User).filter(_User.email == actor_email).first())
    db.commit()
    db.refresh(copy_so)
    return {"order": _serialize_order(copy_so, new_lines, [])}


def update_sales_quote(db: Session, quote_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    q = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == quote_id).first()
    if not q:
        raise ValueError("견적서(Quote)를 찾을 수 없습니다.")
    if q.state in {"CONVERTED", "CANCELLED"}:
        raise ValueError("수주 전환되거나 취소된 견적서는 수정할 수 없습니다.")

    if payload.get("partnerCode"):
        p_code = str(payload["partnerCode"]).strip().upper()
        partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first()
        if not partner:
            raise ValueError(f"고객사 '{p_code}'를 찾을 수 없습니다.")
        q.partner_code = partner.partner_code
        q.partner_name = partner.name

    if "validUntil" in payload and payload["validUntil"] is not None:
        q.valid_until = str(payload["validUntil"]).strip()[:10]
    if "note" in payload and payload["note"] is not None:
        q.note = str(payload["note"])

    if payload.get("lines") is not None:
        raw_lines = list(payload["lines"])
        if not raw_lines:
            raise ValueError("최소 1개 이상의 견적 품목을 입력하세요.")
        item_map = {it.item_code: it for it in db.query(ErpItem).all()}
        tot_supply = 0.0
        tot_vat = 0.0
        tot_cost_krw = 0.0
        norm_lines: list[dict[str, Any]] = []
        for raw in raw_lines:
            c_code = str(raw.get("itemCode") or "").strip().upper()
            it = item_map.get(c_code)
            if not it:
                raise ValueError(f"품목코드 '{c_code}'를 찾을 수 없습니다.")
            qty = float(raw.get("qty") or 0)
            u_price = float(raw.get("unitPrice") or 0)
            if qty <= 0 or u_price < 0:
                raise ValueError("수량(>0)과 단가(>=0)를 정확히 입력하세요.")
            supply = round(qty * u_price, 2)
            vat = round(supply * 0.1, 2) if q.currency == "KRW" else 0.0
            std_cost = _item_std_unit_cost(db, it.item_code, it.standard_cost)
            tot_supply += supply
            tot_vat += vat
            tot_cost_krw += qty * std_cost
            norm_lines.append(
                {
                    "itemCode": it.item_code,
                    "itemName": it.name,
                    "qty": qty,
                    "uom": it.uom,
                    "unitPrice": u_price,
                    "supplyAmt": supply,
                    "vatAmt": vat,
                    "stdUnitCost": std_cost,
                }
            )
        krw_supply = tot_supply * float(q.exchange_rate or 1.0)
        q.total_supply = round(tot_supply, 2)
        q.total_vat = round(tot_vat, 2)
        q.est_cost_krw = round(tot_cost_krw, 2)
        q.margin_pct = round(((krw_supply - tot_cost_krw) / krw_supply) * 100.0, 1) if krw_supply > 0 else 0.0
        q.lines_json = norm_lines

    db.commit()
    db.refresh(q)
    return {
        "quote": {
            "id": q.id,
            "quoteNo": q.quote_no,
            "partnerCode": q.partner_code,
            "partnerName": q.partner_name,
            "validUntil": q.valid_until,
            "totalSupply": q.total_supply,
            "totalVat": q.total_vat,
            "marginPct": q.margin_pct,
            "state": q.state,
        }
    }


def delete_sales_quote(db: Session, quote_id: str) -> dict[str, Any]:
    q = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == quote_id).first()
    if not q:
        raise ValueError("삭제할 견적서를 찾을 수 없습니다.")
    if q.state == "CONVERTED":
        raise ValueError("이미 수주(SO)로 전환된 견적서는 삭제할 수 없습니다.")
    q_no = q.quote_no
    from app.services.workflow_service import cancel_workflow_case

    cancel_workflow_case(db, q.workflow_case_id, f"견적 {q_no} 삭제로 결재를 닫았습니다.")
    db.delete(q)
    db.commit()
    return {"ok": True, "deletedQuoteNo": q_no}


# ==================== 3. Purchase Order CRUD ====================


def update_purchase_order(db: Session, po_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_id).first()
    if not po:
        raise ValueError("발주서(PO)를 찾을 수 없습니다.")
    if po.state == "CANCELLED":
        raise ValueError("취소된 발주서는 수정할 수 없습니다.")

    lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).all()
    has_ap = db.query(ErpApPayment).filter(ErpApPayment.po_id == po.id).count() > 0
    locked_struct = any(float(ln.qty_received or 0) > 0 for ln in lines) or bool(po.linked_tx_id) or has_ap

    if "expectedDate" in payload and payload["expectedDate"] is not None:
        po.expected_date = str(payload["expectedDate"]).strip()[:10]
    if "note" in payload and payload["note"] is not None:
        po.note = str(payload["note"])

    wants_structural = any(k in payload and payload[k] is not None for k in ("partnerCode", "currency", "lines"))
    if wants_structural:
        if locked_struct:
            raise ValueError("이미 입고(GR)·3-Way 매칭·대금 지급이 진행된 발주서는 품목/금액을 수정할 수 없습니다.")
        if payload.get("partnerCode"):
            p_code = str(payload["partnerCode"]).strip().upper()
            partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first()
            if not partner:
                raise ValueError(f"공급사 '{p_code}'를 찾을 수 없습니다.")
            po.partner_code = partner.partner_code
            po.partner_name = partner.name
        if payload.get("currency"):
            po.currency = str(payload["currency"]).strip().upper()
            rate_row = db.query(ErpCurrencyRate).filter(ErpCurrencyRate.currency == po.currency).first()
            po.exchange_rate = float(rate_row.krw_rate) if rate_row else 1.0
        if payload.get("lines") is not None:
            raw_lines = list(payload["lines"])
            if not raw_lines:
                raise ValueError("최소 1개 이상의 발주 품목 행이 필요합니다.")
            item_map = {it.item_code: it for it in db.query(ErpItem).all()}
            db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).delete(synchronize_session=False)
            tot_supply = 0.0
            tot_vat = 0.0
            new_lines: list[ErpPurchaseOrderLine] = []
            for raw in raw_lines:
                c_code = str(raw.get("itemCode") or "").strip().upper()
                it = item_map.get(c_code)
                if not it:
                    raise ValueError(f"품목코드 '{c_code}'를 찾을 수 없습니다.")
                qty = float(raw.get("qty") or 0)
                if qty <= 0:
                    raise ValueError("발주 수량은 0보다 커야 합니다.")
                u_price = float(raw.get("unitPrice") if raw.get("unitPrice") is not None else it.standard_cost)
                if u_price < 0:
                    raise ValueError("단가는 0 이상이어야 합니다.")
                supply = round(qty * u_price, 2)
                vat = round(supply * 0.1, 2) if po.currency == "KRW" else 0.0
                ln = ErpPurchaseOrderLine(
                    id=str(uuid4()),
                    po_id=po.id,
                    pr_id="",
                    item_code=it.item_code,
                    item_name=it.name,
                    qty_ordered=qty,
                    qty_received=0.0,
                    uom=it.uom,
                    unit_price=u_price,
                    supply_amt=supply,
                    vat_amt=vat,
                    invoice_matched_amt=0.0,
                    match_state="PENDING",
                )
                db.add(ln)
                new_lines.append(ln)
                tot_supply += supply
                tot_vat += vat
            po.total_supply = round(tot_supply, 2)
            po.total_vat = round(tot_vat, 2)
            lines = new_lines

    db.commit()
    db.refresh(po)
    return {"po": _serialize_po(po, lines)}


def delete_purchase_order(db: Session, po_id: str) -> dict[str, Any]:
    po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_id).first()
    if not po:
        raise ValueError("삭제할 발주서(PO)를 찾을 수 없습니다.")
    lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).all()
    has_ap = db.query(ErpApPayment).filter(ErpApPayment.po_id == po.id).count() > 0
    if any(float(ln.qty_received or 0) > 0 for ln in lines) or po.linked_tx_id or has_ap:
        raise ValueError("입고(GR)·매입확정·대금지급이 진행된 발주서는 삭제할 수 없습니다.")
    for ln in lines:
        if ln.pr_id:
            pr = db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.id == ln.pr_id).first()
            if pr and pr.state == "ORDERED":
                pr.state = "OPEN"
    po_no = po.po_no
    from app.services.workflow_service import cancel_workflow_case

    cancel_workflow_case(db, po.workflow_case_id, f"발주 {po_no} 삭제로 결재를 닫았습니다.")
    db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).delete(synchronize_session=False)
    db.delete(po)
    db.commit()
    return {"ok": True, "deletedPoNo": po_no}


def duplicate_purchase_order(db: Session, po_id: str, actor_email: str) -> dict[str, Any]:
    src = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_id).first()
    if not src:
        raise ValueError("복제할 발주서(PO)를 찾을 수 없습니다.")
    src_lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == src.id).all()

    po_no = next_doc_no(db, ErpPurchaseOrder, ErpPurchaseOrder.po_no, "PO")

    today_s = datetime.now(timezone.utc).date().isoformat()
    copy_id = str(uuid4())
    copy_po = ErpPurchaseOrder(
        id=copy_id,
        po_no=po_no,
        partner_code=src.partner_code,
        partner_name=src.partner_name,
        order_date=today_s,
        expected_date=src.expected_date or today_s,
        currency=src.currency,
        exchange_rate=src.exchange_rate,
        total_supply=src.total_supply,
        total_vat=src.total_vat,
        state="ISSUED",
        linked_tx_id="",
        workflow_case_id="",
        note=f"{src.po_no} 복제 발주",
        created_by=actor_email,
    )
    db.add(copy_po)
    new_lines: list[ErpPurchaseOrderLine] = []
    for ln in src_lines:
        cln = ErpPurchaseOrderLine(
            id=str(uuid4()),
            po_id=copy_id,
            pr_id="",
            item_code=ln.item_code,
            item_name=ln.item_name,
            qty_ordered=ln.qty_ordered,
            qty_received=0.0,
            uom=ln.uom,
            unit_price=ln.unit_price,
            supply_amt=ln.supply_amt,
            vat_amt=ln.vat_amt,
            invoice_matched_amt=0.0,
            match_state="OPEN",
        )
        db.add(cln)
        new_lines.append(cln)
    db.commit()
    db.refresh(copy_po)
    return {"po": _serialize_po(copy_po, new_lines)}


# ==================== 4. WO, Subcontract, Fixed Asset, AS PM Edit/Delete ====================


def update_work_order(db: Session, wo_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == wo_id).first()
    if not wo:
        raise ValueError("작업지시(WO)를 찾을 수 없습니다.")
    if wo.state in {"COMPLETED", "CANCELLED"}:
        raise ValueError("완료되거나 취소된 작업지시는 수정할 수 없습니다.")
    if "dueDate" in payload and payload["dueDate"] is not None:
        wo.due_date = str(payload["dueDate"]).strip()[:10]
    if "note" in payload and payload["note"] is not None:
        wo.note = str(payload["note"])
    if payload.get("qtyPlanned") is not None:
        q = float(payload["qtyPlanned"])
        if q <= 0:
            raise ValueError("계획 수량은 0보다 커야 합니다.")
        if wo.materials_issued or float(wo.qty_good or 0) > 0 or wo.state not in {"PLANNED", "RELEASED"}:
            raise ValueError("자재가 불출되었거나 착수된 작업지시는 계획 수량을 변경할 수 없습니다.")
        old_qty = float(wo.qty_planned or 1.0)
        if old_qty > 0:
            ratio = q / old_qty
            wo.std_material_cost = round(float(wo.std_material_cost or 0) * ratio, 2)
            wo.std_labor_cost = round(float(wo.std_labor_cost or 0) * ratio, 2)
        wo.qty_planned = q
    db.commit()
    db.refresh(wo)
    return {"wo": {"id": wo.id, "woNo": wo.wo_no, "qtyPlanned": float(wo.qty_planned), "dueDate": wo.due_date, "note": wo.note}}


def delete_work_order(db: Session, wo_id: str) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == wo_id).first()
    if not wo:
        raise ValueError("삭제할 작업지시(WO)를 찾을 수 없습니다.")
    if wo.materials_issued or float(wo.qty_good or 0) > 0 or wo.state not in {"PLANNED", "RELEASED", "CANCELLED"}:
        raise ValueError("자재 불출·생산 실적이 있는 작업지시는 삭제할 수 없습니다.")
    wo_no = wo.wo_no
    db.delete(wo)
    db.commit()
    return {"ok": True, "deletedWoNo": wo_no}


def delete_subcontract_order(db: Session, sub_id: str) -> dict[str, Any]:
    sub = db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.id == sub_id).first()
    if not sub:
        raise ValueError("삭제할 외주 임가공 오더를 찾을 수 없습니다.")
    if sub.state != "OPEN" or sub.linked_tx_id:
        raise ValueError("사급출고 또는 완료입고가 진행된 외주 오더는 삭제할 수 없습니다.")
    sub_no = sub.sub_no
    db.delete(sub)
    db.commit()
    return {"ok": True, "deletedSubNo": sub_no}


def update_fixed_asset(db: Session, asset_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    a = db.query(ErpFixedAsset).filter(ErpFixedAsset.id == asset_id).first()
    if not a:
        raise ValueError("고정자산을 찾을 수 없습니다.")
    if payload.get("name") is not None:
        nm = str(payload["name"]).strip()
        if not nm:
            raise ValueError("자산명을 입력하세요.")
        a.name = nm
    if payload.get("category") is not None:
        a.category = str(payload["category"]).strip() or a.category
    if payload.get("location") is not None:
        a.location = str(payload["location"]).strip()
    if payload.get("usefulLifeYears") is not None:
        a.useful_life_years = max(1, min(40, int(payload["usefulLifeYears"])))
    if payload.get("method") in {"STRAIGHT_LINE", "DECLINING_BALANCE"}:
        a.method = str(payload["method"])
    db.commit()
    db.refresh(a)
    return {"asset": _calc_asset_depr(a)}


def delete_fixed_asset(db: Session, asset_id: str) -> dict[str, Any]:
    a = db.query(ErpFixedAsset).filter(ErpFixedAsset.id == asset_id).first()
    if not a:
        raise ValueError("삭제할 고정자산을 찾을 수 없습니다.")
    code = a.asset_code
    db.delete(a)
    db.commit()
    return {"ok": True, "deletedAssetCode": code}


def update_as_pm_schedule(db: Session, pm_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    p = db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.id == pm_id).first()
    if not p:
        raise ValueError("정기점검 일정을 찾을 수 없습니다.")
    if payload.get("title") is not None:
        t = str(payload["title"]).strip()
        if not t:
            raise ValueError("점검 제목을 입력하세요.")
        p.title = t
    if payload.get("cycleDays") is not None:
        p.cycle_days = max(7, int(payload["cycleDays"]))
    if payload.get("nextDueDate") is not None:
        p.next_due_date = str(payload["nextDueDate"]).strip()[:10]
    if payload.get("technician") is not None:
        p.technician = str(payload["technician"]).strip()
    if payload.get("checklistNote") is not None:
        p.checklist_note = str(payload["checklistNote"]).strip()
    db.commit()
    db.refresh(p)
    return {"schedule": _serialize_pm(p)}


def delete_as_pm_schedule(db: Session, pm_id: str) -> dict[str, Any]:
    p = db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.id == pm_id).first()
    if not p:
        raise ValueError("삭제할 정기점검 일정을 찾을 수 없습니다.")
    pm_no = p.pm_no
    db.delete(p)
    db.commit()
    return {"ok": True, "deletedPmNo": pm_no}


# ==================== 5. Cross-ERP Data Completeness Alerts & Jump-to-Fix ====================


def build_erp_data_alerts(db: Session, allowed_domains: set[str]) -> dict[str, Any]:
    alerts: list[dict[str, Any]] = []
    today_s = date.today().isoformat()

    if "sales" in allowed_domains:
        all_lines = db.query(ErpSalesOrderLine).all()
        by_so: dict[str, list[ErpSalesOrderLine]] = {}
        for ln in all_lines:
            by_so.setdefault(ln.so_id, []).append(ln)
        for so in db.query(ErpSalesOrder).filter(ErpSalesOrder.state != "CANCELLED").all():
            so_lines = by_so.get(so.id, [])
            if not so_lines:
                alerts.append(
                    {
                        "id": f"so-lines-{so.id}",
                        "severity": "error",
                        "domain": "sales",
                        "domainLabel": "영업·수주",
                        "docCode": so.so_no,
                        "title": f"{so.partner_name} 수주 품목 누락",
                        "missingField": "품목/수량",
                        "detail": "수주 품목 행이 비어 있습니다. 품목·수량을 추가하세요.",
                        "action": {"tab": "sales", "subTab": "SO", "editKind": "SO", "entityId": so.id, "focusField": "edit-doc-lines"},
                    }
                )
            elif any(float(ln.unit_price or 0) <= 0 for ln in so_lines):
                zero_idx = next((idx for idx, ln in enumerate(so_lines) if float(ln.unit_price or 0) <= 0), 0)
                alerts.append(
                    {
                        "id": f"so-price-{so.id}",
                        "severity": "error",
                        "domain": "sales",
                        "domainLabel": "영업·수주",
                        "docCode": so.so_no,
                        "title": f"{so.partner_name} 단가 0원 입력",
                        "missingField": "단가",
                        "detail": f"{zero_idx + 1}번째 품목 단가가 0원 이하입니다. 단가를 수정하세요.",
                        "action": {"tab": "sales", "subTab": "SO", "editKind": "SO", "entityId": so.id, "focusField": f"edit-doc-price-{zero_idx}"},
                    }
                )
            if not (so.due_date or "").strip():
                alerts.append(
                    {
                        "id": f"so-due-{so.id}",
                        "severity": "warning",
                        "domain": "sales",
                        "domainLabel": "영업·수주",
                        "docCode": so.so_no,
                        "title": f"{so.partner_name} 납기일 미입력",
                        "missingField": "납기일",
                        "detail": "납기일이 비어 있어 일정·MRP 전개가 부정확할 수 있습니다.",
                        "action": {"tab": "sales", "subTab": "SO", "editKind": "SO", "entityId": so.id, "focusField": "edit-doc-date"},
                    }
                )
        for q in db.query(ErpSalesQuote).filter(ErpSalesQuote.state.notin_(["CONVERTED", "CANCELLED"])).all():
            q_lines = list(q.lines_json or [])
            zero_q_idx = next((idx for idx, ln in enumerate(q_lines) if float(ln.get("unitPrice") or 0) <= 0), None)
            if zero_q_idx is not None:
                alerts.append(
                    {
                        "id": f"qt-price-{q.id}",
                        "severity": "error",
                        "domain": "sales",
                        "domainLabel": "영업·견적",
                        "docCode": q.quote_no,
                        "title": f"{q.partner_name} 견적 단가 0원 입력",
                        "missingField": "단가",
                        "detail": f"{zero_q_idx + 1}번째 품목 견적 단가가 0원입니다. 단가를 입력하세요.",
                        "action": {"tab": "sales", "subTab": "QUOTE", "editKind": "QUOTE", "entityId": q.id, "focusField": f"edit-doc-price-{zero_q_idx}"},
                    }
                )
            if not (q.valid_until or "").strip():
                alerts.append(
                    {
                        "id": f"qt-valid-{q.id}",
                        "severity": "warning",
                        "domain": "sales",
                        "domainLabel": "영업·견적",
                        "docCode": q.quote_no,
                        "title": f"{q.partner_name} 견적 유효일 미입력",
                        "missingField": "유효일",
                        "detail": "견적 유효일을 지정하세요.",
                        "action": {"tab": "sales", "subTab": "QUOTE", "editKind": "QUOTE", "entityId": q.id, "focusField": "edit-doc-date"},
                    }
                )

    if "purchasing" in allowed_domains:
        po_lines = db.query(ErpPurchaseOrderLine).all()
        by_po: dict[str, list[ErpPurchaseOrderLine]] = {}
        for ln in po_lines:
            by_po.setdefault(ln.po_id, []).append(ln)
        for po in db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.state != "CANCELLED").all():
            p_lns = by_po.get(po.id, [])
            if p_lns and any(float(ln.unit_price or 0) <= 0 for ln in p_lns):
                zero_p_idx = next((idx for idx, ln in enumerate(p_lns) if float(ln.unit_price or 0) <= 0), 0)
                alerts.append(
                    {
                        "id": f"po-price-{po.id}",
                        "severity": "error",
                        "domain": "purchasing",
                        "domainLabel": "구매·발주",
                        "docCode": po.po_no,
                        "title": f"{po.partner_name} 발주 단가 누락",
                        "missingField": "단가",
                        "detail": f"{zero_p_idx + 1}번째 품목 발주 단가가 0원입니다. 계약 단가를 입력하세요.",
                        "action": {"tab": "purchasing", "subTab": "PO", "editKind": "PO", "entityId": po.id, "focusField": f"edit-doc-price-{zero_p_idx}"},
                    }
                )
            if not (po.expected_date or "").strip():
                alerts.append(
                    {
                        "id": f"po-due-{po.id}",
                        "severity": "warning",
                        "domain": "purchasing",
                        "domainLabel": "구매·발주",
                        "docCode": po.po_no,
                        "title": f"{po.partner_name} 입고 예정일 미입력",
                        "missingField": "입고예정일",
                        "detail": "납기 예정일을 입력해 AP·MRP 예측에 반영하세요.",
                        "action": {"tab": "purchasing", "subTab": "PO", "editKind": "PO", "entityId": po.id, "focusField": "edit-doc-date"},
                    }
                )

    if {"mdm", "sales", "purchasing"} & allowed_domains:
        for p in db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all():
            if not (p.biz_no or "").strip():
                alerts.append(
                    {
                        "id": f"ptn-biz-{p.id}",
                        "severity": "warning",
                        "domain": "mdm",
                        "domainLabel": "기준정보·거래처",
                        "docCode": p.partner_code,
                        "title": f"{p.name} 사업자번호 미입력",
                        "missingField": "사업자번호",
                        "detail": "세금계산서 발행을 위해 사업자번호를 등록하세요.",
                        "action": {"tab": "mdm", "subTab": "PARTNERS", "editKind": "PARTNER", "entityId": str(p.id), "focusField": "edit-ptn-bizno"},
                    }
                )
        for it in db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all():
            if float(it.standard_cost or 0) <= 0:
                alerts.append(
                    {
                        "id": f"itm-cost-{it.id}",
                        "severity": "warning",
                        "domain": "mdm",
                        "domainLabel": "기준정보·품목",
                        "docCode": it.item_code,
                        "title": f"{it.name} 표준원가 미입력",
                        "missingField": "표준원가",
                        "detail": "표준원가가 0원입니다. 마진/원가 롤업 계산을 위해 입력하세요.",
                        "action": {"tab": "mdm", "subTab": "ITEMS", "editKind": "ITEM", "entityId": str(it.id), "focusField": "edit-itm-cost"},
                    }
                )
    if "mdm" in allowed_domains:
        for fa in db.query(ErpFixedAsset).filter(ErpFixedAsset.status == "ACTIVE").all():
            if not (fa.location or "").strip():
                alerts.append(
                    {
                        "id": f"fa-loc-{fa.id}",
                        "severity": "warning",
                        "domain": "mdm",
                        "domainLabel": "고정자산",
                        "docCode": fa.asset_code,
                        "title": f"{fa.name} 설치/보관 위치 미입력",
                        "missingField": "보관위치",
                        "detail": "자산 관리 위치 정보를 보완하세요.",
                        "action": {"tab": "mdm", "subTab": "ASSETS", "editKind": "FIXED_ASSET", "entityId": fa.id, "focusField": "edit-fa-loc"},
                    }
                )

    if "as" in allowed_domains:
        for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.is_active.is_(True)).all():
            if pm.next_due_date and pm.next_due_date < today_s:
                alerts.append(
                    {
                        "id": f"pm-overdue-{pm.id}",
                        "severity": "error",
                        "domain": "as",
                        "domainLabel": "AS·정기점검(PM)",
                        "docCode": pm.pm_no,
                        "title": f"{pm.serial_no} 정기점검 기한 경과",
                        "missingField": f"예정일({pm.next_due_date})",
                        "detail": f"{pm.title} — 점검 완료 처리 또는 일정 재조정이 필요합니다.",
                        "action": {"tab": "as", "subTab": "PM", "editKind": "PM", "entityId": pm.id, "focusField": "edit-pm-due"},
                    }
                )

    if "workflow" in allowed_domains:
        for bp in db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.state != "RETIRED").all():
            nodes = list((bp.draft_json or {}).get("nodes") or [])
            if not nodes:
                ver = (
                    db.query(ErpWorkflowVersion)
                    .filter(ErpWorkflowVersion.workflow_id == bp.id)
                    .order_by(ErpWorkflowVersion.number.desc())
                    .first()
                )
                nodes = list((ver.definition_json or {}).get("nodes") or []) if ver else []
            for nd in nodes:
                if not str(nd.get("title") or "").strip():
                    alerts.append(
                        {
                            "id": f"wf-title-{bp.id}-{nd.get('key')}",
                            "severity": "warning",
                            "domain": "workflow",
                            "domainLabel": "Workflow 편집기",
                            "docCode": bp.blueprint_code,
                            "title": f"{bp.name} 단계 제목 누락",
                            "missingField": "단계 제목",
                            "detail": "Workflow 편집기에서 빈 단계 제목을 보완하세요.",
                            "action": {"tab": "workflow", "subTab": "STUDIO", "editKind": "WF_BP", "entityId": bp.id, "focusField": "wf-insp-title"},
                        }
                    )
                    break

    err_cnt = sum(1 for a in alerts if a["severity"] == "error")
    warn_cnt = sum(1 for a in alerts if a["severity"] == "warning")
    return {
        "totalCount": len(alerts),
        "errorCount": err_cnt,
        "warningCount": warn_cnt,
        "alerts": alerts,
    }
