# PostgreSQL

One database serves the application and SFTPGo, in [two separate schemas](../architecture/database.md). A managed PostgreSQL or your own server both work; the version tested is the one pinned in `docker-compose.yml`.

- **Port:** 5432, internal only.
- **Used by:** API, worker, SFTPGo.

## Prepare the `sftpgo` schema

SFTPGo needs its own role and schema **before it starts**. The role has no right on the application's tables. The application's own tables are created by the API.

=== "With the script"

    `scripts/postgres/init.sh` does it with `psql` and can run again safely. The local stack runs it as a one-time container. It reads:

    ```bash title="postgres-init-secret.env"
    PGHOST=postgres
    PGUSER=erclair
    PGPASSWORD=change-me
    PGDATABASE=erclair
    POSTGRES_DB=erclair
    SFTPGO_DB_PASSWORD=change-me
    ```

=== "In SQL"

    Run once, as a database administrator, in the application's database:

    ```sql
    CREATE ROLE sftpgo LOGIN PASSWORD 'change-me';
    CREATE SCHEMA sftpgo AUTHORIZATION sftpgo;
    ALTER ROLE sftpgo SET search_path = sftpgo;
    GRANT CONNECT ON DATABASE erclair TO sftpgo;
    REVOKE ALL ON SCHEMA public FROM sftpgo;
    ```

## Running the PostgreSQL image

Only when you run PostgreSQL yourself from the official image. These values initialise an empty data volume.

```bash title="postgres-secret.env"
POSTGRES_USER=erclair
POSTGRES_PASSWORD=change-me
POSTGRES_DB=erclair
```

## Connection strings

The API and the worker take the same database with two different schemes:

```text
API_DATABASE_URL=postgresql+psycopg://erclair:change-me@postgres:5432/erclair
WORKER_DATABASE_URL=postgresql://erclair:change-me@postgres:5432/erclair
```

Percent-encode the special characters of a password placed in a URL.

## Backups

Back up the whole database: it holds the application data **and** the FTP accounts.
