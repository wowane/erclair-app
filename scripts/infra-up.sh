#!/usr/bin/env bash
# Starts the infrastructure of docker-compose.yml (PostgreSQL, S3, FTP, Mailpit) in order and waits until it answers.
# Compose's `condition: service_healthy` would do it, but nerdctl ignores it and has no `up --wait`.
# Health is checked inside the containers: it also works for a stack that publishes no port (make screenshots).
#
# Usage: scripts/infra-up.sh <compose project> [compose options]   (make infra)
set -euo pipefail
cd "$(dirname "$0")/.."

project=${1:?compose project}; shift
compose=(docker compose -p "$project" "$@")

# Compose/nerdctl output can echo env values: keep it in a log, shown only on failure, without the command lines.
log=$(mktemp); trap 'rm -f "$log"' EXIT
quiet() { "$@" >>"$log" 2>&1 || { grep -v 'Running \[' "$log" | tail -n 30 >&2; return 1; }; }
until_ok() {  # until_ok <what> <command…>: retries for up to two minutes
  local what=$1 deadline=$((SECONDS + 120)); shift
  until "$@" >/dev/null 2>&1; do
    if [ "$SECONDS" -ge "$deadline" ]; then echo "Timed out waiting for $what." >&2; return 1; fi
    sleep 1
  done
}

quiet "${compose[@]}" up -d postgres seaweedfs mailpit
until_ok "PostgreSQL" "${compose[@]}" exec -T postgres sh -c 'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER"'
quiet "${compose[@]}" up -d postgres-init   # role and schema of SFTPGo, idempotent
status=$(docker wait "$project-postgres-init-1" 2>>"$log")
[ "$status" = 0 ] || { echo "postgres-init failed: docker compose -p $project logs postgres-init" >&2; exit 1; }
quiet "${compose[@]}" up -d sftpgo
until_ok "S3 (SeaweedFS)" "${compose[@]}" exec -T seaweedfs wget -q -O /dev/null http://127.0.0.1:8333/healthz
quiet "${compose[@]}" up -d seaweedfs-init   # the library bucket, idempotent
status=$(docker wait "$project-seaweedfs-init-1" 2>>"$log")
[ "$status" = 0 ] || { echo "seaweedfs-init failed: docker compose -p $project logs seaweedfs-init" >&2; exit 1; }
until_ok "SFTPGo" "${compose[@]}" exec -T sftpgo wget -q -O /dev/null http://127.0.0.1:8080/healthz
