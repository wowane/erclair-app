"""OpenTelemetry traces (optional): off unless `API_OTLP_ENDPOINT` is set.

Spans are exported over OTLP/HTTP (collector, Tempo, Jaeger…). The standard `OTEL_*` variables apply
(`OTEL_SERVICE_NAME`, `OTEL_TRACES_SAMPLER`, `OTEL_EXPORTER_OTLP_HEADERS`…); the service name
defaults to `erclair-api`. Instrumented: Flask requests (an incoming `traceparent` from the web tier
is continued), SQL, outgoing HTTP (SFTPGo) and S3 calls. Health checks are not traced.
"""

import logging

from flask import Flask

from ..config import Config
from ..db import engine
from ..instance.system import app_version

log = logging.getLogger("erclair_api")
UNTRACED_PATHS = "/api/health"


def init_tracing(app: Flask, cfg: Config) -> bool:
    if not cfg.otlp_endpoint:
        return False
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
    from opentelemetry.instrumentation.flask import FlaskInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create({"service.name": "erclair-api", "service.version": app_version()})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{cfg.otlp_endpoint.rstrip('/')}/v1/traces"))
    )
    trace.set_tracer_provider(provider)
    FlaskInstrumentor().instrument_app(app, excluded_urls=UNTRACED_PATHS)
    SQLAlchemyInstrumentor().instrument(engine=engine())
    RequestsInstrumentor().instrument()
    BotocoreInstrumentor().instrument()
    log.info("tracing enabled, exporting to %s", cfg.otlp_endpoint)
    return True
