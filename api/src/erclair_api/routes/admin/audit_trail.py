"""The audit trail and its export."""

from datetime import UTC, datetime

from flask import Response, jsonify, request

from ...auth.sessions import admin_required
from ...errors import ApiError
from ...observability import audit
from ..common import paging
from . import bp


@bp.get("/audit")
@admin_required
def audit_events():
    """The audit trail, newest first. Filters: `action`, `user` (actor or target login), `since`, `until`."""
    limit, cursor = paging(50)
    return jsonify(audit.listing(limit, cursor, *_audit_filters()))


@bp.get("/audit/export")
@admin_required
def audit_export():
    """Download the audit trail (same filters) as `csv` or `jsonl`. The download is itself recorded."""
    fmt = request.args.get("format", "csv")
    if fmt not in ("csv", "jsonl"):
        raise ApiError(400, "invalid_input", "Format must be csv or jsonl.", field="format")
    filters = _audit_filters()
    audit.record("audit.exported", detail={"format": fmt, "action": filters[0], "user": filters[1]})
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    response = Response(
        audit.export(fmt, *filters),
        mimetype="text/csv" if fmt == "csv" else "application/x-ndjson",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="erclair-audit-{stamp}.{fmt}"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _audit_filters():
    return (
        audit.check_action(request.args.get("action")),
        request.args.get("user") or None,
        audit.parse_date(request.args.get("since"), "since"),
        audit.parse_date(request.args.get("until"), "until"),
    )
