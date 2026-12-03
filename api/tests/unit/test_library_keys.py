"""The S3 layout is a contract with the worker (worker/tests/test_worker.py pins the same literals)."""

import uuid

from erclair_api.library.photos import derivative_keys


def test_derivative_keys_follow_the_layout_the_worker_writes():
    user_id, sha = uuid.UUID(int=7), "ab" + "c" * 62
    assert derivative_keys(user_id, sha) == [
        f"library/{user_id}/thumbs/ab/{sha}.jpg",
        f"library/{user_id}/web/ab/{sha}.jpg",
    ]
