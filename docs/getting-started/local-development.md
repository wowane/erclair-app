# Local development

Run erclair on your machine with one command, `make docker`. To change the code and test your changes, use [`make dev`](#work-on-the-code).

## Run erclair

You only need Git, `make`, and Docker with Compose (or nerdctl answering to the `docker` command).

```bash
git clone https://github.com/wowane/erclair-app.git
cd erclair-app
make docker
```

It creates the missing `.env` files, builds the API, worker and web images, then starts them along with PostgreSQL, S3 storage (SeaweedFS), the FTP server (SFTPGo) and a mail catcher (Mailpit).

Open <http://localhost:3001> and sign in with `admin` / `change-me-please`. Then [send a first photo](first-photo.md).

To follow the logs of the apps:

```bash
docker compose --profile full logs -f api worker web
```

## Work on the code

With `make dev`, the containers only run the infrastructure. The API, the worker and the web app run on your machine and reload as you edit.

Besides Git, `make` and Docker, you need:

| Tool | Version | Used for |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | recent | Python (the version in `.python-version`, downloaded if needed) and the Python dependencies |
| Node.js | the version in `.nvmrc` | The web app |
| pnpm | the version in `web/package.json` | `npm install -g corepack@0.36.0 && corepack enable` selects it. Another version rewrites `pnpm-lock.yaml` |
| [exiftool](https://exiftool.org) | recent | Camera metadata and RAW previews (`brew install exiftool`, `apt install libimage-exiftool-perl`) |

```bash
make setup    # once, and again when a lockfile changes
make dev      # http://localhost:3001
```

`make setup` creates `api/.env`, `worker/.env` and `web/.env` from the `.env.example` next to each, then installs the dependencies and the Chromium used by the end-to-end tests. The example values work as they are.

`make dev` runs the three apps in one terminal. ++ctrl+c++ stops them, the containers keep running. For separate logs, use one terminal per app:

```bash
make infra     # the containers only
make api       # terminal 1
make worker    # terminal 2
make web       # terminal 3
```

`make dev` and `make docker` use the same ports, so run one at a time. `make dev` removes the app containers left by `make docker`.

Tests and checks are described in [Development](../contributing/development.md).

## Configuration

Each app reads its own file: `api/.env`, `worker/.env` and `web/.env`. An existing file is never overwritten: when an update adds variables, copy them from the `.env.example` files.

The admin account follows `API_ADMIN_LOGIN` and `API_ADMIN_PASSWORD` in `api/.env`. On every start, the API applies the database migrations and aligns that account. A code reload does not run new migrations: restart the API.

## Local addresses

| Address | What |
|---|---|
| <http://localhost:3001> | Web app |
| <http://localhost:5001/api/health> | API |
| `localhost:2121`, passive ports `50000-50010` | FTP: what cameras connect to |
| <http://localhost:8080> | SFTPGo HTTP API and admin console (`admin` / `change-me`) |
| <http://localhost:8333> | S3 API (SeaweedFS) |
| <http://localhost:8888> | SeaweedFS file browser |
| `localhost:5432` | PostgreSQL (`erclair` / `erclair`) |
| <http://localhost:8025> | Mailpit inbox (SMTP on `1025`) |
| `localhost:9101`, `9102`, `9103` | Prometheus metrics (`/metrics`): API, worker, SFTPGo |

These credentials are development placeholders, for a local stack only.

## Common tasks

### Look at the database

```bash
docker compose exec postgres psql -U erclair erclair
```

Application tables are in the `public` schema, FTP accounts in `sftpgo`.

### Look at the ingest area

What cameras sent and the worker has not taken yet, and the quarantine:

```bash
docker compose exec sftpgo find /srv/sftpgo/erclair
```

### Test e-mails

Every e-mail can be caught by Mailpit. Either set it up in **Administration → E-mail** (SMTP, port `1025`, encryption **None**, any sender), or add these lines to `api/.env` and restart the API (with `make docker`: `make down && make docker`):

=== "make docker"

    ```bash
    API_MAIL_PROVIDER=smtp
    API_MAIL_FROM=erclair <noreply@example.com>
    API_SMTP_HOST=mailpit
    API_SMTP_PORT=1025
    API_SMTP_SECURITY=none
    ```

=== "make dev"

    ```bash
    API_MAIL_PROVIDER=smtp
    API_MAIL_FROM=erclair <noreply@example.com>
    API_SMTP_HOST=localhost
    API_SMTP_PORT=1025
    API_SMTP_SECURITY=none
    ```

### Use a real camera

The camera must reach your machine over the local network, in FTP passive mode.

1. Find your machine's LAN address, for example `192.168.1.20`.
2. In `api/.env`, set `API_FTP_PUBLIC_HOST=192.168.1.20`: the address the app tells photographers to type.
3. Stop what is running, then start with the same address announced by the FTP server:

    ```bash
    make down
    FTP_PASSIVE_IP=192.168.1.20 make docker    # or: make dev
    ```

4. Allow ports `2121` and `50000-50010` through your firewall.

`FTP_PASSIVE_IP` is read from your shell, not from a file: give it again every time you start the containers, or export it. Without it the server announces `127.0.0.1` and the camera connects but cannot send.

### Switch the interface to French

Choose the language in **Administration → General**. To lock it instead, set `WEB_LOCALE=fr` in `web/.env` and `API_LOCALE=fr` in `api/.env`, then restart.

### Browse the API

Set `API_SWAGGER_ENABLED=true` in `api/.env`, restart the API, sign in as admin and open <http://localhost:3001/api/docs>.

### Change a development credential

The containers take their values from `docker-compose.yml`. Override one from the shell (`SFTPGO_ADMIN_PASSWORD`, `S3_API_SECRET_ACCESS_KEY`…) and put the same value in the app's `.env`. The PostgreSQL and SFTPGo admin passwords are only applied when their data is first created.

## Update, stop, reset

```bash
git pull
make docker                  # rebuild and restart
make setup && make dev       # or, if you work on the code
```

```bash
make down     # stop the containers, keep the data
make reset    # stop and DELETE all local data
```

!!! warning "`make reset` deletes everything local"
    The database, the stored photos, the uploads waiting to be imported and the FTP accounts are removed with the Docker volumes.
