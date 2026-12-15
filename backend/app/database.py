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


def init_db() -> None:
    from app import models as _models

    _ = _models.User  # ensure ORM metadata is registered before create_all
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    try:
        existing_cols = {c["name"] for c in inspect(engine).get_columns("master_employees")}
        new_emp_cols = {
            "non_tax_car": "BIGINT NOT NULL DEFAULT 0",
            "non_tax_childcare": "BIGINT NOT NULL DEFAULT 0",
            "non_tax_research": "BIGINT NOT NULL DEFAULT 0",
            "custom_bonus": "BIGINT NOT NULL DEFAULT 0",
            "resign_date": "VARCHAR(10) NOT NULL DEFAULT ''",
        }
        missing = [(col, ddl) for col, ddl in new_emp_cols.items() if col not in existing_cols]
        if missing:
            with engine.begin() as conn:
                for col, ddl in missing:
                    conn.execute(text(f"ALTER TABLE master_employees ADD COLUMN {col} {ddl}"))
        user_cols = {c["name"] for c in inspect(engine).get_columns("users")}
        new_user_cols = {
            "access_level": "VARCHAR(16) NOT NULL DEFAULT ''",
            "permissions_json": "TEXT NOT NULL DEFAULT ''",
        }
        missing_user = [(col, ddl) for col, ddl in new_user_cols.items() if col not in user_cols]
        if missing_user:
            with engine.begin() as conn:
                for col, ddl in missing_user:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col} {ddl}"))
    except Exception:
        pass


def check_db_health() -> tuple[bool, str]:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        dialect = engine.dialect.name
        return True, dialect
    except Exception as exc:
        return False, str(exc)
