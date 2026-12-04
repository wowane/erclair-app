"""White label: the rules of the instance's identity and how its e-mails carry it."""

import json

import pytest

from erclair_api.instance import brand, settings, themes
from erclair_api.instance.brand import Brand, FooterLink
from erclair_api.instance.themes import DEFAULT_THEME, THEMES, ThemeColors, contrast, mail_colors
from erclair_api.mail import emails

LINK = "https://x.test/invite/t"
OWN_COLOURS = ThemeColors("#1f4e68", "#f0d9a8", "#eef2f4")
OWN = Brand(
    name="Studio Lumen",
    tagline="Vos souvenirs, tout de suite.",
    theme="lagoon",
    footer_text="© Lumen",
    footer_links=(FooterLink("Legal", "https://lumen.test/legal"),),
    signature=False,
    logo="/api/public/instance/assets/logo?v=ab12",
)


def check(key, value):
    return settings.BY_KEY[key].check(value)


def test_default_identity_is_erclairs():
    assert Brand().own is False
    assert Brand(theme="lagoon", footer_text="x").own is False  # colours and footer keep erclair's pictures
    assert Brand(name="Lumen").own and Brand(icon="/i").own
    assert DEFAULT_THEME in THEMES and settings.BY_KEY["theme"].default == DEFAULT_THEME


def test_texts_are_one_trimmed_line():
    assert check("brand_name", "  Studio Lumen ") == "Studio Lumen"
    assert check("brand_name", "") == ""
    for bad in ("x" * (brand.MAX_NAME + 1), "two\nlines", "bell\x07", "two\u2028lines", "tab\there"):
        with pytest.raises(ValueError):
            check("brand_name", bad)


@pytest.mark.parametrize(
    "text",
    [
        "Mentions\u202f: voir ci-dessous",
        "Studio\u00a0Lumen",
        "Famille \U0001f468\u200d\U0001f469\u200d\U0001f467",
    ],
)
def test_texts_keep_their_typography_and_emojis(text):
    assert check("footer_text", text) == text


def test_theme_is_a_closed_list():
    assert check("theme", " Lagoon ") == "lagoon"
    with pytest.raises(ValueError):
        check("theme", "neon")


def test_custom_colours_are_normalised_and_optional():
    assert check("theme", "custom") == "custom"
    assert check("theme_colors", " #1F4E68  #f0d9a8 #EEF2F4 ") == "#1f4e68 #f0d9a8 #eef2f4"
    assert check("theme_colors", "") == ""


@pytest.mark.parametrize(
    "value,reason",
    [
        ("#1f4e68 #f0d9a8", "three colours"),
        ("red #f0d9a8 #eef2f4", "three colours"),
        ("#1f4e68 #f0d9a8 #eef2f4;x", "three colours"),
        ("#7fb0d0 #ffffff #ffffff", "too light"),
        ("#1f4e68 #2a5f7c #eef2f4", "too close"),
        ("#1f4e68 #f0d9a8 #808080", "stay light"),
    ],
)
def test_custom_colours_must_stay_legible(value, reason):
    with pytest.raises(ValueError, match=reason):
        check("theme_colors", value)


@pytest.mark.parametrize("theme", THEMES)
def test_every_preset_passes_the_rules_for_white_text(theme):
    assert themes.contrast(THEMES[theme].brand, "#ffffff") >= themes.MIN_BRAND_CONTRAST


def test_custom_colours_dress_the_e_mails():
    own = Brand(theme="custom", colors=ThemeColors("#123456", "#fdebb0", "#f4f4f4"))
    html = emails.invitation("en", "A", LINK, 7, brand=own)[2]
    assert "background-color:#fdebb0" in html and "color:#123456" in html
    assert 'bgcolor="#f4f4f4"' in html
    assert "color:#123456" in emails.verification_code("en", "A", "123456", 10, brand=own)[2]


def test_footer_links_are_normalised():
    raw = json.dumps([{"label": " Contact ", "url": " mailto:a@lumen.test ", "extra": 1}])
    assert check("footer_links", raw) == '[{"label": "Contact", "url": "mailto:a@lumen.test"}]'
    assert check("footer_links", "[]") == ""


@pytest.mark.parametrize(
    "value",
    [
        "not json",
        "{}",
        '["a"]',
        '[{"label": "", "url": "https://a.test"}]',
        '[{"label": "x", "url": "javascript:alert(1)"}]',
        '[{"label": "x", "url": "data:text/html,x"}]',
        '[{"label": "x", "url": "//a.test"}]',
        '[{"label": "x", "url": "https://a.test/a b"}]',
        json.dumps([{"label": "x", "url": "https://a.test"}] * (brand.MAX_FOOTER_LINKS + 1)),
    ],
)
def test_footer_links_refuse_the_rest(value):
    with pytest.raises(ValueError):
        check("footer_links", value)


@pytest.mark.parametrize("locale", ["en", "fr"])
def test_an_own_identity_replaces_erclair_in_every_message(locale):
    app_url = "https://x.test"
    messages = [
        emails.invitation(locale, "Camille", LINK, 7, brand=OWN),
        emails.password_reset(locale, "Camille", "camille", app_url + "/reset-password/t", 30, brand=OWN),
        emails.verification_code(locale, "Camille", "123456", 10, brand=OWN),
    ]
    for subject, text, html in messages:
        assert "Studio Lumen" in subject + text
        assert "erclair" not in (subject + text + html).lower()
        assert "{{" not in html
    assert emails.check_message(locale, OWN)[0].startswith("Studio Lumen")


def test_the_built_in_message_carries_logo_colours_tagline_and_footer():
    _, _, html = emails.invitation("en", "A", LINK, 7, brand=OWN)
    assert 'src="https://x.test/api/public/instance/assets/logo?v=ab12"' in html
    assert THEMES["lagoon"].accent in html and "Vos souvenirs, tout de suite." in html
    assert "© Lumen" in html and 'href="https://lumen.test/legal"' in html
    assert "mail-banner" not in html and emails.SOURCE_URL not in html


@pytest.mark.parametrize(
    "colours",
    [*(mail_colors(theme, None) for theme in THEMES), mail_colors("custom", OWN_COLOURS)],
)
def test_every_theme_keeps_the_built_in_message_legible(colours):
    assert contrast(colours.accent_text, colours.accent) >= 4.5
    assert contrast(colours.ink, "#ffffff") >= 4.5 and contrast("#ffffff", colours.button) >= 4.5
    for background in ("#ffffff", colours.page):
        assert contrast(colours.muted, background) >= 4.5


def test_the_signature_follows_its_switch_only():
    _, _, html = emails.invitation("en", "A", LINK, 7, brand=Brand(name="Lumen"))
    assert emails.SOURCE_URL in html


def test_an_uploaded_banner_heads_the_message():
    _, _, html = emails.invitation("en", "A", LINK, 7, banner="https://x.test/b.png", brand=OWN)
    assert 'src="https://x.test/b.png" alt="Studio Lumen"' in html


def test_the_brand_is_escaped_and_never_read_as_a_field():
    sly = Brand(
        name="{inviter} <b>",
        footer_text="<script>x</script>",
        footer_links=(FooterLink('"><img>', 'https://a.test/"onmouseover="x'),),
    )
    subject, _, html = emails.invitation("en", "Camille", LINK, 7, brand=sly)
    assert subject == "Camille invites you to {inviter} <b>"
    assert "<script>x" not in html and "<b>" not in html and "<img>" not in html
    assert '"onmouseover="' not in html


def test_old_templates_keep_their_shape_on_an_own_identity():
    tpl = '<img src="{{banner}}"><img src="{{logo}}"><img src="{{logo_wordmark}}">{{app_name}} {{link}}'
    _, _, html = emails.invitation("en", "A", LINK, 7, tpl, brand=Brand(name="Lumen", signature=False))
    for name in ("mail-blank-banner", "mail-blank", "mail-blank-wordmark"):
        assert f'src="https://x.test/{name}.png"' in html
    assert "mail-logo" not in html and "mail-banner" not in html and "Lumen" in html


def test_an_own_logo_never_takes_the_place_of_the_signature():
    tpl = '<img src="{{logo}}"><img src="{{logo_wordmark}}">{{link}}'
    _, _, html = emails.invitation("en", "A", LINK, 7, tpl, brand=Brand(name="Lumen", logo="/l"))
    assert 'src="https://x.test/l"><img src="https://x.test/mail-logo-wordmark.png"' in html


def test_the_signature_switch_empties_its_picture_in_a_custom_template():
    tpl = '<img src="{{logo_wordmark}}">{{link}}'
    _, _, html = emails.invitation("en", "A", LINK, 7, tpl, brand=Brand(signature=False))
    assert "mail-blank-wordmark.png" in html
