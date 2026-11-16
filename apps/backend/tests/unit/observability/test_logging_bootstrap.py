"""Tests RED → GREEN para `configure_logging` (Fase 1, logging-bootstrap).

Spec: logging-bootstrap, todos los requirements.
Design: D3 (contrato de `configure_logging`), D4 (gate de regresión I-LOG-1).

INVARIANTE I-LOG-1: el gate de regresión afirma sobre el ÁRBOL de logging real
(`logging.getLogger(...).getEffectiveLevel()` + handlers en la cadena de
ancestros). `caplog` está PROHIBIDO en estos tests — adjunta su propio handler
y sortea la configuración real del proceso, que es exactamente cómo RESIL-005
embarcó en verde con un log ausente en producción.
"""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _has_handler_in_chain(logger: logging.Logger) -> bool:
    """True si `logger` o algún ancestro (incluido root) tiene un handler propio."""
    current: logging.Logger | None = logger
    while current is not None:
        if current.handlers:
            return True
        current = current.parent
    return False


@pytest.fixture()
def reset_root_handlers() -> None:
    """Resetea handlers y nivel del logger root, restaurando el estado original al final.

    Resetear SOLO los handlers no basta: `configure_logging` también hace
    `root.setLevel(...)`, y un test anterior en el mismo proceso puede haber
    dejado el nivel del root en INFO. Sin resetear también el nivel, un gate
    que NO llama a `configure_logging` puede pasar en falso por contaminación
    de orden de tests — el modo de falla exacto que I-LOG-1 existe para evitar.
    """
    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    root.handlers.clear()
    root.setLevel(logging.WARNING)
    yield
    root.handlers[:] = saved_handlers
    root.setLevel(saved_level)


# ---------------------------------------------------------------------------
# Requirement: configure-logging-idempotent-root-handler
# ---------------------------------------------------------------------------


def test_configure_logging_makes_info_emittable_on_mobeats_kb_tree(
    reset_root_handlers: None,
) -> None:
    """Tras una sola llamada, `mobeats_kb.*` tiene nivel <= INFO y un handler en la cadena.

    `caplog` PROHIBIDO (I-LOG-1) — afirma directamente sobre `logging.getLogger(...)`.
    """
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests, configure_logging

    _reset_log_configured_for_tests()
    configure_logging(level=logging.INFO)

    lg = logging.getLogger("mobeats_kb.cualquier_modulo")
    assert lg.getEffectiveLevel() <= logging.INFO
    assert _has_handler_in_chain(lg)


def test_configure_logging_is_idempotent_no_duplicate_handlers(
    reset_root_handlers: None,
) -> None:
    """Llamar dos veces no agrega un segundo handler al logger root."""
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests, configure_logging

    _reset_log_configured_for_tests()
    configure_logging(level=logging.INFO)
    root = logging.getLogger()
    count_after_first = len(root.handlers)

    configure_logging(level=logging.INFO)
    count_after_second = len(root.handlers)

    assert count_after_second == count_after_first


def test_configure_logging_does_not_touch_arq_or_uvicorn_namespaces(
    reset_root_handlers: None,
) -> None:
    """`configure_logging` no toca handlers ya declarados en `arq`/`uvicorn`."""
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests, configure_logging

    arq_logger = logging.getLogger("arq")
    uvicorn_logger = logging.getLogger("uvicorn")
    arq_sentinel_handler = logging.StreamHandler()
    uvicorn_sentinel_handler = logging.StreamHandler()
    arq_logger.addHandler(arq_sentinel_handler)
    uvicorn_logger.addHandler(uvicorn_sentinel_handler)
    try:
        _reset_log_configured_for_tests()
        configure_logging(level=logging.INFO)

        assert arq_logger.handlers == [arq_sentinel_handler]
        assert uvicorn_logger.handlers == [uvicorn_sentinel_handler]
    finally:
        arq_logger.removeHandler(arq_sentinel_handler)
        uvicorn_logger.removeHandler(uvicorn_sentinel_handler)


# ---------------------------------------------------------------------------
# Requirement: configure-logging-idempotent-root-handler
# (gate de regresión I-LOG-1 — runtime real del worker, sin caplog)
# ---------------------------------------------------------------------------


def test_regression_gate_asserts_logging_tree_not_caplog(
    reset_root_handlers: None,
) -> None:
    """Gate I-LOG-1: invoca el composition root REAL del worker (`_worker_startup`)
    y afirma sobre el árbol de logging real — nunca sobre `caplog`.

    Debe fallar hoy (no existe `logging_config.py` / no se invoca `configure_logging`
    en `_worker_startup`) y debe volver a fallar si la llamada de producción se revierte.
    Solo se mockea I/O externo (redis, sessionmaker, adapters) — NUNCA
    `configure_logging` ni `configure_otel`.
    """
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests

    _reset_log_configured_for_tests()

    async def fake_arq_create_pool(*args: object, **kwargs: object) -> AsyncMock:
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    mock_sessionmaker = MagicMock()
    mock_storage = MagicMock()
    mock_token_counter = MagicMock()
    mock_embedding = MagicMock()
    mock_search = MagicMock()

    with (
        patch("arq.create_pool", side_effect=fake_arq_create_pool),
        patch(
            "mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter",
            return_value=mock_storage,
        ),
        patch(
            "mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker",
            return_value=mock_sessionmaker,
        ),
        patch(
            "mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter",
            return_value=mock_token_counter,
        ),
        patch(
            "mobeats_kb.infrastructure.adapters.embedding.ollama_adapter.OllamaEmbeddingAdapter",
            return_value=mock_embedding,
        ),
        patch(
            "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter",
            return_value=mock_search,
        ),
    ):
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    lg = logging.getLogger("mobeats_kb.x")
    assert lg.getEffectiveLevel() <= logging.INFO
    assert _has_handler_in_chain(lg)


# ---------------------------------------------------------------------------
# Requirement: configure-logging-invoked-at-api-module-level
# (gate de regresión I-LOG-1 — runtime real de la API, sin caplog)
#
# RELI-003 (corrección de review): este gate FALTABA. `design.md:123-130` exige
# las DOS formas para el sitio de la API y dice que la forma AST "es un
# complemento del orden, NUNCA un sustituto del gate del árbol", nombrando la
# forma runtime (`importlib.reload` de `api.main` con root reseteado) como "el
# gate real". Solo existía el test AST
# (`test_bootstrap_invocation.py::test_main_calls_configure_logging_before_
# configure_otel_at_module_level`), y ese test sobrevive a un refactor que rompe
# la semántica: alguien puede poner `main.py:98` detrás de una condición falsa
# en el deploy, moverla debajo de un `logger.info`, o envolverla en un
# `try/except` que se coma la excepción — el nodo `ast.Call` sigue presente, su
# `lineno` sigue precediendo a `configure_otel`, y sigue fuera de `lifespan`.
# La API embarca muda otra vez (se apagan `sources.py:510`, la única
# confirmación positiva de que un upload llegó a S3, y `:1152`/`:1175`, la mitad
# exitosa del rastro de auditoría del delete) con la suite en verde. Ese es
# exactamente el modo de falla RESIL-005 que este cambio existe para prevenir,
# sobre el composition root con el gate más débil.
#
# Los dos gates son complementarios y ninguno reemplaza al otro: el runtime no
# puede distinguir el ORDEN (ambas llamadas ocurren en el mismo import y el
# árbol resultante es idéntico), y el AST no puede distinguir el EFECTO.
# ---------------------------------------------------------------------------


def test_regression_gate_api_main_configures_logging_tree_at_import(
    reset_root_handlers: None,
) -> None:
    """Gate I-LOG-1 para la API: importar el composition root REAL (`api.main`)
    deja el árbol de logging configurado — nivel <= INFO y un handler en la
    cadena de ancestros.

    `caplog` está PROHIBIDO (I-LOG-1): adjunta su propio handler y sortea la
    configuración real del proceso, que es cómo RESIL-005 embarcó en verde con
    un log ausente en producción. Este test afirma sobre
    `logging.getLogger(...)` directamente.

    Mecánica: el fixture `reset_root_handlers` ya limpió handlers y bajó el
    nivel del root a WARNING, así que el árbol NO puede pasar el gate por
    contaminación de orden de tests. `_reset_log_configured_for_tests()` limpia
    el guard de idempotencia — sin eso `configure_logging` sería un no-op
    silencioso durante el reload y el test no probaría nada. `importlib.reload`
    vuelve a ejecutar el cuerpo del módulo, que es donde vive la llamada
    (`main.py:98`, a nivel de módulo, NO dentro de `lifespan`).

    `configure_logging` NO se mockea — es justamente lo que se está probando.
    Se mockea solo `configure_otel`, que corre inmediatamente después en el
    mismo import y arrastraría el SDK de OTel sin aportar nada al gate.
    """
    import importlib

    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests

    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    try:
        root.handlers.clear()
        root.setLevel(logging.WARNING)
        _reset_log_configured_for_tests()

        with patch("mobeats_kb.api.telemetry.configure_otel"):
            import mobeats_kb.api.main as main_mod

            importlib.reload(main_mod)

        lg = logging.getLogger("mobeats_kb.api.routers.sources")
        assert lg.getEffectiveLevel() <= logging.INFO, (
            "Importar api.main debe dejar el árbol de logging en <= INFO. "
            f"getEffectiveLevel()={lg.getEffectiveLevel()}. Si esto falla, los "
            "logger.info de la API (sources.py:510 confirmación de upload a S3, "
            ":1152/:1175 rastro de auditoría del delete) se descartan en producción."
        )
        assert _has_handler_in_chain(lg), (
            "Importar api.main debe dejar un handler en la cadena de ancestros. "
            "Sin handler los records caen en logging.lastResort, que solo emite "
            "WARNING y superior — la API embarca muda (RESIL-005)."
        )
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


# ---------------------------------------------------------------------------
# Requirement: configure-logging-invoked-at-worker-startup-before-adapters
# (log real emitido tras el arranque)
# ---------------------------------------------------------------------------


def test_worker_ingest_info_logs_are_emitted_after_startup(
    reset_root_handlers: None,
) -> None:
    """Tras `_worker_startup` real, un `logger.info` del namespace de ingesta llega
    a un handler capturable — no es descartado por `logging.lastResort`.
    """
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests

    _reset_log_configured_for_tests()

    async def fake_arq_create_pool(*args: object, **kwargs: object) -> AsyncMock:
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    with (
        patch("arq.create_pool", side_effect=fake_arq_create_pool),
        patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
        patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
        patch("mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter"),
        patch("mobeats_kb.infrastructure.adapters.embedding.ollama_adapter.OllamaEmbeddingAdapter"),
        patch(
            "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
        ),
    ):
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    captured: list[logging.LogRecord] = []

    class _CapturingHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record)

    root = logging.getLogger()
    capture_handler = _CapturingHandler()
    root.addHandler(capture_handler)
    try:
        ingest_logger = logging.getLogger("mobeats_kb.infrastructure.workers.ingest")
        ingest_logger.info("terminal confirmation log")
    finally:
        root.removeHandler(capture_handler)

    assert any(r.getMessage() == "terminal confirmation log" for r in captured)


# ---------------------------------------------------------------------------
# RESIL-002 (review de multi-domain-workspace-access): la frontera de auth
# efectiva tiene que ser OBSERVABLE
# ---------------------------------------------------------------------------


def test_api_main_emits_the_effective_workspace_domain_set_at_import(
    monkeypatch: pytest.MonkeyPatch,
    reset_root_handlers: None,
) -> None:
    """Importar `api.main` emite la lista de dominios de Workspace ya PARSEADA.

    RESIL-002: antes de `multi-domain-workspace-access`, `GOOGLE_WORKSPACE_HD`
    en el ConfigMap ERA la frontera efectiva y se confirmaba por inspección
    directa. Ahora la frontera es la tupla parseada, y la guarda de arranque
    se dispara SOLO con el conjunto vacío: cualquier valor mal formado pero no
    vacío —separado por espacios, una secuencia YAML, un typo en uno de dos
    dominios— arranca sano y rechaza logins con el motivo únicamente en el
    log. El typo es además un fallo PARCIAL: bloquea a la población de ESE
    dominio mientras la otra mitad sigue entrando, sin ninguna señal agregada.

    Y en dev no hay otra vía para leerlo: dev exporta TRAZAS a signoz-dev
    (`charts/mobeats-kb/values-dev.yaml`), pero no logs; el API server privado
    se alcanza solo por el túnel SSM, y el único job de logs read-only vuelca
    el worker, no el api.

    `caplog` está PROHIBIDO (I-LOG-1, docstring del módulo): adjunta su propio
    handler y sortea la configuración real del proceso. Este test instala un
    handler propio en el logger ROOT y afirma sobre lo que ese árbol real
    entrega — si `configure_logging` no dejara el root en <= INFO el record se
    descartaría antes de llegar a cualquier handler y este test fallaría, que
    es exactamente la propiedad que se quiere.
    """
    import importlib

    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests
    from mobeats_kb.api.settings import get_settings

    records: list[logging.LogRecord] = []

    class _Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    # El espacio después de la coma es deliberado: es como una persona escribe
    # una lista en YAML, y pinea que lo emitido es el valor PARSEADO.
    monkeypatch.setenv("OIDC_ISSUER", "https://accounts.google.com")
    monkeypatch.setenv("GOOGLE_WORKSPACE_HD", "tekiio.com.ar, tekiio.com")

    import mobeats_kb.api.main as main_mod

    root = logging.getLogger()
    collector = _Collector(level=logging.DEBUG)
    root.addHandler(collector)
    try:
        _reset_log_configured_for_tests()
        get_settings.cache_clear()

        with patch("mobeats_kb.api.telemetry.configure_otel"):
            importlib.reload(main_mod)

        messages = [record.getMessage() for record in records]
        matching = [message for message in messages if "tekiio.com.ar" in message]
        assert matching, (
            "importar api.main debe emitir la lista efectiva de dominios de "
            "Workspace: es la ÚNICA confirmación de que se parseó lo que el "
            f"operador quiso escribir. Records capturados: {messages!r}"
        )
        # `tekiio.com` es SUBSTRING de `tekiio.com.ar`, así que buscarlo tal
        # cual sería una aserción IMPLICADA por la de arriba — el mismo
        # defecto vacuo que el review encontró en `test_oidc_adapter.py`. Se
        # borra el dominio largo antes de buscar el corto.
        assert any("tekiio.com" in message.replace("tekiio.com.ar", "") for message in matching), (
            f"el log debe emitir la tupla COMPLETA, no solo el primer dominio: {matching!r}"
        )
        # Y tiene que ser el valor PARSEADO, no el string crudo del ConfigMap:
        # si se emitiera crudo, el log no distinguiría "se parseó bien" de "se
        # parseó en una sola entrada con un espacio adentro", que es el modo de
        # falla silencioso que este log existe para detectar.
        assert not any("tekiio.com.ar, tekiio.com" in message for message in matching), (
            f"el log debe emitir la tupla parseada, no el string crudo del ConfigMap: {matching!r}"
        )
    finally:
        root.removeHandler(collector)
        monkeypatch.undo()
        get_settings.cache_clear()
        # Devolver el módulo a su estado normal: el reload de arriba dejó
        # `main._settings` y `main.app` construidos con el env monkeypatcheado.
        with patch("mobeats_kb.api.telemetry.configure_otel"):
            importlib.reload(main_mod)


# ---------------------------------------------------------------------------
# Requirement: el-handler-de-stdout-coexiste-con-el-export-de-logs
# (asserts on ``logging.getLogger()`` itself, never ``caplog``)
# ---------------------------------------------------------------------------


def _configure_otel_for_coexistence(
    monkeypatch: pytest.MonkeyPatch, *, endpoint: str, log_exporter: object | None
) -> None:
    """Real ``configure_otel`` with the span exporter and auto-instrumentation stubbed.

    ``log_exporter=None`` keeps the REAL OTLP log exporter (pointed at ``endpoint``).
    """
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.settings import get_settings
    from tests.unit.observability.conftest import _reset_tracer_provider

    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", endpoint)
    get_settings.cache_clear()
    _reset_tracer_provider()

    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    with (
        patch.object(tel, "OTLPSpanExporter", return_value=InMemorySpanExporter()),
        patch.object(tel, "_install_auto_instrumentation"),
    ):
        if log_exporter is None:
            tel.configure_otel(app=None, service_name="mobeats-kb-worker")
        else:
            with patch.object(tel, "OTLPLogExporter", return_value=log_exporter):
                tel.configure_otel(app=None, service_name="mobeats-kb-worker")


@pytest.fixture()
def reset_otel_state() -> None:
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.logging_config import _reset_log_configured_for_tests
    from mobeats_kb.api.settings import get_settings
    from tests.unit.observability.conftest import _reset_tracer_provider

    _reset_log_configured_for_tests()
    tel._CONFIGURED = False
    yield
    tel._reset_otel_logs_for_tests()
    tel._CONFIGURED = False
    _reset_log_configured_for_tests()
    _reset_tracer_provider()
    get_settings.cache_clear()


def _stdout_handlers(root: logging.Logger) -> list[logging.Handler]:
    import sys

    return [
        h
        for h in root.handlers
        if isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stdout
    ]


def _otlp_handlers(root: logging.Logger) -> list[logging.Handler]:
    from opentelemetry.instrumentation.logging.handler import LoggingHandler

    return [h for h in root.handlers if isinstance(h, LoggingHandler)]


def test_stdout_and_otlp_log_handlers_coexist_without_duplicates(
    reset_root_handlers: None, reset_otel_state: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter

    from mobeats_kb.api.logging_config import configure_logging

    exporter = InMemoryLogRecordExporter()
    # Worker order (``_worker_startup``): logging first, then OTel; each twice.
    for _ in range(2):
        configure_logging(level="INFO")
        _configure_otel_for_coexistence(
            monkeypatch, endpoint="http://test-collector:4317", log_exporter=exporter
        )

    root = logging.getLogger()
    assert len(_stdout_handlers(root)) == 1
    assert len(_otlp_handlers(root)) == 1
    # Nothing else of ours on the root (pytest's own capture handlers aside).
    ours = [h for h in root.handlers if type(h).__module__ != "_pytest.logging"]
    assert len(ours) == 2


def test_stdout_still_receives_logs_when_otlp_export_fails(
    reset_root_handlers: None,
    reset_otel_state: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import socket

    from mobeats_kb.api.logging_config import configure_logging

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]

    configure_logging(level="INFO")
    _configure_otel_for_coexistence(
        monkeypatch, endpoint=f"http://127.0.0.1:{closed_port}", log_exporter=None
    )
    # Both handlers are live: the record goes through the failing OTLP path too.
    assert len(_otlp_handlers(logging.getLogger())) == 1

    logging.getLogger("mobeats_kb.infrastructure.workers.ingest").warning(
        "stdout survives a failed export"
    )

    out = capsys.readouterr().out
    assert "WARNING mobeats_kb.infrastructure.workers.ingest stdout survives a failed export" in out
