# E-mail

Optional. E-mail carries invitations, [sign-up](photographers.md#open-sign-up) links, confirmations of a [new address](photographers.md#address-changes), password-reset links and sign-in codes. Without it, the admin copies invitation links and sends them by hand.

## Sending

Set it up in **Administration → E-mail**, which has a test button, or add these variables to the [API](../services/api.md#configuration):

=== "SMTP"

    ```bash title="api.env"
    API_MAIL_PROVIDER=smtp
    API_MAIL_FROM=erclair <noreply@example.com>
    API_SMTP_HOST=smtp.example.com
    API_SMTP_PORT=587
    API_SMTP_SECURITY=starttls
    API_SMTP_USER=noreply@example.com
    ```

    ```bash title="api-secret.env"
    API_SMTP_PASSWORD=change-me
    ```

=== "HTTP API (Resend)"

    ```bash title="api.env"
    API_MAIL_PROVIDER=api
    API_MAIL_FROM=erclair <noreply@example.com>
    API_MAIL_API_URL=https://api.resend.com/emails
    ```

    ```bash title="api-secret.env"
    API_MAIL_API_KEY=change-me
    ```

| Variable | Notes |
|---|---|
| `API_MAIL_PROVIDER` | `smtp`, `api` or `none` (default) |
| `API_MAIL_FROM` | Sender. Required to send anything |
| `API_SMTP_PORT` | Default `587` |
| `API_SMTP_SECURITY` | `starttls` (default) or `tls`. `none` is accepted only towards a private-network host |
| `API_SMTP_USER`, `API_SMTP_PASSWORD` | When the server requires authentication |
| `API_MAIL_API_URL` | Default: Resend. HTTPS, or HTTP on a private network |
| `API_MAIL_API_KEY` | Sent as a Bearer token |

The HTTP provider posts `{from, to, subject, text, html}`, the format of [Resend](https://resend.com); `API_MAIL_API_URL` can point at another service accepting the same request. For other providers, use their SMTP relay.

SMTP connections verify the server certificate. Every network step times out after 10 seconds.

Secrets saved from the administration space are encrypted in the database with a key derived from `API_SECRET_KEY`, and never displayed again.

## Daily limit

Four messages leave without the admin: the sign-up link, the confirmation of a new address, the password-reset link and the sign-in code. `API_MAIL_DAILY_LIMIT` bounds them together over 24 hours (`0`, the default, is no limit). Invitations and test messages, sent by the admin, are not counted.

```bash title="api.env"
API_MAIL_DAILY_LIMIT=200
```

Once the limit is reached none of them leave, **sign-in codes included**: an account whose only method is the e-mailed code then needs a recovery code. Keep it well above `API_SIGNUP_DAILY_EMAILS`, and prefer an authenticator app or a passkey for the admin.

The number of e-mails sent, failed and refused is in the [metrics](https://github.com/wowane/erclair-app/blob/main/deploy/monitoring/README.md), with Grafana panels and alerts.

## Messages

The invitation and password-reset messages are edited in **Administration → E-mail**: banner (PNG or JPEG, 300 KB at most) and HTML. Once the instance has its own name, logo or icon, the built-in erclair banner is no longer sent.

A custom HTML template follows the identity through these placeholders: `{{brand_header}}`, `{{brand_footer}}`, `{{app_name}}`, and the theme's colours: `{{accent_color}}` with `{{accent_text_color}}` on it, `{{page_color}}`, `{{ink_color}}`, `{{muted_color}}`, `{{line_color}}`, `{{link_color}}` and `{{button_color}}` (a dark fill for white text). A template saved earlier keeps its own markup: add them, or restore the built-in message and edit it again.

The messages follow the instance's [identity](customization.md).
