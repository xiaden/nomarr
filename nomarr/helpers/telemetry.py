"""Request and database tracing over OpenTelemetry, on only when an OTLP endpoint is set.

Off by default: with no ``OTEL_EXPORTER_OTLP_ENDPOINT`` (or the traces-only
variant) nothing is imported or patched. On, the main process sends one trace
per HTTP request, holding every SQL statement it ran, to the collector over
OTLP/HTTP. The exporter reads the standard ``OTEL_*`` variables
(``OTEL_SERVICE_NAME`` names the service).

Statements that run outside a request (worker polls, background reads) would
each become a one-span trace of their own; they are dropped, not sent.
Worker processes never start tracing, so their engines stay unpatched.
"""

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fastapi import FastAPI
    from sqlalchemy import Engine

logger = logging.getLogger(__name__)

# Polled endpoints (container healthcheck, UI health poll, static files) that would flood
# the trace store without telling anything. Regexes, searched in the full URL.
EXCLUDED_URLS = r":\d+/info$,/api/web/health,/assets/"

_started = False


def tracing_configured() -> bool:
    """True when an OTLP endpoint is set and the SDK is not disabled."""
    if os.environ.get("OTEL_SDK_DISABLED", "").lower() == "true":
        return False
    return bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"))


def start_tracing() -> bool:
    """Install the tracer provider for this process; returns whether tracing is on."""
    global _started
    if _started or not tracing_configured():
        return _started
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.trace.sampling import ParentBased

    provider = TracerProvider(resource=Resource.create(), sampler=ParentBased(root=_request_roots_only()))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    _started = True
    logger.info("[telemetry] Tracing requests and SQL to the OTLP collector")
    return True


def trace_engine(engine: Engine) -> None:
    """Record each SQL statement on *engine* as a span, when this process traces."""
    if not _started:
        return
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engine=engine)


def trace_app(app: FastAPI) -> None:
    """Record each HTTP request to *app* as a trace, when tracing is configured."""
    if not tracing_configured():
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app, excluded_urls=EXCLUDED_URLS)


def _request_roots_only() -> Any:
    from opentelemetry.sdk.trace.sampling import Decision, Sampler, SamplingResult
    from opentelemetry.trace import SpanKind

    class RequestRootsOnly(Sampler):
        """Start traces at requests; drop client spans (SQL) that have no request around them."""

        def should_sample(
            self,
            parent_context: Any,
            trace_id: int,
            name: str,
            kind: SpanKind | None = None,
            attributes: Any = None,
            links: Sequence[Any] | None = None,
            trace_state: Any = None,
        ) -> SamplingResult:
            del parent_context, trace_id, name, links, trace_state  # the decision reads only the kind
            if kind == SpanKind.CLIENT:
                return SamplingResult(Decision.DROP)
            return SamplingResult(Decision.RECORD_AND_SAMPLE, attributes)

        def get_description(self) -> str:
            return "RequestRootsOnly"

    return RequestRootsOnly()
