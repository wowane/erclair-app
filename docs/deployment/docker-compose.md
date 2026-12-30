# Docker Compose

Everything on one server: the erclair services, PostgreSQL, S3 storage (SeaweedFS), the FTP server, and Traefik for HTTPS.

## Before you start

- A Linux **x86-64** server with a public IPv4 address, Git and [Docker with Compose](https://docs.docker.com/engine/install/). The published images do not support ARM.
- Enough disk for your photos: they are stored on the server, unless you use a [external S3 storage](#optional-external-s3-storage).
- Three DNS `A` records pointing at the server:

    | Name | For |
    |---|---|
    | `photos.example.com` | The web app |
    | `s3.example.com` | The photos, loaded by browsers |
    | `ftp.example.com` | The cameras |

- These TCP ports open in your firewall: `80`, `443`, `2121` and `50000-50010`.

## 1. Get the files

```bash
git clone https://github.com/wowane/erclair-app.git
cd erclair-app/deploy/docker-compose
cp .env.example .env
chmod 600 .env
```

Run every command below from this folder.

## 2. Configure

Edit the top of `.env`:

| Variable | Value |
|---|---|
| `WEB_DOMAIN`, `S3_DOMAIN`, `FTP_HOST` | Your three names |
| `FTP_PASSIVE_IP` | The server's public IPv4 address |
| `ACME_EMAIL` | Your e-mail, for the Let's Encrypt certificates |
| `ERCLAIR_VERSION` | `latest` follows every change. We recommend pinning a [release](https://github.com/wowane/erclair-app/releases), such as `v0.5.1` |

Then replace every `change-me` with its own random value:

```bash
for name in $(grep '=change-me$' .env | cut -d= -f1); do
  sed -i "s/^$name=.*/$name=$(openssl rand -hex 24)/" .env
done
```

!!! danger "Keep `.env` safe"
    It holds every password. Never commit it, and do not change the secrets once erclair has started, except `ADMIN_PASSWORD`.

## 3. Start

```bash
docker compose up -d
grep ^ADMIN_PASSWORD .env    # your password
```

After a minute, the time for Traefik to obtain the certificates, open `https://photos.example.com` and sign in as `admin`. **Administration → Status** shows whether every service answers.

Then [create a photographer](../getting-started/first-photo.md#2-create-a-photographer) and type the FTP settings erclair shows into the camera. The language, time zone, e-mail and appearance are set in [Administration](../administration/index.md).

## Encrypt camera transfers

By default, the FTP password and the photos travel **unencrypted**. To offer FTPS, put a certificate for `ftp.example.com` in a `tls` folder, as `tls.crt` and `tls.key`, readable by user `1000`. Then create `docker-compose.override.yml`:

```yaml title="docker-compose.override.yml"
services:
  sftpgo:
    environment:
      SFTPGO_FTPD__CERTIFICATE_FILE: /etc/sftpgo/tls/tls.crt
      SFTPGO_FTPD__CERTIFICATE_KEY_FILE: /etc/sftpgo/tls/tls.key
      SFTPGO_FTPD__BINDINGS__0__TLS_MODE: "0"
    volumes:
      - ./tls:/etc/sftpgo/tls:ro
```

Apply it with `docker compose up -d`. Mode `0` lets each camera choose; `1` refuses plain FTP. See [FTPS](../services/sftpgo.md#ftps).

## Update

Read the [release notes](https://github.com/wowane/erclair-app/releases) and [back up](#back-up), then:

```bash
git pull
docker compose pull
docker compose up -d
```

The API migrates the database when it starts. If you set a release in `ERCLAIR_VERSION`, change it first.

## Back up

Copy `.env` and three volumes: the database, the photos, and the uploads not imported yet. erclair is stopped meanwhile, and cameras cannot send.

```bash
docker compose stop
docker run --rm -v "$PWD:/backup" \
  -v erclair_postgres:/data/postgres:ro \
  -v erclair_seaweedfs:/data/seaweedfs:ro \
  -v erclair_sftpgo:/data/sftpgo:ro \
  alpine tar czf /backup/erclair-backup.tar.gz -C /data .
docker compose start
```

Keep the archive and `.env` on another machine.

To restore on a new server, follow steps 1 and 2 with the saved `.env` instead of a new one, put the archive in the folder, and run this **before** the first start:

```bash
docker compose create
docker run --rm -v "$PWD:/backup:ro" \
  -v erclair_postgres:/data/postgres \
  -v erclair_seaweedfs:/data/seaweedfs \
  -v erclair_sftpgo:/data/sftpgo \
  alpine tar xzf /backup/erclair-backup.tar.gz -C /data
docker compose up -d
```

## If something goes wrong

```bash
docker compose ps -a
docker compose logs -f api worker traefik
```

| Symptom | Check |
|---|---|
| Certificate warning in the browser | The DNS records point at the server and port `443` is open; `docker compose logs traefik` |
| Photos do not load, the rest works | `S3_DOMAIN`: its DNS record and its certificate. With an external S3: the endpoint, region, bucket and keys |
| The camera connects but cannot send | `FTP_PASSIVE_IP` is the public address, and ports `50000-50010` are open |
| `Pool overlaps with other one` at start | The network `172.30.80.0/24` is taken: change it in both places in `docker-compose.yml` |

`postgres-init` and `seaweedfs-init` are expected to be `Exited (0)`.

## Optional: external S3 storage

Photos can live at any S3 provider (OVHcloud, Scaleway, AWS…) instead of the server's disk. Choose before the first start: existing photos are not moved.

1. At your provider, create a **private** bucket, and an access key that can list, read, write and delete in it.
2. In `.env`, empty these two values, so that SeaweedFS does not start:

    ```bash title=".env"
    COMPOSE_PROFILES=
    S3_DOMAIN=
    ```

3. Add your provider's values, and put its secret key in the two `S3_*_SECRET_KEY` already there. The API and the worker can share one key:

    ```bash title=".env"
    S3_ENDPOINT=https://s3.fr-par.scw.cloud
    S3_REGION=fr-par
    S3_BUCKET=my-erclair-photos
    S3_API_ACCESS_KEY=your-access-key
    S3_API_SECRET_KEY=your-secret-key
    S3_WORKER_ACCESS_KEY=your-access-key
    S3_WORKER_SECRET_KEY=your-secret-key
    ```

| Provider | `S3_ENDPOINT`, without the bucket name | `S3_REGION` |
|---|---|---|
| OVHcloud | `https://s3.gra.io.cloud.ovh.net` | `gra` |
| Scaleway | `https://s3.fr-par.scw.cloud` | `fr-par` |
| AWS | `https://s3.eu-west-3.amazonaws.com` | `eu-west-3` |

These are examples: use the region of your bucket. The `s3.example.com` DNS record is no longer needed, and the [backup](#back-up) no longer holds the photos: protect the bucket at your provider.
