# Sign-in and security

Who can sign in, and how.

## Accounts

- Two roles: **admin** and **photographer**.
- A password chosen in the app has at least 10 characters.
- Generated passwords are shown once. A web password can never have the shape of an FTP password.
- The admin account follows `API_ADMIN_LOGIN` and `API_ADMIN_PASSWORD`, applied at every API start.

## Two-factor authentication

Optional, or mandatory for every account, admin included (`API_REQUIRE_2FA` or [**Administration → General**](general.md)). An account that still has to set one up only reaches its account page.

| Method | Notes |
|---|---|
| Authenticator app | TOTP, 6 digits, 30 seconds. A code works once. The secret is stored encrypted |
| Passkey or security key | WebAuthn. Needs HTTPS (or `localhost`) and the right `API_PUBLIC_URL` |
| E-mailed code | 6 digits, valid 10 minutes, 5 sends per sign-in, 30 seconds apart, 10 over 24 hours per account (20 per mailbox). Needs [e-mail](email.md) set up |
| Recovery codes | 10 single-use codes, given with the first method |

- A correct password alone opens no session.
- 5 wrong answers lock the second step for 5 minutes.
- Managing methods asks for the password again.
- Changing the account's e-mail address turns the e-mailed code off, once the new address is [confirmed](photographers.md#address-changes).
- **Lost access:** the admin removes a person's methods from their page. For the admin account itself, someone with database access has to do it:

    ```sql
    UPDATE users SET totp_secret = NULL, totp_enabled_at = NULL, totp_last_step = NULL,
                     email_2fa = false, mfa_failures = 0, mfa_locked_until = NULL
     WHERE login = 'admin';
    DELETE FROM webauthn_credentials WHERE user_id = (SELECT id FROM users WHERE login = 'admin');
    DELETE FROM recovery_codes      WHERE user_id = (SELECT id FROM users WHERE login = 'admin');
    ```

## Password reset

A reset link contains a random token, stored only as a hash. It is valid for 60 minutes, works once, and every invalid link gets the same `404`. A new request closes the previous link. Using it sets the password and closes every session, without signing in.

The reset form always gives the same answer, whether or not an account exists. It sends at most one message every 2 minutes and 5 per hour per account, 10 over 24 hours (20 per mailbox), within the instance's [daily limit](email.md#daily-limit), and never to the admin. Consider rate-limiting `/api/public/` on your reverse proxy.
