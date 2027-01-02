"""Deleting what was only kept for a while: addresses nobody confirmed, and the day's counted e-mails.

It runs at start, then at most once an hour per process, on whatever request comes (the health probe is enough):
no cron job, and nothing that depends on sign-up being open or used."""

import logging
import math
import time

from ..db import session_scope
from ..mail import limits
from . import email_changes, signups

log = logging.getLogger("erclair_api.housekeeping")

EVERY = 3600  # seconds
_last = -math.inf


def purge_expired() -> None:
    with session_scope() as db:
        signups.purge(db)
        email_changes.purge(db)
        limits.purge(db)


def purge_sometimes() -> None:
    """Never fails the request it runs on."""
    global _last
    now = time.monotonic()
    if now - _last < EVERY:
        return
    _last = now
    try:
        purge_expired()
    except Exception as e:
        log.warning("expired addresses not deleted: %s", type(e).__name__)
