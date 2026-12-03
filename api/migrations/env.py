import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from erclair_api.db.models import Base

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

target_metadata = Base.metadata


def run() -> None:
    engine = create_engine(os.environ["API_DATABASE_URL"])
    try:
        with engine.connect() as conn:
            context.configure(connection=conn, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run()
