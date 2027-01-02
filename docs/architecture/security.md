# Security

erclair stores photos of private people. A photographer reaches only their own data, guests reach only what was shared with them, and an FTP credential is useless outside its own folder.

## Sessions and passwords

- The session cookie, `erclair_session`, is `HttpOnly` and `SameSite=Lax` (`Secure` with `API_COOKIE_SECURE=true`) and lasts 30 days by default. Only a hash of its token is stored.
- Passwords are hashed with scrypt.

Sign-in methods and password rules are described in [Sign-in and security](../administration/sign-in.md).

## Access control

- Every API route requires a session, except sign-in and its second step, sign-out, the health check and the `/api/public/` routes (shared albums, invitations, [open sign-up](../administration/photographers.md#open-sign-up) when it is on, confirmation of a [new address](../administration/photographers.md#address-changes), password reset, instance identity).
- Another user's resource answers `404`, so identifiers cannot be probed. The admin can open photographers' photos.
- Every write with a body must be `application/json`, which a cross-site form cannot send. The API enables no CORS.

## Shared albums

- Guests get thumbnails, web sizes, **original JPEGs** and shot details of that album's photos. Never a RAW (they get its web size), never another album.
- Original JPEGs keep what the camera wrote, **GPS position included**. Thumbnails and web sizes carry no metadata.
- The photographer's public profile (name, photo, bio, links) appears once the album is unlocked. The account e-mail is never shown.
- An album password has at least 4 characters. Unlocking sets a 30-day cookie that stops working when the password changes.
- Unshared albums and albums of suspended photographers answer `404`. Guest pages are `noindex`.
- Failed unlocks are audited and counted. They are not rate-limited by the app: do it on your reverse proxy.

## FTP

- Photographers' accounts are limited to FTP: SSH, HTTP and WebDAV are refused.
- Each account is confined to its own folder of the ingest area. SFTPGo gets no S3 key: it cannot reach the photos of the library.
- The **service account** of the API and the worker sees the whole ingest area. It is limited to HTTP (refused on the camera port) and may not upload. Give it a long random password and keep SFTPGo's HTTP port (8080) internal: between the apps and SFTPGo it is plain HTTP unless you configure TLS.
- **Transfers are encrypted only over FTPS**, which needs a certificate on the FTP server and is not part of the provided configuration: see [FTPS](../services/sftpgo.md#ftps).
- Any file can be uploaded; the worker accepts only valid JPEG and RAW and quarantines mismatches.
