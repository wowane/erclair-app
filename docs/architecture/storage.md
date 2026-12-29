# Storage

Files live in two places that never mix:

- the **ingest area**: what cameras upload, kept on SFTPGo's disk until the worker takes it;
- the **library** bucket: what the app serves. How to set it up is in [S3 storage](../services/s3.md).

## Layout

```text
ingest area (SFTPGo's disk, under API_SFTPGO_DATA_DIR)
  ingest/<login>/…                                      uploaded by cameras
  processing/<login>/<time>~<camera path>               claimed by the worker, being imported
  quarantine/invalid/<login>/…                          files whose content or extension was refused
  quarantine/incomplete/<login>/…                       uploads never finished, left by a crash of SFTPGo
  quarantine/unknown-user/<login>/…                     files of an FTP account without a photographer

library bucket
  library/<user_id>/originals/<sha[:2]>/<sha256>.<ext>  the stored photo
  library/<user_id>/thumbs/<sha[:2]>/<sha256>.jpg       800 px, no metadata
  library/<user_id>/web/<sha[:2]>/<sha256>.jpg          1600 px, no metadata
  library/<user_id>/avatar/<hash>.jpg                   profile photo
  library/<user_id>/archives/<album_id>/<fingerprint>.zip  an album as .zip, see below
```

In a claimed file's name, `<time>` is when the upload ended (Unix seconds) and `<camera path>` the path on the camera, with `%` written `%25` and `/` written `%2F`. A very long path is reduced to its file name.

`<sha256>` is the hash of the uploaded file. The same upload always lands on the same key, which makes the worker safe to replay.

`<login>` is the FTP username.

`<fingerprint>` is the sha256 of the archive's content (the photos it holds and which of their files). Two archives of an album with the same content (the guests' one and the JPEG one, when the album has no RAW) share one file.

The instance's logos, icon and e-mail banner are stored in the database, not in S3.

## The ingest volume

The ingest area is the folder `API_SFTPGO_DATA_DIR` of SFTPGo's disk. A camera is told *transfer complete* and does not send the file again, so the volume must **survive restarts and redeployments**. Keep room for the longest worker outage you want to ride out; a full disk makes uploads fail. One SFTPGo instance serves it.

!!! warning "Moving the ingest area"
    When `API_SFTPGO_DATA_DIR` changes, the API moves the accounts at its next start; the files stay where they were. Stop the cameras and let the worker empty the ingest area first (nothing pending on the photographers' pages).

## Access

| Who | Ingest area | Library bucket |
|---|---|---|
| A camera (FTP) | reads and writes its own `ingest/<login>/` | no access |
| Worker | service account over HTTP: lists, reads, moves and deletes | writes photos and album archives, reads them back |
| API | service account over HTTP: lists a photographer's pending files, deletes them with the account | signs URLs, reads and deletes photos, stores avatars |
| Web | none | none |

The service account is rooted above the photographers' folders, may not upload, and is refused over FTP.

## Signed URLs

Browsers have no S3 credentials. After checking the right to see a photo, the API redirects to a signed URL valid for **5 minutes**; the browser may reuse the redirect for 4. The URL is signed for `API_S3_PUBLIC_ENDPOINT`, which browsers must be able to reach.

Album archives are downloaded the same way, under the album's name (`<album> - JPEG.zip`, `<album> - RAW.zip`, `<album>.zip` for guests).

Two routes stream a file through the API instead, so the web app can pass it to a phone's share sheet: `/api/photos/<id>/original`, and its guest equivalent for JPEGs.

## Deletion

| You delete | What is removed |
|---|---|
| A photo | Its database row first, then the original and both derivatives. If S3 fails, orphan files are logged and the gallery stays consistent |
| An album | The album and its archives. Its photos return to the camera roll |
| A photographer | The FTP account, then their `ingest/`, `processing/` and `library/` files, then their data |

## Album archives

An album can be downloaded as a .zip: one of its JPEG originals and one of its RAW originals for the photographer, one for guests (JPEG originals, and the web size of the photos that only exist as RAW: never a RAW). The camera roll has none.

- **When.** When a live album stops, its archives are prepared two minutes later (the last photos may still be on their way), the guests' one too when the album is shared. Otherwise, the first time someone asks. Guests cannot ask while the album is live.
- **Who.** The API records the request (`album_archives`); the worker builds the file next to ingest, in its own thread, once no photo of the album is still being processed. Files are copied unchanged, uncompressed (photos already are), straight into an S3 multipart upload: no local disk.
- **Up to date.** An archive built before the album changed (a photo added, removed or deleted) is never served: the menu offers to update it. Asking for an archive that is up to date, or already being prepared, does nothing.
- **Retention.** An archive is deleted `WORKER_ARCHIVE_RETENTION_DAYS` days (default 30) after its last download, or after it was built when nobody downloaded it. It is a copy: when someone asks again, it is prepared again. `0` keeps archives until their album is deleted.
- **Space.** An archive takes about as much room as the files it holds, until it is deleted.

`quarantine/` is never emptied automatically, including when a photographer is deleted. It counts against the volume: clean it yourself.
