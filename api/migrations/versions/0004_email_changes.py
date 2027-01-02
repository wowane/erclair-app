"""e-mail changes waiting for their confirmation; counted e-mails name both the mailbox and the account

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_changes",
        sa.Column(
            "user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    # One day of counters, whose `subject` was a mailbox or an account depending on the kind: start again.
    op.execute("DELETE FROM mail_requests")
    op.alter_column("mail_requests", "subject", new_column_name="mailbox")
    op.add_column("mail_requests", sa.Column("account", sa.String(64)))


def downgrade() -> None:
    op.execute("DELETE FROM mail_requests")
    op.drop_column("mail_requests", "account")
    op.alter_column("mail_requests", "mailbox", new_column_name="subject")
    op.drop_table("email_changes")
