"""Sprint 3-4: AP Payments & Aging, 13-Week Cash Flow, Fixed Assets & Tax Depreciation, Returns, Vendor Scorecard, Stock Count (INV-01), Monthly Stock Ledger."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpApPayment,
    ErpFixedAsset,
    ErpInvTxn,
    ErpItem,
    ErpNcrReport,
    ErpPartner,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpQcInspection,
    ErpReturnOrder,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockCount,
    ErpStockLot,
    ErpSubcontractOrder,
    ErpVendorPriceList,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn
from app.services.workflow_service import create_workflow_case

TAX_DECLINING_RATES = {
    2: 0.684,
    3: 0.597,
    4: 0.528,
    5: 0.451,
    6: 0.391,
    8: 0.313,
    10: 0.259,
}


# ==================== 1. Accounts Payable (AP) & Aging ====================


def get_ap_overview(db: Session) -> dict[str, Any]:
    pos = (
        db.query(ErpPurchaseOrder)
        .filter(ErpPurchaseOrder.state != "CANCELLED")
        .order_by(ErpPurchaseOrder.order_date.desc())
        .all()
    )
    pays = db.query(ErpApPayment).order_by(ErpApPayment.pay_date.desc(), ErpApPayment.created_at.desc()).all()

    paid_by_po: dict[str, float] = defaultdict(float)
    for p in pays:
        paid_by_po[p.po_id] += float(p.amount_krw or 0)

    today = date.today()
    aging = {"bucket0_30": 0, "bucket31_60": 0, "bucket61Plus": 0}
    total_payable = 0
    total_paid = 0
    open_bills: list[dict[str, Any]] = []

    for po in pos:
        tot_krw = round((float(po.total_supply or 0) + float(po.total_vat or 0)) * float(po.exchange_rate or 1.0))
        paid = round(paid_by_po.get(po.id, 0.0))
        bal = max(0, tot_krw - paid)
        total_paid += paid
        if bal > 0:
            total_payable += bal
            ref = po.expected_date or po.order_date
            try:
                days = max(0, (today - date.fromisoformat(ref[:10])).days)
            except Exception:
                days = 0
            if days <= 30:
                aging["bucket0_30"] += bal
            elif days <= 60:
                aging["bucket31_60"] += bal
            else:
                aging["bucket61Plus"] += bal
            open_bills.append(
                {
                    "poId": po.id,
                    "poNo": po.po_no,
                    "partnerCode": po.partner_code,
                    "partnerName": po.partner_name,
                    "orderDate": po.order_date,
                    "dueDate": po.expected_date or po.order_date,
                    "totalKrw": tot_krw,
                    "paidKrw": paid,
                    "balanceKrw": bal,
                    "overdueDays": days,
                    "state": po.state,
                }
            )

    return {
        "kpis": {
            "apOutstandingKrw": total_payable,
            "apPaidTotalKrw": total_paid,
            "openBillsCount": len(open_bills),
            "overdueOver30Krw": aging["bucket31_60"] + aging["bucket61Plus"],
        },
        "aging": aging,
        "openBills": open_bills,
        "payments": [
            {
                "id": p.id,
                "poNo": p.po_no,
                "partnerName": p.partner_name,
                "payDate": p.pay_date,
                "amountKrw": round(float(p.amount_krw or 0)),
                "method": p.method,
                "note": p.note,
            }
            for p in pays[:40]
        ],
    }


def record_ap_payment(db: Session, payload: dict[str, Any], actor_email: str) -> dict[str, Any]:
    po_id = str(payload.get("poId") or "").strip()
    po = db.query(ErpPurchaseOrder).filter((ErpPurchaseOrder.id == po_id) | (ErpPurchaseOrder.po_no == po_id)).first()
    if not po:
        raise ValueError("지급할 발주서(PO)를 찾을 수 없습니다.")
    if po.state == "CANCELLED":
        raise ValueError("취소된 발주서에는 대금을 지급할 수 없습니다.")

    pay_date = str(payload.get("payDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, pay_date)

    amount = float(payload.get("amountKrw") or 0)
    if amount <= 0:
        raise ValueError("지급 금액은 0보다 커야 합니다.")

    tot_krw = round((float(po.total_supply or 0) + float(po.total_vat or 0)) * float(po.exchange_rate or 1.0))
    already_paid = sum(float(x.amount_krw or 0) for x in db.query(ErpApPayment).filter(ErpApPayment.po_id == po.id).all())
    remaining = max(0.0, tot_krw - already_paid)
    if amount > remaining + 1:
        raise ValueError(f"잔여 미지급금({round(remaining):,}원)을 초과해 지급할 수 없습니다.")

    pay = ErpApPayment(
        id=str(uuid4()),
        po_id=po.id,
        po_no=po.po_no,
        partner_code=po.partner_code,
        partner_name=po.partner_name,
        pay_date=pay_date,
        amount_krw=round(amount),
        method=str(payload.get("method") or "BANK_TRANSFER").upper(),
        note=str(payload.get("note") or ""),
        created_by=actor_email,
    )
    db.add(pay)
    if po.state == "MATCHED" and (already_paid + amount) >= tot_krw - 1:
        po.state = "CLOSED"
    db.commit()
    return {"ok": True, "paymentId": pay.id, "poNo": po.po_no, "remainingKrw": max(0, round(remaining - amount))}


# ==================== 2. 13-Week Integrated Cash Flow Forecast ====================


def get_13week_cashflow(db: Session) -> dict[str, Any]:
    today = date.today()
    # Starting cash proxy from confirmed cash-basis ledger net + base reserve
    ledger_net = 0
    for r in db.query(TxLedger).filter(TxLedger.confirmed != "N").all():
        amt = int(r.supply_amt or 0) + int(r.vat_amt or 0)
        if r.tx_type == "매출":
            ledger_net += amt
        else:
            ledger_net -= amt
    opening_cash = max(35_000_000, round(ledger_net * 0.25))

    ar_items: list[tuple[date, float]] = []
    for so in db.query(ErpSalesOrder).filter(ErpSalesOrder.state != "CANCELLED").all():
        rem = max(0.0, float(so.total_krw or 0) - float(so.paid_krw or 0))
        if rem > 0:
            try:
                d = date.fromisoformat((so.due_date or so.order_date or today.isoformat())[:10])
            except Exception:
                d = today + timedelta(days=14)
            ar_items.append((max(today, d), rem))

    ap_ov = get_ap_overview(db)
    ap_items: list[tuple[date, float]] = []
    for b in ap_ov["openBills"]:
        try:
            d = date.fromisoformat((b["dueDate"] or today.isoformat())[:10])
        except Exception:
            d = today + timedelta(days=14)
        ap_items.append((max(today, d), float(b["balanceKrw"])))

    for sub in db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.state != "COMPLETED").all():
        fee = float(sub.total_fee_krw or 0)
        if fee > 0:
            try:
                d = date.fromisoformat((sub.due_date or today.isoformat())[:10])
            except Exception:
                d = today + timedelta(days=14)
            ap_items.append((max(today, d), fee))

    monthly_payroll = sum(
        round(int(e.base_salary or 0) * 1.11)
        for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all()
    )

    weeks: list[dict[str, Any]] = []
    running = opening_cash
    min_bal = opening_cash
    min_week = "W1"

    for w_idx in range(13):
        ws = today + timedelta(days=w_idx * 7)
        we = ws + timedelta(days=6)
        ar_in = round(sum(amt for d, amt in ar_items if ws <= d <= we))
        ap_out = round(sum(amt for d, amt in ap_items if ws <= d <= we))
        # Payroll occurs in any week spanning the 25th of a month
        pay_out = monthly_payroll if any((ws + timedelta(days=off)).day == 25 for off in range(7)) else 0
        net = ar_in - ap_out - pay_out
        running += net
        if running < min_bal:
            min_bal = running
            min_week = f"W{w_idx + 1}"
        weeks.append(
            {
                "week": f"W{w_idx + 1}",
                "startDate": ws.isoformat(),
                "endDate": we.isoformat(),
                "arInflowKrw": ar_in,
                "apOutflowKrw": ap_out,
                "payrollOutflowKrw": pay_out,
                "netCashflowKrw": net,
                "endingCashKrw": running,
            }
        )

    risk = "안정" if min_bal >= 10_000_000 else "주의" if min_bal >= 0 else "위험"
    return {
        "kpis": {
            "openingCashKrw": opening_cash,
            "projectedEnd13wKrw": running,
            "minBalanceKrw": min_bal,
            "minBalanceWeek": min_week,
            "liquidityRisk": risk,
        },
        "weeks": weeks,
    }


# ==================== 3. Fixed Assets & Tax Depreciation ====================


def _declining_year_start_book(acq: float, salvage: float, rate: float, acquired: str, year: int) -> float:
    """정률법 기초 장부가액: 취득 연도는 보유 월수만큼, 이후 연도는 1년치씩 상각한 뒤의 금액."""
    try:
        ay, am = int(acquired[:4]), int(acquired[5:7])
    except (TypeError, ValueError):
        return acq
    bv = acq
    for y in range(ay, year):
        months = (12 - am + 1) if y == ay else 12
        bv -= min(max(0.0, bv - salvage), bv * rate * months / 12.0)
    return bv


def _calc_asset_depr(a: ErpFixedAsset, ym: str | None = None) -> dict[str, Any]:
    acq = float(a.acquisition_cost_krw or 0)
    # 잔존가액 0원도 그대로 둔다 (0을 1,000원으로 바꾸지 않음)
    salvage = max(0.0, float(a.salvage_value_krw) if a.salvage_value_krw is not None else 1000.0)
    life = max(1, int(a.useful_life_years or 5))
    acc = max(0.0, float(a.accumulated_depr_krw or 0))
    book_val = max(salvage, acq - acc)
    depreciable = max(0.0, acq - salvage)

    if a.method == "DECLINING_BALANCE":
        rate = TAX_DECLINING_RATES.get(life, min(0.6, round(2.0 / life, 3)))
        # 연 상각액은 기초 장부가액 기준으로 고정한다. 매월 줄어든 장부가에 다시 상각률을 곱하면 상각비가 과소 계상된다.
        tgt_year = int((ym or datetime.now(timezone.utc).strftime("%Y-%m"))[:4])
        start_bv = _declining_year_start_book(acq, salvage, rate, str(a.acquired_date or ""), tgt_year)
        annual = min(max(0.0, book_val - salvage), round(start_bv * rate))
    else:
        annual = min(max(0.0, book_val - salvage), round(depreciable / life))
    monthly = round(annual / 12.0)

    is_vehicle = "차량" in (a.category or "")
    veh_excess = max(0, round(annual - 8_000_000)) if is_vehicle else 0
    return {
        "id": a.id,
        "assetCode": a.asset_code,
        "name": a.name,
        "category": a.category,
        "acquiredDate": a.acquired_date,
        "acquisitionCostKrw": round(acq),
        "salvageValueKrw": round(salvage),
        "usefulLifeYears": life,
        "method": a.method,
        "accumulatedDeprKrw": round(acc),
        "bookValueKrw": round(max(0.0, acq - acc)),
        "estAnnualDeprKrw": round(annual),
        "estMonthlyDeprKrw": monthly,
        "lastPostedYm": a.last_posted_ym,
        "location": a.location,
        "status": a.status,
        "vehicleTaxCapExceeded": is_vehicle and annual > 8_000_000,
        "vehicleAnnualExcessKrw": veh_excess,
    }


def list_fixed_assets(db: Session) -> dict[str, Any]:
    rows = db.query(ErpFixedAsset).order_by(ErpFixedAsset.asset_code.asc()).all()
    items = [_calc_asset_depr(r) for r in rows]
    return {
        "kpis": {
            "assetCount": len(items),
            "totalAcqCostKrw": sum(i["acquisitionCostKrw"] for i in items),
            "totalBookValueKrw": sum(i["bookValueKrw"] for i in items),
            "monthlyDeprTotalKrw": sum(i["estMonthlyDeprKrw"] for i in items if i["status"] == "ACTIVE"),
        },
        "assets": items,
    }


def create_fixed_asset(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    code = str(payload.get("assetCode") or "").strip().upper()
    name = str(payload.get("name") or "").strip()
    acq = float(payload.get("acquisitionCostKrw") or 0)
    if not code or not name or acq <= 0:
        raise ValueError("자산코드, 자산명, 취득가액(>0)을 입력하세요.")
    if db.query(ErpFixedAsset).filter(ErpFixedAsset.asset_code == code).first():
        raise ValueError(f"자산코드 '{code}'가 이미 존재합니다.")
    asset = ErpFixedAsset(
        id=str(uuid4()),
        asset_code=code,
        name=name,
        category=str(payload.get("category") or "기계장치").strip(),
        acquired_date=str(payload.get("acquiredDate") or datetime.now(timezone.utc).date().isoformat())[:10],
        acquisition_cost_krw=round(acq),
        salvage_value_krw=max(0, round(float(payload.get("salvageValueKrw") if payload.get("salvageValueKrw") not in (None, "") else 1000))),
        useful_life_years=max(1, min(40, int(payload.get("usefulLifeYears") or 5))),
        method=str(payload.get("method") or "STRAIGHT_LINE").upper(),
        accumulated_depr_krw=0.0,
        location=str(payload.get("location") or "본사"),
        status="ACTIVE",
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {"asset": _calc_asset_depr(asset)}


def post_monthly_depreciation(db: Session, period_ym: str, actor_email: str) -> dict[str, Any]:
    ym = period_ym.strip()[:7]
    if len(ym) != 7 or ym[4] != "-":
        raise ValueError("감가상각 대상 월 형식은 YYYY-MM 이어야 합니다.")
    tx_date = f"{ym}-28"
    assert_period_unlocked(db, tx_date)

    tx_id = f"TXDEPR-{ym.replace('-', '')}"
    if db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
        return {"alreadyPosted": True, "txId": tx_id, "postedAmountKrw": 0, "assetCount": 0}

    assets = db.query(ErpFixedAsset).filter(ErpFixedAsset.status == "ACTIVE").all()
    total_monthly = 0
    cnt = 0
    for a in assets:
        if a.last_posted_ym == ym or (a.acquired_date and a.acquired_date[:7] > ym):
            continue
        calc = _calc_asset_depr(a, ym)
        m_amt = min(int(calc["estMonthlyDeprKrw"]), int(max(0.0, float(a.acquisition_cost_krw or 0) - float(a.accumulated_depr_krw or 0) - float(calc["salvageValueKrw"]))))
        if m_amt <= 0:
            continue
        a.accumulated_depr_krw = round(float(a.accumulated_depr_krw or 0) + m_amt)
        a.last_posted_ym = ym
        total_monthly += m_amt
        cnt += 1

    if total_monthly <= 0:
        raise ValueError(f"{ym}에 새로 계상할 감가상각비가 없습니다.")

    db.add(
        TxLedger(
            tx_id=tx_id,
            tx_date=tx_date,
            evidence_type="내부결산전표",
            tx_type="비용",
            vendor=f"감가상각누계({cnt}건)",
            description=f"[고정자산 감가상각] {ym} 월간 결산 전표 ({actor_email})",
            supply_amt=total_monthly,
            vat_amt=0,
            account_code="감가상각비",
            vat_deductible="N",
            ai_confidence=1.0,
            source_doc_type="DEPRECIATION",
            source_doc_id=tx_id,
            confirmed="Y",
        )
    )
    db.commit()
    return {"alreadyPosted": False, "txId": tx_id, "postedAmountKrw": total_monthly, "assetCount": cnt}


# ==================== 4. Sales & Purchase Returns ====================


def list_return_orders(db: Session) -> dict[str, Any]:
    rows = db.query(ErpReturnOrder).order_by(ErpReturnOrder.created_at.desc()).limit(60).all()
    return {
        "returns": [
            {
                "id": r.id,
                "returnNo": r.return_no,
                "returnKind": r.return_kind,
                "refDocNo": r.ref_doc_no,
                "partnerCode": r.partner_code,
                "partnerName": r.partner_name,
                "itemCode": r.item_code,
                "itemName": r.item_name,
                "qty": float(r.qty),
                "unitPrice": float(r.unit_price),
                "supplyAmt": round(float(r.supply_amt)),
                "vatAmt": round(float(r.vat_amt)),
                "warehouseCode": r.warehouse_code,
                "lotNo": r.lot_no,
                "reason": r.reason,
                "linkedTxId": r.linked_tx_id,
                "state": r.state,
            }
            for r in rows
        ]
    }


def create_return_order(db: Session, payload: dict[str, Any], actor_email: str) -> dict[str, Any]:
    kind = str(payload.get("returnKind") or "SALES_RETURN").strip().upper()
    if kind not in {"SALES_RETURN", "PURCHASE_RETURN"}:
        raise ValueError("반품 유형은 SALES_RETURN 또는 PURCHASE_RETURN 이어야 합니다.")

    ret_date = str(payload.get("returnDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, ret_date)

    item_code = str(payload.get("itemCode") or "").strip().upper()
    qty = float(payload.get("qty") or 0)
    if not item_code or qty <= 0:
        raise ValueError("품목코드와 0보다 큰 반품 수량을 입력하세요.")

    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}' 를 찾을 수 없습니다.")

    ref_id = str(payload.get("refDocId") or "").strip()
    ref_no = str(payload.get("refDocNo") or "").strip()
    partner_code = str(payload.get("partnerCode") or "").strip().upper()
    partner_name = ""
    unit_price = float(payload.get("unitPrice") or item.standard_cost)

    doc_currency = "KRW"
    fx_rate = 1.0
    linked_so = None
    issue_cost: float | None = None
    default_lot = ""

    def _prior_returned(ref_doc_id: str) -> float:
        return sum(
            float(r.qty or 0)
            for r in db.query(ErpReturnOrder)
            .filter(
                ErpReturnOrder.return_kind == kind,
                ErpReturnOrder.ref_doc_id == ref_doc_id,
                ErpReturnOrder.item_code == item_code,
                ErpReturnOrder.state != "CANCELLED",
            )
            .all()
        )

    if kind == "SALES_RETURN" and ref_id:
        so = db.query(ErpSalesOrder).filter((ErpSalesOrder.id == ref_id) | (ErpSalesOrder.so_no == ref_id)).first()
        if so:
            ref_id = so.id
            ref_no = so.so_no
            partner_code = so.partner_code
            partner_name = so.partner_name
            doc_currency = so.currency or "KRW"
            fx_rate = float(so.exchange_rate or 1.0) if doc_currency != "KRW" else 1.0
            linked_so = so
            ln = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id, ErpSalesOrderLine.item_code == item_code).first()
            if ln is None:
                raise ValueError(f"{so.so_no}에 없는 품목({item_code})은 이 수주로 반품할 수 없습니다.")
            if ln:
                shipped_qty = float(ln.qty_shipped or 0)
                prior = _prior_returned(so.id)
                # 이미 반품한 수량을 포함해 누적으로 출하 수량을 넘지 못하게 한다 (출하 전 반품도 차단)
                if qty + prior > shipped_qty + 1e-6:
                    raise ValueError(
                        f"출하 수량({shipped_qty:g}) 중 이미 반품한 {prior:g}개를 빼면 {max(0.0, shipped_qty - prior):g}개까지만 매출 반품할 수 있습니다."
                    )
                if payload.get("unitPrice") is None:
                    unit_price = float(ln.unit_price)
            # 반품 입고 원가는 출하 때 실제로 나간 원가(이동평균)를 쓴다
            issued = (
                db.query(ErpInvTxn)
                .filter(ErpInvTxn.txn_type == "ISSUE", ErpInvTxn.item_code == item_code, ErpInvTxn.ref_doc_id == so.so_no)
                .all()
            )
            iq = sum(abs(float(t.qty or 0)) for t in issued)
            if iq > 0:
                issue_cost = sum(abs(float(t.total_cost or 0)) for t in issued) / iq
    elif kind == "PURCHASE_RETURN" and ref_id:
        po = db.query(ErpPurchaseOrder).filter((ErpPurchaseOrder.id == ref_id) | (ErpPurchaseOrder.po_no == ref_id)).first()
        if po:
            ref_id = po.id
            ref_no = po.po_no
            partner_code = po.partner_code
            partner_name = po.partner_name
            doc_currency = po.currency or "KRW"
            fx_rate = float(po.exchange_rate or 1.0) if doc_currency != "KRW" else 1.0
            ln = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id, ErpPurchaseOrderLine.item_code == item_code).first()
            if ln:
                recv_qty = float(ln.qty_received or 0)
                prior = _prior_returned(po.id)
                if qty + prior > recv_qty + 1e-6:
                    raise ValueError(
                        f"입고 수량({recv_qty:g}) 중 이미 반품한 {prior:g}개를 빼면 {max(0.0, recv_qty - prior):g}개까지만 매입 반품할 수 있습니다."
                    )
                if payload.get("unitPrice") is None:
                    unit_price = float(ln.unit_price)
            # 매입 반품은 해당 발주로 입고된 Lot 중 재고가 남은 Lot에서 출고한다
            for t in (
                db.query(ErpInvTxn)
                .filter(ErpInvTxn.txn_type == "RECEIPT", ErpInvTxn.item_code == item_code, ErpInvTxn.ref_doc_id == po.po_no)
                .order_by(ErpInvTxn.txn_date.desc())
                .all()
            ):
                lot = (
                    db.query(ErpStockLot)
                    .filter(ErpStockLot.item_code == item_code, ErpStockLot.lot_no == t.lot_no, ErpStockLot.warehouse_code == t.warehouse_code)
                    .first()
                )
                if lot and float(lot.qty_on_hand or 0) >= qty - 1e-6:
                    default_lot = t.lot_no
                    payload.setdefault("warehouseCode", t.warehouse_code)
                    break

    if not partner_name and partner_code:
        p = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first()
        partner_name = p.name if p else partner_code

    wh_code = str(payload.get("warehouseCode") or ("WH-FG" if kind == "SALES_RETURN" else "WH-RAW")).upper()
    if kind == "PURCHASE_RETURN" and not payload.get("lotNo") and not default_lot:
        # 발주 입고 Lot이 남아 있지 않으면 같은 창고에서 재고가 가장 많은 Lot을 쓴다
        wh_pick = str(payload.get("warehouseCode") or "WH-RAW").upper()
        alt = (
            db.query(ErpStockLot)
            .filter(ErpStockLot.item_code == item_code, ErpStockLot.warehouse_code == wh_pick, ErpStockLot.qty_on_hand >= qty - 1e-6)
            .order_by(ErpStockLot.qty_on_hand.desc())
            .first()
        )
        if alt:
            default_lot = alt.lot_no
    lot_no = str(payload.get("lotNo") or default_lot or f"LOT-RET-{ret_date.replace('-', '')}").strip()
    if kind == "SALES_RETURN":
        record_inventory_txn(
            db,
            {
                "txnType": "RECEIPT",
                "txnDate": ret_date,
                "itemCode": item_code,
                "warehouseCode": wh_code,
                "lotNo": lot_no,
                "qty": qty,
                "unitCost": float(issue_cost if issue_cost is not None else item.standard_cost),
                "refDocType": "RET",
                "refDocId": ref_no or "SALES_RETURN",
                "note": f"매출 반품 입고 ({partner_name})",
            },
            actor_email,
            auto_commit=False,
        )
    else:
        record_inventory_txn(
            db,
            {
                "txnType": "ISSUE",
                "txnDate": ret_date,
                "itemCode": item_code,
                "warehouseCode": wh_code,
                "lotNo": lot_no,
                "qty": qty,
                "refDocType": "RET",
                "refDocId": ref_no or "PURCHASE_RETURN",
                # 격리창고의 불량품을 공급사로 돌려보내는 것은 허용한다
                "allowQuarantine": wh_code == "WH-QUAR",
                "note": f"매입 반품 출고 ({partner_name})",
            },
            actor_email,
            auto_commit=False,
        )

    from app.services.erp_crud_service import next_doc_no

    # 외화 거래는 원화로 환산해 원장에 반영한다 (주문·발주 환율)
    supply = round(qty * unit_price * fx_rate)
    vat = round(supply * 0.1) if doc_currency == "KRW" else 0
    if linked_so is not None:
        # 반품 금액만큼 매출채권 잔액을 줄인다
        linked_so.total_krw = max(float(linked_so.paid_krw or 0), float(linked_so.total_krw or 0) - (supply + vat))
    ret_no = next_doc_no(db, ErpReturnOrder, ErpReturnOrder.return_no, "RET")
    tx_id = f"TXRET-{str(uuid4())[:6].upper()}"
    # 아직 3-Way 매칭(매입 전기) 전인 발주의 반품은 매입이 원장에 없으므로 마이너스 매입을 올리지 않는다.
    # 반품 수량은 3-Way 매칭 때 입고 금액에서 빠진다.
    unmatched_po = None
    if kind == "PURCHASE_RETURN" and ref_id:
        unmatched_po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == ref_id, ErpPurchaseOrder.linked_tx_id == "").first()
    if unmatched_po is not None:
        tx_id = ""
    else:
        db.add(
            TxLedger(
                tx_id=tx_id,
                tx_date=ret_date,
                evidence_type="수정세금계산서(취소)",
                tx_type="매출" if kind == "SALES_RETURN" else "매입",
                vendor=partner_name or "반품거래처",
                description=f"[{'매출반품' if kind == 'SALES_RETURN' else '매입반품'}] {ret_no} {item.name} {qty:g}개 ({payload.get('reason') or '반품 정산'})",
                supply_amt=-supply,
                vat_amt=-vat,
                account_code="용역·상품매출" if kind == "SALES_RETURN" else "원재료·상품매입",
                vat_deductible="Y" if doc_currency == "KRW" else "N",
                ai_confidence=1.0,
                confirmed="Y",
                source_doc_type="RETURN",
                source_doc_id=ret_no,
            )
        )
    row = ErpReturnOrder(
        id=str(uuid4()),
        return_no=ret_no,
        return_kind=kind,
        ref_doc_id=ref_id,
        ref_doc_no=ref_no,
        partner_code=partner_code,
        partner_name=partner_name or partner_code,
        item_code=item_code,
        item_name=item.name,
        qty=qty,
        unit_price=unit_price,
        supply_amt=supply,
        vat_amt=vat,
        warehouse_code=wh_code,
        lot_no=lot_no,
        reason=str(payload.get("reason") or "반품 처리"),
        linked_tx_id=tx_id,
        state="COMPLETED",
        created_by=actor_email,
    )
    db.add(row)
    db.commit()
    return {"returnOrder": {"id": row.id, "returnNo": row.return_no, "linkedTxId": tx_id, "supplyAmt": supply}}


# ==================== 5. Vendor Scorecard & Price Lists ====================


def get_vendor_scorecard(db: Session) -> dict[str, Any]:
    suppliers = (
        db.query(ErpPartner)
        .filter(ErpPartner.is_active.is_(True), ErpPartner.partner_type.in_(["SUPPLIER", "BOTH"]))
        .order_by(ErpPartner.partner_code.asc())
        .all()
    )
    pos = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.state != "CANCELLED").all()
    po_lines = db.query(ErpPurchaseOrderLine).all()
    iqc_rows = db.query(ErpQcInspection).filter(ErpQcInspection.insp_type == "IQC").all()
    ncrs = db.query(ErpNcrReport).filter(ErpNcrReport.source_type == "IQC").all()
    prices = db.query(ErpVendorPriceList).order_by(ErpVendorPriceList.partner_code.asc(), ErpVendorPriceList.item_code.asc()).all()
    item_map = {it.item_code: it for it in db.query(ErpItem).all()}

    lines_by_po: dict[str, list[ErpPurchaseOrderLine]] = defaultdict(list)
    for ln in po_lines:
        lines_by_po[ln.po_id].append(ln)

    scorecards: list[dict[str, Any]] = []
    for sup in suppliers:
        sup_pos = [p for p in pos if p.partner_code == sup.partner_code]
        sup_items = {ln.item_code for p in sup_pos for ln in lines_by_po.get(p.id, [])}
        sup_iqcs = [i for i in iqc_rows if i.item_code in sup_items] if sup_items else []
        pass_cnt = sum(1 for i in sup_iqcs if i.result == "PASS")
        ncr_cnt = sum(1 for n in ncrs if n.item_code in sup_items)
        qual_score = round(((pass_cnt / len(sup_iqcs)) * 40.0) if sup_iqcs else max(28.0, 40.0 - ncr_cnt * 6.0), 1)

        fulfilled = sum(1 for p in sup_pos if p.state in {"RECEIVED", "MATCHED", "CLOSED"})
        deliv_score = round(((fulfilled / len(sup_pos)) * 35.0) if sup_pos else 31.0, 1)

        sup_prices = [pr for pr in prices if pr.partner_code == sup.partner_code]
        if sup_prices:
            ratios = []
            for pr in sup_prices:
                std = float(item_map[pr.item_code].standard_cost) if pr.item_code in item_map and item_map[pr.item_code].standard_cost > 0 else pr.unit_price
                ratios.append(pr.unit_price / max(1.0, std))
            avg_ratio = sum(ratios) / len(ratios)
            price_score = round(min(25.0, max(12.0, (2.0 - avg_ratio) * 23.0)), 1)
        else:
            price_score = 21.0

        total_score = round(qual_score + deliv_score + price_score, 1)
        grade = "A" if total_score >= 85 else "B" if total_score >= 70 else "C"
        scorecards.append(
            {
                "partnerCode": sup.partner_code,
                "partnerName": sup.name,
                "poCount": len(sup_pos),
                "totalSpendKrw": round(sum((float(p.total_supply or 0) + float(p.total_vat or 0)) * float(p.exchange_rate or 1.0) for p in sup_pos)),
                "qualityScore": qual_score,
                "deliveryScore": deliv_score,
                "priceScore": price_score,
                "totalScore": total_score,
                "grade": grade,
            }
        )

    scorecards.sort(key=lambda s: s["totalScore"], reverse=True)
    return {
        "scorecards": scorecards,
        "priceList": [
            {
                "id": pr.id,
                "partnerCode": pr.partner_code,
                "partnerName": pr.partner_name,
                "itemCode": pr.item_code,
                "itemName": pr.item_name,
                "unitPrice": round(float(pr.unit_price), 2),
                "currency": pr.currency,
                "moq": float(pr.moq),
                "leadTimeDays": int(pr.lead_time_days),
                "validUntil": pr.valid_until,
                "note": pr.note,
            }
            for pr in prices
        ],
    }


def upsert_vendor_price_list(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    p_code = str(payload.get("partnerCode") or "").strip().upper()
    i_code = str(payload.get("itemCode") or "").strip().upper()
    price = float(payload.get("unitPrice") or 0)
    if not p_code or not i_code or price <= 0:
        raise ValueError("공급사 코드, 품목코드, 계약 단가(>0)를 입력하세요.")
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first()
    item = db.query(ErpItem).filter(ErpItem.item_code == i_code).first()
    if not partner or not item:
        raise ValueError("유효한 공급사 또는 품목코드를 선택하세요.")

    existing = (
        db.query(ErpVendorPriceList)
        .filter(ErpVendorPriceList.partner_code == p_code, ErpVendorPriceList.item_code == i_code)
        .first()
    )
    if existing:
        existing.unit_price = price
        existing.moq = float(payload.get("moq") or existing.moq or 1)
        existing.lead_time_days = int(payload.get("leadTimeDays") or existing.lead_time_days or 7)
        existing.valid_until = str(payload.get("validUntil") or existing.valid_until)[:10]
        existing.note = str(payload.get("note") or existing.note)
        row = existing
    else:
        row = ErpVendorPriceList(
            id=str(uuid4()),
            partner_code=p_code,
            partner_name=partner.name,
            item_code=i_code,
            item_name=item.name,
            unit_price=price,
            currency=str(payload.get("currency") or partner.currency or "KRW").upper(),
            moq=float(payload.get("moq") or 1),
            lead_time_days=int(payload.get("leadTimeDays") or item.lead_time_days or 7),
            valid_until=str(payload.get("validUntil") or "2027-12-31")[:10],
            note=str(payload.get("note") or ""),
        )
        db.add(row)
    db.commit()
    return {"ok": True, "id": row.id}


# ==================== 6. Physical Stock Count (INV-01) & Monthly Stock Ledger ====================


def list_stock_counts(db: Session) -> dict[str, Any]:
    rows = db.query(ErpStockCount).order_by(ErpStockCount.created_at.desc()).limit(60).all()
    return {
        "counts": [
            {
                "id": c.id,
                "countNo": c.count_no,
                "countDate": c.count_date,
                "warehouseCode": c.warehouse_code,
                "itemCode": c.item_code,
                "itemName": c.item_name,
                "lotNo": c.lot_no,
                "bookQty": float(c.book_qty),
                "countedQty": float(c.counted_qty),
                "diffQty": float(c.diff_qty),
                "diffValueKrw": round(float(c.diff_value_krw)),
                "workflowCaseId": c.workflow_case_id,
                "state": c.state,
                "note": c.note,
            }
            for c in rows
        ]
    }


def record_stock_count(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    count_date = str(payload.get("countDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, count_date)

    item_code = str(payload.get("itemCode") or "").strip().upper()
    wh_code = str(payload.get("warehouseCode") or "WH-RAW").strip().upper()
    lot_no = str(payload.get("lotNo") or "").strip()
    counted_qty = float(payload.get("countedQty") or 0.0)
    if not item_code or counted_qty < 0:
        raise ValueError("품목코드와 0 이상의 실사 수량을 입력하세요.")

    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}' 를 찾을 수 없습니다.")

    lot_q = db.query(ErpStockLot).filter(ErpStockLot.item_code == item_code, ErpStockLot.warehouse_code == wh_code)
    if lot_no:
        lot_q = lot_q.filter(ErpStockLot.lot_no == lot_no)
    if not lot_no:
        live = [l for l in lot_q.all() if float(l.qty_on_hand or 0) > 0]
        if len(live) > 1:
            # 창고 전체 실사 수량을 한 Lot 장부와 비교하면 차이가 잘못 잡힌다
            raise ValueError(
                f"{item_code} 는 {wh_code}에 Lot이 {len(live)}개 있습니다. Lot 번호를 지정해 Lot별로 실사 수량을 입력하세요."
            )
    lot = lot_q.first()
    if not lot_no:
        lot_no = lot.lot_no if lot else f"LOT-CNT-{count_date.replace('-', '')}"

    book_qty = float(lot.qty_on_hand) if lot else 0.0
    unit_cost = float(lot.unit_cost if lot else item.standard_cost)
    diff_qty = round(counted_qty - book_qty, 4)
    diff_val = round(diff_qty * unit_cost)

    from app.services.erp_crud_service import next_doc_no

    count_no = next_doc_no(db, ErpStockCount, ErpStockCount.count_no, "CNT")

    wf_case_id = ""
    if diff_qty != 0:
        record_inventory_txn(
            db,
            {
                "txnType": "ADJUST",
                "txnDate": count_date,
                "itemCode": item_code,
                "warehouseCode": wh_code,
                "lotNo": lot_no,
                "qty": diff_qty,
                "unitCost": unit_cost,
                "refDocType": "COUNT",
                "refDocId": count_no,
                "note": f"실사 차이 조정 ({book_qty:g} -> {counted_qty:g})",
            },
            actor.email,
            auto_commit=False,
        )
        wf = create_workflow_case(
            db=db,
            blueprint_code="INV-01",
            title=f"[{count_no}] {item.name} ({wh_code}) 실사 차이({diff_qty:+g}) 조정 승인",
            author=actor,
            body=str(payload.get("note") or f"장부 {book_qty:g} vs 실사 {counted_qty:g} (차이액 {diff_val:+,}원)"),
            facts={"countNo": count_no, "itemCode": item_code, "diffQty": diff_qty, "diffValueKrw": diff_val},
            priority="HIGH" if abs(diff_val) >= 500_000 else "NORMAL",
        )
        wf_case_id = wf.id

    row = ErpStockCount(
        id=str(uuid4()),
        count_no=count_no,
        count_date=count_date,
        warehouse_code=wh_code,
        item_code=item_code,
        item_name=item.name,
        lot_no=lot_no,
        book_qty=book_qty,
        counted_qty=counted_qty,
        diff_qty=diff_qty,
        unit_cost=unit_cost,
        diff_value_krw=diff_val,
        workflow_case_id=wf_case_id,
        state="ADJUSTED_PENDING_APPROVAL" if diff_qty != 0 else "MATCHED",
        note=str(payload.get("note") or ""),
        created_by=actor.email,
    )
    db.add(row)
    db.commit()
    return {
        "count": {
            "id": row.id,
            "countNo": row.count_no,
            "diffQty": diff_qty,
            "diffValueKrw": diff_val,
            "workflowCaseId": wf_case_id,
            "state": row.state,
        }
    }


def get_monthly_stock_ledger(db: Session, period_ym: str) -> dict[str, Any]:
    ym = (period_ym or datetime.now(timezone.utc).strftime("%Y-%m")).strip()[:7]
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).order_by(ErpItem.item_code.asc()).all()
    txns = db.query(ErpInvTxn).all()
    lots = db.query(ErpStockLot).all()

    # 단가는 수량 가중평균으로 구한다 (Lot 단가를 단순 평균하면 소량 고가 Lot 하나가 전체 단가를 왜곡함)
    lot_qty: dict[str, float] = defaultdict(float)
    lot_val: dict[str, float] = defaultdict(float)
    for l in lots:
        q = float(l.qty_on_hand or 0)
        if q > 0:
            lot_qty[l.item_code] += q
            lot_val[l.item_code] += q * float(l.unit_cost or 0)
    # 해당 월 말까지의 입고 원가 가중평균 (과거 월 조회 시 현재 Lot 단가 대신 사용)
    rcv_qty: dict[str, float] = defaultdict(float)
    rcv_val: dict[str, float] = defaultdict(float)
    for t in txns:
        if t.txn_type == "RECEIPT" and (t.txn_date or "")[:7] and (t.txn_date or "")[:7] <= ym and float(t.total_cost or 0) > 0:
            rcv_qty[t.item_code] += abs(float(t.qty or 0))
            rcv_val[t.item_code] += abs(float(t.total_cost or 0))

    rows: list[dict[str, Any]] = []
    for it in items:
        open_qty = 0.0
        in_qty = 0.0
        out_qty = 0.0
        for t in txns:
            if t.item_code != it.item_code:
                continue
            t_ym = (t.txn_date or "")[:7]
            if not t_ym or t_ym > ym:
                continue
            delta = float(t.qty or 0)
            s_qty = float(getattr(t, "signed_qty", 0.0) or 0.0)
            if t.txn_type in {"ISSUE", "SCRAP"}:
                signed = -abs(delta)
            elif t.txn_type == "TRANSFER":
                signed = 0.0
            elif t.txn_type == "ADJUST":
                signed = s_qty if s_qty != 0 else (-abs(delta) if "-" in (t.note or "") and "->" in (t.note or "") and False else delta)
            else:
                signed = abs(delta)
            if t_ym < ym:
                open_qty += signed
            elif t_ym == ym:
                if signed >= 0:
                    in_qty += signed
                else:
                    out_qty += abs(signed)
        close_qty = round(open_qty + in_qty - out_qty, 4)
        if rcv_qty.get(it.item_code, 0) > 0:
            avg_cost = round(rcv_val[it.item_code] / rcv_qty[it.item_code], 2)
        elif lot_qty.get(it.item_code, 0) > 0:
            avg_cost = round(lot_val[it.item_code] / lot_qty[it.item_code], 2)
        else:
            avg_cost = float(it.standard_cost or 0)
        rows.append(
            {
                "itemCode": it.item_code,
                "itemName": it.name,
                "itemType": it.item_type,
                "uom": it.uom,
                "openingQty": round(open_qty, 4),
                "inQty": round(in_qty, 4),
                "outQty": round(out_qty, 4),
                "closingQty": close_qty,
                "unitCost": avg_cost,
                "closingValueKrw": round(close_qty * avg_cost),
            }
        )

    return {
        "periodYm": ym,
        "totalClosingValueKrw": sum(r["closingValueKrw"] for r in rows),
        "rows": rows,
    }
