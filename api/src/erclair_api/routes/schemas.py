import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ..accounts import contact
from ..library.photos import DELETE_MAX
from ..validation import is_email

# Raw size accepted for the bio; `contact.clean_bio` enforces `contact.BIO_MAX` once line breaks are normalised.
BIO_INPUT_MAX = 1000


class LoginIn(BaseModel):
    login: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class MfaPasswordIn(BaseModel):
    """Managing second factors asks for the password again."""

    password: str = Field(min_length=1, max_length=200)


class MfaCodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class MfaTokenIn(BaseModel):
    mfa_token: str = Field(min_length=1, max_length=200)


class MfaVerifyIn(MfaTokenIn):
    method: Literal["passkey", "totp", "email", "recovery"]
    code: str = Field(default="", max_length=64)
    # What `navigator.credentials.get()` returned, binary values in base64url (method `passkey`).
    credential: dict | None = None


class PasskeyAddIn(BaseModel):
    name: str = Field(default="", max_length=80)
    # What `navigator.credentials.create()` returned, binary values in base64url.
    credential: dict


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class AvatarIn(BaseModel):
    # Base64 of the JPEG the browser cropped and resized (JSON only: see the CSRF guard).
    image: str = Field(min_length=1, max_length=700_000)


def _email_address(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not is_email(v):
        raise ValueError("Invalid email address.")
    return v


class CreateUserIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    login: str = Field(min_length=1, max_length=64)
    email: str | None = Field(default=None, max_length=320)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        return _email_address(v)


class EmailIn(BaseModel):
    email: str | None = Field(default=None, max_length=320)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        return _email_address(v)


class ProfileIn(BaseModel):
    """The name and the public profile, replaced as a whole: an empty field is removed."""

    name: str = Field(min_length=2, max_length=120)
    bio: str | None = Field(default=None, max_length=BIO_INPUT_MAX)
    links: list[dict] = Field(default_factory=list, max_length=contact.LINKS_MAX + 4)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("At least 2 characters.")
        return v

    @field_validator("bio")
    @classmethod
    def _bio(cls, v: str | None) -> str | None:
        return contact.clean_bio(v)

    @field_validator("links")
    @classmethod
    def _links(cls, v: list[dict]) -> list[dict]:
        return contact.clean_links(v)


class ImportPresetIn(BaseModel):
    preset: str = Field(min_length=1, max_length=32)


class AlbumRenameIn(BaseModel):
    name: str = Field(max_length=120)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        if len(v.strip()) < 2:
            raise ValueError("At least 2 characters.")
        return v.strip()


class AlbumIn(AlbumRenameIn):
    live: bool = False


class LiveAlbumIn(BaseModel):
    album_id: uuid.UUID | None


class PhotoIdsIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=DELETE_MAX)


class UpdateUserIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    disabled: bool | None = None


class ShareIn(BaseModel):
    """Absent fields are kept (see sharing.update_share); `password: null` removes the password."""

    slug: str | None = Field(default=None, max_length=60)
    password: str | None = Field(default=None, max_length=100)


class UnlockIn(BaseModel):
    password: str = Field(min_length=1, max_length=100)


class InviteIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    name: str | None = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if (address := _email_address(v)) is None:
            raise ValueError("Invalid email address.")
        return address


class AcceptInvitationIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=10, max_length=200)


class SignupIn(BaseModel):
    email: str = Field(min_length=1, max_length=320)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip()
        if not is_email(v):
            raise ValueError("Invalid email address.")
        return v


class PasswordResetRequestIn(BaseModel):
    # A login or an e-mail address.
    identifier: str = Field(min_length=1, max_length=320)


class PasswordResetIn(BaseModel):
    new_password: str = Field(min_length=10, max_length=200)


class BannerIn(BaseModel):
    # Base64 of the PNG or JPEG (JSON only: see the CSRF guard).
    image: str = Field(min_length=1, max_length=450_000)


class BrandImageIn(BaseModel):
    # Base64 of the PNG.
    image: str = Field(min_length=1, max_length=720_000)


class MailPreviewIn(BaseModel):
    html: str = Field(default="", max_length=100_000)
    kind: Literal["invitation", "reset"] = "invitation"


class MailTestIn(BaseModel):
    to: str | None = Field(default=None, max_length=320)

    @field_validator("to")
    @classmethod
    def _to(cls, v: str | None) -> str | None:
        return _email_address(v)


class SettingsIn(BaseModel):
    """Partial update: only the keys present change. `null` restores the default (a secret: removes it)."""

    locale: str | None = Field(default=None, max_length=16)
    camera_timezone: str | None = Field(default=None, max_length=64)
    public_url: str | None = Field(default=None, max_length=300)
    invitation_days: str | None = Field(default=None, max_length=3)
    require_2fa: str | None = Field(default=None, max_length=5)
    signup_enabled: str | None = Field(default=None, max_length=5)
    signup_daily_emails: str | None = Field(default=None, max_length=6)
    signup_max_accounts: str | None = Field(default=None, max_length=6)
    mail_daily_limit: str | None = Field(default=None, max_length=6)
    invitation_email_html: str | None = Field(default=None, max_length=100_000)
    reset_email_html: str | None = Field(default=None, max_length=100_000)
    analytics_script: str | None = Field(default=None, max_length=20_000)
    mail_provider: str | None = Field(default=None, max_length=16)
    mail_from: str | None = Field(default=None, max_length=320)
    smtp_host: str | None = Field(default=None, max_length=253)
    smtp_port: str | None = Field(default=None, max_length=5)
    smtp_security: str | None = Field(default=None, max_length=16)
    smtp_user: str | None = Field(default=None, max_length=255)
    smtp_password: str | None = Field(default=None, max_length=500)
    mail_api_url: str | None = Field(default=None, max_length=300)
    mail_api_key: str | None = Field(default=None, max_length=500)
    brand_name: str | None = Field(default=None, max_length=40)
    brand_tagline: str | None = Field(default=None, max_length=120)
    brand_logo_name: str | None = Field(default=None, max_length=5)
    theme: str | None = Field(default=None, max_length=16)
    theme_colors: str | None = Field(default=None, max_length=30)
    footer_text: str | None = Field(default=None, max_length=160)
    footer_links: str | None = Field(default=None, max_length=2000)
    footer_signature: str | None = Field(default=None, max_length=5)

    @field_validator(
        "smtp_port",
        "invitation_days",
        "signup_daily_emails",
        "signup_max_accounts",
        "mail_daily_limit",
        mode="before",
    )
    @classmethod
    def _number_as_text(cls, v):
        return str(v) if isinstance(v, int) and not isinstance(v, bool) else v
