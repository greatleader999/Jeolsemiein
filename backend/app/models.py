"""SQLAlchemy ORM models for Jeolsemiein ERP (PostgreSQL)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

PortableJSON = JSON().with_variant(JSONB, "postgresql")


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


# ==================== Phase 1 ERP MDM · Period Lock · TechMentor PLM Bridge · DAG Workflow ====================


class ErpItem(Base):
    __tablename__ = "erp_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    item_type: Mapped[str] = mapped_column(String(24), nullable=False, default="RAW")
    spec: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    uom: Mapped[str] = mapped_column(String(16), nullable=False, default="EA")
    standard_cost: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    safety_stock: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    techmentor_part_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    rev_label: Mapped[str] = mapped_column(String(32), nullable=False, default="Rev.A")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpPartner(Base):
    __tablename__ = "erp_partners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    partner_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    biz_no: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    partner_type: Mapped[str] = mapped_column(String(24), nullable=False, default="BOTH")
    contact_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    contact_phone: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    payment_terms: Mapped[str] = mapped_column(String(32), nullable=False, default="NET30")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    credit_limit: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpCurrencyRate(Base):
    __tablename__ = "erp_currency_rates"

    currency: Mapped[str] = mapped_column(String(8), primary_key=True)
    krw_rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    effective_date: Mapped[str] = mapped_column(String(10), nullable=False, default="2026-12-01")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpPeriodLock(Base):
    __tablename__ = "erp_period_locks"

    period_ym: Mapped[str] = mapped_column(String(7), primary_key=True)
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    locked_by: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    locked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class ErpPlmBinding(Base):
    __tablename__ = "erp_plm_tenant_bindings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False, default="http://localhost:8001")
    owner_tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    technical_field_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    collection_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    package_scope_key: Mapped[str] = mapped_column(String(80), nullable=False, default="core:")
    shared_secret: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpUserIdentityMap(Base):
    __tablename__ = "erp_user_identity_map"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    erp_user_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    techmentor_actor_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    techmentor_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpPlmSyncOutbox(Base):
    __tablename__ = "erp_plm_sync_outbox"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="OUTBOUND")
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    manifest_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", index=True)
    payload_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fencing_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpWorkflowBlueprint(Base):
    __tablename__ = "erp_company_workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    blueprint_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(16), nullable=False, default="ERP")
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    draft_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="PUBLISHED")
    published_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpWorkflowVersion(Base):
    __tablename__ = "erp_company_workflow_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    definition_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    published_by: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpWorkflowCase(Base):
    __tablename__ = "erp_workflow_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    blueprint_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    published_version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    author_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    author_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="NORMAL")
    external_source: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    external_case_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    external_node_key: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    manifest_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpWorkflowCaseCycle(Base):
    __tablename__ = "erp_workflow_case_cycles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    facts_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    definition_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpWorkflowCaseTask(Base):
    __tablename__ = "erp_workflow_case_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    node_key: Mapped[str] = mapped_column(String(64), nullable=False)
    node_title: Mapped[str] = mapped_column(String(120), nullable=False)
    node_type: Mapped[str] = mapped_column(String(20), nullable=False, default="REVIEW")
    dept: Mapped[str] = mapped_column(String(48), nullable=False, default="공통")
    role_label: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    system_owner: Mapped[str] = mapped_column(String(24), nullable=False, default="JEOLSEMIEIN")
    assignee_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assignee_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="WAITING")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sla_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hold_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class ErpWorkflowCaseEvent(Base):
    __tablename__ = "erp_workflow_case_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    cycle_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    actor_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    case_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
