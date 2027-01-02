<div align="center">

<img src="web/public/icon.svg" width="72" alt="" />

# erclair

**Shared in a flash.** ⚡

A better way to sync and share your photos, straight from your camera.<br/>
Effortless, no app required, and self-hostable.

[![CI](https://img.shields.io/github/actions/workflow/status/wowane/erclair-app/ci.yml?branch=main&label=CI)](https://github.com/wowane/erclair-app/actions/workflows/ci.yml?query=branch%3Amain)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-3E5A44)](LICENSE)

[Website](https://erclair.io) · [Features](#-features) · [How it works](#-how-it-works) · [Run locally](#-run-locally) · [Documentation](docs/index.md) · [Contributing](#-contributing)

<img src="docs/screenshots/space-duo.png" alt="A photographer's space on desktop (a live wall of the latest photos, the import route, the camera's FTP settings in a side drawer) and on a phone (a pulse counting the photos received, the latest photo, a tab bar)" width="860" />

</div>

---

## 💡 Why

**Your phone puts every photo in the cloud. Your camera keeps them on a card.**

To see them on a bigger screen, share them or just get them onto your computer, you still need a card reader (the CFexpress one you never have on you), a cable, or one app per brand.

erclair uses the upload feature your camera already has. Set it up once, and every shot follows you:

- **See it now.** On your phone, tablet or computer right after the shutter: look at a series on a big screen, show it to a client.
- **Share it live.** One QR code at a wedding, a match, a birthday or a festival, and everyone sees the photos as they're taken. No app and no account for your guests.
- **Take it home.** No card to copy at 2 a.m.: the album is already online when you get back.

Whatever you shoot with:

- **Any camera.** Sony, Canon, Nikon, Fujifilm… all it needs is FTP support.
- **Encrypted transfers.** Over FTPS.
- **JPEG and RAW.** RAW previews in the gallery, RAW files kept untouched.
- **Many photographers, one instance.** Each gets an isolated space and their own FTP account.
- **Your identity.** Your name, logo, icon and colours.
- **Self-hosted.** Docker and any S3 storage. Your photos stay yours.

> [!IMPORTANT]
> **erclair is not a backup.** Keep your card and your usual backup.

> [!WARNING]
> **erclair is not production ready yet.** Expect bugs and breaking changes. Think twice before exposing an instance to the Internet: you do so at your own risk.

## 📸 How it works

<img src="docs/how-it-works.svg" alt="1. Set up FTP on the camera once. 2. A phone hotspot or any Wi-Fi connects the camera to the internet. 3. Every shot reaches your phone, tablet and computer, quickly. 4. Share the album with a QR code or a private link: guests see the photos as they're taken." />

1. **Set up once.** Type the FTP details erclair gives you into your camera.
2. **Get online.** Your phone's hotspot, or any Wi-Fi with internet access, connects the camera.
3. **On every screen.** Every shot is received quickly and shows up in your space, on your phone, tablet and computer.
4. **Share it live.** Share an album with a QR code or a private link, and the people around you see the photos as they're taken.

Curious about the internals? See the [technical architecture](docs/architecture-modern.svg).

## 🚀 Run locally

You only need Git, `make` and Docker with Compose.

> [!CAUTION]
> This setup is for local use only: it runs with default passwords and publishes its ports (database and storage included) on your machine's network interfaces. Never expose it publicly, and run it on a network you trust.

```bash
git clone https://github.com/wowane/erclair-app.git && cd erclair-app
make docker
```

Open **http://localhost:3001** and sign in as `admin` / `change-me-please`.

Add a photographer, then simulate a camera with the FTP credentials you were given:

```bash
make camera FTP_USER=<username> FTP_PASSWORD=<password>
```

Photos show up in their space quickly. Run `make help` to see every command.

> **Real camera?** Put your machine's LAN IP in `API_FTP_PUBLIC_HOST` (`api/.env`), restart with `make down`, then `FTP_PASSIVE_IP=<that IP> make docker`, and follow the in-app camera setup guide.

**On a server?** Follow the [Docker Compose guide](docs/deployment/docker-compose.md), the [Debian 13 guide](docs/deployment/debian.md) (without containers), or a Kubernetes guide: [Helm](docs/deployment/helm.md) or [Kustomize](docs/deployment/kustomize.md).

More in [Local development](docs/getting-started/local-development.md): working on the code, local addresses, e-mails, reset.

## 🧰 Built with

A photo's journey, in the order it travels:

**[SFTPGo](https://github.com/drakkan/sftpgo)** receives it from the camera, a **Python worker** with [exiftool](https://exiftool.org) fetches and prepares it, **S3 storage** keeps it ([SeaweedFS](https://github.com/seaweedfs/seaweedfs) locally, any S3 provider in production), **PostgreSQL** indexes it, a **[Flask](https://flask.palletsprojects.com) API** serves it and a **[Next.js](https://nextjs.org) app** shows it.

## 📊 Observability

Prometheus metrics on every service, optional OpenTelemetry traces, plus ready-made Grafana dashboards (infra and product) and alert rules. See [`deploy/monitoring/`](deploy/monitoring).

## ✨ Features

| Feature | What it means |
|---|---|
| **Live albums** | New shots appear on your screens and your guests', with no app and no account for them |
| **Protected sharing** | A QR code or a readable link, with an optional password |
| **Full size** | Download JPEG and RAW originals; guests get the JPEG, never the RAW |
| **Album as .zip** | One click for every JPEG or every RAW of an album, prepared when the live stops; guests get theirs too |
| **Imports made easy** | Optional JPEG resizing on arrival, no duplicates, a journal of every session |
| **Multi-photographer** | One instance, an isolated space and an FTP account for each; by invitation, or [open to everyone](docs/administration/photographers.md#open-sign-up) if you choose |
| **Encrypted transfers** | FTPS, if your camera offers it and your server has a certificate ([setup](docs/services/sftpgo.md#ftps)) |
| **Secure sign-in** | Two-factor authentication, passkeys included |
| **Your identity** | Your name, logo, icon and colours |
| **Phone and desktop** | A web interface in English and French |

## ⚙️ CI/CD

[GitHub Actions](.github/workflows/ci.yml) checks every pull request. Docker images are built and pushed from `main` and for releases only.

| Stage | Jobs | Pull request | Push on `main` | Release `vX.Y.Z` |
|---|---|:---:|:---:|:---:|
| 🔍 Quality | `ruff` · `ty` · `hadolint` · `helm` · web types and Biome · `docs` (strict MkDocs build) | ✅ | ✅ | ✅ |
| 🧪 Test | `api` (unit and integration) · `worker` · `web` | ✅ | ✅ | ✅ |
| 🚦 Gate | `Gate`: the status check required to merge | ✅ | ✅ | ✅ |
| 🤖 Review | Claude comments on the changes, without blocking the merge | ✅ | ⛔ | ⛔ |
| 🏗️ Build and push | `api` · `worker` · `web` · `docs` images, to the GitHub registry | ⛔ | ✅ `:latest` | ✅ `:vX.Y.Z` · `:latest` |
| 🚀 Release | [release-please](https://github.com/googleapis/release-please) | ⛔ | 📝 opens or updates the release pull request | 🏷️ tag, GitHub release and `CHANGELOG.md` |

A release is made by merging the release pull request: the same run on `main` then creates it and pushes its images, as `ghcr.io/wowane/erclair-app/erclair-<service>:vX.Y.Z`. End-to-end tests run locally (`make e2e`).

## 🤝 Contributing

Issues, ideas and pull requests are welcome, especially from photographers who can test with their own camera.

- Read [AGENTS.md](AGENTS.md) first: layout, conventions, and the checklist before a pull request.
- To change the code, set up your machine with [Work on the code](docs/getting-started/local-development.md#work-on-the-code).
- Commits follow [Conventional Commits](https://www.conventionalcommits.org).

Improvements are best shared back here as pull requests, so every photographer benefits.

If erclair is useful to you, a ⭐ helps others find it.

Maintained by [@wowane](https://github.com/wowane) ([erwanfroissard.com](https://erwanfroissard.com)).

## 📄 License

Released under the [Apache License 2.0](LICENSE).
