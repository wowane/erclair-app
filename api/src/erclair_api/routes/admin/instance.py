"""The instance itself: settings, system page, identity pictures, and the e-mails it sends."""

from flask import current_app, g, jsonify

from ...accounts import invitations, signups
from ...auth import password_resets
from ...auth.sessions import admin_required
from ...errors import ApiError
from ...instance import branding, settings, system
from ...mail import banner, emails, transport
from ...observability import audit
from ...validation import parse
from ..schemas import BannerIn, BrandImageIn, MailPreviewIn, MailTestIn, SettingsIn
from . import bp


@bp.get("/system")
@admin_required
def system_overview():
    """Version and configuration of the API and of every worker (secret values never included)."""
    return jsonify(system.overview(current_app.config["CFG"]))


@bp.get("/settings")
@admin_required
def get_settings():
    """Instance settings with where each value comes from (`env` = locked by the deployment), and what open sign-up
    makes of them: whether it is open, and how much of each limit is used."""
    return jsonify(settings=settings.listing(), signup=signups.status())


@bp.put("/settings")
@admin_required
def put_settings():
    changes = parse(SettingsIn).model_dump(exclude_unset=True)
    result = settings.update(changes)
    audit.record("settings.updated", detail={"keys": sorted(changes)})  # names only: a value may be a secret
    return jsonify(settings=result)


@bp.put("/branding/<name>")
@admin_required
def put_brand_image(name: str):
    """Upload the logo, the logo for dark backgrounds or the icon; answers the instance's identity."""
    result = branding.set_asset(name, parse(BrandImageIn).image)
    audit.record("branding.image_changed", detail={"image": name, "change": "custom"})
    return jsonify(result)


@bp.delete("/branding/<name>")
@admin_required
def delete_brand_image(name: str):
    result = branding.reset_asset(name)
    audit.record("branding.image_changed", detail={"image": name, "change": "reset"})
    return jsonify(result)


@bp.get("/mail/banner")
@admin_required
def get_banner():
    return jsonify(banner.state())


@bp.put("/mail/banner")
@admin_required
def put_banner():
    result = banner.set_custom(parse(BannerIn).image)
    audit.record("mail.banner_changed", detail={"change": "custom"})
    return jsonify(result)


@bp.delete("/mail/banner")
@admin_required
def delete_banner():
    result = banner.reset()
    audit.record("mail.banner_changed", detail={"change": "reset"})
    return jsonify(result)


@bp.post("/mail/template/preview")
@admin_required
def mail_template_preview():
    """An e-mail's HTML as it would be sent with the given template (empty = built-in), sample values."""
    data = parse(MailPreviewIn)
    reset = data.kind == "reset"
    field = "reset_email_html" if reset else "invitation_email_html"
    try:
        html = (emails.check_reset_template if reset else emails.check_template)(data.html)
    except ValueError as e:
        raise ApiError(400, "invalid_input", str(e), field=field) from e
    public_url = settings.get("public_url")
    banner_url = banner.url(public_url)
    brand = branding.current()
    if reset:
        shown = emails.preview_reset(
            settings.get("locale"), password_resets.VALID_MINUTES, public_url, html, banner_url, brand
        )
        placeholders, default = emails.RESET_PLACEHOLDERS, emails.DEFAULT_RESET_TEMPLATE
    else:
        shown = emails.preview(
            settings.get("locale"), invitations.valid_days(), public_url, html, banner_url, brand
        )
        placeholders, default = emails.PLACEHOLDERS, emails.DEFAULT_TEMPLATE
    return jsonify({**shown, "placeholders": list(placeholders), "default_template": default})


@bp.post("/mail/test")
@admin_required
def mail_test():
    """Send a test message (to the given address, else the admin's) with the current settings."""
    to = parse(MailTestIn).to or g.user.email
    if not to:
        raise ApiError(400, "invalid_input", "Give an address to send the test to.", field="to")
    subject, body = emails.check_message(settings.get("locale"), branding.current())
    try:
        transport.send(to, subject, body, kind="test")
    except transport.MailError as e:
        status = 409 if e.code == "mail_not_configured" else 502
        raise ApiError(status, e.code, e.message) from e
    audit.record("mail.test_sent")
    return jsonify(ok=True, to=to)
