"""Unit tests for B4 settings keys (RED before adding keys to settings.py).

Tests cover:
  - ollama_base_url: default http://mobeats-kb-ollama:11434 + from env
  - embedding_model: default bge-m3 + from env
  - ollama_timeout_seconds: default 30
  - opensearch_url: default http://opensearch-master:9200 + from env

All tests are pure unit tests — no infra, no testcontainers.
Pattern: instanciate Settings() directly with field overrides (bypasses env vars for isolation),
or patch env vars + cache_clear() for env-based tests.

Traza: tasks.md §Fase 1 (1.1 RED, 1.2 GREEN), spec ollama-helm-deploy §settings-ollama-keys,
design §8 (settings + ConfigMap).
"""

from __future__ import annotations

import os

import pytest

from mobeats_kb.api.settings import Settings, get_settings


class TestOllamaBaseUrl:
    def test_ollama_base_url_default_in_cluster(self) -> None:
        """Default apunta al Service in-cluster mobeats-kb-ollama:11434 (design §8)."""
        s = Settings()
        assert s.ollama_base_url == "http://mobeats-kb-ollama:11434"

    def test_ollama_base_url_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """OLLAMA_BASE_URL env var overrides the default (spec §settings-ollama-keys)."""
        monkeypatch.setenv("OLLAMA_BASE_URL", "http://custom-ollama:11434")
        get_settings.cache_clear()
        try:
            s = Settings()
            assert s.ollama_base_url == "http://custom-ollama:11434"
        finally:
            get_settings.cache_clear()


class TestEmbeddingModel:
    def test_embedding_model_default_bge_m3(self) -> None:
        """Default model is bge-m3 (D1 / design §8)."""
        s = Settings()
        assert s.embedding_model == "bge-m3"

    def test_embedding_model_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """EMBEDDING_MODEL env var overrides the default."""
        monkeypatch.setenv("EMBEDDING_MODEL", "bge-large")
        get_settings.cache_clear()
        try:
            s = Settings()
            assert s.embedding_model == "bge-large"
        finally:
            get_settings.cache_clear()


class TestOllamaTimeoutSeconds:
    def test_ollama_timeout_seconds_default_30(self) -> None:
        """Default timeout is 30 seconds (D7 / design §8)."""
        s = Settings()
        assert s.ollama_timeout_seconds == 30

    def test_ollama_timeout_seconds_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """OLLAMA_TIMEOUT_SECONDS env var overrides the default."""
        monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "60")
        get_settings.cache_clear()
        try:
            s = Settings()
            assert s.ollama_timeout_seconds == 60
        finally:
            get_settings.cache_clear()


class TestOpenSearchUrl:
    def test_opensearch_url_default(self) -> None:
        """Default apunta al Service in-cluster opensearch-master:9200 (design §8)."""
        s = Settings()
        assert s.opensearch_url == "http://opensearch-master:9200"

    def test_opensearch_url_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """OPENSEARCH_URL env var overrides the default."""
        monkeypatch.setenv("OPENSEARCH_URL", "http://my-opensearch:9200")
        get_settings.cache_clear()
        try:
            s = Settings()
            assert s.opensearch_url == "http://my-opensearch:9200"
        finally:
            get_settings.cache_clear()
