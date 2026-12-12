"""album archives: an album as a .zip, built by the worker

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ENUM, UUID

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

archive_kind = ENUM("jpeg", "raw", "guest", name="archive_kind")
archive_status = ENUM("pending", "building", "ready", "failed", name="archive_status")


def timestamp(name: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **kwargs)


def upgrade() -> None:
    op.create_table(
        "album_archives",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("album_id", UUID(as_uuid=True), sa.ForeignKey("albums.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", archive_kind, nullable=False),
        sa.Column("status", archive_status, nullable=False, server_default="pending"),
        timestamp("not_before", nullable=False, server_default=sa.func.now()),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("s3_key", sa.Text),
        sa.Column("size_bytes", sa.BigInteger),
        sa.Column("file_count", sa.Integer),
        sa.Column("done_files", sa.Integer, nullable=False, server_default=sa.text("0")),
        timestamp("built_at"),
        timestamp("downloaded_at"),
        timestamp("created_at", nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("album_id", "kind", name="album_archives_album_kind_key"),
    )
    op.create_index("ix_album_archives_user_id", "album_archives", ["user_id"])


def downgrade() -> None:
    op.drop_table("album_archives")
    archive_status.drop(op.get_bind())
    archive_kind.drop(op.get_bind())
