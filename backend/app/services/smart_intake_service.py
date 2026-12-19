"""Sprint 5-2 Service: Zero-Friction Input Engine (Templates, Excel Ctrl+V Paste, Bulk Actions, Confirmation-First AI Intake)."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpDocTemplate,
    ErpItem,
    ErpPartner,
    TxLedger,
    User,
)
from app.services.enterprise_ops_v5_service import check_budget_status
from app.services.inventory_service import assert_period_unlocked
from app.services.ledger_service import (
    _decode_bytes,
    _normalize_date,
    add_ledger_entry,
    classify_pending_transactions,
    parse_tabular_file,
    serialize_ledger_row,
)
from app.services.purchasing_service import create_purchase_order
from app.services.sales_service import create_sales_order


def _serialize_template(row: ErpDocTemplate) -> dict[str, Any]:
    return {
        "id": row.id,
        "templateKind": row.template_kind,
        "name": row.name,
        "description": row.description,
        "payload": dict(row.payload_json or {}),
        "useCount": int(row.use_count or 0),
        "createdBy": row.created_by,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else "",
    }


def list_doc_templates(db: Session, kind: str = "") -> dict[str, Any]:
    q = db.query(ErpDocTemplate)
    k = str(kind or "").strip().upper()
    if k:
        q = q.filter(ErpDocTemplate.template_kind == k)
    rows = q.order_by(ErpDocTemplate.use_count.desc(), ErpDocTemplate.updated_at.desc()).all()
    return {"templates": [_serialize_template(r) for r in rows]}


def create_doc_template(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    k = str(payload.get("templateKind") or "LEDGER").strip().upper()
    if k not in {"LEDGER", "SALES_ORDER", "PURCHASE_ORDER"}:
        raise ValueError("템플릿 유형은 LEDGER, SALES_ORDER, PURCHASE_ORDER 중 하나여야 합니다.")
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("템플릿 이름을 입력하세요.")
    tpl_payload = dict(payload.get("payload") or {})
    row = ErpDocTemplate(
        id=str(uuid4()),
        template_kind=k,
        name=name[:160],
        description=str(payload.get("description") or "").strip()[:255],
        payload_json=tpl_payload,
        use_count=0,
        created_by=actor.email,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"template": _serialize_template(row)}


def delete_doc_template(db: Session, template_id: str) -> dict[str, Any]:
    row = db.query(ErpDocTemplate).filter(ErpDocTemplate.id == template_id).first()
    if not row:
        raise ValueError("삭제할 템플릿을 찾을 수 없습니다.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": template_id}


def apply_doc_template(db: Session, template_id: str, actor: User, target_date: str = "") -> dict[str, Any]:
    tpl = db.query(ErpDocTemplate).filter(ErpDocTemplate.id == template_id).first()
    if not tpl:
        raise ValueError("즐겨찾기 템플릿을 찾을 수 없습니다.")
    eff_date = _normalize_date(target_date or date.today().isoformat())
    p = dict(tpl.payload_json or {})

    created_doc: dict[str, Any]
    doc_no = ""
    if tpl.template_kind == "LEDGER":
        assert_period_unlocked(db, eff_date)
        p["date"] = eff_date
        created_doc = add_ledger_entry(db, p)
        doc_no = str(created_doc.get("id") or "")
    elif tpl.template_kind == "SALES_ORDER":
        p.setdefault("orderDate", eff_date)
        if not p.get("dueDate"):
            try:
                p["dueDate"] = (date.fromisoformat(eff_date) + timedelta(days=14)).isoformat()
            except ValueError:
                p["dueDate"] = eff_date
        res = create_sales_order(db, p, actor)
        created_doc = res["so"]
        doc_no = str(created_doc.get("soNo") or "")
    else:
        p.setdefault("orderDate", eff_date)
        if not p.get("expectedDate"):
            try:
                p["expectedDate"] = (date.fromisoformat(eff_date) + timedelta(days=10)).isoformat()
            except ValueError:
                p["expectedDate"] = eff_date
        res = create_purchase_order(db, p, actor)
        created_doc = res["po"]
        doc_no = str(created_doc.get("poNo") or "")

    tpl.use_count = int(tpl.use_count or 0) + 1
    tpl.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tpl)
    return {
        "templateKind": tpl.template_kind,
        "docNo": doc_no,
        "created": created_doc,
        "template": _serialize_template(tpl),
    }


def _resolve_partner(db: Session, token: str, preferred_type: str = "") -> ErpPartner | None:
    s = str(token or "").strip()
    if not s:
        return None
    su = s.upper()
    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all()
    for p in partners:
        if p.partner_code.upper() == su:
            return p
    for p in partners:
        if p.name.strip().lower() == s.lower():
            return p
    sl = re.sub(r"\s+|\(주\)|㈜", "", s.lower())
    if not sl:
        return None
    for p in partners:
        if preferred_type and p.partner_type not in {preferred_type, "BOTH"}:
            continue
        pn = re.sub(r"\s+|\(주\)|㈜", "", p.name.lower())
        if sl in pn or pn in sl:
            return p
    return None


def _resolve_item(db: Session, token: str) -> ErpItem | None:
    s = str(token or "").strip()
    if not s:
        return None
    su = s.upper()
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all()
    for it in items:
        if it.item_code.upper() == su:
            return it
    for it in items:
        if it.name.strip().lower() == s.lower():
            return it
    sl = s.lower()
    for it in items:
        if sl in it.name.lower() or sl in it.item_code.lower():
            return it
    return None


def bulk_paste_ledger(db: Session, rows: list[dict[str, Any]], actor: User) -> dict[str, Any]:
    if not rows:
        raise ValueError("붙여넣을 전표 행이 없습니다.")

    # Pre-validate period locks before inserting any rows
    parsed_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    budget_warnings: list[dict[str, Any]] = []
    for idx, r in enumerate(rows, start=1):
        vendor = str(r.get("vendor") or r.get("partner") or "").strip()
        if not vendor:
            errors.append(f"{idx}행: 거래처명이 비어 있습니다.")
            continue
        tx_date = _normalize_date(r.get("date"))
        assert_period_unlocked(db, tx_date)
        supply = int(round(float(r.get("supply") or 0)))
        vat_raw = r.get("vat")
        evidence = str(r.get("evidence") or "법인카드").strip() or "법인카드"
        raw_type = str(r.get("type") or "비용").strip() or "비용"
        if vat_raw is None or str(vat_raw).strip() == "":
            vat = 0 if evidence == "간이영수증·현금" else round(supply * 0.1)
        else:
            vat = int(round(float(vat_raw)))
        acct = str(r.get("acct") or "").strip() or "미분류"
        deduct = str(r.get("deduct") or ("N" if evidence == "간이영수증·현금" else "Y")).strip().upper()
        if raw_type not in {"매출", "매출취소"} and supply > 0 and tx_date[:4].isdigit():
            b_chk = check_budget_status(db, int(tx_date[:4]), acct, add_amt_krw=supply)
            if b_chk and b_chk.get("blockOverBudget") and b_chk.get("isOver"):
                errors.append(f"{idx}행: [{acct}] 연간 예산 한도를 초과하여 차단되었습니다 ({b_chk.get('utilizationPct')}%).")
                continue
            if b_chk and (b_chk.get("isOver") or b_chk.get("isWarn")):
                budget_warnings.append({"row": idx, **b_chk})
        parsed_rows.append(
            {
                "date": tx_date,
                "type": raw_type,
                "evidence": evidence,
                "vendor": vendor,
                "desc": str(r.get("desc") or vendor).strip(),
                "supply": supply,
                "vat": vat,
                "acct": acct,
                "deduct": deduct if deduct in {"Y", "N"} else "Y",
                "confirmed": str(r.get("confirmed") or "N").strip().upper() or "N",
                "projectCode": str(r.get("projectCode") or "").strip().upper(),
                "conf": 0.92 if acct != "미분류" else 0.72,
            }
        )

    created: list[dict[str, Any]] = []
    for item in parsed_rows:
        created.append(add_ledger_entry(db, item))

    if any(r.get("acct") == "미분류" for r in created):
        classify_pending_transactions(db)
        refreshed = [
            serialize_ledger_row(x)
            for x in db.query(TxLedger).filter(TxLedger.tx_id.in_([c["id"] for c in created])).all()
        ]
        if refreshed:
            created = refreshed

    return {
        "createdCount": len(created),
        "rows": created,
        "errors": errors,
        "budgetWarnings": budget_warnings,
        "actor": actor.email,
    }


def bulk_action_ledger(db: Session, tx_ids: list[str], action: str, actor: User) -> dict[str, Any]:
    clean_ids = [str(x).strip() for x in (tx_ids or []) if str(x).strip()]
    if not clean_ids:
        raise ValueError("선택된 전표가 없습니다.")
    act = str(action or "").strip().upper()
    if act not in {"CONFIRM", "UNCONFIRM", "DEDUCT_Y", "DEDUCT_N", "DELETE"}:
        raise ValueError("지원하지 않는 일괄 작업 유형입니다.")

    targets = db.query(TxLedger).filter(TxLedger.tx_id.in_(clean_ids)).all()
    if not targets:
        raise ValueError("대상 전표를 찾을 수 없습니다.")

    for row in targets:
        assert_period_unlocked(db, row.tx_date)

    if act == "DELETE":
        # 수주·발주·세금계산서·지출결의·반품 등 원천 문서가 연결된 전표를 지우면 문서는 '전기 완료'로 남고 원장에서만 사라진다.
        # 급여 결산(PAY/INS)·감가상각·외화 환산 전표까지 전표 편집 창과 같은 잠금 규칙을 쓴다
        from app.services.ledger_service import ledger_lock_reason

        protected = [r.tx_id for r in targets if ledger_lock_reason(r)]
        if protected:
            raise ValueError(
                f"원천 문서와 연결된 전표 {len(protected)}건({', '.join(protected[:3])}{' 외' if len(protected) > 3 else ''})은 "
                "여기서 삭제할 수 없습니다. 해당 문서 화면에서 취소·반품으로 처리하세요."
            )

    if act in {"UNCONFIRM", "DEDUCT_Y", "DEDUCT_N"}:
        from app.services.ledger_service import ledger_lock_reason

        locked = [r.tx_id for r in targets if ledger_lock_reason(r)]
        if locked:
            raise ValueError(
                f"원천 문서·급여 결산과 연결된 전표 {len(locked)}건({', '.join(locked[:3])}{' 외' if len(locked) > 3 else ''})은 "
                "확정 해제나 공제 변경을 할 수 없습니다. 해당 문서 화면에서 처리하세요."
            )

    updated_rows: list[dict[str, Any]] = []
    deleted_ids: list[str] = []
    for row in targets:
        if act == "CONFIRM":
            row.confirmed = "Y"
        elif act == "UNCONFIRM":
            row.confirmed = "N"
        elif act == "DEDUCT_Y":
            row.vat_deductible = "Y"
        elif act == "DEDUCT_N":
            row.vat_deductible = "N"
        elif act == "DELETE":
            deleted_ids.append(row.tx_id)
            db.delete(row)

    db.commit()
    if act != "DELETE":
        refreshed = db.query(TxLedger).filter(TxLedger.tx_id.in_(clean_ids)).all()
        updated_rows = [serialize_ledger_row(r) for r in refreshed]

    return {
        "action": act,
        "affectedCount": len(deleted_ids) if act == "DELETE" else len(updated_rows),
        "deletedIds": deleted_ids,
        "rows": updated_rows,
        "actor": actor.email,
    }


def bulk_paste_orders(db: Session, kind: str, rows: list[dict[str, Any]], actor: User) -> dict[str, Any]:
    k = str(kind or "SO").strip().upper()
    if k not in {"SO", "PO"}:
        raise ValueError("일괄 붙여넣기 주문 유형은 SO 또는 PO 여야 합니다.")
    if not rows:
        raise ValueError("붙여넣을 행이 없습니다.")

    created_orders: list[dict[str, Any]] = []
    errors: list[str] = []
    pref_partner = "CUSTOMER" if k == "SO" else "SUPPLIER"

    for idx, r in enumerate(rows, start=1):
        ptn_tok = str(r.get("partnerCode") or r.get("partner") or "").strip()
        itm_tok = str(r.get("itemCode") or r.get("item") or "").strip()
        qty = float(r.get("qty") or r.get("qtyOrdered") or 0)
        if not ptn_tok or not itm_tok or qty <= 0:
            errors.append(f"{idx}행: 거래처, 품목, 수량(>0)은 필수입니다.")
            continue
        ptn = _resolve_partner(db, ptn_tok, preferred_type=pref_partner)
        if not ptn:
            errors.append(f"{idx}행: 거래처 '{ptn_tok}' 를 기준정보에서 찾을 수 없습니다.")
            continue
        itm = _resolve_item(db, itm_tok)
        if not itm:
            errors.append(f"{idx}행: 품목 '{itm_tok}' 를 기준정보에서 찾을 수 없습니다.")
            continue
        unit_price = r.get("unitPrice")
        price_val = float(unit_price) if unit_price is not None and str(unit_price).strip() != "" else float(itm.standard_cost or 0)
        due = _normalize_date(r.get("dueDate") or r.get("expectedDate") or (date.today() + timedelta(days=14)).isoformat())
        currency = str(r.get("currency") or ptn.currency or "KRW").strip().upper()
        try:
            if k == "SO":
                res = create_sales_order(
                    db,
                    {
                        "partnerCode": ptn.partner_code,
                        "currency": currency,
                        "dueDate": due,
                        "note": str(r.get("note") or "엑셀 붙여넣기 일괄 수주").strip(),
                        "lines": [{"itemCode": itm.item_code, "qtyOrdered": qty, "unitPrice": price_val}],
                    },
                    actor,
                )
                created_orders.append(res["so"])
            else:
                res = create_purchase_order(
                    db,
                    {
                        "partnerCode": ptn.partner_code,
                        "currency": currency,
                        "expectedDate": due,
                        "note": str(r.get("note") or "엑셀 붙여넣기 일괄 발주").strip(),
                        "lines": [{"itemCode": itm.item_code, "qtyOrdered": qty, "unitPrice": price_val}],
                    },
                    actor,
                )
                created_orders.append(res["po"])
        except Exception as exc:
            errors.append(f"{idx}행 오류: {exc}")

    return {"kind": k, "createdCount": len(created_orders), "orders": created_orders, "errors": errors}


# ==================== Confirmation-First AI Smart Intake ====================


def _extract_korean_amount(text: str) -> int | None:
    s = str(text or "")
    m_eok = re.search(r"(\d+(?:\.\d+)?)\s*억(?:\s*원)?", s)
    if m_eok:
        return round(float(m_eok.group(1)) * 100_000_000)
    m_man = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*만(?:\s*원)?", s)
    if m_man:
        return round(float(m_man.group(1).replace(",", "")) * 10_000)
    m_won = re.search(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*원", s)
    if m_won:
        return int(round(float(m_won.group(1).replace(",", ""))))
    return None


def _extract_qty(text: str) -> float | None:
    m = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:대|개|ea|EA|pcs|PCS|세트|건)\b", str(text or ""))
    if m:
        return float(m.group(1).replace(",", ""))
    return None


def _extract_date_token(text: str, *, default_days: int = 0) -> str:
    s = str(text or "")
    today = date.today()
    if "내일" in s:
        return (today + timedelta(days=1)).isoformat()
    if "모레" in s:
        return (today + timedelta(days=2)).isoformat()
    if "어제" in s:
        return (today - timedelta(days=1)).isoformat()
    if "오늘" in s:
        return today.isoformat()
    m_iso = re.search(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", s)
    if m_iso:
        return f"{int(m_iso.group(1)):04d}-{int(m_iso.group(2)):02d}-{int(m_iso.group(3)):02d}"
    m_md = re.search(r"(?<!\d)(\d{1,2})\s*월\s*(\d{1,2})\s*일", s)
    if m_md:
        return f"{today.year:04d}-{int(m_md.group(1)):02d}-{int(m_md.group(2)):02d}"
    return (today + timedelta(days=default_days)).isoformat()


def parse_smart_intake(
    db: Session,
    text: str,
    *,
    filename: str = "",
    file_bytes: bytes | None = None,
) -> dict[str, Any]:
    combined_text = str(text or "").strip()
    extracted_from_file = ""
    tabular_rows: list[list[str]] = []
    if file_bytes:
        try:
            tabular_rows = parse_tabular_file(file_bytes, filename or "attachment.csv")
        except Exception:
            tabular_rows = []
        if tabular_rows:
            extracted_from_file = "\n".join(" ".join(str(c) for c in r) for r in tabular_rows[:12])
        else:
            extracted_from_file = _decode_bytes(file_bytes)[:1500]
        combined_text = f"{combined_text}\n{extracted_from_file}".strip()

    low = combined_text.lower()
    if any(k in low for k in ("수주", "고객사", "납품", "sales order", "so-")):
        kind = "SALES_ORDER"
    elif any(k in low for k in ("발주", "구매", "공급사", "purchase order", "po-")):
        kind = "PURCHASE_ORDER"
    else:
        kind = "LEDGER"

    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all()
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all()

    matched_partner: ErpPartner | None = None
    for p in partners:
        short_name = re.sub(r"\(주\)|㈜|\s+", "", p.name)
        if p.partner_code.lower() in low or p.name.lower() in low or (short_name and short_name.lower() in low.replace(" ", "")):
            matched_partner = p
            break

    matched_item: ErpItem | None = None
    for it in items:
        if it.item_code.lower() in low or it.name.lower() in low:
            matched_item = it
            break
    if not matched_item:
        # Partial keyword match on multi-word item name tokens (len >= 2)
        for it in items:
            tokens = [tok for tok in re.split(r"\s+", it.name) if len(tok) >= 2]
            if any(tok.lower() in low for tok in tokens):
                matched_item = it
                break

    amount = _extract_korean_amount(combined_text)
    qty = _extract_qty(combined_text) or 1.0
    warnings: list[str] = []
    missing: list[str] = []

    if kind in {"SALES_ORDER", "PURCHASE_ORDER"}:
        due_date = _extract_date_token(combined_text, default_days=14)
        unit_price = amount if amount is not None else (int(matched_item.standard_cost) if matched_item else 0)
        if matched_item and kind == "SALES_ORDER" and amount is None:
            # Suggest markup if item standard cost is known
            unit_price = round(float(matched_item.standard_cost or 0) * 1.4)
        if not matched_partner:
            missing.append("partnerCode")
            warnings.append("거래처(고객사/공급사)가 자동 매칭되지 않았습니다. 아래에서 선택해 주세요.")
        if not matched_item:
            missing.append("itemCode")
            warnings.append("품목이 자동 매칭되지 않았습니다. 품목코드를 확인해 주세요.")
        if unit_price <= 0:
            missing.append("unitPrice")
            warnings.append("단가(원)를 입력하세요.")

        fields = {
            "partnerCode": matched_partner.partner_code if matched_partner else "",
            "partnerName": matched_partner.name if matched_partner else "",
            "itemCode": matched_item.item_code if matched_item else "",
            "itemName": matched_item.name if matched_item else "",
            "qty": qty,
            "unitPrice": unit_price,
            "currency": (matched_partner.currency if matched_partner else "KRW") or "KRW",
            "dueDate": due_date,
            "note": combined_text[:120],
        }
        kind_label = "영업 수주서 (SO)" if kind == "SALES_ORDER" else "구매 발주서 (PO)"
        summary = f"{kind_label}: {fields['partnerName'] or '거래처 미지정'} / {fields['itemName'] or fields['itemCode'] or '품목 미지정'} {qty:g}개 · 단가 {unit_price:,}원"
    else:
        tx_date = _extract_date_token(combined_text, default_days=0)
        tx_type = "매출" if any(k in low for k in ("매출", "판매대금", "수입")) else ("매입" if any(k in low for k in ("원재료", "상품매입", "외주", "매입")) else "비용")
        evidence = "전자세금계산서" if "세금계산서" in low else ("현금영수증" if "현금영수증" in low else ("계좌이체·은행" if "이체" in low or "송금" in low else ("간이영수증·현금" if "현금" in low else "법인카드")))
        supply = amount or 0
        vat = 0 if evidence == "간이영수증·현금" else round(supply * 0.1)
        acct = "미분류"
        if tx_type == "매출":
            acct = "용역·상품매출"
        elif "임차" in low or "월세" in low:
            acct = "임차료(사무실·매장)"
        elif "접대" in low or "회식" in low:
            acct = "접대비"
        elif "출장" in low or "ktx" in low or "택시" in low:
            acct = "출장비(여비교통비)"
        elif "식대" in low or "간식" in low or "카페" in low:
            acct = "직원복지(복리후생비)"
        elif "광고" in low or "홍보" in low:
            acct = "판촉비(광고선전비)"
        elif "수수료" in low or "클라우드" in low:
            acct = "지급수수료"
        else:
            acct = "관리비"
        deduct = "N" if (evidence == "간이영수증·현금" or acct == "접대비") else "Y"
        vendor = matched_partner.name if matched_partner else ""
        if not vendor:
            # Extract candidate vendor word before 공백/을/를/에/서
            m_v = re.search(r"([가-힣A-Za-z0-9()㈜]{2,20})(?:에|에서|한테|로부터)", str(text or ""))
            if m_v:
                vendor = m_v.group(1)
        if not vendor:
            missing.append("vendor")
            warnings.append("거래처(가맹점)명을 입력해 주세요.")
        if supply <= 0:
            missing.append("supply")
            warnings.append("공급가액(원)을 입력해 주세요.")

        fields = {
            "date": tx_date,
            "type": tx_type,
            "evidence": evidence,
            "vendor": vendor,
            "desc": str(text or filename or "AI 스마트 입력")[:120],
            "supply": supply,
            "vat": vat,
            "acct": acct,
            "deduct": deduct,
        }
        summary = f"회계 원장 전표 ({tx_type}): {vendor or '거래처 미지정'} · 공급가액 {supply:,}원 (부가세 {vat:,}원) · {acct}"

    conf = max(0.35, round(0.95 - len(missing) * 0.2, 2))
    return {
        "kind": kind,
        "summary": summary,
        "confidence": conf,
        "fields": fields,
        "missingFields": missing,
        "warnings": warnings,
        "sourceFilename": filename,
    }


def commit_smart_intake(db: Session, draft: dict[str, Any], actor: User) -> dict[str, Any]:
    kind = str(draft.get("kind") or "LEDGER").strip().upper()
    fields = dict(draft.get("fields") or {})

    if kind == "LEDGER":
        vendor = str(fields.get("vendor") or "").strip()
        if not vendor:
            raise ValueError("거래처명을 입력한 뒤 등록하세요.")
        tx_date = _normalize_date(fields.get("date"))
        assert_period_unlocked(db, tx_date)
        supply = int(round(float(fields.get("supply") or 0)))
        if supply <= 0:
            raise ValueError("공급가액은 0보다 커야 합니다.")
        vat = int(round(float(fields.get("vat") if fields.get("vat") is not None else round(supply * 0.1))))
        created = add_ledger_entry(
            db,
            {
                "date": tx_date,
                "type": str(fields.get("type") or "비용"),
                "evidence": str(fields.get("evidence") or "법인카드"),
                "vendor": vendor,
                "desc": str(fields.get("desc") or vendor),
                "supply": supply,
                "vat": vat,
                "acct": str(fields.get("acct") or "관리비"),
                "deduct": str(fields.get("deduct") or "Y"),
                "confirmed": "Y",
            },
        )
        return {
            "kind": "LEDGER",
            "docNo": created["id"],
            "tab": "ledger",
            "created": created,
            "message": f"전표 {created['id']} ({vendor} · {supply:,}원) 가 회계 원장에 등록되었습니다.",
        }

    if kind in {"SALES_ORDER", "PURCHASE_ORDER"}:
        ptn_tok = str(fields.get("partnerCode") or fields.get("partnerName") or "").strip()
        itm_tok = str(fields.get("itemCode") or fields.get("itemName") or "").strip()
        qty = float(fields.get("qty") or 0)
        unit_price = float(fields.get("unitPrice") or 0)
        ptn = _resolve_partner(db, ptn_tok, preferred_type="CUSTOMER" if kind == "SALES_ORDER" else "SUPPLIER")
        if not ptn:
            raise ValueError(f"거래처 '{ptn_tok}' 를 기준정보에서 찾을 수 없습니다.")
        itm = _resolve_item(db, itm_tok)
        if not itm:
            raise ValueError(f"품목 '{itm_tok}' 를 기준정보에서 찾을 수 없습니다.")
        if qty <= 0 or unit_price < 0:
            raise ValueError("수량은 0보다 커야 하고 단가는 0 이상이어야 합니다.")
        due = _normalize_date(fields.get("dueDate") or (date.today() + timedelta(days=14)).isoformat())
        currency = str(fields.get("currency") or ptn.currency or "KRW").strip().upper()
        if kind == "SALES_ORDER":
            res = create_sales_order(
                db,
                {
                    "partnerCode": ptn.partner_code,
                    "currency": currency,
                    "dueDate": due,
                    "note": str(fields.get("note") or "절세AI 원샷 수주 등록"),
                    "lines": [{"itemCode": itm.item_code, "qtyOrdered": qty, "unitPrice": unit_price}],
                },
                actor,
            )
            so = res["so"]
            return {
                "kind": "SALES_ORDER",
                "docNo": so["soNo"],
                "tab": "sales",
                "created": so,
                "message": f"수주서 {so['soNo']} ({ptn.name} · {itm.item_code} {qty:g}개) 가 등록되었습니다.",
            }
        res = create_purchase_order(
            db,
            {
                "partnerCode": ptn.partner_code,
                "currency": currency,
                "expectedDate": due,
                "note": str(fields.get("note") or "절세AI 원샷 발주 등록"),
                "lines": [{"itemCode": itm.item_code, "qtyOrdered": qty, "unitPrice": unit_price}],
            },
            actor,
        )
        po = res["po"]
        return {
            "kind": "PURCHASE_ORDER",
            "docNo": po["poNo"],
            "tab": "purchasing",
            "created": po,
            "message": f"발주서 {po['poNo']} ({ptn.name} · {itm.item_code} {qty:g}개) 가 등록되었습니다.",
        }

    raise ValueError(f"지원하지 않는 문서 유형입니다: {kind}")
