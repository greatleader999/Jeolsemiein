"""Sprint 4-3 tests: Adaptive Multi-Format Document Import (Excel/CSV/Word/HWPX), Auto-Remapping, Inline Commit & Alerts."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login_admin(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
    )
    assert res.status_code == 200


def _build_custom_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "영업수주목록"
    # 2 banner rows before real header row
    ws.append(["2026년 12월 영업 발주 목록"])
    ws.append(["작성부서: 영업1팀", "담당자: 김영업"])
    ws.append([])
    # Reordered non-standard headers + 총액 instead of 단가
    ws.append(["발주업체", "모델명", "주문량", "총액", "요청납기", "메모"])
    ws.append(["한빛솔루션", "PRD-CTRL-01", "5", "2,400,000원", "2026.12.29", "연말 긴급분"])
    ws.append(["(주)동방정밀자동화", "신형 서보드라이브 SV-9", "10", "5500000", "2026/12/31", "신규 거래처·품목"])
    ws.append(["합계", "", "15", "7,900,000원", "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _build_docx_bytes() -> bytes:
    doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p><w:r><w:t>고객사: (주)미래로봇</w:t></w:r></w:p>
        <w:p><w:r><w:t>납기일: 2026-12-30</w:t></w:r></w:p>
        <w:tbl>
          <w:tr>
            <w:tc><w:p><w:r><w:t>품명</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>수량</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>단가</w:t></w:r></w:p></w:tc>
          </w:tr>
          <w:tr>
            <w:tc><w:p><w:r><w:t>스마트 PLC 컨트롤러 A1</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>8 EA</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>480,000원</w:t></w:r></w:p></w:tc>
          </w:tr>
        </w:tbl>
      </w:body>
    </w:document>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
    return buf.getvalue()


def _build_hwpx_bytes() -> bytes:
    sec_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">
      <hp:p><hp:run><hp:t>구매 발주 요청서</hp:t></hp:run></hp:p>
      <hp:tbl>
        <hp:tr>
          <hp:tc><hp:p><hp:run><hp:t>공급사</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>자재명</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:run><hp:t>발주수량</hp:t></hp:run></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>단가</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>입고예정일</hp:t></hp:run></hp:p></hp:tc>
        </hp:tr>
        <hp:tr>
          <hp:tc><hp:p><hp:run><hp:t>(주)정밀반도체</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>RAW-MCU-03</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>40</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>18,500</hp:t></hp:run></hp:p></hp:tc>
          <hp:tc><hp:p><hp:run><hp:t>2026-12-27</hp:t></hp:run></hp:p></hp:tc>
        </hp:tr>
      </hp:tbl>
    </hs:sec>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Contents/section0.xml", sec_xml.encode("utf-8"))
    return buf.getvalue()


def test_sprint43_adaptive_doc_import_excel_docx_hwpx_csv_and_alerts(monkeypatch):
    """Verify Excel/DOCX/HWPX/CP949-CSV adaptive remapping, derived unit price, auto-create commit, and alert triggers."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Non-standard Excel (.xlsx) with top banner rows & 총액 instead of 단가
            xlsx_res = client.post(
                "/api/erp/import/preview",
                data={"docKind": "SO"},
                files={"file": ("custom_orders.xlsx", _build_custom_xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )
            assert xlsx_res.status_code == 200, xlsx_res.text
            xp = xlsx_res.json()
            assert xp["detectedFormat"] == "Excel (.xlsx)"
            assert len(xp["rows"]) == 2  # banner rows & '합계' row skipped
            r0, r1 = xp["rows"]
            assert r0["partnerCode"] == "CUS-001"
            assert r0["itemCode"] == "PRD-CTRL-01"
            assert r0["unitPrice"] == 480000.0  # derived 2,400,000 / 5
            assert r0["dueDate"] == "2026-12-29"
            assert r0["status"] == "READY"
            assert r1["isNewPartner"] is True
            assert r1["isNewItem"] is True
            assert r1["unitPrice"] == 550000.0  # derived 5,500,000 / 10
            assert xp["summary"]["newPartnersCount"] == 1
            assert xp["summary"]["newItemsCount"] == 1

            # 2) Word (.docx) with paragraph customer/date metadata + table without partner column
            docx_res = client.post(
                "/api/erp/import/preview",
                data={"docKind": "SO"},
                files={"file": ("order_form.docx", _build_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            )
            assert docx_res.status_code == 200, docx_res.text
            dp = docx_res.json()
            assert dp["detectedFormat"] == "Word (.docx)"
            assert len(dp["rows"]) == 1
            assert dp["rows"][0]["partnerName"] == "(주)미래로봇"
            assert dp["rows"][0]["dueDate"] == "2026-12-30"
            assert dp["rows"][0]["qty"] == 8.0
            assert dp["rows"][0]["unitPrice"] == 480000.0

            # 3) Hangul (.hwpx) Purchase Order XML table
            hwpx_res = client.post(
                "/api/erp/import/preview",
                data={"docKind": "PO"},
                files={"file": ("po_request.hwpx", _build_hwpx_bytes(), "application/octet-stream")},
            )
            assert hwpx_res.status_code == 200, hwpx_res.text
            hp = hwpx_res.json()
            assert hp["detectedFormat"] == "한글 (.hwpx)"
            assert len(hp["rows"]) == 1
            assert hp["rows"][0]["partnerCode"] == "SUP-001"
            assert hp["rows"][0]["itemCode"] == "RAW-MCU-03"
            assert hp["rows"][0]["qty"] == 40.0
            assert hp["rows"][0]["status"] == "READY"

            # Commit HWPX PO rows -> creates ErpPurchaseOrder
            po_commit = client.post(
                "/api/erp/import/commit",
                json={"docKind": "PO", "autoCreateMissing": True, "allowIncompleteWarnings": True, "rows": hp["rows"]},
            )
            assert po_commit.status_code == 200, po_commit.text
            assert po_commit.json()["createdCount"] == 1
            assert po_commit.json()["createdDocs"][0]["docNo"].startswith("PO-")

            # 4) CP949 CSV with broken row (qty=0, empty partner) + 2 grouped lines (0 unitPrice, blank dueDate)
            csv_text = (
                "거래처,제품명,주문수량,단가,납기일자\n"
                ",불량품목,0,10000,2026-12-30\n"
                "(주)그린메카닉스,전용 제어기 GM-100,10,0,\n"
                "(주)그린메카닉스,전용 센서 GM-S2,20,25000,\n"
            )
            csv_res = client.post(
                "/api/erp/import/preview",
                data={"docKind": "SO"},
                files={"file": ("cp949_orders.csv", csv_text.encode("cp949"), "text/csv")},
            )
            assert csv_res.status_code == 200, csv_res.text
            cp = csv_res.json()
            assert cp["summary"]["errorCount"] == 1
            assert cp["summary"]["warningCount"] == 2
            assert cp["rows"][0]["status"] == "ERROR"
            assert cp["rows"][1]["status"] == "WARNING"

            # Commit CP949 rows -> row 0 skipped, new partner deduplicated (created once), grouped into 1 SO
            so_commit = client.post(
                "/api/erp/import/commit",
                json={"docKind": "SO", "autoCreateMissing": True, "allowIncompleteWarnings": True, "rows": cp["rows"]},
            )
            assert so_commit.status_code == 200, so_commit.text
            sc = so_commit.json()
            assert sc["createdCount"] == 1
            assert sc["createdDocs"][0]["lineCount"] == 2
            assert len(sc["skippedRows"]) == 1
            assert len(sc["autoCreatedPartners"]) == 1
            assert len(sc["autoCreatedItems"]) == 2

            # Verify incomplete imported records immediately appear in /api/erp/data-alerts
            alerts_res = client.get("/api/erp/data-alerts")
            assert alerts_res.status_code == 200
            titles = [a["title"] for a in alerts_res.json()["alerts"]]
            assert any("단가 0원 입력" in t and "그린메카닉스" in t for t in titles)
            assert any("납기일 미입력" in t and "그린메카닉스" in t for t in titles)
            assert any("사업자번호 미입력" in t and "그린메카닉스" in t for t in titles)
            assert any("표준원가 미입력" in t and "전용 제어기 GM-100" in t for t in titles)

            # 5) Sample CSV download works cleanly
            sample_res = client.get("/api/erp/import/sample-csv?docKind=QUOTE")
            assert sample_res.status_code == 200
            assert "고객사" in sample_res.content.decode("utf-8-sig")
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
