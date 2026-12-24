"""Database engine and session helpers.

Each module owns one Postgres schema (core, places, wish, shopping) inside the
`lists` database. On SQLite (tests, local dev) the schema names are dropped.
"""
from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

SCHEMAS = ("core", "places", "wish", "shopping")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Audited:
    """created/updated timestamps and the Access email of who did it."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    created_by: Mapped[str] = mapped_column(String(320), default="")
    updated_by: Mapped[str] = mapped_column(String(320), default="")


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            execution_options={"schema_translate_map": {s: None for s in SCHEMAS}},
        )

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # pragma: no cover - trivial
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return engine
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def init_engine(url: str) -> Engine:
    global _engine, _SessionLocal
    _engine = make_engine(url)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def engine() -> Engine:
    assert _engine is not None, "init_engine() not called"
    return _engine


def create_schema(schema: str, tables: list) -> None:
    """Create one module's schema and tables if missing (v1: no Alembic yet)."""
    eng = engine()
    if eng.dialect.name == "postgresql":
        with eng.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
    Base.metadata.create_all(eng, tables=[t.__table__ for t in tables])
    for t in tables:
        _add_missing_columns(eng, t.__table__)


def _add_missing_columns(eng: Engine, table) -> None:
    """v1 has no Alembic: add new columns that carry a server_default to tables made by an older version."""
    schema = table.schema if eng.dialect.name == "postgresql" else None
    have = {c["name"] for c in inspect(eng).get_columns(table.name, schema=schema)}
    for col in table.columns:
        if col.name in have:
            continue
        if col.server_default is None:
            raise RuntimeError(f"column {table.name}.{col.name} is missing and has no server_default")
        ddl_type = col.type.compile(dialect=eng.dialect)
        arg = col.server_default.arg
        if isinstance(arg, str):
            default = "'" + arg.replace("'", "''") + "'"
        else:  # a SQL expression such as false()
            default = str(arg.compile(dialect=eng.dialect))
        target = f'"{schema}"."{table.name}"' if schema else f'"{table.name}"'
        with eng.begin() as conn:
            conn.execute(text(f'ALTER TABLE {target} ADD COLUMN "{col.name}" {ddl_type} NOT NULL DEFAULT {default}'))


def get_session() -> Iterator[Session]:
    assert _SessionLocal is not None, "init_engine() not called"
    with _SessionLocal() as session:
        yield session


def session_scope() -> Session:
    assert _SessionLocal is not None, "init_engine() not called"
    return _SessionLocal()
