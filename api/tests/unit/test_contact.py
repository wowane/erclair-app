"""A photographer's public profile: normalisation of what guests will see and click."""

import pytest

from erclair_api.accounts import contact
from erclair_api.db.models import User


@pytest.mark.parametrize(
    "raw, clean",
    [
        ("example.com", "https://example.com"),
        ("  http://www.example.com/  ", "http://www.example.com"),
        ("https://example.com/portfolio?a=1", "https://example.com/portfolio?a=1"),
        ("", None),
        (None, None),
    ],
)
def test_website(raw, clean):
    assert contact.clean_website(raw) == clean


@pytest.mark.parametrize(
    "raw", ["javascript:alert(1)", "ftp://example.com", "https://localhost", "exa mple.com", "https://"]
)
def test_website_rejects_other_schemes_and_nonsense(raw):
    with pytest.raises(ValueError):
        contact.clean_website(raw)


@pytest.mark.parametrize(
    "raw, clean",
    [
        ("@Atelier.Moreau", "atelier.moreau"),
        ("atelier_moreau", "atelier_moreau"),
        ("https://www.instagram.com/atelier.moreau/?hl=fr", "atelier.moreau"),
        ("instagram.com/atelier.moreau", "atelier.moreau"),
        (" ", None),
    ],
)
def test_instagram(raw, clean):
    assert contact.clean_instagram(raw) == clean


@pytest.mark.parametrize("raw", ["https://evil.example/atelier", "two words", "a" * 31, "@@@"])
def test_instagram_rejects_what_is_not_a_handle(raw):
    with pytest.raises(ValueError):
        contact.clean_instagram(raw)


def test_phone():
    assert contact.clean_phone("  +33 6  12 34 56 78 ") == "+33 6 12 34 56 78"
    assert contact.clean_phone("") is None
    for bad in ["12", "call me", "+33 6 12 34 56 78 90 12 34 56"]:
        with pytest.raises(ValueError):
            contact.clean_phone(bad)


def test_bio():
    assert contact.clean_bio("  Weddings.\r\nAnd portraits.  ") == "Weddings.\nAnd portraits."
    with pytest.raises(ValueError):
        contact.clean_bio("x" * 301)
    with pytest.raises(ValueError):
        contact.clean_bio("bad\x00byte")


@pytest.mark.parametrize(
    "kind, raw, clean",
    [
        ("whatsapp", "+33 6 12 34 56 78", "+33 6 12 34 56 78"),
        ("email", " ines@example.com ", "ines@example.com"),
        ("x", "https://twitter.com/Ines_M?lang=fr", "ines_m"),
        ("tiktok", "@ines.m", "ines.m"),
        ("facebook", "facebook.com/atelier.moreau", "https://facebook.com/atelier.moreau"),
        ("youtube", "https://youtu.be/abc", "https://youtu.be/abc"),
        ("linkedin", "https://www.linkedin.com/in/ines", "https://www.linkedin.com/in/ines"),
    ],
)
def test_links_are_normalised_by_kind(kind, raw, clean):
    assert contact.clean_links([{"kind": kind, "value": raw}]) == [{"kind": kind, "value": clean}]


@pytest.mark.parametrize(
    "kind, raw",
    [
        ("email", "not an address"),
        ("x", "https://evil.example/ines"),
        ("facebook", "https://evil.example/atelier"),
        ("youtube", "https://example.com/watch"),
        ("tiktok", "a" * 25),
        ("javascript", "alert(1)"),
    ],
)
def test_links_reject_the_wrong_value_for_their_kind(kind, raw):
    with pytest.raises(ValueError):
        contact.clean_links([{"kind": kind, "value": raw}])


def test_links_drop_empty_values_and_are_capped():
    assert contact.clean_links([{"kind": "phone", "value": " "}, {"kind": "website", "value": None}]) == []
    too_many = [{"kind": "website", "value": f"site{i}.com"} for i in range(contact.LINKS_MAX + 1)]
    with pytest.raises(ValueError):
        contact.clean_links(too_many)


def test_public_profile_is_empty_until_something_is_filled_in():
    owner = User(name="Inès Moreau", links=[])
    assert contact.public_profile(owner, None) is None
    assert contact.public_profile(owner, "https://s3/avatar.jpg")["name"] == "Inès Moreau"
    owner.links = [{"kind": "instagram", "value": "ines"}]
    assert contact.public_profile(owner, None)["links"] == [{"kind": "instagram", "value": "ines"}]


def test_public_profile_never_carries_the_account_email():
    owner = User(name="Inès", email="ines@example.com", links=[{"kind": "instagram", "value": "ines"}])
    assert "ines@example.com" not in str(contact.public_profile(owner, None))
