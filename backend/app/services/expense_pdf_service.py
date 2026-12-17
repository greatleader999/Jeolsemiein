"""Sprint 6-3 Service: 2-Track Digital & Scanned PDF Statement Analysis, Cross-Dedup & Row Splitting."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpExpenseBatch,
    ErpExpenseReceipt,
    User,
)
from app.services.erp_crud_service import next_doc_no
from app.services.expense_ocr_service import (
    _build_receipt_item,
    _get_receipt_storage_dir,
    _load_dedup_context,
    _try_local_ocr_text,
    compute_receipt_missing_fields,
    parse_korean_receipt_text,
)
from app.services.expense_v6_service import _detect_issuer, _serialize_batch
from app.services.ledger_service import _clean_int
from app.services.llm_router import extract_pdf_expenses_with_vision_llm

_MAX_PDF_BYTES = 20 * 1024 * 1024
_MAX_PDF_PAGES = 40
_IMAGE_MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _extract_pdf_pages_and_images(pdf_bytes: bytes) -> tuple[list[tuple[int, str]], list[tuple[int, str, bytes]]]:
    """Extract per-page text and embedded images using pure-Python pypdf."""
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(pdf_bytes))
    page_texts: list[tuple[int, str]] = []
    page_images: list[tuple[int, str, bytes]] = []

    for pno, page in enumerate(reader.pages[:_MAX_PDF_PAGES], start=1):
        txt = ""
        try:
            txt = str(page.extract_text() or "").strip()
        except Exception:
            txt = ""
        page_texts.append((pno, txt))

        if len(page_images) < 10:
            try:
                for img_file in getattr(page, "images", []) or []:
                    if len(page_images) >= 10:
                        break
                    ext = Path(getattr(img_file, "name", "page.jpg")).suffix.lower()
                    mime = _IMAGE_MIME_BY_EXT.get(ext, "image/jpeg")
                    data = bytes(getattr(img_file, "data", b"") or b"")
                    if data:
                        page_images.append((pno, mime, data))
            except Exception:
                pass

    return page_texts, page_images


def _normalize_row_date(raw: str) -> str:
    m4 = re.search(r"(20\d{2})[-./년\s]+(\d{1,2})[-./월\s]+(\d{1,2})", raw)
    if m4:
        return f"{int(m4.group(1)):04d}-{int(m4.group(2)):02d}-{int(m4.group(3)):02d}"
    m2 = re.search(r"\b(\d{2})[-./](\d{2})[-./](\d{2})\b", raw)
    if m2:
        return f"20{int(m2.group(1)):02d}-{int(m2.group(2)):02d}-{int(m2.group(3)):02d}"
    return ""


def parse_pdf_statement_lines(page_no: int, text: str, filename: str = "") -> list[dict[str, Any]]:
    """Parse multi-row credit card statement lines on a PDF page; falls back to single-receipt parse."""
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    if not lines:
        return []

    issuer = _detect_issuer(filename, text)
    parsed_rows: list[dict[str, Any]] = []

    for ln in lines:
        if any(skip in ln for skip in ("합계", "총계", "소계", "청구금액합계", "청구합계", "이용일자", "승인일자", "거래일자", "이월")):
            continue
        if "취소" in ln and "취소불가" not in ln:
            continue

        claim_date = _normalize_row_date(ln)
        if not claim_date:
            continue

        # Remove date, card number mask, and bizNo before inspecting numbers
        work = re.sub(r"20\d{2}[-./년\s]+\d{1,2}[-./월\s]+\d{1,2}일?", " ", ln)
        work = re.sub(r"\b\d{2}[-./]\d{2}[-./]\d{2}\b", " ", work)
        work = re.sub(r"\b([01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?\b", " ", work)

        c4_m = re.search(r"(?:\*{2,4}[-\s]*|카드번호[:\s]*[\d*-]+[-*\s])(\d{4})\b", work)
        card_last4 = c4_m.group(1) if c4_m else ""
        work = re.sub(r"(?:\b\d{4}[-\s]*)?\*{2,4}[-\s*\d]*\d{4}\b", " ", work)

        biz_m = re.search(r"\b(\d{3}-\d{2}-\d{5})\b", work)
        biz_no = biz_m.group(1) if biz_m else ""
        work = re.sub(r"\b\d{3}-\d{2}-\d{5}\b", " ", work)

        # Extract labeled approval number or standalone alphanumeric approval code (e.g. APP001 / 77665544)
        approval_no = ""
        lbl_app = re.search(r"(?:승인번호|승인No)[:\s#-]*([0-9A-Za-z]{5,14})", work, flags=re.IGNORECASE)
        if lbl_app:
            approval_no = lbl_app.group(1).strip()
            work = work.replace(lbl_app.group(0), " ")
        else:
            alpha_app = re.search(r"\b([A-Za-z]{2,5}\d{3,10})\b", work)
            if alpha_app:
                approval_no = alpha_app.group(1)
                work = work.replace(alpha_app.group(0), " ")

        # Comma-formatted amounts or explicit '원' amounts take top priority
        amt_matches: list[tuple[str, int]] = []
        for m in re.finditer(r"([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,9}(?=\s*원))", work):
            val = _clean_int(m.group(1))
            if 100 <= val <= 500_000_000:
                amt_matches.append((m.group(0), val))

        if not amt_matches:
            # Fallback for plain space-separated tabular integers (exclude 8-digit approval codes when larger comma/plain nums exist)
            plain_cands = []
            for m in re.finditer(r"(?<![A-Za-z0-9,])(\d{4,9})(?![A-Za-z0-9,])", work):
                tok = m.group(1)
                val = _clean_int(tok)
                if len(tok) in (7, 8) and not approval_no and not amt_matches:
                    plain_cands.append((tok, val))
                elif 100 <= val <= 50_000_000:
                    plain_cands.append((tok, val))
            if len(plain_cands) >= 2:
                # One token is likely 8-digit approval number and the other is amount
                for tok, val in plain_cands:
                    if len(tok) >= 7 and not approval_no and val > 10_000_000:
                        approval_no = tok
                    elif len(tok) == 8 and tok.startswith(("7", "8", "9", "5", "6")) and not approval_no and any(
                        x[1] != val and x[1] <= 5_000_000 for x in plain_cands
                    ):
                        approval_no = tok
                    else:
                        amt_matches.append((tok, val))
            elif len(plain_cands) == 1:
                amt_matches.append(plain_cands[0])

        total_amt = max((v for _, v in amt_matches), default=0)
        if total_amt <= 0:
            continue

        # Clean remaining tokens for vendor
        v_work = work
        for raw_tok, _ in amt_matches:
            v_work = v_work.replace(raw_tok, " ")
        # Check remaining trailing 6-8 digit approval numbers left in v_work
        if not approval_no:
            rem_app = re.search(r"\b(\d{6,10})\b", v_work)
            if rem_app:
                approval_no = rem_app.group(1)
                v_work = v_work.replace(rem_app.group(0), " ")
        v_work = re.sub(r"\b(원|정상|일시불|할부|국내|KRW)\b", " ", v_work)
        v_work = re.sub(r"\d+\s*개월", " ", v_work)
        v_work = re.sub(r"\s+", " ", v_work).strip(" |-/")

        if not v_work or len(v_work) < 2:
            continue

        sup_amt = round(total_amt / 1.1)
        vat_amt = total_amt - sup_amt
        parsed_rows.append(
            {
                "pageNo": page_no,
                "claimDate": claim_date,
                "vendor": v_work[:80],
                "bizNo": biz_no,
                "totalAmt": total_amt,
                "supplyAmt": sup_amt,
                "vatAmt": vat_amt,
                "approvalNo": approval_no,
                "cardLast4": card_last4,
                "cardIssuer": issuer,
                "description": f"{issuer}카드 PDF 명세 p.{page_no} ({v_work[:40]})",
                "confidence": 0.91,
            }
        )

    if not parsed_rows and len(text.strip()) >= 20:
        single = parse_korean_receipt_text(text, filename=filename)
        if single.get("vendor") and int(single.get("supplyAmt") or 0) > 0:
            single["pageNo"] = page_no
            parsed_rows.append(single)

    return parsed_rows


async def scan_pdf_statement_to_batch(
    db: Session,
    *,
    filename: str,
    pdf_bytes: bytes,
    actor: User,
    card_kind: str = "CORP_CARD",
    card_last4: str = "",
    emp_id: str = "",
    dept: str = "전사공통",
    project_code: str = "",
    pdf_text_hint: str = "",
    runtime_ai: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not pdf_bytes:
        raise ValueError("빈 PDF 파일입니다.")
    if len(pdf_bytes) > _MAX_PDF_BYTES:
        raise ValueError("PDF 파일 크기는 20MB 이하만 지원합니다.")
    if not (filename.lower().endswith(".pdf") or pdf_bytes[:5] == b"%PDF-"):
        raise ValueError("유효한 PDF 파일(.pdf)을 업로드하세요.")
    if pdf_bytes[:5] != b"%PDF-":
        raise ValueError("올바른 PDF 헤더(%PDF-)가 아닌 손상된 파일입니다.")

    try:
        page_texts, page_images = _extract_pdf_pages_and_images(pdf_bytes)
    except Exception as exc:
        raise ValueError(f"PDF 파일을 읽을 수 없습니다: {exc}") from exc

    page_count = max(1, len(page_texts))
    rec_id = str(uuid4())
    storage_dir = _get_receipt_storage_dir()
    save_path = (storage_dir / f"{rec_id}.pdf").resolve()
    save_path.write_bytes(pdf_bytes)

    raw_rows: list[dict[str, Any]] = []
    track_used = "TRACK_A_PDF_TEXT"
    ocr_engine = "PDF_TEXT_PYPDF"
    detected_issuer = _detect_issuer(filename, "\n".join(t for _, t in page_texts[:3]))

    # Track A: Extract digital text statements directly from PDF pages
    for pno, txt in page_texts:
        if txt:
            raw_rows.extend(parse_pdf_statement_lines(pno, txt, filename=filename))

    # Track B: Scanned PDF pipeline (Vision LLM -> Optional Local OCR + Text Hint -> Per-page manual fallback)
    if not raw_rows:
        track_used = "TRACK_B_PDF_SCAN"
        vis = await extract_pdf_expenses_with_vision_llm(
            pdf_bytes,
            page_images,
            runtime_ai=runtime_ai,
            hint_text=pdf_text_hint,
        )
        if vis and isinstance(vis.get("rows"), list) and vis["rows"]:
            raw_rows = list(vis["rows"])
            ocr_engine = str(vis.get("engine") or "PDF_VISION")
            if vis.get("cardIssuer") and str(vis["cardIssuer"]) != "기타":
                detected_issuer = str(vis["cardIssuer"])
        else:
            local_chunks: list[tuple[int, str]] = []
            for pno, _pmime, pbytes in page_images:
                ltxt, leng = _try_local_ocr_text(pbytes)
                if ltxt:
                    local_chunks.append((pno, ltxt))
                    ocr_engine = f"PDF_{leng}"
            if pdf_text_hint.strip():
                local_chunks.append((1, pdf_text_hint.strip()))
                if ocr_engine == "PDF_TEXT_PYPDF":
                    ocr_engine = "PDF_SCAN_HINT"

            for pno, chunk in local_chunks:
                raw_rows.extend(parse_pdf_statement_lines(pno, chunk, filename=filename))

            if not raw_rows:
                ocr_engine = "PDF_SCAN_MANUAL_FALLBACK"
                for pno in range(1, min(page_count, 10) + 1):
                    raw_rows.append(
                        {
                            "pageNo": pno,
                            "claimDate": "",
                            "vendor": "",
                            "bizNo": "",
                            "totalAmt": 0,
                            "supplyAmt": 0,
                            "vatAmt": 0,
                            "approvalNo": "",
                            "cardLast4": card_last4,
                            "cardIssuer": detected_issuer,
                            "description": f"스캔 PDF p.{pno} 수기 보완 필요 ({Path(filename).name})",
                            "confidence": 0.25,
                        }
                    )

    existing_dedups, ledger_sigs = _load_dedup_context(db)
    items: list[dict[str, Any]] = []
    dup_count = 0
    for idx, r in enumerate(raw_rows, start=1):
        item = _build_receipt_item(
            rec_id=rec_id,
            row_no=idx,
            filename=filename,
            raw_extracted=r,
            ocr_engine=ocr_engine,
            card_kind=card_kind,
            default_last4=card_last4,
            project_code=project_code,
            existing_dedups=existing_dedups,
            ledger_sigs=ledger_sigs,
        )
        item["pageNo"] = int(r.get("pageNo") or 1)
        item["previewMime"] = "application/pdf"
        if item["isDuplicate"]:
            dup_count += 1
        items.append(item)

    batch_id = str(uuid4())
    batch_no = next_doc_no(db, ErpExpenseBatch, ErpExpenseBatch.batch_no, "EXB", width=4)
    rec = ErpExpenseReceipt(
        id=rec_id,
        batch_id=batch_id,
        owner_email=actor.email,
        dedup_key=str(items[0].get("dedupKey") or "") if items else "",
        file_path=str(save_path),
        mime_type="application/pdf",
        ocr_engine=ocr_engine,
        confidence=round(sum(float(x.get("confidence") or 0) for x in items) / max(1, len(items)), 2),
        extracted_json={"pageCount": page_count, "track": track_used, "rows": items[:50]},
        claim_id="",
    )
    db.add(rec)

    batch = ErpExpenseBatch(
        id=batch_id,
        batch_no=batch_no,
        source_kind="SCAN_PDF",
        card_issuer=detected_issuer if detected_issuer != "기타" else "PDF명세서",
        filename=(filename or "statement.pdf")[:250],
        owner_email=actor.email,
        uploaded_by=actor.name or actor.email,
        total_rows=len(items),
        parsed_rows=len(items),
        duplicate_rows=dup_count,
        items_json=items,
        state="DRAFT",
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    _ = (emp_id, dept)
    return {
        "batch": _serialize_batch(batch),
        "pageCount": page_count,
        "track": track_used,
        "receiptId": rec_id,
        "previewUrl": f"/api/expenses/receipts/{rec_id}/file",
    }


def split_expense_batch_row(
    db: Session,
    batch_id: str,
    row_index: int,
    split_total_krw: int,
    actor: User,
    *,
    is_admin: bool = False,
    split_label: str = "사적사용·분리",
    exclude_split_row: bool = True,
    split_project_code: str = "",
) -> dict[str, Any]:
    """Split an expense batch item into two rows (e.g. company vs personal/non-business) preserving exact total."""
    row = db.query(ErpExpenseBatch).filter(ErpExpenseBatch.id == batch_id).first()
    if not row:
        raise ValueError("경비 배치를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 업로드한 경비 배치만 행 분할할 수 있습니다.")
    if row.state == "COMMITTED":
        raise ValueError("이미 지출결의로 확정된 배치는 분할할 수 없습니다.")

    items = list(row.items_json or [])
    if row_index < 0 or row_index >= len(items):
        raise ValueError("유효하지 않은 행 번호입니다.")

    orig = dict(items[row_index])
    orig_sup = max(0, int(round(float(orig.get("supplyAmt") or 0))))
    orig_vat = max(0, int(round(float(orig.get("vatAmt") or 0))))
    orig_total = orig_sup + orig_vat
    if orig_total <= 1:
        raise ValueError("분할 가능한 금액(2원 이상)이 아닙니다.")
    if split_total_krw <= 0 or split_total_krw >= orig_total:
        raise ValueError(f"분리 금액은 1원 ~ {orig_total - 1:,}원 사이여야 합니다.")

    keep_total = orig_total - split_total_krw
    keep_supply = max(1, min(orig_sup, round(orig_sup * (keep_total / orig_total))))
    keep_vat = keep_total - keep_supply
    if keep_vat > orig_vat:
        diff = keep_vat - orig_vat
        keep_vat = orig_vat
        keep_supply = min(orig_sup, keep_supply + diff)
    elif keep_vat < 0:
        keep_supply = keep_total
        keep_vat = 0

    part_supply = orig_sup - keep_supply
    part_vat = orig_vat - keep_vat
    if part_supply < 0 or part_vat < 0:
        part_supply = max(1, round(split_total_krw / 1.1))
        part_vat = split_total_krw - part_supply
        keep_supply = max(1, keep_total - orig_vat + part_vat)
        keep_vat = keep_total - keep_supply

    orig_desc = str(orig.get("description") or orig.get("vendor") or "").strip()
    label = split_label.strip() or "사적사용·분리"

    updated_main = dict(orig)
    updated_main["supplyAmt"] = keep_supply
    updated_main["vatAmt"] = keep_vat
    updated_main["totalAmt"] = keep_supply + keep_vat
    missing_m, review_m = compute_receipt_missing_fields(updated_main)
    updated_main["missingFields"] = missing_m
    updated_main["needsReview"] = review_m

    child = dict(orig)
    child["supplyAmt"] = part_supply
    child["vatAmt"] = part_vat
    child["totalAmt"] = part_supply + part_vat
    child["selected"] = not bool(exclude_split_row)
    child["description"] = f"{orig_desc} [{label}]"[:160]
    child["isSplitChild"] = True
    if split_project_code.strip():
        child["projectCode"] = split_project_code.strip().upper()
    if exclude_split_row:
        child["deduct"] = "N"
    if child.get("dedupKey"):
        child["dedupKey"] = f"{child['dedupKey']}_s{row_index}"
    missing_c, review_c = compute_receipt_missing_fields(child)
    child["missingFields"] = missing_c
    child["needsReview"] = review_c

    new_items = items[:row_index] + [updated_main, child] + items[row_index + 1 :]
    for idx, it in enumerate(new_items, start=1):
        it["rowNo"] = idx

    row.items_json = new_items
    row.parsed_rows = len(new_items)
    row.duplicate_rows = sum(1 for x in new_items if x.get("isDuplicate"))
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"ok": True, "batch": _serialize_batch(row)}
