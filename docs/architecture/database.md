# Database

One PostgreSQL database with two schemas. How to prepare it is in [PostgreSQL](../services/postgresql.md).

| Schema | Content | Managed by |
|---|---|---|
| `public` | The application | The API, with Alembic migrations in `api/migrations` |
| `sftpgo` | FTP accounts and SFTPGo's own tables | SFTPGo, under its own role |

## Application tables

```mermaid
erDiagram
    users ||--o{ albums : owns
    users ||--o{ photos : owns
    users ||--o{ import_events : sent
    albums |o--o{ photos : contains
    albums ||--o{ album_archives : "downloaded as"
    photos |o--o{ import_events : "became"
    users ||--o{ sessions : has
    users ||--o{ webauthn_credentials : has
    users ||--o{ recovery_codes : has
    users ||--o{ mfa_challenges : has
    users ||--o{ password_resets : has
    users |o--o{ invitations : "sent or created from"
```

| Table | Holds |
|---|---|
| `users` | Admin and photographers: identity, public profile, import quality, live album, second factors |
| `sessions` | Open web sessions (hash of the cookie token) |
| `albums` | Albums, with their share link and password hash |
| `photos` | One row per stored photo: files, status, shot details |
| `album_archives` | An album as .zip, one per album and kind (JPEG, RAW, guests): requested, being built, ready or failed |
| `import_events` | One row per file received: stored, duplicate or rejected |
| `invitations`, `password_resets` | Single-use links (token hashes) |
| `signups` | Addresses waiting to be confirmed (token hashes), deleted when the link expires |
| `email_changes` | New addresses waiting to be confirmed, one per account (token hashes) |
| `mail_requests` | E-mails people triggered over the last 24 hours, as keyed hashes, for the sending limits |
| `webauthn_credentials`, `recovery_codes`, `mfa_challenges` | Second factors and sign-ins in progress |
| `audit_events` | The audit trail. No foreign key: it outlives deleted accounts |
| `instance_settings` | Settings saved from the administration space, and the instance's pictures |
| `worker_instances` | Running workers, for the status page |

The complete definition is in `api/src/erclair_api/db/models.py`.

Two things have no row of their own:

- the **camera roll** is the photos without an album;
- an **import** is computed from `import_events` when the log is read.

## Who writes

The API reads and writes everything except what the worker produces. The worker, in plain SQL:

| Table | Worker access |
|---|---|
| `users`, `instance_settings` | read |
| `photos` | insert, read, update |
| `import_events` | insert |
| `worker_instances` | insert, update, delete |
| `album_archives` | read, update, delete (the API inserts the requests) |

## Migrations

The API container runs `alembic upgrade head` before serving. Tests check that the models match the migrated schema and that every downgrade works.

To add one:

```bash
cd api && uv run alembic revision -m "describe the change"
```

Then change `models.py` to match.
