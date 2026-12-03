# General

The language, the camera time zone, the address of the web app, the invitation validity and the two-factor policy are in **Administration → General**. A variable set by the deployment [takes precedence](index.md#which-value-applies) and locks the setting.

| Setting | API variable | Also read by | Default |
|---|---|---|---|
| Interface language (`en`, `fr`) | `API_LOCALE` | `WEB_LOCALE` | `en` |
| Camera time zone | `API_CAMERA_TIMEZONE` | `WORKER_CAMERA_TIMEZONE` | `Europe/Paris` |
| Address of the web app | `API_PUBLIC_URL` | | `http://localhost:3001` |
| Invitation validity, 1 to 90 days | `API_INVITATION_VALID_DAYS` | | `7` |
| Two-factor authentication required | `API_REQUIRE_2FA` | | `false` |
| [E-mail sending](email.md) | `API_MAIL_*`, `API_SMTP_*` | | not set up |

The language and the time zone are applied by the web app and the worker from their own variable. To lock one, set **both** variables to the same value.

Set `API_PUBLIC_URL` to the address people open: links sent by e-mail start with it, and passkeys are bound to it.
