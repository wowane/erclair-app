# Customization

**Administration → Customization** gives an instance your identity, without a restart or a rebuild.

| Setting | Where it shows | When empty |
|---|---|---|
| **Name** (40 characters) | App, browser tabs, e-mails, new authenticator entries and passkeys | `erclair` |
| **Tagline** (120) | Sign-in and invitation pages, invitation e-mail | The built-in one, translated |
| **Logo** | Top bar, sign-in page, empty screens, e-mails | The erclair symbol |
| **Logo on dark backgrounds** | Dark surfaces | The logo |
| **Name beside the logo** | Turn off when the logo already contains the name | Shown |
| **Icon** | Browser tab, phone home screen | The erclair icon |
| **Colours** | App, shared albums, e-mails | Sage theme |
| **Footer** | A line of text (160) and up to 5 links (`https://`, `http://`, `mailto:`), on pages and e-mails | Nothing |
| **erclair signature** | Foot of pages and e-mails | Shown |

Text, theme and footer are previewed, then published together. Pictures apply as soon as they are uploaded.

## Colours

Choose a preset theme (Sage, Midnight, Lagoon, Electric, Aubergine, Cherry, Brick, Onyx) or **Custom** with three colours: **main**, **accent** and **background**. The other shades are derived from them.

Legibility is enforced: white text needs a contrast of at least 6 on the main colour, the accent at least 4.5 on it, and the background must stay light. The page shows the corrected colour when yours is adjusted.

## Pictures

Choose a PNG, JPEG, WebP or SVG. The browser converts it to a PNG, which removes any script or metadata:

| Picture | Largest size |
|---|---|
| Logos | 1024 × 320 px |
| Icon | 512 × 512 px, square |

Each file is limited to 512 KB. These pictures are **public**, since the sign-in page shows them.

## What keeps the erclair name

The FTP server, the API documentation, metric names and logs. Authenticator entries created earlier keep their name. The e-mail sender is set separately, in the [e-mail settings](email.md).
