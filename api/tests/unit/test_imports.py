from types import SimpleNamespace

from erclair_api.library.import_presets import PRESETS, import_view


def test_presets_start_with_original_and_shrink():
    assert PRESETS[0].id == "original" and PRESETS[0].max_px is None and PRESETS[0].max_bytes is None
    limited = PRESETS[1:]
    assert all(p.max_px and p.max_bytes for p in limited)
    assert [p.max_px for p in limited] == sorted((p.max_px for p in limited), reverse=True)


def test_import_view_matches_presets():
    for preset in PRESETS:
        user = SimpleNamespace(import_max_px=preset.max_px, import_max_bytes=preset.max_bytes)
        assert import_view(user)["preset"] == preset.id
    odd = SimpleNamespace(import_max_px=1234, import_max_bytes=None)
    assert import_view(odd)["preset"] == "custom"
