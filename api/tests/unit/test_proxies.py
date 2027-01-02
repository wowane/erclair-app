import pytest

from erclair_api.config import Config
from erclair_api.security.proxies import client_address, client_group, parse_networks

WEB = "172.30.0.10"
TRUSTED = parse_networks(f"{WEB}, 10.0.0.0/8, fd00::/8")


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        # One proxy in front of the web app, which adds nothing to the header
        (WEB, "203.0.113.7", "203.0.113.7"),
        # Several: the trusted ones are skipped, what the client wrote further left is ignored
        (WEB, "6.6.6.6, 203.0.113.7, 10.1.1.1", "203.0.113.7"),
        # A connection that is not from a trusted proxy: its header is ignored
        ("198.51.100.4", "6.6.6.6", "198.51.100.4"),
        # No header, or nothing but trusted addresses: the furthest one known
        (WEB, "", WEB),
        (WEB, "10.2.2.2, 10.1.1.1", "10.2.2.2"),
        # An entry that is not an address is not recorded
        (WEB, "203.0.113.7, unknown", WEB),
        (WEB, "<script>, 10.1.1.1", "10.1.1.1"),
        # IPv6, and an IPv4 peer reported by a dual-stack socket
        ("fd00::1", "2001:db8::7", "2001:db8::7"),
        (f"::ffff:{WEB}", "203.0.113.7", "203.0.113.7"),
        (None, "6.6.6.6", None),
    ],
)
def test_client_address(peer, forwarded, expected):
    assert client_address(peer, forwarded, TRUSTED) == expected


def test_no_trusted_proxy_ignores_the_header():
    assert client_address(WEB, "6.6.6.6", ()) == WEB


@pytest.mark.parametrize(
    ("peer", "forwarded", "trusted", "expected"),
    [
        (WEB, "203.0.113.7", TRUSTED, "203.0.113.7"),
        (WEB, "2001:db8:1:2:3:4:5:6", TRUSTED, "2001:db8:1:2::/64"),
        # Not known: nobody is trusted to say, or the header brings nothing more than a proxy
        (WEB, "203.0.113.7", (), None),
        (WEB, "", TRUSTED, None),
        (WEB, "10.2.2.2", TRUSTED, None),
        (None, "203.0.113.7", TRUSTED, None),
    ],
)
def test_client_group(peer, forwarded, trusted, expected):
    assert client_group(peer, forwarded, trusted) == expected


def test_networks_are_addresses_or_ranges():
    assert parse_networks("") == ()
    assert [str(n) for n in parse_networks(" 127.0.0.1 ,::1, 10.0.0.0/8,")] == [
        "127.0.0.1/32",
        "::1/128",
        "10.0.0.0/8",
    ]
    for wrong in ("web", "10.0.0.5/8", "1"):
        with pytest.raises(ValueError):
            parse_networks(wrong)


def test_a_wrong_value_stops_the_api_with_the_variable_name(monkeypatch):
    for name in (
        "API_DATABASE_URL",
        "API_SFTPGO_ADMIN_USER",
        "API_SFTPGO_ADMIN_PASSWORD",
        "API_SFTPGO_SERVICE_PASSWORD",
        "API_S3_ACCESS_KEY_ID",
        "API_S3_SECRET_ACCESS_KEY",
    ):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("API_TRUSTED_PROXIES", "web")
    with pytest.raises(RuntimeError, match="API_TRUSTED_PROXIES"):
        Config.from_env()
