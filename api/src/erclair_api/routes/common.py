"""What several blueprints share."""

from flask import redirect, request

from ..services import storage

# Signed URLs live 5 minutes: let the browser reuse the redirect for a bit less than that,
# so the 8-second live refresh of the space does not re-download every picture.
# Derivatives (thumb, web) carry no metadata at all: no GPS leaks through them.
REDIRECT_MAX_AGE = 240


def signed_redirect(key: str, filename: str, inline: bool):
    """302 to a short-lived signed S3 URL."""
    response = redirect(storage().signed_url(key, filename, inline), code=302)
    response.headers["Cache-Control"] = f"private, max-age={REDIRECT_MAX_AGE}"
    return response


def paging(default_limit: int, cursor: str = "cursor") -> tuple[int, str | None]:
    """The `limit` and cursor query parameters of a paged listing."""
    return request.args.get("limit", default_limit, type=int), request.args.get(cursor)
