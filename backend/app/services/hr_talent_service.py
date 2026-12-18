"""Sprint 7-5: 경량 성과평가(보너스 추천 연계) · 법정의무교육 · 자격증 만료 관리.

범위 규칙은 Sprint 7-3 근태와 같다.
- hr_admin 또는 관리자: 전사(ADMIN_ALL)
- hr_team: 본인 부서·하위 부서·피보고자(TEAM_SCOPE)
- hr_self: 본인(SELF_ONLY)
본인 평가에 팀장 평가나 승인을 직접 입력할 수 없다.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import ErpDepartment, ErpHrEvaluation, ErpHrTraining, MasterEmployee, User
from app.services.erp_crud_service import next_doc_no
from app.services.hr_profile_doc_service import _collect_team_emp_ids, _resolve_my_employee

KST = timezone(timedelta(hours=9))

GRADES = ("S", "A", "B", "C", "D")
GRADE_WEIGHTS: dict[str, float] = {"S": 1.5, "A": 1.2, "B": 1.0, "C": 0.8, "D": 0.5}
GRADE_LABELS: dict[str, str] = {"S": "탁월", "A": "우수", "B": "보통(기대 충족)", "C": "미흡", "D": "부진"}

STATUTORY_COURSES: list[tuple[str, str, str]] = [
    ("SAFETY", "산업안전보건교육", "산업안전보건법 제29조"),
    ("HARASSMENT", "직장 내 성희롱 예방교육", "남녀고용평등법 제13조"),
    ("DISABILITY", "직장 내 장애인 인식개선교육", "장애인고용촉진법 제5조의2"),
    ("PRIVACY", "개인정보보호교육", "개인정보보호법 제28조"),
    ("PENSION", "퇴직연금 교육", "근로자퇴직급여보장법 제32조"),
]
STATUTORY_CODES = {c for c, _, _ in STATUTORY_COURSES}
CERT_ALERT_DAYS = 30

_PERIOD_RE = re.compile(r"^\d{4}(-H[12])?$")


def _kst_today() -> date:
    return datetime.now(KST).date()


def _parse_date(raw: str) -> date | None:
    try:
        return date.fromisoformat(str(raw or "")[:10])
    except ValueError:
        return None


def _scope(
    db: Session, user: User, is_admin: bool, can_hr_admin: bool, can_hr_team: bool
) -> tuple[str, set[str], str]:
    me = _resolve_my_employee(db, user)
    my_id = me.emp_id if me else ""
    active_ids = {e.emp_id for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all()}
    if is_admin or can_hr_admin:
        return "ADMIN_ALL", active_ids, my_id
    if can_hr_team:
        return "TEAM_SCOPE", _collect_team_emp_ids(db, user) & active_ids, my_id
    return "SELF_ONLY", ({my_id} & active_ids) if my_id else set(), my_id


def _dept_names(db: Session) -> dict[str, str]:
    return {d.id: d.name for d in db.query(ErpDepartment).all()}


# ==================== 성과평가 ====================


def _serialize_eval(r: ErpHrEvaluation) -> dict[str, Any]:
    return {
        "id": r.id,
        "evalNo": r.eval_no,
        "period": r.period,
        "empId": r.emp_id,
        "empName": r.emp_name,
        "goals": list(r.goals or []),
        "selfGrade": r.self_grade,
        "selfComment": r.self_comment,
        "leadGrade": r.lead_grade,
        "leadComment": r.lead_comment,
        "leadBy": r.lead_by,
        "finalGrade": r.final_grade,
        "state": r.state,
        "approvedBy": r.approved_by,
        "updatedAt": r.updated_at.isoformat() if r.updated_at else "",
    }


def _check_period(period: str) -> str:
    p = str(period or "").strip().upper()
    if not _PERIOD_RE.match(p):
        raise ValueError("평가 기간은 2026-H1, 2026-H2 또는 2026 형식으로 입력하세요.")
    return p


def _check_grade(grade: str) -> str:
    g = str(grade or "").strip().upper()
    if g not in GRADES:
        raise ValueError("평가 등급은 S, A, B, C, D 중 하나여야 합니다.")
    return g


def _normalize_goals(goals: Any) -> list[dict[str, Any]]:
    if not isinstance(goals, list) or not (1 <= len(goals) <= 5):
        raise ValueError("목표는 1개 이상 5개 이하로 입력하세요.")
    out: list[dict[str, Any]] = []
    for g in goals:
        title = str((g or {}).get("title") or "").strip()
        if not title:
            raise ValueError("목표 제목을 입력하세요.")
        try:
            weight = int((g or {}).get("weight") or 0)
        except (TypeError, ValueError) as exc:
            raise ValueError("목표 가중치는 숫자로 입력하세요.") from exc
        if weight < 5 or weight > 100:
            raise ValueError("목표별 가중치는 5~100% 사이여야 합니다.")
        out.append({"title": title[:120], "weight": weight})
    if sum(g["weight"] for g in out) != 100:
        raise ValueError("목표 가중치 합계가 100%가 되어야 합니다.")
    return out


def list_evaluations(
    db: Session,
    user: User,
    period: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    today = _kst_today()
    p = _check_period(period) if period else f"{today.year}-H{1 if today.month <= 6 else 2}"
    scope_mode, vis, my_id = _scope(db, user, is_admin, can_hr_admin, can_hr_team)
    rows = (
        db.query(ErpHrEvaluation)
        .filter(ErpHrEvaluation.period == p)
        .order_by(ErpHrEvaluation.emp_id.asc())
        .all()
    )
    rows = [r for r in rows if r.emp_id in vis]
    have = {r.emp_id for r in rows}
    depts = _dept_names(db)
    emps = {e.emp_id: e for e in db.query(MasterEmployee).all()}
    not_started = [
        {"empId": eid, "empName": emps[eid].name, "deptName": depts.get(emps[eid].dept_id or "", "미배정")}
        for eid in sorted(vis - have)
        if eid in emps
    ]
    dist = {g: 0 for g in GRADES}
    for r in rows:
        if r.final_grade in dist:
            dist[r.final_grade] += 1
    out = []
    for r in rows:
        d = _serialize_eval(r)
        e = emps.get(r.emp_id)
        d["deptName"] = depts.get(e.dept_id or "", "미배정") if e else "미배정"
        d["isMine"] = bool(my_id) and r.emp_id == my_id
        out.append(d)
    return {
        "scopeMode": scope_mode,
        "period": p,
        "myEmpId": my_id,
        "gradeLabels": GRADE_LABELS,
        "gradeWeights": GRADE_WEIGHTS,
        "evaluations": out,
        "notStarted": not_started,
        "kpis": {
            "targetCount": len(vis),
            "startedCount": len(rows),
            "selfDoneCount": sum(1 for r in rows if r.self_grade),
            "awaitingLeadCount": sum(1 for r in rows if r.state == "SELF_DONE"),
            "awaitingApprovalCount": sum(1 for r in rows if r.state == "LEAD_DONE"),
            "approvedCount": sum(1 for r in rows if r.state == "APPROVED"),
        },
        "gradeDistribution": dist,
    }


def save_evaluation_goals(
    db: Session,
    user: User,
    emp_id: str,
    period: str,
    goals: Any,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    p = _check_period(period)
    _, vis, my_id = _scope(db, user, is_admin, can_hr_admin, can_hr_team)
    target = str(emp_id or my_id).strip().upper()
    if not target or target not in vis:
        raise PermissionError("이 임직원의 평가 목표를 등록할 권한이 없습니다.")
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == target).first()
    if not emp:
        raise ValueError("임직원을 찾을 수 없습니다.")
    clean = _normalize_goals(goals)
    row = (
        db.query(ErpHrEvaluation)
        .filter(ErpHrEvaluation.period == p, ErpHrEvaluation.emp_id == target)
        .first()
    )
    now = datetime.now(timezone.utc)
    if row:
        if row.state not in ("GOALS", "SELF_DONE"):
            raise ValueError("팀장 평가가 끝난 평가는 목표를 바꿀 수 없습니다.")
        row.goals = clean
        row.updated_at = now
    else:
        row = ErpHrEvaluation(
            id=str(uuid4()),
            eval_no=next_doc_no(db, ErpHrEvaluation, ErpHrEvaluation.eval_no, "EVL"),
            period=p,
            emp_id=target,
            emp_name=emp.name,
            goals=clean,
            state="GOALS",
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return {"evaluation": _serialize_eval(row)}


def _get_eval(db: Session, eval_id: str) -> ErpHrEvaluation:
    row = db.query(ErpHrEvaluation).filter(ErpHrEvaluation.id == eval_id).first()
    if not row:
        raise ValueError("평가를 찾을 수 없습니다.")
    return row


def submit_self_evaluation(db: Session, user: User, eval_id: str, grade: str, comment: str = "") -> dict[str, Any]:
    row = _get_eval(db, eval_id)
    me = _resolve_my_employee(db, user)
    if not me or me.emp_id != row.emp_id:
        raise PermissionError("자기평가는 본인만 입력할 수 있습니다.")
    if row.state not in ("GOALS", "SELF_DONE"):
        raise ValueError("팀장 평가가 끝난 뒤에는 자기평가를 바꿀 수 없습니다.")
    row.self_grade = _check_grade(grade)
    row.self_comment = str(comment or "").strip()[:1000]
    row.state = "SELF_DONE"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"evaluation": _serialize_eval(row)}


def submit_lead_evaluation(
    db: Session,
    user: User,
    eval_id: str,
    grade: str,
    comment: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    row = _get_eval(db, eval_id)
    if not (is_admin or can_hr_admin or can_hr_team):
        raise PermissionError("팀장 평가는 팀장·HR 관리자만 입력할 수 있습니다.")
    _, vis, my_id = _scope(db, user, is_admin, can_hr_admin, can_hr_team)
    if my_id and row.emp_id == my_id:
        raise PermissionError("본인 평가에는 팀장 평가를 입력할 수 없습니다.")
    if row.emp_id not in vis:
        raise PermissionError("소속 팀 범위 밖의 임직원은 평가할 수 없습니다.")
    if row.state == "APPROVED":
        raise ValueError("승인이 끝난 평가는 바꿀 수 없습니다.")
    row.lead_grade = _check_grade(grade)
    row.lead_comment = str(comment or "").strip()[:1000]
    row.lead_by = user.name or user.email
    row.state = "LEAD_DONE"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"evaluation": _serialize_eval(row)}


def approve_evaluation(
    db: Session,
    user: User,
    eval_id: str,
    final_grade: str = "",
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    if not (is_admin or can_hr_admin):
        raise PermissionError("최종 등급 승인은 HR 관리자만 할 수 있습니다.")
    row = _get_eval(db, eval_id)
    me = _resolve_my_employee(db, user)
    if me and me.emp_id == row.emp_id:
        raise PermissionError("본인 평가는 직접 승인할 수 없습니다.")
    if not row.lead_grade:
        raise ValueError("팀장 평가가 끝난 뒤에 승인할 수 있습니다.")
    row.final_grade = _check_grade(final_grade) if final_grade else row.lead_grade
    row.state = "APPROVED"
    row.approved_by = user.name or user.email
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"evaluation": _serialize_eval(row)}


def get_bonus_recommendation(db: Session, period: str, pool_krw: int) -> dict[str, Any]:
    """승인 등급 가중치 × 기본급 비율로 보너스 재원을 나눈다. 1,000원 미만은 절사한다."""
    p = _check_period(period)
    pool = int(pool_krw or 0)
    if pool < 0 or pool > 10_000_000_000:
        raise ValueError("보너스 재원은 0원 이상 100억 원 이하로 입력하세요.")
    emps = {e.emp_id: e for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all()}
    approved = [
        r
        for r in db.query(ErpHrEvaluation)
        .filter(ErpHrEvaluation.period == p, ErpHrEvaluation.state == "APPROVED")
        .order_by(ErpHrEvaluation.emp_id.asc())
        .all()
        if r.emp_id in emps and r.final_grade in GRADE_WEIGHTS
    ]
    scores = {r.emp_id: GRADE_WEIGHTS[r.final_grade] * int(emps[r.emp_id].base_salary or 0) for r in approved}
    total_score = sum(scores.values())
    rows = []
    for r in approved:
        e = emps[r.emp_id]
        rec = int(pool * scores[r.emp_id] / total_score // 1000 * 1000) if total_score > 0 else 0
        rows.append(
            {
                "empId": r.emp_id,
                "empName": e.name,
                "grade": r.final_grade,
                "weight": GRADE_WEIGHTS[r.final_grade],
                "baseSalaryKrw": int(e.base_salary or 0),
                "recommendedKrw": rec,
                "currentCustomBonusKrw": int(e.custom_bonus or 0),
            }
        )
    allocated = sum(x["recommendedKrw"] for x in rows)
    excluded = sorted(set(emps) - {r.emp_id for r in approved})
    return {
        "period": p,
        "poolKrw": pool,
        "allocatedKrw": allocated,
        "unallocatedKrw": pool - allocated,
        "rows": rows,
        "excludedEmployees": [{"empId": eid, "empName": emps[eid].name} for eid in excluded],
        "basis": "승인 등급 가중치(S 1.5 · A 1.2 · B 1.0 · C 0.8 · D 0.5) × 기본급 비율, 1,000원 미만 절사",
    }


def apply_bonus_recommendation(db: Session, period: str, pool_krw: int) -> dict[str, Any]:
    """추천액을 급여·보너스의 개별 보너스(INDIVIDUAL 모드) 금액으로 반영한다. 미평가자는 바꾸지 않는다."""
    rec = get_bonus_recommendation(db, period, pool_krw)
    if not rec["rows"]:
        raise ValueError("승인된 평가가 없어 반영할 추천액이 없습니다.")
    by_id = {r["empId"]: r["recommendedKrw"] for r in rec["rows"]}
    for e in db.query(MasterEmployee).filter(MasterEmployee.emp_id.in_(list(by_id))).all():
        e.custom_bonus = by_id[e.emp_id]
    db.commit()
    return {**rec, "appliedCount": len(by_id)}


# ==================== 법정의무교육 · 자격증 ====================


def _serialize_training(t: ErpHrTraining, today: date) -> dict[str, Any]:
    status = "DONE"
    days_left = None
    if t.kind == "CERT":
        exp = _parse_date(t.expiry_date)
        days_left = (exp - today).days if exp else None
        if days_left is None:
            status = "VALID"
        elif days_left < 0:
            status = "EXPIRED"
        elif days_left <= CERT_ALERT_DAYS:
            status = "DUE_SOON"
        else:
            status = "VALID"
    return {
        "id": t.id,
        "empId": t.emp_id,
        "empName": t.emp_name,
        "kind": t.kind,
        "courseCode": t.course_code,
        "title": t.title,
        "completedDate": t.completed_date,
        "expiryDate": t.expiry_date,
        "evidenceNote": t.evidence_note,
        "createdBy": t.created_by,
        "status": status,
        "daysLeft": days_left,
    }


def list_trainings(
    db: Session,
    user: User,
    ref_year: int | None = None,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
    today: date | None = None,
) -> dict[str, Any]:
    today = today or _kst_today()
    year = int(ref_year or today.year)
    scope_mode, vis, my_id = _scope(db, user, is_admin, can_hr_admin, can_hr_team)
    emps = {
        e.emp_id: e
        for e in db.query(MasterEmployee).order_by(MasterEmployee.emp_id.asc()).all()
        if e.emp_id in vis
    }
    depts = _dept_names(db)
    all_rows = [
        t
        for t in db.query(ErpHrTraining).order_by(ErpHrTraining.completed_date.desc()).all()
        if t.emp_id in emps
    ]
    matrix = []
    missing = 0
    for eid, e in emps.items():
        courses: dict[str, Any] = {}
        for code, _, _ in STATUTORY_COURSES:
            hit = next(
                (
                    t
                    for t in all_rows
                    if t.emp_id == eid and t.kind == "STATUTORY" and t.course_code == code and t.completed_date[:4] == str(year)
                ),
                None,
            )
            courses[code] = {"done": bool(hit), "completedDate": hit.completed_date if hit else "", "id": hit.id if hit else ""}
            if not hit:
                missing += 1
        matrix.append(
            {
                "empId": eid,
                "empName": e.name,
                "deptName": depts.get(e.dept_id or "", "미배정"),
                "courses": courses,
                "doneCount": sum(1 for c in courses.values() if c["done"]),
            }
        )
    certs = [_serialize_training(t, today) for t in all_rows if t.kind == "CERT"]
    certs.sort(key=lambda c: (c["daysLeft"] is None, c["daysLeft"] if c["daysLeft"] is not None else 0))
    required = len(emps) * len(STATUTORY_COURSES)
    return {
        "scopeMode": scope_mode,
        "refYear": year,
        "myEmpId": my_id,
        "courses": [{"code": c, "title": t, "basis": b} for c, t, b in STATUTORY_COURSES],
        "statutoryMatrix": matrix,
        "certificates": certs,
        "kpis": {
            "employeeCount": len(emps),
            "statutoryCompletionPct": round((required - missing) / required * 100, 1) if required else 0.0,
            "statutoryMissingCount": missing,
            "fullyDoneEmployeeCount": sum(1 for m in matrix if m["doneCount"] == len(STATUTORY_COURSES)),
            "certDueSoonCount": sum(1 for c in certs if c["status"] == "DUE_SOON"),
            "certExpiredCount": sum(1 for c in certs if c["status"] == "EXPIRED"),
        },
    }


def add_training(
    db: Session,
    user: User,
    payload: dict[str, Any],
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    me = _resolve_my_employee(db, user)
    target = str(payload.get("empId") or (me.emp_id if me else "")).strip().upper()
    if not (is_admin or can_hr_admin) and (not me or target != me.emp_id):
        raise PermissionError("본인 교육·자격 이력만 등록할 수 있습니다.")
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == target).first()
    if not emp:
        raise ValueError("임직원을 찾을 수 없습니다.")
    kind = str(payload.get("kind") or "STATUTORY").strip().upper()
    if kind not in ("STATUTORY", "CERT"):
        raise ValueError("구분은 STATUTORY(법정교육) 또는 CERT(자격증)여야 합니다.")
    completed = str(payload.get("completedDate") or "").strip()[:10]
    expiry = str(payload.get("expiryDate") or "").strip()[:10]
    if completed and not _parse_date(completed):
        raise ValueError("이수·취득일 형식이 올바르지 않습니다.")
    if expiry and not _parse_date(expiry):
        raise ValueError("만료일 형식이 올바르지 않습니다.")
    if kind == "STATUTORY":
        code = str(payload.get("courseCode") or "").strip().upper()
        if code not in STATUTORY_CODES:
            raise ValueError("법정의무교육 과정을 선택하세요.")
        if not completed:
            raise ValueError("이수일을 입력하세요.")
        title = next(t for c, t, _ in STATUTORY_COURSES if c == code)
    else:
        code = str(payload.get("courseCode") or "CERT").strip().upper()[:32]
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("자격증 이름을 입력하세요.")
        if not expiry:
            raise ValueError("자격증 만료일을 입력하세요.")
        if completed and expiry < completed:
            raise ValueError("만료일이 취득일보다 빠를 수 없습니다.")
    row = ErpHrTraining(
        id=str(uuid4()),
        emp_id=emp.emp_id,
        emp_name=emp.name,
        kind=kind,
        course_code=code,
        title=title[:160],
        completed_date=completed,
        expiry_date=expiry,
        evidence_note=str(payload.get("evidenceNote") or "").strip()[:300],
        created_by=user.name or user.email,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"training": _serialize_training(row, _kst_today())}


def delete_training(db: Session, user: User, training_id: str, is_admin: bool = False, can_hr_admin: bool = False) -> dict[str, Any]:
    row = db.query(ErpHrTraining).filter(ErpHrTraining.id == training_id).first()
    if not row:
        raise ValueError("교육·자격 기록을 찾을 수 없습니다.")
    me = _resolve_my_employee(db, user)
    if not (is_admin or can_hr_admin) and (not me or me.emp_id != row.emp_id):
        raise PermissionError("본인 기록만 삭제할 수 있습니다.")
    out = _serialize_training(row, _kst_today())
    db.delete(row)
    db.commit()
    return {"deleted": out}


# ==================== 알림센터 ====================


def build_hr_talent_notifications(
    db: Session,
    user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
    today: date | None = None,
) -> list[dict[str, Any]]:
    today = today or _kst_today()
    action = {"tab": "hr", "subTab": "TALENT", "entityId": "TALENT"}
    tr = list_trainings(db, user, today.year, is_admin, can_hr_admin, can_hr_team, today=today)
    items: list[dict[str, Any]] = []
    for c in tr["certificates"]:
        if c["status"] not in ("DUE_SOON", "EXPIRED"):
            continue
        expired = c["status"] == "EXPIRED"
        items.append(
            {
                "id": f"notif-cert-{c['id']}",
                "category": "HR",
                "categoryLabel": "자격증 만료",
                "severity": "error" if expired else "warning",
                "docCode": c["empId"],
                "title": f"{c['empName']} {c['title']} {'만료' if expired else '만료 임박'}",
                "detail": f"만료일 {c['expiryDate']}",
                "badge": "만료" if expired else f"D-{c['daysLeft']}",
                "action": action,
            }
        )
    is_mgr = is_admin or can_hr_admin
    if is_mgr and today.month >= 10 and tr["kpis"]["statutoryMissingCount"] > 0:
        items.append(
            {
                "id": f"notif-statutory-{today.year}",
                "category": "HR",
                "categoryLabel": "법정의무교육",
                "severity": "warning",
                "docCode": str(today.year),
                "title": f"{today.year}년 법정의무교육 미이수 {tr['kpis']['statutoryMissingCount']}건",
                "detail": f"이수율 {tr['kpis']['statutoryCompletionPct']}% · 연내 이수 필요",
                "badge": "연내",
                "action": action,
            }
        )
    if is_mgr or can_hr_team:
        ev = list_evaluations(db, user, "", is_admin, can_hr_admin, can_hr_team)
        lead_wait = [e for e in ev["evaluations"] if e["state"] == "SELF_DONE" and not e["isMine"]]
        if lead_wait:
            items.append(
                {
                    "id": f"notif-eval-lead-{ev['period']}",
                    "category": "HR",
                    "categoryLabel": "성과평가",
                    "severity": "info",
                    "docCode": ev["period"],
                    "title": f"팀장 평가 대기 {len(lead_wait)}건",
                    "detail": ", ".join(e["empName"] for e in lead_wait[:4]),
                    "badge": "평가대기",
                    "action": action,
                }
            )
        appr_wait = [e for e in ev["evaluations"] if e["state"] == "LEAD_DONE" and not e["isMine"]]
        if is_mgr and appr_wait:
            items.append(
                {
                    "id": f"notif-eval-approve-{ev['period']}",
                    "category": "HR",
                    "categoryLabel": "성과평가",
                    "severity": "info",
                    "docCode": ev["period"],
                    "title": f"최종 등급 승인 대기 {len(appr_wait)}건",
                    "detail": ", ".join(e["empName"] for e in appr_wait[:4]),
                    "badge": "승인대기",
                    "action": action,
                }
            )
    return items
