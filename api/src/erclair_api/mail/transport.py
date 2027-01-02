"""Outgoing e-mail: your own SMTP server, or an HTTP API in the format of Resend (Resend itself by default).

The provider and its credentials are instance settings (settings.py): environment variables first,
else what the admin saved. Nothing here logs or returns a credential.

SMTP: TLS is required and the certificate is verified (`starttls` on 587 by default, `tls` on 465).
`none` (plain text, no encryption) is only accepted towards a machine on the same private network
(loopback, private address, or a bare service name such as `mailpit`), for local development.
"""

import contextlib
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Literal

import requests

from ..instance import settings
from ..instance.settings import is_private_host
from ..observability import metrics

log = logging.getLogger("erclair_api.mail")

TIMEOUT = 10  # seconds, for every network step

Kind = Literal[
    "invitation", "signup", "email_change", "reset", "code", "test"
]  # what the message is, for the metrics


class MailError(Exception):
    """A message that could not be sent. `code` is stable (the UI has copy for it), `message` is safe to show."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class MailConfig:
    provider: str
    sender: str
    smtp_host: str
    smtp_port: int
    smtp_security: str
    smtp_user: str
    smtp_password: str
    api_url: str
    api_key: str

    @property
    def ready(self) -> bool:
        if not self.sender:
            return False
        if self.provider == "smtp":
            return bool(self.smtp_host)
        if self.provider == "api":
            return bool(self.api_url and self.api_key)
        return False


def load() -> MailConfig:
    get = settings.get
    return MailConfig(
        provider=get("mail_provider"),
        sender=get("mail_from"),
        smtp_host=get("smtp_host"),
        smtp_port=int(get("smtp_port")),
        smtp_security=get("smtp_security"),
        smtp_user=get("smtp_user"),
        smtp_password=get("smtp_password"),
        api_url=get("mail_api_url"),
        api_key=get("mail_api_key"),
    )


def status() -> dict:
    cfg = load()
    return {"provider": cfg.provider, "ready": cfg.ready}


def send(
    to: str, subject: str, text: str, html: str | None = None, cfg: MailConfig | None = None, *, kind: Kind
) -> None:
    """Hand one message to the mail service, and count it (`erclair_api_mails_total`): every e-mail goes through here."""
    cfg = cfg or load()
    if not cfg.ready:
        raise MailError("mail_not_configured", "E-mail sending is not configured.")
    try:
        _send(to, subject, text, html, cfg)
    except MailError:
        metrics.MAILS.labels(kind, "failed").inc()
        raise
    metrics.MAILS.labels(kind, "sent").inc()


def _send(to: str, subject: str, text: str, html: str | None, cfg: MailConfig) -> None:
    message = EmailMessage()  # refuses line breaks in headers: no header injection
    try:
        message["From"] = cfg.sender
        message["To"] = to
        message["Subject"] = subject
    except ValueError as e:
        raise MailError("mail_failed", "The message was refused: invalid address or subject.") from e
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    if cfg.provider == "smtp":
        _send_smtp(message, cfg)
    else:
        _send_http(to, subject, text, html, cfg)


def _send_smtp(message: EmailMessage, cfg: MailConfig) -> None:
    if cfg.smtp_security == "none" and not is_private_host(cfg.smtp_host):
        raise MailError(
            "insecure_smtp", "Unencrypted SMTP is only accepted on a private network: use STARTTLS or TLS."
        )
    context = ssl.create_default_context()  # verifies the certificate and the host name
    try:
        if cfg.smtp_security == "tls":
            server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=TIMEOUT, context=context)
        else:
            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=TIMEOUT)
        with server:
            if cfg.smtp_security == "starttls":
                server.starttls(context=context)
            if cfg.smtp_user:
                server.login(cfg.smtp_user, cfg.smtp_password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as e:
        raise MailError("mail_failed", "The SMTP server refused the login or password.") from e
    except ssl.SSLError as e:
        raise MailError("mail_failed", "The secure connection failed (certificate or TLS mode).") from e
    except smtplib.SMTPRecipientsRefused as e:
        raise MailError("mail_failed", "The SMTP server refused the recipient.") from e
    except (smtplib.SMTPException, OSError) as e:
        log.warning("SMTP send failed: %s", type(e).__name__)
        raise MailError("mail_failed", "The SMTP server could not be reached or refused the message.") from e


def _send_http(to: str, subject: str, text: str, html: str | None, cfg: MailConfig) -> None:
    body = {"from": cfg.sender, "to": [parseaddr(to)[1] or to], "subject": subject, "text": text}
    if html:
        body["html"] = html
    try:
        r = requests.post(
            cfg.api_url, json=body, headers={"Authorization": f"Bearer {cfg.api_key}"}, timeout=TIMEOUT
        )
    except requests.RequestException as e:
        log.warning("Mail API call failed: %s", type(e).__name__)
        raise MailError("mail_failed", "The mail API could not be reached.") from e
    if r.status_code >= 400:
        reason = ""
        with contextlib.suppress(ValueError, AttributeError):  # not JSON, or not an object
            reason = str(r.json().get("message", ""))[:200]
        log.warning("Mail API refused the message: HTTP %s", r.status_code)
        raise MailError(
            "mail_failed", f"The mail API refused the message (HTTP {r.status_code}). {reason}".strip()
        )
