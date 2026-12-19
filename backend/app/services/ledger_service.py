"""Ledger CRUD, CSV/XLS/XLSX import (Banks, Corporate Cards, Hometax), and auto-classification."""

from __future__ import annotations

import csv
import io
import re
import secrets
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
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
        "entityCode": getattr(r, "entity_code", "HQ") or "HQ",
        "counterpartyEntityCode": getattr(r, "counterparty_entity_code", "") or "",
        "isIntercompany": bool(getattr(r, "is_intercompany", False)),
        "projectCode": getattr(r, "project_code", "") or "",
        "vehicleNo": getattr(r, "vehicle_no", "") or "",
        "sourceDocType": getattr(r, "source_doc_type", "") or "",
        "lockReason": ledger_lock_reason(r),
    }


# 다른 화면의 문서나 결산 반영에서 만들어진 전표는 금액·거래처를 원장에서 바꾸면 원천 문서와 어긋난다
LINKED_SOURCE_LABELS = {
    "SO": "영업 수주",
    "PO": "구매 발주",
    "ETAX": "전자세금계산서",
    "ETAX_CANCEL": "수정세금계산서",
    "EXPENSE_CLAIM": "경비 지출결의",
    "RETURN": "반품",
    "AS_RMA": "AS 유상수리",
    "FX_REVAL": "외화 환산",
    "SUBCONTRACT": "외주임가공",
    "DEPRECIATION": "감가상각",
    "SEVERANCE_ACCRUAL": "퇴직급여충당금 설정",
}


def tx_ids_unavailable_for_dedupe(db: Session) -> set[str]:
    """매출확정·유상청구·3-Way 매칭이 '이미 있는 전표'로 붙으면 안 되는 전표.

    다른 수주·AS 티켓·발주에 이미 연결된 전표, 그리고 취소된 세금계산서의 원 전표(역전표 -CXL 이 있는 전표)다.
    """
    from app.models import ErpAsTicket, ErpEtaxInvoice, ErpPurchaseOrder, ErpSalesOrder

    taken: set[str] = set()
    for model in (ErpSalesOrder, ErpAsTicket, ErpPurchaseOrder):
        taken |= {x for (x,) in db.query(model.linked_tx_id).filter(model.linked_tx_id != "").all()}
    taken |= {x for (x,) in db.query(ErpEtaxInvoice.linked_tx_id).filter(ErpEtaxInvoice.state == "CANCELLED", ErpEtaxInvoice.linked_tx_id != "").all()}
    taken |= {str(x)[:-4] for (x,) in db.query(TxLedger.tx_id).filter(TxLedger.tx_id.like("%-CXL")).all()}
    return taken


def ledger_lock_reason(r: Any) -> str:
    src = str(getattr(r, "source_doc_type", "") or "").strip().upper()
    # 카드·은행 연동으로 들어온 전표는 검토해서 고치는 대상이므로 잠그지 않는다
    if src in LINKED_SOURCE_LABELS:
        return f"{LINKED_SOURCE_LABELS[src]} 화면에서 만든 전표라 그 화면에서 고쳐야 합니다."
    tid = str(getattr(r, "tx_id", "") or "")
    if re.match(r"^(PAY|INS)-\d{4}-\d{2}$", tid):
        return "급여 원장 반영으로 만든 전표라 급여 화면에서 다시 결산 반영해야 합니다."
    return ""


def _next_unique_tx_id(db: Session, prefix: str, seq: int) -> str:
    candidate = f"{prefix}-{seq:03d}-{secrets.token_hex(2).upper()}"
    while db.query(TxLedger).filter(TxLedger.tx_id == candidate).first():
        candidate = f"{prefix}-{seq:03d}-{secrets.token_hex(3).upper()}"
    return candidate


def _normalize_date(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return date.today().isoformat()
    m = re.search(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m8 = re.match(r"^(\d{4})(\d{2})(\d{2})\b", s)
    if m8:
        return f"{m8.group(1)}-{m8.group(2)}-{m8.group(3)}"
    return date.today().isoformat()


def _clean_int(raw: Any) -> int:
    s = str(raw or "0").replace(",", "").strip()
    if not s:
        return 0
    neg = False
    if (s.startswith("(") and s.endswith(")")) or "△" in s or "▲" in s or re.match(r"^-\s*\d", s):
        neg = True
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return 0
    try:
        val = int(round(float(m.group(0))))
        return -val if neg else val
    except ValueError:
        return 0


def _valid_entity_code(db: Session, raw: Any) -> str:
    """법인 코드는 법인 마스터에 있는 활성 법인만 받는다. 오타 코드는 연결 재무제표에서 빠지기 때문이다."""
    code = str(raw or "HQ").strip().upper() or "HQ"
    if code == "HQ":
        return code
    from app.models import ErpLegalEntity

    ent = db.query(ErpLegalEntity).filter(ErpLegalEntity.entity_code == code).first()
    if ent is None or not ent.is_active:
        raise ValueError(f"법인 코드 '{code}'는 법인 마스터에 없거나 비활성 상태입니다.")
    return code


def add_ledger_entry(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    tx_date = _normalize_date(data.get("date"))
    raw_type = str(data.get("type") or "비용").strip()
    evidence = str(data.get("evidence") or "법인카드").strip()
    acct = str(data.get("acct") or "관리비").strip()
    supply = int(data.get("supply") or 0)
    vat = int(data.get("vat") or 0)

    if raw_type == "경비":
        raw_type = "비용"
    if raw_type == "매출취소":
        tx_type = "매출"
        supply = -abs(supply)
        vat = -abs(vat)
        if "취소" not in evidence:
            evidence = "수정세금계산서(취소)"
        acct = "용역·상품매출"
    elif raw_type == "매입취소":
        tx_type = "매입"
        supply = -abs(supply)
        vat = -abs(vat)
        if "취소" not in evidence:
            evidence = "수정세금계산서(취소)"
        if acct == "관리비":
            acct = "원재료·상품매입"
    else:
        tx_type = raw_type

    deduct_val = str(data.get("deduct") or "Y").strip().upper()
    if deduct_val not in {"Y", "N"}:
        deduct_val = "Y"
    conf_flag = str(data.get("confirmed") or "Y").strip().upper()
    if conf_flag not in {"Y", "N"}:
        conf_flag = "Y"

    count = db.query(TxLedger).count()
    explicit_id = str(data.get("id") or "").strip()
    tx_id = explicit_id or _next_unique_tx_id(db, f"TX{tx_date.replace('-', '')[2:8]}", count + 101)
    row = TxLedger(
        tx_id=tx_id,
        tx_date=tx_date,
        evidence_type=evidence,
        tx_type=tx_type,
        vendor=str(data.get("vendor") or "").strip(),
        description=str(data.get("desc") or "").strip(),
        supply_amt=supply,
        vat_amt=vat,
        account_code=acct or "관리비",
        vat_deductible=deduct_val,
        ai_confidence=float(data.get("conf") if data.get("conf") is not None else 1.0),
        confirmed=conf_flag,
        entity_code=_valid_entity_code(db, data.get("entityCode")),
        counterparty_entity_code=str(data.get("counterpartyEntityCode") or "").strip().upper(),
        is_intercompany=bool(data.get("isIntercompany", False)),
        project_code=str(data.get("projectCode") or "").strip().upper(),
        vehicle_no=str(data.get("vehicleNo") or "").replace(" ", "").strip()[:20],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_ledger_row(row)


def update_ledger_entry(db: Session, tx_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    row = db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first()
    if not row:
        return None
    if patch.get("date"):
        row.tx_date = _normalize_date(patch["date"])
    if patch.get("evidence"):
        row.evidence_type = str(patch["evidence"]).strip()[:64]
    if patch.get("type"):
        row.tx_type = str(patch["type"]).strip()[:32]
    if patch.get("vendor") is not None and str(patch["vendor"]).strip():
        row.vendor = str(patch["vendor"]).strip()[:200]
    if patch.get("desc") is not None:
        row.description = str(patch["desc"]).strip()[:500]
    if patch.get("supply") is not None:
        row.supply_amt = int(patch["supply"])
    if patch.get("vat") is not None:
        row.vat_amt = int(patch["vat"])
    # 새 전표 입력과 같은 규칙: 매출취소·매입취소는 매출·매입의 마이너스 금액, 경비는 비용
    raw_t = str(patch.get("type") or "").strip()
    if raw_t == "경비":
        row.tx_type = "비용"
    elif raw_t in {"매출취소", "매입취소"}:
        row.tx_type = raw_t[:2]
        row.supply_amt = -abs(int(row.supply_amt or 0))
        row.vat_amt = -abs(int(row.vat_amt or 0))
        if "취소" not in (row.evidence_type or ""):
            row.evidence_type = "수정세금계산서(취소)"
    if "acct" in patch and patch["acct"] is not None:
        clean_acct = str(patch["acct"]).strip()
        if clean_acct:
            row.account_code = clean_acct
    if "deduct" in patch and patch["deduct"] is not None:
        dv = str(patch["deduct"]).strip().upper()
        if dv in {"Y", "N"}:
            row.vat_deductible = dv
    if "confirmed" in patch and patch["confirmed"] is not None:
        cv = str(patch["confirmed"]).strip().upper()
        if cv in {"Y", "N"}:
            row.confirmed = cv
    if "conf" in patch and patch["conf"] is not None:
        row.ai_confidence = float(patch["conf"])
    if "projectCode" in patch and patch["projectCode"] is not None:
        row.project_code = str(patch["projectCode"]).strip().upper()
    if "vehicleNo" in patch and patch["vehicleNo"] is not None:
        row.vehicle_no = str(patch["vehicleNo"]).replace(" ", "").strip()[:20]
    db.commit()
    db.refresh(row)
    return serialize_ledger_row(row)


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class _HtmlTableParser(HTMLParser):
    """Extracts rows and cell text from HTML-formatted .xls exports used by Korean banks/Hometax."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._cur_row = []
        elif t in {"td", "th"} and self._cur_row is not None:
            self._cur_cell = []

    def handle_data(self, data: str) -> None:
        if self._cur_cell is not None:
            self._cur_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"td", "th"} and self._cur_row is not None and self._cur_cell is not None:
            text = re.sub(r"\s+", " ", "".join(self._cur_cell)).strip()
            self._cur_row.append(text)
            self._cur_cell = None
        elif t == "tr" and self._cur_row is not None:
            if any(c for c in self._cur_row):
                self.rows.append(self._cur_row)
            self._cur_row = None


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, float):
        return str(int(val)) if val.is_integer() else str(val)
    return str(val).strip()


def parse_tabular_file(file_bytes: bytes, filename: str) -> list[list[str]]:
    """Parse CSV, TXT, XLS (binary or HTML-table), or XLSX bytes into normalized 2D string rows."""
    ext = Path(filename or "upload.csv").suffix.lower()
    if ext == ".xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        try:
            for ws in wb.worksheets:
                rows = [[_cell_to_str(c) for c in row] for row in ws.iter_rows(values_only=True)]
                rows = [r for r in rows if any(c for c in r)]
                if rows:
                    return rows
            return []
        finally:
            wb.close()

    if ext == ".xls":
        head = file_bytes[:1024].lstrip().lower()
        if head.startswith(b"<") or b"<table" in head or b"<html" in head:
            parser = _HtmlTableParser()
            parser.feed(_decode_bytes(file_bytes))
            return parser.rows

        import xlrd

        book = xlrd.open_workbook(file_contents=file_bytes)
        sheet = book.sheet_by_index(0)
        rows: list[list[str]] = []
        for rx in range(sheet.nrows):
            row_vals: list[str] = []
            for cx in range(sheet.ncols):
                cell = sheet.cell(rx, cx)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt = xlrd.xldate_as_datetime(cell.value, book.datemode)
                    row_vals.append(dt.strftime("%Y-%m-%d"))
                else:
                    row_vals.append(_cell_to_str(cell.value))
            if any(c for c in row_vals):
                rows.append(row_vals)
        return rows

    text = _decode_bytes(file_bytes)
    reader = csv.reader(io.StringIO(text))
    return [[str(c).strip() for c in r] for r in reader if any(str(c).strip() for c in r)]


HEADER_TOKENS = (
    "작성일자",
    "발급일자",
    "승인일자",
    "이용일자",
    "거래일자",
    "거래일시",
    "일자",
    "공급가액",
    "출금액",
    "입금액",
    "찾으신금액",
    "맡기신금액",
    "이용금액",
    "승인금액",
    "가맹점",
    "거래처",
    "공급자",
    "공급받는자",
    "date",
    "tx_date",
    "supply",
    "vendor",
)


def _find_header_row_index(rows: list[list[str]]) -> int:
    best_idx = 0
    best_score = -1
    for idx, row in enumerate(rows[:15]):
        compact_cells = [re.sub(r"\s+", "", c).lower() for c in row if c]
        score = sum(
            1
            for cell in compact_cells
            if any(tok in cell for tok in HEADER_TOKENS)
        )
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def _pick(row_map: dict[str, str], *keys: str) -> str:
    for k in keys:
        norm = re.sub(r"\s+", "", k).lower()
        if norm in row_map and row_map[norm]:
            return row_map[norm]
    for k in keys:
        norm = re.sub(r"\s+", "", k).lower()
        for col, val in row_map.items():
            if norm in col and val:
                return val
    return ""


def import_tabular_rows(db: Session, rows: list[list[str]], source_type: str = "HOMETAX_PURCHASE") -> list[dict[str, Any]]:
    """Map parsed 2D rows from Banks, Corporate Cards, or Hometax into TxLedger records."""
    if len(rows) < 2:
        return []

    hdr_idx = _find_header_row_index(rows)
    headers = [re.sub(r"\s+", "", h).lower() for h in rows[hdr_idx]]
    data_rows = rows[hdr_idx + 1 :]
    src = (source_type or "HOMETAX_PURCHASE").upper()

    base_count = db.query(TxLedger).count() + 1
    created: list[TxLedger] = []

    for idx, raw_cells in enumerate(data_rows):
        if not any(c.strip() for c in raw_cells):
            continue
        row_map: dict[str, str] = {}
        for c_idx, h_key in enumerate(headers):
            if h_key and c_idx < len(raw_cells):
                val = raw_cells[c_idx].strip()
                if h_key not in row_map or not row_map[h_key]:
                    row_map[h_key] = val
                else:
                    suffix = 2
                    while f"{h_key}_{suffix}" in row_map:
                        suffix += 1
                    row_map[f"{h_key}_{suffix}"] = val

        raw_joined = " ".join(row_map.values())
        if any(skip in raw_joined for skip in ("합계", "총계", "소계")) and not re.search(r"(\d{4}[./-]\d{1,2}[./-]\d{1,2}|\b\d{8}\b)", raw_joined):
            continue

        raw_date = _pick(row_map, "작성일자", "발급일자", "승인일자", "이용일자", "거래일자", "거래일시", "date", "tx_date", "일자")
        tx_date = _normalize_date(raw_date)
        status_txt = _pick(row_map, "승인상태", "상태", "구분", "매입매출구분", "비고", "계산서종류", "수정사유", "type")
        vendor = _pick(row_map, "공급받는자상호", "공급자상호", "가맹점명", "가맹점", "거래처명", "거래처", "상호", "보낸분/받는분", "받는분", "의뢰인", "vendor")
        desc = _pick(row_map, "품목명", "적요", "기재사항", "사용내역", "거래내용", "내용", "description", "desc")
        acct = _pick(row_map, "계정과목", "acct") or "미분류"

        if src == "BANK":
            in_amt = abs(_clean_int(_pick(row_map, "입금액", "맡기신금액", "입금")))
            out_amt = abs(_clean_int(_pick(row_map, "출금액", "찾으신금액", "지급금액", "출금")))
            if in_amt == 0 and out_amt == 0:
                fallback_amt = _clean_int(_pick(row_map, "거래금액", "금액", "supply", "supply_amt"))
                if fallback_amt == 0:
                    continue
                if fallback_amt < 0 or "출금" in status_txt or "지급" in status_txt:
                    out_amt = abs(fallback_amt)
                elif "입금" in status_txt or _pick(row_map, "type") == "매출" or ("거래금액" in row_map and not status_txt):
                    in_amt = abs(fallback_amt)
                else:
                    out_amt = abs(fallback_amt)

            if in_amt > 0:
                tx_type = "매출"
                supply = in_amt
                vat = _clean_int(_pick(row_map, "부가세", "세액", "vat", "vat_amt"))
                acct_row = acct if acct != "미분류" else "용역·상품매출"
                deduct = "Y"
            else:
                tx_type = "비용"
                supply = out_amt
                vat = _clean_int(_pick(row_map, "부가세", "세액", "vat", "vat_amt"))
                acct_row = acct
                deduct = "Y" if vat > 0 else "N"
            evidence = _pick(row_map, "증빙", "evidence") or "계좌이체·은행"
            vendor = vendor or desc or "은행 계좌거래"

        elif src == "CARD":
            is_cancel = ("취소" in status_txt) or ("취소" in desc)
            raw_supply = _clean_int(_pick(row_map, "공급가액", "supply", "supply_amt"))
            raw_vat = _clean_int(_pick(row_map, "부가세", "세액", "vat", "vat_amt"))
            gross = _clean_int(_pick(row_map, "이용금액", "승인금액", "결제금액", "합계금액", "금액"))
            if raw_supply == 0 and gross == 0:
                continue
            if raw_supply == 0 and gross != 0:
                sign = -1 if gross < 0 else 1
                abs_gross = abs(gross)
                raw_supply = round(abs_gross / 1.1) * sign
                raw_vat = (abs_gross - round(abs_gross / 1.1)) * sign
            if is_cancel or raw_supply < 0:
                supply = -abs(raw_supply)
                vat = -abs(raw_vat)
                evidence = "법인카드(취소)"
            else:
                supply = raw_supply
                vat = raw_vat
                evidence = _pick(row_map, "증빙", "evidence") or "법인카드"
            tx_type = _pick(row_map, "구분", "type") or "비용"
            if tx_type not in {"매출", "매입", "비용"}:
                tx_type = "비용"
            acct_row = acct
            deduct = "Y" if vat != 0 else "N"
            vendor = vendor or "법인카드 가맹점"

        elif src in {"HOMETAX_SALES", "HOMETAX_PURCHASE", "HOMETAX_CANCEL", "HOMETAX"}:
            if src == "HOMETAX_SALES":
                vendor = _pick(row_map, "공급받는자상호", "공급받는자", "거래처명", "거래처", "vendor") or vendor
                default_type = "매출"
            elif src == "HOMETAX_CANCEL":
                if "매출" in status_txt:
                    vendor = _pick(row_map, "공급받는자상호", "공급받는자", "거래처명", "거래처", "vendor") or vendor
                    default_type = "매출"
                elif "매입" in status_txt or _pick(row_map, "공급자상호", "공급자"):
                    vendor = _pick(row_map, "공급자상호", "공급자", "거래처명", "거래처", "vendor") or vendor
                    default_type = "매입"
                else:
                    vendor = _pick(row_map, "공급받는자상호", "공급받는자", "거래처명", "거래처", "vendor") or vendor
                    default_type = "매출"
            else:
                vendor = _pick(row_map, "공급자상호", "공급자", "거래처명", "거래처", "vendor") or vendor
                default_type = "매입"

            raw_type_col = _pick(row_map, "type", "구분", "매입매출구분")
            if raw_type_col in {"매출", "매입", "비용"}:
                tx_type = raw_type_col
            else:
                tx_type = default_type

            supply = _clean_int(_pick(row_map, "공급가액", "supply", "supply_amt", "금액"))
            vat = _clean_int(_pick(row_map, "세액", "부가세", "vat", "vat_amt"))
            if supply == 0 and vat == 0:
                continue

            is_cancel = (
                src == "HOMETAX_CANCEL"
                or supply < 0
                or any(tok in f"{status_txt} {desc}" for tok in ("취소", "수정", "해제", "환입"))
            )
            if is_cancel:
                supply = -abs(supply)
                vat = -abs(vat)
                evidence = "수정세금계산서(취소)"
            else:
                evidence = _pick(row_map, "증빙", "evidence") or "전자세금계산서"

            acct_row = acct if acct != "미분류" else ("용역·상품매출" if tx_type == "매출" else "미분류")
            deduct = "Y" if vat != 0 else "N"
            vendor = vendor or "국세청 거래처"

        else:  # CASH / BANK fallback
            supply = _clean_int(_pick(row_map, "공급가액", "금액", "supply", "supply_amt"))
            vat = _clean_int(_pick(row_map, "부가세", "세액", "vat", "vat_amt"))
            if supply == 0 and vat == 0:
                continue
            tx_type = _pick(row_map, "type", "구분") or "비용"
            evidence = _pick(row_map, "evidence", "증빙") or "간이영수증·현금"
            acct_row = acct
            deduct = "Y" if (vat > 0 and evidence != "간이영수증·현금") else "N"
            vendor = vendor or "미확인 거래처"

        from app.services.inventory_service import assert_period_unlocked
        assert_period_unlocked(db, tx_date)

        # 3-Way 매칭·매출확정·외주 완료·경비 승인 등으로 이미 원장에 오른 거래를 홈택스·카드 자료로 또 올리면 이중 계상된다
        if _already_posted_by_system(db, tx_type, vendor, tx_date, supply, vat):
            continue

        row = TxLedger(
            tx_id=_next_unique_tx_id(db, f"TX{tx_date.replace('-', '')[2:8]}-IMP", base_count + idx),
            tx_date=tx_date,
            evidence_type=evidence,
            tx_type=tx_type,
            vendor=vendor[:200],
            description=desc[:500],
            supply_amt=supply,
            vat_amt=vat,
            account_code=acct_row[:80],
            vat_deductible=deduct,
            ai_confidence=0.0,
            confirmed="N",
        )
        db.add(row)
        created.append(row)

    db.commit()
    for row in created:
        db.refresh(row)
    return [serialize_ledger_row(r) for r in created]


SYSTEM_SOURCE_TYPES = ("SO", "PO", "AS_RMA", "SUBCONTRACT", "ETAX", "RETURN", "EXPENSE_CLAIM")


def _already_posted_by_system(db: Session, tx_type: str, vendor: str, tx_date: str, supply: int, vat: int) -> bool:
    """같은 달·같은 거래처·같은 공급가(±10원) 시스템 전표, 또는 같은 날·같은 합계 금액의 경비 승인 전표가 있으면 중복이다."""
    month = (tx_date or "")[:7]
    cands = (
        db.query(TxLedger)
        .filter(TxLedger.source_doc_type.in_(SYSTEM_SOURCE_TYPES), TxLedger.tx_date.like(f"{month}%"))
        .all()
    )
    for t in cands:
        if t.source_doc_type == "EXPENSE_CLAIM":
            if t.tx_date == tx_date and abs(int(t.supply_amt or 0) + int(t.vat_amt or 0) - (supply + vat)) <= 10:
                return True
            continue
        if t.tx_type == tx_type and (t.vendor or "").strip() == (vendor or "").strip() and abs(int(t.supply_amt or 0) - supply) <= 10:
            return True
    return False


def import_ledger_file(
    db: Session,
    file_bytes: bytes,
    filename: str,
    source_type: str = "HOMETAX_PURCHASE",
) -> list[dict[str, Any]]:
    rows = parse_tabular_file(file_bytes, filename)
    return import_tabular_rows(db, rows, source_type=source_type)


def import_csv_transactions(db: Session, csv_text: str, source_type: str = "HOMETAX") -> list[dict[str, Any]]:
    text = (csv_text or "").strip()
    if not text:
        return []
    return import_ledger_file(db, text.encode("utf-8"), "upload.csv", source_type=source_type)


def classify_pending_transactions(db: Session) -> list[dict[str, Any]]:
    pending = db.query(TxLedger).filter(TxLedger.account_code == "미분류").all()
    for r in pending:
        text = f"{r.vendor} {r.description}"
        no_vat_ev = r.evidence_type in {"간이영수증·현금", "계좌이체·은행"} or (r.tx_type != "매출" and r.vat_amt == 0)
        if r.tx_type == "매출":
            r.account_code = "용역·상품매출"
            r.vat_deductible = "Y"
            r.ai_confidence = 0.96
        elif "코레일" in text or "출장" in text or "항공" in text or "KTX" in text:
            r.account_code = "출장비(여비교통비)"
            r.vat_deductible = "N"
            r.ai_confidence = 0.93
        elif "장비" in text or "GPU" in text or "서버" in text or "복합기" in text:
            r.account_code = "장비 렌트(리스·임차료)"
            r.vat_deductible = "N" if no_vat_ev else "Y"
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
            r.vat_deductible = "N" if no_vat_ev else "Y"
            r.ai_confidence = 0.94
        elif "교보" in text or "도서" in text:
            r.account_code = "도서인쇄비"
            r.vat_deductible = "N"
            r.ai_confidence = 0.95
        elif "식대" in text or "석식" in text or "간식" in text or "스타벅스" in text:
            r.account_code = "직원복지(복리후생비)"
            r.vat_deductible = "N" if no_vat_ev else "Y"
            r.ai_confidence = 0.90
        elif r.tx_type == "매입" or "클라우드" in text or "외주" in text or "원재료" in text:
            r.account_code = "원재료·상품매입" if r.tx_type == "매입" else "지급수수료"
            r.vat_deductible = "N" if no_vat_ev else "Y"
            r.ai_confidence = 0.91
        else:
            r.account_code = "관리비"
            r.vat_deductible = "N" if no_vat_ev else "Y"
            r.ai_confidence = 0.89
    db.commit()
    return [serialize_ledger_row(r) for r in pending]
