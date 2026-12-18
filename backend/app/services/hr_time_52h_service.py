"""Sprint 7-3 Service: Real-Time Clock Punch, Korean 52-Hour Workweek Monitor, MSS Team Leave Approval & Promotion.

근무일자와 야간근로(22:00~06:00)는 회사 소재지 기준인 한국 표준시(KST, UTC+9)로 판단한다.
월 급여 연장수당은 실제 출퇴근 기록과 사전 승인된 연장·야간·휴일근로 중 작은 값만 인정한다.
HR 관리자가 수기 보정한 기록(ADJUSTED)은 보정한 시간을 그대로 인정한다.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpAttendanceLog,
    ErpDailyPunch,
    ErpDepartment,
    ErpLeavePromotionNotice,
    ErpLeaveRequest,
    ErpOvertimeRequest,
    MasterEmployee,
    User,
)
from app.services.enterprise_ops_v5_service import (
    calc_legal_annual_leave,
    calc_overtime_pay_krw,
    create_leave_request,
    overtime_premium_applies,
    decide_leave_request,
)
from app.services.erp_crud_service import next_doc_no
from app.services.hr_profile_doc_service import (
    _collect_team_emp_ids,
    _is_own_employee,
    _resolve_my_employee,
)

KST = timezone(timedelta(hours=9))
WEEKLY_LIMIT_HOURS = 52.0
_WORK_MODES = {"OFFICE", "REMOTE", "FIELD"}
_OT_TYPES = {"OVERTIME": "연장근로", "NIGHT": "야간근로", "HOLIDAY": "휴일근로"}
WEEKLY_REGULAR_HOURS = 40.0

# 관공서의 공휴일에 관한 규정(대체공휴일 포함). 2022년부터 5인 이상 사업장은 유급휴일이므로
# 이날 근무는 휴일근로(가산 1.5배)로 본다. 연도가 바뀌면 이 목록을 갱신한다.
KR_PUBLIC_HOLIDAYS: frozenset[str] = frozenset(
    {
        # 2026
        "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-03-01", "2026-03-02",
        "2026-05-05", "2026-05-24", "2026-05-25", "2026-06-03", "2026-06-06", "2026-08-15",
        "2026-08-17", "2026-09-24", "2026-09-25", "2026-09-26", "2026-09-28", "2026-10-03",
        "2026-10-05", "2026-10-09", "2026-12-25",
        # 2027
        "2027-01-01", "2027-02-06", "2027-02-07", "2027-02-08", "2027-02-09", "2027-03-01",
        "2027-05-05", "2027-05-13", "2027-06-06", "2027-08-15", "2027-08-16", "2027-09-14",
        "2027-09-15", "2027-09-16", "2027-10-03", "2027-10-04", "2027-10-09", "2027-10-11",
        "2027-12-25", "2027-12-27",
    }
)


def is_paid_holiday(work_date: str) -> bool:
    """일요일(주휴일)과 법정 공휴일·대체공휴일."""
    try:
        d = date.fromisoformat(str(work_date)[:10])
    except ValueError:
        return False
    return d.weekday() == 6 or d.isoformat() in KR_PUBLIC_HOLIDAYS


def _kst_now() -> datetime:
    return datetime.now(KST)


def _kst_today() -> str:
    return _kst_now().date().isoformat()


def _parse_ts(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt


def _week_bounds(ref_date_str: str = "") -> tuple[str, str]:
    raw = str(ref_date_str or _kst_today()).strip()[:10]
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        d = _kst_now().date()
    mon = d - timedelta(days=d.weekday())
    sun = mon + timedelta(days=6)
    return mon.isoformat(), sun.isoformat()


def _serialize_punch(p: ErpDailyPunch) -> dict[str, Any]:
    return {
        "id": p.id,
        "empId": p.emp_id,
        "empName": p.emp_name,
        "workDate": p.work_date,
        "workMode": p.work_mode,
        "clockInAt": p.clock_in_at,
        "clockOutAt": p.clock_out_at,
        "clockInIp": p.clock_in_ip or "",
        "clockOutIp": p.clock_out_ip or "",
        "status": p.status or "OPEN",
        "regularHours": round(float(p.regular_hours or 0.0), 2),
        "overtimeHours": round(float(p.overtime_hours or 0.0), 2),
        "nightHours": round(float(p.night_hours or 0.0), 2),
        "holidayHours": round(float(p.holiday_hours or 0.0), 2),
        "totalHours": round(float(p.total_hours or 0.0), 2),
        "note": p.note,
    }


def _serialize_ot_request(r: ErpOvertimeRequest) -> dict[str, Any]:
    return {
        "id": r.id,
        "requestNo": r.request_no,
        "empId": r.emp_id,
        "empName": r.emp_name,
        "workDate": r.work_date,
        "otType": r.ot_type,
        "otTypeLabel": _OT_TYPES.get(r.ot_type, r.ot_type),
        "hours": round(float(r.hours or 0.0), 2),
        "reason": r.reason,
        "state": r.state,
        "approvedBy": r.approved_by,
    }


def _resolve_target_emp_for_punch(
    db: Session,
    current_user: User,
    emp_id: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> MasterEmployee:
    clean_id = str(emp_id or "").strip().upper()
    is_mgr = is_admin or can_hr_admin
    if clean_id:
        emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == clean_id).first()
        if not emp:
            raise ValueError(f"직원({clean_id})을 찾을 수 없습니다.")
        if not is_mgr and not _is_own_employee(emp, current_user):
            raise PermissionError("본인의 출퇴근 기록만 등록·수정할 수 있습니다.")
        return emp
    me = _resolve_my_employee(db, current_user)
    if not me:
        raise ValueError("로그인 계정에 연결된 임직원 사번이 없습니다. 인사기록카드에서 이메일 연결을 확인하세요.")
    return me


def _approved_ot_map(db: Session, emp_id: str, date_from: str, date_to: str) -> dict[tuple[str, str], float]:
    rows = (
        db.query(ErpOvertimeRequest)
        .filter(
            ErpOvertimeRequest.emp_id == emp_id,
            ErpOvertimeRequest.state == "APPROVED",
            ErpOvertimeRequest.work_date >= date_from,
            ErpOvertimeRequest.work_date <= date_to,
        )
        .all()
    )
    out: dict[tuple[str, str], float] = {}
    for r in rows:
        key = (r.work_date, r.ot_type)
        out[key] = out.get(key, 0.0) + float(r.hours or 0.0)
    return out


def _monday_of(work_date: str) -> date:
    d = date.fromisoformat(str(work_date)[:10])
    return d - timedelta(days=d.weekday())


def effective_week_hours(punches: list[ErpDailyPunch]) -> dict[str, tuple[float, float]]:
    """주 40시간 초과 소정근로를 연장근로로 다시 나눈다 (근로기준법 제50조·제53조).

    같은 주(월~일) 안에서 날짜 순으로 정규시간을 누적하고, 40시간을 넘는 부분은 그날의 연장시간으로 옮긴다.
    돌려주는 값: punch.id -> (정규, 연장)
    """
    out: dict[str, tuple[float, float]] = {}
    weeks: dict[date, list[ErpDailyPunch]] = {}
    for p in punches:
        try:
            weeks.setdefault(_monday_of(p.work_date), []).append(p)
        except ValueError:
            out[p.id] = (float(p.regular_hours or 0.0), float(p.overtime_hours or 0.0))
    for plist in weeks.values():
        cum = 0.0
        for p in sorted(plist, key=lambda x: x.work_date):
            reg = float(p.regular_hours or 0.0)
            ot = float(p.overtime_hours or 0.0)
            room = max(0.0, WEEKLY_REGULAR_HOURS - cum)
            kept = min(reg, room)
            cum += kept
            out[p.id] = (round(kept, 2), round(ot + (reg - kept), 2))
    return out


def _recognized_extra(
    p: ErpDailyPunch,
    approved: dict[tuple[str, str], float],
    eff_ot: float | None = None,
) -> tuple[float, float, float]:
    """급여에 인정할 (연장, 야간, 휴일) 시간. 수기 보정 기록은 전부, 그 외는 사전 승인 시간까지만."""
    ot = float(p.overtime_hours or 0.0) if eff_ot is None else float(eff_ot)
    night = float(p.night_hours or 0.0)
    hol = float(p.holiday_hours or 0.0)
    if (p.status or "") == "ADJUSTED":
        return ot, night, hol
    return (
        min(ot, approved.get((p.work_date, "OVERTIME"), 0.0)),
        min(night, approved.get((p.work_date, "NIGHT"), 0.0)),
        min(hol, approved.get((p.work_date, "HOLIDAY"), 0.0)),
    )


def _sync_emp_monthly_attendance_from_punches(db: Session, emp: MasterEmployee, work_ym: str) -> None:
    ym = str(work_ym or _kst_today()[:7])[:7]
    try:
        week_from = _monday_of(f"{ym}-01").isoformat()
    except ValueError:
        week_from = f"{ym}-01"
    span = (
        db.query(ErpDailyPunch)
        .filter(
            ErpDailyPunch.emp_id == emp.emp_id,
            ErpDailyPunch.work_date >= week_from,
            ErpDailyPunch.work_date <= f"{ym}-31",
        )
        .all()
    )
    punches = [p for p in span if p.work_date.startswith(f"{ym}-")]
    if not punches:
        return
    eff = effective_week_hours(span)
    approved = _approved_ot_map(db, emp.emp_id, f"{ym}-01", f"{ym}-31")
    work_days = float(len({p.work_date for p in punches if float(p.total_hours or 0.0) > 0 or p.clock_in_at}))
    ot_h = night_h = hol_h = hol_over8 = 0.0
    unapproved = 0.0
    for p in punches:
        e_ot = eff.get(p.id, (0.0, float(p.overtime_hours or 0.0)))[1]
        r_ot, r_night, r_hol = _recognized_extra(p, approved, e_ot)
        ot_h += r_ot
        night_h += r_night
        hol_h += r_hol
        hol_over8 += max(0.0, r_hol - 8.0)
        unapproved += (e_ot - r_ot) + (float(p.holiday_hours or 0.0) - r_hol)
    ot_h, night_h, hol_h = round(ot_h, 2), round(night_h, 2), round(hol_h, 2)
    ot_pay = calc_overtime_pay_krw(int(emp.base_salary or 0), ot_h, night_h, hol_h, hol_over8, overtime_premium_applies(db))

    row = (
        db.query(ErpAttendanceLog)
        .filter(ErpAttendanceLog.emp_id == emp.emp_id, ErpAttendanceLog.work_ym == ym)
        .first()
    )
    if not row:
        row = ErpAttendanceLog(id=str(uuid4()), emp_id=emp.emp_id, emp_name=emp.name, work_ym=ym)
        db.add(row)
    row.emp_name = emp.name
    row.work_days = work_days
    row.overtime_hours = ot_h
    row.night_hours = night_h
    row.holiday_hours = hol_h
    row.overtime_pay_krw = ot_pay
    note = "출퇴근·52시간 기록 자동 합산"
    if unapproved > 0.005:
        note += f" (사전 미승인 연장·휴일 {round(unapproved, 1)}h 제외)"
    row.note = note
    row.updated_at = datetime.now(timezone.utc)


def _compute_hours_from_timestamps(clock_in: str, clock_out: str) -> float | None:
    """출퇴근 시각 차이에서 휴게 1시간(5시간 이상 근무 시)을 뺀 실근로시간."""
    t1, t2 = _parse_ts(clock_in), _parse_ts(clock_out)
    if t1 is None or t2 is None:
        return None
    hrs = max(0.0, (t2 - t1).total_seconds() / 3600.0)
    if hrs >= 5.0:
        hrs = max(0.0, hrs - 1.0)
    return round(hrs, 2)


def _night_hours_kst(clock_in: str, clock_out: str) -> float:
    """22:00~06:00(KST)와 겹치는 시간."""
    t1, t2 = _parse_ts(clock_in), _parse_ts(clock_out)
    if t1 is None or t2 is None or t2 <= t1:
        return 0.0
    a, b = t1.astimezone(KST), t2.astimezone(KST)
    total = 0.0
    day = a.date() - timedelta(days=1)
    while day <= b.date():
        win_start = datetime(day.year, day.month, day.day, 22, 0, tzinfo=KST)
        win_end = win_start + timedelta(hours=8)
        overlap = (min(b, win_end) - max(a, win_start)).total_seconds()
        if overlap > 0:
            total += overlap / 3600.0
        day += timedelta(days=1)
    return round(total, 2)


def compute_punch_breakdown(clock_in: str, clock_out: str, work_date: str) -> dict[str, float] | None:
    """출퇴근 시각으로 정규·연장·야간·휴일 시간을 나눈다. 일요일과 공휴일 근무는 전부 휴일근로로 본다.

    하루 8시간을 넘는 부분은 연장으로 나누고, 주 40시간 초과분은 집계할 때 effective_week_hours가 다시 나눈다.
    """
    net = _compute_hours_from_timestamps(clock_in, clock_out)
    if net is None:
        return None
    night = min(net, _night_hours_kst(clock_in, clock_out))
    if is_paid_holiday(work_date):
        return {"regular": 0.0, "overtime": 0.0, "night": night, "holiday": net}
    reg = min(8.0, net)
    return {"regular": round(reg, 2), "overtime": round(max(0.0, net - 8.0), 2), "night": night, "holiday": 0.0}


def record_clock_in(
    db: Session,
    current_user: User,
    work_date: str = "",
    work_mode: str = "OFFICE",
    note: str = "",
    emp_id: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
    client_ip: str = "",
) -> dict[str, Any]:
    emp = _resolve_target_emp_for_punch(db, current_user, emp_id=emp_id, is_admin=is_admin, can_hr_admin=can_hr_admin)
    w_date = str(work_date or _kst_today()).strip()[:10]
    mode = str(work_mode or "OFFICE").strip().upper()
    if mode not in _WORK_MODES:
        mode = "OFFICE"

    row = (
        db.query(ErpDailyPunch)
        .filter(ErpDailyPunch.emp_id == emp.emp_id, ErpDailyPunch.work_date == w_date)
        .first()
    )
    now_iso = _kst_now().isoformat(timespec="seconds")
    if not row:
        row = ErpDailyPunch(
            id=str(uuid4()),
            emp_id=emp.emp_id,
            emp_name=emp.name,
            work_date=w_date,
            work_mode=mode,
            clock_in_at=now_iso,
            clock_in_ip=str(client_ip or "")[:64],
            status="OPEN",
            regular_hours=0.0,
            overtime_hours=0.0,
            total_hours=0.0,
            note=str(note or "").strip()[:250],
        )
        db.add(row)
    else:
        if not row.clock_in_at:
            row.clock_in_at = now_iso
            row.clock_in_ip = str(client_ip or "")[:64]
        row.work_mode = mode
        if note:
            row.note = str(note).strip()[:250]
    db.commit()
    db.refresh(row)
    return {"punch": _serialize_punch(row)}


def _find_open_punch_for_clock_out(db: Session, emp_id: str, w_date: str) -> ErpDailyPunch | None:
    row = (
        db.query(ErpDailyPunch)
        .filter(ErpDailyPunch.emp_id == emp_id, ErpDailyPunch.work_date == w_date)
        .first()
    )
    if row:
        return row
    # 자정을 넘긴 근무: 전날 출근만 찍힌 기록을 이어서 마감한다.
    try:
        prev = (date.fromisoformat(w_date) - timedelta(days=1)).isoformat()
    except ValueError:
        return None
    return (
        db.query(ErpDailyPunch)
        .filter(
            ErpDailyPunch.emp_id == emp_id,
            ErpDailyPunch.work_date == prev,
            ErpDailyPunch.clock_in_at != "",
            ErpDailyPunch.clock_out_at == "",
        )
        .first()
    )


def record_clock_out(
    db: Session,
    current_user: User,
    work_date: str = "",
    regular_hours: float | None = None,
    overtime_hours: float | None = None,
    night_hours: float = 0.0,
    holiday_hours: float = 0.0,
    note: str = "",
    emp_id: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
    client_ip: str = "",
) -> dict[str, Any]:
    emp = _resolve_target_emp_for_punch(db, current_user, emp_id=emp_id, is_admin=is_admin, can_hr_admin=can_hr_admin)
    w_date = str(work_date or _kst_today()).strip()[:10]
    explicit = regular_hours is not None or overtime_hours is not None
    now_iso = _kst_now().isoformat(timespec="seconds")

    row = _find_open_punch_for_clock_out(db, emp.emp_id, w_date)
    if not row:
        if not explicit:
            raise ValueError("출근 체크 기록이 없습니다. 먼저 출근을 체크하거나 HR 관리자에게 보정을 요청하세요.")
        row = ErpDailyPunch(id=str(uuid4()), emp_id=emp.emp_id, emp_name=emp.name, work_date=w_date, clock_in_at=now_iso)
        db.add(row)
    row.clock_out_at = now_iso
    row.clock_out_ip = str(client_ip or "")[:64]

    if explicit:
        reg = max(0.0, float(regular_hours if regular_hours is not None else 8.0))
        ot = max(0.0, float(overtime_hours if overtime_hours is not None else 0.0))
        night = max(0.0, float(night_hours or 0.0))
        hol = max(0.0, float(holiday_hours or 0.0))
        row.status = "ADJUSTED"
    else:
        bd = compute_punch_breakdown(row.clock_in_at, now_iso, row.work_date) or {
            "regular": 0.0,
            "overtime": 0.0,
            "night": 0.0,
            "holiday": 0.0,
        }
        reg, ot, night, hol = bd["regular"], bd["overtime"], bd["night"], bd["holiday"]
        row.status = "CLOSED"

    row.regular_hours = round(reg, 2)
    row.overtime_hours = round(ot, 2)
    row.night_hours = round(night, 2)
    row.holiday_hours = round(hol, 2)
    row.total_hours = round(reg + ot + hol, 2)
    if note:
        row.note = str(note).strip()[:250]
    row.updated_at = datetime.now(timezone.utc)

    db.flush()
    _sync_emp_monthly_attendance_from_punches(db, emp, row.work_date[:7])
    db.commit()
    db.refresh(row)
    return {"punch": _serialize_punch(row)}


def upsert_manual_punch(
    db: Session,
    payload: dict[str, Any],
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    emp = _resolve_target_emp_for_punch(
        db,
        current_user,
        emp_id=str(payload.get("empId") or ""),
        is_admin=is_admin,
        can_hr_admin=can_hr_admin,
    )
    w_date = str(payload.get("workDate") or _kst_today()).strip()[:10]
    try:
        date.fromisoformat(w_date)
    except ValueError as exc:
        raise ValueError("근무일자는 YYYY-MM-DD 형식이어야 합니다.") from exc

    reg = max(0.0, min(24.0, float(payload.get("regularHours") if payload.get("regularHours") is not None else 8.0)))
    ot = max(0.0, min(24.0, float(payload.get("overtimeHours") or 0.0)))
    night = max(0.0, min(24.0, float(payload.get("nightHours") or 0.0)))
    hol = max(0.0, min(24.0, float(payload.get("holidayHours") or 0.0)))
    mode = str(payload.get("workMode") or "OFFICE").strip().upper()
    if mode not in _WORK_MODES:
        mode = "OFFICE"

    row = (
        db.query(ErpDailyPunch)
        .filter(ErpDailyPunch.emp_id == emp.emp_id, ErpDailyPunch.work_date == w_date)
        .first()
    )
    if not row:
        row = ErpDailyPunch(
            id=str(uuid4()),
            emp_id=emp.emp_id,
            emp_name=emp.name,
            work_date=w_date,
        )
        db.add(row)
    row.emp_name = emp.name
    row.work_mode = mode
    row.clock_in_at = str(payload.get("clockInAt") or row.clock_in_at or f"{w_date}T09:00:00+09:00")
    row.clock_out_at = str(payload.get("clockOutAt") or row.clock_out_at or f"{w_date}T18:00:00+09:00")
    row.regular_hours = round(reg, 2)
    row.overtime_hours = round(ot, 2)
    row.night_hours = round(night, 2)
    row.holiday_hours = round(hol, 2)
    row.total_hours = round(reg + ot + hol, 2)
    row.status = "ADJUSTED"
    row.note = str(payload.get("note") or "").strip()[:250]
    row.updated_at = datetime.now(timezone.utc)

    db.flush()
    _sync_emp_monthly_attendance_from_punches(db, emp, w_date[:7])
    db.commit()
    db.refresh(row)
    return {"punch": _serialize_punch(row)}


def _52h_risk_level(total_hours: float) -> str:
    if total_hours > 52.0:
        return "VIOLATION"
    if total_hours >= 50.0:
        return "CRITICAL"
    if total_hours >= 45.0:
        return "WARNING"
    if total_hours > 40.0:
        return "CAUTION"
    return "SAFE"


def _promotion_stage_label(notices: list[ErpLeavePromotionNotice]) -> tuple[int, str, str]:
    if not notices:
        return 0, "1차 서면촉진 대상 (5일 이상 잔여)", ""
    last = max(notices, key=lambda n: (int(n.stage or 0), n.created_at or datetime.min.replace(tzinfo=timezone.utc)))
    at = last.created_at.astimezone(KST).date().isoformat() if last.created_at else ""
    if int(last.stage) >= 2:
        return 2, f"2차 사용시기 지정 통보 완료 ({at})", at
    return 1, f"1차 통보 완료 ({at}) · 2차 지정 대기", at


def get_hr_time_52h_overview(
    db: Session,
    current_user: User,
    work_ym: str = "",
    week_date: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    ym = str(work_ym or _kst_today()[:7])[:7]
    ref_year = int(ym[:4]) if ym[:4].isdigit() else 2026
    w_start, w_end = _week_bounds(week_date or _kst_today())

    is_mgr = is_admin or can_hr_admin
    me = _resolve_my_employee(db, current_user)
    my_emp_id = me.emp_id if me else ""

    all_active = db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").order_by(MasterEmployee.emp_id.asc()).all()
    if is_mgr:
        scope_mode = "ADMIN_ALL"
        visible_emps = all_active
    elif can_hr_team:
        scope_mode = "TEAM_SCOPE"
        team_ids = _collect_team_emp_ids(db, current_user)
        visible_emps = [e for e in all_active if e.emp_id in team_ids]
    else:
        scope_mode = "SELF_ONLY"
        visible_emps = [e for e in all_active if my_emp_id and e.emp_id == my_emp_id]

    vis_ids = {e.emp_id for e in visible_emps}
    depts = {d.id: d.name for d in db.query(ErpDepartment).all()}
    att_logs = {
        a.emp_id: a
        for a in db.query(ErpAttendanceLog).filter(ErpAttendanceLog.work_ym == ym).all()
    }
    week_punches = (
        db.query(ErpDailyPunch)
        .filter(ErpDailyPunch.work_date >= w_start, ErpDailyPunch.work_date <= w_end)
        .all()
    )
    punches_by_emp: dict[str, list[ErpDailyPunch]] = {}
    for p in week_punches:
        punches_by_emp.setdefault(p.emp_id, []).append(p)

    week_approved: dict[str, dict[tuple[str, str], float]] = {}
    for r in (
        db.query(ErpOvertimeRequest)
        .filter(
            ErpOvertimeRequest.state == "APPROVED",
            ErpOvertimeRequest.work_date >= w_start,
            ErpOvertimeRequest.work_date <= w_end,
        )
        .all()
    ):
        m = week_approved.setdefault(r.emp_id, {})
        m[(r.work_date, r.ot_type)] = m.get((r.work_date, r.ot_type), 0.0) + float(r.hours or 0.0)

    all_leaves = (
        db.query(ErpLeaveRequest)
        .filter(ErpLeaveRequest.start_date.like(f"{ref_year:04d}-%"))
        .order_by(ErpLeaveRequest.created_at.desc())
        .all()
    )
    used_annual: dict[str, float] = {}
    for lv in all_leaves:
        if lv.state == "APPROVED" and lv.leave_type in {"ANNUAL", "HALF_AM", "HALF_PM"}:
            used_annual[lv.emp_id] = used_annual.get(lv.emp_id, 0.0) + float(lv.days or 0.0)

    notices_by_emp: dict[str, list[ErpLeavePromotionNotice]] = {}
    for n in db.query(ErpLeavePromotionNotice).filter(ErpLeavePromotionNotice.ref_year == ref_year).all():
        notices_by_emp.setdefault(n.emp_id, []).append(n)

    emp_rows: list[dict[str, Any]] = []
    promo_list: list[dict[str, Any]] = []
    tot_ot_pay = 0
    warn_cnt = 0
    crit_cnt = 0

    for e in visible_emps:
        w_list = punches_by_emp.get(e.emp_id, [])
        w_eff = effective_week_hours(w_list)
        w_reg = round(sum(w_eff[p.id][0] for p in w_list), 1)
        w_ot = round(sum(w_eff[p.id][1] for p in w_list), 1)
        w_night = round(sum(float(p.night_hours or 0.0) for p in w_list), 1)
        w_hol = round(sum(float(p.holiday_hours or 0.0) for p in w_list), 1)
        w_tot = round(w_reg + w_ot + w_hol, 1)
        appr = week_approved.get(e.emp_id, {})
        w_unappr = 0.0
        for p in w_list:
            r_ot, _r_night, r_hol = _recognized_extra(p, appr, w_eff[p.id][1])
            w_unappr += (w_eff[p.id][1] - r_ot) + (float(p.holiday_hours or 0.0) - r_hol)
        risk = _52h_risk_level(w_tot)
        if risk == "WARNING":
            warn_cnt += 1
        elif risk in {"CRITICAL", "VIOLATION"}:
            crit_cnt += 1

        att = att_logs.get(e.emp_id)
        ot_pay = int(att.overtime_pay_krw) if att else 0
        tot_ot_pay += ot_pay

        quota = calc_legal_annual_leave(e.hire_date, ref_year)
        used = round(used_annual.get(e.emp_id, 0.0), 1)
        remain = max(0.0, round(quota - used, 1))
        promo_target = remain >= 5.0
        daily_wage = round(float(e.base_salary or 0) / 209.0 * 8.0)
        est_unused_krw = round(remain * daily_wage)

        show_comp = is_mgr or (my_emp_id and e.emp_id == my_emp_id)
        emp_rows.append(
            {
                "empId": e.emp_id,
                "empName": e.name,
                "deptName": depts.get(e.dept_id, "미배정"),
                "weekRegularHours": w_reg,
                "weekOvertimeHours": w_ot,
                "weekNightHours": w_night,
                "weekHolidayHours": w_hol,
                "weekTotalHours": w_tot,
                "weekUnapprovedExtraHours": round(max(0.0, w_unappr), 1),
                "remaining52h": max(0.0, round(WEEKLY_LIMIT_HOURS - w_tot, 1)),
                "riskLevel": risk,
                "monthlyWorkDays": float(att.work_days) if att else 0.0,
                "monthlyOvertimeHours": float(att.overtime_hours) if att else 0.0,
                "monthlyOvertimePayKrw": ot_pay if show_comp else None,
                "annualQuotaDays": quota,
                "usedLeaveDays": used,
                "remainingLeaveDays": remain,
                "promotionTarget": promo_target,
            }
        )
        if promo_target:
            stage, stage_label, stage_at = _promotion_stage_label(notices_by_emp.get(e.emp_id, []))
            promo_row: dict[str, Any] = {
                "empId": e.emp_id,
                "empName": e.name,
                "deptName": depts.get(e.dept_id, "미배정"),
                "annualQuotaDays": quota,
                "usedLeaveDays": used,
                "remainingLeaveDays": remain,
                "lastNoticeStage": stage,
                "lastNoticeAt": stage_at,
                "noticeStage": stage_label,
            }
            if is_mgr:
                promo_row["estUnusedLeaveAllowanceKrw"] = est_unused_krw
            promo_list.append(promo_row)

    today_str = _kst_today()
    today_punch_row = None
    if my_emp_id:
        today_punch_row = _find_open_punch_for_clock_out(db, my_emp_id, today_str)
        if today_punch_row and today_punch_row.work_date != today_str and today_punch_row.clock_out_at:
            today_punch_row = None
    visible_leaves = [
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
        for lv in all_leaves
        if lv.emp_id in vis_ids
    ]
    visible_ot = [
        _serialize_ot_request(r)
        for r in db.query(ErpOvertimeRequest)
        .filter(ErpOvertimeRequest.work_date.like(f"{ref_year:04d}-%"))
        .order_by(ErpOvertimeRequest.work_date.desc(), ErpOvertimeRequest.created_at.desc())
        .all()
        if r.emp_id in vis_ids
    ]
    my_row = next((r for r in emp_rows if my_emp_id and r["empId"] == my_emp_id), None)

    return {
        "scopeMode": scope_mode,
        "workYm": ym,
        "weekStart": w_start,
        "weekEnd": w_end,
        "myEmpId": my_emp_id,
        "todayPunch": _serialize_punch(today_punch_row) if today_punch_row else None,
        "myWeeklySummary": my_row,
        "kpis": {
            "visibleEmployeeCount": len(emp_rows),
            "warning52hCount": warn_cnt,
            "critical52hCount": crit_cnt,
            "pendingLeaveCount": sum(1 for lv in visible_leaves if lv["state"] == "PENDING"),
            "pendingOvertimeCount": sum(1 for r in visible_ot if r["state"] == "PENDING"),
            "promotionTargetCount": len(promo_list),
            "totalMonthlyOvertimePayKrw": tot_ot_pay if is_mgr else None,
        },
        "employees": emp_rows,
        "leaves": visible_leaves,
        "overtimeRequests": visible_ot,
        "promotionList": promo_list,
        "promotionSchedule": leave_promotion_schedule(ref_year),
    }


def _check_mss_scope(
    db: Session,
    target_emp_id: str,
    current_user: User,
    is_admin: bool,
    can_hr_admin: bool,
    can_hr_team: bool,
    label: str,
) -> None:
    if is_admin or can_hr_admin:
        return
    if not can_hr_team:
        raise PermissionError(f"{label} 결재 권한(팀장 MSS 또는 HR 관리자)이 필요합니다.")
    me = _resolve_my_employee(db, current_user)
    if me and target_emp_id == me.emp_id:
        raise PermissionError(f"본인 {label}는 직접 결재할 수 없습니다. 상위 결재자 또는 HR 관리자에게 요청하세요.")
    if target_emp_id not in _collect_team_emp_ids(db, current_user):
        raise PermissionError(f"소속 부서·팀원의 {label}만 1차 결재할 수 있습니다.")


def _resolve_self_or_target(
    db: Session, payload: dict[str, Any], current_user: User, is_mgr: bool, label: str
) -> dict[str, Any]:
    req_emp_id = str(payload.get("empId") or "").strip().upper()
    if is_mgr and req_emp_id:
        return payload
    me = _resolve_my_employee(db, current_user)
    if not me:
        raise ValueError("로그인 계정에 연결된 임직원 사번을 찾을 수 없습니다.")
    if req_emp_id and req_emp_id != me.emp_id:
        raise PermissionError(f"본인의 {label}만 직접 신청할 수 있습니다.")
    return {**payload, "empId": me.emp_id}


def submit_hr_leave_scoped(
    db: Session,
    payload: dict[str, Any],
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    payload = _resolve_self_or_target(db, payload, current_user, is_admin or can_hr_admin, "휴가")
    return create_leave_request(db, payload)


def decide_hr_leave_scoped(
    db: Session,
    req_id: str,
    decision: str,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    row = db.query(ErpLeaveRequest).filter(ErpLeaveRequest.id == req_id).first()
    if not row:
        raise ValueError("휴가 신청 건을 찾을 수 없습니다.")
    _check_mss_scope(db, row.emp_id, current_user, is_admin, can_hr_admin, can_hr_team, "휴가")
    return decide_leave_request(db, req_id, decision, current_user)


# ==================== 연장·야간·휴일근로 사전 신청 · 승인 ====================


def _projected_week_hours(db: Session, emp_id: str, work_date: str, ot_type: str, hours: float, exclude_id: str = "") -> float:
    """신청 건이 승인되면 예상되는 주간 총 근로시간. 야간근로는 시간대 구분이라 총량에 더하지 않는다."""
    w_start, w_end = _week_bounds(work_date)
    punches = (
        db.query(ErpDailyPunch)
        .filter(ErpDailyPunch.emp_id == emp_id, ErpDailyPunch.work_date >= w_start, ErpDailyPunch.work_date <= w_end)
        .all()
    )
    recorded_total = sum(float(p.total_hours or 0.0) for p in punches)
    extra_by_date = {
        p.work_date: float(p.overtime_hours or 0.0) + float(p.holiday_hours or 0.0) for p in punches
    }
    planned: dict[str, float] = {}
    for r in (
        db.query(ErpOvertimeRequest)
        .filter(
            ErpOvertimeRequest.emp_id == emp_id,
            ErpOvertimeRequest.state.in_(["PENDING", "APPROVED"]),
            ErpOvertimeRequest.ot_type.in_(["OVERTIME", "HOLIDAY"]),
            ErpOvertimeRequest.work_date >= w_start,
            ErpOvertimeRequest.work_date <= w_end,
        )
        .all()
    ):
        if r.id != exclude_id:
            planned[r.work_date] = planned.get(r.work_date, 0.0) + float(r.hours or 0.0)
    if ot_type in {"OVERTIME", "HOLIDAY"}:
        planned[work_date] = planned.get(work_date, 0.0) + float(hours)
    # 이미 기록된 연장·휴일 시간과 겹치는 신청분은 중복 합산하지 않는다.
    add = sum(max(0.0, h - extra_by_date.get(d, 0.0)) for d, h in planned.items())
    return round(recorded_total + add, 1)


def submit_overtime_request(
    db: Session,
    payload: dict[str, Any],
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    payload = _resolve_self_or_target(db, payload, current_user, is_admin or can_hr_admin, "연장근로")
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise ValueError(f"직원({emp_id})을 찾을 수 없습니다.")
    w_date = str(payload.get("workDate") or _kst_today()).strip()[:10]
    try:
        date.fromisoformat(w_date)
    except ValueError as exc:
        raise ValueError("근무일자는 YYYY-MM-DD 형식이어야 합니다.") from exc
    ot_type = str(payload.get("otType") or "OVERTIME").strip().upper()
    if ot_type not in _OT_TYPES:
        raise ValueError("연장근로 유형은 OVERTIME, NIGHT, HOLIDAY 중 하나여야 합니다.")
    try:
        hours = float(payload.get("hours") or 0.0)
    except (TypeError, ValueError) as exc:
        raise ValueError("신청 시간은 숫자여야 합니다.") from exc
    if not 0.5 <= hours <= 12.0:
        raise ValueError("신청 시간은 0.5시간 이상 12시간 이하로 입력하세요.")

    projected = _projected_week_hours(db, emp.emp_id, w_date, ot_type, hours)
    if projected > WEEKLY_LIMIT_HOURS:
        raise ValueError(
            f"{emp.name}의 해당 주 예상 근로시간이 {projected}시간으로 주 52시간을 넘습니다. 신청 시간을 줄이거나 다른 주로 조정하세요."
        )

    row = ErpOvertimeRequest(
        id=str(uuid4()),
        request_no=next_doc_no(db, ErpOvertimeRequest, ErpOvertimeRequest.request_no, "OTR"),
        emp_id=emp.emp_id,
        emp_name=emp.name,
        work_date=w_date,
        ot_type=ot_type,
        hours=round(hours, 2),
        reason=str(payload.get("reason") or "").strip()[:500],
        state="PENDING",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"request": _serialize_ot_request(row), "projectedWeekHours": projected}


def decide_overtime_request(
    db: Session,
    req_id: str,
    decision: str,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    row = db.query(ErpOvertimeRequest).filter(ErpOvertimeRequest.id == req_id).first()
    if not row:
        raise ValueError("연장근로 신청 건을 찾을 수 없습니다.")
    _check_mss_scope(db, row.emp_id, current_user, is_admin, can_hr_admin, can_hr_team, "연장근로")
    dec = str(decision or "").strip().upper()
    if dec not in {"APPROVE", "REJECT"}:
        raise ValueError("APPROVE 또는 REJECT 를 지정하세요.")
    if row.state != "PENDING":
        raise ValueError(f"이미 처리된 연장근로 신청입니다({row.state}).")
    if dec == "APPROVE":
        projected = _projected_week_hours(db, row.emp_id, row.work_date, row.ot_type, float(row.hours or 0.0), exclude_id=row.id)
        if projected > WEEKLY_LIMIT_HOURS:
            raise ValueError(f"승인 시 주 예상 근로시간이 {projected}시간으로 주 52시간을 넘어 승인할 수 없습니다.")
        row.state = "APPROVED"
    else:
        row.state = "REJECTED"
    row.approved_by = current_user.email
    row.updated_at = datetime.now(timezone.utc)
    db.flush()
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == row.emp_id).first()
    if emp:
        _sync_emp_monthly_attendance_from_punches(db, emp, row.work_date[:7])
    db.commit()
    return {"id": row.id, "requestNo": row.request_no, "state": row.state}


# ==================== 연차사용촉진 통보 기록 (근로기준법 제61조) ====================


def leave_promotion_schedule(ref_year: int, today: date | None = None) -> dict[str, Any]:
    """근로기준법 제61조 연차사용촉진 법정 기한 (회계연도 1/1~12/31 기준).

    1차: 사용기간 종료 6개월 전을 기준으로 10일 이내(7/1~7/10)에 미사용 일수 통보·사용시기 지정 요구
    2차: 1차 후 10일 안에 시기를 정하지 않은 직원에게 종료 2개월 전(10/31)까지 사용시기 지정 통보
    """
    today = today or _kst_now().date()
    s1_start, s1_end, s2_end = date(ref_year, 7, 1), date(ref_year, 7, 10), date(ref_year, 10, 31)
    if today < s1_start:
        phase = "BEFORE"
    elif today <= s1_end:
        phase = "STAGE1_WINDOW"
    elif today <= s2_end:
        phase = "STAGE2_WINDOW"
    else:
        phase = "CLOSED"
    return {
        "refYear": ref_year,
        "stage1Start": s1_start.isoformat(),
        "stage1End": s1_end.isoformat(),
        "stage2Deadline": s2_end.isoformat(),
        "phase": phase,
        "basis": "근로기준법 제61조 · 회계연도 기준",
    }


def _promotion_timing_warning(stage: int, ref_year: int, today: date) -> str:
    sch = leave_promotion_schedule(ref_year, today)
    t = today.isoformat()
    if stage == 1 and not (sch["stage1Start"] <= t <= sch["stage1End"]):
        return f"1차 통보 법정 기간({sch['stage1Start']}~{sch['stage1End']}) 밖의 기록이라 사용촉진 효력(연차수당 면제)이 인정되지 않을 수 있습니다."
    if stage == 2 and t > sch["stage2Deadline"]:
        return f"2차 통보 법정 기한({sch['stage2Deadline']})이 지난 기록이라 사용촉진 효력이 인정되지 않을 수 있습니다."
    return ""


def record_leave_promotion_notices(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    try:
        stage = int(payload.get("stage") or 1)
    except (TypeError, ValueError) as exc:
        raise ValueError("촉진 단계는 1 또는 2여야 합니다.") from exc
    if stage not in {1, 2}:
        raise ValueError("촉진 단계는 1 또는 2여야 합니다.")
    ref_year = int(payload.get("refYear") or _kst_now().year)
    emp_ids = [str(x).strip().upper() for x in (payload.get("empIds") or []) if str(x).strip()]
    if not emp_ids:
        raise ValueError("통보할 직원을 한 명 이상 선택하세요.")

    used: dict[str, float] = {}
    for lv in (
        db.query(ErpLeaveRequest)
        .filter(ErpLeaveRequest.start_date.like(f"{ref_year:04d}-%"), ErpLeaveRequest.state == "APPROVED")
        .all()
    ):
        if lv.leave_type in {"ANNUAL", "HALF_AM", "HALF_PM"}:
            used[lv.emp_id] = used.get(lv.emp_id, 0.0) + float(lv.days or 0.0)

    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    note = str(payload.get("note") or "").strip()[:230]
    timing_warning = _promotion_timing_warning(stage, ref_year, _kst_now().date())
    for emp_id in emp_ids:
        emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
        if not emp:
            skipped.append({"empId": emp_id, "reason": "직원을 찾을 수 없습니다."})
            continue
        existing = {
            int(n.stage)
            for n in db.query(ErpLeavePromotionNotice)
            .filter(ErpLeavePromotionNotice.emp_id == emp_id, ErpLeavePromotionNotice.ref_year == ref_year)
            .all()
        }
        if stage in existing:
            skipped.append({"empId": emp_id, "reason": f"{stage}차 통보가 이미 기록돼 있습니다."})
            continue
        if stage == 2 and 1 not in existing:
            skipped.append({"empId": emp_id, "reason": "1차 통보 기록이 없어 2차 통보를 남길 수 없습니다."})
            continue
        remain = max(0.0, round(calc_legal_annual_leave(emp.hire_date, ref_year) - used.get(emp_id, 0.0), 1))
        if remain <= 0:
            skipped.append({"empId": emp_id, "reason": "잔여 연차가 없습니다."})
            continue
        row = ErpLeavePromotionNotice(
            id=str(uuid4()),
            notice_no=next_doc_no(db, ErpLeavePromotionNotice, ErpLeavePromotionNotice.notice_no, "LPN", year=ref_year),
            emp_id=emp_id,
            emp_name=emp.name,
            ref_year=ref_year,
            stage=stage,
            remaining_days=remain,
            note=(note + (" [기한 밖 기록]" if timing_warning else ""))[:250],
            notified_by=actor.email,
        )
        db.add(row)
        db.flush()
        created.append(
            {
                "noticeNo": row.notice_no,
                "empId": emp_id,
                "empName": emp.name,
                "stage": stage,
                "remainingDays": remain,
            }
        )
    db.commit()
    return {
        "created": created,
        "skipped": skipped,
        "timingWarning": timing_warning,
        "schedule": leave_promotion_schedule(ref_year),
    }


# ==================== 알림센터 연계 ====================


def build_hr_time_notifications(
    db: Session,
    user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
    include_leaves: bool = True,
) -> list[dict[str, Any]]:
    """주 52시간 경보와 결재 대기 휴가·연장근로를 통합 알림센터 형식으로 돌려준다."""
    ov = get_hr_time_52h_overview(
        db, user, is_admin=is_admin, can_hr_admin=can_hr_admin, can_hr_team=can_hr_team
    )
    is_mgr = is_admin or can_hr_admin
    can_decide = is_mgr or can_hr_team
    my_emp_id = ov["myEmpId"]
    action = {"tab": "hr", "subTab": "ATTEND", "entityId": ov["weekStart"]}
    items: list[dict[str, Any]] = []
    for e in ov["employees"]:
        if e["riskLevel"] not in {"VIOLATION", "CRITICAL", "WARNING"}:
            continue
        crit = e["riskLevel"] in {"VIOLATION", "CRITICAL"}
        viol = e["riskLevel"] == "VIOLATION"
        items.append(
            {
                "id": f"notif-52h-{e['empId']}-{ov['weekStart']}",
                "category": "HR",
                "categoryLabel": "주 52시간",
                "severity": "error" if crit else "warning",
                "docCode": e["empId"],
                "title": f"{e['empName']} 이번 주 {e['weekTotalHours']}시간 ({'52시간 초과 위반' if viol else ('한도 임박' if crit else '경고')})",
                "detail": f"{ov['weekStart']} ~ {ov['weekEnd']} · 남은 시간 {e['remaining52h']}h · {e['deptName']}",
                "badge": f"{e['weekTotalHours']}h",
                "action": action,
            }
        )
    if is_mgr and ov["promotionList"]:
        sch = ov["promotionSchedule"]
        need1 = [p for p in ov["promotionList"] if int(p.get("lastNoticeStage") or 0) < 1]
        need2 = [p for p in ov["promotionList"] if int(p.get("lastNoticeStage") or 0) == 1]
        promo_action = {"tab": "hr", "subTab": "ATTEND", "entityId": "PROMOTION"}
        if sch["phase"] == "STAGE1_WINDOW" and need1:
            items.append(
                {
                    "id": f"notif-lpn1-{sch['refYear']}",
                    "category": "HR",
                    "categoryLabel": "연차사용촉진",
                    "severity": "warning",
                    "docCode": f"LPN-{sch['refYear']}",
                    "title": f"연차촉진 1차 통보 기한 {sch['stage1End']} · 미통보 {len(need1)}명",
                    "detail": ", ".join(p["empName"] for p in need1[:5]),
                    "badge": "법정기한",
                    "action": promo_action,
                }
            )
        if sch["phase"] == "STAGE2_WINDOW" and need2:
            items.append(
                {
                    "id": f"notif-lpn2-{sch['refYear']}",
                    "category": "HR",
                    "categoryLabel": "연차사용촉진",
                    "severity": "warning",
                    "docCode": f"LPN-{sch['refYear']}",
                    "title": f"연차촉진 2차 통보 기한 {sch['stage2Deadline']} · 대상 {len(need2)}명",
                    "detail": ", ".join(p["empName"] for p in need2[:5]),
                    "badge": "법정기한",
                    "action": promo_action,
                }
            )
    if not can_decide:
        return items
    for r in ov["overtimeRequests"]:
        if r["state"] != "PENDING" or (not is_mgr and r["empId"] == my_emp_id):
            continue
        items.append(
            {
                "id": f"notif-otr-{r['id']}",
                "category": "HR",
                "categoryLabel": "연장근로 결재",
                "severity": "info",
                "docCode": r["requestNo"],
                "title": f"{r['empName']} {r['otTypeLabel']} {r['hours']}h 승인 대기 ({r['workDate']})",
                "detail": r["reason"] or "-",
                "badge": "결재대기",
                "action": action,
            }
        )
    if include_leaves:
        for lv in ov["leaves"]:
            if lv["state"] != "PENDING" or (not is_mgr and lv["empId"] == my_emp_id):
                continue
            items.append(
                {
                    "id": f"notif-hrleave-{lv['id']}",
                    "category": "HR",
                    "categoryLabel": "휴가 결재",
                    "severity": "info",
                    "docCode": lv["requestNo"],
                    "title": f"{lv['empName']} 휴가 신청 대기 ({lv['startDate']})",
                    "detail": f"{lv['leaveType']} · {lv['days']:g}일",
                    "badge": "결재대기",
                    "action": action,
                }
            )
    return items
