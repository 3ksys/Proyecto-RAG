"""Unit tests for the Postgres test-endpoint helpers.

These back the migration of the integration fixtures away from "always spawn a
testcontainer" towards "use an externally provided Postgres when one is offered".

WHY: the CI runner uses the Kubernetes executor (ADR-010), which has no Docker
daemon by design, so testcontainers cannot start anything there. A GitLab
`services:` container CAN be attached to the job pod without privileges — but
then the suite must be able to talk to a Postgres it did not start.

Isolation constraint: the container fixtures are `scope="module"` and each one
gets a pristine database. A single shared service does NOT, so external mode
provisions one throwaway database per module. That is safe because the RLS
migration creates the cluster-wide `mobeats_app` role idempotently
(`IF NOT EXISTS (SELECT 1 FROM pg_roles ...)`).
"""

from __future__ import annotations

import pytest

from tests.support import postgres_endpoint as postgres_endpoint_module
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    external_postgres_config,
    run_alembic_upgrade,
    unique_test_db_name,
)

# =============================================================================
# external_postgres_config — activation + defaults
# =============================================================================


def test_external_mode_is_off_when_host_is_absent() -> None:
    """No host → None → the fixtures keep using testcontainers (local default)."""
    assert external_postgres_config({}) is None


def test_external_mode_is_off_when_host_is_blank() -> None:
    """A blank host must not half-activate external mode."""
    assert external_postgres_config({"KB_TEST_POSTGRES_HOST": "   "}) is None


def test_external_mode_activates_on_host_with_sane_defaults() -> None:
    """Host alone is enough; port/credentials default to the values every fixture uses."""
    config = external_postgres_config({"KB_TEST_POSTGRES_HOST": "localhost"})
    assert config is not None
    assert config.host == "localhost"
    assert config.port == 5432
    assert config.admin_user == "postgres"
    assert config.admin_password == "postgres"


def test_external_mode_reads_port_and_admin_credentials() -> None:
    """All four knobs are overridable."""
    config = external_postgres_config(
        {
            "KB_TEST_POSTGRES_HOST": "db.internal",
            "KB_TEST_POSTGRES_PORT": "15432",
            "KB_TEST_POSTGRES_ADMIN_USER": "root",
            "KB_TEST_POSTGRES_ADMIN_PASSWORD": "s3cret",
        }
    )
    assert config is not None
    assert (config.host, config.port) == ("db.internal", 15432)
    assert (config.admin_user, config.admin_password) == ("root", "s3cret")


def test_external_mode_trims_surrounding_whitespace() -> None:
    """Env vars pasted into CI settings often carry stray whitespace."""
    config = external_postgres_config(
        {"KB_TEST_POSTGRES_HOST": "  localhost  ", "KB_TEST_POSTGRES_PORT": " 5433 "}
    )
    assert config is not None
    assert (config.host, config.port) == ("localhost", 5433)


def test_non_numeric_port_fails_loudly() -> None:
    """A typo'd port must NOT silently fall back to 5432 and connect somewhere else."""
    with pytest.raises(ValueError, match="KB_TEST_POSTGRES_PORT"):
        external_postgres_config(
            {"KB_TEST_POSTGRES_HOST": "localhost", "KB_TEST_POSTGRES_PORT": "not-a-port"}
        )


def test_out_of_range_port_fails_loudly() -> None:
    """Ports outside 1..65535 are a configuration error, not a default."""
    with pytest.raises(ValueError, match="KB_TEST_POSTGRES_PORT"):
        external_postgres_config(
            {"KB_TEST_POSTGRES_HOST": "localhost", "KB_TEST_POSTGRES_PORT": "70000"}
        )


# =============================================================================
# PostgresEndpoint — the value the fixtures yield
# =============================================================================


def test_endpoint_builds_the_asyncpg_url() -> None:
    """The URL shape must match what the fixtures built by hand before."""
    endpoint = PostgresEndpoint(host="127.0.0.1", port=5432, db="mobeats_kb")
    assert endpoint.async_url("postgres", "postgres") == (
        "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/mobeats_kb"
    )


def test_endpoint_url_honours_the_provisioned_db_name() -> None:
    """External mode hands back a throwaway db name; the URL must use it."""
    endpoint = PostgresEndpoint(host="db", port=5433, db="kb_test_abc123")
    assert endpoint.async_url("mobeats_app", "mobeats_app_local") == (
        "postgresql+asyncpg://mobeats_app:mobeats_app_local@db:5433/kb_test_abc123"
    )


# =============================================================================
# unique_test_db_name — per-module isolation on a shared cluster
# =============================================================================


def test_unique_db_name_is_a_valid_postgres_identifier() -> None:
    """Lowercase, starts with a letter, only [a-z0-9_] → no quoting needed."""
    import re

    name = unique_test_db_name()
    assert re.fullmatch(r"[a-z][a-z0-9_]*", name), name


def test_unique_db_name_fits_the_identifier_limit() -> None:
    """Postgres truncates identifiers at 63 bytes; collisions after truncation are silent."""
    assert len(unique_test_db_name()) <= 63


def test_unique_db_names_do_not_collide() -> None:
    """Two modules provisioning at once must not land on the same database."""
    names = {unique_test_db_name() for _ in range(50)}
    assert len(names) == 50


# =============================================================================
# run_alembic_upgrade — shared migration runner (was duplicated in ~10 modules)
# =============================================================================


def test_alembic_upgrade_passes_the_database_url_to_the_subprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The migration must target the endpoint's db, not whatever DATABASE_URL is ambient."""
    captured: dict[str, object] = {}

    class _Result:
        returncode = 0
        stdout = ""
        stderr = ""

    def _fake_run(cmd: list[str], **kwargs: object) -> _Result:
        captured["cmd"] = cmd
        captured["env"] = kwargs["env"]
        return _Result()

    monkeypatch.setattr("tests.support.postgres_endpoint.subprocess.run", _fake_run)
    # The database is not real here — skip the network head-check so this stays
    # a fast, deterministic unit test of the subprocess invocation itself.
    monkeypatch.setattr(postgres_endpoint_module, "_database_already_at_head", lambda url: False)

    run_alembic_upgrade("postgresql+asyncpg://postgres:postgres@localhost:5432/kb_test_x")

    assert captured["cmd"][1:] == ["-m", "alembic", "upgrade", "head"]
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["DATABASE_URL"] == "postgresql+asyncpg://postgres:postgres@localhost:5432/kb_test_x"


def test_alembic_upgrade_fails_the_test_with_both_streams(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed migration must surface stdout AND stderr — debugging it blind is hopeless."""

    class _Result:
        returncode = 1
        stdout = "some stdout detail"
        stderr = "some stderr detail"

    monkeypatch.setattr(
        "tests.support.postgres_endpoint.subprocess.run",
        lambda cmd, **kwargs: _Result(),
    )
    monkeypatch.setattr(postgres_endpoint_module, "_database_already_at_head", lambda url: False)

    # pytest.fail raises Failed, which derives from BaseException — NOT Exception.
    with pytest.raises(pytest.fail.Exception, match="some stderr detail") as excinfo:
        run_alembic_upgrade("postgresql+asyncpg://postgres:postgres@localhost:5432/kb_test_x")

    assert "some stdout detail" in str(excinfo.value)


def test_alembic_upgrade_skips_the_subprocess_when_already_at_head(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A database cloned from a pre-migrated template must NOT re-run the subprocess."""
    monkeypatch.setattr(postgres_endpoint_module, "_database_already_at_head", lambda url: True)

    def _fail_if_called(cmd: list[str], **kwargs: object) -> None:
        raise AssertionError("subprocess.run must not be called when already at head")

    monkeypatch.setattr("tests.support.postgres_endpoint.subprocess.run", _fail_if_called)

    run_alembic_upgrade(
        "postgresql+asyncpg://postgres:postgres@localhost:5432/kb_test_already_at_head"
    )


# =============================================================================
# _alembic_head_revision / _database_already_at_head — the short-circuit check
# =============================================================================


def test_alembic_head_revision_reads_the_real_migration_scripts() -> None:
    """Sanity check: the head revision comes from the actual versions/ directory."""
    head = postgres_endpoint_module._alembic_head_revision()
    assert head is not None
    assert isinstance(head, str)
    assert head


def test_alembic_head_revision_is_cached_after_the_first_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The scripts directory is read once per process, not once per call."""
    monkeypatch.setattr(postgres_endpoint_module, "_head_revision_computed", False)
    monkeypatch.setattr(postgres_endpoint_module, "_cached_head_revision", None)

    calls: list[object] = []
    real_from_config = postgres_endpoint_module.ScriptDirectory.from_config

    def _tracking_from_config(config: object) -> object:
        calls.append(config)
        return real_from_config(config)

    monkeypatch.setattr(
        postgres_endpoint_module.ScriptDirectory, "from_config", _tracking_from_config
    )

    first = postgres_endpoint_module._alembic_head_revision()
    second = postgres_endpoint_module._alembic_head_revision()

    assert first == second
    assert len(calls) == 1


def test_database_already_at_head_is_false_when_head_cannot_be_determined(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If the on-disk head revision cannot be read, never claim "already migrated"."""
    monkeypatch.setattr(postgres_endpoint_module, "_alembic_head_revision", lambda: None)
    assert postgres_endpoint_module._database_already_at_head("postgresql+asyncpg://x/y") is False


def test_database_already_at_head_compares_the_live_version_to_the_head(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """True only when the live ``alembic_version`` row matches the on-disk head."""
    monkeypatch.setattr(postgres_endpoint_module, "_alembic_head_revision", lambda: "abc123")

    async def _matching(url: str) -> str:
        return "abc123"

    monkeypatch.setattr(postgres_endpoint_module, "_read_alembic_version", _matching)
    assert postgres_endpoint_module._database_already_at_head("postgresql+asyncpg://x/y") is True

    async def _stale(url: str) -> str:
        return "old000"

    monkeypatch.setattr(postgres_endpoint_module, "_read_alembic_version", _stale)
    assert postgres_endpoint_module._database_already_at_head("postgresql+asyncpg://x/y") is False


# =============================================================================
# _ensure_template_ready / _create_database_from_template_if_ready — template cloning
# =============================================================================


def test_ensure_template_ready_is_false_and_cached_when_provisioning_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ANY failure while building the template must fall back, never raise or retry per-call."""
    assert "url-under-test" not in postgres_endpoint_module._template_ready_cache

    call_count = 0

    async def _boom(maintenance_url: str, db_name: str) -> bool:
        nonlocal call_count
        call_count += 1
        raise RuntimeError("simulated connection failure")

    monkeypatch.setattr(postgres_endpoint_module, "_database_exists", _boom)

    try:
        assert postgres_endpoint_module._ensure_template_ready("url-under-test") is False
        # Cached: a second call must not re-attempt provisioning.
        assert postgres_endpoint_module._ensure_template_ready("url-under-test") is False
        assert call_count == 1
    finally:
        postgres_endpoint_module._template_ready_cache.pop("url-under-test", None)


def test_create_database_from_template_uses_template_clause_when_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the template is ready, CREATE DATABASE must clone it, not start empty."""
    monkeypatch.setattr(postgres_endpoint_module, "_ensure_template_ready", lambda url: True)
    captured: dict[str, str] = {}

    async def _fake_execute(url: str, statement: str) -> None:
        captured["statement"] = statement

    monkeypatch.setattr(postgres_endpoint_module, "_execute_autocommit", _fake_execute)

    postgres_endpoint_module._create_database_from_template_if_ready(
        "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres", "kb_test_clone"
    )

    assert captured["statement"] == 'CREATE DATABASE "kb_test_clone" TEMPLATE "kb_test_template"'


def test_create_database_from_template_falls_back_to_plain_create_when_not_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the template failed to provision, fall back to the pre-existing plain CREATE."""
    monkeypatch.setattr(postgres_endpoint_module, "_ensure_template_ready", lambda url: False)
    captured: dict[str, str] = {}

    async def _fake_execute(url: str, statement: str) -> None:
        captured["statement"] = statement

    monkeypatch.setattr(postgres_endpoint_module, "_execute_autocommit", _fake_execute)

    postgres_endpoint_module._create_database_from_template_if_ready(
        "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres", "kb_test_plain"
    )

    assert captured["statement"] == 'CREATE DATABASE "kb_test_plain"'
