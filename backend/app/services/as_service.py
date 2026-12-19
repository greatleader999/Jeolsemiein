"""After-Sales Service (AS / CS): Serial/Warranty Assets, RMA Tickets, S-BOM Parts Consumption, Paid Billing, NCR Link."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpAsAsset,
    ErpAsTicket,
    ErpBomBaseline,
    ErpItem,
    ErpPartner,
    ErpStockLot,
    TxLedger,
    User,
)
from app.services.bom_service import compute_baseline_rollup
from app.services.inventory_service import assert_period_unlocked, record_inventory_txn
from app.services.quality_service import create_ncr_report
from app.services.workflow_service import create_workflow_case


def _warranty_status(warranty_until: str) -> str:
    try:
        return "IN_WARRANTY" if date.fromisoformat(warranty_until[:10]) >= date.today() else "EXPIRED"
    except Exception:
        return "EXPIRED"


def _serialize_ticket(t: ErpAsTicket) -> dict[str, Any]:
    return {
        "id": t.id,
        "ticketNo": t.ticket_no,
        "serialNo": t.serial_no,
        "productItemCode": t.product_item_code,
        "productName": t.product_name,
        "partnerCode": t.partner_code,
        "partnerName": t.partner_name,
        "receivedDate": t.received_date,
        "symptom": t.symptom,
        "diagnosis": t.diagnosis,
        "warrantyType": t.warranty_type,
        "partsUsed": list(t.parts_used_json or []),
        "partsCostKrw": round(float(t.parts_cost_krw)),
        "laborFeeKrw": round(float(t.labor_fee_krw)),
        "totalChargeKrw": round(float(t.total_charge_krw)),
        "state": t.state,
        "linkedTxId": t.linked_tx_id,
        "workflowCaseId": t.workflow_case_id,
        "ncrId": t.ncr_id,
        "technician": t.technician,
    }


def get_as_overview(db: Session) -> dict[str, Any]:
    assets = db.query(ErpAsAsset).order_by(ErpAsAsset.shipped_date.desc()).all()
    tickets = db.query(ErpAsTicket).order_by(ErpAsTicket.received_date.desc(), ErpAsTicket.created_at.desc()).all()

    # S-BOM service parts & WH-AS stock
    sboms = db.query(ErpBomBaseline).filter(ErpBomBaseline.view_kind == "SBOM", ErpBomBaseline.state == "RELEASED").all()
    lots = db.query(ErpStockLot).filter(ErpStockLot.warehouse_code == "WH-AS").all()
    as_stock: dict[str, float] = {}
    for l in lots:
        as_stock[l.item_code] = as_stock.get(l.item_code, 0.0) + float(l.qty_on_hand)

    sbom_parts: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for sb in sboms:
        rollup = compute_baseline_rollup(db, sb.id)
        for row in rollup["rollup"]:
            code = row["itemCode"]
            if code in seen_codes:
                continue
            seen_codes.add(code)
            sbom_parts.append(
                {
                    "productItemCode": sb.product_item_code,
                    "sbomLabel": sb.baseline_label,
                    "itemCode": code,
                    "itemName": row["itemName"],
                    "isServiceOnly": bool(row["isViewOnly"]),
                    "unitCost": round(float(row["unitCost"])),
                    "whAsStock": round(as_stock.get(code, 0.0), 4),
                }
            )

    paid_rev = sum(round(float(t.total_charge_krw)) for t in tickets if t.warranty_type == "PAID" and t.state in {"BILLED", "CLOSED"})
    return {
        "kpis": {
            "installedAssetCount": len(assets),
            "openTicketCount": sum(1 for t in tickets if t.state not in {"CLOSED", "BILLED"}),
            "warrantyTicketCount": sum(1 for t in tickets if t.warranty_type in {"WARRANTY", "GOODWILL"}),
            "paidRevenueKrw": paid_rev,
        },
        "assets": [
            {
                "id": a.id,
                "serialNo": a.serial_no,
                "productItemCode": a.product_item_code,
                "productName": a.product_name,
                "partnerCode": a.partner_code,
                "partnerName": a.partner_name,
                "soNo": a.so_no,
                "sbomLabel": a.sbom_label,
                "shippedDate": a.shipped_date,
                "warrantyUntil": a.warranty_until,
                "warrantyStatus": _warranty_status(a.warranty_until),
                "installSite": a.install_site,
            }
            for a in assets
        ],
        "tickets": [_serialize_ticket(t) for t in tickets],
        "sbomParts": sbom_parts,
    }


def register_as_asset(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    from app.models import ErpBomBaseline, ErpWorkOrder

    serial_no = str(payload.get("serialNo") or "").strip().upper()
    prod_code = str(payload.get("productItemCode") or "").strip().upper()
    if not serial_no or not prod_code:
        raise ValueError("시리얼 번호와 제품 품목코드를 입력하세요.")
    if db.query(ErpAsAsset).filter(ErpAsAsset.serial_no == serial_no).first():
        raise ValueError(f"이미 등록된 시리얼 번호({serial_no})입니다.")
    it = db.query(ErpItem).filter(ErpItem.item_code == prod_code).first()
    partner_code = str(payload.get("partnerCode") or "").strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first() if partner_code else None
    so_no = str(payload.get("soNo") or "").strip()
    wo_no = str(payload.get("woNo") or "").strip()
    lot_no = str(payload.get("lotNo") or "").strip()

    sbom_bl = (
        db.query(ErpBomBaseline)
        .filter(ErpBomBaseline.product_item_code == prod_code, ErpBomBaseline.view_kind == "SBOM", ErpBomBaseline.state == "RELEASED")
        .order_by(ErpBomBaseline.version.desc(), ErpBomBaseline.created_at.desc())
        .first()
    )
    mbom_bl = (
        db.query(ErpBomBaseline)
        .filter(ErpBomBaseline.product_item_code == prod_code, ErpBomBaseline.view_kind == "MBOM", ErpBomBaseline.state == "RELEASED")
        .order_by(ErpBomBaseline.version.desc(), ErpBomBaseline.created_at.desc())
        .first()
    )
    wo = None
    if wo_no:
        wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.wo_no == wo_no).first()
    elif lot_no:
        wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.lot_no == lot_no).first()
    elif so_no:
        wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.so_no == so_no, ErpWorkOrder.product_item_code == prod_code).first()

    resolved_label = str(payload.get("sbomLabel") or (sbom_bl.baseline_label if sbom_bl else (mbom_bl.baseline_label if mbom_bl else (it.rev_label if it else "Rev.B-SBOM"))))
    asset = ErpAsAsset(
        id=str(uuid4()),
        serial_no=serial_no,
        product_item_code=prod_code,
        product_name=it.name if it else prod_code,
        partner_code=partner_code,
        partner_name=partner.name if partner else str(payload.get("partnerName") or ""),
        so_no=so_no,
        sbom_label=resolved_label,
        sbom_baseline_id=str(payload.get("sbomBaselineId") or (sbom_bl.id if sbom_bl else "")),
        mbom_baseline_id=(wo.bom_baseline_id if wo and wo.bom_baseline_id else (mbom_bl.id if mbom_bl else "")),
        bom_version=int((wo.bom_version if wo else (sbom_bl.version if sbom_bl else (mbom_bl.version if mbom_bl else 1))) or 1),
        wo_id=wo.id if wo else "",
        wo_no=wo.wo_no if wo else wo_no,
        lot_no=lot_no or (wo.lot_no if wo else ""),
        shipped_date=str(payload.get("shippedDate") or datetime.now(timezone.utc).date().isoformat())[:10],
        warranty_until=str(payload.get("warrantyUntil") or "2027-12-31")[:10],
        install_site=str(payload.get("installSite") or ""),
    )
    db.add(asset)
    db.commit()
    return {
        "asset": {
            "id": asset.id,
            "serialNo": asset.serial_no,
            "sbomLabel": asset.sbom_label,
            "sbomBaselineId": asset.sbom_baseline_id,
            "bomVersion": asset.bom_version,
            "woNo": asset.wo_no,
            "warrantyStatus": _warranty_status(asset.warranty_until),
        }
    }


def create_as_ticket(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    serial_no = str(payload.get("serialNo") or "").strip().upper()
    if not serial_no:
        raise ValueError("AS 접수 시리얼 번호를 입력하세요.")

    asset = db.query(ErpAsAsset).filter(ErpAsAsset.serial_no == serial_no).first()
    # 등록되지 않은 시리얼을 임의의 고객·제품으로 접수하면 유상 매출이 엉뚱한 거래처로 잡힌다
    if asset is None and not (str(payload.get("partnerCode") or "").strip() and str(payload.get("productItemCode") or "").strip()):
        raise ValueError("등록되지 않은 시리얼입니다. 고객(거래처)과 제품을 지정하거나 설치 자산을 먼저 등록하세요.")
    prod_code = str(payload.get("productItemCode") or (asset.product_item_code if asset else "PRD-CTRL-01")).strip().upper()
    it = db.query(ErpItem).filter(ErpItem.item_code == prod_code).first()

    partner_code = str(payload.get("partnerCode") or (asset.partner_code if asset else "CUS-001")).strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first()
    partner_name = partner.name if partner else (asset.partner_name if asset else partner_code)

    w_type = str(payload.get("warrantyType") or "").strip().upper()
    if w_type not in {"WARRANTY", "PAID", "GOODWILL"}:
        w_type = "WARRANTY" if (asset and _warranty_status(asset.warranty_until) == "IN_WARRANTY") else "PAID"

    symptom = str(payload.get("symptom") or "").strip()
    if not symptom:
        raise ValueError("고장 증상을 입력하세요.")

    from app.services.erp_crud_service import next_doc_no

    ticket_no = next_doc_no(db, ErpAsTicket, ErpAsTicket.ticket_no, "RMA")

    wf_case_id = ""
    if w_type == "GOODWILL" or bool(payload.get("triggerWorkflow")):
        wf = create_workflow_case(
            db=db,
            blueprint_code="AS-01",
            title=f"[{ticket_no}] {serial_no} 보증외 특별 무상·리콜 클레임 승인",
            author=actor,
            body=symptom,
            facts={"ticketNo": ticket_no, "serialNo": serial_no, "partner": partner_name, "warrantyType": w_type},
            priority="HIGH",
        )
        wf_case_id = wf.id

    ticket = ErpAsTicket(
        id=str(uuid4()),
        ticket_no=ticket_no,
        serial_no=serial_no,
        product_item_code=prod_code,
        product_name=it.name if it else (asset.product_name if asset else prod_code),
        partner_code=partner_code,
        partner_name=partner_name,
        received_date=str(payload.get("receivedDate") or datetime.now(timezone.utc).date().isoformat())[:10],
        symptom=symptom,
        warranty_type=w_type,
        state="RECEIVED",
        workflow_case_id=wf_case_id,
        technician=str(payload.get("technician") or actor.name),
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {"ticket": _serialize_ticket(ticket)}


def consume_as_parts(
    db: Session,
    *,
    ticket_id: str,
    issue_date: str,
    item_code: str,
    qty: float,
    warehouse_code: str,
    labor_fee_krw: float,
    diagnosis: str,
    actor_name: str,
) -> dict[str, Any]:
    t = db.query(ErpAsTicket).filter(ErpAsTicket.id == ticket_id).first()
    if not t:
        raise ValueError("AS 티켓을 찾을 수 없습니다.")
    if t.state in {"BILLED", "CLOSED"}:
        raise ValueError("정산 또는 종결 완료된 티켓입니다.")

    i_date = str(issue_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, i_date)

    added_parts_cost = 0.0
    parts_used = list(t.parts_used_json or [])
    c_code = str(item_code or "").strip().upper()
    if c_code and qty > 0:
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
        preferred = [l for l in lots if l.warehouse_code == (warehouse_code or "WH-AS")] + [
            l for l in lots if l.warehouse_code != (warehouse_code or "WH-AS")
        ]
        avail = sum(max(0.0, float(l.qty_on_hand) - float(l.qty_reserved) - float(l.qty_quarantine)) for l in preferred)
        if avail < qty - 1e-6:
            raise ValueError(f"AS 부품 재고 부족: {c_code} 보유 {avail:g}, 요청 {qty:g}")

        rem = qty
        for lot in preferred:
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
                    "refDocType": "RMA",
                    "refDocId": t.ticket_no,
                    "note": f"{t.ticket_no} ({t.serial_no}) S-BOM 수리 부품 출고",
                },
                actor_name=actor_name,
                auto_commit=False,
            )
            added_parts_cost += float(res["txn"]["totalCost"])
            rem = round(rem - take, 4)
        if rem > 1e-6:
            raise ValueError(f"AS 부품 재고 부족: {c_code} {rem:g}개를 출고할 Lot이 없습니다.")

        parts_used.append({"itemCode": c_code, "qty": qty, "costKrw": round(added_parts_cost), "issueDate": i_date})

    t.parts_used_json = parts_used
    t.parts_cost_krw = round(float(t.parts_cost_krw) + added_parts_cost)
    if labor_fee_krw > 0:
        t.labor_fee_krw = round(float(t.labor_fee_krw) + labor_fee_krw)
    if diagnosis.strip():
        t.diagnosis = diagnosis.strip()

    if t.warranty_type in {"WARRANTY", "GOODWILL"}:
        t.total_charge_krw = 0.0
    else:
        t.total_charge_krw = round(float(t.parts_cost_krw) + float(t.labor_fee_krw))
    t.state = "REPAIRED"
    db.commit()
    db.refresh(t)
    return {"ticket": _serialize_ticket(t)}


def bill_as_ticket(db: Session, *, ticket_id: str, bill_date: str, invoice_no: str = "") -> dict[str, Any]:
    t = db.query(ErpAsTicket).filter(ErpAsTicket.id == ticket_id).first()
    if not t:
        raise ValueError("AS 티켓을 찾을 수 없습니다.")
    if t.warranty_type != "PAID":
        raise ValueError("유상 수리 건만 매출 확정할 수 있습니다.")
    if float(t.total_charge_krw) <= 0:
        raise ValueError("청구 금액이 0원이어서 매출 확정할 수 없습니다.")

    b_date = str(bill_date or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, b_date)

    if t.linked_tx_id:
        return {"billed": True, "deduplicated": True, "ledgerTxId": t.linked_tx_id, "ticket": _serialize_ticket(t)}

    supply_amt = round(float(t.total_charge_krw))
    vat_amt = round(supply_amt * 0.1)

    existing = (
        db.query(TxLedger)
        .filter(
            TxLedger.tx_type == "매출",
            TxLedger.vendor == t.partner_name,
        )
        .all()
    )
    # 같은 날 직접 입력한 전표, 또는 유상매출확정 전에 먼저 발행한 세금계산서 전표(날짜 무관)를 같은 매출로 본다
    existing = [r for r in existing if r.tx_date == b_date or r.source_doc_type == "ETAX"]
    # 다른 원천 문서(수주·세금계산서 등)에서 온 전표나 다른 AS 티켓에 이미 연결된 전표는 중복으로 보지 않는다
    linked_other = {
        x.linked_tx_id for x in db.query(ErpAsTicket).filter(ErpAsTicket.id != t.id, ErpAsTicket.linked_tx_id != "").all()
    }
    # 수주·발주에 연결된 전표와 취소된 세금계산서 전표는 이 청구의 중복 전표가 아니다
    from app.services.ledger_service import tx_ids_unavailable_for_dedupe

    linked_other |= tx_ids_unavailable_for_dedupe(db) - ({t.linked_tx_id} if t.linked_tx_id else set())
    matched = next(
        (
            row
            for row in existing
            if abs(int(row.supply_amt) - supply_amt) <= 10
            and (not row.source_doc_type or row.source_doc_type == "ETAX")
            and row.tx_id not in linked_other
        ),
        None,
    )
    deduplicated = False

    if matched:
        t.linked_tx_id = matched.tx_id
        deduplicated = True
    else:
        tx_id = f"TXAS-{t.ticket_no}"
        if db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
            tx_id = f"TXAS-{t.ticket_no}-{str(uuid4())[:4].upper()}"
        db.add(
            TxLedger(
                tx_id=tx_id,
                tx_date=b_date,
                evidence_type="전자세금계산서",
                tx_type="매출",
                vendor=t.partner_name,
                description=f"{t.ticket_no} 유상 AS 수리비{' · ' + invoice_no if invoice_no else ''}",
                supply_amt=supply_amt,
                vat_amt=vat_amt,
                account_code="용역·상품매출",
                vat_deductible="Y",
                ai_confidence=1.0,
                confirmed="Y",
                source_doc_type="AS_RMA",
                source_doc_id=t.ticket_no,
            )
        )
        t.linked_tx_id = tx_id

    t.state = "BILLED"
    db.commit()
    db.refresh(t)
    return {"billed": True, "deduplicated": deduplicated, "ledgerTxId": t.linked_tx_id, "ticket": _serialize_ticket(t)}


def escalate_ticket_to_ncr(db: Session, *, ticket_id: str, severity: str, actor: User) -> dict[str, Any]:
    t = db.query(ErpAsTicket).filter(ErpAsTicket.id == ticket_id).first()
    if not t:
        raise ValueError("AS 티켓을 찾을 수 없습니다.")
    if t.ncr_id:
        return {"alreadyEscalated": True, "ncrId": t.ncr_id}

    ncr = create_ncr_report(
        db,
        {
            "sourceType": "AS",
            "sourceRef": t.ticket_no,
            "itemCode": t.product_item_code,
            "itemName": t.product_name,
            "lotNo": t.serial_no,
            "defectQty": 1.0,
            "severity": severity or "MAJOR",
            "defectDesc": f"[{t.ticket_no} / {t.serial_no}] 고객 현장 클레임: {t.symptom}",
        },
        actor=actor,
        auto_commit=False,
    )
    t.ncr_id = ncr.id
    db.commit()
    return {"alreadyEscalated": False, "ncrId": ncr.id, "ncrNo": ncr.ncr_no, "workflowCaseId": ncr.workflow_case_id}
