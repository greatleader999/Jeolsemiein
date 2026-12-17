"""Sprint 6-3 E2E Tests: 2-Track Digital & Scanned PDF Statement Parser, Row Splitting, Storage RBAC & Multi-Claim Linking."""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


def _build_digital_text_pdf(pages_lines: list[list[str]]) -> bytes:
    """Create a real multi-page PDF with extractable Helvetica text lines."""
    writer = PdfWriter()
    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)

    for lines in pages_lines:
        page = writer.add_blank_page(width=595, height=842)
        resources = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        page[NameObject("/Resources")] = resources
        ops = ["BT", "/F1 11 Tf", "40 780 Td"]
        for i, ln in enumerate(lines):
            safe = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            if i > 0:
                ops.append("0 -18 Td")
            ops.append(f"({safe}) Tj")
        ops.append("ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1", errors="replace"))
        page[NameObject("/Contents")] = writer._add_object(stream)

    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _build_blank_scanned_pdf(page_count: int = 2) -> bytes:
    """Create a multi-page PDF with zero text layer (simulating a scanner PDF)."""
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=595, height=842)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


class _DummyVisionPdfResp:
    def __init__(self, payload: dict):
        self._payload = payload
        self.status_code = 200
        self.text = json.dumps(payload, ensure_ascii=False)

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


def test_sprint63_pdf_two_track_split_multi_claim_links_and_rbac_e2e(monkeypatch, tmp_path):
    """Verify Track A digital PDF parsing, Track B scanned PDF Vision + offline fallback, row splitting & multi-claim PDF links."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    monkeypatch.setenv("JEOLSEMIEIN_RECEIPT_DIR", str(tmp_path / "receipts"))
    from app.config import get_settings
    from app.database import get_engine
    from app.services import llm_router

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            # Create User A and User B
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "pdf_usera@test.local",
                        "name": "정대리",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "workflow_use", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/auth/users",
                    json={
                        "email": "pdf_userb@test.local",
                        "name": "강과장",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # Seed TxLedger row to verify cross-dedup from Track A PDF
            assert (
                client.post(
                    "/api/ledger",
                    json={
                        "date": "2026-12-10",
                        "evidence": "법인카드",
                        "type": "비용",
                        "vendor": "GS-CALTEX",
                        "desc": "기존 원장 중복건",
                        "supply": 50000,
                        "vat": 5000,
                        "acct": "차량유지비",
                        "deduct": "N",
                    },
                ).status_code
                == 200
            )

            # Switch to User A and upload real 2-page digital PDF (Track A)
            client.post("/api/auth/logout")
            _login(client, "pdf_usera@test.local", "Password123!")

            digital_pdf = _build_digital_text_pdf(
                [
                    [
                        "SHINHAN CORPORATE CARD STATEMENT",
                        "2026-12-10 GS-CALTEX 55,000 APP1001 ****-1122",
                        "2026-12-11 STARBUCKS GANGNAM 110,000 APP1002 ****-1122",
                    ],
                    [
                        "2026-12-12 KORAIL KTX-SEOUL 66,000 APP1003 ****-1122",
                        "합계 231,000",
                    ],
                ]
            )
            res_a = client.post(
                "/api/expenses/pdf/scan",
                files={"file": ("shinhan_dec_statement.pdf", digital_pdf, "application/pdf")},
                data={"cardKind": "PERSONAL_CARD", "cardLast4": "1122", "projectCode": "PRJ-PDF"},
            )
            assert res_a.status_code == 200
            da = res_a.json()
            assert da["track"] == "TRACK_A_PDF_TEXT"
            assert da["pageCount"] == 2
            batch_a = da["batch"]
            assert batch_a["sourceKind"] == "SCAN_PDF"
            assert batch_a["cardIssuer"] == "신한"
            assert batch_a["parsedRows"] == 3
            assert batch_a["duplicateRows"] == 1
            assert batch_a["items"][0]["isDuplicate"] is True
            assert batch_a["items"][1]["pageNo"] == 1
            assert batch_a["items"][2]["pageNo"] == 2
            assert batch_a["items"][1]["previewMime"] == "application/pdf"
            rec_pdf_id = da["receiptId"]

            # Owner can stream PDF; User B receives 403
            pdf_dl = client.get(f"/api/expenses/receipts/{rec_pdf_id}/file")
            assert pdf_dl.status_code == 200
            assert pdf_dl.headers["content-type"].startswith("application/pdf")
            assert pdf_dl.content.startswith(b"%PDF-")

            # Split row #1 (STARBUCKS GANGNAM 110,000) into 77,000 company + 33,000 personal (excluded)
            split_res = client.post(
                f"/api/expenses/batches/{batch_a['id']}/split-row",
                json={
                    "rowIndex": 1,
                    "splitTotalKrw": 33000,
                    "splitLabel": "개인음료 분리",
                    "excludeSplitRow": True,
                },
            )
            assert split_res.status_code == 200
            sbatch = split_res.json()["batch"]
            assert sbatch["parsedRows"] == 4
            main_row = sbatch["items"][1]
            child_row = sbatch["items"][2]
            assert (main_row["supplyAmt"] + main_row["vatAmt"]) == 77000
            assert (child_row["supplyAmt"] + child_row["vatAmt"]) == 33000
            assert child_row["selected"] is False
            assert child_row["deduct"] == "N"
            assert "[개인음료 분리]" in child_row["description"]

            # Save draft (PUT) then commit selected rows (rows 1 & 3: 77,000 + 66,000) -> 2 claims, 1 dup skipped
            put_res = client.put(
                f"/api/expenses/batches/{sbatch['id']}",
                json={"items": sbatch["items"]},
            )
            assert put_res.status_code == 200

            commit_res = client.post(
                f"/api/expenses/batches/{sbatch['id']}/commit",
                json={"items": sbatch["items"]},
            )
            assert commit_res.status_code == 200
            cdata = commit_res.json()
            assert cdata["createdCount"] == 2
            assert cdata["skippedDuplicates"] == 1
            # Both claims must preserve valid PDF receipt preview URLs cleanly
            assert cdata["claims"][0]["receiptPreviewUrl"].startswith("/api/expenses/receipts/")
            assert cdata["claims"][1]["receiptPreviewUrl"].startswith("/api/expenses/receipts/")
            assert cdata["claims"][0]["receiptId"] != cdata["claims"][1]["receiptId"]

            # Verify claims API lists both with receiptMimeType == application/pdf
            claims_ua = client.get("/api/payroll/expenses").json()["claims"]
            pdf_claims = [c for c in claims_ua if c["batchId"] == sbatch["id"]]
            assert len(pdf_claims) == 2
            assert all(c["receiptMimeType"] == "application/pdf" and c["receiptPreviewUrl"] for c in pdf_claims)

            # Track B offline scanned blank PDF without AI key -> per-page manual reviewable placeholders
            blank_pdf = _build_blank_scanned_pdf(page_count=2)
            res_blank = client.post(
                "/api/expenses/pdf/scan",
                files={"file": ("multifunction_scan.pdf", blank_pdf, "application/pdf")},
                data={"cardKind": "CORP_CARD"},
            )
            assert res_blank.status_code == 200
            db_res = res_blank.json()
            assert db_res["track"] == "TRACK_B_PDF_SCAN"
            assert len(db_res["batch"]["items"]) == 2
            assert db_res["batch"]["items"][0]["ocrEngine"] == "PDF_SCAN_MANUAL_FALLBACK"
            assert db_res["batch"]["items"][0]["needsReview"] is True

            # User B RBAC check: 403 on User A's PDF file & split-row
            client.post("/api/auth/logout")
            _login(client, "pdf_userb@test.local", "Password123!")
            assert client.get(f"/api/expenses/receipts/{rec_pdf_id}/file").status_code == 403
            assert (
                client.post(
                    f"/api/expenses/batches/{db_res['batch']['id']}/split-row",
                    json={"rowIndex": 0, "splitTotalKrw": 1000},
                ).status_code
                == 403
            )

            # Admin configures Gemini & uploads scanned blank PDF -> Track B Vision LLM extracts multi-row Korean statement & posts 1:1 to TxLedger
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")
            assert (
                client.put(
                    "/api/settings/ai",
                    json={
                        "provider": "gemini",
                        "model": "gemini-2.5-flash",
                        "keys": {"gemini": "test-pdf-vision-key"},
                    },
                ).status_code
                == 200
            )

            async def _fake_pdf_vision_post(self, url, **kwargs):
                _ = (self, url, kwargs)
                return _DummyVisionPdfResp(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "text": json.dumps(
                                                {
                                                    "cardIssuer": "현대",
                                                    "rows": [
                                                        {
                                                            "pageNo": 1,
                                                            "claimDate": "2026-12-15",
                                                            "vendor": "엔젤리너스 판교점",
                                                            "bizNo": "111-22-33333",
                                                            "totalAmt": 22000,
                                                            "supplyAmt": 20000,
                                                            "vatAmt": 2000,
                                                            "approvalNo": "HD900111",
                                                            "cardLast4": "8899",
                                                            "description": "고객 미팅 커피",
                                                            "confidence": 0.94,
                                                        },
                                                        {
                                                            "pageNo": 2,
                                                            "claimDate": "2026-12-16",
                                                            "vendor": "신라스테이 동탄",
                                                            "bizNo": "222-33-44444",
                                                            "totalAmt": 165000,
                                                            "supplyAmt": 150000,
                                                            "vatAmt": 15000,
                                                            "approvalNo": "HD900222",
                                                            "cardLast4": "8899",
                                                            "description": "출장 숙박비",
                                                            "confidence": 0.95,
                                                        },
                                                    ],
                                                },
                                                ensure_ascii=False,
                                            )
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                )

            monkeypatch.setattr(llm_router.httpx.AsyncClient, "post", _fake_pdf_vision_post)
            vis_pdf_res = client.post(
                "/api/expenses/pdf/scan",
                files={"file": ("hyundai_scan.pdf", blank_pdf, "application/pdf")},
                data={"cardKind": "CORP_CARD"},
            )
            assert vis_pdf_res.status_code == 200
            vp = vis_pdf_res.json()
            assert vp["track"] == "TRACK_B_PDF_SCAN"
            assert vp["batch"]["cardIssuer"] == "현대"
            assert vp["batch"]["parsedRows"] == 2
            assert vp["batch"]["items"][0]["ocrEngine"].startswith("PDF_VISION:Gemini")

            before_ledger = len(client.get("/api/bootstrap").json()["ledgerRows"])
            apv_commit = client.post(
                f"/api/expenses/batches/{vp['batch']['id']}/commit",
                json={"items": vp["batch"]["items"], "autoApprove": True},
            )
            assert apv_commit.status_code == 200
            assert len(apv_commit.json()["ledgerRows"]) == 2
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == before_ledger + 2
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
