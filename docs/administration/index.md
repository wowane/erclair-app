# Overview

Some settings can be chosen by the admin in the app, without a restart, or fixed by the deployment.

| Page | Covers |
|---|---|
| [General](general.md) | Language, time zone, address, invitation validity, open sign-up, two-factor policy |
| [Photographers](photographers.md) | Invitations, open sign-up, account creation, suspension, deletion |
| [Sign-in and security](sign-in.md) | Passwords, two-factor authentication, password reset |
| [Customization](customization.md) | Name, colours, pictures, footer |
| [E-mail](email.md) | Sending and messages |
| [Audit and privacy](audit.md) | Audit trail, client address, tracking script |

## Which value applies

1. The **environment variable**, when set to a valid value. The admin then sees the setting locked.
2. Otherwise, the value **saved by the admin**.
3. Otherwise, the **default**.

An empty variable counts as unset, and an invalid one is ignored.

## Status

**Administration → Status** shows the state of each service, with the version and effective configuration of the web app, the API and the worker. Secrets only appear as set or not set, and the password in a database URL is masked.
