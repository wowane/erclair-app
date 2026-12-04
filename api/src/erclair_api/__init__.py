"""erclair REST API (Flask).

The Next.js front calls these endpoints through its `/api/*` rewrite, so the
session cookie is first-party and no CORS is needed.

Layout: `routes/` is the HTTP layer (blueprints, request schemas); every other package holds the
business logic of one domain (`auth`, `accounts`, `library`, `instance`, `mail`) or a technical
concern (`db`, `security`, `integrations`, `observability`). Routes call domains, never the reverse.
"""

import logging

from flask import Flask
from flask.json.provider import DefaultJSONProvider

from . import cli, routes
from .config import Config
from .db import engine, init_engine
from .integrations.ingest_area import IngestArea
from .integrations.sftpgo import SFTPGo
from .integrations.storage import Storage
from .observability import audit, metrics, telemetry

log = logging.getLogger("erclair_api")


class JSONProvider(DefaultJSONProvider):
    sort_keys = False  # answers keep the order they were built in


def create_app(cfg: Config | None = None) -> Flask:
    cfg = cfg or Config.from_env()
    app = Flask(__name__)
    app.config["CFG"] = cfg
    app.config["SECRET_KEY"] = cfg.secret_key
    app.json = JSONProvider(app)
    init_engine(cfg.database_url)
    metrics.instrument_engine(engine())
    metrics.init_app(app)
    audit.init_app(cfg)
    telemetry.init_tracing(app, cfg)
    if cfg.metrics_port and not metrics.multiprocess():  # gunicorn's master serves them otherwise
        try:
            metrics.serve(cfg.metrics_port, cfg.database_url)
        except OSError:  # the dev reloader creates the app twice
            log.debug("metrics port %d already served", cfg.metrics_port)
    app.extensions["sftpgo"] = SFTPGo(cfg)
    app.extensions["ingest_area"] = IngestArea(cfg, app.extensions["sftpgo"])
    app.extensions["storage"] = Storage(cfg)
    routes.init_app(app)
    cli.init_app(app)
    return app
