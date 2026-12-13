"""Ledger CRUD, CSV import, and rule-based AI auto-classification service."""

from __future__ import annotations

import csv
import io
import secrets
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.models import TxLedger


def serialize_ledger_row(r: TxLedger) -> dict[str, Any]:
    return {
        "id": r.tx_id,
        "date": r.tx_date,
        "evidence": r.evidence_type,
        "type": r.tx_type,
        "vendor": r.vendor,
        "desc": r.description,
        "supply": int(r.supply_amt),
        "vat": int(r.vat_amt),
        "acct": r.account_code,
        "deduct": r.vat_deductible,
        "conf": float(r.ai_confidence),
        "confirmed": r.confirmed,
    }


def _next_unique_tx_id(db: Session, prefix: str, seq: int) -> str:
    candidate = f"{prefix}-{seq:03d}-{secrets.token_hex(2).upper()}"
    while db.query(TxLedger).filter(TxLedger.tx_id == candidate).first():
        candidate = f"{prefix}-{seq:03d}-{secrets.token_hex(3).upper()}"
    return candidate


def add_ledger_entry(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    tx_date = str(data.get("date") or date.today().isoformat())[:10]
    count = db.query(TxLedger).count()
    explicit_id = str(data.get("id") or "").strip()
    tx_id = explicit_id or _next_unique_tx_id(db, f"TX{tx_date.replace('-', '')[2:8]}", count + 101)
    row = TxLedger(
        tx_id=tx_id,
        tx_date=tx_date,
        evidence_type=str(data.get("evidence") or "법인카드"),
        tx_type=str(data.get("type") or "비용"),
        vendor=str(data.get("vendor") or ""),
        description=str(data.get("desc") or ""),
        supply_amt=int(data.get("supply") or 0),
        vat_amt=int(data.get("vat") or 0),
        account_code=str(data.get("acct") or "관리비"),
        vat_deductible=str(data.get("deduct") or "Y").upper()[:1],
        ai_confidence=float(data.get("conf") if data.get("conf") is not None else 1.0),
        confirmed=str(data.get("confirmed") or "Y").upper()[:1],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_ledger_row(row)


def update_ledger_entry(db: Session, tx_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    row = db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first()
    if not row:
        return None
    if "acct" in patch and patch["acct"] is not None:
        row.account_code = str(patch["acct"])
    if "deduct" in patch and patch["deduct"] is not None:
        row.vat_deductible = str(patch["deduct"]).upper()[:1]
    if "confirmed" in patch and patch["confirmed"] is not None:
        row.confirmed = str(patch["confirmed"]).upper()[:1]
    if "conf" in patch and patch["conf"] is not None:
        row.ai_confidence = float(patch["conf"])
    db.commit()
    db.refresh(row)
    return serialize_ledger_row(row)


def _clean_int(raw: Any) -> int:
    s = "".join(ch for ch in str(raw or "0") if ch.isdigit() or ch == "-")
    try:
        return int(s) if s and s != "-" else 0
    except ValueError:
        return 0


def import_csv_transactions(db: Session, csv_text: str, source_type: str = "HOMETAX") -> list[dict[str, Any]]:
    text = (csv_text or "").strip()
    if not text:
        return []
    reader = csv.DictReader(io.StringIO(text))
    ev_default = {
        "HOMETAX": "전자세금계산서",
        "CARD": "법인카드",
        "BANK": "계약서·기타",
        "CASH": "간이영수증·현금",
    }.get(source_type.upper(), "전자세금계산서")

    base_count = db.query(TxLedger).count() + 1
    created: list[TxLedger] = []
    for idx, raw_row in enumerate(reader):
        lower_map = {str(k or "").strip().lower(): str(v or "").strip() for k, v in raw_row.items()}
        tx_date = (lower_map.get("date") or lower_map.get("tx_date") or lower_map.get("일자") or date.today().isoformat())[:10]
        supply = _clean_int(lower_map.get("supply") or lower_map.get("supply_amt") or lower_map.get("공급가액") or lower_map.get("금액"))
        vat = _clean_int(lower_map.get("vat") or lower_map.get("vat_amt") or lower_map.get("부가세"))
        row = TxLedger(
            tx_id=_next_unique_tx_id(db, f"TX{tx_date.replace('-', '')[2:8]}-IMP", base_count + idx),
            tx_date=tx_date,
            evidence_type=lower_map.get("evidence") or lower_map.get("증빙") or ev_default,
            tx_type=lower_map.get("type") or lower_map.get("구분") or "비용",
            vendor=lower_map.get("vendor") or lower_map.get("거래처") or lower_map.get("가맹점") or "미확인 거래처",
            description=lower_map.get("desc") or lower_map.get("description") or lower_map.get("적요") or "",
            supply_amt=supply,
            vat_amt=vat,
            account_code=lower_map.get("acct") or lower_map.get("계정과목") or "미분류",
            vat_deductible=("Y" if vat > 0 and ev_default != "간이영수증·현금" else "N"),
            ai_confidence=0.0,
            confirmed="N",
        )
        db.add(row)
        created.append(row)

    db.commit()
    for row in created:
        db.refresh(row)
    return [serialize_ledger_row(r) for r in created]


def classify_pending_transactions(db: Session) -> list[dict[str, Any]]:
    pending = db.query(TxLedger).filter(TxLedger.account_code == "미분류").all()
    for r in pending:
        text = f"{r.vendor} {r.description}"
        if "코레일" in text or "출장" in text or "항공" in text or "KTX" in text:
            r.account_code = "출장비(여비교통비)"
            r.vat_deductible = "N"
            r.ai_confidence = 0.93
        elif "장비" in text or "GPU" in text or "서버" in text or "복합기" in text:
            r.account_code = "장비 렌트(리스·임차료)"
            r.vat_deductible = "Y"
            r.ai_confidence = 0.95
        elif "렌트" in text or "주유" in text or "주차" in text:
            r.account_code = "차량 렌트(임차료)" if "렌트" in text else "차량유지비"
            r.vat_deductible = "N"
            r.ai_confidence = 0.91
        elif "접대" in text or "한우" in text or "골프" in text:
            r.account_code = "접대비"
            r.vat_deductible = "N"
            r.ai_confidence = 0.92
        elif "광고" in text or "판촉" in text or "메타" in text or "네이버" in text:
            r.account_code = "판촉비(광고선전비)"
            r.vat_deductible = "Y"
            r.ai_confidence = 0.94
        elif "교보" in text or "도서" in text:
            r.account_code = "도서인쇄비"
            r.vat_deductible = "N"
            r.ai_confidence = 0.95
        elif "식대" in text or "석식" in text or "간식" in text or "스타벅스" in text:
            r.account_code = "직원복지(복리후생비)"
            r.vat_deductible = "Y"
            r.ai_confidence = 0.90
        else:
            r.account_code = "관리비"
            r.vat_deductible = "N" if r.evidence_type == "간이영수증·현금" else "Y"
            r.ai_confidence = 0.89
    db.commit()
    return [serialize_ledger_row(r) for r in pending]
