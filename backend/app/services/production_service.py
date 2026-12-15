"""Production Planning & MES (PP) service: MRP Explosion, Work Orders, Material Issue, MES Reporting, Cost Variance."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpBomBaseline,
    ErpItem,
    ErpMesReport,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpRoutingStep,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockLot,
    ErpWorkCenter,
    ErpWorkOrder,
    User,
)
from app.services.bom_service import compute_baseline_rollup
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn
from app.services.workflow_service import create_workflow_case


def _select_prod_baseline(db: Session, product_item_code: str) -> ErpBomBaseline | None:
    mbom = (
        db.query(ErpBomBaseline)
        .filter(
            ErpBomBaseline.product_item_code == product_item_code,
            ErpBomBaseline.view_kind == "MBOM",
            ErpBomBaseline.state == "RELEASED",
        )
        .order_by(ErpBomBaseline.version.desc(), ErpBomBaseline.created_at.desc())
        .first()
    )
    if mbom:
        return mbom
    return (
        db.query(ErpBomBaseline)
        .filter(
            ErpBomBaseline.product_item_code == product_item_code,
            ErpBomBaseline.view_kind == "EBOM",
            ErpBomBaseline.state == "RELEASED",
        )
        .order_by(ErpBomBaseline.version.desc(), ErpBomBaseline.created_at.desc())
        .first()
    )


def _calc_std_labor_cost(db: Session, product_item_code: str, qty: float) -> float:
    steps = db.query(ErpRoutingStep).filter(ErpRoutingStep.product_item_code == product_item_code).all()
    wcs = {w.code: w for w in db.query(ErpWorkCenter).all()}
    total = 0.0
    for st in steps:
        wc = wcs.get(st.work_center_code)
        rate = float(wc.hourly_rate_krw) if wc else 45_000.0
        hrs = (float(st.setup_mins) + float(st.run_mins_per_unit) * qty) / 60.0
        total += hrs * rate
    return round(total)


def _serialize_wo(wo: ErpWorkOrder, reports: list[ErpMesReport]) -> dict[str, Any]:
    std_tot = round(float(wo.std_material_cost) + float(wo.std_labor_cost))
    act_tot = round(float(wo.actual_material_cost) + float(wo.actual_labor_cost))
    variance = act_tot - std_tot if (wo.materials_issued or wo.actual_labor_cost > 0) else 0
    return {
        "id": wo.id,
        "woNo": wo.wo_no,
        "soId": wo.so_id,
        "soNo": wo.so_no,
        "productItemCode": wo.product_item_code,
        "productName": wo.product_name,
        "bomBaselineId": wo.bom_baseline_id,
        "qtyPlanned": float(wo.qty_planned),
        "qtyGood": float(wo.qty_good),
        "qtyScrap": float(wo.qty_scrap),
        "startDate": wo.start_date,
        "dueDate": wo.due_date,
        "state": wo.state,
        "materialsIssued": bool(wo.materials_issued),
        "stdMaterialCost": round(float(wo.std_material_cost)),
        "actualMaterialCost": round(float(wo.actual_material_cost)),
        "stdLaborCost": round(float(wo.std_labor_cost)),
        "actualLaborCost": round(float(wo.actual_labor_cost)),
        "stdTotalCost": std_tot,
        "actualTotalCost": act_tot,
        "costVarianceKrw": variance,
        "actualHours": round(float(wo.actual_hours), 2),
        "lotNo": wo.lot_no,
        "workflowCaseId": wo.workflow_case_id,
        "note": wo.note,
        "mesReports": [
            {
                "id": r.id,
                "stepNo": r.step_no,
                "opName": r.op_name,
                "workCenterCode": r.work_center_code,
                "reportDate": r.report_date,
                "qtyGood": float(r.qty_good),
                "qtyScrap": float(r.qty_scrap),
                "runHours": float(r.run_hours),
                "defectReason": r.defect_reason,
                "operatorName": r.operator_name,
            }
            for r in reports
        ],
    }


def get_production_overview(db: Session) -> dict[str, Any]:
    wcs = db.query(ErpWorkCenter).filter(ErpWorkCenter.is_active.is_(True)).order_by(ErpWorkCenter.id.asc()).all()
    routings = db.query(ErpRoutingStep).order_by(ErpRoutingStep.product_item_code.asc(), ErpRoutingStep.step_no.asc()).all()
    wos = db.query(ErpWorkOrder).order_by(ErpWorkOrder.due_date.asc(), ErpWorkOrder.created_at.desc()).all()
    reports = db.query(ErpMesReport).order_by(ErpMesReport.report_date.desc(), ErpMesReport.created_at.desc()).all()

    rep_by_wo: dict[str, list[ErpMesReport]] = {}
    for r in reports:
        rep_by_wo.setdefault(r.wo_id, []).append(r)

    ser_wos = [_serialize_wo(wo, rep_by_wo.get(wo.id, [])) for wo in wos]
    active_cnt = sum(1 for wo in wos if wo.state in {"PLANNED", "RELEASED", "IN_PROGRESS"})
    planned_tot = sum(float(wo.qty_planned) for wo in wos if wo.state != "CANCELLED")
    good_tot = sum(float(wo.qty_good) for wo in wos)
    scrap_tot = sum(float(wo.qty_scrap) for wo in wos)
    yield_pct = round((good_tot / (good_tot + scrap_tot)) * 100.0, 1) if (good_tot + scrap_tot) > 0 else 100.0
    var_tot = sum(w["costVarianceKrw"] for w in ser_wos)

    return {
        "kpis": {
            "activeWoCount": active_cnt,
            "plannedQtyTotal": round(planned_tot, 2),
            "goodQtyTotal": round(good_tot, 2),
            "yieldPct": yield_pct,
            "costVarianceKrw": round(var_tot),
        },
        "workCenters": [
            {
                "code": w.code,
                "name": w.name,
                "dept": w.dept,
                "hourlyRateKrw": round(float(w.hourly_rate_krw)),
                "dailyCapacityHrs": float(w.daily_capacity_hrs),
            }
            for w in wcs
        ],
        "routings": [
            {
                "id": rt.id,
                "productItemCode": rt.product_item_code,
                "stepNo": rt.step_no,
                "opName": rt.op_name,
                "workCenterCode": rt.work_center_code,
                "setupMins": float(rt.setup_mins),
                "runMinsPerUnit": float(rt.run_mins_per_unit),
            }
            for rt in routings
        ],
        "workOrders": ser_wos,
    }


def run_mrp_explosion(db: Session) -> dict[str, Any]:
    """Explode open Sales Orders against FG stock & active WOs -> BOM component net shortages."""
    open_so_lines = (
        db.query(ErpSalesOrderLine, ErpSalesOrder)
        .join(ErpSalesOrder, ErpSalesOrderLine.so_id == ErpSalesOrder.id)
        .filter(ErpSalesOrder.state.in_(["CONFIRMED", "PARTIAL_SHIPPED"]))
        .all()
    )
    lots = db.query(ErpStockLot).all()
    wos = db.query(ErpWorkOrder).filter(ErpWorkOrder.state.in_(["PLANNED", "RELEASED", "IN_PROGRESS"])).all()
    open_pos = (
        db.query(ErpPurchaseOrderLine, ErpPurchaseOrder)
        .join(ErpPurchaseOrder, ErpPurchaseOrderLine.po_id == ErpPurchaseOrder.id)
        .filter(ErpPurchaseOrder.state.in_(["DRAFT", "ISSUED", "PARTIAL_RECEIVED"]))
        .all()
    )
    open_pr_items = {pr.item_code for pr in db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.state == "OPEN").all()}
    item_map = {it.item_code: it for it in db.query(ErpItem).all()}

    stock_avail: dict[str, float] = {}
    for l in lots:
        stock_avail[l.item_code] = stock_avail.get(l.item_code, 0.0) + max(0.0, float(l.qty_on_hand) - float(l.qty_reserved))

    wo_supply: dict[str, float] = {}
    for wo in wos:
        rem_wo = max(0.0, float(wo.qty_planned) - float(wo.qty_good))
        wo_supply[wo.product_item_code] = wo_supply.get(wo.product_item_code, 0.0) + rem_wo

    po_supply: dict[str, float] = {}
    for line, _po in open_pos:
        rem_po = max(0.0, float(line.qty_ordered) - float(line.qty_received))
        po_supply[line.item_code] = po_supply.get(line.item_code, 0.0) + rem_po

    fg_demand: dict[str, float] = {}
    for ln, _so in open_so_lines:
        rem = max(0.0, float(ln.qty_ordered) - float(ln.qty_shipped))
        if rem > 0:
            fg_demand[ln.item_code] = fg_demand.get(ln.item_code, 0.0) + rem

    product_plans: list[dict[str, Any]] = []
    comp_gross: dict[str, float] = {}

    for prod_code, gross_so in sorted(fg_demand.items()):
        fg_on_hand = round(stock_avail.get(prod_code, 0.0), 4)
        in_wip = round(wo_supply.get(prod_code, 0.0), 4)
        net_to_build = max(0.0, round(gross_so - fg_on_hand - in_wip, 4))
        it = item_map.get(prod_code)
        product_plans.append(
            {
                "productItemCode": prod_code,
                "productName": it.name if it else prod_code,
                "openOrderDemand": round(gross_so, 4),
                "fgAvailable": fg_on_hand,
                "wipPlanned": in_wip,
                "netProductionReq": net_to_build,
            }
        )
        # Explode total open production load (in-flight non-issued WOs + net_to_build)
        non_issued_wo = sum(
            max(0.0, float(w.qty_planned) - float(w.qty_good))
            for w in wos
            if w.product_item_code == prod_code and not w.materials_issued
        )
        explode_qty = non_issued_wo + net_to_build
        if explode_qty > 0:
            bl = _select_prod_baseline(db, prod_code)
            if bl:
                rollup = compute_baseline_rollup(db, bl.id)
                for r in rollup["rollup"]:
                    c = r["itemCode"]
                    comp_gross[c] = round(comp_gross.get(c, 0.0) + explode_qty * float(r["totalQuantity"]), 4)

    material_reqs: list[dict[str, Any]] = []
    for c_code, gross_req in sorted(comp_gross.items()):
        it = item_map.get(c_code)
        avail = round(stock_avail.get(c_code, 0.0), 4)
        on_order = round(po_supply.get(c_code, 0.0), 4)
        shortage = max(0.0, round(gross_req - avail - on_order, 4))
        material_reqs.append(
            {
                "itemCode": c_code,
                "itemName": it.name if it else c_code,
                "uom": it.uom if it else "EA",
                "grossReq": gross_req,
                "onHandAvail": avail,
                "openPoQty": on_order,
                "netShortage": shortage,
                "hasOpenPr": c_code in open_pr_items,
                "action": "ORDER_PR" if shortage > 0 else "SUFFICIENT",
            }
        )

    return {
        "productPlans": product_plans,
        "materialRequirements": material_reqs,
        "shortageCount": sum(1 for m in material_reqs if m["netShortage"] > 0),
    }


def create_prs_from_mrp(db: Session, actor_name: str) -> dict[str, Any]:
    mrp = run_mrp_explosion(db)
    today_str = datetime.now(timezone.utc).date().isoformat()
    year_prefix = f"PR-{datetime.now(timezone.utc).year}-"
    cnt = db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.pr_no.like(f"{year_prefix}%")).count()
    created: list[dict[str, Any]] = []

    for m in mrp["materialRequirements"]:
        if m["netShortage"] <= 0 or m["hasOpenPr"]:
            continue
        cnt += 1
        pr_no = f"{year_prefix}{cnt:03d}"
        db.add(
            ErpPurchaseRequest(
                id=str(uuid4()),
                pr_no=pr_no,
                item_code=m["itemCode"],
                item_name=m["itemName"],
                qty=m["netShortage"],
                required_date=today_str,
                reason=f"MRP 순소요 부족분 (총소요 {m['grossReq']:g}, 가용 {m['onHandAvail']:g}, 발주중 {m['openPoQty']:g})",
                source_ref="MRP",
                state="OPEN",
                created_by=actor_name,
            )
        )
        created.append({"prNo": pr_no, "itemCode": m["itemCode"], "qty": m["netShortage"]})

    db.commit()
    return {"createdCount": len(created), "prs": created}


def create_work_order(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    prod_code = str(payload.get("productItemCode") or "").strip().upper()
    qty = float(payload.get("qtyPlanned") or 0.0)
    if not prod_code or qty <= 0:
        raise ValueError("생산 품목코드와 0보다 큰 계획 수량을 입력하세요.")

    item = db.query(ErpItem).filter(ErpItem.item_code == prod_code).first()
    if not item:
        raise ValueError(f"품목코드 '{prod_code}' 를 찾을 수 없습니다.")

    bl = _select_prod_baseline(db, prod_code)
    bl_id = bl.id if bl else ""
    unit_mat_cost = float(compute_baseline_rollup(db, bl.id)["totalStandardCost"]) if bl else float(item.standard_cost)
    std_mat_cost = round(unit_mat_cost * qty)
    std_labor_cost = _calc_std_labor_cost(db, prod_code, qty)

    start_date = str(payload.get("startDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    due_date = str(payload.get("dueDate") or start_date)[:10]
    so_id = str(payload.get("soId") or "").strip()
    so_no = ""
    if so_id:
        so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
        so_no = so.so_no if so else ""

    year_prefix = f"WO-{datetime.now(timezone.utc).year}-"
    cnt = db.query(ErpWorkOrder).filter(ErpWorkOrder.wo_no.like(f"{year_prefix}%")).count()
    wo_no = f"{year_prefix}{cnt + 1:03d}"

    wf_case_id = ""
    if bool(payload.get("requireSopApproval")):
        wf = create_workflow_case(
            db=db,
            blueprint_code="PRD-06",
            title=f"[{wo_no}] {item.name} ({qty:g}{item.uom}) 양산 이관·작업지시 승인",
            author=actor,
            body=str(payload.get("note") or "제조 준비 및 공정표 검증"),
            facts={"woNo": wo_no, "productItemCode": prod_code, "qtyPlanned": qty, "stdTotalCost": std_mat_cost + std_labor_cost},
            priority="NORMAL",
        )
        wf_case_id = wf.id

    wo = ErpWorkOrder(
        id=str(uuid4()),
        wo_no=wo_no,
        so_id=so_id,
        so_no=so_no,
        product_item_code=prod_code,
        product_name=item.name,
        bom_baseline_id=bl_id,
        qty_planned=qty,
        start_date=start_date,
        due_date=due_date,
        state="RELEASED",
        materials_issued=False,
        std_material_cost=std_mat_cost,
        actual_material_cost=0.0,
        std_labor_cost=std_labor_cost,
        actual_labor_cost=0.0,
        lot_no=f"LOT-{wo_no}",
        workflow_case_id=wf_case_id,
        note=str(payload.get("note") or ""),
        created_by=actor.email,
    )
    db.add(wo)
    db.commit()
    db.refresh(wo)
    return {"wo": _serialize_wo(wo, [])}


def issue_work_order_materials(db: Session, *, wo_id: str, issue_date: str, actor_name: str) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == wo_id).first()
    if not wo:
        raise ValueError("작업지시(WO)를 찾을 수 없습니다.")
    if wo.state in {"COMPLETED", "CANCELLED"}:
        raise ValueError("완료되거나 취소된 작업지시에는 자재를 불출할 수 없습니다.")

    reports = db.query(ErpMesReport).filter(ErpMesReport.wo_id == wo.id).all()
    if wo.materials_issued:
        return {"alreadyIssued": True, "wo": _serialize_wo(wo, reports)}

    i_date = str(issue_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, i_date)

    if not wo.bom_baseline_id:
        raise ValueError(f"{wo.product_item_code} 에 연결된 BOM 베이스라인이 없어 소요 자재를 산출할 수 없습니다.")

    rollup = compute_baseline_rollup(db, wo.bom_baseline_id)
    total_issued_cost = 0.0

    for comp in rollup["rollup"]:
        req_qty = round(float(comp["totalQuantity"]) * float(wo.qty_planned), 4)
        if req_qty <= 0:
            continue
        c_code = comp["itemCode"]
        lots = (
            db.query(ErpStockLot)
            .filter(ErpStockLot.item_code == c_code, ErpStockLot.qty_on_hand > 0)
            .order_by(ErpStockLot.received_date.asc())
            .all()
        )
        avail = sum(float(l.qty_on_hand) for l in lots)
        if avail < req_qty - 1e-6:
            raise ValueError(f"자재 불출 재고 부족: {c_code} 필요 {req_qty:g}, 현재고 {avail:g}")

        rem = req_qty
        for lot in lots:
            if rem <= 1e-6:
                break
            take = min(rem, float(lot.qty_on_hand))
            if take <= 0:
                continue
            res = record_inventory_txn(
                db,
                {
                    "txnType": "ISSUE",
                    "txnDate": i_date,
                    "itemCode": c_code,
                    "warehouseCode": lot.warehouse_code,
                    "lotNo": lot.lot_no,
                    "qty": take,
                    "refDocType": "WO",
                    "refDocId": wo.wo_no,
                    "note": f"{wo.wo_no} 생산 자재 불출",
                },
                actor_name=actor_name,
                auto_commit=False,
            )
            total_issued_cost += float(res["txn"]["totalCost"])
            rem = round(rem - take, 4)

    wo.materials_issued = True
    wo.actual_material_cost = round(total_issued_cost)
    if wo.state in {"PLANNED", "RELEASED"}:
        wo.state = "IN_PROGRESS"
    db.commit()
    return {"alreadyIssued": False, "wo": _serialize_wo(wo, reports)}


def record_mes_progress(db: Session, *, wo_id: str, payload: dict[str, Any], actor_name: str) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == wo_id).first()
    if not wo:
        raise ValueError("작업지시(WO)를 찾을 수 없습니다.")
    if wo.state == "CANCELLED":
        raise ValueError("취소된 작업지시에는 공정 실적을 보고할 수 없습니다.")

    r_date = str(payload.get("reportDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    qty_good = float(payload.get("qtyGood") or 0.0)
    qty_scrap = float(payload.get("qtyScrap") or 0.0)
    run_hours = float(payload.get("runHours") or 0.0)
    if qty_good < 0 or qty_scrap < 0 or run_hours < 0:
        raise ValueError("실적 수량 및 작업시간은 0 이상이어야 합니다.")

    wc_code = str(payload.get("workCenterCode") or "WC-ASM").strip().upper()
    wc = db.query(ErpWorkCenter).filter(ErpWorkCenter.code == wc_code).first()
    rate = float(wc.hourly_rate_krw) if wc else 45_000.0
    step_no = int(payload.get("stepNo") or 20)
    op_name = str(payload.get("opName") or (wc.name if wc else "조립/검사"))

    rep = ErpMesReport(
        id=str(uuid4()),
        wo_id=wo.id,
        wo_no=wo.wo_no,
        step_no=step_no,
        op_name=op_name,
        work_center_code=wc_code,
        report_date=r_date,
        qty_good=qty_good,
        qty_scrap=qty_scrap,
        run_hours=run_hours,
        defect_reason=str(payload.get("defectReason") or ""),
        operator_name=str(payload.get("operatorName") or actor_name),
    )
    db.add(rep)
    wo.actual_hours = round(float(wo.actual_hours) + run_hours, 2)
    wo.actual_labor_cost = round(float(wo.actual_labor_cost) + run_hours * rate)
    wo.qty_scrap = round(float(wo.qty_scrap) + qty_scrap, 4)
    if wo.state in {"PLANNED", "RELEASED"}:
        wo.state = "IN_PROGRESS"

    if qty_scrap > 0:
        assert_period_unlocked(db, r_date)
        record_inventory_txn(
            db,
            {
                "txnType": "RECEIPT",
                "txnDate": r_date,
                "itemCode": wo.product_item_code,
                "warehouseCode": "WH-QUAR",
                "lotNo": f"QUAR-{wo.wo_no}",
                "qty": qty_scrap,
                "unitCost": round((float(wo.std_material_cost) + float(wo.std_labor_cost)) / max(1.0, float(wo.qty_planned))),
                "refDocType": "WO",
                "refDocId": wo.wo_no,
                "note": f"공정 불량 격리 ({rep.defect_reason or op_name})",
            },
            actor_name=actor_name,
            auto_commit=False,
        )

    db.commit()
    reports = db.query(ErpMesReport).filter(ErpMesReport.wo_id == wo.id).order_by(ErpMesReport.created_at.desc()).all()
    return {"wo": _serialize_wo(wo, reports)}


def complete_work_order(
    db: Session,
    *,
    wo_id: str,
    complete_date: str,
    qty_good: float,
    warehouse_code: str,
    actor_name: str,
) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == wo_id).first()
    if not wo:
        raise ValueError("작업지시(WO)를 찾을 수 없습니다.")
    if wo.state == "COMPLETED":
        raise ValueError("이미 완료 입고 처리된 작업지시입니다.")
    if qty_good <= 0:
        raise ValueError("완료 양품 수량은 0보다 커야 합니다.")

    c_date = str(complete_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, c_date)

    eff_mat = float(wo.actual_material_cost) if wo.materials_issued else float(wo.std_material_cost)
    eff_labor = float(wo.actual_labor_cost) if float(wo.actual_labor_cost) > 0 else float(wo.std_labor_cost)
    unit_mfg_cost = round((eff_mat + eff_labor) / qty_good, 2)

    record_inventory_txn(
        db,
        {
            "txnType": "RECEIPT",
            "txnDate": c_date,
            "itemCode": wo.product_item_code,
            "warehouseCode": warehouse_code or "WH-FG",
            "lotNo": wo.lot_no or f"LOT-{wo.wo_no}",
            "qty": qty_good,
            "unitCost": unit_mfg_cost,
            "refDocType": "WO",
            "refDocId": wo.wo_no,
            "note": f"{wo.wo_no} 생산 완료 완제품 입고 (단가 {round(unit_mfg_cost):,}원)",
        },
        actor_name=actor_name,
        auto_commit=False,
    )

    wo.qty_good = round(qty_good, 4)
    wo.state = "COMPLETED"
    db.commit()
    reports = db.query(ErpMesReport).filter(ErpMesReport.wo_id == wo.id).order_by(ErpMesReport.created_at.desc()).all()
    return {"wo": _serialize_wo(wo, reports)}
