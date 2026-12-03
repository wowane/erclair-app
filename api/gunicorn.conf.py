"""Gunicorn settings: Prometheus metrics for a multi-process server.

Workers write their metrics to PROMETHEUS_MULTIPROC_DIR (set by the image's start command, which
also empties it); the master serves the merged view on API_METRICS_PORT.
"""

import os
import shutil

bind = "0.0.0.0:5000"
workers = 2


def on_starting(server):
    path = os.environ.get("PROMETHEUS_MULTIPROC_DIR")
    if path:
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(path)


def when_ready(server):
    port = int(os.environ.get("API_METRICS_PORT") or 0)
    if port and os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from erclair_api.observability import metrics

        metrics.serve(port, os.environ["API_DATABASE_URL"])


def child_exit(server, worker):
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
