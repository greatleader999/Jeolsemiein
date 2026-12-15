"""TechMentor-compatible DAG Workflow engine + real-time 4-rule Bottleneck Radar."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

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
            "definition": r.draft_json,
            "updatedAt": r.updated_at.isoformat() if r.updated_at else "",
        }
        for r in rows
    ]


def create_blueprint(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    code = str(payload.get("code") or "").strip().upper()
    if not code:
        raise ValueError("블루프린트 코드를 입력하세요.")
    if db.query(ErpWorkflowBlueprint).filter(ErpWorkflowBlueprint.blueprint_code == code).first():
        raise ValueError("동일한 블루프린트 코드가 이미 존재합니다.")
    wf_id = str(uuid4())
    ver_id = str(uuid4())
    defn = {
        "nodes": payload.get("nodes") or [],
        "required_documents": payload.get("requiredDocuments") or [],
    }
    if not defn["nodes"]:
        raise ValueError("최소 1개 이상의 워크플로우 노드가 필요합니다.")
    bp = ErpWorkflowBlueprint(
        id=wf_id,
        blueprint_code=code,
        category=str(payload.get("category") or code[:3]).upper(),
        name=str(payload.get("name") or code).strip(),
        description=str(payload.get("description") or "").strip(),
        draft_json=defn,
        version=1,
        state="PUBLISHED",
        published_version_id=ver_id,
        created_by=actor.id,
    )
    ver = ErpWorkflowVersion(
        id=ver_id,
        workflow_id=wf_id,
        number=1,
        name=bp.name,
        description=bp.description,
        definition_json=defn,
        content_hash=canonical_hash(defn),
        published_by=actor.id,
    )
    db.add_all([bp, ver])
    db.commit()
    return {"id": bp.id, "code": bp.blueprint_code, "name": bp.name, "version": bp.version, "state": bp.state}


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
        if all(state_by_key.get(p) == "APPROVED" for p in parents):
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
    ver = db.query(ErpWorkflowVersion).filter(ErpWorkflowVersion.id == bp.published_version_id).first()
    if not ver:
        raise ValueError("블루프린트 발행 버전을 찾을 수 없습니다.")

    now = datetime.now(timezone.utc)
    defn = ver.definition_json or {"nodes": []}
    nodes = list(defn.get("nodes") or [])
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()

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
        case.version += 1
    elif act == "HOLD":
        if task.state != "PENDING":
            raise ValueError("진행 중(PENDING)인 태스크만 보류할 수 있습니다.")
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
    total_age_h = round(max(0.1, (ref_now - created_utc).total_seconds() / 3600.0), 1)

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
        "facts": cycle_row.facts_json if cycle_row else {},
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
        "events": [
            {
                "id": e.id,
                "actorName": e.actor_name,
                "action": e.action,
                "comment": e.comment,
                "caseVersion": e.case_version,
                "createdAt": e.created_at.isoformat() if e.created_at else "",
            }
            for e in events
        ],
        "createdAt": created_utc.isoformat(),
    }


def build_workflow_radar(db: Session, current_user: User | None = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    cases = db.query(ErpWorkflowCase).order_by(ErpWorkflowCase.updated_at.desc()).all()
    details = [evaluate_case_detail(db, c, now=now) for c in cases]

    active_cnt = sum(1 for d in details if d["state"] in {"ACTIVE", "REWORK"})
    bottleneck_cases = [d for d in details if d["hasBottleneck"] and d["state"] != "SUCCEEDED"]
    all_done_or_active_tasks = [n for d in details for n in d["nodes"] if n["nodeType"] != "CC"]
    sla_eval_tasks = [n for n in all_done_or_active_tasks if n["state"] in {"APPROVED", "PENDING", "ON_HOLD", "REJECTED"}]
    sla_ok_cnt = sum(1 for n in sla_eval_tasks if n["overdueHours"] <= 0 and "OVERDUE" not in n["bottleneckReasons"])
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
        },
        "deptRanking": dept_ranking,
        "cases": details,
        "myTasks": my_tasks,
        "blueprints": list_blueprints(db),
    }
