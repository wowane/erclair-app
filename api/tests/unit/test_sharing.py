import pytest

from erclair_api.errors import ApiError
from erclair_api.library.sharing import normalize_slug, slugify


@pytest.mark.parametrize(
    "name, slug",
    [
        ("Mariage Claire & Tom", "mariage-claire-tom"),
        ("  Gala d'été 2026 ", "gala-d-ete-2026"),
        ("Œuvre — Noël", "uvre-noel"),
        ("A", "album-a"),
        ("!!!", "album"),
        ("x" * 80, "x" * 50),
    ],
)
def test_slugify(name, slug):
    assert slugify(name) == slug


def test_normalize_slug_lowercases_and_trims():
    assert normalize_slug("  Claire-Tom ") == "claire-tom"


@pytest.mark.parametrize("slug", ["ab", "-ab", "ab-", "a--b", "a b", "é-té", "a" * 61, ""])
def test_normalize_slug_rejects(slug):
    with pytest.raises(ApiError) as e:
        normalize_slug(slug)
    assert (e.value.status, e.value.code, e.value.field) == (400, "invalid_share_slug", "slug")
