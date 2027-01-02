"""The messages the app sends, in the instance's language."""

import re
from html import escape

from ..instance.brand import ERCLAIR, Brand
from ..instance.themes import mail_colors
from . import layout
from .template import INVITATION_TEMPLATE, PLAIN_TEMPLATE, RESET_TEMPLATE

MAX_TEMPLATE_CHARS = 100_000
# What a template can use, written `{{name}}`. Values are HTML-escaped; `link` is the one a template must contain.
_IMAGES_AND_SOURCE = ("banner", "logo", "logo_wordmark", "source_url", "source_label")
# Server-built HTML (mail/layout.py): the only values inserted unescaped.
_HTML = ("brand_header", "brand_footer")
_COLOURS = ("button_color", "link_color", "page_color", "ink_color", "muted_color", "line_color")
_BRAND = (*_HTML, "app_name", *_COLOURS, "accent_color", "accent_text_color")
_SHARED = (
    *_IMAGES_AND_SOURCE,
    *_BRAND,
    "link",
    "app_url",
    "lang",
    "title",
    "heading",
    "intro",
    "action",
    "expiry",
    "ignore",
    "fallback",
)
# Per message: what its template may use, and what it must contain.
PLACEHOLDERS = (
    *_SHARED,
    "inviter",
    "days",
    *("step1_title", "step1_text", "step2_title", "step2_text", "step3_title", "step3_text"),
)
RESET_PLACEHOLDERS = (*_SHARED, "name", "login", "login_label", "minutes")
# Where the source code lives (linked from every page); same address as web/src/components/Logo.tsx.
SOURCE_URL = "https://github.com/wowane/erclair-app"
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
# The message sent when the admin saved no template of their own; also the starting point offered in the admin.
DEFAULT_TEMPLATE = INVITATION_TEMPLATE
DEFAULT_RESET_TEMPLATE = RESET_TEMPLATE

COPY = {
    "en": {
        "subject": "{inviter} invites you to {app}",
        "title": "{app} invitation",
        "heading": "Your place in the gallery is ready.",
        "fallback": "Button not working? Copy this link into your browser:",
        "step1_title": "See",
        "step1_text": "on all your screens",
        "step2_title": "Share",
        "step2_text": "with a QR code",
        "step3_title": "Take home",
        "step3_text": "in full size",
        "intro": "{inviter} invites you to {app}: your photos arrive straight from your camera, ready to share.",
        "action": "Create my account",
        "expiry": "This link works once and expires in {days} days.",
        "ignore": "If you were not expecting this invitation, you can ignore this message.",
        "source": "erclair source code on GitHub",
        "reset_subject": "Reset your {app} password",
        "reset_title": "{app} password reset",
        "reset_heading": "Choose a new password.",
        "reset_intro": "Hello {name}, we received a request to reset the password of your {app} account. Use the button below to choose a new one.",
        "reset_action": "Choose a new password",
        "reset_expiry": "This link works once and expires in {minutes} minutes.",
        "reset_ignore": "If you did not ask for this, ignore this message: your password stays as it is.",
        "login_label": "Your login",
        "signup_subject": "Confirm your address to join {app}",
        "signup_title": "{app} sign-up",
        "signup_heading": "Confirm your address.",
        "signup_intro": "Someone, probably you, asked to create a {app} account with this address. Use the button below to choose your login and password.",
        "signup_action": "Create my account",
        "signup_expiry": "This link works once and expires in {hours} hours.",
        "signup_ignore": "If this was not you, ignore this message: no account is created without this link.",
        "change_subject": "Confirm your new address for {app}",
        "change_title": "{app} new address",
        "change_heading": "Confirm your new address.",
        "change_intro": "Someone, probably you, asked to use this address for their {app} account. Use the button below to confirm it.",
        "change_action": "Confirm this address",
        "change_expiry": "This link works once and expires in {hours} hours.",
        "change_ignore": "If this was not you, ignore this message: nothing changes without this link.",
        "code_subject": "Your {app} verification code",
        "code_heading": "Your verification code",
        "code_intro": "Hello {name}, enter this code in {app} to continue:",
        "code_expiry": "This code works once and expires in {minutes} minutes.",
        "code_ignore": "If this was not you, someone may know your password: change it now.",
        "test_subject": "{app}: test message",
        "test_body": "This is a test message: your {app} instance can send e-mail.",
    },
    "fr": {
        "subject": "{inviter} vous invite sur {app}",
        "title": "Invitation {app}",
        "heading": "Votre place est prête dans la galerie.",
        "fallback": "Le bouton ne fonctionne pas\u00a0? Copiez ce lien dans votre navigateur\u00a0:",
        "step1_title": "Voir",
        "step1_text": "sur tous vos écrans",
        "step2_title": "Partager",
        "step2_text": "avec un QR code",
        "step3_title": "Emporter",
        "step3_text": "en pleine taille",
        "intro": "{inviter} vous invite sur {app} : vos photos arrivent directement de votre boîtier, prêtes à être partagées.",
        "action": "Créer mon compte",
        "expiry": "Ce lien ne fonctionne qu'une fois et expire dans {days} jours.",
        "ignore": "Si vous n'attendiez pas cette invitation, vous pouvez ignorer ce message.",
        "source": "Code source d'erclair sur GitHub",
        "reset_subject": "Réinitialisez votre mot de passe {app}",
        "reset_title": "Réinitialisation du mot de passe {app}",
        "reset_heading": "Choisissez un nouveau mot de passe.",
        "reset_intro": "Bonjour {name}, nous avons reçu une demande de réinitialisation du mot de passe de votre compte {app}. Utilisez le bouton ci-dessous pour en choisir un nouveau.",
        "reset_action": "Choisir un nouveau mot de passe",
        "reset_expiry": "Ce lien ne fonctionne qu'une fois et expire dans {minutes} minutes.",
        "reset_ignore": "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message : votre mot de passe reste inchangé.",
        "login_label": "Votre identifiant",
        "signup_subject": "Confirmez votre adresse pour rejoindre {app}",
        "signup_title": "Inscription {app}",
        "signup_heading": "Confirmez votre adresse.",
        "signup_intro": "Quelqu'un, sans doute vous, a demandé à créer un compte {app} avec cette adresse. Utilisez le bouton ci-dessous pour choisir votre identifiant et votre mot de passe.",
        "signup_action": "Créer mon compte",
        "signup_expiry": "Ce lien ne fonctionne qu'une fois et expire dans {hours} heures.",
        "signup_ignore": "Si ce n'était pas vous, ignorez ce message : aucun compte n'est créé sans ce lien.",
        "change_subject": "Confirmez votre nouvelle adresse pour {app}",
        "change_title": "Nouvelle adresse {app}",
        "change_heading": "Confirmez votre nouvelle adresse.",
        "change_intro": "Quelqu'un, sans doute vous, a demandé à utiliser cette adresse pour son compte {app}. Utilisez le bouton ci-dessous pour la confirmer.",
        "change_action": "Confirmer cette adresse",
        "change_expiry": "Ce lien ne fonctionne qu'une fois et expire dans {hours} heures.",
        "change_ignore": "Si ce n'était pas vous, ignorez ce message : rien ne change sans ce lien.",
        "code_subject": "Votre code de vérification {app}",
        "code_heading": "Votre code de vérification",
        "code_intro": "Bonjour {name}, saisissez ce code dans {app} pour continuer :",
        "code_expiry": "Ce code ne fonctionne qu'une fois et expire dans {minutes} minutes.",
        "code_ignore": "Si ce n'était pas vous, quelqu'un connaît peut-être votre mot de passe : changez-le maintenant.",
        "test_subject": "{app} : message de test",
        "test_body": "Ceci est un message de test : votre instance {app} peut envoyer des e-mails.",
    },
}


def _copy(locale: str, brand: Brand) -> dict[str, str]:
    """The messages of a language with `{app}` set to the instance's name, ready for `str.format` (its other
    fields): the braces of the name are doubled so it is never read as one."""
    name = brand.name.replace("{", "{{").replace("}", "}}")
    return {k: v.replace("{app}", name) for k, v in COPY.get(locale, COPY["en"]).items()}


def _plain_field(locale: str, brand: Brand, key: str) -> str:
    """A message used as it is, without any other field to fill."""
    return COPY.get(locale, COPY["en"])[key].replace("{app}", brand.name)


def _check(html: str, allowed: tuple[str, ...], what: str) -> str:
    if len(html) > MAX_TEMPLATE_CHARS:
        raise ValueError(f"The template is longer than {MAX_TEMPLATE_CHARS:,} characters.")
    if "\0" in html:
        raise ValueError("Invalid value.")
    if not html.strip():
        return ""
    names = {m.group(1) for m in _PLACEHOLDER_RE.finditer(html)}
    if "link" not in names:
        raise ValueError(f"The template must contain {{{{link}}}}: without it nobody can {what}.")
    unknown = sorted(names - set(allowed))
    if unknown:
        raise ValueError("Unknown placeholder: " + ", ".join("{{" + n + "}}" for n in unknown) + ".")
    return html


def check_template(html: str) -> str:
    """The invitation template, or ValueError saying why it cannot be used. Empty = none (the built-in message)."""
    return _check(html, PLACEHOLDERS, "create their account")


def check_reset_template(html: str) -> str:
    """Same for the password-reset e-mail."""
    return _check(html, RESET_PLACEHOLDERS, "choose a new password")


def render_template(html: str, values: dict[str, str]) -> str:
    """Fill `{{name}}` with HTML-escaped values (the brand's head and foot are HTML already), in one pass (a value
    is never read as a placeholder)."""

    def fill(m: re.Match) -> str:
        name = m.group(1)
        value = values.get(name, "")
        return value if name in _HTML else escape(value, quote=True)

    return _PLACEHOLDER_RE.sub(fill, html)


def _common(locale: str, app_url: str, link: str, banner: str, brand: Brand, c: dict[str, str]) -> dict:
    lang = locale if locale in COPY else "en"
    colours = mail_colors(brand.theme, brand.colors)
    wordmark = f"{app_url}/mail-logo-wordmark.png"
    built_in = "" if brand.own else f"{app_url}/mail-banner-{lang}.png"
    shown_banner = banner or built_in
    # An instance with its own identity never has erclair's pictures stand for it: its banner and logo, else nothing.
    # A template written for the built-in pictures sizes them itself, so each blank keeps the shape of the picture it
    # replaces. `logo_wordmark` is the signature: it follows its switch.
    if brand.own:
        picture = brand.logo or brand.icon
        logo = app_url + (picture or "/mail-blank.png")
    else:
        logo = f"{app_url}/mail-logo.png"
    return {
        "banner": shown_banner or f"{app_url}/mail-blank-banner.png",
        "logo": logo,
        "logo_wordmark": wordmark if brand.signature else f"{app_url}/mail-blank-wordmark.png",
        "source_url": SOURCE_URL,
        "source_label": c["source"],
        "app_name": brand.name,
        "button_color": colours.button,
        "link_color": colours.link,
        "page_color": colours.page,
        "ink_color": colours.ink,
        "muted_color": colours.muted,
        "line_color": colours.line,
        "accent_color": colours.accent,
        "accent_text_color": colours.accent_text,
        "brand_header": layout.header(brand, shown_banner, app_url, link, colours),
        # Under erclair's own banner a second logo would repeat it: the signature is then written.
        "brand_footer": layout.footer(
            brand, colours, "" if built_in and shown_banner == built_in else wordmark, SOURCE_URL, c["source"]
        ),
        "link": link,
        "app_url": app_url,
        "lang": lang,
        "fallback": c["fallback"],
    }


def _line(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ")


def invitation(
    locale: str,
    inviter: str,
    link: str,
    days: int,
    template: str = "",
    banner: str = "",
    brand: Brand = ERCLAIR,
) -> tuple[str, str, str]:
    """(subject, text, html). The text part is always the built-in one; the HTML part follows `template`
    (the admin's saved HTML, empty = the built-in message)."""
    c = _copy(locale, brand)
    intro = c["intro"].format(inviter=inviter)
    expiry = c["expiry"].format(days=days)
    text = f"{intro}\n\n{c['action']}: {link}\n\n{expiry}\n{c['ignore']}\n"
    values = {
        **_common(locale, link.split("/invite/")[0], link, banner, brand, c),
        "inviter": inviter,
        "days": str(days),
        **_steps(locale, brand),
        "title": _plain_field(locale, brand, "title"),
        "heading": brand.tagline or _plain_field(locale, brand, "heading"),
        "intro": intro,
        "action": c["action"],
        "expiry": expiry,
        "ignore": c["ignore"],
    }
    html = render_template((template.strip() and template) or DEFAULT_TEMPLATE, values)
    return c["subject"].format(inviter=_line(inviter)), text, html


def _steps(locale: str, brand: Brand) -> dict[str, str]:
    """The three highlights of the built-in layout."""
    keys = (f"step{i}_{part}" for i in "123" for part in ("title", "text"))
    return {k: _plain_field(locale, brand, k) for k in keys}


def signup(
    locale: str, link: str, hours: int, banner: str = "", brand: Brand = ERCLAIR
) -> tuple[str, str, str]:
    """(subject, text, html) of the message that confirms the address of a new account."""
    values = _steps(locale, brand)
    return _confirmation("signup", DEFAULT_TEMPLATE, values, locale, link, hours, banner, brand)


def email_change(
    locale: str, link: str, hours: int, banner: str = "", brand: Brand = ERCLAIR
) -> tuple[str, str, str]:
    """(subject, text, html) of the message that confirms the new address of an account."""
    return _confirmation("change", PLAIN_TEMPLATE, {}, locale, link, hours, banner, brand)


def _confirmation(
    key: str, template: str, more: dict, locale: str, link: str, hours: int, banner: str, brand: Brand
) -> tuple[str, str, str]:
    """A person can have these sent to anyone: they hold nothing that person typed, their name included."""
    c = _copy(locale, brand)
    intro, action = c[f"{key}_intro"].format(), c[f"{key}_action"].format()
    expiry, ignore = c[f"{key}_expiry"].format(hours=hours), c[f"{key}_ignore"].format()
    text = f"{intro}\n\n{action}: {link}\n\n{expiry}\n{ignore}\n"
    values = {
        **_common(locale, link.rsplit("/", 2)[0], link, banner, brand, c),  # the link is <app>/<page>/<token>
        **more,
        "title": _plain_field(locale, brand, f"{key}_title"),
        "heading": c[f"{key}_heading"],
        "intro": intro,
        "action": action,
        "expiry": expiry,
        "ignore": ignore,
    }
    return _plain_field(locale, brand, f"{key}_subject"), text, render_template(template, values)


def password_reset(
    locale: str,
    name: str,
    login: str,
    link: str,
    minutes: int,
    template: str = "",
    banner: str = "",
    brand: Brand = ERCLAIR,
) -> tuple[str, str, str]:
    """(subject, text, html) of the password-reset e-mail; `template` as for `invitation`."""
    c = _copy(locale, brand)
    intro = c["reset_intro"].format(name=name)
    expiry = c["reset_expiry"].format(minutes=minutes)
    text = f"{intro}\n\n{c['reset_action']}: {link}\n\n{c['login_label']}: {login}\n\n{expiry}\n{c['reset_ignore']}\n"
    values = {
        **_common(locale, link.split("/reset-password/")[0], link, banner, brand, c),
        "name": name,
        "login": login,
        "login_label": c["login_label"],
        "minutes": str(minutes),
        "title": _plain_field(locale, brand, "reset_title"),
        "heading": c["reset_heading"],
        "intro": intro,
        "action": c["reset_action"],
        "expiry": expiry,
        "ignore": c["reset_ignore"],
    }
    html = render_template((template.strip() and template) or DEFAULT_RESET_TEMPLATE, values)
    return _plain_field(locale, brand, "reset_subject"), text, html


def _e(value: str) -> str:
    return escape(value, quote=True)


def verification_code(
    locale: str, name: str, code: str, minutes: int, brand: Brand = ERCLAIR
) -> tuple[str, str, str]:
    """(subject, text, html) of the one-time code sent for a second factor. No link: the code is typed."""
    c = _copy(locale, brand)
    intro = c["code_intro"].format(name=name)
    expiry = c["code_expiry"].format(minutes=minutes)
    text = f"{intro}\n\n{code}\n\n{expiry}\n{c['code_ignore']}\n"
    html = (
        f'<!doctype html><html lang="{_e(locale if locale in COPY else "en")}"><body style="margin:0;padding:24px;'
        'background:#f3f3f5;font-family:Arial,Helvetica,sans-serif;color:#0c0c10">'
        '<div style="max-width:480px;margin:0 auto;background:#fff;border-radius:12px;padding:28px">'
        f'<h1 style="font-size:20px;margin:0 0 12px">{_e(c["code_heading"])}</h1>'
        f'<p style="margin:0 0 16px;line-height:1.5">{_e(intro)}</p>'
        '<p style="font-size:32px;letter-spacing:6px;font-weight:bold;margin:0 0 16px;'
        f'color:{mail_colors(brand.theme, brand.colors).brand}">{_e(code)}</p>'
        f'<p style="margin:0 0 8px;font-size:14px;color:#555">{_e(expiry)}</p>'
        f'<p style="margin:0;font-size:14px;color:#555">{_e(c["code_ignore"])}</p>'
        "</div></body></html>"
    )
    return _plain_field(locale, brand, "code_subject"), text, html


def check_message(locale: str, brand: Brand = ERCLAIR) -> tuple[str, str]:
    return _plain_field(locale, brand, "test_subject"), _plain_field(locale, brand, "test_body") + "\n"


def preview(
    locale: str, days: int, public_url: str, template: str, banner: str = "", brand: Brand = ERCLAIR
) -> dict:
    """What the admin's e-mail page shows: the HTML as the next invitation would be sent."""
    link = public_url.rstrip("/") + "/invite/sample-token"
    _, _, html = invitation(locale, "Camille", link, days, template, banner, brand)
    return {"html": html}


def preview_reset(
    locale: str, minutes: int, public_url: str, template: str, banner: str = "", brand: Brand = ERCLAIR
) -> dict:
    """Same for the password-reset e-mail."""
    link = public_url.rstrip("/") + "/reset-password/sample-token"
    _, _, html = password_reset(locale, "Camille", "camille", link, minutes, template, banner, brand)
    return {"html": html}
