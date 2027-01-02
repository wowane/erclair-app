# Monitoring

Prometheus Operator manifests, alert rules and two Grafana dashboards for the metrics every service exposes. The [catalog of metrics](#metrics-catalog) is at the end.

| File | What |
|---|---|
| `podmonitor.yaml` | Scrapes `api` (9101), `worker` (9102) and `sftpgo` (9103) every 15 s. Needs the Prometheus Operator CRDs. |
| `prometheusrule.yaml` | 20 alerts: pipeline (no worker, stalled pass, ingest backlog, photos stuck, slow delivery, derive failures), API (down, 5xx, latency, login guessing, FTP admin API), e-mail (failing, daily limit reached, volume over 24 hours) and FTP (down, data provider, upload errors, ingest volume). Thresholds are starting points: set the e-mail volume below what your mail service includes. |
| `grafana-infra.json` | "erclair · Infra", for ops and developers: is it up, golden signals, API, worker, queue, failures, album archives, e-mail; FTP server, dependencies and security signals in folded rows. |
| `grafana-product.json` | "erclair · Product": photographers, photos and storage, shooting activity, albums and guests (album downloads as .zip included), sign-ins, onboarding, e-mails per day and open sign-up. |

Import both in Grafana (Dashboards → New → Import) and pick your Prometheus; each links to the other. If you imported the former "erclair · Overview", delete it.

Both have a **Namespace** filter, filled from the `namespace` label of `erclair_build_info` (set by the `PodMonitor`): pick one when the same Prometheus scrapes several instances, and the choice follows you from one dashboard to the other. Keep a single instance selected to read its figures: on **All**, the default, they are mixed (library gauges show the largest instance, not the total). Without a `namespace` label, leave it on **All**.

```bash
kubectl apply -f deploy/monitoring/podmonitor.yaml -f deploy/monitoring/prometheusrule.yaml
```

Without the operator, point your Prometheus (or Grafana Agent / Alloy) at the [endpoints](#endpoints), and load `prometheusrule.yaml`'s `spec.groups` as a plain rules file.

![Infra dashboard: health, golden signals, API, worker and queue](../../docs/screenshots/grafana-infra.png)

*Infra, on synthetic data: a wedding rush, a short burst of API errors, then a worker stalling for ten minutes and catching up.*

![Product dashboard: photographers, photos, storage, sharing and sign-ins](../../docs/screenshots/grafana-product.png)

*Product, on 30 days of synthetic data.*

The product dashboard defaults to 30 days: Prometheus keeps 15 by default, so raise `--storage.tsdb.retention.time` to see them all. Its totals and gauges of the library are exact; counts over a period come from `increase()`, so they are estimates (the first event of a new label value, after a restart, is not counted).

## Endpoints

| Service | Variable | Default | Endpoint |
|---|---|---|---|
| API | `API_METRICS_PORT` | 9101 | `/metrics` |
| Worker | `WORKER_METRICS_PORT` | 9102 | `/metrics` |
| FTP (SFTPGo's own metrics) | `SFTPGO_TELEMETRY__BIND_PORT` | 9103 | `/metrics` |
| Traces (API + worker) | `API_OTLP_ENDPOINT`, `WORKER_OTLP_ENDPOINT` | empty = off | OTLP/HTTP, e.g. `http://collector:4318` |

A port set to `0` turns that endpoint off. The dev stack publishes the three ports on your machine (http://localhost:9101/metrics…). Keep them off any Ingress or public Service.

## Metrics catalog

Labels are bounded on purpose (route templates, error codes, enums): never a photographer, e-mail, album or photo id. Library counters (`erclair_photos*`, `erclair_users`…) are read from Postgres by every API replica, so aggregate them with `max`, not `sum`.

### API (`erclair_api_*` and library gauges)

| Metric | Type | What it tells you |
|---|---|---|
| `erclair_api_http_requests_total{method,route,status}` | counter | Requests per route template (`/api/photos/<uuid:photo_id>/thumb`; unknown paths share `unmatched`) and status |
| `erclair_api_http_request_duration_seconds{method,route}` | histogram | Latency from routing to response |
| `erclair_api_http_requests_in_progress` | gauge | Requests being handled right now |
| `erclair_api_errors_total{code}` | counter | Errors by stable API error code (`invalid_credentials`, `ftp_backend`…) |
| `erclair_api_logins_total{result}` | counter | Logins: `success`, `invalid`, `disabled`. A spike of `invalid` is password guessing |
| `erclair_api_password_resets_total{step}` | counter | Forgotten-password steps: `requested`, `sent`, `completed`, `invalid` (a link refused). Many `requested` with few `sent` is someone probing; many `invalid`, guessing links |
| `erclair_api_signups_total{step}` | counter | Open sign-up steps: `requested`, `sent`, `completed`, `invalid` (a link refused). Many `sent` with few `completed` is someone using the form to write to strangers |
| `erclair_api_mails_total{kind,result}` | counter | E-mails handed to the mail service: `kind` is `invitation`, `signup`, `email_change`, `reset`, `code` or `test`, `result` is `sent` (accepted, which is what gets billed; not proof of delivery) or `failed`. Every message the app sends is counted here |
| `erclair_api_mail_limited_total{kind,limit}` | counter | E-mails people asked for and a limit refused: `kind` is `signup`, `email_change`, `reset` or `code`, `limit` is `mailbox`, `account`, `client` (the visitor), `signups` or `total` (the daily limits). Any `signups` or `total` means real people are being refused |
| `erclair_api_audit_events_total{action,outcome}` | counter | Audit events recorded: `action` is one of the closed list in `api/src/erclair_api/observability/audit.py`, `outcome` is `success`, `failure` or `denied`. A burst of `auth.login_failed` or `auth.mfa_failed` is someone guessing; `access.denied` is a photographer probing admin routes |
| `erclair_api_mfa_attempts_total{method,result}` | counter | Second-factor answers at sign-in: `method` is `totp`, `passkey`, `email` or `recovery`, `result` is `success`, `invalid` or `locked` (an account locked after too many wrong answers). Many `invalid` for one method is someone guessing codes with a stolen password |
| `erclair_api_guest_unlocks_total{result}` | counter | Shared-album password attempts: `success`, `wrong_password`, `not_found` |
| `erclair_api_sftpgo_requests_total{method,status}` | counter | The API's calls to SFTPGo's HTTP API (accounts, pending uploads); `status="error"` = unreachable |
| `erclair_api_sftpgo_request_duration_seconds{method}` | histogram | Latency of those calls |
| `erclair_api_db_query_duration_seconds` | histogram | SQL statement latency |
| `erclair_api_db_connections_in_use` | gauge | Database connections checked out of the pool |
| `erclair_photos{status,format}` | gauge | Photos in the library: `processing`, `ready`, `failed` × `jpeg`, `raw` |
| `erclair_photos_stored_bytes{format}` | gauge | Original bytes stored |
| `erclair_photos_oldest_processing_age_seconds` | gauge | Age of the oldest photo still `processing` (0 when none): grows when the pipeline is stuck |
| `erclair_users{role,state}` | gauge | Accounts: `photographer` / `admin` × `active` / `suspended` |
| `erclair_albums`, `erclair_albums_shared`, `erclair_albums_password_protected` | gauge | Albums, those with a public link, those behind a password |
| `erclair_sessions_active` | gauge | Unexpired login sessions |
| `erclair_workers_registered{state}` | gauge | Workers `online` (seen in the last 2 minutes) or `offline` |
| `erclair_business_db_up` | gauge | 1 when the library gauges could be read from Postgres (cached 15 s) |
| `erclair_build_info{service,version,python}` | gauge | Running version (always 1) |

Under gunicorn the master serves the merged view of its workers (Prometheus multiprocess mode, `gunicorn.conf.py`), so counters are exact whatever the number of processes.

### Worker (`erclair_worker_*`)

| Metric | Type | What it tells you |
|---|---|---|
| `erclair_worker_files_total{outcome,reason}` | counter | Files taken from the ingest area: `stored`, `duplicate`, `rejected` (`reason`: `excluded`, `unsupported`, `mismatch`, `incomplete` for an abandoned transfer), `unknown_user` |
| `erclair_worker_upload_to_ready_seconds` | histogram | From the camera finishing an upload to the photo ready in the gallery: the "quickly" promise |
| `erclair_worker_consume_duration_seconds{outcome}` | histogram | Ingest time per file (download, checks, fit, store), derive excluded |
| `erclair_worker_derive_total{format,result}` | counter | Derive results: `ready`, `failed` (no preview), `deleted` (photographer deleted it meanwhile) |
| `erclair_worker_derive_duration_seconds{format}` | histogram | Thumbnail, web size, blurhash and metadata build time (RAW is slower) |
| `erclair_worker_jpeg_fit_total{result}` | counter | JPEGs vs the photographer's import limits: `fitted`, `unchanged`, `error` |
| `erclair_worker_uploaded_bytes_total` | counter | Bytes received from cameras (stored files) |
| `erclair_worker_stored_bytes_total{format}` | counter | Bytes written to the library, after import limits |
| `erclair_worker_ingest_pending_files` | gauge | Files left in the ingest area after the last pass |
| `erclair_worker_ingest_oldest_pending_age_seconds` | gauge | Age of the oldest of them (0 when empty) |
| `erclair_worker_scan_duration_seconds` | histogram | One pass over the ingest area |
| `erclair_worker_last_pass_timestamp_seconds` | gauge | Unix time of the last completed pass: alert when it stops moving |
| `erclair_worker_errors_total{kind}` | counter | Survived failures: `consume`, `list` (one account's folder), `database`, `loop`, `archive` |
| `erclair_worker_archives_total{kind,result}` | counter | Album archives (`jpeg`, `raw`, `guest`): `built`, `reused` (same content as another archive), `failed`, `discarded` (album deleted meanwhile), `stopped` (shutdown) |
| `erclair_worker_archive_duration_seconds{kind}` | histogram | Time to build one album archive |
| `erclair_worker_archive_bytes_total{kind}` | counter | Bytes of album archives written to the library |
| `erclair_worker_archives_expired_total` | counter | Album archives deleted after `WORKER_ARCHIVE_RETENTION_DAYS` without download |
| `erclair_worker_db_reconnects_total` | counter | Database reconnections |
| `erclair_worker_backfill_photos_total` | counter | Photos derived by the backfill (left `processing` by a crash) |
| `erclair_worker_exiftool_available` | gauge | 1 when exiftool is installed (without it: no RAW preview, no camera metadata) |
| `erclair_build_info{service,version,python}` | gauge | Running version (always 1) |

Plus the standard `process_*` and `python_gc_*` metrics.

### FTP server (SFTPGo's own `sftpgo_*`)

SFTPGo ships its Prometheus exporter; erclair only turns it on and binds it to `SFTPGO_TELEMETRY__BIND_PORT`. The ones the dashboards use:

| Metric | Type | What it tells you |
|---|---|---|
| `sftpgo_active_connections` | gauge | Cameras connected right now |
| `sftpgo_login_attempts_total`, `_login_ok_total`, `_login_ko_total` | counter | FTP logins. Failures: a camera with a stale password after a rotation, or guessing |
| `sftpgo_uploads_total`, `sftpgo_upload_errors_total`, `sftpgo_upload_size` | counter | Uploads, failures and bytes received |
| `sftpgo_no_auth_total` | counter | Clients that left before logging in (scanners, misconfigured cameras) |
| `sftpgo_dataprovider_availability` | gauge | 1 when SFTPGo reaches its Postgres schema; 0 means no camera can log in |
| `sftpgo_http_req_total`, `sftpgo_http_server_errors_total` | counter | SFTPGo's HTTP API, which the API and the worker call |

Plus Go runtime and process metrics.

### Traces (OpenTelemetry)

Off unless `API_OTLP_ENDPOINT` / `WORKER_OTLP_ENDPOINT` is set (then restart the api and worker); the other standard `OTEL_*` variables still apply (`OTEL_SERVICE_NAME`, `OTEL_TRACES_SAMPLER`, `OTEL_EXPORTER_OTLP_HEADERS`…).

- **`erclair-api`**: one trace per request (Flask), with child spans for SQL, SFTPGo calls (`requests`) and S3 (`botocore`). An incoming `traceparent` is continued; `/api/health` is not traced.
- **`erclair-worker`**: one trace per ingested file (`ingest.consume`), with `ingest.derive` under it and the SFTPGo, S3 and SQL spans. Attributes: `ingest.outcome`, `photo.id`, `photo.format`, `derive.result`.

API and worker never call each other (they meet in Postgres, S3 and the ingest area, and the camera uses FTP), so a photo's journey is not one trace: join the worker's trace and the API's requests on `photo.id`, or look at them by time.

Not covered yet: the Next.js app (stateless; the API metrics see its calls), PostgreSQL and the S3 storage (use [postgres_exporter](https://github.com/prometheus-community/postgres_exporter) and your provider's own metrics).
