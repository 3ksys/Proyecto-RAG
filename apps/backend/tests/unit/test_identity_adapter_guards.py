"""Fail-closed guards of ``PostgresIdentityAdapter`` — no database, no container.

These two properties CANNOT be reached through the real schema, which is exactly
why they need a unit test with a hand-fed row:

1. **RISK-001** — an ``active`` row whose ``idp_subject`` is NULL. The migration
   now forbids that state with ``users_active_requires_idp_subject``, so the
   database can no longer produce it; the only way to exercise the CODE half of
   the two-layer defence is to hand the adapter the row the database refuses to
   store. The guard MUST require a POSITIVE match (``idp_subject == sub``),
   symmetric with the sibling guard in ``_activate_pending`` — a
   ``idp_subject is not None and idp_subject != sub`` shape short-circuits on
   the NULL and grants a resolved identity to ANY subject.

2. **RISK-003** — a token with no ``iat``. ``users.tokens_valid_from`` is
   ``NOT NULL DEFAULT now()``, so the per-person revocation floor ALWAYS exists;
   a token that carries no ``iat`` cannot be compared against it. Skipping the
   comparison is fail-OPEN: it lets a revoked person back in through the absence
   of an optional claim (``oidc_adapter.py`` sets ``require_iat: False``).

The ``app_sessionmaker`` here raises on first use ON PURPOSE: both guards run
BEFORE the ``mobeats_app`` transaction opens, so reaching it at all is the
failure these tests are looking for.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.ports.identity_port import IdentityResolutionError

_USER_ID = "11111111-1111-1111-1111-111111111111"
_ORG_ID = "22222222-2222-2222-2222-222222222222"


class _FakeResult:
    def __init__(self, row: Any) -> None:
        self._row = row

    def first(self) -> Any:
        return self._row


class _FakeIdentitySession:
    """Async-context-manager stand-in for the ``mobeats_identity`` session."""

    def __init__(self, row: Any) -> None:
        self._row = row

    async def __aenter__(self) -> _FakeIdentitySession:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def execute(self, *_args: object, **_kwargs: object) -> _FakeResult:
        return _FakeResult(self._row)


def _identity_sessionmaker(
    *,
    status: str,
    idp_subject: str | None,
    tokens_valid_from: datetime | None,
) -> Any:
    row = SimpleNamespace(
        id=_USER_ID,
        org_id=_ORG_ID,
        status=status,
        idp_subject=idp_subject,
        tokens_valid_from=tokens_valid_from,
    )
    return lambda: _FakeIdentitySession(row)


def _exploding_app_sessionmaker() -> Any:
    def _factory() -> Any:
        raise AssertionError(
            "the guard must reject BEFORE the mobeats_app transaction opens: "
            "reaching this means resolution was granted"
        )

    return _factory


# ---------------------------------------------------------------------------
# RISK-001 — the subject guard must require a POSITIVE match
# ---------------------------------------------------------------------------


async def test_active_row_with_null_idp_subject_rejects_any_subject() -> None:
    """An ``active`` row with ``idp_subject IS NULL`` MUST NOT resolve.

    Mutating the guard back to ``idp_subject is not None and idp_subject != sub``
    short-circuits on the NULL and hands out ``project_ids``/``roles`` for an
    arbitrary token subject.
    """
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=_identity_sessionmaker(
            status="active", idp_subject=None, tokens_valid_from=None
        ),
        app_sessionmaker=_exploding_app_sessionmaker(),
    )

    with pytest.raises(IdentityResolutionError, match="subject does not match"):
        await adapter.resolve(email="ghost@example.com", sub="any-attacker-sub", iat=None)


async def test_active_row_with_mismatched_idp_subject_is_still_rejected() -> None:
    """The non-NULL mismatch case keeps working — the positive-match form covers both."""
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=_identity_sessionmaker(
            status="active", idp_subject="sub-A", tokens_valid_from=None
        ),
        app_sessionmaker=_exploding_app_sessionmaker(),
    )

    with pytest.raises(IdentityResolutionError, match="subject does not match"):
        await adapter.resolve(email="someone@example.com", sub="sub-B", iat=None)


# ---------------------------------------------------------------------------
# RISK-003 — a missing ``iat`` must not bypass ``tokens_valid_from``
# ---------------------------------------------------------------------------


async def test_missing_iat_is_rejected_when_tokens_valid_from_is_set() -> None:
    """No ``iat`` + a revocation floor MUST fail closed, not skip the check.

    ``require_iat`` stays ``False`` in the OIDC adapter (that is S2 scope); the
    resolver is where the absence becomes a rejection, because the resolver is
    the only layer that knows a revocation floor exists for this person.
    """
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=_identity_sessionmaker(
            status="active",
            idp_subject="sub-r",
            tokens_valid_from=datetime(2026, 8, 24, tzinfo=UTC),
        ),
        app_sessionmaker=_exploding_app_sessionmaker(),
    )

    with pytest.raises(IdentityResolutionError, match="iat"):
        await adapter.resolve(email="revoked@example.com", sub="sub-r", iat=None)
