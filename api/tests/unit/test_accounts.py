import pytest

from erclair_api.accounts.users import LOGIN_RE
from erclair_api.serializers import camera_label, ftp_status


@pytest.mark.parametrize(
    "make, model, label",
    [
        ("SONY", "ILCE-7M4", "Sony ILCE-7M4"),
        ("Canon", "Canon EOS R5", "Canon EOS R5"),
        ("NIKON CORPORATION", "NIKON Z 6_2", "Nikon Z 6_2"),
        ("FUJIFILM", "X-T5", "Fujifilm X-T5"),
        ("OM Digital Solutions", "OM-1", "OM-1"),
        (None, "X100V", "X100V"),
        ("  ", "X100V", "X100V"),
        ("SONY", None, "SONY"),
        (None, None, None),
    ],
)
def test_camera_label(make, model, label):
    assert camera_label(make, model) == label


@pytest.mark.parametrize("login", ["lea", "l.dupont", "lea_d-2", "a" * 32, "p1-cam"])
def test_login_rule_accepts(login):
    assert LOGIN_RE.match(login)


@pytest.mark.parametrize(
    "login", ["ab", "-lea", "Lea", "lea dupont", "lea/../x", "a" * 33, "lea@x.fr", "lea+x"]
)
def test_login_rule_rejects(login):
    """The login is also typed on a camera and names the SFTPGo account: no @, +, spaces or path tricks."""
    assert not LOGIN_RE.match(login)


def test_ftp_status_without_account():
    assert ftp_status(None) == {"exists": False}


def test_ftp_status_maps_sftpgo_fields():
    status = ftp_status(
        {"status": 1, "last_login": 1_763_373_600_000, "used_quota_size": 2048, "used_quota_files": 3}
    )
    assert status == {
        "exists": True,
        "enabled": True,
        "last_login": "2025-11-17T10:00:00+00:00",
        "used_bytes": 2048,
        "used_files": 3,
    }
    assert ftp_status({"status": 0, "last_login": 0}) == {
        "exists": True,
        "enabled": False,
        "last_login": None,  # SFTPGo reports 0 for "never"
        "used_bytes": 0,
        "used_files": 0,
    }
