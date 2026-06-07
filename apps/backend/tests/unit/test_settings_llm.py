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
from pydantic import SecretStr, ValidationError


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


def test_settings_raises_if_anthropic_api_key_missing(monkeypatch):
    """settings falla si anthropic_api_key no esta configurada."""
    # Ensure the env var is NOT set
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    # Clear the lru_cache so we get a fresh Settings() call
    from mobeats_kb.api import settings as settings_module

    settings_module.get_settings.cache_clear()

    from mobeats_kb.api.settings import Settings

    with pytest.raises(ValidationError):
        Settings()

    # Cleanup: reset cache so other tests are not affected
    settings_module.get_settings.cache_clear()
