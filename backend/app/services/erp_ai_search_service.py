"""Enterprise global ERP search (RBAC-filtered) & 360° cross-module JeolseAI intelligence engine."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    ErpApPayment,
    ErpAsAsset,
    ErpAsPmSchedule,
    ErpAsTicket,
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpCalibrationGauge,
    ErpCapaAction,
    ErpCurrencyRate,
    ErpCustomerPriceList,
    ErpEcoChangeOrder,
    ErpFixedAsset,
    ErpItem,
    ErpNcrReport,
    ErpPartner,
    ErpPeriodLock,
    ErpPlmSyncOutbox,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpQcInspection,
    ErpQcSpec,
    ErpReturnOrder,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesQuote,
    ErpStockCount,
    ErpStockLot,
    ErpSubcontractOrder,
    ErpVendorPriceList,
    ErpWarehouseTransferOrder,
    ErpWorkOrder,
    ErpWorkflowBlueprint,
    ErpWorkflowCase,
    GrantMatched,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.auth_service import resolve_access_level
from app.services.erp_crud_service import build_erp_data_alerts
from app.services.workflow_service import evaluate_case_detail

DOC_CODE_RE = re.compile(
    r"\b(SO|QT|PO|PR|WO|ECO|ECR|ECN|NCR|CAPA|RMA|SN|LOT|WF|PRD|RAW|SEMI|ASM|SVC|PKG|CUS|SUP|PTN|ITM|INV|WTR|CON|TX|INSP|RET|CNT|SUB|FA|PM|GAUGE|SPEC|EMP|PRJ|EXP|DSP)[-_][A-Za-z0-9_-]+\b",
    re.IGNORECASE,
)

STOPWORDS = {
    "현재",
    "전체",
    "조회",
    "검색",
    "찾아줘",
    "알려줘",
    "분석해줘",
    "요약해줘",
    "설명해줘",
    "정리해줘",
    "보여줘",
    "어디",
    "얼마",
    "어떻게",
    "있는지",
    "관련",
    "내역",
    "이력",
    "전부",
    "실제",
    "이번",
    "다음",
    "기준",
    "현황",
    "오늘",
    "브리핑",
}

FOLLOWUP_ANAPHORA_MARKERS = (
    "그 거래처",
    "해당 거래처",
    "그 고객",
    "그 공급사",
    "그 회사",
    "그 업체",
    "그 품목",
    "해당 품목",
    "그 제품",
    "그 자재",
    "그 부품",
    "그 직원",
    "해당 직원",
    "그 사람",
    "방금",
    "위에서",
    "앞서",
    "거기",
    "이어서",
    "추가로",
    "더 자세히",
)


def _norm_entity_name(val: str) -> str:
    s = str(val or "").strip().lower()
    for token in ("(주)", "㈜", "주식회사", "(유)", "유한회사", " ", "\t", "\n", "-", "."):
        s = s.replace(token, "")
    return s


def _extract_tokens(query: str) -> tuple[list[str], list[str]]:
    raw = (query or "").strip()
    if not raw:
        return [], []
    doc_codes = [m.group(0).upper() for m in DOC_CODE_RE.finditer(raw)]
    words: list[str] = []
    for tok in re.split(r"[\s,./?~!;:\"'()\[\]]+", raw):
        t = tok.strip()
        if len(t) < 2:
            continue
        for suf in ("을", "를", "이", "가", "은", "는", "에", "의", "로", "으로", "와", "과"):
            if len(t) > 2 and t.endswith(suf):
                t = t[: -len(suf)]
                break
        tl = t.lower()
        if len(tl) >= 2 and tl not in STOPWORDS and tl not in words:
            words.append(tl)
    return doc_codes, words


def _match_score(tokens: list[str], codes: list[str], *haystacks: Any) -> int:
    joined = " ".join(str(h or "") for h in haystacks).lower()
    if not joined.strip():
        return 0
    score = 0
    for c in codes:
        cl = c.lower()
        if cl == str(haystacks[0] or "").lower():
            score += 120
        elif cl in joined:
            score += 75
    for tok in tokens:
        if tok in joined:
            score += 20 if len(tok) >= 3 else 10
    return score


def _make_item(
    *,
    rec_id: str,
    domain: str,
    domain_label: str,
    code: str,
    title: str,
    subtitle: str,
    badge: str,
    badge_tone: str,
    tab: str,
    sub_tab: str = "",
    entity_id: str = "",
    action_label: str = "",
    score: int = 1,
) -> dict[str, Any]:
    return {
        "id": rec_id,
        "domain": domain,
        "domainLabel": domain_label,
        "code": code,
        "title": title,
        "subtitle": subtitle,
        "badge": badge,
        "badgeTone": badge_tone,
        "score": score,
        "action": {
            "tab": tab,
            "subTab": sub_tab,
            "entityId": entity_id or code,
            "label": action_label or f"{code} 열기",
        },
    }


def _can_view_all_expenses(db: Session, user: User | None) -> bool:
    if user is None:
        return True
    from app.services.auth_service import resolve_access_level, user_has_permission

    return (
        resolve_access_level(db, user) == "ADMIN"
        or user_has_permission(db, user, "ledger_edit")
        or user_has_permission(db, user, "payroll_edit")
    )


def global_erp_search(
    db: Session,
    user: User,
    query: str,
    allowed_domains: set[str],
    limit: int = 25,
) -> dict[str, Any]:
    doc_codes, tokens = _extract_tokens(query)
    q_empty = not doc_codes and not tokens
    results: list[dict[str, Any]] = []

    if "workflow" in allowed_domains:
        from app.services.workflow_service import evaluate_case_detail as _wf_detail, is_workflow_case_visible

        wf_admin = resolve_access_level(db, user) == "ADMIN"
        cases = db.query(ErpWorkflowCase).order_by(ErpWorkflowCase.updated_at.desc()).limit(80).all()
        for c in cases:
            if not wf_admin and not is_workflow_case_visible(_wf_detail(db, c), user, is_admin=False):
                continue
            sc = 15 if q_empty and c.state in {"ACTIVE", "REWORK"} else _match_score(tokens, doc_codes, c.case_no, c.title, c.blueprint_code, c.state, c.external_case_id)
            if sc > 0:
                tone = "error" if c.state == "REWORK" else "success" if c.state == "SUCCEEDED" else "primary"
                results.append(
                    _make_item(
                        rec_id=c.id,
                        domain="workflow",
                        domain_label="워크플로우",
                        code=c.case_no,
                        title=c.title,
                        subtitle=f"{c.blueprint_code} · Cycle #{c.cycle} · 기안 {c.author_name}",
                        badge=c.state,
                        badge_tone=tone,
                        tab="workflow",
                        sub_tab="GRAPH",
                        entity_id=c.id,
                        action_label=f"{c.case_no} 그래프 열기",
                        score=sc,
                    )
                )
        if not q_empty:
            for bp in db.query(ErpWorkflowBlueprint).all():
                sc = _match_score(tokens, doc_codes, bp.blueprint_code, bp.name, bp.category, bp.description)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=bp.id,
                            domain="workflow",
                            domain_label="Workflow 편집기",
                            code=bp.blueprint_code,
                            title=bp.name,
                            subtitle=bp.description[:90],
                            badge=f"v{bp.version} {bp.state}",
                            badge_tone="primary",
                            tab="workflow",
                            sub_tab="STUDIO",
                            entity_id=bp.id,
                            action_label=f"{bp.blueprint_code} 편집기 열기",
                            score=sc,
                        )
                    )

    if "sales" in allowed_domains:
        for so in db.query(ErpSalesOrder).order_by(ErpSalesOrder.created_at.desc()).limit(80).all():
            sc = 12 if q_empty and so.state != "CLOSED" else _match_score(tokens, doc_codes, so.so_no, so.partner_code, so.partner_name, so.state, so.note)
            if sc > 0:
                unpaid = max(0, int((so.total_krw or 0) - (so.paid_krw or 0)))
                results.append(
                    _make_item(
                        rec_id=so.id,
                        domain="sales",
                        domain_label="영업·수주",
                        code=so.so_no,
                        title=f"{so.partner_name} 수주",
                        subtitle=f"합계 {int(so.total_krw or 0):,}원 · 미수 {unpaid:,}원 · 납기 {so.due_date or '-'}",
                        badge=so.state,
                        badge_tone="warning" if unpaid > 0 else "success",
                        tab="sales",
                        sub_tab="SO",
                        entity_id=so.so_no,
                        action_label=f"{so.so_no} 수주 보기",
                        score=sc,
                    )
                )
        for cp in db.query(ErpCustomerPriceList).limit(50).all():
            sc = _match_score(tokens, doc_codes, cp.partner_code, cp.partner_name, cp.item_code, cp.item_name, "계약단가", "고객단가")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=cp.id,
                        domain="sales",
                        domain_label="고객 계약단가표",
                        code=f"{cp.partner_code}-{cp.item_code}",
                        title=f"{cp.partner_name} · {cp.item_name}",
                        subtitle=f"단가 {cp.unit_price:,.2f} {cp.currency} · 유효 ~{cp.valid_until}",
                        badge=cp.currency,
                        badge_tone="primary",
                        tab="sales",
                        sub_tab="PRICES",
                        entity_id=cp.item_code,
                        action_label="계약단가표 보기",
                        score=sc,
                    )
                )
        for qt in db.query(ErpSalesQuote).order_by(ErpSalesQuote.created_at.desc()).limit(40).all():
            sc = _match_score(tokens, doc_codes, qt.quote_no, qt.partner_code, qt.partner_name, qt.state, qt.note)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=qt.id,
                        domain="sales",
                        domain_label="영업·견적",
                        code=qt.quote_no,
                        title=f"{qt.partner_name} 견적",
                        subtitle=f"공급가 {int(qt.total_supply or 0):,}원 · 마진 {qt.margin_pct:.1f}%",
                        badge=qt.state,
                        badge_tone="primary",
                        tab="sales",
                        sub_tab="QUOTE",
                        entity_id=qt.quote_no,
                        action_label=f"{qt.quote_no} 견적 보기",
                        score=sc,
                    )
                )
        if not q_empty:
            for ret in db.query(ErpReturnOrder).filter(ErpReturnOrder.return_kind == "SALES_RETURN").all():
                sc = _match_score(tokens, doc_codes, ret.return_no, ret.ref_doc_no, ret.partner_name, ret.item_code, ret.item_name, ret.reason)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=ret.id,
                            domain="sales",
                            domain_label="영업·매출반품",
                            code=ret.return_no,
                            title=f"{ret.partner_name} 반품 ({ret.item_code})",
                            subtitle=f"수량 {ret.qty:g} · 공급가 {int(ret.supply_amt or 0):,}원 · {ret.reason}",
                            badge=ret.state,
                            badge_tone="warning",
                            tab="sales",
                            sub_tab="SO",
                            entity_id=ret.return_no,
                            action_label=f"{ret.return_no} 반품 내역",
                            score=sc,
                        )
                    )

    if "purchasing" in allowed_domains:
        for po in db.query(ErpPurchaseOrder).order_by(ErpPurchaseOrder.created_at.desc()).limit(80).all():
            sc = 11 if q_empty and po.state not in {"CLOSED", "MATCHED"} else _match_score(tokens, doc_codes, po.po_no, po.partner_code, po.partner_name, po.state, po.note)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=po.id,
                        domain="purchasing",
                        domain_label="구매·발주",
                        code=po.po_no,
                        title=f"{po.partner_name} 발주",
                        subtitle=f"공급가 {int(po.total_supply or 0):,}원 {po.currency} · 입고예정 {po.expected_date or '-'}",
                        badge=po.state,
                        badge_tone="warning" if po.state == "ISSUED" else "primary",
                        tab="purchasing",
                        sub_tab="PO",
                        entity_id=po.po_no,
                        action_label=f"{po.po_no} 발주 보기",
                        score=sc,
                    )
                )
        if not q_empty:
            for pr in db.query(ErpPurchaseRequest).order_by(ErpPurchaseRequest.created_at.desc()).limit(50).all():
                sc = _match_score(tokens, doc_codes, pr.pr_no, pr.item_code, pr.item_name, pr.reason)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=pr.id,
                            domain="purchasing",
                            domain_label="구매요청(PR)",
                            code=pr.pr_no,
                            title=f"{pr.item_name} ({pr.item_code})",
                            subtitle=f"수량 {pr.qty:g} · 필요일 {pr.required_date or '-'} · {pr.reason}",
                            badge=pr.state,
                            badge_tone="primary",
                            tab="purchasing",
                            sub_tab="PR",
                            entity_id=pr.pr_no,
                            action_label=f"{pr.pr_no} 구매요청",
                            score=sc,
                        )
                    )
            for ret in db.query(ErpReturnOrder).filter(ErpReturnOrder.return_kind == "PURCHASE_RETURN").all():
                sc = _match_score(tokens, doc_codes, ret.return_no, ret.ref_doc_no, ret.partner_name, ret.item_code, ret.item_name, ret.reason)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=ret.id,
                            domain="purchasing",
                            domain_label="구매·매입반품",
                            code=ret.return_no,
                            title=f"{ret.partner_name} 매입반품 ({ret.item_code})",
                            subtitle=f"수량 {ret.qty:g} · 금액 {int(ret.supply_amt or 0):,}원 · {ret.reason}",
                            badge=ret.state,
                            badge_tone="warning",
                            tab="purchasing",
                            sub_tab="PO",
                            entity_id=ret.return_no,
                            action_label=f"{ret.return_no} 매입반품",
                            score=sc,
                        )
                    )
            for vp in db.query(ErpVendorPriceList).all():
                sc = _match_score(tokens, doc_codes, vp.partner_code, vp.partner_name, vp.item_code, vp.item_name, "단가표", "계약단가")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=vp.id,
                            domain="purchasing",
                            domain_label="공급사 계약단가",
                            code=f"{vp.partner_code}/{vp.item_code}",
                            title=f"{vp.partner_name} · {vp.item_name}",
                            subtitle=f"단가 {int(vp.unit_price or 0):,} {vp.currency} · MOQ {vp.moq:g} · L/T {vp.lead_time_days}일",
                            badge=f"~{vp.valid_until}",
                            badge_tone="primary",
                            tab="purchasing",
                            sub_tab="VENDOR",
                            entity_id=vp.id,
                            action_label=f"{vp.item_code} 단가표 보기",
                            score=sc,
                        )
                    )

    if "inventory" in allowed_domains:
        for lot in db.query(ErpStockLot).limit(100).all():
            avail = float(lot.qty_on_hand or 0) - float(lot.qty_reserved or 0)
            sc = 9 if q_empty and avail <= 5 else _match_score(tokens, doc_codes, lot.lot_no, lot.item_code, lot.warehouse_code, lot.serial_no)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=lot.id,
                        domain="inventory",
                        domain_label="자재·Lot 재고",
                        code=lot.lot_no,
                        title=f"{lot.item_code} · 창고 {lot.warehouse_code}",
                        subtitle=f"재고 {lot.qty_on_hand:g} (가용 {avail:g}) · 단가 {int(lot.unit_cost or 0):,}원",
                        badge=f"가용 {avail:g}",
                        badge_tone="warning" if avail <= 0 else "success",
                        tab="inventory",
                        sub_tab="LOTS",
                        entity_id=lot.lot_no,
                        action_label=f"{lot.lot_no} Lot 추적",
                        score=sc,
                    )
                )
        if not q_empty:
            for cnt in db.query(ErpStockCount).order_by(ErpStockCount.created_at.desc()).limit(40).all():
                sc = _match_score(tokens, doc_codes, cnt.count_no, cnt.item_code, cnt.item_name, cnt.warehouse_code, cnt.lot_no, "재고실사", "실사")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=cnt.id,
                            domain="inventory",
                            domain_label="재고실사",
                            code=cnt.count_no,
                            title=f"{cnt.item_name} ({cnt.warehouse_code})",
                            subtitle=f"장부 {cnt.book_qty:g} vs 실사 {cnt.counted_qty:g} (차이 {cnt.diff_qty:+g})",
                            badge=cnt.state,
                            badge_tone="warning" if cnt.diff_qty != 0 else "success",
                            tab="inventory",
                            sub_tab="COUNT",
                            entity_id=cnt.count_no,
                            action_label=f"{cnt.count_no} 실사 보기",
                            score=sc,
                        )
                    )

    if "production" in allowed_domains:
        for wo in db.query(ErpWorkOrder).order_by(ErpWorkOrder.created_at.desc()).limit(80).all():
            sc = 11 if q_empty and wo.state in {"PLANNED", "RELEASED", "IN_PROGRESS"} else _match_score(tokens, doc_codes, wo.wo_no, wo.product_item_code, wo.product_name, wo.so_no, wo.lot_no, wo.state)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=wo.id,
                        domain="production",
                        domain_label="생산·작업지시",
                        code=wo.wo_no,
                        title=f"{wo.product_name} ({wo.product_item_code})",
                        subtitle=f"계획 {wo.qty_planned:g} / 양품 {wo.qty_good:g} · 납기 {wo.due_date or '-'}",
                        badge=wo.state,
                        badge_tone="success" if wo.state == "COMPLETED" else "primary",
                        tab="production",
                        sub_tab="WO",
                        entity_id=wo.wo_no,
                        action_label=f"{wo.wo_no} 작업지시",
                        score=sc,
                    )
                )
        if not q_empty:
            for sub in db.query(ErpSubcontractOrder).order_by(ErpSubcontractOrder.created_at.desc()).limit(40).all():
                sc = _match_score(tokens, doc_codes, sub.sub_no, sub.partner_name, sub.product_item_code, sub.product_name, "외주", "임가공")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=sub.id,
                            domain="production",
                            domain_label="외주·임가공",
                            code=sub.sub_no,
                            title=f"{sub.partner_name} · {sub.product_name}",
                            subtitle=f"발주 {sub.qty_ordered:g} / 입고 {sub.qty_received:g} · 임가공비 {int(sub.total_fee_krw or 0):,}원",
                            badge=sub.state,
                            badge_tone="warning" if sub.state != "COMPLETED" else "success",
                            tab="production",
                            sub_tab="SUB",
                            entity_id=sub.sub_no,
                            action_label=f"{sub.sub_no} 외주 보기",
                            score=sc,
                        )
                    )

    if "engineering" in allowed_domains:
        for eco in db.query(ErpEcoChangeOrder).order_by(ErpEcoChangeOrder.created_at.desc()).limit(60).all():
            sc = 12 if q_empty and eco.state != "RELEASED" else _match_score(tokens, doc_codes, eco.eco_no, eco.title, eco.target_item_code, eco.change_kind, eco.reason)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=eco.id,
                        domain="engineering",
                        domain_label="설계변경(ECO/ECR)",
                        code=eco.eco_no,
                        title=eco.title,
                        subtitle=f"{eco.change_kind} · 품목 {eco.target_item_code} · 원가차이 {int(eco.est_cost_delta_krw or 0):+,}원",
                        badge=eco.state,
                        badge_tone="warning" if eco.state != "RELEASED" else "success",
                        tab="engineering",
                        sub_tab="ECO",
                        entity_id=eco.eco_no,
                        action_label=f"{eco.eco_no} 설계변경 보기",
                        score=sc,
                    )
                )
        if not q_empty:
            for base in db.query(ErpBomBaseline).order_by(ErpBomBaseline.created_at.desc()).limit(60).all():
                sc = _match_score(tokens, doc_codes, base.product_item_code, base.product_name, base.view_kind, base.baseline_label)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=base.id,
                            domain="engineering",
                            domain_label="설계·BOM",
                            code=f"{base.product_item_code} ({base.view_kind})",
                            title=f"{base.product_name} {base.baseline_label}",
                            subtitle=f"{base.view_kind} · Variant {base.variant_key}",
                            badge=base.state,
                            badge_tone="primary",
                            tab="engineering",
                            sub_tab="BOM",
                            entity_id=base.id,
                            action_label=f"{base.product_item_code} BOM 열기",
                            score=sc,
                        )
                    )
            for ob in db.query(ErpPlmSyncOutbox).order_by(ErpPlmSyncOutbox.created_at.desc()).limit(30).all():
                sc = _match_score(tokens, doc_codes, ob.event_type, ob.entity_id, ob.direction, ob.state, "plm", "테크멘토", "outbox")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=ob.id,
                            domain="engineering",
                            domain_label="PLM 연계 Outbox",
                            code=ob.entity_id or ob.event_type,
                            title=f"[{ob.direction}] {ob.event_type}",
                            subtitle=f"상태 {ob.state} · 시도 {ob.attempts}회",
                            badge=ob.state,
                            badge_tone="warning" if ob.state in {"PENDING", "FAILED"} else "success",
                            tab="engineering",
                            sub_tab="BOM",
                            entity_id=ob.id,
                            action_label="설계·PLM 연계 보기",
                            score=sc,
                        )
                    )

    if "quality" in allowed_domains:
        for ncr in db.query(ErpNcrReport).order_by(ErpNcrReport.created_at.desc()).limit(60).all():
            sc = 12 if q_empty and ncr.state == "OPEN" else _match_score(tokens, doc_codes, ncr.ncr_no, ncr.item_code, ncr.item_name, ncr.defect_desc, ncr.source_ref)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=ncr.id,
                        domain="quality",
                        domain_label="품질·NCR",
                        code=ncr.ncr_no,
                        title=f"{ncr.item_name} ({ncr.severity})",
                        subtitle=f"원천 {ncr.source_ref or ncr.source_type} · {(ncr.defect_desc or '')[:70]}",
                        badge=ncr.state,
                        badge_tone="error" if ncr.state == "OPEN" else "success",
                        tab="quality",
                        sub_tab="NCR",
                        entity_id=ncr.ncr_no,
                        action_label=f"{ncr.ncr_no} NCR 열기",
                        score=sc,
                    )
                )
        if not q_empty:
            for capa in db.query(ErpCapaAction).order_by(ErpCapaAction.created_at.desc()).limit(40).all():
                sc = _match_score(tokens, doc_codes, capa.capa_no, capa.ncr_no, capa.title, capa.root_cause_d4)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=capa.id,
                            domain="quality",
                            domain_label="품질·CAPA 8D",
                            code=capa.capa_no,
                            title=capa.title,
                            subtitle=f"연계 NCR {capa.ncr_no or '-'} · 담당 {capa.owner_name}",
                            badge=capa.state,
                            badge_tone="warning" if capa.state == "OPEN" else "success",
                            tab="quality",
                            sub_tab="NCR",
                            entity_id=capa.capa_no,
                            action_label=f"{capa.capa_no} CAPA",
                            score=sc,
                        )
                    )
            for insp in db.query(ErpQcInspection).order_by(ErpQcInspection.created_at.desc()).limit(40).all():
                sc = _match_score(tokens, doc_codes, insp.insp_no, insp.item_code, insp.item_name, insp.lot_no, insp.insp_type)
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=insp.id,
                            domain="quality",
                            domain_label="품질검사",
                            code=insp.insp_no,
                            title=f"[{insp.insp_type}] {insp.item_name}",
                            subtitle=f"Lot {insp.lot_no or '-'} · 불량 {insp.defect_qty:g}/{insp.sample_qty:g}",
                            badge=insp.result,
                            badge_tone="error" if insp.result != "PASS" else "success",
                            tab="quality",
                            sub_tab="INSP",
                            entity_id=insp.insp_no,
                            action_label=f"{insp.insp_no} 성적서",
                            score=sc,
                        )
                    )
            for g in db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.is_active.is_(True)).all():
                sc = _match_score(tokens, doc_codes, g.gauge_code, g.name, g.location, g.cert_no, "계측기", "검교정")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=g.id,
                            domain="quality",
                            domain_label="품질·계측기 검교정",
                            code=g.gauge_code,
                            title=g.name,
                            subtitle=f"위치 {g.location or '-'} · 차기교정 {g.next_due_date} · 성적서 {g.cert_no or '-'}",
                            badge=g.next_due_date,
                            badge_tone="warning" if g.next_due_date and g.next_due_date < date.today().isoformat() else "success",
                            tab="quality",
                            sub_tab="GAUGE",
                            entity_id=g.gauge_code,
                            action_label=f"{g.gauge_code} 계측기 보기",
                            score=sc,
                        )
                    )

    if "as" in allowed_domains:
        for t in db.query(ErpAsTicket).order_by(ErpAsTicket.created_at.desc()).limit(60).all():
            sc = 11 if q_empty and t.state != "CLOSED" else _match_score(tokens, doc_codes, t.ticket_no, t.serial_no, t.product_item_code, t.partner_name, t.symptom)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=t.id,
                        domain="as",
                        domain_label="AS·RMA 클레임",
                        code=t.ticket_no,
                        title=f"{t.product_name} ({t.serial_no})",
                        subtitle=f"{t.partner_name} · {t.warranty_type} · {(t.symptom or '')[:60]}",
                        badge=t.state,
                        badge_tone="warning" if t.state != "CLOSED" else "success",
                        tab="as",
                        sub_tab="RMA",
                        entity_id=t.ticket_no,
                        action_label=f"{t.ticket_no} RMA 보기",
                        score=sc,
                    )
                )
        for a in db.query(ErpAsAsset).limit(80).all():
            sc = _match_score(tokens, doc_codes, a.serial_no, a.product_item_code, a.product_name, a.partner_name, a.so_no)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=a.id,
                        domain="as",
                        domain_label="AS·시리얼 자산",
                        code=a.serial_no,
                        title=f"{a.product_name} ({a.product_item_code})",
                        subtitle=f"고객 {a.partner_name} · 출하 {a.shipped_date} · 보증 ~{a.warranty_until}",
                        badge=a.so_no or "ASSET",
                        badge_tone="primary",
                        tab="as",
                        sub_tab="ASSETS",
                        entity_id=a.serial_no,
                        action_label=f"{a.serial_no} 시리얼 이력",
                        score=sc,
                    )
                )
        for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.is_active.is_(True)).limit(50).all():
            sc = _match_score(tokens, doc_codes, pm.pm_no, pm.serial_no, pm.product_item_code, pm.title, "정기점검", "pm")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=pm.id,
                        domain="as",
                        domain_label="AS·정기점검",
                        code=pm.pm_no,
                        title=f"{pm.serial_no} · {pm.title}",
                        subtitle=f"주기 {pm.cycle_days}일 · 예정일 {pm.next_due_date}",
                        badge=pm.next_due_date,
                        badge_tone="warning" if pm.next_due_date and pm.next_due_date < date.today().isoformat() else "success",
                        tab="as",
                        sub_tab="PM",
                        entity_id=pm.pm_no,
                        action_label=f"{pm.pm_no} 점검 보기",
                        score=sc,
                    )
                )

    if "inventory" in allowed_domains and not q_empty:
        for wtr in db.query(ErpWarehouseTransferOrder).order_by(ErpWarehouseTransferOrder.created_at.desc()).limit(50).all():
            sc = _match_score(tokens, doc_codes, wtr.transfer_no, wtr.item_code, wtr.item_name, wtr.from_warehouse_code, wtr.to_warehouse_code, "창고이동")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=wtr.id,
                        domain="inventory",
                        domain_label="재고·창고이동",
                        code=wtr.transfer_no,
                        title=f"{wtr.item_name} ({wtr.from_warehouse_code} → {wtr.to_warehouse_code})",
                        subtitle=f"수량 {wtr.qty:g} · Lot {wtr.lot_no} · 상태 {wtr.state}",
                        badge=wtr.state,
                        badge_tone="warning" if wtr.state == "REQUESTED" else "success",
                        tab="inventory",
                        sub_tab="TRANSFER_WMS",
                        entity_id=wtr.transfer_no,
                        action_label=f"{wtr.transfer_no} 이동 보기",
                        score=sc,
                    )
                )

    if "quality" in allowed_domains and not q_empty:
        for sp in db.query(ErpQcSpec).limit(50).all():
            sc = _match_score(tokens, doc_codes, sp.spec_code, sp.item_code, sp.item_name, sp.check_item, "검사기준", "cpk")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=sp.id,
                        domain="quality",
                        domain_label="품질·검사기준",
                        code=sp.spec_code,
                        title=f"{sp.item_name} · {sp.check_item}",
                        subtitle=f"LSL {sp.lsl} ~ USL {sp.usl} {sp.unit}",
                        badge=sp.item_code,
                        badge_tone="primary",
                        tab="quality",
                        sub_tab="SPC",
                        entity_id=sp.spec_code,
                        action_label=f"{sp.spec_code} 규격",
                        score=sc,
                    )
                )

    if "mdm" in allowed_domains:
        for it in db.query(ErpItem).filter(ErpItem.is_active.is_(True)).limit(100).all():
            sc = _match_score(tokens, doc_codes, it.item_code, it.name, it.item_type, it.spec)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=str(it.id),
                        domain="mdm",
                        domain_label="품목 마스터",
                        code=it.item_code,
                        title=it.name,
                        subtitle=f"{it.item_type} · 표준원가 {int(it.standard_cost or 0):,}원 · 안전재고 {it.safety_stock:g}",
                        badge=it.rev_label,
                        badge_tone="primary",
                        tab="mdm",
                        sub_tab="ITEMS",
                        entity_id=it.item_code,
                        action_label=f"{it.item_code} 품목 보기",
                        score=sc,
                    )
                )
        for pt in db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).limit(80).all():
            sc = _match_score(tokens, doc_codes, pt.partner_code, pt.name, pt.biz_no, pt.partner_type)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=str(pt.id),
                        domain="mdm",
                        domain_label="거래처 마스터",
                        code=pt.partner_code,
                        title=pt.name,
                        subtitle=f"{pt.partner_type} · {pt.payment_terms} · 여신한도 {int(pt.credit_limit or 0):,}원",
                        badge=pt.currency,
                        badge_tone="primary",
                        tab="mdm",
                        sub_tab="PARTNERS",
                        entity_id=pt.partner_code,
                        action_label=f"{pt.name} 거래처",
                        score=sc,
                    )
                )
        if not q_empty:
            for fa in db.query(ErpFixedAsset).all():
                sc = _match_score(tokens, doc_codes, fa.asset_code, fa.name, fa.category, fa.location, "고정자산", "감가상각")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=fa.id,
                            domain="mdm",
                            domain_label="고정자산",
                            code=fa.asset_code,
                            title=fa.name,
                            subtitle=f"{fa.category} · 취득가 {int(fa.acquisition_cost_krw or 0):,}원 · 위치 {fa.location or '-'}",
                            badge=fa.status,
                            badge_tone="primary",
                            tab="mdm",
                            sub_tab="ASSETS",
                            entity_id=fa.asset_code,
                            action_label=f"{fa.asset_code} 고정자산",
                            score=sc,
                        )
                    )
            for pl in db.query(ErpPeriodLock).order_by(ErpPeriodLock.period_ym.desc()).all():
                sc = _match_score(tokens, doc_codes, pl.period_ym, pl.note, "월마감", "잠금", "마감")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=pl.period_ym,
                            domain="mdm",
                            domain_label="월마감 기간잠금",
                            code=pl.period_ym,
                            title=f"{pl.period_ym} 기간 잠금",
                            subtitle=f"처리자 {pl.locked_by or '-'} · {pl.note or '전기·입출고 통제'}",
                            badge="LOCKED" if pl.locked else "OPEN",
                            badge_tone="error" if pl.locked else "success",
                            tab="mdm",
                            sub_tab="PERIOD",
                            entity_id=pl.period_ym,
                            action_label="월마감·환율 관리",
                            score=sc,
                        )
                    )
            for fx in db.query(ErpCurrencyRate).all():
                sc = _match_score(tokens, doc_codes, fx.currency, "환율", "외화", "달러", "유로", "엔화")
                if sc > 0:
                    results.append(
                        _make_item(
                            rec_id=fx.currency,
                            domain="mdm",
                            domain_label="기준환율",
                            code=fx.currency,
                            title=f"{fx.currency} / KRW 기준환율",
                            subtitle=f"1 {fx.currency} = {fx.krw_rate:,.2f}원 (기준일 {fx.effective_date})",
                            badge=f"{fx.krw_rate:,.1f}원",
                            badge_tone="primary",
                            tab="mdm",
                            sub_tab="PERIOD",
                            entity_id=fx.currency,
                            action_label="환율 설정 열기",
                            score=sc,
                        )
                    )

    if "ledger" in allowed_domains and not q_empty:
        for tx in db.query(TxLedger).order_by(TxLedger.tx_date.desc()).limit(150).all():
            sc = _match_score(tokens, doc_codes, tx.tx_id, tx.vendor, tx.description, tx.account_code, tx.tx_type)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=tx.tx_id,
                        domain="ledger",
                        domain_label="회계 전표",
                        code=tx.tx_id,
                        title=f"{tx.vendor} · {tx.account_code}",
                        subtitle=f"{tx.tx_date} · {tx.tx_type} · 공급가 {int(tx.supply_amt or 0):,}원 · {tx.description[:50]}",
                        badge="확정" if tx.confirmed == "Y" else "미확정",
                        badge_tone="success" if tx.confirmed == "Y" else "warning",
                        tab="ledger",
                        sub_tab="",
                        entity_id=tx.tx_id,
                        action_label=f"{tx.tx_id} 전표 보기",
                        score=sc,
                    )
                )

    if "payroll" in allowed_domains and not q_empty:
        for emp in db.query(MasterEmployee).all():
            sc = _match_score(tokens, doc_codes, emp.emp_id, emp.name, emp.employment_type, emp.email)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=emp.emp_id,
                        domain="payroll",
                        domain_label="급여·임직원",
                        code=emp.emp_id,
                        title=emp.name,
                        subtitle=f"{emp.employment_type} · 기본급 {int(emp.base_salary or 0):,}원",
                        badge=emp.status,
                        badge_tone="success" if emp.status == "ACTIVE" else "warning",
                        tab="payroll",
                        sub_tab="",
                        entity_id=emp.emp_id,
                        action_label=f"{emp.name} 급여 보기",
                        score=sc,
                    )
                )

    if ("mdm" in allowed_domains or "ledger" in allowed_domains) and not q_empty:
        from app.models import ErpBudget, ErpDocDispatchLog, ErpProject

        for p in db.query(ErpProject).all():
            sc = _match_score(tokens, doc_codes, p.project_code, p.name, p.linked_so_no, p.project_type, p.manager_name)
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=p.id,
                        domain="mdm",
                        domain_label="프로젝트 손익",
                        code=p.project_code,
                        title=p.name,
                        subtitle=f"{p.project_type} · 수주 {p.linked_so_no or '-'} · 예산 {int(p.budget_cost_krw or 0):,}원",
                        badge=p.state,
                        badge_tone="primary",
                        tab="mdm",
                        sub_tab="PROJECT",
                        entity_id=p.project_code,
                        action_label=f"{p.project_code} 손익 보기",
                        score=sc,
                    )
                )
        for b in db.query(ErpBudget).all():
            sc = _match_score(tokens, doc_codes, b.account_code, b.dept, str(b.budget_year), "예산", "BVA")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=b.id,
                        domain="mdm",
                        domain_label="예산 BVA",
                        code=f"{b.budget_year}-{b.account_code}",
                        title=f"[{b.dept}] {b.account_code} 예산",
                        subtitle=f"연간 예산 {int(b.annual_budget_krw or 0):,}원 · 경고 {b.warn_threshold_pct:g}%",
                        badge=f"{b.budget_year}",
                        badge_tone="primary",
                        tab="mdm",
                        sub_tab="BUDGET",
                        entity_id=b.id,
                        action_label="예산 BVA 보기",
                        score=sc,
                    )
                )
        for d in db.query(ErpDocDispatchLog).order_by(ErpDocDispatchLog.sent_at.desc()).limit(50).all():
            sc = _match_score(tokens, doc_codes, d.dispatch_no, d.doc_no, d.partner_name, d.recipient_email, "발송")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=d.id,
                        domain="mdm",
                        domain_label="문서 발송이력",
                        code=d.dispatch_no,
                        title=f"{d.doc_type} · {d.doc_no}",
                        subtitle=f"{d.partner_name} ({d.recipient_email or '-'}) · {d.channel}",
                        badge=d.status,
                        badge_tone="success" if d.status == "SENT" else "primary",
                        tab="mdm",
                        sub_tab="CLOSING",
                        entity_id=d.dispatch_no,
                        action_label="발송 이력 보기",
                        score=sc,
                    )
                )

    if ("payroll" in allowed_domains or "ledger" in allowed_domains or "expense" in allowed_domains) and not q_empty:
        from app.models import ErpExpenseClaim, ErpTripSettlement, ErpVehicleLog

        can_all_exp = _can_view_all_expenses(db, user)
        exp_q = db.query(ErpExpenseClaim)
        if not can_all_exp and getattr(user, "email", ""):
            exp_q = exp_q.filter(ErpExpenseClaim.owner_email == user.email)
        for c in exp_q.order_by(ErpExpenseClaim.created_at.desc()).limit(60).all():
            sc = _match_score(tokens, doc_codes, c.claim_no, c.emp_name, c.vendor, c.account_code, c.project_code, "지출결의", "경비")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=c.id,
                        domain="payroll",
                        domain_label="경비 지출결의",
                        code=c.claim_no,
                        title=f"{c.vendor} ({c.emp_name})",
                        subtitle=f"{c.claim_date} · {c.account_code} · {int(c.supply_amt or 0):,}원",
                        badge=c.state,
                        badge_tone="success" if c.state == "APPROVED" else "warning",
                        tab="payroll",
                        sub_tab="EXPENSE",
                        entity_id=c.claim_no,
                        action_label=f"{c.claim_no} 지출결의 보기",
                        score=sc,
                    )
                )

        veh_q = db.query(ErpVehicleLog)
        if not can_all_exp and getattr(user, "email", ""):
            veh_q = veh_q.filter(ErpVehicleLog.owner_email == user.email)
        for v in veh_q.order_by(ErpVehicleLog.created_at.desc()).limit(40).all():
            sc = _match_score(tokens, doc_codes, v.log_no, v.vehicle_no, v.vehicle_name, v.destination, v.emp_name, "차량운행일지")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=v.id,
                        domain="payroll",
                        domain_label="차량운행일지",
                        code=v.log_no,
                        title=f"{v.vehicle_no} {v.departure}→{v.destination}",
                        subtitle=f"{v.drive_date} · {v.emp_name} · {float(v.distance_km or 0):.1f}km",
                        badge=v.purpose,
                        badge_tone="primary",
                        tab="payroll",
                        sub_tab="EXPENSE_VEHICLE",
                        entity_id=v.log_no,
                        action_label=f"{v.log_no} 운행일지 열기",
                        score=sc,
                    )
                )

        trp_q = db.query(ErpTripSettlement)
        if not can_all_exp and getattr(user, "email", ""):
            trp_q = trp_q.filter(ErpTripSettlement.owner_email == user.email)
        for trp in trp_q.order_by(ErpTripSettlement.created_at.desc()).limit(40).all():
            sc = _match_score(tokens, doc_codes, trp.trip_no, trp.title, trp.destination, trp.emp_name, trp.project_code, "출장정산")
            if sc > 0:
                results.append(
                    _make_item(
                        rec_id=trp.id,
                        domain="payroll",
                        domain_label="출장비 정산서",
                        code=trp.trip_no,
                        title=f"{trp.title} ({trp.destination})",
                        subtitle=f"{trp.start_date}~{trp.end_date} · {trp.emp_name} · {int(trp.total_krw or 0):,}원",
                        badge=trp.state,
                        badge_tone="success" if trp.state == "APPROVED" else "warning",
                        tab="payroll",
                        sub_tab="EXPENSE_TRIP",
                        entity_id=trp.trip_no,
                        action_label=f"{trp.trip_no} 출장정산 열기",
                        score=sc,
                    )
                )

    results.sort(key=lambda r: (r["score"], r["code"]), reverse=True)
    trimmed = results[:limit]
    return {
        "query": query,
        "total": len(results),
        "results": trimmed,
    }


def _compute_product_profitability(db: Session, allowed_domains: set[str], filter_codes: list[str]) -> list[dict[str, Any]]:
    if not ({"mdm", "sales", "production", "as"} & allowed_domains):
        return []
    items = db.query(ErpItem).filter(ErpItem.item_type.in_(["FINISHED", "SEMI"])).all()
    if not items:
        return []

    sales_rev: dict[str, float] = defaultdict(float)
    sales_qty: dict[str, float] = defaultdict(float)
    if "sales" in allowed_domains:
        for line in db.query(ErpSalesOrderLine).all():
            sales_rev[line.item_code] += float(line.supply_amt or 0)
            sales_qty[line.item_code] += float(line.qty_ordered or 0)

    wo_actual: dict[str, float] = defaultdict(float)
    wo_good: dict[str, float] = defaultdict(float)
    if "production" in allowed_domains:
        for wo in db.query(ErpWorkOrder).all():
            act = float(wo.actual_material_cost or 0) + float(wo.actual_labor_cost or 0)
            if act > 0:
                wo_actual[wo.product_item_code] += act
                wo_good[wo.product_item_code] += max(0.0, float(wo.qty_good or wo.qty_planned or 0))

    as_warranty: dict[str, float] = defaultdict(float)
    as_cnt: dict[str, int] = defaultdict(int)
    if "as" in allowed_domains:
        for t in db.query(ErpAsTicket).all():
            as_cnt[t.product_item_code] += 1
            if str(t.warranty_type or "").upper() == "WARRANTY":
                as_warranty[t.product_item_code] += float(t.parts_cost_krw or 0) + float(t.labor_fee_krw or 0)

    rows: list[dict[str, Any]] = []
    for it in items:
        code = it.item_code
        if filter_codes and not any(fc == code.upper() for fc in filter_codes):
            continue
        qty = sales_qty.get(code, 0.0)
        rev = sales_rev.get(code, 0.0)
        mfg_cost = wo_actual.get(code, 0.0)
        if mfg_cost <= 0 and qty > 0:
            mfg_cost = float(it.standard_cost or 0) * qty
        warr_cost = as_warranty.get(code, 0.0)
        true_margin = rev - mfg_cost - warr_cost
        margin_pct = round((true_margin / rev) * 100.0, 1) if rev > 0 else 0.0
        rows.append(
            {
                "itemCode": code,
                "name": it.name,
                "standardCostKrw": int(it.standard_cost or 0),
                "salesQty": qty,
                "salesRevenueKrw": round(rev),
                "mfgCostKrw": round(mfg_cost),
                "warrantyAsCostKrw": round(warr_cost),
                "asClaimCount": as_cnt.get(code, 0),
                "trueMarginKrw": round(true_margin),
                "trueMarginPct": margin_pct,
            }
        )
    rows.sort(key=lambda r: (r["salesRevenueKrw"], r["standardCostKrw"]), reverse=True)
    return rows


def _trace_serial_timelines(
    db: Session,
    allowed_domains: set[str],
    doc_codes: list[str],
    query_lower: str,
) -> list[dict[str, Any]]:
    if "as" not in allowed_domains:
        return []
    assets = db.query(ErpAsAsset).all()
    matched_assets: list[ErpAsAsset] = []
    for a in assets:
        sn_u = a.serial_no.upper()
        if sn_u in doc_codes or a.serial_no.lower() in query_lower or a.product_item_code.lower() in query_lower:
            matched_assets.append(a)
    if not matched_assets and ("시리얼" in query_lower or "보증" in query_lower):
        matched_assets = assets[:3]

    timelines: list[dict[str, Any]] = []
    for a in matched_assets[:3]:
        so_info = None
        if "sales" in allowed_domains and a.so_no:
            so = db.query(ErpSalesOrder).filter(ErpSalesOrder.so_no == a.so_no).first()
            if so:
                so_info = {"soNo": so.so_no, "state": so.state, "totalKrw": round(so.total_krw or 0)}

        tickets = db.query(ErpAsTicket).filter(ErpAsTicket.serial_no == a.serial_no).all()
        ncrs: list[dict[str, Any]] = []
        capas: list[dict[str, Any]] = []
        if "quality" in allowed_domains:
            ncr_ids = [t.ncr_id for t in tickets if t.ncr_id]
            ncr_rows = (
                db.query(ErpNcrReport).filter(ErpNcrReport.id.in_(ncr_ids)).all()
                if ncr_ids
                else []
            )
            for n in ncr_rows:
                ncrs.append({"ncrNo": n.ncr_no, "severity": n.severity, "state": n.state})
                if n.capa_id:
                    c = db.query(ErpCapaAction).filter(ErpCapaAction.id == n.capa_id).first()
                    if c:
                        capas.append({"capaNo": c.capa_no, "state": c.state, "title": c.title})
        timelines.append(
            {
                "serialNo": a.serial_no,
                "productItemCode": a.product_item_code,
                "productName": a.product_name,
                "partnerName": a.partner_name,
                "sbomLabel": a.sbom_label,
                "shippedDate": a.shipped_date,
                "warrantyUntil": a.warranty_until,
                "salesOrder": so_info,
                "rmaTickets": [
                    {
                        "ticketNo": t.ticket_no,
                        "receivedDate": t.received_date,
                        "symptom": t.symptom,
                        "warrantyType": t.warranty_type,
                        "partsUsed": t.parts_used_json,
                        "chargeKrw": round(t.total_charge_krw or 0),
                        "state": t.state,
                    }
                    for t in tickets
                ],
                "linkedNcrs": ncrs,
                "linkedCapas": capas,
            }
        )
    return timelines


def _compute_cash_flow_forecast(db: Session, allowed_domains: set[str]) -> dict[str, Any]:
    unpaid_ar = 0.0
    unpaid_so_cnt = 0
    if "sales" in allowed_domains:
        for so in db.query(ErpSalesOrder).filter(ErpSalesOrder.state != "CANCELLED").all():
            rem = max(0.0, float(so.total_krw or 0) - float(so.paid_krw or 0))
            if rem > 0:
                unpaid_ar += rem
                unpaid_so_cnt += 1

    open_po_krw = 0.0
    open_po_cnt = 0
    if "purchasing" in allowed_domains:
        for po in db.query(ErpPurchaseOrder).all():
            if po.state not in {"CLOSED", "MATCHED", "CANCELLED"}:
                open_po_krw += (float(po.total_supply or 0) + float(po.total_vat or 0)) * float(po.exchange_rate or 1.0)
                open_po_cnt += 1

    monthly_payroll_krw = 0
    if "payroll" in allowed_domains:
        for emp in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all():
            monthly_payroll_krw += round(int(emp.base_salary or 0) * 1.11)

    net_30d = round(unpaid_ar - open_po_krw - monthly_payroll_krw)
    risk = "안정" if net_30d >= 0 else "주의" if net_30d > -20_000_000 else "위험"
    return {
        "unpaidArKrw": round(unpaid_ar),
        "unpaidSalesOrders": unpaid_so_cnt,
        "openPoCommitmentKrw": round(open_po_krw),
        "openPurchaseOrders": open_po_cnt,
        "estMonthlyPayrollKrw": monthly_payroll_krw,
        "projectedNet30dKrw": net_30d,
        "liquidityRisk": risk,
    }


def _build_enterprise_pulse(db: Session, allowed_domains: set[str], user: User | None = None) -> dict[str, Any]:
    """Always-on compact RBAC-filtered enterprise KPI snapshot for open-ended executive queries."""
    today_s = date.today().isoformat()
    alerts_ov = build_erp_data_alerts(db, allowed_domains)
    pulse: dict[str, Any] = {
        "dataAlerts": {
            "totalCount": alerts_ov["totalCount"],
            "errorCount": alerts_ov["errorCount"],
            "warningCount": alerts_ov["warningCount"],
            "topAlerts": [
                {
                    "docCode": a["docCode"],
                    "title": a["title"],
                    "missingField": a["missingField"],
                    "domainLabel": a["domainLabel"],
                }
                for a in alerts_ov["alerts"][:5]
            ],
        }
    }

    if "sales" in allowed_domains:
        sos = db.query(ErpSalesOrder).filter(ErpSalesOrder.state != "CANCELLED").all()
        quotes = db.query(ErpSalesQuote).filter(ErpSalesQuote.state == "OPEN").all()
        s_rets = db.query(ErpReturnOrder).filter(ErpReturnOrder.return_kind == "SALES_RETURN").all()
        pulse["sales"] = {
            "openSoCount": sum(1 for s in sos if s.state in {"HOLD_CREDIT", "CONFIRMED", "PARTIAL_SHIPPED"}),
            "holdCreditCount": sum(1 for s in sos if s.state == "HOLD_CREDIT"),
            "totalSalesKrw": round(sum(float(s.total_krw or 0) for s in sos)),
            "unpaidArKrw": round(sum(max(0.0, float(s.total_krw or 0) - float(s.paid_krw or 0)) for s in sos)),
            "openQuoteCount": len(quotes),
            "salesReturnsCount": len(s_rets),
            "salesReturnsKrw": round(sum(float(r.supply_amt or 0) for r in s_rets)),
        }

    if "purchasing" in allowed_domains:
        pos = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.state != "CANCELLED").all()
        prs = db.query(ErpPurchaseRequest).filter(ErpPurchaseRequest.state == "OPEN").all()
        p_rets = db.query(ErpReturnOrder).filter(ErpReturnOrder.return_kind == "PURCHASE_RETURN").all()
        ap_paid = sum(float(p.amount_krw or 0) for p in db.query(ErpApPayment).all())
        po_tot_krw = sum((float(p.total_supply or 0) + float(p.total_vat or 0)) * float(p.exchange_rate or 1.0) for p in pos)
        pulse["purchasing"] = {
            "openPoCount": sum(1 for p in pos if p.state not in {"CLOSED", "MATCHED"}),
            "openPoKrw": round(
                sum(
                    (float(p.total_supply or 0) + float(p.total_vat or 0)) * float(p.exchange_rate or 1.0)
                    for p in pos
                    if p.state not in {"CLOSED", "MATCHED"}
                )
            ),
            "estApOutstandingKrw": round(max(0.0, po_tot_krw - ap_paid)),
            "openPrCount": len(prs),
            "vendorPriceCount": db.query(ErpVendorPriceList).count(),
            "purchaseReturnsCount": len(p_rets),
        }

    if "inventory" in allowed_domains:
        lots = db.query(ErpStockLot).all()
        avail_by_item: dict[str, float] = defaultdict(float)
        val_krw = 0.0
        for lt in lots:
            av = max(0.0, float(lt.qty_on_hand or 0) - float(lt.qty_reserved or 0))
            avail_by_item[lt.item_code] += av
            val_krw += float(lt.qty_on_hand or 0) * float(lt.unit_cost or 0)
        red_shortages = []
        for it in db.query(ErpItem).filter(ErpItem.is_active.is_(True), ErpItem.safety_stock > 0).all():
            av = avail_by_item.get(it.item_code, 0.0)
            if av < float(it.safety_stock or 0):
                red_shortages.append(
                    {
                        "itemCode": it.item_code,
                        "name": it.name,
                        "availableQty": av,
                        "safetyStock": float(it.safety_stock or 0),
                    }
                )
        cnt_diffs = db.query(ErpStockCount).filter(ErpStockCount.diff_qty != 0).count()
        pulse["inventory"] = {
            "lotCount": len(lots),
            "totalValuationKrw": round(val_krw),
            "redShortageCount": len(red_shortages),
            "redShortageItems": red_shortages[:5],
            "stockCountDiffCount": cnt_diffs,
        }

    if "production" in allowed_domains:
        wos = db.query(ErpWorkOrder).all()
        subs = db.query(ErpSubcontractOrder).all()
        pulse["production"] = {
            "activeWoCount": sum(1 for w in wos if w.state in {"PLANNED", "RELEASED", "IN_PROGRESS"}),
            "completedWoCount": sum(1 for w in wos if w.state == "COMPLETED"),
            "openSubcontractCount": sum(1 for s in subs if s.state != "COMPLETED"),
            "subcontractFeeKrw": round(sum(float(s.total_fee_krw or 0) for s in subs if s.state != "COMPLETED")),
        }

    if "quality" in allowed_domains:
        overdue_gauges = sum(
            1
            for g in db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.is_active.is_(True)).all()
            if g.next_due_date and g.next_due_date < today_s
        )
        pulse["quality"] = {
            "openNcrCount": db.query(ErpNcrReport).filter(ErpNcrReport.state == "OPEN").count(),
            "openCapaCount": db.query(ErpCapaAction).filter(ErpCapaAction.state != "CLOSED").count(),
            "qcSpecCount": db.query(ErpQcSpec).count(),
            "overdueGaugeCount": overdue_gauges,
        }

    if "as" in allowed_domains:
        overdue_pm = sum(
            1
            for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.is_active.is_(True)).all()
            if pm.next_due_date and pm.next_due_date < today_s
        )
        pulse["as"] = {
            "openRmaCount": db.query(ErpAsTicket).filter(ErpAsTicket.state != "CLOSED").count(),
            "overduePmCount": overdue_pm,
        }

    if "engineering" in allowed_domains:
        pulse["engineering"] = {
            "bomBaselineCount": db.query(ErpBomBaseline).count(),
            "activeEcoCount": db.query(ErpEcoChangeOrder).filter(ErpEcoChangeOrder.state != "RELEASED").count(),
            "pendingPlmOutboxCount": db.query(ErpPlmSyncOutbox).filter(ErpPlmSyncOutbox.state.in_(["PENDING", "FAILED"])).count(),
        }

    if "workflow" in allowed_domains:
        pulse["workflow"] = {
            "activeCaseCount": db.query(ErpWorkflowCase).filter(ErpWorkflowCase.state == "ACTIVE").count(),
            "reworkCaseCount": db.query(ErpWorkflowCase).filter(ErpWorkflowCase.state == "REWORK").count(),
        }

    if "mdm" in allowed_domains:
        from app.services.closing_dispatch_service import get_closing_cockpit, list_doc_dispatches
        from app.services.enterprise_ops_v5_service import list_budgets_bva, list_projects_pnl

        locks = [p.period_ym for p in db.query(ErpPeriodLock).filter(ErpPeriodLock.locked.is_(True)).order_by(ErpPeriodLock.period_ym.desc()).all()]
        fx = {r.currency: float(r.krw_rate) for r in db.query(ErpCurrencyRate).all()}
        bva_ov = list_budgets_bva(db, year=date.today().year)
        prj_ov = list_projects_pnl(db)
        cockpit_ov = get_closing_cockpit(db, date.today().isoformat()[:7])
        disp_ov = list_doc_dispatches(db, limit=20)
        pulse["mdmFinance"] = {
            "partnerCount": db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).count(),
            "itemCount": db.query(ErpItem).filter(ErpItem.is_active.is_(True)).count(),
            "fixedAssetCount": db.query(ErpFixedAsset).filter(ErpFixedAsset.status == "ACTIVE").count(),
            "lockedPeriods": locks,
            "fxRates": fx,
            "budgetOverCount": int((bva_ov.get("kpis") or {}).get("overCount") or 0),
            "budgetWarnCount": int((bva_ov.get("kpis") or {}).get("warnCount") or 0),
            "projectCount": len(prj_ov.get("projects") or []),
            "deficitProjectCount": sum(1 for p in (prj_ov.get("projects") or []) if int(p.get("grossProfitKrw") or 0) < 0),
            "closingReadinessPct": float(cockpit_ov.get("readinessPct") or 0.0),
            "docDispatchCount": int(disp_ov.get("count") or 0),
        }

    if "payroll" in allowed_domains:
        from app.services.enterprise_ops_v5_service import list_expense_claims
        from app.models import ErpLeaveRequest

        emps = db.query(MasterEmployee).all()
        active_emps = [e for e in emps if str(e.status or "ACTIVE").upper() == "ACTIVE"]
        exp_ov = list_expense_claims(db, current_user=user, is_admin=_can_view_all_expenses(db, user))
        pending_leaves = db.query(ErpLeaveRequest).filter(ErpLeaveRequest.state == "PENDING").count()
        pulse["payroll"] = {
            "activeEmployeeCount": len(active_emps),
            "resignedCount": sum(1 for e in emps if str(e.status or "").upper() != "ACTIVE"),
            "monthlyBaseTotalKrw": sum(int(e.base_salary or 0) for e in active_emps),
            "pendingExpenseCount": int((exp_ov.get("kpis") or {}).get("submittedCount") or 0),
            "pendingLeaveCount": pending_leaves,
        }

    pulse["domainCoverage"] = {
        "totalDomains": 12,
        "activeDomains": sorted(allowed_domains),
    }

    grants = db.query(GrantMatched).all()
    applied = [g for g in grants if g.apply_to_sim]
    pulse["grants"] = {
        "totalMatched": len(grants),
        "appliedCount": len(applied),
        "appliedBenefitKrw": sum(int(g.est_cash_benefit or 0) for g in applied),
    }
    return pulse


def _resolve_followup_context(
    db: Session,
    question: str,
    history: list[dict[str, str]] | None,
    allowed_domains: set[str],
) -> tuple[str, dict[str, Any] | None]:
    """Resolve Korean follow-up pronouns/ellipsis from up to 6 recent conversation turns (12 messages)."""
    if not history:
        return "", None
    ql = (question or "").lower()
    has_anaphora = any(m in ql for m in FOLLOWUP_ANAPHORA_MARKERS)

    # Check if the current question already names a partner, item, employee, or explicit doc code
    doc_codes_now, _ = _extract_tokens(question)
    if doc_codes_now and not has_anaphora:
        return "", None

    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all()
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all()
    emps = db.query(MasterEmployee).all() if "payroll" in allowed_domains else []

    q_norm = _norm_entity_name(question)
    if not has_anaphora:
        for p in partners:
            pn = _norm_entity_name(p.name)
            if (pn and len(pn) >= 2 and pn in q_norm) or p.partner_code.lower() in ql:
                return "", None
        for it in items:
            it_n = _norm_entity_name(it.name)
            if (it_n and len(it_n) >= 3 and it_n in q_norm) or it.item_code.lower() in ql:
                return "", None
        for e in emps:
            if e.name and len(e.name) >= 2 and e.name in question:
                return "", None

    short_followup = has_anaphora or (
        len(question.strip()) <= 26
        and any(k in ql for k in ("미수", "재고", "원가", "단가", "납기", "급여", "이력", "as", "자세히", "상태", "여신"))
    )
    if not short_followup:
        return "", None

    recent = [h for h in history[-12:] if isinstance(h, dict) and str(h.get("text") or "").strip()]
    for msg in reversed(recent):
        txt = str(msg.get("text") or "")
        txt_l = txt.lower()
        txt_norm = _norm_entity_name(txt)

        for p in partners:
            pn = _norm_entity_name(p.name)
            if (pn and len(pn) >= 2 and pn in txt_norm) or p.partner_code.lower() in txt_l:
                return f"{p.partner_code} {p.name}", {
                    "type": "partner",
                    "code": p.partner_code,
                    "name": p.name,
                }
        for it in items:
            it_n = _norm_entity_name(it.name)
            if (it_n and len(it_n) >= 3 and it_n in txt_norm) or it.item_code.lower() in txt_l:
                return f"{it.item_code} {it.name}", {
                    "type": "item",
                    "code": it.item_code,
                    "name": it.name,
                }
        for e in emps:
            if e.name and len(e.name) >= 2 and e.name in txt:
                return f"{e.emp_id} {e.name}", {
                    "type": "employee",
                    "code": e.emp_id,
                    "name": e.name,
                }
        m_code = DOC_CODE_RE.search(txt)
        if m_code:
            c = m_code.group(0).upper()
            return c, {"type": "code", "code": c, "name": c}

    return "", None


def _build_partner_360(
    db: Session,
    allowed_domains: set[str],
    search_text: str,
    doc_codes: list[str],
) -> list[dict[str, Any]]:
    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all()
    if not partners:
        return []
    q_l = search_text.lower()
    q_norm = _norm_entity_name(search_text)

    matched: list[ErpPartner] = []
    for p in partners:
        pn = _norm_entity_name(p.name)
        if p.partner_code.upper() in doc_codes or p.partner_code.lower() in q_l or (pn and len(pn) >= 2 and pn in q_norm):
            matched.append(p)
    if not matched:
        return []

    out: list[dict[str, Any]] = []
    for p in matched[:2]:
        entry: dict[str, Any] = {
            "master": {
                "partnerCode": p.partner_code,
                "name": p.name,
                "partnerType": p.partner_type,
                "bizNo": p.biz_no or "미입력",
                "paymentTerms": p.payment_terms,
                "currency": p.currency,
                "creditLimitKrw": int(p.credit_limit or 0),
                "contactName": p.contact_name,
            }
        }
        p_norm = _norm_entity_name(p.name)

        if "sales" in allowed_domains:
            sos = db.query(ErpSalesOrder).filter(ErpSalesOrder.partner_code == p.partner_code).order_by(ErpSalesOrder.created_at.desc()).all()
            valid_sos = [s for s in sos if s.state != "CANCELLED"]
            quotes = db.query(ErpSalesQuote).filter(ErpSalesQuote.partner_code == p.partner_code).all()
            s_rets = db.query(ErpReturnOrder).filter(ErpReturnOrder.partner_code == p.partner_code, ErpReturnOrder.return_kind == "SALES_RETURN").all()
            c_prices = db.query(ErpCustomerPriceList).filter(ErpCustomerPriceList.partner_code == p.partner_code).all()
            entry["sales"] = {
                "soCount": len(valid_sos),
                "totalSalesKrw": round(sum(float(s.total_krw or 0) for s in valid_sos)),
                "paidKrw": round(sum(float(s.paid_krw or 0) for s in valid_sos)),
                "unpaidArKrw": round(sum(max(0.0, float(s.total_krw or 0) - float(s.paid_krw or 0)) for s in valid_sos)),
                "quoteCount": len(quotes),
                "returnsCount": len(s_rets),
                "returnsKrw": round(sum(float(r.supply_amt or 0) for r in s_rets)),
                "customerPriceCount": len(c_prices),
                "recentOrders": [
                    {"soNo": s.so_no, "state": s.state, "totalKrw": round(float(s.total_krw or 0)), "dueDate": s.due_date}
                    for s in valid_sos[:5]
                ],
            }

        if "purchasing" in allowed_domains:
            pos = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.partner_code == p.partner_code).all()
            valid_pos = [po for po in pos if po.state != "CANCELLED"]
            ap_paid = sum(float(ap.amount_krw or 0) for ap in db.query(ErpApPayment).filter(ErpApPayment.partner_code == p.partner_code).all())
            v_prices = db.query(ErpVendorPriceList).filter(ErpVendorPriceList.partner_code == p.partner_code).all()
            p_rets = db.query(ErpReturnOrder).filter(ErpReturnOrder.partner_code == p.partner_code, ErpReturnOrder.return_kind == "PURCHASE_RETURN").all()
            entry["purchasing"] = {
                "poCount": len(valid_pos),
                "totalPoKrw": round(sum((float(po.total_supply or 0) + float(po.total_vat or 0)) * float(po.exchange_rate or 1.0) for po in valid_pos)),
                "apPaidKrw": round(ap_paid),
                "vendorPriceCount": len(v_prices),
                "returnsCount": len(p_rets),
            }

        if "production" in allowed_domains:
            subs = db.query(ErpSubcontractOrder).filter(ErpSubcontractOrder.partner_code == p.partner_code).all()
            if subs:
                entry["production"] = {
                    "subcontractCount": len(subs),
                    "subcontractFeeKrw": round(sum(float(s.total_fee_krw or 0) for s in subs)),
                }

        if "as" in allowed_domains:
            assets = db.query(ErpAsAsset).filter(ErpAsAsset.partner_code == p.partner_code).all()
            tickets = db.query(ErpAsTicket).filter(ErpAsTicket.partner_code == p.partner_code).all()
            entry["as"] = {
                "assetCount": len(assets),
                "rmaCount": len(tickets),
                "openRmaCount": sum(1 for t in tickets if t.state != "CLOSED"),
            }

        if "ledger" in allowed_domains:
            txs = [
                t
                for t in db.query(TxLedger).all()
                if p_norm and p_norm in _norm_entity_name(t.vendor)
            ]
            entry["ledger"] = {
                "txCount": len(txs),
                "salesSupplyKrw": sum(int(t.supply_amt or 0) for t in txs if t.tx_type == "매출"),
                "expenseSupplyKrw": sum(int(t.supply_amt or 0) for t in txs if t.tx_type != "매출"),
            }

        out.append(entry)
    return out


def _build_item_360(
    db: Session,
    allowed_domains: set[str],
    search_text: str,
    doc_codes: list[str],
) -> list[dict[str, Any]]:
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all()
    if not items:
        return []
    q_l = search_text.lower()
    q_norm = _norm_entity_name(search_text)

    matched: list[ErpItem] = []
    for it in items:
        it_n = _norm_entity_name(it.name)
        if it.item_code.upper() in doc_codes or it.item_code.lower() in q_l or (it_n and len(it_n) >= 3 and it_n in q_norm):
            matched.append(it)
    if not matched:
        return []

    out: list[dict[str, Any]] = []
    for it in matched[:2]:
        c = it.item_code
        entry: dict[str, Any] = {
            "master": {
                "itemCode": c,
                "name": it.name,
                "itemType": it.item_type,
                "spec": it.spec,
                "uom": it.uom,
                "standardCostKrw": int(it.standard_cost or 0),
                "safetyStock": float(it.safety_stock or 0),
                "leadTimeDays": int(it.lead_time_days or 0),
                "revLabel": it.rev_label,
            }
        }
        if "inventory" in allowed_domains:
            lots = db.query(ErpStockLot).filter(ErpStockLot.item_code == c).all()
            usable_lots = [l for l in lots if l.warehouse_code != "WH-QUAR"]
            on_hand = sum(float(l.qty_on_hand or 0) for l in lots)
            reserved = sum(float(l.qty_reserved or 0) for l in usable_lots)
            avail_qty = sum(max(0.0, float(l.qty_on_hand or 0) - float(l.qty_reserved or 0) - float(l.qty_quarantine or 0)) for l in usable_lots)
            entry["inventory"] = {
                "onHandQty": on_hand,
                "reservedQty": reserved,
                "availableQty": round(avail_qty, 4),
                "lotCount": len(lots),
                "warehouses": sorted({l.warehouse_code for l in lots}),
            }
        if "engineering" in allowed_domains:
            where_used_ids = {
                occ.baseline_id
                for occ in db.query(ErpBomOccurrence).filter(ErpBomOccurrence.child_item_code == c).all()
            }
            entry["engineering"] = {
                "bomCount": db.query(ErpBomBaseline).filter(ErpBomBaseline.product_item_code == c).count(),
                "whereUsedBomCount": len(where_used_ids),
                "activeEcoCount": db.query(ErpEcoChangeOrder).filter(ErpEcoChangeOrder.target_item_code == c, ErpEcoChangeOrder.state != "RELEASED").count(),
            }
        if "sales" in allowed_domains:
            so_lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.item_code == c).all()
            c_prices = db.query(ErpCustomerPriceList).filter(ErpCustomerPriceList.item_code == c).all()
            entry["sales"] = {
                "orderedQty": sum(float(ln.qty_ordered or 0) for ln in so_lines),
                "shippedQty": sum(float(ln.qty_shipped or 0) for ln in so_lines),
                "salesRevenueKrw": round(sum(float(ln.supply_amt or 0) for ln in so_lines)),
                "customerPrices": [{"partnerName": cp.partner_name, "unitPrice": cp.unit_price, "currency": cp.currency} for cp in c_prices[:3]],
            }
        if "purchasing" in allowed_domains:
            po_lines = db.query(ErpPurchaseOrderLine).filter(ErpPurchaseOrderLine.item_code == c).all()
            v_prices = db.query(ErpVendorPriceList).filter(ErpVendorPriceList.item_code == c).all()
            entry["purchasing"] = {
                "poOrderedQty": sum(float(ln.qty_ordered or 0) for ln in po_lines),
                "vendorPrices": [{"partnerName": v.partner_name, "unitPrice": v.unit_price, "currency": v.currency} for v in v_prices[:3]],
            }
        if "production" in allowed_domains:
            wos = db.query(ErpWorkOrder).filter(ErpWorkOrder.product_item_code == c).all()
            entry["production"] = {
                "activeWoCount": sum(1 for w in wos if w.state in {"PLANNED", "RELEASED", "IN_PROGRESS"}),
                "totalGoodQty": sum(float(w.qty_good or 0) for w in wos),
            }
        if "quality" in allowed_domains:
            entry["quality"] = {
                "ncrCount": db.query(ErpNcrReport).filter(ErpNcrReport.item_code == c).count(),
                "qcSpecCount": db.query(ErpQcSpec).filter(ErpQcSpec.item_code == c).count(),
            }
        if "as" in allowed_domains:
            entry["as"] = {
                "deployedAssetCount": db.query(ErpAsAsset).filter(ErpAsAsset.product_item_code == c).count(),
                "rmaCount": db.query(ErpAsTicket).filter(ErpAsTicket.product_item_code == c).count(),
            }
        out.append(entry)
    return out


def _build_employee_360(
    db: Session,
    allowed_domains: set[str],
    search_text: str,
    raw_question: str,
) -> dict[str, Any] | None:
    if "payroll" not in allowed_domains:
        return None
    emps = db.query(MasterEmployee).all()
    if not emps:
        return None

    ql = raw_question.lower()
    matched = [
        e
        for e in emps
        if (e.name and len(e.name) >= 2 and e.name in search_text) or (e.emp_id.lower() in search_text.lower())
    ]
    is_formula_only = any(k in ql for k in ("계산식", "원리", "세법상")) and not matched
    wants_hr = bool(matched) or (
        not is_formula_only
        and any(k in ql for k in ("임직원", "직원 현황", "직원 목록", "인원", "입사", "퇴사", "급여 현황", "월 급여", "임원"))
    )
    if not wants_hr:
        return None

    active = [e for e in emps if str(e.status or "ACTIVE").upper() == "ACTIVE"]
    resigned = [e for e in emps if str(e.status or "").upper() != "ACTIVE"]
    by_type: dict[str, int] = defaultdict(int)
    for e in active:
        by_type[e.employment_type] += 1

    def _ser_emp(e: MasterEmployee) -> dict[str, Any]:
        non_tax = int(e.non_tax_meal or 0) + int(e.non_tax_car or 0) + int(e.non_tax_childcare or 0) + int(e.non_tax_research or 0)
        return {
            "empId": e.emp_id,
            "name": e.name,
            "employmentType": e.employment_type,
            "hireDate": e.hire_date,
            "resignDate": e.resign_date,
            "isYouth": e.is_youth == "Y",
            "baseSalaryKrw": int(e.base_salary or 0),
            "nonTaxTotalKrw": non_tax,
            "customBonusKrw": int(e.custom_bonus or 0),
            "status": e.status,
        }

    return {
        "headcount": {
            "total": len(emps),
            "active": len(active),
            "resigned": len(resigned),
            "youth": sum(1 for e in active if str(e.is_youth or "N").upper() == "Y"),
            "byType": dict(by_type),
        },
        "monthlyBaseTotalKrw": sum(int(e.base_salary or 0) for e in active),
        "matchedEmployees": [_ser_emp(e) for e in (matched[:5] if matched else active[:6])],
    }


def _dedupe_actions(items: list[dict[str, Any]], max_count: int = 6) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        act = item.get("action") if isinstance(item.get("action"), dict) else item
        key = (str(act.get("tab") or ""), str(act.get("subTab") or ""), str(act.get("entityId") or ""))
        if not key[0] or key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "label": str(act.get("label") or f"{key[2]} 이동"),
                "subtitle": str(item.get("subtitle") or item.get("title") or ""),
                "badge": str(item.get("badge") or ""),
                "badgeTone": str(item.get("badgeTone") or "primary"),
                "tab": key[0],
                "subTab": key[1],
                "entityId": key[2],
            }
        )
        if len(out) >= max_count:
            break
    return out


def build_erp_ai_intelligence(
    db: Session,
    user: User,
    question: str,
    allowed_domains: set[str],
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    q_raw = (question or "").strip()
    ql = q_raw.lower()

    inherited_text, inherited_entity = _resolve_followup_context(db, q_raw, history, allowed_domains)
    combined_query = f"{q_raw} {inherited_text}".strip()
    combined_lower = combined_query.lower()
    doc_codes, tokens = _extract_tokens(combined_query)

    enterprise_pulse = _build_enterprise_pulse(db, allowed_domains, user=user)

    # 360 entity profilers (both explicit & inherited multi-turn targets)
    partner_360 = _build_partner_360(db, allowed_domains, combined_query, doc_codes)
    item_360 = _build_item_360(db, allowed_domains, combined_query, doc_codes)
    employee_360 = _build_employee_360(db, allowed_domains, combined_query, q_raw)

    erp_keywords = (
        "수주", "견적", "발주", "구매", "재고", "자재", "lot", "작업지시", "생산",
        "bom", "eco", "ecr", "ncr", "capa", "rma", "시리얼", "보증", "진마진",
        "수익성", "원가", "자금수지", "유동성", "미수금", "미지급", "병목", "워크플로우",
        "반품", "실사", "외주", "임가공", "월마감", "잠금", "환율", "외화", "단가표",
        "계약단가", "계측기", "검교정", "plm", "테크멘토", "입력점검", "누락",
    )
    search_res = (
        global_erp_search(db, user, combined_query, allowed_domains, limit=12)
        if (doc_codes or tokens)
        else {"results": []}
    )
    matched_records = (
        [r for r in search_res["results"] if r["domain"] not in {"ledger", "payroll"}]
        if (doc_codes or partner_360 or item_360 or any(k in combined_lower for k in erp_keywords))
        else []
    )

    want_briefing = any(k in ql for k in ("브리핑", "전사 현황", "전사 요약", "시급한 리스크", "우선순위", "오늘 할", "종합 현황", "전체 리스크"))
    want_margin = any(k in ql for k in ("진마진", "수익성", "공헌이익", "마진", "실원가"))
    want_serial = any(k in combined_lower for k in ("sn-", "시리얼", "rma", "보증", "as이력", "as 이력")) or any(
        c.startswith("SN-") for c in doc_codes
    )
    want_cash = any(k in ql for k in ("자금수지", "자금 부족", "현금흐름", "유동성", "미수금", "미지급", "캐시플로", "13주"))
    want_bn = any(k in ql for k in ("병목", "지연", "워크플로우", "결재"))
    want_fa = any(k in ql for k in ("고정자산", "감가상각", "장부가액"))
    want_ap = any(k in ql for k in ("매입채무", "ap", "외상매입", "지급대금"))
    want_vendor = any(k in ql for k in ("공급사 평가", "벤더", "scorecard", "협력사 평가"))
    want_crp = any(k in ql for k in ("설비부하", "간트", "crp"))
    want_subcontract = any(k in ql for k in ("외주", "임가공", "하청")) or any(c.startswith("SUB-") for c in doc_codes)
    want_cpk = any(k in ql for k in ("cpk", "공정능력", "파레토", "검사기준", "lsl", "usl"))
    want_pm = any(k in ql for k in ("정기점검", "예방보전", "pm", "점검일정"))
    want_returns = any(k in ql for k in ("반품", "리턴", "환불")) or any(c.startswith("RET-") for c in doc_codes)
    want_counts = any(k in ql for k in ("재고실사", "실사", "재고조사", "재고차이")) or any(c.startswith("CNT-") for c in doc_codes)
    want_locks = any(k in ql for k in ("월마감", "마감 잠금", "기간 잠금", "기간잠금", "잠금 현황"))
    want_fx = any(k in ql for k in ("환율", "외화", "달러", "유로", "usd", "eur", "jpy"))
    want_customer_price = any(k in ql for k in ("고객사 단가", "고객 계약단가", "매출 단가표", "고객단가", "고객사 계약단가"))
    want_vendor_price = (not want_customer_price) and any(k in ql for k in ("계약단가", "단가표", "moq"))
    want_dead_stock = any(k in ql for k in ("장기체화", "체화재고", "불용재고", "재고 에이징", "에이징", "장기 재고"))
    want_audit = any(k in ql for k in ("감사로그", "변경이력", "작업이력", "audit"))
    want_gauges = any(k in ql for k in ("계측기", "검교정", "교정")) or any(c.startswith("GAUGE-") for c in doc_codes)
    want_plm = any(k in ql for k in ("plm", "테크멘토", "outbox", "동기화"))
    want_alerts = any(k in ql for k in ("입력점검", "누락", "미입력", "오류 데이터", "보완 필요"))
    want_budget = any(k in ql for k in ("예산", "bva", "예산초과", "소진율"))
    want_project = any(k in ql for k in ("프로젝트", "수주별 손익", "잡코스팅", "job costing", "적자 프로젝트"))
    want_hr_expense = any(k in ql for k in ("근태", "연차", "휴가", "연장근무", "지출결의", "경비청구", "법인카드 결의"))
    # Sprint 7-5: 절세AI HR 코파일럿 (hr 도메인, 권한 범위 그대로 적용)
    want_hr_52h = any(
        k in ql
        for k in ("52시간", "주52", "주 52", "초과근로", "연장근로", "근로시간", "출퇴근", "출근 기록", "퇴근 기록", "야간근로", "휴일근로")
    )
    want_hr_leave = any(
        k in ql for k in ("연차", "휴가", "잔여 연차", "남은 연차", "연차촉진", "사용촉진", "연차수당")
    ) and not any(k in ql for k in ("지출결의", "경비청구", "법인카드 결의"))
    want_hr_retire = any(
        k in ql
        for k in ("퇴직금", "퇴직충당", "퇴직급여", "퇴직소득", "4대보험", "취득신고", "상실신고", "청년 감면", "청년감면", "임원 퇴직", "실수령")
    )
    want_hr_talent = any(
        k in ql for k in ("법정교육", "의무교육", "자격증", "자격 만료", "성과평가", "평가 등급", "보너스 추천", "보너스 배분", "인사평가", "목표 평가")
    )
    want_expense_v6 = any(
        k in ql
        for k in (
            "경비",
            "법인카드",
            "개인카드",
            "미환급",
            "환급",
            "영수증",
            "ocr",
            "스캔 pdf",
            "출장비",
            "출장 정산",
            "차량운행",
            "운행일지",
            "1500만",
            "1,500만",
            "800만",
            "업무사용비율",
            "불공제 의심",
            "세무가드",
            "세무리스크",
            "주말 결제",
            "심야 결제",
            "간이영수증",
            "지출결의",
        )
    )
    want_closing = any(k in ql for k in ("결산 콕핏", "결산콕핏", "마감 체크", "결산 준비", "외화평가", "외화환산", "결산 마감"))
    want_dispatch = any(k in ql for k in ("문서 발송", "발송 이력", "견적서 발송", "발주서 발송", "수주서 발송"))
    want_anomaly = any(k in ql for k in ("이상탐지", "이상 탐지", "이상치", "중복 전표", "리스크 탐지", "위험 신호"))
    want_what_if = (
        "what-if" in ql
        or "what if" in ql
        or (
            any(k in ql for k in ("시뮬레이션", "가정하면", "오르면", "내리면", "늘면", "줄면", "채용하면", "투자하면", "절감하면"))
            and any(k in ql for k in ("매출", "원가", "비용", "환율", "채용", "설비", "순이익", "법인세", "손익"))
        )
    )

    product_codes = [c for c in doc_codes if c.startswith(("PRD-", "SEMI-", "ASM-"))]
    profitability = _compute_product_profitability(db, allowed_domains, product_codes) if (want_margin or (product_codes and not item_360)) else []
    serial_timelines = _trace_serial_timelines(db, allowed_domains, doc_codes, combined_lower) if want_serial else []
    cash_forecast = _compute_cash_flow_forecast(db, allowed_domains) if want_cash else None

    bottleneck_summary: list[dict[str, Any]] = []
    if want_bn and "workflow" in allowed_domains:
        for c in db.query(ErpWorkflowCase).filter(ErpWorkflowCase.state.in_(["ACTIVE", "REWORK"])).all():
            det = evaluate_case_detail(db, c)
            if det["hasBottleneck"]:
                bottleneck_summary.append(
                    {
                        "id": det["id"],
                        "caseNo": det["caseNo"],
                        "title": det["title"],
                        "blueprintCode": det["blueprintCode"],
                        "maxScore": det["maxBottleneckScore"],
                        "nodes": [
                            {
                                "dept": n["dept"],
                                "title": n["title"],
                                "assignee": n["assigneeName"],
                                "overdueHours": n["overdueHours"],
                                "reasons": n["bottleneckReasons"],
                            }
                            for n in det["bottleneckNodes"]
                        ],
                    }
                )

    action_candidates: list[dict[str, Any]] = list(matched_records)
    domain_insights: dict[str, Any] = {}
    answer_sections: list[str] = []
    has_high_specificity_match = False

    if inherited_entity:
        answer_sections.append(f"> 대화 맥락 자동 연결: **`{inherited_entity['name']}` (`{inherited_entity['code']}`)** 기준으로 조회했습니다.")

    # 1) Partner 360°
    if partner_360:
        has_high_specificity_match = True
        for p3 in partner_360:
            m = p3["master"]
            lines = [
                f"**거래처 360° 통합 현황: {m['name']} (`{m['partnerCode']}`)**",
                f"• **기준정보**: {m['partnerType']} · 사업자번호 {m['bizNo']} · 조건 {m['paymentTerms']} ({m['currency']}) · 여신한도 {m['creditLimitKrw']:,}원",
            ]
            if "sales" in p3:
                s = p3["sales"]
                lines.append(
                    f"• **영업·수주**: 수주 {s['soCount']}건(총 {s['totalSalesKrw']:,}원) · 수금 {s['paidKrw']:,}원 · **미수금 {s['unpaidArKrw']:,}원** · 견적 {s['quoteCount']}건 · 매출반품 {s['returnsCount']}건({s['returnsKrw']:,}원)"
                )
                action_candidates.append(
                    _make_item(
                        rec_id=f"P360-SO-{m['partnerCode']}",
                        domain="sales",
                        domain_label="영업·수주",
                        code=m["partnerCode"],
                        title=f"{m['name']} 수주·미수",
                        subtitle=f"미수 {s['unpaidArKrw']:,}원",
                        badge=f"수주 {s['soCount']}건",
                        badge_tone="warning" if s["unpaidArKrw"] > 0 else "success",
                        tab="sales",
                        sub_tab="AR" if s["unpaidArKrw"] > 0 else "SO",
                        entity_id=m["partnerCode"],
                        action_label=f"{m['name']} 수주·미수 보기",
                    )
                )
            if "purchasing" in p3 and (p3["purchasing"]["poCount"] > 0 or p3["purchasing"]["vendorPriceCount"] > 0):
                pu = p3["purchasing"]
                lines.append(
                    f"• **구매·발주**: 발주 {pu['poCount']}건(총 {pu['totalPoKrw']:,}원) · 지급 {pu['apPaidKrw']:,}원 · 계약단가 {pu['vendorPriceCount']}건 · 매입반품 {pu['returnsCount']}건"
                )
                action_candidates.append(
                    _make_item(
                        rec_id=f"P360-PO-{m['partnerCode']}",
                        domain="purchasing",
                        domain_label="구매·발주",
                        code=m["partnerCode"],
                        title=f"{m['name']} 발주",
                        subtitle=f"발주 {pu['poCount']}건",
                        badge="PO",
                        badge_tone="primary",
                        tab="purchasing",
                        sub_tab="PO",
                        entity_id=m["partnerCode"],
                        action_label=f"{m['name']} 발주 보기",
                    )
                )
            if "as" in p3 and (p3["as"]["assetCount"] > 0 or p3["as"]["rmaCount"] > 0):
                as_d = p3["as"]
                lines.append(
                    f"• **AS·시리얼**: 납품장비 {as_d['assetCount']}대 · RMA 클레임 {as_d['rmaCount']}건(미결 {as_d['openRmaCount']}건)"
                )
            if "ledger" in p3 and p3["ledger"]["txCount"] > 0:
                lg = p3["ledger"]
                lines.append(
                    f"• **회계 원장**: 전표 {lg['txCount']}건 · 매출 {lg['salesSupplyKrw']:,}원 · 매입/비용 {lg['expenseSupplyKrw']:,}원"
                )
            answer_sections.append("\n".join(lines))

    # 2) Item 360°
    if item_360:
        has_high_specificity_match = True
        for i3 in item_360:
            m = i3["master"]
            lines = [
                f"**품목 360° 통합 현황: {m['name']} (`{m['itemCode']}`)**",
                f"• **마스터**: {m['itemType']} · 규격 {m['spec'] or '-'} · 표준원가 {m['standardCostKrw']:,}원/{m['uom']} · 안전재고 {m['safetyStock']:g} · L/T {m['leadTimeDays']}일",
            ]
            if "inventory" in i3:
                inv = i3["inventory"]
                lines.append(
                    f"• **현재고**: 총 재고 {inv['onHandQty']:g} · 예약 {inv['reservedQty']:g} · **가용재고 {inv['availableQty']:g}** (Lot {inv['lotCount']}개, 창고 {', '.join(inv['warehouses']) or '-'})"
                )
                action_candidates.append(
                    _make_item(
                        rec_id=f"I360-INV-{m['itemCode']}",
                        domain="inventory",
                        domain_label="자재·재고",
                        code=m["itemCode"],
                        title=f"{m['name']} 재고",
                        subtitle=f"가용 {inv['availableQty']:g}",
                        badge=f"Lot {inv['lotCount']}",
                        badge_tone="warning" if inv["availableQty"] < m["safetyStock"] else "success",
                        tab="inventory",
                        sub_tab="SUMMARY",
                        entity_id=m["itemCode"],
                        action_label=f"{m['itemCode']} 재고 현황",
                    )
                )
            if "engineering" in i3:
                eng = i3["engineering"]
                lines.append(f"• **설계·BOM**: 기준선 {eng['bomCount']}건 · 진행 ECO {eng['activeEcoCount']}건")
            if "sales" in i3 and i3["sales"]["orderedQty"] > 0:
                sal = i3["sales"]
                lines.append(f"• **영업·수주**: 누적 수주 {sal['orderedQty']:g} (출하 {sal['shippedQty']:g}) · 매출 {sal['salesRevenueKrw']:,}원")
            if "purchasing" in i3 and (i3["purchasing"]["poOrderedQty"] > 0 or i3["purchasing"]["vendorPrices"]):
                pu = i3["purchasing"]
                vp_txt = ", ".join(f"{v['partnerName']} {int(v['unitPrice']):,}{v['currency']}" for v in pu["vendorPrices"])
                lines.append(f"• **구매·계약단가**: 누적 발주 {pu['poOrderedQty']:g}" + (f" · 단가표({vp_txt})" if vp_txt else ""))
            if "production" in i3 and (i3["production"]["activeWoCount"] > 0 or i3["production"]["totalGoodQty"] > 0):
                pr = i3["production"]
                lines.append(f"• **생산**: 진행 작업지시 {pr['activeWoCount']}건 · 누적 양품 {pr['totalGoodQty']:g}")
            if "quality" in i3 or "as" in i3:
                qc = i3.get("quality", {})
                as_d = i3.get("as", {})
                lines.append(
                    f"• **품질·AS**: NCR {qc.get('ncrCount', 0)}건 · Cpk규격 {qc.get('qcSpecCount', 0)}건 · 납품장비 {as_d.get('deployedAssetCount', 0)}대 · RMA {as_d.get('rmaCount', 0)}건"
                )
            answer_sections.append("\n".join(lines))

    # 3) Employee 360° (RBAC-strict payroll)
    if employee_360:
        has_high_specificity_match = True
        hc = employee_360["headcount"]
        by_type_str = ", ".join(f"{k} {v}명" for k, v in hc["byType"].items())
        lines = [
            "**임직원 · 급여 360° 현황**",
            f"• **재직 인원**: {hc['active']}명 (퇴사 {hc['resigned']}명 · 청년 {hc['youth']}명 · {by_type_str}) · **월 기본급 합계 {employee_360['monthlyBaseTotalKrw']:,}원**",
        ]
        for emp in employee_360["matchedEmployees"]:
            resign_txt = f" · 퇴사 {emp['resignDate']}" if emp["resignDate"] else ""
            lines.append(
                f"• **{emp['name']}** (`{emp['empId']}`, {emp['employmentType']}, {emp['status']}): 월급 {emp['baseSalaryKrw']:,}원 · 비과세 {emp['nonTaxTotalKrw']:,}원 · 개별상여 {emp['customBonusKrw']:,}원 · 입사 {emp['hireDate']}{resign_txt}"
            )
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="EMP360",
                domain="payroll",
                domain_label="급여·보너스",
                code="PAYROLL",
                title="급여·임직원 관리",
                subtitle=f"재직 {hc['active']}명",
                badge=f"{hc['active']}명",
                badge_tone="primary",
                tab="payroll",
                sub_tab="",
                entity_id="PAYROLL",
                action_label="급여·보너스 열기",
            )
        )

    # 4) Open-ended Executive Briefing from Always-On Enterprise Pulse
    if want_briefing:
        has_high_specificity_match = True
        lines = ["**전사 통합 현황 브리핑 · 우선 점검 리스크**"]
        if "sales" in enterprise_pulse:
            s = enterprise_pulse["sales"]
            lines.append(f"• **영업·채권**: 진행 수주 {s['openSoCount']}건(여신보류 {s['holdCreditCount']}건) · **미수금 {s['unpaidArKrw']:,}원** · 진행 견적 {s['openQuoteCount']}건")
        if "purchasing" in enterprise_pulse:
            pu = enterprise_pulse["purchasing"]
            lines.append(f"• **구매·채무**: 미마감 발주 {pu['openPoCount']}건({pu['openPoKrw']:,}원) · 미지급 AP 추정 {pu['estApOutstandingKrw']:,}원 · 미전환 PR {pu['openPrCount']}건")
        if "inventory" in enterprise_pulse:
            inv = enterprise_pulse["inventory"]
            red_names = ", ".join(r["itemCode"] for r in inv["redShortageItems"]) or "없음"
            lines.append(f"• **재고·DDMRP**: 총 재고가치 {inv['totalValuationKrw']:,}원 · **안전재고 미달(RED) {inv['redShortageCount']}건** ({red_names})")
        if "production" in enterprise_pulse:
            pr = enterprise_pulse["production"]
            lines.append(f"• **생산·외주**: 진행 작업지시 {pr['activeWoCount']}건 · 미완료 외주 {pr['openSubcontractCount']}건({pr['subcontractFeeKrw']:,}원)")
        if "quality" in enterprise_pulse or "as" in enterprise_pulse:
            qc = enterprise_pulse.get("quality", {})
            as_d = enterprise_pulse.get("as", {})
            lines.append(
                f"• **품질·AS**: 미결 NCR {qc.get('openNcrCount', 0)}건 · 계측기 교정기한 초과 {qc.get('overdueGaugeCount', 0)}건 · 미결 RMA {as_d.get('openRmaCount', 0)}건 · 지연 PM {as_d.get('overduePmCount', 0)}건"
            )
        if "workflow" in enterprise_pulse:
            wf = enterprise_pulse["workflow"]
            lines.append(f"• **워크플로우**: 진행 결재 {wf['activeCaseCount']}건 · 반려/재작업 {wf['reworkCaseCount']}건")
        if "mdmFinance" in enterprise_pulse:
            mf = enterprise_pulse["mdmFinance"]
            lines.append(
                f"• **예산·프로젝트·결산**: 예산초과 {mf.get('budgetOverCount', 0)}건 · 프로젝트 {mf.get('projectCount', 0)}건(적자 {mf.get('deficitProjectCount', 0)}건) · 12월 결산준비율 **{mf.get('closingReadinessPct', 0)}%**"
            )
        if "payroll" in enterprise_pulse:
            prl = enterprise_pulse["payroll"]
            lines.append(
                f"• **인사·경비**: 재직 {prl.get('activeEmployeeCount', 0)}명 · 승인대기 지출결의 {prl.get('pendingExpenseCount', 0)}건 · 휴가신청 {prl.get('pendingLeaveCount', 0)}건"
            )
        da = enterprise_pulse["dataAlerts"]
        lines.append(f"• **데이터 입력점검**: 보완 필요 **{da['totalCount']}건** (오류 {da['errorCount']} · 주의 {da['warningCount']})")
        answer_sections.append("\n".join(lines))
        if da["totalCount"] > 0:
            action_candidates.append(
                _make_item(
                    rec_id="PULSE-ALERTS",
                    domain="dashboard",
                    domain_label="입력점검",
                    code="ALERTS",
                    title="누락·오류 입력점검",
                    subtitle=f"{da['totalCount']}건 보완 필요",
                    badge=f"{da['totalCount']}건",
                    badge_tone="error" if da["errorCount"] > 0 else "warning",
                    tab="dashboard",
                    sub_tab="DATA_ALERTS",
                    entity_id="DATA_ALERTS",
                    action_label="입력점검 바로 수정",
                )
            )

    # 5) 7 Missing Domains + Data Alerts dedicated insights
    if want_returns and ({"sales", "purchasing"} & allowed_domains):
        has_high_specificity_match = True
        ret_q = db.query(ErpReturnOrder).order_by(ErpReturnOrder.created_at.desc()).all()
        visible_rets = [
            r
            for r in ret_q
            if (r.return_kind == "SALES_RETURN" and "sales" in allowed_domains)
            or (r.return_kind == "PURCHASE_RETURN" and "purchasing" in allowed_domains)
        ]
        domain_insights["returns"] = {
            "count": len(visible_rets),
            "salesReturnKrw": round(sum(float(r.supply_amt or 0) for r in visible_rets if r.return_kind == "SALES_RETURN")),
            "purchaseReturnKrw": round(sum(float(r.supply_amt or 0) for r in visible_rets if r.return_kind == "PURCHASE_RETURN")),
        }
        lines = [f"**매출·매입 반품 현황 (총 {len(visible_rets)}건)**"]
        for r in visible_rets[:5]:
            kind_lbl = "매출반품" if r.return_kind == "SALES_RETURN" else "매입반품"
            lines.append(f"• `{r.return_no}` **[{kind_lbl}] {r.partner_name}** · `{r.item_code}` {r.qty:g}개 · {int(r.supply_amt or 0):,}원 ({r.reason})")
        if not visible_rets:
            lines.append("• 등록된 매출·매입 반품 내역이 없습니다.")
        answer_sections.append("\n".join(lines))

    if want_counts and "inventory" in allowed_domains:
        has_high_specificity_match = True
        cnts = db.query(ErpStockCount).order_by(ErpStockCount.created_at.desc()).all()
        domain_insights["stockCounts"] = {"count": len(cnts), "diffCount": sum(1 for c in cnts if c.diff_qty != 0)}
        lines = [f"**재고실사 · 차이조정 현황 ({len(cnts)}건)**"]
        for c in cnts[:5]:
            lines.append(f"• `{c.count_no}` **{c.item_name}** ({c.warehouse_code}): 장부 {c.book_qty:g} / 실사 {c.counted_qty:g} (차이 {c.diff_qty:+g}, 금액 {int(c.diff_value_krw or 0):+,}원) · {c.state}")
        if not cnts:
            lines.append("• 등록된 재고실사 이력이 없습니다.")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="INV-COUNT", domain="inventory", domain_label="재고실사", code="COUNT",
                title="재고실사 관리", subtitle=f"{len(cnts)}건", badge="INV-01", badge_tone="primary",
                tab="inventory", sub_tab="COUNT", entity_id="COUNT", action_label="재고실사 화면 열기",
            )
        )

    if want_subcontract and "production" in allowed_domains:
        has_high_specificity_match = True
        subs = db.query(ErpSubcontractOrder).order_by(ErpSubcontractOrder.created_at.desc()).all()
        domain_insights["subcontracts"] = {"count": len(subs), "totalFeeKrw": round(sum(float(s.total_fee_krw or 0) for s in subs))}
        lines = [f"**외주 · 임가공 발주 현황 ({len(subs)}건)**"]
        for s in subs[:5]:
            lines.append(f"• `{s.sub_no}` **{s.partner_name}** · `{s.product_item_code}` ({s.qty_ordered:g}개, 입고 {s.qty_received:g}) · 임가공비 {int(s.total_fee_krw or 0):,}원 · {s.state}")
        if not subs:
            lines.append("• 등록된 외주 임가공 발주가 없습니다.")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="PROD-SUB", domain="production", domain_label="외주·임가공", code="SUB",
                title="외주 임가공 관리", subtitle=f"{len(subs)}건", badge="SUB", badge_tone="primary",
                tab="production", sub_tab="SUB", entity_id="SUB", action_label="외주·임가공 열기",
            )
        )

    if want_locks and "mdm" in allowed_domains:
        has_high_specificity_match = True
        locks = db.query(ErpPeriodLock).order_by(ErpPeriodLock.period_ym.desc()).all()
        domain_insights["periodLocks"] = [{"periodYm": p.period_ym, "locked": bool(p.locked), "lockedBy": p.locked_by} for p in locks]
        lines = [f"**월마감 기간잠금 현황 ({len(locks)}개월)**"]
        for p in locks[:6]:
            lines.append(f"• `{p.period_ym}`: **{'잠금(LOCKED)' if p.locked else '열림(OPEN)'}** · 처리자 {p.locked_by or '-'} · {p.note or ''}")
        if not locks:
            lines.append("• 등록된 월마감 잠금 이력이 없습니다.")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="MDM-PERIOD", domain="mdm", domain_label="월마감 잠금", code="PERIOD",
                title="월마감·환율 관리", subtitle=f"잠금 {sum(1 for p in locks if p.locked)}건", badge="PERIOD", badge_tone="primary",
                tab="mdm", sub_tab="PERIOD", entity_id="PERIOD", action_label="월마감·환율 열기",
            )
        )

    if want_fx and "mdm" in allowed_domains:
        has_high_specificity_match = True
        fxs = db.query(ErpCurrencyRate).all()
        domain_insights["fxRates"] = [{"currency": r.currency, "krwRate": float(r.krw_rate), "effectiveDate": r.effective_date} for r in fxs]
        lines = ["**적용 중인 기준환율 (외화 → 원화)**"]
        for r in fxs:
            lines.append(f"• **{r.currency}**: {float(r.krw_rate):,.2f}원 (기준일 {r.effective_date})")
        answer_sections.append("\n".join(lines))

    if want_vendor_price and "purchasing" in allowed_domains:
        has_high_specificity_match = True
        vps = db.query(ErpVendorPriceList).all()
        domain_insights["vendorPrices"] = {"count": len(vps)}
        lines = [f"**공급사 계약단가표 ({len(vps)}건)**"]
        for v in vps[:6]:
            lines.append(f"• **{v.partner_name}** · `{v.item_code}` ({v.item_name}): **{int(v.unit_price or 0):,} {v.currency}** · MOQ {v.moq:g} · L/T {v.lead_time_days}일 (유효 ~{v.valid_until})")
        if not vps:
            lines.append("• 등록된 공급사 계약단가가 없습니다.")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="PURCH-VENDOR", domain="purchasing", domain_label="계약단가표", code="VENDOR",
                title="공급사 평가·계약단가표", subtitle=f"{len(vps)}건", badge="VENDOR", badge_tone="primary",
                tab="purchasing", sub_tab="VENDOR", entity_id="VENDOR", action_label="계약단가표 열기",
            )
        )

    if want_gauges and "quality" in allowed_domains:
        has_high_specificity_match = True
        gs = db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.is_active.is_(True)).all()
        today_s = date.today().isoformat()
        domain_insights["gauges"] = {"count": len(gs), "overdueCount": sum(1 for g in gs if g.next_due_date and g.next_due_date < today_s)}
        lines = [f"**계측기 검교정 현황 ({len(gs)}대)**"]
        for g in gs[:6]:
            ov_tag = " [기한초과]" if g.next_due_date and g.next_due_date < today_s else ""
            lines.append(f"• `{g.gauge_code}` **{g.name}** ({g.location or '-'}): 차기교정 `{g.next_due_date}`{ov_tag} · 주기 {g.cycle_months}개월")
        if not gs:
            lines.append("• 등록된 계측기가 없습니다.")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="QC-GAUGE", domain="quality", domain_label="계측기 검교정", code="GAUGE",
                title="계측기 검교정 관리", subtitle=f"{len(gs)}대", badge="GAUGE", badge_tone="primary",
                tab="quality", sub_tab="GAUGE", entity_id="GAUGE", action_label="계측기 검교정 열기",
            )
        )

    if want_plm and "engineering" in allowed_domains:
        has_high_specificity_match = True
        obs = db.query(ErpPlmSyncOutbox).order_by(ErpPlmSyncOutbox.created_at.desc()).all()
        domain_insights["plmOutbox"] = {
            "total": len(obs),
            "pending": sum(1 for o in obs if o.state in {"PENDING", "FAILED"}),
        }
        lines = [f"**TechMentor PLM 양방향 동기화 Outbox ({len(obs)}건)**"]
        for o in obs[:5]:
            lines.append(f"• `{o.entity_id or o.event_type}` [{o.direction}] {o.event_type}: **{o.state}** (재시도 {o.attempts}회)")
        if not obs:
            lines.append("• 대기 중인 PLM 동기화 이벤트가 없습니다.")
        answer_sections.append("\n".join(lines))

    if want_alerts:
        has_high_specificity_match = True
        da_full = build_erp_data_alerts(db, allowed_domains)
        domain_insights["dataAlerts"] = {"totalCount": da_full["totalCount"], "errorCount": da_full["errorCount"], "warningCount": da_full["warningCount"]}
        lines = [f"**입력점검 · 누락/오류 데이터 ({da_full['totalCount']}건 · 오류 {da_full['errorCount']} / 주의 {da_full['warningCount']})**"]
        for a in da_full["alerts"][:6]:
            lines.append(f"• **[{a['domainLabel']}] `{a['docCode']}` {a['title']}** ({a['missingField']}) — {a['detail']}")
        if not da_full["alerts"]:
            lines.append("• 현재 보완이 필요한 누락/오류 입력 데이터가 없습니다.")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="DATA-ALERTS", domain="dashboard", domain_label="입력점검", code="DATA_ALERTS",
                title="누락·오류 입력점검", subtitle=f"{da_full['totalCount']}건",
                badge=f"{da_full['totalCount']}건",
                badge_tone="error" if da_full["errorCount"] > 0 else "warning",
                tab="dashboard", sub_tab="DATA_ALERTS", entity_id="DATA_ALERTS", action_label="입력점검 목록 열기",
            )
        )

    if want_customer_price and "sales" in allowed_domains:
        has_high_specificity_match = True
        from app.services.erp_enterprise_ops_service import list_customer_prices

        cp_ov = list_customer_prices(db)
        cps = cp_ov["prices"]
        domain_insights["customerPrices"] = {"count": len(cps)}
        lines = [f"**고객사별 계약단가표 ({len(cps)}건)**"]
        for c in cps[:6]:
            lines.append(f"• **{c['partnerName']}** (`{c['partnerCode']}`) · `{c['itemCode']}`: **{c['unitPrice']:,.2f} {c['currency']}** (할인 {c['discountPct']}%, 최소 {c['minQty']:g}, ~{c['validUntil']})")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="SAL-PRICES", domain="sales", domain_label="고객 계약단가표", code="PRICES",
                title="고객사 계약단가표", subtitle=f"{len(cps)}건", badge="PRICES", badge_tone="primary",
                tab="sales", sub_tab="PRICES", entity_id="PRICES", action_label="고객 계약단가표 열기",
            )
        )

    if want_dead_stock and "inventory" in allowed_domains:
        has_high_specificity_match = True
        from app.services.erp_enterprise_ops_service import get_inventory_aging_analysis

        ag = get_inventory_aging_analysis(db, threshold_days=90)
        domain_insights["inventoryAging"] = ag["kpis"]
        lines = [
            f"**장기체화 · 불용재고 분석 (90일+ {ag['kpis']['deadStockLotCount']}건 · 체화금액 {ag['kpis']['deadStockValueKrw']:,}원 / 비중 {ag['kpis']['deadStockRatioPct']}%)**",
        ]
        for b in ag["buckets"]:
            lines.append(f"• **{b['label']}**: {b['lotCount']}개 Lot · {b['valueKrw']:,}원")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="INV-AGING", domain="inventory", domain_label="장기체화 재고", code="AGING",
                title="장기체화 · 불용재고", subtitle=f"체화 {ag['kpis']['deadStockValueKrw']:,}원",
                badge=f"{ag['kpis']['deadStockLotCount']}건", badge_tone="warning" if ag["kpis"]["deadStockLotCount"] > 0 else "success",
                tab="inventory", sub_tab="AGING", entity_id="AGING", action_label="장기체화 재고 열기",
            )
        )

    if want_audit and resolve_access_level(db, user) == "ADMIN":
        has_high_specificity_match = True
        from app.services.erp_enterprise_ops_service import list_audit_logs

        au = list_audit_logs(db, limit=6)
        domain_insights["auditLogs"] = {"totalCount": au["totalCount"]}
        lines = [f"**전사 감사로그 최근 내역 (누적 {au['totalCount']}건)**"]
        for lg in au["logs"]:
            lines.append(f"• **[{lg['module']} · {lg['action']}]** `{lg['entityId']}` — {lg['summary']} ({lg['actorName'] or lg['actorEmail']})")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="MDM-AUDIT", domain="mdm", domain_label="전사 감사로그", code="AUDIT",
                title="전사 감사로그", subtitle=f"총 {au['totalCount']}건", badge="AUDIT", badge_tone="primary",
                tab="mdm", sub_tab="AUDIT", entity_id="AUDIT", action_label="전사 감사로그 열기",
            )
        )

    # 6) Sprint 5-5: 12-Domain Enterprise Insights (Budget BVA, Project P&L, HR/Expense, Closing Cockpit, Dispatch, Anomalies, What-If)
    anomalies_summary = None
    what_if_result = None

    if want_budget and "mdm" in allowed_domains:
        has_high_specificity_match = True
        from app.services.enterprise_ops_v5_service import list_budgets_bva

        bva = list_budgets_bva(db, year=date.today().year)
        sm = bva["kpis"]
        domain_insights["budgetBva"] = sm
        lines = [
            f"**{date.today().year}년 부서·계정 예산 실적(BVA) (총예산 {sm['totalBudgetKrw']:,}원 · 집행 {sm['totalActualKrw']:,}원 · 초과 {sm['overCount']}건 / 경고 {sm['warnCount']}건)**"
        ]
        for b in bva["budgets"][:6]:
            lines.append(f"• **[{b['dept']}] {b['accountCode']}**: 실적 {b['actualKrw']:,} / 예산 {b['annualBudgetKrw']:,}원 (**{b['utilizationPct']}% · {b['status']}**)")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="MDM-BUDGET", domain="mdm", domain_label="예산 BVA", code="BUDGET",
                title="부서·계정 예산(BVA)", subtitle=f"초과 {sm['overCount']}건 · 경고 {sm['warnCount']}건",
                badge="OVER" if sm["overCount"] > 0 else "OK",
                badge_tone="error" if sm["overCount"] > 0 else "success",
                tab="mdm", sub_tab="BUDGET", entity_id="BUDGET", action_label="예산 BVA 열기",
            )
        )

    if want_project and "mdm" in allowed_domains:
        has_high_specificity_match = True
        from app.services.enterprise_ops_v5_service import list_projects_pnl

        prj = list_projects_pnl(db)
        domain_insights["projectsPnl"] = prj["kpis"]
        lines = [
            f"**프로젝트 · 수주별 원가·손익 (총 {prj['kpis']['projectCount']}건 · 누적매출 {prj['kpis']['totalRevenueKrw']:,}원 · 총손익 {prj['kpis']['totalProfitKrw']:+,}원)**"
        ]
        for p in prj["projects"][:6]:
            lines.append(
                f"• `{p['projectCode']}` **{p['name']}**: 매출 {p['revenueKrw']:,}원 - 원가 {p['totalCostKrw']:,}원 = **손익 {p['grossProfitKrw']:+,}원 ({p['marginPct']}% · {p['status']})**"
            )
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="MDM-PROJECT", domain="mdm", domain_label="프로젝트 손익", code="PROJECT",
                title="프로젝트·수주별 손익", subtitle=f"{prj['kpis']['projectCount']}건",
                badge=f"손익 {prj['kpis']['totalProfitKrw']:+,}원", badge_tone="primary",
                tab="mdm", sub_tab="PROJECT", entity_id="PROJECT", action_label="프로젝트 손익 열기",
            )
        )

    if want_expense_v6 and ("payroll" in allowed_domains or "ledger" in allowed_domains or "expense" in allowed_domains):
        has_high_specificity_match = True
        from app.services.enterprise_ops_v5_service import list_expense_claims
        from app.services.expense_compliance_v6_service import (
            evaluate_expense_tax_risks,
            list_reimburse_batches,
            list_trip_settlements,
            list_vehicle_logs,
        )
        from app.services.expense_v6_service import list_expense_cards

        can_all_exp = _can_view_all_expenses(db, user)
        exp = list_expense_claims(db, current_user=user, is_admin=can_all_exp)
        cards = list_expense_cards(db, user, is_admin=can_all_exp)
        veh = list_vehicle_logs(db, current_user=user, is_admin=can_all_exp)
        trp = list_trip_settlements(db, current_user=user, is_admin=can_all_exp)
        guard = evaluate_expense_tax_risks(db, current_user=user, is_admin=can_all_exp)
        rmb = list_reimburse_batches(db) if can_all_exp else {"unpaidCount": 0, "unpaidTotalKrw": 0, "batches": []}

        trip_total = sum(int(t.get("totalKrw") or 0) for t in trp["trips"])
        domain_insights["expenseV6Audit"] = {
            "scopeMode": exp["kpis"]["scopeMode"],
            "kpis": exp["kpis"],
            "cardCount": len(cards["cards"]),
            "vehicleSummary": veh["vehicleSummary"],
            "tripCount": len(trp["trips"]),
            "tripTotalKrw": trip_total,
            "taxGuard": guard["summary"],
            "reimburseBatches": {
                "unpaidCount": rmb["unpaidCount"],
                "unpaidTotalKrw": rmb["unpaidTotalKrw"],
                "batchCount": len(rmb["batches"]),
            },
        }
        scope_label = "전사 기준" if can_all_exp else f"{user.name or user.email} 계정 기준"
        k_exp = exp["kpis"]
        lines = [
            f"**경비·카드·차량·출장·세무가드 통합 감사 ({scope_label})**",
            f"• **등록 카드**: {len(cards['cards'])}매 · **법인카드 청구 누계**: {k_exp['corpCardKrw']:,}원 · **개인카드 미환급액**: {k_exp['personalUnpaidKrw']:,}원",
            f"• **결재 현황**: 승인 대기 **{k_exp['submittedCount']}건** · 승인(회사 원장 합산) **{k_exp['approvedAmountKrw']:,}원** (총 {k_exp['totalCount']}건)",
        ]
        for clm in exp["claims"][:4]:
            amt = int(clm.get("supplyAmt") or 0) + int(clm.get("vatAmt") or 0)
            lines.append(
                f"  - `{clm['claimNo']}` **{clm['vendor']}** ({clm['claimDate']} · {clm['paymentSource']} · {clm['state']}): {amt:,}원"
            )
        if veh["vehicleSummary"]:
            lines.append("• **차량운행일지 · 법인세법 한도 요약**:")
            for cs in veh["vehicleSummary"][:3]:
                lines.append(
                    f"  - `{cs['vehicleNo']}` ({cs['vehicleName']}): 업무사용비율 **{cs['businessRatioPct']}%** ({cs['businessDistanceKm']}/{cs['totalDistanceKm']}km) · {cs['taxRuleMode']} · 추정 손금불산입 {cs['estimatedDisallowedKrw']:,}원"
                )
        if trp["trips"]:
            lines.append(f"• **출장비 정산서**: {len(trp['trips'])}건 (총 {trip_total:,}원)")
        gs = guard["summary"]
        lines.append(
            f"• **한국 세법 리스크 가드**: 점검 {gs['totalScanned']}건 · 고위험(불공제/3만원초과) **{gs['highCount']}건** · 주의(주말/심야/분할) **{gs['warnCount']}건**"
        )
        for fl in guard["flags"][:4]:
            lines.append(f"  - **[{fl['severity']}] `{fl['claimNo']}` {fl['vendor']}** ({fl['totalAmt']:,}원): {fl['title']} → {fl['advice']}")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="PAY-EXPENSE-V6", domain="payroll", domain_label="경비·세무가드", code="EXP-GUARD",
                title="경비 리스크 · 환급배치 점검", subtitle=f"고위험 {gs['highCount']}건 · 미환급 {k_exp['personalUnpaidKrw']:,}원",
                badge=f"HIGH {gs['highCount']}" if gs["highCount"] > 0 else "SAFE",
                badge_tone="error" if gs["highCount"] > 0 else "success",
                tab="payroll", sub_tab="EXPENSE_GUARD", entity_id="EXPENSE_GUARD", action_label="환급배치·세무가드 열기",
            )
        )
        if veh["vehicleSummary"]:
            action_candidates.append(
                _make_item(
                    rec_id="PAY-EXPENSE-VEH", domain="payroll", domain_label="차량운행일지", code="VEHICLE",
                    title="업무용 승용차 운행일지 · 1,500만 한도", subtitle=f"등록 차량 {len(veh['vehicleSummary'])}대",
                    badge="VEHICLE", badge_tone="primary",
                    tab="payroll", sub_tab="EXPENSE_VEHICLE", entity_id="EXPENSE_VEHICLE", action_label="차량운행일지 열기",
                )
            )

    if (
        want_hr_expense
        and not want_expense_v6
        and not (want_hr_leave and "hr" in allowed_domains)
        and ("payroll" in allowed_domains or "ledger" in allowed_domains or "expense" in allowed_domains)
    ):
        has_high_specificity_match = True
        from app.services.enterprise_ops_v5_service import get_hr_attendance_overview, list_expense_claims

        hr = get_hr_attendance_overview(db, date.today().isoformat()[:7]) if "payroll" in allowed_domains else {"leaves": [], "employees": []}
        exp = list_expense_claims(db, current_user=user, is_admin=_can_view_all_expenses(db, user))
        domain_insights["hrExpenses"] = {
            "submittedClaims": exp["kpis"]["submittedCount"],
            "approvedAmountKrw": exp["kpis"]["approvedAmountKrw"],
            "pendingLeaves": sum(1 for lv in hr.get("leaves", []) if lv["state"] == "PENDING"),
        }
        lines = [
            f"**{'근태·연차 및 ' if 'payroll' in allowed_domains else ''}경비 지출결의 현황**",
            f"• **지출결의**: 승인 대기 **{exp['kpis']['submittedCount']}건** · 승인·전기 합계 {exp['kpis']['approvedAmountKrw']:,}원 (총 {exp['kpis']['totalCount']}건)",
        ]
        if "payroll" in allowed_domains:
            lines.append(
                f"• **휴가·연차**: 신청 {len(hr.get('leaves', []))}건 · 근태 집계 대상 {len(hr.get('employees', []))}명"
            )
        for clm in [c for c in exp["claims"] if c["state"] == "SUBMITTED"][:4]:
            lines.append(f"• 대기 `{clm['claimNo']}` **{clm['vendor']}** ({clm['empName']} · {clm['dept']}): {clm['supplyAmt'] + clm['vatAmt']:,}원")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="PAY-EXPENSE", domain="payroll", domain_label="경비 지출결의", code="EXPENSE",
                title="경비 지출결의 · 원장 전기", subtitle=f"대기 {exp['kpis']['submittedCount']}건",
                badge="EXPENSE", badge_tone="warning" if exp["kpis"]["submittedCount"] > 0 else "success",
                tab="payroll", sub_tab="EXPENSE", entity_id="EXPENSE", action_label="지출결의 관리 열기",
            )
        )

    if (want_hr_52h or want_hr_leave or want_hr_retire or want_hr_talent) and "hr" in allowed_domains:
        has_high_specificity_match = True
        from app.services.auth_service import user_has_permission as _uhp

        hr_flags = {
            "is_admin": resolve_access_level(db, user) == "ADMIN",
            "can_hr_admin": _uhp(db, user, "hr_admin"),
            "can_hr_team": _uhp(db, user, "hr_team"),
        }
        hr_mgr = hr_flags["is_admin"] or hr_flags["can_hr_admin"]
        hr_insight: dict[str, Any] = {}
        if want_hr_52h or want_hr_leave:
            from app.services.hr_time_52h_service import get_hr_time_52h_overview

            ov = get_hr_time_52h_overview(db, user, **hr_flags)
        if want_hr_leave:
            lv_scope = {"ADMIN_ALL": "전사", "TEAM_SCOPE": "우리 팀", "SELF_ONLY": "본인"}.get(ov["scopeMode"], "")
            sch = ov.get("promotionSchedule") or {}
            pend = [x for x in ov["leaves"] if x["state"] == "PENDING"]
            hr_insight["leave"] = {
                "scopeMode": ov["scopeMode"],
                "pendingLeaveCount": len(pend),
                "promotionTargetCount": len(ov["promotionList"]),
                "promotionPhase": sch.get("phase"),
            }
            lines = [f"**연차 · 휴가 현황 ({lv_scope} · {ov['workYm'][:4]}년)**"]
            for r in sorted(ov["employees"], key=lambda x: -float(x["remainingLeaveDays"]))[:6]:
                lines.append(
                    f"  - **{r['empName']}**: 발생 {r['annualQuotaDays']:g}일 · 사용 {r['usedLeaveDays']:g}일 · 잔여 **{r['remainingLeaveDays']:g}일**"
                )
            if pend:
                lines.append(f"• 휴가 결재 대기 **{len(pend)}건**: " + ", ".join(f"{x['empName']}({x['startDate']})" for x in pend[:4]))
            if ov["promotionList"] and ov["scopeMode"] != "SELF_ONLY":
                need1 = [x for x in ov["promotionList"] if int(x.get("lastNoticeStage") or 0) < 1]
                need2 = [x for x in ov["promotionList"] if int(x.get("lastNoticeStage") or 0) == 1]
                lines.append(
                    f"• 연차사용촉진 대상(잔여 5일 이상) **{len(ov['promotionList'])}명** · 1차 미통보 {len(need1)}명 · 2차 대기 {len(need2)}명"
                )
                if sch:
                    lines.append(
                        f"• 법정 기한: 1차 {sch['stage1Start']}~{sch['stage1End']}, 2차 {sch['stage2Deadline']}까지 (근로기준법 제61조). 기한 밖 통보는 미사용 연차수당 면제 효력이 인정되지 않을 수 있습니다."
                    )
            answer_sections.append("\n".join(lines))
            action_candidates.append(
                _make_item(
                    rec_id="HR-LEAVE", domain="hr", domain_label="연차·휴가", code="HR-LEAVE",
                    title="연차 · 휴가 · 연차촉진", subtitle=f"결재 대기 {len(pend)}건",
                    badge=f"촉진 {len(ov['promotionList'])}" if ov["promotionList"] else "OK",
                    badge_tone="warning" if ov["promotionList"] else "success",
                    tab="hr", sub_tab="ATTEND", entity_id="ATTEND", action_label="연차·휴가 화면 열기",
                )
            )
        if want_hr_52h:
            ranked = sorted(ov["employees"], key=lambda r: -float(r["weekTotalHours"]))
            risky = [r for r in ranked if r["riskLevel"] in ("WARNING", "CRITICAL", "VIOLATION")]
            scope_txt = {"ADMIN_ALL": "전사", "TEAM_SCOPE": "우리 팀", "SELF_ONLY": "본인"}.get(ov["scopeMode"], "")
            hr_insight["weekly52h"] = {
                "scopeMode": ov["scopeMode"],
                "weekStart": ov["weekStart"],
                "weekEnd": ov["weekEnd"],
                "riskyCount": len(risky),
                "pendingOvertimeCount": ov["kpis"]["pendingOvertimeCount"],
            }
            lines = [f"**주 52시간 현황 ({scope_txt} · {ov['weekStart']} ~ {ov['weekEnd']})**"]
            if risky:
                lines.append(f"• 경보 대상 **{len(risky)}명** (주의 44시간 이상 · 위험 48시간 이상)")
            else:
                lines.append("• 이번 주 44시간을 넘긴 직원이 없습니다.")
            for r in ranked[:5]:
                extra = f" · 사전 미승인 연장 {r['weekUnapprovedExtraHours']}h" if r["weekUnapprovedExtraHours"] else ""
                lines.append(
                    f"  - **{r['empName']}** ({r['deptName']}): {r['weekTotalHours']}h · 남은 {r['remaining52h']}h · {r['riskLevel']}{extra}"
                )
            if ov["kpis"]["pendingOvertimeCount"]:
                lines.append(f"• 연장근로 사전승인 대기 **{ov['kpis']['pendingOvertimeCount']}건**: 승인 시 52시간 초과 여부를 다시 검사합니다.")
            if risky:
                lines.append("• 조치: 위험 직원은 남은 기간 연장근로를 막고, 필요하면 다음 주로 업무를 옮기거나 보상휴가를 검토하세요.")
            answer_sections.append("\n".join(lines))
            action_candidates.append(
                _make_item(
                    rec_id="HR-52H", domain="hr", domain_label="주 52시간", code="HR-52H",
                    title="출퇴근 · 주 52시간 · 휴가", subtitle=f"경보 {len(risky)}명",
                    badge=f"경보 {len(risky)}" if risky else "SAFE", badge_tone="warning" if risky else "success",
                    tab="hr", sub_tab="ATTEND", entity_id="ATTEND", action_label="52시간 현황 열기",
                )
            )
        if want_hr_retire:
            from app.services.hr_retire_guard_service import get_hr_compliance_overview, get_retirement_simulation

            sim = get_retirement_simulation(db, user, is_admin=hr_mgr, can_hr_admin=hr_flags["can_hr_admin"])
            k = sim["kpis"]
            hr_insight["retirement"] = {"scopeMode": sim["scopeMode"], "kpis": k}
            if sim["scopeMode"] == "SELF_ONLY":
                mine = sim["employees"][0] if sim["employees"] else None
                lines = ["**내 예상 퇴직금**"]
                if mine:
                    lines.append(
                        f"• 재직 {mine['serviceDays']:,}일 · 1일 {('평균' if mine['dailyWageBasis'] == 'AVERAGE' else '통상')}임금 {mine['appliedDailyWageKrw']:,}원 기준 **{mine['severanceKrw']:,}원**"
                        + ("" if mine["eligible"] else " (1년 미만이라 아직 지급 대상이 아닙니다)")
                    )
                    if mine["eligible"]:
                        lines.append(
                            f"• 퇴직소득세 {mine['retirementIncomeTaxKrw']:,}원 · 지방소득세 {mine['localIncomeTaxKrw']:,}원 (근속 {mine['serviceYearsForTax']}년) · 예상 실수령 **{mine['netSeveranceKrw']:,}원**"
                        )
                else:
                    lines.append("• 인사 기록에서 본인 정보를 찾지 못했습니다.")
            else:
                lines = [
                    "**퇴직금 · 4대보험 · 세무가드**",
                    f"• 퇴직급여충당부채 추계 **{k['totalSeveranceLiabilityKrw']:,}원** (대상 {k['eligibleCount']}/{k['employeeCount']}명) · 퇴직소득세·지방세 합계 {k['totalRetirementTaxKrw']:,}원",
                ]
                js = sim.get("journalSuggestion") or {}
                if js:
                    lines.append(
                        f"• 보충법 설정액 **{js['debit']['amountKrw']:,}원** (추계 {js['estimatedLiabilityKrw']:,} - 기설정 {js['bookedBalanceKrw']:,})"
                        + (f" · 이번 달 전표 `{js['postedTxId']}` 반영됨" if js.get("postedTxId") else " · 아직 원장 미반영")
                        + ". 설정액은 전액 손금불산입(유보) 대상입니다."
                    )
                for r in sim["employees"]:
                    ex = r.get("executive")
                    if ex and ex.get("flags"):
                        lines.append(f"  - 임원 **{r['empName']}**: " + " / ".join(ex["flags"]))
                if hr_mgr:
                    comp = get_hr_compliance_overview(db)
                    ck = comp["kpis"]
                    hr_insight["compliance"] = ck
                    lines.append(
                        f"• 4대보험 신고: 기한 경과 **{ck['overdueTaskCount']}건** · 7일 이내 {ck['dueSoonTaskCount']}건 · 미완료 {ck['openTaskCount']}건"
                    )
                    for t in [t for t in comp["insuranceTasks"] if t["status"] in ("OVERDUE", "DUE_SOON")][:4]:
                        lines.append(f"  - {t['empName']} {t['title']} (기한 {t['dueDate']})")
                    yd = [y for y in comp["youthReductions"] if y["status"] == "D60"]
                    if yd:
                        lines.append("• 청년 소득세 감면 만료 60일 이내: " + ", ".join(f"{y['empName']}({y['expiryDate']})" for y in yd))
            answer_sections.append("\n".join(lines))
            action_candidates.append(
                _make_item(
                    rec_id="HR-RETIRE", domain="hr", domain_label="퇴직금·세무가드", code="HR-RETIRE",
                    title="퇴직금 · 4대보험 · 세무가드", subtitle=f"충당부채 {k['totalSeveranceLiabilityKrw']:,}원",
                    badge="RETIRE", badge_tone="primary",
                    tab="hr", sub_tab="RETIRE", entity_id="RETIRE", action_label="퇴직금 시뮬레이터 열기",
                )
            )
        if want_hr_talent:
            from app.services.hr_talent_service import list_evaluations, list_trainings

            tr = list_trainings(db, user, None, **hr_flags)
            ev = list_evaluations(db, user, "", **hr_flags)
            tk, ek = tr["kpis"], ev["kpis"]
            hr_insight["talent"] = {"training": tk, "evaluation": ek, "period": ev["period"]}
            lines = [
                f"**성과평가 · 법정교육 · 자격증 ({tr['refYear']}년)**",
                f"• 법정의무교육 이수율 **{tk['statutoryCompletionPct']}%** · 미이수 {tk['statutoryMissingCount']}건 · 5개 과정 모두 이수 {tk['fullyDoneEmployeeCount']}/{tk['employeeCount']}명",
                f"• 자격증: 30일 이내 만료 **{tk['certDueSoonCount']}건** · 만료 {tk['certExpiredCount']}건",
            ]
            for c in [c for c in tr["certificates"] if c["status"] in ("DUE_SOON", "EXPIRED")][:4]:
                lines.append(f"  - {c['empName']} {c['title']} (만료 {c['expiryDate']})")
            lines.append(
                f"• {ev['period']} 성과평가: 대상 {ek['targetCount']}명 · 자기평가 {ek['selfDoneCount']} · 팀장평가 대기 {ek['awaitingLeadCount']} · 승인 대기 {ek['awaitingApprovalCount']} · 승인 {ek['approvedCount']}"
            )
            if hr_mgr and ek["approvedCount"]:
                lines.append("• 승인 등급은 인사 · HR > 성과 · 교육 화면에서 보너스 재원을 넣어 개인별 추천액으로 나누고 급여의 개별 보너스에 반영할 수 있습니다.")
            answer_sections.append("\n".join(lines))
            action_candidates.append(
                _make_item(
                    rec_id="HR-TALENT", domain="hr", domain_label="성과·교육", code="HR-TALENT",
                    title="성과평가 · 법정교육 · 자격증", subtitle=f"이수율 {tk['statutoryCompletionPct']}%",
                    badge=f"만료임박 {tk['certDueSoonCount']}" if tk["certDueSoonCount"] else "OK",
                    badge_tone="warning" if tk["certDueSoonCount"] or tk["certExpiredCount"] else "success",
                    tab="hr", sub_tab="TALENT", entity_id="TALENT", action_label="성과·교육 열기",
                )
            )
        domain_insights["hrCopilot"] = hr_insight

    if want_closing and ("mdm" in allowed_domains or "ledger" in allowed_domains):
        has_high_specificity_match = True
        from app.services.closing_dispatch_service import compute_fx_revaluation, get_closing_cockpit

        ck = get_closing_cockpit(db, date.today().isoformat()[:7])
        fx_rv = compute_fx_revaluation(db, date.today().isoformat()[:7])
        domain_insights["closingCockpit"] = {
            "periodYm": ck["periodYm"],
            "readinessPct": ck["readinessPct"],
            "doneCount": ck["doneCount"],
            "fxNetDiffKrw": fx_rv["netFxDiffKrw"],
        }
        lines = [
            f"**{date.today().isoformat()[:7]} 월말·연말 결산 마감 콕핏 (준비율 {ck['readinessPct']}% · {ck['doneCount']}/{ck['totalSteps']}단계 완료)**"
        ]
        for st in ck["steps"]:
            if st["status"] != "DONE":
                lines.append(f"• **[조치필요 {st['stepNo']}단계]** {st['title']} — {st['detail']}")
        lines.append(
            f"• **기말 외화환산평가**: 미결 외화문서 {fx_rv['openDocCount']}건 · 순 차액 **{fx_rv['netFxDiffKrw']:+,}원**"
            + (f" (전기완료 `{fx_rv['alreadyPostedTxId']}`)" if fx_rv["alreadyPostedTxId"] else " (미전기)")
        )
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="MDM-CLOSING", domain="mdm", domain_label="결산 콕핏", code="CLOSING",
                title="10단계 결산 마감 콕핏 · 외화평가", subtitle=f"준비율 {ck['readinessPct']}%",
                badge=f"{ck['doneCount']}/10", badge_tone="success" if ck["doneCount"] == 10 else "warning",
                tab="mdm", sub_tab="CLOSING", entity_id="CLOSING", action_label="결산 콕핏 열기",
            )
        )

    if want_dispatch and ({"sales", "purchasing", "mdm"} & allowed_domains):
        has_high_specificity_match = True
        from app.services.closing_dispatch_service import list_doc_dispatches

        dp = list_doc_dispatches(db, limit=8)
        domain_insights["docDispatches"] = {"count": dp["count"], "smtpConfigured": dp["smtpConfigured"]}
        lines = [f"**거래문서 원클릭 발송 이력 ({dp['count']}건)**"]
        for d in dp["items"][:5]:
            lines.append(f"• `{d['dispatchNo']}` **[{d['docTypeLabel']}] `{d['docNo']}`** → {d['partnerName']} ({d['channel']} · {d['status']})")
        if not dp["items"]:
            lines.append("• 아직 발송 기록이 없습니다. 결산 콕핏 > 문서발송에서 1클릭 발송을 실행할 수 있습니다.")
        answer_sections.append("\n".join(lines))

    if want_anomaly or want_briefing:
        from app.services.ai_analytics_v5_service import detect_enterprise_anomalies

        anom_res = detect_enterprise_anomalies(db, allowed_domains, period_ym=date.today().isoformat()[:7])
        anomalies_summary = anom_res
        if want_anomaly:
            has_high_specificity_match = True
            domain_insights["anomalies"] = {
                "totalCount": anom_res["totalCount"],
                "highCount": anom_res["highCount"],
                "mediumCount": anom_res["mediumCount"],
            }
            lines = [
                f"**전사 12개 도메인 이상 탐지 결과 ({anom_res['totalCount']}건 · 위험 {anom_res['highCount']} / 주의 {anom_res['mediumCount']} / 참고 {anom_res['lowCount']})**"
            ]
            for a in anom_res["anomalies"][:8]:
                lines.append(f"• **[{a['severity']} · {a['domainLabel']}] {a['title']}** — {a['detail']}")
                action_candidates.append(
                    _make_item(
                        rec_id=f"ANOM-{a['code']}", domain=a["domain"], domain_label=a["domainLabel"],
                        code=a["code"], title=a["title"], subtitle=a["detail"][:80],
                        badge=a["severity"], badge_tone="error" if a["severity"] == "HIGH" else "warning",
                        tab=a["actionTab"], sub_tab=a["actionSubTab"], entity_id=a["code"],
                        action_label=f"{a['domainLabel']} 조치하기",
                    )
                )
            if not anom_res["anomalies"]:
                lines.append("• 허용된 전사 도메인에서 특이 이상 징후가 감지되지 않았습니다.")
            answer_sections.append("\n".join(lines))
        elif anom_res["highCount"] > 0 and answer_sections:
            top_high = [a for a in anom_res["anomalies"] if a["severity"] == "HIGH"][:3]
            if top_high:
                hi_lines = [f"**이상 탐지 긴급 주의 ({anom_res['highCount']}건)**"]
                for a in top_high:
                    hi_lines.append(f"• **[{a['domainLabel']}] {a['title']}** — {a['detail']}")
                answer_sections.append("\n".join(hi_lines))

    if want_what_if and ({"ledger", "mdm"} & allowed_domains or resolve_access_level(db, user) == "ADMIN"):
        has_high_specificity_match = True
        from app.services.ai_analytics_v5_service import parse_what_if_from_question, run_what_if_simulation

        w_params = parse_what_if_from_question(q_raw)
        what_if_result = run_what_if_simulation(db, w_params)
        domain_insights["whatIfSimulation"] = what_if_result["delta"]
        b_d = what_if_result["baseline"]
        s_d = what_if_result["simulated"]
        d_d = what_if_result["delta"]
        lines = [
            f"**What-If 경영·세무 시뮬레이션 결과 ({what_if_result['year']}년 · {what_if_result['company']})**",
            f"• **매출액**: {b_d['salesKrw']:,}원 → **{s_d['salesKrw']:,}원** ({d_d['salesKrw']:+,}원)",
            f"• **영업이익**: {b_d['opProfitKrw']:,}원 → **{s_d['opProfitKrw']:,}원** ({d_d['opProfitKrw']:+,}원)",
            f"• **예상 {what_if_result['taxLabel']}**: {b_d['taxKrw']:,}원 → **{s_d['taxKrw']:,}원** ({d_d['taxKrw']:+,}원)",
            f"• **예상 세후순이익**: {b_d['netProfitKrw']:,}원 → **{s_d['netProfitKrw']:,}원** (**{d_d['netProfitKrw']:+,}원**)",
        ]
        for hl in what_if_result["highlights"]:
            lines.append(f"• {hl}")
        answer_sections.append("\n".join(lines))
        action_candidates.append(
            _make_item(
                rec_id="WHAT-IF", domain="dashboard", domain_label="What-If 시뮬레이터", code="WHATIF",
                title="What-If 경영·세무 시뮬레이터", subtitle=f"순이익 변화 {d_d['netProfitKrw']:+,}원",
                badge="SIM", badge_tone="primary", tab="dashboard", sub_tab="", entity_id="WHATIF",
                action_label="대시보드 시뮬레이터 열기",
            )
        )

    # Existing analytics & deep-links
    if profitability:
        has_high_specificity_match = True
        top_p = profitability[0]
        action_candidates.append(
            _make_item(
                rec_id=top_p["itemCode"],
                domain="engineering",
                domain_label="BOM·품목",
                code=top_p["itemCode"],
                title=top_p["name"],
                subtitle=f"매출 {top_p['salesRevenueKrw']:,}원 · 진마진 {top_p['trueMarginPct']}%",
                badge=f"{top_p['trueMarginPct']}%",
                badge_tone="success" if top_p["trueMarginPct"] >= 15 else "warning",
                tab="mdm",
                sub_tab="ITEMS",
                entity_id=top_p["itemCode"],
                action_label=f"{top_p['itemCode']} 원가·마스터 열기",
            )
        )
        lines = ["**제품별 교차 수익성 분석 (매출 - 제조원가 - 무상 AS 비용)**"]
        for p in profitability[:5]:
            lines.append(
                f"• **{p['itemCode']} {p['name']}**: 수주매출 {p['salesRevenueKrw']:,}원 · 제조원가 {p['mfgCostKrw']:,}원 · "
                f"무상 AS {p['warrantyAsCostKrw']:,}원({p['asClaimCount']}건) → **실질 공헌이익 {p['trueMarginKrw']:,}원 ({p['trueMarginPct']}%)**"
            )
        answer_sections.append("\n".join(lines))

    if serial_timelines:
        has_high_specificity_match = True
        for tl in serial_timelines:
            lines = [
                f"**시리얼 통합 이력 추적 ({tl['serialNo']} · {tl['productName']})**",
                f"• **고객 / S-BOM**: {tl['partnerName']} · `{tl['sbomLabel']}` · 출하 {tl['shippedDate']} (보증만료 {tl['warrantyUntil']})",
            ]
            if tl["salesOrder"]:
                lines.append(f"• **연계 수주**: `{tl['salesOrder']['soNo']}` ({tl['salesOrder']['state']} · {tl['salesOrder']['totalKrw']:,}원)")
            if tl["rmaTickets"]:
                for t in tl["rmaTickets"]:
                    lines.append(
                        f"• **RMA 접수 `{t['ticketNo']}`** ({t['receivedDate']}, {t['warrantyType']}, {t['state']}): {t['symptom']} · 청구 {t['chargeKrw']:,}원"
                    )
            else:
                lines.append("• **RMA 접수**: 등록된 고장/수리 이력 없음")
            if tl["linkedNcrs"]:
                lines.append("• **연계 NCR**: " + ", ".join(f"`{n['ncrNo']}`({n['severity']}/{n['state']})" for n in tl["linkedNcrs"]))
            if tl["linkedCapas"]:
                lines.append("• **연계 CAPA 8D**: " + ", ".join(f"`{c['capaNo']}`({c['state']})" for c in tl["linkedCapas"]))
            answer_sections.append("\n".join(lines))

    if cash_forecast:
        cf = cash_forecast
        action_candidates.append(
            _make_item(
                rec_id="AR", domain="sales", domain_label="미수금", code="AR",
                title="수주 미수금 현황", subtitle=f"미수금 {cf['unpaidArKrw']:,}원",
                badge=cf["liquidityRisk"],
                badge_tone="error" if cf["liquidityRisk"] == "위험" else "primary",
                tab="sales", sub_tab="AR", entity_id="AR", action_label="미수금·수주 정산 열기",
            )
        )
        action_candidates.append(
            _make_item(
                rec_id="PO", domain="purchasing", domain_label="발주 예정 지급", code="PO",
                title="미마감 발주 약정액", subtitle=f"{cf['openPoCommitmentKrw']:,}원",
                badge=f"{cf['openPurchaseOrders']}건", badge_tone="warning",
                tab="purchasing", sub_tab="PO", entity_id="PO", action_label="구매 발주(PO) 보기",
            )
        )
        answer_sections.append(
            "\n".join(
                [
                    f"**통합 자금수지 · 30일 현금흐름 예측 (위험도: {cf['liquidityRisk']})**",
                    f"• **유입 예정 (미수 수주 {cf['unpaidSalesOrders']}건)**: +{cf['unpaidArKrw']:,}원",
                    f"• **유출 예정 (진행 발주 PO {cf['openPurchaseOrders']}건)**: -{cf['openPoCommitmentKrw']:,}원",
                    f"• **예상 월 인건비 (4대보험 사업주 부담 포함)**: -{cf['estMonthlyPayrollKrw']:,}원",
                    f"• **30일 순현금흐름 예상**: **{cf['projectedNet30dKrw']:+,}원**",
                ]
            )
        )

    for b in bottleneck_summary:
        action_candidates.append(
            _make_item(
                rec_id=b["id"], domain="workflow", domain_label="병목 그래프", code=b["caseNo"],
                title=b["title"], subtitle=f"병목점수 {b['maxScore']}점",
                badge="BOTTLENECK", badge_tone="error",
                tab="workflow", sub_tab="GRAPH", entity_id=b["id"], action_label=f"{b['caseNo']} 그래프 열기",
            )
        )

    crp_summary = None
    cpk_summary = None
    pm_summary = None
    if want_crp and "production" in allowed_domains:
        from app.services.erp_mfg_ops_service import get_production_schedule_crp, list_subcontract_orders

        crp_ov = get_production_schedule_crp(db)
        sub_ov = list_subcontract_orders(db)
        crp_summary = {"kpis": crp_ov["kpis"], "workCenters": crp_ov["workCenters"], "subcontracts": len(sub_ov["subcontracts"])}
        action_candidates.append(
            _make_item(
                rec_id="PROD-GANTT", domain="production", domain_label="생산 간트·CRP", code="CRP",
                title="설비부하(CRP) · 생산 간트",
                subtitle=f"평균 부하율 {crp_ov['kpis']['avgCrpLoadPct']}% · 과부하 {crp_ov['kpis']['overloadWorkCenters']}개소",
                badge=f"외주 {len(sub_ov['subcontracts'])}건",
                badge_tone="warning" if crp_ov["kpis"]["overloadWorkCenters"] > 0 else "primary",
                tab="production", sub_tab="GANTT", entity_id="GANTT", action_label="생산 간트·CRP 열기",
            )
        )
        lines = [f"**설비부하(CRP) · 생산 간트 현황** (평균 부하율 {crp_summary['kpis']['avgCrpLoadPct']}% · 외주 {crp_summary['subcontracts']}건)"]
        for w in crp_summary["workCenters"][:4]:
            lines.append(f"• `{w['code']}` **{w['name']}**: 배정 {w['scheduledHours']}h / 가용 {w['horizonCapacityHrs']}h (**{w['loadPct']}% · {w['status']}**)")
        answer_sections.append("\n".join(lines))

    if want_cpk and "quality" in allowed_domains:
        from app.services.erp_mfg_ops_service import get_quality_analytics

        qc_an = get_quality_analytics(db)
        cpk_summary = qc_an["kpis"]
        action_candidates.append(
            _make_item(
                rec_id="QC-SPC", domain="quality", domain_label="품질 SPC·Cpk", code="SPC",
                title="검사기준(LSL/USL) · Cpk",
                subtitle=f"평균 Cpk {qc_an['kpis']['avgCpk']} · 관리미달 {qc_an['kpis']['lowCpkCount']}건",
                badge=f"{qc_an['kpis']['specCount']}개 규격",
                badge_tone="error" if qc_an["kpis"]["lowCpkCount"] > 0 else "success",
                tab="quality", sub_tab="SPC", entity_id="SPC", action_label="품질 Cpk·파레토 열기",
            )
        )
        lines = [f"**품질 공정능력(Cpk) · 불량 파레토 분석** (평균 Cpk **{cpk_summary['avgCpk']}** · Cpk<1.0 개선필요 {cpk_summary['lowCpkCount']}건)"]
        for sp in qc_an["specs"][:4]:
            lines.append(f"• `{sp['specCode']}` **{sp['checkItem']}** ({sp['itemCode']}): LSL {sp['lsl']} ~ USL {sp['usl']} {sp['unit']} → **Cpk {sp['cpk']} ({sp['grade']})**")
        answer_sections.append("\n".join(lines))

    if want_pm and "as" in allowed_domains:
        from app.services.erp_mfg_ops_service import list_as_pm_schedules

        pm_ov = list_as_pm_schedules(db)
        pm_summary = pm_ov["kpis"]
        action_candidates.append(
            _make_item(
                rec_id="AS-PM", domain="as", domain_label="AS 정기점검(PM)", code="PM",
                title="예방보전(PM) 점검 일정",
                subtitle=f"지연 {pm_ov['kpis']['overdueCount']}건 · 14일내 도래 {pm_ov['kpis']['dueSoonCount']}건",
                badge=f"총 {pm_ov['kpis']['totalCount']}건",
                badge_tone="warning" if pm_ov["kpis"]["overdueCount"] > 0 else "primary",
                tab="as", sub_tab="PM", entity_id="PM", action_label="AS 정기점검(PM) 열기",
            )
        )
        lines = [f"**AS 정기점검(PM) 현황** (총 {pm_summary['totalCount']}건 · 지연 {pm_summary['overdueCount']}건 · 임박 {pm_summary['dueSoonCount']}건)"]
        for pm in pm_ov["schedules"][:4]:
            lines.append(f"• `{pm['pmNo']}` **{pm['serialNo']}** ({pm['partnerName']}): {pm['title']} · 예정일 {pm['nextDueDate']} ({pm['status']})")
        answer_sections.append("\n".join(lines))

    fa_summary = None
    ap_summary = None
    vendor_summary = None
    if want_fa and "mdm" in allowed_domains:
        from app.services.erp_finance_ops_service import list_fixed_assets

        fa_ov = list_fixed_assets(db)
        fa_summary = fa_ov["kpis"]
        lines = [
            f"**고정자산 · 감가상각 현황 ({fa_ov['kpis']['assetCount']}건)**",
            f"• **총 취득가액**: {fa_ov['kpis']['totalAcqCostKrw']:,}원 · **총 장부가액**: {fa_ov['kpis']['totalBookValueKrw']:,}원 · **월 감가상각비**: {fa_ov['kpis']['monthlyDeprTotalKrw']:,}원",
        ]
        for a in fa_ov["assets"][:4]:
            cap_warn = f" · 세법상 승용차 800만 한도초과 +{a['vehicleAnnualExcessKrw']:,}원" if a["vehicleTaxCapExceeded"] else ""
            lines.append(f"• `{a['assetCode']}` **{a['name']}** ({a['method']}) — 장부가 {a['bookValueKrw']:,}원 / 월상각 {a['estMonthlyDeprKrw']:,}원{cap_warn}")
        answer_sections.append("\n".join(lines))
    if want_ap and "purchasing" in allowed_domains:
        from app.services.erp_finance_ops_service import get_ap_overview

        ap_ov = get_ap_overview(db)
        ap_summary = ap_ov["kpis"]
        answer_sections.append(
            f"**매입채무(AP) 미지급 현황**\n• **총 미지급 잔액**: {ap_ov['kpis']['apOutstandingKrw']:,}원 ({ap_ov['kpis']['openBillsCount']}건) · **30일 초과**: {ap_ov['kpis']['overdueOver30Krw']:,}원"
        )
    if want_vendor and "purchasing" in allowed_domains:
        from app.services.erp_finance_ops_service import get_vendor_scorecard

        sc_ov = get_vendor_scorecard(db)
        vendor_summary = sc_ov["scorecards"][:5]
        lines = ["**공급사 평가표 (품질40 · 납기35 · 단가25)**"]
        for s in vendor_summary:
            lines.append(f"• **{s['partnerName']}** ({s['partnerCode']}): **{s['totalScore']}점 ({s['grade']}등급)** — 품질 {s['qualityScore']} / 납기 {s['deliveryScore']} / 단가 {s['priceScore']}")
        answer_sections.append("\n".join(lines))

    if matched_records and not has_high_specificity_match and not want_cash and not want_bn:
        lines = [f"**전사 ERP 통합 검색 결과 ({len(matched_records)}건)**"]
        for r in matched_records[:8]:
            lines.append(f"• **[{r['domainLabel']}] `{r['code']}` {r['title']}** ({r['badge']}) — {r['subtitle']}")
        answer_sections.append("\n".join(lines))

    actions = _dedupe_actions(action_candidates)

    return {
        "enterprisePulse": enterprise_pulse,
        "inheritedEntity": inherited_entity,
        "partner360": partner_360,
        "item360": item_360,
        "employee360": employee_360,
        "domainInsights": domain_insights,
        "hasHighSpecificityAnswer": has_high_specificity_match,
        "matchedRecords": matched_records[:10],
        "productProfitability": profitability[:8],
        "serialTimelines": serial_timelines,
        "cashFlowForecast": cash_forecast,
        "fixedAssetsSummary": fa_summary,
        "apSummary": ap_summary,
        "vendorScorecard": vendor_summary,
        "crpSummary": crp_summary,
        "cpkSummary": cpk_summary,
        "pmSummary": pm_summary,
        "bottleneckImpact": bottleneck_summary,
        "anomaliesSummary": anomalies_summary,
        "whatIfSimulation": what_if_result,
        "actions": actions,
        "deterministicAnswer": "\n\n".join(answer_sections),
    }
