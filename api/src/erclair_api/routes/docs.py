"""Interactive API documentation (Swagger UI), off by default (API_SWAGGER_ENABLED), admin only: the page and the spec follow the session cookie."""

from flask import Blueprint, Response, current_app, jsonify

from ..auth.sessions import admin_required
from ..errors import ApiError
from .openapi import build_spec

bp = Blueprint("openapi", __name__, url_prefix="/api")


@bp.before_request
def only_when_enabled():
    # Off unless API_SWAGGER_ENABLED=true: the routes then do not exist, even for an admin.
    if not current_app.config["CFG"].swagger_api_enabled:
        raise ApiError(404, "not_found", "Resource not found.")


# Swagger UI is loaded from a pinned CDN release: nothing to bundle, and the page is for admins only.
_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>erclair API</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui.css"></head>
<body><div id="ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui-bundle.js"></script>
<script>SwaggerUIBundle({url: "/api/openapi.json", dom_id: "#ui", persistAuthorization: false});</script>
</body></html>"""


@bp.get("/openapi.json")
@admin_required
def spec():
    """The OpenAPI 3.1 description of this API, generated from its routes."""
    return jsonify(build_spec(current_app))


@bp.get("/docs")
@admin_required
def docs():
    """Swagger UI over /api/openapi.json."""
    return Response(_PAGE, content_type="text/html; charset=utf-8", headers={"X-Robots-Tag": "noindex"})
