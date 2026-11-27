"""SQLAlchemy base, table creation and the per-request session dependency."""

from __future__ import annotations

import logging
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, inspect
from sqlalchemy.orm import DeclarativeBase, Session


log = logging.getLogger(__name__)

STALE_DB_MESSAGE = "backend/app.db was created by an older version; delete it and restart"


class Base(DeclarativeBase):
    """Parent of every ORM model."""


def init_db(engine: Engine) -> None:
    """Create any missing tables (models must be imported before this runs)."""
    Base.metadata.create_all(engine)


def check_schema(engine: Engine) -> None:
    """Fail fast when an existing table lacks a column this version expects (there are no migrations).

    create_all only adds missing tables, so an app.db from an older version would otherwise break at the first query."""
    tables = set(inspect(engine).get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            continue
        have = {c["name"] for c in inspect(engine).get_columns(table.name)}
        missing = [c.name for c in table.columns if c.name not in have]
        if missing:
            log.error("%s (table %s lacks %s)", STALE_DB_MESSAGE, table.name, ", ".join(missing))
            raise RuntimeError(f"{STALE_DB_MESSAGE} (table {table.name} lacks {', '.join(missing)})")


def get_db(request: Request) -> Iterator[Session]:
    """Yield a Session bound to the engine stored on the app, closing it afterwards."""
    with Session(request.app.state.engine) as session:
        yield session
