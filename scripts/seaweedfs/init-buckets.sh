#!/bin/sh
# Creates the S3 buckets of a SeaweedFS server: the infrastructure's job, the apps only use them. Idempotent.
#
# Usage: init-buckets.sh [bucket…]   (default: S3_LIBRARY_BUCKET)
# SEAWEEDFS_MASTER is the master's address, localhost:9333 from the server's own container.
set -eu

master=${SEAWEEDFS_MASTER:-localhost:9333}
[ $# -gt 0 ] || set -- "${S3_LIBRARY_BUCKET:?}"

# `weed shell` exits 0 even when it cannot reach the server: only the bucket list tells the truth.
shell() { echo "$1" | timeout 20 weed shell -master="$master" 2>/dev/null; }
exists() { shell s3.bucket.list | awk -v name="$1" '$1 == name { found = 1 } END { exit !found }'; }

for bucket in "$@"; do
  attempt=1
  until exists "$bucket"; do
    shell "s3.bucket.create -name $bucket" >/dev/null || true
    if exists "$bucket"; then
      echo "Created bucket $bucket"
      break
    fi
    if [ "$attempt" -ge 30 ]; then
      echo "Could not create bucket $bucket on $master" >&2
      exit 1
    fi
    attempt=$((attempt + 1))
    sleep 2
  done
done
