"""Sprint 5-4: Monthly/Year-End Closing Cockpit (10 steps), FX Revaluation, and One-Click Document Dispatch."""

from __future__ import annotations

import calendar
import os
import re
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ConfigTaxRate,
    ErpApPayment,
    ErpCurrencyRate,
    ErpDocDispatchLog,
    ErpEliminationEntry,
    ErpExpenseClaim,
    ErpFixedAsset,
    ErpLegalEntity,
    ErpPartner,
    ErpPeriodLock,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpSalesOrder,
    ErpSalesQuote,
    ErpStockCount,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.enterprise_ops_v5_service import list_budgets_bva
from app.services.erp_crud_service import next_doc_no
from app.services.inventory_service import assert_period_unlocked
from app.services.ledger_service import add_ledger_entry

_YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DOC_TYPE_LABELS = {
    "QUOTE": "견적서",
    "SO": "수주확인서",
    "PO": "구매발주서",
    "STATEMENT": "거래명세서",
    "PAYSLIP": "급여명세서",
}


def _normalize_period_ym(period_ym: str) -> str:
    ym = str(period_ym or "").strip()[:7]
    if not _YM_RE.match(ym):
        raise ValueError("대상 연월 형식은 YYYY-MM 이어야 합니다. (예: 2026-12)")
    return ym


def _period_end_date(ym: str) -> str:
    year_i, mon_i = int(ym[:4]), int(ym[5:7])
    last_day = calendar.monthrange(year_i, mon_i)[1]
    return f"{ym}-{last_day:02d}"


def _smtp_configured() -> bool:
    return bool(
        (os.getenv("SMTP_HOST") or "").strip()
        and (os.getenv("SMTP_USER") or "").strip()
        and (os.getenv("SMTP_PASS") or "").strip()
    )


def compute_fx_revaluation(
    db: Session,
    period_ym: str,
    closing_rates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate unrealized FX gain/loss on open foreign-currency AR (SO) and AP (PO)."""
    ym = _normalize_period_ym(period_ym)
    rates_used: dict[str, float] = {"KRW": 1.0}
    for cr in db.query(ErpCurrencyRate).all():
        rates_used[(cr.currency or "KRW").upper()] = float(cr.krw_rate or 1.0)
    if closing_rates:
        for k, v in closing_rates.items():
            cur = str(k or "").strip().upper()
            try:
                num = float(v)
            except (TypeError, ValueError):
                continue
            if cur and cur != "KRW" and num > 0:
                rates_used[cur] = num

    items: list[dict[str, Any]] = []

    # Open Foreign AR (Sales Orders)
    so_rows = (
        db.query(ErpSalesOrder)
        .filter(ErpSalesOrder.currency != "KRW")
        .order_by(ErpSalesOrder.so_no.asc())
        .all()
    )
    for so in so_rows:
        cur = (so.currency or "KRW").upper()
        if cur == "KRW" or so.state in {"CANCELLED", "CLOSED"}:
            continue
        total_foreign = float(so.total_supply or 0.0) + float(so.total_vat or 0.0)
        book_rate = float(so.exchange_rate or 1.0)
        book_total_krw = float(so.total_krw or round(total_foreign * book_rate))
        paid_krw = float(so.paid_krw or 0.0)
        if book_total_krw <= 0 or total_foreign <= 0:
            continue
        unpaid_ratio = max(0.0, min(1.0, (book_total_krw - paid_krw) / book_total_krw))
        foreign_open = round(total_foreign * unpaid_ratio, 4)
        if foreign_open <= 0.0001:
            continue
        closing_rate = float(rates_used.get(cur, book_rate))
        book_krw = int(round(foreign_open * book_rate))
        revalued_krw = int(round(foreign_open * closing_rate))
        fx_diff_krw = revalued_krw - book_krw
        items.append(
            {
                "category": "AR",
                "categoryLabel": "외상매출(수주)",
                "docNo": so.so_no,
                "partnerName": so.partner_name,
                "currency": cur,
                "foreignOpenAmt": round(foreign_open, 2),
                "bookRate": round(book_rate, 2),
                "closingRate": round(closing_rate, 2),
                "bookKrw": book_krw,
                "revaluedKrw": revalued_krw,
                "fxDiffKrw": fx_diff_krw,
                "effectLabel": "외화환산이익" if fx_diff_krw > 0 else ("외화환산손실" if fx_diff_krw < 0 else "변동없음"),
            }
        )

    # Open Foreign AP (Purchase Orders)
    ap_paid_by_po: dict[str, float] = {}
    for p in db.query(ErpApPayment).all():
        ap_paid_by_po[p.po_id] = ap_paid_by_po.get(p.po_id, 0.0) + float(p.amount_krw or 0.0)

    po_rows = (
        db.query(ErpPurchaseOrder)
        .filter(ErpPurchaseOrder.currency != "KRW")
        .order_by(ErpPurchaseOrder.po_no.asc())
        .all()
    )
    for po in po_rows:
        cur = (po.currency or "KRW").upper()
        if cur == "KRW" or po.state in {"CANCELLED", "CLOSED"}:
            continue
        total_foreign = float(po.total_supply or 0.0) + float(po.total_vat or 0.0)
        book_rate = float(po.exchange_rate or 1.0)
        book_total_krw = round(total_foreign * book_rate)
        paid_krw = ap_paid_by_po.get(po.id, 0.0)
        if book_total_krw <= 0 or total_foreign <= 0:
            continue
        unpaid_ratio = max(0.0, min(1.0, (book_total_krw - paid_krw) / book_total_krw))
        foreign_open = round(total_foreign * unpaid_ratio, 4)
        if foreign_open <= 0.0001:
            continue
        closing_rate = float(rates_used.get(cur, book_rate))
        book_krw = int(round(foreign_open * book_rate))
        revalued_krw = int(round(foreign_open * closing_rate))
        # AP liability drops when closing rate drops -> FX gain (> 0)
        fx_diff_krw = book_krw - revalued_krw
        items.append(
            {
                "category": "AP",
                "categoryLabel": "외상매입(발주)",
                "docNo": po.po_no,
                "partnerName": po.partner_name,
                "currency": cur,
                "foreignOpenAmt": round(foreign_open, 2),
                "bookRate": round(book_rate, 2),
                "closingRate": round(closing_rate, 2),
                "bookKrw": book_krw,
                "revaluedKrw": revalued_krw,
                "fxDiffKrw": fx_diff_krw,
                "effectLabel": "외화환산이익" if fx_diff_krw > 0 else ("외화환산손실" if fx_diff_krw < 0 else "변동없음"),
            }
        )

    total_gain_krw = sum(int(x["fxDiffKrw"]) for x in items if int(x["fxDiffKrw"]) > 0)
    total_loss_krw = sum(abs(int(x["fxDiffKrw"])) for x in items if int(x["fxDiffKrw"]) < 0)
    net_fx_diff_krw = sum(int(x["fxDiffKrw"]) for x in items)

    existing_tx = (
        db.query(TxLedger)
        .filter(
            TxLedger.source_doc_type == "FX_REVAL",
            TxLedger.source_doc_id == f"FXREVAL-{ym}",
        )
        .first()
    )

    # 앞선 달에 이미 원장에 반영한 환산손익 (취득 환율 기준 누적 차액이므로 이번 달에는 그 증감분만 전기한다)
    prior_posted_net = 0
    for t in db.query(TxLedger).filter(TxLedger.source_doc_type == "FX_REVAL").all():
        if str(t.source_doc_id or "") >= f"FXREVAL-{ym}":
            continue
        amt = int(t.supply_amt or 0)
        prior_posted_net += amt if str(t.account_code or "") == "외화환산이익" else -amt

    return {
        "periodYm": ym,
        "ratesUsed": rates_used,
        "priorPostedNetKrw": prior_posted_net,
        "incrementalNetKrw": net_fx_diff_krw - prior_posted_net,
        "items": items,
        "openDocCount": len(items),
        "totalGainKrw": total_gain_krw,
        "totalLossKrw": total_loss_krw,
        "netFxDiffKrw": net_fx_diff_krw,
        "alreadyPostedTxId": existing_tx.tx_id if existing_tx else "",
    }


def post_fx_revaluation_to_ledger(
    db: Session,
    period_ym: str,
    actor: User,
    closing_rates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Post period-end FX revaluation gain/loss entry to TxLedger idempotently (respecting Period Lock)."""
    ym = _normalize_period_ym(period_ym)
    end_date = _period_end_date(ym)
    assert_period_unlocked(db, end_date)

    res = compute_fx_revaluation(db, ym, closing_rates=closing_rates)
    if res["alreadyPostedTxId"]:
        raise ValueError(f"{ym} 기말 외화환산평가 전표가 이미 원장에 반영되었습니다 ({res['alreadyPostedTxId']}).")

    net_diff = int(res.get("incrementalNetKrw", res["netFxDiffKrw"]))
    if net_diff == 0:
        raise ValueError("직전 평가 대비 외화환산 증감액이 0원이므로 원장 전표를 생성할 필요가 없습니다.")

    is_gain = net_diff > 0
    tx_id = f"TXFX-{ym.replace('-', '')}"
    if db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
        raise ValueError(f"{ym} 외화환산평가 전표({tx_id})가 이미 존재합니다.")

    acct = "외화환산이익" if is_gain else "외화환산손실"
    created = add_ledger_entry(
        db,
        {
            "id": tx_id,
            "date": end_date,
            "type": "매출" if is_gain else "비용",
            "evidence": "대체전표",
            "vendor": "기말 외화환산평가",
            "desc": f"[{ym}] 기말 외화 채권/채무 환산평가 ({acct} · 대상 {res['openDocCount']}건 · 누계 {res['netFxDiffKrw']:+,}원 중 직전 반영 {res.get('priorPostedNetKrw', 0):+,}원 제외 · 영업외손익 · 작성:{actor.name})",
            "supply": abs(net_diff),
            "vat": 0,
            "acct": acct,
            "deduct": "N",
            "confirmed": "Y",
            "aiConfidence": 1.0,
        },
    )
    row = db.query(TxLedger).filter(TxLedger.tx_id == created["id"]).first()
    if row is not None:
        row.source_doc_type = "FX_REVAL"
        row.source_doc_id = f"FXREVAL-{ym}"
        db.commit()

    return {
        "ok": True,
        "txId": created["id"],
        "periodYm": ym,
        "netFxDiffKrw": net_diff,
        "accountCode": acct,
        "revaluation": {**res, "alreadyPostedTxId": created["id"]},
    }


def get_closing_cockpit(db: Session, period_ym: str) -> dict[str, Any]:
    """Evaluate 10 monthly/year-end closing checklist items from live DB state."""
    ym = _normalize_period_ym(period_ym)
    year_i = int(ym[:4])

    # 1. Unconfirmed ledger entries in target month
    unconf_cnt = (
        db.query(TxLedger)
        .filter(TxLedger.tx_date.like(f"{ym}-%"), TxLedger.confirmed != "Y")
        .count()
    )

    # 2. Received POs awaiting 3-Way Match
    received_po_ids = [
        r.id for r in db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.state == "RECEIVED").all()
    ]
    pending_match_cnt = 0
    if received_po_ids:
        pending_match_cnt = (
            db.query(ErpPurchaseOrderLine)
            .filter(
                ErpPurchaseOrderLine.po_id.in_(received_po_ids),
                ErpPurchaseOrderLine.match_state != "MATCHED",
            )
            .count()
        )

    # 3. Open stock counts not yet posted/matched
    open_stock_cnt = (
        db.query(ErpStockCount)
        .filter(~ErpStockCount.state.in_(["MATCHED", "ADJUSTED", "POSTED", "CLOSED"]))
        .count()
    )

    # 4. Fixed assets monthly depreciation posted
    active_assets_cnt = db.query(ErpFixedAsset).filter(ErpFixedAsset.status == "ACTIVE").count()
    depr_tx_cnt = (
        db.query(TxLedger)
        .filter(
            TxLedger.tx_date.like(f"{ym}-%"),
            TxLedger.confirmed != "N",
            (TxLedger.tx_id == f"TXDEPR-{ym.replace('-', '')}")
            | (TxLedger.description.like("%감가상각%")),
        )
        .count()
    )
    depr_done = active_assets_cnt == 0 or depr_tx_cnt > 0

    # 5. Payroll posting presence
    payroll_cnt = (
        db.query(TxLedger)
        .filter(
            TxLedger.tx_date.like(f"{ym}-%"),
            TxLedger.confirmed != "N",
            # 퇴직급여충당금 전입 전표만 있는 달을 급여 반영 완료로 보지 않는다
            ~TxLedger.account_code.like("%퇴직%"),
            (TxLedger.account_code.like("%급여%")) | (TxLedger.account_code == "인건비"),
        )
        .count()
    )

    # 6. FX Revaluation
    fx_res = compute_fx_revaluation(db, ym)
    fx_done = (
        fx_res["openDocCount"] == 0
        or bool(fx_res["alreadyPostedTxId"])
        or int(fx_res["netFxDiffKrw"]) == 0
    )

    # 7. Intercompany elimination (for multi-entity)
    sub_cnt = (
        db.query(ErpLegalEntity)
        .filter(ErpLegalEntity.is_active == True, ErpLegalEntity.entity_role != "PARENT")  # noqa: E712
        .count()
    )
    elim_cnt = (
        db.query(ErpEliminationEntry)
        .filter(ErpEliminationEntry.period_ym.like(f"{year_i}%"))
        .count()
    )
    consol_done = sub_cnt == 0 or elim_cnt > 0

    # 8. Budget overrun & pending tax rate drafts
    bva = list_budgets_bva(db, year=year_i)
    budget_over_cnt = int((bva.get("kpis") or {}).get("overCount") or 0)
    pending_tax_cnt = db.query(ConfigTaxRate).filter(ConfigTaxRate.status == "PENDING").count()

    # 9. Expense claims awaiting approval
    pending_exp_cnt = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.state == "SUBMITTED").count()

    # 10. Period lock
    lock_row = db.query(ErpPeriodLock).filter(ErpPeriodLock.period_ym == ym).first()
    is_locked = bool(lock_row and lock_row.locked)

    steps = [
        {
            "stepNo": 1,
            "key": "unconfirmed_ledger",
            "title": "미확정 전표 정리·증빙 검토",
            "status": "DONE" if unconf_cnt == 0 else "ACTION_REQUIRED",
            "pendingCount": unconf_cnt,
            "detail": f"{ym} 미확정 전표 {unconf_cnt}건" if unconf_cnt else f"{ym} 전표 전체 확정 완료",
            "actionTab": "ledger",
            "actionSubTab": "",
        },
        {
            "stepNo": 2,
            "key": "three_way_match",
            "title": "구매 입고 · 3-Way 매칭 검증",
            "status": "DONE" if pending_match_cnt == 0 else "ACTION_REQUIRED",
            "pendingCount": pending_match_cnt,
            "detail": f"입고완료 미매칭 품목 {pending_match_cnt}건" if pending_match_cnt else "입고 발주 전체 매칭 완료",
            "actionTab": "purchasing",
            "actionSubTab": "PO",
        },
        {
            "stepNo": 3,
            "key": "stock_count",
            "title": "재고 실사 · 차이 조정 반영",
            "status": "DONE" if open_stock_cnt == 0 else "ACTION_REQUIRED",
            "pendingCount": open_stock_cnt,
            "detail": f"미확정 재고실사 {open_stock_cnt}건" if open_stock_cnt else "재고 실사 차이 반영 완료",
            "actionTab": "inventory",
            "actionSubTab": "COUNT",
        },
        {
            "stepNo": 4,
            "key": "depreciation",
            "title": "고정자산 월 감가상각 원장 전기",
            "status": "DONE" if depr_done else "ACTION_REQUIRED",
            "pendingCount": 0 if depr_done else active_assets_cnt,
            "detail": f"감가상각 전표 {depr_tx_cnt}건 전기 완료" if depr_done else f"활성 자산 {active_assets_cnt}건 월 상각비 미전기",
            "actionTab": "mdm",
            "actionSubTab": "ASSETS",
        },
        {
            "stepNo": 5,
            "key": "payroll_post",
            "title": "당월 급여 · 4대보험 원장 반영",
            "status": "DONE" if payroll_cnt > 0 else "ACTION_REQUIRED",
            "pendingCount": 0 if payroll_cnt > 0 else 1,
            "detail": f"{ym} 급여/인건비 전표 {payroll_cnt}건 반영" if payroll_cnt else f"{ym} 급여 결산 전표 미확인",
            "actionTab": "payroll",
            "actionSubTab": "PAYROLL",
        },
        {
            "stepNo": 6,
            "key": "fx_reval",
            "title": "기말 외화 채권·채무 환산평가",
            "status": "DONE" if fx_done else "ACTION_REQUIRED",
            "pendingCount": 0 if fx_done else fx_res["openDocCount"],
            "detail": (
                f"평가전표 반영 완료 ({fx_res['alreadyPostedTxId']})"
                if fx_res["alreadyPostedTxId"]
                else (
                    "외화 미결 잔액 없음"
                    if fx_res["openDocCount"] == 0
                    else f"미평가 외화문서 {fx_res['openDocCount']}건 (순 {fx_res['netFxDiffKrw']:+,}원)"
                )
            ),
            "actionTab": "mdm",
            "actionSubTab": "CLOSING",
        },
        {
            "stepNo": 7,
            "key": "consolidation",
            "title": "다법인 내부거래 제거 점검",
            "status": "DONE" if consol_done else "INFO",
            "pendingCount": 0 if consol_done else sub_cnt,
            "detail": (
                "단독 법인(중소기업 모드) · 해당없음"
                if sub_cnt == 0
                else (f"자회사 {sub_cnt}곳 · 제거분개 {elim_cnt}건 완료" if elim_cnt else f"자회사 {sub_cnt}곳 제거분개 권장")
            ),
            "actionTab": "settings",
            "actionSubTab": "",
        },
        {
            "stepNo": 8,
            "key": "budget_tax",
            "title": "예산 초과 · 세율 개정안 점검",
            "status": "DONE" if (budget_over_cnt == 0 and pending_tax_cnt == 0) else "ACTION_REQUIRED",
            "pendingCount": budget_over_cnt + pending_tax_cnt,
            "detail": (
                "예산 한도 내 · 세율 확정 상태"
                if (budget_over_cnt == 0 and pending_tax_cnt == 0)
                else f"예산초과 {budget_over_cnt}건 · 미승인 세율 {pending_tax_cnt}건"
            ),
            "actionTab": "mdm",
            "actionSubTab": "BUDGET",
        },
        {
            "stepNo": 9,
            "key": "expense_claims",
            "title": "임직원 경비 지출결의 승인·전기",
            "status": "DONE" if pending_exp_cnt == 0 else "ACTION_REQUIRED",
            "pendingCount": pending_exp_cnt,
            "detail": f"결재 대기 지출결의 {pending_exp_cnt}건" if pending_exp_cnt else "지출결의 전원 승인·전기 완료",
            "actionTab": "payroll",
            "actionSubTab": "EXPENSE",
        },
        {
            "stepNo": 10,
            "key": "period_lock",
            "title": "회계 · 재고 기간 마감 잠금",
            "status": "DONE" if is_locked else "ACTION_REQUIRED",
            "pendingCount": 0 if is_locked else 1,
            "detail": f"{ym} 마감 잠금 완료 ({lock_row.note or '소급 차단'})" if is_locked else f"{ym} 마감 잠금 전 (수정 가능 상태)",
            "actionTab": "mdm",
            "actionSubTab": "PERIOD",
        },
    ]

    done_count = sum(1 for s in steps if s["status"] == "DONE")
    readiness_pct = round(done_count / len(steps) * 100.0, 1)

    return {
        "periodYm": ym,
        "isLocked": is_locked,
        "lockNote": lock_row.note if lock_row else "",
        "doneCount": done_count,
        "totalSteps": len(steps),
        "readinessPct": readiness_pct,
        "steps": steps,
    }


def _company_sender_name(db: Session) -> str:
    row = db.query(CompanyConfig).filter(CompanyConfig.key == "company_name").first()
    return (row.value if row and row.value else "아인엑스(주)").strip()


def _partner_email_for_code(db: Session, partner_code: str) -> str:
    if not partner_code:
        return ""
    p = db.query(ErpPartner).filter(ErpPartner.partner_code == partner_code).first()
    return (p.contact_email or "").strip() if p else ""


def preview_doc_dispatch(db: Session, doc_type: str, doc_no: str) -> dict[str, Any]:
    """Build Korean subject & email/copy body preview for QUOTE, SO, PO, STATEMENT, or PAYSLIP."""
    dtype = str(doc_type or "SO").strip().upper()
    if dtype not in _DOC_TYPE_LABELS:
        raise ValueError("지원하지 않는 문서 유형입니다. (QUOTE/SO/PO/STATEMENT/PAYSLIP)")
    dno = str(doc_no or "").strip()
    if not dno:
        raise ValueError("문서번호(또는 사번/거래처코드)를 입력하세요.")

    sender_co = _company_sender_name(db)
    partner_name = ""
    recipient_email = ""
    amount_text = "-"
    date_text = ""
    extra_note = ""

    if dtype == "QUOTE":
        q = db.query(ErpSalesQuote).filter(ErpSalesQuote.quote_no == dno).first()
        if not q:
            raise ValueError(f"견적서({dno})를 찾을 수 없습니다.")
        partner_name = q.partner_name
        recipient_email = _partner_email_for_code(db, q.partner_code)
        amount_text = f"{(q.total_supply + q.total_vat):,.0f} {q.currency}"
        date_text = q.quote_date or "-"
        extra_note = f"유효기한: {q.valid_until or '-'}"
    elif dtype == "SO":
        so = db.query(ErpSalesOrder).filter(ErpSalesOrder.so_no == dno).first()
        if not so:
            raise ValueError(f"수주서({dno})를 찾을 수 없습니다.")
        partner_name = so.partner_name
        recipient_email = _partner_email_for_code(db, so.partner_code)
        amount_text = f"{(so.total_supply + so.total_vat):,.0f} {so.currency} (원화환산 {so.total_krw:,.0f}원)"
        date_text = so.order_date or "-"
        extra_note = f"납기예정일: {so.due_date or '-'} / 상태: {so.state}"
    elif dtype == "PO":
        po = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.po_no == dno).first()
        if not po:
            raise ValueError(f"구매발주서({dno})를 찾을 수 없습니다.")
        partner_name = po.partner_name
        recipient_email = _partner_email_for_code(db, po.partner_code)
        amount_text = f"{(po.total_supply + po.total_vat):,.0f} {po.currency}"
        date_text = po.order_date or "-"
        extra_note = f"입고예정일: {po.expected_date or '-'} / 상태: {po.state}"
    elif dtype == "STATEMENT":
        so = db.query(ErpSalesOrder).filter(ErpSalesOrder.so_no == dno).first()
        if so:
            partner_name = so.partner_name
            recipient_email = _partner_email_for_code(db, so.partner_code)
            amount_text = f"{so.total_krw:,.0f} KRW"
            date_text = so.order_date or "-"
        else:
            p = db.query(ErpPartner).filter(ErpPartner.partner_code == dno).first()
            partner_name = p.name if p else dno
            recipient_email = (p.contact_email or "") if p else ""
            date_text = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        extra_note = "거래 내역 및 세금계산서 확인용"
    else:  # PAYSLIP
        emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == dno).first()
        if emp:
            partner_name = f"{emp.name} ({emp.employment_type})"
            recipient_email = emp.email or ""
            amount_text = f"기본급 {emp.base_salary:,}원"
        else:
            partner_name = dno
        date_text = datetime.now(timezone.utc).strftime("%Y-%m")
        extra_note = "당월 급여명세서 안내"

    label = _DOC_TYPE_LABELS[dtype]
    subject = f"[{sender_co}] {label} ({dno}) 발송 안내 — {partner_name}"
    body_lines = [
        f"안녕하십니까, {sender_co} 재무·운영팀입니다.",
        "",
        f"요청하신 {label} 내역을 아래와 같이 안내드립니다.",
        f"- 문서번호: {dno}",
        f"- 수신처: {partner_name}",
        f"- 기준일자: {date_text}",
        f"- 합계금액: {amount_text}",
    ]
    if extra_note:
        body_lines.append(f"- 비고: {extra_note}")
    body_lines.extend(["", "내용 확인 후 회신 부탁드립니다. 감사합니다."])
    smtp_ok = _smtp_configured()

    return {
        "docType": dtype,
        "docTypeLabel": label,
        "docNo": dno,
        "partnerName": partner_name,
        "recipientEmail": recipient_email,
        "subject": subject,
        "bodyPreview": "\n".join(body_lines),
        "smtpConfigured": smtp_ok,
        "recommendedChannel": "EMAIL_SMTP" if smtp_ok else "MANUAL_PDF_COPY",
    }


def _serialize_dispatch(row: ErpDocDispatchLog) -> dict[str, Any]:
    return {
        "id": row.id,
        "dispatchNo": row.dispatch_no,
        "docType": row.doc_type,
        "docTypeLabel": _DOC_TYPE_LABELS.get(row.doc_type, row.doc_type),
        "docNo": row.doc_no,
        "partnerName": row.partner_name,
        "recipientEmail": row.recipient_email,
        "channel": row.channel,
        "subject": row.subject,
        "bodyPreview": row.body_preview,
        "status": row.status,
        "errorMessage": row.error_message,
        "sentBy": row.sent_by,
        "sentAt": row.sent_at.isoformat() if row.sent_at else "",
    }


def dispatch_erp_document(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    """Dispatch an ERP document via SMTP when configured, or record SME manual PDF/copy delivery."""
    dtype = str(payload.get("docType") or "SO").strip().upper()
    dno = str(payload.get("docNo") or "").strip()
    preview = preview_doc_dispatch(db, dtype, dno)

    partner_name = str(payload.get("partnerName") or preview["partnerName"]).strip()
    recipient_email = str(payload.get("recipientEmail") or preview["recipientEmail"]).strip()
    subject = str(payload.get("subject") or preview["subject"]).strip()[:250]
    body_preview = str(payload.get("bodyPreview") or preview["bodyPreview"]).strip()
    req_channel = str(payload.get("channel") or "AUTO").strip().upper()

    smtp_ok = _smtp_configured()
    use_smtp = req_channel == "EMAIL_SMTP" or (req_channel == "AUTO" and smtp_ok and bool(recipient_email))

    channel = "MANUAL_PDF_COPY"
    status = "RECORDED_MANUAL"
    error_message = ""

    if use_smtp:
        channel = "EMAIL_SMTP"
        if not smtp_ok:
            status = "FAILED"
            error_message = "SMTP 환경변수(SMTP_HOST/SMTP_USER/SMTP_PASS)가 설정되지 않았습니다."
        elif not recipient_email:
            status = "FAILED"
            error_message = "수신 이메일 주소가 비어 있습니다."
        else:
            try:
                host = (os.getenv("SMTP_HOST") or "").strip()
                port = int((os.getenv("SMTP_PORT") or "587").strip())
                user = (os.getenv("SMTP_USER") or "").strip()
                password = (os.getenv("SMTP_PASS") or "").strip()
                msg = EmailMessage()
                msg["Subject"] = subject
                msg["From"] = user
                msg["To"] = recipient_email
                msg.set_content(body_preview)
                if port == 465:
                    with smtplib.SMTP_SSL(host, port, timeout=5) as server:
                        server.login(user, password)
                        server.send_message(msg)
                else:
                    with smtplib.SMTP(host, port, timeout=5) as server:
                        server.starttls()
                        server.login(user, password)
                        server.send_message(msg)
                status = "SENT"
            except Exception as exc:  # noqa: BLE001
                status = "FAILED"
                error_message = str(exc)[:300]

    dispatch_no = next_doc_no(db, ErpDocDispatchLog, ErpDocDispatchLog.dispatch_no, "DSP", width=4)
    row = ErpDocDispatchLog(
        id=str(uuid.uuid4()),
        dispatch_no=dispatch_no,
        doc_type=dtype,
        doc_no=dno,
        partner_name=partner_name,
        recipient_email=recipient_email,
        channel=channel,
        subject=subject,
        body_preview=body_preview,
        status=status,
        error_message=error_message,
        sent_by=actor.name or actor.email,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "ok": True,
        "item": _serialize_dispatch(row),
        "smtpConfigured": smtp_ok,
    }


def list_doc_dispatches(
    db: Session,
    doc_type: str = "",
    doc_no: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    q = db.query(ErpDocDispatchLog)
    if (doc_type or "").strip():
        q = q.filter(ErpDocDispatchLog.doc_type == doc_type.strip().upper())
    if (doc_no or "").strip():
        q = q.filter(ErpDocDispatchLog.doc_no == doc_no.strip())
    rows = q.order_by(ErpDocDispatchLog.sent_at.desc()).limit(max(1, min(limit, 500))).all()
    return {
        "items": [_serialize_dispatch(r) for r in rows],
        "count": len(rows),
        "smtpConfigured": _smtp_configured(),
    }
