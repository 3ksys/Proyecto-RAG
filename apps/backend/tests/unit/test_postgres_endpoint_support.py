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

import asyncio

import pytest

from tests.support import postgres_endpoint as postgres_endpoint_module
from tests.support.postgres_endpoint import (
    ExternalPostgres,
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


# =============================================================================
# External mode - the OWNER the caller asked for
#
# THE FAILURE THIS FIXES
# ----------------------
# External mode used to drop `owner_user`/`owner_password` on the floor and hand
# back the admin credentials. `test_dsn_special_characters` asks for a password
# carrying `?#@/` precisely so that only the ENCODED DSN can connect; in CI it
# silently received `postgres`/`postgres` and the module's own non-vacuity
# assertion (`"%3F" in url`) fired. The assertion did its job - the fixture was
# the one lying.
# =============================================================================

_ADMIN = ExternalPostgres(
    host="localhost", port=5432, admin_user="postgres", admin_password="postgres"
)
_ADMIN_WITH_SECRET = ExternalPostgres(
    host="localhost", port=5432, admin_user="postgres", admin_password="s3cr3t"
)
_SPECIAL_PASSWORD = "pA?s#s@x/y"  # noqa: S105 - the four DSN-breaking characters


def test_external_mode_honours_a_distinct_owner_role_verbatim() -> None:
    """A caller naming its OWN role means it - password included, byte for byte."""
    assert postgres_endpoint_module._external_owner(_ADMIN, "mobeats_kb", _SPECIAL_PASSWORD) == (
        "mobeats_kb",
        _SPECIAL_PASSWORD,
    )


def test_external_mode_keeps_the_admin_when_the_caller_passes_the_module_defaults() -> None:
    """The 37 modules passing `postgres`/`postgres` must keep the pre-existing path.

    They are saying "any owner will do", so they get the admin - with the
    admin's REAL password, even when it is not the default one.
    """
    assert postgres_endpoint_module._external_owner(_ADMIN_WITH_SECRET, "postgres", "postgres") == (
        "postgres",
        "s3cr3t",
    )


def test_external_mode_refuses_to_rewrite_the_admin_password() -> None:
    """Naming the admin's own role with a different password is unsatisfiable.

    Honouring it would rewrite the credentials of the server every module in the
    session shares. Silently downgrading to the admin password is the vacuity
    this change exists to close, so it fails LOUDLY instead.
    """
    with pytest.raises(ValueError, match="postgres"):
        postgres_endpoint_module._external_owner(_ADMIN_WITH_SECRET, "postgres", "otra?pass")


class _FakeResult:
    def __init__(self, first: object | None = None, scalar: str | None = None) -> None:
        self._first = first
        self._scalar = scalar

    def first(self) -> object | None:
        return self._first

    def scalar_one(self) -> str:
        assert self._scalar is not None
        return self._scalar


#: What `quote_ident`/`quote_literal` would have returned. The point of the test
#: is that the SERVER built it and we only executed it back.
_SERVER_BUILT_STATEMENT = "CREATE ROLE \"mobeats_kb\" WITH LOGIN SUPERUSER PASSWORD 'x'"


class _FakeConnection:
    """Records every statement issued, and WHERE the password travelled."""

    def __init__(self, recorder: dict[str, object], role_exists: bool) -> None:
        self.recorder = recorder
        self.role_exists = role_exists

    async def execute(self, clause: object, params: dict[str, str] | None = None) -> _FakeResult:
        sql = str(clause)
        calls = self.recorder.setdefault("text_calls", [])
        assert isinstance(calls, list)
        calls.append((sql, dict(params or {})))
        if "pg_roles" in sql:
            return _FakeResult(first=(1,) if self.role_exists else None)
        return _FakeResult(scalar=_SERVER_BUILT_STATEMENT)

    async def exec_driver_sql(self, statement: str) -> None:
        self.recorder["driver_sql"] = statement


class _FakeEngine:
    def __init__(self, recorder: dict[str, object], role_exists: bool) -> None:
        self.recorder = recorder
        self.role_exists = role_exists

    def connect(self) -> _FakeEngine:
        return self

    async def __aenter__(self) -> _FakeConnection:
        return _FakeConnection(self.recorder, self.role_exists)

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def dispose(self) -> None:
        self.recorder["disposed"] = True


def _run_provisioning(monkeypatch: pytest.MonkeyPatch, *, role_exists: bool) -> dict[str, object]:
    recorder: dict[str, object] = {}
    monkeypatch.setattr(
        postgres_endpoint_module,
        "create_async_engine",
        lambda *a, **k: _FakeEngine(recorder, role_exists),
    )
    asyncio.run(
        postgres_endpoint_module._provision_owner_role(
            "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres",
            "mobeats_kb",
            _SPECIAL_PASSWORD,
        )
    )
    return recorder


def test_provisioning_never_puts_the_password_inside_a_sql_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The password travels as a BIND PARAMETER; Postgres does the quoting.

    Hand-concatenating a credential into DDL is the same defect family as the
    unencoded DSN that took `reset:dev-seed` down. A password carrying a quote
    or a backslash would break out of a hand-built literal; `quote_literal`
    cannot be fooled by either.
    """
    recorder = _run_provisioning(monkeypatch, role_exists=False)
    calls = recorder["text_calls"]
    assert isinstance(calls, list)
    assert calls, "no statement was issued"
    for sql, _params in calls:
        assert _SPECIAL_PASSWORD not in sql, f"password concatenated into SQL: {sql}"
    builder_sql, builder_params = calls[-1]
    assert "quote_ident" in builder_sql and "quote_literal" in builder_sql
    assert builder_params["password"] == _SPECIAL_PASSWORD
    # And what runs is the string the SERVER returned, sent through the driver -
    # `sa.text` would read a `:foo` inside a password as a bind parameter.
    assert recorder["driver_sql"] == _SERVER_BUILT_STATEMENT


def test_provisioning_alters_the_password_when_the_role_already_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pre-existing role must be RE-passworded, not left with a stale secret.

    `CREATE ROLE IF NOT EXISTS`-style idempotency would hand the second caller
    the FIRST caller's password - the same silent-wrong-credential hole wearing
    a different hat.
    """
    recorder = _run_provisioning(monkeypatch, role_exists=True)
    calls = recorder["text_calls"]
    assert isinstance(calls, list)
    builder_sql, _params = calls[-1]
    assert "ALTER ROLE" in builder_sql
    assert "CREATE ROLE" not in builder_sql


def _patch_external_database(monkeypatch: pytest.MonkeyPatch, recorder: dict[str, object]) -> None:
    async def _no_wait(url: str, **kwargs: object) -> None:
        return None

    async def _no_execute(url: str, statement: str) -> None:
        return None

    async def _record_provision(url: str, user: str, password: str) -> None:
        recorder["provisioned"] = (user, password)

    monkeypatch.setattr(postgres_endpoint_module, "_wait_for_server", _no_wait)
    monkeypatch.setattr(postgres_endpoint_module, "_execute_autocommit", _no_execute)
    monkeypatch.setattr(postgres_endpoint_module, "_provision_owner_role", _record_provision)
    monkeypatch.setattr(
        postgres_endpoint_module, "_create_database_from_template_if_ready", lambda url, db: None
    )


def test_external_database_yields_the_encoded_dsn_of_the_requested_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The end-to-end contract: ask for `?#@/`, get a DSN that carries it ENCODED.

    This is the exact assertion `test_dsn_special_characters` makes against a
    real server, so a regression is caught here too - without Docker.
    """
    recorder: dict[str, object] = {}
    _patch_external_database(monkeypatch, recorder)

    with postgres_endpoint_module._external_database(
        _ADMIN, owner_user="mobeats_kb", owner_password=_SPECIAL_PASSWORD
    ) as endpoint:
        assert endpoint.owner_user == "mobeats_kb"
        assert endpoint.owner_password == _SPECIAL_PASSWORD
        url = endpoint.owner_url()
        assert "%3F" in url and "%40" in url and "%23" in url and "%2F" in url

    assert recorder["provisioned"] == ("mobeats_kb", _SPECIAL_PASSWORD)


def test_external_database_touches_no_role_for_the_default_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The 37 pre-existing modules must not provision anything - unchanged path."""
    recorder: dict[str, object] = {}
    _patch_external_database(monkeypatch, recorder)

    with postgres_endpoint_module._external_database(
        _ADMIN_WITH_SECRET, owner_user="postgres", owner_password="postgres"
    ) as endpoint:
        assert endpoint.owner_user == "postgres"
        assert endpoint.owner_password == "s3cr3t"

    assert "provisioned" not in recorder


def test_the_shared_container_cache_is_keyed_by_the_password_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two owners with different passwords must NOT share one cached container.

    Container mode is the other half of the same hole external mode had: if the
    session cache dropped `owner_password` from its key, a module asking for
    `?#@/` would be handed the container started for `postgres`/`postgres` and
    would once again test nothing. Both entries are pre-seeded, so this asserts
    the LOOKUP, without starting anything.
    """
    first = postgres_endpoint_module._SharedContainer(container=object(), host="h", port=1)
    second = postgres_endpoint_module._SharedContainer(container=object(), host="h", port=2)
    monkeypatch.setitem(
        postgres_endpoint_module._shared_containers, ("img", "owner", "plain"), first
    )
    monkeypatch.setitem(
        postgres_endpoint_module._shared_containers, ("img", "owner", _SPECIAL_PASSWORD), second
    )

    assert _lookup_cached_container("img", "owner", "plain") is first
    assert _lookup_cached_container("img", "owner", _SPECIAL_PASSWORD) is second


def _lookup_cached_container(image: str, user: str, password: str) -> object:
    """Look the container up, turning a cache MISS into a failure, not a skip.

    A key that dropped the password would miss both pre-seeded entries and fall
    through to starting a real container, which `pytest.skip`s when Docker is
    absent. A skipped test is indistinguishable from a passing one, so the miss
    is converted into a loud failure here.
    """
    try:
        return postgres_endpoint_module._get_or_start_shared_container(image, user, password)
    except BaseException as exc:  # noqa: BLE001 - `pytest.skip` raises BaseException
        pytest.fail(f"cache miss for {(image, user, password)!r}: {exc!r}")
