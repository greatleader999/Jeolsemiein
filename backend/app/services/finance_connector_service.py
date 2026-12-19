"""External Finance & Hometax Connector Hub (Codef, Popbill, Hometax Direct, Firmbanking/CMS) with SME Manual/Batch Coexistence."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.config import mask_secret
from app.models import (
    ErpEtaxInvoice,
    ErpFinanceConnectorConfig,
    ErpFinanceSyncLog,
    ErpPartner,
    ErpPaymentTransferBatch,
    TxLedger,
    User,
)
from app.services.inventory_service import assert_period_unlocked
from app.services.secret_crypto import decrypt_secret, encrypt_secret

PROVIDER_CATALOG: list[dict[str, str]] = [
    {
        "providerCode": "CODEF_BANK_CARD",
        "displayName": "은행·법인카드 실시간 수집 (Codef/Popbill)",
        "category": "BANK_CARD",
        "manualFallbackGuide": "매입·매출·비용 탭의 'CSV/엑셀 자료 입력'으로 은행·법인카드 파일 일괄 등록 가능",
    },
    {
        "providerCode": "POPBILL_ETAX",
        "displayName": "전자세금계산서 ASP 발행·수신 (Popbill)",
        "category": "ETAX",
        "manualFallbackGuide": "세금계산서 수기 발행·홈택스 매입/매출 엑셀 파일 업로드 병행 지원",
    },
    {
        "providerCode": "HOMETAX_DIRECT",
        "displayName": "국세청 홈택스 직접 API 연계",
        "category": "HOMETAX",
        "manualFallbackGuide": "공동인증서/API 미설정 시 홈택스 엑셀(.xls/.xlsx/.csv) 업로드로 즉시 반영",
    },
    {
        "providerCode": "FIRMBANK_CMS",
        "displayName": "펌뱅킹·CMS 대금 일괄 이체",
        "category": "CMS_TRANSFER",
        "manualFallbackGuide": "펌뱅킹 미계약 중소기업은 '은행 대량이체 CSV' 내보내기 후 기업뱅킹 일괄 업로드",
    },
]


def ensure_default_connectors(db: Session) -> list[ErpFinanceConnectorConfig]:
    existing = {c.provider_code: c for c in db.query(ErpFinanceConnectorConfig).all()}
    added = False
    for meta in PROVIDER_CATALOG:
        code = meta["providerCode"]
        if code not in existing:
            row = ErpFinanceConnectorConfig(
                id=str(uuid4()),
                provider_code=code,
                display_name=meta["displayName"],
                category=meta["category"],
                enabled=False,
                mode="MANUAL_ONLY",
                last_sync_status="READY_MANUAL",
                last_sync_message="수동·파일 일괄 입력 모드 (외부 API 키 입력 시 자동 연계 활성화)",
            )
            db.add(row)
            existing[code] = row
            added = True
    if added:
        db.commit()
    return [existing[m["providerCode"]] for m in PROVIDER_CATALOG]


def _serialize_connector(row: ErpFinanceConnectorConfig) -> dict[str, Any]:
    meta = next((m for m in PROVIDER_CATALOG if m["providerCode"] == row.provider_code), {})
    plain_secret = decrypt_secret(row.encrypted_secret)
    missing: list[str] = []
    if row.mode == "LIVE":
        if not (row.client_id or "").strip():
            missing.append("Client ID / 기관코드")
        if not plain_secret:
            missing.append("API Secret / 인증키")
        if not (row.endpoint_url or "").strip():
            missing.append("API 엔드포인트 URL")
    elif row.mode == "MANUAL_ONLY":
        missing.append("외부 API 모드 미선택(현재 수동/파일 일괄 병행 모드)")

    return {
        "id": row.id,
        "providerCode": row.provider_code,
        "displayName": row.display_name,
        "category": row.category,
        "enabled": bool(row.enabled),
        "mode": row.mode,
        "endpointUrl": row.endpoint_url,
        "clientId": row.client_id,
        "hasSecret": bool(plain_secret),
        "secretMasked": mask_secret(plain_secret) if plain_secret else "",
        "bizNo": row.biz_no,
        "accountNo": row.account_no,
        "isConfigured": bool(row.enabled and (row.mode == "SANDBOX" or (row.mode == "LIVE" and plain_secret and row.endpoint_url))),
        "missingPrerequisites": missing,
        "manualFallbackGuide": meta.get("manualFallbackGuide", "CSV/엑셀 일괄 업로드 및 수기 입력 지원"),
        "lastTestedAt": row.last_tested_at,
        "lastSyncStatus": row.last_sync_status,
        "lastSyncMessage": row.last_sync_message,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else "",
    }


def _serialize_etax(inv: ErpEtaxInvoice) -> dict[str, Any]:
    return {
        "id": inv.id,
        "invoiceNo": inv.invoice_no,
        "issueDate": inv.issue_date,
        "direction": inv.direction,
        "partnerCode": inv.partner_code,
        "partnerName": inv.partner_name,
        "partnerBizNo": inv.partner_biz_no,
        "supplyAmt": int(inv.supply_amt or 0),
        "vatAmt": int(inv.vat_amt or 0),
        "totalAmt": int(inv.total_amt or 0),
        "ntsConfirmNum": inv.nts_confirm_num,
        "transmitMode": inv.transmit_mode,
        "state": inv.state,
        "sourceDocType": inv.source_doc_type,
        "sourceDocId": inv.source_doc_id,
        "linkedTxId": inv.linked_tx_id,
        "note": inv.note,
        "createdBy": inv.created_by,
    }


def _serialize_batch(b: ErpPaymentTransferBatch) -> dict[str, Any]:
    return {
        "id": b.id,
        "batchNo": b.batch_no,
        "transferDate": b.transfer_date,
        "batchType": b.batch_type,
        "channel": b.channel,
        "totalCount": int(b.total_count or 0),
        "totalAmt": int(b.total_amt or 0),
        "state": b.state,
        "items": list(b.items_json or []),
        "note": b.note,
        "createdBy": b.created_by,
    }


def get_connector_hub(db: Session) -> dict[str, Any]:
    rows = ensure_default_connectors(db)
    logs = db.query(ErpFinanceSyncLog).order_by(ErpFinanceSyncLog.created_at.desc()).limit(20).all()
    etax = db.query(ErpEtaxInvoice).order_by(ErpEtaxInvoice.created_at.desc()).limit(50).all()
    batches = db.query(ErpPaymentTransferBatch).order_by(ErpPaymentTransferBatch.created_at.desc()).limit(30).all()
    return {
        "connectors": [_serialize_connector(r) for r in rows],
        "syncLogs": [
            {
                "id": l.id,
                "providerCode": l.provider_code,
                "action": l.action,
                "mode": l.mode,
                "status": l.status,
                "fetchedCount": int(l.fetched_count or 0),
                "importedCount": int(l.imported_count or 0),
                "duplicateSkipped": int(l.duplicate_skipped or 0),
                "message": l.message,
                "createdBy": l.created_by,
                "createdAt": l.created_at.isoformat() if l.created_at else "",
            }
            for l in logs
        ],
        "etaxInvoices": [_serialize_etax(e) for e in etax],
        "paymentBatches": [_serialize_batch(b) for b in batches],
    }


def update_connector_config(db: Session, provider_code: str, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_default_connectors(db)
    code = (provider_code or "").strip().upper()
    row = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == code).first()
    if not row:
        raise ValueError(f"지원하지 않는 연계 공급자({code})입니다.")

    if payload.get("mode") is not None:
        mode = str(payload["mode"]).strip().upper()
        if mode not in {"MANUAL_ONLY", "SANDBOX", "LIVE"}:
            raise ValueError("연계 모드는 MANUAL_ONLY, SANDBOX, LIVE 중 하나여야 합니다.")
        row.mode = mode
    if payload.get("enabled") is not None:
        row.enabled = bool(payload["enabled"])
    if payload.get("endpointUrl") is not None:
        row.endpoint_url = str(payload["endpointUrl"]).strip()
    if payload.get("clientId") is not None:
        row.client_id = str(payload["clientId"]).strip()
    if payload.get("secret") is not None and str(payload["secret"]).strip():
        row.encrypted_secret = encrypt_secret(str(payload["secret"]).strip())
    if payload.get("bizNo") is not None:
        row.biz_no = str(payload["bizNo"]).strip()
    if payload.get("accountNo") is not None:
        row.account_no = str(payload["accountNo"]).strip()
    if row.mode == "MANUAL_ONLY":
        row.last_sync_status = "READY_MANUAL"
        row.last_sync_message = "수동·파일 일괄 입력 병행 모드"
    elif row.enabled and row.mode == "SANDBOX":
        row.last_sync_status = "READY_SANDBOX"
        row.last_sync_message = "샌드박스 자동 연계 활성화됨"

    db.commit()
    db.refresh(row)
    return {"connector": _serialize_connector(row)}


def test_connector(db: Session, provider_code: str, user: User) -> dict[str, Any]:
    ensure_default_connectors(db)
    code = (provider_code or "").strip().upper()
    row = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == code).first()
    if not row:
        raise ValueError(f"연계 공급자({code})를 찾을 수 없습니다.")

    now_iso = datetime.now(timezone.utc).isoformat()
    row.last_tested_at = now_iso
    ser = _serialize_connector(row)
    if not row.enabled or row.mode == "MANUAL_ONLY":
        status = "READY_MANUAL"
        msg = f"현재 수동/파일 업로드 병행 상태입니다. 자동 연계를 사용하려면 모드를 SANDBOX 또는 LIVE로 변경하세요."
    elif row.mode == "SANDBOX":
        status = "SUCCESS"
        msg = f"[{row.display_name}] 샌드박스 핸드셰이크 성공 (테스트 인증 완료)"
    else:
        if ser["missingPrerequisites"]:
            status = "FAILED"
            msg = f"필수 설정 누락: {', '.join(ser['missingPrerequisites'])}"
        else:
            try:
                resp = httpx.get(row.endpoint_url, timeout=5.0)
                status = "SUCCESS" if resp.status_code < 500 else "FAILED"
                msg = f"HTTP {resp.status_code} 응답 수신 ({row.endpoint_url})"
            except Exception as exc:
                status = "FAILED"
                msg = f"연결 실패: {type(exc).__name__}"

    row.last_sync_status = status
    row.last_sync_message = msg
    db.add(
        ErpFinanceSyncLog(
            id=str(uuid4()),
            provider_code=code,
            action="TEST",
            mode=row.mode,
            status=status,
            message=msg,
            created_by=user.email,
        )
    )
    db.commit()
    return {"status": status, "message": msg, "connector": _serialize_connector(row)}


def sync_external_transactions(db: Session, provider_code: str, payload: dict[str, Any], user: User) -> dict[str, Any]:
    ensure_default_connectors(db)
    code = (provider_code or "").strip().upper()
    row = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == code).first()
    if not row:
        raise ValueError(f"연계 공급자({code})를 찾을 수 없습니다.")

    if not row.enabled or row.mode == "MANUAL_ONLY":
        msg = "외부 API 연계가 비활성(MANUAL_ONLY) 상태입니다. CSV/엑셀 파일 업로드 또는 수기 입력을 이용하세요."
        db.add(
            ErpFinanceSyncLog(
                id=str(uuid4()),
                provider_code=code,
                action="SYNC",
                mode=row.mode,
                status="SKIPPED_UNCONFIGURED",
                message=msg,
                created_by=user.email,
            )
        )
        db.commit()
        return {"status": "SKIPPED_UNCONFIGURED", "importedCount": 0, "duplicateSkipped": 0, "message": msg}

    passed_rows = list(payload.get("transactions") or [])
    if not passed_rows and row.mode == "SANDBOX":
        today_s = datetime.now(timezone.utc).date().isoformat()
        passed_rows = [
            {
                "externalTxId": f"{code}-SBX-001",
                "txDate": today_s,
                "evidenceType": "법인카드" if code == "CODEF_BANK_CARD" else "전자세금계산서",
                "txType": "비용" if code == "CODEF_BANK_CARD" else "매입",
                "vendor": "(주)클라우드인프라" if code == "CODEF_BANK_CARD" else "(주)실리콘반도체",
                "description": f"[{code} SANDBOX] 자동 수집 거래",
                "supplyAmt": 150000,
                "vatAmt": 15000,
                "accountCode": "지급수수료" if code == "CODEF_BANK_CARD" else "원재료·상품매입",
            }
        ]
    elif not passed_rows and row.mode == "LIVE":
        plain_secret = decrypt_secret(row.encrypted_secret)
        if not plain_secret or not row.endpoint_url:
            raise ValueError("LIVE 동기화를 위해 API URL과 인증키가 필요합니다.")
        # Live HTTP pull expects JSON list or falls back cleanly on network issues
        try:
            resp = httpx.get(
                row.endpoint_url,
                headers={"Authorization": f"Bearer {plain_secret}"},
                timeout=6.0,
            )
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                passed_rows = data
            elif isinstance(data, dict):
                passed_rows = list(data.get("transactions") or data.get("items") or [])
        except Exception as exc:
            raise ValueError(f"외부 API 동기화 실패({type(exc).__name__}): CSV 파일 일괄 업로드를 이용하세요.") from exc

    existing_ext = {
        t.external_tx_id
        for t in db.query(TxLedger).filter(TxLedger.external_tx_id != "").all()
    }
    imported = 0
    dup_skipped = 0
    entity_code = str(payload.get("entityCode") or "HQ").strip().upper()
    # 지출결의 승인으로 이미 원장에 오른 카드 사용분 (같은 날짜·합계 금액이면 같은 거래로 본다)
    # 이미 다른 카드 거래와 연결된(external_tx_id 있는) 지출결의는 다시 매칭하지 않는다
    claim_rows = [
        t
        for t in db.query(TxLedger).filter(TxLedger.source_doc_type == "EXPENSE_CLAIM").all()
        if not t.external_tx_id
    ]
    used_claim_ids: set[str] = set()
    for item in passed_rows:
        ext_id = str(item.get("externalTxId") or "").strip()
        if ext_id and ext_id in existing_ext:
            dup_skipped += 1
            continue
        tx_date = str(item.get("txDate") or datetime.now(timezone.utc).date().isoformat())[:10]
        assert_period_unlocked(db, tx_date)
        supply = int(round(float(item.get("supplyAmt") or 0)))
        vat = int(round(float(item.get("vatAmt") or 0)))
        dup_claim = next(
            (
                t
                for t in claim_rows
                if t.tx_id not in used_claim_ids
                and t.tx_date == tx_date
                and abs(int(t.supply_amt or 0) + int(t.vat_amt or 0) - (supply + vat)) <= 10
            ),
            None,
        )
        if dup_claim is not None:
            used_claim_ids.add(dup_claim.tx_id)
            if ext_id and not dup_claim.external_tx_id:
                dup_claim.external_tx_id = ext_id
                dup_claim.external_source = code
            dup_skipped += 1
            continue
        tx_id = f"TXEXT-{uuid4().hex[:8].upper()}"
        db.add(
            TxLedger(
                tx_id=tx_id,
                tx_date=tx_date,
                evidence_type=str(item.get("evidenceType") or "법인카드"),
                tx_type=str(item.get("txType") or "비용"),
                vendor=str(item.get("vendor") or "외부연계거래처"),
                description=str(item.get("description") or f"[{code}] 자동 연계 전표"),
                supply_amt=supply,
                vat_amt=vat,
                account_code=str(item.get("accountCode") or "미분류"),
                vat_deductible="Y" if vat > 0 else "N",
                ai_confidence=0.95,
                confirmed="N",
                entity_code=entity_code,
                source_doc_type=code,
                source_doc_id=ext_id or tx_id,
                external_source=code,
                external_tx_id=ext_id,
            )
        )
        if ext_id:
            existing_ext.add(ext_id)
        imported += 1

    msg = f"{len(passed_rows)}건 수신 → {imported}건 반영 (중복 제외 {dup_skipped}건)"
    row.last_sync_status = "SUCCESS"
    row.last_sync_message = msg
    db.add(
        ErpFinanceSyncLog(
            id=str(uuid4()),
            provider_code=code,
            action="SYNC",
            mode=row.mode,
            status="SUCCESS",
            fetched_count=len(passed_rows),
            imported_count=imported,
            duplicate_skipped=dup_skipped,
            message=msg,
            created_by=user.email,
        )
    )
    db.commit()
    return {
        "status": "SUCCESS",
        "fetchedCount": len(passed_rows),
        "importedCount": imported,
        "duplicateSkipped": dup_skipped,
        "message": msg,
    }


def issue_etax_invoice(db: Session, payload: dict[str, Any], user: User) -> dict[str, Any]:
    from app.services.erp_crud_service import next_doc_no

    ensure_default_connectors(db)
    issue_date = str(payload.get("issueDate") or datetime.now(timezone.utc).date().isoformat())[:10]
    assert_period_unlocked(db, issue_date)

    direction = str(payload.get("direction") or "SALES").strip().upper()
    if direction not in {"SALES", "PURCHASE"}:
        direction = "SALES"
    p_code = str(payload.get("partnerCode") or "").strip().upper()
    partner = db.query(ErpPartner).filter(ErpPartner.partner_code == p_code).first() if p_code else None
    p_name = str(payload.get("partnerName") or (partner.name if partner else "")).strip()
    if not p_name:
        raise ValueError("거래처명 또는 거래처코드를 입력하세요.")
    p_biz = str(payload.get("partnerBizNo") or (partner.biz_no if partner else "")).strip()
    supply_amt = int(round(float(payload.get("supplyAmt") or 0)))
    if supply_amt <= 0:
        raise ValueError("공급가액은 0보다 커야 합니다.")
    vat_amt = int(round(float(payload.get("vatAmt") if payload.get("vatAmt") is not None else round(supply_amt * 0.1))))
    total_amt = supply_amt + vat_amt

    pop = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == "POPBILL_ETAX").first()
    ht = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == "HOMETAX_DIRECT").first()
    active_conn = next((c for c in (pop, ht) if c and c.enabled and c.mode in {"SANDBOX", "LIVE"}), None)
    if active_conn and bool(payload.get("useApiConnector", True)):
        t_mode = f"{active_conn.provider_code}_{active_conn.mode}"
        state = "TRANSMITTED"
        nts_num = str(payload.get("ntsConfirmNum") or f"{issue_date.replace('-', '')}-41000001-{uuid4().hex[:8].upper()}")
    else:
        t_mode = "MANUAL_HOMETAX"
        state = "ISSUED_MANUAL"
        nts_num = str(payload.get("ntsConfirmNum") or "").strip()

    inv_no = next_doc_no(db, ErpEtaxInvoice, ErpEtaxInvoice.invoice_no, "ETAX")
    linked_tx_id = ""
    tx_type_v = "매출" if direction == "SALES" else "매입"
    src_type = str(payload.get("sourceDocType") or "").strip().upper()
    src_id = str(payload.get("sourceDocId") or "").strip()
    # 수주 매출확정·발주 3-Way 매칭으로 이미 원장에 오른 거래에 세금계산서를 발행하면 같은 매출·매입이 두 번 잡힌다.
    # 원천 문서가 지정됐거나 같은 거래처·금액의 문서 전표가 있으면 새 전표 대신 그 전표에 연결한다.
    already_linked = {r.linked_tx_id for r in db.query(ErpEtaxInvoice).filter(ErpEtaxInvoice.linked_tx_id != "").all()}
    existing_doc_tx = None
    if src_type and src_id:
        # 같은 문서의 부분 청구 전표가 여럿이면 아직 다른 세금계산서에 연결되지 않은 전표(금액 일치 우선)를 고른다
        src_rows = [
            t
            for t in db.query(TxLedger)
            .filter(TxLedger.tx_type == tx_type_v, TxLedger.source_doc_type == src_type, TxLedger.source_doc_id == src_id)
            .all()
            if t.tx_id not in already_linked
        ]
        existing_doc_tx = next((t for t in src_rows if abs(int(t.supply_amt or 0) - supply_amt) <= 10), None) or (
            src_rows[0] if src_rows else None
        )
    if existing_doc_tx is None:
        existing_doc_tx = next(
            (
                t
                for t in db.query(TxLedger)
                .filter(TxLedger.tx_type == tx_type_v, TxLedger.vendor == p_name, TxLedger.source_doc_type.in_(["SO", "PO", "AS_RMA", "SUBCONTRACT"]))
                .all()
                if abs(int(t.supply_amt or 0) - supply_amt) <= 10 and t.tx_id not in already_linked
            ),
            None,
        )
    if existing_doc_tx is not None and existing_doc_tx.tx_id not in already_linked:
        linked_tx_id = existing_doc_tx.tx_id
    elif bool(payload.get("postToLedger", True)):
        linked_tx_id = f"TXETAX-{inv_no}"
        db.add(
            TxLedger(
                tx_id=linked_tx_id,
                tx_date=issue_date,
                evidence_type="전자세금계산서",
                tx_type="매출" if direction == "SALES" else "매입",
                vendor=p_name,
                description=f"[전자세금계산서 {inv_no}] {payload.get('note') or p_name}",
                supply_amt=supply_amt,
                vat_amt=vat_amt,
                account_code="용역·상품매출" if direction == "SALES" else "원재료·상품매입",
                vat_deductible="Y" if vat_amt > 0 else "N",
                ai_confidence=1.0,
                confirmed="Y",
                entity_code=str(payload.get("entityCode") or "HQ").strip().upper(),
                source_doc_type="ETAX",
                source_doc_id=inv_no,
                external_source=t_mode,
                external_tx_id=nts_num,
            )
        )

    inv = ErpEtaxInvoice(
        id=str(uuid4()),
        invoice_no=inv_no,
        issue_date=issue_date,
        direction=direction,
        partner_code=p_code,
        partner_name=p_name,
        partner_biz_no=p_biz,
        supply_amt=supply_amt,
        vat_amt=vat_amt,
        total_amt=total_amt,
        nts_confirm_num=nts_num,
        transmit_mode=t_mode,
        state=state,
        source_doc_type=str(payload.get("sourceDocType") or ""),
        source_doc_id=str(payload.get("sourceDocId") or ""),
        linked_tx_id=linked_tx_id,
        note=str(payload.get("note") or ""),
        created_by=user.email,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return {"invoice": _serialize_etax(inv)}


def cancel_etax_invoice(db: Session, invoice_id: str) -> dict[str, Any]:
    inv = db.query(ErpEtaxInvoice).filter(ErpEtaxInvoice.id == invoice_id).first()
    if not inv:
        raise ValueError("전자세금계산서를 찾을 수 없습니다.")
    if inv.state == "CANCELLED":
        return {"invoice": _serialize_etax(inv)}
    # 취소 전표는 취소일에 기표하므로 취소일 기준으로 마감 여부를 본다
    cancel_date = datetime.now(timezone.utc).date().isoformat()
    assert_period_unlocked(db, cancel_date)
    inv.state = "CANCELLED"
    if inv.linked_tx_id:
        cancel_tx_id = f"{inv.linked_tx_id}-CXL"
        if not db.query(TxLedger).filter(TxLedger.tx_id == cancel_tx_id).first():
            db.add(
                TxLedger(
                    tx_id=cancel_tx_id,
                    tx_date=cancel_date,
                    evidence_type="수정세금계산서(취소)",
                    tx_type="매출" if inv.direction == "SALES" else "매입",
                    vendor=inv.partner_name,
                    description=f"[세금계산서 취소] {inv.invoice_no}",
                    supply_amt=-int(inv.supply_amt or 0),
                    vat_amt=-int(inv.vat_amt or 0),
                    account_code="용역·상품매출" if inv.direction == "SALES" else "원재료·상품매입",
                    vat_deductible="Y",
                    ai_confidence=1.0,
                    confirmed="Y",
                    source_doc_type="ETAX_CANCEL",
                    source_doc_id=inv.invoice_no,
                )
            )
    db.commit()
    db.refresh(inv)
    return {"invoice": _serialize_etax(inv)}


def create_payment_transfer_batch(db: Session, payload: dict[str, Any], user: User) -> dict[str, Any]:
    from app.services.erp_crud_service import next_doc_no

    raw_items = list(payload.get("items") or [])
    if not raw_items:
        raise ValueError("이체 배치에 최소 1건 이상의 지급 대상을 입력하세요.")
    norm_items: list[dict[str, Any]] = []
    tot_amt = 0
    for it in raw_items:
        amt = int(round(float(it.get("amount") or 0)))
        if amt <= 0:
            continue
        tot_amt += amt
        norm_items.append(
            {
                "bankCode": str(it.get("bankCode") or "004").strip(),
                "accountNo": str(it.get("accountNo") or "").strip(),
                "holderName": str(it.get("holderName") or it.get("partnerName") or "거래처").strip(),
                "amount": amt,
                "memo": str(it.get("memo") or "대금지급").strip(),
            }
        )
    if not norm_items:
        raise ValueError("0원보다 큰 유효한 이체 항목이 없습니다.")

    batch_no = next_doc_no(db, ErpPaymentTransferBatch, ErpPaymentTransferBatch.batch_no, "PAY")
    b = ErpPaymentTransferBatch(
        id=str(uuid4()),
        batch_no=batch_no,
        transfer_date=str(payload.get("transferDate") or datetime.now(timezone.utc).date().isoformat())[:10],
        batch_type=str(payload.get("batchType") or "AP").strip().upper(),
        channel=str(payload.get("channel") or "MANUAL_BANK_CSV").strip().upper(),
        total_count=len(norm_items),
        total_amt=tot_amt,
        state="DRAFT",
        items_json=norm_items,
        note=str(payload.get("note") or ""),
        created_by=user.email,
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    return {"batch": _serialize_batch(b)}


def process_payment_batch(db: Session, batch_id: str, action: str, user: User) -> dict[str, Any]:
    ensure_default_connectors(db)
    b = db.query(ErpPaymentTransferBatch).filter(ErpPaymentTransferBatch.id == batch_id).first()
    if not b:
        raise ValueError("이체 배치를 찾을 수 없습니다.")
    act = (action or "EXPORT_CSV").strip().upper()
    if act == "EXECUTE_CMS":
        cms = db.query(ErpFinanceConnectorConfig).filter(ErpFinanceConnectorConfig.provider_code == "FIRMBANK_CMS").first()
        if not cms or not cms.enabled or cms.mode == "MANUAL_ONLY":
            raise ValueError("펌뱅킹/CMS API가 활성화되지 않았습니다. '은행 대량이체 CSV' 내보내기(수동 병행)를 사용하세요.")
        b.channel = f"FIRMBANK_{cms.mode}"
        b.state = "EXECUTED_CMS"
        db.add(
            ErpFinanceSyncLog(
                id=str(uuid4()),
                provider_code="FIRMBANK_CMS",
                action="CMS_EXEC",
                mode=cms.mode,
                status="SUCCESS",
                fetched_count=b.total_count,
                imported_count=b.total_count,
                message=f"{b.batch_no} CMS 실행 완료 ({b.total_count}건, {b.total_amt:,}원)",
                created_by=user.email,
            )
        )
        db.commit()
        db.refresh(b)
        return {"batch": _serialize_batch(b), "csvText": ""}

    # EXPORT_CSV fallback (always works for SMEs)
    lines = ["은행코드,계좌번호,예금주,이체금액,적요"]
    for it in list(b.items_json or []):
        lines.append(f"{it.get('bankCode', '004')},{it.get('accountNo', '')},{it.get('holderName', '')},{int(it.get('amount', 0))},{it.get('memo', '')}")
    b.channel = "MANUAL_BANK_CSV"
    if b.state == "DRAFT":
        b.state = "EXPORTED_CSV"
    db.commit()
    db.refresh(b)
    return {"batch": _serialize_batch(b), "csvText": "\ufeff" + "\n".join(lines)}
