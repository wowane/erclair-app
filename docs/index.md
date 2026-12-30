# erclair

**Shared in a flash.**

A better way to sync and share your photos, straight from your camera. Effortless, no app required, and self-hostable.

A photographer sets up the FTP upload of their camera **once**. Each photo then goes to the cloud as it is taken: a worker validates and stores it, and the web app shows it on a phone, tablet or computer. An album can be shared with guests through a QR code or a link.

![How it works](how-it-works.svg)

## What it does

- **Live.** Each photo shows up on the photographer's screens, and on the guests' shared album.
- **Protected albums.** Shared by QR code or readable link, with an optional password.
- **Full size.** Photographers save their JPEG and RAW originals, guests the JPEG originals. RAW files are never modified.
- **Multi-photographer.** One instance, an isolated space and FTP account for each.
- **Encrypted transfers.** Over [FTPS](services/sftpgo.md#ftps), with a certificate on the FTP server.
- **Your identity.** Your name, logo, icon and colours.
- **Self-hosted and open source** (Apache 2.0).

Guests need no app and no account. erclair is not a backup: keep the card and your usual backup. The public site is [erclair.io](https://erclair.io).

This documentation is for people who **run, operate or change** erclair.

<div class="grid cards" markdown>

- :material-laptop:{ .lg .card-icon } **[Run it locally](getting-started/local-development.md){ .card-link }**

    ---

    Start the whole stack on your machine, then [send a first photo](getting-started/first-photo.md).

- :material-server:{ .lg .card-icon } **[Deploy it](deployment/index.md){ .card-link }**

    ---

    Your own instance, with Docker Compose or on Kubernetes.

- :material-sitemap-outline:{ .lg .card-icon } **[Understand it](architecture/overview.md){ .card-link }**

    ---

    The services, how they talk to each other, and the journey of a photo.

- :material-tune-variant:{ .lg .card-icon } **[Configure it](services/index.md){ .card-link }**

    ---

    Each service with its variables, ready to copy.

- :material-source-branch:{ .lg .card-icon } **[Change it](contributing/development.md){ .card-link }**

    ---

    Repository layout, tests and conventions.

</div>

## Principles

- **Any camera.** No brand-specific code path: a body that can upload over FTP is a target.
- **Replayable.** Every ingest step is idempotent: after a crash the worker starts the file again.
- **Private by default.** A photographer only sees their own data. Guests only see the albums shared with them.
- **Standard parts.** FTP, the S3 API, PostgreSQL, Prometheus and OpenTelemetry.
