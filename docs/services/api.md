# API

All the business logic, in Flask. It owns the database schema, manages FTP accounts and signs photo URLs.

- **Image:** `erclair-api`, port **5000**, metrics **9101**.
- **Needs:** PostgreSQL, the library bucket, SFTPGo.
- **Expose:** to the web app only.
- **Instances:** one. Migrations run when the container starts.

## Start-up

The container runs, in this order:

1. the database migrations;
2. a bootstrap step that warns about a library bucket it cannot use, creates or updates the service account, points existing FTP accounts at their folder of the ingest area, purges old audit events and expired sign-ups, then creates or updates the admin account;
3. the web server (gunicorn, 2 processes).

An unreachable SFTPGo or bucket produces a warning and does not stop the start. A service account that could not be created then is created on first use (the health check is enough).

**Health check:** `GET /api/health` answers `200` as long as the database does:

```json
{ "status": "ok", "sftpgo": true, "ingest": "ok", "s3": { "library": "ok" } }
```

`ingest` is `ok`, `access_denied` or `unreachable`: the service account signs in and lists the ingest area. The library bucket can also be `missing`. The checks only list, so `ok` does not prove write or delete rights; their results are reused for 60 seconds. Monitor these fields: the status code does not change when FTP or S3 fails.

## Configuration

=== "Configuration"

    ```bash title="api.env"
    API_COOKIE_SECURE=true
    API_PUBLIC_URL=https://photos.example.com
    API_FTP_PUBLIC_HOST=ftp.example.com
    API_FTP_PUBLIC_PORT=2121
    API_SFTPGO_URL=http://sftpgo:8080
    API_S3_ENDPOINT=http://seaweedfs:8333
    API_S3_PUBLIC_ENDPOINT=https://s3.example.com
    API_S3_REGION=us-east-1
    API_S3_LIBRARY_BUCKET=erclair-library
    API_SFTPGO_SERVICE_USER=erclair-service
    API_SFTPGO_DATA_DIR=/srv/sftpgo/erclair
    API_METRICS_PORT=9101
    ```

=== "Secrets"

    ```bash title="api-secret.env"
    API_DATABASE_URL=postgresql+psycopg://erclair:change-me@postgres:5432/erclair
    API_SECRET_KEY=change-me
    API_ADMIN_LOGIN=admin
    API_ADMIN_PASSWORD=change-me
    API_SFTPGO_ADMIN_USER=admin
    API_SFTPGO_ADMIN_PASSWORD=change-me
    API_SFTPGO_SERVICE_PASSWORD=change-me
    API_S3_ACCESS_KEY_ID=change-me
    API_S3_SECRET_ACCESS_KEY=change-me
    ```

Language, time zone, open sign-up, two-factor policy and e-mail can also be set by variables, or left to the admin: see [general settings](../administration/general.md) and [e-mail](../administration/email.md).

## Variables

The default is the one applied when the variable is absent. **Required** means the API does not start without it.

### Accounts and sessions

`API_SECRET_KEY`
:   Signs the shared-album cookies and the e-mailed sign-in codes, and encrypts the secrets stored in the database (e-mail credentials, authenticator-app secrets). Default: `dev`, so **always set it** and keep it stable. Changing it locks guests out of password-protected albums until they enter the password again, empties the saved e-mail secrets and disables enrolled authenticator apps.

`API_ADMIN_LOGIN`, `API_ADMIN_PASSWORD`
:   The admin account, applied at every start: a new password replaces the old one and signs the account out. It cannot be changed in the app. Without both, no admin is created.

`API_ADMIN_EMAIL`
:   Contact address of the admin. Optional.

`API_COOKIE_SECURE`
:   `true` behind HTTPS. Default: `false`.

`API_SESSION_DAYS`
:   Session lifetime. Default: `30`.

`API_TRUSTED_PROXIES`
:   Proxies believed about the client address, in the audit trail and the sign-up limits, as comma-separated IP addresses or CIDR ranges. Default: empty. An invalid value stops the API. See [Client address](../administration/audit.md#client-address).

### Database

`API_DATABASE_URL`
:   **Required.** `postgresql+psycopg://user:password@host:5432/database`.

### FTP server

`API_SFTPGO_URL`
:   SFTPGo's HTTP API. Default: `http://localhost:8080`.

`API_SFTPGO_ADMIN_USER`, `API_SFTPGO_ADMIN_PASSWORD`
:   **Required.** SFTPGo administrator used to manage accounts.

`API_FTP_PUBLIC_HOST`, `API_FTP_PUBLIC_PORT`
:   What photographers are told to type in their camera. Default: `127.0.0.1`, `2121`.

### S3, used by the API

`API_S3_ENDPOINT`
:   S3 as the API reaches it. Default: `http://localhost:8333`.

`API_S3_PUBLIC_ENDPOINT`
:   S3 as **browsers** reach it: signed URLs point there. Default: `http://localhost:8333`.

`API_S3_REGION`
:   Default: `us-east-1`.

`API_S3_LIBRARY_BUCKET`
:   Default: `erclair-library`.

`API_S3_ACCESS_KEY_ID`, `API_S3_SECRET_ACCESS_KEY`
:   **Required.** The API's key pair, for the library bucket.

### Ingest area

Where cameras upload, and how the API and the worker reach it. See [Storage](../architecture/storage.md).

`API_SFTPGO_SERVICE_USER`
:   Name of the SFTPGo account the API creates to see the whole ingest area, over HTTP only. Default: `erclair-service`. An existing account of that name that is not a service account is left untouched and reported.

`API_SFTPGO_SERVICE_PASSWORD`
:   **Required.** Its password, applied at every start. The worker needs the same value (`WORKER_SFTPGO_PASSWORD`).

`API_SFTPGO_DATA_DIR`
:   The folder of the ingest area on SFTPGo's disk, as SFTPGo sees it. Default: `/srv/sftpgo/erclair`.

### Operations

`API_METRICS_PORT`
:   Prometheus port. Default: `0` (off).

`API_OTLP_ENDPOINT`
:   OTLP/HTTP collector for traces. Default: empty (off).

`API_AUDIT_RETENTION_DAYS`
:   Days audit events are kept; `0` keeps them all. Default: `365`.

`API_AUDIT_STDOUT`
:   Also print audit events on standard output. Default: `true`.

`API_SWAGGER_ENABLED`
:   Serve Swagger UI at `/api/docs` and the OpenAPI description at `/api/openapi.json`, to the admin only. Default: `false`.

## HTTP interface

The routes are described by the API itself: enable `API_SWAGGER_ENABLED`. Conventions:

- sessions use the `erclair_session` cookie;
- errors have a stable shape, `{"error": "email_taken", "message": "…", "field": "email"}`; the web app translates the code;
- a write with a body must send `Content-Type: application/json`;
- lists are paged with an opaque cursor;
- another user's resource answers `404`.
