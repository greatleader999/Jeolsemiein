"""Enterprise global ERP search (RBAC-filtered) & cross-module JeolseAI intelligence engine."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    ErpAsAsset,
    ErpAsTicket,
    ErpBomBaseline,
    ErpCapaAction,
    ErpEcoChangeOrder,
    ErpItem,
    ErpNcrReport,
    ErpPartner,
    ErpPurchaseOrder,
    ErpPurchaseRequest,
    ErpQcInspection,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesQuote,
    ErpStockLot,
    ErpWorkOrder,
    ErpWorkflowBlueprint,
    ErpWorkflowCase,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.workflow_service import evaluate_case_detail

DOC_CODE_RE = re.compile(
    r"\b(SO|QT|PO|PR|WO|ECO|ECR|NCR|CAPA|RMA|SN|LOT|WF|PRD|RAW|SEMI|CUS|SUP|TX|INSP)[-_][A-Za-z0-9_-]+\b",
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
}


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


def global_erp_search(
    db: Session,
    user: User,
    query: str,
    allowed_domains: set[str],
    limit: int = 25,
) -> dict[str, Any]:
    _ = user
    doc_codes, tokens = _extract_tokens(query)
    q_empty = not doc_codes and not tokens
    results: list[dict[str, Any]] = []

    if "workflow" in allowed_domains:
        cases = db.query(ErpWorkflowCase).order_by(ErpWorkflowCase.updated_at.desc()).limit(80).all()
        for c in cases:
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
                            domain_label="워크플로우 스튜디오",
                            code=bp.blueprint_code,
                            title=bp.name,
                            subtitle=bp.description[:90],
                            badge=f"v{bp.version} {bp.state}",
                            badge_tone="primary",
                            tab="workflow",
                            sub_tab="STUDIO",
                            entity_id=bp.id,
                            action_label=f"{bp.blueprint_code} 스튜디오 편집",
                            score=sc,
                        )
                    )

    if "sales" in allowed_domains:
        for so in db.query(ErpSalesOrder).order_by(ErpSalesOrder.created_at.desc()).limit(80).all():
            sc = 12 if q_empty and so.state != "PAID" else _match_score(tokens, doc_codes, so.so_no, so.partner_code, so.partner_name, so.state, so.note)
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
        for so in db.query(ErpSalesOrder).all():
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
) -> dict[str, Any]:
    q_raw = (question or "").strip()
    ql = q_raw.lower()
    doc_codes, tokens = _extract_tokens(q_raw)

    search_res = global_erp_search(db, user, q_raw, allowed_domains, limit=12) if (doc_codes or tokens) else {"results": []}
    matched_records = [r for r in search_res["results"] if r["domain"] not in {"ledger", "payroll"}] if doc_codes or any(
        k in ql
        for k in (
            "수주",
            "견적",
            "발주",
            "구매",
            "재고",
            "자재",
            "lot",
            "작업지시",
            "생산",
            "bom",
            "eco",
            "ecr",
            "ncr",
            "capa",
            "rma",
            "시리얼",
            "보증",
            "진마진",
            "수익성",
            "원가",
            "자금수지",
            "유동성",
            "미수금",
            "미지급",
            "병목",
            "워크플로우",
        )
    ) else []

    want_margin = any(k in ql for k in ("진마진", "수익성", "공헌이익", "마진", "실원가"))
    want_serial = any(k in ql for k in ("sn-", "시리얼", "rma", "보증", "as이력", "as 이력")) or any(
        c.startswith("SN-") for c in doc_codes
    )
    want_cash = any(k in ql for k in ("자금수지", "자금 부족", "현금흐름", "유동성", "미수금", "미지급", "캐시플로", "13주"))
    want_bn = any(k in ql for k in ("병목", "지연", "워크플로우", "결재"))
    want_fa = any(k in ql for k in ("고정자산", "감가상각", "장부가액"))
    want_ap = any(k in ql for k in ("매입채무", "ap", "외상매입", "지급대금"))
    want_vendor = any(k in ql for k in ("공급사 평가", "벤더", "scorecard", "협력사 평가"))
    want_crp = any(k in ql for k in ("설비부하", "간트", "crp", "외주", "임가공"))
    want_cpk = any(k in ql for k in ("cpk", "공정능력", "파레토", "검사기준", "lsl", "usl"))
    want_pm = any(k in ql for k in ("정기점검", "예방보전", "pm", "점검일정"))

    product_codes = [c for c in doc_codes if c.startswith(("PRD-", "SEMI-"))]
    profitability = _compute_product_profitability(db, allowed_domains, product_codes) if (want_margin or product_codes) else []
    serial_timelines = _trace_serial_timelines(db, allowed_domains, doc_codes, ql) if want_serial else []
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
    if profitability:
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
    if cash_forecast:
        action_candidates.append(
            _make_item(
                rec_id="AR",
                domain="sales",
                domain_label="미수금",
                code="AR",
                title="수주 미수금 현황",
                subtitle=f"미수금 {cash_forecast['unpaidArKrw']:,}원",
                badge=cash_forecast["liquidityRisk"],
                badge_tone="error" if cash_forecast["liquidityRisk"] == "위험" else "primary",
                tab="sales",
                sub_tab="AR",
                entity_id="AR",
                action_label="미수금·수주 정산 열기",
            )
        )
        action_candidates.append(
            _make_item(
                rec_id="PO",
                domain="purchasing",
                domain_label="발주 예정 지급",
                code="PO",
                title="미마감 발주 약정액",
                subtitle=f"{cash_forecast['openPoCommitmentKrw']:,}원",
                badge=f"{cash_forecast['openPurchaseOrders']}건",
                badge_tone="warning",
                tab="purchasing",
                sub_tab="PO",
                entity_id="PO",
                action_label="구매 발주(PO) 보기",
            )
        )
    for b in bottleneck_summary:
        action_candidates.append(
            _make_item(
                rec_id=b["id"],
                domain="workflow",
                domain_label="병목 그래프",
                code=b["caseNo"],
                title=b["title"],
                subtitle=f"병목점수 {b['maxScore']}점",
                badge="BOTTLENECK",
                badge_tone="error",
                tab="workflow",
                sub_tab="GRAPH",
                entity_id=b["id"],
                action_label=f"{b['caseNo']} 그래프 열기",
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
                rec_id="PROD-GANTT",
                domain="production",
                domain_label="생산 간트·CRP",
                code="CRP",
                title="설비부하(CRP) · 생산 간트",
                subtitle=f"평균 부하율 {crp_ov['kpis']['avgCrpLoadPct']}% · 과부하 {crp_ov['kpis']['overloadWorkCenters']}개소",
                badge=f"외주 {len(sub_ov['subcontracts'])}건",
                badge_tone="warning" if crp_ov["kpis"]["overloadWorkCenters"] > 0 else "primary",
                tab="production",
                sub_tab="GANTT",
                entity_id="GANTT",
                action_label="생산 간트·CRP 열기",
            )
        )
    if want_cpk and "quality" in allowed_domains:
        from app.services.erp_mfg_ops_service import get_quality_analytics

        qc_an = get_quality_analytics(db)
        cpk_summary = qc_an["kpis"]
        action_candidates.append(
            _make_item(
                rec_id="QC-SPC",
                domain="quality",
                domain_label="품질 SPC·Cpk",
                code="SPC",
                title="검사기준(LSL/USL) · Cpk",
                subtitle=f"평균 Cpk {qc_an['kpis']['avgCpk']} · 관리미달 {qc_an['kpis']['lowCpkCount']}건",
                badge=f"{qc_an['kpis']['specCount']}개 규격",
                badge_tone="error" if qc_an["kpis"]["lowCpkCount"] > 0 else "success",
                tab="quality",
                sub_tab="SPC",
                entity_id="SPC",
                action_label="품질 Cpk·파레토 열기",
            )
        )
    if want_pm and "as" in allowed_domains:
        from app.services.erp_mfg_ops_service import list_as_pm_schedules

        pm_ov = list_as_pm_schedules(db)
        pm_summary = pm_ov["kpis"]
        action_candidates.append(
            _make_item(
                rec_id="AS-PM",
                domain="as",
                domain_label="AS 정기점검(PM)",
                code="PM",
                title="예방보전(PM) 점검 일정",
                subtitle=f"지연 {pm_ov['kpis']['overdueCount']}건 · 14일내 도래 {pm_ov['kpis']['dueSoonCount']}건",
                badge=f"총 {pm_ov['kpis']['totalCount']}건",
                badge_tone="warning" if pm_ov["kpis"]["overdueCount"] > 0 else "primary",
                tab="as",
                sub_tab="PM",
                entity_id="PM",
                action_label="AS 정기점검(PM) 열기",
            )
        )

    actions = _dedupe_actions(action_candidates)

    # Compose deterministic SQL-grounded Markdown answer for offline / fallback accuracy
    answer_sections: list[str] = []
    if profitability:
        lines = ["**제품별 교차 수익성 분석 (매출 - 제조원가 - 무상 AS 비용)**"]
        for p in profitability[:5]:
            lines.append(
                f"• **{p['itemCode']} {p['name']}**: 수주매출 {p['salesRevenueKrw']:,}원 · 제조원가 {p['mfgCostKrw']:,}원 · "
                f"무상 AS {p['warrantyAsCostKrw']:,}원({p['asClaimCount']}건) → **실질 공헌이익 {p['trueMarginKrw']:,}원 ({p['trueMarginPct']}%)**"
            )
        answer_sections.append("\n".join(lines))

    if serial_timelines:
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
                lines.append(
                    "• **연계 NCR**: " + ", ".join(f"`{n['ncrNo']}`({n['severity']}/{n['state']})" for n in tl["linkedNcrs"])
                )
            if tl["linkedCapas"]:
                lines.append(
                    "• **연계 CAPA 8D**: " + ", ".join(f"`{c['capaNo']}`({c['state']})" for c in tl["linkedCapas"])
                )
            answer_sections.append("\n".join(lines))

    if cash_forecast:
        cf = cash_forecast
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

    if matched_records and not answer_sections and not want_bn:
        lines = [f"**전사 ERP 통합 검색 결과 ({len(matched_records)}건)**"]
        for r in matched_records[:8]:
            lines.append(f"• **[{r['domainLabel']}] `{r['code']}` {r['title']}** ({r['badge']}) — {r['subtitle']}")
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
    if crp_summary:
        lines = [
            f"**설비부하(CRP) · 생산 간트 및 외주 현황** (평균 부하율 {crp_summary['kpis']['avgCrpLoadPct']}% · 외주 {crp_summary['subcontracts']}건)",
        ]
        for w in crp_summary["workCenters"][:4]:
            lines.append(f"• `{w['code']}` **{w['name']}**: 배정 {w['scheduledHours']}h / 가용 {w['horizonCapacityHrs']}h (**{w['loadPct']}% · {w['status']}**)")
        answer_sections.append("\n".join(lines))
    if cpk_summary:
        from app.services.erp_mfg_ops_service import get_quality_analytics

        qc_det = get_quality_analytics(db)
        lines = [
            f"**품질 공정능력(Cpk) · 불량 파레토 분석** (평균 Cpk **{cpk_summary['avgCpk']}** · Cpk<1.0 개선필요 {cpk_summary['lowCpkCount']}건)",
        ]
        for sp in qc_det["specs"][:4]:
            lines.append(f"• `{sp['specCode']}` **{sp['checkItem']}** ({sp['itemCode']}): LSL {sp['lsl']} ~ USL {sp['usl']} {sp['unit']} → **Cpk {sp['cpk']} ({sp['grade']})**")
        answer_sections.append("\n".join(lines))
    if pm_summary:
        from app.services.erp_mfg_ops_service import list_as_pm_schedules

        pm_det = list_as_pm_schedules(db)
        lines = [
            f"**AS 정기점검(PM) 현황** (총 {pm_summary['totalCount']}건 · 지연 {pm_summary['overdueCount']}건 · 임박 {pm_summary['dueSoonCount']}건)",
        ]
        for pm in pm_det["schedules"][:4]:
            lines.append(f"• `{pm['pmNo']}` **{pm['serialNo']}** ({pm['partnerName']}): {pm['title']} · 예정일 {pm['nextDueDate']} ({pm['status']})")
        answer_sections.append("\n".join(lines))

    return {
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
        "actions": actions,
        "deterministicAnswer": "\n\n".join(answer_sections),
    }
