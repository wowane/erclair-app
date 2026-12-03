"""initial schema

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ENUM, JSONB, UUID

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

user_role = ENUM("admin", "photographer", name="user_role")
photo_format = ENUM("jpeg", "raw", name="photo_format")
photo_status = ENUM("processing", "ready", "failed", name="photo_status")
import_outcome = ENUM("stored", "duplicate", "rejected", name="import_outcome")


def timestamp(name: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **kwargs)


def created(name: str = "created_at", **kwargs) -> sa.Column:
    return timestamp(name, nullable=False, server_default=sa.func.now(), **kwargs)


def reference(name: str, target: str, ondelete: str = "CASCADE", **kwargs) -> sa.Column:
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(target, ondelete=ondelete), **kwargs)


def owner(**kwargs) -> sa.Column:
    return reference("user_id", "users.id", nullable=False, **kwargs)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("login", sa.String(320), nullable=False, unique=True),
        sa.Column("email", sa.String(320)),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", user_role, nullable=False, server_default="photographer"),
        sa.Column("ftp_username", sa.String(64), unique=True),
        sa.Column("disabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("avatar_key", sa.String(255)),
        sa.Column("bio", sa.String(300)),
        sa.Column("links", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        # NULL means "no limit": originals stay untouched.
        sa.Column("import_max_px", sa.Integer),
        sa.Column("import_max_bytes", sa.BigInteger),
        # The worker files every new photo into this album; NULL = the camera roll.
        sa.Column("live_album_id", UUID(as_uuid=True)),
        sa.Column("totp_secret", sa.Text),
        timestamp("totp_enabled_at"),
        sa.Column("totp_last_step", sa.BigInteger),
        sa.Column("email_2fa", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("mfa_failures", sa.Integer, nullable=False, server_default=sa.text("0")),
        timestamp("mfa_locked_until"),
        timestamp("last_login_at"),
        created(),
        created("updated_at"),
    )
    op.create_index(
        "ix_users_email", "users", ["email"], unique=True, postgresql_where=sa.text("email IS NOT NULL")
    )

    op.create_table(
        "sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        owner(index=True),
        timestamp("expires_at", nullable=False),
        created(),
    )

    op.create_table(
        "albums",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        owner(index=True),
        sa.Column("name", sa.String(120), nullable=False),
        # NULL = not shared. Public URL: /a/<share_slug>, unique across the instance.
        sa.Column("share_slug", sa.String(60), unique=True),
        # scrypt hash; NULL = anyone with the link can view.
        sa.Column("share_password_hash", sa.Text),
        created(),
        created("updated_at"),
    )
    # users and albums reference each other: this key can only be added once both exist.
    op.create_foreign_key(
        "users_live_album_id_fkey", "users", "albums", ["live_album_id"], ["id"], ondelete="SET NULL"
    )

    op.create_table(
        "photos",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        owner(index=True),
        # Deleting an album sends its photos back to the camera roll, never deletes them.
        reference("album_id", "albums.id", "SET NULL"),
        sa.Column("original_name", sa.Text, nullable=False),
        sa.Column("ftp_path", sa.Text, nullable=False),
        sa.Column("s3_key", sa.Text, nullable=False),
        sa.Column("format", photo_format, nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("status", photo_status, nullable=False, server_default="processing"),
        sa.Column("thumb_key", sa.Text),
        sa.Column("web_key", sa.Text),
        sa.Column("blurhash", sa.String(64)),
        timestamp("taken_at"),
        sa.Column("camera_make", sa.Text),
        sa.Column("camera_model", sa.Text),
        sa.Column("lens", sa.Text),
        sa.Column("focal_length", sa.Double),
        sa.Column("aperture", sa.Double),
        sa.Column("exposure_time", sa.Double),
        sa.Column("iso", sa.Integer),
        # Display size (orientation applied), so the viewer can reserve the right box.
        sa.Column("width", sa.Integer),
        sa.Column("height", sa.Integer),
        timestamp("received_at", nullable=False),
        # Gallery order: capture time, or reception time when the camera wrote no date.
        sa.Column(
            "sort_at",
            sa.DateTime(timezone=True),
            sa.Computed("COALESCE(taken_at, received_at)", persisted=True),
            nullable=False,
        ),
        created(index=True),
        sa.UniqueConstraint("user_id", "sha256", name="photos_user_sha256_key"),
    )
    op.create_index("ix_photos_user_album_created", "photos", ["user_id", "album_id", "created_at"])
    op.create_index(
        "ix_photos_user_album_sort",
        "photos",
        ["user_id", "album_id", sa.text("sort_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_photos_processing", "photos", ["created_at"], postgresql_where=sa.text("status = 'processing'")
    )

    op.create_table(
        "import_events",
        sa.Column("id", sa.BigInteger, primary_key=True),
        owner(),
        timestamp("received_at", nullable=False),
        sa.Column("file_name", sa.Text, nullable=False),
        sa.Column("ftp_path", sa.Text, nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("outcome", import_outcome, nullable=False),
        sa.Column("reason", sa.String(32)),
        sa.Column("stored_bytes", sa.BigInteger),
        reference("photo_id", "photos.id", "SET NULL"),
        created(),
        sa.UniqueConstraint("user_id", "ftp_path", "received_at", name="import_events_upload_key"),
    )
    op.create_index("ix_import_events_user_received", "import_events", ["user_id", "received_at", "id"])

    op.create_table(
        "worker_instances",
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("version", sa.String(120), nullable=False),
        sa.Column("config", JSONB, nullable=False),
        timestamp("started_at", nullable=False),
        timestamp("last_seen_at", nullable=False),
    )

    op.create_table(
        "instance_settings",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.Text, nullable=False),
        created("updated_at"),
    )

    op.create_table(
        "invitations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("name", sa.String(120)),
        # sha256 of the link's token: a DB leak does not leak usable invitations.
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        reference("invited_by", "users.id", "SET NULL"),
        timestamp("expires_at", nullable=False),
        timestamp("last_sent_at"),
        timestamp("accepted_at"),
        timestamp("revoked_at"),
        reference("user_id", "users.id", "SET NULL"),
        created(),
    )
    # One open invitation per address.
    op.create_index(
        "ix_invitations_open_email",
        "invitations",
        ["email"],
        unique=True,
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )

    op.create_table(
        "password_resets",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        owner(index=True),
        # sha256 of the link's token: a DB leak does not leak usable links.
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        timestamp("expires_at", nullable=False),
        timestamp("used_at"),
        created(),
    )

    op.create_table(
        "webauthn_credentials",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        owner(index=True),
        sa.Column("credential_id", sa.LargeBinary, nullable=False, unique=True),
        sa.Column("public_key", sa.LargeBinary, nullable=False),
        sa.Column("sign_count", sa.BigInteger, nullable=False),
        sa.Column("transports", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("name", sa.String(80), nullable=False),
        created(),
        timestamp("last_used_at"),
    )

    op.create_table(
        "recovery_codes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        owner(index=True),
        # sha256 of the code: a DB leak does not leak usable codes.
        sa.Column("code_hash", sa.String(64), nullable=False),
        timestamp("used_at"),
    )

    op.create_table(
        "mfa_challenges",
        sa.Column("id", sa.String(64), primary_key=True),
        owner(index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        timestamp("expires_at", nullable=False),
        sa.Column("webauthn_challenge", sa.LargeBinary),
        sa.Column("email_code_hash", sa.String(64)),
        timestamp("email_sent_at"),
        sa.Column("email_sends", sa.Integer, nullable=False, server_default=sa.text("0")),
        created(),
    )

    # No foreign keys: the trail outlives the accounts it talks about (logins are copied).
    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        created("at"),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("outcome", sa.String(8), nullable=False),
        sa.Column("actor_id", UUID(as_uuid=True)),
        sa.Column("actor_login", sa.String(64)),
        sa.Column("target_id", UUID(as_uuid=True)),
        sa.Column("target_login", sa.String(64)),
        sa.Column("ip", sa.String(45)),
        sa.Column("user_agent", sa.String(200)),
        sa.Column("detail", JSONB),
    )
    op.create_index("ix_audit_events_at", "audit_events", ["at", "id"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])
    op.create_index("ix_audit_events_actor_id", "audit_events", ["actor_id"])
    op.create_index("ix_audit_events_target_id", "audit_events", ["target_id"])


def downgrade() -> None:
    op.drop_constraint("users_live_album_id_fkey", "users", type_="foreignkey")
    for table in (
        "audit_events", "mfa_challenges", "recovery_codes", "webauthn_credentials", "password_resets",
        "invitations", "instance_settings", "worker_instances", "import_events", "photos", "albums",
        "sessions", "users",
    ):
        op.drop_table(table)
    for enum in (import_outcome, photo_status, photo_format, user_role):
        enum.drop(op.get_bind())
