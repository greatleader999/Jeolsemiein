"""Sprint 5-5: JeolseAI 4.0 Deterministic What-If Simulator & 12-Domain Anomaly Detection Engine."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ConfigTaxRate,
    ErpAsPmSchedule,
    ErpCalibrationGauge,
    ErpExpenseClaim,
    ErpItem,
    ErpLeaveRequest,
    ErpNcrReport,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpStockCount,
    ErpStockLot,
    ErpWorkflowCase,
    GrantMatched,
    TxLedger,
)
from app.services.closing_dispatch_service import compute_fx_revaluation
from app.services.enterprise_ops_v5_service import (
    list_budgets_bva,
    list_expense_claims,
    list_projects_pnl,
)
from app.services.tax_service import (
    calc_entertainment_limit,
    calculate_income_or_corp_tax,
)
from app.services.workflow_service import evaluate_case_detail


def _clamp_float(val: Any, default: float, low: float, high: float) -> float:
    try:
        num = float(val if val is not None else default)
    except (TypeError, ValueError):
        num = default
    return max(low, min(high, num))


def _clamp_int(val: Any, default: int, low: int, high: int) -> int:
    try:
        num = int(round(float(val if val is not None else default)))
    except (TypeError, ValueError):
        num = default
    return max(low, min(high, num))


def run_what_if_simulation(db: Session, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run deterministic P&L, corporate tax, FX revaluation, hiring, and CAPEX What-If simulation."""
    p = params or {}
    year_i = _clamp_int(p.get("year"), 2026, 2020, 2035)
    sales_delta_pct = _clamp_float(p.get("salesDeltaPct"), 0.0, -80.0, 300.0)
    cost_delta_pct = _clamp_float(p.get("costDeltaPct"), 0.0, -80.0, 300.0)
    extra_headcount = _clamp_int(p.get("extraHeadcount"), 0, -50, 200)
    avg_monthly_salary = _clamp_int(p.get("avgMonthlySalaryKrw"), 4_000_000, 0, 50_000_000)
    fx_shock_pct = _clamp_float(p.get("fxShockPct"), 0.0, -50.0, 100.0)
    capex_krw = _clamp_int(p.get("capexKrw"), 0, 0, 50_000_000_000)
    capex_life_years = _clamp_int(p.get("capexLifeYears"), 5, 1, 20)

    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    company_name = (cfg.get("company_name") or "아인엑스(주)").strip()
    biz_type = (cfg.get("biz_type") or "CORP").strip().upper()
    is_sme = (cfg.get("is_sme") or "true").strip().lower() == "true"

    yr_prefix = f"{year_i}-"
    rows = db.query(TxLedger).filter(TxLedger.tx_date.like(f"{yr_prefix}%"), TxLedger.confirmed != "N").all()
    # 대시보드와 같은 기준: 외화환산·이자 등 영업외 계정은 빼고, 불공제 매입세액은 비용에 더한다
    non_op_accts = {"외화환산이익", "외화환산손실", "외환차익", "외환차손", "이자수익", "이자비용"}
    op_rows = [r for r in rows if str(r.account_code or "") not in non_op_accts]
    base_sales = sum(int(r.supply_amt or 0) for r in op_rows if r.tx_type == "매출")
    base_cost = sum(
        int(r.supply_amt or 0) + (int(r.vat_amt or 0) if str(r.vat_deductible or "Y").upper() == "N" else 0)
        for r in op_rows
        if r.tx_type != "매출"
    )
    base_op = base_sales - base_cost

    applied_grants = db.query(GrantMatched).filter(GrantMatched.apply_to_sim.is_(True)).all()
    grant_benefit = sum(int(g.est_cash_benefit or 0) for g in applied_grants)

    corp_rate_rows = [
        {"rule_key": r.rule_key, "rate_value": r.rate_value, "effective_from": r.effective_from, "effective_to": r.effective_to}
        for r in db.query(ConfigTaxRate).filter(ConfigTaxRate.status == "ACTIVE", ConfigTaxRate.rule_key.like("CORP_%")).all()
    ]
    base_tax_res = calculate_income_or_corp_tax(
        max(0, base_op),
        entity_type=biz_type,
        is_sme=is_sme,
        tax_year=year_i,
        rate_rows=corp_rate_rows,
    )
    base_tax = int(base_tax_res["total"])
    base_net = base_op + grant_benefit - base_tax

    # Simulated changes
    sim_sales = int(round(base_sales * (1.0 + sales_delta_pct / 100.0)))
    sim_base_cost = int(round(base_cost * (1.0 + cost_delta_pct / 100.0)))
    # Includes approx 10.5% employer 4대보험 burden
    annual_hiring_cost = int(round(extra_headcount * avg_monthly_salary * 12 * 1.105))
    annual_capex_depr = int(round(capex_krw / capex_life_years)) if capex_krw > 0 else 0

    fx_delta_krw = 0
    base_fx = compute_fx_revaluation(db, f"{year_i}-12")
    if abs(fx_shock_pct) > 1e-6:
        shocked_rates = {
            k: round(float(v) * (1.0 + fx_shock_pct / 100.0), 4)
            for k, v in (base_fx.get("ratesUsed") or {}).items()
            if k != "KRW"
        }
        shocked_fx = compute_fx_revaluation(db, f"{year_i}-12", closing_rates=shocked_rates)
        fx_delta_krw = int(shocked_fx["netFxDiffKrw"]) - int(base_fx["netFxDiffKrw"])

    sim_total_cost = sim_base_cost + annual_hiring_cost + annual_capex_depr
    sim_op = sim_sales - sim_total_cost
    sim_pretax = sim_op + fx_delta_krw
    sim_tax_res = calculate_income_or_corp_tax(
        max(0, sim_pretax),
        entity_type=biz_type,
        is_sme=is_sme,
        tax_year=year_i,
        rate_rows=corp_rate_rows,
    )
    sim_tax = int(sim_tax_res["total"])
    sim_net = sim_pretax + grant_benefit - sim_tax

    annual_cash_impact = (sim_net - base_net) - capex_krw + annual_capex_depr

    highlights: list[str] = []
    net_delta = sim_net - base_net
    tax_delta = sim_tax - base_tax
    highlights.append(
        f"예상 세후순이익이 기준({base_net:,}원) 대비 {net_delta:+,}원 변동하여 {sim_net:,}원으로 추산됩니다."
    )
    if base_op <= 200_000_000 < sim_pretax and biz_type == "CORP":
        highlights.append("과세표준이 법인세 2억 원 초과 구간(2026년 20% 누진구간)에 진입합니다.")
    elif sim_pretax <= 200_000_000 < base_op and biz_type == "CORP":
        highlights.append("과세표준이 2억 원 이하 저율 구간(2026년 10%)으로 내려가 세부담이 크게 완화됩니다.")
    if extra_headcount > 0:
        highlights.append(
            f"추가 채용 {extra_headcount}명(월 {avg_monthly_salary:,}원) 연간 인건비·4대보험 부담은 {annual_hiring_cost:,}원입니다."
        )
    if capex_krw > 0:
        highlights.append(
            f"설비투자 {capex_krw:,}원({capex_life_years}년 상각) 반영 시 연 감가상각 {annual_capex_depr:,}원이 손금 산입됩니다."
        )
    if abs(fx_delta_krw) > 0:
        highlights.append(
            f"환율 {fx_shock_pct:+.1f}% 변동 시 미결 외화 채권·채무 평가손익이 {fx_delta_krw:+,}원 추가 반영됩니다."
        )

    return {
        "year": year_i,
        "company": company_name,
        "taxLabel": str(base_tax_res["taxLabel"]),
        "inputs": {
            "year": year_i,
            "salesDeltaPct": sales_delta_pct,
            "costDeltaPct": cost_delta_pct,
            "extraHeadcount": extra_headcount,
            "avgMonthlySalaryKrw": avg_monthly_salary,
            "fxShockPct": fx_shock_pct,
            "capexKrw": capex_krw,
            "capexLifeYears": capex_life_years,
        },
        "baseline": {
            "salesKrw": base_sales,
            "costKrw": base_cost,
            "opProfitKrw": base_op,
            "taxKrw": base_tax,
            "grantBenefitKrw": grant_benefit,
            "netProfitKrw": base_net,
        },
        "simulated": {
            "salesKrw": sim_sales,
            "costKrw": sim_total_cost,
            "opProfitKrw": sim_op,
            "fxDeltaKrw": fx_delta_krw,
            "pretaxProfitKrw": sim_pretax,
            "taxKrw": sim_tax,
            "grantBenefitKrw": grant_benefit,
            "netProfitKrw": sim_net,
        },
        "delta": {
            "salesKrw": sim_sales - base_sales,
            "costKrw": sim_total_cost - base_cost,
            "opProfitKrw": sim_op - base_op,
            "fxDeltaKrw": fx_delta_krw,
            "taxKrw": tax_delta,
            "netProfitKrw": net_delta,
            "annualCashImpactKrw": annual_cash_impact,
        },
        "breakdown": {
            "annualHiringCostKrw": annual_hiring_cost,
            "annualCapexDeprKrw": annual_capex_depr,
            "openFxDocs": int(base_fx.get("openDocCount") or 0),
        },
        "highlights": highlights,
    }


def parse_what_if_from_question(question: str) -> dict[str, Any]:
    """Extract numeric What-If deltas from natural Korean phrasing."""
    q = str(question or "")
    params: dict[str, Any] = {}

    m_sales = re.search(r"매출[^0-9+-]{0,8}([+-]?\d+(?:\.\d+)?)\s*%", q)
    if m_sales:
        v = float(m_sales.group(1))
        tail = q[m_sales.end() : m_sales.end() + 8]
        if any(k in tail for k in ("감소", "하락", "줄", "빠지")) and v > 0:
            v = -v
        params["salesDeltaPct"] = v

    m_cost = re.search(r"(?:원가|비용|경비)[^0-9+-]{0,8}([+-]?\d+(?:\.\d+)?)\s*%", q)
    if m_cost:
        v = float(m_cost.group(1))
        tail = q[m_cost.end() : m_cost.end() + 8]
        if any(k in tail for k in ("절감", "감소", "하락", "줄", "낮추")) and v > 0:
            v = -v
        params["costDeltaPct"] = v

    m_hire = re.search(r"(?:채용|충원|인원|직원)[^0-9]{0,6}(\d+)\s*명", q)
    if not m_hire:
        m_hire = re.search(r"(\d+)\s*명\s*(?:채용|충원|늘|증원)", q)
    if m_hire:
        params["extraHeadcount"] = int(m_hire.group(1))

    m_fx = re.search(r"환율[^0-9+-]{0,8}([+-]?\d+(?:\.\d+)?)\s*%", q)
    if m_fx:
        v = float(m_fx.group(1))
        tail = q[m_fx.end() : m_fx.end() + 8]
        if any(k in tail for k in ("하락", "내리", "떨어", "절하")) and v > 0:
            v = -v
        params["fxShockPct"] = v

    m_capex = re.search(r"(?:설비|투자|capex)[^0-9]{0,8}(\d+(?:\.\d+)?)\s*(억|천만|백만|만원)", q, re.IGNORECASE)
    if m_capex:
        num = float(m_capex.group(1))
        unit = m_capex.group(2)
        mult = {"억": 100_000_000, "천만": 10_000_000, "백만": 1_000_000, "만원": 10_000}.get(unit, 1)
        params["capexKrw"] = int(round(num * mult))

    if not params:
        params = {"salesDeltaPct": 10.0, "costDeltaPct": -3.0}
    return params


def detect_enterprise_anomalies(
    db: Session,
    allowed_domains: set[str],
    period_ym: str = "2026-12",
) -> dict[str, Any]:
    """Scan live DB within RBAC-allowed domains for duplicates, breaches, delays, and closing risks."""
    ym = str(period_ym or "2026-12").strip()[:7]
    year_i = int(ym[:4]) if ym[:4].isdigit() else 2026
    today_s = date.today().isoformat()
    anomalies: list[dict[str, Any]] = []
    domains_checked: list[str] = []

    def _add(
        severity: str,
        domain: str,
        domain_label: str,
        code: str,
        title: str,
        detail: str,
        tab: str,
        sub_tab: str = "",
    ) -> None:
        anomalies.append(
            {
                "severity": severity,
                "domain": domain,
                "domainLabel": domain_label,
                "code": code,
                "title": title,
                "detail": detail,
                "actionTab": tab,
                "actionSubTab": sub_tab,
            }
        )

    if "ledger" in allowed_domains:
        domains_checked.append("ledger")
        rows = db.query(TxLedger).all()
        dup_groups: dict[tuple[str, str, int], list[TxLedger]] = defaultdict(list)
        unconf_high = 0
        rev_sum = 0
        ent_sum = 0
        veh_sum = 0
        for r in rows:
            sup = int(r.supply_amt or 0)
            if sup > 0 and r.vendor:
                dup_groups[(r.tx_date, r.vendor.strip(), sup)].append(r)
            if r.confirmed != "Y" and abs(sup) >= 1_000_000:
                unconf_high += 1
            if r.tx_type == "매출":
                rev_sum += sup
            elif "접대" in (r.account_code or "") or "기업업무추진" in (r.account_code or ""):
                ent_sum += sup
            elif "차량" in (r.account_code or "") or "차량" in (r.description or ""):
                veh_sum += sup

        dup_cnt = sum(1 for grp in dup_groups.values() if len(grp) >= 2)
        if dup_cnt > 0:
            sample_key = next(k for k, grp in dup_groups.items() if len(grp) >= 2)
            _add(
                "HIGH",
                "ledger",
                "전표·회계",
                "DUP-TX",
                f"동일 일자·거래처·금액 중복 의심 전표 {dup_cnt}건",
                f"예: {sample_key[0]} · {sample_key[1]} ({sample_key[2]:,}원) 등 이중 기표 여부를 확인하세요.",
                "ledger",
            )
        if unconf_high > 0:
            _add(
                "MEDIUM",
                "ledger",
                "전표·회계",
                "UNCONF-1M",
                f"100만 원 이상 미확정 전표 {unconf_high}건",
                "고액 미확정 전표는 부가세/결산 집계 전 증빙 검증이 필요합니다.",
                "ledger",
            )
        # 회사 설정의 중소기업 여부로 접대비 한도를 본다 (일반기업 기본한도 1,200만원)
        sme_row = db.query(CompanyConfig).filter(CompanyConfig.key == "is_sme").first()
        co_is_sme = ((sme_row.value if sme_row else "true") or "true").strip().lower() == "true"
        ent_cap = calc_entertainment_limit(rev_sum, is_sme=co_is_sme).get("annualLimit", 36_000_000 if co_is_sme else 12_000_000)
        if ent_cap > 0 and ent_sum > ent_cap * 0.8:
            _add(
                "HIGH" if ent_sum > ent_cap else "MEDIUM",
                "ledger",
                "세무조정",
                "CAP-ENT",
                "접대비 한도 임계치 도달/초과",
                f"누적 접대비 {ent_sum:,}원 / 한도 {ent_cap:,}원 ({round(ent_sum / ent_cap * 100, 1)}%)",
                "reports",
            )
        if veh_sum > 15_000_000:
            _add(
                "MEDIUM",
                "ledger",
                "세무조정",
                "CAP-VEH",
                "업무용 승용차 비용 한도 점검",
                f"차량 관련 누적 비용 {veh_sum:,}원 — 운행일지 미작성 시 대당 1,500만 원 한도 초과 위험.",
                "reports",
            )

    if "mdm" in allowed_domains:
        domains_checked.append("mdm")
        bva = list_budgets_bva(db, year=year_i)
        over_b = [b for b in bva["budgets"] if b["status"] == "OVER"]
        warn_b = [b for b in bva["budgets"] if b["status"] == "WARN"]
        for b in over_b[:3]:
            _add(
                "HIGH",
                "mdm",
                "예산 BVA",
                f"BDG-{b['accountCode']}",
                f"[{b['dept']}] {b['accountCode']} 예산 초과 ({b['utilizationPct']}%)",
                f"예산 {b['annualBudgetKrw']:,}원 대비 실적 {b['actualKrw']:,}원",
                "mdm",
                "BUDGET",
            )
        if not over_b and warn_b:
            b = warn_b[0]
            _add(
                "MEDIUM",
                "mdm",
                "예산 BVA",
                "BDG-WARN",
                f"[{b['dept']}] {b['accountCode']} 예산 경고 ({b['utilizationPct']}%)",
                f"임계율({b['warnThresholdPct']}%)을 넘어섰습니다.",
                "mdm",
                "BUDGET",
            )

        prj = list_projects_pnl(db)
        loss_p = [p for p in prj["projects"] if p["grossProfitKrw"] < 0]
        if loss_p:
            _add(
                "HIGH",
                "mdm",
                "프로젝트 손익",
                loss_p[0]["projectCode"],
                f"적자 프로젝트 {len(loss_p)}건 감지",
                f"{loss_p[0]['name']} (손익 {loss_p[0]['grossProfitKrw']:+,}원)",
                "mdm",
                "PROJECT",
            )

        fx_res = compute_fx_revaluation(db, ym)
        if fx_res["openDocCount"] > 0 and not fx_res["alreadyPostedTxId"] and abs(int(fx_res["netFxDiffKrw"])) > 0:
            _add(
                "MEDIUM",
                "mdm",
                "결산·외화평가",
                f"FX-{ym}",
                f"{ym} 기말 외화 환산평가 미반영 ({fx_res['openDocCount']}건)",
                f"순 평가차액 {fx_res['netFxDiffKrw']:+,}원 — 결산 콕핏에서 원장 전기하세요.",
                "mdm",
                "CLOSING",
            )

    if "payroll" in allowed_domains or "ledger" in allowed_domains:
        domains_checked.append("payroll")
        claims = list_expense_claims(db)
        sub_cnt = int(claims["kpis"]["submittedCount"])
        if sub_cnt > 0:
            _add(
                "MEDIUM",
                "payroll",
                "지출결의",
                "EXP-WAIT",
                f"경비 지출결의 승인 대기 {sub_cnt}건",
                "결재 승인 시 매입/비용 원장으로 자동 전기됩니다.",
                "payroll",
                "EXPENSE",
            )
        from app.services.expense_compliance_v6_service import evaluate_expense_tax_risks, list_reimburse_batches

        guard_res = evaluate_expense_tax_risks(db, is_admin=True)
        high_guard = int((guard_res.get("summary") or {}).get("highCount") or 0)
        if high_guard > 0:
            first_f = next((f for f in guard_res.get("flags") or [] if f.get("severity") == "HIGH"), None)
            _add(
                "HIGH",
                "payroll",
                "경비 세무가드",
                "EXP-TAX-GUARD",
                f"경비 세법 고위험(불공제 누락·3만원 초과 등) {high_guard}건",
                (f"{first_f['claimNo']} {first_f['vendor']}: {first_f['title']}" if first_f else "세무가드 탭에서 불공제 전환·증빙 보완이 필요합니다."),
                "payroll",
                "EXPENSE_GUARD",
            )
        rmb_res = list_reimburse_batches(db)
        if int(rmb_res.get("unpaidCount") or 0) > 0:
            _add(
                "MEDIUM",
                "payroll",
                "개인카드 환급",
                "EXP-REIMB",
                f"개인카드 미환급 {rmb_res['unpaidCount']}건 ({rmb_res['unpaidTotalKrw']:,}원)",
                "승인 완료 건이 원장에 반영되었으며 CMS·급여 일괄 환급 배치를 실행할 수 있습니다.",
                "payroll",
                "EXPENSE_GUARD",
            )
        pend_leave = db.query(ErpLeaveRequest).filter(ErpLeaveRequest.state == "PENDING").count()
        if pend_leave > 0:
            _add(
                "LOW",
                "payroll",
                "근태·연차",
                "LEAVE-WAIT",
                f"연차·휴가 승인 대기 {pend_leave}건",
                "근태·연차 관리 탭에서 승인/반려 처리할 수 있습니다.",
                "payroll",
                "ATTEND",
            )

    if "inventory" in allowed_domains:
        domains_checked.append("inventory")
        lot_avail: dict[str, float] = defaultdict(float)
        for lot in db.query(ErpStockLot).all():
            lot_avail[lot.item_code] += max(0.0, float(lot.qty_on_hand or 0) - float(lot.qty_reserved or 0))
        shortages = [
            it
            for it in db.query(ErpItem).filter(ErpItem.is_active.is_(True), ErpItem.safety_stock > 0).all()
            if lot_avail.get(it.item_code, 0.0) < float(it.safety_stock or 0)
        ]
        if shortages:
            names = ", ".join(s.item_code for s in shortages[:3])
            _add(
                "HIGH",
                "inventory",
                "자재·재고",
                shortages[0].item_code,
                f"안전재고 미달 품목 {len(shortages)}건 ({names})",
                "긴급 구매요청(PR) 또는 생산 작업지시가 필요합니다.",
                "inventory",
                "SUMMARY",
            )
        open_cnt = (
            db.query(ErpStockCount)
            .filter(
                ErpStockCount.diff_qty != 0,
                ~ErpStockCount.state.in_(["MATCHED", "ADJUSTED", "POSTED", "CLOSED"]),
            )
            .count()
        )
        if open_cnt > 0:
            _add(
                "MEDIUM",
                "inventory",
                "재고실사",
                "CNT-DIFF",
                f"미반영 재고실사 차이 {open_cnt}건",
                "장부 재고와 실사 수량 차이를 확정 조정하세요.",
                "inventory",
                "COUNT",
            )

    if "purchasing" in allowed_domains:
        domains_checked.append("purchasing")
        rec_po_ids = [r.id for r in db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.state == "RECEIVED").all()]
        unmatched = (
            db.query(ErpPurchaseOrderLine)
            .filter(ErpPurchaseOrderLine.po_id.in_(rec_po_ids), ErpPurchaseOrderLine.match_state != "MATCHED")
            .count()
            if rec_po_ids
            else 0
        )
        if unmatched > 0:
            _add(
                "MEDIUM",
                "purchasing",
                "구매 3-Way",
                "PO-3WAY",
                f"입고완료 발주 중 3-Way 매칭 대기 {unmatched}건",
                "발주·입고·송장 대조 후 매입 전표를 확정하세요.",
                "purchasing",
                "PO",
            )

    if "quality" in allowed_domains:
        domains_checked.append("quality")
        open_ncr = db.query(ErpNcrReport).filter(ErpNcrReport.state == "OPEN").count()
        if open_ncr > 0:
            _add(
                "HIGH",
                "quality",
                "품질·NCR",
                "NCR-OPEN",
                f"미결 부적합(NCR) {open_ncr}건",
                "원인 분석 및 CAPA 시정조치 연결이 필요합니다.",
                "quality",
                "NCR",
            )
        overdue_g = sum(
            1
            for g in db.query(ErpCalibrationGauge).filter(ErpCalibrationGauge.is_active.is_(True)).all()
            if g.next_due_date and g.next_due_date < today_s
        )
        if overdue_g > 0:
            _add(
                "MEDIUM",
                "quality",
                "계측기 교정",
                "GAUGE-DUE",
                f"교정기한 초과 계측기 {overdue_g}대",
                "ISO 품질 감사 대비 검교정 이력을 갱신하세요.",
                "quality",
                "GAUGE",
            )

    if "as" in allowed_domains:
        domains_checked.append("as")
        overdue_pm = sum(
            1
            for pm in db.query(ErpAsPmSchedule).filter(ErpAsPmSchedule.is_active.is_(True)).all()
            if pm.next_due_date and pm.next_due_date < today_s
        )
        if overdue_pm > 0:
            _add(
                "MEDIUM",
                "as",
                "AS·정기점검",
                "PM-DUE",
                f"정기점검(PM) 기한 경과 {overdue_pm}건",
                "고객사 예방보전 점검 일정을 완료 처리하세요.",
                "as",
                "PM",
            )

    if "workflow" in allowed_domains:
        domains_checked.append("workflow")
        for c in db.query(ErpWorkflowCase).filter(ErpWorkflowCase.state.in_(["ACTIVE", "REWORK"])).all():
            det = evaluate_case_detail(db, c)
            if det["hasBottleneck"]:
                _add(
                    "HIGH" if int(det["maxBottleneckScore"]) >= 60 else "MEDIUM",
                    "workflow",
                    "워크플로우",
                    det["caseNo"],
                    f"결재 병목 지연: {det['title']} (점수 {det['maxBottleneckScore']})",
                    f"{det['blueprintCode']} 결재 단계에서 SLA가 지연되고 있습니다.",
                    "workflow",
                    "GRAPH",
                )

    sev_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    anomalies.sort(key=lambda x: (sev_rank.get(x["severity"], 9), x["domain"], x["code"]))

    return {
        "periodYm": ym,
        "totalCount": len(anomalies),
        "highCount": sum(1 for a in anomalies if a["severity"] == "HIGH"),
        "mediumCount": sum(1 for a in anomalies if a["severity"] == "MEDIUM"),
        "lowCount": sum(1 for a in anomalies if a["severity"] == "LOW"),
        "domainsChecked": domains_checked,
        "anomalies": anomalies,
    }
