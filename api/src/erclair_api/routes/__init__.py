"""The HTTP layer: one blueprint per area, the CSRF guard, error rendering and the health check.

Routes stay thin: parse the request (`schemas.py`, `validation.parse`), call a domain package,
record the audit event, answer JSON.
"""

import logging

from flask import Flask, jsonify, request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..accounts import housekeeping
from ..db import constraint_of, session_scope
from ..errors import ApiError
from ..integrations.sftpgo import SFTPGoError
from ..observability import metrics
from . import (
    admin,
    albums,
    auth,
    docs,
    email_change,
    instance,
    join,
    library,
    me,
    mfa,
    password_reset,
    photos,
    public,
    signup,
)

log = logging.getLogger("erclair_api")

BLUEPRINTS = (
    auth.bp,
    me.bp,
    mfa.bp,
    albums.bp,
    admin.bp,
    photos.bp,
    library.bp,
    public.bp,
    instance.bp,
    instance.banner_bp,
    join.bp,
    signup.bp,
    email_change.bp,
    password_reset.bp,
    docs.bp,
)


def init_app(app: Flask) -> None:
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)

    @app.before_request
    def require_json_for_writes():
        # CSRF guard: a cross-site <form> cannot send application/json without a preflight.
        is_write = request.method in ("POST", "PUT", "PATCH", "DELETE")
        if is_write and not request.is_json and request.content_length:
            raise ApiError(415, "json_required", "Content-Type must be application/json.")

    @app.after_request
    def clean_up(response):
        housekeeping.purge_sometimes()
        return response

    @app.errorhandler(ApiError)
    def on_api_error(e: ApiError):
        metrics.API_ERRORS.labels(e.code).inc()
        return jsonify(e.to_dict()), e.status

    @app.errorhandler(SFTPGoError)
    def on_sftpgo_error(e: SFTPGoError):
        log.exception("SFTPGo call failed")
        return jsonify(error="ftp_backend", message="The FTP server rejected the operation."), 502

    @app.errorhandler(IntegrityError)
    def on_conflict(e: IntegrityError):
        # Two requests at once: the checks passed, the database refused the second write.
        log.error("write refused by the database: constraint %s", constraint_of(e) or "unknown")
        return jsonify(error="conflict", message="Something else just changed this. Try again."), 409

    @app.errorhandler(404)
    def on_404(_):
        return jsonify(error="not_found", message="Resource not found."), 404

    @app.get("/api/health")
    def health():
        with session_scope() as db:
            db.execute(text("select 1"))
        # Always 200 while the database answers: restarting the API would not bring FTP or S3 back.
        return jsonify(
            status="ok",
            sftpgo=app.extensions["sftpgo"].health(),
            ingest=app.extensions["ingest_area"].health(),
            s3={"library": app.extensions["storage"].health()},
        )
