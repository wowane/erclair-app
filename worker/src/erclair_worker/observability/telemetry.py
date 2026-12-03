"""OpenTelemetry traces (optional): off unless `WORKER_OTLP_ENDPOINT` is set.

The worker has no inbound requests, so it starts its own traces: one per ingested file
(`ingest.consume`, with SFTPGo, S3 and SQL child spans from the instrumented clients) and one per derive.
Spans carry `photo.id` and `ingest.outcome` attributes so a trace can be matched with the API's
requests on the same photo. The service name is `erclair-worker`.
"""

import logging

from opentelemetry import trace

from .status import app_version

log = logging.getLogger("erclair_worker")
tracer = trace.get_tracer("erclair_worker")  # no-op until init_tracing() installs a provider


def init_tracing(endpoint: str) -> bool:
    """Start exporting traces to `endpoint` (the base address of an OTLP/HTTP collector); empty = off."""
    if not endpoint:
        return False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
    from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({"service.name": "erclair-worker", "service.version": app_version()})
    )
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    trace.set_tracer_provider(provider)
    PsycopgInstrumentor().instrument()
    BotocoreInstrumentor().instrument()
    RequestsInstrumentor().instrument()
    log.info("tracing enabled")
    return True
