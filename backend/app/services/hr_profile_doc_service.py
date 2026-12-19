"""Sprint 7-2 Service: Core HR Profile Card, Account Mapping, Appointment Timeline & Electronic Certificates/Contracts."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ErpDepartment,
    ErpHrAppointment,
    ErpHrDocument,
    ErpJobRole,
    MasterEmployee,
    User,
)
from app.services.erp_crud_service import next_doc_no
from app.services.hr_org_role_service import ensure_default_job_roles_and_departments


_APP_TYPES = {"HIRE", "TRANSFER", "PROMOTION", "SALARY", "LEAVE_ABS", "RETURN", "RESIGN"}
_DOC_TYPES = {
    "EMPLOYMENT_CERT": "재직증명서",
    "CAREER_CERT": "경력증명서",
    "LABOR_CONTRACT": "표준근로계약서",
    "SALARY_CONTRACT": "연봉근로계약서",
}
_CERT_DOC_TYPES = {"EMPLOYMENT_CERT", "CAREER_CERT"}


def _resolve_my_employee(db: Session, user: User) -> MasterEmployee | None:
    em = (user.email or "").strip().lower()
    all_emps = db.query(MasterEmployee).order_by(MasterEmployee.emp_id.asc()).all()
    if em:
        hit = next((e for e in all_emps if (e.email or "").strip().lower() == em), None)
        if hit:
            return hit
    # 이름은 사용자가 프로필에서 바꿀 수 있어 본인 확인에 쓰지 않는다 (이메일로만 연결)
    return None


def _is_own_employee(emp: MasterEmployee, user: User) -> bool:
    em = (user.email or "").strip().lower()
    if em and (emp.email or "").strip().lower() == em:
        return True
    return False


def _collect_team_emp_ids(db: Session, user: User) -> set[str]:
    me = _resolve_my_employee(db, user)
    if not me:
        return set()
    depts = db.query(ErpDepartment).filter(ErpDepartment.is_active.is_(True)).all()
    roots = {d.id for d in depts if d.manager_emp_id == me.emp_id}
    if me.dept_id:
        roots.add(me.dept_id)
    expanded = set(roots)
    changed = True
    while changed:
        changed = False
        for d in depts:
            if d.parent_id in expanded and d.id not in expanded:
                expanded.add(d.id)
                changed = True
    out = {me.emp_id}
    for e in db.query(MasterEmployee).all():
        if e.manager_emp_id == me.emp_id or (e.dept_id and e.dept_id in expanded):
            out.add(e.emp_id)
    return out


def _serialize_appointment(a: ErpHrAppointment, include_salary: bool = True) -> dict[str, Any]:
    return {
        "id": a.id,
        "appNo": a.app_no,
        "empId": a.emp_id,
        "empName": a.emp_name,
        "appType": a.app_type,
        "effectiveDate": a.effective_date,
        "fromDeptId": a.from_dept_id,
        "fromDeptName": a.from_dept_name,
        "toDeptId": a.to_dept_id,
        "toDeptName": a.to_dept_name,
        "fromRoleId": a.from_role_id,
        "fromRoleName": a.from_role_name,
        "toRoleId": a.to_role_id,
        "toRoleName": a.to_role_name,
        "fromJobGrade": a.from_job_grade,
        "toJobGrade": a.to_job_grade,
        "prevSalaryKrw": int(a.prev_salary_krw or 0) if include_salary else None,
        "newSalaryKrw": int(a.new_salary_krw or 0) if include_salary else None,
        "reason": a.reason,
        "syncUserRole": bool(a.sync_user_role),
        "createdBy": a.created_by,
        "createdAt": a.created_at.isoformat() if a.created_at else "",
    }


def _serialize_hr_document(d: ErpHrDocument) -> dict[str, Any]:
    return {
        "id": d.id,
        "docNo": d.doc_no,
        "docType": d.doc_type,
        "docTypeLabel": _DOC_TYPES.get(d.doc_type, d.doc_type),
        "title": d.title,
        "empId": d.emp_id,
        "empName": d.emp_name,
        "empEmail": d.emp_email,
        "deptName": d.dept_name,
        "roleName": d.role_name,
        "jobGrade": d.job_grade,
        "purpose": d.purpose,
        "issuedDate": d.issued_date,
        "state": d.state,
        "body": dict(d.body_json or {}),
        "signedAt": d.signed_at,
        "signedByEmail": d.signed_by_email,
        "signatureHash": d.signature_hash,
        "issuedBy": d.issued_by,
        "createdAt": d.created_at.isoformat() if d.created_at else "",
    }


def _serialize_profile_card(
    db: Session,
    emp: MasterEmployee,
    include_salary: bool = False,
) -> dict[str, Any]:
    dept = db.query(ErpDepartment).filter(ErpDepartment.id == emp.dept_id).first() if emp.dept_id else None
    role = db.query(ErpJobRole).filter(ErpJobRole.id == emp.role_id).first() if emp.role_id else None
    mgr = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp.manager_emp_id).first() if emp.manager_emp_id else None
    linked_user = (
        db.query(User).filter(User.email == emp.email.strip().lower()).first()
        if (emp.email or "").strip()
        else None
    )
    out: dict[str, Any] = {
        "empId": emp.emp_id,
        "name": emp.name,
        "email": emp.email or "",
        "deptId": emp.dept_id or "",
        "deptName": dept.name if dept else "미배정",
        "roleId": emp.role_id or "",
        "roleName": role.name if role else emp.employment_type,
        "jobGrade": emp.job_grade or "",
        "managerEmpId": emp.manager_emp_id or "",
        "managerName": mgr.name if mgr else "",
        "workScheduleType": getattr(emp, "work_schedule_type", "STANDARD_9_18") or "STANDARD_9_18",
        "phone": getattr(emp, "phone", "") or "",
        "emergencyContact": getattr(emp, "emergency_contact", "") or "",
        "bankName": getattr(emp, "bank_name", "") or "",
        "bankAccountMasked": getattr(emp, "bank_account_masked", "") or "",
        "employmentType": emp.employment_type,
        "rawType": emp.raw_type,
        "hireDate": emp.hire_date or "",
        "resignDate": emp.resign_date or "",
        "status": emp.status or "ACTIVE",
        "linkedUser": (
            {"id": linked_user.id, "email": linked_user.email, "role": linked_user.role}
            if linked_user
            else None
        ),
    }
    if include_salary:
        out["baseSalary"] = int(emp.base_salary or 0)
        out["nonTaxMeal"] = int(emp.non_tax_meal or 0)
        out["nonTaxCar"] = int(emp.non_tax_car or 0)
        out["nonTaxChildcare"] = int(emp.non_tax_childcare or 0)
        out["nonTaxResearch"] = int(emp.non_tax_research or 0)
    return out


def _sync_linked_user_role(db: Session, emp: MasterEmployee, role_obj: ErpJobRole | None) -> None:
    if not role_obj or not (emp.email or "").strip():
        return
    u = db.query(User).filter(User.email == emp.email.strip().lower()).first()
    if not u:
        return
    if u.role == "대표자" and role_obj.name != "대표자":
        return
    u.role = role_obj.name
    u.role_id = role_obj.id


def get_employee_hr_profile(
    db: Session,
    emp_id: str,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id.strip().upper()).first()
    if not emp:
        raise ValueError(f"직원({emp_id})을 찾을 수 없습니다.")
    is_mgr = is_admin or can_hr_admin
    is_self = _is_own_employee(emp, current_user)
    if not is_mgr and not is_self:
        if can_hr_team and emp.emp_id in _collect_team_emp_ids(db, current_user):
            pass
        else:
            raise PermissionError("본인 또는 소속 팀원의 인사기록카드만 열람할 수 있습니다.")

    include_salary = is_mgr or is_self
    apps = (
        db.query(ErpHrAppointment)
        .filter(ErpHrAppointment.emp_id == emp.emp_id)
        .order_by(ErpHrAppointment.effective_date.desc(), ErpHrAppointment.created_at.desc())
        .limit(20)
        .all()
    )
    docs_q = db.query(ErpHrDocument).filter(ErpHrDocument.emp_id == emp.emp_id)
    if not is_mgr and not is_self:
        docs = []
    else:
        docs = docs_q.order_by(ErpHrDocument.issued_date.desc(), ErpHrDocument.created_at.desc()).limit(20).all()

    return {
        "profile": _serialize_profile_card(db, emp, include_salary=include_salary),
        "appointments": [_serialize_appointment(a, include_salary=include_salary) for a in apps],
        "documents": [_serialize_hr_document(d) for d in docs],
    }


def update_employee_hr_profile(
    db: Session,
    emp_id: str,
    payload: dict[str, Any],
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id.strip().upper()).first()
    if not emp:
        raise ValueError(f"직원({emp_id})을 찾을 수 없습니다.")
    is_mgr = is_admin or can_hr_admin
    is_self = _is_own_employee(emp, current_user)
    if not is_mgr and not is_self:
        raise PermissionError("본인의 인사 연락처·계좌 정보만 수정할 수 있습니다.")

    if "phone" in payload and payload["phone"] is not None:
        emp.phone = str(payload["phone"]).strip()[:40]
    if "emergencyContact" in payload and payload["emergencyContact"] is not None:
        emp.emergency_contact = str(payload["emergencyContact"]).strip()[:120]
    if "bankName" in payload and payload["bankName"] is not None:
        emp.bank_name = str(payload["bankName"]).strip()[:40]
    if "bankAccountMasked" in payload and payload["bankAccountMasked"] is not None:
        emp.bank_account_masked = str(payload["bankAccountMasked"]).strip()[:64]

    if is_mgr:
        if "email" in payload and payload["email"] is not None:
            em = str(payload["email"]).strip().lower()
            if em and "@" not in em:
                raise ValueError("올바른 이메일 주소를 입력하세요.")
            emp.email = em
        if "deptId" in payload and payload["deptId"] is not None:
            did = str(payload["deptId"]).strip()
            if did and not db.query(ErpDepartment).filter(ErpDepartment.id == did).first():
                raise ValueError("선택한 부서를 찾을 수 없습니다.")
            emp.dept_id = did
        if "jobGrade" in payload and payload["jobGrade"] is not None:
            emp.job_grade = str(payload["jobGrade"]).strip()[:40]
        if "managerEmpId" in payload and payload["managerEmpId"] is not None:
            mid = str(payload["managerEmpId"]).strip().upper()
            if mid == emp.emp_id:
                raise ValueError("직속 상급자로 본인을 지정할 수 없습니다.")
            emp.manager_emp_id = mid
        if "workScheduleType" in payload and payload["workScheduleType"] is not None:
            emp.work_schedule_type = str(payload["workScheduleType"]).strip()[:32] or "STANDARD_9_18"
        if "status" in payload and payload["status"] is not None:
            st = str(payload["status"]).strip().upper()
            if st in {"ACTIVE", "ON_LEAVE", "RESIGNED"}:
                emp.status = st
                if st == "RESIGNED":
                    _lock_account_of_resigned(db, emp)
        if "roleId" in payload and payload["roleId"] is not None:
            rid = str(payload["roleId"]).strip()
            role_obj = db.query(ErpJobRole).filter(ErpJobRole.id == rid).first() if rid else None
            if rid and not role_obj:
                raise ValueError("선택한 직무 역할을 찾을 수 없습니다.")
            emp.role_id = rid
            if role_obj and payload.get("syncUserRole", True):
                _sync_linked_user_role(db, emp, role_obj)

    db.commit()
    db.refresh(emp)
    return {"profile": _serialize_profile_card(db, emp, include_salary=True)}


def list_hr_appointments(
    db: Session,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
    emp_id: str = "",
) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    is_mgr = is_admin or can_hr_admin
    q = db.query(ErpHrAppointment)
    if emp_id.strip():
        q = q.filter(ErpHrAppointment.emp_id == emp_id.strip().upper())

    rows = q.order_by(ErpHrAppointment.effective_date.desc(), ErpHrAppointment.created_at.desc()).limit(100).all()
    if is_mgr:
        return {"appointments": [_serialize_appointment(a, include_salary=True) for a in rows]}

    me = _resolve_my_employee(db, current_user)
    my_emp_id = me.emp_id if me else ""
    if can_hr_team:
        team_ids = _collect_team_emp_ids(db, current_user)
        return {
            "appointments": [
                _serialize_appointment(a, include_salary=(a.emp_id == my_emp_id))
                for a in rows
                if a.emp_id in team_ids
            ]
        }
    return {
        "appointments": [
            _serialize_appointment(a, include_salary=True)
            for a in rows
            if my_emp_id and a.emp_id == my_emp_id
        ]
    }


def create_hr_appointment(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise ValueError(f"대상 직원({emp_id})을 찾을 수 없습니다.")

    app_type = str(payload.get("appType") or "TRANSFER").strip().upper()
    if app_type not in _APP_TYPES:
        raise ValueError("발령 구분이 올바르지 않습니다.")
    eff_date = str(payload.get("effectiveDate") or date.today().isoformat()).strip()[:10]
    try:
        date.fromisoformat(eff_date)
    except ValueError as exc:
        raise ValueError("발령일자는 YYYY-MM-DD 형식이어야 합니다.") from exc

    from_dept = db.query(ErpDepartment).filter(ErpDepartment.id == emp.dept_id).first() if emp.dept_id else None
    from_role = db.query(ErpJobRole).filter(ErpJobRole.id == emp.role_id).first() if emp.role_id else None

    to_dept_id = str(payload.get("toDeptId") or emp.dept_id or "").strip()
    to_dept = db.query(ErpDepartment).filter(ErpDepartment.id == to_dept_id).first() if to_dept_id else None
    if to_dept_id and not to_dept:
        raise ValueError("발령 대상 부서를 찾을 수 없습니다.")

    to_role_id = str(payload.get("toRoleId") or emp.role_id or "").strip()
    to_role = db.query(ErpJobRole).filter(ErpJobRole.id == to_role_id).first() if to_role_id else None
    if to_role_id and not to_role:
        raise ValueError("발령 대상 직무 역할을 찾을 수 없습니다.")

    to_grade = str(payload.get("toJobGrade") if payload.get("toJobGrade") is not None else emp.job_grade or "").strip()
    prev_sal = int(emp.base_salary or 0)
    raw_new_sal = payload.get("newSalaryKrw")
    new_sal = int(round(float(raw_new_sal))) if raw_new_sal not in (None, "", 0, "0") else prev_sal
    if new_sal < 0:
        raise ValueError("급여는 0 이상이어야 합니다.")

    sync_user_role = bool(payload.get("syncUserRole", True))
    app_no = next_doc_no(db, ErpHrAppointment, ErpHrAppointment.app_no, "APP")
    row = ErpHrAppointment(
        id=str(uuid4()),
        app_no=app_no,
        emp_id=emp.emp_id,
        emp_name=emp.name,
        app_type=app_type,
        effective_date=eff_date,
        from_dept_id=emp.dept_id or "",
        from_dept_name=from_dept.name if from_dept else "미배정",
        to_dept_id=to_dept_id,
        to_dept_name=to_dept.name if to_dept else "미배정",
        from_role_id=emp.role_id or "",
        from_role_name=from_role.name if from_role else emp.employment_type,
        to_role_id=to_role_id,
        to_role_name=to_role.name if to_role else emp.employment_type,
        from_job_grade=emp.job_grade or "",
        to_job_grade=to_grade,
        prev_salary_krw=prev_sal,
        new_salary_krw=new_sal,
        reason=str(payload.get("reason") or "").strip()[:255],
        sync_user_role=sync_user_role,
        created_by=actor.email,
    )
    db.add(row)

    # Apply appointment changes directly onto MasterEmployee -> Payroll monthly headcount & proration sync
    emp.dept_id = to_dept_id
    emp.role_id = to_role_id
    emp.job_grade = to_grade
    # 급여 변경은 기준 급여에 바로 넣는다. 시행일 전 달의 급여 결산은 발령의 변경 전 급여로 다시 계산한다 (_emps_as_of_month)
    if new_sal > 0 and (raw_new_sal not in (None, "", 0, "0") or app_type == "SALARY"):
        emp.base_salary = new_sal
    if app_type == "HIRE":
        emp.hire_date = eff_date
        emp.resign_date = ""
        emp.status = "ACTIVE"
    elif app_type == "RESIGN":
        # 퇴직일 전까지는 재직자로 남긴다. 퇴직일이 지나면 refresh_employee_status 가 RESIGNED 로 바꾼다.
        emp.resign_date = eff_date
        emp.status = "RESIGNED" if eff_date < date.today().isoformat() else "ACTIVE"
        if emp.status == "RESIGNED":
            _lock_account_of_resigned(db, emp)
    elif app_type == "LEAVE_ABS":
        # 미래 날짜 휴직은 시행일이 되면 refresh_employee_status 가 휴직으로 바꾼다
        if eff_date <= date.today().isoformat():
            emp.status = "ON_LEAVE"
    elif app_type == "RETURN":
        emp.resign_date = ""
        if eff_date <= date.today().isoformat():
            emp.status = "ACTIVE"

    if sync_user_role and to_role:
        _sync_linked_user_role(db, emp, to_role)

    db.commit()
    db.refresh(row)
    return {
        "appointment": _serialize_appointment(row, include_salary=True),
        "profile": _serialize_profile_card(db, emp, include_salary=True),
    }


def refresh_employee_status(db: Session, today: str | None = None) -> int:
    """퇴직일이 지난 재직자를 RESIGNED 로 바꾼다 (미래 날짜로 등록한 퇴직 발령의 시행)."""
    t = today or date.today().isoformat()
    changed = 0
    for e in db.query(MasterEmployee).filter(MasterEmployee.status == "ACTIVE").all():
        rd = str(e.resign_date or "").strip()[:10]
        if rd and rd < t:
            e.status = "RESIGNED"
            changed += 1
            _lock_account_of_resigned(db, e)
    # 시행일이 된 휴직·복직 발령을 반영한다
    last_leave: dict[str, ErpHrAppointment] = {}
    for a in (
        db.query(ErpHrAppointment)
        .filter(ErpHrAppointment.app_type.in_(["LEAVE_ABS", "RETURN"]), ErpHrAppointment.effective_date <= t)
        .order_by(ErpHrAppointment.effective_date.asc())
        .all()
    ):
        last_leave[a.emp_id] = a
    for e in db.query(MasterEmployee).filter(MasterEmployee.status.in_(["ACTIVE", "ON_LEAVE"])).all():
        a = last_leave.get(e.emp_id)
        if a is None:
            continue
        want = "ON_LEAVE" if a.app_type == "LEAVE_ABS" else "ACTIVE"
        if e.status != want:
            e.status = want
            changed += 1
    if changed:
        db.commit()
    return changed


def _lock_account_of_resigned(db: Session, emp: MasterEmployee) -> None:
    """퇴사 처리된 임직원과 연결된 로그인 계정을 잠근다. 마지막 남은 활성 관리자 계정은 잠그지 않는다."""
    from app.services.auth_service import resolve_access_level

    em = (emp.email or "").strip().lower()
    if not em:
        return
    user = db.query(User).filter(User.email == em).first()
    if user is None or not user.is_active:
        return
    if resolve_access_level(db, user) == "ADMIN":
        other_admins = [
            u for u in db.query(User).filter(User.is_active.is_(True), User.id != user.id).all() if resolve_access_level(db, u) == "ADMIN"
        ]
        if not other_admins:
            return
    user.is_active = False


def delete_hr_appointment(db: Session, app_id: str) -> dict[str, Any]:
    row = db.query(ErpHrAppointment).filter(ErpHrAppointment.id == app_id).first()
    if not row:
        raise ValueError("삭제할 인사발령 이력을 찾을 수 없습니다.")
    history = (
        db.query(ErpHrAppointment)
        .filter(ErpHrAppointment.emp_id == row.emp_id)
        .order_by(ErpHrAppointment.created_at.asc())
        .all()
    )
    if history and history[-1].id != row.id:
        raise ValueError("가장 최근 발령부터 삭제할 수 있습니다. 이후 발령을 먼저 삭제하세요.")
    no = row.app_no
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == row.emp_id).first()
    reverted = False
    if emp is not None:
        # 발령으로 바뀐 직원 정보(부서·직무·직급·급여·재직 상태)를 발령 전으로 되돌린다
        emp.dept_id = row.from_dept_id or emp.dept_id
        emp.role_id = row.from_role_id or emp.role_id
        emp.job_grade = row.from_job_grade if row.from_job_grade is not None else emp.job_grade
        if int(row.prev_salary_krw or 0) > 0:
            emp.base_salary = int(row.prev_salary_krw)
        prev = history[-2] if len(history) >= 2 else None
        if row.app_type == "RESIGN":
            emp.resign_date = ""
            emp.status = "ACTIVE"
        elif row.app_type == "LEAVE_ABS":
            emp.status = "ACTIVE"
        elif row.app_type == "RETURN" and prev is not None:
            if prev.app_type == "LEAVE_ABS":
                emp.status = "ON_LEAVE"
            elif prev.app_type == "RESIGN":
                emp.resign_date = prev.effective_date
                emp.status = "RESIGNED" if prev.effective_date < date.today().isoformat() else "ACTIVE"
        reverted = True
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": app_id, "appNo": no, "employeeReverted": reverted}


def list_hr_documents(
    db: Session,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    emp_id: str = "",
) -> dict[str, Any]:
    is_mgr = is_admin or can_hr_admin
    q = db.query(ErpHrDocument)
    if is_mgr:
        if emp_id.strip():
            q = q.filter(ErpHrDocument.emp_id == emp_id.strip().upper())
    else:
        me = _resolve_my_employee(db, current_user)
        my_email = (current_user.email or "").strip().lower()
        if me:
            q = q.filter((ErpHrDocument.emp_id == me.emp_id) | (ErpHrDocument.emp_email == my_email))
        else:
            q = q.filter(ErpHrDocument.emp_email == my_email)
    rows = q.order_by(ErpHrDocument.issued_date.desc(), ErpHrDocument.created_at.desc()).limit(100).all()
    return {"documents": [_serialize_hr_document(d) for d in rows]}


def issue_hr_document(
    db: Session,
    payload: dict[str, Any],
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    doc_type = str(payload.get("docType") or "EMPLOYMENT_CERT").strip().upper()
    if doc_type not in _DOC_TYPES:
        raise ValueError("지원하지 않는 인사 문서 유형입니다.")

    is_mgr = is_admin or can_hr_admin
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = (
        db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
        if emp_id
        else _resolve_my_employee(db, current_user)
    )
    if not emp:
        raise ValueError("대상 임직원을 찾을 수 없습니다.")

    is_self = _is_own_employee(emp, current_user)
    if not is_mgr:
        if not is_self:
            raise PermissionError("본인의 증명서만 신청·발급할 수 있습니다.")
        if doc_type not in _CERT_DOC_TYPES:
            raise PermissionError("근로계약서·연봉계약서 발행은 관리자 또는 인사 담당자 권한이 필요합니다.")

    dept = db.query(ErpDepartment).filter(ErpDepartment.id == emp.dept_id).first() if emp.dept_id else None
    role = db.query(ErpJobRole).filter(ErpJobRole.id == emp.role_id).first() if emp.role_id else None
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    company_name = cfg.get("company_name", "아인엑스(주)")
    biz_code = cfg.get("business_code", "")
    hq_region = cfg.get("company_region_hq") or cfg.get("company_region", "서울")

    is_cert = doc_type in _CERT_DOC_TYPES
    prefix = "CERT" if is_cert else "CTR"
    doc_no = next_doc_no(db, ErpHrDocument, ErpHrDocument.doc_no, prefix)
    issued_date = str(payload.get("issuedDate") or date.today().isoformat()).strip()[:10]
    purpose = str(payload.get("purpose") or ("금융기관·관공서 제출용" if is_cert else "정기 근로·연봉 계약")).strip()[:160]
    dept_name = dept.name if dept else "전사공통"
    role_name = role.name if role else emp.employment_type

    body_snapshot: dict[str, Any] = {
        "companyName": company_name,
        "businessCode": biz_code,
        "companyRegion": hq_region,
        "empId": emp.emp_id,
        "empName": emp.name,
        "deptName": dept_name,
        "roleName": role_name,
        "jobGrade": emp.job_grade or emp.employment_type,
        "employmentType": emp.employment_type,
        "hireDate": emp.hire_date,
        "resignDate": emp.resign_date or "",
        "workScheduleType": getattr(emp, "work_schedule_type", "STANDARD_9_18") or "STANDARD_9_18",
        "purpose": purpose,
        "issuedDate": issued_date,
    }
    if not is_cert:
        body_snapshot["baseSalaryKrw"] = int(emp.base_salary or 0)
        body_snapshot["nonTaxMealKrw"] = int(emp.non_tax_meal or 0)
        body_snapshot["nonTaxCarKrw"] = int(emp.non_tax_car or 0)
        body_snapshot["nonTaxChildcareKrw"] = int(emp.non_tax_childcare or 0)
        body_snapshot["nonTaxResearchKrw"] = int(emp.non_tax_research or 0)
        body_snapshot["contractNotes"] = str(payload.get("contractNotes") or "주 40시간(법정 연장 12시간 이내), 법정 연차 및 4대보험 적용").strip()

    row = ErpHrDocument(
        id=str(uuid4()),
        doc_no=doc_no,
        doc_type=doc_type,
        title=f"{emp.name} {_DOC_TYPES[doc_type]}",
        emp_id=emp.emp_id,
        emp_name=emp.name,
        emp_email=(emp.email or "").strip().lower(),
        dept_name=dept_name,
        role_name=role_name,
        job_grade=emp.job_grade or "",
        purpose=purpose,
        issued_date=issued_date,
        state="ISSUED" if is_cert else "PENDING_SIGN",
        body_json=body_snapshot,
        issued_by=current_user.email,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"document": _serialize_hr_document(row)}


def sign_hr_document(
    db: Session,
    doc_id: str,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
) -> dict[str, Any]:
    row = db.query(ErpHrDocument).filter(ErpHrDocument.id == doc_id).first()
    if not row:
        raise ValueError("전자문서를 찾을 수 없습니다.")
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == row.emp_id).first()
    is_owner = (
        (row.emp_email and row.emp_email == (current_user.email or "").strip().lower())
        or (emp is not None and _is_own_employee(emp, current_user))
    )
    if not is_owner and not (is_admin or can_hr_admin):
        raise PermissionError("계약 당사자 또는 인사 관리자만 전자서명할 수 있습니다.")
    if row.state != "PENDING_SIGN":
        raise ValueError(f"서명 대기 상태의 계약서만 전자동의할 수 있습니다({row.state}).")

    now_iso = datetime.now(timezone.utc).isoformat()
    payload_str = json.dumps(
        {"docNo": row.doc_no, "empId": row.emp_id, "signedAt": now_iso, "signer": current_user.email, "body": row.body_json},
        sort_keys=True,
        ensure_ascii=False,
    )
    row.signed_at = now_iso
    row.signed_by_email = current_user.email
    row.signature_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()
    row.state = "SIGNED"
    db.commit()
    db.refresh(row)
    return {"document": _serialize_hr_document(row)}


def delete_hr_document(db: Session, doc_id: str) -> dict[str, Any]:
    row = db.query(ErpHrDocument).filter(ErpHrDocument.id == doc_id).first()
    if not row:
        raise ValueError("삭제할 문서를 찾을 수 없습니다.")
    if row.state == "SIGNED":
        raise ValueError("전자서명이 완료된 계약서는 법적 증빙 보호를 위해 삭제할 수 없습니다.")
    no = row.doc_no
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": doc_id, "docNo": no}
