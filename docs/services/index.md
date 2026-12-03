# Services

What runs in an erclair instance, and how to configure it. Each page below gives the variables of one service in blocks you can copy.

| Service | Image | Listens on | Reachable by | Instances |
|---|---|---|---|---|
| [Web](web.md) | `erclair-web` | 3000 | Browsers, over HTTPS | one or more |
| [API](api.md) | `erclair-api` | 5000, metrics 9101 | The web app | one |
| [Worker](worker.md) | `erclair-worker` | metrics 9102 | Nobody | **exactly one** |
| [FTP server](sftpgo.md) | `drakkan/sftpgo` | 2121 + passive ports, HTTP 8080, metrics 9103 | Cameras (FTP); the API and the worker (HTTP) | one |
| [PostgreSQL](postgresql.md) | `postgres` or managed | 5432 | API, worker, SFTPGo | one database |
| [S3 storage](s3.md) | any S3 provider, or SeaweedFS | provider's | API, worker, browsers | one bucket |

erclair's images, `erclair-api`, `erclair-worker` and `erclair-web`, are built from the Dockerfile in each app's folder. The exact SFTPGo, PostgreSQL and SeaweedFS versions in use are pinned in `docker-compose.yml`.

## Start order

1. PostgreSQL, then the one-time [preparation of the `sftpgo` schema](postgresql.md#prepare-the-sftpgo-schema).
2. S3, with the library bucket created. No erclair service creates a bucket.
3. SFTPGo.
4. API: it migrates the database and creates the admin account.
5. Worker and web.

## Using the configuration blocks

Each service has up to two blocks, in the `KEY=value` format:

- **Configuration**: values that are not sensitive;
- **Secrets**: passwords and keys.

Save them as two files, such as `api.env` and `api-secret.env`, replace the example hosts and every `change-me`, then pass them to the service as environment variables. With Docker Compose:

```yaml
services:
  api:
    env_file:
      - api.env
      - api-secret.env
```

Keep one `KEY=value` per line, without quotes and without a comment after a value, so that every tool reads the same value. Services read their variables when they start: restart them after a change.

The hosts `postgres`, `seaweedfs`, `sftpgo` and `api` are service names on the internal network; `*.example.com` are your public addresses.

Generate each secret separately:

```bash
openssl rand -base64 32 | tr -d '/+='
```

!!! danger "Never commit a secrets file"

## Values that must match

Several services need the same value under different names.

| Value | Variables |
|---|---|
| Database password | `API_DATABASE_URL`, `WORKER_DATABASE_URL`, `PGPASSWORD`, `POSTGRES_PASSWORD` |
| `sftpgo` role password | `SFTPGO_DB_PASSWORD`, `SFTPGO_DATA_PROVIDER__PASSWORD` |
| SFTPGo administrator | `API_SFTPGO_ADMIN_USER` and `_PASSWORD`, `SFTPGO_DEFAULT_ADMIN_USERNAME` and `_PASSWORD` |
| Service account | `API_SFTPGO_SERVICE_USER`, `WORKER_SFTPGO_USER` |
| Service account password | `API_SFTPGO_SERVICE_PASSWORD`, `WORKER_SFTPGO_PASSWORD` |
| Library bucket | `API_S3_LIBRARY_BUCKET`, `WORKER_S3_LIBRARY_BUCKET`, `S3_LIBRARY_BUCKET` |
| API's S3 keys | `API_S3_ACCESS_KEY_ID` and `_SECRET_ACCESS_KEY`, `S3_API_*` |
| Worker's S3 keys | `WORKER_S3_ACCESS_KEY_ID` and `_SECRET_ACCESS_KEY`, `S3_WORKER_*` |
| FTP port | `API_FTP_PUBLIC_PORT`, the port you publish for SFTPGo |
| Language, if locked | `API_LOCALE`, `WEB_LOCALE` |
| Camera time zone, if locked | `API_CAMERA_TIMEZONE`, `WORKER_CAMERA_TIMEZONE` |

The `S3_*` variables only exist when you run the [bundled SeaweedFS](s3.md#bundled-seaweedfs).

## Checking the result

**Administration → Status** shows the version and the effective configuration of the web app, the API and the worker. Secrets only appear as set or not set.
