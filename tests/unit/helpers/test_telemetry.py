"""Tests for request and SQL tracing (nomarr.helpers.telemetry)."""

from __future__ import annotations

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ParentBased
from opentelemetry.trace import SpanKind

from nomarr.helpers import telemetry


# Spec: a trace starts at an HTTP request and holds the SQL it ran; SQL outside any request
# (worker polls, every few seconds) is dropped so it cannot flood the trace store.
@pytest.mark.spec("20261225-230618-routine-polling-worker-noise-and-idle-progress-stay-out-of-traces-and-lo")
@pytest.mark.proves("routine polling and worker noise are not traced")
@pytest.mark.unit
def test_sql_is_kept_inside_requests_and_dropped_outside() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider(sampler=ParentBased(root=telemetry._request_roots_only()))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")

    with (
        tracer.start_as_current_span("GET /api/web/library", kind=SpanKind.SERVER),
        tracer.start_as_current_span("SELECT songs", kind=SpanKind.CLIENT),
    ):
        pass
    with tracer.start_as_current_span("SELECT worker_claims", kind=SpanKind.CLIENT):
        pass

    assert sorted(s.name for s in exporter.get_finished_spans()) == ["GET /api/web/library", "SELECT songs"]


# Spec: tracing is off unless an OTLP endpoint is configured; off, nothing is patched.
@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.proves(
    "Every outbound request Nomarr makes goes to a fixed, known host for its source, or to a host the admin configured."
)
@pytest.mark.unit
def test_tracing_is_off_without_an_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    assert telemetry.tracing_configured() is False
    assert telemetry.start_tracing() is False

    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4318")
    assert telemetry.tracing_configured() is True
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    assert telemetry.tracing_configured() is False


# Spec: health polls and static files are not traced; API calls are.
@pytest.mark.spec("20261225-230618-routine-polling-worker-noise-and-idle-progress-stay-out-of-traces-and-lo")
@pytest.mark.proves("routine polling and worker noise are not traced")
@pytest.mark.unit
def test_polled_urls_are_excluded() -> None:
    from opentelemetry.util.http import parse_excluded_urls

    excluded = parse_excluded_urls(telemetry.EXCLUDED_URLS)

    assert excluded.url_disabled("http://127.0.0.1:8356/info")
    assert excluded.url_disabled("http://nomarr:8356/api/web/health")
    assert excluded.url_disabled("http://nomarr:8356/assets/index-abc.js")
    assert not excluded.url_disabled("http://nomarr:8356/api/web/library")
    assert not excluded.url_disabled("http://nomarr:8356/api/web/info/version")


# Spec: a play link's signature never reaches the trace backend (the link grants audio access for hours).
@pytest.mark.spec("20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials")
@pytest.mark.proves("Traces and log lines never carry credentials such as a play link's signature")
@pytest.mark.unit
def test_play_link_signature_is_redacted_from_recorded_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4318")
    app = FastAPI()

    @app.get("/api/web/library/file/{file_id}/audio")
    def audio(file_id: str) -> str:
        return file_id

    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, excluded_urls=telemetry.EXCLUDED_URLS)
    try:
        TestClient(app).get("/api/web/library/file/abc/audio?exp=1999999999&sig=SECRETSIG123")
    finally:
        FastAPIInstrumentor.uninstrument_app(app)

    recorded = [str(value) for span in exporter.get_finished_spans() for value in span.attributes.values()]
    assert recorded
    assert not any("SECRETSIG123" in value for value in recorded)
