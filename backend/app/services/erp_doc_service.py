"""Sprint 3-3: Smart Picker catalog, cross-module Document Flow tracer, and safe ERP cancel rules."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    ErpApPayment,
    ErpArPayment,
    ErpAsAsset,
    ErpAsTicket,
    ErpBomBaseline,
    ErpCapaAction,
    ErpEcoChangeOrder,
    ErpInvTxn,
    ErpItem,
    ErpMesReport,
    ErpNcrReport,
    ErpPartner,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpQcInspection,
    ErpReturnOrder,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesQuote,
    ErpStockLot,
    ErpSubcontractOrder,
    ErpWorkOrder,
    ErpWorkflowCase,
    TxLedger,
)


def get_picker_catalog(db: Session) -> dict[str, Any]:
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).order_by(ErpItem.item_code.asc()).all()
    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).order_by(ErpPartner.partner_code.asc()).all()
    lots = db.query(ErpStockLot).all()

    on_hand_map: dict[str, float] = defaultdict(float)
    avail_map: dict[str, float] = defaultdict(float)
    for l in lots:
        oh = float(l.qty_on_hand or 0)
        res = float(l.qty_reserved or 0)
        qq = oh if l.warehouse_code == "WH-QUAR" else float(l.qty_quarantine or 0)
        on_hand_map[l.item_code] += oh
        avail_map[l.item_code] += max(0.0, oh - res - qq)

    return {
        "items": [
            {
                "id": it.id,
                "itemCode": it.item_code,
                "name": it.name,
                "itemType": it.item_type,
                "spec": it.spec,
                "uom": it.uom,
                "standardCost": int(it.standard_cost or 0),
                "currency": it.currency,
                "safetyStock": float(it.safety_stock or 0),
                "leadTimeDays": int(it.lead_time_days or 5),
                "revLabel": it.rev_label,
                "onHand": round(on_hand_map.get(it.item_code, 0.0), 4),
                "availableQty": round(avail_map.get(it.item_code, 0.0), 4),
            }
            for it in items
        ],
        "partners": [
            {
                "id": p.id,
                "partnerCode": p.partner_code,
                "name": p.name,
                "partnerType": p.partner_type,
                "currency": p.currency,
                "paymentTerms": p.payment_terms,
                "creditLimit": int(p.credit_limit or 0),
                "bizNo": p.biz_no,
                "contactName": p.contact_name,
                "contactEmail": p.contact_email,
                "contactPhone": p.contact_phone,
            }
            for p in partners
        ],
    }


def _flow_step(
    *,
    stage: str,
    code: str,
    title: str,
    state: str,
    tone: str,
    date_str: str = "",
    amount_krw: int | None = None,
    tab: str = "",
    sub_tab: str = "",
    entity_id: str = "",
) -> dict[str, Any]:
    return {
        "stage": stage,
        "code": code,
        "title": title,
        "state": state,
        "tone": tone,
        "date": date_str[:10] if date_str else "",
        "amountKrw": amount_krw,
        "tab": tab,
        "subTab": sub_tab,
        "entityId": entity_id or code,
    }


def _tone_for_state(st: str) -> str:
    s = st.upper()
    if s in {"SUCCEEDED", "PAID", "CLOSED", "MATCHED", "COMPLETED", "RELEASED", "PASS", "CONVERTED", "CONFIRMED"}:
        return "success"
    if s in {"CANCELLED", "FAIL", "REWORK", "REJECTED", "HOLD_CREDIT", "OPEN"}:
        return "error" if s in {"CANCELLED", "FAIL", "REWORK", "REJECTED", "HOLD_CREDIT"} else "warning"
    return "primary"


def get_document_flow(db: Session, doc_type: str, doc_id: str) -> dict[str, Any]:
    kind = doc_type.strip().upper()
    key = doc_id.strip()
    steps: list[dict[str, Any]] = []
    next_actions: list[dict[str, str]] = []
    header_title = key
    header_code = key

    if kind == "QUOTE":
        qt = (
            db.query(ErpSalesQuote)
            .filter((ErpSalesQuote.id == key) | (ErpSalesQuote.quote_no == key))
            .first()
        )
        if not qt:
            raise ValueError(f"견적서({key})를 찾을 수 없습니다.")
        so = db.query(ErpSalesOrder).filter(ErpSalesOrder.quote_id == qt.id).first()
        if so:
            return get_document_flow(db, "SO", so.id)
        header_code = qt.quote_no
        header_title = f"{qt.partner_name} 견적 ({qt.quote_no})"
        steps.append(
            _flow_step(
                stage="견적 (Quote)",
                code=qt.quote_no,
                title=f"{qt.partner_name} · 마진 {qt.margin_pct:.1f}%",
                state=qt.state,
                tone=_tone_for_state(qt.state),
                date_str=qt.quote_date,
                amount_krw=round(float(qt.total_supply or 0) * float(qt.exchange_rate or 1.0)),
                tab="sales",
                sub_tab="QUOTE",
                entity_id=qt.quote_no,
            )
        )
        if qt.workflow_case_id:
            wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == qt.workflow_case_id).first()
            if wf:
                steps.append(
                    _flow_step(
                        stage="승인 워크플로우",
                        code=wf.case_no,
                        title=wf.title,
                        state=wf.state,
                        tone=_tone_for_state(wf.state),
                        tab="workflow",
                        sub_tab="GRAPH",
                        entity_id=wf.id,
                    )
                )
        if qt.state == "OPEN":
            next_actions.append({"label": "수주(SO) 전환", "hint": "영업 > 견적 화면에서 원클릭 수주 전환", "tab": "sales", "subTab": "QUOTE"})

    elif kind == "SO":
        so = (
            db.query(ErpSalesOrder)
            .filter((ErpSalesOrder.id == key) | (ErpSalesOrder.so_no == key))
            .first()
        )
        if not so:
            raise ValueError(f"수주서({key})를 찾을 수 없습니다.")
        header_code = so.so_no
        header_title = f"{so.partner_name} 수주 ({so.so_no})"
        if so.quote_id:
            qt = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == so.quote_id).first()
            if qt:
                steps.append(
                    _flow_step(
                        stage="견적 (Quote)",
                        code=qt.quote_no,
                        title=f"{qt.partner_name} 견적",
                        state=qt.state,
                        tone=_tone_for_state(qt.state),
                        date_str=qt.quote_date,
                        amount_krw=round(float(qt.total_supply or 0) * float(qt.exchange_rate or 1.0)),
                        tab="sales",
                        sub_tab="QUOTE",
                    )
                )
        steps.append(
            _flow_step(
                stage="수주 (SO)",
                code=so.so_no,
                title=f"{so.partner_name} · 납기 {so.due_date or '-'}",
                state=so.state,
                tone=_tone_for_state(so.state),
                date_str=so.order_date,
                amount_krw=round(float(so.total_krw or 0)),
                tab="sales",
                sub_tab="SO",
            )
        )
        if so.workflow_case_id:
            wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == so.workflow_case_id).first()
            if wf:
                steps.append(
                    _flow_step(
                        stage="여신 승인(SAL-01)",
                        code=wf.case_no,
                        title=wf.title,
                        state=wf.state,
                        tone=_tone_for_state(wf.state),
                        tab="workflow",
                        sub_tab="GRAPH",
                        entity_id=wf.id,
                    )
                )
        wos = db.query(ErpWorkOrder).filter((ErpWorkOrder.so_id == so.id) | (ErpWorkOrder.so_no == so.so_no)).all()
        for wo in wos:
            steps.append(
                _flow_step(
                    stage="작업지시 (WO)",
                    code=wo.wo_no,
                    title=f"{wo.product_name} ({wo.qty_good:g}/{wo.qty_planned:g})",
                    state=wo.state,
                    tone=_tone_for_state(wo.state),
                    date_str=wo.start_date,
                    tab="production",
                    sub_tab="WO",
                    entity_id=wo.wo_no,
                )
            )
        ship_txns = (
            db.query(ErpInvTxn)
            .filter(ErpInvTxn.ref_doc_type == "SO", ErpInvTxn.ref_doc_id.in_([so.id, so.so_no]))
            .all()
        )
        if ship_txns:
            steps.append(
                _flow_step(
                    stage="출하 (Shipment)",
                    code=ship_txns[0].txn_no,
                    title=f"출하 수불 {len(ship_txns)}건 완료",
                    state="SHIPPED",
                    tone="success",
                    date_str=ship_txns[0].txn_date,
                    tab="inventory",
                    sub_tab="TXNS",
                )
            )
        if so.linked_tx_id:
            tx = db.query(TxLedger).filter(TxLedger.tx_id == so.linked_tx_id).first()
            steps.append(
                _flow_step(
                    stage="매출전표 (Ledger)",
                    code=so.linked_tx_id,
                    title=tx.description if tx else "회계 원장 매출 확정",
                    state="POSTED",
                    tone="success",
                    date_str=so.billed_date,
                    amount_krw=round(float(so.total_krw or 0)),
                    tab="ledger",
                )
            )
        pays = db.query(ErpArPayment).filter(ErpArPayment.so_id == so.id).all()
        if pays:
            paid_sum = sum(round(float(p.amount_krw or 0)) for p in pays)
            steps.append(
                _flow_step(
                    stage="수금 (AR)",
                    code=f"{len(pays)}건",
                    title=f"누적 수금 {paid_sum:,}원 / 잔액 {max(0, round((so.total_krw or 0) - (so.paid_krw or 0))):,}원",
                    state="PAID" if (so.paid_krw or 0) >= (so.total_krw or 0) else "PARTIAL",
                    tone="success" if (so.paid_krw or 0) >= (so.total_krw or 0) else "primary",
                    date_str=pays[0].pay_date,
                    amount_krw=paid_sum,
                    tab="sales",
                    sub_tab="AR",
                )
            )
        s_rets = (
            db.query(ErpReturnOrder)
            .filter(
                ErpReturnOrder.return_kind == "SALES_RETURN",
                (ErpReturnOrder.ref_doc_id == so.id) | (ErpReturnOrder.ref_doc_no == so.so_no),
            )
            .all()
        )
        for ret in s_rets:
            steps.append(
                _flow_step(
                    stage="매출반품 (Return)",
                    code=ret.return_no,
                    title=f"{ret.item_code} {ret.qty:g}개 반품 · {ret.reason}",
                    state=ret.state,
                    tone="warning",
                    amount_krw=round(float(ret.supply_amt or 0) + float(ret.vat_amt or 0)),
                    tab="sales",
                    sub_tab="AR",
                )
            )
        as_assets = db.query(ErpAsAsset).filter(ErpAsAsset.so_no == so.so_no).all()
        for a in as_assets:
            steps.append(
                _flow_step(
                    stage="납품 시리얼 (S-BOM)",
                    code=a.serial_no,
                    title=f"{a.product_name} · {a.sbom_label}",
                    state="ACTIVE",
                    tone="primary",
                    date_str=a.shipped_date,
                    tab="as",
                    sub_tab="ASSETS",
                    entity_id=a.serial_no,
                )
            )
            for t in db.query(ErpAsTicket).filter(ErpAsTicket.serial_no == a.serial_no).all():
                steps.append(
                    _flow_step(
                        stage="AS·RMA 접수",
                        code=t.ticket_no,
                        title=f"{t.warranty_type} · {t.symptom[:45]}",
                        state=t.state,
                        tone=_tone_for_state(t.state),
                        date_str=t.received_date,
                        tab="as",
                        sub_tab="RMA",
                        entity_id=t.ticket_no,
                    )
                )
        if so.state in {"CONFIRMED", "PARTIAL_SHIPPED"}:
            next_actions.append({"label": "출하 처리", "hint": "재고 차감 및 출하 이력 기록", "tab": "sales", "subTab": "SO"})
        elif so.state == "SHIPPED":
            next_actions.append({"label": "매출확정", "hint": "tx_ledger 자동 전기 (Single Posting)", "tab": "sales", "subTab": "SO"})
        elif so.state == "BILLED":
            next_actions.append({"label": "수금 등록", "hint": "미수채권(AR) 입금 정산", "tab": "sales", "subTab": "AR"})

    elif kind == "PO":
        po = (
            db.query(ErpPurchaseOrder)
            .filter((ErpPurchaseOrder.id == key) | (ErpPurchaseOrder.po_no == key))
            .first()
        )
        if not po:
            raise ValueError(f"발주서({key})를 찾을 수 없습니다.")
        header_code = po.po_no
        header_title = f"{po.partner_name} 발주 ({po.po_no})"
        lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).all()
        pr_ids = [ln.pr_id for ln in lines if ln.pr_id]
        if pr_ids:
            for pr in db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.id.in_(pr_ids)).all():
                steps.append(
                    _flow_step(
                        stage="구매요청 (PR)",
                        code=pr.pr_no,
                        title=f"{pr.item_name} ({pr.qty:g})",
                        state=pr.state,
                        tone=_tone_for_state(pr.state),
                        date_str=pr.required_date,
                        tab="purchasing",
                        sub_tab="PR",
                    )
                )
        po_amt = round((float(po.total_supply or 0) + float(po.total_vat or 0)) * float(po.exchange_rate or 1.0))
        steps.append(
            _flow_step(
                stage="발주 (PO)",
                code=po.po_no,
                title=f"{po.partner_name} · {len(lines)}개 품목",
                state=po.state,
                tone=_tone_for_state(po.state),
                date_str=po.order_date,
                amount_krw=po_amt,
                tab="purchasing",
                sub_tab="PO",
            )
        )
        if po.workflow_case_id:
            wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == po.workflow_case_id).first()
            if wf:
                steps.append(
                    _flow_step(
                        stage="예산 승인(PUR-01)",
                        code=wf.case_no,
                        title=wf.title,
                        state=wf.state,
                        tone=_tone_for_state(wf.state),
                        tab="workflow",
                        sub_tab="GRAPH",
                        entity_id=wf.id,
                    )
                )
        gr_txns = db.query(ErpInvTxn).filter(ErpInvTxn.ref_doc_type == "PO", ErpInvTxn.ref_doc_id.in_([po.id, po.po_no])).all()
        if gr_txns:
            steps.append(
                _flow_step(
                    stage="입고 (GR)",
                    code=gr_txns[0].txn_no,
                    title=f"Lot 입고 {len(gr_txns)}건 완료",
                    state="RECEIVED",
                    tone="success",
                    date_str=gr_txns[0].txn_date,
                    tab="inventory",
                    sub_tab="LOTS",
                    entity_id=gr_txns[0].lot_no,
                )
            )
        if po.linked_tx_id:
            steps.append(
                _flow_step(
                    stage="3-Way 매칭전표",
                    code=po.linked_tx_id,
                    title="세금계산서 3-Way 대조 매입확정",
                    state="POSTED",
                    tone="success",
                    amount_krw=po_amt,
                    tab="ledger",
                )
            )
        ap_pays = db.query(ErpApPayment).filter(ErpApPayment.po_id == po.id).all()
        if ap_pays:
            ap_sum = sum(round(float(p.amount_krw or 0)) for p in ap_pays)
            steps.append(
                _flow_step(
                    stage="매입채무 지급 (AP)",
                    code=f"{len(ap_pays)}건",
                    title=f"지급 완료 {ap_sum:,}원 / 총 {po_amt:,}원",
                    state="PAID" if ap_sum >= po_amt else "PARTIAL",
                    tone="success" if ap_sum >= po_amt else "primary",
                    date_str=ap_pays[0].pay_date,
                    amount_krw=ap_sum,
                    tab="purchasing",
                    sub_tab="AP",
                )
            )
        p_rets = (
            db.query(ErpReturnOrder)
            .filter(
                ErpReturnOrder.return_kind == "PURCHASE_RETURN",
                (ErpReturnOrder.ref_doc_id == po.id) | (ErpReturnOrder.ref_doc_no == po.po_no),
            )
            .all()
        )
        for ret in p_rets:
            steps.append(
                _flow_step(
                    stage="매입반품 (Return)",
                    code=ret.return_no,
                    title=f"{ret.item_code} {ret.qty:g}개 반품 · {ret.reason}",
                    state=ret.state,
                    tone="warning",
                    amount_krw=round(float(ret.supply_amt or 0) + float(ret.vat_amt or 0)),
                    tab="purchasing",
                    sub_tab="PO",
                )
            )
        if po.state in {"ISSUED", "PARTIAL_RECEIVED"}:
            next_actions.append({"label": "입고(GR) 처리", "hint": "자재 Lot 입고 및 이동평균 원가 반영", "tab": "purchasing", "subTab": "PO"})
        elif po.state == "RECEIVED" and not po.linked_tx_id:
            next_actions.append({"label": "3-Way 매칭 확정", "hint": "발주·입고·계산서 대조 후 원장 반영", "tab": "purchasing", "subTab": "PO"})

    elif kind == "WO":
        wo = (
            db.query(ErpWorkOrder)
            .filter((ErpWorkOrder.id == key) | (ErpWorkOrder.wo_no == key))
            .first()
        )
        if not wo:
            raise ValueError(f"작업지시({key})를 찾을 수 없습니다.")
        header_code = wo.wo_no
        header_title = f"{wo.product_name} 작업지시 ({wo.wo_no})"
        if wo.so_no:
            steps.append(
                _flow_step(
                    stage="연계 수주 (SO)",
                    code=wo.so_no,
                    title="MTO 수주 수요",
                    state="LINKED",
                    tone="primary",
                    tab="sales",
                    sub_tab="SO",
                )
            )
        if wo.bom_baseline_id:
            bom = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == wo.bom_baseline_id).first()
            if bom:
                steps.append(
                    _flow_step(
                        stage="BOM 기준선",
                        code=f"{bom.view_kind} {bom.baseline_label}",
                        title=bom.product_name,
                        state=bom.state,
                        tone="success",
                        tab="engineering",
                        sub_tab="BOM",
                    )
                )
        steps.append(
            _flow_step(
                stage="작업지시 (WO)",
                code=wo.wo_no,
                title=f"계획 {wo.qty_planned:g} / 양품 {wo.qty_good:g}",
                state=wo.state,
                tone=_tone_for_state(wo.state),
                date_str=wo.start_date,
                tab="production",
                sub_tab="WO",
            )
        )
        mes_rows = db.query(ErpMesReport).filter(ErpMesReport.wo_id == wo.id).all()
        if mes_rows:
            steps.append(
                _flow_step(
                    stage="MES 공정실적",
                    code=f"{len(mes_rows)}건 보고",
                    title=f"최근 공정 {mes_rows[-1].op_name}",
                    state="REPORTED",
                    tone="primary",
                    date_str=mes_rows[-1].report_date,
                    tab="production",
                    sub_tab="WO",
                )
            )
        if wo.lot_no:
            steps.append(
                _flow_step(
                    stage="완제품 Lot",
                    code=wo.lot_no,
                    title=f"완제품 입고 {wo.qty_good:g}EA",
                    state="STORED",
                    tone="success",
                    tab="inventory",
                    sub_tab="LOTS",
                    entity_id=wo.lot_no,
                )
            )
        insp = (
            db.query(ErpQcInspection)
            .filter(ErpQcInspection.ref_doc_id.in_([wo.id, wo.wo_no]))
            .first()
        )
        if insp:
            steps.append(
                _flow_step(
                    stage=f"품질검사 ({insp.insp_type})",
                    code=insp.insp_no,
                    title=f"불량 {insp.defect_qty:g}/{insp.sample_qty:g}",
                    state=insp.result,
                    tone=_tone_for_state(insp.result),
                    date_str=insp.insp_date,
                    tab="quality",
                    sub_tab="INSP",
                )
            )

    elif kind == "RMA":
        t = (
            db.query(ErpAsTicket)
            .filter((ErpAsTicket.id == key) | (ErpAsTicket.ticket_no == key))
            .first()
        )
        if not t:
            raise ValueError(f"AS/RMA 티켓({key})을 찾을 수 없습니다.")
        header_code = t.ticket_no
        header_title = f"{t.product_name} RMA ({t.ticket_no})"
        asset = db.query(ErpAsAsset).filter(ErpAsAsset.serial_no == t.serial_no).first()
        if asset and asset.so_no:
            steps.append(
                _flow_step(
                    stage="원천 출하수주",
                    code=asset.so_no,
                    title=f"{asset.partner_name} 출하",
                    state="SHIPPED",
                    tone="success",
                    date_str=asset.shipped_date,
                    tab="sales",
                    sub_tab="SO",
                )
            )
        if asset:
            steps.append(
                _flow_step(
                    stage="시리얼 자산",
                    code=asset.serial_no,
                    title=f"S-BOM {asset.sbom_label} · 보증 ~{asset.warranty_until}",
                    state="REGISTERED",
                    tone="primary",
                    tab="as",
                    sub_tab="ASSETS",
                )
            )
        steps.append(
            _flow_step(
                stage="AS · RMA 수리",
                code=t.ticket_no,
                title=f"{t.warranty_type} · {t.symptom[:40]}",
                state=t.state,
                tone=_tone_for_state(t.state),
                date_str=t.received_date,
                amount_krw=round(float(t.total_charge_krw or 0)),
                tab="as",
                sub_tab="RMA",
            )
        )
        if t.linked_tx_id:
            steps.append(
                _flow_step(
                    stage="유상 AS 매출전표",
                    code=t.linked_tx_id,
                    title="유상 수리비 원장 반영",
                    state="POSTED",
                    tone="success",
                    amount_krw=round(float(t.total_charge_krw or 0)),
                    tab="ledger",
                )
            )
        if t.ncr_id:
            ncr = db.query(ErpNcrReport).filter(ErpNcrReport.id == t.ncr_id).first()
            if ncr:
                steps.append(
                    _flow_step(
                        stage="연계 품질 NCR",
                        code=ncr.ncr_no,
                        title=f"{ncr.severity} · {ncr.defect_desc[:40]}",
                        state=ncr.state,
                        tone=_tone_for_state(ncr.state),
                        tab="quality",
                        sub_tab="NCR",
                    )
                )

    elif kind == "NCR":
        ncr = (
            db.query(ErpNcrReport)
            .filter((ErpNcrReport.id == key) | (ErpNcrReport.ncr_no == key))
            .first()
        )
        if not ncr:
            raise ValueError(f"부적합 보고서({key})를 찾을 수 없습니다.")
        header_code = ncr.ncr_no
        header_title = f"{ncr.item_name} NCR ({ncr.ncr_no})"
        steps.append(
            _flow_step(
                stage="부적합 (NCR)",
                code=ncr.ncr_no,
                title=f"{ncr.severity} · {ncr.defect_desc[:40]}",
                state=ncr.state,
                tone=_tone_for_state(ncr.state),
                tab="quality",
                sub_tab="NCR",
            )
        )
        if ncr.capa_id:
            capa = db.query(ErpCapaAction).filter(ErpCapaAction.id == ncr.capa_id).first()
            if capa:
                steps.append(
                    _flow_step(
                        stage="시정조치 (CAPA 8D)",
                        code=capa.capa_no,
                        title=capa.title,
                        state=capa.state,
                        tone=_tone_for_state(capa.state),
                        date_str=capa.due_date,
                        tab="quality",
                        sub_tab="NCR",
                    )
                )
        if ncr.ecr_id:
            eco = db.query(ErpEcoChangeOrder).filter(ErpEcoChangeOrder.id == ncr.ecr_id).first()
            if eco:
                steps.append(
                    _flow_step(
                        stage="설계 ECR/ECO",
                        code=eco.eco_no,
                        title=eco.title,
                        state=eco.state,
                        tone=_tone_for_state(eco.state),
                        tab="engineering",
                        sub_tab="ECO",
                    )
                )
        if ncr.workflow_case_id:
            wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == ncr.workflow_case_id).first()
            if wf:
                steps.append(
                    _flow_step(
                        stage="승인 워크플로우",
                        code=wf.case_no,
                        title=wf.title,
                        state=wf.state,
                        tone=_tone_for_state(wf.state),
                        tab="workflow",
                        sub_tab="GRAPH",
                        entity_id=wf.id,
                    )
                )
    elif kind in {"ECO", "ECR", "ECN"}:
        eco = (
            db.query(ErpEcoChangeOrder)
            .filter((ErpEcoChangeOrder.id == key) | (ErpEcoChangeOrder.eco_no == key))
            .first()
        )
        if not eco:
            raise ValueError(f"설계변경 문서({key})를 찾을 수 없습니다.")
        header_code = eco.eco_no
        header_title = f"{eco.change_kind} · {eco.title}"
        if eco.from_baseline_id:
            fb = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == eco.from_baseline_id).first()
            if fb:
                steps.append(
                    _flow_step(
                        stage="변경 전 BOM",
                        code=fb.baseline_label,
                        title=f"{fb.product_item_code} ({fb.view_kind} v{fb.version})",
                        state=fb.state,
                        tone=_tone_for_state(fb.state),
                        tab="engineering",
                        sub_tab="BOM",
                    )
                )
        steps.append(
            _flow_step(
                stage=f"설계변경 ({eco.change_kind})",
                code=eco.eco_no,
                title=f"{eco.target_item_code} · 처분 {eco.disposition}",
                state=eco.state,
                tone=_tone_for_state(eco.state),
                tab="engineering",
                sub_tab="ECO",
            )
        )
        if eco.to_baseline_id:
            tb = db.query(ErpBomBaseline).filter(ErpBomBaseline.id == eco.to_baseline_id).first()
            if tb:
                steps.append(
                    _flow_step(
                        stage="변경 후 BOM",
                        code=tb.baseline_label,
                        title=f"{tb.product_item_code} ({tb.view_kind} v{tb.version})",
                        state=tb.state,
                        tone=_tone_for_state(tb.state),
                        tab="engineering",
                        sub_tab="BOM",
                    )
                )
        if eco.workflow_case_id:
            wf = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == eco.workflow_case_id).first()
            if wf:
                steps.append(
                    _flow_step(
                        stage="ECO 결재 워크플로우",
                        code=wf.case_no,
                        title=wf.title,
                        state=wf.state,
                        tone=_tone_for_state(wf.state),
                        tab="workflow",
                        sub_tab="GRAPH",
                        entity_id=wf.id,
                    )
                )
    elif kind == "SUB":
        sub = (
            db.query(ErpSubcontractOrder)
            .filter((ErpSubcontractOrder.id == key) | (ErpSubcontractOrder.sub_no == key))
            .first()
        )
        if not sub:
            raise ValueError(f"외주 발주({key})를 찾을 수 없습니다.")
        header_code = sub.sub_no
        header_title = f"{sub.partner_name} 외주가공 ({sub.sub_no})"
        steps.append(
            _flow_step(
                stage="외주가공 발주 (SUB)",
                code=sub.sub_no,
                title=f"{sub.product_name} ({sub.qty_received:g}/{sub.qty_ordered:g})",
                state=sub.state,
                tone=_tone_for_state(sub.state),
                date_str=sub.order_date,
                amount_krw=round(float(sub.total_fee_krw or 0)),
                tab="production",
                sub_tab="SUB",
            )
        )
        sub_txns = db.query(ErpInvTxn).filter(ErpInvTxn.ref_doc_type == "SUB", ErpInvTxn.ref_doc_id.in_([sub.id, sub.sub_no])).all()
        if sub_txns:
            steps.append(
                _flow_step(
                    stage="사급/입고 수불",
                    code=sub_txns[0].txn_no,
                    title=f"외주 수불 {len(sub_txns)}건",
                    state="POSTED",
                    tone="success",
                    date_str=sub_txns[0].txn_date,
                    tab="inventory",
                    sub_tab="TXNS",
                )
            )
        if sub.linked_tx_id:
            steps.append(
                _flow_step(
                    stage="임가공 매입전표",
                    code=sub.linked_tx_id,
                    title="외주 임가공비 회계 전기",
                    state="POSTED",
                    tone="success",
                    amount_krw=round(float(sub.total_fee_krw or 0)),
                    tab="ledger",
                )
            )
    else:
        raise ValueError(f"지원하지 않는 문서 유형입니다: {doc_type}")

    return {
        "docType": kind,
        "code": header_code,
        "title": header_title,
        "steps": steps,
        "nextActions": next_actions,
    }


def cancel_sales_quote(db: Session, quote_id: str) -> dict[str, Any]:
    qt = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == quote_id).first()
    if not qt:
        raise ValueError("견적서를 찾을 수 없습니다.")
    if qt.state != "OPEN":
        raise ValueError(f"현재 상태({qt.state})의 견적서는 취소할 수 없습니다.")
    qt.state = "CANCELLED"
    from app.services.workflow_service import cancel_workflow_case

    cancel_workflow_case(db, qt.workflow_case_id, f"견적 {qt.quote_no} 취소로 결재를 닫았습니다.")
    db.commit()
    return {"ok": True, "quoteNo": qt.quote_no, "state": qt.state}


def cancel_sales_order(db: Session, so_id: str) -> dict[str, Any]:
    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
    if not so:
        raise ValueError("수주서를 찾을 수 없습니다.")
    if so.state in {"SHIPPED", "BILLED", "CLOSED", "CANCELLED"}:
        raise ValueError(f"현재 상태({so.state})의 수주는 취소할 수 없습니다.")
    lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
    if any(float(ln.qty_shipped or 0) > 0 for ln in lines):
        raise ValueError("이미 출하된 수량이 있는 수주는 취소할 수 없습니다.")
    if float(so.paid_krw or 0) > 0 or so.linked_tx_id:
        raise ValueError("이미 매출확정 또는 수금 이력이 있는 수주는 취소할 수 없습니다.")
    from app.models import ErpPurchaseRequest, ErpSalesQuote, ErpWorkOrder
    from app.services.workflow_service import cancel_workflow_case

    # 진행 중인 작업지시가 있으면 취소할 수 없다. 착수 전 작업지시와 미발주 구매요청은 함께 취소한다
    wos = db.query(ErpWorkOrder).filter(ErpWorkOrder.so_id == so.id, ErpWorkOrder.state.notin_(["CANCELLED"])).all()
    running = [w for w in wos if w.state not in {"PLANNED", "RELEASED"} or bool(getattr(w, "materials_issued", False))]
    if running:
        raise ValueError(f"진행 중인 작업지시({running[0].wo_no})가 있어 수주를 취소할 수 없습니다. 작업지시를 먼저 정리하세요.")
    for w in wos:
        w.state = "CANCELLED"
    for pr in db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.so_id == so.id, ErpPurchaseRequest.state == "OPEN").all():
        pr.state = "CANCELLED"
    if so.quote_id:
        qt = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == so.quote_id).first()
        if qt and qt.state == "CONVERTED":
            qt.state = "OPEN"
    cancel_workflow_case(db, so.workflow_case_id, f"수주 {so.so_no} 취소로 결재를 닫았습니다.")
    so.state = "CANCELLED"
    db.commit()
    return {"ok": True, "soNo": so.so_no, "state": so.state}


def cancel_purchase_order(db: Session, po_id: str) -> dict[str, Any]:
    po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_id).first()
    if not po:
        raise ValueError("발주서를 찾을 수 없습니다.")
    if po.state in {"RECEIVED", "MATCHED", "CLOSED", "CANCELLED"}:
        raise ValueError(f"현재 상태({po.state})의 발주는 취소할 수 없습니다.")
    lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.po_id == po.id).all()
    if any(float(ln.qty_received or 0) > 0 for ln in lines):
        raise ValueError("이미 입고 처리된 수량이 있는 발주는 취소할 수 없습니다.")
    if po.linked_tx_id:
        raise ValueError("이미 3-Way 매칭 전표가 생성된 발주는 취소할 수 없습니다.")
    from app.models import ErpPurchaseRequest
    from app.services.workflow_service import cancel_workflow_case

    for ln in lines:
        if ln.pr_id:
            pr = db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.id == ln.pr_id).first()
            if pr and pr.state == "ORDERED":
                pr.state = "OPEN"
    cancel_workflow_case(db, po.workflow_case_id, f"발주 {po.po_no} 취소로 결재를 닫았습니다.")
    po.state = "CANCELLED"
    db.commit()
    return {"ok": True, "poNo": po.po_no, "state": po.state}


def cancel_work_order(db: Session, wo_id: str) -> dict[str, Any]:
    wo = db.query(ErpWorkOrder).filter(ErpWorkOrder.id == wo_id).first()
    if not wo:
        raise ValueError("작업지시를 찾을 수 없습니다.")
    if wo.state in {"COMPLETED", "CANCELLED"}:
        raise ValueError(f"현재 상태({wo.state})의 작업지시는 취소할 수 없습니다.")
    if wo.materials_issued:
        raise ValueError("이미 자재가 불출된 작업지시는 취소할 수 없습니다.")
    wo.state = "CANCELLED"
    db.commit()
    return {"ok": True, "woNo": wo.wo_no, "state": wo.state}
