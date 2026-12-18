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
    role_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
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
    source_doc_type: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    source_doc_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    entity_code: Mapped[str] = mapped_column(String(24), nullable=False, default="HQ", index=True)
    counterparty_entity_code: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    is_intercompany: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    external_source: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    external_tx_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    project_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    # 업무용 승용차 비용 한도를 차량별로 따지기 위한 차량번호 (차량 계정 전표에만 입력)
    vehicle_no: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MasterEmployee(Base):
    """Master employee record. Never collects or stores resident registration numbers."""

    __tablename__ = "master_employees"

    emp_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    dept_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    role_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    job_grade: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    manager_emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    work_schedule_type: Mapped[str] = mapped_column(String(32), nullable=False, default="STANDARD_9_18")
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    emergency_contact: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    bank_name: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    bank_account_masked: Mapped[str] = mapped_column(String(64), nullable=False, default="")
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
    # 보육수당 비과세 대상 자녀 수 (6세 이하, 자녀 1명당 월 20만원까지 비과세)
    childcare_kids: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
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


class ErpBomBaseline(Base):
    __tablename__ = "erp_bom_baselines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    view_kind: Mapped[str] = mapped_column(String(16), nullable=False, default="EBOM")
    variant_key: Mapped[str] = mapped_column(String(40), nullable=False, default="STANDARD")
    baseline_label: Mapped[str] = mapped_column(String(32), nullable=False, default="Rev.A")
    source_baseline_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    parent_source_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    effectivity_type: Mapped[str] = mapped_column(String(16), nullable=False, default="DATE")
    effective_from: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    serial_from_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    serial_to_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    effectivity_lots_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    techmentor_baseline_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpBomOccurrence(Base):
    __tablename__ = "erp_bom_occurrences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    baseline_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    occurrence_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    parent_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    child_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    child_item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    position_no: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="EA")
    share_numerator: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    share_denominator: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_view_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    view_only_reason: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    source_occurrence_key: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    unit_cost_snapshot: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class ErpEcoChangeOrder(Base):
    __tablename__ = "erp_eco_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    eco_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    change_kind: Mapped[str] = mapped_column(String(8), nullable=False, default="ECO")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    from_baseline_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    to_baseline_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    disposition: Mapped[str] = mapped_column(String(20), nullable=False, default="USE_UP")
    effectivity_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="DATE")
    effectivity_value: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    est_cost_delta_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    impact_rows_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    techmentor_package_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    source_ncr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    parent_ecr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    techmentor_revision: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpWarehouse(Base):
    __tablename__ = "erp_warehouses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    wh_type: Mapped[str] = mapped_column(String(20), nullable=False, default="RAW")
    location_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ErpStockLot(Base):
    __tablename__ = "erp_stock_lots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    location_bin: Mapped[str] = mapped_column(String(32), nullable=False, default="A-01")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    serial_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    qty_on_hand: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qty_reserved: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qty_quarantine: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    valuation_method: Mapped[str] = mapped_column(String(16), nullable=False, default="MOVING_AVG")
    received_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpInvTxn(Base):
    __tablename__ = "erp_inv_txns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    txn_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    txn_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    txn_type: Mapped[str] = mapped_column(String(16), nullable=False, default="RECEIPT")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False)
    to_warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    location_bin: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    to_location_bin: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    serial_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    signed_qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ref_doc_type: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL")
    ref_doc_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpPurchaseRequest(Base):
    __tablename__ = "erp_purchase_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    pr_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    qty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    required_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    source_ref: Mapped[str] = mapped_column(String(32), nullable=False, default="MANUAL")
    so_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    wo_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    mrp_run_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpPurchaseOrder(Base):
    __tablename__ = "erp_purchase_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    po_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    order_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    expected_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    exchange_rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    total_supply: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_vat: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="ISSUED")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpPurchaseOrderLine(Base):
    __tablename__ = "erp_purchase_order_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    po_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    pr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    qty_ordered: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    qty_received: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    uom: Mapped[str] = mapped_column(String(16), nullable=False, default="EA")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    supply_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    vat_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    invoice_matched_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    match_state: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")


class ErpSalesQuote(Base):
    __tablename__ = "erp_sales_quotes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    quote_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    quote_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    valid_until: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    exchange_rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    total_supply: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_vat: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    est_cost_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    margin_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    lines_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpSalesOrder(Base):
    __tablename__ = "erp_sales_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    so_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    quote_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    order_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    exchange_rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    total_supply: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_vat: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    paid_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="CONFIRMED")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    billed_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpSalesOrderLine(Base):
    __tablename__ = "erp_sales_order_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    so_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    qty_ordered: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    qty_shipped: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    uom: Mapped[str] = mapped_column(String(16), nullable=False, default="EA")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    supply_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    vat_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    std_unit_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class ErpArPayment(Base):
    __tablename__ = "erp_ar_payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    so_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    so_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    pay_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    amount_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    method: Mapped[str] = mapped_column(String(24), nullable=False, default="BANK_TRANSFER")
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpWorkCenter(Base):
    __tablename__ = "erp_work_centers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    dept: Mapped[str] = mapped_column(String(48), nullable=False, default="생산")
    hourly_rate_krw: Mapped[float] = mapped_column(Float, nullable=False, default=45000.0)
    daily_capacity_hrs: Mapped[float] = mapped_column(Float, nullable=False, default=8.0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ErpRoutingStep(Base):
    __tablename__ = "erp_routing_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    step_no: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    op_name: Mapped[str] = mapped_column(String(100), nullable=False)
    work_center_code: Mapped[str] = mapped_column(String(24), nullable=False)
    setup_mins: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    run_mins_per_unit: Mapped[float] = mapped_column(Float, nullable=False, default=12.0)


class ErpWorkOrder(Base):
    __tablename__ = "erp_work_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    wo_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    so_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    so_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    bom_baseline_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    parent_wo_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    bom_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    bom_source_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    is_bom_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    qty_planned: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    qty_good: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qty_scrap: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    start_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="PLANNED")
    materials_issued: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    std_material_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual_material_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    std_labor_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual_labor_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpMesReport(Base):
    __tablename__ = "erp_mes_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    wo_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    wo_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    step_no: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    op_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    work_center_code: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    report_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    qty_good: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qty_scrap: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    run_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    defect_reason: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    operator_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpQcInspection(Base):
    __tablename__ = "erp_qc_inspections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    insp_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    insp_type: Mapped[str] = mapped_column(String(12), nullable=False, default="IQC")
    insp_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    ref_doc_type: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    ref_doc_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    sample_qty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    defect_qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    result: Mapped[str] = mapped_column(String(16), nullable=False, default="PASS")
    inspector_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ncr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpNcrReport(Base):
    __tablename__ = "erp_ncr_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ncr_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, default="IQC")
    source_ref: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    defect_qty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="MAJOR")
    defect_desc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    disposition: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    capa_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    ecr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpCapaAction(Base):
    __tablename__ = "erp_capa_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    capa_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    ncr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    ncr_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    containment_d3: Mapped[str] = mapped_column(Text, nullable=False, default="")
    root_cause_d4: Mapped[str] = mapped_column(Text, nullable=False, default="")
    corrective_d5: Mapped[str] = mapped_column(Text, nullable=False, default="")
    preventive_d7: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verification_d8: Mapped[str] = mapped_column(Text, nullable=False, default="")
    owner_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpCalibrationGauge(Base):
    __tablename__ = "erp_calibration_gauges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    gauge_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    cycle_months: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    last_calibrated_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    next_due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    cert_no: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ErpAsAsset(Base):
    __tablename__ = "erp_as_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    serial_no: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    so_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    sbom_label: Mapped[str] = mapped_column(String(64), nullable=False, default="Rev.B-SBOM")
    sbom_baseline_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    mbom_baseline_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    bom_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    wo_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    wo_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    shipped_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    warranty_until: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    install_site: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpAsTicket(Base):
    __tablename__ = "erp_as_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ticket_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    serial_no: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    product_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    received_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    symptom: Mapped[str] = mapped_column(Text, nullable=False, default="")
    diagnosis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    warranty_type: Mapped[str] = mapped_column(String(16), nullable=False, default="WARRANTY")
    parts_used_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    parts_cost_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    labor_fee_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_charge_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="RECEIVED")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    ncr_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    technician: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ==================== Sprint 3-4: AP · Fixed Assets · Returns · Vendor Price · Stock Count ====================


class ErpApPayment(Base):
    __tablename__ = "erp_ap_payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    po_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    po_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    pay_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    amount_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    method: Mapped[str] = mapped_column(String(24), nullable=False, default="BANK_TRANSFER")
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpFixedAsset(Base):
    __tablename__ = "erp_fixed_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    asset_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="기계장치")
    acquired_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    acquisition_cost_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    salvage_value_krw: Mapped[float] = mapped_column(Float, nullable=False, default=1000.0)
    useful_life_years: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    method: Mapped[str] = mapped_column(String(24), nullable=False, default="STRAIGHT_LINE")
    accumulated_depr_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_posted_ym: Mapped[str] = mapped_column(String(7), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpReturnOrder(Base):
    __tablename__ = "erp_return_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    return_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    return_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="SALES_RETURN")
    ref_doc_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    ref_doc_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    qty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    supply_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    vat_amt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False, default="WH-FG")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="COMPLETED")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpVendorPriceList(Base):
    __tablename__ = "erp_vendor_price_lists"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    moq: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    valid_until: Mapped[str] = mapped_column(String(10), nullable=False, default="2027-12-31")
    note: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpStockCount(Base):
    __tablename__ = "erp_stock_counts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    count_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    count_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False, default="WH-RAW")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    book_qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    counted_qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    diff_qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    diff_value_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="MATCHED")
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpSubcontractOrder(Base):
    __tablename__ = "erp_subcontract_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sub_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    qty_ordered: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    qty_received: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit_fee_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_fee_krw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    materials_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    order_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")  # OPEN / ISSUED / COMPLETED
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpQcSpec(Base):
    __tablename__ = "erp_qc_specs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    spec_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    check_item: Mapped[str] = mapped_column(String(120), nullable=False)
    nominal_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    lsl: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    usl: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="EA")
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    method: Mapped[str] = mapped_column(String(80), nullable=False, default="계측 측정")
    measurements_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpAsPmSchedule(Base):
    __tablename__ = "erp_as_pm_schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    pm_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    serial_no: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    product_item_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    product_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    cycle_days: Mapped[int] = mapped_column(Integer, nullable=False, default=180)
    last_done_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    next_due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    technician: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    checklist_note: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ==================== Sprint 4-5: Customer Contract Price List & Enterprise Audit Log ====================


class ErpCustomerPriceList(Base):
    __tablename__ = "erp_customer_price_lists"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    min_qty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    discount_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    valid_from: Mapped[str] = mapped_column(String(10), nullable=False, default="2026-01-01")
    valid_until: Mapped[str] = mapped_column(String(10), nullable=False, default="2027-12-31")
    note: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpAuditLog(Base):
    __tablename__ = "erp_audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True, default="")
    actor_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    module: Mapped[str] = mapped_column(String(24), nullable=False, index=True, default="SYSTEM")
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True, default="UPDATE")
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    summary: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    diff_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


# ==================== Phase 6 (Enterprise Readiness): WMS, MRP/POP, Connectors, Consolidation ====================


class ErpWarehouseBin(Base):
    __tablename__ = "erp_warehouse_bins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    bin_code: Mapped[str] = mapped_column(String(32), nullable=False)
    zone: Mapped[str] = mapped_column(String(16), nullable=False, default="A")
    aisle: Mapped[str] = mapped_column(String(16), nullable=False, default="01")
    rack: Mapped[str] = mapped_column(String(16), nullable=False, default="01")
    bin_barcode: Mapped[str] = mapped_column(String(64), nullable=False, default="", index=True)
    capacity_qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpWarehouseTransferOrder(Base):
    __tablename__ = "erp_wh_transfer_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    transfer_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    request_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    from_warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False)
    from_bin: Mapped[str] = mapped_column(String(32), nullable=False, default="A-01")
    to_warehouse_code: Mapped[str] = mapped_column(String(24), nullable=False)
    to_bin: Mapped[str] = mapped_column(String(32), nullable=False, default="A-01")
    item_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    lot_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    qty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="REQUESTED")
    require_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    workflow_case_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    scan_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="MANUAL")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requested_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    approved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    shipped_at: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    received_at: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpMrpRun(Base):
    __tablename__ = "erp_mrp_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    run_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    demand_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shortage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pegging_tree_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    planned_orders_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpWoRoutingStep(Base):
    __tablename__ = "erp_wo_routing_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    wo_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    wo_no: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    step_no: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    op_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    work_center_code: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="READY")
    qty_good: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qty_scrap: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    run_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    started_at: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    completed_at: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    operator_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    barcode_token: Mapped[str] = mapped_column(String(80), nullable=False, default="")


class ErpFinanceConnectorConfig(Base):
    __tablename__ = "erp_finance_connectors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False, default="BANK_CARD")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="MANUAL_ONLY")
    endpoint_url: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    client_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    encrypted_secret: Mapped[str] = mapped_column(Text, nullable=False, default="")
    biz_no: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    account_no: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    extra_config_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    last_tested_at: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    last_sync_status: Mapped[str] = mapped_column(String(24), nullable=False, default="READY_MANUAL")
    last_sync_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpFinanceSyncLog(Base):
    __tablename__ = "erp_finance_sync_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False, default="SYNC")
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="MANUAL_ONLY")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="READY_MANUAL")
    fetched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpEtaxInvoice(Base):
    __tablename__ = "erp_etax_invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    issue_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="SALES")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    partner_biz_no: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    supply_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vat_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    nts_confirm_num: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    transmit_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL_HOMETAX")
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="ISSUED_MANUAL")
    source_doc_type: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    source_doc_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    linked_tx_id: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpPaymentTransferBatch(Base):
    __tablename__ = "erp_payment_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    transfer_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    batch_type: Mapped[str] = mapped_column(String(16), nullable=False, default="AP")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL_BANK_CSV")
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")
    items_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpLegalEntity(Base):
    __tablename__ = "erp_legal_entities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    biz_no: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    entity_role: Mapped[str] = mapped_column(String(16), nullable=False, default="SUBSIDIARY")
    parent_entity_code: Mapped[str] = mapped_column(String(24), nullable=False, default="HQ")
    ownership_pct: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    consolidation_method: Mapped[str] = mapped_column(String(16), nullable=False, default="FULL")
    functional_currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KRW")
    fx_rate_to_krw: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    opening_cash: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    opening_receivables: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    opening_noncurr_asset: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    opening_liabilities: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    capital_stock: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    capital_surplus: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    retained_earnings: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpEliminationEntry(Base):
    __tablename__ = "erp_elimination_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    elim_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    period_ym: Mapped[str] = mapped_column(String(10), nullable=False, index=True, default="2026")
    elim_type: Mapped[str] = mapped_column(String(24), nullable=False, default="IC_REVENUE_COGS")
    from_entity_code: Mapped[str] = mapped_column(String(24), nullable=False, default="HQ")
    to_entity_code: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    amount_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    auto_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AiChatSession(Base):
    __tablename__ = "ai_chat_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="새 대화")
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    messages_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpDocTemplate(Base):
    __tablename__ = "erp_doc_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_kind: Mapped[str] = mapped_column(String(24), nullable=False, index=True, default="LEDGER")
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    payload_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    use_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpBudget(Base):
    __tablename__ = "erp_budgets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    budget_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True, default=2026)
    dept: Mapped[str] = mapped_column(String(60), nullable=False, default="전사공통")
    account_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    annual_budget_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    monthly_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    warn_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=85.0)
    block_over_budget: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpProject(Base):
    __tablename__ = "erp_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    project_type: Mapped[str] = mapped_column(String(24), nullable=False, default="CUSTOMER_ORDER")
    partner_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    linked_so_no: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    contract_amt_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    budget_cost_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    start_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    end_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    manager_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpAttendanceLog(Base):
    __tablename__ = "erp_attendance_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    work_ym: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    work_days: Mapped[float] = mapped_column(Float, nullable=False, default=22.0)
    overtime_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    night_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    holiday_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    late_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overtime_pay_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpLeaveRequest(Base):
    __tablename__ = "erp_leave_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    leave_type: Mapped[str] = mapped_column(String(16), nullable=False, default="ANNUAL")
    start_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    end_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    days: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    approved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpExpenseClaim(Base):
    __tablename__ = "erp_expense_claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    claim_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    claim_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    dept: Mapped[str] = mapped_column(String(60), nullable=False, default="전사공통")
    project_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    vendor: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    account_code: Mapped[str] = mapped_column(String(80), nullable=False, default="관리비")
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False, default="법인카드")
    supply_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vat_amt: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    deduct: Mapped[str] = mapped_column(String(1), nullable=False, default="Y")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="SUBMITTED")
    linked_tx_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    reject_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    approved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    expense_category: Mapped[str] = mapped_column(String(32), nullable=False, default="CORP_CARD")
    payment_source: Mapped[str] = mapped_column(String(32), nullable=False, default="법인카드")
    approval_no: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    card_last4: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    dedup_key: Mapped[str] = mapped_column(String(80), nullable=False, default="", index=True)
    is_reimbursable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reimb_state: Mapped[str] = mapped_column(String(16), nullable=False, default="NONE")
    batch_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# ==================== Sprint 5-4: Closing Cockpit, FX Revaluation & Document Dispatch ====================


class ErpDocDispatchLog(Base):
    __tablename__ = "erp_doc_dispatch_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dispatch_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    doc_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    doc_no: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL_PDF_COPY")
    subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    body_preview: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="RECORDED_MANUAL")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sent_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


# ==================== Sprint 6-1: Account-Scoped Expense Cards, Batches & Receipts ====================


class ErpCorporateCard(Base):
    __tablename__ = "erp_corporate_cards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    card_no_masked: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    card_last4: Mapped[str] = mapped_column(String(8), nullable=False, default="", index=True)
    card_issuer: Mapped[str] = mapped_column(String(32), nullable=False, default="신한")
    card_kind: Mapped[str] = mapped_column(String(24), nullable=False, default="CORP_CARD")  # CORP_CARD|PERSONAL_CARD
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    owner_emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    owner_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    default_dept: Mapped[str] = mapped_column(String(60), nullable=False, default="전사공통")
    monthly_limit_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpExpenseBatch(Base):
    __tablename__ = "erp_expense_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    source_kind: Mapped[str] = mapped_column(String(24), nullable=False, default="CSV_EXCEL")  # CSV_EXCEL|IMAGE_OCR|SCAN_PDF
    card_issuer: Mapped[str] = mapped_column(String(32), nullable=False, default="기타")
    filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    uploaded_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parsed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")  # DRAFT|COMMITTED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpExpenseReceipt(Base):
    __tablename__ = "erp_expense_receipts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(36), nullable=False, default="", index=True)
    card_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    dedup_key: Mapped[str] = mapped_column(String(80), nullable=False, default="", index=True)
    file_path: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    ocr_engine: Mapped[str] = mapped_column(String(32), nullable=False, default="TABULAR_MAPPER")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    extracted_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    claim_id: Mapped[str] = mapped_column(String(36), nullable=False, default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ==================== Sprint 6-4: Vehicle Logs, Trip Settlements & Reimburse Batches ====================


class ErpVehicleLog(Base):
    __tablename__ = "erp_vehicle_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    log_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    vehicle_no: Mapped[str] = mapped_column(String(32), nullable=False, default="", index=True)
    vehicle_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    drive_date: Mapped[str] = mapped_column(String(10), nullable=False, default="", index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    departure: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    destination: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    purpose: Mapped[str] = mapped_column(String(24), nullable=False, default="BUSINESS")  # BUSINESS|COMMUTE|PERSONAL
    purpose_note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    odometer_start_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    odometer_end_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    business_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fuel_toll_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    claim_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpTripSettlement(Base):
    __tablename__ = "erp_trip_settlements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    trip_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    destination: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    start_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    end_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    days_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    dept: Mapped[str] = mapped_column(String(60), nullable=False, default="전사공통")
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    project_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    per_diem_daily_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    per_diem_total_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    lodging_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    transport_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    meal_misc_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    payment_kind: Mapped[str] = mapped_column(String(24), nullable=False, default="PERSONAL_CARD")
    claim_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")  # DRAFT|SUBMITTED|APPROVED
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpReimburseBatch(Base):
    __tablename__ = "erp_reimburse_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    pay_month: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    payout_method: Mapped[str] = mapped_column(String(24), nullable=False, default="CMS_TRANSFER")
    claim_ids_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    emp_summary_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    total_claims: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    executed_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpJobRole(Base):
    """Company-customizable job role master driving RBAC presets and workflow tiers."""

    __tablename__ = "erp_job_roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    role_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="실무직")
    default_access_level: Mapped[str] = mapped_column(String(16), nullable=False, default="USER")
    default_permissions_json: Mapped[list] = mapped_column(PortableJSON, nullable=False, default=list)
    approval_tier: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpDepartment(Base):
    """Hierarchical department tree supporting managers, cost centers, and team-scoped HR."""

    __tablename__ = "erp_departments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dept_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    manager_emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    manager_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    cost_center_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpHrAppointment(Base):
    """HR personnel action / appointment timeline auto-syncing MasterEmployee & Payroll."""

    __tablename__ = "erp_hr_appointments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    app_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    app_type: Mapped[str] = mapped_column(String(24), nullable=False, default="TRANSFER")
    effective_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    from_dept_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    from_dept_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    to_dept_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    to_dept_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    from_role_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    from_role_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    to_role_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    to_role_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    from_job_grade: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    to_job_grade: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    prev_salary_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    new_salary_krw: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    sync_user_role: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpHrDocument(Base):
    """Printable electronic HR certificates and employment/salary contracts with e-sign hash."""

    __tablename__ = "erp_hr_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    doc_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False, default="EMPLOYMENT_CERT")
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    emp_email: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    dept_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    role_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    job_grade: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    purpose: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    issued_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="ISSUED")
    body_json: Mapped[dict] = mapped_column(PortableJSON, nullable=False, default=dict)
    signed_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    signed_by_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    signature_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    issued_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpDailyPunch(Base):
    """Daily ESS clock-in/out & work hours tracking 52-hour cap and syncing monthly payroll overtime."""

    __tablename__ = "erp_daily_punches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    work_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    work_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="OFFICE")
    clock_in_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    clock_out_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    regular_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    overtime_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    night_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    holiday_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # OPEN(출근만) · CLOSED(퇴근 완료) · ADJUSTED(HR 수기 보정, 연장시간 확정 인정)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    clock_in_ip: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    clock_out_ip: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpOvertimeRequest(Base):
    """연장·야간·휴일근로 사전 신청. 승인된 시간까지만 월 급여 연장수당에 반영된다."""

    __tablename__ = "erp_overtime_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    work_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    ot_type: Mapped[str] = mapped_column(String(16), nullable=False, default="OVERTIME")
    hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    approved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ErpLeavePromotionNotice(Base):
    """근로기준법 제61조 연차사용촉진 통보 기록 (1차 서면촉진 · 2차 사용시기 지정)."""

    __tablename__ = "erp_leave_promotion_notices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    notice_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    ref_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    stage: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    remaining_days: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    notified_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpHrInsuranceTask(Base):
    """입사·퇴직 발령에서 만든 4대보험 취득·상실 신고 및 퇴직금 지급 체크리스트."""

    __tablename__ = "erp_hr_insurance_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    appointment_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    event_type: Mapped[str] = mapped_column(String(16), nullable=False, default="HIRE")
    task_code: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    event_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    due_date: Mapped[str] = mapped_column(String(10), nullable=False, default="", index=True)
    done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    done_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpHrEvaluation(Base):
    """반기·연간 경량 성과평가. 목표 3~5개와 자기평가·팀장평가(S/A/B/C/D)를 기록하고 승인 등급으로 보너스를 추천한다."""

    __tablename__ = "erp_hr_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    eval_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    period: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # 2026-H1 · 2026-H2 · 2026
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    goals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    self_grade: Mapped[str] = mapped_column(String(1), nullable=False, default="")
    self_comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lead_grade: Mapped[str] = mapped_column(String(1), nullable=False, default="")
    lead_comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lead_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    final_grade: Mapped[str] = mapped_column(String(1), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="GOALS")  # GOALS · SELF_DONE · LEAD_DONE · APPROVED
    approved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpHrTraining(Base):
    """법정의무교육 이수 기록과 직무·품질 자격증 만료 관리."""

    __tablename__ = "erp_hr_trainings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(12), nullable=False, default="STATUTORY")  # STATUTORY · CERT
    course_code: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    completed_date: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    expiry_date: Mapped[str] = mapped_column(String(10), nullable=False, default="", index=True)
    evidence_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErpPayslipMailLog(Base):
    """급여명세서 이메일 발송 이력 (SMTP 실제 발송·미설정 시 모의 발송·실패)."""

    __tablename__ = "erp_payslip_mail_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    period_ym: Mapped[str] = mapped_column(String(7), nullable=False, default="", index=True)
    emp_id: Mapped[str] = mapped_column(String(32), nullable=False, default="", index=True)
    emp_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    to_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATED")
    error: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    sent_by: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
