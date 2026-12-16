"""Sprint 4-3 Service: Adaptive Multi-Format Document Import, Auto-Remapping & Review Staging."""

from __future__ import annotations

import csv
import io
import re
import zipfile
import zlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from xml.etree import ElementTree as ET

import openpyxl
import xlrd
from sqlalchemy.orm import Session

from app.models import (
    ErpCustomerPriceList,
    ErpItem,
    ErpPartner,
    ErpPurchaseOrder,
    ErpSalesOrder,
    ErpSalesQuote,
    ErpVendorPriceList,
    User,
)
from app.services.erp_crud_service import build_erp_data_alerts, quick_create_item, quick_create_partner
from app.services.purchasing_service import create_purchase_order
from app.services.sales_service import create_sales_order, create_sales_quote


CANONICAL_FIELDS: list[tuple[str, str, list[str]]] = [
    (
        "partnerCode",
        "거래처코드",
        ["거래처코드", "고객코드", "공급사코드", "업체코드", "partnercode", "customercode", "vendorcode", "suppliercode"],
    ),
    (
        "partnerName",
        "거래처명",
        [
            "거래처", "거래처명", "고객사", "고객사명", "고객명", "발주처", "수주처",
            "공급사", "공급사명", "매입처", "매출처", "상호", "업체명", "회사명", "발주업체", "납품처", "납품처명", "거래상대방",
            "customer", "customername", "partner", "partnername", "vendor", "vendorname", "supplier", "suppliername", "client", "company",
        ],
    ),
    (
        "bizNo",
        "사업자번호",
        ["사업자번호", "사업자등록번호", "사업번호", "bizno", "taxid", "brn"],
    ),
    (
        "contactName",
        "담당자명",
        ["담당자", "담당자명", "고객담당자", "영업담당", "contact", "contactname", "attn"],
    ),
    (
        "contactPhone",
        "연락처",
        ["연락처", "전화번호", "전화", "휴대폰", "phone", "tel", "mobile"],
    ),
    (
        "paymentTerms",
        "결제조건",
        ["결제조건", "지급조건", "결제", "paymentterms", "terms"],
    ),
    (
        "itemCode",
        "품목코드",
        ["품목코드", "제품코드", "자재코드", "상품코드", "부품코드", "코드", "itemcode", "partno", "sku", "productcode", "materialcode"],
    ),
    (
        "itemName",
        "품목명",
        [
            "품목", "품목명", "품명", "제품", "제품명", "모델", "모델명", "자재명", "자재",
            "상품명", "부품명", "규격품명", "내역", "품목내역",
            "item", "itemname", "product", "productname", "material", "description", "partname",
        ],
    ),
    (
        "spec",
        "규격",
        ["규격", "사양", "모델규격", "spec", "specification", "size"],
    ),
    (
        "qty",
        "수량",
        ["수량", "발주수량", "수주수량", "주문수량", "주문량", "발주량", "요청수량", "견적수량", "개수", "갯수", "qty", "quantity", "orderqty", "ea"],
    ),
    (
        "unitPrice",
        "단가",
        ["단가", "공급단가", "판매단가", "매입단가", "매출단가", "견적단가", "발주단가", "가격", "unitprice", "price", "rate"],
    ),
    (
        "amount",
        "금액(단가 역산)",
        ["금액", "공급가액", "공급가", "합계금액", "합계액", "총액", "총공급가", "주문금액", "발주금액", "수주금액", "amount", "total", "subtotal", "supply"],
    ),
    (
        "dueDate",
        "납기/유효일",
        [
            "납기", "납기일", "납기일자", "요청납기", "납품요청일", "출하요청일", "입고예정일", "예정일",
            "유효일", "유효기간", "배송예정일", "duedate", "deliverydate", "expecteddate", "validuntil", "reqdate",
        ],
    ),
    (
        "currency",
        "통화",
        ["통화", "화폐", "화폐단위", "currency", "curr"],
    ),
    (
        "note",
        "비고",
        ["비고", "메모", "적요", "요청사항", "특이사항", "note", "memo", "remark", "remarks"],
    ),
]

FIELD_LABELS: dict[str, str] = {k: lbl for k, lbl, _ in CANONICAL_FIELDS}
FOOTER_MARKERS = {"합계", "소계", "총계", "합 계", "총 합계", "total", "subtotal", "grand total"}


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._curr_table: list[list[str]] = []
        self._curr_row: list[str] = []
        self._curr_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "table":
            self._in_table = True
            self._curr_table = []
        elif t == "tr" and self._in_table:
            self._in_row = True
            self._curr_row = []
        elif t in {"td", "th"} and self._in_row:
            self._in_cell = True
            self._curr_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._curr_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"td", "th"} and self._in_cell:
            self._curr_row.append(" ".join("".join(self._curr_cell).split()))
            self._in_cell = False
        elif t == "tr" and self._in_row:
            if any(c for c in self._curr_row):
                self._curr_table.append(self._curr_row)
            self._in_row = False
        elif t == "table" and self._in_table:
            if self._curr_table:
                self.tables.append(self._curr_table)
            self._in_table = False


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _norm_header(val: str) -> str:
    s = str(val or "").strip().lower()
    # Strip unit suffixes like (원), (EA), [*], symbols
    s = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", s)
    s = re.sub(r"[\s_\-./:*#]+", "", s)
    return s


def _norm_entity_name(val: str) -> str:
    s = str(val or "").strip().lower()
    for token in ("(주)", "㈜", "주식회사", "(유)", "유한회사", " ", "\t", "\n", "-", "."):
        s = s.replace(token, "")
    return s


def _parse_number(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    raw = str(val or "").strip()
    if not raw:
        return 0.0
    cleaned = re.sub(r"[,₩$€¥\s원개eaEApscPSC세트대건]+", "", raw)
    cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
    if not cleaned or cleaned in {"-", "."}:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _parse_date(val: Any) -> str:
    if isinstance(val, datetime):
        return val.date().isoformat()
    raw = str(val or "").strip()
    if not raw:
        return ""
    m = re.search(r"(\d{4})[.\-/년\s]+(\d{1,2})[.\-/월\s]+(\d{1,2})", raw)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1990 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m2 = re.search(r"(?<!\d)(\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})(?!\d)", raw)
    if m2:
        y, mo, d = 2000 + int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m3 = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", re.sub(r"\D", "", raw))
    if m3 and len(re.sub(r"\D", "", raw)) == 8:
        y, mo, d = int(m3.group(1)), int(m3.group(2)), int(m3.group(3))
        if 1990 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return ""


def _parse_currency(val: str) -> str:
    s = str(val or "").strip().upper()
    if not s or s in {"KRW", "원", "￦", "₩"} or "KRW" in s:
        return "KRW"
    if "USD" in s or "$" in s or "달러" in s:
        return "USD"
    if "EUR" in s or "€" in s or "유로" in s:
        return "EUR"
    if "JPY" in s or "¥" in s or "엔" in s:
        return "JPY"
    return "KRW"


def _decode_text_bytes(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _extract_csv_tables(content: bytes) -> list[list[list[str]]]:
    text = _decode_text_bytes(content)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    sample = "\n".join(lines[:5])
    delimiter = ","
    if sample.count("\t") >= sample.count(",") and sample.count("\t") >= 2:
        delimiter = "\t"
    elif sample.count(";") > sample.count(",") and sample.count(";") >= 2:
        delimiter = ";"
    else:
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
            delimiter = dialect.delimiter
        except Exception:
            delimiter = ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [[str(c or "").strip() for c in r] for r in reader if any(str(c or "").strip() for c in r)]
    return [rows] if rows else []


def _extract_xlsx_tables(content: bytes) -> tuple[list[list[list[str]]], str]:
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    tables: list[list[list[str]]] = []
    meta_lines: list[str] = []
    try:
        for ws in wb.worksheets:
            sheet_rows: list[list[str]] = []
            for row in ws.iter_rows(values_only=True):
                str_row = []
                for v in row:
                    if v is None:
                        str_row.append("")
                    elif isinstance(v, datetime):
                        str_row.append(v.date().isoformat())
                    else:
                        str_row.append(str(v).strip())
                if any(str_row):
                    sheet_rows.append(str_row)
                    if len(str_row) <= 3 or len([c for c in str_row if c]) == 1:
                        meta_lines.append(" ".join(c for c in str_row if c))
            if sheet_rows:
                tables.append(sheet_rows)
    finally:
        wb.close()
    return tables, "\n".join(meta_lines)


def _extract_xls_tables(content: bytes) -> tuple[list[list[list[str]]], str, str]:
    head_txt = _decode_text_bytes(content[:4096]).lower()
    if "<table" in head_txt or "<html" in head_txt or "<tr" in head_txt:
        parser = _HtmlTableParser()
        parser.feed(_decode_text_bytes(content))
        return parser.tables, "", "HTML Table (.xls)"
    wb = xlrd.open_workbook(file_contents=content)
    tables: list[list[list[str]]] = []
    meta_lines: list[str] = []
    for sh in wb.sheets():
        sheet_rows: list[list[str]] = []
        for rx in range(sh.nrows):
            row_vals: list[str] = []
            for cx in range(sh.ncols):
                cell = sh.cell(rx, cx)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt_tuple = xlrd.xldate_as_tuple(cell.value, wb.datemode)
                    row_vals.append(f"{dt_tuple[0]:04d}-{dt_tuple[1]:02d}-{dt_tuple[2]:02d}")
                elif cell.ctype == xlrd.XL_CELL_NUMBER and float(cell.value).is_integer():
                    row_vals.append(str(int(cell.value)))
                else:
                    row_vals.append(str(cell.value or "").strip())
            if any(row_vals):
                sheet_rows.append(row_vals)
                if len([c for c in row_vals if c]) == 1:
                    meta_lines.append(" ".join(c for c in row_vals if c))
        if sheet_rows:
            tables.append(sheet_rows)
    return tables, "\n".join(meta_lines), "Excel (.xls)"


def _extract_docx_tables(content: bytes) -> tuple[list[list[list[str]]], str]:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("DOCX 문서 내 word/document.xml 본문을 찾을 수 없습니다.")
        root = ET.fromstring(zf.read("word/document.xml"))

    tables: list[list[list[str]]] = []
    meta_lines: list[str] = []

    body = None
    for el in root:
        if _local_tag(el.tag) == "body":
            body = el
            break
    scan_root = body if body is not None else root

    for child in scan_root:
        t_name = _local_tag(child.tag)
        if t_name == "p":
            txt = "".join(t.text or "" for t in child.iter() if _local_tag(t.tag) == "t").strip()
            if txt:
                meta_lines.append(txt)
        elif t_name == "tbl":
            tbl_rows: list[list[str]] = []
            for tr in child:
                if _local_tag(tr.tag) != "tr":
                    continue
                row_cells: list[str] = []
                for tc in tr:
                    if _local_tag(tc.tag) != "tc":
                        continue
                    cell_parts = [
                        (p_t.text or "")
                        for p_t in tc.iter()
                        if _local_tag(p_t.tag) == "t"
                    ]
                    row_cells.append(" ".join("".join(cell_parts).split()))
                if any(row_cells):
                    tbl_rows.append(row_cells)
            if tbl_rows:
                tables.append(tbl_rows)

    if not tables and meta_lines:
        tables = _lines_to_fallback_table(meta_lines)
    return tables, "\n".join(meta_lines)


def _extract_hwpx_tables(content: bytes) -> tuple[list[list[list[str]]], str]:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        sec_names = sorted(
            n for n in zf.namelist()
            if re.match(r"^Contents/section\d+\.xml$", n, re.IGNORECASE)
        )
        if not sec_names:
            sec_names = sorted(n for n in zf.namelist() if n.lower().endswith(".xml") and "section" in n.lower())
        if not sec_names:
            raise ValueError("HWPX 문서 내 섹션 XML(Contents/section*.xml)을 찾을 수 없습니다.")

        tables: list[list[list[str]]] = []
        meta_lines: list[str] = []
        for s_name in sec_names:
            root = ET.fromstring(zf.read(s_name))
            # Gather top-level paragraph text outside tables as metadata
            for el in root.iter():
                if _local_tag(el.tag) == "tbl":
                    tbl_rows: list[list[str]] = []
                    for tr in el:
                        if _local_tag(tr.tag) != "tr":
                            continue
                        row_cells: list[str] = []
                        for tc in tr:
                            if _local_tag(tc.tag) != "tc":
                                continue
                            txt_parts = [
                                (t.text or "")
                                for t in tc.iter()
                                if _local_tag(t.tag) == "t"
                            ]
                            row_cells.append(" ".join("".join(txt_parts).split()))
                        if any(row_cells):
                            tbl_rows.append(row_cells)
                    if tbl_rows:
                        tables.append(tbl_rows)
            # Also collect short paragraph lines for metadata hints
            for p_el in root.iter():
                if _local_tag(p_el.tag) == "p":
                    txt = "".join((t.text or "") for t in p_el.iter() if _local_tag(t.tag) == "t").strip()
                    if txt and (":" in txt or "：" in txt or "고객" in txt or "납기" in txt or "발주" in txt):
                        meta_lines.append(txt)
    if not tables and meta_lines:
        tables = _lines_to_fallback_table(meta_lines)
    return tables, "\n".join(meta_lines)


def _lines_to_fallback_table(lines: list[str]) -> list[list[list[str]]]:
    rows: list[list[str]] = []
    for ln in lines:
        if "\t" in ln:
            parts = [p.strip() for p in ln.split("\t")]
        elif "|" in ln:
            parts = [p.strip() for p in ln.split("|") if p.strip()]
        elif "," in ln and ln.count(",") >= 2:
            parts = [p.strip() for p in ln.split(",")]
        else:
            parts = [p.strip() for p in re.split(r"\s{2,}", ln) if p.strip()]
        if len(parts) >= 2:
            rows.append(parts)
    return [rows] if rows else []


def _extract_hwp_legacy(content: bytes) -> tuple[list[list[list[str]]], str, list[str]]:
    warnings: list[str] = []
    text_chunks: list[str] = []
    # Scan for zlib compressed streams inside OLE2 binary HWP
    idx = 0
    while idx < len(content) - 4:
        b0, b1 = content[idx], content[idx + 1]
        if b0 == 0x78 and b1 in (0x9C, 0xDA, 0x01, 0x5E):
            for wbits in (15, -15):
                try:
                    decomp = zlib.decompressobj(wbits).decompress(content[idx:])
                    if len(decomp) >= 8:
                        decoded = decomp.decode("utf-16le", errors="ignore")
                        runs = re.findall(r"[\uAC00-\uD7A3\u0020-\u007E\t\r\n]{2,}", decoded)
                        if runs:
                            text_chunks.extend(runs)
                        break
                except Exception:
                    continue
        idx += 1

    if not text_chunks:
        raw_u16 = content.decode("utf-16le", errors="ignore")
        text_chunks = re.findall(r"[\uAC00-\uD7A3\u0020-\u007E\t\r\n]{3,}", raw_u16)

    lines = [ln.strip() for chunk in text_chunks for ln in re.split(r"[\r\n]+", chunk) if ln.strip()]
    tables = _lines_to_fallback_table(lines)
    if not tables:
        warnings.append("구형 바이너리 HWP에서 표 구조를 추출하지 못했습니다. 한/글에서 .hwpx 또는 .xlsx/.csv로 저장해 업로드하면 정확도가 높아집니다.")
    return tables, "\n".join(lines[:40]), warnings


def _extract_pdf_tables(content: bytes) -> tuple[list[list[list[str]]], str, list[str]]:
    warnings: list[str] = []
    lines: list[str] = []
    # Decompress FlateDecode streams and collect parenthesized text tokens
    for m in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]*endstream", content, re.DOTALL):
        stream_data = m.group(1)
        plain = stream_data
        for wbits in (15, -15):
            try:
                plain = zlib.decompress(stream_data, wbits)
                break
            except Exception:
                continue
        txt_bytes = b""
        for tm in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*(?:Tj|'|\"|\])", plain):
            txt_bytes += tm.group(1) + b" "
        if txt_bytes:
            decoded = _decode_text_bytes(txt_bytes).strip()
            if decoded:
                lines.extend(ln.strip() for ln in re.split(r"[\r\n]+", decoded) if ln.strip())

    tables = _lines_to_fallback_table(lines)
    if not tables and not lines:
        raise ValueError("스캔 이미지 또는 암호화된 PDF는 텍스트를 추출할 수 없습니다. 엑셀(.xlsx/.xls), CSV, 워드(.docx), 한글(.hwpx)로 업로드해 주세요.")
    if not tables:
        warnings.append("PDF 본문에서 표 구조를 완전하게 분리하지 못해 행 보완이 필요할 수 있습니다.")
    return tables, "\n".join(lines[:40]), warnings


def extract_tabular_data(filename: str, content: bytes) -> dict[str, Any]:
    lower = (filename or "").lower().strip()
    warnings: list[str] = []
    meta_text = ""

    if lower.endswith((".csv", ".tsv", ".txt")):
        tables = _extract_csv_tables(content)
        fmt = "CSV/TSV"
    elif lower.endswith((".xlsx", ".xlsm")):
        tables, meta_text = _extract_xlsx_tables(content)
        fmt = "Excel (.xlsx)"
    elif lower.endswith(".xls"):
        tables, meta_text, fmt = _extract_xls_tables(content)
    elif lower.endswith(".docx"):
        tables, meta_text = _extract_docx_tables(content)
        fmt = "Word (.docx)"
    elif lower.endswith(".hwpx"):
        tables, meta_text = _extract_hwpx_tables(content)
        fmt = "한글 (.hwpx)"
    elif lower.endswith(".hwp"):
        tables, meta_text, hwp_warn = _extract_hwp_legacy(content)
        warnings.extend(hwp_warn)
        fmt = "한글 (.hwp)"
    elif lower.endswith(".pdf"):
        tables, meta_text, pdf_warn = _extract_pdf_tables(content)
        warnings.extend(pdf_warn)
        fmt = "PDF"
    else:
        # Try CSV fallback for unknown extension
        tables = _extract_csv_tables(content)
        fmt = "TEXT/CSV"

    return {
        "detectedFormat": fmt,
        "tables": tables,
        "metaText": meta_text,
        "warnings": warnings,
    }


def _score_header_cell(cell_norm: str) -> tuple[str, float] | None:
    if not cell_norm or len(cell_norm) > 30:
        return None
    best_field: str | None = None
    best_score = 0.0
    for field_key, _label, synonyms in CANONICAL_FIELDS:
        for syn in synonyms:
            syn_norm = _norm_header(syn)
            if not syn_norm:
                continue
            if cell_norm == syn_norm:
                score = 3.0
            elif len(syn_norm) >= 2 and (syn_norm in cell_norm or cell_norm in syn_norm):
                score = 1.6
            else:
                continue
            if score > best_score:
                best_score = score
                best_field = field_key
    if best_field and best_score > 0:
        return best_field, best_score
    return None


def _extract_meta_hints(meta_text: str) -> dict[str, str]:
    hints = {"partnerName": "", "dueDate": "", "currency": ""}
    if not meta_text:
        return hints
    pm = re.search(
        r"(?:고객사명?|거래처명?|발주처|수주처|공급사명?|업체명|상호)\s*[:：]\s*([^\r\n,/|]+)",
        meta_text,
    )
    if pm:
        hints["partnerName"] = pm.group(1).strip()
    dm = re.search(
        r"(?:납기일자?|요청납기|입고예정일|유효일|유효기간)\s*[:：]\s*([^\r\n,|]+)",
        meta_text,
    )
    if dm:
        parsed_d = _parse_date(dm.group(1))
        if parsed_d:
            hints["dueDate"] = parsed_d
    cm = re.search(r"(?:통화|화폐)\s*[:：]\s*(KRW|USD|EUR|JPY)", meta_text, re.IGNORECASE)
    if cm:
        hints["currency"] = cm.group(1).upper()
    return hints


def _parse_rows_with_mapping(
    data_rows: list[list[str]],
    col_to_field: dict[int, str],
    meta_hints: dict[str, str],
) -> tuple[list[dict[str, Any]], list[list[str]]]:
    parsed_rows: list[dict[str, Any]] = []
    clean_raw_rows: list[list[str]] = []
    for raw_r in data_rows:
        non_empty = [c.strip() for c in raw_r if c and c.strip()]
        if not non_empty:
            continue
        first_joined = " ".join(non_empty[:2]).lower()
        if any(marker in first_joined for marker in FOOTER_MARKERS):
            continue

        clean_raw_rows.append([str(c or "").strip() for c in raw_r])
        rec: dict[str, Any] = {
            "partnerCode": "",
            "partnerName": "",
            "bizNo": "",
            "contactName": "",
            "contactPhone": "",
            "paymentTerms": "",
            "itemCode": "",
            "itemName": "",
            "spec": "",
            "qty": 0.0,
            "unitPrice": 0.0,
            "amount": 0.0,
            "dueDate": "",
            "currency": "",
            "note": "",
        }
        for c_idx, f_key in col_to_field.items():
            if c_idx >= len(raw_r):
                continue
            val = raw_r[c_idx].strip()
            if not val:
                continue
            if f_key in {"qty", "unitPrice", "amount"}:
                rec[f_key] = _parse_number(val)
            elif f_key == "dueDate":
                rec["dueDate"] = _parse_date(val)
            elif f_key == "currency":
                rec["currency"] = _parse_currency(val)
            else:
                rec[f_key] = val

        if rec["unitPrice"] <= 0 and rec["amount"] > 0 and rec["qty"] > 0:
            rec["unitPrice"] = round(rec["amount"] / rec["qty"], 2)

        if not rec["partnerName"] and not rec["partnerCode"] and meta_hints.get("partnerName"):
            rec["partnerName"] = meta_hints["partnerName"]
        if not rec["dueDate"] and meta_hints.get("dueDate"):
            rec["dueDate"] = meta_hints["dueDate"]
        if not rec["currency"]:
            rec["currency"] = meta_hints.get("currency") or "KRW"

        parsed_rows.append(rec)
    return parsed_rows, clean_raw_rows


def detect_and_remap_table(
    tables: list[list[list[str]]],
    meta_text: str = "",
) -> dict[str, Any]:
    if not tables:
        return {
            "headerRowIndex": -1,
            "sourceHeaders": [],
            "columnMapping": [],
            "metaHints": _extract_meta_hints(meta_text),
            "rawRows": [],
            "warnings": ["파일에서 데이터 표를 찾지 못했습니다."],
        }

    best_tbl_idx = 0
    best_hdr_idx = -1
    best_total_score = 0.0
    best_mapping: dict[int, tuple[str, float]] = {}

    for t_idx, tbl in enumerate(tables):
        scan_limit = min(len(tbl), 12)
        for r_idx in range(scan_limit):
            row = tbl[r_idx]
            assigned: dict[int, tuple[str, float]] = {}
            used_fields: dict[str, tuple[int, float]] = {}
            for c_idx, cell in enumerate(row):
                res = _score_header_cell(_norm_header(cell))
                if not res:
                    continue
                f_key, f_score = res
                prev = used_fields.get(f_key)
                if prev is None or f_score > prev[1]:
                    if prev is not None:
                        assigned.pop(prev[0], None)
                    used_fields[f_key] = (c_idx, f_score)
                    assigned[c_idx] = (f_key, f_score)
            total_score = sum(v[1] for v in assigned.values())
            if total_score > best_total_score:
                best_total_score = total_score
                best_tbl_idx = t_idx
                best_hdr_idx = r_idx
                best_mapping = assigned

    chosen_table = tables[best_tbl_idx]
    warnings: list[str] = []

    # Combine top rows above detected header into meta_text for customer/date inference
    extra_meta = list(meta_text.splitlines()) if meta_text else []
    if best_hdr_idx > 0:
        for top_r in chosen_table[:best_hdr_idx]:
            line = " ".join(c for c in top_r if c).strip()
            if line:
                extra_meta.append(line)
    meta_hints = _extract_meta_hints("\n".join(extra_meta))

    col_to_field: dict[int, str] = {}
    source_headers: list[str] = []
    if best_hdr_idx >= 0 and best_total_score >= 3.0:
        source_headers = chosen_table[best_hdr_idx]
        col_to_field = {c_idx: val[0] for c_idx, val in best_mapping.items()}
        data_rows = chosen_table[best_hdr_idx + 1 :]
    else:
        # Heuristic headerless fallback
        best_hdr_idx = -1
        max_cols = max((len(r) for r in chosen_table), default=0)
        source_headers = [f"열{i + 1}" for i in range(max_cols)]
        data_rows = chosen_table
        warnings.append("명시적 헤더 행을 찾지 못해 열 데이터 패턴을 기반으로 자동 추정했습니다. 검수 표에서 값을 확인하세요.")
        if data_rows:
            sample_row = data_rows[0]
            assigned_fields: set[str] = set()
            for c_idx, cell in enumerate(sample_row):
                if _parse_date(cell) and "dueDate" not in assigned_fields:
                    col_to_field[c_idx] = "dueDate"
                    assigned_fields.add("dueDate")
                elif _parse_number(cell) > 0:
                    if "qty" not in assigned_fields and _parse_number(cell) < 10000:
                        col_to_field[c_idx] = "qty"
                        assigned_fields.add("qty")
                    elif "unitPrice" not in assigned_fields:
                        col_to_field[c_idx] = "unitPrice"
                        assigned_fields.add("unitPrice")
                elif cell:
                    if "partnerName" not in assigned_fields:
                        col_to_field[c_idx] = "partnerName"
                        assigned_fields.add("partnerName")
                    elif "itemName" not in assigned_fields:
                        col_to_field[c_idx] = "itemName"
                        assigned_fields.add("itemName")

    column_mapping_list = [
        {
            "sourceIndex": c_idx,
            "sourceHeader": source_headers[c_idx] if c_idx < len(source_headers) else f"열{c_idx + 1}",
            "targetField": f_key,
            "targetLabel": FIELD_LABELS.get(f_key, f_key),
        }
        for c_idx, f_key in sorted(col_to_field.items())
    ]

    parsed_rows, clean_raw_rows = _parse_rows_with_mapping(data_rows, col_to_field, meta_hints)

    return {
        "headerRowIndex": best_hdr_idx,
        "sourceHeaders": source_headers,
        "columnMapping": column_mapping_list,
        "metaHints": meta_hints,
        "rawDataRows": clean_raw_rows[:300],
        "rawRows": parsed_rows,
        "warnings": warnings,
    }


def _evaluate_preview_rows(db: Session, parsed_rows: list[dict[str, Any]], doc_kind: str = "SO") -> dict[str, Any]:
    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all()
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all()

    p_by_code = {p.partner_code.upper(): p for p in partners}
    p_by_norm = {_norm_entity_name(p.name): p for p in partners if _norm_entity_name(p.name)}
    i_by_code = {it.item_code.upper(): it for it in items}
    i_by_norm = {_norm_entity_name(it.name): it for it in items if _norm_entity_name(it.name)}

    c_price_map: dict[tuple[str, str], float] = {
        (cp.partner_code.upper(), cp.item_code.upper()): float(cp.unit_price or 0)
        for cp in db.query(ErpCustomerPriceList).all()
        if float(cp.unit_price or 0) > 0
    }
    v_price_map: dict[tuple[str, str], float] = {
        (vp.partner_code.upper(), vp.item_code.upper()): float(vp.unit_price or 0)
        for vp in db.query(ErpVendorPriceList).all()
        if float(vp.unit_price or 0) > 0
    }

    out_rows: list[dict[str, Any]] = []
    new_partner_names: set[str] = set()
    new_item_names: set[str] = set()

    for idx, r in enumerate(parsed_rows):
        p_code = str(r.get("partnerCode") or "").strip().upper()
        p_name = str(r.get("partnerName") or "").strip()
        biz_no = str(r.get("bizNo") or "").strip()
        contact_name = str(r.get("contactName") or "").strip()
        contact_phone = str(r.get("contactPhone") or "").strip()
        pay_terms = str(r.get("paymentTerms") or "").strip()
        i_code = str(r.get("itemCode") or "").strip().upper()
        i_name = str(r.get("itemName") or "").strip()
        spec = str(r.get("spec") or "").strip()
        qty = float(r.get("qty") or 0.0)
        unit_price = float(r.get("unitPrice") or 0.0)
        due_date = str(r.get("dueDate") or "").strip()[:10]
        currency = _parse_currency(str(r.get("currency") or "KRW"))
        note = str(r.get("note") or "").strip()

        matched_p = p_by_code.get(p_code) if p_code else None
        if not matched_p and p_name:
            matched_p = p_by_norm.get(_norm_entity_name(p_name))
        if matched_p:
            p_code = matched_p.partner_code
            p_name = matched_p.name
            is_new_partner = False
        else:
            is_new_partner = bool(p_name or p_code)
            if p_name:
                new_partner_names.add(_norm_entity_name(p_name) or p_name)

        matched_i = i_by_code.get(i_code) if i_code else None
        if not matched_i and i_name:
            matched_i = i_by_norm.get(_norm_entity_name(i_name))
        if not matched_i and i_name:
            matched_i = i_by_code.get(i_name.upper())
        suggested_price = 0
        suggested_source = ""
        if matched_i:
            i_code = matched_i.item_code
            i_name = matched_i.name
            is_new_item = False
            if matched_p:
                cp_val = v_price_map.get((p_code, i_code)) if doc_kind == "PO" else c_price_map.get((p_code, i_code))
                if cp_val and cp_val > 0:
                    suggested_price = round(cp_val)
                    suggested_source = "계약단가"
            if suggested_price <= 0 and float(matched_i.standard_cost or 0) > 0:
                suggested_price = round(float(matched_i.standard_cost) * (1.0 if doc_kind == "PO" else 1.38))
                suggested_source = "표준원가"
        else:
            is_new_item = bool(i_name or i_code)
            if i_name or i_code:
                new_item_names.add(_norm_entity_name(i_name or i_code) or (i_name or i_code))

        issues: list[dict[str, str]] = []
        if not p_name and not p_code:
            issues.append({"field": "partnerName", "severity": "error", "message": "거래처명이 누락되었습니다."})
        if not i_name and not i_code:
            issues.append({"field": "itemName", "severity": "error", "message": "품목명 또는 품목코드가 누락되었습니다."})
        if qty <= 0:
            issues.append({"field": "qty", "severity": "error", "message": "수량은 0보다 커야 합니다."})
        if unit_price <= 0:
            issues.append({
                "field": "unitPrice",
                "severity": "warning",
                "message": "단가 미입력 (0원) — 지금 입력하거나 등록 후 '입력점검' 알림에서 보완 가능",
            })
        if not due_date:
            issues.append({
                "field": "dueDate",
                "severity": "warning",
                "message": "납기/유효일 미입력 — 지금 입력하거나 등록 후 '입력점검' 알림에서 보완 가능",
            })

        has_err = any(iss["severity"] == "error" for iss in issues)
        has_warn = any(iss["severity"] == "warning" for iss in issues)
        status = "ERROR" if has_err else "WARNING" if has_warn else "READY"

        out_rows.append(
            {
                "rowIndex": idx,
                "partnerCode": p_code,
                "partnerName": p_name,
                "bizNo": biz_no,
                "contactName": contact_name,
                "contactPhone": contact_phone,
                "paymentTerms": pay_terms,
                "itemCode": i_code,
                "itemName": i_name,
                "spec": spec,
                "qty": qty,
                "unitPrice": unit_price,
                "suggestedUnitPrice": suggested_price,
                "suggestedPriceSource": suggested_source,
                "dueDate": due_date,
                "currency": currency,
                "note": note,
                "isNewPartner": is_new_partner,
                "isNewItem": is_new_item,
                "issues": issues,
                "status": status,
            }
        )

    return {
        "rows": out_rows,
        "summary": {
            "totalRows": len(out_rows),
            "readyCount": sum(1 for r in out_rows if r["status"] == "READY"),
            "warningCount": sum(1 for r in out_rows if r["status"] == "WARNING"),
            "errorCount": sum(1 for r in out_rows if r["status"] == "ERROR"),
            "newPartnersCount": len(new_partner_names),
            "newItemsCount": len(new_item_names),
        },
    }


def _target_fields_catalog() -> list[dict[str, str]]:
    return [{"key": k, "label": lbl} for k, lbl, _ in CANONICAL_FIELDS]


def preview_erp_doc_import(db: Session, doc_kind: str, filename: str, content: bytes) -> dict[str, Any]:
    kind = (doc_kind or "SO").strip().upper()
    if kind not in {"SO", "QUOTE", "PO"}:
        raise ValueError("지원하지 않는 문서 유형입니다. (SO, QUOTE, PO)")

    extracted = extract_tabular_data(filename, content)
    remapped = detect_and_remap_table(extracted["tables"], extracted["metaText"])
    evaluated = _evaluate_preview_rows(db, remapped["rawRows"], doc_kind=kind)

    warnings = list(extracted["warnings"]) + list(remapped["warnings"])
    return {
        "docKind": kind,
        "filename": filename,
        "detectedFormat": extracted["detectedFormat"],
        "headerRowIndex": remapped["headerRowIndex"],
        "sourceHeaders": remapped["sourceHeaders"],
        "columnMapping": remapped["columnMapping"],
        "availableTargetFields": _target_fields_catalog(),
        "rawDataRows": remapped["rawDataRows"],
        "metaHints": remapped["metaHints"],
        "warnings": warnings,
        "summary": evaluated["summary"],
        "rows": evaluated["rows"],
    }


def remap_erp_doc_import(
    db: Session,
    doc_kind: str,
    source_headers: list[str],
    raw_data_rows: list[list[str]],
    column_overrides: dict[str, str],
    meta_hints: dict[str, str] | None = None,
) -> dict[str, Any]:
    kind = (doc_kind or "SO").strip().upper()
    if kind not in {"SO", "QUOTE", "PO"}:
        raise ValueError("지원하지 않는 문서 유형입니다. (SO, QUOTE, PO)")

    valid_keys = {k for k, _, _ in CANONICAL_FIELDS}
    col_to_field: dict[int, str] = {}
    for k_str, target in (column_overrides or {}).items():
        if str(k_str).isdigit() and target in valid_keys:
            col_to_field[int(k_str)] = target

    hints = dict(meta_hints or {"partnerName": "", "dueDate": "", "currency": "KRW"})
    parsed_rows, _ = _parse_rows_with_mapping(raw_data_rows or [], col_to_field, hints)
    evaluated = _evaluate_preview_rows(db, parsed_rows, doc_kind=kind)
    mapping_list = [
        {
            "sourceIndex": c_idx,
            "sourceHeader": source_headers[c_idx] if c_idx < len(source_headers) else f"열{c_idx + 1}",
            "targetField": f_key,
            "targetLabel": FIELD_LABELS.get(f_key, f_key),
        }
        for c_idx, f_key in sorted(col_to_field.items())
    ]
    return {
        "docKind": kind,
        "sourceHeaders": source_headers,
        "columnMapping": mapping_list,
        "availableTargetFields": _target_fields_catalog(),
        "summary": evaluated["summary"],
        "rows": evaluated["rows"],
    }


def commit_erp_doc_import(
    db: Session,
    doc_kind: str,
    rows: list[dict[str, Any]],
    auto_create_missing: bool,
    allow_incomplete_warnings: bool,
    actor: User,
) -> dict[str, Any]:
    kind = (doc_kind or "SO").strip().upper()
    if kind not in {"SO", "QUOTE", "PO"}:
        raise ValueError("지원하지 않는 문서 유형입니다. (SO, QUOTE, PO)")

    partners = db.query(ErpPartner).filter(ErpPartner.is_active.is_(True)).all()
    items = db.query(ErpItem).filter(ErpItem.is_active.is_(True)).all()

    p_by_code: dict[str, dict[str, Any]] = {
        p.partner_code.upper(): {"partnerCode": p.partner_code, "name": p.name, "currency": p.currency}
        for p in partners
    }
    p_by_norm: dict[str, dict[str, Any]] = {
        _norm_entity_name(p.name): {"partnerCode": p.partner_code, "name": p.name, "currency": p.currency}
        for p in partners
        if _norm_entity_name(p.name)
    }

    i_by_code: dict[str, dict[str, Any]] = {
        it.item_code.upper(): {"itemCode": it.item_code, "name": it.name}
        for it in items
    }
    i_by_norm: dict[str, dict[str, Any]] = {
        _norm_entity_name(it.name): {"itemCode": it.item_code, "name": it.name}
        for it in items
        if _norm_entity_name(it.name)
    }

    auto_created_partners: list[dict[str, Any]] = []
    auto_created_items: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []

    grouped_lines: dict[tuple[str, str, str], list[dict[str, Any]]] = {}

    for idx, r in enumerate(rows or []):
        p_code = str(r.get("partnerCode") or "").strip().upper()
        p_name = str(r.get("partnerName") or "").strip()
        i_code = str(r.get("itemCode") or "").strip().upper()
        i_name = str(r.get("itemName") or "").strip()
        spec = str(r.get("spec") or "").strip()
        qty = _parse_number(r.get("qty"))
        unit_price = _parse_number(r.get("unitPrice"))
        due_date = str(r.get("dueDate") or "").strip()[:10]
        currency = _parse_currency(str(r.get("currency") or "KRW"))
        note = str(r.get("note") or "").strip()

        if (not p_name and not p_code) or (not i_name and not i_code) or qty <= 0:
            skipped_rows.append({"rowIndex": idx, "reason": "거래처명·품목·수량(0 초과) 중 필수 항목이 누락되었습니다."})
            continue
        if not allow_incomplete_warnings and (unit_price <= 0 or not due_date):
            skipped_rows.append({"rowIndex": idx, "reason": "단가 또는 납기일 미입력 행 제외 설정으로 건너뛰었습니다."})
            continue

        # Resolve Partner
        resolved_p = p_by_code.get(p_code) if p_code else None
        if not resolved_p and p_name:
            resolved_p = p_by_norm.get(_norm_entity_name(p_name))
        if not resolved_p:
            if not auto_create_missing:
                skipped_rows.append({"rowIndex": idx, "reason": f"미등록 거래처: {p_name or p_code}"})
                continue
            created_p = quick_create_partner(
                db,
                {
                    "name": p_name or p_code,
                    "partnerCode": p_code,
                    "partnerType": "SUPPLIER" if kind == "PO" else "CUSTOMER",
                    "bizNo": str(r.get("bizNo") or "").strip(),
                    "contactName": str(r.get("contactName") or "").strip(),
                    "contactPhone": str(r.get("contactPhone") or "").strip(),
                    "paymentTerms": str(r.get("paymentTerms") or "NET30").strip(),
                    "currency": currency,
                },
            )["partner"]
            resolved_p = {
                "partnerCode": created_p["partnerCode"],
                "name": created_p["name"],
                "currency": created_p["currency"],
            }
            p_by_code[created_p["partnerCode"].upper()] = resolved_p
            if _norm_entity_name(created_p["name"]):
                p_by_norm[_norm_entity_name(created_p["name"])] = resolved_p
            auto_created_partners.append(created_p)

        # Resolve Item
        resolved_i = i_by_code.get(i_code) if i_code else None
        if not resolved_i and i_name:
            resolved_i = i_by_norm.get(_norm_entity_name(i_name)) or i_by_code.get(i_name.upper())
        if not resolved_i:
            if not auto_create_missing:
                skipped_rows.append({"rowIndex": idx, "reason": f"미등록 품목: {i_name or i_code}"})
                continue
            created_i = quick_create_item(
                db,
                {
                    "name": i_name or i_code,
                    "itemCode": i_code,
                    "itemType": "RAW" if kind == "PO" else "FINISHED",
                    "spec": spec,
                    "standardCost": 0.0,
                    "currency": currency,
                },
            )["item"]
            resolved_i = {"itemCode": created_i["itemCode"], "name": created_i["name"]}
            i_by_code[created_i["itemCode"].upper()] = resolved_i
            if _norm_entity_name(created_i["name"]):
                i_by_norm[_norm_entity_name(created_i["name"])] = resolved_i
            auto_created_items.append(created_i)

        grp_key = (resolved_p["partnerCode"], due_date, currency)
        grouped_lines.setdefault(grp_key, []).append(
            {
                "itemCode": resolved_i["itemCode"],
                "qty": qty,
                "unitPrice": unit_price,
                "note": note,
            }
        )

    created_docs: list[dict[str, Any]] = []
    for (p_code, due_date, currency), lines in grouped_lines.items():
        combined_note = " / ".join(dict.fromkeys(ln["note"] for ln in lines if ln["note"])) or "파일 일괄 업로드 등록"
        if kind == "SO":
            res = create_sales_order(
                db,
                {
                    "partnerCode": p_code,
                    "currency": currency,
                    "dueDate": due_date,
                    "note": combined_note,
                    "lines": [
                        {"itemCode": ln["itemCode"], "qtyOrdered": ln["qty"], "unitPrice": float(ln["unitPrice"])}
                        for ln in lines
                    ],
                },
                actor,
            )
            order_info = res["so"]
            if due_date == "":
                so_row = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == order_info["id"]).first()
                if so_row:
                    so_row.due_date = ""
                    db.commit()
            created_docs.append({"id": order_info["id"], "docNo": order_info["soNo"], "partnerName": order_info["partnerName"], "lineCount": len(lines)})
        elif kind == "QUOTE":
            res = create_sales_quote(
                db,
                {
                    "partnerCode": p_code,
                    "currency": currency,
                    "validUntil": due_date,
                    "note": combined_note,
                    "lines": [
                        {"itemCode": ln["itemCode"], "qty": ln["qty"], "unitPrice": float(ln["unitPrice"])}
                        for ln in lines
                    ],
                },
                actor,
            )
            q_info = res["quote"]
            if due_date == "":
                q_row = db.query(ErpSalesQuote).filter(ErpSalesQuote.id == q_info["id"]).first()
                if q_row:
                    q_row.valid_until = ""
                    db.commit()
            created_docs.append({"id": q_info["id"], "docNo": q_info["quoteNo"], "partnerName": q_info["partnerName"], "lineCount": len(lines)})
        else:
            res = create_purchase_order(
                db,
                {
                    "partnerCode": p_code,
                    "currency": currency,
                    "expectedDate": due_date,
                    "note": combined_note,
                    "lines": [
                        {"itemCode": ln["itemCode"], "qtyOrdered": ln["qty"], "unitPrice": float(ln["unitPrice"])}
                        for ln in lines
                    ],
                },
                actor,
            )
            po_info = res["po"]
            if due_date == "":
                po_row = db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.id == po_info["id"]).first()
                if po_row:
                    po_row.expected_date = ""
                    db.commit()
            created_docs.append({"id": po_info["id"], "docNo": po_info["poNo"], "partnerName": po_info["partnerName"], "lineCount": len(lines)})

    alerts_info = build_erp_data_alerts(db, {"sales", "purchasing", "mdm"})
    return {
        "docKind": kind,
        "createdCount": len(created_docs),
        "createdDocs": created_docs,
        "autoCreatedPartners": auto_created_partners,
        "autoCreatedItems": auto_created_items,
        "skippedRows": skipped_rows,
        "incompleteAlertsCount": alerts_info["totalCount"],
    }


def build_sample_csv(doc_kind: str) -> str:
    kind = (doc_kind or "SO").strip().upper()
    if kind == "PO":
        return (
            "공급사,품목코드,품명,발주수량,단가,통화,입고예정일,비고\n"
            "(주)정밀반도체,RAW-MCU-03,32bit 제어 MCU,50,18500,KRW,2026-12-30,긴급 자재 발주\n"
            "서울정공 CNC,RAW-CASE-01,알루미늄 CNC 하우징,30,32000,KRW,2026-12-30,정기 보충\n"
        )
    date_hdr = "유효일" if kind == "QUOTE" else "납기일"
    return (
        f"고객사,품목코드,품목명,수량,단가,통화,{date_hdr},비고\n"
        f"(주)한빛솔루션,PRD-CTRL-01,스마트 PLC 컨트롤러 A1,10,480000,KRW,2026-12-28,연말 납품분\n"
        f"(주)신규테스트테크,,신규 맞춤형 컨트롤러,5,550000,KRW,2026-12-31,신규 고객·품목 자동생성 예시\n"
    )
