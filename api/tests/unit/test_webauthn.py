import pytest
from authenticator import Authenticator, cbor

from erclair_api.security import webauthn
from erclair_api.security.webauthn import b64u, unb64u

RP = webauthn.relying_party("https://photos.example.test")


def make():
    return Authenticator(RP.id, RP.origin)


def register(key, challenge=None, **kw):
    challenge = challenge or webauthn.new_challenge()
    options = webauthn.creation_options(RP, b"user", "lea", "Léa", challenge, [])
    cred = key.register(options, **kw)
    r = cred["response"]
    return challenge, lambda: webauthn.verify_registration(
        RP, challenge, unb64u(r["clientDataJSON"]), unb64u(r["attestationObject"])
    )


def sign(key, challenge, **kw):
    options = webauthn.request_options(RP, challenge, [(key.credential_id, [])])
    r = key.assert_(options, **kw)["response"]
    return unb64u(r["clientDataJSON"]), unb64u(r["authenticatorData"]), unb64u(r["signature"])


def test_the_relying_party_is_the_public_address():
    assert RP.id == "photos.example.test" and RP.origin == "https://photos.example.test" and RP.usable
    local = webauthn.relying_party("http://localhost:3001")
    assert (local.id, local.origin, local.usable) == ("localhost", "http://localhost:3001", True)
    assert not webauthn.relying_party("http://photos.example.test").usable  # browsers refuse WebAuthn there


def test_options_carry_what_the_browser_needs():
    options = webauthn.creation_options(RP, b"u", "lea", "Léa", b"c" * 32, [b"old"])
    assert options["rp"]["id"] == RP.id and options["attestation"] == "none"
    assert [p["alg"] for p in options["pubKeyCredParams"]] == [-7, -257]
    assert options["excludeCredentials"] == [{"type": "public-key", "id": b64u(b"old")}]
    asked = webauthn.request_options(RP, b"c" * 32, [(b"k", ["usb"])])
    assert asked["allowCredentials"] == [{"type": "public-key", "id": b64u(b"k"), "transports": ["usb"]}]


def test_registration_then_sign_in():
    key = make()
    _, verify = register(key)
    found = verify()
    assert found.credential_id == key.credential_id and found.public_key == key.cose_key()
    challenge = webauthn.new_challenge()
    count = webauthn.verify_assertion(
        RP, challenge, found.public_key, found.sign_count, *sign(key, challenge)
    )
    assert count == 1


def test_a_signature_from_another_key_is_refused():
    key, other = make(), make()
    found = register(key)[1]()
    challenge = webauthn.new_challenge()
    with pytest.raises(webauthn.WebAuthnError, match="signature"):
        webauthn.verify_assertion(RP, challenge, found.public_key, 0, *sign(other, challenge))


def test_the_challenge_origin_and_relying_party_must_match():
    key = make()
    found = register(key)[1]()
    challenge = webauthn.new_challenge()
    cd, ad, sig = sign(key, challenge)
    with pytest.raises(webauthn.WebAuthnError, match="challenge"):
        webauthn.verify_assertion(RP, webauthn.new_challenge(), found.public_key, 0, cd, ad, sig)
    with pytest.raises(webauthn.WebAuthnError, match="origin"):
        webauthn.verify_assertion(
            RP, challenge, found.public_key, 0, *sign(key, challenge, origin="https://evil.test")
        )
    elsewhere = webauthn.relying_party("https://other.example.test")
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_assertion(elsewhere, challenge, found.public_key, 0, cd, ad, sig)
    with pytest.raises(webauthn.WebAuthnError, match="present"):
        webauthn.verify_assertion(RP, challenge, found.public_key, 0, *sign(key, challenge, flags=0))


def test_a_registration_cannot_be_used_to_sign_in():
    key = make()
    challenge = webauthn.new_challenge()
    options = webauthn.creation_options(RP, b"u", "lea", "Léa", challenge, [])
    cd = unb64u(key.register(options)["response"]["clientDataJSON"])
    found = register(key)[1]()
    with pytest.raises(webauthn.WebAuthnError, match="ceremony"):
        webauthn.verify_assertion(RP, challenge, found.public_key, 0, cd, b"", b"")


def test_a_counter_that_does_not_increase_means_a_clone():
    key = make()
    found = register(key)[1]()
    challenge = webauthn.new_challenge()
    args = sign(key, challenge)  # count 1
    assert webauthn.verify_assertion(RP, challenge, found.public_key, 0, *args) == 1
    with pytest.raises(webauthn.WebAuthnError, match="sign count"):
        webauthn.verify_assertion(RP, challenge, found.public_key, 1, *args)


def test_authenticators_without_a_counter_are_fine():
    key = make()
    found = register(key)[1]()
    key.sign_count = -1  # assert_ adds one: the authenticator always reports 0, like a synced passkey
    challenge = webauthn.new_challenge()
    assert webauthn.verify_assertion(RP, challenge, found.public_key, 0, *sign(key, challenge)) == 0


def test_registration_refuses_bad_input():
    key = make()
    challenge, verify = register(key)
    verify()
    _, wrong_origin = register(key, challenge, origin="https://evil.test")
    with pytest.raises(webauthn.WebAuthnError, match="origin"):
        wrong_origin()
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_registration(RP, challenge, b"{}", b"\x00")
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_registration(RP, challenge, b"not json", cbor({"authData": b""}))
    with pytest.raises(webauthn.WebAuthnError, match="short"):
        r = key.register(webauthn.creation_options(RP, b"u", "a", "a", challenge, []))["response"]
        webauthn.verify_registration(RP, challenge, unb64u(r["clientDataJSON"]), cbor({"authData": b"x"}))


def test_unsupported_key_types_are_refused():
    key = make()
    challenge = webauthn.new_challenge()
    cose = cbor({1: 4, 3: -7})
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_assertion(RP, challenge, cose, 0, *sign(key, challenge))


def test_base64url_helpers():
    assert unb64u(b64u(b"\xfb\xff\xfe")) == b"\xfb\xff\xfe"
    assert "=" not in b64u(b"a")
