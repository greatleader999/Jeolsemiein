"""Multi-provider JeolseAI router (Gemini / OpenAI / Claude / Custom) with built-in deterministic fallback."""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from collections import defaultdict
from contextvars import ContextVar
from datetime import date
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "claude": "claude-sonnet-4-20250514",
    "openai": "gpt-4.1-mini",
    "custom": "gpt-4.1-mini",
}
_ACTIVE_HISTORY_TURNS: ContextVar[list[dict[str, str]]] = ContextVar("_active_history_turns", default=[])


def _extract_http_error_detail(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        msg = ""
        try:
            payload = exc.response.json()
            if isinstance(payload, dict):
                err_obj = payload.get("error")
                if isinstance(err_obj, dict):
                    msg = str(err_obj.get("message") or err_obj.get("status") or "").strip()
                elif err_obj:
                    msg = str(err_obj).strip()
                if not msg:
                    msg = str(payload.get("detail") or payload.get("message") or "").strip()
        except Exception:
            msg = ""
        if not msg:
            msg = (exc.response.text or "").strip().replace("\n", " ")[:140]
        return f"HTTP {status_code} ({msg})" if msg else f"HTTP {status_code}"
    if isinstance(exc, httpx.ReadTimeout):
        return "ReadTimeout (60초 초과 — 모델명 또는 네트워크 응답 지연 확인 필요)"
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return f"{type(exc).__name__} (외부 AI API 서버 연결 불가)"
    return f"{type(exc).__name__}: {str(exc)[:120]}"


_COST_GROUP_LABELS = {
    "PURCHASE": "매출원가(매입·외주)",
    "LABOR": "인건비·직원복지",
    "SALES": "판매·판촉·접대·출장비",
    "RENT": "차량·장비 렌트 및 유지",
    "ADMIN": "일반관리비·지급수수료",
}


def _classify_cost_bucket(tx_type: str, acct: str) -> str:
    if tx_type == "매출":
        return "REVENUE"
    a = str(acct or "").strip()
    # 매입 유형이라도 지급수수료 등 판관비 계정이면 계정대로 분류한다 (화면 classifyCostBucket과 같은 기준)
    if a in {"외주용역비", "외주가공비"} or (tx_type == "매입" and (a in {"", "미분류"} or "매입" in a)):
        return "PURCHASE"
    if "인건비" in a or "복지" in a:
        return "LABOR"
    if a in {"판매비", "판촉비", "판촉비(광고선전비)", "접대비", "출장비", "출장비(여비교통비)"}:
        return "SALES"
    if "차량" in a or "장비" in a:
        return "RENT"
    return "ADMIN"


def _row_recognized_cost(row: dict[str, Any]) -> int:
    sup = int(row.get("supply") or 0)
    vat = int(row.get("vat") or 0)
    if row.get("type") != "매출" and str(row.get("deduct") or "Y").upper() == "N":
        return sup + vat
    return sup


def _compact_context_json(context: dict[str, Any], limit: int) -> str:
    """ERP 근거(erpIntelligence)와 원장 집계(liveLedger)를 앞에 두고, 길이를 넘으면 뒤쪽 섹션부터 통째로 뺀다.

    문자열 중간을 자르면 JSON 이 깨지고 맨 뒤에 붙은 ERP 근거부터 사라지므로 섹션 단위로 줄인다.
    """
    priority = ["erpIntelligence", "liveLedger"]
    ordered = {k: context[k] for k in priority if k in context}
    ordered.update({k: v for k, v in context.items() if k not in ordered})
    keys = list(ordered.keys())
    text = json.dumps(ordered, ensure_ascii=False)
    while len(text) > limit and len(keys) > 1:
        keys.pop()
        text = json.dumps({k: ordered[k] for k in keys}, ensure_ascii=False)
    return text[:limit]


def _summarize_period_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    revenue = 0
    total_cost = 0
    vat_out = 0
    vat_in = 0
    unconfirmed = 0
    group_totals: dict[str, int] = defaultdict(int)
    acct_totals: dict[tuple[str, str], list[int]] = {}  # (acct, group) -> [amount, count]

    # 대시보드와 같은 기준: 미확정 전표와 영업외 계정(외화환산·외환차손익·이자)은 영업 손익에서 뺀다
    non_op_accts = {"외화환산이익", "외화환산손실", "외환차익", "외환차손", "이자수익", "이자비용"}
    for r in rows:
        t = str(r.get("type") or "")
        sup = int(r.get("supply") or 0)
        v = int(r.get("vat") or 0)
        if str(r.get("confirmed") or "N").upper() != "Y":
            unconfirmed += 1
            continue
        if str(r.get("acct") or "") in non_op_accts:
            continue
        if t == "매출":
            revenue += sup
            vat_out += v
        else:
            cost = _row_recognized_cost(r)
            total_cost += cost
            if str(r.get("deduct") or "Y").upper() == "Y":
                vat_in += v
            acct = str(r.get("acct") or "미분류")
            grp = _classify_cost_bucket(t, acct)
            group_totals[grp] += cost
            key = (acct, grp)
            if key not in acct_totals:
                acct_totals[key] = [0, 0]
            acct_totals[key][0] += cost
            acct_totals[key][1] += 1

    op_profit = revenue - total_cost
    margin_pct = round((op_profit / revenue * 100.0), 1) if revenue > 0 else 0.0
    cost_denom = abs(total_cost) if total_cost else 1
    by_cost_group = [
        {
            "group": grp,
            "label": _COST_GROUP_LABELS.get(grp, grp),
            "amount": amt,
            "sharePct": round((amt / cost_denom) * 100.0, 1) if total_cost > 0 else 0.0,
        }
        for grp, amt in sorted(group_totals.items(), key=lambda x: abs(x[1]), reverse=True)
    ]
    by_account = [
        {
            "acct": acct,
            "group": grp,
            "groupLabel": _COST_GROUP_LABELS.get(grp, grp),
            "amount": vals[0],
            "count": vals[1],
            "sharePct": round((vals[0] / cost_denom) * 100.0, 1) if total_cost > 0 else 0.0,
        }
        for (acct, grp), vals in sorted(acct_totals.items(), key=lambda x: abs(x[1][0]), reverse=True)
    ]
    return {
        "revenue": revenue,
        "totalCost": total_cost,
        "opProfit": op_profit,
        "marginPct": margin_pct,
        "vatOut": vat_out,
        "vatIn": vat_in,
        "txCount": len(rows),
        "unconfirmedCount": unconfirmed,
        "byCostGroup": by_cost_group,
        "byAccount": by_account,
    }


def _detect_focused_period(
    question: str,
    year_rows: list[dict[str, Any]],
    target_year: int,
    selected_months: list[int] | None,
    today: date,
) -> tuple[str, list[int]]:
    q = (question or "").replace(" ", "").lower()
    m_q = re.search(r"([1-4])분기", q)
    if m_q:
        qn = int(m_q.group(1))
        months = [(qn - 1) * 3 + 1, (qn - 1) * 3 + 2, (qn - 1) * 3 + 3]
        return f"{target_year}년 {qn}분기 ({months[0]}~{months[-1]}월)", months

    m_mon = re.search(r"(1[0-2]|[1-9])월", q)
    if m_mon:
        mn = int(m_mon.group(1))
        return f"{target_year}년 {mn}월", [mn]

    cur_q = ((today.month - 1) // 3) + 1
    if any(k in q for k in ["전분기", "지난분기", "저번분기"]):
        pq = 4 if cur_q == 1 else cur_q - 1
        months = [(pq - 1) * 3 + 1, (pq - 1) * 3 + 2, (pq - 1) * 3 + 3]
        return f"{target_year}년 {pq}분기 ({months[0]}~{months[-1]}월)", months

    if any(k in q for k in ["지난달", "전월", "저번달"]):
        pm = 12 if today.month == 1 else today.month - 1
        return f"{target_year}년 {pm}월", [pm]

    if any(k in q for k in ["이번달", "당월", "금월"]):
        return f"{target_year}년 {today.month}월", [today.month]

    if any(k in q for k in ["이번분기", "당분기", "금분기", "분기"]):
        months = [(cur_q - 1) * 3 + 1, (cur_q - 1) * 3 + 2, (cur_q - 1) * 3 + 3]
        has_rows = any(int(str(r.get("date") or "")[5:7] or 0) in months for r in year_rows)
        if not has_rows and year_rows:
            for qn in (4, 3, 2, 1):
                q_months = [(qn - 1) * 3 + 1, (qn - 1) * 3 + 2, (qn - 1) * 3 + 3]
                if any(int(str(r.get("date") or "")[5:7] or 0) in q_months for r in year_rows):
                    return f"{target_year}년 {qn}분기 ({q_months[0]}~{q_months[-1]}월)", q_months
        return f"{target_year}년 {cur_q}분기 ({months[0]}~{months[-1]}월)", months

    if selected_months and 0 < len(selected_months) < 12:
        clean_m = sorted({int(m) for m in selected_months if 1 <= int(m) <= 12})
        if clean_m:
            return f"{target_year}년 {clean_m[0]}~{clean_m[-1]}월", clean_m

    months = [(cur_q - 1) * 3 + 1, (cur_q - 1) * 3 + 2, (cur_q - 1) * 3 + 3]
    return f"{target_year}년 {cur_q}분기 ({months[0]}~{months[-1]}월)", months


def _filter_focused_transactions(question: str, expense_rows: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    q = (question or "").replace(" ", "").lower()
    if any(k in q for k in ["관리비", "일반관리비", "판관비", "지급수수료", "임차료", "소모품", "통신"]):
        if "일반관리비" in q or "판관비" in q or "관리비" in q:
            exact_mgmt = [r for r in expense_rows if str(r.get("acct") or "") == "관리비"]
            admin_group = [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) == "ADMIN"]
            if "판관비" in q:
                filtered = [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) != "PURCHASE"]
                return "판매비와관리비(판관비) 전체", filtered
            return "일반관리비·관리비 계정 목록", admin_group or exact_mgmt
    if any(k in q for k in ["인건비", "급여", "상여", "복지", "4대보험"]):
        return "인건비·직원복지 지출", [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) == "LABOR"]
    if any(k in q for k in ["접대비", "판촉", "광고", "출장", "여비", "판매비"]):
        return "판매·판촉·접대·출장비", [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) == "SALES"]
    if any(k in q for k in ["차량", "렌트", "임차료", "유류", "장비"]):
        return "차량·장비 렌트 및 유지", [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) == "RENT"]
    if any(k in q for k in ["매출원가", "원가", "매입", "외주"]):
        return "매출원가(매입·외주용역비)", [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) == "PURCHASE"]
    if any(k in q for k in ["불공제"]):
        return "부가세 매입세액 불공제 지출", [r for r in expense_rows if str(r.get("deduct") or "Y").upper() == "N"]
    if any(k in q for k in ["미확정", "검토"]):
        return "미확정 검토 필요 지출", [r for r in expense_rows if str(r.get("confirmed") or "N").upper() != "Y"]
    return "조회 기간 주요 비용 지출", expense_rows


def build_live_ledger_ai_context(
    question: str,
    ledger_rows: list[dict[str, Any]],
    selected_year: int | None = None,
    selected_months: list[int] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    ref_day = today or date.today()
    years = sorted(
        {
            int(str(r.get("date") or "")[:4])
            for r in ledger_rows
            if len(str(r.get("date") or "")) >= 4 and str(r.get("date") or "")[:4].isdigit()
        },
        reverse=True,
    )
    target_year = selected_year if (selected_year and selected_year in years) else (years[0] if years else ref_day.year)
    year_rows = [r for r in ledger_rows if str(r.get("date") or "").startswith(f"{target_year:04d}-")]
    annual = _summarize_period_rows(year_rows)

    quarterly_breakdown = []
    for qn in (1, 2, 3, 4):
        q_months = [(qn - 1) * 3 + 1, (qn - 1) * 3 + 2, (qn - 1) * 3 + 3]
        q_rows = [r for r in year_rows if int(str(r.get("date") or "")[5:7] or 0) in q_months]
        q_sum = _summarize_period_rows(q_rows)
        quarterly_breakdown.append(
            {
                "quarter": f"Q{qn}",
                "label": f"{target_year}년 {qn}분기 ({q_months[0]}~{q_months[-1]}월)",
                "months": q_months,
                **q_sum,
            }
        )

    monthly_summary = []
    for mn in range(1, 13):
        m_rows = [r for r in year_rows if int(str(r.get("date") or "")[5:7] or 0) == mn]
        m_rev = sum(int(r.get("supply") or 0) for r in m_rows if r.get("type") == "매출")
        m_cost = sum(_row_recognized_cost(r) for r in m_rows if r.get("type") != "매출")
        monthly_summary.append({"month": mn, "revenue": m_rev, "totalCost": m_cost, "opProfit": m_rev - m_cost})

    focus_label, focus_months = _detect_focused_period(question, year_rows, target_year, selected_months, ref_day)
    focus_rows = [r for r in year_rows if int(str(r.get("date") or "")[5:7] or 0) in focus_months]
    focus_summary = _summarize_period_rows(focus_rows)

    expense_rows = [r for r in focus_rows if r.get("type") != "매출"]
    vendor_totals: dict[str, int] = defaultdict(int)
    for r in expense_rows:
        vendor_totals[str(r.get("vendor") or "-")] += _row_recognized_cost(r)
    top_vendors = [
        {"vendor": v, "amount": amt}
        for v, amt in sorted(vendor_totals.items(), key=lambda x: abs(x[1]), reverse=True)[:12]
    ]

    match_scope_label, matched_rows = _filter_focused_transactions(question, expense_rows)
    sorted_matched = sorted(matched_rows, key=lambda r: abs(_row_recognized_cost(r)), reverse=True)
    matched_items = [
        {
            "date": r.get("date"),
            "vendor": r.get("vendor"),
            "desc": r.get("desc"),
            "acct": r.get("acct"),
            "evidence": r.get("evidence"),
            "recognizedCost": _row_recognized_cost(r),
            "supply": int(r.get("supply") or 0),
            "vat": int(r.get("vat") or 0),
            "deduct": r.get("deduct"),
        }
        for r in sorted_matched[:40]
    ]

    admin_rows = [r for r in expense_rows if _classify_cost_bucket(str(r.get("type") or ""), str(r.get("acct") or "")) == "ADMIN"]
    exact_mgmt_rows = [r for r in admin_rows if str(r.get("acct") or "") == "관리비"]
    admin_acct_totals: dict[str, int] = defaultdict(int)
    for r in admin_rows:
        admin_acct_totals[str(r.get("acct") or "미분류")] += _row_recognized_cost(r)

    return {
        "targetYear": target_year,
        "today": ref_day.isoformat(),
        "currentQuarter": f"{ref_day.year}년 {((ref_day.month - 1) // 3) + 1}분기",
        "annualSummary": annual,
        "quarterlyBreakdown": quarterly_breakdown,
        "monthlySummary": monthly_summary,
        "focusedPeriod": {
            "label": focus_label,
            "months": focus_months,
            **focus_summary,
            "topVendors": top_vendors,
            "adminExpenseSummary": {
                "adminGroupTotal": sum(admin_acct_totals.values()),
                "exactMgmtAccountTotal": sum(_row_recognized_cost(r) for r in exact_mgmt_rows),
                "accounts": [
                    {"acct": k, "amount": v}
                    for k, v in sorted(admin_acct_totals.items(), key=lambda x: abs(x[1]), reverse=True)
                ],
                "exactMgmtItems": [
                    {
                        "date": r.get("date"),
                        "vendor": r.get("vendor"),
                        "desc": r.get("desc"),
                        "recognizedCost": _row_recognized_cost(r),
                    }
                    for r in sorted(exact_mgmt_rows, key=lambda x: abs(_row_recognized_cost(x)), reverse=True)[:20]
                ],
            },
            "matchedScope": match_scope_label,
            "matchedTransactions": matched_items,
        },
    }


def _builtin_jeolse_answer(question: str, context: dict[str, Any] | None = None) -> str:
    q = (question or "").lower()
    ctx = context or {}
    company = ctx.get("company", "(주)퍼펙트텍")
    rev = int(ctx.get("revenue", 0) or 0)
    op_profit = int(ctx.get("opProfit", 0) or 0)
    vat = int(ctx.get("estVat", 0) or 0)
    net = int(ctx.get("netProfit", 0) or 0)
    biz_type = str(ctx.get("bizType") or "CORP").upper()
    is_sme = bool(ctx.get("isSme", True))
    active_rates = ctx.get("activeRates") or []
    draft_rates = ctx.get("draftRates") or []
    grants = ctx.get("grants") or []
    report = ctx.get("report") or {}
    erp_intel = ctx.get("erpIntelligence") or {}

    if erp_intel.get("hasHighSpecificityAnswer") and erp_intel.get("deterministicAnswer"):
        return str(erp_intel["deterministicAnswer"])

    if any(k in q for k in ["접대비", "차량", "승용차", "한도", "조정"]):
        return (
            "**주요 세무조정 한도 산식**\n"
            "• **접대비(기업업무추진비)**: 중소기업 연 3,600만(일반 1,200만) + 매출 구간별 추가한도(100억↓ 0.3%, ~500억 0.2%, 500억↑ 0.03%)\n"
            "• **업무용 승용차**: 운행기록부 미작성 시 대당 연 1,500만 원 / 작성 시 감가상각 대당 연 800만 원 + 업무사용비율"
        )
    if any(k in q for k in ["보너스", "상여", "급여", "국민연금"]) or (
        "4대보험" in q and not any(k in q for k in ["세율", "개정", "초안"])
    ):
        return (
            "**급여·보너스 절세 계산 기준**\n"
            "• **국민연금**: 비과세 식대(월 20만) 제외 과세급여 기준 상·하한 내 4.5% (연말 상여는 12개월 분할 환산)\n"
            "• **법인 대표이사**: 고용·산재보험 제외 / **개인사업자 대표**: 본인 급여·상여 필요경비 불산입"
        )
    if any(k in q for k in ["법인세", "법인률", "세율", "소득세", "부가세율", "과세표준", "중소기업", "개정", "초안"]):
        lines = [
            "**2026년 한국 중소기업 법인세·세율 분석**",
            f"• **현재 사업자 설정**: {company} ({'법인사업자' if biz_type == 'CORP' else '개인사업자'} · {'중소기업 해당' if is_sme else '일반기업'}, 조회기간 영업이익 {op_profit:,}원)",
            "• **법인세 과세표준 구간별 세율 (2026.1.1 이후 개시 사업연도)**: 2억 원 이하 **10%** / 2억 초과~200억 이하 **20%** / 200억 초과~3,000억 이하 **22%** / 3,000억 초과 **25%** (2025 사업연도까지는 9/19/21/24%)",
            "• **부가·최저한세**: 법인지방소득세는 과세표준에 지방세율(국세 세율의 1/10)을 별도 적용하며 국세 세액공제로 줄지 않습니다. 중소기업 최저한세율은 과세표준의 **7%**",
        ]
        if active_rates:
            rate_preview = ", ".join(
                f"{r.get('cat', '')}({r.get('val', '')})" for r in active_rates[:4] if isinstance(r, dict)
            )
            lines.append(f"• **시스템 적용 세율·4대보험 ({len(active_rates)}건)**: {rate_preview}")
        if draft_rates:
            draft_preview = ", ".join(
                f"{r.get('cat', '')}({r.get('val', '')})" for r in draft_rates[:3] if isinstance(r, dict)
            )
            lines.append(f"• **승인 대기 개정 초안 ({len(draft_rates)}건)**: {draft_preview}")
        lines.append("• **절세 포인트**: 과세표준 2억 원 초과 직전 구간은 임직원 성과급·손금 인정 비용 집행으로 **20% → 10%** 구간 완화 효과를 기대할 수 있습니다.")
        return "\n".join(lines)
    if any(k in q for k in ["지원사업", "보조금", "지원금", "r&d", "매칭"]):
        if grants:
            top_lines = "\n".join(
                f"• **{g.get('title', '')}** ({g.get('agency', '')}, 마감 {g.get('deadline', '-')}, 예상혜택 {int(g.get('benefit', 0) or 0):,}원, {'시뮬 반영중' if g.get('apply') else '미반영'})"
                for g in grants[:5]
                if isinstance(g, dict)
            )
            return f"**매칭된 지원사업 요약 ({len(grants)}건)**\n{top_lines}\n\n`지원사업` 메뉴에서 시뮬레이션 반영 여부를 토글할 수 있습니다."
        return "**지원사업 안내**\n• `지원사업` 메뉴에서 R&D·고용·정책자금 매칭 목록과 세액감면 반영 여부를 확인할 수 있습니다."
    if any(k in q for k in ["용어", "손금", "익금", "부채비율", "자산총계", "계산식"]):
        assets = int(report.get("assets", 0) or 0)
        liabilities = int(report.get("liabilities", 0) or 0)
        equity = int(report.get("equity", 0) or 0)
        debt_ratio = (liabilities / equity * 100.0) if equity > 0 else 0.0
        extra = (
            f"\n• **현재 재무제표 수치**: 자산총계 {assets:,}원 · 부채총계 {liabilities:,}원 · 자본총계 {equity:,}원 (부채비율 {debt_ratio:.1f}%)"
            if assets or liabilities or equity
            else ""
        )
        return (
            "**핵심 세무·재무 용어 및 계산식**\n"
            "• **손금불산입**: 회계상 비용이지만 세법상 한도 초과(접대비·업무용차 등)로 과세소득에 가산하는 조정\n"
            "• **익금산입**: 회계상 수익이 아니나 세법상 과세소득에 포함하는 조정\n"
            "• **자산총계 / 부채비율**: `자산총계 = 부채총계 + 자본총계`, `부채비율 = (부채총계 ÷ 자본총계) × 100`\n"
            "• **법인세**: 과세표준 구간별 누진세율(9%~24%) 적용 후 공제·감면 반영 (중소기업 최저한세 7% 하한)"
            f"{extra}"
        )
    erp_intel = ctx.get("erpIntelligence") or {}
    if erp_intel.get("hasHighSpecificityAnswer") and erp_intel.get("deterministicAnswer"):
        return str(erp_intel["deterministicAnswer"])
    if any(k in q for k in ["메뉴", "사용법", "사용방법"]):
        return (
            "**절세미인 메뉴·사용방법 안내**\n"
            "• **경영 대시보드**: 기간(월/분기/반기/연간)별 KPI 카드 클릭 시 우측 슬라이드에서 상세 전표 및 재무보고서 조회\n"
            "• **매입·매출·비용**: `+ 전표 입력` 또는 `CSV·엑셀 자료 입력`(국세청·법인카드·은행 내역 일괄 업로드)\n"
            "• **급여·보너스**: 임직원 급여·비과세·보너스 관리 + 계정별 법인/개인카드·카메라 OCR·스캔 PDF·차량일지·출장비·환급배치·세무가드 통합 처리\n"
            "• **환경설정**: 회사 프로필, AI API 키/모델 연결 테스트, 계정 관리 및 DB 백업"
        )
    if erp_intel.get("deterministicAnswer"):
        return str(erp_intel["deterministicAnswer"])
    wf_bn = ctx.get("workflowBottlenecks") or {}
    if wf_bn and any(k in q for k in ["워크플로우", "병목", "결재", "지연", "eco", "ecr"]):
        kpis = wf_bn.get("kpis") or {}
        bn_cases = wf_bn.get("bottleneckCases") or []
        lines = [
            f"**{company} · 워크플로우 진행 · 병목 현황**",
            f"• **진행 중 케이스**: {kpis.get('activeCases', 0)}건 · **병목 발생**: {kpis.get('bottleneckCases', 0)}건 · **SLA 준수율**: {kpis.get('slaCompliancePct', 100)}%",
        ]
        if bn_cases:
            lines.append("\n**병목 감지 케이스**")
            for c in bn_cases[:5]:
                nodes_str = ", ".join(
                    f"[{b.get('dept')}] {b.get('title')}({b.get('assignee')}, {'/'.join(b.get('reasons') or [])}, +{b.get('overdueHours', 0)}h)"
                    for b in (c.get("bottleneckNodes") or [])
                )
                lines.append(f"• **{c.get('caseNo')}** {c.get('title')} → {nodes_str}")
        else:
            lines.append("• 현재 병목 상태인 워크플로우 노드가 없습니다.")
        return "\n".join(lines)
    live_ledger = ctx.get("liveLedger") or {}
    focused = live_ledger.get("focusedPeriod") or {}
    if focused and any(k in q for k in ["비용", "관리비", "지출", "항목", "분기", "원가", "수수료", "임차료", "거래처", "많이"]):
        f_label = focused.get("label") or "조회 기간"
        f_rev = int(focused.get("revenue") or 0)
        f_cost = int(focused.get("totalCost") or 0)
        f_op = int(focused.get("opProfit") or 0)
        groups = focused.get("byCostGroup") or []
        accts = focused.get("byAccount") or []
        txs = focused.get("matchedTransactions") or []
        admin_sum = focused.get("adminExpenseSummary") or {}
        lines = [
            f"**{company} · {f_label} 비용 분석 ({focused.get('matchedScope') or '전체 비용'})**",
            f"• **매출액**: {f_rev:,}원 · **총 비용(원가+판관비)**: {f_cost:,}원 · **영업이익**: {f_op:,}원",
        ]
        if groups:
            lines.append("\n**1. 비용 분류별 비중**")
            for g in groups[:5]:
                lines.append(f"• **{g.get('label', '')}**: {int(g.get('amount') or 0):,}원 ({g.get('sharePct', 0)}%)")
        if "관리비" in q and admin_sum.get("accounts"):
            lines.append(
                f"\n**2. 일반관리비·지급수수료 세부 계정 (합계 {int(admin_sum.get('adminGroupTotal') or 0):,}원 / 순수 '관리비' 계정 {int(admin_sum.get('exactMgmtAccountTotal') or 0):,}원)**"
            )
            for a in (admin_sum.get("accounts") or [])[:8]:
                lines.append(f"• **{a.get('acct', '')}**: {int(a.get('amount') or 0):,}원")
        elif accts:
            lines.append("\n**2. 주요 계정과목별 발생액**")
            for a in accts[:8]:
                lines.append(
                    f"• **{a.get('acct', '')}** ({a.get('groupLabel', '')}): {int(a.get('amount') or 0):,}원 ({a.get('sharePct', 0)}% · {a.get('count', 0)}건)"
                )
        if txs:
            lines.append(f"\n**3. 주요 세부 전표 내역 (상위 {min(8, len(txs))}건)**")
            for t in txs[:8]:
                lines.append(
                    f"• `{t.get('date', '')}` **{t.get('vendor', '')}** [{t.get('acct', '')}] — {int(t.get('recognizedCost') or 0):,}원 ({t.get('desc', '')})"
                )
        return "\n".join(lines)
    if any(k in q for k in ["매출", "이익", "손익", "부가세", "재무", "현재", "조회"]):
        return (
            f"**{company} 현재 집계 요약**\n"
            f"• 매출액: {rev:,}원\n"
            f"• 영업이익: {op_profit:,}원\n"
            f"• 예상 부가가치세: {vat:,}원\n"
            f"• 예상 세후 순이익: {net:,}원\n\n"
            "세부 전표 목록은 대시보드 KPI 카드를 클릭해 우측 상세 창에서 바로 확인하실 수 있습니다."
        )
    return (
        "**절세AI 안내**\n"
        "• **메뉴**: 경영 대시보드 · 매입·매출·비용 · 급여·보너스 · 지원사업 매칭 · 세율·4대보험 · 환경설정\n"
        "• 질문 예시: `현재 손익 요약 알려줘`, `올해 중소기업 법인률 분석해줘`, `접대비와 차량 한도 계산식은?`, `연말 보너스 절세 원리`\n"
        "• 환경설정에서 Gemini/OpenAI/Claude API 키를 저장하면 외부 AI 모델과 연동됩니다."
    )


def _validate_custom_endpoint(endpoint: str) -> str:
    parsed = urlparse(endpoint.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValueError("Unsupported AI endpoint URL")
    if host.startswith("169.254.") or host in {"metadata.google.internal", "metadata"}:
        raise ValueError("Blocked cloud metadata endpoint")
    return endpoint.strip()


def _resolve_api_key(provider: str, keys: dict[str, Any], settings: Any) -> str:
    return str(
        keys.get(provider)
        or {
            "gemini": settings.gemini_api_key,
            "openai": settings.openai_api_key,
            "claude": settings.claude_api_key,
            "custom": settings.custom_api_key,
        }.get(provider, "")
        or ""
    ).strip()


def _extract_gemini_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError("Empty Gemini candidates")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    non_thought = [
        str(p.get("text") or "").strip()
        for p in parts
        if isinstance(p, dict) and p.get("thought") is not True and p.get("text")
    ]
    if non_thought:
        return "\n".join(non_thought)
    fallback_parts = [
        str(p.get("text") or "").strip()
        for p in parts
        if isinstance(p, dict) and p.get("text")
    ]
    if fallback_parts:
        return "\n".join(fallback_parts)
    raise ValueError("Empty Gemini response text")


def _normalize_history_turns(history: list[dict[str, str]] | None) -> list[dict[str, str]]:
    turns: list[dict[str, str]] = []
    for h in (history or [])[-12:]:
        if not isinstance(h, dict):
            continue
        role_raw = str(h.get("role") or "user").strip().lower()
        role = "assistant" if role_raw in {"assistant", "model"} else "user"
        txt = str(h.get("text") or "").strip()[:800]
        if not txt:
            continue
        if turns and turns[-1]["role"] == role:
            turns[-1]["text"] = f"{turns[-1]['text']}\n{txt}"
        else:
            turns.append({"role": role, "text": txt})
    # Ensure conversation alternates cleanly starting with a user turn when needed (Claude requirement)
    while turns and turns[0]["role"] != "user":
        turns.pop(0)
    return turns


async def _call_single_provider(
    client: httpx.AsyncClient,
    provider: str,
    api_key: str,
    model_override: str,
    endpoint_override: str,
    sys_prompt: str,
    user_prompt: str,
) -> tuple[str, str]:
    turns = list(_ACTIVE_HISTORY_TURNS.get() or [])

    if provider == "gemini":
        model = model_override or DEFAULT_MODELS["gemini"]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        contents: list[dict[str, Any]] = [
            {
                "role": "model" if t["role"] == "assistant" else "user",
                "parts": [{"text": t["text"]}],
            }
            for t in turns
        ]
        contents.append({"role": "user", "parts": [{"text": user_prompt}]})
        resp = await client.post(
            url,
            json={
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "contents": contents,
            },
        )
        resp.raise_for_status()
        text = _extract_gemini_text(resp.json())
        return f"Gemini ({model})", text

    if provider == "claude":
        model = model_override or DEFAULT_MODELS["claude"]
        claude_msgs: list[dict[str, str]] = [
            {"role": "assistant" if t["role"] == "assistant" else "user", "content": t["text"]}
            for t in turns
        ]
        if claude_msgs and claude_msgs[-1]["role"] == "user":
            claude_msgs[-1]["content"] = f"{claude_msgs[-1]['content']}\n\n{user_prompt}"
        else:
            claude_msgs.append({"role": "user", "content": user_prompt})
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 1800,
                "system": sys_prompt,
                "messages": claude_msgs,
            },
        )
        resp.raise_for_status()
        blocks = resp.json().get("content") or []
        texts = [str(b.get("text") or "").strip() for b in blocks if isinstance(b, dict) and b.get("text")]
        if not texts:
            raise ValueError("Empty Claude response text")
        return f"Claude ({model})", "\n".join(texts)

    endpoint = _validate_custom_endpoint(endpoint_override or "https://api.openai.com/v1/chat/completions")
    model = model_override or DEFAULT_MODELS["openai"]
    oai_msgs: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
    for t in turns:
        oai_msgs.append({"role": "assistant" if t["role"] == "assistant" else "user", "content": t["text"]})
    oai_msgs.append({"role": "user", "content": user_prompt})
    resp = await client.post(
        endpoint,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": oai_msgs,
        },
    )
    resp.raise_for_status()
    choices = resp.json().get("choices") or []
    raw_content = ((choices[0].get("message") or {}).get("content") if choices else "") or ""
    if isinstance(raw_content, list):
        parts = [
            str(b.get("text") or "").strip()
            for b in raw_content
            if isinstance(b, dict) and b.get("text")
        ]
        text = "\n".join(p for p in parts if p).strip()
    else:
        text = str(raw_content).strip()
    if not text:
        raise ValueError("Empty OpenAI response text")
    return f"{provider.upper()} ({model})", text


async def test_jeolse_ai_connection(runtime_ai: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = get_settings()
    rt = runtime_ai or {}
    keys = rt.get("keys") or {}
    provider = str(rt.get("provider") or settings.ai_default_provider or "gemini").lower()
    model_override = str(rt.get("model") or settings.ai_model or "").strip()
    effective_model = model_override or DEFAULT_MODELS.get(provider, "gpt-4.1-mini")
    endpoint_override = str(rt.get("endpoint") or settings.ai_endpoint or "").strip()
    api_key = _resolve_api_key(provider, keys, settings)

    if not api_key:
        return {
            "ok": False,
            "provider": provider,
            "model": effective_model,
            "latencyMs": 0,
            "message": f"{provider.upper()} API 키가 등록되어 있지 않습니다.",
        }

    started = time.perf_counter()
    timeout = httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            source, _ = await _call_single_provider(
                client,
                provider,
                api_key,
                model_override,
                endpoint_override,
                "You are a connectivity checker.",
                "Reply OK.",
            )
        ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": True,
            "provider": provider,
            "model": effective_model,
            "source": source,
            "latencyMs": ms,
            "message": f"{source} 연결 정상 ({ms}ms)",
        }
    except Exception as exc:
        ms = int((time.perf_counter() - started) * 1000)
        detail = _extract_http_error_detail(exc)
        return {
            "ok": False,
            "provider": provider,
            "model": effective_model,
            "latencyMs": ms,
            "message": f"{provider.upper()} ({effective_model}) 연결 실패: {detail}",
        }


async def answer_jeolse_ai(
    question: str,
    context: dict[str, Any] | None = None,
    runtime_ai: dict[str, Any] | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    rt = runtime_ai or {}
    keys = rt.get("keys") or {}
    actions = list(((context or {}).get("erpIntelligence") or {}).get("actions") or [])
    primary_provider = str(rt.get("provider") or settings.ai_default_provider or "gemini").lower()
    fallback_provider = str(rt.get("fallback") or settings.ai_fallback_provider or "").lower()

    primary_model = str(rt.get("model") or settings.ai_model or "").strip()
    fallback_model = str(rt.get("fallbackModel") or "").strip()
    candidates: list[tuple[str, str, bool]] = [(primary_provider, primary_model, False)]
    if fallback_provider and (
        fallback_provider != primary_provider or (fallback_model and fallback_model != primary_model)
    ):
        candidates.append((fallback_provider, fallback_model, True))

    active_candidates = [
        (prov, mod, is_fb, _resolve_api_key(prov, keys, settings))
        for prov, mod, is_fb in candidates
    ]
    active_candidates = [c for c in active_candidates if c[3]]

    if not active_candidates:
        return {"source": "절세AI 내장 엔진", "answer": _builtin_jeolse_answer(question, context), "actions": actions}

    sys_prompt = (
        "당신은 한국 중소기업·자영업자 통합 ERP & 관리회계 솔루션 '절세미인'의 AI 코파일럿 '절세AI'입니다. "
        "제공된 [현재 시스템 컨텍스트]의 `liveLedger`(데이터베이스 원장 실시간 집계: `quarterlyBreakdown`, `annualSummary`, "
        "`focusedPeriod.byCostGroup`, `focusedPeriod.byAccount`, `focusedPeriod.adminExpenseSummary`, `focusedPeriod.matchedTransactions`, `focusedPeriod.topVendors`)와 "
        "`erpIntelligence`(`enterprisePulse`, `partner360`, `item360`, `employee360`, `domainInsights.expenseV6Audit`, `inheritedEntity`, `matchedRecords`, `productProfitability`, `serialTimelines`, `cashFlowForecast`, `bottleneckImpact`, `anomaliesSummary`, `whatIfSimulation`) 및 "
        "재무·세율·지원사업 데이터를 최우선 근거로 삼아 한국어로 정확하고 구조화해 답변하세요. "
        "`liveLedger` 또는 `erpIntelligence`에 실제 레코드·수치가 제공된 경우 절대로 '자료가 없다'고 답하지 말고, "
        "문서번호, 품목코드, 계정과목명, 금액(원), 비중(%), 상태/병목 수치를 구체적으로 제시하세요. "
        "'관리비' 질문 시에는 `focusedPeriod.adminExpenseSummary`를 활용해 순수 `관리비` 계정 내역과 `일반관리비·지급수수료` 그룹 내역을 구분해 설명하고, "
        "후속 질문(대명사) 시 대화 이력과 `inheritedEntity`의 엔티티를 자연스럽게 이어서 답변하세요."
    )
    compact_ctx = _compact_context_json(context or {}, 32000)
    history_turns = _normalize_history_turns(history)
    history_lines = [
        f"- {'사용자' if t['role'] == 'user' else '절세AI'}: {t['text'][:500]}"
        for t in history_turns
    ]
    history_block = ("\n[최근 대화 맥락]\n" + "\n".join(history_lines) + "\n") if history_lines else ""
    user_prompt = f"[현재 시스템 컨텍스트]\n{compact_ctx}{history_block}\n[사용자 질문]\n{question}"
    endpoint_override = str(rt.get("endpoint") or settings.ai_endpoint or "").strip()

    last_exc: Exception | None = None
    timeout = httpx.Timeout(connect=10.0, read=60.0, write=15.0, pool=10.0)
    token = _ACTIVE_HISTORY_TURNS.set(history_turns)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            for prov, mod, is_fb, api_key in active_candidates:
                try:
                    source, text = await _call_single_provider(
                        client, prov, api_key, mod, endpoint_override, sys_prompt, user_prompt
                    )
                    if is_fb:
                        source = f"{source} [폴백]"
                    logger.info("JeolseAI answered via %s", source)
                    return {"source": source, "answer": text, "actions": actions}
                except Exception as exc:
                    last_exc = exc
                    logger.warning("JeolseAI candidate %s (%s) failed: %s", prov, mod or "default", _extract_http_error_detail(exc))
    finally:
        _ACTIVE_HISTORY_TURNS.reset(token)

    fallback = _builtin_jeolse_answer(question, context)
    detail = _extract_http_error_detail(last_exc) if last_exc else "Unknown error"
    return {"source": "절세AI 내장 엔진 (API 폴백)", "answer": f"[외부 API 연결 실패: {detail}]\n\n{fallback}", "actions": actions}


def _extract_json_payload(raw_text: str) -> Any:
    txt = str(raw_text or "").strip()
    if not txt:
        return None
    fenced = re.search(r"```(?:json)?\s*([\{\[][\s\S]*?[\}\]])\s*```", txt, flags=re.IGNORECASE)
    if fenced:
        txt = fenced.group(1).strip()
    else:
        match = re.search(r"([\{\[][\s\S]*[\}\]])", txt)
        if match:
            txt = match.group(1).strip()
    try:
        return json.loads(txt)
    except Exception:
        return None


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    parsed = _extract_json_payload(raw_text)
    return parsed if isinstance(parsed, dict) else None


def _resolve_vision_candidates(runtime_ai: dict[str, Any] | None) -> tuple[list[tuple[str, str, str]], str]:
    settings = get_settings()
    rt = runtime_ai or {}
    keys = rt.get("keys") or {}
    primary_provider = str(rt.get("provider") or settings.ai_default_provider or "gemini").lower()
    fallback_provider = str(rt.get("fallback") or settings.ai_fallback_provider or "").lower()
    primary_model = str(rt.get("model") or settings.ai_model or "").strip()
    fallback_model = str(rt.get("fallbackModel") or "").strip()

    candidates: list[tuple[str, str]] = [(primary_provider, primary_model)]
    if fallback_provider and (
        fallback_provider != primary_provider or (fallback_model and fallback_model != primary_model)
    ):
        candidates.append((fallback_provider, fallback_model))

    active = [(prov, mod, _resolve_api_key(prov, keys, settings)) for prov, mod in candidates]
    active = [c for c in active if c[2]]
    endpoint_override = str(rt.get("endpoint") or settings.ai_endpoint or "").strip()
    return active, endpoint_override


async def extract_receipt_with_vision_llm(
    image_bytes: bytes,
    mime_type: str,
    runtime_ai: dict[str, Any] | None = None,
    hint_text: str = "",
) -> dict[str, Any] | None:
    """Extract structured Korean receipt/card-slip fields via configured Vision LLM (Gemini/Claude/OpenAI)."""
    if not image_bytes:
        return None
    active, endpoint_override = _resolve_vision_candidates(runtime_ai)
    if not active:
        return None

    b64 = base64.b64encode(image_bytes).decode("ascii")
    clean_mime = (mime_type or "image/jpeg").split(";")[0].strip().lower()
    if clean_mime == "image/jpg":
        clean_mime = "image/jpeg"

    hint_note = f"\n추가 힌트 텍스트:\n{hint_text.strip()[:500]}" if hint_text.strip() else ""
    prompt = (
        "당신은 한국 법인카드·개인카드 영수증/거래명세서 OCR 판독기입니다. "
        "첨부 이미지에서 경비 정산 필드를 추출해 순수 JSON 객체 하나만 응답하세요.\n"
        "필수 키: vendor(가맹점명), bizNo(사업자번호 XXX-XX-XXXXX 또는 빈문자열), "
        "claimDate(YYYY-MM-DD 또는 빈문자열), claimTime(HH:MM 또는 빈문자열), "
        "totalAmt(총합계 정수 원), supplyAmt(공급가액 정수 원), vatAmt(부가세 정수 원), "
        "approvalNo(승인번호 문자열), cardLast4(카드 끝4자리), cardIssuer(카드사명), "
        "description(적요/품목 요약), confidence(0.0~1.0 실수)."
        f"{hint_note}"
    )

    timeout = httpx.Timeout(connect=10.0, read=45.0, write=15.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for prov, mod, api_key in active:
            try:
                if prov == "gemini":
                    model = mod or DEFAULT_MODELS["gemini"]
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                    resp = await client.post(
                        url,
                        json={
                            "contents": [
                                {
                                    "role": "user",
                                    "parts": [
                                        {"text": prompt},
                                        {"inline_data": {"mime_type": clean_mime, "data": b64}},
                                    ],
                                }
                            ]
                        },
                    )
                    resp.raise_for_status()
                    raw_text = _extract_gemini_text(resp.json())
                    source = f"Gemini ({model})"
                elif prov == "claude":
                    model = mod or DEFAULT_MODELS["claude"]
                    resp = await client.post(
                        "https://api.anthropic.com/v1/messages",
                        headers={
                            "x-api-key": api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json",
                        },
                        json={
                            "model": model,
                            "max_tokens": 900,
                            "messages": [
                                {
                                    "role": "user",
                                    "content": [
                                        {
                                            "type": "image",
                                            "source": {
                                                "type": "base64",
                                                "media_type": clean_mime,
                                                "data": b64,
                                            },
                                        },
                                        {"type": "text", "text": prompt},
                                    ],
                                }
                            ],
                        },
                    )
                    resp.raise_for_status()
                    blocks = resp.json().get("content") or []
                    raw_text = "\n".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict))
                    source = f"Claude ({model})"
                else:
                    endpoint = _validate_custom_endpoint(endpoint_override or "https://api.openai.com/v1/chat/completions")
                    model = mod or DEFAULT_MODELS["openai"]
                    resp = await client.post(
                        endpoint,
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={
                            "model": model,
                            "messages": [
                                {
                                    "role": "user",
                                    "content": [
                                        {"type": "text", "text": prompt},
                                        {"type": "image_url", "image_url": {"url": f"data:{clean_mime};base64,{b64}"}},
                                    ],
                                }
                            ],
                        },
                    )
                    resp.raise_for_status()
                    choices = resp.json().get("choices") or []
                    raw_content = ((choices[0].get("message") or {}).get("content") if choices else "") or ""
                    if isinstance(raw_content, list):
                        raw_text = "\n".join(str(b.get("text") or "") for b in raw_content if isinstance(b, dict))
                    else:
                        raw_text = str(raw_content)
                    source = f"{prov.upper()} ({model})"

                parsed = _extract_json_object(raw_text)
                if parsed:
                    return {"engine": f"VISION:{source}", "parsed": parsed}
            except Exception as exc:
                logger.warning("Vision OCR failed for %s (%s): %s", prov, mod or "default", _extract_http_error_detail(exc))
    return None


async def extract_pdf_expenses_with_vision_llm(
    pdf_bytes: bytes,
    page_images: list[tuple[int, str, bytes]],
    runtime_ai: dict[str, Any] | None = None,
    hint_text: str = "",
) -> dict[str, Any] | None:
    """Extract multi-row Korean card statement or scanned receipt entries from a PDF via configured AI providers."""
    if not pdf_bytes:
        return None
    active, endpoint_override = _resolve_vision_candidates(runtime_ai)
    if not active:
        return None

    pdf_b64 = base64.b64encode(pdf_bytes).decode("ascii")
    hint_note = f"\n추가 텍스트 힌트:\n{hint_text.strip()[:800]}" if hint_text.strip() else ""
    prompt = (
        "당신은 한국 법인카드·개인카드 스캔 PDF 청구명세서 및 다건 영수증 추출기입니다. "
        "첨부 PDF(또는 추출된 페이지 이미지)에서 합계/총계/취소 행을 제외한 실제 승인 내역을 모두 추출해 순수 JSON 객체 하나만 응답하세요.\n"
        '응답 형식: {"cardIssuer": "신한|삼성|현대|KB국민|롯데|하나|우리|BC|NH농협|기타", '
        '"rows": [{"pageNo": 1, "claimDate": "YYYY-MM-DD", "vendor": "가맹점명", '
        '"bizNo": "", "totalAmt": 0, "supplyAmt": 0, "vatAmt": 0, '
        '"approvalNo": "", "cardLast4": "", "description": "", "confidence": 0.9}]}.'
        f"{hint_note}"
    )

    timeout = httpx.Timeout(connect=10.0, read=60.0, write=20.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for prov, mod, api_key in active:
            try:
                if prov == "gemini":
                    model = mod or DEFAULT_MODELS["gemini"]
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                    resp = await client.post(
                        url,
                        json={
                            "contents": [
                                {
                                    "role": "user",
                                    "parts": [
                                        {"text": prompt},
                                        {"inline_data": {"mime_type": "application/pdf", "data": pdf_b64}},
                                    ],
                                }
                            ]
                        },
                    )
                    resp.raise_for_status()
                    raw_text = _extract_gemini_text(resp.json())
                    source = f"Gemini ({model})"
                elif prov == "claude":
                    model = mod or DEFAULT_MODELS["claude"]
                    resp = await client.post(
                        "https://api.anthropic.com/v1/messages",
                        headers={
                            "x-api-key": api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json",
                        },
                        json={
                            "model": model,
                            "max_tokens": 2200,
                            "messages": [
                                {
                                    "role": "user",
                                    "content": [
                                        {
                                            "type": "document",
                                            "source": {
                                                "type": "base64",
                                                "media_type": "application/pdf",
                                                "data": pdf_b64,
                                            },
                                        },
                                        {"type": "text", "text": prompt},
                                    ],
                                }
                            ],
                        },
                    )
                    resp.raise_for_status()
                    blocks = resp.json().get("content") or []
                    raw_text = "\n".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict))
                    source = f"Claude ({model})"
                else:
                    if not page_images:
                        continue
                    endpoint = _validate_custom_endpoint(endpoint_override or "https://api.openai.com/v1/chat/completions")
                    model = mod or DEFAULT_MODELS["openai"]
                    content_blocks: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
                    for _pno, pmime, pbytes in page_images[:6]:
                        pb64 = base64.b64encode(pbytes).decode("ascii")
                        content_blocks.append(
                            {"type": "image_url", "image_url": {"url": f"data:{pmime};base64,{pb64}"}}
                        )
                    resp = await client.post(
                        endpoint,
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={"model": model, "messages": [{"role": "user", "content": content_blocks}]},
                    )
                    resp.raise_for_status()
                    choices = resp.json().get("choices") or []
                    raw_content = ((choices[0].get("message") or {}).get("content") if choices else "") or ""
                    if isinstance(raw_content, list):
                        raw_text = "\n".join(str(b.get("text") or "") for b in raw_content if isinstance(b, dict))
                    else:
                        raw_text = str(raw_content)
                    source = f"{prov.upper()} ({model})"

                payload = _extract_json_payload(raw_text)
                rows_list: list[dict[str, Any]] = []
                card_issuer = ""
                if isinstance(payload, dict):
                    card_issuer = str(payload.get("cardIssuer") or "").strip()
                    if isinstance(payload.get("rows"), list):
                        rows_list = [r for r in payload["rows"] if isinstance(r, dict)]
                elif isinstance(payload, list):
                    rows_list = [r for r in payload if isinstance(r, dict)]
                if rows_list:
                    return {
                        "engine": f"PDF_VISION:{source}",
                        "cardIssuer": card_issuer,
                        "rows": rows_list,
                    }
            except Exception as exc:
                logger.warning("Vision PDF extraction failed for %s (%s): %s", prov, mod or "default", _extract_http_error_detail(exc))
    return None
