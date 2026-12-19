"""Sprint 7-4 Service: Severance Simulator, Executive Retirement Limits, Social Insurance & Youth Tax Guards, Org-Based Approvers.

계산 기준과 단순화 가정
- 평균임금: 기준일 직전 3개월 임금총액(기본급 + 정기 비과세 수당) + 연간 상여(인사카드 개인 상여 x 12)의 3/12
  + 미사용 연차수당 추정액의 3/12 를 그 3개월 일수로 나눈다. 통상임금(기본급 / 209h x 8h)보다 낮으면 통상임금을 쓴다.
- 법정 퇴직금: 1일 평균임금 x 30일 x 재직일수 / 365 (근로자퇴직급여 보장법 제8조, 1년 이상 재직자).
- 임원 퇴직소득 한도(소득세법 제22조 제3항): 2012~2019 근무분은 연평균급여 x 10% x 근속연수 x 3,
  2020년 이후 근무분은 x 2. 과거 3년 평균급여 대신 현재 연간 총급여를 쓴다.
- 임원 퇴직급여 손금 한도(법인세법 시행령 제44조 제4항 제2호, 정관 규정이 없는 경우): 직전 1년 총급여 x 10% x 근속연수.
- 4대보험: 취득·상실 신고는 사유 발생일이 속한 달의 다음 달 15일, 건강보험 상실은 14일 이내로 체크리스트를 만든다.
- 청년 소득세 감면(조세특례제한법 제30조): 취업일부터 5년이 되는 날이 속한 달의 말일까지로 본다.
"""

from __future__ import annotations

import calendar
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ErpDepartment,
    ErpHrAppointment,
    ErpHrInsuranceTask,
    ErpLeaveRequest,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.enterprise_ops_v5_service import calc_legal_annual_leave
from app.services.inventory_service import assert_period_unlocked
from app.services.ledger_service import add_ledger_entry
from app.services.hr_profile_doc_service import _resolve_my_employee
from app.services.payroll_service import allocate_by_weights

KST = timezone(timedelta(hours=9))
EXECUTIVE_RAW_TYPES = {"CORP_CEO", "EXECUTIVE"}


def _today() -> date:
    return datetime.now(KST).date()


def _parse_date(raw: str, fallback: date | None = None) -> date | None:
    try:
        return date.fromisoformat(str(raw or "")[:10])
    except ValueError:
        return fallback


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _month_end(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def _next_month_10(d: date) -> date:
    n = _add_months(date(d.year, d.month, 1), 1)
    return date(n.year, n.month, 10)


def _next_month_15(d: date) -> date:
    nm = _add_months(date(d.year, d.month, 1), 1)
    return date(nm.year, nm.month, 15)


def _years_between(start: date, end: date) -> float:
    """근속연수: 1년 미만 개월은 월할(12분의 개월수), 1개월 미만 일수는 1개월로 본다."""
    if end <= start:
        return 0.0
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    if _add_months(start, months) < end:
        months += 1  # 1개월 미만 끝수는 1개월로 본다
    return round(max(0, months) / 12.0, 4)


def is_executive(e: MasterEmployee) -> bool:
    raw = str(e.raw_type or "").upper()
    return raw in EXECUTIVE_RAW_TYPES or "임원" in str(e.employment_type or "") or "대표" in str(e.employment_type or "")


def _used_annual_leave(db: Session, year: int) -> dict[str, float]:
    out: dict[str, float] = {}
    for lv in (
        db.query(ErpLeaveRequest)
        .filter(ErpLeaveRequest.start_date.like(f"{year:04d}-%"), ErpLeaveRequest.state == "APPROVED")
        .all()
    ):
        if lv.leave_type in {"ANNUAL", "HALF_AM", "HALF_PM"}:
            out[lv.emp_id] = out.get(lv.emp_id, 0.0) + float(lv.days or 0.0)
    return out


OWNER_RAW_TYPES = {"CORP_CEO", "SOLE_OWNER"}
SEVERANCE_ACCRUAL_SOURCE = "SEVERANCE_ACCRUAL"
SEVERANCE_ACCRUAL_ACCOUNT = "인건비(퇴직급여충당금 전입)"


def _load_bonus_schedule(db: Session) -> dict[str, dict[str, Any]]:
    """급여·보너스 화면의 월별 보너스 지급 조건 (CompanyConfig payroll_bonus_schedule)."""
    row = db.query(CompanyConfig).filter(CompanyConfig.key == "payroll_bonus_schedule").first()
    default = {"12": {"mode": "PROPORTIONAL", "total": 40_000_000}}
    if not row or not row.value:
        return default
    try:
        parsed = json.loads(row.value)
        return parsed if isinstance(parsed, dict) else default
    except (TypeError, ValueError):
        return default


def annual_bonus_by_employee(db: Session) -> dict[str, int]:
    """보너스 지급 조건(월별 방식·재원)을 급여 계산과 같은 규칙으로 직원별 연간 상여로 나눈다."""
    emps = db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all()
    if not emps:
        return {}
    total_base = sum(int(e.base_salary or 0) for e in emps)
    out: dict[str, int] = {e.emp_id: 0 for e in emps}
    for cfg in _load_bonus_schedule(db).values():
        mode = str((cfg or {}).get("mode") or "PROPORTIONAL").upper()
        pool = max(0, int((cfg or {}).get("total") or 0))
        if mode == "INDIVIDUAL":
            for e in emps:
                out[e.emp_id] += int(e.custom_bonus or 0)
            continue
        if mode == "PROPORTIONAL" and total_base > 0:
            weights = [int(e.base_salary or 0) for e in emps]
        elif mode == "STAFF_ONLY":
            weights = [0 if str(e.raw_type or "").upper() in OWNER_RAW_TYPES else 1 for e in emps]
        else:
            weights = [1 for _ in emps]
        # 급여 결산과 같은 최대잔여법으로 나눠 월 상여 합계가 재원과 정확히 같게 한다
        for e, b in zip(emps, allocate_by_weights(pool, weights)):
            out[e.emp_id] += b
    return out


_INCOME_TAX_BRACKETS = [
    (14_000_000, 0.06, 0),
    (50_000_000, 0.15, 1_260_000),
    (88_000_000, 0.24, 5_760_000),
    (150_000_000, 0.35, 15_440_000),
    (300_000_000, 0.38, 19_940_000),
    (500_000_000, 0.40, 25_940_000),
    (1_000_000_000, 0.42, 35_940_000),
    (float("inf"), 0.45, 65_940_000),
]


def _basic_income_tax(base: float) -> float:
    for limit, rate, deduction in _INCOME_TAX_BRACKETS:
        if base <= limit:
            return max(0.0, base * rate - deduction)
    return 0.0


def calc_retirement_income_tax(retire_income: int, service_years: int) -> dict[str, int]:
    """퇴직소득세 (소득세법 제48조·제55조, 2023년 이후 근속연수공제). 지방소득세는 10%."""
    income = max(0, int(retire_income or 0))
    y = max(0, int(service_years or 0))
    if income <= 0 or y <= 0:
        return {"serviceYearsForTax": y, "serviceDeductionKrw": 0, "convertedPayKrw": 0, "taxBaseKrw": 0,
                "retirementIncomeTaxKrw": 0, "localIncomeTaxKrw": 0, "netSeveranceKrw": income}
    if y <= 5:
        sd = 1_000_000 * y
    elif y <= 10:
        sd = 5_000_000 + 2_000_000 * (y - 5)
    elif y <= 20:
        sd = 15_000_000 + 2_500_000 * (y - 10)
    else:
        sd = 40_000_000 + 3_000_000 * (y - 20)
    sd = min(sd, income)
    conv = (income - sd) * 12 / y
    if conv <= 8_000_000:
        cd = conv
    elif conv <= 70_000_000:
        cd = 8_000_000 + (conv - 8_000_000) * 0.60
    elif conv <= 100_000_000:
        cd = 45_200_000 + (conv - 70_000_000) * 0.55
    elif conv <= 300_000_000:
        cd = 61_700_000 + (conv - 100_000_000) * 0.45
    else:
        cd = 151_700_000 + (conv - 300_000_000) * 0.35
    tax_base = max(0.0, conv - cd)
    tax = int(_basic_income_tax(tax_base) * y / 12) // 10 * 10
    local = int(tax * 0.1) // 10 * 10
    return {
        "serviceYearsForTax": y,
        "serviceDeductionKrw": int(sd),
        "convertedPayKrw": int(conv),
        "taxBaseKrw": int(tax_base),
        "retirementIncomeTaxKrw": tax,
        "localIncomeTaxKrw": local,
        "netSeveranceKrw": income - tax - local,
    }


def _tax_service_years(hire: date, ref: date) -> int:
    """근속연수: 1년 미만 끝수는 1년으로 본다."""
    # 퇴직금 근속일수((ref − hire).days)와 같은 기준으로 센다: 기준일이 입사 기념일이면 끝수가 없다
    months = (ref.year - hire.year) * 12 + (ref.month - hire.month) + (1 if ref.day > hire.day else 0)
    return max(0, -(-max(0, months) // 12))


def calc_severance(
    e: MasterEmployee,
    ref: date,
    unused_leave_days: float = 0.0,
    annual_bonus: int | None = None,
    overtime_3m: int = 0,
) -> dict[str, Any]:
    hire = _parse_date(e.hire_date, ref) or ref
    service_days = max(0, (ref - hire).days)
    # 직원 마스터의 월 급여(base_salary)는 비과세 수당이 포함된 월 지급총액이다. 수당을 다시 더하지 않는다.
    monthly_wage = int(e.base_salary or 0)
    if annual_bonus is None:
        annual_bonus = int(e.custom_bonus or 0) * 12
    annual_bonus = max(0, int(annual_bonus))
    ordinary_daily = round(int(e.base_salary or 0) / 209.0 * 8.0)
    leave_allowance = round(max(0.0, unused_leave_days) * ordinary_daily)
    three_m_start = _add_months(ref, -3)
    days_3m = max(1, (ref - three_m_start).days)
    # 연장·야간·휴일수당도 임금이므로 최근 3개월 지급분을 평균임금에 넣는다
    wage_3m = monthly_wage * 3 + max(0, int(overtime_3m or 0)) + round(annual_bonus * 3 / 12) + round(leave_allowance * 3 / 12)
    avg_daily = round(wage_3m / days_3m)
    daily = max(avg_daily, ordinary_daily)
    eligible = service_days >= 365
    severance = round(daily * 30 * service_days / 365) if eligible else 0
    tax = calc_retirement_income_tax(severance, _tax_service_years(hire, ref)) if eligible else calc_retirement_income_tax(0, 0)
    return {
        **tax,
        "hireDate": hire.isoformat(),
        "serviceDays": service_days,
        "serviceYears": round(service_days / 365.0, 2),
        "eligible": eligible,
        "monthlyWageKrw": monthly_wage,
        "annualBonusKrw": annual_bonus,
        "unusedLeaveAllowanceKrw": leave_allowance,
        "threeMonthDays": days_3m,
        "threeMonthWageKrw": wage_3m,
        "avgDailyWageKrw": avg_daily,
        "ordinaryDailyWageKrw": ordinary_daily,
        "appliedDailyWageKrw": daily,
        "dailyWageBasis": "AVERAGE" if avg_daily >= ordinary_daily else "ORDINARY",
        "severanceKrw": severance,
    }


def calc_executive_limits(
    e: MasterEmployee,
    ref: date,
    planned_pay: int,
    articles_rule: bool,
    annual_bonus: int | None = None,
) -> dict[str, Any]:
    hire = _parse_date(e.hire_date, ref) or ref
    non_tax = int(e.non_tax_meal or 0) + int(e.non_tax_car or 0) + int(e.non_tax_childcare or 0) + int(
        e.non_tax_research or 0
    )
    bonus = int(e.custom_bonus or 0) * 12 if annual_bonus is None else int(annual_bonus)
    # 총급여(비과세 제외) 기준. 3년 평균 대신 현재 연봉을 쓴다.
    annual_taxable = max(0, int(e.base_salary or 0) - non_tax) * 12 + max(0, bonus)
    part_a_start = max(hire, date(2012, 1, 1))
    part_a_end = min(ref, date(2019, 12, 31) + timedelta(days=1))
    years_a = _years_between(part_a_start, part_a_end) if part_a_start < part_a_end else 0.0
    part_b_start = max(hire, date(2020, 1, 1))
    years_b = _years_between(part_b_start, ref) if part_b_start < ref else 0.0
    total_years = _years_between(hire, ref)
    # 2011년 이전 근속분은 한도 적용 대상이 아니다. 근속기간 비율로 나눠 한도에 더한다.
    years_pre = _years_between(hire, date(2012, 1, 1)) if hire < date(2012, 1, 1) else 0.0
    pre2012_exempt = round(planned_pay * years_pre / total_years) if total_years > 0 else 0
    income_limit = round(pre2012_exempt + annual_taxable * 0.1 * years_a * 3 + annual_taxable * 0.1 * years_b * 2)
    corp_limit = None if articles_rule else round(annual_taxable * 0.1 * total_years)

    over_income = max(0, planned_pay - income_limit)
    over_corp = 0 if corp_limit is None else max(0, planned_pay - corp_limit)
    flags: list[str] = []
    if over_corp > 0:
        flags.append(f"법인세 손금불산입 예상 {over_corp:,}원 (정관 규정 없음 기준 한도 {corp_limit:,}원 초과)")
    if over_income > 0:
        flags.append(f"퇴직소득 한도 초과분 {over_income:,}원은 근로소득으로 과세")
    return {
        "annualTaxablePayKrw": annual_taxable,
        "yearsBefore2012": round(years_pre, 2),
        "pre2012ExemptKrw": pre2012_exempt,
        "yearsBefore2020": round(years_a, 2),
        "yearsSince2020": round(years_b, 2),
        "totalYears": round(total_years, 2),
        "plannedPayKrw": planned_pay,
        "incomeTaxLimitKrw": income_limit,
        "corpTaxLimitKrw": corp_limit,
        "articlesRule": articles_rule,
        "overIncomeLimitKrw": over_income,
        "overCorpLimitKrw": over_corp,
        "retirementTax": calc_retirement_income_tax(min(planned_pay, income_limit), _tax_service_years(hire, ref)),
        "flags": flags,
    }


def get_retirement_simulation(
    db: Session,
    current_user: User,
    ref_date: str = "",
    exec_multiplier: float = 1.0,
    articles_rule: bool = False,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    ref = _parse_date(ref_date, _today()) or _today()
    is_mgr = is_admin or can_hr_admin
    mult = max(0.0, min(10.0, float(exec_multiplier or 1.0)))
    emps = db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").order_by(MasterEmployee.emp_id.asc()).all()
    if not is_mgr:
        me = _resolve_my_employee(db, current_user)
        emps = [e for e in emps if me and e.emp_id == me.emp_id]
    depts = {d.id: d.name for d in db.query(ErpDepartment).all()}
    used = _used_annual_leave(db, ref.year)
    bonuses = annual_bonus_by_employee(db)
    # 기준일 직전 3개월 근태의 연장수당 합계 (평균임금 산정용)
    from app.models import ErpAttendanceLog

    ot_months = [_add_months(ref, -k).isoformat()[:7] for k in (1, 2, 3)]
    ot_3m: dict[str, int] = {}
    for lg in db.query(ErpAttendanceLog).filter(ErpAttendanceLog.work_ym.in_(ot_months)).all():
        ot_3m[lg.emp_id] = ot_3m.get(lg.emp_id, 0) + int(lg.overtime_pay_krw or 0)

    rows: list[dict[str, Any]] = []
    total_liab = 0
    total_monthly_accrual = 0
    exec_alerts = 0
    for e in emps:
        remain = max(0.0, calc_legal_annual_leave(e.hire_date, ref.year, as_of=ref) - used.get(e.emp_id, 0.0))
        sev = calc_severance(e, ref, remain, bonuses.get(e.emp_id, 0), ot_3m.get(e.emp_id, 0))
        row: dict[str, Any] = {
            "empId": e.emp_id,
            "empName": e.name,
            "deptName": depts.get(e.dept_id, "미배정"),
            "employmentType": e.employment_type,
            "isExecutive": is_executive(e),
            **sev,
        }
        if row["isExecutive"]:
            planned = round(sev["severanceKrw"] * mult)
            row["executive"] = calc_executive_limits(e, ref, planned, articles_rule, bonuses.get(e.emp_id, 0))
            if row["executive"]["flags"]:
                exec_alerts += 1
        total_liab += sev["severanceKrw"]
        if sev["eligible"]:
            total_monthly_accrual += round(sev["appliedDailyWageKrw"] * 30 / 12)
        rows.append(row)

    booked = booked_severance_provision(db) if is_mgr else 0
    top_up = max(0, total_liab - booked)
    ym = ref.strftime("%Y-%m")
    posted = db.query(TxLedger).filter(TxLedger.tx_id == f"TXSEV-{ym.replace('-', '')}").first() if is_mgr else None
    return {
        "refDate": ref.isoformat(),
        "scopeMode": "ADMIN_ALL" if is_mgr else "SELF_ONLY",
        "execMultiplier": mult,
        "articlesRule": articles_rule,
        "kpis": {
            "employeeCount": len(rows),
            "eligibleCount": sum(1 for r in rows if r["eligible"]),
            "totalSeveranceLiabilityKrw": total_liab,
            "monthlyAccrualKrw": total_monthly_accrual,
            "executiveAlertCount": exec_alerts,
            "totalRetirementTaxKrw": sum(r["retirementIncomeTaxKrw"] + r["localIncomeTaxKrw"] for r in rows),
        },
        "journalSuggestion": {
            "memo": f"{ym} 퇴직급여충당부채 설정 (보충법: 추계액 {total_liab:,}원 - 기설정 잔액 {booked:,}원)",
            "method": "보충법",
            "estimatedLiabilityKrw": total_liab,
            "bookedBalanceKrw": booked,
            "debit": {"account": "퇴직급여", "amountKrw": top_up},
            "credit": {"account": "퇴직급여충당부채", "amountKrw": top_up},
            "taxNote": "충당금 설정액은 손금산입 한도 0%로 전액 손금불산입(유보)되고, 실제 퇴직금을 지급할 때 손금으로 추인됩니다.",
            "postedTxId": posted.tx_id if posted else "",
        }
        if is_mgr
        else None,
        "employees": rows,
    }


def booked_severance_provision(db: Session) -> int:
    """원장에 반영한 퇴직급여충당부채 설정 전표 합계 (이 화면에서 전기한 금액 기준)."""
    rows = db.query(TxLedger).filter(TxLedger.source_doc_type == SEVERANCE_ACCRUAL_SOURCE).all()
    return sum(int(r.supply_amt or 0) for r in rows)


def post_severance_accrual(db: Session, actor: User, ref_date: str = "") -> dict[str, Any]:
    """보충법으로 퇴직급여충당부채 설정 전표를 월말 일자로 원장에 반영한다. 같은 달은 한 번만 반영한다."""
    ref = _parse_date(ref_date, _today()) or _today()
    ym = ref.strftime("%Y-%m")
    end_date = _month_end(ref).isoformat()
    assert_period_unlocked(db, end_date)
    tx_id = f"TXSEV-{ym.replace('-', '')}"
    if db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first():
        raise ValueError(f"{ym} 퇴직급여충당부채 설정 전표({tx_id})가 이미 원장에 있습니다.")
    # 화면에서 본 기준일의 추계액과 같은 금액을 반영한다 (전표 일자만 월말)
    sim = get_retirement_simulation(db, actor, ref_date=ref.isoformat(), is_admin=True)
    js = sim["journalSuggestion"]
    amount = int(js["debit"]["amountKrw"])
    if amount <= 0:
        raise ValueError("추계액이 기설정 잔액보다 크지 않아 추가로 설정할 금액이 없습니다.")
    created = add_ledger_entry(
        db,
        {
            "id": tx_id,
            "date": end_date,
            "type": "비용",
            "evidence": "대체전표",
            "vendor": "퇴직급여충당부채 설정",
            "desc": f"[{ym}] 퇴직급여충당부채 설정 보충법 (추계액 {js['estimatedLiabilityKrw']:,} - 기설정 {js['bookedBalanceKrw']:,} · 손금불산입 유보 · 작성:{actor.name})",
            "supply": amount,
            "vat": 0,
            "acct": SEVERANCE_ACCRUAL_ACCOUNT,
            "deduct": "N",
            "confirmed": "Y",
            "aiConfidence": 1.0,
        },
    )
    row = db.query(TxLedger).filter(TxLedger.tx_id == created["id"]).first()
    if row is not None:
        row.source_doc_type = SEVERANCE_ACCRUAL_SOURCE
        row.source_doc_id = f"SEVACC-{ym}"
        db.commit()
    return {
        "ok": True,
        "txId": created["id"],
        "periodYm": ym,
        "amountKrw": amount,
        "estimatedLiabilityKrw": js["estimatedLiabilityKrw"],
        "bookedBalanceKrw": js["bookedBalanceKrw"] + amount,
    }


# ==================== 4대보험 취득·상실 체크리스트 ====================


def _insurance_templates(app_type: str, eff: date) -> list[tuple[str, str, date]]:
    if app_type == "HIRE":
        return [("ACQUIRE_ALL", "4대보험 자격취득 신고 (국민연금·건강·고용·산재)", _next_month_15(eff))]
    if app_type == "RESIGN":
        return [
            ("LOSS_HEALTH", "건강보험 자격상실 신고 (14일 이내)", eff + timedelta(days=14)),
            ("LOSS_OTHERS", "국민연금·고용·산재 자격상실 신고", _next_month_15(eff)),
            ("SEVERANCE_PAY", "퇴직금 지급 (퇴직일부터 14일 이내)", eff + timedelta(days=14)),
            ("WITHHOLD_RETIRE", "퇴직소득세 원천징수 신고·납부 (지급한 달의 다음 달 10일)", _next_month_10(eff + timedelta(days=14))),
        ]
    return []


def _serialize_task(t: ErpHrInsuranceTask, today: date) -> dict[str, Any]:
    due = _parse_date(t.due_date, today) or today
    d_left = (due - today).days
    return {
        "id": t.id,
        "appointmentId": t.appointment_id,
        "empId": t.emp_id,
        "empName": t.emp_name,
        "eventType": t.event_type,
        "taskCode": t.task_code,
        "title": t.title,
        "eventDate": t.event_date,
        "dueDate": t.due_date,
        "daysLeft": d_left,
        "status": "DONE" if t.done else ("OVERDUE" if d_left < 0 else ("DUE_SOON" if d_left <= 7 else "OPEN")),
        "done": bool(t.done),
        "doneBy": t.done_by,
        "doneAt": t.done_at.isoformat() if t.done_at else "",
    }


def sync_insurance_tasks(db: Session) -> int:
    """입사·퇴직 발령마다 신고 체크리스트를 만든다. 이미 있는 항목은 건드리지 않는다."""
    existing = {(t.appointment_id, t.task_code) for t in db.query(ErpHrInsuranceTask).all()}
    created = 0
    for a in db.query(ErpHrAppointment).filter(ErpHrAppointment.app_type.in_(["HIRE", "RESIGN"])).all():
        eff = _parse_date(a.effective_date)
        if eff is None:
            continue
        for code, title, due in _insurance_templates(a.app_type, eff):
            if (a.id, code) in existing:
                continue
            db.add(
                ErpHrInsuranceTask(
                    id=str(uuid4()),
                    appointment_id=a.id,
                    emp_id=a.emp_id,
                    emp_name=a.emp_name,
                    event_type=a.app_type,
                    task_code=code,
                    title=title,
                    event_date=eff.isoformat(),
                    due_date=due.isoformat(),
                )
            )
            created += 1
    if created:
        db.commit()
    return created


def complete_insurance_task(db: Session, task_id: str, actor: User, done: bool = True) -> dict[str, Any]:
    t = db.query(ErpHrInsuranceTask).filter(ErpHrInsuranceTask.id == task_id).first()
    if not t:
        raise ValueError("신고 체크리스트 항목을 찾을 수 없습니다.")
    t.done = bool(done)
    t.done_by = actor.email if done else ""
    t.done_at = datetime.now(timezone.utc) if done else None
    db.commit()
    return {"task": _serialize_task(t, _today())}


def youth_reduction_status(e: MasterEmployee, today: date) -> dict[str, Any] | None:
    if str(e.is_youth or "N").upper() != "Y":
        return None
    hire = _parse_date(e.hire_date)
    if hire is None:
        return None
    try:
        five = date(hire.year + 5, hire.month, hire.day)
    except ValueError:
        five = date(hire.year + 5, hire.month, 28)
    expiry = _month_end(five)
    d_left = (expiry - today).days
    return {
        "empId": e.emp_id,
        "empName": e.name,
        "hireDate": hire.isoformat(),
        "reductionRate": 90,
        "expiryDate": expiry.isoformat(),
        "daysLeft": d_left,
        "status": "EXPIRED" if d_left < 0 else ("D60" if d_left <= 60 else "ACTIVE"),
    }


def get_hr_compliance_overview(db: Session, ref_date: str = "") -> dict[str, Any]:
    today = _parse_date(ref_date, _today()) or _today()
    sync_insurance_tasks(db)
    tasks = [
        _serialize_task(t, today)
        for t in db.query(ErpHrInsuranceTask).order_by(ErpHrInsuranceTask.due_date.asc()).all()
    ]
    youth = [
        y
        for y in (
            youth_reduction_status(e, today)
            for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").order_by(MasterEmployee.emp_id.asc()).all()
        )
        if y
    ]
    return {
        "refDate": today.isoformat(),
        "kpis": {
            "openTaskCount": sum(1 for t in tasks if not t["done"]),
            "overdueTaskCount": sum(1 for t in tasks if t["status"] == "OVERDUE"),
            "dueSoonTaskCount": sum(1 for t in tasks if t["status"] == "DUE_SOON"),
            "youthCount": len(youth),
            "youthExpiringCount": sum(1 for y in youth if y["status"] == "D60"),
        },
        "insuranceTasks": tasks,
        "youthReductions": youth,
    }


def build_hr_compliance_notifications(db: Session, user: User) -> list[dict[str, Any]]:
    """HR 관리자용 알림: 신고 기한 7일 이내·경과 항목, 청년 감면 만료 D-60, 임원 퇴직 한도 초과."""
    ov = get_hr_compliance_overview(db)
    action = {"tab": "hr", "subTab": "RETIRE", "entityId": "COMPLIANCE"}
    items: list[dict[str, Any]] = []
    for t in ov["insuranceTasks"]:
        if t["status"] not in {"OVERDUE", "DUE_SOON"}:
            continue
        over = t["status"] == "OVERDUE"
        items.append(
            {
                "id": f"notif-hrins-{t['id']}",
                "category": "HR",
                "categoryLabel": "4대보험·퇴직 신고",
                "severity": "error" if over else "warning",
                "docCode": t["empId"],
                "title": f"{t['empName']} {t['title']} " + ("기한 경과" if over else f"D-{t['daysLeft']}"),
                "detail": f"사유일 {t['eventDate']} · 기한 {t['dueDate']}",
                "badge": "기한경과" if over else "기한임박",
                "action": action,
            }
        )
    for y in ov["youthReductions"]:
        if y["status"] != "D60":
            continue
        items.append(
            {
                "id": f"notif-youth-{y['empId']}",
                "category": "HR",
                "categoryLabel": "청년 감면 만료",
                "severity": "warning",
                "docCode": y["empId"],
                "title": f"{y['empName']} 중소기업 취업자 소득세 감면 만료 D-{y['daysLeft']}",
                "detail": f"만료 {y['expiryDate']} 이후 급여부터 원천세 감면을 빼야 합니다.",
                "badge": f"D-{y['daysLeft']}",
                "action": action,
            }
        )
    sim = get_retirement_simulation(db, user, is_admin=True)
    for r in sim["employees"]:
        ex = r.get("executive") or {}
        if not ex.get("flags"):
            continue
        items.append(
            {
                "id": f"notif-execret-{r['empId']}",
                "category": "HR",
                "categoryLabel": "임원 퇴직 한도",
                "severity": "warning",
                "docCode": r["empId"],
                "title": f"{r['empName']} 임원 퇴직급여 예상액이 세법 한도를 넘습니다",
                "detail": " / ".join(ex["flags"]),
                "badge": "세무조정",
                "action": action,
            }
        )
    return items


# ==================== 조직도 기반 워크플로우 동적 결재자 ====================


ASSIGNEE_RULES = {"FIXED_USER", "REQUESTER_TEAM_LEAD", "DEPT_HEAD", "HR_ADMIN", "ROLE_NAME"}


def _user_for_emp(users: list[User], emp: MasterEmployee | None) -> User | None:
    if emp is None:
        return None
    em = (emp.email or "").strip().lower()
    if em:
        hit = next((u for u in users if (u.email or "").strip().lower() == em), None)
        if hit:
            return hit
        # 실제 이메일이 있는데 계정이 없으면 같은 이름의 다른 사람(외부 세무사 등)에게 결재가 가지 않도록 찾지 않는다
        if not em.endswith(".local"):
            return None
    same = [u for u in users if (u.name or "").strip() == emp.name.strip()]
    return same[0] if len(same) == 1 else None


def resolve_dynamic_assignee(
    db: Session,
    author: User | None,
    rule: str,
    users: list[User],
    role_name: str = "",
) -> User | None:
    """기안자 기준으로 결재자를 찾는다. 못 찾으면 None을 돌려 기존 배정 규칙에 맡긴다."""
    rule = str(rule or "").strip().upper()
    if rule in {"", "FIXED_USER"} or rule not in ASSIGNEE_RULES:
        return None
    if rule == "ROLE_NAME":
        target = str(role_name or "").strip()
        return next((u for u in users if target and str(u.role or "").strip() == target), None)
    if rule == "HR_ADMIN":
        from app.services.auth_service import resolve_access_level, user_has_permission

        hr_users = [u for u in users if user_has_permission(db, u, "hr_admin") and resolve_access_level(db, u) != "ADMIN"]
        pick = next((u for u in hr_users if str(u.role or "") == "인사담당"), None) or (hr_users[0] if hr_users else None)
        return pick or next((u for u in users if str(u.role or "") == "인사담당"), None)

    if author is None:
        return None
    me = _resolve_my_employee(db, author)
    if me is None:
        return None
    emps = {e.emp_id: e for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all()}
    depts = {d.id: d for d in db.query(ErpDepartment).filter(ErpDepartment.is_active.is_(True)).all()}

    def _dept_manager_chain(dept_id: str) -> list[str]:
        chain: list[str] = []
        seen: set[str] = set()
        cur = depts.get(dept_id)
        while cur is not None and cur.id not in seen:
            seen.add(cur.id)
            if cur.manager_emp_id:
                chain.append(cur.manager_emp_id)
            cur = depts.get(cur.parent_id or "")
        return chain

    def _first_user(candidates: list[str]) -> User | None:
        for emp_id in candidates:
            if not emp_id or emp_id == me.emp_id:
                continue
            u = _user_for_emp(users, emps.get(emp_id))
            if u is not None and u.id != author.id:
                return u
        return None

    chain = _dept_manager_chain(me.dept_id)
    if rule == "REQUESTER_TEAM_LEAD":
        return _first_user([me.manager_emp_id, *chain])
    # DEPT_HEAD: 소속 부서의 상위 부서(본부)장 우선, 없으면 소속 부서장
    own_head = chain[0] if chain else ""
    if own_head == me.emp_id:
        chain = chain[1:]
        own_head = chain[0] if chain else ""
    upper = chain[1:] if len(chain) > 1 else []
    return _first_user([*upper, own_head])
