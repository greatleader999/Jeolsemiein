"""Warehouse & Inventory (WM) service: multi-warehouse lots, moving-average costing, DDMRP, period-lock guard."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import (
    ErpInvTxn,
    ErpItem,
    ErpPeriodLock,
    ErpPurchaseRequest,
    ErpStockLot,
    ErpWarehouse,
    TxLedger,
)


def assert_period_unlocked(db: Session, date_str: str) -> None:
    ym = str(date_str or "").strip()[:7]
    if len(ym) == 7:
        lock = db.query(ErpPeriodLock).filter(ErpPeriodLock.period_ym == ym, ErpPeriodLock.locked.is_(True)).first()
        if lock:
            raise HTTPException(
                status_code=409,
                detail=f"{ym} 기간은 회계·재고 마감 잠금 상태입니다. 관리자가 기간 잠금을 해제한 후 입출고하세요.",
            )


def _ddmrp_status(available: float, safety_stock: float) -> str:
    if safety_stock <= 0:
        return "GREEN"
    if available < safety_stock * 0.5:
        return "RED"
    if available < safety_stock:
        return "YELLOW"
    return "GREEN"


def get_inventory_overview(db: Session) -> dict[str, Any]:
    warehouses = db.query(ErpWarehouse).filter(ErpWarehouse.is_active.is_(True)).order_by(ErpWarehouse.id.asc()).all()
    wh_map = {w.code: w.name for w in warehouses}
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).order_by(ErpItem.item_code.asc()).all()
    item_map = {it.item_code: it for it in items}
    lots = db.query(ErpStockLot).order_by(ErpStockLot.item_code.asc(), ErpStockLot.lot_no.asc()).all()
    txns = db.query(ErpInvTxn).order_by(ErpInvTxn.txn_date.desc(), ErpInvTxn.created_at.desc()).limit(60).all()
    open_pr_items = {
        pr.item_code
        for pr in db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.state == "OPEN").all()
    }

    by_item: dict[str, dict[str, Any]] = {}
    for it in items:
        by_item[it.item_code] = {
            "itemCode": it.item_code,
            "itemName": it.name,
            "itemType": it.item_type,
            "uom": it.uom,
            "safetyStock": float(it.safety_stock),
            "leadTimeDays": int(it.lead_time_days),
            "qtyOnHand": 0.0,
            "qtyReserved": 0.0,
            "qtyQuarantine": 0.0,
            "availableQty": 0.0,
            "avgUnitCost": float(it.standard_cost),
            "valuationKrw": 0.0,
            "ddmrpStatus": "GREEN",
            "hasOpenPr": it.item_code in open_pr_items,
        }

    total_val = 0.0
    for l in lots:
        rec = by_item.setdefault(
            l.item_code,
            {
                "itemCode": l.item_code,
                "itemName": l.item_code,
                "itemType": "RAW",
                "uom": "EA",
                "safetyStock": 0.0,
                "leadTimeDays": 7,
                "qtyOnHand": 0.0,
                "qtyReserved": 0.0,
                "qtyQuarantine": 0.0,
                "availableQty": 0.0,
                "avgUnitCost": float(l.unit_cost),
                "valuationKrw": 0.0,
                "ddmrpStatus": "GREEN",
                "hasOpenPr": l.item_code in open_pr_items,
            },
        )
        qoh = float(l.qty_on_hand)
        qres = float(l.qty_reserved)
        qq = float(l.qty_quarantine)
        lval = qoh * float(l.unit_cost)
        rec["qtyOnHand"] = round(rec["qtyOnHand"] + qoh, 4)
        rec["qtyReserved"] = round(rec["qtyReserved"] + qres, 4)
        rec["qtyQuarantine"] = round(rec["qtyQuarantine"] + qq, 4)
        rec["valuationKrw"] = round(rec["valuationKrw"] + lval, 2)
        total_val += lval

    red_cnt = 0
    yellow_cnt = 0
    item_summary: list[dict[str, Any]] = []
    for rec in by_item.values():
        avail = round(rec["qtyOnHand"] - rec["qtyReserved"], 4)
        rec["availableQty"] = avail
        if rec["qtyOnHand"] > 0:
            rec["avgUnitCost"] = round(rec["valuationKrw"] / rec["qtyOnHand"], 2)
        st = _ddmrp_status(avail, rec["safetyStock"])
        rec["ddmrpStatus"] = st
        if st == "RED":
            red_cnt += 1
        elif st == "YELLOW":
            yellow_cnt += 1
        item_summary.append(rec)

    return {
        "kpis": {
            "totalValuationKrw": round(total_val),
            "redAlertCount": red_cnt,
            "yellowAlertCount": yellow_cnt,
            "lotCount": sum(1 for l in lots if l.qty_on_hand > 0),
            "txnCount": len(txns),
        },
        "warehouses": [
            {
                "code": w.code,
                "name": w.name,
                "whType": w.wh_type,
                "locationCode": w.location_code,
            }
            for w in warehouses
        ],
        "itemSummary": item_summary,
        "lots": [
            {
                "id": l.id,
                "itemCode": l.item_code,
                "itemName": item_map[l.item_code].name if l.item_code in item_map else l.item_code,
                "warehouseCode": l.warehouse_code,
                "warehouseName": wh_map.get(l.warehouse_code, l.warehouse_code),
                "locationBin": l.location_bin,
                "lotNo": l.lot_no,
                "serialNo": l.serial_no,
                "qtyOnHand": float(l.qty_on_hand),
                "qtyReserved": float(l.qty_reserved),
                "qtyQuarantine": float(l.qty_quarantine),
                "unitCost": float(l.unit_cost),
                "valuationKrw": round(float(l.qty_on_hand) * float(l.unit_cost)),
                "receivedDate": l.received_date,
            }
            for l in lots
        ],
        "recentTxns": [
            {
                "id": t.id,
                "txnNo": t.txn_no,
                "txnDate": t.txn_date,
                "txnType": t.txn_type,
                "itemCode": t.item_code,
                "warehouseCode": t.warehouse_code,
                "toWarehouseCode": t.to_warehouse_code,
                "lotNo": t.lot_no,
                "qty": float(t.qty),
                "unitCost": float(t.unit_cost),
                "totalCost": round(float(t.total_cost)),
                "refDocType": t.ref_doc_type,
                "refDocId": t.ref_doc_id,
                "linkedTxId": t.linked_tx_id,
                "note": t.note,
                "createdBy": t.created_by,
            }
            for t in txns
        ],
    }


def record_inventory_txn(db: Session, payload: dict[str, Any], actor_name: str, *, auto_commit: bool = True) -> dict[str, Any]:
    txn_type = str(payload.get("txnType") or "RECEIPT").strip().upper()
    if txn_type not in {"RECEIPT", "ISSUE", "TRANSFER", "ADJUST", "SCRAP"}:
        raise ValueError("txnType은 RECEIPT, ISSUE, TRANSFER, ADJUST, SCRAP 중 하나여야 합니다.")

    txn_date = str(payload.get("txnDate") or datetime.now(timezone.utc).date().isoformat()).strip()[:10]
    assert_period_unlocked(db, txn_date)

    item_code = str(payload.get("itemCode") or "").strip().upper()
    wh_code = str(payload.get("warehouseCode") or "WH-RAW").strip().upper()
    to_wh_code = str(payload.get("toWarehouseCode") or "").strip().upper()
    lot_no = str(payload.get("lotNo") or f"LOT-{txn_date.replace('-', '')}-01").strip()
    qty = float(payload.get("qty") or 0.0)
    if txn_type != "ADJUST" and qty <= 0:
        raise ValueError("수량은 0보다 커야 합니다.")
    if txn_type == "ADJUST" and qty == 0:
        raise ValueError("조정 수량은 0이 아니어야 합니다.")

    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}' 를 기준정보(MDM)에서 찾을 수 없습니다.")

    unit_cost_in = payload.get("unitCost")
    lot = (
        db.query(ErpStockLot)
        .filter(
            ErpStockLot.item_code == item_code,
            ErpStockLot.warehouse_code == wh_code,
            ErpStockLot.lot_no == lot_no,
        )
        .first()
    )

    txn_unit_cost = float(unit_cost_in) if unit_cost_in is not None else float(lot.unit_cost if lot else item.standard_cost)
    linked_tx_id = ""

    if txn_type == "RECEIPT":
        if lot:
            old_q = max(0.0, float(lot.qty_on_hand))
            old_val = old_q * float(lot.unit_cost)
            new_q = old_q + qty
            lot.unit_cost = round((old_val + qty * txn_unit_cost) / new_q, 2) if new_q > 0 else txn_unit_cost
            lot.qty_on_hand = round(new_q, 4)
            lot.received_date = txn_date
        else:
            lot = ErpStockLot(
                id=str(uuid4()),
                item_code=item_code,
                warehouse_code=wh_code,
                location_bin="A-01",
                lot_no=lot_no,
                qty_on_hand=round(qty, 4),
                unit_cost=txn_unit_cost,
                received_date=txn_date,
            )
            db.add(lot)

    elif txn_type in {"ISSUE", "SCRAP"}:
        if not lot or float(lot.qty_on_hand) < qty:
            avail = float(lot.qty_on_hand) if lot else 0.0
            raise ValueError(f"재고 부족: {item_code} ({wh_code}/{lot_no}) 보유 {avail:g}, 요청 {qty:g}")
        txn_unit_cost = float(lot.unit_cost or item.standard_cost)
        lot.qty_on_hand = round(float(lot.qty_on_hand) - qty, 4)
        if txn_type == "SCRAP" and bool(payload.get("postScrapToLedger")):
            loss_amt = round(qty * txn_unit_cost)
            if loss_amt > 0:
                tx_id = f"TXSCRAP-{str(uuid4())[:6].upper()}"
                db.add(
                    TxLedger(
                        tx_id=tx_id,
                        tx_date=txn_date,
                        evidence_type="내부대체전표",
                        tx_type="비용",
                        vendor="재고자산 폐기·감모",
                        description=f"[{item_code}] {lot_no} 재고 폐기손실 ({qty:g}{item.uom})",
                        supply_amt=loss_amt,
                        vat_amt=0,
                        account_code="재고폐기손실",
                        vat_deductible="N",
                        ai_confidence=1.0,
                        confirmed="Y",
                    )
                )
                linked_tx_id = tx_id

    elif txn_type == "TRANSFER":
        if not to_wh_code or to_wh_code == wh_code:
            raise ValueError("창고 이동 시 출발 창고와 다른 도착 창고를 지정하세요.")
        if not lot or float(lot.qty_on_hand) < qty:
            avail = float(lot.qty_on_hand) if lot else 0.0
            raise ValueError(f"이동 재고 부족: {item_code} ({wh_code}/{lot_no}) 보유 {avail:g}")
        txn_unit_cost = float(lot.unit_cost or item.standard_cost)
        lot.qty_on_hand = round(float(lot.qty_on_hand) - qty, 4)
        dest_lot = (
            db.query(ErpStockLot)
            .filter(
                ErpStockLot.item_code == item_code,
                ErpStockLot.warehouse_code == to_wh_code,
                ErpStockLot.lot_no == lot_no,
            )
            .first()
        )
        if dest_lot:
            old_q = max(0.0, float(dest_lot.qty_on_hand))
            new_q = old_q + qty
            dest_lot.unit_cost = round((old_q * float(dest_lot.unit_cost) + qty * txn_unit_cost) / new_q, 2)
            dest_lot.qty_on_hand = round(new_q, 4)
        else:
            db.add(
                ErpStockLot(
                    id=str(uuid4()),
                    item_code=item_code,
                    warehouse_code=to_wh_code,
                    location_bin="T-01",
                    lot_no=lot_no,
                    qty_on_hand=round(qty, 4),
                    unit_cost=txn_unit_cost,
                    received_date=txn_date,
                )
            )

    elif txn_type == "ADJUST":
        if not lot:
            if qty < 0:
                raise ValueError("신규 Lot을 음수로 조정할 수 없습니다.")
            lot = ErpStockLot(
                id=str(uuid4()),
                item_code=item_code,
                warehouse_code=wh_code,
                lot_no=lot_no,
                qty_on_hand=round(qty, 4),
                unit_cost=txn_unit_cost,
                received_date=txn_date,
            )
            db.add(lot)
        else:
            next_q = round(float(lot.qty_on_hand) + qty, 4)
            if next_q < 0:
                raise ValueError(f"재고 실사 조정 결과 음수({next_q:g})가 될 수 없습니다.")
            txn_unit_cost = float(lot.unit_cost or item.standard_cost)
            lot.qty_on_hand = next_q

    txn_no = f"INV-{txn_date.replace('-', '')}-{str(uuid4())[:5].upper()}"
    row = ErpInvTxn(
        id=str(uuid4()),
        txn_no=txn_no,
        txn_date=txn_date,
        txn_type=txn_type,
        item_code=item_code,
        warehouse_code=wh_code,
        to_warehouse_code=to_wh_code,
        lot_no=lot_no,
        qty=abs(qty),
        unit_cost=txn_unit_cost,
        total_cost=round(abs(qty) * txn_unit_cost, 2),
        ref_doc_type=str(payload.get("refDocType") or "MANUAL").upper(),
        ref_doc_id=str(payload.get("refDocId") or ""),
        linked_tx_id=linked_tx_id,
        note=str(payload.get("note") or ""),
        created_by=actor_name,
    )
    db.add(row)
    if auto_commit:
        db.commit()
    else:
        db.flush()

    return {
        "txn": {
            "id": row.id,
            "txnNo": row.txn_no,
            "txnDate": row.txn_date,
            "txnType": row.txn_type,
            "itemCode": row.item_code,
            "warehouseCode": row.warehouse_code,
            "toWarehouseCode": row.to_warehouse_code,
            "lotNo": row.lot_no,
            "qty": float(row.qty),
            "unitCost": float(row.unit_cost),
            "totalCost": round(float(row.total_cost)),
            "linkedTxId": row.linked_tx_id,
        }
    }


def trace_lot(db: Session, lot_no: str) -> dict[str, Any]:
    key = lot_no.strip()
    if not key:
        raise ValueError("추적할 Lot 번호를 입력하세요.")
    lots = db.query(ErpStockLot).filter(ErpStockLot.lot_no == key).all()
    txns = (
        db.query(ErpInvTxn)
        .filter(ErpInvTxn.lot_no == key)
        .order_by(ErpInvTxn.txn_date.asc(), ErpInvTxn.created_at.asc())
        .all()
    )
    return {
        "lotNo": key,
        "lots": [
            {
                "itemCode": l.item_code,
                "warehouseCode": l.warehouse_code,
                "qtyOnHand": float(l.qty_on_hand),
                "unitCost": float(l.unit_cost),
                "receivedDate": l.received_date,
            }
            for l in lots
        ],
        "history": [
            {
                "txnNo": t.txn_no,
                "txnDate": t.txn_date,
                "txnType": t.txn_type,
                "itemCode": t.item_code,
                "warehouseCode": t.warehouse_code,
                "toWarehouseCode": t.to_warehouse_code,
                "qty": float(t.qty),
                "refDocType": t.ref_doc_type,
                "refDocId": t.ref_doc_id,
                "note": t.note,
            }
            for t in txns
        ],
    }


def generate_auto_prs_for_shortages(db: Session, actor_name: str) -> dict[str, Any]:
    overview = get_inventory_overview(db)
    created: list[dict[str, Any]] = []
    today_str = datetime.now(timezone.utc).date().isoformat()
    year_prefix = f"PR-{datetime.now(timezone.utc).year}-"
    base_cnt = db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.pr_no.like(f"{year_prefix}%")).count()

    for rec in overview["itemSummary"]:
        if rec["ddmrpStatus"] != "RED" or rec["hasOpenPr"]:
            continue
        req_qty = round(max(rec["safetyStock"] * 2 - rec["availableQty"], rec["safetyStock"], 10.0), 2)
        base_cnt += 1
        pr_no = f"{year_prefix}{base_cnt:03d}"
        pr = ErpPurchaseRequest(
            id=str(uuid4()),
            pr_no=pr_no,
            item_code=rec["itemCode"],
            item_name=rec["itemName"],
            qty=req_qty,
            required_date=today_str,
            reason=f"DDMRP 적색 경보 (가용 {rec['availableQty']:g} / 안전재고 {rec['safetyStock']:g})",
            source_ref="SAFETY_STOCK",
            state="OPEN",
            created_by=actor_name,
        )
        db.add(pr)
        created.append({"prNo": pr_no, "itemCode": pr.item_code, "qty": req_qty})

    db.commit()
    return {"createdCount": len(created), "prs": created}
