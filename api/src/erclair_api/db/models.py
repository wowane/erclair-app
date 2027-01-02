"""Database schema. The API owns migrations (alembic); the worker reads `users` and writes `photos`,
`import_events` and `worker_instances`, reads `instance_settings`, and builds `album_archives`."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    DateTime,
    Double,
    Enum,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Role(enum.StrEnum):
    admin = "admin"
    photographer = "photographer"


class PhotoFormat(enum.StrEnum):
    jpeg = "jpeg"
    raw = "raw"


class ImportOutcome(enum.StrEnum):
    stored = "stored"  # a new photo
    duplicate = "duplicate"  # same bytes as a photo already in the library: nothing stored
    rejected = "rejected"  # not a JPEG or RAW (or content not matching the extension): quarantined


class PhotoStatus(enum.StrEnum):
    processing = "processing"  # original stored, metadata and derivatives not built yet
    ready = "ready"
    failed = "failed"  # metadata kept when readable, but no preview could be built


class ArchiveKind(enum.StrEnum):
    jpeg = "jpeg"  # the album's JPEG originals, for the photographer
    raw = "raw"  # the album's RAW originals, for the photographer
    guest = "guest"  # what guests may take: JPEG originals, the web size of RAW-only shots


class ArchiveStatus(enum.StrEnum):
    pending = "pending"  # asked for, waiting for the worker (and for `not_before`)
    building = "building"
    ready = "ready"
    failed = "failed"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_email", "email", unique=True, postgresql_where=text("email IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Sign-in identifier (lowercase). The admin's comes from API_ADMIN_LOGIN.
    login: Mapped[str] = mapped_column(String(320), unique=True)
    # Optional contact address (password reset, invitations), unique when set.
    email: Mapped[str | None] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role"), default=Role.photographer)
    ftp_username: Mapped[str | None] = mapped_column(String(64), unique=True)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Profile photo: S3 key of the stored JPEG, NULL = initials. See avatar.py.
    avatar_key: Mapped[str | None] = mapped_column(String(255))
    # Public profile, shown to guests of the photographer's shared albums. See contact.py.
    bio: Mapped[str | None] = mapped_column(String(300))
    # Typed links ({"kind", "value"}, see contact.py): phone, e-mail, website, Instagram…
    links: Mapped[list] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # Import limits applied by the worker to JPEGs (NULL = no limit). See library/import_presets.py.
    import_max_px: Mapped[int | None] = mapped_column(Integer)
    import_max_bytes: Mapped[int | None] = mapped_column(BigInteger)
    # The worker files new photos into this album; NULL = camera roll. See albums.py.
    live_album_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("albums.id", ondelete="SET NULL", use_alter=True)
    )
    # Second factors, see mfa.py. The TOTP secret is encrypted (secrets_box) and only counts once
    # `totp_enabled_at` is set (before, it is an enrolment waiting for its first code).
    totp_secret: Mapped[str | None] = mapped_column(Text)
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Last 30 s step accepted, so a code works once.
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    email_2fa: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Consecutive wrong second-factor answers; too many lock the second step for a while.
    mfa_failures: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    mfa_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Last web sign-in (NULL = never). Sessions are deleted on sign-out, so they cannot tell.
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Session(Base):
    __tablename__ = "sessions"

    # sha256 of the cookie token: a DB leak does not leak usable sessions.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Album(Base):
    __tablename__ = "albums"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    # Public link /a/<share_slug> (NULL = not shared), optionally behind a password. See sharing.py.
    share_slug: Mapped[str | None] = mapped_column(String(60), unique=True)
    share_password_hash: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (
        UniqueConstraint("user_id", "sha256", name="photos_user_sha256_key"),
        Index("ix_photos_user_album_created", "user_id", "album_id", "created_at"),
        # Gallery pages: (sort_at, id) DESC per album, see albums.album_page().
        Index("ix_photos_user_album_sort", "user_id", "album_id", text("sort_at DESC"), text("id DESC")),
        # The worker's backfill of photos still waiting for their derivatives.
        Index("ix_photos_processing", "created_at", postgresql_where=text("status = 'processing'")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    original_name: Mapped[str] = mapped_column(Text)
    ftp_path: Mapped[str] = mapped_column(Text)
    s3_key: Mapped[str] = mapped_column(Text)
    # Everything below is written by the worker's derive step (see erclair_worker/media/derive.py).
    status: Mapped[PhotoStatus] = mapped_column(
        Enum(PhotoStatus, name="photo_status"), server_default=PhotoStatus.processing.value
    )
    thumb_key: Mapped[str | None] = mapped_column(Text)  # 800 px, no metadata
    web_key: Mapped[str | None] = mapped_column(Text)  # 1600 px, no metadata (viewer)
    blurhash: Mapped[str | None] = mapped_column(String(64))
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    camera_make: Mapped[str | None] = mapped_column(Text)
    camera_model: Mapped[str | None] = mapped_column(Text)
    lens: Mapped[str | None] = mapped_column(Text)
    focal_length: Mapped[float | None] = mapped_column(Double)  # mm, as set on the lens
    aperture: Mapped[float | None] = mapped_column(Double)  # f-number
    exposure_time: Mapped[float | None] = mapped_column(Double)  # seconds
    iso: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)  # display size, orientation applied
    height: Mapped[int | None] = mapped_column(Integer)
    album_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("albums.id", ondelete="SET NULL"))
    format: Mapped[PhotoFormat] = mapped_column(Enum(PhotoFormat, name="photo_format"))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Gallery order: capture time, else reception time.
    sort_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), Computed("COALESCE(taken_at, received_at)", persisted=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    @property
    def stem(self) -> str:
        """The uploaded file's name without its extension."""
        return self.original_name.rsplit(".", 1)[0]


class AlbumArchive(Base):
    """An album as a .zip, one per album and kind (see library/archives.py).

    The API asks for it (`pending`), the worker builds it into the library bucket, content-addressed by
    `fingerprint`, and deletes it once unused for `WORKER_ARCHIVE_RETENTION_DAYS`: a cache, never data.
    """

    __tablename__ = "album_archives"
    __table_args__ = (UniqueConstraint("album_id", "kind", name="album_archives_album_kind_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    album_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[ArchiveKind] = mapped_column(Enum(ArchiveKind, name="archive_kind"))
    status: Mapped[ArchiveStatus] = mapped_column(
        Enum(ArchiveStatus, name="archive_status"), server_default=ArchiveStatus.pending.value
    )
    # Not built before: photos still on their way when a live album stops.
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # What the last build holds (sha256 of its content lines) and where it is; kept while a new one is built.
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    s3_key: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    # Files in the archive, and how many the build in progress has written.
    file_count: Mapped[int | None] = mapped_column(Integer)
    done_files: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    built_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Last download: the retention counts from it (else from `built_at`).
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ImportEvent(Base):
    """One file received over FTP and what the worker did with it: the photographer's import log.

    Written by the worker next to the photo row; grouped into imports (sessions) on read, see
    journal.py. Unique per upload, so replaying a crashed ingest does not log the file twice.
    """

    __tablename__ = "import_events"
    __table_args__ = (
        UniqueConstraint("user_id", "ftp_path", "received_at", name="import_events_upload_key"),
        Index("ix_import_events_user_received", "user_id", "received_at", "id"),
        Index("ix_import_events_photo_id", "photo_id"),  # deleting a photo clears it here
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # When the camera finished the upload (the uploaded file's date), like photos.received_at.
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    file_name: Mapped[str] = mapped_column(Text)
    ftp_path: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)  # as uploaded
    outcome: Mapped[ImportOutcome] = mapped_column(Enum(ImportOutcome, name="import_outcome"))
    # Rejected files: `unsupported` (extension), `mismatch` (content does not match it),
    # `excluded` (a valid format the worker is set not to import, WORKER_IMPORT_EXTENSIONS) or
    # `incomplete` (the transfer never finished).
    reason: Mapped[str | None] = mapped_column(String(32))
    # Stored files: size after the import preset (smaller when the JPEG was fitted).
    stored_bytes: Mapped[int | None] = mapped_column(BigInteger)
    # The photo it became (stored) or already was (duplicate); NULL once deleted, or when rejected.
    photo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("photos.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkerInstance(Base):
    """A running ingest worker: its version and configuration, refreshed every few seconds.

    Written by the worker itself (one row per host, upserted on each pass, deleted on a clean
    shutdown), read by the admin's system page. Secrets are reported as set or not, never
    their value.
    """

    __tablename__ = "worker_instances"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)  # host name (container, pod)
    version: Mapped[str] = mapped_column(String(120))
    config: Mapped[list] = mapped_column(JSONB)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InstanceSetting(Base):
    """A deployment-wide setting changed from the admin space (see settings.py).

    Only for variables left unset in the environment: a variable that is set always wins.
    Written by the API, read by the API and by the worker (plain SQL).
    """

    __tablename__ = "instance_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Secret settings are stored encrypted (secrets_box.py), hence Text.
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Invitation(Base):
    """A single-use link inviting someone to create a photographer account (see invitations.py).

    Only the sha256 of the token is stored. The state is derived: accepted (`accepted_at`), revoked
    (`revoked_at`), expired (`expires_at` passed) or pending.
    """

    __tablename__ = "invitations"
    __table_args__ = (
        # One open invitation per address.
        Index(
            "ix_invitations_open_email",
            "email",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str | None] = mapped_column(String(120))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PasswordReset(Base):
    """A single-use link letting someone choose a new web password (see password_resets.py).

    Only the sha256 of the token is stored. Open until `used_at` is set or `expires_at` passes; a new request
    for the same account closes the previous links.
    """

    __tablename__ = "password_resets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Signup(Base):
    """An address waiting to be confirmed before its account exists (see accounts/signups.py).

    Only the sha256 of the token is stored. Rows live as long as their link: deleted once it has expired or
    the account is created, so an address that was never confirmed is not kept.
    """

    __tablename__ = "signups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EmailChange(Base):
    """An account's new address, waiting to be confirmed (see accounts/email_changes.py): one per account.

    Only the sha256 of the token is stored. The row goes once the address is confirmed or the link has expired.
    """

    __tablename__ = "email_changes"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailRequest(Base):
    """An e-mail a person can trigger (sign-up, new address, password reset, sign-in code), counted for a day by
    mail/limits.py.

    Who it concerns is only kept as a keyed hash: enough to count, not to read back.
    """

    __tablename__ = "mail_requests"
    __table_args__ = (Index("ix_mail_requests_at", "at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(16))  # signup | email_change | reset | code
    mailbox: Mapped[str] = mapped_column(String(64))  # who it is for
    account: Mapped[str | None] = mapped_column(String(64))  # whose it is, when there is one
    client: Mapped[str | None] = mapped_column(String(64))  # the visitor's address, when it is known
    # False: asked for and silently dropped. It counts against the visitor, not against what may be sent.
    sent: Mapped[bool] = mapped_column(Boolean)


class WebauthnCredential(Base):
    """A passkey or security key (YubiKey, Bitwarden…) registered as a second factor. See webauthn.py."""

    __tablename__ = "webauthn_credentials"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)  # COSE key
    sign_count: Mapped[int] = mapped_column(BigInteger, default=0)
    transports: Mapped[list] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecoveryCode(Base):
    """A single-use code to sign in when no second factor is at hand. Only its sha256 is stored."""

    __tablename__ = "recovery_codes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfaChallenge(Base):
    """A second step in progress. `kind` `login`: the password was right, the session is not open yet
    (the row id is the sha256 of the token the browser holds). `webauthn` and `email_setup`: an enrolment,
    one per account and kind. Short-lived and single-use."""

    __tablename__ = "mfa_challenges"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    webauthn_challenge: Mapped[bytes | None] = mapped_column(LargeBinary)
    email_code_hash: Mapped[str | None] = mapped_column(String(64))
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_sends: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditEvent(Base):
    """Append-only trail of security-relevant actions (see audit.py). No foreign keys: it outlives accounts."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_at", "at", "id"),
        Index("ix_audit_events_action", "action"),
        Index("ix_audit_events_actor_id", "actor_id"),
        Index("ix_audit_events_target_id", "target_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    action: Mapped[str] = mapped_column(String(48))
    outcome: Mapped[str] = mapped_column(String(8))  # success | failure | denied
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_login: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    target_login: Mapped[str | None] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(200))
    detail: Mapped[dict | None] = mapped_column(JSONB)
