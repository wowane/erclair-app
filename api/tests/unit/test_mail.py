"""Outgoing e-mail: provider rules, TLS requirement, no header injection. No network: transports are scripted."""

import smtplib
import ssl
from typing import ClassVar

import pytest
from prometheus_client import REGISTRY

from erclair_api.instance.brand import Brand
from erclair_api.mail import emails, limits, transport
from erclair_api.security import secrets_box


def cfg(**overrides) -> transport.MailConfig:
    values = {
        "provider": "smtp",
        "sender": "erclair <noreply@example.test>",
        "smtp_host": "smtp.example.test",
        "smtp_port": 587,
        "smtp_security": "starttls",
        "smtp_user": "user",
        "smtp_password": "s3cr3t-pw",
        "api_url": "https://api.mail.example.test/emails",
        "api_key": "",
    }
    return transport.MailConfig(**{**values, **overrides})


class FakeSMTP:
    instances: ClassVar[list[FakeSMTP]] = []
    fail_login = False

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.started_tls = False
        self.logged_in = None
        self.sent = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context):
        self.context = context
        self.started_tls = context is not None

    def login(self, user, password):
        if FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"nope")
        self.logged_in = (user, password)

    def send_message(self, message):
        self.sent.append(message)


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    FakeSMTP.fail_login = False
    monkeypatch.setattr(transport.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(transport.smtplib, "SMTP_SSL", FakeSMTP)


def test_ready_needs_a_sender_and_the_provider_credentials():
    assert cfg().ready
    assert not cfg(sender="").ready
    assert not cfg(smtp_host="").ready
    assert not cfg(provider="none").ready
    assert not cfg(provider="api").ready
    assert not cfg(provider="api", api_key="k", api_url="").ready
    assert cfg(provider="api", api_key="re_x").ready


def test_nothing_is_sent_when_not_configured():
    with pytest.raises(transport.MailError) as e:
        transport.send("a@b.test", "s", "t", cfg=cfg(provider="none"), kind="test")
    assert e.value.code == "mail_not_configured"
    assert FakeSMTP.instances == []


def test_smtp_starttls_verifies_the_certificate_and_logs_in():
    transport.send("a@b.test", "Hello", "Body", "<p>Body</p>", cfg=cfg(), kind="test")
    (smtp,) = FakeSMTP.instances
    assert (smtp.host, smtp.port, smtp.timeout) == ("smtp.example.test", 587, transport.TIMEOUT)
    assert smtp.started_tls and smtp.logged_in == ("user", "s3cr3t-pw")
    assert smtp.context.verify_mode == ssl.CERT_REQUIRED and smtp.context.check_hostname
    (message,) = smtp.sent
    assert message["To"] == "a@b.test" and message["Subject"] == "Hello"
    assert message.get_body(("html",)).get_content().strip() == "<p>Body</p>"


def test_smtp_without_login_when_no_user():
    transport.send("a@b.test", "s", "t", cfg=cfg(smtp_user="", smtp_password=""), kind="test")
    assert FakeSMTP.instances[0].logged_in is None


def test_plain_smtp_only_on_a_private_network():
    with pytest.raises(transport.MailError) as e:
        transport.send("a@b.test", "s", "t", cfg=cfg(smtp_security="none"), kind="test")
    assert e.value.code == "insecure_smtp" and FakeSMTP.instances == []
    for host in ("mailpit", "127.0.0.1", "10.1.2.3", "localhost"):
        transport.send("a@b.test", "s", "t", cfg=cfg(smtp_security="none", smtp_host=host), kind="test")
    assert len(FakeSMTP.instances) == 4 and not any(i.started_tls for i in FakeSMTP.instances)


@pytest.mark.parametrize(
    "host,private",
    [
        ("mailpit", True),
        ("localhost", True),
        ("192.168.1.5", True),
        ("8.8.8.8", False),
        ("smtp.example.com", False),
    ],
)
def test_private_hosts(host, private):
    assert transport.is_private_host(host) is private


def test_header_injection_is_refused():
    with pytest.raises(transport.MailError):
        transport.send("a@b.test", "Hi\r\nBcc: evil@x.test", "t", cfg=cfg(), kind="test")
    assert FakeSMTP.instances == []


def test_smtp_errors_are_reported_without_secrets():
    FakeSMTP.fail_login = True
    with pytest.raises(transport.MailError) as e:
        transport.send("a@b.test", "s", "t", cfg=cfg(), kind="test")
    assert e.value.code == "mail_failed" and "s3cr3t-pw" not in e.value.message


class Reply:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        if self._body is None:
            raise ValueError
        return self._body


def test_http_api_posts_json_over_https_with_a_bearer_key(monkeypatch):
    calls = []

    def post(url, json, headers, timeout):
        calls.append((url, json, headers, timeout))
        return Reply(200, {"id": "x"})

    monkeypatch.setattr(transport.requests, "post", post)
    transport.send(
        "Léa <lea@b.test>", "s", "t", "<p>t</p>", cfg=cfg(provider="api", api_key="re_key"), kind="test"
    )
    ((url, body, headers, timeout),) = calls
    assert url == "https://api.mail.example.test/emails" and timeout == transport.TIMEOUT
    assert headers == {"Authorization": "Bearer re_key"}
    assert body["to"] == ["lea@b.test"] and body["html"] == "<p>t</p>"


def test_http_api_refusal_shows_its_reason_not_the_key(monkeypatch):
    monkeypatch.setattr(
        transport.requests, "post", lambda *a, **k: Reply(403, {"message": "domain not verified"})
    )
    with pytest.raises(transport.MailError) as e:
        transport.send("a@b.test", "s", "t", cfg=cfg(provider="api", api_key="re_key"), kind="test")
    assert (
        "403" in e.value.message
        and "domain not verified" in e.value.message
        and "re_key" not in e.value.message
    )


def test_secrets_round_trip_and_depend_on_the_key():
    token = secrets_box.encrypt("hunter2", "key-a")
    assert "hunter2" not in token
    assert secrets_box.decrypt(token, "key-a") == "hunter2"
    assert secrets_box.decrypt(token, "key-b") is None
    assert secrets_box.decrypt("garbage", "key-a") is None


def test_invitation_message_is_escaped_and_localised():
    subject, text, html = emails.invitation("fr", "Léa <b>", "https://x.test/invite/t?a=1&b=2", 7)
    assert "invite" in subject and "https://x.test/invite/t?a=1&b=2" in text
    assert "<b>" not in html and "&amp;b=2" in html
    assert emails.invitation("xx", "A", "https://x.test", 7)[0] == "A invites you to erclair"


def test_implicit_tls_does_not_start_tls_again():
    transport.send("a@b.test", "s", "t", cfg=cfg(smtp_security="tls", smtp_port=465), kind="test")
    (smtp,) = FakeSMTP.instances
    assert smtp.port == 465 and not smtp.started_tls and smtp.sent


@pytest.mark.parametrize(
    "error",
    [ssl.SSLCertVerificationError("bad cert"), smtplib.SMTPRecipientsRefused({}), ConnectionRefusedError()],
)
def test_transport_failures_become_a_safe_mail_error(monkeypatch, error):
    def boom(self, message):
        raise error

    monkeypatch.setattr(FakeSMTP, "send_message", boom)
    with pytest.raises(transport.MailError) as e:
        transport.send("a@b.test", "s", "t", cfg=cfg(), kind="test")
    assert e.value.code == "mail_failed" and "s3cr3t-pw" not in e.value.message


def test_http_api_unreachable(monkeypatch):
    def boom(*a, **k):
        raise transport.requests.ConnectionError("down")

    monkeypatch.setattr(transport.requests, "post", boom)
    with pytest.raises(transport.MailError) as e:
        transport.send("a@b.test", "s", "t", cfg=cfg(provider="api", api_key="re_key"), kind="test")
    assert e.value.code == "mail_failed"


def test_template_fills_placeholders_with_escaped_values():
    tpl = '<a href="{{link}}">{{ inviter }}</a> {{days}} {{app_url}} {{action}}'
    _, text, html = emails.invitation("en", 'Léa <b>"x"', "https://x.test/invite/t?a=1&b=2", 5, tpl)
    assert html == (
        '<a href="https://x.test/invite/t?a=1&amp;b=2">Léa &lt;b&gt;&quot;x&quot;</a> 5 https://x.test Create my account'
    )
    assert "5 days" in text  # the text part is never templated


def test_template_values_are_not_read_as_placeholders():
    _, _, html = emails.invitation("en", "{{link}}", "https://x.test/invite/t", 7, "{{inviter}} {{link}}")
    assert html == "{{link}} https://x.test/invite/t"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("<p>no link</p>", "{{link}}"),
        ("{{link}} {{secret}}", "{{secret}}"),
        ("{{link}}\0", "Invalid"),
        ("{{link}}" + "x" * emails.MAX_TEMPLATE_CHARS, "longer"),
    ],
)
def test_template_must_have_the_link_and_known_placeholders(content, reason):
    with pytest.raises(ValueError, match=reason.replace("{", r"\{").replace("}", r"\}")):
        emails.check_template(content)


def test_empty_template_means_the_built_in_message():
    assert emails.check_template("  \n") == ""
    _, _, html = emails.invitation("en", "A", "https://x.test/invite/t", 7, "")
    assert "A invites you" in html and 'href="https://x.test/invite/t"' in html
    assert 'src="https://x.test/mail-banner-en.png"' in html  # the banner is part of the built-in message
    assert emails.check_template(emails.DEFAULT_TEMPLATE) == emails.DEFAULT_TEMPLATE


def test_banner_placeholder_is_the_given_address():
    _, _, html = emails.invitation(
        "en",
        "A",
        "https://x.test/invite/t",
        7,
        '<img src="{{banner}}">{{link}}',
        "https://x.test/api/public/mail/banner?v=ab12",
    )
    assert html.startswith('<img src="https://x.test/api/public/mail/banner?v=ab12">')


def test_logo_and_source_placeholders():
    tpl = '<a href="{{source_url}}" title="{{source_label}}"><img src="{{logo}}"><img src="{{logo_wordmark}}"></a>{{link}}'
    for locale, label in (
        ("en", "erclair source code on GitHub"),
        ("fr", "Code source d&#x27;erclair sur GitHub"),
    ):
        _, _, html = emails.invitation(locale, "A", "https://x.test/invite/t", 7, tpl)
        assert f'<a href="{emails.SOURCE_URL}" title="{label}">' in html
        assert (
            '<img src="https://x.test/mail-logo.png"><img src="https://x.test/mail-logo-wordmark.png">'
            in html
        )


def test_under_the_built_in_banner_the_signature_is_written_not_drawn():
    for banner in ("", "https://x.test/mail-banner-en.png"):
        _, _, html = emails.invitation("en", "A", "https://x.test/invite/t", 7, "", banner)
        assert f'<a href="{emails.SOURCE_URL}"' in html and ">erclair source code on GitHub</a>" in html
        assert "mail-logo-wordmark" not in html


def test_under_another_banner_the_signature_is_the_wordmark():
    _, _, html = emails.invitation("en", "A", "https://x.test/invite/t", 7, "", "https://x.test/b.png")
    assert f'<a href="{emails.SOURCE_URL}"' in html and 'src="https://x.test/mail-logo-wordmark.png"' in html


def test_built_in_message_follows_the_language():
    for locale, lang, heading in (
        ("en", "en", "Your place in the gallery is ready."),
        ("fr", "fr", "Votre place est prête dans la galerie."),
        ("de", "en", "Your place in the gallery is ready."),  # unknown language: English
    ):
        _, _, html = emails.invitation(locale, "A", "https://x.test/invite/t", 7)
        assert f'<html lang="{lang}"' in html and heading in html
        assert "{{" not in html  # every placeholder of the built-in template is filled


def test_the_verification_code_message_is_localised_and_escapes_its_values():
    subject, text, html = emails.verification_code("fr", "Léa <b>", "123456", 10)
    assert "vérification" in subject and "123456" in text and "10 minutes" in text
    assert "123456" in html and "<b>" not in html and "Léa &lt;b&gt;" in html
    assert emails.verification_code("xx", "A", "000000", 10)[0] == "Your erclair verification code"


@pytest.mark.parametrize("locale, word", [("en", "hours"), ("fr", "heures")])
def test_the_sign_up_message_is_localised_and_has_its_link(locale, word):
    link = "https://photos.example.test/signup/tok"
    subject, text, html = emails.signup(locale, link, 24, brand=Brand(name="Studio {x}"))
    assert "Studio {x}" in subject and "Studio {x}" in text and "erclair" not in (subject + text).lower()
    assert link in text and f'href="{link}"' in html and f"24 {word}" in text and f"24 {word}" in html
    assert "{{" not in html


@pytest.mark.parametrize("locale, word", [("en", "hours"), ("fr", "heures")])
def test_the_new_address_message_is_localised_and_has_its_link(locale, word):
    link = "https://photos.example.test/app/confirm-email/tok"
    subject, text, html = emails.email_change(locale, link, 24, brand=Brand(name="Studio {x}"))
    assert "Studio {x}" in subject and "Studio {x}" in text and "erclair" not in (subject + text).lower()
    assert link in text and f'href="{link}"' in html and f"24 {word}" in text
    assert 'href="https://photos.example.test/app"' in html or "https://photos.example.test/app" in html
    assert "{{" not in html and "{" not in text.replace("{x}", "")


@pytest.mark.parametrize(
    "address, same",
    [
        ("Me+news@X.test", "me@x.test"),
        ("m.e+1@googlemail.com", "me@gmail.com"),
        ("m.e@x.test", "m.e@x.test"),
        ("+tag@x.test", "+tag@x.test"),
    ],
)
def test_aliases_of_a_mailbox_share_one_count(address, same):
    assert limits.mailbox(address) == same


def test_every_message_is_counted_by_kind_and_result():
    def count(result):
        return REGISTRY.get_sample_value("erclair_api_mails_total", {"kind": "signup", "result": result})

    sent, failed = count("sent"), count("failed")  # both exposed before anything happened
    transport.send("a@b.test", "s", "t", cfg=cfg(), kind="signup")
    FakeSMTP.fail_login = True
    with pytest.raises(transport.MailError):
        transport.send("a@b.test", "s", "t", cfg=cfg(), kind="signup")
    with pytest.raises(transport.MailError):  # never tried: not a failure of the mail service
        transport.send("a@b.test", "s", "t", cfg=cfg(provider="none"), kind="signup")
    assert (count("sent"), count("failed")) == (sent + 1, failed + 1)
