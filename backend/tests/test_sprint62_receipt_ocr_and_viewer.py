"""Sprint 6-2 E2E Tests: Mobile Camera Receipt Capture, Hybrid Vision/Local OCR, Storage RBAC & Split Viewer."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00"
    b"\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _login(client: TestClient, email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200


class _DummyResp:
    def __init__(self, payload: dict):
        self._payload = payload
        self.status_code = 200
        self.text = json.dumps(payload, ensure_ascii=False)

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


def test_sprint62_receipt_ocr_vision_fallback_viewer_and_rbac_e2e(monkeypatch, tmp_path):
    """Verify Vision LLM extraction, local OCR fallback, missing-field guard, file preview RBAC & TxLedger posting."""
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
                        "email": "ocr_usera@test.local",
                        "name": "최대리",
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
                        "email": "ocr_userb@test.local",
                        "name": "한과장",
                        "role": "경리담당",
                        "accessLevel": "USER",
                        "permissions": ["dashboard", "payroll_view"],
                        "password": "Password123!",
                    },
                ).status_code
                == 200
            )

            # 1. Local OCR / regex fallback (no AI key configured)
            client.post("/api/auth/logout")
            _login(client, "ocr_usera@test.local", "Password123!")

            hint_txt = (
                "가맹점명: GS칼텍스 판교점\n"
                "사업자번호: 214-81-54321\n"
                "거래일시: 2026-12-14 14:22\n"
                "승인번호: 77665544\n"
                "카드번호: 4518-****-****-3344\n"
                "합계금액: 55,000\n"
            )
            scan1 = client.post(
                "/api/expenses/receipts/scan",
                files=[("files", ("camera_fuel.png", _TINY_PNG, "image/png"))],
                data={"cardKind": "VEHICLE", "cardLast4": "3344", "ocrTextHint": hint_txt},
            )
            assert scan1.status_code == 200
            s1_data = scan1.json()
            assert s1_data["batch"]["sourceKind"] == "CAMERA_OCR"
            it1 = s1_data["batch"]["items"][0]
            assert it1["vendor"] == "GS칼텍스 판교점"
            assert it1["bizNo"] == "214-81-54321"
            assert it1["claimDate"] == "2026-12-14"
            assert it1["approvalNo"] == "77665544"
            assert it1["supplyAmt"] == 50000
            assert it1["vatAmt"] == 5000
            assert it1["deduct"] == "N"  # 차량유지비 불공제 기본 가드
            assert it1["missingFields"] == []
            rec1_id = it1["receiptId"]

            # Owner can view uploaded receipt file; User B gets 403
            file_ok = client.get(f"/api/expenses/receipts/{rec1_id}/file")
            assert file_ok.status_code == 200
            assert file_ok.content.startswith(b"\x89PNG")

            # 2. Blank image without hint -> missingFields highlighted -> commit fails until edited
            scan_blank = client.post(
                "/api/expenses/receipts/scan",
                files=[("files", ("IMG_0001.png", _TINY_PNG, "image/png"))],
                data={"cardKind": "PERSONAL_CARD"},
            )
            assert scan_blank.status_code == 200
            blank_batch = scan_blank.json()["batch"]
            blank_it = blank_batch["items"][0]
            assert blank_it["needsReview"] is True
            assert "vendor" in blank_it["missingFields"]
            assert "supplyAmt" in blank_it["missingFields"]

            bad_commit = client.post(
                f"/api/expenses/batches/{blank_batch['id']}/commit",
                json={"items": [blank_it]},
            )
            assert bad_commit.status_code == 400

            # Inline edit missing fields & commit -> attaches existing receiptId & becomes claim
            blank_it["vendor"] = "김밥천국 역삼점"
            blank_it["supplyAmt"] = 10000
            blank_it["vatAmt"] = 1000
            good_commit = client.post(
                f"/api/expenses/batches/{blank_batch['id']}/commit",
                json={"items": [blank_it]},
            )
            assert good_commit.status_code == 200
            cdata = good_commit.json()
            assert cdata["createdCount"] == 1
            assert cdata["claims"][0]["receiptId"] == blank_it["receiptId"]
            assert cdata["claims"][0]["receiptPreviewUrl"] == blank_it["previewUrl"]

            # Claims list exposes receiptPreviewUrl for User A
            claims_ua = client.get("/api/payroll/expenses").json()["claims"]
            assert any(c["id"] == cdata["claims"][0]["id"] and c["receiptPreviewUrl"] for c in claims_ua)

            # User B gets 403 reading or reparsing User A's receipt
            client.post("/api/auth/logout")
            _login(client, "ocr_userb@test.local", "Password123!")
            assert client.get(f"/api/expenses/receipts/{rec1_id}/file").status_code == 403
            assert (
                client.post(f"/api/expenses/receipts/{rec1_id}/reparse", json={"ocrTextHint": "tamper"}).status_code
                == 403
            )

            # 3. Configure Gemini API key as Admin & verify Vision LLM primary extraction + 1:1 TxLedger approval
            client.post("/api/auth/logout")
            _login(client, "admin@jeolsemiein.local", "jeolsemiein2026!")

            assert (
                client.put(
                    "/api/settings/ai",
                    json={
                        "provider": "gemini",
                        "model": "gemini-2.5-flash",
                        "keys": {"gemini": "test-vision-key-xyz"},
                    },
                ).status_code
                == 200
            )

            async def _fake_vision_post(self, url, **kwargs):
                _ = (self, url, kwargs)
                return _DummyResp(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "text": json.dumps(
                                                {
                                                    "vendor": "스타벅스 역삼점",
                                                    "bizNo": "123-45-67890",
                                                    "claimDate": "2026-12-16",
                                                    "claimTime": "09:15",
                                                    "totalAmt": 13200,
                                                    "supplyAmt": 12000,
                                                    "vatAmt": 1200,
                                                    "approvalNo": "99112233",
                                                    "cardLast4": "5566",
                                                    "cardIssuer": "신한",
                                                    "description": "팀 회의 음료 결제",
                                                    "confidence": 0.96,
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

            monkeypatch.setattr(llm_router.httpx.AsyncClient, "post", _fake_vision_post)

            scan_vis = client.post(
                "/api/expenses/receipts/scan",
                files=[("files", ("starbucks_receipt.png", _TINY_PNG, "image/png"))],
                data={"cardKind": "CORP_CARD", "projectCode": "PRJ-V6"},
            )
            assert scan_vis.status_code == 200
            vbatch = scan_vis.json()["batch"]
            vit = vbatch["items"][0]
            assert vit["ocrEngine"].startswith("VISION:Gemini")
            assert vit["vendor"] == "스타벅스 역삼점"
            assert vit["bizNo"] == "123-45-67890"
            assert vit["supplyAmt"] == 12000
            assert vit["vatAmt"] == 1200
            assert vit["approvalNo"] == "99112233"
            assert vit["needsReview"] is False

            before_ledger = len(client.get("/api/bootstrap").json()["ledgerRows"])
            vcommit = client.post(
                f"/api/expenses/batches/{vbatch['id']}/commit",
                json={"items": [vit], "autoApprove": True},
            )
            assert vcommit.status_code == 200
            vcdata = vcommit.json()
            assert vcdata["createdCount"] == 1
            assert len(vcdata["ledgerRows"]) == 1
            assert len(client.get("/api/bootstrap").json()["ledgerRows"]) == before_ledger + 1

            # Re-scanning same approvalNo/date/amount flags duplicate automatically
            scan_dup = client.post(
                "/api/expenses/receipts/scan",
                files=[("files", ("starbucks_dup.png", _TINY_PNG, "image/png"))],
                data={"cardKind": "CORP_CARD"},
            )
            assert scan_dup.status_code == 200
            assert scan_dup.json()["batch"]["duplicateRows"] == 1
            assert scan_dup.json()["batch"]["items"][0]["isDuplicate"] is True
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()
