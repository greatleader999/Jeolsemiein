"""TechMentor PLM <-> Jeolsemiein ERP S2S bridge, HMAC signing, identity mapping, and transactional Outbox."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.config import mask_secret
from app.models import ErpPlmBinding, ErpPlmSyncOutbox, ErpUserIdentityMap, ErpWorkflowCase, User


def sign_plm_payload(secret: str, body_bytes: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def verify_plm_signature(secret: str, body_bytes: bytes, signature: str) -> bool:
    if not secret or not signature:
        return False
    expected = sign_plm_payload(secret, body_bytes)
    sig_clean = signature.strip()
    if not sig_clean.startswith("sha256="):
        sig_clean = f"sha256={sig_clean}"
    return hmac.compare_digest(expected, sig_clean)


def get_or_create_binding(db: Session) -> ErpPlmBinding:
    row = db.query(ErpPlmBinding).order_by(ErpPlmBinding.id.asc()).first()
    if not row:
        row = ErpPlmBinding(
            base_url="http://localhost:8001",
            owner_tenant_id="11111111-1111-4111-8111-111111111111",
            technical_field_id="22222222-2222-4222-8222-222222222222",
            collection_id="33333333-3333-4333-8333-333333333333",
            package_scope_key="core:",
            shared_secret="",
            enabled=False,
        )
        db.add(row)
        db.flush()
    return row


def serialize_binding(b: ErpPlmBinding) -> dict[str, Any]:
    return {
        "id": b.id,
        "baseUrl": b.base_url,
        "ownerTenantId": b.owner_tenant_id,
        "technicalFieldId": b.technical_field_id,
        "collectionId": b.collection_id,
        "packageScopeKey": b.package_scope_key,
        "hasSharedSecret": bool(b.shared_secret),
        "maskedSharedSecret": mask_secret(b.shared_secret),
        "enabled": bool(b.enabled),
        "lastSyncedAt": b.last_synced_at.isoformat() if b.last_synced_at else "",
        "updatedAt": b.updated_at.isoformat() if b.updated_at else "",
    }


def enqueue_outbox_event(
    db: Session,
    *,
    direction: str,
    event_type: str,
    entity_id: str,
    payload: dict[str, Any],
    manifest_hash: str = "",
    state: str = "PENDING",
) -> ErpPlmSyncOutbox:
    ev = ErpPlmSyncOutbox(
        id=str(uuid4()),
        direction=direction,
        event_type=event_type,
        entity_id=entity_id,
        manifest_hash=manifest_hash,
        payload_json=payload,
        state=state,
        attempts=0,
        fencing_generation=1,
        last_error="",
    )
    db.add(ev)
    db.flush()
    return ev


def enqueue_safety_evidence_callback(db: Session, case: ErpWorkflowCase) -> ErpPlmSyncOutbox:
    """Queue a TechMentor Release SafetyEvidence & ECO cost/disposition callback when an external ECO succeeds."""
    from app.models import ErpEcoChangeOrder, ErpWorkflowCaseCycle

    binding = get_or_create_binding(db)
    eco = (
        db.query(ErpEcoChangeOrder)
        .filter(ErpEcoChangeOrder.workflow_case_id == case.id)
        .first()
    )
    if not eco and case.external_case_id:
        eco = (
            db.query(ErpEcoChangeOrder)
            .filter(ErpEcoChangeOrder.techmentor_package_id == case.external_case_id)
            .first()
        )
    cycle_row = (
        db.query(ErpWorkflowCaseCycle)
        .filter(ErpWorkflowCaseCycle.case_id == case.id)
        .order_by(ErpWorkflowCaseCycle.cycle.desc())
        .first()
    )
    facts = dict(cycle_row.facts_json or {}) if cycle_row else {}
    policy = eco.disposition if eco else str(facts.get("disposition") or "USE_UP")
    cost_delta = float(eco.est_cost_delta_krw) if eco else float(facts.get("estCostDeltaKrw") or 0)
    payload = {
        "evidence_id": str(uuid4()),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "manifest_hash": case.manifest_hash or hashlib.sha256(case.id.encode("utf-8")).hexdigest(),
        "scope": {
            "owner_tenant_id": binding.owner_tenant_id,
            "technical_field_id": binding.technical_field_id,
            "collection_id": binding.collection_id,
            "package_scope_key": binding.package_scope_key,
        },
        "external_case_id": case.external_case_id,
        "external_node_key": case.external_node_key,
        "erp_case_id": case.id,
        "erp_case_no": case.case_no,
        "erp_case_state": case.state,
        "eco_no": eco.eco_no if eco else str(facts.get("ecoNo") or ""),
        "open_checkout_ids": [],
        "unresolved_conflict_ids": [],
        "disposition_summary": {
            "policy": policy,
            "estimatedCostDeltaKrw": cost_delta,
            "approvedAt": datetime.now(timezone.utc).isoformat(),
        },
    }
    return enqueue_outbox_event(
        db,
        direction="OUTBOUND",
        event_type="ECO_SAFETY_EVIDENCE",
        entity_id=case.id,
        payload=payload,
        manifest_hash=payload["manifest_hash"],
        state="PENDING",
    )


def receive_techmentor_handoff(
    db: Session,
    payload: dict[str, Any],
    actor: User | None = None,
) -> tuple[ErpWorkflowCase, bool]:
    """Idempotently ingest an ECO/ECR handoff from TechMentor PLM into Jeolsemiein Workflow."""
    from app.services.workflow_service import canonical_hash, create_workflow_case

    ext_case_id = str(payload.get("external_case_id") or payload.get("case_id") or "").strip()
    manifest_hash = str(payload.get("manifest_hash") or "").strip()
    if not manifest_hash:
        manifest_hash = canonical_hash({"external_case_id": ext_case_id, "payload": payload})

    if ext_case_id:
        existing = (
            db.query(ErpWorkflowCase)
            .filter(
                ErpWorkflowCase.external_source == "TECHMENTOR",
                ErpWorkflowCase.external_case_id == ext_case_id,
                ErpWorkflowCase.manifest_hash == manifest_hash,
            )
            .first()
        )
        if existing:
            return existing, False

    blueprint_code = str(payload.get("blueprint_code") or "ENG-02").strip()
    title = str(payload.get("title") or f"[TechMentor ECO] {ext_case_id or '변경 영향평가'}").strip()
    body = str(payload.get("body") or "TechMentor PLM에서 전달된 설계변경(ECO) ERP 영향평가 및 승인 요청입니다.").strip()
    facts = dict(payload.get("facts") or {})
    if payload.get("bom_diff"):
        facts["bom_diff"] = payload["bom_diff"]
    if payload.get("disposition"):
        facts["disposition"] = payload["disposition"]
    if payload.get("effectivity"):
        facts["effectivity"] = payload["effectivity"]

    resolved_author = actor
    ext_actor_uuid = str(payload.get("actor_id") or "").strip()
    if resolved_author is None and ext_actor_uuid:
        mapped = (
            db.query(ErpUserIdentityMap)
            .filter(ErpUserIdentityMap.techmentor_actor_id == ext_actor_uuid)
            .first()
        )
        if mapped:
            resolved_author = db.query(User).filter(User.id == mapped.erp_user_id).first()

    case = create_workflow_case(
        db=db,
        blueprint_code=blueprint_code,
        title=title,
        author=resolved_author,
        body=body,
        facts=facts,
        priority=str(payload.get("priority") or "HIGH"),
        external_source="TECHMENTOR",
        external_case_id=ext_case_id or f"TM-{uuid4().hex[:8].upper()}",
        external_node_key=str(payload.get("external_node_key") or "erp_impact"),
        manifest_hash=manifest_hash,
        pre_completed_keys=list(payload.get("completed_nodes") or ["review_1"]),
    )

    # Auto-link / create an ErpEcoChangeOrder when an engineering handoff arrives from TechMentor
    if blueprint_code.startswith("ENG-") or str(payload.get("changeKind") or "").upper() in {"ECR", "ECO", "ECN"}:
        from app.models import ErpBomBaseline, ErpEcoChangeOrder
        from app.services.erp_crud_service import next_doc_no

        pkg_id = ext_case_id or case.external_case_id
        existing_eco = (
            db.query(ErpEcoChangeOrder)
            .filter(ErpEcoChangeOrder.techmentor_package_id == pkg_id)
            .first()
        )
        if not existing_eco:
            kind = str(payload.get("changeKind") or ("ECR" if blueprint_code == "ENG-01" else "ECN" if blueprint_code == "ENG-03" else "ECO")).upper()
            target_code = str(payload.get("targetItemCode") or facts.get("targetItemCode") or "PRD-CTRL-01").strip().upper()
            active_b = (
                db.query(ErpBomBaseline)
                .filter(ErpBomBaseline.product_item_code == target_code, ErpBomBaseline.state == "RELEASED")
                .order_by(ErpBomBaseline.created_at.desc())
                .first()
            )
            eco_no = next_doc_no(db, ErpEcoChangeOrder, ErpEcoChangeOrder.eco_no, kind)
            db.add(
                ErpEcoChangeOrder(
                    id=str(uuid4()),
                    eco_no=eco_no,
                    change_kind=kind,
                    title=title,
                    reason=body,
                    target_item_code=target_code,
                    from_baseline_id=str(payload.get("fromBaselineId") or (active_b.id if active_b else "")),
                    to_baseline_id=str(payload.get("toBaselineId") or ""),
                    disposition=str(payload.get("disposition") or facts.get("disposition") or "USE_UP").upper(),
                    effectivity_mode=str(payload.get("effectivityMode") or "DATE").upper(),
                    effectivity_value=str(payload.get("effectivityValue") or datetime.now(timezone.utc).date().isoformat()),
                    est_cost_delta_krw=float(facts.get("estCostDeltaKrw") or 0.0),
                    impact_rows_json=[],
                    workflow_case_id=case.id,
                    techmentor_package_id=pkg_id,
                    techmentor_revision=str(payload.get("techmentorRevision") or facts.get("revision") or ""),
                    row_version=1,
                    state="IN_REVIEW",
                    created_by=resolved_author.email if resolved_author else "techmentor-plm",
                )
            )

    binding = get_or_create_binding(db)
    binding.last_synced_at = datetime.now(timezone.utc)
    enqueue_outbox_event(
        db,
        direction="INBOUND",
        event_type="ECO_HANDOFF",
        entity_id=case.id,
        payload=payload,
        manifest_hash=manifest_hash,
        state="ACKED",
    )
    db.flush()
    return case, True


async def retry_outbox_event(db: Session, outbox_id: str) -> dict[str, Any]:
    ev = db.query(ErpPlmSyncOutbox).filter(ErpPlmSyncOutbox.id == outbox_id).first()
    if not ev:
        raise ValueError("Outbox 이벤트를 찾을 수 없습니다.")
    binding = get_or_create_binding(db)
    ev.attempts += 1
    ev.fencing_generation += 1

    if not binding.enabled or not binding.base_url.strip():
        ev.state = "FAILED"
        ev.last_error = "TechMentor PLM 연계가 비활성화 상태이거나 Base URL이 비어 있습니다."
        db.commit()
        return serialize_outbox(ev)

    url = f"{binding.base_url.rstrip('/')}/api/plm/erp-callback"
    body_bytes = json.dumps(ev.payload_json, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-Jeolsemiein-Event": ev.event_type,
        "X-Idempotency-Key": ev.manifest_hash or ev.id,
    }
    if binding.shared_secret:
        headers["X-Jeolsemiein-Signature"] = sign_plm_payload(binding.shared_secret, body_bytes)

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)) as client:
            resp = await client.post(url, content=body_bytes, headers=headers)
            resp.raise_for_status()
        ev.state = "DELIVERED"
        ev.last_error = ""
        binding.last_synced_at = datetime.now(timezone.utc)
    except Exception as exc:
        ev.state = "FAILED"
        ev.last_error = f"{type(exc).__name__}: {str(exc)[:180]}"
    db.commit()
    return serialize_outbox(ev)


async def test_techmentor_connection(db: Session) -> dict[str, Any]:
    binding = get_or_create_binding(db)
    base = (binding.base_url or "").strip().rstrip("/")
    if not base:
        return {"ok": False, "latencyMs": 0, "message": "TechMentor Base URL을 입력하세요."}
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=4.0, read=6.0, write=4.0, pool=4.0)) as client:
            resp = await client.get(f"{base}/api/health")
            ms = int((time.perf_counter() - started) * 1000)
            if resp.status_code < 400:
                return {"ok": True, "latencyMs": ms, "message": f"TechMentor PLM 연결 정상 ({base}, {ms}ms)"}
            return {"ok": False, "latencyMs": ms, "message": f"HTTP {resp.status_code} 응답 수신 ({base})"}
    except Exception as exc:
        ms = int((time.perf_counter() - started) * 1000)
        return {"ok": False, "latencyMs": ms, "message": f"연결 실패 ({base}): {type(exc).__name__}"}


async def dispatch_pending_outbox_events(db: Session, limit: int = 20) -> dict[str, Any]:
    pending = (
        db.query(ErpPlmSyncOutbox)
        .filter(
            ErpPlmSyncOutbox.direction == "OUTBOUND",
            ErpPlmSyncOutbox.state.in_(["PENDING", "FAILED"]),
        )
        .order_by(ErpPlmSyncOutbox.created_at.asc())
        .limit(limit)
        .all()
    )
    results: list[dict[str, Any]] = []
    delivered = 0
    failed = 0
    for ev in pending:
        res = await retry_outbox_event(db, ev.id)
        results.append(res)
        if res.get("state") == "DELIVERED":
            delivered += 1
        else:
            failed += 1
    return {"totalProcessed": len(results), "delivered": delivered, "failed": failed, "events": results}


def serialize_outbox(ev: ErpPlmSyncOutbox) -> dict[str, Any]:
    return {
        "id": ev.id,
        "direction": ev.direction,
        "eventType": ev.event_type,
        "entityId": ev.entity_id,
        "manifestHash": ev.manifest_hash,
        "state": ev.state,
        "attempts": ev.attempts,
        "fencingGeneration": ev.fencing_generation,
        "lastError": ev.last_error,
        "createdAt": ev.created_at.isoformat() if ev.created_at else "",
        "updatedAt": ev.updated_at.isoformat() if ev.updated_at else "",
    }
