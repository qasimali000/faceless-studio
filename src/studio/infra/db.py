"""Database access. Writers take the SQLite lock up front so they queue instead of failing."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import Session

from ..domain.models import Base, Event
from .settings import get_settings


def _build(begin: str):
    url = get_settings().db_url
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)
    engine = create_engine(url, connect_args={"timeout": 30, "check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _connect(conn, _record):
        conn.isolation_level = None
        for pragma in ("journal_mode=WAL", "foreign_keys=ON", "synchronous=NORMAL", "busy_timeout=30000"):
            conn.execute(f"PRAGMA {pragma}")

    @event.listens_for(engine, "begin")
    def _begin(conn):
        conn.exec_driver_sql(begin)

    return engine


def _add_missing_columns(engine) -> None:
    """Bring a database made by an older version up to date."""
    if "sources" not in {c["name"] for c in inspect(engine).get_columns("ideas")}:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE ideas ADD COLUMN sources JSON NOT NULL DEFAULT '[]'")
    if "format" not in {c["name"] for c in inspect(engine).get_columns("videos")}:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE videos ADD COLUMN format VARCHAR(10) NOT NULL DEFAULT 'short'")
    if "alerted" not in {c["name"] for c in inspect(engine).get_columns("videos")}:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE videos ADD COLUMN alerted VARCHAR(20) NOT NULL DEFAULT ''")


@lru_cache
def _engines():
    writer = _build("BEGIN IMMEDIATE")
    Base.metadata.create_all(writer)
    _add_missing_columns(writer)
    return writer, _build("BEGIN")


def reset() -> None:
    """Forget cached engines (tests)."""
    if _engines.cache_info().currsize:
        for engine in _engines():
            engine.dispose()
    _engines.cache_clear()


@contextmanager
def write() -> Iterator[Session]:
    """A short read-write transaction. Never do network or ffmpeg work inside one."""
    with Session(_engines()[0], expire_on_commit=False) as session, session.begin():
        yield session


@contextmanager
def read() -> Iterator[Session]:
    with Session(_engines()[1], expire_on_commit=False) as session:
        yield session


def log(session: Session, entity: str, entity_id: int | None, message: str, level: str = "info") -> None:
    session.add(Event(entity=entity, entity_id=entity_id, message=message, level=level))
