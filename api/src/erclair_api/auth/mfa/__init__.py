"""Second factors: authenticator app (TOTP), passkeys and security keys (WebAuthn), e-mailed code, recovery codes.

Signing in
- A correct password with no second factor on the account opens the session, as before.
- With one, nothing opens yet: the answer is `mfa_required`, a short-lived token (only its sha256 is stored) and
  the methods the account has. The session opens when `verify_login` accepts one answer.
- Wrong answers are counted per account, not per attempt: `MAX_FAILURES` in a row lock the second step for
  `LOCK`, so asking for a new token (the password is known to the attacker) gains nothing.
- A TOTP code works once (`users.totp_last_step`), an e-mailed code and a recovery code too.

Enrolling
- Managing factors needs the account's password again (`require_password`), on top of the session.
- A factor only counts once it proved it works (a code typed, a key touched), so nobody locks themselves out
  with a typo. The first factor comes with recovery codes, shown once.
- E-mail as a factor is turned off when the address changes: the code would go somewhere the person did not choose.

Requiring it (`API_REQUIRE_2FA`, or the admin's setting)
- An account without a second factor can sign in but is answered `mfa_setup_required` everywhere except the
  pages that set one up (see auth/sessions.py), until it has one.
"""

from .email_code import (
    EMAIL_MAX_SENDS,
    email_changed,
    email_enable,
    email_remove,
    email_start,
    send_login_email,
)
from .factors import (
    RECOVERY_COUNT,
    has_second_factor,
    mask_email,
    regenerate_recovery_codes,
    require_password,
    required,
    reset_user,
    setup_required,
    status,
)
from .login import MAX_FAILURES, begin_login, verify_login
from .passkeys import MAX_PASSKEYS, passkey_add, passkey_options, passkey_remove
from .totp import totp_confirm, totp_remove, totp_start

METHODS = ("passkey", "totp", "email", "recovery")

__all__ = [
    "EMAIL_MAX_SENDS",
    "MAX_FAILURES",
    "MAX_PASSKEYS",
    "METHODS",
    "RECOVERY_COUNT",
    "begin_login",
    "email_changed",
    "email_enable",
    "email_remove",
    "email_start",
    "has_second_factor",
    "mask_email",
    "passkey_add",
    "passkey_options",
    "passkey_remove",
    "regenerate_recovery_codes",
    "require_password",
    "required",
    "reset_user",
    "send_login_email",
    "setup_required",
    "status",
    "totp_confirm",
    "totp_remove",
    "totp_start",
    "verify_login",
]
