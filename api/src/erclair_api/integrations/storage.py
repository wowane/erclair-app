"""S3 access for the API: the *library* bucket, what the app serves.

The API signs download URLs, streams, stores avatars and deletes photos there. What cameras upload is not its
business: see ingest_area.py.

The bucket exists before the app runs (the infrastructure creates it): the API never creates it, it only
checks that it reaches it and may list its objects (`check`).
"""

import logging
import re
import threading
import time
import unicodedata
from urllib.parse import quote

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from ..config import Config

log = logging.getLogger("erclair_api")

HEALTH_TTL = 60  # seconds a check is reused: the health endpoint is public and polled, and S3 bills requests
DENIED_CODES = frozenset({"AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch"})


def archive_prefix(user_id: str, album_id: str) -> str:
    """Where the worker writes an album's archives (worker `archive_key`)."""
    return f"library/{user_id}/archives/{album_id}/"


def attachment(filename: str) -> str:
    """`Content-Disposition` saving `filename`: an ASCII fallback, and the exact name (accents, emoji) in RFC 6266's
    `filename*` that every current browser reads. Never a quote or a line break in the header."""
    plain = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    plain = re.sub(r'[\x00-\x1f\x7f"\\]', "", plain).strip() or "download"
    exact = quote(re.sub(r"[\x00-\x1f\x7f]", "", filename), safe="")
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{exact}"


def _state(code: str) -> str:
    """What an S3 error code says about a bucket."""
    if code == "NoSuchBucket":
        return "missing"
    return "access_denied" if code in DENIED_CODES else "unreachable"


class Storage:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        common = {
            "region_name": cfg.s3_region,
            "aws_access_key_id": cfg.s3_access_key_id,
            "aws_secret_access_key": cfg.s3_secret_access_key,
        }
        options = BotoConfig(s3={"addressing_style": "path"}, signature_version="s3v4")
        self.s3 = boto3.client("s3", endpoint_url=cfg.s3_endpoint, config=options, **common)
        # Separate client so presigned URLs carry a host the browser can reach.
        self.public = boto3.client("s3", endpoint_url=cfg.s3_public_endpoint, config=options, **common)
        # Checks give up early: a health probe waits for them.
        impatient = BotoConfig(connect_timeout=2, read_timeout=2, retries={"total_max_attempts": 1})
        self.probe = boto3.client(
            "s3", endpoint_url=cfg.s3_endpoint, config=options.merge(impatient), **common
        )
        # Several of its requests fit in one call to the API, which the web server cuts after 30 seconds.
        bounded = BotoConfig(connect_timeout=2, read_timeout=8, retries={"total_max_attempts": 1})
        self.bounded = boto3.client(
            "s3", endpoint_url=cfg.s3_endpoint, config=options.merge(bounded), **common
        )
        self._health = ""
        self._checked_at = 0.0
        self._health_lock = threading.Lock()

    def health(self) -> str:
        """`check`, at most once per `HEALTH_TTL`."""
        with self._health_lock:
            if not self._health or time.monotonic() - self._checked_at >= HEALTH_TTL:
                self._health = self.check()
                self._checked_at = time.monotonic()
            return self._health

    def check(self) -> str:
        """Whether the library bucket answers and lets its objects be listed: `ok`, `missing`, `access_denied` or
        `unreachable`. One request, nothing written."""
        return self._check_bucket(self.cfg.s3_library_bucket)

    def _check_bucket(self, bucket: str) -> str:
        try:
            self.probe.list_objects_v2(Bucket=bucket, MaxKeys=1)
        except ClientError as e:
            code = e.response["Error"]["Code"]
            state = _state(code)
            log.warning("S3 bucket %s: %s (%s)", bucket, state, code)
            return state
        except BotoCoreError as e:
            log.warning("S3 bucket %s: unreachable (%s)", bucket, type(e).__name__)
            return "unreachable"
        return "ok"

    def delete_library(self, user_id: str) -> int:
        """Delete every photo and derivative a photographer owns (their account is going)."""
        return self._delete_prefix(self.cfg.s3_library_bucket, f"library/{user_id}/")

    def delete_album_archives(self, user_id: str, album_id: str) -> int:
        """Delete an album's .zip archives (the album is going; see library/archives.py)."""
        return self._delete_prefix(self.cfg.s3_library_bucket, archive_prefix(user_id, album_id))

    def _delete_prefix(self, bucket: str, prefix: str) -> int:
        deleted = 0
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if keys:
                self.s3.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
                deleted += len(keys)
        return deleted

    def delete_keys(self, keys: list[str]) -> None:
        """Delete these library objects (missing ones are fine), 1000 per request (the S3 maximum)."""
        for i in range(0, len(keys), 1000):
            objects = [{"Key": k} for k in keys[i : i + 1000]]
            self.s3.delete_objects(
                Bucket=self.cfg.s3_library_bucket, Delete={"Objects": objects, "Quiet": True}
            )

    def try_delete(self, keys: list[str]) -> set[str]:
        """Delete up to 1000 library objects (missing ones are fine) in one request that gives up after 10 seconds.

        Returns those S3 refused to delete: it answers 200 all the same, and lists them."""
        if not keys:
            return set()
        answer = self.bounded.delete_objects(
            Bucket=self.cfg.s3_library_bucket,
            Delete={"Objects": [{"Key": k} for k in keys], "Quiet": True},
        )
        errors = [e for e in answer.get("Errors", []) if e.get("Code") != "NoSuchKey"]
        if errors:
            codes = ", ".join(sorted({e.get("Code", "unknown") for e in errors}))
            log.error("S3 refused to delete %d objects (%s)", len(errors), codes)
        refused = {e.get("Key", "") for e in errors}
        return refused if refused <= set(keys) else set(keys)  # a key we cannot tell: none is sure to be gone

    def list_archives(self, user_id: str, album_id: str) -> list[str]:
        """The .zip archives of an album (1000 at most), whether a row still knows them or not. Gives up as early."""
        page = self.bounded.list_objects_v2(
            Bucket=self.cfg.s3_library_bucket, Prefix=archive_prefix(user_id, album_id)
        )
        return [o["Key"] for o in page.get("Contents", [])]

    def put(self, key: str, body: bytes, content_type: str) -> None:
        self.s3.put_object(Bucket=self.cfg.s3_library_bucket, Key=key, Body=body, ContentType=content_type)

    def open(self, key: str):
        """The object as (chunk iterator, size, content type), streamed from S3."""
        obj = self.s3.get_object(Bucket=self.cfg.s3_library_bucket, Key=key)
        return obj["Body"].iter_chunks(1024 * 1024), obj["ContentLength"], obj["ContentType"]

    def signed_url(self, key: str, filename: str, inline: bool, expires: int = 300) -> str:
        disposition = "inline" if inline else attachment(filename)
        return self.public.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.cfg.s3_library_bucket,
                "Key": key,
                "ResponseContentDisposition": disposition,
            },
            ExpiresIn=expires,
        )
