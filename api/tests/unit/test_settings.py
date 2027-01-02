"""Instance settings: environment first, then what the admin saved, then the default."""

import pytest

from erclair_api.instance import settings

LOCALE = settings.BY_KEY["locale"]
TZ = settings.BY_KEY["camera_timezone"]


def test_environment_wins_over_the_admin_value():
    assert settings.resolve(LOCALE, {"locale": "fr"}, {"API_LOCALE": "en"}) == ("en", "env")


def test_admin_value_when_the_variable_is_unset_or_empty():
    assert settings.resolve(LOCALE, {"locale": "fr"}, {}) == ("fr", "admin")
    assert settings.resolve(LOCALE, {"locale": "fr"}, {"API_LOCALE": "  "}) == ("fr", "admin")


def test_default_otherwise():
    assert settings.resolve(LOCALE, {}, {}) == ("en", "default")
    assert settings.resolve(TZ, {}, {}) == ("Europe/Paris", "default")


def test_unusable_values_fall_through_instead_of_failing():
    assert settings.resolve(LOCALE, {"locale": "fr"}, {"API_LOCALE": "klingon"}) == ("fr", "admin")
    assert settings.resolve(TZ, {"camera_timezone": "Mars/Base"}, {}) == ("Europe/Paris", "default")


def test_values_are_normalised():
    assert LOCALE.check(" FR ") == "fr"
    assert TZ.check("Europe/Paris") == "Europe/Paris"


@pytest.mark.parametrize("bad", ["", "Mars/Base", "../etc/passwd"])
def test_timezone_rejects_unknown_names(bad):
    with pytest.raises(ValueError):
        TZ.check(bad)


def test_locale_rejects_unsupported_languages():
    with pytest.raises(ValueError):
        LOCALE.check("de")


def check(key, value):
    return settings.BY_KEY[key].check(value)


@pytest.mark.parametrize(
    "key,value,expected",
    [
        ("public_url", " https://photos.example.com/ ", "https://photos.example.com"),
        ("public_url", "http://localhost:3001", "http://localhost:3001"),
        ("mail_provider", " API ", "api"),
        ("mail_api_url", "https://api.resend.com/emails", "https://api.resend.com/emails"),
        ("mail_api_url", "http://mailer:8080/send", "http://mailer:8080/send"),
        ("smtp_security", "TLS", "tls"),
        ("smtp_port", "465", "465"),
        ("smtp_host", "smtp.example.com", "smtp.example.com"),
        ("smtp_host", "10.0.0.5", "10.0.0.5"),
        ("mail_from", "erclair <noreply@example.com>", "erclair <noreply@example.com>"),
    ],
)
def test_mail_and_url_values_are_normalised(key, value, expected):
    assert check(key, value) == expected


@pytest.mark.parametrize(
    "key,value",
    [
        ("public_url", "ftp://x.test"),
        ("public_url", "photos.example.com"),
        ("public_url", "https://x.test/?a=1"),
        ("mail_provider", "sendgrid"),
        ("mail_api_url", "http://api.example.com/send"),
        ("mail_api_url", "https://u:p@api.example.com/send"),
        ("mail_api_url", "https://api.example.com/send?key=1"),
        ("smtp_security", "ssl"),
        ("smtp_port", "0"),
        ("smtp_port", "70000"),
        ("smtp_port", "abc"),
        ("smtp_host", "bad host"),
        ("smtp_host", "a;rm -rf"),
        ("mail_from", "not-an-address"),
        ("mail_from", "a@b.test\nBcc: x@y.test"),
        ("smtp_user", "a\nb"),
    ],
)
def test_mail_and_url_values_are_validated(key, value):
    with pytest.raises(ValueError):
        check(key, value)


def test_secrets_are_flagged():
    assert {d.key for d in settings.DEFINITIONS if d.secret} == {"smtp_password", "mail_api_key"}


def test_invitation_validity():
    d = settings.BY_KEY["invitation_days"]
    assert settings.resolve(d, {}, {}) == ("7", "default")
    assert settings.resolve(d, {"invitation_days": "14"}, {}) == ("14", "admin")
    assert settings.resolve(d, {"invitation_days": "14"}, {"API_INVITATION_VALID_DAYS": "3"}) == ("3", "env")
    for bad in ("0", "91", "x", "2.5", "-1"):
        with pytest.raises(ValueError):
            d.check(bad)
    assert settings.resolve(d, {}, {"API_INVITATION_VALID_DAYS": "400"}) == ("7", "default")


def test_requiring_two_factor_is_off_unless_asked():
    require = settings.BY_KEY["require_2fa"]
    assert settings.resolve(require, {}, {}) == ("false", "default")
    assert settings.resolve(require, {"require_2fa": "true"}, {}) == ("true", "admin")
    assert settings.resolve(require, {"require_2fa": "false"}, {"API_REQUIRE_2FA": "true"}) == ("true", "env")


@pytest.mark.parametrize("bad", ["", "yes", "1", "on"])
def test_requiring_two_factor_only_takes_true_or_false(bad):
    with pytest.raises(ValueError):
        settings.BY_KEY["require_2fa"].check(bad)


@pytest.mark.parametrize(
    "value", ["", "console.log(1 < 2)", "<!-- tag -->\n<SCRIPT>a()</SCRIPT>", "<script src=x></script>"]
)
def test_analytics_script_accepts_tags_and_bare_javascript(value):
    assert check("analytics_script", value) == value


def test_open_sign_up_is_off_and_bounded_unless_asked():
    defaults = {"signup_enabled": "false", "signup_daily_emails": "50", "signup_max_accounts": "100"}
    defaults["mail_daily_limit"] = "0"  # no limit
    for key, value in defaults.items():
        d = settings.BY_KEY[key]
        assert settings.resolve(d, {}, {}) == (value, "default")
        assert settings.resolve(d, {}, {d.env: "nonsense"}) == (value, "default")
        assert settings.resolve(d, {}, {d.env: "true" if key == "signup_enabled" else "7"})[1] == "env"


@pytest.mark.parametrize("key", ["signup_daily_emails", "signup_max_accounts"])
@pytest.mark.parametrize("bad", ["", "0", "-1", "1.5", "100001", "²"])
def test_sign_up_limits_are_whole_numbers(key, bad):
    with pytest.raises(ValueError):
        check(key, bad)
