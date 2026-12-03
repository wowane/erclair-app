"""Test database helpers shared by the integration conftest and the migration tests."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import URL, create_engine, text

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def run_alembic(url: URL, action: str, revision: str) -> None:
    """`alembic <action> <revision>` on `url`, e.g. ("upgrade", "head")."""
    # No alembic.ini: its logging config would hijack pytest's.
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    previous = os.environ.get("API_DATABASE_URL")
    os.environ["API_DATABASE_URL"] = url.render_as_string(hide_password=False)  # read by migrations/env.py
    try:
        getattr(command, action)(cfg, revision)
    finally:
        if previous is None:
            del os.environ["API_DATABASE_URL"]
        else:
            os.environ["API_DATABASE_URL"] = previous


def recreate_database(url: URL) -> None:
    """Drop and create the database `url` names. Only `*_test` databases, never real data."""
    if not (url.database or "").endswith("_test"):
        raise ValueError(f"refusing to wipe {url.database!r}: test database names must end in _test")
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with server.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        server.dispose()


def drop_database(url: URL) -> None:
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with server.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
    finally:
        server.dispose()
