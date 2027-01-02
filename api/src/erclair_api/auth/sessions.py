"""Cookie sessions stored in Postgres, plus the guards of the routes: @login_required, @admin_required, and
@library_token_required for the one a scheduled job calls."""

import hmac
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps
from typing import Literal

from flask import current_app, g, request
from sqlalchemy import delete, select

from ..db import session_scope
from ..db.models import Role, Session, User
from ..errors import ApiError
from ..observability import audit
from ..security.passwords import new_session_token, session_id_from_token
from . import mfa

COOKIE = "erclair_session"


def open_session(user: User) -> tuple[str, datetime]:
    token, sid = new_session_token()
    expires = datetime.now(UTC) + timedelta(days=current_app.config["CFG"].session_days)
    with session_scope() as db:
        db.add(Session(id=sid, user_id=user.id, expires_at=expires))
        db.get_one(User, user.id).last_login_at = datetime.now(UTC)
    return token, expires


def close_session(token: str | None) -> None:
    if token:
        with session_scope() as db:
            db.execute(delete(Session).where(Session.id == session_id_from_token(token)))


def revoke_user_sessions(user_id) -> None:
    with session_scope() as db:
        db.execute(delete(Session).where(Session.user_id == user_id))


def set_cookie(response, token: str, expires: datetime):
    response.set_cookie(
        COOKIE,
        token,
        expires=expires,
        httponly=True,
        samesite="Lax",
        secure=current_app.config["CFG"].cookie_secure,
        path="/",
    )
    return response


def current_user() -> User | None:
    if "user" in g:
        return g.user
    g.user = None
    token = request.cookies.get(COOKIE)
    if token:
        with session_scope() as db:
            row = db.execute(
                select(User, Session.expires_at)
                .join(Session, Session.user_id == User.id)
                .where(Session.id == session_id_from_token(token))
            ).first()
        if row and row[1] > datetime.now(UTC) and not row[0].disabled:
            g.user = row[0]
    return g.user


# What an account that must still set up a second factor can reach (see auth/mfa): who it is, and the setup itself.
_SETUP_PATHS = ("/api/auth/me", "/api/me/mfa")


Access = Literal["user", "admin", "token"]

# What each guard returned, and who it lets in.
_guarded: dict[Callable, Access] = {}


def access_of(view: Callable) -> Access | None:
    """Who a view lets in (None: anyone), looking through the decorators stacked on its guard."""
    layer: Callable | None = view
    while layer is not None:
        if layer in _guarded:
            return _guarded[layer]
        layer = getattr(layer, "__wrapped__", None)
    return None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            raise ApiError(401, "unauthenticated", "Authentication required.")
        if not request.path.startswith(_SETUP_PATHS) and mfa.setup_required(g.user):
            raise ApiError(403, "mfa_setup_required", "Set up a second factor to continue.")
        return fn(*args, **kwargs)

    _guarded[wrapper] = access_of(fn) or "user"  # stacked on admin_required, it stays "admin"
    return wrapper


def admin_required(fn):
    @login_required
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if g.user.role != Role.admin:
            audit.record(
                "access.denied", outcome=audit.DENIED, detail={"method": request.method, "path": request.path}
            )
            raise ApiError(403, "forbidden", "Admin only.")
        return fn(*args, **kwargs)

    _guarded[wrapper] = "admin"
    return wrapper


def library_token_required(fn):
    """Lets in whoever sends `API_LIBRARY_EXPIRED_TOKEN` as a bearer token, and nobody else: a session, the admin's
    included, opens nothing here. Without that variable the route does not exist."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        expected = current_app.config["CFG"].library_expired_token
        if not expected:
            raise ApiError(404, "not_found", "Resource not found.")
        sent = request.authorization
        token = (sent.token or "") if sent and sent.type == "bearer" else ""
        if not hmac.compare_digest(token.encode(), expected.encode()):
            raise ApiError(401, "unauthenticated", "A valid bearer token is required.")
        return fn(*args, **kwargs)

    _guarded[wrapper] = "token"
    return wrapper
