#!/bin/sh
# Single-node SeaweedFS (master + volume + filer + S3 gateway) for local dev and single-host installs.
#
# One bucket, the library (what the app serves), and one S3 identity per service that uses it, generated from the
# environment (keys live only in the env files):
#   api     (S3_API_*)     the API signs URLs, deletes photos, stores avatars
#   worker  (S3_WORKER_*)  the worker writes the photos
# The FTP server has no S3 access: what cameras upload stays on its own disk.
#
# No identity may create a bucket: init-buckets.sh does, from the infrastructure.
#
# Every bucket is a collection that reserves several volume slots at once. 0 = as many slots as the free disk
# holds; the dev stack sets SEAWEEDFS_MAX_VOLUMES so a second bucket (make e2e) fits on a small disk.
set -eu

cat >/tmp/s3.json <<JSON
{
  "identities": [
    {
      "name": "api",
      "credentials": [{ "accessKey": "${S3_API_ACCESS_KEY_ID}", "secretKey": "${S3_API_SECRET_ACCESS_KEY}" }],
      "actions": ["Read", "Write", "List", "Tagging"]
    },
    {
      "name": "worker",
      "credentials": [{ "accessKey": "${S3_WORKER_ACCESS_KEY_ID}", "secretKey": "${S3_WORKER_SECRET_ACCESS_KEY}" }],
      "actions": ["Read", "Write", "List", "Tagging"]
    }
  ]
}
JSON

exec weed server \
  -dir=/data \
  -ip.bind=0.0.0.0 \
  -master.volumeSizeLimitMB=1024 \
  -volume.max="${SEAWEEDFS_MAX_VOLUMES:-0}" \
  -s3 -s3.port=8333 -s3.config=/tmp/s3.json
