"""Sprint 5-3 Service: Budgeting & BVA, Project Job Costing P&L, HR Attendance/Annual Leave, Expense Claims."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import (
    ErpAttendanceLog,
    ErpBudget,
    ErpExpenseClaim,
    ErpExpenseReceipt,
    ErpLeaveRequest,
    ErpProject,
    ErpSalesOrder,
    ErpWorkOrder,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.erp_crud_service import next_doc_no
from app.services.inventory_service import assert_period_unlocked
from app.services.ledger_service import add_ledger_entry


# ==================== 1. Budget vs Actual (BVA) ====================


def list_budgets_bva(db: Session, year: int = 2026) -> dict[str, Any]:
    yr_s = f"{int(year):04d}"
    budgets = (
        db.query(ErpBudget)
        .filter(ErpBudget.budget_year == int(year))
        .order_by(ErpBudget.dept.asc(), ErpBudget.account_code.asc())
        .all()
    )
    ledger_rows = (
        db.query(TxLedger)
        .filter(TxLedger.tx_date.like(f"{yr_s}-%"), TxLedger.tx_type != "매출", TxLedger.confirmed != "N")
        .all()
    )
    actual_by_acct: dict[str, int] = {}
    for row in ledger_rows:
        acct = str(row.account_code or "관리비").strip()
        # 대시보드와 같은 기준: 매입세액 불공제 전표는 부가세까지 비용으로 본다
        cost = int(row.supply_amt or 0) + (int(row.vat_amt or 0) if str(row.vat_deductible or "Y").upper() == "N" else 0)
        actual_by_acct[acct] = actual_by_acct.get(acct, 0) + cost

    # 원장에는 부서가 없으므로 같은 계정 예산이 여러 부서에 있으면 실적을 예산 비율로 나눈다 (부서마다 전액을 잡아 합계가 부풀던 문제)
    from app.services.payroll_service import allocate_by_weights

    actual_by_budget: dict[str, int] = {}
    budgets_by_acct: dict[str, list] = {}
    for b in budgets:
        budgets_by_acct.setdefault(b.account_code, []).append(b)
    for acct, blist in budgets_by_acct.items():
        total_act = int(actual_by_acct.get(acct, 0))
        if len(blist) == 1:
            actual_by_budget[blist[0].id] = total_act
            continue
        weights = [max(0, int(b.annual_budget_krw or 0)) for b in blist]
        if sum(weights) <= 0:
            weights = [1] * len(blist)
        for b, amt in zip(blist, allocate_by_weights(max(0, total_act), weights)):
            actual_by_budget[b.id] = amt if total_act >= 0 else 0

    items: list[dict[str, Any]] = []
    tot_budget = 0
    tot_actual = 0
    over_cnt = 0
    warn_cnt = 0
    for b in budgets:
        b_amt = int(b.annual_budget_krw or 0)
        act_amt = int(actual_by_budget.get(b.id, 0))
        rem_amt = b_amt - act_amt
        pct = round((act_amt / b_amt) * 100.0, 1) if b_amt > 0 else (100.0 if act_amt > 0 else 0.0)
        if b_amt > 0 and pct >= 100.0:
            st = "OVER"
            over_cnt += 1
        elif b_amt > 0 and pct >= float(b.warn_threshold_pct or 85.0):
            st = "WARN"
            warn_cnt += 1
        else:
            st = "OK"
        tot_budget += b_amt
        tot_actual += act_amt
        items.append(
            {
                "id": b.id,
                "budgetYear": int(b.budget_year),
                "dept": b.dept,
                "accountCode": b.account_code,
                "annualBudgetKrw": b_amt,
                "actualKrw": act_amt,
                "remainingKrw": rem_amt,
                "utilizationPct": pct,
                "warnThresholdPct": float(b.warn_threshold_pct or 85.0),
                "blockOverBudget": bool(b.block_over_budget),
                "status": st,
                "note": b.note,
            }
        )

    overall_pct = round((tot_actual / tot_budget) * 100.0, 1) if tot_budget > 0 else 0.0
    return {
        "year": int(year),
        "kpis": {
            "totalBudgetKrw": tot_budget,
            "totalActualKrw": tot_actual,
            "remainingKrw": tot_budget - tot_actual,
            "overallPct": overall_pct,
            "overCount": over_cnt,
            "warnCount": warn_cnt,
        },
        "budgets": items,
    }


def upsert_budget(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    yr = int(payload.get("budgetYear") or 2026)
    dept = str(payload.get("dept") or "전사공통").strip() or "전사공통"
    acct = str(payload.get("accountCode") or "").strip()
    if not acct:
        raise ValueError("예산 계정과목을 선택하세요.")
    amt = int(round(float(payload.get("annualBudgetKrw") or 0)))
    if amt < 0:
        raise ValueError("연간 예산은 0원 이상이어야 합니다.")
    warn_pct = max(1.0, min(100.0, float(payload.get("warnThresholdPct") or 85.0)))
    block_over = bool(payload.get("blockOverBudget", False))
    note = str(payload.get("note") or "").strip()

    row = (
        db.query(ErpBudget)
        .filter(ErpBudget.budget_year == yr, ErpBudget.dept == dept, ErpBudget.account_code == acct)
        .first()
    )
    if row:
        row.annual_budget_krw = amt
        row.warn_threshold_pct = warn_pct
        row.block_over_budget = block_over
        row.note = note
        row.updated_at = datetime.now(timezone.utc)
    else:
        row = ErpBudget(
            id=str(uuid4()),
            budget_year=yr,
            dept=dept,
            account_code=acct,
            annual_budget_krw=amt,
            warn_threshold_pct=warn_pct,
            block_over_budget=block_over,
            note=note,
            created_by=actor.email,
        )
        db.add(row)
    db.commit()
    return {"budget": next((x for x in list_budgets_bva(db, yr)["budgets"] if x["id"] == row.id), None)}


def delete_budget(db: Session, budget_id: str) -> dict[str, Any]:
    row = db.query(ErpBudget).filter(ErpBudget.id == budget_id).first()
    if not row:
        raise ValueError("예산 항목을 찾을 수 없습니다.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": budget_id}


def check_budget_status(db: Session, year: int, account_code: str, add_amt_krw: int = 0) -> dict[str, Any] | None:
    b = (
        db.query(ErpBudget)
        .filter(ErpBudget.budget_year == int(year), ErpBudget.account_code == account_code)
        .first()
    )
    if not b or int(b.annual_budget_krw or 0) <= 0:
        return None
    bva = list_budgets_bva(db, int(year))["budgets"]
    matched = next((x for x in bva if x["id"] == b.id), None)
    cur_actual = int(matched["actualKrw"]) if matched else 0
    proj_actual = cur_actual + int(add_amt_krw or 0)
    b_amt = int(b.annual_budget_krw)
    pct = round((proj_actual / b_amt) * 100.0, 1)
    return {
        "accountCode": account_code,
        "dept": b.dept,
        "annualBudgetKrw": b_amt,
        "projectedActualKrw": proj_actual,
        "utilizationPct": pct,
        "isOver": proj_actual > b_amt,
        "isWarn": pct >= float(b.warn_threshold_pct or 85.0),
        "blockOverBudget": bool(b.block_over_budget),
    }


# ==================== 2. Project / Job Costing P&L ====================


def list_projects_pnl(db: Session) -> dict[str, Any]:
    projects = db.query(ErpProject).order_by(ErpProject.project_code.asc()).all()
    sos_by_no = {s.so_no: s for s in db.query(ErpSalesOrder).all()}
    wos = db.query(ErpWorkOrder).filter(ErpWorkOrder.state != "CANCELLED").all()
    txns = db.query(TxLedger).filter(TxLedger.project_code != "", TxLedger.confirmed != "N").all()
    claims = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.project_code != "", ErpExpenseClaim.state == "APPROVED").all()

    rows_out: list[dict[str, Any]] = []
    tot_rev = 0
    tot_cost = 0
    for p in projects:
        linked_so = sos_by_no.get(p.linked_so_no) if p.linked_so_no else None
        # 매출은 부가세를 뺀 공급가액(원화)으로 잡는다. total_krw에는 부가세가 들어 있다
        so_rev = round(float(linked_so.total_supply or 0) * float(linked_so.exchange_rate or 1.0)) if linked_so else 0
        wo_cost = 0
        if p.linked_so_no:
            for w in wos:
                if w.so_no == p.linked_so_no:
                    act_sum = round(float(w.actual_material_cost or 0) + float(w.actual_labor_cost or 0))
                    std_sum = round(float(w.std_material_cost or 0) + float(w.std_labor_cost or 0))
                    wo_cost += act_sum if act_sum > 0 else std_sum

        ledger_rev = 0
        ledger_exp = 0
        seen_tx_ids: set[str] = set()
        for t in txns:
            if t.project_code == p.project_code:
                seen_tx_ids.add(t.tx_id)
                if t.tx_type == "매출":
                    # 연결 수주의 매출 계산서 전표는 수주 금액에 이미 들어 있으므로 다시 더하지 않는다
                    if linked_so is not None and str(getattr(t, "source_doc_type", "") or "") == "SO" and str(getattr(t, "source_doc_id", "") or "") in {linked_so.id, linked_so.so_no}:
                        continue
                    ledger_rev += int(t.supply_amt or 0)
                else:
                    ledger_exp += int(t.supply_amt or 0) + (int(t.vat_amt or 0) if str(t.vat_deductible or "Y").upper() == "N" else 0)

        claim_exp = 0
        for c in claims:
            if c.project_code == p.project_code and (not c.linked_tx_id or c.linked_tx_id not in seen_tx_ids):
                claim_exp += int(c.supply_amt or 0)

        rev = max(so_rev + ledger_rev, int(p.contract_amt_krw or 0) if (so_rev == 0 and ledger_rev == 0 and p.project_type == "RND_GRANT") else (so_rev + ledger_rev))
        direct_exp = ledger_exp + claim_exp
        cost = wo_cost + direct_exp
        gp = rev - cost
        margin = round((gp / rev) * 100.0, 1) if rev > 0 else 0.0
        b_cost = int(p.budget_cost_krw or 0)
        budget_used_pct = round((cost / b_cost) * 100.0, 1) if b_cost > 0 else 0.0
        status = "LOSS" if gp < 0 else ("LOW_MARGIN" if margin < 15.0 else "PROFIT")
        tot_rev += rev
        tot_cost += cost
        rows_out.append(
            {
                "id": p.id,
                "projectCode": p.project_code,
                "name": p.name,
                "projectType": p.project_type,
                "partnerCode": p.partner_code,
                "linkedSoNo": p.linked_so_no,
                "contractAmtKrw": int(p.contract_amt_krw or 0),
                "budgetCostKrw": b_cost,
                "revenueKrw": rev,
                "woCostKrw": wo_cost,
                "directExpKrw": direct_exp,
                "totalCostKrw": cost,
                "grossProfitKrw": gp,
                "marginPct": margin,
                "budgetUsedPct": budget_used_pct,
                "progressPct": float(p.progress_pct or 0),
                "state": p.state,
                "managerName": p.manager_name,
                "status": status,
                "note": p.note,
            }
        )

    tot_gp = tot_rev - tot_cost
    return {
        "kpis": {
            "projectCount": len(rows_out),
            "totalRevenueKrw": tot_rev,
            "totalCostKrw": tot_cost,
            "totalProfitKrw": tot_gp,
            "avgMarginPct": round((tot_gp / tot_rev) * 100.0, 1) if tot_rev > 0 else 0.0,
        },
        "projects": rows_out,
    }


def upsert_project(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    code = str(payload.get("projectCode") or "").strip().upper()
    if not code:
        code = next_doc_no(db, ErpProject, ErpProject.project_code, "PRJ")
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("프로젝트명을 입력하세요.")
    row = db.query(ErpProject).filter(ErpProject.project_code == code).first()
    if not row:
        row = ErpProject(id=str(uuid4()), project_code=code, name=name)
        db.add(row)
    row.name = name
    row.project_type = str(payload.get("projectType") or row.project_type or "CUSTOMER_ORDER").strip().upper()
    row.partner_code = str(payload.get("partnerCode") or "").strip().upper()
    row.linked_so_no = str(payload.get("linkedSoNo") or "").strip().upper()
    row.contract_amt_krw = int(round(float(payload.get("contractAmtKrw") or 0)))
    row.budget_cost_krw = int(round(float(payload.get("budgetCostKrw") or 0)))
    row.start_date = str(payload.get("startDate") or row.start_date or "")[:10]
    row.end_date = str(payload.get("endDate") or row.end_date or "")[:10]
    row.progress_pct = max(0.0, min(100.0, float(payload.get("progressPct") or 0.0)))
    row.state = str(payload.get("state") or row.state or "ACTIVE").strip().upper()
    row.manager_name = str(payload.get("managerName") or "").strip()
    row.note = str(payload.get("note") or "").strip()
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"project": next((x for x in list_projects_pnl(db)["projects"] if x["projectCode"] == code), None)}


def delete_project(db: Session, project_id: str) -> dict[str, Any]:
    row = db.query(ErpProject).filter(ErpProject.id == project_id).first()
    if not row:
        raise ValueError("프로젝트를 찾을 수 없습니다.")
    # 전표·지출결의·출장정산이 이 프로젝트를 가리키면 지울 때 프로젝트 손익에서 원가가 사라진다
    from app.models import ErpExpenseClaim, ErpTripSettlement

    n_refs = (
        db.query(TxLedger).filter(TxLedger.project_code == row.project_code).count()
        + db.query(ErpExpenseClaim).filter(ErpExpenseClaim.project_code == row.project_code).count()
        + db.query(ErpTripSettlement).filter(ErpTripSettlement.project_code == row.project_code).count()
    )
    if n_refs:
        raise ValueError(f"전표·지출결의 {n_refs}건이 이 프로젝트에 연결되어 있어 삭제할 수 없습니다. 종료 상태로 바꾸세요.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": project_id}


# ==================== 3. HR Lite: Attendance, Annual Leave & Expense Claims ====================


def calc_legal_annual_leave(hire_date_str: str, ref_year: int = 2026, as_of: date | None = None) -> float:
    """Korean Labor Standards Act Art. 60: <1yr up to 11 days; >=1yr 15 + floor((yrs-1)/2) max 25.
    as_of를 주면 연말이 아니라 그 날짜까지 실제로 생긴 연차만 센다 (퇴직금 추정 기준일용)."""
    try:
        hd = date.fromisoformat(str(hire_date_str or "2026-01-01")[:10])
    except ValueError:
        return 15.0
    ref_end = as_of or date(int(ref_year), 12, 31)
    if hd > ref_end:
        return 0.0
    completed_months = (ref_end.year - hd.year) * 12 + (ref_end.month - hd.month)
    if as_of is not None and as_of.day < hd.day:
        completed_months -= 1
    if completed_months < 12:
        return float(max(0, min(11, completed_months)))
    years = max(1, completed_months // 12)
    return float(min(25, 15 + max(0, (years - 1) // 2)))


def overtime_premium_applies(db: Session) -> bool:
    """가산수당 지급 여부. 설정이 AUTO면 대표·임원을 뺀 재직 근로자가 5명 이상일 때만 가산한다."""
    from app.models import CompanyConfig

    row = db.query(CompanyConfig).filter(CompanyConfig.key == "ot_premium_policy").first()
    policy = str(row.value if row else "AUTO").strip().upper() or "AUTO"
    if policy == "ALWAYS":
        return True
    if policy == "EXEMPT":
        return False
    workers = 0
    for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all():
        raw = str(e.raw_type or "").upper()
        etype = str(e.employment_type or "")
        if raw in {"CORP_CEO", "EXECUTIVE"} or "임원" in etype or "대표" in etype:
            continue
        workers += 1
    return workers >= 5


def calc_overtime_pay_krw(
    base_salary: int,
    overtime_hours: float,
    night_hours: float,
    holiday_hours: float,
    holiday_over8_hours: float = 0.0,
    premium: bool = True,
) -> int:
    """근로기준법 제56조: 연장 1.5배, 야간 가산 0.5배, 휴일 8시간 이내 1.5배·8시간 초과분 2.0배.
    상시 4명 이하 사업장은 제56조가 적용되지 않으므로(시행령 별표1) premium=False면 일한 시간만큼 1배로 준다."""
    hourly = max(0.0, float(base_salary or 0) / 209.0)
    if not premium:
        return round(hourly * (float(overtime_hours) + float(holiday_hours)))
    pay = hourly * (
        float(overtime_hours) * 1.5
        + float(night_hours) * 0.5
        + float(holiday_hours) * 1.5
        + float(holiday_over8_hours or 0.0) * 0.5
    )
    return round(pay)


def get_hr_attendance_overview(db: Session, work_ym: str = "") -> dict[str, Any]:
    ym = str(work_ym or date.today().isoformat()[:7])[:7]
    ref_year = int(ym[:4]) if ym[:4].isdigit() else 2026
    emps = db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").order_by(MasterEmployee.emp_id.asc()).all()
    logs = db.query(ErpAttendanceLog).filter(ErpAttendanceLog.work_ym == ym).all()
    log_by_emp = {l.emp_id: l for l in logs}
    leaves = (
        db.query(ErpLeaveRequest)
        .filter(ErpLeaveRequest.start_date.like(f"{ref_year:04d}-%"))
        .order_by(ErpLeaveRequest.created_at.desc())
        .all()
    )

    used_annual_by_emp: dict[str, float] = {}
    for lv in leaves:
        if lv.state == "APPROVED" and lv.leave_type in {"ANNUAL", "HALF_AM", "HALF_PM"}:
            used_annual_by_emp[lv.emp_id] = used_annual_by_emp.get(lv.emp_id, 0.0) + float(lv.days or 0.0)

    emp_rows: list[dict[str, Any]] = []
    tot_ot_pay = 0
    for e in emps:
        lg = log_by_emp.get(e.emp_id)
        quota = calc_legal_annual_leave(e.hire_date, ref_year)
        used = round(used_annual_by_emp.get(e.emp_id, 0.0), 1)
        remain = max(0.0, round(quota - used, 1))
        ot_pay = int(lg.overtime_pay_krw) if lg else 0
        tot_ot_pay += ot_pay
        emp_rows.append(
            {
                "empId": e.emp_id,
                "empName": e.name,
                "employmentType": e.employment_type,
                "baseSalary": int(e.base_salary or 0),
                "workYm": ym,
                "workDays": float(lg.work_days) if lg else 22.0,
                "overtimeHours": float(lg.overtime_hours) if lg else 0.0,
                "nightHours": float(lg.night_hours) if lg else 0.0,
                "holidayHours": float(lg.holiday_hours) if lg else 0.0,
                "lateCount": int(lg.late_count) if lg else 0,
                "overtimePayKrw": ot_pay,
                "annualQuotaDays": quota,
                "usedLeaveDays": used,
                "remainingLeaveDays": remain,
                "note": lg.note if lg else "",
            }
        )

    return {
        "workYm": ym,
        "kpis": {
            "employeeCount": len(emp_rows),
            "totalOvertimePayKrw": tot_ot_pay,
            "pendingLeaveCount": sum(1 for lv in leaves if lv.state == "PENDING"),
        },
        "employees": emp_rows,
        "leaves": [
            {
                "id": lv.id,
                "requestNo": lv.request_no,
                "empId": lv.emp_id,
                "empName": lv.emp_name,
                "leaveType": lv.leave_type,
                "startDate": lv.start_date,
                "endDate": lv.end_date,
                "days": float(lv.days or 0),
                "reason": lv.reason,
                "state": lv.state,
                "approvedBy": lv.approved_by,
            }
            for lv in leaves
        ],
    }


def upsert_attendance_log(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise ValueError(f"직원({emp_id})을 찾을 수 없습니다.")
    ym = str(payload.get("workYm") or date.today().isoformat()[:7])[:7]
    work_days = max(0.0, min(31.0, float(payload.get("workDays") or 22.0)))
    ot_h = max(0.0, float(payload.get("overtimeHours") or 0.0))
    night_h = max(0.0, float(payload.get("nightHours") or 0.0))
    hol_h = max(0.0, float(payload.get("holidayHours") or 0.0))
    # 휴일 하루 8시간을 넘긴 시간(2.0배 대상)은 따로 받아 가산한다
    hol_over8_h = min(hol_h, max(0.0, float(payload.get("holidayOver8Hours") or 0.0)))
    late = max(0, int(payload.get("lateCount") or 0))
    ot_pay = calc_overtime_pay_krw(int(emp.base_salary or 0), ot_h, night_h, hol_h, hol_over8_h, overtime_premium_applies(db))

    row = (
        db.query(ErpAttendanceLog)
        .filter(ErpAttendanceLog.emp_id == emp_id, ErpAttendanceLog.work_ym == ym)
        .first()
    )
    if not row:
        row = ErpAttendanceLog(id=str(uuid4()), emp_id=emp_id, emp_name=emp.name, work_ym=ym)
        db.add(row)
    row.emp_name = emp.name
    row.work_days = work_days
    row.overtime_hours = ot_h
    row.night_hours = night_h
    row.holiday_hours = hol_h
    row.late_count = late
    row.overtime_pay_krw = ot_pay
    row.note = str(payload.get("note") or "").strip()
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"overtimePayKrw": ot_pay, "overview": get_hr_attendance_overview(db, ym)}


def create_leave_request(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise ValueError(f"직원({emp_id})을 찾을 수 없습니다.")
    ltype = str(payload.get("leaveType") or "ANNUAL").strip().upper()
    if ltype not in {"ANNUAL", "HALF_AM", "HALF_PM", "SICK", "SPECIAL"}:
        raise ValueError("휴가 유형이 올바르지 않습니다.")
    start_d = str(payload.get("startDate") or date.today().isoformat())[:10]
    end_d = str(payload.get("endDate") or start_d)[:10]
    try:
        sd, ed = date.fromisoformat(start_d), date.fromisoformat(end_d)
    except ValueError as exc:
        raise ValueError("휴가 시작·종료일은 YYYY-MM-DD 형식이어야 합니다.") from exc
    if ed < sd:
        raise ValueError("휴가 종료일이 시작일보다 앞설 수 없습니다.")
    if ltype.startswith("HALF_") and ed != sd:
        raise ValueError("반차는 하루 안에서만 신청할 수 있습니다.")
    # 신청 일수는 기간 안의 근무일(주말·공휴일 제외)을 넘을 수 없다
    from datetime import timedelta as _td

    from app.services.hr_time_52h_service import KR_PUBLIC_HOLIDAYS

    work_days = 0
    cur = sd
    while cur <= ed:
        if cur.weekday() < 5 and cur.isoformat() not in KR_PUBLIC_HOLIDAYS:
            work_days += 1
        cur += _td(days=1)
    if ltype.startswith("HALF_"):
        days = 0.5
    else:
        raw_days = payload.get("days")
        days = float(raw_days) if raw_days not in (None, "") else float(work_days)
        if days <= 0:
            raise ValueError("휴가 기간에 근무일이 없습니다.")
        if days > work_days + 1e-6:
            raise ValueError(f"신청 일수({days:g}일)가 기간 내 근무일({work_days}일)보다 많습니다.")
    if sd.year != ed.year and ltype == "ANNUAL":
        raise ValueError("연차는 연도별로 나누어 신청하세요 (연도가 바뀌는 기간은 연차 집계가 어긋납니다).")
    req_no = next_doc_no(db, ErpLeaveRequest, ErpLeaveRequest.request_no, "LVE")

    row = ErpLeaveRequest(
        id=str(uuid4()),
        request_no=req_no,
        emp_id=emp.emp_id,
        emp_name=emp.name,
        leave_type=ltype,
        start_date=start_d,
        end_date=end_d,
        days=days,
        reason=str(payload.get("reason") or "").strip(),
        state="PENDING",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"leave": {"id": row.id, "requestNo": row.request_no, "state": row.state, "days": float(row.days)}}


def decide_leave_request(db: Session, req_id: str, decision: str, actor: User) -> dict[str, Any]:
    row = db.query(ErpLeaveRequest).filter(ErpLeaveRequest.id == req_id).first()
    if not row:
        raise ValueError("휴가 신청 건을 찾을 수 없습니다.")
    dec = str(decision or "").strip().upper()
    if dec not in {"APPROVE", "REJECT"}:
        raise ValueError("APPROVE 또는 REJECT 를 지정하세요.")
    if row.state != "PENDING":
        raise ValueError(f"이미 처리된 휴가 신청입니다({row.state}).")
    if dec == "APPROVE":
        if row.leave_type in {"ANNUAL", "HALF_AM", "HALF_PM"}:
            ym = (row.start_date or date.today().isoformat())[:7]
            ov = get_hr_attendance_overview(db, ym)
            emp_row = next((e for e in ov["employees"] if e["empId"] == row.emp_id), None)
            if emp_row and float(row.days) > float(emp_row["remainingLeaveDays"]) + 1e-6:
                raise ValueError(
                    f"{row.emp_name}의 잔여 연차({emp_row['remainingLeaveDays']}일)가 부족합니다(요청 {row.days}일)."
                )
        row.state = "APPROVED"
    else:
        row.state = "REJECTED"
    row.approved_by = actor.email
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": row.id, "requestNo": row.request_no, "state": row.state}


def _serialize_expense_claim(r: ErpExpenseClaim) -> dict[str, Any]:
    return {
        "id": r.id,
        "claimNo": r.claim_no,
        "claimDate": r.claim_date,
        "empId": r.emp_id,
        "empName": r.emp_name,
        "dept": r.dept,
        "projectCode": r.project_code,
        "vendor": r.vendor,
        "description": r.description,
        "accountCode": r.account_code,
        "evidenceType": r.evidence_type,
        "supplyAmt": int(r.supply_amt or 0),
        "vatAmt": int(r.vat_amt or 0),
        "deduct": r.deduct,
        "state": r.state,
        "linkedTxId": r.linked_tx_id,
        "rejectReason": r.reject_reason,
        "approvedBy": r.approved_by,
        "ownerEmail": getattr(r, "owner_email", "") or "",
        "expenseCategory": getattr(r, "expense_category", "CORP_CARD") or "CORP_CARD",
        "paymentSource": getattr(r, "payment_source", "법인카드") or "법인카드",
        "approvalNo": getattr(r, "approval_no", "") or "",
        "cardLast4": getattr(r, "card_last4", "") or "",
        "isReimbursable": bool(getattr(r, "is_reimbursable", False)),
        "reimbState": getattr(r, "reimb_state", "NONE") or "NONE",
        "batchId": getattr(r, "batch_id", "") or "",
    }


def list_expense_claims(
    db: Session,
    current_user: User | None = None,
    is_admin: bool = True,
) -> dict[str, Any]:
    q = db.query(ErpExpenseClaim)
    if current_user is not None and not is_admin:
        q = q.filter(ErpExpenseClaim.owner_email == current_user.email)
    rows = q.order_by(ErpExpenseClaim.created_at.desc()).all()
    claim_ids = [r.id for r in rows if r.id]
    rec_by_claim: dict[str, ErpExpenseReceipt] = {}
    if claim_ids:
        for rec in db.query(ErpExpenseReceipt).filter(ErpExpenseReceipt.claim_id.in_(claim_ids)).all():
            if rec.claim_id and rec.claim_id not in rec_by_claim:
                rec_by_claim[rec.claim_id] = rec
    corp_krw = sum(
        int(r.supply_amt or 0) + int(r.vat_amt or 0)
        for r in rows
        if r.state != "REJECTED" and (getattr(r, "expense_category", "CORP_CARD") or "CORP_CARD") == "CORP_CARD"
    )
    personal_unpaid_krw = sum(
        int(r.supply_amt or 0) + int(r.vat_amt or 0)
        for r in rows
        if r.state == "APPROVED" and bool(getattr(r, "is_reimbursable", False)) and (getattr(r, "reimb_state", "NONE") or "NONE") == "UNPAID"
    )
    claims_out = []
    for r in rows:
        item = _serialize_expense_claim(r)
        rec = rec_by_claim.get(r.id)
        mime_val = str(rec.mime_type or "") if rec else ""
        if rec and (mime_val.startswith("image/") or mime_val == "application/pdf"):
            item["receiptId"] = rec.id
            item["receiptPreviewUrl"] = f"/api/expenses/receipts/{rec.id}/file"
            item["receiptMimeType"] = mime_val
        else:
            item["receiptId"] = ""
            item["receiptPreviewUrl"] = ""
            item["receiptMimeType"] = ""
        claims_out.append(item)
    return {
        "kpis": {
            "totalCount": len(rows),
            "submittedCount": sum(1 for r in rows if r.state == "SUBMITTED"),
            "approvedAmountKrw": sum(int(r.supply_amt or 0) + int(r.vat_amt or 0) for r in rows if r.state == "APPROVED"),
            "corpCardKrw": corp_krw,
            "personalUnpaidKrw": personal_unpaid_krw,
            "scopeMode": "ADMIN_ALL" if (current_user is None or is_admin) else "PERSONAL",
        },
        "claims": claims_out,
    }


def create_expense_claim(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    vendor = str(payload.get("vendor") or "").strip()
    if not vendor:
        raise ValueError("가맹점·거래처명을 입력하세요.")
    supply = int(round(float(payload.get("supplyAmt") or 0)))
    if supply <= 0:
        raise ValueError("공급가액은 0보다 커야 합니다.")
    vat = int(round(float(payload.get("vatAmt") or 0)))
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = None
    if emp_id:
        emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    elif getattr(actor, "email", ""):
        emp = db.query(MasterEmployee).filter(MasterEmployee.email == actor.email).first()
    claim_no = next_doc_no(db, ErpExpenseClaim, ErpExpenseClaim.claim_no, "EXP")
    c_date = str(payload.get("claimDate") or date.today().isoformat())[:10]

    cat = str(payload.get("expenseCategory") or "CORP_CARD").strip().upper()
    if cat not in {"CORP_CARD", "PERSONAL_CARD", "VEHICLE", "TRIP", "CASH_SIMPLE"}:
        cat = "CORP_CARD"
    pay_src_default = {
        "CORP_CARD": "법인카드",
        "PERSONAL_CARD": "개인카드",
        "VEHICLE": "차량유지비",
        "TRIP": "출장비",
        "CASH_SIMPLE": "현금·간이",
    }.get(cat, "법인카드")
    pay_src = str(payload.get("paymentSource") or pay_src_default).strip()
    ev_default = "법인카드" if cat == "CORP_CARD" else ("간이영수증·현금" if cat == "CASH_SIMPLE" else pay_src_default)
    evidence_type = str(payload.get("evidenceType") or ev_default).strip()
    is_reimb = bool(payload.get("isReimbursable", cat == "PERSONAL_CARD" or "개인" in pay_src))
    reimb_state = "UNPAID" if is_reimb else "NONE"
    card_last4 = str(payload.get("cardLast4") or "").strip()[-4:]
    approval_no = str(payload.get("approvalNo") or "").strip()[:48]
    dedup_key = str(payload.get("dedupKey") or "").strip()

    row = ErpExpenseClaim(
        id=str(uuid4()),
        claim_no=claim_no,
        claim_date=c_date,
        emp_id=emp.emp_id if emp else emp_id,
        emp_name=str(payload.get("empName") or (emp.name if emp else actor.name)).strip(),
        dept=str(payload.get("dept") or "전사공통").strip(),
        project_code=str(payload.get("projectCode") or "").strip().upper(),
        vendor=vendor,
        description=str(payload.get("description") or "").strip(),
        account_code=str(payload.get("accountCode") or "관리비").strip(),
        evidence_type=evidence_type,
        supply_amt=supply,
        vat_amt=vat,
        deduct="N" if str(payload.get("deduct") or "Y").upper() == "N" else "Y",
        state="SUBMITTED",
        owner_email=str(payload.get("ownerEmail") or actor.email or "").strip(),
        expense_category=cat,
        payment_source=pay_src,
        approval_no=approval_no,
        card_last4=card_last4,
        dedup_key=dedup_key,
        is_reimbursable=is_reimb,
        reimb_state=reimb_state,
        batch_id=str(payload.get("batchId") or "").strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    yr = int(c_date[:4]) if c_date[:4].isdigit() else 2026
    budget_chk = check_budget_status(db, yr, row.account_code, add_amt_krw=supply)
    return {"claim": _serialize_expense_claim(row), "budgetCheck": budget_chk}


def decide_expense_claim(
    db: Session,
    claim_id: str,
    decision: str,
    actor: User,
    reject_reason: str = "",
) -> dict[str, Any]:
    row = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id == claim_id).first()
    if not row:
        raise ValueError("경비 지출결의를 찾을 수 없습니다.")
    dec = str(decision or "").strip().upper()
    if dec not in {"APPROVE", "REJECT", "CANCEL"}:
        raise ValueError("APPROVE, REJECT, CANCEL 중 하나를 지정하세요.")
    if dec == "CANCEL":
        # 승인 취소: 원장 전표를 지우고 반려 상태로 돌려 수정 후 다시 승인 요청할 수 있게 한다
        if row.state != "APPROVED":
            raise ValueError("승인된 지출결의만 승인 취소할 수 있습니다.")
        if (getattr(row, "reimb_state", "") or "") == "PAID":
            raise ValueError("이미 환급을 마친 지출결의는 승인 취소할 수 없습니다.")
        tx = db.query(TxLedger).filter(TxLedger.tx_id == row.linked_tx_id).first() if row.linked_tx_id else None
        assert_period_unlocked(db, tx.tx_date if tx else row.claim_date)
        removed = row.linked_tx_id
        if tx is not None:
            db.delete(tx)
        row.linked_tx_id = ""
        row.state = "REJECTED"
        row.reject_reason = str(reject_reason or "").strip() or "승인 취소"
        row.approved_by = actor.email
        row.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "claim": next(c for c in list_expense_claims(db)["claims"] if c["id"] == row.id),
            "ledgerRow": None,
            "removedTxId": removed,
            "budgetWarning": None,
        }
    if row.state != "SUBMITTED":
        raise ValueError(f"이미 처리된 경비 지출결의입니다({row.state}).")

    ledger_row = None
    budget_warn = None
    if dec == "APPROVE":
        assert_period_unlocked(db, row.claim_date)
        yr = int(row.claim_date[:4]) if row.claim_date[:4].isdigit() else 2026
        budget_warn = check_budget_status(db, yr, row.account_code, add_amt_krw=int(row.supply_amt or 0))
        if not row.linked_tx_id:
            # 카드·현금 자료로 먼저 들어온 미확정 전표(같은 날·같은 합계)는 이 지출결의 전표와 같은 거래이므로 지운다
            total = int(row.supply_amt or 0) + int(row.vat_amt or 0)
            for dup in (
                db.query(TxLedger)
                .filter(TxLedger.tx_date == row.claim_date, TxLedger.confirmed == "N", TxLedger.source_doc_type.notin_(["SO", "PO", "AS_RMA", "SUBCONTRACT", "ETAX", "ETAX_CANCEL", "RETURN", "EXPENSE_CLAIM", "FX_REVAL", "DEPRECIATION"]), TxLedger.tx_type.in_(["비용", "매입"]))
                .all()
            ):
                if abs(int(dup.supply_amt or 0) + int(dup.vat_amt or 0) - total) <= 10:
                    db.delete(dup)
                    break
            ledger_row = add_ledger_entry(
                db,
                {
                    "date": row.claim_date,
                    "type": "비용",
                    "evidence": row.evidence_type,
                    "vendor": row.vendor,
                    "desc": f"[{row.claim_no}] {row.emp_name} · {row.description or row.account_code}",
                    "supply": int(row.supply_amt or 0),
                    "vat": int(row.vat_amt or 0),
                    "acct": row.account_code,
                    "deduct": row.deduct,
                    "confirmed": "Y",
                },
            )
            tx_obj = db.query(TxLedger).filter(TxLedger.tx_id == ledger_row["id"]).first()
            if tx_obj:
                tx_obj.source_doc_type = "EXPENSE_CLAIM"
                tx_obj.source_doc_id = row.claim_no
                tx_obj.project_code = row.project_code
                # 운행일지에서 올린 차량비는 차량번호를 전표에 넣어 차량별 손금 한도에 잡히게 한다
                from app.models import ErpVehicleLog

                vlog = db.query(ErpVehicleLog).filter(ErpVehicleLog.claim_id == row.id).first()
                if vlog is not None and vlog.vehicle_no:
                    tx_obj.vehicle_no = str(vlog.vehicle_no).replace(" ", "")[:20]
            row.linked_tx_id = ledger_row["id"]
        row.state = "APPROVED"
    else:
        row.state = "REJECTED"
        row.reject_reason = str(reject_reason or "").strip()

    row.approved_by = actor.email
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "claim": next(c for c in list_expense_claims(db)["claims"] if c["id"] == row.id),
        "ledgerRow": ledger_row,
        "budgetWarning": budget_warn,
    }


def update_expense_claim(
    db: Session,
    claim_id: str,
    payload: dict[str, Any],
    actor: User | None = None,
    is_admin: bool = True,
) -> dict[str, Any]:
    row = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id == claim_id).first()
    if not row:
        raise ValueError("수정할 경비 지출결의를 찾을 수 없습니다.")
    if actor is not None and not is_admin and row.owner_email and row.owner_email != actor.email:
        raise PermissionError("본인이 작성한 경비 지출결의만 수정할 수 있습니다.")
    if row.state == "APPROVED":
        raise ValueError("승인·원장 전기된 경비 지출결의는 수정할 수 없습니다.")
    if "vendor" in payload and payload["vendor"] is not None:
        v = str(payload["vendor"]).strip()
        if not v:
            raise ValueError("가맹점·거래처명을 입력하세요.")
        row.vendor = v
    if "claimDate" in payload and payload["claimDate"]:
        row.claim_date = str(payload["claimDate"]).strip()[:10]
    if "supplyAmt" in payload and payload["supplyAmt"] is not None:
        sup = int(round(float(payload["supplyAmt"])))
        if sup <= 0:
            raise ValueError("공급가액은 0보다 커야 합니다.")
        row.supply_amt = sup
    if "vatAmt" in payload and payload["vatAmt"] is not None:
        row.vat_amt = max(0, int(round(float(payload["vatAmt"]))))
    if "accountCode" in payload and payload["accountCode"] is not None:
        row.account_code = str(payload["accountCode"]).strip() or "관리비"
    if "projectCode" in payload and payload["projectCode"] is not None:
        row.project_code = str(payload["projectCode"]).strip().upper()
    if "description" in payload and payload["description"] is not None:
        row.description = str(payload["description"]).strip()
    if "deduct" in payload and payload["deduct"] is not None:
        dv = str(payload["deduct"]).strip().upper()
        if dv in {"Y", "N"}:
            row.deduct = dv
    if "evidenceType" in payload and payload["evidenceType"] is not None:
        row.evidence_type = str(payload["evidenceType"]).strip() or "법인카드"
    if "expenseCategory" in payload and payload["expenseCategory"] is not None:
        cat = str(payload["expenseCategory"]).strip().upper()
        if cat in {"CORP_CARD", "PERSONAL_CARD", "VEHICLE", "TRIP", "CASH_SIMPLE"}:
            row.expense_category = cat
            row.is_reimbursable = cat == "PERSONAL_CARD"
            row.reimb_state = "UNPAID" if row.is_reimbursable else "NONE"
    if payload.get("resubmit") and row.state in {"REJECTED", "DRAFT"}:
        row.state = "SUBMITTED"
        row.reject_reason = ""
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"claim": _serialize_expense_claim(row)}


def bulk_action_expense_claims(
    db: Session,
    claim_ids: list[str],
    action: str,
    actor: User,
    is_admin: bool = False,
    can_approve: bool = False,
    reject_reason: str = "",
) -> dict[str, Any]:
    act = str(action or "").strip().upper()
    if act not in {"REQUEST_APPROVAL", "APPROVE", "REJECT", "DELETE"}:
        raise ValueError("지원하지 않는 일괄 처리 작업입니다. (REQUEST_APPROVAL, APPROVE, REJECT, DELETE)")
    ids = list(dict.fromkeys(str(cid).strip() for cid in (claim_ids or []) if str(cid).strip()))
    if not ids:
        raise ValueError("일괄 처리할 경비 지출결의를 1건 이상 선택하세요.")
    if act in {"APPROVE", "REJECT"} and not (is_admin or can_approve):
        raise PermissionError("경비 일괄 승인·반려는 관리자 또는 결재 권한자만 가능합니다.")

    rows = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id.in_(ids)).all()
    row_map = {r.id: r for r in rows}
    processed_ids: list[str] = []
    posted_tx_ids: list[str] = []
    skipped: list[dict[str, str]] = []
    auth_denied = 0
    now = datetime.now(timezone.utc)

    for cid in ids:
        row = row_map.get(cid)
        if not row:
            skipped.append({"id": cid, "claimNo": cid, "reason": "지출결의를 찾을 수 없습니다."})
            continue
        if act in {"REQUEST_APPROVAL", "DELETE"} and not (is_admin or can_approve):
            if row.owner_email and row.owner_email != actor.email:
                auth_denied += 1
                skipped.append({"id": row.id, "claimNo": row.claim_no, "reason": "본인 작성 건만 처리할 수 있습니다."})
                continue

        if act == "REQUEST_APPROVAL":
            if row.state == "APPROVED":
                skipped.append({"id": row.id, "claimNo": row.claim_no, "reason": "이미 승인·원장 전기된 건입니다."})
                continue
            row.state = "SUBMITTED"
            row.reject_reason = ""
            row.updated_at = now
            processed_ids.append(row.id)
        elif act == "APPROVE":
            if row.state != "SUBMITTED":
                skipped.append({"id": row.id, "claimNo": row.claim_no, "reason": f"승인 대기 상태가 아닙니다({row.state})."})
                continue
            # 한 건이 마감 잠금 등으로 실패해도 앞 건만 반영되고 400이 나지 않도록 건별로 건너뛴다
            try:
                res = decide_expense_claim(db, row.id, "APPROVE", actor)
            except ValueError as exc:
                db.rollback()
                skipped.append({"id": row.id, "claimNo": row.claim_no, "reason": str(exc)})
                continue
            processed_ids.append(row.id)
            if res.get("claim", {}).get("linkedTxId"):
                posted_tx_ids.append(str(res["claim"]["linkedTxId"]))
        elif act == "REJECT":
            if row.state != "SUBMITTED":
                skipped.append({"id": row.id, "claimNo": row.claim_no, "reason": f"승인 대기 상태가 아닙니다({row.state})."})
                continue
            decide_expense_claim(db, row.id, "REJECT", actor, reject_reason=reject_reason)
            processed_ids.append(row.id)
        elif act == "DELETE":
            if row.state == "APPROVED":
                skipped.append({"id": row.id, "claimNo": row.claim_no, "reason": "승인·원장 전기된 건은 삭제할 수 없습니다."})
                continue
            _release_trip_of_claim(db, row.id)
            db.delete(row)
            processed_ids.append(row.id)

    if not processed_ids and auth_denied > 0:
        raise PermissionError("본인이 작성한 경비 지출결의만 처리할 수 있습니다.")

    db.commit()
    return {
        "action": act,
        "processedCount": len(processed_ids),
        "skippedCount": len(skipped),
        "processedIds": processed_ids,
        "postedTxIds": posted_tx_ids,
        "skipped": skipped,
    }


def _release_trip_of_claim(db: Session, claim_id: str) -> None:
    """지출결의를 지우면 연결된 출장 정산서를 다시 상신할 수 있게 풀어 준다."""
    from app.models import ErpTripSettlement

    for trip in db.query(ErpTripSettlement).filter(ErpTripSettlement.claim_id == claim_id).all():
        trip.claim_id = ""
        trip.state = "DRAFT"


def delete_expense_claim(
    db: Session,
    claim_id: str,
    actor: User | None = None,
    is_admin: bool = True,
) -> dict[str, Any]:
    row = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id == claim_id).first()
    if not row:
        raise ValueError("삭제할 경비 지출결의를 찾을 수 없습니다.")
    if actor is not None and not is_admin and row.owner_email and row.owner_email != actor.email:
        raise PermissionError("본인이 작성한 경비 지출결의만 삭제할 수 있습니다.")
    if row.state == "APPROVED":
        raise ValueError("승인·원장 전기된 경비 지출결의는 삭제할 수 없습니다.")
    cno = row.claim_no
    _release_trip_of_claim(db, row.id)
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": claim_id, "claimNo": cno}
