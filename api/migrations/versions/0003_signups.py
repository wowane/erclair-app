"""open sign-up: addresses waiting for their confirmation, and the e-mails counted against the limits

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def timestamp(name: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **kwargs)


def upgrade() -> None:
    op.create_table(
        "signups",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        timestamp("expires_at", nullable=False),
        timestamp("used_at"),
        timestamp("created_at", nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_signups_email", "signups", ["email"])
    op.create_table(
        "mail_requests",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        timestamp("at", nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("subject", sa.String(64), nullable=False),
        sa.Column("client", sa.String(64)),
        sa.Column("sent", sa.Boolean, nullable=False),
    )
    op.create_index("ix_mail_requests_at", "mail_requests", ["at"])


def downgrade() -> None:
    op.drop_table("mail_requests")
    op.drop_table("signups")
