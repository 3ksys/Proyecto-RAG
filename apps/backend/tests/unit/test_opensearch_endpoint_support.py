"""Unit tests for the OpenSearch test-endpoint helpers.

Fourth and last service migrated to dual-mode — see
tests/support/postgres_endpoint.py for the why.

WHY THE GUARD MATTERS MORE HERE
-------------------------------
``test_embedding_pipeline.py`` indexes into ``mobeats-kb-chunks`` — the PRODUCTION
index name, not a test-suffixed one. ``test_opensearch_adapter.py`` derives its own
``mobeats-kb-chunks-test-*`` names. So every index the suite touches shares the
``mobeats-kb-chunks`` prefix, and that prefix is exactly what a real cluster would
hold. Pointing ``KB_TEST_OPENSEARCH_URL`` at a real cluster and letting the fixture
clean up by prefix would delete production indices.

Hence fail-closed: refuse if ANY index matching the prefix already exists, unless
explicitly overridden. A fresh CI service has none.
"""

from __future__ import annotations

from tests.support.opensearch_endpoint import (
    TEST_INDEX_PREFIX,
    external_opensearch_config,
    index_refusal,
)

# =============================================================================
# external_opensearch_config — activation + defaults
# =============================================================================


def test_external_mode_is_off_without_url() -> None:
    """No URL → None → keep using testcontainers (local default)."""
    assert external_opensearch_config({}) is None


def test_external_mode_is_off_when_url_is_blank() -> None:
    """A blank URL must not half-activate external mode."""
    assert external_opensearch_config({"KB_TEST_OPENSEARCH_URL": "  "}) is None


def test_external_mode_activates_on_url() -> None:
    config = external_opensearch_config({"KB_TEST_OPENSEARCH_URL": " http://localhost:9200 "})
    assert config is not None
    assert config.url == "http://localhost:9200"
    assert config.allow_existing is False


def test_external_mode_reads_the_override() -> None:
    config = external_opensearch_config(
        {
            "KB_TEST_OPENSEARCH_URL": "http://os:9200",
            "KB_TEST_OPENSEARCH_ALLOW_EXISTING_INDICES": "on",
        }
    )
    assert config is not None
    assert config.allow_existing is True


def test_trailing_slash_is_stripped_from_the_url() -> None:
    """The adapter concatenates paths onto this base; a trailing slash yields '//'."""
    config = external_opensearch_config({"KB_TEST_OPENSEARCH_URL": "http://os:9200/"})
    assert config is not None
    assert config.url == "http://os:9200"


# =============================================================================
# index_refusal — the fail-closed guard
# =============================================================================


def test_no_existing_indices_is_safe() -> None:
    """A fresh CI service holds nothing matching the prefix."""
    assert index_refusal(existing=[], allow_existing=False) is None


def test_existing_indices_are_refused_by_default() -> None:
    """This is the guard: the prefix overlaps the PRODUCTION index name."""
    refusal = index_refusal(
        existing=["mobeats-kb-chunks", "mobeats-kb-chunks-test-mapping"],
        allow_existing=False,
    )
    assert refusal is not None
    assert "mobeats-kb-chunks" in refusal
    assert "KB_TEST_OPENSEARCH_ALLOW_EXISTING_INDICES" in refusal


def test_refusal_lists_what_it_found() -> None:
    """The operator must see exactly which indices blocked the run."""
    refusal = index_refusal(existing=["mobeats-kb-chunks-test-mapping"], allow_existing=False)
    assert refusal is not None
    assert "mobeats-kb-chunks-test-mapping" in refusal


def test_existing_indices_are_allowed_with_the_override() -> None:
    """Opt-in for leftovers from a crashed run."""
    assert index_refusal(existing=["mobeats-kb-chunks"], allow_existing=True) is None


def test_prefix_is_the_production_index_name() -> None:
    """Documented on purpose: this is why the guard cannot be relaxed."""
    assert TEST_INDEX_PREFIX == "mobeats-kb-chunks"
