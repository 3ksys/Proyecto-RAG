"""``identity_preflight`` — the deploy gate that must reject what presence-only accepted.

The finding this file pins (RESI-002): the old preflight was
``kubectl get secret ... | grep -q .``. Every assertion below is a value that
grep ACCEPTED and that the deploy could not survive — a DSN for the wrong
role, one with no password, one pointing at another database. If any of these
tests can be deleted without a failure elsewhere, the gate is decorative again.

Connectivity itself is exercised for real in the deploy Job (it needs a live
database); what is unit-testable, and what actually carries the decisions, is
the shape/agreement layer plus the CLI's exit codes.
"""

from __future__ import annotations

import pytest
from sqlalchemy.engine import make_url

from mobeats_kb.infrastructure.persistence.postgres.identity_preflight import (
    IDENTITY_DSN_ENV,
    IdentityPreflightError,
    assert_same_target,
    main,
    parse_identity_dsn,
)

_GOOD = "postgresql+asyncpg://mobeats_identity:s3cr3t@db.example:5432/mobeats_kb"


def test_parse_identity_dsn_accepts_a_well_formed_identity_dsn() -> None:
    url = parse_identity_dsn(_GOOD)

    assert url.username == "mobeats_identity"
    assert url.password == "s3cr3t"
    assert url.host == "db.example"
    assert url.database == "mobeats_kb"


def test_parse_identity_dsn_rejects_an_empty_value() -> None:
    """The one case the old `grep -q .` DID catch — kept so the fix is a superset."""
    with pytest.raises(IdentityPreflightError, match="is empty"):
        parse_identity_dsn("   ")


def test_parse_identity_dsn_rejects_a_dsn_without_a_password() -> None:
    """The exact value `migration-job.yaml` used to export, and grep accepted.

    A password-less DSN would have the migration create a role nobody can
    authenticate as, and the API would 401 every request after a green deploy.
    """
    with pytest.raises(IdentityPreflightError, match="carries no password"):
        parse_identity_dsn("postgresql+asyncpg://mobeats_identity@db.example:5432/mobeats_kb")


def test_parse_identity_dsn_rejects_a_dsn_for_another_role() -> None:
    """`mobeats_app`'s DSN pasted into the identity key is non-empty and wrong.

    It is also the WIDER credential: the whole reason `mobeats_identity` is a
    separate role is that it may read `users` before an org GUC exists.
    """
    with pytest.raises(IdentityPreflightError, match="not 'mobeats_identity'"):
        parse_identity_dsn("postgresql+asyncpg://mobeats_app:pw@db.example:5432/mobeats_kb")


def test_parse_identity_dsn_rejects_a_dsn_with_no_database() -> None:
    with pytest.raises(IdentityPreflightError, match="names no database"):
        parse_identity_dsn("postgresql+asyncpg://mobeats_identity:pw@db.example:5432")


def test_parse_identity_dsn_rejects_an_unparseable_value() -> None:
    with pytest.raises(IdentityPreflightError):
        parse_identity_dsn("not a dsn at all")


def test_assert_same_target_accepts_matching_host_port_and_database() -> None:
    assert_same_target(
        make_url(_GOOD),
        make_url("postgresql+asyncpg://owner:pw@db.example:5432/mobeats_kb"),
    )


def test_assert_same_target_rejects_a_different_host() -> None:
    """Role created in one cluster, authenticated against another — a 401 per request."""
    with pytest.raises(IdentityPreflightError, match="points at"):
        assert_same_target(
            make_url(_GOOD),
            make_url("postgresql+asyncpg://owner:pw@other.example:5432/mobeats_kb"),
        )


def test_assert_same_target_rejects_a_different_database() -> None:
    with pytest.raises(IdentityPreflightError, match="points at"):
        assert_same_target(
            make_url(_GOOD),
            make_url("postgresql+asyncpg://owner:pw@db.example:5432/other_db"),
        )


def test_assert_same_target_treats_an_omitted_port_as_5432() -> None:
    """A DSN without an explicit port must not be read as "different target".

    Otherwise the gate fails closed on a perfectly correct pair and the next
    person deletes it.
    """
    assert_same_target(
        make_url("postgresql+asyncpg://mobeats_identity:pw@db.example/mobeats_kb"),
        make_url("postgresql+asyncpg://owner:pw@db.example:5432/mobeats_kb"),
    )


def test_main_returns_1_and_names_the_variable_when_the_dsn_is_unusable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed check MUST be exit 1 with an operator-readable line, never a traceback.

    The shell in `migration-job.yaml` runs under `set -e`: a non-zero exit is
    what fails the Job, which is what makes `deploy.yml` abort before
    `helm upgrade --atomic`.
    """
    monkeypatch.setenv(IDENTITY_DSN_ENV, "postgresql+asyncpg://mobeats_app:pw@h:5432/d")

    assert main(["verify"]) == 1

    err = capsys.readouterr().err
    assert "identity verify failed" in err
    assert "mobeats_identity" in err


def test_main_rejects_an_unknown_subcommand(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["migrate"]) == 2
    assert "usage" in capsys.readouterr().err


def test_main_rejects_being_called_with_no_subcommand(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err
