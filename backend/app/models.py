"""SQLAlchemy ORM models for Jeolsemiein ERP (PostgreSQL)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False, default="대표자")
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="사내")
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    avatar_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#0F766E")
    avatar_icon: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    avatar_img: Mapped[str] = mapped_column(Text, nullable=False, default="")
    google_sub: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    access_level: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    permissions_json: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompanyConfig(Base):
    __tablename__ = "config_company"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TxLedger(Base):
    __tablename__ = "tx_ledger"

    tx_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tx_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False, default="법인카드")
    tx_type: Mapped[str] = mapped_column(String(32), nullable=False, default="비용", index=True)
    vendor: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    supply_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vat_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    account_code: Mapped[str] = mapped_column(String(80), nullable=False, default="미분류")
    vat_deductible: Mapped[str] = mapped_column(String(1), nullable=False, default="Y")
    ai_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confirmed: Mapped[str] = mapped_column(String(1), nullable=False, default="N")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MasterEmployee(Base):
    """Master employee record. Never collects or stores resident registration numbers."""

    __tablename__ = "master_employees"

    emp_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    employment_type: Mapped[str] = mapped_column(String(32), nullable=False, default="일반 근로")
    raw_type: Mapped[str] = mapped_column(String(32), nullable=False, default="REGULAR")
    hire_date: Mapped[str] = mapped_column(String(10), nullable=False, default="2026-01-01")
    resign_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    is_youth: Mapped[str] = mapped_column(String(1), nullable=False, default="N")
    dependents_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    children_8_20_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    base_salary: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    non_tax_meal: Mapped[int] = mapped_column(BigInteger, nullable=False, default=200000)
    non_tax_car: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    non_tax_childcare: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    non_tax_research: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    custom_bonus: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")


class GrantMatched(Base):
    __tablename__ = "grants_matched"

    grant_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="BIZINFO")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    agency: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    deadline: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    fit_score: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    est_cash_benefit: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_treatment: Mapped[str] = mapped_column(String(64), nullable=False, default="익금산입 지원금")
    min_tax_exempt: Mapped[str] = mapped_column(String(1), nullable=False, default="N")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    apply_to_sim: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ConfigTaxRate(Base):
    __tablename__ = "config_tax_rates"

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rule_key: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    effective_from: Mapped[str] = mapped_column(String(10), nullable=False)
    effective_to: Mapped[str] = mapped_column(String(10), nullable=False, default="9999-12-31")
    rate_display: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    old_display: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    rate_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    legal_basis: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    check_status: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE", index=True)
    approved_by: Mapped[str] = mapped_column(String(255), nullable=False, default="system")
    approved_at: Mapped[str] = mapped_column(String(40), nullable=False, default="")


class AuthSecurityState(Base):
    """Tracks per-email login failures (5-attempt lockout) and Gmail password reset codes."""

    __tablename__ = "auth_security_state"

    email: Mapped[str] = mapped_column(String(255), primary_key=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reset_code_hash: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    reset_expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reset_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
