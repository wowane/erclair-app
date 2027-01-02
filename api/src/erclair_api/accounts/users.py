"""Business logic around users: keeps the app DB and SFTPGo in sync."""

import re
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import mfa, password_resets
from ..auth.sessions import revoke_user_sessions
from ..db import constraint_of, session_scope
from ..db.models import Role, User
from ..errors import ApiError
from ..security.passwords import (
    generate_ftp_password,
    generate_web_password,
    hash_password,
    looks_like_ftp_password,
    verify_password,
)
from ..serializers import serialize_user
from ..services import ingest_area, sftpgo, storage

# One identifier for the web sign-in and the camera's FTP account: typed on a camera, so plain characters only.
LOGIN_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")


def raise_reserved_password(field: str) -> None:
    raise ApiError(
        400,
        "password_reserved",
        "This password has the shape of a camera (FTP) password: choose a different one.",
        field=field,
    )


def create_photographer(
    name: str,
    login: str,
    email: str | None,
    web_password: str | None = None,
    admit: Callable[[Session], None] | None = None,
) -> dict:
    """`web_password` is the one the person chose (invitation); omitted, one is generated for the admin to hand over.
    `admit` may still refuse, in the transaction that writes the account.

    The login is also the FTP username (and the SFTPGo account name): the person has one identifier."""
    login = login.strip().lower()
    email = (email or "").strip().lower() or None
    if not LOGIN_RE.match(login):
        raise ApiError(
            400,
            "invalid_login",
            "3 to 32 characters: lowercase letters, digits, dot, dash or underscore.",
            field="login",
        )

    if web_password is not None and looks_like_ftp_password(web_password):
        raise_reserved_password("password")
    with session_scope() as db:
        if db.scalar(select(User.id).where((User.login == login) | (User.ftp_username == login))):
            raise ApiError(409, "login_taken", "An account already uses this login.", field="login")
        if email and db.scalar(select(User.id).where(User.email == email)):
            raise ApiError(409, "email_taken", "An account already uses this email.", field="email")
    if sftpgo().get_user(login):
        raise ApiError(409, "login_taken", "An account already uses this login.", field="login")

    user_id = uuid.uuid4()
    chosen = web_password is not None
    web_password = web_password or generate_web_password()
    ftp_password = generate_ftp_password()

    # SFTPGo first, then DB; undo SFTPGo if the DB write fails.
    sftpgo().create_user(login, ftp_password, str(user_id))
    try:
        with session_scope() as db:
            user = User(
                id=user_id,
                login=login,
                email=email,
                name=name.strip(),
                password_hash=hash_password(web_password),
                role=Role.photographer,
                ftp_username=login,
            )
            if admit:
                admit(db)
            db.add(user)
    except IntegrityError as e:  # taken since the check above
        sftpgo().delete_user(login)
        field = "email" if "email" in constraint_of(e) else "login"
        raise ApiError(409, f"{field}_taken", f"An account already uses this {field}.", field=field) from None
    except Exception:
        sftpgo().delete_user(login)
        raise

    return {
        "user": serialize_user(user),
        "credentials": {"ftp_password": ftp_password}
        if chosen
        else {"web_password": web_password, "ftp_password": ftp_password},
    }


def get_user(user_id) -> User:
    with session_scope() as db:
        user = db.get(User, user_id)
    if user is None:
        raise ApiError(404, "not_found", "User not found.")
    return user


def rename_user(user: User, name: str) -> User:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.name = name.strip()
        return row


def rotate_ftp_password(user: User) -> str:
    if not user.ftp_username:
        raise ApiError(400, "no_ftp_account", "This account has no FTP access.")
    password = generate_ftp_password()
    sftpgo().set_password(user.ftp_username, password)
    return password


def reset_web_password(user: User) -> str:
    password = generate_web_password()
    with session_scope() as db:
        db.get_one(User, user.id).password_hash = hash_password(password)
        password_resets.close_open(user.id, db)
    revoke_user_sessions(user.id)
    return password


def sync_admin(login: str, password: str, email: str) -> str:
    """Make the admin match the deployment configuration (the source of truth).

    Creates the account when missing; otherwise aligns login, e-mail and password, re-enables it and,
    when the password changed, signs it out everywhere. Returns what was done, for the log.
    Raises ValueError when the login or e-mail belongs to another account.
    """
    email_or_none = email or None
    with session_scope() as db:
        admins = db.scalars(select(User).where(User.role == Role.admin).order_by(User.created_at)).all()
        user = next((u for u in admins if u.login == login), admins[0] if admins else None)
        taken = db.scalar(select(User.id).where(User.login == login))
        if taken and (user is None or taken != user.id):
            raise ValueError(f"login {login!r} already belongs to another account")
        if email_or_none:
            taken = db.scalar(select(User.id).where(User.email == email_or_none))
            if taken and (user is None or taken != user.id):
                raise ValueError("the e-mail already belongs to another account")  # logged: no address
        if user is None:
            db.add(
                User(
                    login=login,
                    email=email_or_none,
                    name="Admin",
                    password_hash=hash_password(password),
                    role=Role.admin,
                )
            )
            return f"Created admin {login}"
        changes = []
        if user.login != login:
            user.login = login
            changes.append("login")
        if user.email != email_or_none:
            user.email = email_or_none
            changes.append("email")
        if user.disabled:
            user.disabled = False
            changes.append("re-enabled")
        password_changed = not verify_password(user.password_hash, password)
        if password_changed:
            user.password_hash = hash_password(password)
            changes.append("password")
        user_id = user.id
    if password_changed:
        revoke_user_sessions(user_id)
    if not changes:
        return f"Admin {login} is up to date"
    return f"Updated admin {login} from configuration ({', '.join(changes)})"


def set_disabled(user: User, disabled: bool) -> User:
    if user.ftp_username:
        sftpgo().set_enabled(user.ftp_username, not disabled)
    with session_scope() as db:
        user = db.get_one(User, user.id)
        user.disabled = disabled
    if disabled:
        revoke_user_sessions(user.id)
    return user


def delete_user(user: User) -> None:
    """FTP account first (stops new uploads), then files, then the DB rows (photos cascade)."""
    if user.ftp_username:
        sftpgo().delete_user(user.ftp_username)
        ingest_area().delete(user.ftp_username)
    storage().delete_library(str(user.id))
    with session_scope() as db:
        db.delete(db.get_one(User, user.id))


def set_email(db, row: User, email: str | None) -> None:
    """Give the account another address (see email_changes.py, which has it confirmed first)."""
    if row.email == email:
        return
    if email and db.scalar(select(User.id).where(User.email == email, User.id != row.id)):
        raise ApiError(409, "email_taken", "An account already uses this email.", field="email")
    password_resets.close_open(row.id, db)  # a link sent to the old address must not work any more
    mfa.email_changed(db, row)  # nor a sign-in code
    row.email = email
    db.flush()


def change_password(user: User, current: str, new: str) -> None:
    """A person's own web password. The admin's comes from the deployment configuration."""
    if user.role == Role.admin:
        raise ApiError(
            403,
            "password_managed_by_config",
            "The admin password is set by the deployment configuration (API_ADMIN_PASSWORD).",
        )
    if not verify_password(user.password_hash, current):
        raise ApiError(400, "wrong_password", "Current password is incorrect.", field="current_password")
    if looks_like_ftp_password(new):
        raise_reserved_password("new_password")
    with session_scope() as db:
        db.get_one(User, user.id).password_hash = hash_password(new)
        password_resets.close_open(user.id, db)
