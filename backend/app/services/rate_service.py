"""Statutory tax and 4-insurance rate versioning and approval workflow."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import ConfigTaxRate


def prev_day(date_str: str) -> str:
    dt = date.fromisoformat(date_str[:10]) - timedelta(days=1)
    return dt.isoformat()


def serialize_rate(r: ConfigTaxRate) -> dict[str, Any]:
    if r.status == "DRAFT":
        return {
            "id": r.rule_id,
            "key": r.rule_key,
            "cat": r.category,
            "oldVal": r.old_display,
            "newVal": r.rate_display,
            "effFrom": r.effective_from,
            "basis": r.legal_basis,
            "checkStatus": r.check_status,
            "rateValue": r.rate_value,
        }
    return {
        "id": r.rule_id,
        "key": r.rule_key,
        "cat": r.category,
        "period": f"{r.effective_from} ~ {r.effective_to}",
        "effFrom": r.effective_from,
        "effTo": r.effective_to,
        "val": r.rate_display,
        "basis": r.legal_basis,
        "rateValue": r.rate_value,
    }


def add_active_rate(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    rule_id = str(payload["id"]).strip()
    cat = str(payload["cat"]).strip()
    eff_from = str(payload["effFrom"])[:10]
    key = rule_id.split("_")[0].upper()
    val_str = str(payload["val"]).strip()
    rate_val = float(payload.get("rateValue") or 0.0)
    if rate_val <= 0.0:
        m = re.search(r"([\d.]+)\s*%", val_str)
        if m:
            rate_val = float(m.group(1)) / 100.0
    row = ConfigTaxRate(
        rule_id=rule_id,
        rule_key=key,
        category=cat,
        effective_from=eff_from,
        effective_to="9999-12-31",
        rate_display=val_str,
        old_display="",
        rate_value=rate_val,
        legal_basis=str(payload["basis"]).strip(),
        check_status="직접 등록",
        status="ACTIVE",
        approved_by=str(payload.get("actor") or "admin"),
        approved_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_rate(row)


def approve_draft_rate(db: Session, rule_id: str, actor_email: str) -> dict[str, Any] | None:
    draft = db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == rule_id, ConfigTaxRate.status == "DRAFT").first()
    if not draft:
        return None
    close_date = prev_day(draft.effective_from)
    existing_active = (
        db.query(ConfigTaxRate)
        .filter(
            ConfigTaxRate.status == "ACTIVE",
            ConfigTaxRate.rule_key == draft.rule_key,
            ConfigTaxRate.effective_to == "9999-12-31",
        )
        .all()
    )
    for row in existing_active:
        row.effective_to = close_date

    draft.status = "ACTIVE"
    draft.approved_by = actor_email
    draft.approved_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    db.refresh(draft)
    return {"approved": serialize_rate(draft), "closedDate": close_date}
