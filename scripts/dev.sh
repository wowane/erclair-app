#!/usr/bin/env bash
# Runs the three apps on your machine in one terminal, as `make api`, `make worker` and `make web` do (each reloading
# on change), every line prefixed with its app. Ctrl-C stops the three, and so does one of them stopping on its own
# (a failed migration, a port taken): no app keeps running unnoticed. The containers keep running.
#
# Usage: make dev   (or one app per terminal: make infra, then make api · make worker · make web)
set -euo pipefail
cd "$(dirname "$0")/.."

make=${MAKE:-make}
export PYTHONUNBUFFERED=1  # in a pipe Python buffers its output: lines would come late and out of order
[ -t 1 ] && export FORCE_COLOR=1  # Next drops its colours when not writing to a terminal

for port in 5001 3001; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is taken: make dev, make api, make web or make docker already running?" >&2
    exit 1
  fi
done

# start <app> <ANSI colour>: runs `make <app>` in the background, each line prefixed with its name. The pid kept is
# the prefixer's: it ends when the app's output does.
names=() pids=()
start() {
  local prefix
  if [ -t 1 ]; then prefix=$(printf '\033[%sm%-6s\033[0m | ' "$2" "$1"); else prefix=$(printf '%-6s | ' "$1"); fi
  "$make" --no-print-directory "$1" 2>&1 | awk -v p="$prefix" '{ print p $0; fflush() }' &
  names+=("$1") pids+=("$!")
}
# Everything this script started, children included (uv, the Flask reloader, next dev…): stopped on exit, killed
# after 10 s if they hang on. Background jobs ignore Ctrl-C, so it all goes through here.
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
trap 'exit 130' INT TERM

start api 36
start worker 33
start web 35

# macOS bash has no `wait -n`: check every second that none has stopped.
while :; do
  for i in "${!pids[@]}"; do
    if ! kill -0 "${pids[$i]}" 2>/dev/null; then
      echo "${names[$i]} stopped: stopping the others." >&2
      exit 1
    fi
  done
  sleep 1
done
