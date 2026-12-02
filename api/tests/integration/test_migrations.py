"""Alembic migrations: they build exactly the schema the models describe, and they are reversible.

Runs on its own scratch database: recreating enum types under the app's connection pool
would leave it with stale type OIDs.
"""

from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from database import drop_database, recreate_database, run_alembic
from sqlalchemy import URL, create_engine, inspect

from erclair_api.db.models import Base


@pytest.fixture(scope="module")
def scratch_url(database_url: URL) -> Iterator[URL]:
    url = database_url.set(database=database_url.database.removesuffix("_test") + "_migrations_test")
    recreate_database(url)
    yield url
    drop_database(url)


def schema_diff(url: URL) -> list:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()


def table_names(url: URL) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_builds_the_schema_of_the_models(scratch_url):
    """A model change without its migration (or the reverse) fails here, not in production."""
    run_alembic(scratch_url, "upgrade", "head")
    assert schema_diff(scratch_url) == []


def test_every_migration_is_reversible(scratch_url):
    run_alembic(scratch_url, "upgrade", "head")
    run_alembic(scratch_url, "downgrade", "base")
    assert table_names(scratch_url) == {"alembic_version"}
    run_alembic(scratch_url, "upgrade", "head")
    assert schema_diff(scratch_url) == []
