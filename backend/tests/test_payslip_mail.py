"""급여명세서 이메일 발송 설정·모의 발송·이력 테스트."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")


def test_payslip_mail_config_simulate_and_logs(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            client.post("/api/auth/logout")
            assert client.post("/api/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]}).status_code == 200

            # 처음에는 임시 기본값(모의 발송)
            cfg = client.get("/api/payroll/payslip-mail/config").json()["config"]
            assert cfg["mode"] == "SIMULATE" and cfg["isDefault"] is True and cfg["hasPassword"] is False

            # 직원 데이터에 부서명이 실려 온다
            emps = client.get("/api/bootstrap").json()["employees"]
            assert "deptName" in emps[0]
            emp = emps[0]

            html = "<div>급여명세서</div>"
            res = client.post(
                "/api/payroll/payslips/email",
                json={"periodYm": "2026-12", "items": [
                    {"empId": emp["id"], "toEmail": "staff@example.com", "html": html},
                    {"empId": emp["id"], "toEmail": "not-an-email", "html": html},
                ]},
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["mode"] == "SIMULATE" and body["simulatedCount"] == 1 and body["failedCount"] == 1

            logs = client.get("/api/payroll/payslips/email-logs", params={"periodYm": "2026-12", "empId": emp["id"]}).json()["logs"]
            assert {l["state"] for l in logs} == {"SIMULATED", "FAILED"}

            # SMTP 전환은 서버·보내는 사람이 있어야 하고, 비밀번호는 응답에 나오지 않는다
            bad = client.put("/api/payroll/payslip-mail/config", json={"mode": "SMTP", "smtpHost": "", "senderEmail": ""})
            assert bad.status_code == 400
            ok = client.put(
                "/api/payroll/payslip-mail/config",
                json={"mode": "SIMULATE", "smtpHost": "smtp.example.com", "smtpPort": 465, "security": "SSL",
                      "username": "payroll", "password": "secret-pw", "senderEmail": "payroll@example.com"},
            )
            assert ok.status_code == 200
            saved = ok.json()["config"]
            assert saved["hasPassword"] is True and "password" not in saved and saved["isDefault"] is False
            # 비밀번호를 비워 저장하면 기존 비밀번호 유지
            again = client.put(
                "/api/payroll/payslip-mail/config",
                json={"mode": "SIMULATE", "smtpHost": "smtp.example.com", "smtpPort": 465, "security": "SSL", "senderEmail": "payroll@example.com"},
            ).json()["config"]
            assert again["hasPassword"] is True
    finally:
        get_settings.cache_clear()
