"""``configure_otel`` also exports stdlib logs, correlated with traces.

Spec: otel-bootstrap §configure-otel-exporta-logs-correlacionados.

These tests run the REAL ``configure_otel`` and swap only the two network
exporters for in-memory ones, so the provider, the batch processor, the handler,
its filter and its level are the production objects. Assertions read the ROOT
logger and the exporter's output; ``caplog`` is not used anywhere (it installs
its own handler and would pass with the production handler missing).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from opentelemetry import trace
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import ReadableLogRecord
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, InMemoryLogRecordExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tests.unit.observability.conftest import _reset_tracer_provider

_ENDPOINT = "http://test-collector:4317"


@dataclass
class _Pipeline:
    tracer_provider: TracerProvider
    log_exporter: InMemoryLogRecordExporter
    log_exporter_cls: MagicMock
    batch_processor_cls: MagicMock


@pytest.fixture
def isolated_root_logger() -> Iterator[logging.Logger]:
    """Root logger with no handlers and level DEBUG, restored afterwards.

    DEBUG on the root makes the HANDLER's level the only thing that filters, so
    the level test cannot pass because the root dropped the record first.
    """
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.settings import get_settings

    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    root.handlers.clear()
    root.setLevel(logging.DEBUG)
    yield root
    tel._reset_otel_logs_for_tests()
    root.handlers[:] = saved_handlers
    root.setLevel(saved_level)
    tel._CONFIGURED = False
    _reset_tracer_provider()
    get_settings.cache_clear()


def _configure(
    monkeypatch: pytest.MonkeyPatch,
    *,
    enabled: bool = True,
    log_level: str = "INFO",
    service_name: str | None = None,
) -> _Pipeline:
    """Run the real ``configure_otel`` with in-memory span and log exporters."""
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.settings import get_settings

    monkeypatch.setenv("OTEL_ENABLED", "true" if enabled else "false")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", _ENDPOINT)
    monkeypatch.setenv("LOG_LEVEL", log_level)
    get_settings.cache_clear()
    tel._CONFIGURED = False
    _reset_tracer_provider()

    log_exporter = InMemoryLogRecordExporter()
    captured: list[TracerProvider] = []
    real_set = trace.set_tracer_provider

    def _spy(provider: TracerProvider) -> None:
        captured.append(provider)
        real_set(provider)

    with (
        patch("opentelemetry.trace.set_tracer_provider", side_effect=_spy),
        patch.object(tel, "OTLPSpanExporter", return_value=InMemorySpanExporter()),
        patch.object(tel, "OTLPLogExporter", return_value=log_exporter) as log_exporter_cls,
        patch.object(
            tel, "BatchLogRecordProcessor", side_effect=BatchLogRecordProcessor
        ) as batch_processor_cls,
        patch.object(tel, "_install_auto_instrumentation"),
    ):
        tel.configure_otel(app=None, service_name=service_name)

    return _Pipeline(
        tracer_provider=captured[0] if captured else MagicMock(),
        log_exporter=log_exporter,
        log_exporter_cls=log_exporter_cls,
        batch_processor_cls=batch_processor_cls,
    )


def _exported(pipeline: _Pipeline) -> tuple[ReadableLogRecord, ...]:
    import mobeats_kb.api.telemetry as tel

    assert tel._LOGGER_PROVIDER is not None, "configure_otel built no LoggerProvider"
    tel._LOGGER_PROVIDER.force_flush()
    return pipeline.log_exporter.get_finished_logs()


def _otlp_handlers(root: logging.Logger) -> list[logging.Handler]:
    return [h for h in root.handlers if isinstance(h, LoggingHandler)]


def test_configure_otel_registers_logger_provider_with_the_same_resource(
    monkeypatch: pytest.MonkeyPatch, isolated_root_logger: logging.Logger
) -> None:
    import mobeats_kb.api.telemetry as tel

    pipeline = _configure(monkeypatch, service_name="mobeats-kb-worker")

    assert tel._LOGGER_PROVIDER is not None, "configure_otel built no LoggerProvider"
    assert tel._LOGGER_PROVIDER.resource == pipeline.tracer_provider.resource
    assert tel._LOGGER_PROVIDER.resource.attributes["service.name"] == "mobeats-kb-worker"
    pipeline.log_exporter_cls.assert_called_once()
    assert pipeline.log_exporter_cls.call_args.kwargs == {"endpoint": _ENDPOINT, "timeout": 10}
    pipeline.batch_processor_cls.assert_called_once_with(pipeline.log_exporter)


def test_log_record_emitted_inside_a_span_carries_trace_correlation(
    monkeypatch: pytest.MonkeyPatch, isolated_root_logger: logging.Logger
) -> None:
    pipeline = _configure(monkeypatch, service_name="mobeats-kb-worker")

    tracer = trace.get_tracer("test.configure_otel_logs")
    with tracer.start_as_current_span("probe") as span:
        logging.getLogger("mobeats_kb.x").warning("hola")
        context = span.get_span_context()

    records = [r for r in _exported(pipeline) if r.log_record.body == "hola"]
    assert len(records) == 1
    record = records[0]
    assert record.log_record.trace_id == context.trace_id != 0
    assert record.log_record.span_id == context.span_id != 0
    assert record.resource.attributes["service.name"] == "mobeats-kb-worker"


@pytest.mark.parametrize(
    "exporter_logger", ["opentelemetry.exporter.otlp", "grpc", "grpc._channel"]
)
def test_exporter_own_loggers_are_not_exported(
    monkeypatch: pytest.MonkeyPatch,
    isolated_root_logger: logging.Logger,
    exporter_logger: str,
) -> None:
    pipeline = _configure(monkeypatch)

    logging.getLogger(exporter_logger).warning("export failed")
    # Control record: proves the pipeline exports at all, so an empty result
    # below cannot come from a broken pipeline.
    logging.getLogger("mobeats_kb.x").warning("control")

    bodies = [r.log_record.body for r in _exported(pipeline)]
    assert bodies == ["control"]


def test_exported_log_level_follows_log_level_setting(
    monkeypatch: pytest.MonkeyPatch, isolated_root_logger: logging.Logger
) -> None:
    pipeline = _configure(monkeypatch, log_level="WARNING")

    logger = logging.getLogger("mobeats_kb.x")
    logger.info("below the level")
    logger.warning("at the level")

    bodies = [r.log_record.body for r in _exported(pipeline)]
    assert bodies == ["at the level"]


def test_configure_otel_attaches_a_single_log_handler_and_none_when_disabled(
    monkeypatch: pytest.MonkeyPatch, isolated_root_logger: logging.Logger
) -> None:
    import mobeats_kb.api.telemetry as tel

    _configure(monkeypatch)
    with patch.object(tel, "_install_auto_instrumentation"):
        tel.configure_otel(app=None)

    handlers = _otlp_handlers(isolated_root_logger)
    assert len(handlers) == 1
    # The instrumentation package's handler, never the SDK's deprecated one.
    assert type(handlers[0]).__module__ == "opentelemetry.instrumentation.logging.handler"

    tel._reset_otel_logs_for_tests()
    with patch.object(tel, "LoggerProvider") as provider_cls:
        _configure(monkeypatch, enabled=False)

    provider_cls.assert_not_called()
    assert _otlp_handlers(isolated_root_logger) == []
    assert tel._LOGGER_PROVIDER is None


def test_configure_otel_survives_a_log_pipeline_failure_and_keeps_traces(
    monkeypatch: pytest.MonkeyPatch, isolated_root_logger: logging.Logger
) -> None:
    """A broken log pipeline must never take the tracer (or the process) down."""
    import mobeats_kb.api.telemetry as tel

    def _boom(**_: Any) -> None:
        raise RuntimeError("log exporter unavailable")

    with patch.object(tel, "OTLPLogExporter", side_effect=_boom):
        monkeypatch.setenv("OTEL_ENABLED", "true")
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", _ENDPOINT)
        from mobeats_kb.api.settings import get_settings

        get_settings.cache_clear()
        tel._CONFIGURED = False
        _reset_tracer_provider()
        with (
            patch.object(tel, "OTLPSpanExporter", return_value=InMemorySpanExporter()),
            patch.object(tel, "_install_auto_instrumentation") as install,
        ):
            tel.configure_otel(app=None)

    assert isinstance(trace.get_tracer_provider(), TracerProvider)
    install.assert_called_once()
    assert tel._CONFIGURED is True
    assert _otlp_handlers(isolated_root_logger) == []
    assert tel._LOGGER_PROVIDER is None
