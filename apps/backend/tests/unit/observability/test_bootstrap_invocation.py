"""Tests RED → GREEN para la invocación de configure_otel en main.py y worker_settings.py
(tareas 1.8/1.9), y para el orden de invocación de configure_logging antes de
configure_otel en ambos composition roots (Fase 1, tareas 1.10/1.13).

Spec: otel-bootstrap requirements configure-otel-invocado-en-api-main-antes-de-routers,
      configure-otel-invocado-en-worker-startup-antes-de-adapters
      logging-bootstrap requirements configure-logging-invoked-at-api-module-level,
      configure-logging-invoked-at-worker-startup-before-adapters
"""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helper: ruta a los módulos de producción
# ---------------------------------------------------------------------------

# tests/unit/observability/ → tests/unit/ → tests/ → backend/ (root)
_BACKEND_ROOT = Path(__file__).parent.parent.parent.parent
_BACKEND_SRC = _BACKEND_ROOT / "src" / "mobeats_kb"
_MAIN_PY = _BACKEND_SRC / "api" / "main.py"
_WORKER_SETTINGS_PY = _BACKEND_SRC / "infrastructure" / "adapters" / "queue" / "worker_settings.py"


# ---------------------------------------------------------------------------
# Test 1: main.py importa configure_otel desde api.telemetry (AST-walk)
# ---------------------------------------------------------------------------


def test_main_imports_configure_otel_from_telemetry() -> None:
    """main.py contiene `from mobeats_kb.api.telemetry import configure_otel`."""
    source = _MAIN_PY.read_text(encoding="utf-8")
    tree = ast.parse(source)

    found = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [alias.name for alias in node.names]
            if "mobeats_kb.api.telemetry" in module and "configure_otel" in names:
                found = True
                break
    assert found, "main.py debe tener `from mobeats_kb.api.telemetry import configure_otel`"


# ---------------------------------------------------------------------------
# Test 2: orden de llamadas en main.py
# ---------------------------------------------------------------------------


def test_main_calls_configure_otel_in_correct_order() -> None:
    """configure_otel(app) se llama después de CORS y antes de register_exception_handlers."""
    source = _MAIN_PY.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Recolectar llamadas a funciones y sus líneas
    calls_found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            # configure_otel(app)
            if isinstance(node.func, ast.Name) and node.func.id == "configure_otel":
                calls_found.append((node.lineno, "configure_otel"))
            # add_middleware(CORSMiddleware, ...)
            if isinstance(node.func, ast.Attribute) and node.func.attr == "add_middleware":
                calls_found.append((node.lineno, "add_middleware"))
            # register_exception_handlers(app)
            if isinstance(node.func, ast.Name) and node.func.id == "register_exception_handlers":
                calls_found.append((node.lineno, "register_exception_handlers"))

    lines = {name: lineno for lineno, name in calls_found}

    assert "configure_otel" in lines, "configure_otel no encontrado en main.py"
    assert "add_middleware" in lines, "add_middleware (CORS) no encontrado en main.py"
    assert "register_exception_handlers" in lines, (
        "register_exception_handlers no encontrado en main.py"
    )

    assert lines["add_middleware"] < lines["configure_otel"], (
        "configure_otel debe ir DESPUÉS de add_middleware(CORS)"
    )
    assert lines["configure_otel"] < lines["register_exception_handlers"], (
        "configure_otel debe ir ANTES de register_exception_handlers"
    )


# ---------------------------------------------------------------------------
# Test 3: worker_settings.py llama configure_otel primero en _worker_startup
# ---------------------------------------------------------------------------


def test_worker_startup_calls_configure_otel_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_worker_startup llama configure_otel(app=None, service_name='mobeats-kb-worker') primero."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    call_order: list[str] = []

    def fake_configure_otel(app=None, *, service_name=None, instrument_redis=True):
        call_order.append("configure_otel")

    async def fake_arq_create_pool(*args, **kwargs):
        call_order.append("arq_create_pool")
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    mock_sessionmaker = MagicMock()
    mock_storage = MagicMock()
    mock_token_counter = MagicMock()
    mock_embedding = MagicMock()
    mock_search = MagicMock()

    with (
        patch(
            "mobeats_kb.api.telemetry.configure_otel",
            side_effect=fake_configure_otel,
        ),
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
        import asyncio

        # Reload to pick up fresh imports with mocked configure_otel
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    assert "configure_otel" in call_order, "configure_otel no fue llamado en _worker_startup"
    assert call_order[0] == "configure_otel", (
        f"configure_otel debe ser la PRIMERA llamada, pero fue: {call_order}"
    )


def test_worker_startup_passes_worker_service_name_to_configure_otel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_worker_startup pasa service_name='mobeats-kb-worker' a configure_otel."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    captured_calls: list[dict] = []

    def fake_configure_otel(app=None, *, service_name=None, instrument_redis=True):
        captured_calls.append({"app": app, "service_name": service_name})

    async def fake_arq_create_pool(*args, **kwargs):
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    with (
        patch(
            "mobeats_kb.api.telemetry.configure_otel",
            side_effect=fake_configure_otel,
        ),
        patch("arq.create_pool", side_effect=fake_arq_create_pool),
        patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
        patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
        patch("mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter"),
        patch("mobeats_kb.infrastructure.adapters.embedding.ollama_adapter.OllamaEmbeddingAdapter"),
        patch(
            "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
        ),
    ):
        import asyncio
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    assert len(captured_calls) >= 1
    first_call = captured_calls[0]
    assert first_call["app"] is None
    assert first_call["service_name"] == "mobeats-kb-worker"


def test_worker_startup_does_not_instrument_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El worker NO instala ``RedisInstrumentor``; el resto de los instrumentors, sí.

    arq consulta Redis en su loop de polling aunque no haya ningún job, y ese
    polling corre FUERA de cualquier span de job: con Redis instrumentado, cada
    consulta es una traza raíz de un solo span, del orden de dos por segundo por
    worker ocioso, hacia el SigNoz compartido. Los spans ``arq.job.*`` de
    ``_make_job_wrapper`` no dependen de este instrumentor y siguen saliendo.

    Corre el ``configure_otel`` REAL (con OTel encendido): un fake del bootstrap
    no podría ver qué instrumentors se instalan.
    """
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.settings import get_settings

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://test-collector:4317")
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    tel._CONFIGURED = False

    async def fake_arq_create_pool(*args, **kwargs):
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    try:
        with (
            patch("mobeats_kb.api.telemetry.trace"),
            patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
            patch("mobeats_kb.api.telemetry.BatchSpanProcessor"),
            patch("mobeats_kb.infrastructure.persistence.postgres.session.get_engine"),
            patch(
                "mobeats_kb.infrastructure.persistence.postgres.identity_session"
                ".get_identity_engine"
            ),
            patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor") as mock_sql,
            patch("opentelemetry.instrumentation.redis.RedisInstrumentor") as mock_redis,
            patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor") as mock_httpx,
            patch(
                "opentelemetry.instrumentation.aiohttp_client.AioHttpClientInstrumentor"
            ) as mock_aiohttp,
            patch("arq.create_pool", side_effect=fake_arq_create_pool),
            patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
            patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
            patch("mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter"),
            patch(
                "mobeats_kb.infrastructure.adapters.embedding.ollama_adapter.OllamaEmbeddingAdapter"
            ),
            patch(
                "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
            ),
        ):
            import asyncio

            from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

            asyncio.run(ws_mod._worker_startup({}))
    finally:
        tel._CONFIGURED = False
        get_settings.cache_clear()

    mock_redis.return_value.instrument.assert_not_called()
    # Triangulación: el bootstrap SÍ corrió e instaló el resto.
    assert mock_sql.return_value.instrument.call_count == 2
    mock_httpx.return_value.instrument.assert_called_once()
    mock_aiohttp.return_value.instrument.assert_called_once()


# ---------------------------------------------------------------------------
# Test 5: _worker_startup ramifica el embedding_port por EMBEDDING_PROVIDER (B8)
# ---------------------------------------------------------------------------


def test_worker_startup_uses_bedrock_embedding_when_provider_bedrock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_worker_startup con EMBEDDING_PROVIDER=bedrock cablea un BedrockEmbeddingAdapter (B8).

    Cubre la rama bedrock del switch en el worker (import lazy de boto3 + construccion). Los
    otros tests de _worker_startup parchean OllamaEmbeddingAdapter, asi que solo ejercitan la
    rama else (Ollama). Aca NO parcheamos BedrockEmbeddingAdapter: su cliente boto3 es lazy, asi
    que construirlo no toca AWS, y asertamos el adapter real en ctx['embedding_port'].
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    async def fake_arq_create_pool(*args, **kwargs):
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    from mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter import (
        BedrockEmbeddingAdapter,
    )

    ctx: dict = {}
    with (
        patch("mobeats_kb.api.telemetry.configure_otel"),
        patch("arq.create_pool", side_effect=fake_arq_create_pool),
        patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
        patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
        patch("mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter"),
        patch(
            "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
        ),
    ):
        import asyncio
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup(ctx))

    assert isinstance(ctx["embedding_port"], BedrockEmbeddingAdapter), (
        "EMBEDDING_PROVIDER=bedrock debe cablear BedrockEmbeddingAdapter en el worker, "
        f"got {type(ctx['embedding_port']).__name__}"
    )
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# RELI-004 (review correction, sources-debt-paydown C2): the single
# production line wiring KB_BGE_TOKENIZER_PATH into BgeTokenCounter
# (worker_settings.py) had ZERO automated coverage — the existing tests
# patch BgeTokenCounter by class WITHOUT asserting constructor args, so a
# regression that stopped passing the env var through (or reverted to a
# hardcoded default) would go undetected. These tests assert the actual
# value passed to the constructor.
# ---------------------------------------------------------------------------


def test_worker_startup_passes_kb_bge_tokenizer_path_env_var_to_bge_token_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """KB_BGE_TOKENIZER_PATH, when set, MUST reach BgeTokenCounter's constructor
    verbatim — this is the property the production image's zero-outbound-network
    guarantee (C2/D9) depends on end to end.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    monkeypatch.setenv("KB_BGE_TOKENIZER_PATH", "/opt/tokenizers/bge-m3/tokenizer.json")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    async def fake_arq_create_pool(*args, **kwargs):
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    mock_bge_class = MagicMock()

    with (
        patch("mobeats_kb.api.telemetry.configure_otel"),
        patch("arq.create_pool", side_effect=fake_arq_create_pool),
        patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
        patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
        patch(
            "mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter",
            mock_bge_class,
        ),
        patch("mobeats_kb.infrastructure.adapters.embedding.ollama_adapter.OllamaEmbeddingAdapter"),
        patch(
            "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
        ),
    ):
        import asyncio
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    mock_bge_class.assert_called_once_with("/opt/tokenizers/bge-m3/tokenizer.json")
    get_settings.cache_clear()


def test_worker_startup_falls_back_to_hub_id_default_when_kb_bge_tokenizer_path_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unset KB_BGE_TOKENIZER_PATH (local dev/tests) MUST fall back to the
    unchanged hub-id default "BAAI/bge-m3" — regression gate for the dev/test
    path C2 deliberately left untouched.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    monkeypatch.delenv("KB_BGE_TOKENIZER_PATH", raising=False)
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    async def fake_arq_create_pool(*args, **kwargs):
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    mock_bge_class = MagicMock()

    with (
        patch("mobeats_kb.api.telemetry.configure_otel"),
        patch("arq.create_pool", side_effect=fake_arq_create_pool),
        patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
        patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
        patch(
            "mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter",
            mock_bge_class,
        ),
        patch("mobeats_kb.infrastructure.adapters.embedding.ollama_adapter.OllamaEmbeddingAdapter"),
        patch(
            "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
        ),
    ):
        import asyncio
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    mock_bge_class.assert_called_once_with("BAAI/bge-m3")
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Fase 1 (logging-bootstrap): configure_logging ANTES de configure_otel,
# a nivel de módulo, en ambos composition roots — nunca dentro de lifespan.
# ---------------------------------------------------------------------------


def test_main_calls_configure_logging_before_configure_otel_at_module_level() -> None:
    """main.py llama configure_logging ANTES de configure_otel, ambas a nivel de módulo.

    AST-walk (mismo patrón que test_main_calls_configure_otel_in_correct_order):
    el runtime no puede distinguir el orden porque ambas llamadas ocurren en el
    mismo import — hace falta un test de orden textual/AST (design D4).
    """
    source = _MAIN_PY.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Detectar si una llamada está anidada dentro de la función `lifespan`.
    lifespan_line_ranges: list[tuple[int, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "lifespan":
            end_line = node.end_lineno or node.lineno
            lifespan_line_ranges.append((node.lineno, end_line))

    def _inside_lifespan(lineno: int) -> bool:
        return any(start <= lineno <= end for start, end in lifespan_line_ranges)

    calls_found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "configure_logging":
                calls_found.append((node.lineno, "configure_logging"))
            if isinstance(node.func, ast.Name) and node.func.id == "configure_otel":
                calls_found.append((node.lineno, "configure_otel"))

    lines = {name: lineno for lineno, name in calls_found}

    assert "configure_logging" in lines, "configure_logging no encontrado en main.py"
    assert "configure_otel" in lines, "configure_otel no encontrado en main.py"
    assert lines["configure_logging"] < lines["configure_otel"], (
        "configure_logging debe ir ANTES de configure_otel en main.py"
    )
    assert not _inside_lifespan(lines["configure_logging"]), (
        "configure_logging NO debe invocarse dentro de lifespan"
    )
    assert not _inside_lifespan(lines["configure_otel"]), (
        "configure_otel NO debe invocarse dentro de lifespan"
    )


def test_worker_startup_calls_configure_logging_before_configure_otel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_worker_startup llama configure_logging ANTES que configure_otel, y ambas
    antes de construir cualquier adapter."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    call_order: list[str] = []

    def fake_configure_logging(level=None):
        call_order.append("configure_logging")

    def fake_configure_otel(app=None, *, service_name=None, instrument_redis=True):
        call_order.append("configure_otel")

    async def fake_arq_create_pool(*args, **kwargs):
        call_order.append("arq_create_pool")
        m = AsyncMock()
        m.aclose = AsyncMock()
        return m

    mock_sessionmaker = MagicMock()
    mock_storage = MagicMock()
    mock_token_counter = MagicMock()
    mock_embedding = MagicMock()
    mock_search = MagicMock()

    with (
        patch(
            "mobeats_kb.api.logging_config.configure_logging",
            side_effect=fake_configure_logging,
        ),
        patch(
            "mobeats_kb.api.telemetry.configure_otel",
            side_effect=fake_configure_otel,
        ),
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
        import asyncio
        import importlib

        from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

        importlib.reload(ws_mod)
        asyncio.run(ws_mod._worker_startup({}))

    assert "configure_logging" in call_order, "configure_logging no fue llamado en _worker_startup"
    assert "configure_otel" in call_order, "configure_otel no fue llamado en _worker_startup"
    assert call_order.index("configure_logging") < call_order.index("configure_otel"), (
        f"configure_logging debe ir ANTES de configure_otel, pero fue: {call_order}"
    )
    assert call_order[0] == "configure_logging", (
        f"configure_logging debe ser la PRIMERA llamada, pero fue: {call_order}"
    )
    get_settings.cache_clear()
