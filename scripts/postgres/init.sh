#!/bin/sh
# Idempotent: runs on every `docker compose up` (one-shot service `postgres-init`).
#
# One database, one schema per owner:
#   public.*  -> app tables (users, sessions, photos), owned by $POSTGRES_USER, migrated by alembic
#   sftpgo.*  -> SFTPGo data provider (its own users, folders, admins...), owned by role `sftpgo`
# The sftpgo role can only touch its schema; its search_path makes SFTPGo create tables there.
set -eu

psql -v ON_ERROR_STOP=1 \
  -v sftpgo_password="$SFTPGO_DB_PASSWORD" \
  -v db="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE sftpgo LOGIN PASSWORD %L', :'sftpgo_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'sftpgo') \gexec
ALTER ROLE sftpgo PASSWORD :'sftpgo_password';

CREATE SCHEMA IF NOT EXISTS sftpgo AUTHORIZATION sftpgo;
ALTER ROLE sftpgo SET search_path = sftpgo;

-- Least privilege: connect to the db, nothing in public.
GRANT CONNECT ON DATABASE :"db" TO sftpgo;
REVOKE ALL ON SCHEMA public FROM sftpgo;
SQL
echo "postgres-init: schema sftpgo ready"
