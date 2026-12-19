"""Sprint 3-5 Service: BOM Inline Edit & CSV/XLSX, Production Gantt/CRP & Subcontracting, QC Specs/Pareto/Cpk, AS PM & Serial Timeline."""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models import (
    ErpAsAsset,
    ErpAsPmSchedule,
    ErpAsTicket,
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpItem,
    ErpMesReport,
    ErpNcrReport,
    ErpPartner,
    ErpQcInspection,
    ErpQcSpec,
    ErpRoutingStep,
    ErpSalesOrder,
    ErpStockLot,
    ErpSubcontractOrder,
    ErpWorkCenter,
    ErpWorkOrder,
    TxLedger,
)
from app.services.bom_service import (
    compute_baseline_hash,
    compute_baseline_rollup,
    serialize_baseline,
    serialize_occurrence,
)
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn


# ==================== 1. BOM Inline Edit & CSV/XLSX Import/Export ====================


def _refresh_baseline_hash(db: Session, baseline: ErpBomBaseline) -> None:
    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    occs = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.baseline_id == baseline.id).all()
    ser = [serialize_occurrence(o, item_map) for o in occs]
    baseline.source_hash = compute_baseline_hash(ser)
    baseline.version = int(baseline.version or 1) + 1


def _assert_bom_editable(db: Session, baseline_id: str, expected_version: int | None = None) -> ErpBomBaseline:
    baseline = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == baseline_id).first()
    if not baseline:
        raise ValueError("BOM 베이스라인을 찾을 수 없습니다.")
    if baseline.state in {"RELEASED", "SUPERSEDED"}:
        raise ValueError(f"{baseline.state} 상태의 BOM 베이스라인은 직접 수정할 수 없습니다. 'DRAFT 복제'를 먼저 실행하세요.")
    if expected_version is not None and int(baseline.version or 1) != int(expected_version):
        raise ValueError("버전 충돌: 다른 사용자가 BOM을 수정했습니다. 새로고침 후 다시 시도하세요.")
    return baseline


def clone_baseline_to_draft(db: Session, baseline_id: str, new_label: str = "") -> dict[str, Any]:
    src = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == baseline_id).first()
    if not src:
        raise ValueError("복제할 원본 BOM 베이스라인을 찾을 수 없습니다.")

    base_label = new_label.strip() or f"{src.baseline_label}-DRAFT"
    existing_cnt = (
        db.query(ErpBomBaseline)
        .filter(
            ErpBomBaseline.product_item_code == src.product_item_code,
            ErpBomBaseline.baseline_label.like(f"{base_label}%"),
        )
        .count()
    )
    final_label = base_label if existing_cnt == 0 else f"{base_label}-{existing_cnt + 1}"

    draft = ErpBomBaseline(
        id=str(uuid4()),
        product_item_code=src.product_item_code,
        product_name=src.product_name,
        view_kind=src.view_kind,
        variant_key=src.variant_key,
        baseline_label=final_label,
        source_baseline_id=src.id,
        source_hash=src.source_hash,
        state="DRAFT",
        effectivity_type=src.effectivity_type,
        effective_from=src.effective_from or datetime.now(timezone.utc).date().isoformat(),
        serial_from_no=src.serial_from_no,
        serial_to_no=src.serial_to_no,
        effectivity_lots_json=list(src.effectivity_lots_json or []),
        techmentor_baseline_id="",
        version=1,
    )
    db.add(draft)
    db.flush()

    src_occs = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.baseline_id == src.id).all()
    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    for o in src_occs:
        db.add(
            ErpBomOccurrence(
                id=str(uuid4()),
                baseline_id=draft.id,
                occurrence_key=o.occurrence_key,
                parent_key=o.parent_key,
                child_item_code=o.child_item_code,
                child_item_name=o.child_item_name,
                position_no=o.position_no,
                quantity=o.quantity,
                unit=o.unit,
                share_numerator=o.share_numerator,
                share_denominator=o.share_denominator,
                is_view_only=o.is_view_only,
                view_only_reason=o.view_only_reason,
                source_occurrence_key=o.occurrence_key,
                unit_cost_snapshot=o.unit_cost_snapshot,
            )
        )
    db.flush()
    occs_new = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.baseline_id == draft.id).all()
    draft.source_hash = compute_baseline_hash([serialize_occurrence(x, item_map) for x in occs_new])
    draft.version = 1
    db.commit()
    return compute_baseline_rollup(db, draft.id)


def add_bom_occurrence(db: Session, baseline_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    exp_v = payload.get("expectedVersion")
    baseline = _assert_bom_editable(db, baseline_id, expected_version=int(exp_v) if exp_v is not None else None)
    item_code = str(payload.get("childItemCode") or "").strip().upper()
    qty = float(payload.get("quantity") or 0)
    if not item_code or qty <= 0:
        raise ValueError("하위 품목코드와 0보다 큰 소요수량을 입력하세요.")
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목마스터에 '{item_code}'가 존재하지 않습니다.")

    parent_key = str(payload.get("parentKey") or "").strip() or None
    pos = int(payload.get("positionNo") or 10)
    share_num = max(1, int(payload.get("shareNumerator") or 1))
    share_den = max(1, int(payload.get("shareDenominator") or 1))
    okey = str(payload.get("occurrenceKey") or f"OCC-{str(uuid4())[:6].upper()}").strip()

    db.add(
        ErpBomOccurrence(
            id=str(uuid4()),
            baseline_id=baseline.id,
            occurrence_key=okey,
            parent_key=parent_key,
            child_item_code=item.item_code,
            child_item_name=item.name,
            position_no=pos,
            quantity=qty,
            unit=str(payload.get("unit") or item.uom or "EA").upper(),
            share_numerator=share_num,
            share_denominator=share_den,
            is_view_only=bool(payload.get("isViewOnly", baseline.view_kind != "EBOM")),
            view_only_reason=str(payload.get("viewOnlyReason") or ("인라인 추가" if baseline.view_kind != "EBOM" else "")),
            source_occurrence_key="",
            unit_cost_snapshot=float(item.standard_cost or 0.0),
        )
    )
    db.flush()
    _refresh_baseline_hash(db, baseline)
    db.commit()
    return compute_baseline_rollup(db, baseline.id)


def update_bom_occurrence(db: Session, baseline_id: str, occ_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    exp_v = payload.get("expectedVersion")
    baseline = _assert_bom_editable(db, baseline_id, expected_version=int(exp_v) if exp_v is not None else None)
    occ = (
        db.query(ErpBomOccurrence)
        .filter(ErpBomOccurrence.id == occ_id, ErpBomOccurrence.baseline_id == baseline.id)
        .first()
    )
    if not occ:
        raise ValueError("수정할 BOM 구성 행을 찾을 수 없습니다.")

    if payload.get("quantity") is not None:
        q = float(payload["quantity"])
        if q <= 0:
            raise ValueError("소요수량은 0보다 커야 합니다.")
        occ.quantity = q
    if payload.get("positionNo") is not None:
        occ.position_no = int(payload["positionNo"])
    if payload.get("unit") is not None:
        occ.unit = str(payload["unit"]).strip().upper() or occ.unit
    if payload.get("shareNumerator") is not None:
        occ.share_numerator = max(1, int(payload["shareNumerator"]))
    if payload.get("shareDenominator") is not None:
        occ.share_denominator = max(1, int(payload["shareDenominator"]))

    db.flush()
    _refresh_baseline_hash(db, baseline)
    db.commit()
    return compute_baseline_rollup(db, baseline.id)


def delete_bom_occurrence(db: Session, baseline_id: str, occ_id: str, expected_version: int | None = None) -> dict[str, Any]:
    baseline = _assert_bom_editable(db, baseline_id, expected_version=expected_version)
    occ = (
        db.query(ErpBomOccurrence)
        .filter(ErpBomOccurrence.id == occ_id, ErpBomOccurrence.baseline_id == baseline.id)
        .first()
    )
    if not occ:
        raise ValueError("삭제할 BOM 구성 행을 찾을 수 없습니다.")

    # Recursively delete all descendant occurrences + the node itself (BFS)
    all_occs = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.baseline_id == baseline.id).all()
    children_by_parent: dict[str, list[ErpBomOccurrence]] = defaultdict(list)
    for row in all_occs:
        if row.parent_key:
            children_by_parent[row.parent_key].append(row)
    to_delete_ids: list[str] = [occ.id]
    queue: list[str] = [occ.occurrence_key]
    seen_keys: set[str] = {occ.occurrence_key}
    while queue:
        pk = queue.pop(0)
        for ch in children_by_parent.get(pk, []):
            to_delete_ids.append(ch.id)
            if ch.occurrence_key not in seen_keys:
                seen_keys.add(ch.occurrence_key)
                queue.append(ch.occurrence_key)
    db.query(ErpBomOccurrence).filter(ErpBomOccurrence.id.in_(to_delete_ids)).delete(synchronize_session=False)
    db.flush()
    _refresh_baseline_hash(db, baseline)
    db.commit()
    return compute_baseline_rollup(db, baseline.id)


def export_bom_csv(db: Session, baseline_id: str) -> tuple[str, str]:
    rollup = compute_baseline_rollup(db, baseline_id)
    bl = rollup["baseline"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "occurrenceKey",
            "parentKey",
            "positionNo",
            "childItemCode",
            "childItemName",
            "quantity",
            "unit",
            "shareNumerator",
            "shareDenominator",
            "unitCost",
            "rollupCost",
        ]
    )
    for r in rollup["tree"]:
        writer.writerow(
            [
                r["occurrenceKey"],
                r["parentKey"],
                r["positionNo"],
                r["childItemCode"],
                r["childItemName"],
                r["quantity"],
                r["unit"],
                r["shareNumerator"],
                r["shareDenominator"],
                r["unitCost"],
                r["rollupCost"],
            ]
        )
    filename = f"BOM_{bl['productItemCode']}_{bl['baselineLabel']}.csv"
    return filename, "\ufeff" + buf.getvalue()


def _parse_bom_upload_rows(filename: str, content: bytes) -> list[dict[str, Any]]:
    lower = (filename or "").lower()
    raw_rows: list[dict[str, Any]] = []
    if lower.endswith(".xlsx") or lower.endswith(".xlsm"):
        wb = load_workbook(io.BytesIO(content), data_only=True)
        ws = wb.active
        iter_rows = list(ws.iter_rows(values_only=True))
        if not iter_rows:
            return []
        headers = [str(h or "").strip() for h in iter_rows[0]]
        for vals in iter_rows[1:]:
            if not any(v is not None and str(v).strip() != "" for v in vals):
                continue
            raw_rows.append({headers[i]: vals[i] if i < len(vals) else "" for i in range(len(headers))})
    else:
        text = ""
        for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
            try:
                text = content.decode(enc)
                break
            except Exception:
                continue
        if not text:
            raise ValueError("CSV 인코딩을 해독할 수 없습니다. UTF-8 또는 CP949 파일을 사용하세요.")
        reader = csv.DictReader(io.StringIO(text))
        for r in reader:
            raw_rows.append(dict(r))
    return raw_rows


def import_bom_from_bytes(db: Session, baseline_id: str, filename: str, content: bytes) -> dict[str, Any]:
    baseline = _assert_bom_editable(db, baseline_id)
    parsed = _parse_bom_upload_rows(filename, content)
    if not parsed:
        raise ValueError("업로드된 BOM 파일에서 유효한 데이터 행을 찾지 못했습니다.")

    item_map = {it.item_code: it for it in db.query(ErpItem).all()}
    imported = 0
    skipped: list[str] = []

    for idx, row in enumerate(parsed, start=2):
        code = str(
            row.get("childItemCode")
            or row.get("품목코드")
            or row.get("itemCode")
            or row.get("자품목코드")
            or ""
        ).strip().upper()
        qty_raw = row.get("quantity") if row.get("quantity") not in (None, "") else row.get("수량", row.get("소요수량"))
        try:
            qty = float(qty_raw or 0)
        except Exception:
            qty = 0.0
        if not code or qty <= 0:
            skipped.append(f"{idx}행: 품목코드 또는 수량 누락")
            continue
        item = item_map.get(code)
        if not item:
            skipped.append(f"{idx}행: 미등록 품목코드({code})")
            continue

        pos_raw = row.get("positionNo") or row.get("순번") or ((imported + 1) * 10)
        try:
            pos = int(float(pos_raw))
        except Exception:
            pos = (imported + 1) * 10
        parent_key = str(row.get("parentKey") or row.get("상위키") or "").strip() or None
        unit = str(row.get("unit") or row.get("단위") or item.uom or "EA").strip().upper()
        okey = str(row.get("occurrenceKey") or f"IMP-{str(uuid4())[:6].upper()}").strip()

        db.add(
            ErpBomOccurrence(
                id=str(uuid4()),
                baseline_id=baseline.id,
                occurrence_key=okey,
                parent_key=parent_key,
                child_item_code=item.item_code,
                child_item_name=item.name,
                position_no=pos,
                quantity=qty,
                unit=unit,
                share_numerator=1,
                share_denominator=1,
                is_view_only=baseline.view_kind != "EBOM",
                view_only_reason="CSV/엑셀 일괄 업로드" if baseline.view_kind != "EBOM" else "",
                source_occurrence_key="",
                unit_cost_snapshot=float(item.standard_cost or 0.0),
            )
        )
        imported += 1

    if imported == 0:
        raise ValueError(f"가져온 BOM 행이 없습니다 ({'; '.join(skipped[:3])}).")

    db.flush()
    _refresh_baseline_hash(db, baseline)
    db.commit()
    return {"importedCount": imported, "skipped": skipped[:10], "rollup": compute_baseline_rollup(db, baseline.id)}


# ==================== 2. Production Gantt & Workcenter Load (CRP) ====================


def _parse_iso_date(val: str, fallback: date) -> date:
    try:
        return date.fromisoformat(str(val or "")[:10])
    except Exception:
        return fallback


def get_production_schedule_crp(db: Session) -> dict[str, Any]:
    today = date.today()
    wcs = db.query(ErpWorkCenter).filter(ErpWorkCenter.is_active.is_(True)).order_by(ErpWorkCenter.code.asc()).all()
    routes = db.query(ErpRoutingStep).order_by(ErpRoutingStep.product_item_code.asc(), ErpRoutingStep.step_no.asc()).all()
    wos = (
        db.query(ErpWorkOrder)
        .filter(ErpWorkOrder.state != "CANCELLED")
        .order_by(ErpWorkOrder.start_date.asc(), ErpWorkOrder.due_date.asc())
        .all()
    )

    routes_by_prod: dict[str, list[ErpRoutingStep]] = defaultdict(list)
    for rt in routes:
        routes_by_prod[rt.product_item_code].append(rt)

    wc_hours: dict[str, float] = defaultdict(float)
    wc_wos: dict[str, int] = defaultdict(int)
    raw_bars: list[dict[str, Any]] = []
    min_dt: date | None = None
    max_dt: date | None = None

    for wo in wos:
        qty_rem = max(0.0, float(wo.qty_planned or 0) - float(wo.qty_good or 0))
        # 진행 중 작업지시는 남은 수량만 부하로 잡는다 (양품을 다 채운 미완료 WO에 계획 수량 전체를 다시 싣지 않음)
        eff_qty = qty_rem if wo.state != "COMPLETED" else float(wo.qty_planned or 1)
        if eff_qty <= 0:
            continue
        prod_routes = routes_by_prod.get(wo.product_item_code, [])
        est_hours = 0.0
        primary_wc = wcs[0].code if wcs else "WC-ASSY"
        max_wc_hrs = -1.0
        for rt in prod_routes:
            hrs = round((float(rt.setup_mins or 0) + float(rt.run_mins_per_unit or 0) * eff_qty) / 60.0, 2)
            est_hours += hrs
            if wo.state != "COMPLETED":
                wc_hours[rt.work_center_code] += hrs
                wc_wos[rt.work_center_code] += 1
            if hrs > max_wc_hrs:
                max_wc_hrs = hrs
                primary_wc = rt.work_center_code
        if est_hours == 0.0:
            est_hours = round(max(1.0, eff_qty * 0.5), 2)
            if wo.state != "COMPLETED":
                wc_hours[primary_wc] += est_hours
                wc_wos[primary_wc] += 1

        sd = _parse_iso_date(wo.start_date, today)
        ed = _parse_iso_date(wo.due_date, sd + timedelta(days=5))
        if ed < sd:
            ed = sd + timedelta(days=2)
        min_dt = sd if min_dt is None or sd < min_dt else min_dt
        max_dt = ed if max_dt is None or ed > max_dt else max_dt

        planned = max(1.0, float(wo.qty_planned or 1.0))
        prog = min(100, round(float(wo.qty_good or 0) / planned * 100))
        raw_bars.append(
            {
                "woId": wo.id,
                "woNo": wo.wo_no,
                "productItemCode": wo.product_item_code,
                "productName": wo.product_name,
                "soNo": wo.so_no,
                "workCenterCode": primary_wc,
                "startDate": sd.isoformat(),
                "dueDate": ed.isoformat(),
                "_sd": sd,
                "_ed": ed,
                "qtyPlanned": float(wo.qty_planned or 0),
                "qtyGood": float(wo.qty_good or 0),
                "progressPct": prog,
                "estHours": round(est_hours, 2),
                "state": wo.state,
            }
        )

    if min_dt is None or max_dt is None:
        min_dt, max_dt = today, today + timedelta(days=14)
    span_days = max(1, (max_dt - min_dt).days + 1)

    gantt_bars: list[dict[str, Any]] = []
    for b in raw_bars:
        off_days = (b.pop("_sd") - min_dt).days
        dur_days = max(1, (b.pop("_ed") - (min_dt + timedelta(days=off_days))).days + 1)
        b["offsetPct"] = round(off_days / span_days * 100, 1)
        b["widthPct"] = max(6.0, round(dur_days / span_days * 100, 1))
        gantt_bars.append(b)

    horizon_days = 10
    wc_rows: list[dict[str, Any]] = []
    for wc in wcs:
        cap = round(float(wc.daily_capacity_hrs or 8.0) * horizon_days, 1)
        sched = round(wc_hours.get(wc.code, 0.0), 1)
        load_pct = round((sched / cap * 100.0) if cap > 0 else 0.0, 1)
        status = "OVERLOAD" if load_pct > 100.0 else "HIGH" if load_pct >= 80.0 else "NORMAL"
        wc_rows.append(
            {
                "code": wc.code,
                "name": wc.name,
                "dept": wc.dept,
                "dailyCapacityHrs": float(wc.daily_capacity_hrs or 8.0),
                "horizonCapacityHrs": cap,
                "scheduledHours": sched,
                "loadPct": load_pct,
                "activeWoCount": wc_wos.get(wc.code, 0),
                "status": status,
            }
        )

    overload_cnt = sum(1 for w in wc_rows if w["status"] == "OVERLOAD")
    avg_load = round(sum(w["loadPct"] for w in wc_rows) / len(wc_rows), 1) if wc_rows else 0.0
    return {
        "kpis": {
            "activeWoCount": sum(1 for b in gantt_bars if b["state"] != "COMPLETED"),
            "avgCrpLoadPct": avg_load,
            "overloadWorkCenters": overload_cnt,
            "windowDays": span_days,
        },
        "windowStart": min_dt.isoformat(),
        "windowEnd": max_dt.isoformat(),
        "workCenters": wc_rows,
        "ganttBars": gantt_bars,
    }


# ==================== 3. Subcontracting (외주임가공) ====================


def _serialize_subcontract(s: ErpSubcontractOrder) -> dict[str, Any]:
    return {
        "id": s.id,
        "subNo": s.sub_no,
        "partnerCode": s.partner_code,
        "partnerName": s.partner_name,
        "productItemCode": s.product_item_code,
        "productName": s.product_name,
        "qtyOrdered": float(s.qty_ordered),
        "qtyReceived": float(s.qty_received),
        "unitFeeKrw": round(float(s.unit_fee_krw)),
        "totalFeeKrw": round(float(s.total_fee_krw)),
        "materials": list(s.materials_json or []),
        "orderDate": s.order_date,
        "dueDate": s.due_date,
        "state": s.state,
        "linkedTxId": s.linked_tx_id,
        "note": s.note,
    }


def list_subcontract_orders(db: Session) -> dict[str, Any]:
    rows = db.query(ErpSubcontractOrder).order_by(ErpSubcontractOrder.created_at.desc()).all()
    return {"subcontracts": [_serialize_subcontract(r) for r in rows]}


def create_subcontract_order(db: Session, payload: dict[str, Any], actor_email: str) -> dict[str, Any]:
    p_code = str(payload.get("partnerCode") or "").strip().upper()
    item_code = str(payload.get("productItemCode") or "").strip().upper()
    qty = float(payload.get("qtyOrdered") or 0)
    unit_fee = float(payload.get("unitFeeKrw") or 0)
    if not p_code or not item_code or qty <= 0 or unit_fee <= 0:
        raise ValueError("외주처 코드, 가공 품목코드, 수량(>0), 임가공 단가(>0)를 입력하세요.")

    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first()
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not partner or not item:
        raise ValueError("유효한 외주처 또는 품목코드를 선택하세요.")

    mats = payload.get("materials")
    if not mats:
        # 작업지시와 같은 규칙(MBOM 우선, 낡은 MBOM 제외, 유효일 적용)으로 자재 목록을 고른다. 서비스 BOM은 쓰지 않는다
        from app.services.production_service import _select_prod_baseline

        bl = _select_prod_baseline(db, item_code)
        if bl:
            rollup = compute_baseline_rollup(db, bl.id)
            mats = [
                {"itemCode": r["itemCode"], "qtyPerUnit": float(r["totalQuantity"] or 1.0), "issuedQty": 0.0}
                for r in rollup["rollup"]
                if not r.get("isViewOnly")
            ]
        if not mats:
            mats = [{"itemCode": "RAW-MCU-03", "qtyPerUnit": 1.0, "issuedQty": 0.0}]

    from app.services.erp_crud_service import next_doc_no

    sub_no = next_doc_no(db, ErpSubcontractOrder, ErpSubcontractOrder.sub_no, "SUB")
    today_s = datetime.now(timezone.utc).date().isoformat()

    row = ErpSubcontractOrder(
        id=str(uuid4()),
        sub_no=sub_no,
        partner_code=p_code,
        partner_name=partner.name,
        product_item_code=item_code,
        product_name=item.name,
        qty_ordered=qty,
        qty_received=0.0,
        unit_fee_krw=unit_fee,
        total_fee_krw=round(qty * unit_fee),
        materials_json=mats,
        order_date=str(payload.get("orderDate") or today_s)[:10],
        due_date=str(payload.get("dueDate") or today_s)[:10],
        state="OPEN",
        note=str(payload.get("note") or ""),
        created_by=actor_email,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"subcontract": _serialize_subcontract(row)}


def issue_subcontract_materials(db: Session, sub_id: str, issue_date: str, actor_email: str, auto_commit: bool = True) -> dict[str, Any]:
    sub = db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.id == sub_id).first()
    if not sub:
        raise ValueError("외주 임가공 오더를 찾을 수 없습니다.")
    if sub.state != "OPEN":
        raise ValueError(f"현재 상태({sub.state})에서는 사급 자재 출고를 진행할 수 없습니다.")

    eff_date = str(issue_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, eff_date)

    updated_mats = []
    for m in list(sub.materials_json or []):
        m_code = str(m.get("itemCode") or "").strip().upper()
        req_qty = round(float(m.get("qtyPerUnit") or 1.0) * float(sub.qty_ordered or 1.0), 4)
        if m_code and req_qty > 0:
            # 여러 Lot에 나뉜 재고를 원자재 창고 우선, 입고 순(FIFO)으로 불출한다. 격리창고 재고는 쓰지 않는다
            lots = (
                db.query(ErpStockLot)
                .filter(ErpStockLot.item_code == m_code, ErpStockLot.warehouse_code != "WH-QUAR", ErpStockLot.qty_on_hand > 0)
                .order_by((ErpStockLot.warehouse_code == "WH-RAW").desc(), ErpStockLot.received_date.asc())
                .all()
            )
            rem = req_qty
            for lot in lots:
                if rem <= 1e-6:
                    break
                lot_avail = max(0.0, float(lot.qty_on_hand) - float(lot.qty_reserved or 0) - float(lot.qty_quarantine or 0))
                take = min(rem, lot_avail)
                if take <= 0:
                    continue
                record_inventory_txn(
                    db,
                    {
                        "txnType": "ISSUE",
                        "txnDate": eff_date,
                        "itemCode": m_code,
                        "warehouseCode": lot.warehouse_code,
                        "lotNo": lot.lot_no,
                        "locationBin": lot.location_bin,
                        "qty": take,
                        "refDocType": "SUB",
                        "refDocId": sub.sub_no,
                        "note": f"외주 사급자재 불출 ({sub.partner_name})",
                    },
                    actor_email,
                    auto_commit=False,
                )
                rem = round(rem - take, 4)
            if rem > 1e-6:
                raise ValueError(f"외주 사급자재 재고 부족: {m_code} {rem:g}개가 모자랍니다.")
            updated_mats.append({**m, "issuedQty": req_qty})
        else:
            updated_mats.append(m)

    sub.materials_json = updated_mats
    sub.state = "ISSUED"
    if auto_commit:
        db.commit()
        db.refresh(sub)
    else:
        db.flush()
    return {"subcontract": _serialize_subcontract(sub)}


def complete_subcontract_order(db: Session, sub_id: str, payload: dict[str, Any], actor_email: str) -> dict[str, Any]:
    sub = db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.id == sub_id).first()
    if not sub:
        raise ValueError("외주 임가공 오더를 찾을 수 없습니다.")
    if sub.state == "COMPLETED":
        raise ValueError("이미 완료 입고 및 외주가공비 전표 반영이 끝난 오더입니다.")

    recv_date = str(payload.get("receivedDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, recv_date)

    qty_recv = float(payload.get("qtyReceived") or sub.qty_ordered or 1.0)
    if qty_recv <= 0:
        raise ValueError("입고 수량은 0보다 커야 합니다.")

    if sub.state == "OPEN":
        # 사급 자재 출고 없이 완료하면 원자재 재고가 그대로 남는다. 완료 시점에 백플러시로 출고한다.
        # 출고와 완료 입고를 한 번에 저장해, 입고가 실패하면 출고도 함께 취소되게 한다
        issue_subcontract_materials(db, sub.id, recv_date, actor_email, auto_commit=False)
    if sub.state != "ISSUED":
        raise ValueError(f"사급 자재 출고가 끝나지 않은 외주 오더({sub.state})는 완료 입고할 수 없습니다.")

    item = db.query(ErpItem).filter(ErpItem.item_code == sub.product_item_code).first()
    wh_target = "WH-SEMI" if (item and item.item_type == "SEMI") else "WH-FG"
    # 입고 단가 = 실제로 불출한 사급자재 원가 / 입고 수량 + 개당 가공비 (표준원가에는 자재가 이미 들어 있어 중복된다)
    from app.models import ErpInvTxn

    issued_cost = sum(
        abs(float(t.total_cost or 0))
        for t in db.query(ErpInvTxn).filter(ErpInvTxn.txn_type == "ISSUE", ErpInvTxn.ref_doc_type == "SUB", ErpInvTxn.ref_doc_id == sub.sub_no).all()
    )
    mat_unit = issued_cost / qty_recv if issued_cost > 0 else float(item.standard_cost if item else 0.0)
    unit_cost = round(mat_unit + float(sub.unit_fee_krw or 0.0), 2)
    record_inventory_txn(
        db,
        {
            "txnType": "RECEIPT",
            "txnDate": recv_date,
            "itemCode": sub.product_item_code,
            "warehouseCode": wh_target,
            "lotNo": f"LOT-{sub.sub_no}",
            "qty": qty_recv,
            "unitCost": unit_cost,
            "refDocType": "SUB",
            "refDocId": sub.sub_no,
            "note": f"외주 임가공 완료 입고 ({sub.partner_name})",
        },
        actor_email,
        auto_commit=False,
    )

    tx_id = f"TXSUB-{sub.sub_no}"
    total_fee = round(qty_recv * float(sub.unit_fee_krw or 0.0))
    if not db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
        db.add(
            TxLedger(
                tx_id=tx_id,
                tx_date=recv_date,
                evidence_type="세금계산서(수취)",
                tx_type="매입",
                vendor=sub.partner_name,
                description=f"[외주임가공] {sub.sub_no} {sub.product_name} {qty_recv:g}EA",
                supply_amt=total_fee,
                vat_amt=round(total_fee * 0.1),
                account_code="외주가공비",
                vat_deductible="Y",
                ai_confidence=1.0,
                confirmed="Y",
                source_doc_type="SUBCONTRACT",
                source_doc_id=str(sub.id),
            )
        )

    sub.qty_received = qty_recv
    sub.total_fee_krw = total_fee
    sub.linked_tx_id = tx_id
    sub.state = "COMPLETED"
    db.commit()
    db.refresh(sub)
    return {"subcontract": _serialize_subcontract(sub)}


# ==================== 4. Quality Inspection Specs (LSL/USL), Pareto & Cpk ====================


def _calc_spec_cpk(s: ErpQcSpec) -> dict[str, Any]:
    vals = [float(v) for v in (s.measurements_json or [])]
    n = len(vals)
    lsl = float(s.lsl)
    usl = float(s.usl)
    if n >= 2:
        mean = sum(vals) / n
        var = sum((x - mean) ** 2 for x in vals) / (n - 1)
        std = math.sqrt(var)
        if std > 1e-9:
            cp = round((usl - lsl) / (6.0 * std), 3)
            cpk = round(min((usl - mean) / (3.0 * std), (mean - lsl) / (3.0 * std)), 3)
        else:
            cp = 2.5 if lsl <= mean <= usl else 0.0
            cpk = 2.5 if lsl <= mean <= usl else 0.0
    elif n == 1:
        # 측정값 1개로는 산포를 알 수 없어 공정능력을 판정하지 않는다
        mean, std, cp, cpk = vals[0], 0.0, 0.0, 0.0
    else:
        mean, std, cp, cpk = float(s.nominal_value), 0.0, 0.0, 0.0

    oos = sum(1 for x in vals if x < lsl or x > usl)
    grade = "표본부족" if n < 2 else "우수" if cpk >= 1.33 else "적정" if cpk >= 1.0 else "개선필요"
    return {
        "id": s.id,
        "specCode": s.spec_code,
        "itemCode": s.item_code,
        "itemName": s.item_name,
        "checkItem": s.check_item,
        "nominalValue": float(s.nominal_value),
        "lsl": lsl,
        "usl": usl,
        "unit": s.unit,
        "sampleSize": int(s.sample_size),
        "method": s.method,
        "measurementCount": n,
        "mean": round(mean, 4),
        "stdDev": round(std, 4),
        "cp": cp,
        "cpk": cpk,
        "outOfSpecCount": oos,
        "grade": grade,
        "recentValues": vals[-12:],
    }


def get_quality_analytics(db: Session) -> dict[str, Any]:
    specs = db.query(ErpQcSpec).order_by(ErpQcSpec.spec_code.asc()).all()
    spec_rows = [_calc_spec_cpk(s) for s in specs]

    # Defect Pareto combining NCR + failed QC inspections
    bucket_qty: dict[str, float] = defaultdict(float)
    bucket_cnt: dict[str, int] = defaultdict(int)
    for ncr in db.query(ErpNcrReport).all():
        key = f"[{ncr.source_type}] {ncr.item_code} · {(ncr.defect_desc or '불량')[:22]}"
        bucket_qty[key] += max(1.0, float(ncr.defect_qty or 1.0))
        bucket_cnt[key] += 1
    for insp in db.query(ErpQcInspection).filter(ErpQcInspection.result != "PASS").all():
        key = f"[{insp.insp_type}] {insp.item_code} · {(insp.notes or '검사불합격')[:22]}"
        bucket_qty[key] += max(1.0, float(insp.defect_qty or 1.0))
        bucket_cnt[key] += 1

    sorted_items = sorted(bucket_qty.items(), key=lambda kv: kv[1], reverse=True)[:10]
    total_defects = sum(q for _, q in sorted_items) or 1.0
    cum_pct = 0.0
    pareto: list[dict[str, Any]] = []
    for k, q in sorted_items:
        pct = round(q / total_defects * 100.0, 1)
        cum_pct = min(100.0, round(cum_pct + pct, 1))
        pareto.append({"category": k, "defectQty": round(q, 2), "count": bucket_cnt[k], "pct": pct, "cumulativePct": cum_pct})
    if pareto:
        pareto[-1]["cumulativePct"] = 100.0

    tested_specs = [s for s in spec_rows if s["measurementCount"] > 0]
    avg_cpk = round(sum(s["cpk"] for s in tested_specs) / len(tested_specs), 2) if tested_specs else 0.0
    low_cpk_cnt = sum(1 for s in tested_specs if s["cpk"] < 1.0)
    return {
        "kpis": {
            "specCount": len(spec_rows),
            "avgCpk": avg_cpk,
            "lowCpkCount": low_cpk_cnt,
            "totalDefectEvents": sum(bucket_cnt.values()),
        },
        "specs": spec_rows,
        "pareto": pareto,
    }


def create_qc_spec(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    code = str(payload.get("specCode") or "").strip().upper()
    item_code = str(payload.get("itemCode") or "").strip().upper()
    check_item = str(payload.get("checkItem") or "").strip()
    lsl = float(payload.get("lsl") if payload.get("lsl") is not None else 0.0)
    usl = float(payload.get("usl") if payload.get("usl") is not None else 1.0)
    if not code or not item_code or not check_item or usl <= lsl:
        raise ValueError("규격코드, 품목코드, 검사항목 및 USL > LSL 범위를 정확히 입력하세요.")
    if db.query(ErpQcSpec).filter(ErpQcSpec.spec_code == code).first():
        raise ValueError(f"검사기준 코드 '{code}'가 이미 존재합니다.")
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}'를 찾을 수 없습니다.")

    nominal = float(payload.get("nominalValue") if payload.get("nominalValue") is not None else round((lsl + usl) / 2.0, 4))
    spec = ErpQcSpec(
        id=str(uuid4()),
        spec_code=code,
        item_code=item_code,
        item_name=item.name,
        check_item=check_item,
        nominal_value=nominal,
        lsl=lsl,
        usl=usl,
        unit=str(payload.get("unit") or "mm").strip(),
        sample_size=max(1, int(payload.get("sampleSize") or 5)),
        method=str(payload.get("method") or "정밀 계측 측정").strip(),
        measurements_json=[float(v) for v in (payload.get("measurements") or [])],
    )
    db.add(spec)
    db.commit()
    db.refresh(spec)
    return {"spec": _calc_spec_cpk(spec)}


def add_qc_spec_measurements(db: Session, spec_id: str, values: list[float]) -> dict[str, Any]:
    spec = db.query(ErpQcSpec).filter(ErpQcSpec.id == spec_id).first()
    if not spec:
        raise ValueError("검사기준서를 찾을 수 없습니다.")
    clean = [float(v) for v in values]
    if not clean:
        raise ValueError("1개 이상의 실측값을 입력하세요.")
    spec.measurements_json = list(spec.measurements_json or []) + clean
    db.commit()
    db.refresh(spec)
    return {"spec": _calc_spec_cpk(spec)}


def delete_qc_spec(db: Session, spec_id: str) -> dict[str, Any]:
    spec = db.query(ErpQcSpec).filter(ErpQcSpec.id == spec_id).first()
    if not spec:
        raise ValueError("삭제할 검사기준서를 찾을 수 없습니다.")
    db.delete(spec)
    db.commit()
    return {"ok": True, "deletedId": spec_id}


# ==================== 5. AS Preventive Maintenance (PM) & Serial Full Lifecycle ====================


def _pm_status(next_due: str) -> str:
    today = date.today()
    due = _parse_iso_date(next_due, today)
    diff = (due - today).days
    if diff < 0:
        return "OVERDUE"
    if diff <= 14:
        return "DUE_SOON"
    return "SCHEDULED"


def _serialize_pm(p: ErpAsPmSchedule) -> dict[str, Any]:
    return {
        "id": p.id,
        "pmNo": p.pm_no,
        "serialNo": p.serial_no,
        "productItemCode": p.product_item_code,
        "productName": p.product_name,
        "partnerCode": p.partner_code,
        "partnerName": p.partner_name,
        "title": p.title,
        "cycleDays": int(p.cycle_days),
        "lastDoneDate": p.last_done_date,
        "nextDueDate": p.next_due_date,
        "technician": p.technician,
        "checklistNote": p.checklist_note,
        "completedCount": int(p.completed_count or 0),
        "status": _pm_status(p.next_due_date),
    }


def list_as_pm_schedules(db: Session) -> dict[str, Any]:
    rows = (
        db.query(ErpAsPmSchedule)
        .filter(ErpAsPmSchedule.is_active.is_(True))
        .order_by(ErpAsPmSchedule.next_due_date.asc())
        .all()
    )
    items = [_serialize_pm(r) for r in rows]
    return {
        "kpis": {
            "totalCount": len(items),
            "overdueCount": sum(1 for i in items if i["status"] == "OVERDUE"),
            "dueSoonCount": sum(1 for i in items if i["status"] == "DUE_SOON"),
        },
        "schedules": items,
    }


def create_as_pm_schedule(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    serial_no = str(payload.get("serialNo") or "").strip().upper()
    title = str(payload.get("title") or "").strip()
    cycle_days = max(7, int(payload.get("cycleDays") or 180))
    if not serial_no or not title:
        raise ValueError("시리얼 번호와 정기점검 제목을 입력하세요.")

    asset = db.query(ErpAsAsset).filter(ErpAsAsset.serial_no == serial_no).first()
    if not asset:
        raise ValueError(f"등록된 시리얼 자산 '{serial_no}'를 찾을 수 없습니다.")

    from app.services.erp_crud_service import next_doc_no

    pm_no = next_doc_no(db, ErpAsPmSchedule, ErpAsPmSchedule.pm_no, "PM")
    next_due = str(payload.get("nextDueDate") or (date.today() + timedelta(days=cycle_days)).isoformat())[:10]

    row = ErpAsPmSchedule(
        id=str(uuid4()),
        pm_no=pm_no,
        serial_no=serial_no,
        product_item_code=asset.product_item_code,
        product_name=asset.product_name,
        partner_code=asset.partner_code,
        partner_name=asset.partner_name,
        title=title,
        cycle_days=cycle_days,
        last_done_date=str(payload.get("lastDoneDate") or ""),
        next_due_date=next_due,
        technician=str(payload.get("technician") or "이서비스").strip(),
        checklist_note=str(payload.get("checklistNote") or "").strip(),
        completed_count=0,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"schedule": _serialize_pm(row)}


def complete_as_pm_schedule(db: Session, pm_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    row = db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.id == pm_id).first()
    if not row:
        raise ValueError("정기점검 일정을 찾을 수 없습니다.")
    done_dt = _parse_iso_date(str(payload.get("doneDate") or date.today().isoformat()), date.today())
    row.last_done_date = done_dt.isoformat()
    row.next_due_date = (done_dt + timedelta(days=int(row.cycle_days or 180))).isoformat()
    row.completed_count = int(row.completed_count or 0) + 1
    if payload.get("checklistNote"):
        row.checklist_note = str(payload["checklistNote"]).strip()
    db.commit()
    db.refresh(row)
    return {"schedule": _serialize_pm(row)}


def get_serial_lifecycle_timeline(db: Session, serial_no: str) -> dict[str, Any]:
    sn = (serial_no or "").strip().upper()
    asset = db.query(ErpAsAsset).filter(ErpAsAsset.serial_no == sn).first()
    if not asset:
        raise ValueError(f"시리얼 자산 '{sn}'을 찾을 수 없습니다.")

    events: list[dict[str, Any]] = []
    # 1) Production WorkOrders — prioritize linked wo_id / wo_no / lot_no / so_no before generic fallback
    wos = []
    if getattr(asset, "wo_id", ""):
        w = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == asset.wo_id).first()
        if w:
            wos = [w]
    if not wos and getattr(asset, "lot_no", ""):
        wos = db.query(ErpWorkOrder).filter(ErpWorkOrder.lot_no == asset.lot_no).all()
    if not wos and asset.so_no:
        wos = db.query(ErpWorkOrder).filter(ErpWorkOrder.so_no == asset.so_no).all()
    if not wos:
        wos = (
            db.query(ErpWorkOrder)
            .filter(ErpWorkOrder.product_item_code == asset.product_item_code)
            .order_by(ErpWorkOrder.created_at.desc())
            .limit(3)
            .all()
        )
    wo_ids = {w.id for w in wos}
    wo_nos = {w.wo_no for w in wos}
    for wo in wos[:3]:
        events.append(
            {
                "date": wo.start_date or asset.shipped_date,
                "stage": "PRODUCTION",
                "stageLabel": "생산·MES",
                "code": wo.wo_no,
                "title": f"작업지시 생산 ({wo.product_item_code} · BOM v{getattr(wo, 'bom_version', 1)})",
                "detail": f"상태 {wo.state} · 양품 {wo.qty_good:g}EA · Lot {wo.lot_no or '-'}",
                "tone": "primary",
            }
        )
    # 2) QC Inspections — prioritize matching WO/lot refs before product-wide fallback
    insps = []
    if wo_ids or wo_nos or getattr(asset, "lot_no", ""):
        all_prod_insps = db.query(ErpQcInspection).filter(ErpQcInspection.item_code == asset.product_item_code).all()
        matched_insps = [
            ins for ins in all_prod_insps
            if ins.ref_doc_id in wo_ids or ins.ref_doc_id in wo_nos or (getattr(asset, "lot_no", "") and ins.lot_no == asset.lot_no)
        ]
        insps = matched_insps or all_prod_insps
    else:
        insps = db.query(ErpQcInspection).filter(ErpQcInspection.item_code == asset.product_item_code).all()
    for ins in insps[:4]:
        events.append(
            {
                "date": ins.insp_date or asset.shipped_date,
                "stage": "QUALITY",
                "stageLabel": f"품질검사({ins.insp_type})",
                "code": ins.insp_no,
                "title": f"{ins.insp_type} 판정: {ins.result}",
                "detail": f"시료 {ins.sample_qty} / 불량 {ins.defect_qty} · {ins.notes}",
                "tone": "success" if ins.result == "PASS" else "error",
            }
        )
    # 3) Sales Order & Shipping
    if asset.so_no:
        so = db.query(ErpSalesOrder).filter(ErpSalesOrder.so_no == asset.so_no).first()
        events.append(
            {
                "date": so.order_date if so else asset.shipped_date,
                "stage": "SALES",
                "stageLabel": "수주·계약",
                "code": asset.so_no,
                "title": f"고객 수주 ({asset.partner_name})",
                "detail": f"S-BOM {asset.sbom_label} · 설치현장 {asset.install_site}",
                "tone": "primary",
            }
        )
    events.append(
        {
            "date": asset.shipped_date,
            "stage": "DELIVERY",
            "stageLabel": "출하·보증시작",
            "code": asset.serial_no,
            "title": f"고객 납품 및 Installed Base 등록",
            "detail": f"보증만료일 {asset.warranty_until} · 현장 {asset.install_site}",
            "tone": "success",
        }
    )
    # 4) Preventive Maintenance schedules
    pms = db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.serial_no == sn).all()
    for pm in pms:
        events.append(
            {
                "date": pm.last_done_date or pm.next_due_date,
                "stage": "PM",
                "stageLabel": "정기점검(PM)",
                "code": pm.pm_no,
                "title": pm.title,
                "detail": f"주기 {pm.cycle_days}일 · 차기예정 {pm.next_due_date} ({_pm_status(pm.next_due_date)})",
                "tone": "warning" if _pm_status(pm.next_due_date) == "OVERDUE" else "primary",
            }
        )
    # 5) AS Tickets & linked NCR
    tickets = db.query(ErpAsTicket).filter(ErpAsTicket.serial_no == sn).order_by(ErpAsTicket.received_date.asc()).all()
    for t in tickets:
        events.append(
            {
                "date": t.received_date,
                "stage": "AS_RMA",
                "stageLabel": f"AS/RMA ({t.warranty_type})",
                "code": t.ticket_no,
                "title": t.symptom,
                "detail": f"{t.diagnosis or '-'} · 상태 {t.state} · 청구 {round(float(t.total_charge_krw or 0)):,}원",
                "tone": "warning" if t.state != "CLOSED" else "success",
            }
        )
        if t.ncr_id:
            ncr = db.query(ErpNcrReport).filter(ErpNcrReport.id == t.ncr_id).first()
            if ncr:
                events.append(
                    {
                        "date": t.received_date,
                        "stage": "NCR",
                        "stageLabel": "품질 NCR 피드백",
                        "code": ncr.ncr_no,
                        "title": ncr.defect_desc,
                        "detail": f"심각도 {ncr.severity} · 상태 {ncr.state}",
                        "tone": "error",
                    }
                )

    events.sort(key=lambda e: str(e.get("date") or ""))
    return {
        "asset": {
            "serialNo": asset.serial_no,
            "productItemCode": asset.product_item_code,
            "productName": asset.product_name,
            "partnerName": asset.partner_name,
            "soNo": asset.so_no,
            "sbomLabel": asset.sbom_label,
            "sbomBaselineId": getattr(asset, "sbom_baseline_id", "") or "",
            "mbomBaselineId": getattr(asset, "mbom_baseline_id", "") or "",
            "bomVersion": int(getattr(asset, "bom_version", 1) or 1),
            "woNo": getattr(asset, "wo_no", "") or "",
            "lotNo": getattr(asset, "lot_no", "") or "",
            "shippedDate": asset.shipped_date,
            "warrantyUntil": asset.warranty_until,
            "installSite": asset.install_site,
        },
        "events": events,
    }
