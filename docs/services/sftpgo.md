# FTP server (SFTPGo)

Cameras upload to [SFTPGo](https://github.com/drakkan/sftpgo). Each photographer has one account, confined to `ingest/<login>/` in the [ingest area](../architecture/storage.md). The worker and the API read that area over SFTPGo's HTTP API. The API creates and manages every account: you never do it by hand.

- **Image:** `drakkan/sftpgo` (the tag pinned in `docker-compose.yml`).
- **Needs:** PostgreSQL with the [`sftpgo` schema](postgresql.md#prepare-the-sftpgo-schema), and a persistent volume.
- **Expose:** the FTP port and the passive range to cameras. Keep **8080** (HTTP API and admin console) and **9103** (metrics) internal.
- **Instances:** one: the uploads are on its disk.

## Configuration

These variables belong to SFTPGo, so they keep its names.

=== "Configuration"

    ```bash title="sftpgo.env"
    SFTPGO_DATA_PROVIDER__DRIVER=postgresql
    SFTPGO_DATA_PROVIDER__HOST=postgres
    SFTPGO_DATA_PROVIDER__PORT=5432
    SFTPGO_DATA_PROVIDER__NAME=erclair
    SFTPGO_DATA_PROVIDER__USERNAME=sftpgo
    SFTPGO_DATA_PROVIDER__SSLMODE=0
    SFTPGO_DATA_PROVIDER__CREATE_DEFAULT_ADMIN=true
    SFTPGO_DATA_PROVIDER__TRACK_QUOTA=1
    SFTPGO_COMMON__UPLOAD_MODE=1
    SFTPGO_COMMON__TEMP_PATH=/srv/sftpgo/tmp
    SFTPGO_SFTPD__BINDINGS__0__PORT=0
    SFTPGO_HTTPD__BINDINGS__0__ENABLE_WEB_CLIENT=false
    SFTPGO_FTPD__BINDINGS__0__PORT=2121
    SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP=203.0.113.10
    SFTPGO_FTPD__PASSIVE_PORT_RANGE__START=50000
    SFTPGO_FTPD__PASSIVE_PORT_RANGE__END=50010
    SFTPGO_TELEMETRY__BIND_ADDRESS=0.0.0.0
    SFTPGO_TELEMETRY__BIND_PORT=9103
    ```

=== "Secrets"

    ```bash title="sftpgo-secret.env"
    SFTPGO_DATA_PROVIDER__PASSWORD=change-me
    SFTPGO_DEFAULT_ADMIN_USERNAME=admin
    SFTPGO_DEFAULT_ADMIN_PASSWORD=change-me
    ```

No folder setting appears here: the API gives each account its folder of the ingest area (see [API](api.md#ingest-area)).

## Volume and temporary folder

Mount a persistent volume on `/srv/sftpgo` (the user SFTPGo runs as, `1000`, must be able to write it) and create the temporary folder before the server starts:

```yaml
services:
  sftpgo:
    command: ["sh", "-c", "mkdir -p /srv/sftpgo/tmp && exec sftpgo serve"]
    volumes:
      - sftpgo:/srv/sftpgo
volumes:
  sftpgo:
```

The volume holds the ingest area (`API_SFTPGO_DATA_DIR`, default `/srv/sftpgo/erclair`) and the temporary folder. It need not be backed up for the photos that reached the library, but it holds those not imported yet and the quarantine.

## Values to adapt

`SFTPGO_COMMON__UPLOAD_MODE`
:   Keep `1` (atomic): a file shows up under its name only when its transfer is over, and a failed one is dropped. With SFTPGo's default (`0`), the worker would import files still being sent. `2` keeps failed uploads, so do not use it.

`SFTPGO_COMMON__TEMP_PATH`
:   Where uploads are written before being renamed. It must exist, be on the same volume as the ingest area (otherwise renaming copies), and lie outside `API_SFTPGO_DATA_DIR`.

`SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP`
:   The public IP address cameras reach. It is announced for data connections.

`SFTPGO_FTPD__PASSIVE_PORT_RANGE__START`, `__END`
:   The passive ports. Open the whole range, with the **same numbers** inside and outside the container.

`SFTPGO_DATA_PROVIDER__SSLMODE`
:   `0` disables TLS towards PostgreSQL; use `1` (require) with a database reached over an untrusted network.

`SFTPGO_DATA_PROVIDER__NAME`
:   The database that holds the `sftpgo` schema.

`SFTPGO_DEFAULT_ADMIN_USERNAME`, `SFTPGO_DEFAULT_ADMIN_PASSWORD`
:   The administrator created when SFTPGo has none. Changing them later does not change the existing account. The API signs in with it (`API_SFTPGO_ADMIN_*`) to manage accounts.

The other values describe how erclair expects SFTPGo to run: accounts in PostgreSQL, FTP only for cameras (SFTP and the web client disabled, the HTTP API kept), metrics enabled.

## FTPS

With the configuration above, the camera's password and photos travel **unencrypted**. To accept FTPS, give SFTPGo a certificate for the name cameras connect to, mount it in the container, and add:

```bash title="sftpgo.env"
SFTPGO_FTPD__CERTIFICATE_FILE=/etc/sftpgo/tls/tls.crt
SFTPGO_FTPD__CERTIFICATE_KEY_FILE=/etc/sftpgo/tls/tls.key
SFTPGO_FTPD__BINDINGS__0__TLS_MODE=0
```

The files must be readable by the user SFTPGo runs as.

| `TLS_MODE` | Cameras | The app tells photographers |
|---|---|---|
| `0` | choose: plain FTP, or explicit FTPS | FTP |
| `1` | must use explicit FTPS; plain FTP is refused | FTPS |

The app reads the mode from SFTPGo and shows the protocol on the photographer's FTP card. Check that your cameras accept the certificate before requiring FTPS: support differs between models. SFTP is not supported.
