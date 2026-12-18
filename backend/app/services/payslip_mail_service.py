"""급여명세서 이메일 발송.

발송 설정은 config_company 에 저장한다. 처음에는 모의 발송(SIMULATE) 모드로 기본값이 채워져 있어
SMTP 계정을 등록하지 않아도 화면 흐름과 발송 이력을 확인할 수 있다. 관리자가 SMTP 서버·계정을 등록하고
발송 방식을 SMTP 로 바꾸면 실제로 메일을 보낸다. 비밀번호는 응답에 돌려주지 않는다.
"""

from __future__ import annotations

import re
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import CompanyConfig, ErpPayslipMailLog, MasterEmployee, User

_PREFIX = "payslip_mail_"
_DEFAULTS: dict[str, str] = {
    "mode": "SIMULATE",  # SIMULATE: 실제 발송 없이 이력만 남김, SMTP: 등록한 서버로 발송
    "smtp_host": "smtp.gmail.com",
    "smtp_port": "587",
    "security": "STARTTLS",  # STARTTLS | SSL | NONE
    "username": "",
    "password": "",
    "sender_name": "",
    "sender_email": "payroll@jeolsemiein.local",
    "reply_to": "",
    "subject_template": "[{company}] {year}년 {month}월분 급여명세서 ({name})",
    "body_intro": "이번 달 급여명세서를 보내드립니다. 내용에 문의가 있으면 인사·급여 담당자에게 연락해 주세요.",
}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_ITEMS = 200
MAX_HTML_BYTES = 200_000


def _company_name(db: Session) -> str:
    row = db.query(CompanyConfig).filter(CompanyConfig.key == "company_name").first()
    return (row.value if row else "") or "절세미인"


def _raw_config(db: Session) -> dict[str, str]:
    cfg = dict(_DEFAULTS)
    for row in db.query(CompanyConfig).filter(CompanyConfig.key.like(f"{_PREFIX}%")).all():
        cfg[row.key[len(_PREFIX):]] = row.value or ""
    if not cfg.get("sender_name"):
        cfg["sender_name"] = _company_name(db)
    return cfg


def get_mail_config(db: Session) -> dict[str, Any]:
    cfg = _raw_config(db)
    ready = cfg["mode"] == "SMTP" and bool(cfg["smtp_host"]) and bool(_EMAIL_RE.match(cfg["sender_email"] or ""))
    return {
        "mode": cfg["mode"],
        "smtpHost": cfg["smtp_host"],
        "smtpPort": int(cfg["smtp_port"] or 587),
        "security": cfg["security"],
        "username": cfg["username"],
        "hasPassword": bool(cfg["password"]),
        "senderName": cfg["sender_name"],
        "senderEmail": cfg["sender_email"],
        "replyTo": cfg["reply_to"],
        "subjectTemplate": cfg["subject_template"],
        "bodyIntro": cfg["body_intro"],
        "isDefault": not db.query(CompanyConfig).filter(CompanyConfig.key == f"{_PREFIX}mode").first(),
        "smtpReady": ready,
    }


def save_mail_config(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    mode = str(payload.get("mode") or "SIMULATE").strip().upper()
    if mode not in {"SIMULATE", "SMTP"}:
        raise ValueError("발송 방식은 SIMULATE 또는 SMTP 여야 합니다.")
    security = str(payload.get("security") or "STARTTLS").strip().upper()
    if security not in {"STARTTLS", "SSL", "NONE"}:
        raise ValueError("보안 연결은 STARTTLS, SSL, NONE 중 하나여야 합니다.")
    try:
        port = int(payload.get("smtpPort") or 587)
    except (TypeError, ValueError) as exc:
        raise ValueError("SMTP 포트는 숫자여야 합니다.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("SMTP 포트는 1~65535 사이여야 합니다.")
    sender_email = str(payload.get("senderEmail") or "").strip()
    if sender_email and not _EMAIL_RE.match(sender_email):
        raise ValueError("보내는 사람 이메일 형식이 올바르지 않습니다.")
    reply_to = str(payload.get("replyTo") or "").strip()
    if reply_to and not _EMAIL_RE.match(reply_to):
        raise ValueError("회신 주소 형식이 올바르지 않습니다.")
    host = str(payload.get("smtpHost") or "").strip()
    if mode == "SMTP" and (not host or not sender_email):
        raise ValueError("SMTP 발송을 쓰려면 SMTP 서버와 보내는 사람 이메일을 입력하세요.")

    values = {
        "mode": mode,
        "smtp_host": host[:200],
        "smtp_port": str(port),
        "security": security,
        "username": str(payload.get("username") or "").strip()[:200],
        "sender_name": str(payload.get("senderName") or "").strip()[:120],
        "sender_email": sender_email[:200],
        "reply_to": reply_to[:200],
        "subject_template": (str(payload.get("subjectTemplate") or "").strip() or _DEFAULTS["subject_template"])[:200],
        "body_intro": str(payload.get("bodyIntro") or "").strip()[:1000],
    }
    pw = payload.get("password")
    if pw is not None and str(pw) != "":
        values["password"] = str(pw)[:300]
    if bool(payload.get("clearPassword")):
        values["password"] = ""
    for k, v in values.items():
        key = f"{_PREFIX}{k}"
        row = db.query(CompanyConfig).filter(CompanyConfig.key == key).first()
        if row is None:
            db.add(CompanyConfig(key=key, value=v, description="급여명세서 이메일 발송 설정"))
        else:
            row.value = v
    db.commit()
    return get_mail_config(db)


def _subject(cfg: dict[str, str], company: str, period_ym: str, name: str) -> str:
    year, month = (period_ym.split("-") + ["", ""])[:2]
    tmpl = cfg.get("subject_template") or _DEFAULTS["subject_template"]
    try:
        return tmpl.format(company=company, year=year, month=str(int(month)) if month.isdigit() else month, name=name)[:250]
    except (KeyError, IndexError, ValueError):
        return f"[{company}] {period_ym} 급여명세서 ({name})"[:250]


def _wrap_html(cfg: dict[str, str], inner: str) -> str:
    intro = (cfg.get("body_intro") or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        '<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"></head>'
        '<body style="margin:0;padding:24px;background:#ffffff;color:#111111;font-family:\'Malgun Gothic\',\'Apple SD Gothic Neo\',sans-serif;">'
        + (f'<p style="font-size:13px;margin:0 0 16px;">{intro}</p>' if intro else "")
        + inner
        + "</body></html>"
    )


def _open_smtp(cfg: dict[str, str]) -> smtplib.SMTP:
    host = cfg["smtp_host"]
    port = int(cfg["smtp_port"] or 587)
    ctx = ssl.create_default_context()
    if cfg["security"] == "SSL":
        server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
        server.ehlo()
        if cfg["security"] == "STARTTLS":
            server.starttls(context=ctx)
            server.ehlo()
    if cfg["username"]:
        server.login(cfg["username"], cfg["password"])
    return server


def send_payslip_emails(db: Session, period_ym: str, items: list[dict[str, Any]], actor: User) -> dict[str, Any]:
    ym = str(period_ym or "").strip()[:7]
    if not re.match(r"^\d{4}-\d{2}$", ym):
        raise ValueError("급여 귀속월은 YYYY-MM 형식이어야 합니다.")
    if not items:
        raise ValueError("발송할 급여명세서가 없습니다.")
    if len(items) > MAX_ITEMS:
        raise ValueError(f"한 번에 {MAX_ITEMS}명까지 발송할 수 있습니다.")

    cfg = _raw_config(db)
    company = _company_name(db)
    use_smtp = cfg["mode"] == "SMTP" and bool(cfg["smtp_host"])
    server: smtplib.SMTP | None = None
    connect_error = ""
    if use_smtp:
        try:
            server = _open_smtp(cfg)
        except (OSError, smtplib.SMTPException) as exc:
            connect_error = f"SMTP 연결 실패: {type(exc).__name__}: {exc}"[:480]

    results: list[dict[str, Any]] = []
    try:
        for it in items:
            emp_id = str(it.get("empId") or "").strip().upper()
            emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
            name = emp.name if emp else str(it.get("empName") or emp_id)
            to_email = str(it.get("toEmail") or (emp.email if emp else "") or "").strip()
            html = str(it.get("html") or "")
            subject = _subject(cfg, company, ym, name)
            state, error = "SIMULATED", ""
            if emp is None:
                state, error = "FAILED", "직원을 찾을 수 없습니다."
            elif not _EMAIL_RE.match(to_email):
                state, error = "FAILED", "받는 사람 이메일이 없거나 형식이 올바르지 않습니다."
            elif not html or len(html.encode("utf-8")) > MAX_HTML_BYTES:
                state, error = "FAILED", "명세서 내용이 비었거나 너무 큽니다."
            elif use_smtp:
                if server is None:
                    state, error = "FAILED", connect_error
                else:
                    msg = EmailMessage()
                    msg["Subject"] = subject
                    msg["From"] = formataddr((cfg["sender_name"] or company, cfg["sender_email"]))
                    msg["To"] = to_email
                    if cfg["reply_to"]:
                        msg["Reply-To"] = cfg["reply_to"]
                    msg.set_content(f"{name}님의 {ym} 급여명세서입니다. HTML 메일을 볼 수 있는 프로그램에서 확인해 주세요.")
                    msg.add_alternative(_wrap_html(cfg, html), subtype="html")
                    try:
                        server.send_message(msg)
                        state = "SENT"
                    except (OSError, smtplib.SMTPException) as exc:
                        state, error = "FAILED", f"{type(exc).__name__}: {exc}"[:480]
            log = ErpPayslipMailLog(
                id=str(uuid4()),
                period_ym=ym,
                emp_id=emp_id,
                emp_name=name,
                to_email=to_email[:255],
                subject=subject,
                state=state,
                error=error,
                sent_by=actor.email,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log)
            results.append({"empId": emp_id, "empName": name, "toEmail": to_email, "state": state, "error": error})
    finally:
        if server is not None:
            try:
                server.quit()
            except (OSError, smtplib.SMTPException):
                pass
    db.commit()
    return {
        "mode": "SMTP" if use_smtp else "SIMULATE",
        "sentCount": sum(1 for r in results if r["state"] == "SENT"),
        "simulatedCount": sum(1 for r in results if r["state"] == "SIMULATED"),
        "failedCount": sum(1 for r in results if r["state"] == "FAILED"),
        "results": results,
    }


def list_mail_logs(db: Session, period_ym: str = "", emp_id: str = "", limit: int = 50) -> dict[str, Any]:
    q = db.query(ErpPayslipMailLog)
    if period_ym:
        q = q.filter(ErpPayslipMailLog.period_ym == period_ym[:7])
    if emp_id:
        q = q.filter(ErpPayslipMailLog.emp_id == emp_id.strip().upper())
    rows = q.order_by(ErpPayslipMailLog.created_at.desc()).limit(max(1, min(200, limit))).all()
    return {
        "logs": [
            {
                "id": r.id,
                "periodYm": r.period_ym,
                "empId": r.emp_id,
                "empName": r.emp_name,
                "toEmail": r.to_email,
                "subject": r.subject,
                "state": r.state,
                "error": r.error,
                "sentBy": r.sent_by,
                "createdAt": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ]
    }
