"""Inviting new photographers: a single-use link, optionally sent by e-mail.

- The token is 32 random bytes; only its sha256 is stored, so the link cannot be rebuilt later:
  re-sending an invitation issues a new token (the old link stops working).
- An invitation is open until it is accepted or revoked, and valid until `expires_at`.
- The invited address is fixed by the admin and becomes the account's e-mail; the person chooses their
  name, login and password. Nothing secret travels by e-mail but the link itself.
- Every refusal about a link (unknown, expired, used, revoked) is the same 404: no way to tell them apart.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from ..db import session_scope
from ..db.models import Invitation, Role, User
from ..errors import ApiError
from ..instance import branding, settings
from ..mail import banner, emails, transport
from . import users

LINK_PATH = "/invite/"


def valid_days() -> int:
    return int(settings.get("invitation_days"))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def status_of(inv: Invitation, now: datetime | None = None) -> str:
    if inv.accepted_at:
        return "accepted"
    if inv.revoked_at:
        return "revoked"
    return "expired" if inv.expires_at <= (now or _now()) else "pending"


def serialize(inv: Invitation) -> dict:
    return {
        "id": str(inv.id),
        "email": inv.email,
        "name": inv.name,
        "status": status_of(inv),
        "created_at": inv.created_at.isoformat(),
        "expires_at": inv.expires_at.isoformat(),
        "last_sent_at": inv.last_sent_at.isoformat() if inv.last_sent_at else None,
        "accepted_at": inv.accepted_at.isoformat() if inv.accepted_at else None,
    }


def link_for(token: str) -> str:
    return settings.get("public_url") + LINK_PATH + token


def _deliver(inv_id, inviter: User, email: str, link: str) -> dict:
    """Send the e-mail when sending is set up. A failure never loses the invitation: the admin can copy the link."""
    if not transport.load().ready:
        return {"status": "not_configured"}
    subject, text, html = emails.invitation(
        settings.get("locale"),
        inviter.name,
        link,
        valid_days(),
        settings.get("invitation_email_html"),
        banner.url(settings.get("public_url")),
        branding.current(),
    )
    try:
        transport.send(email, subject, text, html, kind="invitation")
    except transport.MailError as e:
        return {"status": "failed", "error": e.code, "message": e.message}
    with session_scope() as db:
        db.get_one(Invitation, inv_id).last_sent_at = _now()
    return {"status": "sent"}


def invite(inviter: User, email: str, name: str | None) -> dict:
    """Create an invitation. Returns `{invitation, link, email}`; the link is only ever shown now."""
    email = email.strip().lower()
    name = (name or "").strip() or None
    token = secrets.token_urlsafe(32)
    with session_scope() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            raise ApiError(409, "email_taken", "An account already uses this email.", field="email")
        open_one = db.scalar(
            select(Invitation).where(
                Invitation.email == email, Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None)
            )
        )
        if open_one is not None:
            if status_of(open_one) == "pending":
                raise ApiError(
                    409, "invitation_pending", "This address already has a pending invitation.", field="email"
                )
            open_one.revoked_at = _now()  # expired: make room for the new one
            db.flush()
        inv = Invitation(
            email=email,
            name=name,
            token_hash=_hash(token),
            invited_by=inviter.id,
            expires_at=_now() + timedelta(days=valid_days()),
        )
        db.add(inv)
        db.flush()
        inv_id = inv.id
    link = link_for(token)
    delivery = _deliver(inv_id, inviter, email, link)
    return {"invitation": serialize(_get(inv_id)), "link": link, "email": delivery}


def _get(inv_id) -> Invitation:
    with session_scope() as db:
        inv = db.get(Invitation, inv_id)
    if inv is None:
        raise ApiError(404, "not_found", "Invitation not found.")
    return inv


def reissue(inviter: User, inv_id) -> dict:
    """New link (the previous one stops working) and a fresh validity period; sent again by e-mail when possible."""
    token = secrets.token_urlsafe(32)
    with session_scope() as db:
        inv = db.get(Invitation, inv_id)
        if inv is None:
            raise ApiError(404, "not_found", "Invitation not found.")
        if inv.accepted_at or inv.revoked_at:
            raise ApiError(409, "invitation_closed", "This invitation was already used or revoked.")
        if db.scalar(select(User.id).where(User.email == inv.email)):
            raise ApiError(409, "email_taken", "An account already uses this email.", field="email")
        inv.token_hash = _hash(token)
        inv.expires_at = _now() + timedelta(days=valid_days())
        email = inv.email
    link = link_for(token)
    delivery = _deliver(inv_id, inviter, email, link)
    return {"invitation": serialize(_get(inv_id)), "link": link, "email": delivery}


def revoke(inv_id) -> None:
    with session_scope() as db:
        inv = db.get(Invitation, inv_id)
        if inv is None:
            raise ApiError(404, "not_found", "Invitation not found.")
        if inv.accepted_at:
            raise ApiError(409, "invitation_closed", "This invitation was already used.")
        inv.revoked_at = inv.revoked_at or _now()


def listing() -> list[dict]:
    """Open invitations first (newest first), then the history."""
    with session_scope() as db:
        rows = db.scalars(select(Invitation).order_by(Invitation.created_at.desc())).all()
    items = [serialize(r) for r in rows]
    order = {"pending": 0, "expired": 1, "accepted": 2, "revoked": 3}
    return sorted(items, key=lambda i: order[i["status"]])


def _usable(token: str) -> Invitation:
    with session_scope() as db:
        inv = db.scalar(select(Invitation).where(Invitation.token_hash == _hash(token)))
    if inv is None or status_of(inv) != "pending":
        raise ApiError(404, "invalid_invitation", "This invitation link is not valid.")
    return inv


def preview(token: str) -> dict:
    """What the sign-up page shows before anything is entered."""
    inv = _usable(token)
    return {"email": inv.email, "name": inv.name, "expires_at": inv.expires_at.isoformat()}


def accept(token: str, name: str, login: str, password: str) -> tuple[User, dict]:
    """Create the account. The invitation is claimed first, atomically, so a link works only once even
    when two requests race; it is released again if the account cannot be created (login taken…)."""
    with session_scope() as db:
        claimed = db.execute(
            update(Invitation)
            .where(
                Invitation.token_hash == _hash(token),
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > _now(),
            )
            .values(accepted_at=_now())
            .returning(Invitation.id, Invitation.email)
        ).first()
    if claimed is None:
        raise ApiError(404, "invalid_invitation", "This invitation link is not valid.")
    inv_id, email = claimed
    try:
        created = users.create_photographer(name, login, email, web_password=password)
    except Exception:
        with session_scope() as db:
            db.get_one(Invitation, inv_id).accepted_at = None
        raise
    with session_scope() as db:
        db.get_one(Invitation, inv_id).user_id = created["user"]["id"]
        user = db.get_one(User, created["user"]["id"])
    assert user.role == Role.photographer
    return user, created["credentials"]
