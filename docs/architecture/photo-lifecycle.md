# Photo lifecycle

The journey of one file, from the shutter to the gallery.

```mermaid
sequenceDiagram
    autonumber
    participant Cam as Camera
    participant FTP as SFTPGo
    participant S3 as S3 library
    participant W as Worker
    participant DB as PostgreSQL
    participant API
    participant UI as Browser

    Cam->>FTP: upload DCIM/100MSDCF/DSC0001.JPG
    FTP->>FTP: publish the file once the transfer is over
    W->>FTP: HTTP: list ingest/
    W->>FTP: HTTP: move the file to processing/
    W->>FTP: HTTP: download it
    W->>W: check content, apply the import quality
    W->>S3: store the original
    W->>DB: insert the photo (processing) and the log line
    W->>FTP: HTTP: delete the file
    W->>W: metadata, thumbnail, web size, blurhash
    W->>S3: thumbnail and web size
    W->>DB: photo is ready
    UI->>API: list photos
    API-->>UI: photo ids and metadata
    UI->>API: GET /api/photos/‹id›/thumb
    API-->>UI: redirect to a signed S3 URL
    UI->>S3: load the image
```

## 1. Upload

The camera signs in with the photographer's FTP account. The account is rooted at `ingest/<login>/` in the [ingest area](storage.md), so the folders the camera creates are kept below it. Any file type is accepted at this stage.

SFTPGo runs with **atomic uploads**: it writes to a temporary file (`.sftpgo-upload.<id>.<name>`, in the same folder) and publishes it under its name when the transfer ends. The worker and the API ignore the temporary file, however long the transfer stalls, and SFTPGo drops it when the camera aborts. One left behind by a crash of SFTPGo goes to `quarantine/incomplete/` after 24 hours, and the import log lists it as rejected.

!!! note "What FTP cannot tell"
    FTP does not announce a file's size: a data connection that ends normally ends the file. A camera or a network device that closes it early leaves a truncated file that looks complete. Such a JPEG ends up without a preview (`failed`); sending it again creates the complete photo next to it.

## 2. Pick-up

The worker lists `ingest/` through SFTPGo's HTTP API continuously: immediately again after a pass that did some work, otherwise after `WORKER_POLL_SECONDS` at most. A file younger than `WORKER_SETTLE_SECONDS` waits, so a camera that renames after uploading is not caught halfway.

It then **claims** the file by moving it to `processing/<login>/`, and only then reads it. If the camera sends the same name again meanwhile, that is a new file, imported on its own. Claimed files left by a stop or an error are resumed first on each pass. A download whose size differs from the listed one is retried.

## 3. Validation

```mermaid
flowchart TD
    A["Uploaded file"] --> B{"Account known?"}
    B -- no --> Q1["quarantine/unknown-user/"]
    B -- yes --> C{"Supported format that this<br/>instance does not import?"}
    C -- yes --> X["Logged as excluded,<br/>deleted without download"]
    C -- no --> D{"Content matches<br/>the extension?"}
    D -- no --> Q2["Logged as rejected,<br/>quarantine/invalid/"]
    D -- yes --> E["Stored"]
```

The extension must be a [supported format](../services/worker.md#supported-formats) **and** the first bytes of the file must match it.

## 4. Storage and indexing

The original goes to the library bucket at `library/<user_id>/originals/<sha[:2]>/<sha256>.<ext>`, where the hash is the one of the **uploaded** file.

- A **JPEG** larger than the photographer's [import quality](../services/worker.md#import-quality) is re-encoded first, with the camera's metadata kept.
- A **RAW** is stored byte for byte.

The worker then inserts the photo (status `processing`), files it in the photographer's live album or in the camera roll, and writes one line in the import log:

| Result | Meaning |
|---|---|
| `stored` | New photo |
| `duplicate` | The photographer already has this exact file: no new photo |
| `rejected` | Reason `excluded`, `unsupported`, `mismatch` or `incomplete` (transfer never finished) |

The claimed file is deleted last.

!!! warning "Re-sending after a change of import quality"
    A duplicate rewrites the stored file with the result of the **current** import quality. Re-sending a JPEG after lowering the quality therefore replaces the stored version with the smaller one.

## 5. Derivation

From the file's bytes alone, the worker builds:

- a **thumbnail** (800 px) and a **web size** (1600 px, only when the source is larger than the thumbnail), upright and without any metadata, so no GPS position;
- a **blurhash** placeholder;
- the display size and the shot details: capture time, camera, lens, focal length, aperture, shutter speed, ISO.

A RAW is never decoded: the largest JPEG preview embedded by the camera is used. The photo becomes `ready`, or `failed` when no preview can be built; a failed photo remains downloadable.

## 6. Display

Pages showing incoming photos refresh themselves every few seconds. Photos are sorted by capture time, or reception time when the camera recorded none.

## Failures

| Situation | Outcome |
|---|---|
| Worker stops before deleting the claimed file | The next pass processes it again: same destination, no second photo, no second log line |
| Worker stops before the derivation ends | The photo stays `processing` and is picked up on a later pass |
| Error on one file | Logged; the file stays in `processing/` and is retried |
| File sent again while being imported | Both versions are imported; the worker deletes only what it read |
| SFTPGo unreachable | The pass fails and is retried; nothing is lost |
| One photographer's folder cannot be listed | Logged; the others are imported, and it is retried |
| Database connection lost | The worker reconnects |
| Photo deleted while being processed | The worker removes what it has just written |

## Imports

The import log groups files into **imports**: a series of uploads with no pause longer than 15 minutes. The grouping is computed when the log is read.
