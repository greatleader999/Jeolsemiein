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
    ErpWarehouseBin,
    ErpWarehouseTransferOrder,
    TxLedger,
    User,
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
        # WH-QUAR inventory is physically quarantined even when tracked in qty_on_hand
        eff_quar = qoh if l.warehouse_code == "WH-QUAR" else qq
        lval = qoh * float(l.unit_cost)
        rec["qtyOnHand"] = round(rec["qtyOnHand"] + qoh, 4)
        rec["qtyReserved"] = round(rec["qtyReserved"] + qres, 4)
        rec["qtyQuarantine"] = round(rec["qtyQuarantine"] + eff_quar, 4)
        rec["valuationKrw"] = round(rec["valuationKrw"] + lval, 2)
        total_val += lval

    red_cnt = 0
    yellow_cnt = 0
    item_summary: list[dict[str, Any]] = []
    for rec in by_item.values():
        avail = max(0.0, round(rec["qtyOnHand"] - rec["qtyReserved"] - rec["qtyQuarantine"], 4))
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
                "rowVersion": int(getattr(l, "row_version", 1) or 1),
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
                "locationBin": getattr(t, "location_bin", "") or "",
                "toLocationBin": getattr(t, "to_location_bin", "") or "",
                "serialNo": getattr(t, "serial_no", "") or "",
                "lotNo": t.lot_no,
                "qty": float(t.qty),
                "signedQty": float(getattr(t, "signed_qty", 0.0) or t.qty),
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
        raise ValueError("수불 구분은 입고·출고·창고 이동·실사 조정·폐기 중 하나여야 합니다.")

    txn_date = str(payload.get("txnDate") or datetime.now(timezone.utc).date().isoformat()).strip()[:10]
    assert_period_unlocked(db, txn_date)

    item_code = str(payload.get("itemCode") or "").strip().upper()
    wh_code = str(payload.get("warehouseCode") or "WH-RAW").strip().upper()
    to_wh_code = str(payload.get("toWarehouseCode") or "").strip().upper()
    loc_bin = str(payload.get("locationBin") or "A-01").strip().upper()
    to_loc_bin = str(payload.get("toLocationBin") or "").strip().upper()
    serial_no = str(payload.get("serialNo") or "").strip().upper()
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
    lot_q = db.query(ErpStockLot).filter(
        ErpStockLot.item_code == item_code,
        ErpStockLot.warehouse_code == wh_code,
        ErpStockLot.lot_no == lot_no,
    )
    if payload.get("locationBin"):
        lot = lot_q.filter(ErpStockLot.location_bin == loc_bin).first() or lot_q.first()
    elif txn_type in {"ISSUE", "SCRAP", "TRANSFER"}:
        # Bin 지정 없는 출고는 요청 수량을 감당할 가용 재고가 있는 Bin 행을 고른다
        def _lot_avail(r: ErpStockLot) -> float:
            held = float(r.qty_reserved or 0) + (0.0 if txn_type == "SCRAP" else float(r.qty_quarantine or 0))
            return float(r.qty_on_hand or 0) - held

        lot_rows = lot_q.all()
        lot = next((r for r in lot_rows if _lot_avail(r) >= qty - 1e-9), None) or (lot_rows[0] if lot_rows else None)
    else:
        lot = lot_q.first()

    txn_unit_cost = float(unit_cost_in) if unit_cost_in is not None else float(lot.unit_cost if lot else item.standard_cost)
    linked_tx_id = ""
    effective_from_bin = lot.location_bin if lot else loc_bin

    if txn_type == "RECEIPT":
        if lot:
            old_q = max(0.0, float(lot.qty_on_hand))
            old_val = old_q * float(lot.unit_cost)
            new_q = old_q + qty
            lot.unit_cost = round((old_val + qty * txn_unit_cost) / new_q, 2) if new_q > 0 else txn_unit_cost
            lot.qty_on_hand = round(new_q, 4)
            lot.received_date = txn_date
            if payload.get("locationBin"):
                lot.location_bin = loc_bin
            if serial_no:
                lot.serial_no = serial_no
            lot.row_version = int(getattr(lot, "row_version", 1) or 1) + 1
        else:
            lot = ErpStockLot(
                id=str(uuid4()),
                item_code=item_code,
                warehouse_code=wh_code,
                location_bin=loc_bin,
                lot_no=lot_no,
                serial_no=serial_no,
                qty_on_hand=round(qty, 4),
                unit_cost=txn_unit_cost,
                received_date=txn_date,
                row_version=1,
            )
            db.add(lot)

    elif txn_type in {"ISSUE", "SCRAP"}:
        if txn_type == "ISSUE" and wh_code == "WH-QUAR" and not bool(payload.get("allowQuarantine")):
            raise ValueError("격리창고(WH-QUAR) 재고는 일반 출고할 수 없습니다. 폐기(SCRAP) 또는 품질 해제를 진행하세요.")
        if txn_type == "ISSUE":
            avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved) - float(lot.qty_quarantine)) if lot else 0.0
        else:
            # 폐기도 예약된 수량은 건드리지 않는다
            avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved or 0)) if lot else 0.0
        if not lot or avail < qty:
            raise ValueError(f"재고 부족: {item_code} ({wh_code}/{lot_no}) 가용 {avail:g}, 요청 {qty:g}")
        txn_unit_cost = float(lot.unit_cost or item.standard_cost)
        lot.qty_on_hand = round(float(lot.qty_on_hand) - qty, 4)
        lot.row_version = int(getattr(lot, "row_version", 1) or 1) + 1
        # 이 시스템은 매입 시점에 원재료·상품매입을 전액 비용으로 잡으므로, 폐기 손실을 원장에 또 올리면 같은 원가가 두 번 잡힌다.
        # 폐기 금액은 재고 거래 이력에만 남기고 원장 전표는 만들지 않는다.
        if txn_type == "SCRAP" and False:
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
                        source_doc_type=str(payload.get("refDocType") or "SCRAP").upper(),
                        source_doc_id=str(payload.get("refDocId") or lot_no),
                    )
                )
                linked_tx_id = tx_id

    elif txn_type == "TRANSFER":
        eff_to_wh = to_wh_code or wh_code
        eff_to_bin = to_loc_bin or ("T-01" if eff_to_wh != wh_code else loc_bin)
        if eff_to_wh == wh_code and eff_to_bin == effective_from_bin:
            raise ValueError("창고/로케이션 이동 시 출발 창고·Bin과 다른 도착 창고 또는 Bin을 지정하세요.")
        if wh_code == "WH-QUAR" and not bool(payload.get("allowQuarantine")):
            raise ValueError("격리창고(WH-QUAR) 재고는 일반 이동할 수 없습니다. 품질 판정 후 처리하세요.")
        avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved) - float(lot.qty_quarantine)) if lot else 0.0
        if not lot or avail < qty:
            raise ValueError(f"이동 재고 부족: {item_code} ({wh_code}/{lot_no}) 가용 {avail:g}")
        txn_unit_cost = float(lot.unit_cost or item.standard_cost)
        lot.qty_on_hand = round(float(lot.qty_on_hand) - qty, 4)
        lot.row_version = int(getattr(lot, "row_version", 1) or 1) + 1
        dest_q = db.query(ErpStockLot).filter(
            ErpStockLot.item_code == item_code,
            ErpStockLot.warehouse_code == eff_to_wh,
            ErpStockLot.lot_no == lot_no,
        )
        if eff_to_wh == wh_code:
            dest_q = dest_q.filter(ErpStockLot.location_bin == eff_to_bin)
        dest_lot = dest_q.first()
        if dest_lot:
            old_q = max(0.0, float(dest_lot.qty_on_hand))
            new_q = old_q + qty
            dest_lot.unit_cost = round((old_q * float(dest_lot.unit_cost) + qty * txn_unit_cost) / new_q, 2)
            dest_lot.qty_on_hand = round(new_q, 4)
            dest_lot.location_bin = eff_to_bin
            dest_lot.row_version = int(getattr(dest_lot, "row_version", 1) or 1) + 1
        else:
            db.add(
                ErpStockLot(
                    id=str(uuid4()),
                    item_code=item_code,
                    warehouse_code=eff_to_wh,
                    location_bin=eff_to_bin,
                    lot_no=lot_no,
                    serial_no=serial_no or (lot.serial_no if lot else ""),
                    qty_on_hand=round(qty, 4),
                    unit_cost=txn_unit_cost,
                    received_date=txn_date,
                    row_version=1,
                )
            )
        to_wh_code = eff_to_wh
        to_loc_bin = eff_to_bin

    elif txn_type == "ADJUST":
        if not lot:
            if qty < 0:
                raise ValueError("신규 Lot을 음수로 조정할 수 없습니다.")
            lot = ErpStockLot(
                id=str(uuid4()),
                item_code=item_code,
                warehouse_code=wh_code,
                location_bin=loc_bin,
                lot_no=lot_no,
                serial_no=serial_no,
                qty_on_hand=round(qty, 4),
                unit_cost=txn_unit_cost,
                received_date=txn_date,
                row_version=1,
            )
            db.add(lot)
        else:
            next_q = round(float(lot.qty_on_hand) + qty, 4)
            if next_q < 0:
                raise ValueError(f"재고 실사 조정 결과 음수({next_q:g})가 될 수 없습니다.")
            txn_unit_cost = float(lot.unit_cost or item.standard_cost)
            lot.qty_on_hand = next_q
            lot.row_version = int(getattr(lot, "row_version", 1) or 1) + 1

    txn_no = f"INV-{txn_date.replace('-', '')}-{str(uuid4())[:5].upper()}"
    row = ErpInvTxn(
        id=str(uuid4()),
        txn_no=txn_no,
        txn_date=txn_date,
        txn_type=txn_type,
        item_code=item_code,
        warehouse_code=wh_code,
        to_warehouse_code=to_wh_code,
        location_bin=effective_from_bin,
        to_location_bin=to_loc_bin,
        lot_no=lot_no,
        serial_no=serial_no,
        qty=abs(qty),
        signed_qty=qty if txn_type == "ADJUST" else (-abs(qty) if txn_type in {"ISSUE", "SCRAP"} else abs(qty)),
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
            "locationBin": row.location_bin,
            "toLocationBin": row.to_location_bin,
            "serialNo": row.serial_no,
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
    from app.services.erp_crud_service import next_doc_no

    for rec in overview["itemSummary"]:
        if rec["ddmrpStatus"] != "RED" or rec["hasOpenPr"]:
            continue
        req_qty = round(max(rec["safetyStock"] * 2 - rec["availableQty"], rec["safetyStock"], 10.0), 2)
        pr_no = next_doc_no(db, ErpPurchaseRequest, ErpPurchaseRequest.pr_no, "PR")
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


# ==================== WMS Bins, Approval Transfers (INV-02), Barcode Scan & Batch Import ====================


def _serialize_bin(b: ErpWarehouseBin) -> dict[str, Any]:
    return {
        "id": b.id,
        "warehouseCode": b.warehouse_code,
        "binCode": b.bin_code,
        "zone": b.zone,
        "aisle": b.aisle,
        "rack": b.rack,
        "binBarcode": b.bin_barcode,
        "capacityQty": float(b.capacity_qty or 0),
        "isActive": bool(b.is_active),
    }


def _serialize_transfer(tr: ErpWarehouseTransferOrder) -> dict[str, Any]:
    return {
        "id": tr.id,
        "transferNo": tr.transfer_no,
        "requestDate": tr.request_date,
        "fromWarehouseCode": tr.from_warehouse_code,
        "fromBin": tr.from_bin,
        "toWarehouseCode": tr.to_warehouse_code,
        "toBin": tr.to_bin,
        "itemCode": tr.item_code,
        "itemName": tr.item_name,
        "lotNo": tr.lot_no,
        "qty": float(tr.qty or 0),
        "state": tr.state,
        "requireApproval": bool(tr.require_approval),
        "workflowCaseId": tr.workflow_case_id,
        "scanMode": tr.scan_mode,
        "note": tr.note,
        "requestedBy": tr.requested_by,
        "approvedBy": tr.approved_by,
        "shippedAt": tr.shipped_at,
        "receivedAt": tr.received_at,
    }


def list_warehouse_bins(db: Session, warehouse_code: str = "") -> dict[str, Any]:
    q = db.query(ErpWarehouseBin).filter(ErpWarehouseBin.is_active.is_(True))
    if warehouse_code.strip():
        q = q.filter(ErpWarehouseBin.warehouse_code == warehouse_code.strip().upper())
    rows = q.order_by(ErpWarehouseBin.warehouse_code.asc(), ErpWarehouseBin.bin_code.asc()).all()
    return {"bins": [_serialize_bin(r) for r in rows]}


def create_warehouse_bin(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    wh = str(payload.get("warehouseCode") or "WH-RAW").strip().upper()
    bin_code = str(payload.get("binCode") or "").strip().upper()
    if not bin_code:
        raise ValueError("로케이션(Bin) 코드를 입력하세요.")
    if not db.query(ErpWarehouse).filter(ErpWarehouse.code == wh).first():
        raise ValueError(f"창고 코드 '{wh}' 를 찾을 수 없습니다.")
    existing = (
        db.query(ErpWarehouseBin)
        .filter(ErpWarehouseBin.warehouse_code == wh, ErpWarehouseBin.bin_code == bin_code)
        .first()
    )
    if existing:
        existing.zone = str(payload.get("zone") or existing.zone).strip().upper()
        existing.aisle = str(payload.get("aisle") or existing.aisle).strip()
        existing.rack = str(payload.get("rack") or existing.rack).strip()
        existing.capacity_qty = float(payload.get("capacityQty") if payload.get("capacityQty") is not None else existing.capacity_qty)
        existing.is_active = True
        db.commit()
        db.refresh(existing)
        return {"bin": _serialize_bin(existing)}

    row = ErpWarehouseBin(
        id=str(uuid4()),
        warehouse_code=wh,
        bin_code=bin_code,
        zone=str(payload.get("zone") or bin_code[:1]).strip().upper(),
        aisle=str(payload.get("aisle") or "01").strip(),
        rack=str(payload.get("rack") or "01").strip(),
        bin_barcode=str(payload.get("binBarcode") or f"BIN:{wh}:{bin_code}").strip(),
        capacity_qty=max(0.0, float(payload.get("capacityQty") or 500.0)),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"bin": _serialize_bin(row)}


def list_transfer_orders(db: Session) -> dict[str, Any]:
    rows = db.query(ErpWarehouseTransferOrder).order_by(ErpWarehouseTransferOrder.created_at.desc()).all()
    return {"transfers": [_serialize_transfer(r) for r in rows]}


def create_transfer_order(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    from app.services.erp_crud_service import next_doc_no
    from app.services.workflow_service import create_workflow_case

    item_code = str(payload.get("itemCode") or "").strip().upper()
    from_wh = str(payload.get("fromWarehouseCode") or "WH-RAW").strip().upper()
    from_bin = str(payload.get("fromBin") or "A-01").strip().upper()
    to_wh = str(payload.get("toWarehouseCode") or "WH-SEMI").strip().upper()
    to_bin = str(payload.get("toBin") or "B-01").strip().upper()
    lot_no = str(payload.get("lotNo") or "").strip()
    qty = float(payload.get("qty") or 0.0)
    if not item_code or qty <= 0:
        raise ValueError("품목코드와 0보다 큰 이동 수량을 입력하세요.")
    if from_wh == to_wh and from_bin == to_bin:
        raise ValueError("출발 창고·Bin과 도착 창고·Bin이 동일합니다.")
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}' 를 찾을 수 없습니다.")

    req_date = str(payload.get("requestDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, req_date)

    lot_q = db.query(ErpStockLot).filter(ErpStockLot.item_code == item_code, ErpStockLot.warehouse_code == from_wh)
    if lot_no:
        lot_q = lot_q.filter(ErpStockLot.lot_no == lot_no)
    lot = lot_q.order_by(ErpStockLot.received_date.asc()).first()
    if not lot:
        raise ValueError(f"출고 창고({from_wh})에 품목({item_code}) 재고가 없습니다.")
    avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved) - float(lot.qty_quarantine))
    if avail < qty - 1e-6:
        raise ValueError(f"이동 가용 재고 부족: {item_code} ({from_wh}/{lot.lot_no}) 가용 {avail:g}, 요청 {qty:g}")
    eff_lot_no = lot_no or lot.lot_no
    eff_from_bin = str(payload.get("fromBin") or lot.location_bin or "A-01").strip().upper()

    require_approval = bool(payload.get("requireApproval", True))
    tr_no = next_doc_no(db, ErpWarehouseTransferOrder, ErpWarehouseTransferOrder.transfer_no, "WTR")
    wf_case_id = ""
    init_state = "APPROVED"
    if require_approval:
        wf = create_workflow_case(
            db=db,
            blueprint_code="INV-02",
            title=f"[{tr_no}] {item.name} {qty:g}{item.uom} ({from_wh}/{eff_from_bin} → {to_wh}/{to_bin})",
            author=actor,
            body=str(payload.get("note") or f"Lot {eff_lot_no} 창고 이동 승인 요청"),
            facts={"transferNo": tr_no, "itemCode": item_code, "fromWh": from_wh, "toWh": to_wh, "qty": qty},
            priority="NORMAL",
        )
        wf_case_id = wf.id
        init_state = "REQUESTED"

    tr = ErpWarehouseTransferOrder(
        id=str(uuid4()),
        transfer_no=tr_no,
        request_date=req_date,
        from_warehouse_code=from_wh,
        from_bin=eff_from_bin,
        to_warehouse_code=to_wh,
        to_bin=to_bin,
        item_code=item_code,
        item_name=item.name,
        lot_no=eff_lot_no,
        qty=qty,
        state=init_state,
        require_approval=require_approval,
        workflow_case_id=wf_case_id,
        scan_mode=str(payload.get("scanMode") or "MANUAL").strip().upper(),
        note=str(payload.get("note") or ""),
        requested_by=actor.email,
        approved_by=("AUTO_SME" if not require_approval else ""),
    )
    db.add(tr)
    db.commit()
    db.refresh(tr)
    return {"transfer": _serialize_transfer(tr)}


def approve_transfer_order(db: Session, transfer_id: str, actor: User, is_admin: bool = False) -> dict[str, Any]:
    tr = db.query(ErpWarehouseTransferOrder).filter(ErpWarehouseTransferOrder.id == transfer_id).first()
    if not tr:
        raise ValueError("창고 이동 지시서를 찾을 수 없습니다.")
    if tr.state not in {"REQUESTED", "APPROVED"}:
        raise ValueError("요청 상태의 창고 이동만 승인할 수 있습니다.")
    # 결재가 걸린 이동은 결재 승인으로 풀린다. 결재 없이 직접 승인하는 것은 관리자만 하고, 남은 결재는 닫는다
    if tr.require_approval and tr.workflow_case_id and tr.state == "REQUESTED":
        if not is_admin:
            raise ValueError("결재가 필요한 창고 이동입니다. 워크플로우에서 결재가 승인되면 자동으로 승인됩니다.")
        from app.services.workflow_service import cancel_workflow_case

        cancel_workflow_case(db, tr.workflow_case_id, f"창고 이동 {tr.transfer_no} 을 관리자가 직접 승인해 결재를 닫았습니다.", actor)
    tr.state = "APPROVED"
    tr.approved_by = actor.email
    db.commit()
    db.refresh(tr)
    return {"transfer": _serialize_transfer(tr)}


def ship_transfer_order(db: Session, transfer_id: str, actor: User) -> dict[str, Any]:
    tr = db.query(ErpWarehouseTransferOrder).filter(ErpWarehouseTransferOrder.id == transfer_id).first()
    if not tr:
        raise ValueError("창고 이동 지시서를 찾을 수 없습니다.")
    if tr.state != "APPROVED":
        raise ValueError("승인된 이동 지시서만 출고할 수 있습니다.")
    lot = (
        db.query(ErpStockLot)
        .filter(
            ErpStockLot.item_code == tr.item_code,
            ErpStockLot.warehouse_code == tr.from_warehouse_code,
            ErpStockLot.lot_no == tr.lot_no,
            # 같은 Lot이 여러 Bin에 있으면 예약을 건 Bin과 해제하는 Bin이 같아야 한다
            *([ErpStockLot.location_bin == tr.from_bin] if (tr.from_bin or "").strip() else []),
        )
        .first()
    )
    avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved) - float(lot.qty_quarantine)) if lot else 0.0
    if not lot or avail < float(tr.qty) - 1e-6:
        raise ValueError(f"출고 가용 재고 부족: {tr.item_code} ({tr.from_warehouse_code}/{tr.lot_no})")
    lot.qty_reserved = round(float(lot.qty_reserved) + float(tr.qty), 4)
    lot.row_version = int(getattr(lot, "row_version", 1) or 1) + 1
    tr.state = "IN_TRANSIT"
    tr.shipped_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    db.refresh(tr)
    return {"transfer": _serialize_transfer(tr)}


def receive_transfer_order(db: Session, transfer_id: str, actor: User, receive_date: str = "") -> dict[str, Any]:
    tr = db.query(ErpWarehouseTransferOrder).filter(ErpWarehouseTransferOrder.id == transfer_id).first()
    if not tr:
        raise ValueError("창고 이동 지시서를 찾을 수 없습니다.")
    if tr.state not in {"APPROVED", "IN_TRANSIT"}:
        raise ValueError(f"현재 상태({tr.state})에서는 이동 입고를 확정할 수 없습니다.")

    lot = (
        db.query(ErpStockLot)
        .filter(
            ErpStockLot.item_code == tr.item_code,
            ErpStockLot.warehouse_code == tr.from_warehouse_code,
            ErpStockLot.lot_no == tr.lot_no,
            # 같은 Lot이 여러 Bin에 있으면 예약을 건 Bin과 해제하는 Bin이 같아야 한다
            *([ErpStockLot.location_bin == tr.from_bin] if (tr.from_bin or "").strip() else []),
        )
        .first()
    )
    if tr.state == "IN_TRANSIT" and lot:
        lot.qty_reserved = max(0.0, round(float(lot.qty_reserved) - float(tr.qty), 4))

    r_date = str(receive_date or datetime.now(timezone.utc).date().isoformat())[:10]
    res = record_inventory_txn(
        db,
        {
            "txnType": "TRANSFER",
            "txnDate": r_date,
            "itemCode": tr.item_code,
            "warehouseCode": tr.from_warehouse_code,
            "toWarehouseCode": tr.to_warehouse_code,
            "locationBin": tr.from_bin,
            "toLocationBin": tr.to_bin,
            "lotNo": tr.lot_no,
            "qty": float(tr.qty),
            "refDocType": "WTR",
            "refDocId": tr.transfer_no,
            "note": f"[{tr.transfer_no}] 창고·Bin 이동 ({tr.from_warehouse_code}/{tr.from_bin} → {tr.to_warehouse_code}/{tr.to_bin})",
        },
        actor.email,
        auto_commit=False,
    )
    tr.state = "RECEIVED"
    tr.received_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    db.refresh(tr)
    return {"transfer": _serialize_transfer(tr), "txn": res["txn"]}


def parse_barcode_token(raw_code: str) -> dict[str, str]:
    text = (raw_code or "").strip()
    parsed: dict[str, str] = {"raw": text, "kind": "UNKNOWN", "lotNo": "", "itemCode": "", "warehouseCode": "", "locationBin": ""}
    if not text:
        return parsed
    if text.startswith("ERP|"):
        parsed["kind"] = "LOT_LABEL"
        for part in text.split("|")[1:]:
            if ":" not in part:
                continue
            k, v = part.split(":", 1)
            ku = k.strip().upper()
            vu = v.strip().upper()
            if ku == "LOT":
                parsed["lotNo"] = v.strip()
            elif ku == "ITEM":
                parsed["itemCode"] = vu
            elif ku == "WH":
                parsed["warehouseCode"] = vu
            elif ku == "BIN":
                parsed["locationBin"] = vu
    elif text.upper().startswith("BIN:"):
        parts = text.split(":")
        parsed["kind"] = "BIN"
        if len(parts) >= 3:
            parsed["warehouseCode"] = parts[1].strip().upper()
            parsed["locationBin"] = parts[2].strip().upper()
        elif len(parts) == 2:
            parsed["locationBin"] = parts[1].strip().upper()
    elif text.upper().startswith("LOT-"):
        parsed["kind"] = "LOT"
        parsed["lotNo"] = text
    else:
        parsed["kind"] = "ITEM_OR_LOT"
        parsed["itemCode"] = text.upper()
        parsed["lotNo"] = text
    return parsed


def process_barcode_scan(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    raw_code = str(payload.get("barcode") or "").strip()
    if not raw_code:
        raise ValueError("바코드/QR 문자열 또는 Lot/Bin 코드를 입력하세요.")
    action = str(payload.get("action") or "LOOKUP").strip().upper()
    parsed = parse_barcode_token(raw_code)

    bin_row = db.query(ErpWarehouseBin).filter(ErpWarehouseBin.bin_barcode == raw_code).first()
    if bin_row:
        parsed["kind"] = "BIN"
        parsed["warehouseCode"] = bin_row.warehouse_code
        parsed["locationBin"] = bin_row.bin_code

    matched_lots: list[ErpStockLot] = []
    if parsed["lotNo"]:
        matched_lots = db.query(ErpStockLot).filter(ErpStockLot.lot_no == parsed["lotNo"]).all()
    if not matched_lots and parsed["itemCode"]:
        matched_lots = db.query(ErpStockLot).filter(ErpStockLot.item_code == parsed["itemCode"]).all()
    if not matched_lots and parsed["locationBin"]:
        q = db.query(ErpStockLot).filter(ErpStockLot.location_bin == parsed["locationBin"])
        if parsed["warehouseCode"]:
            q = q.filter(ErpStockLot.warehouse_code == parsed["warehouseCode"])
        matched_lots = q.all()

    txn_res = None
    if action in {"RECEIPT", "ISSUE", "TRANSFER"}:
        eff_item = str(payload.get("itemCode") or parsed["itemCode"] or (matched_lots[0].item_code if matched_lots else "")).strip().upper()
        eff_wh = str(payload.get("warehouseCode") or parsed["warehouseCode"] or (matched_lots[0].warehouse_code if matched_lots else "WH-RAW")).strip().upper()
        eff_lot = str(payload.get("lotNo") or parsed["lotNo"] or (matched_lots[0].lot_no if matched_lots else "")).strip()
        eff_bin = str(payload.get("locationBin") or parsed["locationBin"] or (matched_lots[0].location_bin if matched_lots else "A-01")).strip().upper()
        qty = float(payload.get("qty") or 1.0)
        txn_res = record_inventory_txn(
            db,
            {
                "txnType": action,
                "txnDate": payload.get("txnDate") or datetime.now(timezone.utc).date().isoformat(),
                "itemCode": eff_item,
                "warehouseCode": eff_wh,
                "toWarehouseCode": str(payload.get("toWarehouseCode") or "").strip().upper(),
                "locationBin": eff_bin,
                "toLocationBin": str(payload.get("toLocationBin") or "").strip().upper(),
                "lotNo": eff_lot,
                "qty": qty,
                "refDocType": "WMS_SCAN",
                "refDocId": raw_code[:60],
                "note": f"바코드 스캔 {action} ({raw_code[:40]})",
            },
            actor.email,
        )

    return {
        "parsed": parsed,
        "action": action,
        "matchedLots": [
            {
                "id": l.id,
                "itemCode": l.item_code,
                "warehouseCode": l.warehouse_code,
                "locationBin": l.location_bin,
                "lotNo": l.lot_no,
                "qtyOnHand": float(l.qty_on_hand),
                "qtyReserved": float(l.qty_reserved),
            }
            for l in matched_lots
        ],
        "txn": txn_res["txn"] if txn_res else None,
    }


def batch_import_inventory_txns(db: Session, filename: str, content: bytes, actor_name: str) -> dict[str, Any]:
    from app.services.ledger_service import parse_tabular_file

    raw_rows = parse_tabular_file(content, filename)
    if not raw_rows:
        raise ValueError("재고 일괄 입력 파일에서 유효한 행을 찾지 못했습니다.")

    dict_rows: list[tuple[int, dict[str, str]]] = []
    if isinstance(raw_rows[0], dict):
        for idx, r in enumerate(raw_rows, start=2):
            dict_rows.append((idx, {str(k or "").strip().lower(): str(v or "").strip() for k, v in r.items()}))
    else:
        headers = [str(c or "").strip().lower() for c in raw_rows[0]]
        for idx, r in enumerate(raw_rows[1:], start=2):
            if not any(str(c or "").strip() for c in r):
                continue
            row_map = {
                headers[ci]: str(r[ci] if ci < len(r) else "").strip()
                for ci in range(len(headers))
                if headers[ci]
            }
            dict_rows.append((idx, row_map))

    if not dict_rows:
        raise ValueError("재고 일괄 입력 파일에 데이터 행이 없습니다.")

    imported = 0
    errors: list[str] = []
    created_txns: list[dict[str, Any]] = []
    for idx, norm in dict_rows:
        t_type = (norm.get("txntype") or norm.get("유형") or norm.get("수불유형") or "RECEIPT").upper()
        if t_type in {"입고", "수입"}:
            t_type = "RECEIPT"
        elif t_type in {"출고", "불출"}:
            t_type = "ISSUE"
        elif t_type in {"이동", "창고이동"}:
            t_type = "TRANSFER"
        elif t_type in {"조정", "실사"}:
            t_type = "ADJUST"
        elif t_type in {"폐기"}:
            t_type = "SCRAP"

        item_code = (norm.get("itemcode") or norm.get("품목코드") or "").upper()
        wh_code = (norm.get("warehousecode") or norm.get("창고") or norm.get("출발창고") or "WH-RAW").upper()
        to_wh = (norm.get("towarehousecode") or norm.get("도착창고") or "").upper()
        loc_bin = (norm.get("locationbin") or norm.get("bin") or norm.get("로케이션") or "A-01").upper()
        to_bin = (norm.get("tolocationbin") or norm.get("도착bin") or "").upper()
        lot_no = norm.get("lotno") or norm.get("lot") or norm.get("로트번호") or ""
        t_date = (norm.get("txndate") or norm.get("일자") or datetime.now(timezone.utc).date().isoformat())[:10]
        try:
            qty = float((norm.get("qty") or norm.get("수량") or "0").replace(",", ""))
        except Exception:
            qty = 0.0
        try:
            res = record_inventory_txn(
                db,
                {
                    "txnType": t_type,
                    "txnDate": t_date,
                    "itemCode": item_code,
                    "warehouseCode": wh_code,
                    "toWarehouseCode": to_wh,
                    "locationBin": loc_bin,
                    "toLocationBin": to_bin,
                    "lotNo": lot_no,
                    "qty": qty,
                    "unitCost": float(norm["unitcost"].replace(",", "")) if norm.get("unitcost") else None,
                    "refDocType": "BATCH_IMPORT",
                    "refDocId": filename[:60],
                    "note": norm.get("note") or norm.get("비고") or f"재고 일괄 입력 ({filename})",
                },
                actor_name,
            )
            created_txns.append(res["txn"])
            imported += 1
        except Exception as exc:
            errors.append(f"{idx}행({item_code or '공란'}): {getattr(exc, 'detail', str(exc))}")

    return {"importedCount": imported, "errorCount": len(errors), "errors": errors[:20], "txns": created_txns}
