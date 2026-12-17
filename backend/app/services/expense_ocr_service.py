"""Sprint 6-2 Service: Hybrid Vision LLM / Local OCR Receipt Extraction, Storage & Re-parse."""

from __future__ import annotations

import os
import re
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpExpenseBatch,
    ErpExpenseClaim,
    ErpExpenseReceipt,
    TxLedger,
    User,
)
from app.services.erp_crud_service import next_doc_no
from app.services.expense_v6_service import (
    _classify_expense_row,
    _compute_dedup_key,
    _detect_issuer,
    _serialize_batch,
)
from app.services.ledger_service import _clean_int, _normalize_date
from app.services.llm_router import extract_receipt_with_vision_llm

_ALLOWED_IMAGE_MIMES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/heic": ".heic",
    "image/heif": ".heic",
}
_EXT_TO_MIME: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".heic": "image/heic",
    ".heif": "image/heic",
}
_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_BATCH_FILES = 20


def _get_receipt_storage_dir() -> Path:
    custom = (os.environ.get("JEOLSEMIEIN_RECEIPT_DIR") or "").strip()
    base = Path(custom) if custom else Path(__file__).resolve().parents[2] / "data" / "receipts"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _resolve_mime_and_ext(filename: str, content_type: str) -> tuple[str, str]:
    mime = (content_type or "").split(";")[0].strip().lower()
    if mime in _ALLOWED_IMAGE_MIMES:
        norm_mime = "image/jpeg" if mime == "image/jpg" else mime
        return norm_mime, _ALLOWED_IMAGE_MIMES[mime]
    ext = Path(filename or "").suffix.lower()
    if ext in _EXT_TO_MIME:
        m = _EXT_TO_MIME[ext]
        return m, _ALLOWED_IMAGE_MIMES[m]
    raise ValueError(f"지원하지 않는 영수증 이미지 형식입니다: {filename or content_type or 'unknown'}")


def _try_local_ocr_text(image_bytes: bytes) -> tuple[str, str]:
    """Best-effort optional local OCR (RapidOCR / Tesseract) when no external AI key is configured."""
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        engine = RapidOCR()
        result, _ = engine(image_bytes)
        lines = [str(row[1]).strip() for row in (result or []) if isinstance(row, (list, tuple)) and len(row) >= 2]
        txt = "\n".join(x for x in lines if x).strip()
        if txt:
            return txt, "LOCAL_RAPIDOCR"
    except Exception:
        pass

    try:
        from PIL import Image  # type: ignore
        import pytesseract  # type: ignore

        img = Image.open(BytesIO(image_bytes))
        txt = str(pytesseract.image_to_string(img, lang="kor+eng") or "").strip()
        if txt:
            return txt, "LOCAL_TESSERACT"
    except Exception:
        pass

    return "", ""


def parse_korean_receipt_text(raw_text: str, filename: str = "") -> dict[str, Any]:
    """Extract Korean receipt fields from OCR/hint text and filename fallback."""
    txt = str(raw_text or "").strip()
    fname_stem = Path(filename or "").stem

    biz_m = re.search(r"\b(\d{3}-\d{2}-\d{5})\b", txt)
    biz_no = biz_m.group(1) if biz_m else ""

    claim_date = ""
    dt_m = re.search(r"\b(20\d{2})[-./년\s]+(\d{1,2})[-./월\s]+(\d{1,2})", txt)
    if dt_m:
        y, m, d = int(dt_m.group(1)), int(dt_m.group(2)), int(dt_m.group(3))
        if 1 <= m <= 12 and 1 <= d <= 31:
            claim_date = f"{y:04d}-{m:02d}-{d:02d}"
    elif re.search(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})", fname_stem):
        fm = re.search(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})", fname_stem)
        if fm:
            y, m, d = int(fm.group(1)), int(fm.group(2)), int(fm.group(3))
            if 1 <= m <= 12 and 1 <= d <= 31:
                claim_date = f"{y:04d}-{m:02d}-{d:02d}"

    tm_m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", txt)
    claim_time = f"{int(tm_m.group(1)):02d}:{int(tm_m.group(2)):02d}" if tm_m else ""

    app_m = re.search(r"(?:승인번호|승인\s*No|Approval(?:\s*No)?)[:\s#-]*([0-9A-Za-z]{6,14})", txt, flags=re.IGNORECASE)
    approval_no = app_m.group(1).strip() if app_m else ""

    c4_m = re.search(r"(?:\*{2,4}[-\s]*|끝\s*4자리[:\s]*|카드번호[:\s]*[\d*-]+[-*\s])(\d{4})\b", txt)
    card_last4 = c4_m.group(1) if c4_m else ""

    card_issuer = _detect_issuer(filename, txt)

    amt_m = re.search(
        r"(?:합계금액|합\s*계|총\s*액|결제금액|승인금액|카드결제|청구금액|TOTAL)[:\s₩\\]*([0-9,]{3,12})",
        txt,
        flags=re.IGNORECASE,
    )
    total_amt = _clean_int(amt_m.group(1)) if amt_m else 0
    is_cam_prefix = bool(re.match(r"^(img|dsc|pxl|photo|scan|cam|kakao|screenshot|image)\b", fname_stem.replace("_", " ").replace("-", " "), flags=re.IGNORECASE))
    if total_amt <= 0 and not is_cam_prefix:
        fn_amt = re.search(r"_(\d{3,8})(?:원)?$", fname_stem)
        if fn_amt and _clean_int(fn_amt.group(1)) >= 100:
            total_amt = _clean_int(fn_amt.group(1))

    sup_m = re.search(r"(?:공급가액|공급가|과세물품가액|과세가액)[:\s₩\\]*([0-9,]{3,12})", txt, flags=re.IGNORECASE)
    vat_m = re.search(r"(?:부가세|부가가치세|세\s*액|VAT)[:\s₩\\]*([0-9,]{2,11})", txt, flags=re.IGNORECASE)
    supply_amt = _clean_int(sup_m.group(1)) if sup_m else 0
    vat_amt = _clean_int(vat_m.group(1)) if vat_m else 0

    if total_amt > 0 and supply_amt <= 0:
        if 0 < vat_amt < total_amt:
            supply_amt = total_amt - vat_amt
        else:
            supply_amt = round(total_amt / 1.1)
            vat_amt = total_amt - supply_amt
    elif supply_amt > 0 and total_amt <= 0:
        total_amt = supply_amt + vat_amt
    elif total_amt > 0 and supply_amt > 0 and vat_amt <= 0 and total_amt > supply_amt:
        vat_amt = total_amt - supply_amt

    vendor = ""
    v_m = re.search(r"(?:가맹점명|가맹점|상호명|상\s*호|매장명)[:\s]*([^\n\r|]{2,40})", txt)
    if v_m:
        vendor = v_m.group(1).strip()
    elif txt:
        for line in txt.splitlines():
            cand = line.strip()
            if not cand or len(cand) < 2:
                continue
            if re.match(r"^[0-9\s\-:./,=₩*]+$", cand):
                continue
            if any(skip in cand for skip in ("영수증", "매출전표", "신용카드", "고객용", "가맹점용")):
                continue
            vendor = cand[:40]
            break
    if not vendor and fname_stem:
        cleaned = re.sub(r"20\d{2}[-_]?\d{2}[-_]?\d{2}", " ", fname_stem)
        cleaned = re.sub(r"[_\-]+", " ", cleaned)
        cleaned = re.sub(r"\b(receipt|img|photo|scan|kakaotalk|kakao|camera|image|dsc|pxl|screenshot)\b", " ", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\b\d{1,8}\b", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned and len(cleaned) >= 2:
            vendor = cleaned[:40]

    conf = 0.86 if (vendor and supply_amt > 0 and (approval_no or biz_no or claim_date)) else (0.72 if vendor and supply_amt > 0 else 0.42)
    return {
        "vendor": vendor,
        "bizNo": biz_no,
        "claimDate": claim_date,
        "claimTime": claim_time,
        "totalAmt": max(0, total_amt),
        "supplyAmt": max(0, supply_amt),
        "vatAmt": max(0, vat_amt),
        "approvalNo": approval_no,
        "cardLast4": card_last4,
        "cardIssuer": card_issuer,
        "description": f"{vendor} 영수증 ({biz_no})".strip() if biz_no else (f"{vendor} 영수증" if vendor else "모바일 촬영 영수증"),
        "confidence": conf,
    }


def compute_receipt_missing_fields(item: dict[str, Any]) -> tuple[list[str], bool]:
    missing: list[str] = []
    if not str(item.get("vendor") or "").strip():
        missing.append("vendor")
    cd = str(item.get("claimDate") or "").strip()
    if not re.match(r"^20\d{2}-\d{2}-\d{2}$", cd):
        missing.append("claimDate")
    if int(round(float(item.get("supplyAmt") or 0))) <= 0:
        missing.append("supplyAmt")
    conf = float(item.get("confidence") or 0.0)
    needs_review = bool(missing) or conf < 0.75
    return missing, needs_review


def _build_receipt_item(
    *,
    rec_id: str,
    row_no: int,
    filename: str,
    raw_extracted: dict[str, Any],
    ocr_engine: str,
    card_kind: str,
    default_last4: str,
    project_code: str,
    existing_dedups: set[str],
    ledger_sigs: set[tuple[str, str, int]],
) -> dict[str, Any]:
    vendor = str(raw_extracted.get("vendor") or "").strip()[:80]
    biz_no = str(raw_extracted.get("bizNo") or "").strip()[:20]
    raw_date = str(raw_extracted.get("claimDate") or "").strip()
    has_parsed_date = bool(re.match(r"^20\d{2}[-./]\d{1,2}[-./]\d{1,2}$", raw_date))
    claim_date = _normalize_date(raw_date) if has_parsed_date else date.today().isoformat()
    claim_time = str(raw_extracted.get("claimTime") or "").strip()[:8]

    total_amt = max(0, int(round(float(raw_extracted.get("totalAmt") or 0))))
    sup_amt = max(0, int(round(float(raw_extracted.get("supplyAmt") or 0))))
    vat_amt = max(0, int(round(float(raw_extracted.get("vatAmt") or 0))))
    if total_amt > 0 and sup_amt <= 0:
        if 0 < vat_amt < total_amt:
            sup_amt = total_amt - vat_amt
        else:
            sup_amt = round(total_amt / 1.1)
            vat_amt = total_amt - sup_amt
    elif sup_amt > 0 and total_amt <= 0:
        total_amt = sup_amt + vat_amt
    elif total_amt > 0 and sup_amt > 0 and vat_amt == 0 and total_amt > sup_amt:
        vat_amt = total_amt - sup_amt

    app_no = str(raw_extracted.get("approvalNo") or "").strip()[:48]
    raw_c4 = re.sub(r"\D", "", str(raw_extracted.get("cardLast4") or default_last4 or ""))
    last4 = raw_c4[-4:] if len(raw_c4) >= 4 else ""
    desc = str(raw_extracted.get("description") or "").strip()[:160]
    if not desc:
        desc = f"{vendor} 영수증 ({filename})".strip() if vendor else f"모바일 촬영 영수증 ({filename})"

    ck = card_kind.strip().upper()
    if ck not in {"CORP_CARD", "PERSONAL_CARD", "VEHICLE", "TRIP", "CASH_SIMPLE"}:
        ck = "CORP_CARD"

    cls_info = _classify_expense_row(vendor, desc, ck)
    dkey = _compute_dedup_key(last4, app_no, claim_date, total_amt, vendor) if (vendor and total_amt > 0) else ""
    is_dup = bool(
        dkey and ((dkey in existing_dedups) or ((claim_date, vendor.lower(), sup_amt + vat_amt) in ledger_sigs))
    )
    dup_reason = "이미 동일 승인·금액이 경비 또는 원장에 등록됨" if is_dup else ""

    conf = float(raw_extracted.get("confidence") or 0.0)
    if conf <= 0:
        conf = 0.88 if (vendor and sup_amt > 0 and ocr_engine.startswith("VISION")) else 0.45

    item: dict[str, Any] = {
        "rowNo": row_no,
        "receiptId": rec_id,
        "previewUrl": f"/api/expenses/receipts/{rec_id}/file",
        "selected": not is_dup,
        "claimDate": claim_date,
        "claimTime": claim_time,
        "vendor": vendor,
        "bizNo": biz_no,
        "description": desc,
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
        "ocrEngine": ocr_engine,
        "confidence": round(min(max(conf, 0.0), 1.0), 2),
        "_rawHasDate": has_parsed_date,
    }
    missing, needs_review = compute_receipt_missing_fields(item)
    if not has_parsed_date and "claimDate" not in missing:
        missing.append("claimDate")
        needs_review = True
    item.pop("_rawHasDate", None)
    item["missingFields"] = missing
    item["needsReview"] = needs_review
    return item


async def _run_hybrid_ocr(
    raw_bytes: bytes,
    mime_type: str,
    filename: str,
    ocr_text_hint: str,
    runtime_ai: dict[str, Any] | None,
) -> tuple[dict[str, Any], str]:
    vision = await extract_receipt_with_vision_llm(
        raw_bytes,
        mime_type,
        runtime_ai=runtime_ai,
        hint_text=ocr_text_hint,
    )
    if vision and isinstance(vision.get("parsed"), dict):
        parsed = dict(vision["parsed"])
        # Enrich any missing bizNo/approvalNo from text hint if provided
        if ocr_text_hint.strip():
            hint_parsed = parse_korean_receipt_text(ocr_text_hint, filename=filename)
            for k in ("bizNo", "approvalNo", "cardLast4", "cardIssuer"):
                if not parsed.get(k) and hint_parsed.get(k):
                    parsed[k] = hint_parsed[k]
        return parsed, str(vision.get("engine") or "VISION_LLM")

    local_txt, local_engine = _try_local_ocr_text(raw_bytes)
    merged_text = "\n".join(x for x in (local_txt, ocr_text_hint.strip()) if x).strip()
    if merged_text:
        parsed = parse_korean_receipt_text(merged_text, filename=filename)
        engine = local_engine or "LOCAL_REGEX_HINT"
        return parsed, engine

    parsed = parse_korean_receipt_text("", filename=filename)
    parsed["confidence"] = 0.25
    return parsed, "MANUAL_IMAGE_FALLBACK"


def _load_dedup_context(db: Session) -> tuple[set[str], set[tuple[str, str, int]]]:
    existing_dedups = {
        str(x[0])
        for x in db.query(ErpExpenseClaim.dedup_key).filter(ErpExpenseClaim.dedup_key != "").all()
    }
    ledger_sigs = {
        (str(t.tx_date or "")[:10], str(t.vendor or "").strip().lower(), int(t.supply_amt or 0) + int(t.vat_amt or 0))
        for t in db.query(TxLedger).filter(TxLedger.tx_type != "매출").all()
    }
    return existing_dedups, ledger_sigs


async def scan_receipt_images_to_batch(
    db: Session,
    files_data: list[tuple[str, str, bytes]],
    actor: User,
    *,
    card_kind: str = "CORP_CARD",
    card_last4: str = "",
    emp_id: str = "",
    dept: str = "전사공통",
    project_code: str = "",
    ocr_text_hint: str = "",
    runtime_ai: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not files_data:
        raise ValueError("업로드할 영수증 이미지가 없습니다.")
    if len(files_data) > _MAX_BATCH_FILES:
        raise ValueError(f"한 번에 최대 {_MAX_BATCH_FILES}장까지 업로드할 수 있습니다.")

    existing_dedups, ledger_sigs = _load_dedup_context(db)

    storage_dir = _get_receipt_storage_dir()
    batch_id = str(uuid4())
    batch_no = next_doc_no(db, ErpExpenseBatch, ErpExpenseBatch.batch_no, "EXB", width=4)

    items: list[dict[str, Any]] = []
    receipts_out: list[dict[str, Any]] = []
    dup_count = 0
    detected_issuer = "기타"

    for row_num, (fname, ctype, raw_bytes) in enumerate(files_data, start=1):
        if not raw_bytes:
            raise ValueError(f"빈 이미지 파일입니다: {fname}")
        if len(raw_bytes) > _MAX_IMAGE_BYTES:
            raise ValueError(f"영수증 이미지는 10MB 이하만 지원합니다: {fname}")
        norm_mime, ext = _resolve_mime_and_ext(fname, ctype)

        rec_id = str(uuid4())
        save_path = (storage_dir / f"{rec_id}{ext}").resolve()
        save_path.write_bytes(raw_bytes)

        parsed, engine = await _run_hybrid_ocr(
            raw_bytes,
            norm_mime,
            fname,
            ocr_text_hint,
            runtime_ai,
        )
        if detected_issuer == "기타" and parsed.get("cardIssuer") and parsed.get("cardIssuer") != "기타":
            detected_issuer = str(parsed["cardIssuer"])

        item = _build_receipt_item(
            rec_id=rec_id,
            row_no=row_num,
            filename=fname,
            raw_extracted=parsed,
            ocr_engine=engine,
            card_kind=card_kind,
            default_last4=card_last4,
            project_code=project_code,
            existing_dedups=existing_dedups,
            ledger_sigs=ledger_sigs,
        )
        if item["isDuplicate"]:
            dup_count += 1

        rec = ErpExpenseReceipt(
            id=rec_id,
            batch_id=batch_id,
            owner_email=actor.email,
            dedup_key=str(item.get("dedupKey") or ""),
            file_path=str(save_path),
            mime_type=norm_mime,
            ocr_engine=engine,
            confidence=float(item.get("confidence") or 0.0),
            extracted_json=item,
            claim_id="",
        )
        db.add(rec)
        items.append(item)
        receipts_out.append(
            {
                "id": rec_id,
                "filename": fname,
                "ocrEngine": engine,
                "confidence": item["confidence"],
                "missingFields": item["missingFields"],
                "needsReview": item["needsReview"],
                "previewUrl": item["previewUrl"],
            }
        )

    batch = ErpExpenseBatch(
        id=batch_id,
        batch_no=batch_no,
        source_kind="CAMERA_OCR",
        card_issuer=detected_issuer if detected_issuer != "기타" else "영수증OCR",
        filename=", ".join((f[0] or "receipt.jpg") for f in files_data)[:250],
        owner_email=actor.email,
        uploaded_by=actor.name or actor.email,
        total_rows=len(files_data),
        parsed_rows=len(items),
        duplicate_rows=dup_count,
        items_json=items,
        state="DRAFT",
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    _ = (emp_id, dept)
    return {"batch": _serialize_batch(batch), "receipts": receipts_out}


def get_receipt_file_for_user(
    db: Session,
    receipt_id: str,
    actor: User,
    is_admin: bool = False,
) -> tuple[Path, str, str]:
    row = db.query(ErpExpenseReceipt).filter(ErpExpenseReceipt.id == receipt_id).first()
    if not row:
        raise ValueError("영수증 기록을 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 등록한 영수증만 열람할 수 있습니다.")
    storage_dir = _get_receipt_storage_dir().resolve()
    target = Path(row.file_path).resolve()
    if storage_dir not in target.parents and target != storage_dir:
        raise ValueError("유효하지 않은 영수증 파일 경로입니다.")
    if not target.is_file():
        raise FileNotFoundError("저장된 영수증 이미지 파일을 찾을 수 없습니다.")
    return target, (row.mime_type or "image/jpeg"), target.name


async def reparse_receipt_item(
    db: Session,
    receipt_id: str,
    actor: User,
    *,
    is_admin: bool = False,
    ocr_text_hint: str = "",
    runtime_ai: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row = db.query(ErpExpenseReceipt).filter(ErpExpenseReceipt.id == receipt_id).first()
    if not row:
        raise ValueError("영수증 기록을 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 등록한 영수증만 재분석할 수 있습니다.")
    target, norm_mime, fname = get_receipt_file_for_user(db, receipt_id, actor, is_admin=True)
    raw_bytes = target.read_bytes()

    parsed, engine = await _run_hybrid_ocr(raw_bytes, norm_mime, fname, ocr_text_hint, runtime_ai)
    prev = dict(row.extracted_json or {})
    existing_dedups, ledger_sigs = _load_dedup_context(db)
    item = _build_receipt_item(
        rec_id=row.id,
        row_no=int(prev.get("rowNo") or 1),
        filename=fname,
        raw_extracted=parsed,
        ocr_engine=engine,
        card_kind=str(prev.get("expenseCategory") or "CORP_CARD"),
        default_last4=str(prev.get("cardLast4") or ""),
        project_code=str(prev.get("projectCode") or ""),
        existing_dedups=existing_dedups,
        ledger_sigs=ledger_sigs,
    )
    row.ocr_engine = engine
    row.confidence = float(item.get("confidence") or 0.0)
    row.dedup_key = str(item.get("dedupKey") or "")
    row.extracted_json = item

    batch = db.query(ErpExpenseBatch).filter(ErpExpenseBatch.id == row.batch_id).first() if row.batch_id else None
    if batch and batch.state == "DRAFT":
        updated_items = []
        replaced = False
        for it in (batch.items_json or []):
            if str(it.get("receiptId") or "") == row.id:
                updated_items.append(item)
                replaced = True
            else:
                updated_items.append(it)
        if replaced:
            batch.items_json = updated_items
            batch.duplicate_rows = sum(1 for x in updated_items if x.get("isDuplicate"))
            batch.updated_at = datetime.now(timezone.utc)

    db.commit()
    if batch:
        db.refresh(batch)
    return {
        "ok": True,
        "item": item,
        "batch": _serialize_batch(batch) if batch else None,
    }
