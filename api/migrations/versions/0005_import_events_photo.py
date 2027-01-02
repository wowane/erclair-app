"""index the import log by photo: deleting photos looked through the whole log once per photo

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_import_events_photo_id", "import_events", ["photo_id"])


def downgrade() -> None:
    op.drop_index("ix_import_events_photo_id", table_name="import_events")
