"""Quality Management (QM) service: IQC/IPQC/OQC Inspections, NCR, CAPA 8D, ECR Escalation, Gauge Calibration."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpCalibrationGauge,
    ErpCapaAction,
    ErpItem,
    ErpNcrReport,
    ErpQcInspection,
    ErpStockLot,
    User,
)
from app.services.bom_service import create_eco_order
from app.services.inventory_service import record_inventory_txn
from app.services.plm_bridge_service import enqueue_outbox_event
from app.services.workflow_service import canonical_hash, create_workflow_case


def _gauge_status(next_due_str: str) -> str:
    try:
        due = date.fromisoformat(next_due_str[:10])
    except Exception:
        return "VALID"
    today = date.today()
    days = (due - today).days
    if days < 0:
        return "OVERDUE"
    if days <= 30:
        return "DUE_SOON"
    return "VALID"


def _serialize_ncr(n: ErpNcrReport) -> dict[str, Any]:
    return {
        "id": n.id,
        "ncrNo": n.ncr_no,
        "sourceType": n.source_type,
        "sourceRef": n.source_ref,
        "itemCode": n.item_code,
        "itemName": n.item_name,
        "lotNo": n.lot_no,
        "defectQty": float(n.defect_qty),
        "severity": n.severity,
        "defectDesc": n.defect_desc,
        "disposition": n.disposition,
        "state": n.state,
        "workflowCaseId": n.workflow_case_id,
        "capaId": n.capa_id,
        "ecrId": n.ecr_id,
        "linkedTxId": n.linked_tx_id,
        "createdBy": n.created_by,
    }


def _serialize_capa(c: ErpCapaAction) -> dict[str, Any]:
    return {
        "id": c.id,
        "capaNo": c.capa_no,
        "ncrId": c.ncr_id,
        "ncrNo": c.ncr_no,
        "title": c.title,
        "containmentD3": c.containment_d3,
        "rootCauseD4": c.root_cause_d4,
        "correctiveD5": c.corrective_d5,
        "preventiveD7": c.preventive_d7,
        "verificationD8": c.verification_d8,
        "ownerName": c.owner_name,
        "dueDate": c.due_date,
        "state": c.state,
        "workflowCaseId": c.workflow_case_id,
    }


def get_quality_overview(db: Session) -> dict[str, Any]:
    inspections = db.query(ErpQcInspection).order_by(ErpQcInspection.insp_date.desc(), ErpQcInspection.created_at.desc()).all()
    ncrs = db.query(ErpNcrReport).order_by(ErpNcrReport.created_at.desc()).all()
    capas = db.query(ErpCapaAction).order_by(ErpCapaAction.created_at.desc()).all()
    gauges = db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.is_active.is_(True)).order_by(ErpCalibrationGauge.next_due_date.asc()).all()

    tot_insp = len(inspections)
    pass_cnt = sum(1 for i in inspections if i.result == "PASS")
    pass_rate = round((pass_cnt / tot_insp) * 100.0, 1) if tot_insp > 0 else 100.0

    ser_gauges = []
    overdue_cnt = 0
    for g in gauges:
        st = _gauge_status(g.next_due_date)
        if st == "OVERDUE":
            overdue_cnt += 1
        ser_gauges.append(
            {
                "id": g.id,
                "gaugeCode": g.gauge_code,
                "name": g.name,
                "location": g.location,
                "cycleMonths": int(g.cycle_months),
                "lastCalibratedDate": g.last_calibrated_date,
                "nextDueDate": g.next_due_date,
                "certNo": g.cert_no,
                "status": st,
            }
        )

    return {
        "kpis": {
            "inspectionPassRatePct": pass_rate,
            "openNcrCount": sum(1 for n in ncrs if n.state != "CLOSED"),
            "openCapaCount": sum(1 for c in capas if c.state != "CLOSED"),
            "overdueGaugeCount": overdue_cnt,
        },
        "inspections": [
            {
                "id": i.id,
                "inspNo": i.insp_no,
                "inspType": i.insp_type,
                "inspDate": i.insp_date,
                "itemCode": i.item_code,
                "itemName": i.item_name,
                "lotNo": i.lot_no,
                "refDocType": i.ref_doc_type,
                "refDocId": i.ref_doc_id,
                "sampleQty": float(i.sample_qty),
                "defectQty": float(i.defect_qty),
                "result": i.result,
                "inspectorName": i.inspector_name,
                "notes": i.notes,
                "ncrId": i.ncr_id,
            }
            for i in inspections
        ],
        "ncrs": [_serialize_ncr(n) for n in ncrs],
        "capas": [_serialize_capa(c) for c in capas],
        "gauges": ser_gauges,
    }


def create_ncr_report(db: Session, payload: dict[str, Any], actor: User, *, auto_commit: bool = True) -> ErpNcrReport:
    item_code = str(payload.get("itemCode") or "").strip().upper()
    if not item_code:
        raise ValueError("부적합 대상 품목코드(itemCode)를 입력하세요.")
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    item_name = str(payload.get("itemName") or (item.name if item else item_code))
    src_type = str(payload.get("sourceType") or "IQC").strip().upper()
    severity = str(payload.get("severity") or "MAJOR").strip().upper()
    defect_desc = str(payload.get("defectDesc") or "품질 기준 미달 부적합").strip()

    from app.services.erp_crud_service import next_doc_no

    ncr_no = next_doc_no(db, ErpNcrReport, ErpNcrReport.ncr_no, "NCR")

    wf = create_workflow_case(
        db=db,
        blueprint_code="QUA-02",
        title=f"[{ncr_no}] {item_code} 부적합 보고 · MRB 처분 ({severity})",
        author=actor,
        body=defect_desc,
        facts={
            "ncrNo": ncr_no,
            "sourceType": src_type,
            "sourceRef": str(payload.get("sourceRef") or ""),
            "itemCode": item_code,
            "defectQty": float(payload.get("defectQty") or 1.0),
            "severity": severity,
        },
        priority="URGENT" if severity == "CRITICAL" else "HIGH",
    )

    ncr = ErpNcrReport(
        id=str(uuid4()),
        ncr_no=ncr_no,
        source_type=src_type,
        source_ref=str(payload.get("sourceRef") or ""),
        item_code=item_code,
        item_name=item_name,
        lot_no=str(payload.get("lotNo") or ""),
        defect_qty=float(payload.get("defectQty") or 1.0),
        severity=severity,
        defect_desc=defect_desc,
        disposition="PENDING",
        state="OPEN",
        workflow_case_id=wf.id,
        created_by=actor.email,
    )
    db.add(ncr)
    if auto_commit:
        db.commit()
        db.refresh(ncr)
    else:
        db.flush()
    return ncr


def record_qc_inspection(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    insp_type = str(payload.get("inspType") or "IQC").strip().upper()
    if insp_type not in {"IQC", "IPQC", "OQC"}:
        raise ValueError("검사 구분(inspType)은 IQC, IPQC, OQC 중 하나여야 합니다.")
    item_code = str(payload.get("itemCode") or "").strip().upper()
    item = db.query(ErpItem).filter(ErpItem.item_code == item_code).first()
    if not item:
        raise ValueError(f"품목코드 '{item_code}' 를 찾을 수 없습니다.")

    sample_qty = float(payload.get("sampleQty") or 1.0)
    defect_qty = float(payload.get("defectQty") or 0.0)
    if sample_qty <= 0 or defect_qty < 0:
        raise ValueError("시료 수량은 0보다 커야 하며 불량 수량은 0 이상이어야 합니다.")

    req_result = str(payload.get("result") or "").strip().upper()
    if req_result not in {"PASS", "FAIL", "CONDITIONAL"}:
        req_result = "FAIL" if defect_qty > 0 else "PASS"

    insp_date = str(payload.get("inspDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    from app.services.erp_crud_service import next_doc_no

    insp_no = next_doc_no(db, ErpQcInspection, ErpQcInspection.insp_no, insp_type)

    ncr_id = ""
    ncr_no = ""
    # 불합격 Lot은 불량 수량만큼 격리창고(WH-QUAR)로 옮겨 생산 투입·출하에 쓰이지 않게 한다
    fail_lot = str(payload.get("lotNo") or "").strip()
    if req_result == "FAIL" and fail_lot and defect_qty > 0:
        src_lot = (
            db.query(ErpStockLot)
            .filter(ErpStockLot.item_code == item_code, ErpStockLot.lot_no == fail_lot, ErpStockLot.warehouse_code != "WH-QUAR", ErpStockLot.qty_on_hand > 0)
            .order_by(ErpStockLot.qty_on_hand.desc())
            .first()
        )
        if src_lot is not None:
            move_qty = min(defect_qty, max(0.0, float(src_lot.qty_on_hand) - float(src_lot.qty_reserved or 0)))
            if move_qty > 0:
                record_inventory_txn(
                    db,
                    {
                        "txnType": "TRANSFER",
                        "txnDate": insp_date,
                        "itemCode": item_code,
                        "warehouseCode": src_lot.warehouse_code,
                        "lotNo": fail_lot,
                        "locationBin": src_lot.location_bin,
                        "toWarehouseCode": "WH-QUAR",
                        "qty": move_qty,
                        "refDocType": insp_type,
                        "refDocId": insp_no,
                        "note": f"{insp_no} 검사 불합격분 격리",
                    },
                    actor_name=actor.name,
                    auto_commit=False,
                )

    if req_result == "FAIL" and bool(payload.get("autoCreateNcr", True)):
        ncr = create_ncr_report(
            db,
            {
                "sourceType": insp_type,
                "sourceRef": insp_no,
                "itemCode": item_code,
                "itemName": item.name,
                "lotNo": str(payload.get("lotNo") or ""),
                "defectQty": max(1.0, defect_qty),
                "severity": str(payload.get("severity") or "MAJOR"),
                "defectDesc": str(payload.get("notes") or f"{insp_no} 검사 불합격 (시료 {sample_qty:g} / 불량 {defect_qty:g})"),
            },
            actor=actor,
            auto_commit=False,
        )
        ncr_id = ncr.id
        ncr_no = ncr.ncr_no

    row = ErpQcInspection(
        id=str(uuid4()),
        insp_no=insp_no,
        insp_type=insp_type,
        insp_date=insp_date,
        item_code=item_code,
        item_name=item.name,
        lot_no=str(payload.get("lotNo") or ""),
        ref_doc_type=str(payload.get("refDocType") or ""),
        ref_doc_id=str(payload.get("refDocId") or ""),
        sample_qty=sample_qty,
        defect_qty=defect_qty,
        result=req_result,
        inspector_name=str(payload.get("inspectorName") or actor.name),
        notes=str(payload.get("notes") or ""),
        ncr_id=ncr_id,
    )
    db.add(row)
    db.commit()
    return {
        "inspection": {
            "id": row.id,
            "inspNo": row.insp_no,
            "result": row.result,
            "ncrId": ncr_id,
            "ncrNo": ncr_no,
        }
    }


def dispose_ncr(
    db: Session,
    *,
    ncr_id: str,
    disposition: str,
    scrap_date: str,
    warehouse_code: str,
    lot_no: str,
    post_scrap_to_ledger: bool,
    actor_name: str,
) -> dict[str, Any]:
    ncr = db.query(ErpNcrReport).filter(ErpNcrReport.id == ncr_id).first()
    if not ncr:
        raise ValueError("부적합 보고서(NCR)를 찾을 수 없습니다.")
    disp = disposition.strip().upper()
    if disp not in {"USE_AS_IS", "REWORK", "RETURN_VENDOR", "SCRAP"}:
        raise ValueError("처분 구분은 USE_AS_IS, REWORK, RETURN_VENDOR, SCRAP 중 하나여야 합니다.")
    if ncr.state == "CLOSED":
        raise ValueError("이미 처분이 끝난 NCR입니다.")

    # 폐기는 원장 기록 여부와 상관없이 재고를 줄인다 (원장에는 올리지 않음: 매입 시 비용 처리)
    if disp == "SCRAP":
        target_lot = lot_no or ncr.lot_no
        q = db.query(ErpStockLot).filter(ErpStockLot.item_code == ncr.item_code, ErpStockLot.qty_on_hand > 0)
        lot = None
        if warehouse_code:
            lot = q.filter(ErpStockLot.warehouse_code == warehouse_code, *( [ErpStockLot.lot_no == target_lot] if target_lot else [] )).first()
        if lot is None and target_lot:
            lot = q.filter(ErpStockLot.lot_no == target_lot).order_by((ErpStockLot.warehouse_code == "WH-QUAR").desc()).first()
        if lot is None:
            lot = q.filter(ErpStockLot.warehouse_code == "WH-QUAR").first()
        target_wh = lot.warehouse_code if lot else (warehouse_code or "WH-QUAR")
        if lot or target_lot:
            res = record_inventory_txn(
                db,
                {
                    "txnType": "SCRAP",
                    "txnDate": scrap_date or datetime.now(timezone.utc).date().isoformat(),
                    "itemCode": ncr.item_code,
                    "warehouseCode": target_wh,
                    "lotNo": target_lot or (lot.lot_no if lot else ""),
                    "qty": ncr.defect_qty,
                    "postScrapToLedger": True,
                    "refDocType": "NCR",
                    "refDocId": ncr.ncr_no,
                    "note": f"[{ncr.ncr_no}] 부적합 재고 폐기 처분",
                },
                actor_name=actor_name,
                auto_commit=False,
            )
            ncr.linked_tx_id = res["txn"]["linkedTxId"]

    # 공급사 반품은 구매 반품으로 처리해 재고 출고와 마이너스 매입 전표를 함께 만든다
    if disp == "RETURN_VENDOR":
        insp = db.query(ErpQcInspection).filter(ErpQcInspection.insp_no == ncr.source_ref).first()
        po_ref = insp.ref_doc_id if insp is not None and (insp.ref_doc_type or "").upper() == "PO" and insp.ref_doc_id else ""
        if not po_ref:
            raise ValueError("발주(PO) 입고검사에서 나온 NCR만 공급사 반품할 수 있습니다. 구매 반품 화면에서 발주를 지정해 처리하세요.")
        from app.services.erp_finance_ops_service import create_return_order

        quar = (
            db.query(ErpStockLot)
            .filter(ErpStockLot.item_code == ncr.item_code, ErpStockLot.lot_no == (lot_no or ncr.lot_no), ErpStockLot.qty_on_hand > 0)
            .order_by((ErpStockLot.warehouse_code == "WH-QUAR").desc())
            .first()
        ) if (lot_no or ncr.lot_no) else None
        ret = create_return_order(
            db,
            {
                "returnKind": "PURCHASE_RETURN",
                "returnDate": scrap_date or datetime.now(timezone.utc).date().isoformat(),
                "refDocId": po_ref,
                "itemCode": ncr.item_code,
                "qty": ncr.defect_qty,
                "lotNo": quar.lot_no if quar else (lot_no or ncr.lot_no),
                "warehouseCode": quar.warehouse_code if quar else (warehouse_code or ""),
                "allowQuarantine": True,
                "reason": f"{ncr.ncr_no} 부적합 공급사 반품",
            },
            actor_name,
        )
        ncr.linked_tx_id = str((ret.get("returnOrder") or ret.get("return") or {}).get("linkedTxId") or "")

    ncr.disposition = disp
    ncr.state = "CLOSED" if disp in {"USE_AS_IS", "SCRAP", "RETURN_VENDOR"} else "DISPOSITIONED"
    db.commit()
    db.refresh(ncr)
    return {"ncr": _serialize_ncr(ncr)}


def create_capa_from_ncr(db: Session, *, ncr_id: str, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    ncr = db.query(ErpNcrReport).filter(ErpNcrReport.id == ncr_id).first()
    if not ncr:
        raise ValueError("부적합 보고서(NCR)를 찾을 수 없습니다.")

    from app.services.erp_crud_service import next_doc_no

    capa_no = next_doc_no(db, ErpCapaAction, ErpCapaAction.capa_no, "CAPA")
    title = str(payload.get("title") or f"[{ncr.ncr_no}] {ncr.item_code} 8D 시정·예방 조치").strip()

    wf = create_workflow_case(
        db=db,
        blueprint_code="QUA-03",
        title=f"[{capa_no}] {title}",
        author=actor,
        body=str(payload.get("rootCauseD4") or ncr.defect_desc),
        facts={"capaNo": capa_no, "ncrNo": ncr.ncr_no, "itemCode": ncr.item_code},
        priority="HIGH",
    )

    capa = ErpCapaAction(
        id=str(uuid4()),
        capa_no=capa_no,
        ncr_id=ncr.id,
        ncr_no=ncr.ncr_no,
        title=title,
        containment_d3=str(payload.get("containmentD3") or "격리 창고(WH-QUAR) 전량 격리 및 로트 추적"),
        root_cause_d4=str(payload.get("rootCauseD4") or ""),
        corrective_d5=str(payload.get("correctiveD5") or ""),
        preventive_d7=str(payload.get("preventiveD7") or ""),
        verification_d8=str(payload.get("verificationD8") or ""),
        owner_name=str(payload.get("ownerName") or actor.name),
        due_date=str(payload.get("dueDate") or datetime.now(timezone.utc).date().isoformat())[:10],
        state="IN_PROGRESS",
        workflow_case_id=wf.id,
    )
    db.add(capa)
    ncr.capa_id = capa.id
    db.commit()
    db.refresh(capa)
    return {"capa": _serialize_capa(capa)}


def update_capa_progress(db: Session, *, capa_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    capa = db.query(ErpCapaAction).filter(ErpCapaAction.id == capa_id).first()
    if not capa:
        raise ValueError("CAPA 8D 문서를 찾을 수 없습니다.")
    for field_in, col in [
        ("containmentD3", "containment_d3"),
        ("rootCauseD4", "root_cause_d4"),
        ("correctiveD5", "corrective_d5"),
        ("preventiveD7", "preventive_d7"),
        ("verificationD8", "verification_d8"),
    ]:
        if payload.get(field_in) is not None:
            setattr(capa, col, str(payload[field_in]))
    if payload.get("state") in {"OPEN", "IN_PROGRESS", "VERIFIED", "CLOSED"}:
        capa.state = str(payload["state"])
    db.commit()
    db.refresh(capa)
    return {"capa": _serialize_capa(capa)}


def escalate_ncr_to_ecr(db: Session, *, ncr_id: str, actor: User) -> dict[str, Any]:
    ncr = db.query(ErpNcrReport).filter(ErpNcrReport.id == ncr_id).first()
    if not ncr:
        raise ValueError("부적합 보고서(NCR)를 찾을 수 없습니다.")
    if ncr.ecr_id:
        return {"alreadyEscalated": True, "ecrId": ncr.ecr_id}

    # Resolve active BOM baseline where target item appears either as assembly product or component
    active_bl = (
        db.query(ErpBomBaseline)
        .filter(ErpBomBaseline.product_item_code == ncr.item_code, ErpBomBaseline.state == "RELEASED")
        .order_by(ErpBomBaseline.version.desc(), ErpBomBaseline.created_at.desc())
        .first()
    )
    if not active_bl:
        occ = db.query(ErpBomOccurrence).filter(ErpBomOccurrence.child_item_code == ncr.item_code).first()
        if occ:
            active_bl = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == occ.baseline_id).first()

    eco = create_eco_order(
        db,
        {
            "changeKind": "ECR",
            "title": f"[{ncr.ncr_no}] 품질 부적합 기반 설계개선 요청 ({ncr.item_code})",
            "reason": ncr.defect_desc,
            "targetItemCode": ncr.item_code,
            "fromBaselineId": active_bl.id if active_bl else "",
            "sourceNcrId": ncr.id,
            "disposition": "USE_UP",
            "effectivityMode": "DATE",
        },
        actor=actor,
    )
    ncr.ecr_id = eco["id"]
    enqueue_outbox_event(
        db,
        direction="OUTBOUND",
        event_type="PLM_ECR_CREATED",
        entity_id=eco["id"],
        manifest_hash=canonical_hash({"ncrNo": ncr.ncr_no, "ecoNo": eco["ecoNo"], "itemCode": ncr.item_code}),
        payload={
            "ncrNo": ncr.ncr_no,
            "ecoNo": eco["ecoNo"],
            "itemCode": ncr.item_code,
            "severity": ncr.severity,
            "defectDesc": ncr.defect_desc,
            "fromBaselineId": active_bl.id if active_bl else "",
        },
        state="PENDING",
    )
    db.commit()
    return {"alreadyEscalated": False, "ecrId": eco["id"], "ecoNo": eco["ecoNo"], "workflowCaseId": eco["workflowCaseId"]}


def calibrate_gauge(db: Session, *, gauge_id: str, calibrated_date: str, next_due_date: str, cert_no: str) -> dict[str, Any]:
    g = db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.id == gauge_id).first()
    if not g:
        raise ValueError("계측기 정보를 찾을 수 없습니다.")
    g.last_calibrated_date = calibrated_date[:10]
    g.next_due_date = next_due_date[:10]
    if cert_no.strip():
        g.cert_no = cert_no.strip()
    db.commit()
    db.refresh(g)
    return {
        "gauge": {
            "id": g.id,
            "gaugeCode": g.gauge_code,
            "lastCalibratedDate": g.last_calibrated_date,
            "nextDueDate": g.next_due_date,
            "certNo": g.cert_no,
            "status": _gauge_status(g.next_due_date),
        }
    }
