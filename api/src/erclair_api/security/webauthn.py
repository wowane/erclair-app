"""WebAuthn (passkeys, security keys such as a YubiKey, Bitwarden passkeys) as a second factor.

Only what a second factor needs, on top of `cryptography` and a small CBOR reader:
- registration: the browser's attestation is read for the credential id and public key. Attestation
  statements are not verified (we ask for `none`): we do not care which device it is, only that the same
  one answers later;
- sign-in: the signature over the authenticator data and the client data is checked against the stored key.

The relying party is the address people open (`API_PUBLIC_URL`): its host is the RP ID, its origin the only one
accepted. A credential is bound to that host by the authenticator itself, so a look-alike site cannot ask for it.
User verification (PIN, biometrics) is asked for when the authenticator can, not required: the password
already is the first factor.
"""

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import cbor

ES256, RS256, EDDSA = -7, -257, -8
SUPPORTED_ALGORITHMS = (
    ES256,
    RS256,
)  # offered to the browser; EdDSA is still verified when an authenticator uses it
FLAG_UP, FLAG_UV, FLAG_AT = 0x01, 0x04, 0x40
TIMEOUT_MS = 120_000
CHALLENGE_BYTES = 32


class WebAuthnError(ValueError):
    pass


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except ValueError:
        raise WebAuthnError("invalid base64") from None


def new_challenge() -> bytes:
    return secrets.token_bytes(CHALLENGE_BYTES)


@dataclass(frozen=True)
class RelyingParty:
    id: str  # host name, no port
    origin: str  # scheme://host[:port]

    @property
    def usable(self) -> bool:
        """Browsers only offer WebAuthn on HTTPS, and on localhost for development."""
        return self.origin.startswith("https://") or self.id == "localhost"


def relying_party(public_url: str) -> RelyingParty:
    parts = urlsplit(public_url)
    return RelyingParty(id=parts.hostname or "", origin=f"{parts.scheme}://{parts.netloc}")


def creation_options(
    rp: RelyingParty,
    user_id: bytes,
    login: str,
    name: str,
    challenge: bytes,
    exclude: list[bytes],
    rp_name: str = "erclair",
) -> dict:
    """What `navigator.credentials.create({publicKey})` takes, binary values in base64url."""
    return {
        "rp": {"id": rp.id, "name": rp_name},
        "user": {"id": b64u(user_id), "name": login, "displayName": name or login},
        "challenge": b64u(challenge),
        "pubKeyCredParams": [{"type": "public-key", "alg": a} for a in SUPPORTED_ALGORITHMS],
        "timeout": TIMEOUT_MS,
        "attestation": "none",
        "authenticatorSelection": {"residentKey": "preferred", "userVerification": "preferred"},
        "excludeCredentials": [{"type": "public-key", "id": b64u(c)} for c in exclude],
    }


def request_options(rp: RelyingParty, challenge: bytes, allow: list[tuple[bytes, list[str]]]) -> dict:
    """What `navigator.credentials.get({publicKey})` takes."""
    return {
        "rpId": rp.id,
        "challenge": b64u(challenge),
        "timeout": TIMEOUT_MS,
        "userVerification": "preferred",
        "allowCredentials": [
            {"type": "public-key", "id": b64u(c), **({"transports": t} if t else {})} for c, t in allow
        ],
    }


def _client_data(raw: bytes, kind: str, challenge: bytes, rp: RelyingParty) -> None:
    try:
        data = json.loads(raw)
    except ValueError:
        raise WebAuthnError("unreadable client data") from None
    if not isinstance(data, dict) or data.get("type") != kind:
        raise WebAuthnError("wrong ceremony")
    if data.get("challenge") != b64u(challenge):
        raise WebAuthnError("wrong challenge")
    if data.get("origin") != rp.origin:
        raise WebAuthnError("wrong origin")


def _authenticator_data(data: bytes, rp: RelyingParty) -> tuple[int, int]:
    """(flags, sign count) after checking it is for this relying party and the user was present."""
    if len(data) < 37:
        raise WebAuthnError("short authenticator data")
    if data[:32] != hashlib.sha256(rp.id.encode()).digest():
        raise WebAuthnError("wrong relying party")
    flags = data[32]
    if not flags & FLAG_UP:
        raise WebAuthnError("user not present")
    return flags, int.from_bytes(data[33:37], "big")


@dataclass(frozen=True)
class Registered:
    credential_id: bytes
    public_key: bytes  # COSE key, as sent
    sign_count: int


def verify_registration(
    rp: RelyingParty, challenge: bytes, client_data: bytes, attestation: bytes
) -> Registered:
    _client_data(client_data, "webauthn.create", challenge, rp)
    try:
        obj = cbor.loads(attestation)
        auth_data = obj.get("authData") if isinstance(obj, dict) else None
        if not isinstance(auth_data, bytes):
            raise WebAuthnError("no authenticator data")
        flags, count = _authenticator_data(auth_data, rp)
        if not flags & FLAG_AT or len(auth_data) < 55:
            raise WebAuthnError("no credential in the response")
        id_length = int.from_bytes(auth_data[53:55], "big")
        credential_id = auth_data[55 : 55 + id_length]
        if not 16 <= id_length <= 1023 or len(credential_id) != id_length:
            raise WebAuthnError("invalid credential id")
        _, end = cbor.decode(auth_data, 55 + id_length)
        cose = auth_data[55 + id_length : end]
        _public_key(cose)  # must be a key we can verify with
    except cbor.CborError as e:
        raise WebAuthnError("unreadable attestation") from e
    return Registered(credential_id, cose, count)


def _public_key(cose: bytes):
    try:
        key = cbor.loads(cose)
        if not isinstance(key, dict):
            raise WebAuthnError("invalid key")
        kty, alg = key.get(1), key.get(3)
        if kty == 2 and alg == ES256 and key.get(-1) == 1:
            x, y = key[-2], key[-3]
            if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == len(y) == 32):
                raise WebAuthnError("invalid key")
            return ec.EllipticCurvePublicNumbers(
                int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()
            ).public_key()
        if kty == 3 and alg == RS256:
            n, e = key[-1], key[-2]
            if not (isinstance(n, bytes) and isinstance(e, bytes)):
                raise WebAuthnError("invalid key")
            return rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key()
        if kty == 1 and alg == EDDSA and key.get(-1) == 6:
            x = key[-2]
            if not (isinstance(x, bytes) and len(x) == 32):
                raise WebAuthnError("invalid key")
            return Ed25519PublicKey.from_public_bytes(x)
    except (cbor.CborError, KeyError, ValueError, TypeError) as e:
        if isinstance(e, WebAuthnError):
            raise
        raise WebAuthnError("invalid key") from e
    raise WebAuthnError("unsupported key type")


def verify_assertion(
    rp: RelyingParty,
    challenge: bytes,
    public_key: bytes,
    stored_count: int,
    client_data: bytes,
    auth_data: bytes,
    signature: bytes,
) -> int:
    """The credential's new sign count when `signature` proves the holder of the key answered."""
    _client_data(client_data, "webauthn.get", challenge, rp)
    _, count = _authenticator_data(auth_data, rp)
    key = _public_key(public_key)
    signed = auth_data + hashlib.sha256(client_data).digest()
    try:
        if isinstance(key, ec.EllipticCurvePublicKey):
            key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
        elif isinstance(key, rsa.RSAPublicKey):
            key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
        else:
            key.verify(signature, signed)
    except InvalidSignature:
        raise WebAuthnError("bad signature") from None
    if (count or stored_count) and count <= stored_count:
        raise WebAuthnError("sign count did not increase: cloned authenticator?")
    return count
