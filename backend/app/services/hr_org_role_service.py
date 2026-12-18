"""Sprint 7-1 Service: Company-Dynamic Job Role Master, Department Org Chart Tree & 3-Tier HR Overview."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import ErpDepartment, ErpJobRole, MasterEmployee, User
from app.services.auth_service import ALL_ASSIGNABLE_PERM_KEYS, normalize_permissions


_DEFAULT_ROLE_SPECS: list[dict[str, Any]] = [
    {
        "roleCode": "ROLE_CEO",
        "name": "대표자",
        "category": "경영임원",
        "defaultAccessLevel": "ADMIN",
        "defaultPermissions": list(ALL_ASSIGNABLE_PERM_KEYS),
        "approvalTier": 5,
        "description": "전사 최종 의사결정권자 (시스템 기본 최고 관리자 역할)",
        "isSystem": True,
        "sortOrder": 10,
    },
    {
        "roleCode": "ROLE_EXEC",
        "name": "관리임원",
        "category": "경영임원",
        "defaultAccessLevel": "ADMIN",
        "defaultPermissions": list(ALL_ASSIGNABLE_PERM_KEYS),
        "approvalTier": 4,
        "description": "전사 경영·재무·ERP 총괄 임원",
        "isSystem": False,
        "sortOrder": 20,
    },
    {
        "roleCode": "ROLE_CFO",
        "name": "CFO",
        "category": "경영임원",
        "defaultAccessLevel": "ADMIN",
        "defaultPermissions": list(ALL_ASSIGNABLE_PERM_KEYS),
        "approvalTier": 4,
        "description": "최고재무책임자 (결산·자금·세무 총괄)",
        "isSystem": False,
        "sortOrder": 30,
    },
    {
        "roleCode": "ROLE_DIV_HEAD",
        "name": "본부장",
        "category": "리더·관리직",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["dashboard", "hr_team", "expense", "workflow_use", "ai_chat", "grants"],
        "approvalTier": 3,
        "description": "사업본부 총괄 리더 (하위 부서·팀 근태/휴가/업무 결재)",
        "isSystem": False,
        "sortOrder": 40,
    },
    {
        "roleCode": "ROLE_TEAM_LEAD",
        "name": "팀장",
        "category": "리더·관리직",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["dashboard", "hr_team", "expense", "workflow_use", "ai_chat"],
        "approvalTier": 2,
        "description": "소속 팀 리드 (팀원 근태·휴가 1차 결재 및 경비 상신)",
        "isSystem": False,
        "sortOrder": 50,
    },
    {
        "roleCode": "ROLE_PART_LEAD",
        "name": "생산반장",
        "category": "리더·관리직",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["hr_team", "expense", "prod_edit", "qc_view", "inv_view", "workflow_use"],
        "approvalTier": 1,
        "description": "제조 현장 반장·파트장 (현장 실적 및 반원 근태 확인)",
        "isSystem": False,
        "sortOrder": 60,
    },
    {
        "roleCode": "ROLE_MEMBER",
        "name": "팀원",
        "category": "실무직",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["dashboard", "hr_self", "expense", "workflow_use", "ai_chat"],
        "approvalTier": 0,
        "description": "일반 임직원·팀원 (개인 출퇴근·연차·경비 셀프서비스)",
        "isSystem": False,
        "sortOrder": 70,
    },
    {
        "roleCode": "ROLE_FINANCE",
        "name": "경리담당",
        "category": "실무직",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["dashboard", "ledger_view", "ledger_edit", "hr_self", "expense", "taxrates_view", "grants", "ai_chat", "workflow_use"],
        "approvalTier": 1,
        "description": "매입·매출·비용 원장 및 증빙 관리 실무자",
        "isSystem": False,
        "sortOrder": 80,
    },
    {
        "roleCode": "ROLE_HR",
        "name": "인사담당",
        "category": "실무직",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["dashboard", "payroll", "hr_admin", "expense", "taxrates_view", "ai_chat", "workflow_use"],
        "approvalTier": 2,
        "description": "전사 조직도·직무·인사발령·근태·급여 운영 담당자",
        "isSystem": False,
        "sortOrder": 90,
    },
    {
        "roleCode": "ROLE_CPA",
        "name": "외부 세무사",
        "category": "외부전문가",
        "defaultAccessLevel": "USER",
        "defaultPermissions": ["dashboard", "ledger_view", "taxrates_view", "grants", "ai_chat"],
        "approvalTier": 0,
        "description": "외부 세무 자문·검토 전용 (원장·세율·지원사업 열람)",
        "isSystem": False,
        "sortOrder": 100,
    },
]

_DEFAULT_DEPT_SPECS: list[dict[str, Any]] = [
    {"deptCode": "DEPT-HQ", "name": "경영지원본부", "parentCode": "", "costCenterCode": "CC-HQ", "sortOrder": 10},
    {"deptCode": "DEPT-FIN", "name": "재무·인사팀", "parentCode": "DEPT-HQ", "costCenterCode": "CC-FIN", "sortOrder": 20},
    {"deptCode": "DEPT-RND", "name": "기술연구소", "parentCode": "", "costCenterCode": "CC-RND", "sortOrder": 30},
    {"deptCode": "DEPT-MFG", "name": "제조·품질본부", "parentCode": "", "costCenterCode": "CC-MFG", "sortOrder": 40},
]


def _serialize_job_role(r: ErpJobRole, user_count: int = 0, emp_count: int = 0) -> dict[str, Any]:
    perms = list(r.default_permissions_json or [])
    if r.default_access_level == "ADMIN":
        perms = list(ALL_ASSIGNABLE_PERM_KEYS)
    return {
        "id": r.id,
        "roleCode": r.role_code,
        "name": r.name,
        "category": r.category,
        "defaultAccessLevel": r.default_access_level,
        "defaultPermissions": perms,
        "approvalTier": int(r.approval_tier or 0),
        "description": r.description,
        "isSystem": bool(r.is_system),
        "sortOrder": int(r.sort_order or 0),
        "isActive": bool(r.is_active),
        "userCount": user_count,
        "employeeCount": emp_count,
    }


def _serialize_department(d: ErpDepartment, member_count: int = 0) -> dict[str, Any]:
    return {
        "id": d.id,
        "deptCode": d.dept_code,
        "name": d.name,
        "parentId": d.parent_id or "",
        "managerEmpId": d.manager_emp_id or "",
        "managerName": d.manager_name or "",
        "costCenterCode": d.cost_center_code or "",
        "sortOrder": int(d.sort_order or 0),
        "isActive": bool(d.is_active),
        "memberCount": member_count,
    }


def ensure_default_job_roles_and_departments(db: Session) -> None:
    """Seed company job roles & departments once and backfill missing user role_id links."""
    changed = False
    existing_roles = db.query(ErpJobRole).all()
    if not existing_roles:
        for spec in _DEFAULT_ROLE_SPECS:
            db.add(
                ErpJobRole(
                    id=str(uuid4()),
                    role_code=spec["roleCode"],
                    name=spec["name"],
                    category=spec["category"],
                    default_access_level=spec["defaultAccessLevel"],
                    default_permissions_json=list(spec["defaultPermissions"]),
                    approval_tier=int(spec["approvalTier"]),
                    description=spec["description"],
                    is_system=bool(spec["isSystem"]),
                    sort_order=int(spec["sortOrder"]),
                    is_active=True,
                )
            )
        db.flush()
        changed = True
        existing_roles = db.query(ErpJobRole).all()

    role_by_name = {r.name: r for r in existing_roles}
    for u in db.query(User).all():
        if not (u.role_id or "").strip() and u.role in role_by_name:
            u.role_id = role_by_name[u.role].id
            changed = True

    existing_depts = db.query(ErpDepartment).all()
    if not existing_depts:
        code_to_id: dict[str, str] = {}
        for spec in _DEFAULT_DEPT_SPECS:
            code_to_id[spec["deptCode"]] = str(uuid4())
        for spec in _DEFAULT_DEPT_SPECS:
            db.add(
                ErpDepartment(
                    id=code_to_id[spec["deptCode"]],
                    dept_code=spec["deptCode"],
                    name=spec["name"],
                    parent_id=code_to_id.get(spec["parentCode"], ""),
                    cost_center_code=spec["costCenterCode"],
                    sort_order=int(spec["sortOrder"]),
                    is_active=True,
                )
            )
        changed = True

    if changed:
        db.commit()


def list_job_roles(db: Session, include_inactive: bool = False) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    q = db.query(ErpJobRole)
    if not include_inactive:
        q = q.filter(ErpJobRole.is_active.is_(True))
    roles = q.order_by(ErpJobRole.sort_order.asc(), ErpJobRole.name.asc()).all()
    users = db.query(User).all()
    emps = db.query(MasterEmployee).all()

    out = []
    for r in roles:
        uc = sum(1 for u in users if u.role_id == r.id or u.role == r.name)
        ec = sum(1 for e in emps if (getattr(e, "role_id", "") or "") == r.id)
        out.append(_serialize_job_role(r, user_count=uc, emp_count=ec))
    return {"roles": out}


def create_job_role(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    name = str(payload.get("name") or "").strip()
    if not name or len(name) > 60:
        raise ValueError("직무 역할명(1~60자)을 입력하세요.")
    if db.query(ErpJobRole).filter(ErpJobRole.name == name).first():
        raise ValueError(f"이미 존재하는 직무 역할명입니다: {name}")

    raw_code = str(payload.get("roleCode") or "").strip().upper()
    if not raw_code:
        slug = re.sub(r"[^A-Z0-9_]", "", name.upper())[:12] or uuid4().hex[:6].upper()
        raw_code = f"ROLE_{slug}"
    base_code = raw_code
    idx = 2
    while db.query(ErpJobRole).filter(ErpJobRole.role_code == raw_code).first():
        raw_code = f"{base_code}_{idx}"
        idx += 1

    access = str(payload.get("defaultAccessLevel") or "USER").strip().upper()
    if access not in {"ADMIN", "USER"}:
        access = "USER"
    perms = list(ALL_ASSIGNABLE_PERM_KEYS) if access == "ADMIN" else normalize_permissions(payload.get("defaultPermissions"))
    tier = max(0, min(5, int(payload.get("approvalTier") or 0)))
    category = str(payload.get("category") or "실무직").strip() or "실무직"
    sort_order = int(payload.get("sortOrder") or 55)

    row = ErpJobRole(
        id=str(uuid4()),
        role_code=raw_code,
        name=name,
        category=category,
        default_access_level=access,
        default_permissions_json=perms,
        approval_tier=tier,
        description=str(payload.get("description") or "").strip()[:250],
        is_system=False,
        sort_order=sort_order,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"role": _serialize_job_role(row)}


def update_job_role(db: Session, role_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    row = db.query(ErpJobRole).filter(ErpJobRole.id == role_id).first()
    if not row:
        raise ValueError("수정할 직무 역할을 찾을 수 없습니다.")

    old_name = row.name
    if "name" in payload and payload["name"] is not None:
        new_name = str(payload["name"]).strip()
        if not new_name:
            raise ValueError("직무 역할명을 입력하세요.")
        dup = db.query(ErpJobRole).filter(ErpJobRole.name == new_name, ErpJobRole.id != role_id).first()
        if dup:
            raise ValueError(f"이미 존재하는 직무 역할명입니다: {new_name}")
        row.name = new_name

    if "category" in payload and payload["category"] is not None:
        row.category = str(payload["category"]).strip() or row.category
    if "defaultAccessLevel" in payload and payload["defaultAccessLevel"] is not None:
        lvl = str(payload["defaultAccessLevel"]).strip().upper()
        if lvl in {"ADMIN", "USER"}:
            if row.is_system and lvl != "ADMIN":
                raise ValueError("시스템 기본 최고 관리자 역할은 관리자 권한을 해제할 수 없습니다.")
            row.default_access_level = lvl
    if "defaultPermissions" in payload and payload["defaultPermissions"] is not None:
        if row.default_access_level == "ADMIN":
            row.default_permissions_json = list(ALL_ASSIGNABLE_PERM_KEYS)
        else:
            row.default_permissions_json = normalize_permissions(list(payload["defaultPermissions"]))
    if "approvalTier" in payload and payload["approvalTier"] is not None:
        row.approval_tier = max(0, min(5, int(payload["approvalTier"])))
    if "description" in payload and payload["description"] is not None:
        row.description = str(payload["description"]).strip()[:250]
    if "sortOrder" in payload and payload["sortOrder"] is not None:
        row.sort_order = int(payload["sortOrder"])
    if "isActive" in payload and payload["isActive"] is not None:
        active = bool(payload["isActive"])
        if row.is_system and not active:
            raise ValueError("시스템 기본 최고 관리자 역할은 비활성화할 수 없습니다.")
        row.is_active = active

    row.updated_at = datetime.now(timezone.utc)
    sync_users = bool(payload.get("syncUsers", False))
    for u in db.query(User).all():
        matched = u.role_id == row.id or u.role == old_name
        if not matched:
            continue
        u.role = row.name
        u.role_id = row.id
        if sync_users and u.role != "대표자":
            if row.default_access_level == "ADMIN":
                u.access_level = "ADMIN"
                u.permissions_json = ""
            else:
                u.access_level = "USER"
                u.permissions_json = json.dumps(list(row.default_permissions_json or []), ensure_ascii=False)

    db.commit()
    db.refresh(row)
    return {"role": _serialize_job_role(row)}


def delete_job_role(db: Session, role_id: str, reassign_to_role_id: str = "") -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    row = db.query(ErpJobRole).filter(ErpJobRole.id == role_id).first()
    if not row:
        raise ValueError("삭제할 직무 역할을 찾을 수 없습니다.")
    if row.is_system:
        raise ValueError("시스템 기본 역할('대표자')은 삭제할 수 없습니다.")

    affected_users = [u for u in db.query(User).all() if u.role_id == row.id or u.role == row.name]
    affected_emps = [e for e in db.query(MasterEmployee).all() if (getattr(e, "role_id", "") or "") == row.id]

    target: ErpJobRole | None = None
    if affected_users or affected_emps:
        if not reassign_to_role_id.strip():
            raise ValueError(
                f"'{row.name}' 직무를 사용 중인 계정 {len(affected_users)}명·직원 {len(affected_emps)}명이 있습니다. 대체할 직무 역할을 선택한 뒤 삭제하세요."
            )
        target = db.query(ErpJobRole).filter(ErpJobRole.id == reassign_to_role_id.strip()).first()
        if not target or target.id == row.id:
            raise ValueError("유효한 대체 직무 역할을 선택하세요.")
        for u in affected_users:
            u.role = target.name
            u.role_id = target.id
        for e in affected_emps:
            e.role_id = target.id

    deleted_name = row.name
    db.delete(row)
    db.commit()
    return {
        "deleted": True,
        "id": role_id,
        "name": deleted_name,
        "reassignedUsers": len(affected_users),
        "reassignedEmployees": len(affected_emps),
        "reassignedTo": target.name if target else "",
    }


def list_departments(db: Session) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    rows = (
        db.query(ErpDepartment)
        .filter(ErpDepartment.is_active.is_(True))
        .order_by(ErpDepartment.sort_order.asc(), ErpDepartment.name.asc())
        .all()
    )
    emps = db.query(MasterEmployee).all()
    flat = []
    node_map: dict[str, dict[str, Any]] = {}
    for d in rows:
        mc = sum(1 for e in emps if (getattr(e, "dept_id", "") or "") == d.id and e.status == "ACTIVE")
        item = {**_serialize_department(d, member_count=mc), "children": []}
        flat.append(_serialize_department(d, member_count=mc))
        node_map[d.id] = item

    roots: list[dict[str, Any]] = []
    for item in node_map.values():
        pid = item["parentId"]
        if pid and pid in node_map and pid != item["id"]:
            node_map[pid]["children"].append(item)
        else:
            roots.append(item)
    return {"departments": flat, "tree": roots}


def _would_create_cycle(db: Session, dept_id: str, new_parent_id: str) -> bool:
    if not new_parent_id:
        return False
    if new_parent_id == dept_id:
        return True
    seen = {dept_id}
    cur = new_parent_id
    while cur:
        if cur in seen:
            return True
        seen.add(cur)
        parent_row = db.query(ErpDepartment).filter(ErpDepartment.id == cur).first()
        cur = (parent_row.parent_id or "") if parent_row else ""
    return False


def _resolve_manager_name(db: Session, emp_id: str) -> str:
    clean = emp_id.strip().upper()
    if not clean:
        return ""
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == clean).first()
    return emp.name if emp else ""


def create_department(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("부서·팀 명칭을 입력하세요.")
    raw_code = str(payload.get("deptCode") or "").strip().upper()
    if not raw_code:
        raw_code = f"DEPT-{uuid4().hex[:6].upper()}"
    if db.query(ErpDepartment).filter(ErpDepartment.dept_code == raw_code).first():
        raise ValueError(f"이미 존재하는 부서코드입니다: {raw_code}")
    parent_id = str(payload.get("parentId") or "").strip()
    if parent_id and not db.query(ErpDepartment).filter(ErpDepartment.id == parent_id).first():
        raise ValueError("선택한 상위 부서를 찾을 수 없습니다.")
    mgr_id = str(payload.get("managerEmpId") or "").strip().upper()
    row = ErpDepartment(
        id=str(uuid4()),
        dept_code=raw_code,
        name=name,
        parent_id=parent_id,
        manager_emp_id=mgr_id,
        manager_name=_resolve_manager_name(db, mgr_id),
        cost_center_code=str(payload.get("costCenterCode") or "").strip().upper(),
        sort_order=int(payload.get("sortOrder") or 50),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"department": _serialize_department(row)}


def update_department(db: Session, dept_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    row = db.query(ErpDepartment).filter(ErpDepartment.id == dept_id).first()
    if not row:
        raise ValueError("수정할 부서를 찾을 수 없습니다.")
    if "name" in payload and payload["name"] is not None:
        v = str(payload["name"]).strip()
        if not v:
            raise ValueError("부서·팀 명칭을 입력하세요.")
        row.name = v
    if "parentId" in payload and payload["parentId"] is not None:
        new_pid = str(payload["parentId"]).strip()
        if new_pid and not db.query(ErpDepartment).filter(ErpDepartment.id == new_pid).first():
            raise ValueError("선택한 상위 부서를 찾을 수 없습니다.")
        if _would_create_cycle(db, dept_id, new_pid):
            raise ValueError("상위 부서 지정 시 자기 자신 또는 하위 부서를 상위로 둘 수 없습니다.")
        row.parent_id = new_pid
    if "managerEmpId" in payload and payload["managerEmpId"] is not None:
        mgr_id = str(payload["managerEmpId"]).strip().upper()
        row.manager_emp_id = mgr_id
        row.manager_name = _resolve_manager_name(db, mgr_id)
    if "costCenterCode" in payload and payload["costCenterCode"] is not None:
        row.cost_center_code = str(payload["costCenterCode"]).strip().upper()
    if "sortOrder" in payload and payload["sortOrder"] is not None:
        row.sort_order = int(payload["sortOrder"])
    row.updated_at = datetime.now(timezone.utc)
    if any(k in payload and payload[k] is not None for k in ("parentId", "managerEmpId")):
        # 상위 부서나 부서장이 바뀌면 그 부서와 하위 부서의 보고라인도 같이 바꾼다
        db.flush()
        recompute_reporting_lines(db, {dept_id})
    db.commit()
    db.refresh(row)
    return {"department": _serialize_department(row)}


def delete_department(db: Session, dept_id: str) -> dict[str, Any]:
    row = db.query(ErpDepartment).filter(ErpDepartment.id == dept_id).first()
    if not row:
        raise ValueError("삭제할 부서를 찾을 수 없습니다.")
    child_cnt = (
        db.query(ErpDepartment)
        .filter(ErpDepartment.parent_id == dept_id, ErpDepartment.is_active.is_(True))
        .count()
    )
    if child_cnt > 0:
        raise ValueError(f"하위 부서 {child_cnt}개가 있어 삭제할 수 없습니다. 하위 부서를 먼저 이동하거나 삭제하세요.")
    for e in db.query(MasterEmployee).filter(MasterEmployee.dept_id == dept_id).all():
        e.dept_id = ""
    name = row.name
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": dept_id, "name": name}


def _collect_subtree_dept_ids(departments: list[dict[str, Any]], root_ids: set[str]) -> set[str]:
    result = set(root_ids)
    added = True
    while added:
        added = False
        for d in departments:
            if d["parentId"] in result and d["id"] not in result:
                result.add(d["id"])
                added = True
    return result


def get_hr_overview(
    db: Session,
    current_user: User,
    is_admin: bool = False,
    can_hr_admin: bool = False,
    can_hr_team: bool = False,
) -> dict[str, Any]:
    ensure_default_job_roles_and_departments(db)
    roles_res = list_job_roles(db)
    dept_res = list_departments(db)
    roles = roles_res["roles"]
    depts = dept_res["departments"]
    role_map = {r["id"]: r["name"] for r in roles}
    dept_map = {d["id"]: d["name"] for d in depts}

    all_emps = db.query(MasterEmployee).order_by(MasterEmployee.emp_id.asc()).all()
    # 역할 마스터에 직원 배치 수도 같이 보여 준다 (조직도에서 역할을 바꾸면 바로 반영)
    emp_role_counts: dict[str, int] = {}
    for e in all_emps:
        if str(e.status or "ACTIVE") != "RESIGNED" and e.role_id:
            emp_role_counts[e.role_id] = emp_role_counts.get(e.role_id, 0) + 1
    for r in roles:
        r["employeeCount"] = emp_role_counts.get(r["id"], 0)
    my_email = (current_user.email or "").strip().lower()
    my_emp = next(
        (e for e in all_emps if my_email and (e.email or "").strip().lower() == my_email),
        None,
    )

    if is_admin or can_hr_admin:
        scope_mode = "ADMIN_ALL"
        visible_emps = all_emps
    elif can_hr_team:
        scope_mode = "TEAM_SCOPE"
        my_id = my_emp.emp_id if my_emp else ""
        managed_roots = {d["id"] for d in depts if my_id and d["managerEmpId"] == my_id}
        if my_emp and getattr(my_emp, "dept_id", ""):
            managed_roots.add(my_emp.dept_id)
        team_dept_ids = _collect_subtree_dept_ids(depts, managed_roots)
        visible_emps = [
            e
            for e in all_emps
            if (my_id and (e.emp_id == my_id or getattr(e, "manager_emp_id", "") == my_id))
            or ((getattr(e, "dept_id", "") or "") in team_dept_ids)
        ]
    else:
        scope_mode = "SELF_ONLY"
        visible_emps = [my_emp] if my_emp else []

    emp_items = []
    for e in visible_emps:
        did = getattr(e, "dept_id", "") or ""
        rid = getattr(e, "role_id", "") or ""
        emp_items.append(
            {
                "empId": e.emp_id,
                "name": e.name,
                "email": e.email,
                "employmentType": e.employment_type,
                "deptId": did,
                "deptName": dept_map.get(did, "미배정"),
                "roleId": rid,
                "roleName": role_map.get(rid, e.employment_type),
                "jobGrade": getattr(e, "job_grade", "") or "",
                "managerEmpId": getattr(e, "manager_emp_id", "") or "",
                "hireDate": e.hire_date,
                "status": e.status,
            }
        )

    active_cnt = sum(1 for e in all_emps if e.status == "ACTIVE")
    return {
        "scopeMode": scope_mode,
        "kpis": {
            "activeEmployees": active_cnt,
            "departmentCount": len(depts),
            "jobRoleCount": len(roles),
            "customRoleCount": sum(1 for r in roles if not r["isSystem"]),
        },
        "roles": roles,
        "departments": depts,
        "tree": dept_res["tree"],
        "employees": emp_items,
        "myProfile": {
            "email": current_user.email,
            "name": current_user.name,
            "role": current_user.role,
            "empId": my_emp.emp_id if my_emp else "",
            "deptName": dept_map.get(getattr(my_emp, "dept_id", "") or "", "미배정") if my_emp else "미배정",
            "hireDate": my_emp.hire_date if my_emp else "",
        },
    }


def _dept_leader_chain(dept_rows: dict[str, ErpDepartment], dept_id: str, exclude_emp: str) -> str:
    """부서장 → 상위 부서장 순으로 올라가며 본인이 아닌 첫 리더를 찾는다 (보고 대상)."""
    seen: set[str] = set()
    cur = dept_id
    while cur and cur not in seen:
        seen.add(cur)
        d = dept_rows.get(cur)
        if d is None:
            break
        if d.manager_emp_id and d.manager_emp_id != exclude_emp:
            return d.manager_emp_id
        cur = d.parent_id or ""
    return ""


def recompute_reporting_lines(db: Session, dept_ids: set[str] | None = None) -> int:
    """조직도 기준으로 직원의 보고라인(manager_emp_id)을 다시 맞춘다.

    직원은 소속 부서장에게, 부서장은 상위 부서장에게 보고한다. 리더가 없는 최상위 부서의 직원은 대표자에게 보고한다.
    dept_ids 를 주면 그 부서와 하위 부서 소속 직원만 바꾼다.
    """
    dept_rows = {d.id: d for d in db.query(ErpDepartment).filter(ErpDepartment.is_active.is_(True)).all()}
    scope: set[str] | None = None
    if dept_ids:
        scope = set(dept_ids)
        changed = True
        while changed:
            changed = False
            for d in dept_rows.values():
                if (d.parent_id or "") in scope and d.id not in scope:
                    scope.add(d.id)
                    changed = True
    ceo = (
        db.query(MasterEmployee)
        .filter(MasterEmployee.raw_type.in_(["CORP_CEO", "SOLE_OWNER"]), MasterEmployee.status == "ACTIVE")
        .order_by(MasterEmployee.emp_id.asc())
        .first()
    )
    ceo_id = ceo.emp_id if ceo else ""
    n = 0
    for e in db.query(MasterEmployee).filter(MasterEmployee.status != "RESIGNED").all():
        did = e.dept_id or ""
        if scope is not None and did not in scope:
            continue
        if not did:
            continue
        mgr = _dept_leader_chain(dept_rows, did, e.emp_id) or ("" if e.emp_id == ceo_id else ceo_id)
        if (e.manager_emp_id or "") != mgr:
            e.manager_emp_id = mgr
            n += 1
    return n


def assign_employee_in_org(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """조직도에서 직원 소속·리더·직무 역할을 바꾼다 (드래그 이동, 리더 지정, 부서에서 제외)."""
    from app.services.hr_profile_doc_service import _sync_linked_user_role

    ensure_default_job_roles_and_departments(db)
    emp_id = str(payload.get("empId") or "").strip().upper()
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise ValueError(f"직원({emp_id})을 찾을 수 없습니다.")
    old_dept = emp.dept_id or ""
    touched: set[str] = {old_dept} if old_dept else set()

    if "deptId" in payload and payload["deptId"] is not None:
        new_dept = str(payload["deptId"]).strip()
        if new_dept and not db.query(ErpDepartment).filter(ErpDepartment.id == new_dept).first():
            raise ValueError("이동할 부서를 찾을 수 없습니다.")
        if new_dept != old_dept:
            # 다른 부서로 옮기면 원래 부서의 리더 자리는 비운다
            for d in db.query(ErpDepartment).filter(ErpDepartment.manager_emp_id == emp.emp_id).all():
                if d.id != new_dept:
                    d.manager_emp_id = ""
                    d.manager_name = ""
                    touched.add(d.id)
            emp.dept_id = new_dept
        if new_dept:
            touched.add(new_dept)

    if bool(payload.get("makeLeader")):
        if not emp.dept_id:
            raise ValueError("부서에 배치한 뒤 리더로 지정할 수 있습니다.")
        d = db.query(ErpDepartment).filter(ErpDepartment.id == emp.dept_id).first()
        if d is not None:
            d.manager_emp_id = emp.emp_id
            d.manager_name = emp.name
            touched.add(d.id)
    if bool(payload.get("clearLeader")):
        for d in db.query(ErpDepartment).filter(ErpDepartment.manager_emp_id == emp.emp_id).all():
            d.manager_emp_id = ""
            d.manager_name = ""
            touched.add(d.id)

    role_id = str(payload.get("roleId") or "").strip()
    if role_id:
        role = db.query(ErpJobRole).filter(ErpJobRole.id == role_id).first()
        if role is None:
            raise ValueError("지정할 직무 역할을 찾을 수 없습니다.")
        emp.role_id = role.id
        _sync_linked_user_role(db, emp, role)

    db.flush()
    changed = recompute_reporting_lines(db, touched or None)
    if not emp.dept_id:
        emp.manager_emp_id = ""
    db.commit()
    return {"ok": True, "empId": emp.emp_id, "deptId": emp.dept_id or "", "reportingLinesChanged": changed}
