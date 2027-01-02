"""What every page needs before anyone is signed in (the login page speaks the instance's language and shows
its identity)."""

from flask import Blueprint, Response, jsonify

from ..accounts import signups
from ..auth import password_resets
from ..errors import ApiError
from ..instance import branding, settings
from ..mail import banner as mail_banner

bp = Blueprint("instance", __name__, url_prefix="/api/public/instance")


@bp.get("")
def instance():
    return jsonify(
        locale=settings.get("locale"),
        password_reset=password_resets.available(),
        signup=signups.available(),
        analytics_script=settings.get("analytics_script"),
        brand=branding.view(),
    )


@bp.get("/assets/<name>")
def asset(name: str):
    """The instance's logos and icon. Public on purpose: the sign-in page and e-mails show them."""
    data, content_type = branding.asset(name)
    # The address carries the picture's fingerprint: it can be cached for good.
    return _picture(data, content_type, "public, max-age=31536000, immutable")


def _picture(data: bytes, content_type: str, cache: str) -> Response:
    headers = {"Cache-Control": cache, "X-Content-Type-Options": "nosniff"}
    return Response(data, content_type=content_type, headers=headers)


banner_bp = Blueprint("mail_banner", __name__, url_prefix="/api/public/mail")


@banner_bp.get("/banner")
def banner():
    """The picture the admin uploaded for the invitation e-mail. Public on purpose: a mail client cannot sign in.
    The built-in banners are static files of the web app."""
    custom = mail_banner.current()
    if custom is None:
        raise ApiError(404, "not_found", "No banner.")
    data, content_type = custom
    return _picture(data, content_type, "public, max-age=86400")
