"""SQLAlchemy 2.0 database engine and session management (PostgreSQL primary)."""

from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_effective_db_url


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url or url in {"sqlite://", "sqlite:///"}:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
    return create_engine(url, **kwargs)


_engine = None
_engine_url: str | None = None
_SessionLocal = None


def get_engine():
    global _engine, _engine_url, _SessionLocal
    url = get_effective_db_url()
    if _engine is None or _engine_url != url:
        if _engine is not None:
            _engine.dispose()
        _engine = _make_engine(url)
        _engine_url = url
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def get_session_factory():
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    SessionFactory = get_session_factory()
    db = SessionFactory()
    try:
        yield db
    finally:
        db.close()


def _ensure_table_columns(engine, table_name: str, col_defs: dict[str, str]) -> None:
    try:
        inspector = inspect(engine)
        if not inspector.has_table(table_name):
            return
        existing = {c["name"] for c in inspector.get_columns(table_name)}
        missing = [(col, ddl) for col, ddl in col_defs.items() if col not in existing]
        if missing:
            with engine.begin() as conn:
                for col, ddl in missing:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col} {ddl}"))
    except Exception:
        pass


def init_db() -> None:
    from app import models as _models

    _ = _models.User  # ensure ORM metadata is registered before create_all
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    migrations: dict[str, dict[str, str]] = {
        "master_employees": {
            "non_tax_car": "BIGINT NOT NULL DEFAULT 0",
            "non_tax_childcare": "BIGINT NOT NULL DEFAULT 0",
            "childcare_kids": "INTEGER NOT NULL DEFAULT 1",
            "non_tax_research": "BIGINT NOT NULL DEFAULT 0",
            "custom_bonus": "BIGINT NOT NULL DEFAULT 0",
            "resign_date": "VARCHAR(10) NOT NULL DEFAULT ''",
            "dept_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "role_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "job_grade": "VARCHAR(40) NOT NULL DEFAULT ''",
            "manager_emp_id": "VARCHAR(32) NOT NULL DEFAULT ''",
            "work_schedule_type": "VARCHAR(32) NOT NULL DEFAULT 'STANDARD_9_18'",
            "phone": "VARCHAR(40) NOT NULL DEFAULT ''",
            "emergency_contact": "VARCHAR(120) NOT NULL DEFAULT ''",
            "bank_name": "VARCHAR(40) NOT NULL DEFAULT ''",
            "bank_account_masked": "VARCHAR(64) NOT NULL DEFAULT ''",
        },
        "users": {
            "role_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "access_level": "VARCHAR(16) NOT NULL DEFAULT ''",
            "permissions_json": "TEXT NOT NULL DEFAULT ''",
        },
        "tx_ledger": {
            "vehicle_no": "VARCHAR(20) NOT NULL DEFAULT ''",
            "source_doc_type": "VARCHAR(24) NOT NULL DEFAULT ''",
            "source_doc_id": "VARCHAR(64) NOT NULL DEFAULT ''",
            "entity_code": "VARCHAR(24) NOT NULL DEFAULT 'HQ'",
            "counterparty_entity_code": "VARCHAR(24) NOT NULL DEFAULT ''",
            "is_intercompany": "BOOLEAN NOT NULL DEFAULT FALSE",
            "external_source": "VARCHAR(32) NOT NULL DEFAULT ''",
            "external_tx_id": "VARCHAR(80) NOT NULL DEFAULT ''",
            "project_code": "VARCHAR(40) NOT NULL DEFAULT ''",
        },
        "erp_bom_baselines": {
            "parent_source_hash": "VARCHAR(64) NOT NULL DEFAULT ''",
            "is_stale": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
        "erp_eco_orders": {
            "source_ncr_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "parent_ecr_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "techmentor_revision": "VARCHAR(40) NOT NULL DEFAULT ''",
            "row_version": "INTEGER NOT NULL DEFAULT 1",
        },
        "erp_stock_lots": {
            "row_version": "INTEGER NOT NULL DEFAULT 1",
        },
        "erp_inv_txns": {
            "location_bin": "VARCHAR(32) NOT NULL DEFAULT ''",
            "to_location_bin": "VARCHAR(32) NOT NULL DEFAULT ''",
            "serial_no": "VARCHAR(48) NOT NULL DEFAULT ''",
            "signed_qty": "FLOAT NOT NULL DEFAULT 0",
        },
        "erp_purchase_requests": {
            "so_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "wo_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "mrp_run_id": "VARCHAR(36) NOT NULL DEFAULT ''",
        },
        "erp_work_orders": {
            "parent_wo_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "bom_version": "INTEGER NOT NULL DEFAULT 1",
            "bom_source_hash": "VARCHAR(64) NOT NULL DEFAULT ''",
            "is_bom_stale": "BOOLEAN NOT NULL DEFAULT FALSE",
            "row_version": "INTEGER NOT NULL DEFAULT 1",
        },
        "erp_expense_claims": {
            "owner_email": "VARCHAR(255) NOT NULL DEFAULT ''",
            "expense_category": "VARCHAR(32) NOT NULL DEFAULT 'CORP_CARD'",
            "payment_source": "VARCHAR(32) NOT NULL DEFAULT '법인카드'",
            "approval_no": "VARCHAR(48) NOT NULL DEFAULT ''",
            "card_last4": "VARCHAR(8) NOT NULL DEFAULT ''",
            "dedup_key": "VARCHAR(80) NOT NULL DEFAULT ''",
            "is_reimbursable": "BOOLEAN NOT NULL DEFAULT FALSE",
            "reimb_state": "VARCHAR(16) NOT NULL DEFAULT 'NONE'",
            "batch_id": "VARCHAR(36) NOT NULL DEFAULT ''",
        },
        "erp_as_assets": {
            "sbom_baseline_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "mbom_baseline_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "bom_version": "INTEGER NOT NULL DEFAULT 1",
            "wo_id": "VARCHAR(36) NOT NULL DEFAULT ''",
            "wo_no": "VARCHAR(40) NOT NULL DEFAULT ''",
            "lot_no": "VARCHAR(48) NOT NULL DEFAULT ''",
        },
        "erp_daily_punches": {
            "status": "VARCHAR(16) NOT NULL DEFAULT 'OPEN'",
            "clock_in_ip": "VARCHAR(64) NOT NULL DEFAULT ''",
            "clock_out_ip": "VARCHAR(64) NOT NULL DEFAULT ''",
        },
    }
    for tbl, cols in migrations.items():
        _ensure_table_columns(engine, tbl, cols)


def check_db_health() -> tuple[bool, str]:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        dialect = engine.dialect.name
        return True, dialect
    except Exception as exc:
        return False, str(exc)
