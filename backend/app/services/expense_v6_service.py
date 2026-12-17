"""Sprint 6-1 Service: Account-Scoped Corporate/Personal Cards, 9-Issuer CSV/Excel Batch Parser, Dedup & Reimbursement."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpCorporateCard,
    ErpExpenseBatch,
    ErpExpenseClaim,
    ErpExpenseReceipt,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.enterprise_ops_v5_service import (
    _serialize_expense_claim,
    create_expense_claim,
    decide_expense_claim,
)
from app.services.erp_crud_service import next_doc_no
from app.services.ledger_service import _clean_int, _normalize_date, parse_tabular_file

_CARD_ISSUERS = ("신한", "삼성", "현대", "KB국민", "롯데", "하나", "우리", "BC", "NH농협", "기타")


def _detect_issuer(filename: str, sample_text: str) -> str:
    combined = f"{filename} {sample_text}"
    if "신한" in combined or "shinhan" in combined.lower():
        return "신한"
    if "삼성" in combined or "samsung" in combined.lower():
        return "삼성"
    if "현대" in combined or "hyundai" in combined.lower():
        return "현대"
    if "kb" in combined.lower() or "국민" in combined:
        return "KB국민"
    if "롯데" in combined or "lotte" in combined.lower():
        return "롯데"
    if "하나" in combined or "hana" in combined.lower():
        return "하나"
    if "우리" in combined or "woori" in combined.lower():
        return "우리"
    if "bc" in combined.lower() or "비씨" in combined:
        return "BC"
    if "농협" in combined or "nh" in combined.lower():
        return "NH농협"
    return "기타"


def _classify_expense_row(vendor: str, mcc: str, card_kind: str) -> dict[str, str]:
    txt = f"{vendor} {mcc}".lower()
    if any(k in txt for k in ("주유", "gs칼텍스", "sk에너지", "에쓰오일", "하이패스", "주차", "톨게이트", "타이어", "정비", "세차")):
        acct = "차량유지비"
        cat = "VEHICLE" if card_kind != "PERSONAL_CARD" else "PERSONAL_CARD"
        deduct = "N"  # 비영업용 승용차 불공제 기본 가드 (사용자가 편집 가능)
    elif any(k in txt for k in ("코레일", "ktx", "srt", "항공", "대한항공", "아시아나", "호텔", "숙박", "야놀자", "택시", "카카오t")):
        acct = "출장비(여비교통비)"
        cat = "TRIP" if card_kind != "PERSONAL_CARD" else "PERSONAL_CARD"
        deduct = "N" if any(k in txt for k in ("항공", "택시")) else "Y"
    elif any(k in txt for k in ("골프", "주점", "룸", "와인", "한우", "선물", "백화점", "접대", "유흥")):
        acct = "접대비"
        cat = card_kind
        deduct = "N"
    elif any(k in txt for k in ("네이버", "구글", "메타", "광고", "홍보", "인쇄", "전시")):
        acct = "판촉비(광고선전비)"
        cat = card_kind
        deduct = "Y"
    elif any(k in txt for k in ("스타벅스", "커피", "이디야", "편의점", "gs25", "cu", "식당", "김밥", "도시락", "배달")):
        acct = "직원복지(복리후생비)"
        cat = card_kind
        deduct = "Y"
    elif any(k in txt for k in ("문구", "쿠팡", "다이소", "토너", "소모품", "부품", "공구", "전자", "디바이스마트")):
        acct = "소모품비"
        cat = card_kind
        deduct = "Y"
    else:
        acct = "관리비"
        cat = card_kind
        deduct = "Y"
    return {"accountCode": acct, "expenseCategory": cat, "deduct": deduct}


def _compute_dedup_key(card_last4: str, approval_no: str, tx_date: str, total_amt: int, vendor: str) -> str:
    raw = f"{card_last4.strip()}|{approval_no.strip()}|{tx_date.strip()}|{total_amt}|{vendor.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _serialize_card(c: ErpCorporateCard) -> dict[str, Any]:
    return {
        "id": c.id,
        "cardNoMasked": c.card_no_masked,
        "cardLast4": c.card_last4,
        "cardIssuer": c.card_issuer,
        "cardKind": c.card_kind,
        "ownerEmail": c.owner_email,
        "ownerEmpId": c.owner_emp_id,
        "ownerName": c.owner_name,
        "defaultDept": c.default_dept,
        "monthlyLimitKrw": int(c.monthly_limit_krw or 0),
        "isActive": bool(c.is_active),
    }


def _serialize_batch(b: ErpExpenseBatch) -> dict[str, Any]:
    return {
        "id": b.id,
        "batchNo": b.batch_no,
        "sourceKind": b.source_kind,
        "cardIssuer": b.card_issuer,
        "filename": b.filename,
        "ownerEmail": b.owner_email,
        "uploadedBy": b.uploaded_by,
        "totalRows": int(b.total_rows or 0),
        "parsedRows": int(b.parsed_rows or 0),
        "duplicateRows": int(b.duplicate_rows or 0),
        "items": list(b.items_json or []),
        "state": b.state,
        "createdAt": b.created_at.isoformat() if b.created_at else "",
    }


def list_expense_cards(db: Session, current_user: User, is_admin: bool = True) -> dict[str, Any]:
    q = db.query(ErpCorporateCard).filter(ErpCorporateCard.is_active.is_(True))
    if not is_admin:
        q = q.filter(ErpCorporateCard.owner_email == current_user.email)
    rows = q.order_by(ErpCorporateCard.created_at.desc()).all()
    return {"cards": [_serialize_card(c) for c in rows], "issuers": list(_CARD_ISSUERS)}


def upsert_expense_card(db: Session, payload: dict[str, Any], actor: User, is_admin: bool = True) -> dict[str, Any]:
    raw_no = str(payload.get("cardNoMasked") or payload.get("cardNo") or "").strip()
    digits = re.sub(r"\D", "", raw_no)
    last4 = str(payload.get("cardLast4") or (digits[-4:] if len(digits) >= 4 else raw_no[-4:])).strip()
    if len(last4) != 4 or not last4.isdigit():
        raise ValueError("카드 끝 4자리 숫자를 정확히 입력하세요. (예: 1234)")
    issuer = str(payload.get("cardIssuer") or "신한").strip() or "신한"
    card_kind = str(payload.get("cardKind") or "CORP_CARD").strip().upper()
    if card_kind not in {"CORP_CARD", "PERSONAL_CARD"}:
        card_kind = "CORP_CARD"
    masked = raw_no if "*" in raw_no else f"****-****-****-{last4}"
    owner_email = str(payload.get("ownerEmail") or actor.email).strip() if is_admin else actor.email
    owner_emp_id = str(payload.get("ownerEmpId") or "").strip().upper()
    emp = (
        db.query(MasterEmployee).filter(MasterEmployee.emp_id == owner_emp_id).first()
        if owner_emp_id
        else db.query(MasterEmployee).filter(MasterEmployee.email == owner_email).first()
    )
    row = ErpCorporateCard(
        id=str(uuid4()),
        card_no_masked=masked,
        card_last4=last4,
        card_issuer=issuer,
        card_kind=card_kind,
        owner_email=owner_email,
        owner_emp_id=emp.emp_id if emp else owner_emp_id,
        owner_name=str(payload.get("ownerName") or (emp.name if emp else actor.name)).strip(),
        default_dept=str(payload.get("defaultDept") or "전사공통").strip(),
        monthly_limit_krw=max(0, int(round(float(payload.get("monthlyLimitKrw") or 0)))),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"card": _serialize_card(row)}


def delete_expense_card(db: Session, card_id: str, actor: User, is_admin: bool = True) -> dict[str, Any]:
    row = db.query(ErpCorporateCard).filter(ErpCorporateCard.id == card_id).first()
    if not row:
        raise ValueError("카드를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 등록한 카드만 삭제할 수 있습니다.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": card_id}


def _find_col(headers: list[str], candidates: tuple[str, ...]) -> int:
    norm_h = [re.sub(r"[\s_\-()]+", "", h.lower()) for h in headers]
    for cand in candidates:
        c = re.sub(r"[\s_\-()]+", "", cand.lower())
        for idx, h in enumerate(norm_h):
            if c == h or c in h:
                return idx
    return -1


def import_card_statement_batch(
    db: Session,
    *,
    filename: str,
    file_bytes: bytes,
    actor: User,
    card_kind: str = "CORP_CARD",
    card_last4: str = "",
    emp_id: str = "",
    dept: str = "전사공통",
    project_code: str = "",
) -> dict[str, Any]:
    """Parse 9-issuer Korean card CSV/XLS/XLSX statement into an account-scoped editable batch."""
    rows = parse_tabular_file(file_bytes, filename or "card_statement.csv")
    if len(rows) < 2:
        raise ValueError("카드 이용내역 파일에 헤더와 거래 데이터가 1행 이상 있어야 합니다.")

    header_idx = 0
    for i, r in enumerate(rows[:10]):
        joined = " ".join(r)
        if any(k in joined for k in ("가맹점", "이용처", "거래처", "승인금액", "이용금액")):
            header_idx = i
            break

    headers = [str(c or "").strip() for c in rows[header_idx]]
    data_rows = rows[header_idx + 1 :]
    issuer = _detect_issuer(filename, " ".join(headers))

    idx_date = _find_col(headers, ("이용일자", "승인일자", "거래일자", "결제일", "이용일", "일자", "날짜", "date"))
    idx_vendor = _find_col(headers, ("가맹점명", "이용가맹점", "가맹점", "이용처", "거래처명", "거래처", "vendor"))
    idx_amt = _find_col(headers, ("이용금액", "승인금액", "결제금액", "합계금액", "합계", "청구금액", "금액", "amount"))
    idx_sup = _find_col(headers, ("공급가액", "공급가", "supply"))
    idx_vat = _find_col(headers, ("부가세", "세액", "vat"))
    idx_app = _find_col(headers, ("승인번호", "승인no", "approval"))
    idx_card = _find_col(headers, ("카드번호", "카드끝4자리", "카드"))
    idx_mcc = _find_col(headers, ("업종", "가맹점업종", "적요", "메모", "비고"))
    idx_stat = _find_col(headers, ("매입상태", "승인상태", "취소여부", "상태"))

    if idx_vendor < 0 and len(headers) >= 2:
        idx_vendor = 1
    if idx_date < 0:
        idx_date = 0
    if idx_amt < 0 and idx_sup < 0 and len(headers) >= 3:
        idx_amt = 2

    existing_dedups = {
        r[0]
        for r in db.query(ErpExpenseClaim.dedup_key)
        .filter(ErpExpenseClaim.owner_email == actor.email, ErpExpenseClaim.dedup_key != "")
        .all()
    }
    ledger_sigs = {
        (t.tx_date, (t.vendor or "").strip().lower(), int(t.supply_amt or 0) + int(t.vat_amt or 0))
        for t in db.query(TxLedger).all()
    }

    ck = card_kind.strip().upper()
    if ck not in {"CORP_CARD", "PERSONAL_CARD", "VEHICLE", "TRIP", "CASH_SIMPLE"}:
        ck = "CORP_CARD"

    parsed_items: list[dict[str, Any]] = []
    dup_count = 0
    for row_num, r in enumerate(data_rows, start=1):
        if not any(str(x or "").strip() for x in r):
            continue
        vendor = str(r[idx_vendor] if 0 <= idx_vendor < len(r) else "").strip()
        if not vendor or any(skip in vendor for skip in ("합계", "총계", "소계")):
            continue
        raw_date = r[idx_date] if 0 <= idx_date < len(r) else ""
        tx_date = _normalize_date(raw_date)
        total_amt = _clean_int(r[idx_amt]) if 0 <= idx_amt < len(r) else 0
        sup_amt = _clean_int(r[idx_sup]) if 0 <= idx_sup < len(r) else 0
        vat_amt = _clean_int(r[idx_vat]) if 0 <= idx_vat < len(r) else 0
        stat_txt = str(r[idx_stat] if 0 <= idx_stat < len(r) else "").strip()

        if "취소" in stat_txt or total_amt <= 0 and sup_amt <= 0:
            # Skip cancelled or zero-amount authorizations cleanly
            continue

        if total_amt > 0 and sup_amt <= 0:
            sup_amt = round(total_amt / 1.1)
            vat_amt = total_amt - sup_amt
        elif sup_amt > 0 and total_amt <= 0:
            total_amt = sup_amt + vat_amt

        app_no = str(r[idx_app] if 0 <= idx_app < len(r) else "").strip()[:48]
        raw_card = str(r[idx_card] if 0 <= idx_card < len(r) else card_last4).strip()
        digits = re.sub(r"\D", "", raw_card)
        last4 = digits[-4:] if len(digits) >= 4 else card_last4[-4:]
        mcc = str(r[idx_mcc] if 0 <= idx_mcc < len(r) else "").strip()

        cls_info = _classify_expense_row(vendor, mcc, ck)
        dkey = _compute_dedup_key(last4, app_no, tx_date, total_amt, vendor)
        is_dup = (dkey in existing_dedups) or ((tx_date, vendor.lower(), total_amt) in ledger_sigs)
        dup_reason = "이미 동일 승인·금액이 경비 또는 원장에 등록됨" if is_dup else ""
        if is_dup:
            dup_count += 1

        parsed_items.append(
            {
                "rowNo": row_num,
                "selected": not is_dup,
                "claimDate": tx_date,
                "vendor": vendor,
                "description": mcc or f"{issuer}카드 이용 ({vendor})",
                "supplyAmt": sup_amt,
                "vatAmt": vat_amt,
                "totalAmt": sup_amt + vat_amt,
                "accountCode": cls_info["accountCode"],
                "expenseCategory": cls_info["expenseCategory"],
                "deduct": cls_info["deduct"],
                "approvalNo": app_no,
                "cardLast4": last4,
                "projectCode": project_code.strip().upper(),
                "dedupKey": dkey,
                "isDuplicate": is_dup,
                "duplicateReason": dup_reason,
                "confidence": 0.96,
            }
        )

    if not parsed_items:
        raise ValueError("유효한 카드 승인 내역을 찾지 못했습니다. 날짜·가맹점·금액 열을 확인하세요.")

    batch_no = next_doc_no(db, ErpExpenseBatch, ErpExpenseBatch.batch_no, "EXB", width=4)
    batch = ErpExpenseBatch(
        id=str(uuid4()),
        batch_no=batch_no,
        source_kind="CSV_EXCEL",
        card_issuer=issuer,
        filename=(filename or "upload.csv")[:250],
        owner_email=actor.email,
        uploaded_by=actor.name or actor.email,
        total_rows=len(data_rows),
        parsed_rows=len(parsed_items),
        duplicate_rows=dup_count,
        items_json=parsed_items,
        state="DRAFT",
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    _ = (emp_id, dept)
    return {"batch": _serialize_batch(batch)}


def list_expense_batches(db: Session, actor: User, is_admin: bool = True) -> dict[str, Any]:
    q = db.query(ErpExpenseBatch)
    if not is_admin:
        q = q.filter(ErpExpenseBatch.owner_email == actor.email)
    rows = q.order_by(ErpExpenseBatch.created_at.desc()).limit(30).all()
    return {"batches": [_serialize_batch(b) for b in rows]}


def update_expense_batch(
    db: Session,
    batch_id: str,
    items: list[dict[str, Any]],
    actor: User,
    is_admin: bool = True,
) -> dict[str, Any]:
    row = db.query(ErpExpenseBatch).filter(ErpExpenseBatch.id == batch_id).first()
    if not row:
        raise ValueError("경비 배치를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 업로드한 경비 배치만 수정할 수 있습니다.")
    if row.state == "COMMITTED":
        raise ValueError("이미 지출결의로 확정된 배치입니다.")
    row.items_json = items
    row.parsed_rows = len(items)
    row.duplicate_rows = sum(1 for x in items if x.get("isDuplicate"))
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"batch": _serialize_batch(row)}


def commit_expense_batch(
    db: Session,
    batch_id: str,
    actor: User,
    *,
    is_admin: bool = True,
    selected_indices: list[int] | None = None,
    items_override: list[dict[str, Any]] | None = None,
    emp_id: str = "",
    dept: str = "전사공통",
    auto_approve: bool = False,
) -> dict[str, Any]:
    row = db.query(ErpExpenseBatch).filter(ErpExpenseBatch.id == batch_id).first()
    if not row:
        raise ValueError("경비 배치를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 업로드한 경비 배치만 상신할 수 있습니다.")
    if row.state == "COMMITTED":
        raise ValueError("이미 상신 완료된 배치입니다.")

    items = list(items_override if items_override is not None else (row.items_json or []))
    idx_set = set(selected_indices) if selected_indices is not None else None
    created_claims: list[dict[str, Any]] = []
    ledger_rows: list[dict[str, Any]] = []
    claimed_receipt_ids: set[str] = set()
    skipped_dups = 0

    for i, it in enumerate(items):
        if idx_set is not None and i not in idx_set:
            continue
        if it.get("isDuplicate") and idx_set is None:
            skipped_dups += 1
            continue
        if idx_set is None and not it.get("selected", True):
            continue
        sup = int(round(float(it.get("supplyAmt") or 0)))
        vendor_txt = str(it.get("vendor") or "").strip()
        if not vendor_txt or sup <= 0:
            raise ValueError("선택된 항목 중 가맹점 또는 공급가액이 누락된 행이 있습니다. 편집 후 다시 상신하세요.")

        claim_res = create_expense_claim(
            db,
            {
                "claimDate": str(it.get("claimDate") or date.today().isoformat())[:10],
                "empId": emp_id,
                "dept": dept,
                "projectCode": str(it.get("projectCode") or "").strip().upper(),
                "vendor": vendor_txt,
                "description": str(it.get("description") or "").strip(),
                "accountCode": str(it.get("accountCode") or "관리비").strip(),
                "supplyAmt": sup,
                "vatAmt": int(round(float(it.get("vatAmt") or 0))),
                "deduct": str(it.get("deduct") or "Y").upper(),
                "expenseCategory": str(it.get("expenseCategory") or "CORP_CARD").upper(),
                "approvalNo": str(it.get("approvalNo") or ""),
                "cardLast4": str(it.get("cardLast4") or ""),
                "dedupKey": str(it.get("dedupKey") or ""),
                "batchId": row.id,
                "ownerEmail": row.owner_email or actor.email,
            },
            actor,
        )
        clm = claim_res["claim"]

        existing_rec_id = str(it.get("receiptId") or "").strip()
        existing_rec = (
            db.query(ErpExpenseReceipt).filter(ErpExpenseReceipt.id == existing_rec_id).first()
            if existing_rec_id
            else None
        )
        if existing_rec and existing_rec.id not in claimed_receipt_ids and not existing_rec.claim_id:
            claimed_receipt_ids.add(existing_rec.id)
            existing_rec.claim_id = clm["id"]
            existing_rec.dedup_key = str(it.get("dedupKey") or existing_rec.dedup_key or "")
            existing_rec.extracted_json = it
            clm["receiptId"] = existing_rec.id
            clm["receiptPreviewUrl"] = f"/api/expenses/receipts/{existing_rec.id}/file"
            clm["receiptMimeType"] = existing_rec.mime_type or "image/jpeg"
        elif existing_rec:
            sib_id = str(uuid4())
            sibling = ErpExpenseReceipt(
                id=sib_id,
                batch_id=row.id,
                owner_email=row.owner_email or actor.email,
                dedup_key=str(it.get("dedupKey") or existing_rec.dedup_key or ""),
                file_path=existing_rec.file_path,
                mime_type=existing_rec.mime_type or "application/pdf",
                ocr_engine=existing_rec.ocr_engine or "PDF_STATEMENT",
                confidence=float(it.get("confidence") or existing_rec.confidence or 0.9),
                extracted_json=it,
                claim_id=clm["id"],
            )
            db.add(sibling)
            clm["receiptId"] = sib_id
            clm["receiptPreviewUrl"] = f"/api/expenses/receipts/{sib_id}/file"
            clm["receiptMimeType"] = sibling.mime_type
        else:
            rec = ErpExpenseReceipt(
                id=str(uuid4()),
                batch_id=row.id,
                owner_email=row.owner_email or actor.email,
                dedup_key=str(it.get("dedupKey") or ""),
                file_path=row.filename,
                mime_type="text/csv",
                ocr_engine="TABULAR_MAPPER",
                confidence=float(it.get("confidence") or 0.95),
                extracted_json=it,
                claim_id=clm["id"],
            )
            db.add(rec)

        if auto_approve and is_admin:
            dec = decide_expense_claim(db, clm["id"], "APPROVE", actor)
            clm = dec["claim"]
            if dec.get("ledgerRow"):
                ledger_rows.append(dec["ledgerRow"])

        created_claims.append(clm)

    row.items_json = items
    row.state = "COMMITTED"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {
        "ok": True,
        "batch": _serialize_batch(row),
        "createdCount": len(created_claims),
        "skippedDuplicates": skipped_dups,
        "claims": created_claims,
        "ledgerRows": ledger_rows,
    }


def mark_expense_reimbursed(db: Session, claim_id: str, actor: User) -> dict[str, Any]:
    """Mark an APPROVED personal-card claim as PAID (reimbursed to employee without double-counting cost)."""
    row = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id == claim_id).first()
    if not row:
        raise ValueError("경비 지출결의를 찾을 수 없습니다.")
    if not bool(getattr(row, "is_reimbursable", False)):
        raise ValueError("개인카드 환급 대상 지출결의가 아닙니다.")
    if row.state != "APPROVED":
        raise ValueError("먼저 경비 결재를 승인·원장 전기한 후 환급 완료 처리하세요.")
    if row.reimb_state == "PAID":
        raise ValueError("이미 임직원 환급 완료된 건입니다.")
    row.reimb_state = "PAID"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    _ = actor
    return {"ok": True, "claim": _serialize_expense_claim(row)}
