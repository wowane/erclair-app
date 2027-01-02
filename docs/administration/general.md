# General

The language, the camera time zone, the address of the web app, the invitation validity, [open sign-up](photographers.md#open-sign-up) and the two-factor policy are in **Administration → General**. A variable set by the deployment [takes precedence](index.md#which-value-applies) and locks the setting.

| Setting | API variable | Also read by | Default |
|---|---|---|---|
| Interface language (`en`, `fr`) | `API_LOCALE` | `WEB_LOCALE` | `en` |
| Camera time zone | `API_CAMERA_TIMEZONE` | `WORKER_CAMERA_TIMEZONE` | `Europe/Paris` |
| Address of the web app | `API_PUBLIC_URL` | | `http://localhost:3001` |
| Invitation validity, 1 to 90 days | `API_INVITATION_VALID_DAYS` | | `7` |
| [Open sign-up](photographers.md#open-sign-up) | `API_SIGNUP_ENABLED` | | `false` |
| [Confirmation e-mails](photographers.md#address-changes) per day (sign-ups and address changes), 1 to 100000 | `API_SIGNUP_DAILY_EMAILS` | | `50` |
| Photographers at most, 1 to 100000 | `API_SIGNUP_MAX_ACCOUNTS` | | `100` |
| [Automatic e-mails per day](email.md#daily-limit), up to 100000 | `API_MAIL_DAILY_LIMIT` | | `0` (no limit) |
| Two-factor authentication required | `API_REQUIRE_2FA` | | `false` |
| [E-mail sending](email.md) | `API_MAIL_*`, `API_SMTP_*` | | not set up |

The language and the time zone are applied by the web app and the worker from their own variable. To lock one, set **both** variables to the same value.

Set `API_PUBLIC_URL` to the address people open: links sent by e-mail start with it, and passkeys are bound to it.
