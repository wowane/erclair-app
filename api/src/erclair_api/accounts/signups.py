"""Open sign-up: anyone with an e-mail address creates their own photographer account (`API_SIGNUP_ENABLED`).

- The address comes first: a link is sent to it, and only that link opens the form that creates the account. Until
  then there is no account, no FTP access and no password stored.
- The token is 32 random bytes; only its sha256 is stored. The link works once and for `VALID_HOURS`. Opening it
  uses nothing up: mail scanners do it too.
- Asking never reveals whether an account exists: an address that has one gets no message, and the answer, the work
  done and the counts are the same. The message is sent in the background.
- It is closed while e-mail is not set up, and once the instance has `API_SIGNUP_MAX_ACCOUNTS` photographers.
- What may be sent is limited per mailbox, per visitor and per day (mail/limits.py). An earlier link keeps working
  when another one is asked for: otherwise anybody could cancel somebody else's.
- Every refusal about a link (unknown, expired, used, sign-up turned off) is the same 404.
"""

import hashlib
import logging
import secrets
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from flask import current_app
from sqlalchemy import delete, func, select, update

from ..db import session_scope
from ..db.models import Role, Signup, User
from ..errors import ApiError
from ..instance import branding, settings
from ..mail import banner, emails, limits, transport
from ..observability import metrics
from . import users

log = logging.getLogger("erclair_api.signups")

LINK_PATH = "/signup/"
VALID_HOURS = 24
_LOCK = 0x6572_7369_676E  # any number no other advisory lock of this database uses
# Names a stranger could use to pass for the instance. The admin can still give them out.
RESERVED_LOGINS = frozenset(
    [
        "abuse",
        "admin",
        "administrator",
        "api",
        "contact",
        "erclair",
        "help",
        "hostmaster",
        "info",
        "moderator",
        "no-reply",
        "noreply",
        "postmaster",
        "root",
        "security",
        "staff",
        "support",
        "sysadmin",
        "system",
        "webmaster",
    ]
)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _run_in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, daemon=True, name="signup-mail").start()


# -- open or not ------------------------------------------------------------------------


def _enabled() -> bool:
    return settings.get("signup_enabled") == "true"


def _accounts() -> int:
    with session_scope() as db:
        return db.scalar(select(func.count()).where(User.role == Role.photographer)) or 0


def _full() -> bool:
    return _accounts() >= int(settings.get("signup_max_accounts"))


def _admit(db, most: int) -> None:
    """The last word on the number of accounts, as the new one is written: sign-ups sent together all pass `_full`.
    The lock is held for that write only, never while the FTP server is called."""
    db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    if (db.scalar(select(func.count()).where(User.role == Role.photographer)) or 0) >= most:
        raise _closed()


def blocker() -> str | None:
    """Why nobody can sign up right now (`disabled`, `mail`, `full`), or None when they can."""
    if not _enabled():
        return "disabled"
    if not transport.load().ready:
        return "mail"
    return "full" if _full() else None


def available() -> bool:
    """Whether the login page offers to create an account."""
    return blocker() is None


def status() -> dict:
    """What the admin sees next to the settings: is it open, and how much of each limit is used."""
    with session_scope() as db:
        sent = limits.sent_today(db)
    return {
        "blocker": blocker(),
        "accounts": _accounts(),
        "emails_today": sent["signups"],
        "all_emails_today": sent["total"],
        # Without trusted proxies every visitor has the same address: there is no limit per visitor.
        "limits_visitors": bool(current_app.config["CFG"].trusted_proxies),
    }


def _closed() -> ApiError:
    return ApiError(403, "signup_closed", "This instance does not accept new accounts.")


# -- asking for the link ----------------------------------------------------------------


def purge(db) -> None:
    """An address nobody confirmed is not kept."""
    db.execute(delete(Signup).where(Signup.expires_at <= _now()))


def request(email: str, client: str | None) -> uuid.UUID | None:
    """Send a link to this address, unless it has an account. Returns the sign-up's id, or None when it was dropped
    because the mailbox was asked for too often: the caller's answer must not tell."""
    if not available():
        raise _closed()
    metrics.SIGNUPS.labels("requested").inc()
    email = email.strip().lower()
    token = secrets.token_urlsafe(32)
    with session_scope() as db:
        refused = limits.reserve(db, "signup", to=email, client=client)
        if refused is None:
            purge(db)
            signup = Signup(
                id=uuid.uuid4(),
                email=email,
                token_hash=_hash(token),
                expires_at=_now() + timedelta(hours=VALID_HOURS),
            )
            db.add(signup)
        registered = db.scalar(select(User.id).where(User.email == email)) is not None
    if refused == "client":
        raise ApiError(
            429, "signup_too_many", "Too many requests from your network. Wait an hour, then try again."
        )
    if refused in ("signups", "total"):
        raise ApiError(429, "signup_daily_limit", "Too many people signed up today. Try again tomorrow.")
    if refused:
        return None
    subject, text, html = emails.signup(
        settings.get("locale"),
        settings.get("public_url") + LINK_PATH + token,
        VALID_HOURS,
        banner.url(settings.get("public_url")),
        branding.current(),
    )
    cfg = transport.load()  # read here: the thread has no request, hence no settings

    def deliver() -> None:
        if registered:
            return
        try:
            transport.send(email, subject, text, html, cfg, kind="signup")
        except transport.MailError as e:  # no address, no link in the log
            log.warning("sign-up e-mail not sent: %s", e.code)
        else:
            metrics.SIGNUPS.labels("sent").inc()

    _run_in_background(deliver)
    return signup.id


# -- following it -----------------------------------------------------------------------


def _invalid() -> ApiError:
    metrics.SIGNUPS.labels("invalid").inc()
    return ApiError(404, "invalid_signup", "This sign-up link is not valid.")


def preview(token: str) -> dict:
    """What the form shows before anything is entered."""
    with session_scope() as db:
        email = db.scalar(
            select(Signup.email).where(
                Signup.token_hash == _hash(token), Signup.used_at.is_(None), Signup.expires_at > _now()
            )
        )
    if email is None or not _enabled():
        raise _invalid()
    return {"email": email}


def _release(signup_id: uuid.UUID) -> None:
    with session_scope() as db:
        db.execute(update(Signup).where(Signup.id == signup_id).values(used_at=None))


def accept(token: str, name: str, login: str, password: str) -> tuple[User, dict]:
    """Create the account. The link is claimed first, atomically, so it works once even when two requests race; it
    is released if the account cannot be created (login taken…)."""
    preview(token)
    if login.strip().lower() in RESERVED_LOGINS:
        raise ApiError(409, "login_reserved", "This login is reserved: choose another one.", field="login")
    if _full():
        raise _closed()
    with session_scope() as db:
        claimed = db.execute(
            update(Signup)
            .where(Signup.token_hash == _hash(token), Signup.used_at.is_(None), Signup.expires_at > _now())
            .values(used_at=_now())
            .returning(Signup.id, Signup.email)
        ).first()
    if claimed is None:
        raise _invalid()
    signup_id, email = claimed
    most = int(settings.get("signup_max_accounts"))
    try:
        created = users.create_photographer(
            name, login, email, web_password=password, admit=lambda db: _admit(db, most)
        )
    except Exception:
        _release(signup_id)
        raise
    with session_scope() as db:
        db.execute(delete(Signup).where(Signup.email == email))
        user = db.get_one(User, created["user"]["id"])
    metrics.SIGNUPS.labels("completed").inc()
    return user, created["credentials"]
