"""Sprint 4-5 Service: Unified Notification Center, Customer Contract Prices, Inventory Aging, Export CI/PL & Audit Log."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ErpAsPmSchedule,
    ErpAsTicket,
    ErpAuditLog,
    ErpCalibrationGauge,
    ErpCustomerPriceList,
    ErpInvTxn,
    ErpItem,
    ErpNcrReport,
    ErpPartner,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockLot,
    ErpWorkflowCase,
    User,
)
from app.services.erp_crud_service import build_erp_data_alerts
from app.services.workflow_service import evaluate_case_detail


# ==================== 1. Enterprise Audit Trail ====================


def record_audit_log(
    db: Session,
    *,
    actor_email: str,
    actor_name: str,
    module: str,
    action: str,
    entity_type: str,
    entity_id: str,
    summary: str,
    diff: dict[str, Any] | None = None,
) -> None:
    try:
        row = ErpAuditLog(
            id=str(uuid4()),
            actor_email=str(actor_email or "").strip(),
            actor_name=str(actor_name or "").strip(),
            module=str(module or "SYSTEM").strip().upper(),
            action=str(action or "UPDATE").strip().upper(),
            entity_type=str(entity_type or "").strip(),
            entity_id=str(entity_id or "").strip(),
            summary=str(summary or "").strip()[:290],
            diff_json=dict(diff or {}),
        )
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()


def list_audit_logs(
    db: Session,
    module: str = "",
    action: str = "",
    q: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    rows = db.query(ErpAuditLog).order_by(ErpAuditLog.created_at.desc()).all()
    mod_u = (module or "").strip().upper()
    act_u = (action or "").strip().upper()
    ql = (q or "").strip().lower()

    filtered: list[ErpAuditLog] = []
    for r in rows:
        if mod_u and r.module.upper() != mod_u:
            continue
        if act_u and r.action.upper() != act_u:
            continue
        if ql:
            hay = f"{r.actor_email} {r.actor_name} {r.module} {r.action} {r.entity_type} {r.entity_id} {r.summary}".lower()
            if ql not in hay:
                continue
        filtered.append(r)

    sliced = filtered[: max(1, min(limit, 500))]
    return {
        "totalCount": len(filtered),
        "logs": [
            {
                "id": r.id,
                "actorEmail": r.actor_email,
                "actorName": r.actor_name,
                "module": r.module,
                "action": r.action,
                "entityType": r.entity_type,
                "entityId": r.entity_id,
                "summary": r.summary,
                "diff": dict(r.diff_json or {}),
                "createdAt": r.created_at.isoformat() if r.created_at else "",
            }
            for r in sliced
        ],
    }


# ==================== 2. Customer Contract Price List ====================


def _serialize_customer_price(p: ErpCustomerPriceList) -> dict[str, Any]:
    return {
        "id": p.id,
        "partnerCode": p.partner_code,
        "partnerName": p.partner_name,
        "itemCode": p.item_code,
        "itemName": p.item_name,
        "unitPrice": float(p.unit_price or 0),
        "currency": p.currency,
        "minQty": float(p.min_qty or 1.0),
        "discountPct": float(p.discount_pct or 0.0),
        "validFrom": p.valid_from,
        "validUntil": p.valid_until,
        "note": p.note,
        "updatedAt": p.updated_at.isoformat() if p.updated_at else "",
    }


def list_customer_prices(db: Session, partner_code: str = "", item_code: str = "") -> dict[str, Any]:
    q = db.query(ErpCustomerPriceList)
    if (partner_code or "").strip():
        q = q.filter(ErpCustomerPriceList.partner_code == partner_code.strip().upper())
    if (item_code or "").strip():
        q = q.filter(ErpCustomerPriceList.item_code == item_code.strip().upper())
    rows = q.order_by(ErpCustomerPriceList.partner_code.asc(), ErpCustomerPriceList.item_code.asc()).all()
    return {"prices": [_serialize_customer_price(r) for r in rows]}


def upsert_customer_price(
    db: Session,
    payload: dict[str, Any],
    actor_email: str = "",
    actor_name: str = "",
) -> dict[str, Any]:
    p_code = str(payload.get("partnerCode") or "").strip().upper()
    i_code = str(payload.get("itemCode") or "").strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first()
    if not partner:
        raise ValueError(f"고객사 '{p_code}' 를 찾을 수 없습니다.")
    item = db.query(ErpItem).filter(ErpItem.item_code == i_code).first()
    if not item:
        raise ValueError(f"품목 '{i_code}' 를 찾을 수 없습니다.")

    unit_price = float(payload.get("unitPrice") or 0)
    if unit_price <= 0:
        raise ValueError("계약 단가는 0보다 커야 합니다.")
    currency = str(payload.get("currency") or partner.currency or "KRW").strip().upper()
    min_qty = max(0.01, float(payload.get("minQty") or 1.0))
    discount_pct = min(100.0, max(0.0, float(payload.get("discountPct") or 0.0)))
    valid_from = str(payload.get("validFrom") or "2026-01-01")[:10]
    valid_until = str(payload.get("validUntil") or "2027-12-31")[:10]
    note = str(payload.get("note") or "").strip()

    row = (
        db.query(ErpCustomerPriceList)
        .filter(
            ErpCustomerPriceList.partner_code == p_code,
            ErpCustomerPriceList.item_code == i_code,
            ErpCustomerPriceList.currency == currency,
        )
        .first()
    )
    if row:
        row.unit_price = unit_price
        row.min_qty = min_qty
        row.discount_pct = discount_pct
        row.valid_from = valid_from
        row.valid_until = valid_until
        row.note = note
        action_verb = "UPDATE"
    else:
        row = ErpCustomerPriceList(
            id=str(uuid4()),
            partner_code=p_code,
            partner_name=partner.name,
            item_code=i_code,
            item_name=item.name,
            unit_price=unit_price,
            currency=currency,
            min_qty=min_qty,
            discount_pct=discount_pct,
            valid_from=valid_from,
            valid_until=valid_until,
            note=note,
        )
        db.add(row)
        action_verb = "CREATE"

    db.commit()
    db.refresh(row)
    record_audit_log(
        db,
        actor_email=actor_email,
        actor_name=actor_name,
        module="SALES",
        action=f"{action_verb}_CUSTOMER_PRICE",
        entity_type="CUSTOMER_PRICE",
        entity_id=f"{p_code}/{i_code}",
        summary=f"{partner.name} · {item.name} 계약단가 {unit_price:,.2f} {currency} ({discount_pct}% 할인)",
        diff={"unitPrice": unit_price, "currency": currency, "minQty": min_qty, "discountPct": discount_pct},
    )
    return {"price": _serialize_customer_price(row)}


def delete_customer_price(db: Session, price_id: str, actor_email: str = "", actor_name: str = "") -> dict[str, Any]:
    row = db.query(ErpCustomerPriceList).filter(ErpCustomerPriceList.id == price_id).first()
    if not row:
        raise ValueError("고객 계약단가를 찾을 수 없습니다.")
    summary = f"{row.partner_name} ({row.partner_code}) · {row.item_code} 계약단가 삭제"
    entity_ref = f"{row.partner_code}/{row.item_code}"
    db.delete(row)
    db.commit()
    record_audit_log(
        db,
        actor_email=actor_email,
        actor_name=actor_name,
        module="SALES",
        action="DELETE_CUSTOMER_PRICE",
        entity_type="CUSTOMER_PRICE",
        entity_id=entity_ref,
        summary=summary,
    )
    return {"ok": True}


def lookup_customer_price(db: Session, partner_code: str, item_code: str) -> dict[str, Any]:
    p_code = (partner_code or "").strip().upper()
    i_code = (item_code or "").strip().upper()
    if not p_code or not i_code:
        return {"found": False, "price": None}
    today_s = date.today().isoformat()
    row = (
        db.query(ErpCustomerPriceList)
        .filter(
            ErpCustomerPriceList.partner_code == p_code,
            ErpCustomerPriceList.item_code == i_code,
            ErpCustomerPriceList.valid_until >= today_s,
        )
        .order_by(ErpCustomerPriceList.updated_at.desc())
        .first()
    )
    if not row:
        return {"found": False, "price": None}
    return {"found": True, "price": _serialize_customer_price(row)}


# ==================== 3. Inventory Aging & Dead Stock ====================


def get_inventory_aging_analysis(db: Session, threshold_days: int = 90) -> dict[str, Any]:
    today = date.today()
    lots = db.query(ErpStockLot).filter(ErpStockLot.qty_on_hand > 0).all()
    items = {it.item_code: it for it in db.query(ErpItem).all()}

    last_txn_by_lot: dict[tuple[str, str], str] = {}
    for txn in db.query(ErpInvTxn).order_by(ErpInvTxn.txn_date.asc()).all():
        key = (txn.item_code, txn.lot_no or "")
        if txn.txn_date and txn.txn_date > last_txn_by_lot.get(key, ""):
            last_txn_by_lot[key] = txn.txn_date[:10]

    buckets = {
        "0_30": {"key": "0_30", "label": "0~30일 (정상)", "lotCount": 0, "valueKrw": 0},
        "31_90": {"key": "31_90", "label": "31~90일 (주의)", "lotCount": 0, "valueKrw": 0},
        "91_180": {"key": "91_180", "label": "91~180일 (장기체화)", "lotCount": 0, "valueKrw": 0},
        "181_PLUS": {"key": "181_PLUS", "label": "180일+ (불용위험)", "lotCount": 0, "valueKrw": 0},
    }

    lot_rows: list[dict[str, Any]] = []
    total_val = 0
    dead_val = 0
    dead_cnt = 0
    obsolete_val = 0

    for lt in lots:
        it = items.get(lt.item_code)
        last_d_str = (
            last_txn_by_lot.get((lt.item_code, lt.lot_no or ""))
            or (lt.received_date or "")[:10]
            or (lt.updated_at.date().isoformat() if lt.updated_at else today.isoformat())
        )
        try:
            idle_days = max(0, (today - date.fromisoformat(last_d_str[:10])).days)
        except Exception:
            idle_days = 0

        u_cost = float(lt.unit_cost or (it.standard_cost if it else 0) or 0)
        val_krw = round(float(lt.qty_on_hand or 0) * u_cost)
        total_val += val_krw

        if idle_days <= 30:
            b_key = "0_30"
            status_lbl = "NORMAL"
        elif idle_days <= 90:
            b_key = "31_90"
            status_lbl = "WATCH"
        elif idle_days <= 180:
            b_key = "91_180"
            status_lbl = "SLOW_MOVING"
        else:
            b_key = "181_PLUS"
            status_lbl = "OBSOLETE"

        buckets[b_key]["lotCount"] += 1
        buckets[b_key]["valueKrw"] += val_krw

        if idle_days > threshold_days:
            dead_val += val_krw
            dead_cnt += 1
        if idle_days > 180:
            obsolete_val += val_krw

        lot_rows.append(
            {
                "id": lt.id,
                "lotNo": lt.lot_no,
                "itemCode": lt.item_code,
                "itemName": it.name if it else lt.item_code,
                "warehouseCode": lt.warehouse_code,
                "qtyOnHand": float(lt.qty_on_hand or 0),
                "uom": it.uom if it else "EA",
                "unitCostKrw": round(u_cost),
                "stockValueKrw": val_krw,
                "lastMoveDate": last_d_str,
                "idleDays": idle_days,
                "bucket": b_key,
                "status": status_lbl,
                "isDeadStock": idle_days > threshold_days,
            }
        )

    lot_rows.sort(key=lambda r: (r["idleDays"], r["stockValueKrw"]), reverse=True)
    dead_ratio = round((dead_val / total_val) * 100.0, 1) if total_val > 0 else 0.0
    return {
        "thresholdDays": threshold_days,
        "kpis": {
            "totalValuationKrw": total_val,
            "deadStockValueKrw": dead_val,
            "deadStockRatioPct": dead_ratio,
            "deadStockLotCount": dead_cnt,
            "obsolete180ValueKrw": obsolete_val,
        },
        "buckets": [buckets["0_30"], buckets["31_90"], buckets["91_180"], buckets["181_PLUS"]],
        "lots": lot_rows,
    }


# ==================== 4. Export Commercial Invoice / Packing List Payload ====================


def get_export_doc_payload(db: Session, so_id: str) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서(SO)를 찾을 수 없습니다.")
    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == so.partner_code).first()
    items = {it.item_code: it for it in db.query(ErpItem).all()}
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}

    out_lines: list[dict[str, Any]] = []
    tot_qty = 0.0
    tot_amt = 0.0
    tot_cartons = 0
    tot_net_kg = 0.0
    tot_gross_kg = 0.0
    tot_cbm = 0.0

    for ln in lines:
        it = items.get(ln.item_code)
        qty = float(ln.qty_ordered or 0)
        amt = float(ln.supply_amt or (qty * float(ln.unit_price or 0)))
        cartons = max(1, int((qty + 9) // 10))
        net_kg = round(qty * 1.25, 2)
        gross_kg = round(net_kg + cartons * 0.8, 2)
        cbm = round(cartons * 0.045, 3)

        tot_qty += qty
        tot_amt += amt
        tot_cartons += cartons
        tot_net_kg += net_kg
        tot_gross_kg += gross_kg
        tot_cbm += cbm

        out_lines.append(
            {
                "itemCode": ln.item_code,
                "itemName": ln.item_name or (it.name if it else ln.item_code),
                "spec": it.spec if it else "",
                "hsCode": "8537.10-9000" if (ln.item_code.startswith(("PRD-", "SEMI-", "ASM-"))) else "8542.31-0000",
                "qty": qty,
                "uom": ln.uom or (it.uom if it else "EA"),
                "unitPrice": float(ln.unit_price or 0),
                "amount": round(amt, 2),
                "cartons": cartons,
                "netWeightKg": net_kg,
                "grossWeightKg": gross_kg,
                "cbm": cbm,
            }
        )

    return {
        "soId": so.id,
        "soNo": so.so_no,
        "invoiceNo": f"CI-{so.so_no}",
        "packingListNo": f"PL-{so.so_no}",
        "orderDate": so.order_date,
        "dueDate": so.due_date,
        "currency": so.currency,
        "exchangeRate": float(so.exchange_rate or 1.0),
        "incoterms": "FOB BUSAN, KOREA",
        "portOfLoading": "BUSAN, SOUTH KOREA",
        "countryOfOrigin": "REPUBLIC OF KOREA",
        "paymentTerms": partner.payment_terms if partner else "T/T 30 DAYS",
        "seller": {
            "name": cfg.get("company_name", "Jeolsemiein Co., Ltd."),
            "bizNo": cfg.get("biz_no", ""),
            "ceoName": cfg.get("ceo_name", ""),
            "address": cfg.get("hq_address", cfg.get("address", "Seoul, Republic of Korea")),
        },
        "consignee": {
            "partnerCode": so.partner_code,
            "name": so.partner_name,
            "bizNo": partner.biz_no if partner else "",
            "contactName": partner.contact_name if partner else "",
            "contactEmail": partner.contact_email if partner else "",
            "contactPhone": partner.contact_phone if partner else "",
        },
        "lines": out_lines,
        "totals": {
            "totalQty": round(tot_qty, 2),
            "totalAmount": round(tot_amt, 2),
            "totalKrw": round(float(so.total_krw or 0)),
            "totalCartons": tot_cartons,
            "totalNetKg": round(tot_net_kg, 2),
            "totalGrossKg": round(tot_gross_kg, 2),
            "totalCbm": round(tot_cbm, 3),
        },
    }


# ==================== 5. Unified Enterprise Notification Center ====================


def get_unified_notifications(db: Session, user: User, allowed_domains: set[str]) -> dict[str, Any]:
    _ = user
    today = date.today()
    today_s = today.isoformat()
    soon_s = (today + timedelta(days=14)).isoformat()

    items: list[dict[str, Any]] = []
    cat_counts: dict[str, int] = {
        "DATA_ALERT": 0,
        "WORKFLOW": 0,
        "INVENTORY": 0,
        "SALES": 0,
        "QUALITY": 0,
        "AS": 0,
        "FINANCE_OPS": 0,
        "HR": 0,
    }

    # 1) Data completeness / validation alerts (from Sprint 4-2)
    da = build_erp_data_alerts(db, allowed_domains)
    for a in da["alerts"]:
        cat_counts["DATA_ALERT"] += 1
        items.append(
            {
                "id": f"notif-{a['id']}",
                "category": "DATA_ALERT",
                "categoryLabel": "입력점검",
                "severity": a["severity"],
                "docCode": a["docCode"],
                "title": a["title"],
                "detail": a["detail"],
                "badge": a["missingField"],
                "action": a["action"],
            }
        )

    # 2) Workflow active bottlenecks / reworks
    if "workflow" in allowed_domains:
        from app.services.auth_service import resolve_access_level
        from app.services.workflow_service import is_workflow_case_visible

        wf_admin = resolve_access_level(db, user) == "ADMIN"
        cases = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.state.in_(["ACTIVE", "REWORK"])).all()
        for c in cases:
            det = evaluate_case_detail(db, c)
            # 기안자·결재자·참여자가 아닌 결재 건(금액·제목)은 알림에 보이지 않게 한다
            if not is_workflow_case_visible(det, user, is_admin=wf_admin):
                continue
            if c.state == "REWORK" or det["hasBottleneck"]:
                cat_counts["WORKFLOW"] += 1
                items.append(
                    {
                        "id": f"notif-wf-{c.id}",
                        "category": "WORKFLOW",
                        "categoryLabel": "결재·병목",
                        "severity": "error" if c.state == "REWORK" else "warning",
                        "docCode": c.case_no,
                        "title": f"{c.title} ({'반려 재작업' if c.state == 'REWORK' else '병목 지연'})",
                        "detail": f"병목점수 {det['maxBottleneckScore']}점 · {c.blueprint_code}",
                        "badge": c.state,
                        "action": {"tab": "workflow", "subTab": "GRAPH", "entityId": c.id},
                    }
                )

    # 3) Inventory DDMRP red shortages & Dead stock
    if "inventory" in allowed_domains:
        lots = db.query(ErpStockLot).all()
        avail_by_item: dict[str, float] = {}
        for lt in lots:
            avail_by_item[lt.item_code] = avail_by_item.get(lt.item_code, 0.0) + max(
                0.0, float(lt.qty_on_hand or 0) - float(lt.qty_reserved or 0)
            )
        for it in db.query(ErpItem).filter(ErpItem.is_active.is_(True), ErpItem.safety_stock > 0).all():
            av = avail_by_item.get(it.item_code, 0.0)
            if av < float(it.safety_stock or 0):
                cat_counts["INVENTORY"] += 1
                items.append(
                    {
                        "id": f"notif-inv-{it.item_code}",
                        "category": "INVENTORY",
                        "categoryLabel": "재고부족(RED)",
                        "severity": "error" if av <= 0 else "warning",
                        "docCode": it.item_code,
                        "title": f"{it.name} 안전재고 미달",
                        "detail": f"가용재고 {av:g} / 안전재고 {it.safety_stock:g} {it.uom}",
                        "badge": f"가용 {av:g}",
                        "action": {"tab": "inventory", "subTab": "SUMMARY", "entityId": it.item_code},
                    }
                )
        aging = get_inventory_aging_analysis(db, threshold_days=90)
        if aging["kpis"]["deadStockLotCount"] > 0:
            cat_counts["INVENTORY"] += 1
            items.append(
                {
                    "id": "notif-inv-deadstock",
                    "category": "INVENTORY",
                    "categoryLabel": "장기체화 재고",
                    "severity": "warning",
                    "docCode": "AGING-90+",
                    "title": f"90일 이상 장기체화 Lot {aging['kpis']['deadStockLotCount']}건",
                    "detail": f"체화 금액 {aging['kpis']['deadStockValueKrw']:,}원 ({aging['kpis']['deadStockRatioPct']}%)",
                    "badge": f"{aging['kpis']['deadStockLotCount']}건",
                    "action": {"tab": "inventory", "subTab": "AGING", "entityId": "AGING"},
                }
            )

    # 4) Sales credit holds & overdue AR (>30d)
    if "sales" in allowed_domains:
        for so in db.query(ErpSalesOrder).filter(ErpSalesOrder.state != "CANCELLED").all():
            rem = max(0.0, float(so.total_krw or 0) - float(so.paid_krw or 0))
            if so.state == "HOLD_CREDIT":
                cat_counts["SALES"] += 1
                items.append(
                    {
                        "id": f"notif-so-hold-{so.id}",
                        "category": "SALES",
                        "categoryLabel": "여신보류",
                        "severity": "error",
                        "docCode": so.so_no,
                        "title": f"{so.partner_name} 여신한도 초과 수주 보류",
                        "detail": f"수주금액 {round(float(so.total_krw or 0)):,}원 · 여신 승인 필요",
                        "badge": "HOLD_CREDIT",
                        "action": {"tab": "sales", "subTab": "SO", "entityId": so.id},
                    }
                )
            elif so.state in {"SHIPPED", "BILLED"} and rem > 0:
                ref_s = (so.billed_date or so.due_date or so.order_date or "")[:10]
                try:
                    days_past = (today - date.fromisoformat(ref_s)).days
                except Exception:
                    days_past = 0
                if days_past > 30:
                    cat_counts["SALES"] += 1
                    items.append(
                        {
                            "id": f"notif-so-ar-{so.id}",
                            "category": "SALES",
                            "categoryLabel": "연체채권",
                            "severity": "error" if days_past > 60 else "warning",
                            "docCode": so.so_no,
                            "title": f"{so.partner_name} 미수금 {days_past}일 경과",
                            "detail": f"미수 잔액 {round(rem):,}원",
                            "badge": f"{days_past}일 경과",
                            "action": {"tab": "sales", "subTab": "AR", "entityId": so.id},
                        }
                    )

    # 5) Quality open NCRs & overdue calibration gauges
    if "quality" in allowed_domains:
        for ncr in db.query(ErpNcrReport).filter(ErpNcrReport.state == "OPEN").all():
            cat_counts["QUALITY"] += 1
            items.append(
                {
                    "id": f"notif-ncr-{ncr.id}",
                    "category": "QUALITY",
                    "categoryLabel": "품질 NCR",
                    "severity": "error" if ncr.severity in {"CRITICAL", "MAJOR"} else "warning",
                    "docCode": ncr.ncr_no,
                    "title": f"{ncr.item_name} 미결 NCR ({ncr.severity})",
                    "detail": (ncr.defect_desc or "")[:80],
                    "badge": ncr.severity,
                    "action": {"tab": "quality", "subTab": "NCR", "entityId": ncr.id},
                }
            )
        for g in db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.is_active.is_(True)).all():
            if g.next_due_date and g.next_due_date < today_s:
                cat_counts["QUALITY"] += 1
                items.append(
                    {
                        "id": f"notif-gauge-{g.id}",
                        "category": "QUALITY",
                        "categoryLabel": "계측기 교정",
                        "severity": "warning",
                        "docCode": g.gauge_code,
                        "title": f"{g.name} 교정 기한 경과",
                        "detail": f"차기 교정일 {g.next_due_date} · 위치 {g.location or '-'}",
                        "badge": g.next_due_date,
                        "action": {"tab": "quality", "subTab": "GAUGE", "entityId": g.id},
                    }
                )

    # 6) AS overdue/due-soon PM schedules & open RMA tickets
    if "as" in allowed_domains:
        for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.is_active.is_(True)).all():
            if pm.next_due_date and pm.next_due_date <= soon_s:
                is_over = pm.next_due_date < today_s
                cat_counts["AS"] += 1
                items.append(
                    {
                        "id": f"notif-pm-{pm.id}",
                        "category": "AS",
                        "categoryLabel": "정기점검(PM)",
                        "severity": "error" if is_over else "info",
                        "docCode": pm.pm_no,
                        "title": f"{pm.serial_no} {'기한 경과' if is_over else '14일내 도래'}: {pm.title}",
                        "detail": f"예정일 {pm.next_due_date} · 고객 {pm.partner_name}",
                        "badge": "기한경과" if is_over else "도래임박",
                        "action": {"tab": "as", "subTab": "PM", "entityId": pm.id},
                    }
                )
        for t in db.query(ErpAsTicket).filter(ErpAsTicket.state != "CLOSED").all():
            cat_counts["AS"] += 1
            items.append(
                {
                    "id": f"notif-rma-{t.id}",
                    "category": "AS",
                    "categoryLabel": "AS·RMA",
                    "severity": "warning",
                    "docCode": t.ticket_no,
                    "title": f"{t.product_name} ({t.serial_no}) 미완료 RMA",
                    "detail": f"{t.partner_name} · {t.symptom[:60]}",
                    "badge": t.state,
                    "action": {"tab": "as", "subTab": "RMA", "entityId": t.id},
                }
            )

    # 7) Sprint 5-3 / 5-4: Budget overruns, Deficit Projects, Unposted FX, Pending Expense Claims & Leave Requests
    if "mdm" in allowed_domains or "ledger" in allowed_domains:
        from app.services.closing_dispatch_service import compute_fx_revaluation
        from app.services.enterprise_ops_v5_service import list_budgets_bva, list_projects_pnl

        bva = list_budgets_bva(db, today.year)
        for b in bva["budgets"]:
            if b["status"] == "OVER":
                cat_counts["FINANCE_OPS"] += 1
                items.append(
                    {
                        "id": f"notif-budget-{b['id']}",
                        "category": "FINANCE_OPS",
                        "categoryLabel": "예산 초과",
                        "severity": "error",
                        "docCode": b["accountCode"],
                        "title": f"{b['dept']} · {b['accountCode']} 예산 초과 ({b['utilizationPct']}%)",
                        "detail": f"예산 {b['annualBudgetKrw']:,}원 대비 실적 {b['actualKrw']:,}원",
                        "badge": f"{b['utilizationPct']}%",
                        "action": {"tab": "mdm", "subTab": "BUDGET", "entityId": b["id"]},
                    }
                )
        for p in list_projects_pnl(db)["projects"]:
            if int(p.get("grossProfitKrw") or 0) < 0:
                cat_counts["FINANCE_OPS"] += 1
                items.append(
                    {
                        "id": f"notif-prj-{p['id']}",
                        "category": "FINANCE_OPS",
                        "categoryLabel": "프로젝트 손익",
                        "severity": "error",
                        "docCode": p["projectCode"],
                        "title": f"{p['name']} 적자 프로젝트 ({p['grossProfitKrw']:+,}원)",
                        "detail": f"매출 {p['revenueKrw']:,}원 vs 원가 {p['totalCostKrw']:,}원",
                        "badge": "적자",
                        "action": {"tab": "mdm", "subTab": "PROJECT", "entityId": p["projectCode"]},
                    }
                )
        fx_rv = compute_fx_revaluation(db, f"{today.year}-12")
        if fx_rv["openDocCount"] > 0 and not fx_rv["alreadyPostedTxId"] and abs(int(fx_rv["netFxDiffKrw"])) > 0:
            cat_counts["FINANCE_OPS"] += 1
            items.append(
                {
                    "id": f"notif-fx-{today.year}-12",
                    "category": "FINANCE_OPS",
                    "categoryLabel": "결산·외화평가",
                    "severity": "warning",
                    "docCode": f"{today.year}-12",
                    "title": f"{today.year}-12 기말 외화 환산평가 미반영 ({fx_rv['openDocCount']}건)",
                    "detail": f"순 평가차액 {fx_rv['netFxDiffKrw']:+,}원",
                    "badge": "미전기",
                    "action": {"tab": "mdm", "subTab": "CLOSING", "entityId": "CLOSING"},
                }
            )

    if "payroll" in allowed_domains or "ledger" in allowed_domains:
        from app.models import ErpLeaveRequest
        from app.services.auth_service import resolve_access_level, user_has_permission
        from app.services.enterprise_ops_v5_service import list_expense_claims
        from app.services.expense_compliance_v6_service import evaluate_expense_tax_risks, list_reimburse_batches

        can_all_exp = (
            user is None
            or resolve_access_level(db, user) == "ADMIN"
            or user_has_permission(db, user, "ledger_edit")
            or user_has_permission(db, user, "payroll_edit")
        )
        for clm in list_expense_claims(db, current_user=user, is_admin=can_all_exp)["claims"]:
            if clm["state"] == "SUBMITTED":
                cat_counts["WORKFLOW"] += 1
                items.append(
                    {
                        "id": f"notif-exp-{clm['id']}",
                        "category": "WORKFLOW",
                        "categoryLabel": "지출결의",
                        "severity": "warning",
                        "docCode": clm["claimNo"],
                        "title": f"{clm['empName']} 경비 지출결의 승인 대기 ({clm['supplyAmt']:,}원)",
                        "detail": f"{clm['vendor']} · {clm['accountCode']}",
                        "badge": "승인대기",
                        "action": {"tab": "payroll", "subTab": "EXPENSE", "entityId": clm["id"]},
                    }
                )
        guard_ov = evaluate_expense_tax_risks(db, current_user=user, is_admin=can_all_exp)
        for fl in [x for x in guard_ov.get("flags") or [] if x.get("severity") == "HIGH"][:3]:
            cat_counts["FINANCE_OPS"] += 1
            items.append(
                {
                    "id": f"notif-expguard-{fl['claimId']}-{fl['ruleCode']}",
                    "category": "FINANCE_OPS",
                    "categoryLabel": "경비 세무가드",
                    "severity": "error",
                    "docCode": fl["claimNo"],
                    "title": f"[{fl['claimNo']}] {fl['vendor']} — {fl['title']}",
                    "detail": fl["advice"],
                    "badge": fl["ruleCode"],
                    "action": {"tab": "payroll", "subTab": "EXPENSE_GUARD", "entityId": fl["claimId"]},
                }
            )
        if can_all_exp:
            rmb_ov = list_reimburse_batches(db)
            if int(rmb_ov.get("unpaidCount") or 0) > 0:
                cat_counts["FINANCE_OPS"] += 1
                items.append(
                    {
                        "id": "notif-expreimb-unpaid",
                        "category": "FINANCE_OPS",
                        "categoryLabel": "개인카드 환급",
                        "severity": "warning",
                        "docCode": "EXP-REIMB",
                        "title": f"개인카드 미환급 {rmb_ov['unpaidCount']}건 · {rmb_ov['unpaidTotalKrw']:,}원 정산 대기",
                        "detail": "급여·경비 > 환급배치·세무가드에서 CMS 이체파일 생성 및 일괄 정산 가능",
                        "badge": "미환급",
                        "action": {"tab": "payroll", "subTab": "EXPENSE_GUARD", "entityId": "EXP-REIMB"},
                    }
                )
        for lv in db.query(ErpLeaveRequest).filter(ErpLeaveRequest.state == "PENDING").all():
            cat_counts["WORKFLOW"] += 1
            items.append(
                {
                    "id": f"notif-leave-{lv.id}",
                    "category": "WORKFLOW",
                    "categoryLabel": "근태·연차",
                    "severity": "info",
                    "docCode": lv.request_no,
                    "title": f"{lv.emp_name} 휴가·연차 신청 대기 ({lv.start_date})",
                    "detail": f"{lv.leave_type} · {lv.days:g}일",
                    "badge": "결재대기",
                    "action": {"tab": "payroll", "subTab": "ATTEND", "entityId": lv.id},
                }
            )

    # 8) Sprint 7-3: 주 52시간 경보 · 휴가·연장근로 결재 대기 (HR 권한 범위)
    if "hr" in allowed_domains and user is not None:
        from app.services.auth_service import resolve_access_level, user_has_permission
        from app.services.hr_time_52h_service import build_hr_time_notifications

        hr_items = build_hr_time_notifications(
            db,
            user,
            is_admin=resolve_access_level(db, user) == "ADMIN",
            can_hr_admin=user_has_permission(db, user, "hr_admin"),
            can_hr_team=user_has_permission(db, user, "hr_team"),
            # 급여·원장 권한자는 위 7)에서 전사 휴가 대기 알림을 이미 받는다.
            include_leaves=not ("payroll" in allowed_domains or "ledger" in allowed_domains),
        )
        if resolve_access_level(db, user) == "ADMIN" or user_has_permission(db, user, "hr_admin"):
            from app.services.hr_retire_guard_service import build_hr_compliance_notifications

            hr_items.extend(build_hr_compliance_notifications(db, user))
        from app.services.hr_talent_service import build_hr_talent_notifications

        hr_items.extend(
            build_hr_talent_notifications(
                db,
                user,
                is_admin=resolve_access_level(db, user) == "ADMIN",
                can_hr_admin=user_has_permission(db, user, "hr_admin"),
                can_hr_team=user_has_permission(db, user, "hr_team"),
            )
        )
        cat_counts["HR"] += len(hr_items)
        items.extend(hr_items)

    sev_rank = {"error": 0, "warning": 1, "info": 2}
    items.sort(key=lambda x: (sev_rank.get(x["severity"], 9), x["category"], x["docCode"]))
    return {
        "totalCount": len(items),
        "errorCount": sum(1 for x in items if x["severity"] == "error"),
        "warningCount": sum(1 for x in items if x["severity"] == "warning"),
        "infoCount": sum(1 for x in items if x["severity"] == "info"),
        "categoryCounts": cat_counts,
        "notifications": items,
    }
