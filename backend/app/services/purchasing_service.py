"""Purchasing & Procurement (MM) service: PR -> PO -> Goods Receipt -> 3-Way Matching -> Single Posting Ledger."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpCurrencyRate,
    ErpItem,
    ErpPartner,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpVendorPriceList,
    TxLedger,
    User,
)
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn
from app.services.workflow_service import create_workflow_case


def _serialize_po(po: ErpPurchaseOrder, lines: list[ErpPurchaseOrderLine]) -> dict[str, Any]:
    return {
        "id": po.id,
        "poNo": po.po_no,
        "partnerCode": po.partner_code,
        "partnerName": po.partner_name,
        "orderDate": po.order_date,
        "expectedDate": po.expected_date,
        "currency": po.currency,
        "exchangeRate": float(po.exchange_rate),
        "totalSupply": round(float(po.total_supply), 2),
        "totalVat": round(float(po.total_vat), 2),
        "totalKrw": round((float(po.total_supply) + float(po.total_vat)) * float(po.exchange_rate or 1.0)),
        "state": po.state,
        "linkedTxId": po.linked_tx_id,
        "workflowCaseId": po.workflow_case_id,
        "note": po.note,
        "createdBy": po.created_by,
        "lines": [
            {
                "id": ln.id,
                "prId": ln.pr_id,
                "itemCode": ln.item_code,
                "itemName": ln.item_name,
                "qtyOrdered": float(ln.qty_ordered),
                "qtyReceived": float(ln.qty_received),
                "uom": ln.uom,
                "unitPrice": float(ln.unit_price),
                "supplyAmt": round(float(ln.supply_amt), 2),
                "vatAmt": round(float(ln.vat_amt), 2),
                "invoiceMatchedAmt": round(float(ln.invoice_matched_amt), 2),
                "matchState": ln.match_state,
            }
            for ln in lines
        ],
    }


def get_purchasing_overview(db: Session) -> dict[str, Any]:
    prs = db.query(ErpPurchaseRequest).order_by(ErpPurchaseRequest.created_at.desc()).all()
    pos = db.query(ErpPurchaseOrder).order_by(ErpPurchaseOrder.order_date.desc(), ErpPurchaseOrder.created_at.desc()).all()
    all_lines = db.query(ErpPurchaseOrderLine).all()
    lines_by_po: dict[str, list[ErpPurchaseOrderLine]] = {}
    for ln in all_lines:
        lines_by_po.setdefault(ln.po_id, []).append(ln)

    ser_pos = [_serialize_po(po, lines_by_po.get(po.id, [])) for po in pos]
    open_pr_cnt = sum(1 for pr in prs if pr.state == "OPEN")
    open_po_krw = sum(p["totalKrw"] for p in ser_pos if p["state"] in {"DRAFT", "ISSUED", "PARTIAL_RECEIVED"})
    pending_match_cnt = sum(1 for p in ser_pos if p["state"] in {"PARTIAL_RECEIVED", "RECEIVED"})
    matched_krw = sum(
        round(float(po.total_supply) * float(po.exchange_rate or 1.0))
        for po in pos
        if po.state == "MATCHED"
    )

    return {
        "kpis": {
            "openPrCount": open_pr_cnt,
            "openPoAmountKrw": round(open_po_krw),
            "pendingMatchCount": pending_match_cnt,
            "matchedAmountKrw": round(matched_krw),
        },
        "prs": [
            {
                "id": pr.id,
                "prNo": pr.pr_no,
                "itemCode": pr.item_code,
                "itemName": pr.item_name,
                "qty": float(pr.qty),
                "requiredDate": pr.required_date,
                "reason": pr.reason,
                "sourceRef": pr.source_ref,
                "state": pr.state,
                "createdBy": pr.created_by,
            }
            for pr in prs
        ],
        "pos": ser_pos,
    }


def create_purchase_request(db: Session, payload: dict[str, Any], actor_name: str) -> dict[str, Any]:
    item_code = str(payload.get("itemCode") or "").strip().upper()
    qty = float(payload.get("qty") or 0.0)
    if not item_code or qty <= 0:
        raise ValueError("품목코드와 0보다 큰 구매요청 수량을 입력하세요.")
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}' 를 찾을 수 없습니다.")

    from app.services.erp_crud_service import next_doc_no

    pr = ErpPurchaseRequest(
        id=str(uuid4()),
        pr_no=next_doc_no(db, ErpPurchaseRequest, ErpPurchaseRequest.pr_no, "PR"),
        item_code=item_code,
        item_name=item.name,
        qty=qty,
        required_date=str(payload.get("requiredDate") or datetime.now(timezone.utc).date().isoformat())[:10],
        reason=str(payload.get("reason") or "생산·자재 소요"),
        source_ref=str(payload.get("sourceRef") or "MANUAL").upper(),
        state="OPEN",
        created_by=actor_name,
    )
    db.add(pr)
    db.commit()
    db.refresh(pr)
    return {
        "pr": {
            "id": pr.id,
            "prNo": pr.pr_no,
            "itemCode": pr.item_code,
            "itemName": pr.item_name,
            "qty": float(pr.qty),
            "requiredDate": pr.required_date,
            "reason": pr.reason,
            "sourceRef": pr.source_ref,
            "state": pr.state,
        }
    }


def create_purchase_order(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    partner_code = str(payload.get("partnerCode") or "").strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first()
    if not partner:
        raise ValueError(f"공급사 거래처코드 '{partner_code}' 를 찾을 수 없습니다.")

    raw_lines = list(payload.get("lines") or [])
    if not raw_lines:
        raise ValueError("최소 1개 이상의 발주 품목(lines)이 필요합니다.")

    currency = str(payload.get("currency") or partner.currency or "KRW").strip().upper()
    rate_row = db.query(ErpCurrencyRate).filter(ErpCurrencyRate.currency == currency).first()
    fx_rate = float(payload.get("exchangeRate") or (rate_row.krw_rate if rate_row else 1.0))
    order_date = str(payload.get("orderDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    expected_date = str(payload.get("expectedDate") or order_date)[:10]

    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    from app.services.erp_crud_service import next_doc_no

    po_id = str(uuid4())
    po_no = next_doc_no(db, ErpPurchaseOrder, ErpPurchaseOrder.po_no, "PO")

    built_lines: list[ErpPurchaseOrderLine] = []
    tot_supply = 0.0
    tot_vat = 0.0
    for raw in raw_lines:
        c_code = str(raw.get("itemCode") or "").strip().upper()
        it = item_map.get(c_code)
        if not it:
            raise ValueError(f"품목코드 '{c_code}' 를 기준정보에서 찾을 수 없습니다.")
        qty = float(raw.get("qtyOrdered") if raw.get("qtyOrdered") is not None else (raw.get("qty") or 0.0))
        if qty <= 0:
            raise ValueError(f"{c_code} 발주 수량은 0보다 커야 합니다.")
        if raw.get("unitPrice") is not None:
            unit_price = float(raw.get("unitPrice"))
        else:
            today_s = datetime.now(timezone.utc).date().isoformat()
            vp = (
                db.query(ErpVendorPriceList)
                .filter(
                    ErpVendorPriceList.partner_code == partner.partner_code,
                    ErpVendorPriceList.item_code == c_code,
                    ErpVendorPriceList.valid_until >= today_s,
                )
                .order_by(ErpVendorPriceList.updated_at.desc())
                .first()
            )
            unit_price = float(vp.unit_price) if vp and float(vp.unit_price or 0) > 0 else float(it.standard_cost)
        supply = round(qty * unit_price, 2)
        vat = round(supply * 0.1) if currency == "KRW" else 0.0
        tot_supply += supply
        tot_vat += vat

        pr_id = str(raw.get("prId") or "").strip()
        if pr_id:
            pr_row = db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.id == pr_id).first()
            if pr_row:
                pr_row.state = "ORDERED"

        built_lines.append(
            ErpPurchaseOrderLine(
                id=str(uuid4()),
                po_id=po_id,
                pr_id=pr_id,
                item_code=c_code,
                item_name=it.name,
                qty_ordered=qty,
                qty_received=0.0,
                uom=it.uom,
                unit_price=unit_price,
                supply_amt=supply,
                vat_amt=vat,
                invoice_matched_amt=0.0,
                match_state="PENDING",
            )
        )

    wf_case_id = ""
    if tot_supply * fx_rate >= 5_000_000:
        wf = create_workflow_case(
            db=db,
            blueprint_code="PUR-01",
            title=f"[{po_no}] {partner.name} 자재 발주 승인 ({round(tot_supply * fx_rate):,}원)",
            author=actor,
            body=str(payload.get("note") or f"{po_no} 고액 발주 결재"),
            facts={"poNo": po_no, "partner": partner.name, "krwAmount": round(tot_supply * fx_rate)},
            priority="HIGH",
        )
        wf_case_id = wf.id

    po = ErpPurchaseOrder(
        id=po_id,
        po_no=po_no,
        partner_code=partner.partner_code,
        partner_name=partner.name,
        order_date=order_date,
        expected_date=expected_date,
        currency=currency,
        exchange_rate=fx_rate,
        total_supply=round(tot_supply, 2),
        total_vat=round(tot_vat, 2),
        state="ISSUED",
        workflow_case_id=wf_case_id,
        note=str(payload.get("note") or ""),
        created_by=actor.email,
    )
    db.add(po)
    db.add_all(built_lines)
    db.commit()
    db.refresh(po)
    return {"po": _serialize_po(po, built_lines)}


def receive_purchase_order(
    db: Session,
    *,
    po_id: str,
    receipt_date: str,
    warehouse_code: str,
    line_receipts: list[dict[str, Any]] | None,
    lot_prefix: str,
    actor_name: str,
) -> dict[str, Any]:
    po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_id).first()
    if not po:
        raise ValueError("발주서(PO)를 찾을 수 없습니다.")
    if po.state == "CANCELLED":
        raise ValueError("취소된 발주서는 입고 처리할 수 없습니다.")
    if po.workflow_case_id:
        # 고액 발주 결재(PUR-01)가 끝나지 않았거나 반려된 발주는 입고·매입 확정을 막는다
        from app.models import ErpWorkflowCase

        wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == po.workflow_case_id).first()
        if wf is not None and wf.state != "SUCCEEDED":
            label = "반려되어 재작성 중" if wf.state == "REWORK" else "결재 진행 중"
            raise ValueError(f"{po.po_no} 발주 결재가 {label}입니다. 결재 완료 후 입고할 수 있습니다.")

    r_date = str(receipt_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, r_date)

    lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).all()
    if not lines:
        raise ValueError("발주 품목이 없습니다.")

    req_map = {str(r.get("lineId")): float(r.get("qtyReceived") or 0.0) for r in (line_receipts or []) if r.get("lineId")}
    received_any = False

    for idx, ln in enumerate(lines):
        rem = max(0.0, float(ln.qty_ordered) - float(ln.qty_received))
        rcv_qty = req_map.get(ln.id, rem) if not req_map else req_map.get(ln.id, 0.0)
        if rcv_qty <= 0:
            continue
        if rcv_qty > rem + 1e-6:
            raise ValueError(f"{ln.item_code} 입고 수량({rcv_qty:g})이 미입고 잔량({rem:g})을 초과합니다.")

        lot_no = f"{lot_prefix or po.po_no}-{idx+1:02d}"
        record_inventory_txn(
            db,
            {
                "txnType": "RECEIPT",
                "txnDate": r_date,
                "itemCode": ln.item_code,
                "warehouseCode": warehouse_code or "WH-RAW",
                "lotNo": lot_no,
                "qty": rcv_qty,
                "unitCost": round(float(ln.unit_price) * float(po.exchange_rate or 1.0), 2),
                "refDocType": "PO",
                "refDocId": po.po_no,
                "note": f"{po.po_no} 발주 입고 ({po.partner_name})",
            },
            actor_name=actor_name,
            auto_commit=False,
        )
        ln.qty_received = round(float(ln.qty_received) + rcv_qty, 4)
        received_any = True

    if not received_any:
        raise ValueError("입고할 잔량이 없습니다.")

    all_full = all(float(ln.qty_received) >= float(ln.qty_ordered) - 1e-6 for ln in lines)
    po.state = "RECEIVED" if all_full else "PARTIAL_RECEIVED"
    db.commit()
    db.refresh(po)
    return {"po": _serialize_po(po, lines)}


def match_po_invoice_3way(
    db: Session,
    *,
    po_id: str,
    invoice_date: str,
    invoice_supply_amt: float,
    invoice_vat_amt: float,
    invoice_no: str = "",
    tolerance_pct: float = 2.0,
    force_approve: bool = False,
) -> dict[str, Any]:
    po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_id).first()
    if not po:
        raise ValueError("발주서(PO)를 찾을 수 없습니다.")
    if po.state not in {"PARTIAL_RECEIVED", "RECEIVED", "MATCHED"}:
        raise ValueError("입고(GR)가 완료되거나 부분 입고된 발주서만 3-Way 매칭할 수 있습니다.")

    inv_date = str(invoice_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, inv_date)

    lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).all()
    fx = float(po.exchange_rate or 1.0)
    # 이미 매칭·전기한 금액. 부분 입고를 먼저 매칭한 뒤 추가 입고분이 생기면 그 차액만 새로 매칭한다.
    already_matched = round(sum(float(ln.invoice_matched_amt or 0) for ln in lines if ln.match_state == "MATCHED"))
    # 매칭 전에 공급사로 반품한 수량(원장 전기 없이 처리됨)은 청구 대상이 아니므로 입고 금액에서 뺀다
    from app.models import ErpReturnOrder

    pre_match_returns = (
        db.query(ErpReturnOrder)
        .filter(ErpReturnOrder.return_kind == "PURCHASE_RETURN", ErpReturnOrder.ref_doc_id == po.id, ErpReturnOrder.linked_tx_id == "", ErpReturnOrder.state != "CANCELLED")
        .all()
    )
    returned_qty: dict[str, float] = {}
    for r in pre_match_returns:
        returned_qty[r.item_code] = returned_qty.get(r.item_code, 0.0) + float(r.qty or 0)
    received_total = round(
        sum(max(0.0, float(ln.qty_received) - returned_qty.pop(ln.item_code, 0.0)) * float(ln.unit_price) * fx for ln in lines)
    )
    if po.linked_tx_id and received_total - already_matched <= 10:
        return {
            "matched": True,
            "varianceHold": False,
            "deduplicated": True,
            "ledgerTxId": po.linked_tx_id,
            "po": _serialize_po(po, lines),
        }

    received_krw_supply = received_total - (already_matched if po.linked_tx_id else 0)
    if received_krw_supply <= 0:
        raise ValueError("입고 금액이 0원이어서 3-Way 매칭을 실행할 수 없습니다.")

    variance = abs(round(invoice_supply_amt) - received_krw_supply)
    # 허용오차는 입고 금액의 비율로만 본다 (원 단위 반올림 차이 10원은 허용). 고정 1만원 하한은 소액 발주에서 비율 한도를 무력화한다.
    allowed_tol = max(10.0, received_krw_supply * (max(0.0, tolerance_pct) / 100.0))

    if variance > allowed_tol and not force_approve:
        # 이미 매칭·전기한 품목은 그대로 두고 이번에 매칭하려던 품목만 보류한다
        hold_lines = [ln for ln in lines if ln.match_state != "MATCHED"]
        for ln in hold_lines:
            ln.match_state = "VARIANCE_HOLD"
            ln.invoice_matched_amt = round(float(invoice_supply_amt) / max(1, len(hold_lines)), 2)
        db.commit()
        return {
            "matched": False,
            "varianceHold": True,
            "deduplicated": False,
            "varianceAmt": round(variance),
            "expectedSupply": received_krw_supply,
            "allowedTolerance": round(allowed_tol),
            "ledgerTxId": "",
            "po": _serialize_po(po, lines),
        }

    # Single Posting Rule: deduplicate against existing Hometax/manual purchase ledger entry
    inv_supply_int = round(invoice_supply_amt)
    existing_tx = (
        db.query(TxLedger)
        .filter(
            TxLedger.tx_type == "매입",
            TxLedger.vendor == po.partner_name,
        )
        .all()
    )
    # 같은 날 입력한 전표, 또는 입고 전에 먼저 등록한 매입 세금계산서 전표(날짜 무관)를 같은 매입으로 본다
    existing_tx = [t for t in existing_tx if t.tx_date == inv_date or t.source_doc_type == "ETAX"]
    # 다른 문서(수주·다른 발주·반품 등)에 이미 연결된 전표는 이 발주의 중복 전표로 보지 않는다
    linked_elsewhere = {
        x.linked_tx_id for x in db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id != po.id, ErpPurchaseOrder.linked_tx_id != "").all()
    }
    # 이 발주로 이미 전기한 전표는 추가 입고분 매칭의 중복 후보에서 뺀다
    linked_elsewhere |= {
        t.tx_id
        for t in db.query(TxLedger).filter(TxLedger.source_doc_type == "PO", TxLedger.source_doc_id == po.po_no).all()
    }
    from app.services.ledger_service import tx_ids_unavailable_for_dedupe

    linked_elsewhere |= tx_ids_unavailable_for_dedupe(db) - ({po.linked_tx_id} if po.linked_tx_id else set())
    if po.linked_tx_id:
        linked_elsewhere.add(po.linked_tx_id)
    matched_existing = next(
        (
            t
            for t in existing_tx
            if abs(int(t.supply_amt) - inv_supply_int) <= 10
            and t.tx_id not in linked_elsewhere
            and (t.source_doc_type == "ETAX" or not (t.source_doc_type and str(t.source_doc_id or "") != po.po_no))
        ),
        None,
    )

    deduplicated = False
    first_link = po.linked_tx_id
    if matched_existing:
        po.linked_tx_id = first_link or matched_existing.tx_id
        deduplicated = True
    else:
        tx_id = f"TXPO-{po.po_no}"
        if db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
            tx_id = f"TXPO-{po.po_no}-{str(uuid4())[:4].upper()}"
        is_increment = bool(first_link)
        db.add(
            TxLedger(
                tx_id=tx_id,
                tx_date=inv_date,
                evidence_type="전자세금계산서",
                tx_type="매입",
                vendor=po.partner_name,
                description=f"{po.po_no} 매입확정(3-Way Matching{' · 추가 입고분' if is_increment else ''}){' · ' + invoice_no if invoice_no else ''}",
                supply_amt=inv_supply_int,
                vat_amt=round(invoice_vat_amt),
                account_code="원재료·상품매입",
                vat_deductible="Y",
                ai_confidence=1.0,
                confirmed="Y",
                source_doc_type="PO",
                source_doc_id=po.po_no,
            )
        )
        po.linked_tx_id = first_link or tx_id

    for ln in lines:
        ln.match_state = "MATCHED"
        ln.invoice_matched_amt = round(float(ln.qty_received) * float(ln.unit_price) * fx, 2)
    # 아직 다 입고되지 않았으면 부분 입고 상태를 유지해 남은 입고·MRP 공급 계산이 이어지게 한다
    fully_received = all(float(ln.qty_received) >= float(ln.qty_ordered) - 1e-6 for ln in lines)
    po.state = "MATCHED" if fully_received else "PARTIAL_RECEIVED"
    db.commit()
    db.refresh(po)
    return {
        "matched": True,
        "varianceHold": False,
        "deduplicated": deduplicated,
        "varianceAmt": round(variance),
        "expectedSupply": received_krw_supply,
        "ledgerTxId": po.linked_tx_id,
        "po": _serialize_po(po, lines),
    }
