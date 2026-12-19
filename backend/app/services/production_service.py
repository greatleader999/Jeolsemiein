"""Production Planning & MES (PP) service: MRP Explosion, Work Orders, Material Issue, MES Reporting, Cost Variance."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpInvTxn,
    ErpItem,
    ErpMesReport,
    ErpMrpRun,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpRoutingStep,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockLot,
    ErpWoRoutingStep,
    ErpWorkCenter,
    ErpWorkOrder,
    User,
)
from app.services.bom_service import compute_baseline_rollup
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn
from app.services.workflow_service import create_workflow_case


def _select_prod_baseline(db: Session, product_item_code: str, target_date: str = "") -> ErpBomBaseline | None:
    eff_d = (target_date or datetime.now(timezone.utc).date().isoformat())[:10]
    for vk in ("MBOM", "EBOM"):
        rows = (
            db.query(ErpBomBaseline)
            .filter(
                ErpBomBaseline.product_item_code == product_item_code,
                ErpBomBaseline.view_kind == vk,
                ErpBomBaseline.state == "RELEASED",
            )
            .order_by(ErpBomBaseline.version.desc(), ErpBomBaseline.created_at.desc())
            .all()
        )
        # ECO로 EBOM이 바뀌어 낡은(stale) MBOM은 건너뛰고, 모두 낡았으면 EBOM을 쓴다
        rows = [b for b in rows if not (vk == "MBOM" and bool(getattr(b, "is_stale", False)))]
        if not rows:
            continue
        date_matched = [
            b for b in rows
            if b.effectivity_type != "DATE" or not (b.effective_from or "").strip() or b.effective_from <= eff_d
        ]
        return date_matched[0] if date_matched else rows[0]
    return None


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
        "parentWoId": getattr(wo, "parent_wo_id", "") or "",
        "bomVersion": int(getattr(wo, "bom_version", 1) or 1),
        "bomSourceHash": getattr(wo, "bom_source_hash", "") or "",
        "isBomStale": bool(getattr(wo, "is_bom_stale", False)),
        "rowVersion": int(getattr(wo, "row_version", 1) or 1),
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
        if l.warehouse_code == "WH-QUAR":
            continue
        stock_avail[l.item_code] = stock_avail.get(l.item_code, 0.0) + max(
            0.0, float(l.qty_on_hand) - float(l.qty_reserved) - float(l.qty_quarantine)
        )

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
    from app.services.erp_crud_service import next_doc_no

    mrp = run_mrp_explosion(db)
    today_str = datetime.now(timezone.utc).date().isoformat()
    created: list[dict[str, Any]] = []

    for m in mrp["materialRequirements"]:
        if m["netShortage"] <= 0 or m["hasOpenPr"]:
            continue
        pr_no = next_doc_no(db, ErpPurchaseRequest, ErpPurchaseRequest.pr_no, "PR")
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

    from app.services.erp_crud_service import next_doc_no

    wo_no = next_doc_no(db, ErpWorkOrder, ErpWorkOrder.wo_no, "WO")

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

    wo_id = str(uuid4())
    wo = ErpWorkOrder(
        id=wo_id,
        wo_no=wo_no,
        so_id=so_id,
        so_no=so_no,
        parent_wo_id=str(payload.get("parentWoId") or "").strip(),
        product_item_code=prod_code,
        product_name=item.name,
        bom_baseline_id=bl_id,
        bom_version=int(bl.version or 1) if bl else 1,
        bom_source_hash=(bl.source_hash or "") if bl else "",
        is_bom_stale=False,
        row_version=1,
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
    routing_steps = (
        db.query(ErpRoutingStep)
        .filter(ErpRoutingStep.product_item_code == prod_code)
        .order_by(ErpRoutingStep.step_no.asc())
        .all()
    )
    for rt in routing_steps:
        db.add(
            ErpWoRoutingStep(
                id=str(uuid4()),
                wo_id=wo_id,
                wo_no=wo_no,
                step_no=rt.step_no,
                op_name=rt.op_name,
                work_center_code=rt.work_center_code,
                status="READY",
                barcode_token=f"POP|WO:{wo_no}|STEP:{rt.step_no}|WC:{rt.work_center_code}",
            )
        )
    db.commit()
    db.refresh(wo)
    return {"wo": _serialize_wo(wo, [])}


def _wo_issue_components(db: Session, wo: ErpWorkOrder) -> list[tuple[str, float]]:
    """작업지시 1개당 불출할 자재 (품목, 단위 소요량).

    - 하위 작업지시(반제품)가 따로 있는 노드는 그 아래 원자재를 펼치지 않고 반제품 자체를 불출한다.
      하위 작업지시가 원자재를 쓰므로, 상위까지 원자재를 펼치면 같은 원자재가 두 번 빠진다.
    - 자기 BOM이 없는 반제품 하위 작업지시는 상위 작업지시 BOM에서 그 반제품 아래 구성만 불출한다.
    """
    def _collect(tree: list[dict[str, Any]], stop_items: set[str], root_key: str | None, root_mult: float) -> dict[str, float]:
        out: dict[str, float] = {}
        skipped: set[str] = set()
        allowed: set[str] = set()
        for node in tree:
            key = node["occurrenceKey"]
            parent = node.get("parentKey") or ""
            if root_key is not None:
                if parent == root_key or parent in allowed:
                    allowed.add(key)
                else:
                    continue
            if parent in skipped:
                skipped.add(key)
                continue
            code = node["childItemCode"]
            qty = float(node["cumulativeQty"]) / root_mult
            if code in stop_items and node.get("hasChildren"):
                out[code] = round(out.get(code, 0.0) + qty, 6)
                skipped.add(key)
            elif not node.get("hasChildren"):
                out[code] = round(out.get(code, 0.0) + qty, 6)
        return out

    child_items = {
        c.product_item_code
        for c in db.query(ErpWorkOrder).filter(ErpWorkOrder.parent_wo_id == wo.id, ErpWorkOrder.state != "CANCELLED").all()
    }
    if wo.bom_baseline_id:
        tree = compute_baseline_rollup(db, wo.bom_baseline_id)["tree"]
        return list(_collect(tree, child_items, None, 1.0).items())
    parent = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == (wo.parent_wo_id or "")).first() if wo.parent_wo_id else None
    if parent is not None and parent.bom_baseline_id:
        tree = compute_baseline_rollup(db, parent.bom_baseline_id)["tree"]
        node = next((n for n in tree if n["childItemCode"] == wo.product_item_code and n.get("hasChildren")), None)
        if node is not None and float(node["cumulativeQty"]) > 0:
            return list(_collect(tree, set(), node["occurrenceKey"], float(node["cumulativeQty"])).items())
    return []


def issue_work_order_materials(db: Session, *, wo_id: str, issue_date: str, actor_name: str, auto_commit: bool = True) -> dict[str, Any]:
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

    components = _wo_issue_components(db, wo)
    if not components:
        raise ValueError(f"{wo.product_item_code} 에 연결된 BOM 베이스라인이 없어 소요 자재를 산출할 수 없습니다.")

    total_issued_cost = 0.0

    for c_code, per_unit in components:
        req_qty = round(float(per_unit) * float(wo.qty_planned), 4)
        if req_qty <= 0:
            continue
        lots = (
            db.query(ErpStockLot)
            .filter(
                ErpStockLot.item_code == c_code,
                ErpStockLot.warehouse_code != "WH-QUAR",
                ErpStockLot.qty_on_hand > 0,
            )
            .order_by(ErpStockLot.received_date.asc())
            .all()
        )
        avail = sum(max(0.0, float(l.qty_on_hand) - float(l.qty_reserved) - float(l.qty_quarantine)) for l in lots)
        if avail < req_qty - 1e-6:
            raise ValueError(f"자재 불출 재고 부족: {c_code} 필요 {req_qty:g}, 현재고 {avail:g}")

        rem = req_qty
        for lot in lots:
            if rem <= 1e-6:
                break
            lot_avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved) - float(lot.qty_quarantine))
            take = min(rem, lot_avail)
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
                    "locationBin": lot.location_bin,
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
    if auto_commit:
        db.commit()
    else:
        db.flush()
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
    wo.qty_good = round(float(wo.qty_good) + qty_good, 4)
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
    if wo.state == "CANCELLED":
        raise ValueError("취소된 작업지시는 완료 입고 처리할 수 없습니다.")
    if qty_good <= 0:
        raise ValueError("완료 양품 수량은 0보다 커야 합니다.")

    c_date = str(complete_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, c_date)

    if not wo.materials_issued and _wo_issue_components(db, wo):
        # 자재 불출 없이 완료하면 완제품만 늘고 원자재는 그대로 남는다. 완료 시점에 BOM 소요량을 백플러시로 불출한다.
        # 불출과 완제품 입고를 한 번에 저장해, 입고가 실패하면 불출도 함께 취소되게 한다
        issue_work_order_materials(db, wo_id=wo.id, issue_date=c_date, actor_name=actor_name, auto_commit=False)

    eff_mat = float(wo.actual_material_cost) if wo.materials_issued else float(wo.std_material_cost)
    eff_labor = float(wo.actual_labor_cost) if float(wo.actual_labor_cost) > 0 else float(wo.std_labor_cost)
    # 공정 불량으로 격리창고에 이미 입고한 금액은 완제품 원가에서 뺀다 (같은 원가를 두 번 재고자산으로 잡지 않음)
    scrap_value = sum(
        abs(float(t.total_cost or 0))
        for t in db.query(ErpInvTxn)
        .filter(ErpInvTxn.ref_doc_type == "WO", ErpInvTxn.ref_doc_id == wo.wo_no, ErpInvTxn.txn_type == "RECEIPT", ErpInvTxn.warehouse_code == "WH-QUAR")
        .all()
    )
    unit_mfg_cost = round(max(0.0, eff_mat + eff_labor - scrap_value) / qty_good, 2)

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


# ==================== Multi-Level Recursive MRP Pegging & Shop-Floor POP Terminal ====================


def run_multilevel_mrp_pegging(db: Session, actor_name: str = "system", *, save_run: bool = True) -> dict[str, Any]:
    """True multi-level recursive MRP with intermediate assembly netting, lead-time offset & full SO->WO->Sub-WO->PO pegging."""
    from datetime import date, timedelta
    from app.services.erp_crud_service import next_doc_no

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
    item_map = {it.item_code: it for it in db.query(ErpItem).all()}

    # Running free supply pool (nets top-down level by level)
    free_stock: dict[str, float] = {}
    for l in lots:
        if l.warehouse_code == "WH-QUAR":
            continue
        free_stock[l.item_code] = free_stock.get(l.item_code, 0.0) + max(
            0.0, float(l.qty_on_hand) - float(l.qty_reserved) - float(l.qty_quarantine)
        )
    free_wo: dict[str, float] = {}
    for wo in wos:
        free_wo[wo.product_item_code] = free_wo.get(wo.product_item_code, 0.0) + max(0.0, float(wo.qty_planned) - float(wo.qty_good))
    free_po: dict[str, float] = {}
    for ln, _po in open_pos:
        free_po[ln.item_code] = free_po.get(ln.item_code, 0.0) + max(0.0, float(ln.qty_ordered) - float(ln.qty_received))

    def _consume_pool(code: str, qty: float) -> tuple[float, float, float]:
        stk = min(qty, free_stock.get(code, 0.0))
        free_stock[code] = round(free_stock.get(code, 0.0) - stk, 4)
        rem = round(qty - stk, 4)
        sup_wo = min(rem, free_wo.get(code, 0.0))
        free_wo[code] = round(free_wo.get(code, 0.0) - sup_wo, 4)
        rem = round(rem - sup_wo, 4)
        sup_po = min(rem, free_po.get(code, 0.0))
        free_po[code] = round(free_po.get(code, 0.0) - sup_po, 4)
        shortage = max(0.0, round(rem - sup_po, 4))
        return round(stk, 4), round(sup_wo + sup_po, 4), shortage

    planned_orders: list[dict[str, Any]] = []

    def _explode_node(
        item_code: str,
        gross_qty: float,
        need_date_s: str,
        level: int,
        so_id: str,
        so_no: str,
        visited: set[str],
    ) -> dict[str, Any]:
        it = item_map.get(item_code)
        on_hand_used, open_sup_used, net_short = _consume_pool(item_code, gross_qty)
        lt = int(it.lead_time_days if it else 5)
        try:
            start_dt = (date.fromisoformat(need_date_s[:10]) - timedelta(days=lt)).isoformat()
        except Exception:
            start_dt = need_date_s[:10]

        bl = _select_prod_baseline(db, item_code, need_date_s)
        has_own_bom = bl is not None and item_code not in visited
        action_type = "SUFFICIENT"
        if net_short > 0:
            if level == 0 and has_own_bom:
                action_type = "PLANNED_WO"
            elif has_own_bom or (it and it.item_type == "SEMI"):
                action_type = "PLANNED_SUB_WO"
            else:
                action_type = "PLANNED_PR"
            planned_orders.append(
                {
                    "level": level,
                    "itemCode": item_code,
                    "itemName": it.name if it else item_code,
                    "itemType": it.item_type if it else "RAW",
                    "qty": net_short,
                    "needDate": need_date_s[:10],
                    "startDate": start_dt,
                    "actionType": action_type,
                    "soId": so_id,
                    "soNo": so_no,
                }
            )

        children_nodes: list[dict[str, Any]] = []
        if has_own_bom and net_short > 0 and bl is not None:
            next_visited = set(visited) | {item_code}
            occs = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.baseline_id == bl.id).order_by(ErpBomOccurrence.position_no.asc()).all()
            by_parent: dict[str, list[ErpBomOccurrence]] = {}
            for o in occs:
                by_parent.setdefault(o.parent_key or "", []).append(o)

            def _walk_occ(parent_k: str, parent_mult: float, occ_lvl: int) -> list[dict[str, Any]]:
                out_list: list[dict[str, Any]] = []
                for o in by_parent.get(parent_k, []):
                    sub_occs = by_parent.get(o.occurrence_key, [])
                    eff_ratio = float(o.quantity) * (int(o.share_numerator or 1) / max(1, int(o.share_denominator or 1)))
                    c_gross = round(parent_mult * eff_ratio, 4)
                    # Check if this child item has intra-baseline sub-nodes OR its own BOM baseline
                    c_bl = _select_prod_baseline(db, o.child_item_code, start_dt)
                    if sub_occs:
                        c_item = item_map.get(o.child_item_code)
                        ch_oh, ch_sup, ch_short = _consume_pool(o.child_item_code, c_gross)
                        c_act = "PLANNED_SUB_WO" if ch_short > 0 else "SUFFICIENT"
                        if ch_short > 0:
                            planned_orders.append(
                                {
                                    "level": occ_lvl,
                                    "itemCode": o.child_item_code,
                                    "itemName": c_item.name if c_item else o.child_item_name,
                                    "itemType": c_item.item_type if c_item else "SEMI",
                                    "qty": ch_short,
                                    "needDate": start_dt,
                                    "startDate": start_dt,
                                    "actionType": c_act,
                                    "soId": so_id,
                                    "soNo": so_no,
                                }
                            )
                        grand = _walk_occ(o.occurrence_key, ch_short, occ_lvl + 1) if ch_short > 0 else []
                        out_list.append(
                            {
                                "level": occ_lvl,
                                "itemCode": o.child_item_code,
                                "itemName": o.child_item_name,
                                "itemType": c_item.item_type if c_item else "SEMI",
                                "grossQty": c_gross,
                                "onHandUsable": ch_oh,
                                "openSupply": ch_sup,
                                "netShortage": ch_short,
                                "needDate": start_dt,
                                "actionType": c_act,
                                "soNo": so_no,
                                "children": grand,
                            }
                        )
                    elif c_bl and o.child_item_code not in next_visited:
                        out_list.append(
                            _explode_node(o.child_item_code, c_gross, start_dt, occ_lvl, so_id, so_no, next_visited)
                        )
                    else:
                        out_list.append(
                            _explode_node(o.child_item_code, c_gross, start_dt, occ_lvl, so_id, so_no, next_visited)
                        )
                return out_list

            children_nodes = _walk_occ("", net_short, level + 1)

        return {
            "level": level,
            "itemCode": item_code,
            "itemName": it.name if it else item_code,
            "itemType": it.item_type if it else "RAW",
            "grossQty": round(gross_qty, 4),
            "onHandUsable": on_hand_used,
            "openSupply": open_sup_used,
            "netShortage": net_short,
            "needDate": need_date_s[:10],
            "startDate": start_dt,
            "actionType": action_type,
            "soNo": so_no,
            "children": children_nodes,
        }

    pegging_tree: list[dict[str, Any]] = []
    for ln, so in open_so_lines:
        rem = max(0.0, float(ln.qty_ordered) - float(ln.qty_shipped))
        if rem <= 0:
            continue
        due_s = so.due_date or datetime.now(timezone.utc).date().isoformat()
        node = _explode_node(ln.item_code, rem, due_s, 0, so.id, so.so_no, set())
        pegging_tree.append(node)

    run_id = ""
    run_no = ""
    if save_run:
        run_id = str(uuid4())
        run_no = next_doc_no(db, ErpMrpRun, ErpMrpRun.run_no, "MRP")
        run_row = ErpMrpRun(
            id=run_id,
            run_no=run_no,
            run_date=datetime.now(timezone.utc).date().isoformat(),
            demand_count=len(pegging_tree),
            shortage_count=len(planned_orders),
            pegging_tree_json=pegging_tree,
            planned_orders_json=planned_orders,
            created_by=actor_name,
        )
        db.add(run_row)
        db.commit()

    return {
        "runId": run_id,
        "runNo": run_no,
        "demandCount": len(pegging_tree),
        "shortageCount": len(planned_orders),
        "peggingTree": pegging_tree,
        "plannedOrders": planned_orders,
    }


def list_mrp_runs(db: Session) -> dict[str, Any]:
    rows = db.query(ErpMrpRun).order_by(ErpMrpRun.created_at.desc()).limit(20).all()
    return {
        "runs": [
            {
                "id": r.id,
                "runNo": r.run_no,
                "runDate": r.run_date,
                "demandCount": int(r.demand_count or 0),
                "shortageCount": int(r.shortage_count or 0),
                "plannedOrders": list(r.planned_orders_json or []),
                "peggingTree": list(r.pegging_tree_json or []),
                "createdBy": r.created_by,
            }
            for r in rows
        ]
    }


def execute_mrp_planned_orders(db: Session, run_id: str, actor: User) -> dict[str, Any]:
    from app.services.erp_crud_service import next_doc_no

    run_row = db.query(ErpMrpRun).filter(ErpMrpRun.id == run_id).first()
    if not run_row:
        raise ValueError("MRP 실행 이력을 찾을 수 없습니다.")

    created_wos: list[dict[str, Any]] = []
    created_prs: list[dict[str, Any]] = []
    top_wo_by_so: dict[str, str] = {}

    # Pass 1: Top-level FG WOs, then Sub-WOs, then PRs
    orders = sorted(list(run_row.planned_orders_json or []), key=lambda x: int(x.get("level", 0)))
    for p in orders:
        act = str(p.get("actionType") or "")
        code = str(p.get("itemCode") or "").upper()
        qty = float(p.get("qty") or 0)
        so_id = str(p.get("soId") or "")
        if qty <= 0 or not code:
            continue
        if act in {"PLANNED_WO", "PLANNED_SUB_WO"}:
            parent_wo_id = top_wo_by_so.get(so_id, "") if act == "PLANNED_SUB_WO" else ""
            wo_res = create_work_order(
                db,
                {
                    "productItemCode": code,
                    "qtyPlanned": qty,
                    "startDate": p.get("startDate") or run_row.run_date,
                    "dueDate": p.get("needDate") or run_row.run_date,
                    "soId": so_id,
                    "parentWoId": parent_wo_id,
                    "note": f"[{run_row.run_no}] 다단계 MRP 페깅 자동 생성 ({p.get('soNo')})",
                },
                actor,
            )
            wo_obj = wo_res["wo"]
            if act == "PLANNED_WO" and so_id and so_id not in top_wo_by_so:
                top_wo_by_so[so_id] = wo_obj["id"]
            created_wos.append(wo_obj)
        elif act == "PLANNED_PR":
            it = db.query(ErpItem).filter(ErpItem.item_code == code).first()
            pr_no = next_doc_no(db, ErpPurchaseRequest, ErpPurchaseRequest.pr_no, "PR")
            pr = ErpPurchaseRequest(
                id=str(uuid4()),
                pr_no=pr_no,
                item_code=code,
                item_name=it.name if it else str(p.get("itemName") or code),
                qty=qty,
                required_date=str(p.get("needDate") or run_row.run_date)[:10],
                reason=f"[{run_row.run_no}] 다단계 MRP 페깅 부족 ({p.get('soNo')})",
                source_ref="MRP_PEGGING",
                so_id=so_id,
                wo_id=top_wo_by_so.get(so_id, ""),
                mrp_run_id=run_row.id,
                state="OPEN",
                created_by=actor.email,
            )
            db.add(pr)
            db.flush()
            created_prs.append({"prNo": pr_no, "itemCode": code, "qty": qty, "soNo": p.get("soNo", "")})

    db.commit()
    return {"runNo": run_row.run_no, "createdWoCount": len(created_wos), "createdPrCount": len(created_prs), "workOrders": created_wos, "prs": created_prs}


def _serialize_wo_step(st: ErpWoRoutingStep) -> dict[str, Any]:
    return {
        "id": st.id,
        "woId": st.wo_id,
        "woNo": st.wo_no,
        "stepNo": int(st.step_no),
        "opName": st.op_name,
        "workCenterCode": st.work_center_code,
        "status": st.status,
        "qtyGood": float(st.qty_good or 0),
        "qtyScrap": float(st.qty_scrap or 0),
        "runHours": round(float(st.run_hours or 0), 2),
        "startedAt": st.started_at,
        "completedAt": st.completed_at,
        "operatorName": st.operator_name,
        "barcodeToken": st.barcode_token,
    }


def list_wo_routing_steps(db: Session, wo_id: str) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter((ErpWorkOrder.id == wo_id) | (ErpWorkOrder.wo_no == wo_id)).first()
    if not wo:
        raise ValueError("작업지시(WO)를 찾을 수 없습니다.")
    steps = db.query(ErpWoRoutingStep).filter(ErpWoRoutingStep.wo_id == wo.id).order_by(ErpWoRoutingStep.step_no.asc()).all()
    if not steps:
        # Lazy backfill for legacy/seeded WOs
        routings = (
            db.query(ErpRoutingStep)
            .filter(ErpRoutingStep.product_item_code == wo.product_item_code)
            .order_by(ErpRoutingStep.step_no.asc())
            .all()
        )
        for rt in routings:
            st = ErpWoRoutingStep(
                id=str(uuid4()),
                wo_id=wo.id,
                wo_no=wo.wo_no,
                step_no=rt.step_no,
                op_name=rt.op_name,
                work_center_code=rt.work_center_code,
                status="DONE" if wo.state == "COMPLETED" else "READY",
                barcode_token=f"POP|WO:{wo.wo_no}|STEP:{rt.step_no}|WC:{rt.work_center_code}",
            )
            db.add(st)
            steps.append(st)
        db.commit()
    return {"woNo": wo.wo_no, "woId": wo.id, "productItemCode": wo.product_item_code, "steps": [_serialize_wo_step(s) for s in steps]}


def process_pop_terminal_action(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    action = str(payload.get("action") or "SCAN_WO").strip().upper()
    raw_scan = str(payload.get("barcode") or payload.get("woNo") or payload.get("woId") or "").strip()
    target_wo_key = raw_scan
    parsed_step_no = int(payload.get("stepNo") or 0)

    if raw_scan.startswith("POP|"):
        for part in raw_scan.split("|")[1:]:
            if ":" not in part:
                continue
            k, v = part.split(":", 1)
            if k.upper() == "WO":
                target_wo_key = v.strip()
            elif k.upper() == "STEP" and v.strip().isdigit() and parsed_step_no == 0:
                parsed_step_no = int(v.strip())

    wo = db.query(ErpWorkOrder).filter((ErpWorkOrder.id == target_wo_key) | (ErpWorkOrder.wo_no == target_wo_key.upper())).first()
    if not wo:
        raise ValueError(f"작업지시 바코드/번호('{raw_scan}')를 찾을 수 없습니다.")

    step_bundle = list_wo_routing_steps(db, wo.id)
    steps = db.query(ErpWoRoutingStep).filter(ErpWoRoutingStep.wo_id == wo.id).order_by(ErpWoRoutingStep.step_no.asc()).all()
    if action == "SCAN_WO":
        reps = db.query(ErpMesReport).filter(ErpMesReport.wo_id == wo.id).order_by(ErpMesReport.created_at.desc()).all()
        return {"action": "SCAN_WO", "wo": _serialize_wo(wo, reps), "steps": step_bundle["steps"]}

    if wo.state == "CANCELLED":
        raise ValueError("취소된 작업지시는 POP 작업을 진행할 수 없습니다.")

    target_step = next((s for s in steps if s.step_no == parsed_step_no), steps[0] if steps else None)
    if not target_step:
        raise ValueError("해당 작업지시에 등록된 라우팅 공정이 없습니다.")

    now_iso = datetime.now(timezone.utc).isoformat()
    if action == "START_STEP":
        target_step.status = "RUNNING"
        target_step.started_at = target_step.started_at or now_iso
        target_step.operator_name = str(payload.get("operatorName") or actor.name)
        if wo.state in {"PLANNED", "RELEASED"}:
            wo.state = "IN_PROGRESS"
        db.commit()
    elif action == "PAUSE_STEP":
        target_step.status = "PAUSED"
        db.commit()
    elif action in {"REPORT_QTY", "COMPLETE_STEP"}:
        q_good = float(payload.get("qtyGood") or 0.0)
        q_scrap = float(payload.get("qtyScrap") or 0.0)
        r_hrs = float(payload.get("runHours") or 0.0)
        if q_good > 0 or q_scrap > 0 or r_hrs > 0:
            record_mes_progress(
                db,
                wo_id=wo.id,
                payload={
                    "reportDate": payload.get("reportDate") or datetime.now(timezone.utc).date().isoformat(),
                    "stepNo": target_step.step_no,
                    "opName": target_step.op_name,
                    "workCenterCode": target_step.work_center_code,
                    "qtyGood": q_good,
                    "qtyScrap": q_scrap,
                    "runHours": r_hrs,
                    "defectReason": str(payload.get("defectReason") or ""),
                    "operatorName": str(payload.get("operatorName") or actor.name),
                },
                actor_name=actor.name,
            )
            target_step.qty_good = round(float(target_step.qty_good or 0) + q_good, 4)
            target_step.qty_scrap = round(float(target_step.qty_scrap or 0) + q_scrap, 4)
            target_step.run_hours = round(float(target_step.run_hours or 0) + r_hrs, 2)
        if action == "COMPLETE_STEP":
            target_step.status = "DONE"
            target_step.completed_at = now_iso
        db.commit()
    else:
        raise ValueError(f"지원하지 않는 POP 작업 유형입니다: {action}")

    db.refresh(wo)
    reps = db.query(ErpMesReport).filter(ErpMesReport.wo_id == wo.id).order_by(ErpMesReport.created_at.desc()).all()
    steps = db.query(ErpWoRoutingStep).filter(ErpWoRoutingStep.wo_id == wo.id).order_by(ErpWoRoutingStep.step_no.asc()).all()
    return {"action": action, "wo": _serialize_wo(wo, reps), "steps": [_serialize_wo_step(s) for s in steps]}
