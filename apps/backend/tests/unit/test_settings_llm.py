"""Unit tests for LLM settings in api/settings.py — B5.1 (llm-generation).

Strict TDD RED cycle: tests written BEFORE the settings fields are added.
Covers:
  - anthropic_api_key as SecretStr (value hidden in str())
  - llm_model default "claude-sonnet-4-6"
  - llm_max_tokens default 2048
  - ValidationError if anthropic_api_key is missing
"""

from __future__ import annotations

import pytest
from pydantic import SecretStr


def test_settings_anthropic_api_key_is_secret_str():
    """settings expone anthropic_api_key como SecretStr."""
    # Import fresh (avoid lru_cache from another test affecting this)
    from mobeats_kb.api.settings import Settings

    s = Settings(
        anthropic_api_key="sk-real",
        llm_model="claude-sonnet-4-6",
        llm_max_tokens=2048,
    )
    assert isinstance(s.anthropic_api_key, SecretStr)
    assert s.anthropic_api_key.get_secret_value() == "sk-real"
    # Must NOT expose the raw value via str()
    assert "sk-real" not in str(s.anthropic_api_key)


def test_settings_llm_defaults():
    """settings usa defaults correctos para llm_model y llm_max_tokens."""
    from mobeats_kb.api.settings import Settings

    s = Settings(anthropic_api_key="sk-test")
    assert s.llm_model == "claude-sonnet-4-6"
    assert s.llm_max_tokens == 2048


def test_settings_anthropic_api_key_optional_defaults_none(monkeypatch):
    """anthropic_api_key es OPCIONAL (default None) — requerida solo con provider=claude.

    Contrato nuevo (provider switch): la app debe poder construir Settings sin una
    cuenta Anthropic cuando se usa LLM_PROVIDER=ollama.
    """
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from mobeats_kb.api import settings as settings_module

    settings_module.get_settings.cache_clear()

    from mobeats_kb.api.settings import Settings

    s = Settings()
    assert s.anthropic_api_key is None
    assert s.llm_provider == "claude"  # default provider

    settings_module.get_settings.cache_clear()


def test_get_llm_adapter_claude_requires_key(monkeypatch):
    """provider=claude sin ANTHROPIC_API_KEY → ValueError claro (no AttributeError)."""
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from mobeats_kb.api import dependencies as deps
    from mobeats_kb.api import settings as sm

    sm.get_settings.cache_clear()
    deps.get_llm_adapter.cache_clear()
    try:
        with pytest.raises(ValueError):
            deps.get_llm_adapter()
    finally:
        sm.get_settings.cache_clear()
        deps.get_llm_adapter.cache_clear()


def test_get_llm_adapter_ollama_needs_no_key(monkeypatch):
    """provider=ollama → OllamaLLMAdapter sin requerir ANTHROPIC_API_KEY."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from mobeats_kb.api import dependencies as deps
    from mobeats_kb.api import settings as sm
    from mobeats_kb.infrastructure.adapters.llm.ollama_llm_adapter import OllamaLLMAdapter

    sm.get_settings.cache_clear()
    deps.get_llm_adapter.cache_clear()
    try:
        adapter = deps.get_llm_adapter()
        assert isinstance(adapter, OllamaLLMAdapter)
    finally:
        sm.get_settings.cache_clear()
        deps.get_llm_adapter.cache_clear()


def test_settings_bedrock_defaults():
    """settings expone bedrock_region y bedrock_model_id con defaults sensatos (B8)."""
    from mobeats_kb.api.settings import Settings

    s = Settings()
    assert s.bedrock_region == "us-east-1"
    # default no vacío — overridable por BEDROCK_MODEL_ID según los modelos habilitados.
    assert s.bedrock_model_id


def test_get_llm_adapter_bedrock_needs_no_key(monkeypatch):
    """provider=bedrock → BedrockAdapter sin requerir ANTHROPIC_API_KEY (auth IAM/IRSA)."""
    from unittest.mock import patch

    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")

    from mobeats_kb.api import dependencies as deps
    from mobeats_kb.api import settings as sm
    from mobeats_kb.infrastructure.adapters.llm.bedrock_adapter import BedrockAdapter

    sm.get_settings.cache_clear()
    deps.get_llm_adapter.cache_clear()
    try:
        # Patch el cliente del SDK para no tocar la cadena de credenciales AWS en el test.
        with patch(
            "mobeats_kb.infrastructure.adapters.llm.bedrock_adapter.AsyncAnthropicBedrock"
        ):
            adapter = deps.get_llm_adapter()
        assert isinstance(adapter, BedrockAdapter)
    finally:
        sm.get_settings.cache_clear()
        deps.get_llm_adapter.cache_clear()
