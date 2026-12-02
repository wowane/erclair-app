"""Sign-up links sent by e-mail."""

import uuid

from flask import g, jsonify

from ...accounts import invitations
from ...auth.sessions import admin_required
from ...mail import transport
from ...observability import audit
from ...validation import parse
from ..schemas import InviteIn
from . import bp


@bp.get("/invitations")
@admin_required
def list_invitations():
    return jsonify(invitations=invitations.listing(), mail=transport.status())


@bp.post("/invitations")
@admin_required
def invite():
    data = parse(InviteIn)
    created = invitations.invite(g.user, data.email, data.name)
    audit.record("invitation.created", detail={"invitation_id": str(created["invitation"]["id"])})
    return jsonify(created), 201


@bp.post("/invitations/<uuid:invitation_id>/resend")
@admin_required
def resend_invitation(invitation_id: uuid.UUID):
    result = invitations.reissue(g.user, invitation_id)
    audit.record("invitation.resent", detail={"invitation_id": str(invitation_id)})
    return jsonify(result)


@bp.delete("/invitations/<uuid:invitation_id>")
@admin_required
def revoke_invitation(invitation_id: uuid.UUID):
    invitations.revoke(invitation_id)
    audit.record("invitation.revoked", detail={"invitation_id": str(invitation_id)})
    return jsonify(ok=True)
