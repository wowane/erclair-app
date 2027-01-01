# Debian (Trixie)

erclair and PostgreSQL on one server, without containers: each service runs natively, as a systemd unit. The photos go to your own S3 storage.

This guide shows the main steps, to fit erclair into a server you manage your own way. Each release is built on the server in a folder of its own, and systemd runs it from there.

## Before you start

- A **Debian 13** server with a public IPv4 address, and root access. It needs Internet access: the web app is built on it.
- **2 GB of memory**, and **2 GB of free disk** for erclair and its tools. Each release you keep takes 250 MB more.
- **[S3 storage](../services/s3.md)**, from any provider, that browsers can reach over HTTPS: a private bucket, and a key that can list, read, write and delete in it.
- Two DNS `A` records pointing at the server:

    | Name | For |
    |---|---|
    | `photos.example.com` | The web app |
    | `ftp.example.com` | The cameras |

- These TCP ports open in your firewall: `80`, `443`, `2121` and `50000-50010`.

Run the commands below as root, unless they say otherwise. They are for an x86-64 server: on ARM, only the names of the three archives of step 3 change.

## 1. Packages

```bash
apt update
apt install curl ca-certificates xz-utils libatomic1 libimage-exiftool-perl postgresql caddy
```

| Package | For |
|---|---|
| `curl`, `ca-certificates`, `xz-utils` | Downloading erclair and its tools |
| `libatomic1` | Node.js |
| `libimage-exiftool-perl` | The worker: shot details and RAW previews |
| `postgresql` | The database |
| `caddy` | The reverse proxy, with HTTPS. Leave it out if you already have another one |

## 2. Users and folders

Two system users, which nobody can sign in with:

```bash
useradd --system --user-group --home-dir /opt/erclair/cache --shell /usr/sbin/nologin erclair
useradd --system --user-group --home-dir /srv/sftpgo/erclair --shell /usr/sbin/nologin sftpgo
```

- `erclair` builds the releases. It runs no service.
- `sftpgo` runs the FTP server, and owns what cameras upload.

The API, the worker and the web app need none: they keep nothing on the disk, and systemd gives each one a temporary user (`DynamicUser`).

Then the folders:

```bash
mkdir -p /opt/erclair/{cache,releases,tools/python}
chown erclair:erclair /opt/erclair/{cache,releases,tools/python}

mkdir -p /srv/sftpgo/erclair
chown sftpgo:sftpgo /srv/sftpgo/erclair
chmod 750 /srv/sftpgo/erclair

mkdir /etc/erclair
chmod 700 /etc/erclair
```

The next steps fill them:

```text
/opt/erclair/
├── releases/0.6.0/        one folder per release: api/, worker/ and web/, built
├── tools/                 uv, Python, Node.js, SFTPGo
└── cache/                 downloads of the builds
/etc/erclair/*.env         configuration and secrets, readable by root only
/srv/sftpgo/erclair/       photos received and not imported yet
```

## 3. Tools

Debian's Python and Node.js are older than what erclair needs. These stay in `/opt/erclair/tools`, away from the system:

```bash
cd /opt/erclair/tools

# uv, which installs Python
mkdir uv-0.14.0
curl -fsSL https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-unknown-linux-gnu.tar.gz | tar xz --no-same-owner -C uv-0.14.0 --strip-components=1

# Node.js, for the web app
mkdir node-26.15.1
curl -fsSL https://nodejs.org/dist/v26.15.1/node-v26.15.1-linux-x64.tar.xz | tar xJ --no-same-owner -C node-26.15.1 --strip-components=1

# SFTPGo, the FTP server
mkdir sftpgo-2.8.0
curl -fsSL https://github.com/drakkan/sftpgo/releases/download/v2.8.0/sftpgo_v2.8.0_linux_x86_64.tar.xz | tar xJ --no-same-owner -C sftpgo-2.8.0
```

[uv](https://docs.astral.sh/uv/) installs the right Python by itself. Node.js must be of the major version written in the release's `.nvmrc`.

## 4. Database

erclair and SFTPGo share one database, but each one has its own role and its own schema:

| Role | Used by | Schema | Holds |
|---|---|---|---|
| `erclair` | The API and the worker | `public` | The application: accounts, albums, photos… |
| `sftpgo` | SFTPGo | `sftpgo` | The FTP accounts |

SFTPGo is directly exposed to the Internet, since cameras connect to it. With its own role, it cannot read the application's tables, even if someone broke into it. Each one also creates and updates its own tables, without touching the other's. To know more, see [Database](../architecture/database.md) for what the tables hold, and [PostgreSQL](../services/postgresql.md) for the connection settings.

Open `psql` with `su - postgres -c psql`, then:

```sql
-- The application: its role, and the database it owns
CREATE ROLE erclair LOGIN PASSWORD 'change-me-erclair-db';
CREATE DATABASE erclair OWNER erclair ENCODING 'UTF8' LOCALE 'C.UTF-8' TEMPLATE template0;
\connect erclair

-- SFTPGo: its role, kept in its own schema
CREATE ROLE sftpgo LOGIN PASSWORD 'change-me-sftpgo-db';
CREATE SCHEMA sftpgo AUTHORIZATION sftpgo;
ALTER ROLE sftpgo SET search_path = sftpgo;
REVOKE ALL ON SCHEMA public FROM sftpgo;
```

Give each password its own random value, such as the output of `openssl rand -hex 24`, and keep them for [step 6](#6-configuration).

## 5. Build a release

Become the `erclair` user:

```bash
su - erclair -s /bin/bash
```

Then build the [release](https://github.com/wowane/erclair-app/releases), in a folder named after it:

```bash
VERSION=0.6.0
export PATH=/opt/erclair/tools/uv-0.14.0:/opt/erclair/tools/node-26.15.1/bin:$PATH
export UV_PYTHON_INSTALL_DIR=/opt/erclair/tools/python
export WEB_API_URL=http://127.0.0.1:5000    # written into the web app's build

mkdir /opt/erclair/releases/$VERSION
cd /opt/erclair/releases/$VERSION
curl -fsSL https://github.com/wowane/erclair-app/archive/refs/tags/v$VERSION.tar.gz | tar xz --strip-components=1

# API and worker: a virtual environment each
(cd api && uv sync --frozen --no-dev --no-install-project)
(cd worker && uv sync --frozen --no-dev --no-install-project)

# Web app: takes a few minutes
cd web &&
  npx --yes corepack pnpm install --frozen-lockfile &&
  npx --yes corepack pnpm build &&
  cp -r .next/static .next/standalone/.next/static &&
  cp -r public .next/standalone/public &&
  rm -rf node_modules
```

If nothing failed, type `exit` to be root again.

## 6. Configuration

Create these four files in `/etc/erclair`:

=== "SFTPGo"

    ```bash title="/etc/erclair/sftpgo.env"
    SFTPGO_DATA_PROVIDER__DRIVER=postgresql
    SFTPGO_DATA_PROVIDER__HOST=127.0.0.1
    SFTPGO_DATA_PROVIDER__PORT=5432
    SFTPGO_DATA_PROVIDER__NAME=erclair
    SFTPGO_DATA_PROVIDER__USERNAME=sftpgo
    SFTPGO_DATA_PROVIDER__PASSWORD=change-me-sftpgo-db
    SFTPGO_DATA_PROVIDER__SSLMODE=0
    SFTPGO_DATA_PROVIDER__CREATE_DEFAULT_ADMIN=true
    SFTPGO_DATA_PROVIDER__TRACK_QUOTA=1
    SFTPGO_DEFAULT_ADMIN_USERNAME=admin
    SFTPGO_DEFAULT_ADMIN_PASSWORD=change-me-sftpgo-admin
    SFTPGO_COMMON__UPLOAD_MODE=1
    SFTPGO_SFTPD__BINDINGS__0__PORT=0
    SFTPGO_HTTPD__BINDINGS__0__ADDRESS=127.0.0.1
    SFTPGO_HTTPD__BINDINGS__0__ENABLE_WEB_CLIENT=false
    SFTPGO_FTPD__BINDINGS__0__PORT=2121
    SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP=203.0.113.10
    SFTPGO_FTPD__PASSIVE_PORT_RANGE__START=50000
    SFTPGO_FTPD__PASSIVE_PORT_RANGE__END=50010
    SFTPGO_LOG_FILE_PATH=
    ```

=== "API"

    ```bash title="/etc/erclair/api.env"
    API_PUBLIC_URL=https://photos.example.com
    API_COOKIE_SECURE=true
    API_TRUSTED_PROXIES=127.0.0.1
    API_SECRET_KEY=change-me-secret-key
    API_ADMIN_LOGIN=admin
    API_ADMIN_PASSWORD=change-me-admin
    API_DATABASE_URL=postgresql+psycopg://erclair:change-me-erclair-db@127.0.0.1:5432/erclair
    API_FTP_PUBLIC_HOST=ftp.example.com
    API_FTP_PUBLIC_PORT=2121
    API_SFTPGO_URL=http://127.0.0.1:8080
    API_SFTPGO_DATA_DIR=/srv/sftpgo/erclair
    API_SFTPGO_ADMIN_USER=admin
    API_SFTPGO_ADMIN_PASSWORD=change-me-sftpgo-admin
    API_SFTPGO_SERVICE_USER=erclair-service
    API_SFTPGO_SERVICE_PASSWORD=change-me-sftpgo-service
    API_S3_ENDPOINT=https://s3.fr-par.scw.cloud
    API_S3_PUBLIC_ENDPOINT=https://s3.fr-par.scw.cloud
    API_S3_REGION=fr-par
    API_S3_LIBRARY_BUCKET=my-erclair-photos
    API_S3_ACCESS_KEY_ID=change-me-s3-key
    API_S3_SECRET_ACCESS_KEY=change-me-s3-secret
    ```

=== "Worker"

    ```bash title="/etc/erclair/worker.env"
    WORKER_DATABASE_URL=postgresql://erclair:change-me-erclair-db@127.0.0.1:5432/erclair
    WORKER_SFTPGO_URL=http://127.0.0.1:8080
    WORKER_SFTPGO_USER=erclair-service
    WORKER_SFTPGO_PASSWORD=change-me-sftpgo-service
    WORKER_S3_ENDPOINT=https://s3.fr-par.scw.cloud
    WORKER_S3_REGION=fr-par
    WORKER_S3_LIBRARY_BUCKET=my-erclair-photos
    WORKER_S3_ACCESS_KEY_ID=change-me-s3-key
    WORKER_S3_SECRET_ACCESS_KEY=change-me-s3-secret
    ```

=== "Web"

    ```bash title="/etc/erclair/web.env"
    WEB_API_URL=http://127.0.0.1:5000
    HOSTNAME=127.0.0.1
    PORT=3000
    NODE_ENV=production
    ```

Replace the two `example.com` names with yours, `203.0.113.10` with the server's public IPv4 address, and the S3 address, region and bucket with those of your storage. Then the passwords: the same `change-me-…` takes the same value in every file.

| Replace | With | In |
|---|---|---|
| `change-me-erclair-db` | The password of the `erclair` role, from [step 4](#4-database) | API, worker |
| `change-me-sftpgo-db` | The password of the `sftpgo` role, from step 4 | SFTPGo |
| `change-me-sftpgo-admin` | A new random value | SFTPGo, API |
| `change-me-sftpgo-service` | A new random value | API, worker |
| `change-me-secret-key` | A new random value | API |
| `change-me-admin` | The password you will sign in to erclair with | API |
| `change-me-s3-key`, `change-me-s3-secret` | The key of your S3 storage | API, worker |

Every other variable is described on the page of its service: [SFTPGo](../services/sftpgo.md), [API](../services/api.md), [worker](../services/worker.md) and [web](../services/web.md).

!!! danger "Keep these files safe"
    They hold every password. Do not change the secrets once erclair has started, except `API_ADMIN_PASSWORD`.

## 7. systemd units

Create these four files in `/etc/systemd/system`. The last three name the release they run: this is what an [update](#update) changes.

=== "SFTPGo"

    ```ini title="erclair-sftpgo.service"
    [Unit]
    Description=erclair FTP server
    Wants=network-online.target
    After=network-online.target postgresql.service

    [Service]
    User=sftpgo
    WorkingDirectory=/opt/erclair/tools/sftpgo-2.8.0
    EnvironmentFile=/etc/erclair/sftpgo.env
    ExecStart=/opt/erclair/tools/sftpgo-2.8.0/sftpgo serve
    ExecReload=/bin/kill -s HUP $MAINPID
    Restart=always
    RestartSec=5
    KillMode=mixed
    NoNewPrivileges=true
    PrivateDevices=true
    PrivateTmp=true
    ProtectSystem=strict
    ReadWritePaths=/srv/sftpgo/erclair

    [Install]
    WantedBy=multi-user.target
    ```

=== "API"

    ```ini title="erclair-api.service"
    [Unit]
    Description=erclair API 0.6.0
    Wants=network-online.target
    After=network-online.target postgresql.service erclair-sftpgo.service

    [Service]
    Type=notify
    DynamicUser=true
    RuntimeDirectory=erclair-api
    WorkingDirectory=/opt/erclair/releases/0.6.0/api
    Environment=APP_VERSION=0.6.0 PYTHONPATH=/opt/erclair/releases/0.6.0/api/src PYTHONUNBUFFERED=1
    EnvironmentFile=/etc/erclair/api.env
    # Migrates the database, then creates the admin
    ExecStartPre=/opt/erclair/releases/0.6.0/api/.venv/bin/alembic upgrade head
    ExecStartPre=/opt/erclair/releases/0.6.0/api/.venv/bin/flask --app erclair_api seed
    # The metrics folder is for gunicorn only
    ExecStart=/usr/bin/env PROMETHEUS_MULTIPROC_DIR=/run/erclair-api/prometheus \
      /opt/erclair/releases/0.6.0/api/.venv/bin/gunicorn -c gunicorn.conf.py --no-control-socket --bind 127.0.0.1:5000 erclair_api:create_app()
    Restart=always
    RestartSec=5
    TimeoutStartSec=15min
    KillMode=mixed
    PrivateDevices=true
    ProtectHome=true

    [Install]
    WantedBy=multi-user.target
    ```

=== "Worker"

    ```ini title="erclair-worker.service"
    [Unit]
    Description=erclair worker 0.6.0
    Wants=network-online.target
    After=network-online.target postgresql.service erclair-sftpgo.service erclair-api.service

    [Service]
    DynamicUser=true
    WorkingDirectory=/opt/erclair/releases/0.6.0/worker
    Environment=APP_VERSION=0.6.0 PYTHONPATH=/opt/erclair/releases/0.6.0/worker/src PYTHONUNBUFFERED=1
    EnvironmentFile=/etc/erclair/worker.env
    ExecStart=/opt/erclair/releases/0.6.0/worker/.venv/bin/python -m erclair_worker
    Restart=always
    RestartSec=5
    # The worker finishes the current file before it exits
    TimeoutStopSec=2min
    KillMode=mixed
    PrivateDevices=true
    ProtectHome=true

    [Install]
    WantedBy=multi-user.target
    ```

=== "Web"

    ```ini title="erclair-web.service"
    [Unit]
    Description=erclair web app 0.6.0
    Wants=network-online.target
    After=network-online.target erclair-api.service

    [Service]
    DynamicUser=true
    WorkingDirectory=/opt/erclair/releases/0.6.0/web/.next/standalone
    Environment=APP_VERSION=0.6.0
    EnvironmentFile=/etc/erclair/web.env
    ExecStart=/opt/erclair/tools/node-26.15.1/bin/node server.js
    Restart=always
    RestartSec=5
    PrivateDevices=true
    ProtectHome=true

    [Install]
    WantedBy=multi-user.target
    ```

Start them in the order they need each other. Run **exactly one** worker.

```bash
systemctl daemon-reload
systemctl enable --now erclair-sftpgo
systemctl enable --now erclair-api
systemctl enable --now erclair-worker erclair-web
```

After a few seconds, check that they all work together:

```bash
curl -s http://127.0.0.1:3000/api/health
```

```json
{"status":"ok","sftpgo":true,"ingest":"ok","s3":{"library":"ok"}}
```

Anything else: see [If something goes wrong](#if-something-goes-wrong).

## 8. Reverse proxy

Send `photos.example.com` to the web app. With Caddy, replace the content of its configuration file, which comes with an example. It obtains the certificate by itself:

```text title="/etc/caddy/Caddyfile"
photos.example.com {
  reverse_proxy 127.0.0.1:3000
}
```

Apply it with `systemctl reload caddy`. With another proxy, set `X-Forwarded-For` for the [audit trail](../administration/audit.md#client-address).

## Check the result

Sign in as `admin`, with the password of `API_ADMIN_PASSWORD`. **Administration → Status** shows whether every service answers. Then [create a photographer](../getting-started/first-photo.md#2-create-a-photographer) and type the FTP settings erclair shows into the camera.

By default, the FTP password and the photos travel **unencrypted** between the camera and the server. To offer FTPS, see [FTPS](../services/sftpgo.md#ftps).

## Back up

- the **database**, which holds the application and the FTP accounts:

    ```bash
    su - postgres -c 'pg_dump -Fc erclair' > /root/erclair.dump
    ```

- the **photos**: the S3 bucket;
- your **secrets**: `/etc/erclair`.

Keep the copies on another machine. `/srv/sftpgo/erclair` only holds the uploads not imported yet and the quarantine.

## Update

The next release is built next to the one that runs, which is not touched meanwhile. Only then do the units move to it, and the old folder stays there to go back.

1. Read the [release notes](https://github.com/wowane/erclair-app/releases) and [back up](#back-up). If the release asks for another Node.js or SFTPGo, install it [next to the current one](#3-tools) and change its path in the unit.
2. [Build the release](#5-build-a-release), with its number in `VERSION`.
3. Move the three units to it, here from 0.6.0 to 0.7.0. The API goes first, because it migrates the database when it starts:

    ```bash
    cd /etc/systemd/system
    sed -i 's/0\.6\.0/0.7.0/g' erclair-api.service erclair-worker.service erclair-web.service
    systemctl daemon-reload
    systemctl restart erclair-api && systemctl restart erclair-worker erclair-web
    ```

The web app is unavailable for a moment. Cameras can keep sending: SFTPGo is not restarted, and the worker imports what arrived meanwhile.

Once the new release suits you, delete the oldest folders of `/opt/erclair/releases`.

### Rollback

If the new release does not start, or does not suit you, move the units back to the previous one:

```bash
cd /etc/systemd/system
sed -i 's/0\.7\.0/0.6.0/g' erclair-api.service erclair-worker.service erclair-web.service
systemctl daemon-reload
systemctl restart erclair-api && systemctl restart erclair-worker erclair-web
```

If the new release migrated the database, the old API refuses to start on it: `journalctl -u erclair-api` says `Can't locate revision`. Then restore the backup too. What happened in erclair since the backup is lost:

```bash
systemctl stop 'erclair-*'
su - postgres -c 'pg_restore --clean --create -d postgres' < /root/erclair.dump
systemctl start erclair-sftpgo erclair-api erclair-worker erclair-web
```

## If something goes wrong

```bash
systemctl status 'erclair-*'
journalctl -u erclair-api -f
curl -s http://127.0.0.1:3000/api/health    # also says whether SFTPGo and S3 answer
```

| Symptom | Check |
|---|---|
| Certificate warning in the browser | The DNS records point at the server, and ports `80` and `443` are open; `journalctl -u caddy` |
| Photos do not load, the rest works | The S3 endpoint, region, bucket and keys in `api.env`; browsers can reach `API_S3_PUBLIC_ENDPOINT` |
| The camera connects but cannot send | `SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP` is the public address, and ports `50000-50010` are open |
| SFTPGo does not start | Port `8080` is free; the `sftpgo` role and schema exist |

## With Ansible

If you are comfortable with Ansible, a role is available: [ansible-role-erclair](https://github.com/wowane/ansible-role-erclair).
