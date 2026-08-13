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
