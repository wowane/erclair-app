# AGENTS.md

Rules for AI agents (and humans) working on this repository. Read it before changing anything; update it when a rule changes. How things work in detail lives in the code and in `docs/`.

## Product

erclair gives a camera what a phone already has: every shot goes to the cloud as it is taken. Photographers set up their camera's FTP upload **once**; a worker validates and stores every photo (JPEG and RAW, any brand), and the web app shows it quickly on their phone, tablet or computer. Albums can be shared with guests through a QR code. Three jobs drive every feature: **see**, **share**, **take home**.

- Slogan: **Shared in a flash.** / **Partagé en un éclair.** Pitch: **A better way to sync and share your photos, straight from your camera. Effortless, no app required, and self-hostable.** / **Une meilleure façon de synchroniser et partager vos photos, directement depuis votre boîtier. Sans effort, pas d'application requise, et auto-hébergeable.** Three steps: set up, connect, shoot.
- Highlighted features, as on the public site https://erclair.io: live, password-protected albums, full-size JPEG and RAW, several photographers per instance, encrypted transfers (FTPS), your own identity, album as .zip. erclair is not a backup.
- README, docs, app copy and the site tell the same story. A feature's status follows what the repository ships; report any gap with the site. The repository says "quickly", never a delay in seconds.
- Any camera with FTP transfer is a target (Sony, Canon, Nikon, Fujifilm…): never write brand-specific code paths.

## Map

```
web/      Next.js UI only: no business logic, no DB, S3 or SFTPGo access. Read web/AGENTS.md (this Next.js differs from your training data).
api/      Flask API: all business logic; owns the DB schema (Alembic, api/migrations).
worker/   Python ingest worker: validates, stores, derives. Separate image.
e2e/      pytest + Playwright against a running stack.
deploy/   docker-compose/ (one server, published images), kustomize/ (Kubernetes: base = web, API, worker, SFTPGo; an instance's settings in overlays/example), helm/ (chart for the same services, whose Secrets and certificates come from the cluster's own tools; optional PostgreSQL and SeaweedFS as external subcharts, with generated passwords), guides in docs/deployment/; monitoring/ (alerts, infra and product Grafana dashboards, metric catalog).
docs/     MkDocs site (`make docs`; `docs/Dockerfile` serves it with nginx, built from the root), screenshots/.
scripts/  infrastructure helpers (postgres/, seaweedfs/), fake camera, sample photos, demo data and README screenshots.
.github/  CI: ci.yml chains one reusable workflow per stage (quality, test, review, build, release); `Gate` is the required check, the Claude review never blocks.
```

`web/`, `api/`, `worker/` and `e2e/` are self-contained (own manifest, lockfile; Dockerfile for the services). Python packages: `erclair_api`, `erclair_worker` under `src/`.

Where code goes (keep files short: split a module or component past ~300 lines, by responsibility):
- `api/src/erclair_api/`: `routes/` is the HTTP layer only (blueprints, `schemas.py`, parse, call, audit, answer); business logic lives in one package per domain (`auth/`, `accounts/`, `library/`, `instance/`, `mail/`) or technical concern (`db/`, `security/` with no Flask nor DB, `integrations/`, `observability/`). Domains never import `routes/`. A package that exposes a public API re-exports it from its `__init__.py` (`auth/mfa`).
- `worker/src/erclair_worker/`: `ingest.py` (the loop), `ingest_area.py` (SFTPGo HTTP client), `media/` (pure functions of the bytes), `archives/` (album .zip builder, own thread), `observability/`, `settings.py`.
- `web/src/`: `app/` holds routes, with components used by one route next to it (several: a private `_folder`); shared components go in `components/<area>/` (`ui/` for building blocks, `shell/`, `brand/`, `photos/`, `albums/`, `space/`, `imports/`, `admin/`); `lib/api/` talks to the API, the rest of `lib/` is pure, tested helpers. Import with `@/`, no barrel files.
- Tests mirror what they test: `api/tests/unit|integration/test_<module>.py`, `worker/tests/test_<module>.py`, `*.test.ts` next to the file.

## Architecture rules

**Boundaries**
- The browser reaches Flask through Next's `/api/*` rewrite; server components call it directly with the forwarded cookie. No CORS, first-party cookie.
- The API owns the schema. The worker uses plain SQL: it reads `users`, writes `photos`, `import_events`, `worker_instances`, and builds the `album_archives` the API asks for.
- Per-photographer settings (import presets…) are decided in the API; the worker only reads their values on `users`.
- Instance settings (language, camera time zone, public URL, sign-up, e-mail) live in `instance_settings`, changed from the admin space (`api/…/instance/settings.py`). Resolution order everywhere: environment variable when set (the admin sees it locked), else the saved value, else the default. An empty variable is unset. The API must see these variables too (it reports the lock); the worker reads the table in plain SQL. Secret settings (SMTP password, mail API key) are encrypted with a key derived from `SECRET_KEY` and never returned: the API only says whether they are set.
- S3 only through the standard S3 API (boto3, path-style): SeaweedFS locally, any provider in production. Never MinIO.
- Buckets belong to the infrastructure: no app creates one (`scripts/seaweedfs/init-buckets.sh` does for SeaweedFS), no app key may. `/api/health` reports whether the API can list the library bucket and the ingest area, without ever failing the probe nor writing (S3 bills requests).
- Two places that never mix: the **ingest area** (what cameras upload, with `processing/` and `quarantine/`: on SFTPGo's disk) and the **library** S3 bucket (what the app serves: only the worker writes photos, the API signs URLs).
- S3 is for the library only: SFTPGo gets no S3 key, and nothing about ingest goes through S3. The API and the worker **never read SFTPGo's disk directly**: they use its HTTP API with a **service account** (HTTP only, no upload) the API creates and reconciles. The API puts the FTP accounts of its own users back in their folder of `API_SFTPGO_DATA_DIR` on start.
- Browsers get photos through 5-minute signed S3 URLs after an ownership check. Nothing proxies image bytes.

**Ingest**
- One identifier: the `login` is also the FTP username (SFTPGo account name, `users.ftp_username` copy). It cannot be changed after creation; a photographer can edit their e-mail (`PUT /api/me/email`, stored once confirmed), their name and their public profile (`PUT /api/me/profile`).
- SFTPGo is the FTP server (REST API for accounts, per-user chroot on its disk, HTTP file API, FTPS, quotas). Its accounts live in Postgres schema `sftpgo`, role `sftpgo`, which cannot read `public`.
- SFTPGo writes to `ingest/<login>/`, with atomic uploads (`SFTPGO_COMMON__UPLOAD_MODE=1`, kept in every deployment file): a file gets its name only once its transfer is over. Until then it is `.sftpgo-upload.<id>.<name>` in the same folder: the worker and the API skip it, and the worker quarantines it (`incomplete`) after 24 hours without a write.
- The worker **claims** a file (moves it to `processing/<login>/<epoch>~<escaped path>`) before reading it, so a file sent again under the same name is never deleted unread. Claims left behind are resumed. The claim name is read by the API too (shared test vector).
- No file-type filtering at the FTP level (it would block `DCIM/100MSDCF/`): the worker checks magic bytes.
- The worker is idempotent: content-addressed keys, `INSERT … ON CONFLICT DO NOTHING`, claimed file deleted last. Safe to replay. After an insert it checks that the original is still there, in case the expiry just deleted the same photo.
- Invalid or orphan files go to `quarantine/<reason>/…`, never deleted silently. Formats excluded by `WORKER_IMPORT_EXTENSIONS` are dropped without download and logged.
- Every received file gets an `import_events` row (stored, duplicate, rejected + reason). Imports (runs without a 15-min pause) are computed on read: grouping changes need no migration.
- One worker replica only: it is replay-safe, not concurrency-safe.

**Photos**
- Lifecycle `processing → ready | failed`: the row is inserted once the original is stored, then `media/derive.py` (a pure function of the bytes) writes thumbnail (800 px), web size (1600 px), blurhash, size and EXIF.
- Derivatives carry no metadata at all (no GPS). Originals are never altered, except JPEGs above the photographer's limits: re-encoded with the camera's APPn/COM segments copied byte for byte. RAW is never modified or decoded: exiftool reads metadata and extracts the embedded preview.
- Galleries sort on `sort_at` (capture time, else reception time) with an opaque `(sort_at, id)` cursor. Capture times without offset are read in `CAMERA_TIMEZONE`.
- One live album per photographer (`users.live_album_id`); otherwise photos go to the camera roll (`album_id IS NULL`). Deleting an album never deletes photos.
- Deleting photos (`library/photos.py`): the row first, then the original and both derivatives, including their deterministic keys in case the worker is deriving right now.
- Expiry (`library/expiry.py`, off by default): with `API_LIBRARY_EXPIRY_DAYS`, a scheduled job calls `DELETE /api/library/expired` until nothing is left. Age counts from `created_at` (arrival, set by Postgres), never from a camera's clock; an album goes once old and empty, never the live one; every .zip archive goes too, except those built or downloaded within the hour or being built. Here the rows are locked, the objects go, then the rows: what S3 refuses keeps its row and is tried again, and a photo the camera sends again meanwhile waits for the end. A call ends within the web server's 30 seconds.

**Storage layout**
```
ingest area (SFTPGo's disk)
  ingest/<login>/…                                    written by cameras
  processing/<login>/<epoch>~<escaped path>           claimed by the worker
  quarantine/<reason>/<login>/…
library bucket
  library/<user_id>/originals/<sha[:2]>/<sha256>.<ext>  sha256 of the uploaded file
  library/<user_id>/thumbs/<sha[:2]>/<sha256>.jpg       800 px, no metadata
  library/<user_id>/web/<sha[:2]>/<sha256>.jpg          1600 px, no metadata
  library/<user_id>/archives/<album_id>/<fingerprint>.zip  album as .zip, built by the worker
```

**Album archives** (`library/archives.py`, worker `archives/`)
- An archive is a cache, never data: requested by the API (live album stopped, or on demand), built by the worker in its own thread (never blocking ingest), deleted after `WORKER_ARCHIVE_RETENTION_DAYS` without download, built again on request.
- Its content (sorted `<sha256>:<source>` lines) and fingerprint are computed alike by the API and the worker (shared test vector). A stale archive is never served. The camera roll has none; guests' archives never hold a RAW (its web size instead).
- Two archives of an album with the same content share one file: never delete it while another row uses it. Lock several rows of `album_archives` by album, then kind (API and worker alike), or they deadlock.

**Configuration and observability**
- One configuration file per app: `api/.env`, `worker/.env`, `web/.env` (created by `make setup` from the `.env.example` next to each), and every variable carries its app's prefix: `API_`, `WORKER_`, `WEB_`. The infrastructure (Postgres, SeaweedFS, SFTPGo) has no file: `docker-compose.yml` carries its development values (override from the shell, e.g. `FTP_PASSIVE_IP`). A value two apps need is written in both files (`API_LOCALE` + `WEB_LOCALE`, `API_CAMERA_TIMEZONE` + `WORKER_CAMERA_TIMEZONE`, `API_SFTPGO_SERVICE_USER` / `_PASSWORD` + `WORKER_SFTPGO_USER` / `_PASSWORD`). Only image-level variables (`APP_VERSION`, `PROMETHEUS_MULTIPROC_DIR`, `NODE_ENV`) and third-party ones (`SFTPGO_*`, `POSTGRES_*`, `OTEL_*` beyond the endpoint) keep their names.
- Every variable exists in its app's `.env.example` with a working local default (never a real secret) and is reported on the admin system page (`api/…/instance/system.py`, `worker/…/observability/status.py`, `web/src/lib/system.ts`), with `secret` set when sensitive: its value never leaves the process.
- The admin account is reconciled with `API_ADMIN_LOGIN` / `API_ADMIN_PASSWORD` / `API_ADMIN_EMAIL` on every API start; its password cannot be changed in the app. Users sign in with `login`; `email` is contact only.
- Metrics on a dedicated port per service (0 = off); traces only when `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Names `erclair_<service>_*`, bounded labels only (never a user, email, album, photo or file name). A new metric goes in its service's `observability/metrics.py`, is tested and listed in `deploy/monitoring/README.md`. Library gauges are read from every API replica: aggregate them with `max`.

## Security

- Sessions: random token in an `HttpOnly; SameSite=Lax` cookie, only its sha256 stored. Passwords hashed with scrypt.
- Every route has `@login_required` or `@admin_required`, except `/api/public/albums/<slug>` (guests), `/api/public/instance` (the interface language and the instance's identity, needed by the login page), `/api/public/instance/assets/<name>` (its logos and icon, PNG only, chosen by the admin), `/api/public/mail/banner` (the invitation e-mail's picture: a mail client cannot sign in; chosen by the admin, nothing private) `/api/public/invitations/<token>` (sign-up: the unguessable link is the credential) and `/api/public/signup` (open sign-up, when the instance allows it: asks for the e-mailed link, which is then the credential) and `/api/public/email-change/<token>` (confirms a new address: same rule); `/api/auth/login` and its second step `/api/auth/mfa/*` (the token a correct password produced is the credential) and `/api/library/expired` (`@library_token_required`: a scheduled job's bearer token, `API_LIBRARY_EXPIRED_TOKEN`; no session opens it, the token opens nothing else, and how long photos are kept is never the caller's choice). A photographer only sees their own data; foreign resources answer `404`.
- The admin's tracking script (`analytics_script`, public through `/api/public/instance`) runs on every page except those whose address is a credential (`/invite/*`, `/signup/*`, `/confirm-email/*`, `/reset-password/*`) and its settings page (`web/src/lib/analytics.ts`). A new page with a token in its URL is added there.
- CSRF: every write requires `Content-Type: application/json`.
- Shared albums (`/a/<slug>`): guests get that album's photos in full: derivatives to browse, the original JPEG to download or save to their phone, and the shot details (camera, lens, exposure, format, size) — the point of sharing is that they can use the files. **Never a RAW** (they get the web size instead), never the FTP path nor reception data, never another album's photos. They also see the photographer's optional public profile (bio and typed links: phone, e-mail, website, Instagram…, each chosen by the photographer), only once the album is unlocked. The account e-mail is never shown: an address only appears if the photographer types it as a link. Guests never manage sharing: no share button on the guest page. The password unlock cookie is an HMAC of (album id, password hash), so a password change revokes it. Unshared albums and suspended photographers' albums answer `404`; guest pages are `noindex`.
- Invitations: random token, only its sha256 stored, single use, 7 days, one 404 for every invalid link. E-mail goes through `mail/transport.py` only: TLS mandatory for SMTP (plain only on a private network), no credential in logs or errors.
- Open sign-up (`accounts/signups.py`, off by default): the address is confirmed before anything exists (no account, FTP access nor password), the answer never tells whether it has an account, 24-hour single-use link.
- An address is stored on an account only once a link sent to it is followed (`accounts/email_changes.py`; at once when e-mail is not set up, or typed by the admin): otherwise an account could have messages sent to somebody else's mailbox. Same answer whether it is taken or not.
- What is kept for a while (unconfirmed addresses, counted e-mails) is deleted by `accounts/housekeeping.py`: add a new one there.
- Every e-mail a person can trigger goes through `mail/limits.py` (`reserve`) before it is sent: limits per mailbox, per account, per visitor, and per day for the instance. A new one is added there.
- A message sent from a thread gets its `MailConfig` from the request: there is no Flask context in the thread to read settings from.
- No personal data in application logs: never a name nor an e-mail address (log a stable code, an id or a count), and SQL errors without their values. Only the audit trail holds logins and IP addresses; an address typed as a login is masked.
- Second factors (`api/…/auth/mfa/`): TOTP, WebAuthn (own verifier in `security/webauthn.py`, no dependency), e-mailed code, recovery codes. A correct password with a factor opens no session until `/api/auth/mfa/verify` accepts one answer; failures are counted per account. Managing factors asks for the password again. `REQUIRE_2FA` / the admin setting `require_2fa` makes it mandatory for every account, admin included: `login_required` answers `403 mfa_setup_required` outside `/api/auth/me` and `/api/me/mfa`. Secrets are encrypted (`secrets_box`, one purpose per use); recovery codes and tokens are stored as sha256.
- Generated passwords are shown once. FTP passwords avoid look-alike characters (typed on a camera): 16 lowercase letters and digits, no special characters. The FTP password is never the web password: both are generated independently, and a web password chosen by a person may not have the FTP shape (`password_reserved`). SFTPGo users are FTP-only.
- Deleting a user removes their SFTPGo account, ingest folders, S3 prefix and rows.
- Destructive actions always go through a confirmation dialog.

**Secrets**
- Never commit secrets, and never read, print or paste the values of an app's `.env` (`api/.env`, `worker/.env`, `web/.env`, or any `.env.*` except `.env.example`): this includes `cat`, `grep`, `source` or echoing variables. To check configuration, read the `.env.example` or list names only (`cut -d= -f1 api/.env`). The env files of `deploy/` may be read, but a password or key found there is never printed, pasted nor committed.
- Keep the guardrails: `.gitignore` on `.env*`, read denials in `.claude/settings.json` (`deploy/` excepted), and a gitleaks scan when in doubt (`docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.30.1 git /repo --no-banner --redact`).
- If a secret leaks, say so immediately and rotate it.

## Language and copy

- **English** everywhere in the repository: code, comments, logs, API errors, URL paths, commits, PRs, docs.
- **Web UI in English and French**, one language per deployment (`WEB_LOCALE`, else the admin's choice; read at run time on every request: never keep `t` or an `Intl` formatter in a module-level constant, use `perLocale`, and `generateMetadata = pageTitle(…)` for titles). All copy lives in `web/src/i18n/` (`fr/` defines the `Messages` type, `en/` implements it, one file per area in both); components read `t` from `@/i18n` and never hardcode strings. Every key exists in every locale (tested).
- The API returns stable codes `{"error", "message", "field"?}`; the UI shows its own copy per code (`t.errors.byCode` / `byField`), the English `message` is a fallback. Every code has copy in every locale (tested).
- The README describes what ships today, short and inviting; its feature tables may list planned items, marked as such. Other future work belongs in issues, not in the docs.
- Documentation (`docs/`): check every statement against the code and run the commands it gives. Configuration is given as `KEY=value` blocks that can be copied into an env file (no quotes, no trailing comment). Installation guides are added one at a time, once tested.

## UI

- Palettes in `web/src/lib/themes.json` (one entry per theme, set on the page as `--p-*` variables), semantic tokens in `web/src/styles/tokens.css` (the stylesheet is `web/src/app/globals.css`, which imports one file per area from `web/src/styles/`, in cascade order). Default theme: sage `#3E5A44`, butter `#E8D58B`, paper `#F3F0E8`, night forest `#18241A`; Outfit and Plus Jakarta Sans. Plain CSS, no framework, never a hard-coded theme colour (white, black shadows and status colours aside).
- **White label** (`docs/administration/customization.md`): the instance has its own name, tagline, pictures, theme and footer. Never write "erclair" in copy, e-mails or the UI: take the name from the brand (`useBrand` / `getBrand` in web, `branding.current()` in the API), and show pictures with `components/brand/`. `LogoMark` and `Wordmark` are erclair's own, for the built-in identity and the signature only. A new preset theme (`docs/contributing/development.md`) is an entry in `lib/themes.json` and its name in both locales; `make themes` copies the file to the API, never edit that copy (checked by `lib/themes.test.ts`); custom colours are derived in `lib/palette.ts`, and its contrast thresholds are repeated in `api/…/instance/themes.py`. Technical names (FTP accounts, metrics, logs, API docs) stay erclair.
- Photos first. One set of components, two layouts split at 720 px, same light palette on both. The brand colour (sage by default) only in the top bar and as tints on content; dark surfaces are the exceptions (camera settings drawer, dock, tab bar, viewer, share drawer).
- Liquid glass only on the floating layer (top bar, dock, tab bar, `.fab`, menus, dialogs, viewer controls, chips on photos), with the `--glass-*` tokens and their solid fallbacks; content stays solid. A glass surface that contains glass paints itself on a `::before` (`backdrop-filter` blocks its children's backdrop).
- Admin configuration: one section of the settings menu = one page, **without tabs** nor switches that hide part of the settings. Group with titled cards, one under the other.
- The settings menu keeps this order (`web/src/app/(app)/admin/settings/SettingsNav.tsx`): Status, General, Photographers, Customization, E-mail, Analytics, Audit.
- A page's main creation action is the round floating **+** (`.fab`). Account and sign-out live in the avatar menu. Dialogs are bottom sheets on phones.
- Reuse existing components (`ConfirmButton`, `CopyField`, `MoreMenu`…) and icons from `components/ui/Icon.tsx`. The viewer must not re-render while a finger drags.

## Tests

Each change ships with tests at the lowest level that can catch its bugs.

| Level | Where | Against | Command |
|---|---|---|---|
| Unit | `api/tests/unit`, `worker/tests`, `web/src/**/*.test.ts` | Pure code; SFTPGo and S3 on scripted transports | `make test` |
| Integration | `api/tests/integration` | Real Flask and Postgres (Alembic-migrated); SFTPGo and S3 fakes | `make test` (runs in containers; starts Postgres) |
| End to end | `e2e/tests` | Running stack, camera to browser, desktop and 390 px (Playwright on the host, through uv) | `make e2e` |

- Never wipe real data: integration tests need a `TEST_DATABASE_URL` ending in `_test` (dropped each run); e2e creates and deletes its own photographers.
- Warnings are errors. `make test` and `make lint` run in containers (profile `tools` of `docker-compose.yml`), so Postgres and exiftool are always there. Running pytest on the host skips those tests when missing; CI fails instead.
- Cross-service contracts are tested: models vs. migrations (and downgrades), shared blurhash vectors, error codes vs. locales.
- Credentials never reach test output: pass `Credentials` / SQLAlchemy `URL` objects, not plain strings.
- E2E selects by ids, roles and structure, never copy; no fixed sleeps (`wait_for` in `e2e/tests/stack.py`).
- Coverage floors are in each `pyproject.toml`.

## Local development

```bash
make setup      # once: api/.env, worker/.env, web/.env, venvs (uv sync), web dependencies, Chromium; again when a lockfile changes
make dev        # containers (Postgres 5432, S3 8333, FTP 2121, Mailpit 8025), then the three apps on the host in one terminal: API 5001, web 3001
make infra, then make api | worker | web   # the same, one app per terminal
make docker     # the same apps in containers, from their images (instead of api/worker/web: same ports)
make camera FTP_USER=<u> FTP_PASSWORD=<p>   # simulated camera
make infra | test | e2e | lint | fmt | screenshots | down | reset   # `make help` for the rest; reset deletes local data
```

- The infrastructure (`docker-compose.yml`, default services) always runs in containers; the apps run on the host with `make dev` (all three) or `make api`, `make worker`, `make web` (uv and Next load the app's own `.env`) or in containers with `make docker` (profile `full`). Only `make setup` installs anything. Host tools: uv (Python from `.python-version`), Node from `.nvmrc`, pnpm through corepack, exiftool.
- Check what is already running (`docker ps`, `lsof -i :3001`) before starting anything, and start things through the Makefile (`make infra`, `make dev`, `make down`): the user usually has the stack up.
- The host apps reload on change; migrations and the admin are set up on API start, buckets by the infrastructure (`seaweedfs-init`).
- `make e2e` runs its own instance of the apps (`scripts/e2e.sh`: database `<db>_e2e` recreated each run, its own ingest area and service account, library bucket `<bucket>-e2e`, API 5101, web 3101 as a production build) next to yours, then the suite on 4 browsers (`E2E_WORKERS`); tests changing instance-wide settings are marked `serial` and run alone afterwards. `make screenshots` runs a demo stack with no published port, next to yours.
- In the host venvs call tools as `python -m <tool>` (`uv run python -m pytest`): console scripts keep the path of the venv's first location.
- Use the pnpm pinned in `web/package.json` only, or `web/pnpm-lock.yaml` gets rewritten.
- On nerdctl (Colima/Lima, Rancher Desktop), stop with `make down`, not `docker compose stop`; `compose rm <services>` removes every container of the project (remove by name); `compose run` prints the environment, `.env` values included: keep its output out of logs.

## Before handing back

1. `make lint` and `make test`.
2. `cd web && pnpm build`.
3. `make e2e`; exercise by hand what it does not cover yet, then add the test.
4. UI changes: desktop and 390 px, no horizontal scroll.
5. Anything visible on the space, albums, journal, viewer, share drawer, shared album, account, admin list or login ships with `make screenshots` and the regenerated images; extend the demo data in `scripts/demo.py` (seeded once, kept between runs; a change to it reseeds, `RESEED=1` forces it), never edit images by hand.

## Git

- Work on a branch; commit or push only when asked.
- Conventional commits: `<type>(<scope>): <summary>` with `feat`, `fix`, `chore` ; English, imperative, lower case, no final period, 64 characters max.
- Releases come from release-please: it reads the commits on `main` (so a squashed pull request title follows the same convention) and maintains a release pull request; merging it releases. Never edit `CHANGELOG.md` or `.release-please-manifest.json` by hand.
- Commit bodies and pull request descriptions have three parts: Description (why, user-visible result), Changes (by area), Tests (what ran, what did not).
