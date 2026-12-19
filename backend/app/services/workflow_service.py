"""TechMentor-compatible DAG Workflow engine + real-time 4-rule Bottleneck Radar."""

from __future__ import annotations

import copy
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import (
    ErpPlmSyncOutbox,
    ErpWorkflowBlueprint,
    ErpWorkflowCase,
    ErpWorkflowCaseCycle,
    ErpWorkflowCaseEvent,
    ErpWorkflowCaseTask,
    ErpWorkflowVersion,
    User,
)
from app.services.plm_bridge_service import enqueue_safety_evidence_callback


def canonical_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class WorkflowConflictError(ValueError):
    """Raised when optimistic version locks or deletion constraints collide."""


VALID_NODE_TYPES = {"REVIEW", "APPROVE", "CONSENSUS", "CC"}
VALID_COMPLETIONS = {"ALL", "ANY", "QUORUM"}


def validate_workflow_definition(defn: dict[str, Any]) -> dict[str, Any]:
    raw_nodes = list((defn or {}).get("nodes") or [])
    if not raw_nodes:
        raise ValueError("최소 1개 이상의 워크플로우 노드가 필요합니다.")

    seen_keys: set[str] = set()
    normalized_nodes: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_nodes):
        if not isinstance(raw, dict):
            raise ValueError(f"노드 #{idx + 1} 형식이 올바르지 않습니다.")
        key = str(raw.get("key") or "").strip()
        title = str(raw.get("title") or "").strip()
        if not key:
            raise ValueError(f"노드 #{idx + 1}의 key가 비어 있습니다.")
        if key in seen_keys:
            raise ValueError(f"중복된 노드 key가 있습니다: {key}")
        seen_keys.add(key)
        if not title:
            raise ValueError(f"노드 '{key}'의 제목(title)을 입력하세요.")

        ntype = str(raw.get("type") or "REVIEW").strip().upper()
        if ntype not in VALID_NODE_TYPES:
            raise ValueError(f"노드 '{key}'의 유형({ntype})이 올바르지 않습니다.")

        completion = str(raw.get("completion") or "ALL").strip().upper()
        if completion not in VALID_COMPLETIONS:
            raise ValueError(f"노드 '{key}'의 완료 조건({completion})이 올바르지 않습니다.")

        quorum_raw = raw.get("quorum")
        quorum_val: int | None = None
        if completion == "QUORUM":
            try:
                quorum_val = max(1, int(quorum_raw or 1))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"노드 '{key}'의 정족수(quorum)는 1 이상 정수여야 합니다.") from exc

        try:
            sla_hours = max(1, int(raw.get("sla_hours") or 24))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"노드 '{key}'의 SLA 시간은 1 이상 정수여야 합니다.") from exc

        sys_owner = str(raw.get("system") or "JEOLSEMIEIN").strip().upper()
        if sys_owner not in {"JEOLSEMIEIN", "TECHMENTOR"}:
            sys_owner = "JEOLSEMIEIN"

        raw_assignees = raw.get("assignee_ids") or raw.get("assigneeIds") or []
        assignee_ids: list[int] = []
        for aid in raw_assignees:
            try:
                iv = int(aid)
                if iv > 0 and iv not in assignee_ids:
                    assignee_ids.append(iv)
            except (TypeError, ValueError):
                continue

        node_obj: dict[str, Any] = {
            "key": key,
            "title": title,
            "role": str(raw.get("role") or "").strip(),
            "dept": str(raw.get("dept") or "공통").strip() or "공통",
            "type": ntype,
            "after": [],
            "sla_hours": sla_hours,
            "system": sys_owner,
            "completion": completion,
        }
        if quorum_val is not None:
            node_obj["quorum"] = quorum_val
        if assignee_ids:
            node_obj["assignee_ids"] = assignee_ids
        # Sprint 7-4: 조직도 기반 동적 결재자 (기안자 팀장 · 부서장 · HR 관리자 · 직무 역할)
        rule = str(raw.get("assignee_rule") or raw.get("assigneeRule") or "").strip().upper()
        if rule and rule != "FIXED_USER":
            if rule not in {"REQUESTER_TEAM_LEAD", "DEPT_HEAD", "HR_ADMIN", "ROLE_NAME"}:
                raise ValueError(f"노드 '{key}'의 결재자 규칙({rule})이 올바르지 않습니다.")
            node_obj["assignee_rule"] = rule
            role_nm = str(raw.get("assignee_role") or raw.get("assigneeRole") or "").strip()
            if rule == "ROLE_NAME":
                if not role_nm:
                    raise ValueError(f"노드 '{key}'는 ROLE_NAME 규칙에 직무 역할명(assignee_role)이 필요합니다.")
                node_obj["assignee_role"] = role_nm
        when_expr = str(raw.get("when") or "").strip()
        if when_expr:
            node_obj["when"] = when_expr
        if isinstance(raw.get("rework"), list):
            node_obj["_raw_rework"] = raw.get("rework")
        node_obj["_raw_after"] = list(raw.get("after") or [])
        normalized_nodes.append(node_obj)

    for n in normalized_nodes:
        dedup_after: list[str] = []
        for dep in n.pop("_raw_after"):
            dep_k = str(dep or "").strip()
            if not dep_k or dep_k == n["key"]:
                if dep_k == n["key"]:
                    raise ValueError(f"노드 '{n['key']}'가 자기 자신을 선행 노드로 참조할 수 없습니다.")
                continue
            if dep_k not in seen_keys:
                raise ValueError(f"노드 '{n['key']}'의 선행 노드 '{dep_k}'를 찾을 수 없습니다.")
            if dep_k not in dedup_after:
                dedup_after.append(dep_k)
        n["after"] = dedup_after

        raw_rw = n.pop("_raw_rework", None)
        if raw_rw is not None:
            reworks: list[dict[str, str]] = []
            for r in raw_rw:
                if not isinstance(r, dict):
                    continue
                target_k = str(r.get("after_node_key") or r.get("afterNodeKey") or "").strip()
                if target_k and target_k in seen_keys:
                    reworks.append(
                        {
                            "after_node_key": target_k,
                            "label": str(r.get("label") or "").strip() or "반려 회송",
                        }
                    )
            if reworks:
                n["rework"] = reworks

    # DAG cycle detection using Kahn's topological sort
    indeg: dict[str, int] = {n["key"]: len(n["after"]) for n in normalized_nodes}
    children: dict[str, list[str]] = defaultdict(list)
    for n in normalized_nodes:
        for p in n["after"]:
            children[p].append(n["key"])
    queue = [k for k, d in indeg.items() if d == 0]
    visited = 0
    while queue:
        cur = queue.pop(0)
        visited += 1
        for nxt in children[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if visited != len(normalized_nodes):
        cyclic = [k for k, d in indeg.items() if d > 0]
        raise ValueError(f"워크플로우 정의에 순환 참조(Cycle)가 존재합니다: {', '.join(cyclic)}")

    req_docs = [str(d).strip() for d in ((defn or {}).get("required_documents") or (defn or {}).get("requiredDocuments") or []) if str(d).strip()]
    out: dict[str, Any] = {
        "nodes": normalized_nodes,
        "required_documents": req_docs,
    }
    raw_layout = (defn or {}).get("layout")
    if isinstance(raw_layout, dict):
        clean_layout: dict[str, dict[str, float]] = {}
        for k, pos in raw_layout.items():
            if k in seen_keys and isinstance(pos, dict) and "x" in pos and "y" in pos:
                try:
                    clean_layout[k] = {"x": float(pos["x"]), "y": float(pos["y"])}
                except (TypeError, ValueError):
                    continue
        if clean_layout:
            out["layout"] = clean_layout
    return out


def _node(
    key: str,
    title: str,
    role: str,
    dept: str,
    node_type: str = "REVIEW",
    after: list[str] | None = None,
    sla_hours: int = 24,
    system: str = "JEOLSEMIEIN",
) -> dict[str, Any]:
    return {
        "key": key,
        "title": title,
        "role": role,
        "dept": dept,
        "type": node_type,
        "after": after or [],
        "sla_hours": sla_hours,
        "system": system,
    }


STANDARD_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "code": "ENG-02",
        "category": "ENG",
        "name": "설계변경 실행 ECO (TechMentor Federated)",
        "description": "TechMentor PLM의 Flexible BOM 변경을 이어받아 자재·생산·구매·원가 병렬 영향평가 후 CCB·최종 승인 및 ECN 배포를 완료합니다.",
        "nodes": [
            _node("review_1", "설계검토 · BOM Fork", "설계 검토자", "설계", "REVIEW", [], 12, "TECHMENTOR"),
            _node("erp_inv", "자재 재고·소진(Use-Up)", "자재 담당", "자재", "REVIEW", ["review_1"], 16, "JEOLSEMIEIN"),
            _node("erp_prod", "M-BOM · 공정 라우팅", "생산 담당", "생산", "REVIEW", ["review_1"], 24, "JEOLSEMIEIN"),
            _node("erp_purch", "단가·대체품·발주영향", "구매 담당", "구매", "REVIEW", ["review_1"], 18, "JEOLSEMIEIN"),
            _node("erp_cost", "표준원가·세무영향", "CFO · 관리임원", "경영", "REVIEW", ["review_1"], 24, "JEOLSEMIEIN"),
            _node("ccb", "변경관리위원회(CCB) 합의", "CCB 위원", "품질", "CONSENSUS", ["erp_inv", "erp_prod", "erp_purch", "erp_cost"], 12, "JEOLSEMIEIN"),
            _node("approval", "최종 승인 · ECN 배포", "대표자 · 최종승인자", "경영", "APPROVE", ["ccb"], 12, "TECHMENTOR"),
            _node("reference", "전 부서 ECN 통보", "참고자", "공통", "CC", ["approval"], 4, "JEOLSEMIEIN"),
        ],
        "required_documents": ["ECO 변경 계획서", "Flexible BOM Diff", "표준원가 영향표", "재고처분 정책서"],
    },
    {
        "code": "ENG-01",
        "category": "ENG",
        "name": "설계변경 요청 ECR",
        "description": "영업·품질·AS 현장에서 제기된 개선/결함 요청을 설계·품질·생산이 검토해 ECO 승격 여부를 결정합니다.",
        "nodes": [
            _node("review_1", "발의 · 설계 타당성", "설계 검토자", "설계", "REVIEW", [], 24, "TECHMENTOR"),
            _node("review_2", "품질 안전·신뢰성", "품질 검토자", "품질", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("review_3", "생산 공정 적용성", "생산 검토자", "생산", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("approval", "ECR 채택 승인", "최종 승인자", "경영", "APPROVE", ["review_1", "review_2", "review_3"], 12, "TECHMENTOR"),
            _node("reference", "관련 부서 통보", "참고자", "공통", "CC", ["approval"], 4, "JEOLSEMIEIN"),
        ],
        "required_documents": ["변경 요청서", "변경 영향 자료"],
    },
    {
        "code": "ENG-03",
        "category": "ENG",
        "name": "설계변경 통보 ECN",
        "description": "승인된 ECO를 생산·구매·자재·AS에 공식 통보하고 Effectivity 기준을 확정합니다.",
        "nodes": [
            _node("review_1", "설계 적용범위 확정", "설계 담당", "설계", "REVIEW", [], 12, "TECHMENTOR"),
            _node("review_2", "생산 로트 적용 준비", "생산 담당", "생산", "REVIEW", [], 16, "JEOLSEMIEIN"),
            _node("approval", "ECN 공식 배포 승인", "최종 승인자", "경영", "APPROVE", ["review_1", "review_2"], 8, "TECHMENTOR"),
            _node("reference", "협력사·AS 통보", "참고자", "공통", "CC", ["approval"], 4, "JEOLSEMIEIN"),
        ],
        "required_documents": ["승인된 변경 근거", "적용 범위(Effectivity)"],
    },
    {
        "code": "QUA-02",
        "category": "QUA",
        "name": "부적합 보고 NCR · 처분",
        "description": "수입·공정·출하 검사 불합격 시 격리·처분(반품/재작업/특채)을 심의하고 필요 시 ECR로 연계합니다.",
        "nodes": [
            _node("review_1", "품질 부적합 원인조사", "품질 담당", "품질", "REVIEW", [], 12, "JEOLSEMIEIN"),
            _node("review_2", "설계 영향·특채 검토", "설계 담당", "설계", "REVIEW", [], 16, "TECHMENTOR"),
            _node("approval", "MRB 처분 최종 승인", "품질 책임자", "품질", "APPROVE", ["review_1", "review_2"], 12, "JEOLSEMIEIN"),
            _node("reference", "구매·생산 통보", "참고자", "공통", "CC", ["approval"], 4, "JEOLSEMIEIN"),
        ],
        "required_documents": ["부적합 근거", "처분 계획서"],
    },
    {
        "code": "QUA-03",
        "category": "QUA",
        "name": "시정·예방 조치 CAPA 8D",
        "description": "반복 불량 또는 고객 클레임 근본 원인 제거(8D) 및 재발 방지 표준화 워크플로우입니다.",
        "nodes": [
            _node("review_1", "근본원인(5-Why) 분석", "품질 담당", "품질", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("review_2", "공정 시정조치 실행", "생산 담당", "생산", "REVIEW", ["review_1"], 36, "JEOLSEMIEIN"),
            _node("approval", "유효성 검증 승인", "최종 승인자", "품질", "APPROVE", ["review_2"], 16, "JEOLSEMIEIN"),
            _node("reference", "전사 표준 개정 통보", "참고자", "공통", "CC", ["approval"], 4, "JEOLSEMIEIN"),
        ],
        "required_documents": ["원인 분석", "조치 및 효과 검증"],
    },
    {
        "code": "PRD-06",
        "category": "PRD",
        "name": "양산 이관 · 제조 준비",
        "description": "신제품/개선 모델의 설계(E-BOM)→제조(M-BOM)·작업표준·자재발주 양산 준비 완료 승인.",
        "nodes": [
            _node("review_1", "설계 도면·BOM 인계", "설계 담당", "설계", "REVIEW", [], 16, "TECHMENTOR"),
            _node("review_2", "공정표·지그 준비", "생산 담당", "생산", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("review_3", "초도품 품질(FAI) 검증", "품질 담당", "품질", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("review_4", "초도 물량 자재 확보", "구매 담당", "구매", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("approval", "양산 승인(SOP)", "최종 승인자", "경영", "APPROVE", ["review_1", "review_2", "review_3", "review_4"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["이관 자료", "제조 준비 검토서"],
    },
    {
        "code": "SUP-01",
        "category": "SUP",
        "name": "신규 공급업체 등록 · 변경",
        "description": "신규 협력사의 사업자·신용·품질 평가를 거쳐 ERP 거래처 마스터 및 발주 자격을 부여합니다.",
        "nodes": [
            _node("review_1", "구매 단가·납기 평가", "구매 담당", "구매", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("review_2", "품질 시스템(ISO) 심사", "품질 담당", "품질", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("approval", "협력사 등록 승인", "관리임원 · CFO", "경영", "APPROVE", ["review_1", "review_2"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["업체 평가표", "적용 품목 목록"],
    },
    {
        "code": "SAL-01",
        "category": "SAL",
        "name": "수주 여신초과 · 특수가 승인",
        "description": "거래처 여신한도 초과 수주 또는 목표 마진 미달 견적의 예외 승인 절차를 진행합니다.",
        "nodes": [
            _node("review_1", "영업 수주·납기 검토", "영업 담당", "영업", "REVIEW", [], 8, "JEOLSEMIEIN"),
            _node("review_2", "미수금·여신 한도 심사", "경리담당 · CFO", "경영", "REVIEW", [], 12, "JEOLSEMIEIN"),
            _node("approval", "수주 예외 최종 승인", "대표자 · CFO", "경영", "APPROVE", ["review_1", "review_2"], 8, "JEOLSEMIEIN"),
        ],
        "required_documents": ["견적서 원가표", "거래처 채권 현황"],
    },
    {
        "code": "PUR-01",
        "category": "PUR",
        "name": "구매 발주(PO) 예산 초과 승인",
        "description": "기준 단가 대비 5% 이상 상승 또는 전결 한도 초과 발주 건을 검토·승인합니다.",
        "nodes": [
            _node("review_1", "발주 사양·단가 비교", "구매 담당", "구매", "REVIEW", [], 12, "JEOLSEMIEIN"),
            _node("review_2", "자재 소요·재고 적정성", "자재 담당", "자재", "REVIEW", [], 12, "JEOLSEMIEIN"),
            _node("approval", "고액 발주 최종 승인", "CFO · 대표자", "경영", "APPROVE", ["review_1", "review_2"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["비교 견적서 2부", "MRP 소요 근거"],
    },
    {
        "code": "INV-01",
        "category": "INV",
        "name": "재고 실사 차이 조정 · 폐기",
        "description": "실사 차이 조정 및 장기체화/불량 재고 폐기(세무상 손금산입 증빙 확보)를 승인합니다.",
        "nodes": [
            _node("review_1", "자재 실사 차이 확인", "자재 담당", "자재", "REVIEW", [], 16, "JEOLSEMIEIN"),
            _node("review_2", "세무 증빙·손실 회계 검토", "경리담당", "경영", "REVIEW", ["review_1"], 16, "JEOLSEMIEIN"),
            _node("approval", "재고 폐기·조정 승인", "대표자 · CFO", "경영", "APPROVE", ["review_2"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["재고실사 차이표", "폐기 사진·확인서"],
    },
    {
        "code": "INV-02",
        "category": "INV",
        "name": "다중 창고 간 재고 이동 승인",
        "description": "창고·로케이션 간 대량 재고 이동 및 반출입 시 자재·생산/품질 합의를 거쳐 출고·입고 확정합니다.",
        "nodes": [
            _node("review_1", "출고 창고·Lot 확인", "자재 담당", "자재", "REVIEW", [], 8, "JEOLSEMIEIN"),
            _node("approval", "입고 창고·이동 최종 승인", "자재·생산 책임자", "자재", "APPROVE", ["review_1"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["창고 이동 요청서", "Lot 바코드 스캔 내역"],
    },
    {
        "code": "AS-01",
        "category": "AS",
        "name": "AS 무상 보증 · 리콜 클레임",
        "description": "보증 기간 외 특별 무상 수리 또는 다발성 클레임 리콜 전환 여부를 승인합니다.",
        "nodes": [
            _node("review_1", "AS 현장 진단 · S-BOM", "AS 담당", "AS", "REVIEW", [], 12, "JEOLSEMIEIN"),
            _node("review_2", "품질 불량 연계 검토", "품질 담당", "품질", "REVIEW", [], 16, "JEOLSEMIEIN"),
            _node("approval", "무상 클레임 승인", "관리임원", "경영", "APPROVE", ["review_1", "review_2"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["시리얼 보증 이력", "고장 진단 리포트"],
    },
    {
        "code": "FIN-01",
        "category": "FIN",
        "name": "월간 원가 · 재무 마감 잠금",
        "description": "매월 원장·재고·급여 정산 완료 후 회계/재고 기간 잠금(`Period Lock`)을 실행합니다.",
        "nodes": [
            _node("review_1", "자재 기말재고 확정", "자재 담당", "자재", "REVIEW", [], 24, "JEOLSEMIEIN"),
            _node("review_2", "세무·원장 전표 검증", "경리담당", "경영", "REVIEW", ["review_1"], 24, "JEOLSEMIEIN"),
            _node("approval", "월마감 잠금 최종 승인", "CFO · 대표자", "경영", "APPROVE", ["review_2"], 12, "JEOLSEMIEIN"),
        ],
        "required_documents": ["시산표", "기말 재고자산 명세서"],
    },
]


def _pick_assignee_for_dept(users: list[User], dept: str, role_label: str) -> tuple[int | None, str]:
    if not users:
        return None, dept
    for u in users:
        r = str(u.role or "")
        if dept == "경영" and r in {"대표자", "CFO", "관리임원"}:
            return u.id, u.name
        if role_label and any(tok in r for tok in role_label.split()):
            return u.id, u.name
    for u in users:
        if u.role in {"경리담당", "대표자"}:
            return u.id, u.name
    return users[0].id, users[0].name


def seed_workflow_blueprints_and_samples(db: Session) -> None:
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()
    admin_user = users[0] if users else None
    admin_id = admin_user.id if admin_user else 1
    admin_name = admin_user.name if admin_user else "김대표"

    if db.query(ErpWorkflowBlueprint).count() == 0:
        for bp in STANDARD_BLUEPRINTS:
            wf_id = str(uuid4())
            ver_id = str(uuid4())
            defn = {"nodes": bp["nodes"], "required_documents": bp["required_documents"]}
            c_hash = canonical_hash(defn)
            db.add(
                ErpWorkflowBlueprint(
                    id=wf_id,
                    blueprint_code=bp["code"],
                    category=bp["category"],
                    name=bp["name"],
                    description=bp["description"],
                    draft_json=defn,
                    version=1,
                    state="PUBLISHED",
                    published_version_id=ver_id,
                    created_by=admin_id,
                )
            )
            db.add(
                ErpWorkflowVersion(
                    id=ver_id,
                    workflow_id=wf_id,
                    number=1,
                    name=bp["name"],
                    description=bp["description"],
                    definition_json=defn,
                    content_hash=c_hash,
                    published_by=admin_id,
                )
            )
        db.flush()

    if db.query(ErpWorkflowCase).count() == 0:
        now = datetime.now(timezone.utc)
        staff_user = next((u for u in users if u.role == "경리담당"), admin_user)
        tax_user = next((u for u in users if "세무" in u.role), admin_user)

        # Sample Case 1: TechMentor Federated ECO (STRAGGLER + OVERDUE bottleneck on Purchasing!)
        c1 = create_workflow_case(
            db=db,
            blueprint_code="ENG-02",
            title="[TechMentor ECO-2026-041] 차세대 제어기 MCU 대체 변경 (PRD-CTRL-01)",
            author=admin_user,
            body="핵심 MCU 단종 위험에 따른 핀호환 신형 칩 변경. TechMentor Flexible BOM Rev.B 스냅샷 기준 자재·생산·구매·원가 병렬 검토 요청.",
            facts={
                "itemCode": "PRD-CTRL-01",
                "unitCostDeltaKrw": -4200,
                "disposition": "USE_UP",
                "effectivity": "LOT-2026-12 이후 전량",
            },
            priority="URGENT",
            external_source="TECHMENTOR",
            external_case_id="TM-ECO-2026-041",
            external_node_key="erp_impact",
            manifest_hash=canonical_hash({"eco": "TM-ECO-2026-041", "rev": "B"}),
            pre_completed_keys=["review_1"],
        )
        c1_tasks = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.case_id == c1.id).all()
        for t in c1_tasks:
            if t.node_key in {"erp_inv", "erp_prod", "erp_cost"}:
                t.state = "APPROVED"
                t.started_at = now - timedelta(hours=36)
                t.completed_at = now - timedelta(hours=26)
            elif t.node_key == "erp_purch":
                t.state = "PENDING"
                t.assignee_id = staff_user.id if staff_user else t.assignee_id
                t.assignee_name = "김구매 (구매팀)"
                t.started_at = now - timedelta(hours=37)
                t.due_at = now - timedelta(hours=19)  # +19h SLA OVERDUE + STRAGGLER!

        # Sample Case 2: Rework Loop on NCR (QUA-02)
        c2 = create_workflow_case(
            db=db,
            blueprint_code="QUA-02",
            title="[NCR-2026-019] 전원모듈(ASM-PWR-02) 수입검사 콘덴서 내압 미달",
            author=tax_user,
            body="입고 Lot-2612-A 샘플 20개 중 3개 내압 규격 미달(420V < 450V). 설계 특채 불가로 반품 처분 전환 재상신 대기.",
            facts={"itemCode": "ASM-PWR-02", "lotNo": "LOT-2612-A", "defectQty": 3},
            priority="HIGH",
        )
        c2.cycle = 2
        c2.version = 2
        c2.state = "REWORK"
        c2_tasks = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.case_id == c2.id).all()
        for t in c2_tasks:
            if t.node_key == "review_1":
                t.state = "APPROVED"
                t.started_at = now - timedelta(hours=20)
                t.completed_at = now - timedelta(hours=14)
            elif t.node_key == "review_2":
                t.state = "REJECTED"
                t.started_at = now - timedelta(hours=18)
                t.due_at = now - timedelta(hours=2)
                t.hold_reason = "설계 내압 안전율 미충족으로 특채 불가 — 공급사 반품 재발주 요망"

        # Sample Case 3: Sales Credit Approval (SAL-01) On Hold
        c3 = create_workflow_case(
            db=db,
            blueprint_code="SAL-01",
            title="[SAL-2026-088] (주)한빛솔루션 연간 제어기 200대 수주 여신초과 예외 승인",
            author=admin_user,
            body="여신한도 1억원 초과(누적 미수금 포함 1.35억) 건에 대한 선수금 30% 조건부 승인 검토.",
            facts={"partner": "(주)한빛솔루션", "orderAmountKrw": 84_000_000},
            priority="NORMAL",
        )
        c3_tasks = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.case_id == c3.id).all()
        for t in c3_tasks:
            if t.node_key == "review_1":
                t.state = "APPROVED"
                t.started_at = now - timedelta(hours=10)
                t.completed_at = now - timedelta(hours=7)
            elif t.node_key == "review_2":
                t.state = "ON_HOLD"
                t.started_at = now - timedelta(hours=9)
                t.due_at = now + timedelta(hours=3)
                t.hold_reason = "선수금 30% 입금 확인서 첨부 대기 중"

        # Sample Case 4: Completed Purchase PO Approval (PUR-01)
        c4 = create_workflow_case(
            db=db,
            blueprint_code="PUR-01",
            title="[PUR-2026-112] 알루미늄 하우징(RAW-HSG-04) 긴급 발주 단가 승인",
            author=staff_user,
            body="환율 상승 반영 6.2% 단가 인상분 긴급 승인 및 발주 확정 완료.",
            facts={"itemCode": "RAW-HSG-04", "poAmountKrw": 24_500_000},
            priority="NORMAL",
        )
        c4.state = "SUCCEEDED"
        for t in db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.case_id == c4.id).all():
            t.state = "REFERENCE" if t.node_type == "CC" else "APPROVED"
            t.started_at = now - timedelta(hours=28)
            t.completed_at = now - timedelta(hours=20)
        db.add(
            ErpWorkflowCaseEvent(
                id=str(uuid4()),
                case_id=c4.id,
                cycle_id=db.query(ErpWorkflowCaseCycle.id).filter(ErpWorkflowCaseCycle.case_id == c4.id).scalar() or "",
                actor_id=admin_id,
                actor_name=admin_name,
                action="SUCCEEDED",
                comment="전체 결재 완료 및 발주 확정",
                case_version=c4.version,
            )
        )
        db.flush()


def list_blueprints(db: Session) -> list[dict[str, Any]]:
    rows = db.query(ErpWorkflowBlueprint).order_by(ErpWorkflowBlueprint.blueprint_code.asc()).all()
    return [
        {
            "id": r.id,
            "code": r.blueprint_code,
            "category": r.category,
            "name": r.name,
            "description": r.description,
            "version": r.version,
            "state": r.state,
            "publishedVersionId": r.published_version_id,
            "definition": copy.deepcopy(r.draft_json or {"nodes": [], "required_documents": []}),
            "updatedAt": r.updated_at.isoformat() if r.updated_at else "",
        }
        for r in rows
    ]


def list_workflow_directory(db: Session) -> list[dict[str, Any]]:
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role,
            "kind": u.kind,
            "avatarColor": u.avatar_color,
        }
        for u in users
    ]


def _serialize_blueprint(bp: ErpWorkflowBlueprint) -> dict[str, Any]:
    return {
        "id": bp.id,
        "code": bp.blueprint_code,
        "category": bp.category,
        "name": bp.name,
        "description": bp.description,
        "version": bp.version,
        "state": bp.state,
        "publishedVersionId": bp.published_version_id,
        "definition": copy.deepcopy(bp.draft_json or {"nodes": [], "required_documents": []}),
        "updatedAt": bp.updated_at.isoformat() if bp.updated_at else "",
    }


def create_blueprint(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    code = str(payload.get("code") or "").strip().upper()
    if not code:
        raise ValueError("블루프린트 코드를 입력하세요.")
    if db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.blueprint_code == code).first():
        raise ValueError("동일한 블루프린트 코드가 이미 존재합니다.")
    wf_id = str(uuid4())
    defn = validate_workflow_definition(
        {
            "nodes": payload.get("nodes") or [],
            "required_documents": payload.get("requiredDocuments") or payload.get("required_documents") or [],
            "layout": payload.get("layout"),
        }
    )
    publish_now = payload.get("publishNow")
    should_publish = True if publish_now is None else bool(publish_now)
    ver_id = str(uuid4()) if should_publish else None
    bp = ErpWorkflowBlueprint(
        id=wf_id,
        blueprint_code=code,
        category=str(payload.get("category") or code[:3]).upper(),
        name=str(payload.get("name") or code).strip(),
        description=str(payload.get("description") or "").strip(),
        draft_json=copy.deepcopy(defn),
        version=1,
        state="PUBLISHED" if should_publish else "DRAFT",
        published_version_id=ver_id,
        created_by=actor.id,
    )
    db.add(bp)
    if should_publish and ver_id:
        ver = ErpWorkflowVersion(
            id=ver_id,
            workflow_id=wf_id,
            number=1,
            name=bp.name,
            description=bp.description,
            definition_json=copy.deepcopy(defn),
            content_hash=canonical_hash(defn),
            published_by=actor.id,
        )
        db.add(ver)
    db.commit()
    db.refresh(bp)
    return _serialize_blueprint(bp)


def update_blueprint_draft(db: Session, wf_id: str, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    _ = actor
    bp = db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.id == wf_id).first()
    if not bp:
        raise ValueError("블루프린트를 찾을 수 없습니다.")
    if bp.state == "RETIRED":
        raise WorkflowConflictError("종료(RETIRED)된 블루프린트는 수정할 수 없습니다.")
    exp = payload.get("expectedVersion")
    if exp is not None and int(exp) != bp.version:
        raise WorkflowConflictError(f"다른 사용자가 먼저 블루프린트를 수정했습니다 (현재 v{bp.version}). 새로고침 후 다시 시도하세요.")

    defn = validate_workflow_definition(
        {
            "nodes": payload.get("nodes") or [],
            "required_documents": payload.get("requiredDocuments") or payload.get("required_documents") or [],
            "layout": payload.get("layout"),
        }
    )
    if payload.get("name") is not None:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("블루프린트 이름을 입력하세요.")
        bp.name = name
    if payload.get("description") is not None:
        bp.description = str(payload.get("description") or "").strip()
    if payload.get("category") is not None:
        cat = str(payload.get("category") or "").strip().upper()
        if cat:
            bp.category = cat
    bp.draft_json = copy.deepcopy(defn)
    flag_modified(bp, "draft_json")
    bp.version += 1
    bp.state = "DRAFT"
    bp.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(bp)
    return _serialize_blueprint(bp)


def publish_blueprint(
    db: Session,
    wf_id: str,
    actor: User,
    expected_version: int | None = None,
) -> dict[str, Any]:
    bp = db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.id == wf_id).first()
    if not bp:
        raise ValueError("블루프린트를 찾을 수 없습니다.")
    if bp.state == "RETIRED":
        raise WorkflowConflictError("종료(RETIRED)된 블루프린트는 게시할 수 없습니다.")
    if expected_version is not None and int(expected_version) != bp.version:
        raise WorkflowConflictError(f"다른 사용자가 먼저 블루프린트를 수정했습니다 (현재 v{bp.version}). 새로고침 후 다시 시도하세요.")

    defn = validate_workflow_definition(bp.draft_json or {"nodes": []})
    latest_ver = (
        db.query(ErpWorkflowVersion)
        .filter(ErpWorkflowVersion.workflow_id == bp.id)
        .order_by(ErpWorkflowVersion.number.desc())
        .first()
    )
    next_num = (latest_ver.number + 1) if latest_ver else 1

    bp.draft_json = copy.deepcopy(defn)
    flag_modified(bp, "draft_json")
    bp.version += 1
    bp.state = "PUBLISHED"
    ver_id = str(uuid4())
    bp.published_version_id = ver_id
    bp.updated_at = datetime.now(timezone.utc)
    db.add(
        ErpWorkflowVersion(
            id=ver_id,
            workflow_id=bp.id,
            number=next_num,
            name=bp.name,
            description=bp.description,
            definition_json=copy.deepcopy(defn),
            content_hash=canonical_hash(defn),
            published_by=actor.id,
        )
    )
    db.commit()
    db.refresh(bp)
    return {
        "ok": True,
        "version": bp.version,
        "publishedVersionNumber": next_num,
        "publishedVersionId": ver_id,
        "blueprint": _serialize_blueprint(bp),
    }


def retire_blueprint(db: Session, wf_id: str) -> dict[str, Any]:
    bp = db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.id == wf_id).first()
    if not bp:
        raise ValueError("블루프린트를 찾을 수 없습니다.")
    bp.state = "RETIRED"
    bp.version += 1
    bp.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(bp)
    return _serialize_blueprint(bp)


def delete_blueprint(db: Session, wf_id: str) -> dict[str, Any]:
    bp = db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.id == wf_id).first()
    if not bp:
        raise ValueError("블루프린트를 찾을 수 없습니다.")
    case_cnt = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.blueprint_code == bp.blueprint_code).count()
    if case_cnt > 0:
        raise WorkflowConflictError(
            f"이미 생성된 워크플로우 케이스({case_cnt}건)가 있어 삭제할 수 없습니다. 대신 종료(RETIRE)하세요."
        )
    db.query(ErpWorkflowVersion).filter(ErpWorkflowVersion.workflow_id == bp.id).delete()
    db.delete(bp)
    db.commit()
    return {"ok": True, "deletedId": wf_id}


def _next_case_no(db: Session, blueprint_code: str) -> str:
    prefix = f"WF-{blueprint_code.split('-')[0]}-{datetime.now(timezone.utc):%y%m}"
    cnt = db.query(ErpWorkflowCase).count() + 1
    candidate = f"{prefix}-{cnt:03d}"
    while db.query(ErpWorkflowCase).filter(ErpWorkflowCase.case_no == candidate).first():
        cnt += 1
        candidate = f"{prefix}-{cnt:03d}"
    return candidate


def _unlock_ready_tasks(tasks: list[ErpWorkflowCaseTask], now: datetime) -> None:
    state_by_key = {t.node_key: t.state for t in tasks}
    for t in tasks:
        if t.state != "WAITING":
            continue
        # parents stored dynamically in hold_reason? No, pass definition separately or inspect edges.
        # Kept for callers with definition map below.
    _ = state_by_key


def _sync_dag_unlocks(tasks: list[ErpWorkflowCaseTask], defn_nodes: list[dict[str, Any]], now: datetime) -> None:
    node_meta = {n["key"]: n for n in defn_nodes}
    state_by_key = {t.node_key: t.state for t in tasks}
    for t in tasks:
        if t.state != "WAITING":
            continue
        parents = list((node_meta.get(t.node_key) or {}).get("after") or [])
        if all(state_by_key.get(p) in {"APPROVED", "SKIPPED"} for p in parents):
            if t.node_type == "CC":
                t.state = "REFERENCE"
                t.started_at = now
                t.completed_at = now
            else:
                t.state = "PENDING"
                t.started_at = now
                t.due_at = now + timedelta(hours=max(1, int(t.sla_hours or 24)))


def create_workflow_case(
    db: Session,
    *,
    blueprint_code: str,
    title: str,
    author: User | None,
    body: str = "",
    facts: dict[str, Any] | None = None,
    priority: str = "NORMAL",
    external_source: str = "",
    external_case_id: str = "",
    external_node_key: str = "",
    manifest_hash: str = "",
    pre_completed_keys: list[str] | None = None,
) -> ErpWorkflowCase:
    bp = db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.blueprint_code == blueprint_code).first()
    if not bp or not bp.published_version_id:
        raise ValueError(f"발행된 워크플로우 블루프린트({blueprint_code})를 찾을 수 없습니다.")
    if bp.state == "RETIRED":
        raise ValueError(f"종료(RETIRED)된 워크플로우 블루프린트({blueprint_code})로는 기안할 수 없습니다.")
    ver = db.query(ErpWorkflowVersion).filter(ErpWorkflowVersion.id == bp.published_version_id).first()
    if not ver:
        raise ValueError("블루프린트 발행 버전을 찾을 수 없습니다.")

    now = datetime.now(timezone.utc)
    defn = copy.deepcopy(ver.definition_json or {"nodes": []})
    nodes = list(defn.get("nodes") or [])
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()
    user_by_id = {u.id: u for u in users}

    case_id = str(uuid4())
    cycle_id = str(uuid4())
    author_id = author.id if author else 0
    author_name = author.name if author else "시스템"
    case = ErpWorkflowCase(
        id=case_id,
        case_no=_next_case_no(db, blueprint_code),
        title=title.strip(),
        blueprint_code=blueprint_code,
        published_version_id=ver.id,
        author_id=author_id,
        author_name=author_name,
        version=1,
        cycle=1,
        state="ACTIVE",
        priority=priority.upper(),
        external_source=external_source,
        external_case_id=external_case_id,
        external_node_key=external_node_key,
        manifest_hash=manifest_hash,
    )
    cycle_row = ErpWorkflowCaseCycle(
        id=cycle_id,
        case_id=case_id,
        cycle=1,
        body=body.strip(),
        facts_json=facts or {},
        definition_json=defn,
        content_hash=canonical_hash({"body": body, "facts": facts or {}, "def": defn}),
    )
    db.add_all([case, cycle_row])

    pre_done = set(pre_completed_keys or [])
    created_tasks: list[ErpWorkflowCaseTask] = []
    for n in nodes:
        explicit_ids = n.get("assignee_ids") or n.get("assigneeIds") or []
        picked_user = None
        dyn_rule = str(n.get("assignee_rule") or "").strip().upper()
        if dyn_rule and dyn_rule != "FIXED_USER":
            from app.services.hr_retire_guard_service import resolve_dynamic_assignee

            picked_user = resolve_dynamic_assignee(db, author, dyn_rule, users, str(n.get("assignee_role") or ""))
        if picked_user is not None:
            explicit_ids = []
        for aid in explicit_ids:
            try:
                cand = user_by_id.get(int(aid))
            except (TypeError, ValueError):
                cand = None
            if cand is not None:
                picked_user = cand
                break
        if picked_user is not None:
            assignee_id, assignee_name = picked_user.id, picked_user.name
        else:
            assignee_id, assignee_name = _pick_assignee_for_dept(users, str(n.get("dept") or "공통"), str(n.get("role") or ""))
        init_state = "APPROVED" if n["key"] in pre_done else "WAITING"
        t = ErpWorkflowCaseTask(
            id=str(uuid4()),
            case_id=case_id,
            cycle_id=cycle_id,
            node_key=n["key"],
            node_title=n["title"],
            node_type=n.get("type", "REVIEW"),
            dept=n.get("dept", "공통"),
            role_label=n.get("role", ""),
            system_owner=n.get("system", "JEOLSEMIEIN"),
            assignee_id=assignee_id,
            assignee_name=assignee_name,
            state=init_state,
            version=1,
            sla_hours=int(n.get("sla_hours") or 24),
            started_at=(now if init_state == "APPROVED" else None),
            completed_at=(now if init_state == "APPROVED" else None),
        )
        created_tasks.append(t)
        db.add(t)

    _sync_dag_unlocks(created_tasks, nodes, now)
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case_id,
            cycle_id=cycle_id,
            actor_id=author_id,
            actor_name=author_name,
            action="STARTED" if not external_source else f"HANDOFF_{external_source}",
            comment=body[:300] if body else "워크플로우 시작",
            case_version=1,
        )
    )
    db.flush()
    return case


def _propagate_workflow_decision(db: Session, case: ErpWorkflowCase, *, approved: bool, actor: str) -> None:
    """Sync ERP domain entity states when a linked DAG approval workflow finishes or enters rework."""
    from app.models import ErpEcoChangeOrder, ErpSalesOrder, ErpStockCount, ErpWarehouseTransferOrder

    wtr = db.query(ErpWarehouseTransferOrder).filter(ErpWarehouseTransferOrder.workflow_case_id == case.id).first()
    if wtr:
        # 반려 뒤 재상신해서 승인된 이동도 승인 상태로 돌린다
        if approved and wtr.state in {"REQUESTED", "REJECTED"}:
            wtr.state = "APPROVED"
            wtr.approved_by = actor
        elif not approved and wtr.state in {"REQUESTED", "APPROVED"}:
            wtr.state = "REJECTED"

    cnt = db.query(ErpStockCount).filter(ErpStockCount.workflow_case_id == case.id).first()
    if cnt:
        if not approved and cnt.state != "REJECTED" and abs(float(cnt.diff_qty or 0)) > 1e-9:
            # 반려된 실사 차이는 미리 반영한 재고 조정을 되돌린다
            from app.services.inventory_service import record_inventory_txn

            record_inventory_txn(
                db,
                {
                    "txnType": "ADJUST",
                    "txnDate": cnt.count_date,
                    "itemCode": cnt.item_code,
                    "warehouseCode": cnt.warehouse_code,
                    "lotNo": cnt.lot_no,
                    "qty": -float(cnt.diff_qty),
                    "refDocType": "COUNT",
                    "refDocId": f"{cnt.count_no}-REJ",
                    "note": f"실사 차이 조정 반려로 원복 ({cnt.count_no})",
                },
                actor,
                auto_commit=False,
            )
        if approved and cnt.state == "REJECTED" and abs(float(cnt.diff_qty or 0)) > 1e-9:
            # 반려로 되돌렸던 실사 차이를 재상신 승인 때 다시 반영한다
            from app.services.inventory_service import record_inventory_txn

            record_inventory_txn(
                db,
                {
                    "txnType": "ADJUST",
                    "txnDate": cnt.count_date,
                    "itemCode": cnt.item_code,
                    "warehouseCode": cnt.warehouse_code,
                    "lotNo": cnt.lot_no,
                    "qty": float(cnt.diff_qty),
                    "refDocType": "COUNT",
                    "refDocId": f"{cnt.count_no}-RE{case.cycle}",
                    "note": f"실사 차이 재상신 승인으로 다시 반영 ({cnt.count_no})",
                },
                actor,
                auto_commit=False,
            )
        cnt.state = "APPROVED" if approved else "REJECTED"

    so = db.query(ErpSalesOrder).filter(ErpSalesOrder.workflow_case_id == case.id).first()
    if so and approved and so.state == "HOLD_CREDIT":
        so.state = "CONFIRMED"

    eco = db.query(ErpEcoChangeOrder).filter(ErpEcoChangeOrder.workflow_case_id == case.id).first()
    if eco and approved and eco.state in {"OPEN", "IN_REVIEW"}:
        eco.state = "APPROVED"


def cancel_workflow_case(db: Session, case_id: str, reason: str, actor: User | None = None) -> bool:
    """원천 문서를 취소·삭제하거나 결재 없이 처리했을 때 진행 중인 결재를 닫는다 (커밋은 호출한 쪽이 한다)."""
    if not case_id:
        return False
    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if case is None or case.state not in {"ACTIVE", "REWORK"}:
        return False
    open_tasks = (
        db.query(ErpWorkflowCaseTask)
        .filter(ErpWorkflowCaseTask.case_id == case.id, ErpWorkflowCaseTask.state.in_(["PENDING", "ON_HOLD", "WAITING"]))
        .all()
    )
    for t in open_tasks:
        t.state = "CANCELLED"
    case.state = "CANCELLED"
    case.version += 1
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=open_tasks[0].cycle_id if open_tasks else "",
            actor_id=actor.id if actor else 0,
            actor_name=actor.name if actor else "시스템",
            task_id="",
            action="CANCELLED",
            comment=reason,
            case_version=case.version,
        )
    )
    return True


def act_on_task(
    db: Session,
    *,
    case_id: str,
    task_id: str,
    actor: User,
    action: str,
    comment: str = "",
    expected_version: int | None = None,
    reassign_user_id: int | None = None,
    is_admin: bool = True,
) -> ErpWorkflowCase:
    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if not case:
        raise ValueError("워크플로우 케이스를 찾을 수 없습니다.")
    task = (
        db.query(ErpWorkflowCaseTask)
        .filter(ErpWorkflowCaseTask.id == task_id, ErpWorkflowCaseTask.case_id == case_id)
        .first()
    )
    if not task:
        raise ValueError("워크플로우 태스크를 찾을 수 없습니다.")
    if expected_version is not None and task.version != expected_version:
        raise ValueError("다른 사용자가 먼저 태스크를 변경했습니다. 새로고침 후 다시 시도하세요.")

    cycle_row = db.query(ErpWorkflowCaseCycle).filter(ErpWorkflowCaseCycle.id == task.cycle_id).first()
    defn_nodes = list((cycle_row.definition_json or {}).get("nodes") or []) if cycle_row else []
    cycle_tasks = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.cycle_id == task.cycle_id).all()
    now = datetime.now(timezone.utc)
    act = action.strip().upper()
    # 결재·반려·보류·재개는 그 단계의 담당자(또는 관리자)만 할 수 있다
    if act in {"APPROVE", "REJECT", "HOLD", "RESUME"} and not is_admin:
        if task.assignee_id is None or task.assignee_id != getattr(actor, "id", None):
            raise PermissionError(f"이 결재 단계의 담당자({task.assignee_name or '미배정'})만 처리할 수 있습니다.")

    if act == "APPROVE":
        if task.state not in {"PENDING", "ON_HOLD"}:
            raise ValueError(f"현재 상태({task.state})에서는 승인할 수 없습니다.")
        task.state = "APPROVED"
        task.completed_at = now
        task.hold_reason = ""
        task.version += 1
        _sync_dag_unlocks(cycle_tasks, defn_nodes, now)
        required_tasks = [t for t in cycle_tasks if t.node_type != "CC"]
        if all(t.state == "APPROVED" for t in required_tasks):
            case.state = "SUCCEEDED"
            _propagate_workflow_decision(db, case, approved=True, actor=actor.name)
            if case.external_source == "TECHMENTOR":
                enqueue_safety_evidence_callback(db, case)
        case.version += 1
    elif act == "REJECT":
        if task.state not in {"PENDING", "ON_HOLD"}:
            raise ValueError(f"현재 상태({task.state})에서는 반려할 수 없습니다.")
        task.state = "REJECTED"
        task.completed_at = now
        task.hold_reason = comment.strip() or "반려"
        task.version += 1
        case.state = "REWORK"
        _propagate_workflow_decision(db, case, approved=False, actor=actor.name)
        case.version += 1
    elif act == "HOLD":
        if task.state != "PENDING":
            raise ValueError("결재 대기 중인 단계만 보류할 수 있습니다.")
        task.state = "ON_HOLD"
        task.hold_reason = comment.strip() or "검토 보류"
        task.version += 1
        case.version += 1
    elif act == "RESUME":
        if task.state != "ON_HOLD":
            raise ValueError("보류 중(ON_HOLD)인 태스크만 재개할 수 있습니다.")
        task.state = "PENDING"
        task.hold_reason = ""
        task.version += 1
        case.version += 1
    elif act == "REASSIGN":
        if not reassign_user_id:
            raise ValueError("재배정할 사용자 ID가 필요합니다.")
        new_user = db.query(User).filter(User.id == reassign_user_id, User.is_active.is_(True)).first()
        if not new_user:
            raise ValueError("재배정 대상 사용자를 찾을 수 없습니다.")
        task.assignee_id = new_user.id
        task.assignee_name = new_user.name
        task.version += 1
        case.version += 1
    elif act == "NUDGE":
        # Logs reminder event in audit trail without altering task state
        case.version += 1
    else:
        raise ValueError(f"지원하지 않는 태스크 액션입니다: {action}")

    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=task.cycle_id,
            actor_id=actor.id,
            actor_name=actor.name,
            task_id=task.id,
            action=act,
            comment=comment.strip() or f"{task.node_title} {act}",
            case_version=case.version,
        )
    )
    case.updated_at = now
    db.commit()
    db.refresh(case)
    return case


def resubmit_workflow_case(
    db: Session,
    *,
    case_id: str,
    actor: User,
    strategy: str = "RESET_AFFECTED",
    body: str = "",
    facts: dict[str, Any] | None = None,
) -> ErpWorkflowCase:
    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if not case:
        raise ValueError("워크플로우 케이스를 찾을 수 없습니다.")
    if case.state != "REWORK":
        raise ValueError("반려(REWORK) 상태인 케이스만 재상신할 수 있습니다.")

    prev_cycle = (
        db.query(ErpWorkflowCaseCycle)
        .filter(ErpWorkflowCaseCycle.case_id == case.id, ErpWorkflowCaseCycle.cycle == case.cycle)
        .first()
    )
    if not prev_cycle:
        raise ValueError("이전 사이클 정보를 찾을 수 없습니다.")
    prev_tasks = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.cycle_id == prev_cycle.id).all()
    prev_by_key = {t.node_key: t for t in prev_tasks}

    defn = prev_cycle.definition_json or {"nodes": []}
    nodes = list(defn.get("nodes") or [])
    strat = strategy.strip().upper()
    if strat not in {"RESET_ALL", "RESET_AFFECTED", "ONLY_REJECTORS"}:
        strat = "RESET_AFFECTED"

    rejected_keys = {t.node_key for t in prev_tasks if t.state == "REJECTED"}
    downstream_affected: set[str] = set(rejected_keys)
    changed = True
    while changed:
        changed = False
        for n in nodes:
            if n["key"] not in downstream_affected and any(p in downstream_affected for p in (n.get("after") or [])):
                downstream_affected.add(n["key"])
                changed = True

    now = datetime.now(timezone.utc)
    new_cycle_no = case.cycle + 1
    new_cycle_id = str(uuid4())
    new_body = body.strip() or prev_cycle.body
    new_facts = facts if facts is not None else prev_cycle.facts_json
    case.cycle = new_cycle_no
    case.version += 1
    case.state = "ACTIVE"
    case.updated_at = now

    db.add(
        ErpWorkflowCaseCycle(
            id=new_cycle_id,
            case_id=case.id,
            cycle=new_cycle_no,
            body=new_body,
            facts_json=new_facts,
            definition_json=defn,
            content_hash=canonical_hash({"cycle": new_cycle_no, "body": new_body, "facts": new_facts}),
        )
    )

    new_tasks: list[ErpWorkflowCaseTask] = []
    for n in nodes:
        pt = prev_by_key.get(n["key"])
        carry_approved = False
        if pt and pt.state == "APPROVED":
            if strat == "ONLY_REJECTORS":
                carry_approved = True
            elif strat == "RESET_AFFECTED" and n["key"] not in downstream_affected:
                carry_approved = True

        nt = ErpWorkflowCaseTask(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=new_cycle_id,
            node_key=n["key"],
            node_title=n["title"],
            node_type=n.get("type", "REVIEW"),
            dept=n.get("dept", "공통"),
            role_label=n.get("role", ""),
            system_owner=n.get("system", "JEOLSEMIEIN"),
            assignee_id=pt.assignee_id if pt else None,
            assignee_name=pt.assignee_name if pt else "",
            state="APPROVED" if carry_approved else "WAITING",
            version=1,
            sla_hours=int(n.get("sla_hours") or 24),
            started_at=(now if carry_approved else None),
            completed_at=(now if carry_approved else None),
        )
        new_tasks.append(nt)
        db.add(nt)

    _sync_dag_unlocks(new_tasks, nodes, now)
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=new_cycle_id,
            actor_id=actor.id,
            actor_name=actor.name,
            action=f"RESUBMIT_{strat}",
            comment=f"Cycle #{new_cycle_no} 재상신 ({strat})",
            case_version=case.version,
        )
    )
    db.commit()
    db.refresh(case)
    return case


def _active_cycle_context(db: Session, case_id: str) -> tuple[ErpWorkflowCase, ErpWorkflowCaseCycle, list[ErpWorkflowCaseTask]]:
    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if not case:
        raise ValueError("워크플로우 케이스를 찾을 수 없습니다.")
    if case.state not in {"ACTIVE", "REWORK"}:
        raise WorkflowConflictError(f"종료된 케이스({case.state})의 프로세스는 변경할 수 없습니다.")
    cycle_row = (
        db.query(ErpWorkflowCaseCycle)
        .filter(ErpWorkflowCaseCycle.case_id == case.id, ErpWorkflowCaseCycle.cycle == case.cycle)
        .first()
    )
    if not cycle_row:
        raise ValueError("현재 사이클 정의를 찾을 수 없습니다.")
    tasks = db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.cycle_id == cycle_row.id).all()
    return case, cycle_row, tasks


def return_case_to_node(
    db: Session,
    *,
    case_id: str,
    target_node_key: str,
    actor: User,
    reason: str = "",
    expected_version: int | None = None,
) -> ErpWorkflowCase:
    case, cycle_row, tasks = _active_cycle_context(db, case_id)
    if expected_version is not None and int(expected_version) != case.version:
        raise WorkflowConflictError(f"다른 사용자가 먼저 케이스를 변경했습니다 (현재 v{case.version}). 새로고침 후 다시 시도하세요.")

    defn = copy.deepcopy(cycle_row.definition_json or {"nodes": []})
    nodes = list(defn.get("nodes") or [])
    node_map = {n["key"]: n for n in nodes}
    task_map = {t.node_key: t for t in tasks}

    tkey = target_node_key.strip()
    if tkey not in node_map or tkey not in task_map:
        raise ValueError(f"회송 대상 단계({tkey})를 찾을 수 없습니다.")
    target_task = task_map[tkey]
    if target_task.node_type == "CC":
        raise ValueError("참조(CC) 단계로는 회송할 수 없습니다.")

    # Parents of target must already be completed so target can become cleanly PENDING
    target_parents = list(node_map[tkey].get("after") or [])
    if any(task_map.get(p) and task_map[p].state not in {"APPROVED", "SKIPPED"} for p in target_parents):
        raise ValueError("선행 단계가 아직 완료되지 않은 노드로는 회송할 수 없습니다.")

    downstream: set[str] = set()
    frontier = [tkey]
    children_map: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        for p in n.get("after") or []:
            children_map[p].append(n["key"])
    while frontier:
        cur = frontier.pop(0)
        for ch in children_map.get(cur, []):
            if ch not in downstream:
                downstream.add(ch)
                frontier.append(ch)

    now = datetime.now(timezone.utc)
    target_task.state = "PENDING"
    target_task.started_at = now
    target_task.due_at = now + timedelta(hours=max(1, int(target_task.sla_hours or 24)))
    target_task.completed_at = None
    target_task.hold_reason = ""
    target_task.version += 1

    for dkey in downstream:
        dt = task_map.get(dkey)
        if not dt:
            continue
        dt.state = "WAITING"
        dt.started_at = None
        dt.due_at = None
        dt.completed_at = None
        dt.hold_reason = ""
        dt.version += 1

    case.state = "ACTIVE"
    case.version += 1
    case.updated_at = now
    msg = reason.strip() or f"[{target_task.node_title}] 단계로 회송"
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=cycle_row.id,
            actor_id=actor.id,
            actor_name=actor.name,
            task_id=target_task.id,
            action="RETURN_TO_NODE",
            comment=f"[{target_task.node_title}] 단계로 회송: {msg}",
            case_version=case.version,
        )
    )
    db.commit()
    db.refresh(case)
    return case


def insert_case_adhoc_node(
    db: Session,
    *,
    case_id: str,
    anchor_node_key: str,
    placement: str = "AFTER",
    title: str,
    role: str = "",
    dept: str = "공통",
    node_type: str = "REVIEW",
    sla_hours: int = 24,
    system: str = "JEOLSEMIEIN",
    assignee_id: int | None = None,
    actor: User,
) -> ErpWorkflowCase:
    case, cycle_row, tasks = _active_cycle_context(db, case_id)
    defn = copy.deepcopy(cycle_row.definition_json or {"nodes": []})
    nodes = list(defn.get("nodes") or [])
    node_map = {n["key"]: n for n in nodes}
    task_map = {t.node_key: t for t in tasks}

    akey = anchor_node_key.strip()
    if akey not in node_map:
        raise ValueError(f"기준 노드({akey})를 찾을 수 없습니다.")
    anchor_def = node_map[akey]
    anchor_task = task_map.get(akey)
    place = placement.strip().upper()
    if place not in {"AFTER", "BEFORE", "PARALLEL"}:
        raise ValueError("삽입 위치는 AFTER, BEFORE, PARALLEL 중 하나여야 합니다.")

    clean_title = title.strip()
    if not clean_title:
        raise ValueError("추가할 단계 이름을 입력하세요.")

    if place == "BEFORE" and anchor_task and anchor_task.state in {"APPROVED", "REJECTED"}:
        raise ValueError("이미 처리된 단계 앞(BEFORE)에는 노드를 삽입할 수 없습니다. '이후(AFTER)'를 사용하세요.")

    new_key = f"adhoc_{uuid4().hex[:6]}"
    while new_key in node_map:
        new_key = f"adhoc_{uuid4().hex[:6]}"

    new_node: dict[str, Any] = {
        "key": new_key,
        "title": clean_title,
        "role": role.strip(),
        "dept": dept.strip() or "공통",
        "type": node_type.strip().upper() or "REVIEW",
        "after": [],
        "sla_hours": max(1, int(sla_hours or 24)),
        "system": (system.strip().upper() or "JEOLSEMIEIN"),
    }

    if place == "BEFORE":
        new_node["after"] = list(anchor_def.get("after") or [])
        anchor_def["after"] = [new_key]
        if anchor_task and anchor_task.state in {"PENDING", "ON_HOLD"}:
            anchor_task.state = "WAITING"
            anchor_task.started_at = None
            anchor_task.due_at = None
            anchor_task.hold_reason = ""
            anchor_task.version += 1
    elif place == "AFTER":
        new_node["after"] = [akey]
        for n in nodes:
            deps = list(n.get("after") or [])
            if akey in deps:
                n["after"] = [new_key if d == akey else d for d in deps]
    else:  # PARALLEL
        new_node["after"] = list(anchor_def.get("after") or [])
        if new_node["type"] != "CC":
            for n in nodes:
                deps = list(n.get("after") or [])
                if akey in deps and new_key not in deps:
                    n["after"] = deps + [new_key]

    idx = nodes.index(anchor_def)
    insert_at = idx if place == "BEFORE" else idx + 1
    nodes.insert(insert_at, new_node)
    new_defn = validate_workflow_definition(
        {
            "nodes": nodes,
            "required_documents": defn.get("required_documents") or [],
            "layout": defn.get("layout"),
        }
    )

    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()
    if assignee_id:
        picked = next((u for u in users if u.id == int(assignee_id)), None)
        if not picked:
            raise ValueError("지정한 담당자를 찾을 수 없습니다.")
        final_uid, final_uname = picked.id, picked.name
        new_node["assignee_ids"] = [picked.id]
    else:
        final_uid, final_uname = _pick_assignee_for_dept(users, new_node["dept"], new_node["role"])

    now = datetime.now(timezone.utc)
    new_task = ErpWorkflowCaseTask(
        id=str(uuid4()),
        case_id=case.id,
        cycle_id=cycle_row.id,
        node_key=new_key,
        node_title=new_node["title"],
        node_type=new_node["type"],
        dept=new_node["dept"],
        role_label=new_node["role"],
        system_owner=new_node["system"],
        assignee_id=final_uid,
        assignee_name=final_uname,
        state="WAITING",
        version=1,
        sla_hours=new_node["sla_hours"],
    )
    db.add(new_task)
    all_tasks = list(tasks) + [new_task]
    _sync_dag_unlocks(all_tasks, new_defn["nodes"], now)

    cycle_row.definition_json = copy.deepcopy(new_defn)
    flag_modified(cycle_row, "definition_json")
    case.state = "ACTIVE"
    case.version += 1
    case.updated_at = now
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=cycle_row.id,
            actor_id=actor.id,
            actor_name=actor.name,
            task_id=new_task.id,
            action="INSERT_NODE",
            comment=f"'{new_node['title']}' 단계 삽입 ({place} · 기준: {anchor_def.get('title', akey)})",
            case_version=case.version,
        )
    )
    db.commit()
    db.refresh(case)
    return case


def remove_case_node(
    db: Session,
    *,
    case_id: str,
    task_id: str,
    actor: User,
    reason: str = "",
) -> ErpWorkflowCase:
    case, cycle_row, tasks = _active_cycle_context(db, case_id)
    target_task = next((t for t in tasks if t.id == task_id), None)
    if not target_task:
        raise ValueError("대상 워크플로우 태스크를 찾을 수 없습니다.")
    if target_task.state == "APPROVED":
        raise ValueError("이미 승인 완료된 단계는 삭제할 수 없습니다.")

    defn = copy.deepcopy(cycle_row.definition_json or {"nodes": []})
    nodes = list(defn.get("nodes") or [])
    target_def = next((n for n in nodes if n["key"] == target_task.node_key), None)
    if not target_def:
        raise ValueError("노드 정의를 찾을 수 없습니다.")

    remaining_non_cc = [n for n in nodes if n["key"] != target_task.node_key and n.get("type") != "CC"]
    if not remaining_non_cc:
        raise ValueError("최소 1개 이상의 결재 노드가 남아 있어야 합니다.")

    parents = list(target_def.get("after") or [])
    new_nodes: list[dict[str, Any]] = []
    for n in nodes:
        if n["key"] == target_task.node_key:
            continue
        cloned = copy.deepcopy(n)
        old_after = list(cloned.get("after") or [])
        if target_task.node_key in old_after:
            stitched: list[str] = []
            for dep in old_after:
                if dep == target_task.node_key:
                    for p in parents:
                        if p not in stitched and p != cloned["key"]:
                            stitched.append(p)
                else:
                    if dep not in stitched:
                        stitched.append(dep)
            cloned["after"] = stitched
        new_nodes.append(cloned)

    new_defn = validate_workflow_definition(
        {
            "nodes": new_nodes,
            "required_documents": defn.get("required_documents") or [],
            "layout": defn.get("layout"),
        }
    )

    now = datetime.now(timezone.utc)
    remaining_tasks = [t for t in tasks if t.id != target_task.id]
    removed_title = target_task.node_title
    db.delete(target_task)
    db.flush()

    _sync_dag_unlocks(remaining_tasks, new_defn["nodes"], now)
    required_tasks = [t for t in remaining_tasks if t.node_type != "CC"]
    if required_tasks and all(t.state == "APPROVED" for t in required_tasks):
        case.state = "SUCCEEDED"
        # 노드 삭제로 결재가 끝난 경우에도 연결된 문서(이동·실사·수주·ECO) 상태를 함께 바꾼다
        _propagate_workflow_decision(db, case, approved=True, actor=getattr(actor, "name", "") or "system")
        if case.external_source == "TECHMENTOR":
            enqueue_safety_evidence_callback(db, case)

    cycle_row.definition_json = copy.deepcopy(new_defn)
    flag_modified(cycle_row, "definition_json")
    case.version += 1
    case.updated_at = now
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=cycle_row.id,
            actor_id=actor.id,
            actor_name=actor.name,
            action="SKIP_NODE",
            comment=f"'{removed_title}' 단계 제외/삭제: {reason.strip() or '프로세스 간소화'}",
            case_version=case.version,
        )
    )
    db.commit()
    db.refresh(case)
    return case


def _compute_node_columns(nodes: list[dict[str, Any]]) -> dict[str, int]:
    cols: dict[str, int] = {}
    remaining = list(nodes)
    for _ in range(len(nodes) + 2):
        progressed = False
        for n in remaining:
            k = n["key"]
            if k in cols:
                continue
            parents = [p for p in (n.get("after") or []) if p != k]
            if not parents:
                cols[k] = 0
                progressed = True
            elif all(p in cols for p in parents):
                cols[k] = max(cols[p] for p in parents) + 1
                progressed = True
        if not progressed:
            break
    for idx, n in enumerate(nodes):
        cols.setdefault(n["key"], idx)
    return cols


def evaluate_case_detail(db: Session, case: ErpWorkflowCase, now: datetime | None = None) -> dict[str, Any]:
    ref_now = now or datetime.now(timezone.utc)
    cycle_row = (
        db.query(ErpWorkflowCaseCycle)
        .filter(ErpWorkflowCaseCycle.case_id == case.id, ErpWorkflowCaseCycle.cycle == case.cycle)
        .first()
    )
    defn = (cycle_row.definition_json if cycle_row else None) or {"nodes": []}
    nodes_def = list(defn.get("nodes") or [])
    req_docs = list(defn.get("required_documents") or [])
    tasks = (
        db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.cycle_id == cycle_row.id).all()
        if cycle_row
        else []
    )
    events = (
        db.query(ErpWorkflowCaseEvent)
        .filter(ErpWorkflowCaseEvent.case_id == case.id)
        .order_by(ErpWorkflowCaseEvent.created_at.desc())
        .limit(40)
        .all()
    )
    sync_failed = (
        db.query(ErpPlmSyncOutbox)
        .filter(ErpPlmSyncOutbox.entity_id == case.id, ErpPlmSyncOutbox.state == "FAILED")
        .count()
    )

    task_by_key = {t.node_key: t for t in tasks}
    cols = _compute_node_columns(nodes_def)

    # Identify parallel straggler groups (same exact parent signature where >=1 sibling APPROVED and >=1 still PENDING/ON_HOLD)
    parent_groups: dict[tuple[str, ...], list[ErpWorkflowCaseTask]] = defaultdict(list)
    for n in nodes_def:
        t = task_by_key.get(n["key"])
        if t and t.node_type != "CC":
            sig = tuple(sorted(n.get("after") or []))
            parent_groups[sig].append(t)
    straggler_keys: set[str] = set()
    for _sig, grp in parent_groups.items():
        if len(grp) >= 2:
            approved_cnt = sum(1 for g in grp if g.state == "APPROVED")
            waiting_others = [g for g in grp if g.state in {"PENDING", "ON_HOLD"}]
            if approved_cnt >= 1 and len(waiting_others) == 1:
                solo = waiting_others[0]
                s_at = _as_utc(solo.started_at)
                if s_at and (ref_now - s_at).total_seconds() >= 4 * 3600:
                    straggler_keys.add(solo.node_key)

    node_items: list[dict[str, Any]] = []
    bottleneck_nodes: list[dict[str, Any]] = []
    critical_edges: list[dict[str, str]] = []
    max_score = 0

    for n in nodes_def:
        k = n["key"]
        t = task_by_key.get(k)
        state = t.state if t else "WAITING"
        started = _as_utc(t.started_at) if t else None
        due = _as_utc(t.due_at) if t else None
        completed = _as_utc(t.completed_at) if t else None
        sla_h = int((t.sla_hours if t else n.get("sla_hours")) or 24)

        if state == "APPROVED" and started and completed:
            elapsed_h = round(max(0.1, (completed - started).total_seconds() / 3600.0), 1)
        elif started and state in {"PENDING", "ON_HOLD", "REJECTED"}:
            elapsed_h = round(max(0.1, (ref_now - started).total_seconds() / 3600.0), 1)
        else:
            elapsed_h = 0.0

        overdue_h = 0.0
        if state in {"PENDING", "ON_HOLD"} and due and ref_now > due:
            overdue_h = round((ref_now - due).total_seconds() / 3600.0, 1)

        reasons: list[str] = []
        score = 0
        if overdue_h > 0:
            reasons.append("OVERDUE")
            score += min(60, 35 + int(overdue_h * 2))
        if k in straggler_keys:
            reasons.append("STRAGGLER")
            score += 30
        if (case.cycle >= 2 or case.state == "REWORK") and state in {"REJECTED", "PENDING", "ON_HOLD"}:
            reasons.append("REWORK_LOOP")
            score += 25
        if sync_failed > 0 and (t and t.system_owner == "TECHMENTOR"):
            reasons.append("SYNC_LAG")
            score += 20

        if state == "APPROVED":
            vis = "DONE"
        elif state == "REFERENCE":
            vis = "CC"
        elif score >= 30 or state == "REJECTED":
            vis = "BOTTLENECK"
        elif state == "ON_HOLD" or (sla_h > 0 and state == "PENDING" and elapsed_h >= sla_h * 0.75):
            vis = "AT_RISK"
        elif state == "PENDING":
            vis = "ACTIVE"
        else:
            vis = "WAITING"

        max_score = max(max_score, score)
        item = {
            "taskId": t.id if t else "",
            "key": k,
            "title": t.node_title if t else n["title"],
            "nodeType": t.node_type if t else n.get("type", "REVIEW"),
            "dept": t.dept if t else n.get("dept", "공통"),
            "role": t.role_label if t else n.get("role", ""),
            "systemOwner": t.system_owner if t else n.get("system", "JEOLSEMIEIN"),
            "assigneeId": t.assignee_id if t else None,
            "assigneeName": (t.assignee_name if t else "") or "미배정",
            "state": state,
            "visualState": vis,
            "version": t.version if t else 1,
            "slaHours": sla_h,
            "elapsedHours": elapsed_h,
            "overdueHours": overdue_h,
            "bottleneckScore": min(100, score),
            "bottleneckReasons": reasons,
            "holdReason": t.hold_reason if t else "",
            "after": list(n.get("after") or []),
            "col": cols.get(k, 0),
            "startedAt": started.isoformat() if started else "",
            "dueAt": due.isoformat() if due else "",
            "completedAt": completed.isoformat() if completed else "",
        }
        node_items.append(item)
        if vis == "BOTTLENECK":
            bottleneck_nodes.append(item)
            for p in item["after"]:
                critical_edges.append({"from": p, "to": k})

    non_cc = [n for n in node_items if n["nodeType"] != "CC"]
    done_cnt = sum(1 for n in non_cc if n["state"] == "APPROVED")
    progress_pct = round((done_cnt / len(non_cc)) * 100) if non_cc else 0
    created_utc = _as_utc(case.created_at) or ref_now
    updated_utc = _as_utc(case.updated_at) or created_utc
    total_age_h = round(max(0.1, (ref_now - created_utc).total_seconds() / 3600.0), 1)

    is_completed_state = str(case.state or "").upper() in {"SUCCEEDED", "REJECTED", "CANCELLED"}
    completed_dt: datetime | None = None
    if is_completed_state:
        task_done_times = [_as_utc(t.completed_at) for t in tasks if getattr(t, "completed_at", None)]
        valid_done_times = [dt for dt in task_done_times if dt is not None]
        completed_dt = max(valid_done_times) if valid_done_times else updated_utc
    is_archived_over_1m = bool(
        is_completed_state and completed_dt and (ref_now - completed_dt) > timedelta(days=30)
    )
    facts_dict = dict(cycle_row.facts_json) if (cycle_row and isinstance(cycle_row.facts_json, dict)) else {}

    return {
        "id": case.id,
        "caseNo": case.case_no,
        "title": case.title,
        "blueprintCode": case.blueprint_code,
        "authorId": case.author_id,
        "authorName": case.author_name,
        "version": case.version,
        "cycle": case.cycle,
        "state": case.state,
        "priority": case.priority,
        "externalSource": case.external_source,
        "externalCaseId": case.external_case_id,
        "externalNodeKey": case.external_node_key,
        "manifestHash": case.manifest_hash,
        "body": cycle_row.body if cycle_row else "",
        "facts": facts_dict,
        "archiveNote": str(facts_dict.get("archiveNote") or ""),
        "requiredDocuments": req_docs,
        "progressPct": progress_pct,
        "doneCount": done_cnt,
        "totalNodesCount": len(non_cc),
        "totalAgeHours": total_age_h,
        "hasBottleneck": len(bottleneck_nodes) > 0,
        "maxBottleneckScore": min(100, max_score),
        "bottleneckNodes": bottleneck_nodes,
        "criticalEdges": critical_edges,
        "nodes": node_items,
        "eventActorIds": [int(e.actor_id or 0) for e in events if getattr(e, "actor_id", None)],
        "events": [
            {
                "id": e.id,
                "actorId": int(e.actor_id or 0),
                "actorName": e.actor_name,
                "action": e.action,
                "comment": e.comment,
                "caseVersion": e.case_version,
                "createdAt": e.created_at.isoformat() if e.created_at else "",
            }
            for e in events
        ],
        "createdAt": created_utc.isoformat(),
        "updatedAt": updated_utc.isoformat(),
        "completedAt": completed_dt.isoformat() if completed_dt else "",
        "isArchivedOver1Month": is_archived_over_1m,
    }


def _blueprint_domain(bp_code: str) -> str:
    prefix = str(bp_code or "").split("-", 1)[0].strip().upper()
    return {
        "ENG": "engineering",
        "SAL": "sales",
        "PUR": "purchasing",
        "INV": "inventory",
        "PRD": "production",
        "QC": "quality",
        "AS": "as",
        "FIN": "ledger",
        "EXP": "ledger",
    }.get(prefix, "")


COMPLETED_WORKFLOW_STATES = {"SUCCEEDED", "REJECTED", "CANCELLED"}
COMPLETED_ACTIVE_WINDOW_DAYS = 30


def is_workflow_case_visible(
    case_detail: dict[str, Any],
    current_user: User | None,
    allowed_domains: set[str] | None = None,
    is_admin: bool = False,
) -> bool:
    """Enforce strict participation-based visibility for non-admin accounts; admins see all."""
    _ = allowed_domains
    if current_user is None or is_admin:
        return True
    uid = getattr(current_user, "id", None)
    uname = str(getattr(current_user, "name", "") or "").strip()
    if uid is not None and case_detail.get("authorId") == uid:
        return True
    if uname and str(case_detail.get("authorName") or "").strip() == uname:
        return True
    for n in case_detail.get("nodes") or []:
        if uid is not None and n.get("assigneeId") == uid:
            return True
        aname = str(n.get("assigneeName") or "").strip()
        if uname and aname and aname != "미배정" and aname == uname:
            return True
    if uid is not None and uid in (case_detail.get("eventActorIds") or []):
        return True
    return False


def build_workflow_radar(
    db: Session,
    current_user: User | None = None,
    allowed_domains: set[str] | None = None,
    is_admin: bool = True,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    cases = db.query(ErpWorkflowCase).order_by(ErpWorkflowCase.updated_at.desc()).all()
    all_details = [evaluate_case_detail(db, c, now=now) for c in cases]
    visible_details = [
        d
        for d in all_details
        if is_workflow_case_visible(d, current_user, allowed_domains=allowed_domains, is_admin=is_admin)
    ]
    archived_completed = [d for d in visible_details if d.get("isArchivedOver1Month")]
    completed_total = [d for d in visible_details if d.get("state") in COMPLETED_WORKFLOW_STATES]
    # Show active cases + recently completed cases within 1 month (30 days)
    details = [d for d in visible_details if not d.get("isArchivedOver1Month")]

    active_cnt = sum(1 for d in details if d["state"] in {"ACTIVE", "REWORK"})
    bottleneck_cases = [d for d in details if d["hasBottleneck"] and d["state"] != "SUCCEEDED"]
    all_done_or_active_tasks = [n for d in details for n in d["nodes"] if n["nodeType"] != "CC"]
    sla_eval_tasks = [n for n in all_done_or_active_tasks if n["state"] in {"APPROVED", "PENDING", "ON_HOLD", "REJECTED"}]
    # 승인 완료 건도 처리 시간이 SLA를 넘겼으면 미준수로 센다 (완료되면 지연 기록이 사라지던 문제)
    sla_ok_cnt = sum(
        1
        for n in sla_eval_tasks
        if n["overdueHours"] <= 0
        and "OVERDUE" not in n["bottleneckReasons"]
        and not (n["state"] == "APPROVED" and n.get("slaHours") and float(n.get("elapsedHours") or 0) > float(n["slaHours"]))
    )
    sla_compliance_pct = round((sla_ok_cnt / len(sla_eval_tasks)) * 100, 1) if sla_eval_tasks else 100.0
    lead_times = [n["elapsedHours"] for n in all_done_or_active_tasks if n["elapsedHours"] > 0]
    avg_lead_hours = round(sum(lead_times) / len(lead_times), 1) if lead_times else 0.0

    # Department bottleneck ranking & stage heatmap
    dept_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"dept": "", "pending": 0, "bottleneck": 0, "overdueHours": 0.0, "totalHours": 0.0, "samples": 0})
    for d in details:
        for n in d["nodes"]:
            if n["nodeType"] == "CC":
                continue
            dept = str(n["dept"] or "공통")
            st = dept_stats[dept]
            st["dept"] = dept
            if n["state"] in {"PENDING", "ON_HOLD", "REJECTED"}:
                st["pending"] += 1
            if n["visualState"] == "BOTTLENECK":
                st["bottleneck"] += 1
            st["overdueHours"] = round(st["overdueHours"] + float(n["overdueHours"] or 0), 1)
            if n["elapsedHours"] > 0:
                st["totalHours"] += float(n["elapsedHours"])
                st["samples"] += 1

    dept_ranking = sorted(
        [
            {
                "dept": v["dept"],
                "pendingCount": v["pending"],
                "bottleneckCount": v["bottleneck"],
                "overdueHours": v["overdueHours"],
                "avgHours": round(v["totalHours"] / v["samples"], 1) if v["samples"] else 0.0,
            }
            for v in dept_stats.values()
        ],
        key=lambda x: (x["bottleneckCount"], x["overdueHours"], x["pendingCount"]),
        reverse=True,
    )

    my_tasks: list[dict[str, Any]] = []
    for d in details:
        if d["state"] == "SUCCEEDED":
            continue
        for n in d["nodes"]:
            if n["state"] in {"PENDING", "ON_HOLD", "REJECTED"}:
                is_mine = current_user is None or n["assigneeId"] in {None, current_user.id} or str(current_user.role or "") in {"대표자", "CFO", "관리임원"}
                if is_mine:
                    my_tasks.append(
                        {
                            "caseId": d["id"],
                            "caseNo": d["caseNo"],
                            "caseTitle": d["title"],
                            "blueprintCode": d["blueprintCode"],
                            "cycle": d["cycle"],
                            **n,
                        }
                    )
    my_tasks.sort(key=lambda x: (x["bottleneckScore"], x["overdueHours"], x["elapsedHours"]), reverse=True)

    return {
        "kpis": {
            "activeCases": active_cnt,
            "bottleneckCases": len(bottleneck_cases),
            "avgLeadHours": avg_lead_hours,
            "slaCompliancePct": sla_compliance_pct,
            "totalCases": len(details),
            "myPendingCount": len(my_tasks),
            "archivedCompletedCount": len(archived_completed),
            "completedTotalCount": len(completed_total),
        },
        "deptRanking": dept_ranking,
        "cases": details,
        "myTasks": my_tasks,
        "blueprints": list_blueprints(db),
        "visibilityScope": "ADMIN_ALL" if (current_user is None or is_admin) else "USER_SCOPED",
        "visibleCaseCount": len(details),
    }


# ==================== Completed Workflow Archive (Commercial ERP Lifecycle) ====================


def list_completed_workflows(
    db: Session,
    current_user: User | None,
    *,
    is_admin: bool = False,
    q: str = "",
    status_filter: str = "ALL",
    archive_scope: str = "ALL",
    blueprint_code: str = "",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    """List & search completed workflows (>1 month archive & recent completed) scoped strictly by participation/admin."""
    now = datetime.now(timezone.utc)
    rows = (
        db.query(ErpWorkflowCase)
        .filter(ErpWorkflowCase.state.in_(list(COMPLETED_WORKFLOW_STATES)))
        .order_by(ErpWorkflowCase.updated_at.desc())
        .all()
    )
    visible = [
        d
        for d in (evaluate_case_detail(db, c, now=now) for c in rows)
        if is_workflow_case_visible(d, current_user, is_admin=is_admin)
    ]

    over_1m_cnt = sum(1 for d in visible if d.get("isArchivedOver1Month"))
    recent_1m_cnt = len(visible) - over_1m_cnt

    ql = q.strip().lower()
    st_f = status_filter.strip().upper()
    ar_f = archive_scope.strip().upper()
    bp_f = blueprint_code.strip().upper()
    df = date_from.strip()[:10]
    dt = date_to.strip()[:10]

    filtered: list[dict[str, Any]] = []
    for d in visible:
        if ar_f == "OVER_1M" and not d.get("isArchivedOver1Month"):
            continue
        if ar_f == "RECENT_1M" and d.get("isArchivedOver1Month"):
            continue
        if st_f and st_f != "ALL" and str(d.get("state") or "").upper() != st_f:
            continue
        if bp_f and str(d.get("blueprintCode") or "").upper() != bp_f:
            continue
        comp_day = str(d.get("completedAt") or d.get("createdAt") or "")[:10]
        if df and comp_day and comp_day < df:
            continue
        if dt and comp_day and comp_day > dt:
            continue
        if ql:
            haystack = " ".join(
                [
                    str(d.get("caseNo") or ""),
                    str(d.get("title") or ""),
                    str(d.get("blueprintCode") or ""),
                    str(d.get("authorName") or ""),
                    str(d.get("body") or ""),
                    str(d.get("archiveNote") or ""),
                    " ".join(
                        f"{n.get('title', '')} {n.get('dept', '')} {n.get('assigneeName', '')}"
                        for n in (d.get("nodes") or [])
                    ),
                    " ".join(f"{e.get('actorName', '')} {e.get('comment', '')}" for e in (d.get("events") or [])),
                ]
            ).lower()
            if ql not in haystack:
                continue
        filtered.append(d)

    filtered.sort(key=lambda x: str(x.get("completedAt") or x.get("updatedAt") or ""), reverse=True)
    psize = max(1, min(50, int(page_size or 10)))
    total = len(filtered)
    total_pages = max(1, (total + psize - 1) // psize)
    cur_page = max(1, min(total_pages, int(page or 1)))
    start = (cur_page - 1) * psize
    return {
        "items": filtered[start : start + psize],
        "total": total,
        "page": cur_page,
        "pageSize": psize,
        "totalPages": total_pages,
        "over1MonthCount": over_1m_cnt,
        "recent1MonthCount": recent_1m_cnt,
        "isAdmin": is_admin,
        "visibilityScope": "ADMIN_ALL" if is_admin else "USER_SCOPED",
    }


def update_completed_workflow_admin(
    db: Session,
    case_id: str,
    payload: dict[str, Any],
    actor: User,
) -> dict[str, Any]:
    """Admin-only edit for archived/completed workflow metadata, outcome state, and archive notes."""
    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if not case:
        raise ValueError("완료된 워크플로우 케이스를 찾을 수 없습니다.")
    if str(case.state or "").upper() not in COMPLETED_WORKFLOW_STATES:
        raise ValueError("결재가 끝난 문서만 완료 문서함에서 수정할 수 있습니다.")

    new_title = str(payload.get("title") or "").strip()
    if new_title:
        case.title = new_title[:200]
    new_prio = str(payload.get("priority") or "").strip().upper()
    if new_prio in {"LOW", "NORMAL", "HIGH", "URGENT"}:
        case.priority = new_prio
    new_state = str(payload.get("state") or "").strip().upper()
    # 결재 결과(완료·반려·취소)는 보관함에서 바꾸지 않는다. 바꾸면 결재 없이 발주 입고·여신 해제가 열린다
    if new_state and new_state in COMPLETED_WORKFLOW_STATES and new_state != str(case.state or "").upper():
        raise ValueError("결재 결과는 완료 문서함에서 바꿀 수 없습니다. 다시 결재가 필요하면 새로 기안하세요.")

    cycle_row = (
        db.query(ErpWorkflowCaseCycle)
        .filter(ErpWorkflowCaseCycle.case_id == case.id)
        .order_by(ErpWorkflowCaseCycle.cycle.desc())
        .first()
    )
    if cycle_row:
        if "body" in payload and payload["body"] is not None:
            cycle_row.body = str(payload["body"])
        if "archiveNote" in payload and payload["archiveNote"] is not None:
            facts = dict(cycle_row.facts_json) if isinstance(cycle_row.facts_json, dict) else {}
            facts["archiveNote"] = str(payload["archiveNote"]).strip()[:500]
            cycle_row.facts_json = facts
            flag_modified(cycle_row, "facts_json")

    case.version = int(case.version or 1) + 1
    db.add(
        ErpWorkflowCaseEvent(
            id=str(uuid4()),
            case_id=case.id,
            cycle_id=cycle_row.id if cycle_row else "",
            actor_id=int(getattr(actor, "id", 0) or 0),
            actor_name=str(getattr(actor, "name", "") or getattr(actor, "email", "관리자")),
            action="ADMIN_ARCHIVE_EDIT",
            comment=f"완료 보관함 관리자 수정 ({str(payload.get('archiveNote') or case.title)[:120]})",
            case_version=case.version,
        )
    )
    db.commit()
    db.refresh(case)
    return {"ok": True, "case": evaluate_case_detail(db, case)}


def delete_completed_workflow_admin(db: Session, case_id: str, actor: User) -> dict[str, Any]:
    """Admin-only deletion of a completed/archived workflow case and its cycle/tasks/events."""
    _ = actor
    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if not case:
        raise ValueError("완료된 워크플로우 케이스를 찾을 수 없습니다.")
    if str(case.state or "").upper() not in COMPLETED_WORKFLOW_STATES:
        raise ValueError("진행 중인 워크플로우는 삭제할 수 없습니다. 완료 상태인 케이스만 삭제 가능합니다.")

    case_no = case.case_no
    title = case.title
    db.query(ErpWorkflowCaseEvent).filter(ErpWorkflowCaseEvent.case_id == case.id).delete()
    db.query(ErpWorkflowCaseTask).filter(ErpWorkflowCaseTask.case_id == case.id).delete()
    db.query(ErpWorkflowCaseCycle).filter(ErpWorkflowCaseCycle.case_id == case.id).delete()
    db.delete(case)
    db.commit()
    return {"ok": True, "caseNo": case_no, "title": title}
