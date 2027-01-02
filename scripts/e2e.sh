#!/usr/bin/env bash
# Runs the end-to-end suite on its own instance of the apps: same containers as `make dev`, but its own database
# (<db>_e2e, recreated each run), ingest area (its own folder of SFTPGo's disk and service account), library bucket
# (<library bucket>-e2e) and ports (API 5101, web 3101
# as a production build), so your data is never touched and `make api` / `make web` can keep running. The apps read
# api/.env, worker/.env and web/.env as usual; what this script exports wins. The tests run in parallel (E2E_WORKERS browsers,
# default 4), then those marked `serial` (they change instance-wide settings) run alone. Logs of the apps:
# e2e/apps.log. Needs `make setup` once (Python venvs, web dependencies, Chromium).
#
# Usage: make e2e [PYTEST_ARGS="--headed --lf -k viewer"] [E2E_WORKERS=4]
set -euo pipefail
cd "$(dirname "$0")/.."

for file in api/.env worker/.env web/.env; do
  [ -f "$file" ] || { echo "$file is missing: run make setup." >&2; exit 1; }
done
# The infrastructure of docker-compose.yml (its development values; override from the shell like for `make infra`)
pg_user=${POSTGRES_USER:-erclair} pg_password=${POSTGRES_PASSWORD:-erclair} pg_db=${POSTGRES_DB:-erclair}
library_bucket=${S3_LIBRARY_BUCKET:-erclair-library}-e2e
web=http://localhost:3101
# The ingest area of this instance: your worker never sees what the tests send, and theirs never sees your uploads.
service_user=erclair-service-e2e
data_dir=/srv/sftpgo/erclair-e2e
log=$PWD/e2e/apps.log  # outside test-results/: pytest-playwright empties that one on start
db=$pg_user:$pg_password@localhost:5432/${pg_db}_e2e
# This instance deletes what is older than 7 days when a test asks (test_expiry.py makes its own photos older).
expired_token=$(openssl rand -hex 32)
uv_run=(uv run --locked --env-file .env)  # the app's own file for everything else; what is exported here wins

for port in 5101 3101; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is taken (another make e2e still running?)." >&2
    exit 1
  fi
done

# A fresh database each run: settings a test changes never leak into the next run.
docker compose exec -T postgres sh -c \
  'dropdb -U "$POSTGRES_USER" --if-exists --force "${POSTGRES_DB}_e2e" && createdb -U "$POSTGRES_USER" "${POSTGRES_DB}_e2e"'

# Its library bucket, created like the infrastructure creates yours.
docker compose exec -T seaweedfs /init-buckets.sh "$library_bucket" || {
  echo "Could not create the e2e bucket: run make infra, then try again." >&2
  exit 1
}

# The three apps, as `make api`, `make worker` and `make web` run them, without reload and without metrics.
api() {
  cd api
  export API_DATABASE_URL="postgresql+psycopg://$db" API_METRICS_PORT=0 \
    API_SFTPGO_SERVICE_USER="$service_user" API_SFTPGO_DATA_DIR="$data_dir" \
    API_S3_LIBRARY_BUCKET="$library_bucket" \
    API_LIBRARY_EXPIRY_DAYS=7 API_LIBRARY_EXPIRED_TOKEN="$expired_token"
  # Mail goes to the local Mailpit whatever api/.env says: a test never writes to anybody, nor costs anything.
  # Sign-up is left to the admin space, where the tests open it.
  export API_MAIL_PROVIDER=smtp API_MAIL_FROM="erclair e2e <noreply@erclair.test>" API_MAIL_DAILY_LIMIT= \
    API_SMTP_HOST=localhost API_SMTP_PORT=1025 API_SMTP_SECURITY=none API_SMTP_USER= API_SMTP_PASSWORD= \
    API_SIGNUP_ENABLED= API_SIGNUP_DAILY_EMAILS= API_SIGNUP_MAX_ACCOUNTS=
  "${uv_run[@]}" python -m alembic upgrade head
  "${uv_run[@]}" python -m flask --app erclair_api seed
  exec "${uv_run[@]}" python -m flask --app erclair_api run --port 5101
}
worker() {
  cd worker
  export WORKER_DATABASE_URL="postgresql://$db" WORKER_METRICS_PORT=0 \
    WORKER_SFTPGO_USER="$service_user" WORKER_S3_LIBRARY_BUCKET="$library_bucket" \
    WORKER_POLL_SECONDS=0.5 WORKER_SETTLE_SECONDS=0.5
  exec "${uv_run[@]}" python -m erclair_worker
}
web() {
  cd web
  export WEB_API_URL=http://localhost:5101
  pnpm build  # a few seconds: Next keeps its cache; `pnpm dev` writes elsewhere (.next/dev)
  cp -R .next/static .next/standalone/.next/
  cp -R public .next/standalone/
  cd .next/standalone
  # The standalone server does not read .env itself: WEB_LOCALE comes from web/.env, the exported WEB_API_URL wins
  PORT=3101 HOSTNAME=127.0.0.1 exec node --env-file=../../.env server.js
}

# start <app>: runs it in the background, each line of its output prefixed with its name in the log.
apps=()
start() {
  ("$1") 2>&1 | awk -v name="$1" '{ printf "%-6s | %s\n", name, $0; fflush() }' >>"$log" &
  apps+=("$!")
}
# Everything this script started, children included: stopped on exit, killed after 10 s if they hang on.
descendants() { local pid; for pid in $(pgrep -P "$1"); do echo "$pid"; descendants "$pid"; done; }
stop_apps() {
  local pids pid alive
  pids=$(descendants $$)
  [ -n "$pids" ] || return 0
  # shellcheck disable=SC2086 # a list of pids
  kill -TERM $pids 2>/dev/null || true
  for _ in $(seq 20); do
    alive=
    for pid in $pids; do kill -0 "$pid" 2>/dev/null && alive=1; done
    [ -z "$alive" ] && return 0
    sleep 0.5
  done
  # shellcheck disable=SC2086
  kill -KILL $pids 2>/dev/null || true
}
trap stop_apps EXIT

echo "Starting the e2e instance (API :5101, web :3101; logs in e2e/apps.log)…"
: >"$log"
start api
start worker
start web

ready() { curl -sf -o /dev/null "$web/api/health" && curl -sf -o /dev/null "$web/login"; }
deadline=$((SECONDS + 180))
until ready; do
  for pid in "${apps[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "An app of the e2e instance stopped:" >&2
      tail -n 30 "$log" >&2
      exit 1
    fi
  done
  if [ "$SECONDS" -ge "$deadline" ]; then
    echo "The e2e instance did not answer within 3 minutes:" >&2
    tail -n 30 "$log" >&2
    exit 1
  fi
  sleep 1
done

cd e2e
export E2E_WEB_URL=$web E2E_SFTPGO_SERVICE_USER=$service_user E2E_S3_LIBRARY_BUCKET=$library_bucket \
  E2E_LIBRARY_EXPIRED_TOKEN=$expired_token E2E_DATABASE=${pg_db}_e2e E2E_DATABASE_USER=$pg_user
pytest=(uv run --locked --env-file ../api/.env python -m pytest)  # the admin, FTP and S3 settings of api/.env
status=0
# shellcheck disable=SC2086 # PYTEST_ARGS holds several arguments
"${pytest[@]}" -m "not serial" -n "${E2E_WORKERS:-4}" ${PYTEST_ARGS:-} || status=$?
# shellcheck disable=SC2086
"${pytest[@]}" -m serial ${PYTEST_ARGS:-} || { code=$?; [ "$code" = 5 ] || status=$code; }  # 5: none selected
[ "$status" = 5 ] && status=0
exit "$status"
