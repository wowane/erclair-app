"""The admin space's API: one blueprint, one module per subject.

- `users`: photographer accounts (create, edit, suspend, passwords, second factors, delete) and their space
- `invitations`: sign-up links sent by e-mail
- `instance`: instance settings, system page, e-mail banner, template preview and test message
- `audit_trail`: the audit log and its export
"""

from flask import Blueprint

bp = Blueprint("admin", __name__, url_prefix="/api/admin")

# The routes register themselves on `bp` when their module is imported.
from . import audit_trail, instance, invitations, users  # noqa: E402, F401
