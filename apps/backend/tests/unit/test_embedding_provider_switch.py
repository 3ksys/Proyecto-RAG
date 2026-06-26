"""Tests del switch EMBEDDING_PROVIDER (B8) — settings + composition root (query path).

Cierra el gap de cobertura detectado por el audit pre-push: el adapter (BedrockEmbeddingAdapter)
tiene sus 22 tests, pero el WIRING — la rama "bedrock" de get_embedding_adapter() y las settings
nuevas — no estaba ejercitado por ninguna prueba. El worker (_worker_startup) se cubre aparte en
tests/unit/observability/test_bootstrap_invocation.py.

Espeja el patrón de test_settings_llm.py (test_settings_bedrock_defaults / get_llm_adapter bedrock).
NO toca AWS: el BedrockEmbeddingAdapter crea su cliente boto3 de forma lazy (en el primer invoke),
así que construirlo en el factory no resuelve credenciales ni hace red.
"""

from __future__ import annotations

import pytest


class TestEmbeddingSettings:
    """Las settings nuevas de B8 tienen defaults sensatos y son overridables por env."""

    def test_embedding_defaults(self) -> None:
        from mobeats_kb.api.settings import Settings

        s = Settings()
        # Default backward-compatible: Ollama local (B4), sin cambiar el comportamiento previo.
        assert s.embedding_provider == "ollama"
        # Default no vacío — el modelo Cohere en Bedrock para EMBEDDING_PROVIDER=bedrock.
        assert s.bedrock_embedding_model

    def test_embedding_provider_override_by_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
        monkeypatch.setenv("BEDROCK_EMBEDDING_MODEL", "cohere.embed-english-v3")
        from mobeats_kb.api.settings import Settings

        s = Settings()
        assert s.embedding_provider == "bedrock"
        assert s.bedrock_embedding_model == "cohere.embed-english-v3"


class TestGetEmbeddingAdapterSwitch:
    """get_embedding_adapter() ramifica por EMBEDDING_PROVIDER (composition root, query path)."""

    def test_ollama_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Sin EMBEDDING_PROVIDER (o =ollama) → OllamaEmbeddingAdapter (default B4)."""
        monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)

        from mobeats_kb.api import dependencies as deps
        from mobeats_kb.api import settings as sm
        from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
            OllamaEmbeddingAdapter,
        )

        sm.get_settings.cache_clear()
        deps.get_embedding_adapter.cache_clear()
        try:
            adapter = deps.get_embedding_adapter()
            assert isinstance(adapter, OllamaEmbeddingAdapter)
        finally:
            sm.get_settings.cache_clear()
            deps.get_embedding_adapter.cache_clear()

    def test_bedrock_when_provider_bedrock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """EMBEDDING_PROVIDER=bedrock → BedrockEmbeddingAdapter, sin requerir credenciales AWS.

        El constructor es lazy (no crea el cliente boto3 hasta el primer invoke), así que el
        factory devuelve el adapter sin tocar la cadena de credenciales — espejo de
        test_get_llm_adapter_bedrock_needs_no_key, pero sin necesidad de parchear el SDK.
        """
        monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
        monkeypatch.setenv("BEDROCK_REGION", "us-east-1")

        from mobeats_kb.api import dependencies as deps
        from mobeats_kb.api import settings as sm
        from mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter import (
            BedrockEmbeddingAdapter,
        )

        sm.get_settings.cache_clear()
        deps.get_embedding_adapter.cache_clear()
        try:
            adapter = deps.get_embedding_adapter()
            assert isinstance(adapter, BedrockEmbeddingAdapter)
        finally:
            sm.get_settings.cache_clear()
            deps.get_embedding_adapter.cache_clear()
