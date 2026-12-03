#!/usr/bin/env bash
# Regenerates docs/screenshots/*.png from the demo stack.
#
# The demo stack is its own Compose project (`erclair-shots-<fingerprint>`, its own volumes), every app in a
# container and no published port (scripts/screenshots.compose.yml): it runs next to your dev stack, which is never
# touched. It is seeded once by scripts/demo.py and kept between runs: a later run rebuilds the images, brings the
# demo dates back to "just seeded" (scripts/demo-time.sql) and captures. The fingerprint covers what the dataset is
# made of (demo.py, the samples, the fake camera, the worker): change one and the next run seeds a new stack, the old
# one is deleted. RESEED=1 starts over. Only needs Docker: the browser runs in a container (e2e/Dockerfile), the same
# pixels on every machine.
#
# Usage: make screenshots   (passes API_ADMIN_LOGIN / API_ADMIN_PASSWORD from api/.env, and RESEED)
set -euo pipefail
cd "$(dirname "$0")/.."

: "${API_ADMIN_LOGIN:?run through make screenshots}" "${API_ADMIN_PASSWORD:?run through make screenshots}"
fingerprint=$(
  find scripts/demo.py scripts/fake-camera.sh scripts/fake_raw.py scripts/samples \
    worker/src worker/pyproject.toml worker/uv.lock worker/Dockerfile -type f ! -path '*/__pycache__/*' -print0 \
    | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -c1-10
)
project=erclair-shots-$fingerprint
files=(-f docker-compose.yml -f scripts/screenshots.compose.yml)
shots=(docker compose -p "$project" "${files[@]}" --profile full)
browser=erclair-shots-browser

# Compose/nerdctl output can echo env values: keep it in a log, shown only on failure, without the command lines.
log=$(mktemp); quiet() { "$@" >>"$log" 2>&1 || { grep -v 'Running \[' "$log" | tail -n 30 >&2; return 1; }; }
until_ok() {  # until_ok <what> <command…>: retries for up to three minutes
  local what=$1 deadline=$((SECONDS + 180)); shift
  until "$@" >/dev/null 2>&1; do
    if [ "$SECONDS" -ge "$deadline" ]; then echo "Timed out waiting for $what." >&2; return 1; fi
    sleep 1
  done
}

seeding=  # set while scripts/demo.py runs: a seed cut short leaves no half-made stack behind
cleanup() {
  docker rm -f "$browser" >/dev/null 2>&1 || true
  if [ -n "$seeding" ]; then
    "${shots[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  else
    "${shots[@]}" down --remove-orphans >/dev/null 2>&1 || true
  fi
  rm -f "$log" "${secrets:-}"
}
trap cleanup EXIT

# The admin credentials reach the browser container through a file only you can read: never on a command line.
secrets=$(mktemp); chmod 600 "$secrets"
printf 'API_ADMIN_LOGIN=%s\nAPI_ADMIN_PASSWORD=%s\n' "$API_ADMIN_LOGIN" "$API_ADMIN_PASSWORD" >"$secrets"

# Runs scripts/<file> in the browser image, on the demo stack's network. localhost inside the container is what
# the browser needs: a secure context for the web app, and photo URLs signed for localhost:8333 (socat).
in_browser() {
  # shellcheck disable=SC2046 # `-t` or nothing
  docker run --rm --name "$browser" --network "${project}_default" --user "$(id -u):$(id -g)" \
    $([ -t 1 ] && echo -t) --env-file "$secrets" -e HOME=/tmp \
    -e SHOTS_WEB_URL=http://localhost:3000 -e SHOTS_FTP_HOST=sftpgo -e SHOTS_FTP_PORT=2121 \
    -v "$PWD/scripts:/repo/scripts:ro" -v "$PWD/docs/screenshots:/repo/docs/screenshots" -w /repo \
    --entrypoint sh "$browser" -c \
    "socat TCP-LISTEN:8333,fork,reuseaddr TCP:seaweedfs:8333 2>/dev/null &
     socat TCP-LISTEN:3000,fork,reuseaddr TCP:web:3000 2>/dev/null &
     exec python scripts/$1"
}

# Older demo stacks (another fingerprint) are not coming back.
for volume in $(docker volume ls -q | grep -E '^erclair-shots[-_]' | grep -v "^${project}_" || true); do
  quiet docker volume rm "$volume"
done
if [ -n "${RESEED:-}" ]; then quiet "${shots[@]}" down -v --remove-orphans; fi

echo "Starting the demo stack ($project)…"
./scripts/infra-up.sh "$project" "${files[@]}"
quiet "${shots[@]}" up -d --build api worker web
quiet docker build -t "$browser" e2e
until_ok "the demo API" "${shots[@]}" exec -T api python -c \
  "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/api/health')"
# Next listens on $HOSTNAME, which nerdctl sets to the container's name: ask it there.
until_ok "the demo web app" "${shots[@]}" exec -T web sh -c 'wget -q -O /dev/null "http://$(hostname):3000/login"'

seeding=1
in_browser demo.py
seeding=
quiet "${shots[@]}" exec -T postgres sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <scripts/demo-time.sql
in_browser screenshots.py
