# Architecture overview

erclair is three services of its own (**web**, **API**, **worker**) around three standard components: an FTP server (**SFTPGo**), **S3 storage** and **PostgreSQL**. What cameras upload waits in the **ingest area**, kept by SFTPGo on its disk until the worker takes it.

![Technical architecture](../architecture-modern.svg)

## Who does what

| Service | Does | Does not |
|---|---|---|
| **Web** (Next.js) | Pages, navigation, translations, QR codes | Business logic, database or S3 access |
| **API** (Flask) | Business logic, database schema and migrations, accounts, albums, sharing, signed URLs | Image processing |
| **Worker** (Python) | Fetches uploaded files from SFTPGo, validates, stores and indexes them, builds thumbnails and metadata | Serving HTTP (apart from metrics), migrations |
| **SFTPGo** | FTP, one isolated account per photographer, keeping the uploads and serving them over HTTP | Knowing what a photo is |
| **S3 storage** | The library: every photo the app serves | |
| **PostgreSQL** | Application data, and SFTPGo's accounts in a separate schema | |

## How they talk

- **Browsers reach the web app**, which proxies `/api/*` to the API. The session cookie is therefore first-party and there is no CORS.
- **Browsers load photos from S3**, through signed URLs the API issues after an access check.
- **Cameras reach SFTPGo only.** It keeps what it receives in the *ingest area*.
- **The worker fetches uploads over SFTPGo's HTTP API**, with a service account the API creates. It never touches SFTPGo's disk.
- **The worker and the API never call each other.** They meet in PostgreSQL, S3 and the ingest area.
- **The API drives SFTPGo** through its HTTP API: it creates, suspends and deletes FTP accounts, lists a photographer's pending files and deletes them with the account.

Three endpoints face the outside: the web app (HTTPS), the S3 endpoint serving the *library* bucket (HTTPS) and the FTP server.

## Design decisions

| Decision | Reason |
|---|---|
| All business logic in one API; the web app is UI only | One place to check access rights and rules |
| The API owns the schema, the worker writes with plain SQL | A single source of migrations, a small worker |
| SFTPGo as the FTP server | An HTTP API for accounts and files, one chroot per user on its disk |
| The worker reads uploads through SFTPGo, not its disk | No shared volume between services: the worker and SFTPGo may run on different hosts |
| Atomic uploads, and a file claimed before it is read | A half-sent file is never imported; a file sent again under the same name is never deleted unread |
| The ingest area on SFTPGo's disk, the photos on S3 | The FTP server, exposed to the internet, has no access to the photos |
| No file-type filter at the FTP level | The filter would also apply to folder names such as `DCIM/100MSDCF/`. The worker checks file content instead |
| Idempotent worker with content-addressed keys | A crash or a re-sent file never creates a second photo |
| exiftool for metadata and RAW previews | One tool for every brand; RAW image data is never decoded |
| Signed URLs, no image proxy | The API stays light whatever the number of photos viewed |
| Only the standard S3 API (path-style) | SeaweedFS locally, any compatible provider elsewhere |

Next: [the journey of a photo](photo-lifecycle.md), [storage](storage.md) and [database](database.md).
