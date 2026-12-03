"""Entry point: `python -m erclair_worker`. The loop itself is in ingest.py."""

import logging
import signal

import boto3
import psycopg
from botocore.config import Config as BotoConfig

from .ingest import Worker
from .ingest_area import IngestArea
from .observability import metrics
from .observability.telemetry import init_tracing
from .settings import Settings


def s3_client(settings: Settings):
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        config=BotoConfig(s3={"addressing_style": "path"}, retries={"max_attempts": 5}),
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("botocore").setLevel(logging.WARNING)
    settings = Settings.from_env()
    init_tracing(settings.otlp_endpoint)
    if settings.metrics_port:
        metrics.start(settings.metrics_port)
    worker = Worker(
        settings,
        s3_client(settings),
        IngestArea(settings.sftpgo_url, settings.sftpgo_user, settings.sftpgo_password),
        psycopg.connect(settings.database_url, autocommit=True),
    )

    def stop(*_):
        worker.running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        worker.run()
    finally:
        worker.unregister()
        worker.db.close()


if __name__ == "__main__":
    main()
