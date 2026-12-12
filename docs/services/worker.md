# Worker

Turns uploaded files into photos: validation, storage, thumbnails and metadata. Also builds albums as .zip archives, in a thread of its own so that ingest never waits. The [photo lifecycle](../architecture/photo-lifecycle.md) describes each step.

- **Image:** `erclair-worker` (includes exiftool), metrics **9102**.
- **Needs:** PostgreSQL migrated by the API, SFTPGo's HTTP API, the library bucket.
- **Expose:** nothing.
- **Instances:** **exactly one.** Two workers would process the same files at the same time.

## Configuration

=== "Configuration"

    ```bash title="worker.env"
    WORKER_SFTPGO_URL=http://sftpgo:8080
    WORKER_SFTPGO_USER=erclair-service
    WORKER_S3_ENDPOINT=http://seaweedfs:8333
    WORKER_S3_REGION=us-east-1
    WORKER_S3_LIBRARY_BUCKET=erclair-library
    WORKER_IMPORT_EXTENSIONS=jpg,jpeg,raw
    WORKER_POLL_SECONDS=3
    WORKER_SETTLE_SECONDS=2
    WORKER_ARCHIVE_RETENTION_DAYS=30
    WORKER_METRICS_PORT=9102
    ```

=== "Secrets"

    ```bash title="worker-secret.env"
    WORKER_DATABASE_URL=postgresql://erclair:change-me@postgres:5432/erclair
    WORKER_SFTPGO_PASSWORD=change-me
    WORKER_S3_ACCESS_KEY_ID=change-me
    WORKER_S3_SECRET_ACCESS_KEY=change-me
    ```

## Variables

`WORKER_DATABASE_URL`
:   **Required.** `postgresql://user:password@host:5432/database`, without the `+psycopg` the API uses.

`WORKER_S3_ACCESS_KEY_ID`, `WORKER_S3_SECRET_ACCESS_KEY`
:   **Required.** The worker's key pair, for the library bucket.

`WORKER_SFTPGO_PASSWORD`
:   **Required.** Password of the service account, the value of `API_SFTPGO_SERVICE_PASSWORD`.

`WORKER_SFTPGO_URL`, `WORKER_SFTPGO_USER`
:   SFTPGo's HTTP API and the service account, the value of `API_SFTPGO_SERVICE_USER`. Defaults: `http://localhost:8080`, `erclair-service`. The API creates the account: until it has, the worker logs a failed pass and retries.

`WORKER_S3_ENDPOINT`, `WORKER_S3_REGION`
:   Defaults: `http://localhost:8333`, `us-east-1`.

`WORKER_S3_LIBRARY_BUCKET`
:   Default: `erclair-library`.

`WORKER_IMPORT_EXTENSIONS`
:   Formats to import. Default: `jpg,jpeg,raw`. See below.

`WORKER_POLL_SECONDS`
:   Longest pause between two looks at the ingest area when it is idle. Default: `3`.

`WORKER_SETTLE_SECONDS`
:   Minimum age of an uploaded file before it is taken. Default: `2`.

`WORKER_CAMERA_TIMEZONE`
:   Time zone of camera clocks, for cameras that record no UTC offset. Unset: the admin chooses it (default `Europe/Paris`), applied within 30 seconds. Set: locked; give `API_CAMERA_TIMEZONE` the same value.

`WORKER_ARCHIVE_RETENTION_DAYS`
:   Days an album archive (.zip) is kept after its last download, or after it was built when nobody downloaded it. Default: `30`. `0` keeps archives until their album is deleted. A deleted archive is prepared again when someone asks for it: see [album archives](../architecture/storage.md#album-archives).

`WORKER_METRICS_PORT`
:   Prometheus port. Default: `0` (off).

`WORKER_OTLP_ENDPOINT`
:   OTLP/HTTP collector for traces. Default: empty (off).

## Supported formats

| Format | Extensions |
|---|---|
| JPEG | `jpg`, `jpeg` |
| Sony RAW | `arw`, `srf`, `sr2` |
| Canon RAW | `cr2`, `cr3` |
| Nikon RAW | `nef`, `nrw` |
| Fujifilm RAW | `raf` |
| OM System / Olympus RAW | `orf` |
| Panasonic RAW | `rw2` |
| Pentax RAW | `pef` |
| Samsung RAW | `srw` |
| Adobe DNG | `dng` |

`WORKER_IMPORT_EXTENSIONS` selects among them; `raw` stands for every RAW extension, and an empty value means everything.

| Value | Imports |
|---|---|
| `jpg,jpeg,raw` | JPEG and every supported RAW |
| `jpg,jpeg` | JPEG only |
| `jpg,jpeg,arw` | JPEG and Sony ARW |

A supported format left out is listed as **excluded** in the import log, then deleted without being downloaded. This suits a camera sending RAW and JPEG when only the JPEG should be kept. An unknown value stops the worker at start-up.

## Import quality

Chosen per photographer in the app, and applied to JPEGs only.

| Quality | Longest side | Weight |
|---|---|---|
| Original | unchanged | unchanged |
| High definition | 3840 px at most | 4 MB at most |
| Web | 2048 px at most | 1 MB at most |

A JPEG within the limits is stored as uploaded. Otherwise it is re-encoded, keeping the camera's metadata segments (EXIF, XMP, IPTC, colour profile). The weight limit is met on a best-effort basis, without going below 640 px. If re-encoding fails, the file is stored as uploaded.

## Operation

- On `SIGTERM`, the worker finishes the current file and exits.
- A photographer's folder that cannot be listed is logged and retried; the others are imported meanwhile.
- It reports its version and configuration every 15 seconds to the status page, which shows it offline after 2 minutes of silence.
- Without exiftool (only possible outside the image), photos get no shot details and RAW files no preview.
