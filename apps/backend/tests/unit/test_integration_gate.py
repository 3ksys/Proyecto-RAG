"""Unit tests for the integration-coverage gate helpers.

Context: `tests/integration/**` fixtures call `pytest.skip()` when Docker is
unavailable. That is convenient locally (Windows/Docker Desktop) but in CI it
turns "no infrastructure" into a GREEN pipeline: ~23 integration modules are
collected, skipped, and the gate reports success without having exercised RLS,
pgvector, the ARQ queue or the JWT blacklist.

These helpers make that state (a) always VISIBLE in the terminal summary and
(b) a HARD FAILURE when `KB_REQUIRE_INTEGRATION` is enabled, so a CI job that
is supposed to run the integration suite cannot silently stop running it.
"""

from __future__ import annotations

from tests.support.integration_gate import (
    format_skip_summary,
    integration_gate_failure,
    is_gate_exempt,
    is_integration_node,
    strict_integration_enabled,
)

# =============================================================================
# strict_integration_enabled — env parsing
# =============================================================================


def test_strict_disabled_when_env_var_absent() -> None:
    """Absent flag → OFF, so the default local/CI behaviour is unchanged."""
    assert strict_integration_enabled({}) is False


def test_strict_disabled_when_env_var_empty_or_falsy() -> None:
    """Explicit falsy values keep the gate OFF."""
    for value in ("", "   ", "0", "false", "FALSE", "no", "off"):
        assert strict_integration_enabled({"KB_REQUIRE_INTEGRATION": value}) is False, value


def test_strict_enabled_for_truthy_values_case_insensitive() -> None:
    """`1`, `true`, `yes`, `on` enable the gate regardless of case/whitespace."""
    for value in ("1", "true", "TRUE", "True", "yes", "on", "  1  "):
        assert strict_integration_enabled({"KB_REQUIRE_INTEGRATION": value}) is True, value


# =============================================================================
# integration_gate_failure — the hard gate
# =============================================================================


def test_no_failure_when_gate_is_disabled_even_with_skips() -> None:
    """OFF is a no-op: skipped integration tests must NOT fail the session."""
    assert (
        integration_gate_failure(strict=False, skipped=["tests/integration/test_a.py::t"]) is None
    )


def test_no_failure_when_gate_is_enabled_and_nothing_skipped() -> None:
    """ON + everything ran → success."""
    assert integration_gate_failure(strict=True, skipped=[]) is None


def test_failure_when_gate_is_enabled_and_something_skipped() -> None:
    """ON + any skip → a failure message (this is the false-green killer)."""
    message = integration_gate_failure(
        strict=True,
        skipped=["tests/integration/test_rls_multitenancy.py::test_rls"],
    )
    assert message is not None
    assert "KB_REQUIRE_INTEGRATION" in message
    assert "tests/integration/test_rls_multitenancy.py::test_rls" in message


def test_failure_message_reports_the_skipped_count() -> None:
    """The message states how many integration tests did not run."""
    message = integration_gate_failure(
        strict=True,
        skipped=["tests/integration/test_a.py::t1", "tests/integration/test_b.py::t2"],
    )
    assert message is not None
    assert "2" in message


def test_failure_message_dedupes_node_ids() -> None:
    """A node id reported twice (setup + teardown) is listed once and counted once."""
    message = integration_gate_failure(
        strict=True,
        skipped=["tests/integration/test_a.py::t1", "tests/integration/test_a.py::t1"],
    )
    assert message is not None
    assert message.count("tests/integration/test_a.py::t1") == 1
    assert "1 " in message


# =============================================================================
# is_integration_node — which reports the gate counts
# =============================================================================


def test_node_is_integration_when_marked() -> None:
    """The `integration` marker is the primary selector (declared in pyproject)."""
    assert is_integration_node("tests/unit/test_retrieval_port.py::t", ["integration"]) is True


def test_node_is_integration_when_under_the_integration_path() -> None:
    """Path is a safety net for a module that forgot the marker."""
    assert is_integration_node("tests/integration/test_a.py::t", []) is True


def test_node_is_integration_for_nested_integration_packages() -> None:
    """Nested packages (e.g. observability/) must also count."""
    assert is_integration_node("tests/integration/observability/test_e2e.py::t", []) is True


def test_plain_unit_node_is_not_integration() -> None:
    """An unmarked unit test must never be counted by the gate."""
    assert is_integration_node("tests/unit/test_rbac_service.py::t", ["unit"]) is False


# =============================================================================
# is_gate_exempt — tests that physically cannot run without a Docker daemon
# =============================================================================


def test_dedicated_cluster_test_is_exempt() -> None:
    """Some tests need a whole CLUSTER, not just a database.

    `test_preexisting_role_with_bypassrls_is_corrected_by_migration` pre-creates the
    cluster-wide `mobeats_app` role BEFORE running the migration. On a shared CI
    service that role already exists, so the test's premise cannot hold — it must
    stay on testcontainers and therefore must NOT fail the strict gate when skipped.
    """
    assert is_gate_exempt(["integration", "requires_docker_cluster"]) is True


def test_ordinary_integration_test_is_not_exempt() -> None:
    """Exemption is opt-in and explicit — never the default."""
    assert is_gate_exempt(["integration"]) is False


def test_author_declared_skip_is_exempt() -> None:
    """A test the AUTHOR parked with @pytest.mark.skip is a deliberate exclusion.

    The gate exists to catch ENVIRONMENT-driven skips (a fixture giving up because
    Docker is missing). An author-declared skip is visible in the diff and in review
    — e.g. `test_opensearch_span_appears_for_lexical_search`, permanently parked
    because opensearch-py has no OTel auto-instrumentor on PyPI. Counting it would
    make the gate impossible to turn on for a reason no infrastructure can fix.
    """
    assert is_gate_exempt(["integration", "skip"]) is True


def test_author_declared_conditional_skip_is_exempt() -> None:
    """@pytest.mark.skipif is equally deliberate."""
    assert is_gate_exempt(["integration", "skipif"]) is True


def test_exempt_node_is_not_counted_by_the_gate() -> None:
    """The two selectors compose: exempt nodes stay out of the skip accounting."""
    node = "tests/integration/test_rls_multitenancy.py::test_preexisting_role"
    keywords = ["integration", "requires_docker_cluster"]
    assert is_integration_node(node, keywords) is True
    assert is_gate_exempt(keywords) is True


# =============================================================================
# format_skip_summary — always-on visibility (never fails the build)
# =============================================================================


def test_skip_summary_is_none_when_nothing_skipped() -> None:
    """No skips → nothing to warn about."""
    assert format_skip_summary([]) is None


def test_skip_summary_warns_with_count_when_something_skipped() -> None:
    """Skips are surfaced in the summary even when the gate is OFF."""
    summary = format_skip_summary(
        ["tests/integration/test_a.py::t1", "tests/integration/test_b.py::t2"]
    )
    assert summary is not None
    assert "2" in summary
    assert "integration" in summary.lower()


def test_skip_summary_dedupes_node_ids_in_the_count() -> None:
    """Duplicate reports for one test must not inflate the count."""
    summary = format_skip_summary(
        ["tests/integration/test_a.py::t1", "tests/integration/test_a.py::t1"]
    )
    assert summary is not None
    assert "1 " in summary
