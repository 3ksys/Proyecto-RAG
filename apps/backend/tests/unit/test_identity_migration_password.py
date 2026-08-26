"""``20260824_0002``'s ``_identity_password`` — no literal, no fallback (RISK-001).

The defect this pins: the migration carried a module-level
``_IDENTITY_PASSWORD`` holding the dev password verbatim, with a comment calling
it a "dev/test credential, not a prod secret". ``deploy.yml`` runs
``alembic upgrade head`` against the real database, so that literal WAS the
production credential of ``mobeats_identity`` — the one role whose ``SELECT``
predicate on ``users`` is org-agnostic when no org GUC is set.

What must stay true, and what each test below pins:

* the password comes from ``IDENTITY_DATABASE_URL`` — the same DSN the API
  authenticates with, so the two cannot drift apart;
* there is NO fallback of any kind. A default reachable in production is the
  original defect; a default reachable only "in dev" is the same defect wearing
  a heuristic, because the migration Job sets no ``APP_ENV``.

The module is loaded by path: ``versions/`` is not an importable package and
the filename starts with a digit.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

import mobeats_kb

_MIGRATION = (
    Path(mobeats_kb.__file__).parent
    / "infrastructure"
    / "persistence"
    / "postgres"
    / "versions"
    / "20260824_0002_c0d1e2f3a4b5_identity_schema_and_role_grants.py"
)


def _load_migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_identity_migration_under_test", _MIGRATION)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_module_contains_no_password_literal() -> None:
    """The source itself must not carry a credential — this is the finding, literally.

    A grep-shaped assertion on purpose: any reintroduction of a default, under
    any name, puts a repository-readable string back on the production path.
    """
    source = _MIGRATION.read_text(encoding="utf-8")
    occurrences = source.count("mobeats_identity_dev")

    assert occurrences == 0, (
        "the migration must contain no password literal. `mobeats_identity_dev` "
        f"appears {occurrences} time(s). It is the dev password carried by "
        "`.env`/`conftest.py`/the dev `secrets.yaml`, and this file must take "
        "whatever IDENTITY_DATABASE_URL says instead of ever defaulting to it."
    )


def test_password_is_taken_from_identity_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "IDENTITY_DATABASE_URL",
        "postgresql+asyncpg://mobeats_identity:from-the-secret@rds.internal:5432/mobeats_kb",
    )

    assert _load_migration()._identity_password() == "from-the-secret"


def test_a_url_encoded_password_is_decoded(monkeypatch: pytest.MonkeyPatch) -> None:
    """RDS-managed passwords carry characters a DSN must percent-encode.

    Handing the encoded form to ``CREATE ROLE`` would set a password the API
    never sends — the exact drift this change exists to make impossible, arrived
    at from the other direction.
    """
    monkeypatch.setenv(
        "IDENTITY_DATABASE_URL",
        "postgresql+asyncpg://mobeats_identity:p%40ss%2Fword@rds.internal:5432/mobeats_kb",
    )

    assert _load_migration()._identity_password() == "p@ss/word"


def test_an_absent_identity_database_url_aborts_the_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No variable, no migration. NOT a dev default — see the module docstring."""
    monkeypatch.delenv("IDENTITY_DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="IDENTITY_DATABASE_URL must be set"):
        _load_migration()._identity_password()


def test_a_blank_identity_database_url_aborts_the_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whitespace is empty: a stray space in a Secret must not reach ``make_url``."""
    monkeypatch.setenv("IDENTITY_DATABASE_URL", "   ")

    with pytest.raises(RuntimeError, match="IDENTITY_DATABASE_URL must be set"):
        _load_migration()._identity_password()


def test_a_password_less_identity_database_url_aborts_the_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The exact value `migration-job.yaml` used to export.

    It parses, it names the right role, and it would have produced
    ``CREATE ROLE ... PASSWORD ''`` — a role nobody can authenticate as, whose
    only symptom is a 401 on every request after a green deploy.
    """
    monkeypatch.setenv(
        "IDENTITY_DATABASE_URL",
        "postgresql+asyncpg://mobeats_identity@rds.internal:5432/mobeats_kb",
    )

    with pytest.raises(RuntimeError, match="carries no password"):
        _load_migration()._identity_password()


def test_app_env_does_not_unlock_any_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """No environment marker may resurrect a default — not even ``APP_ENV=local``.

    This is the shape that was considered and rejected: the migration Job sets
    no ``APP_ENV``, so a "local only" default would have been chosen in
    production, which is the original defect exactly.
    """
    monkeypatch.delenv("IDENTITY_DATABASE_URL", raising=False)
    monkeypatch.setenv("APP_ENV", "local")

    with pytest.raises(RuntimeError, match="IDENTITY_DATABASE_URL must be set"):
        _load_migration()._identity_password()
