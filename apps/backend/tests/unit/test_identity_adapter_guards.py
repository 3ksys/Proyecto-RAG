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
   of an optional claim. ``oidc_adapter.py`` now sets ``require_iat: True``, so
   the crypto layer rejects such a token first; this guard is the SECOND layer,
   and it is the one that survives someone relaxing that decode option.

The ``app_sessionmaker`` used by those two raises on first use ON PURPOSE: both
guards run BEFORE the ``mobeats_app`` transaction opens, so reaching it at all
is the failure they are looking for.

A third property lives here for the same reason — the database cannot produce
it on demand:

3. **RISK-002** — a ``pending`` row whose activation collides with the global
   ``UNIQUE`` on ``users.idp_subject``. Unmapped, SQLSTATE 23505 leaves this
   adapter as a 500 on the AUTHENTICATION path, which ``api/error_handlers.py``
   documents reaching the browser as an opaque CORS error.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError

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

    def all(self) -> list[Any]:
        """Only test 4.12 (provisioning recovery) needs this — `_effective_permissions`
        calls `.all()`, not `.first()`, on the grants/collections queries it runs after
        a successful recovery."""
        return [] if self._row is None else [self._row]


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
        # self-service-tekiio-provisioning Phase 2: `_lookup` now also reads
        # `display_name` off this row (mirrors `email`'s own addition earlier).
        # None of the guards this file tests care about its VALUE, only that
        # `_lookup`'s tuple-unpacking has somewhere to read it from.
        display_name="guard-test-user",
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

    The OIDC adapter also requires ``iat`` at the crypto layer
    (``require_iat: True``), but this guard is not redundant with it: the
    resolver is the only layer that knows a revocation floor exists for this
    person, so it is the layer that still fails closed if that decode option is
    ever relaxed.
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


# ---------------------------------------------------------------------------
# RISK-002 — a 23505 on the activation UPDATE is a 401, never a 500
# ---------------------------------------------------------------------------


class _FakeDriverError(Exception):
    """Stands in for the ADAPTED DBAPI error, carrying the field that identifies it.

    Verified against the installed driver, not assumed: SQLAlchemy's asyncpg
    dialect copies asyncpg's ``sqlstate`` onto the adapted error and mirrors it
    as ``pgcode``, psycopg2's spelling (``dialects/postgresql/asyncpg.py``,
    ``_handle_exception``). A double that omits it is not modelling the driver —
    and ``_provision`` now DEPENDS on it to tell 23505 (the first-login race,
    recoverable) from every other integrity failure (a wrong write, which MUST
    propagate).
    """

    def __init__(self, message: str, sqlstate: str) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


class _FakeAppConnection:
    """Connection whose activation UPDATE (or provisioning INSERT) raises an integrity error."""

    def __init__(
        self,
        raise_on: str,
        *,
        orig_message: str = 'duplicate key value violates unique constraint "users_idp_subject_key"',
        orig_sqlstate: str = "23505",
    ) -> None:
        self._raise_on = raise_on
        self._orig_message = orig_message
        self._orig_sqlstate = orig_sqlstate
        self.executed: list[str] = []

    async def execute(self, statement: Any, _params: Any = None) -> _FakeResult:
        text = str(statement)
        self.executed.append(text)
        if self._raise_on in text:
            raise IntegrityError(
                statement=text,
                params=None,
                orig=_FakeDriverError(self._orig_message, self._orig_sqlstate),
            )
        return _FakeResult(None)


class _FakeTransaction:
    async def __aenter__(self) -> _FakeTransaction:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False


class _FakeAppSession:
    def __init__(self, connection: _FakeAppConnection) -> None:
        self._connection = connection

    async def __aenter__(self) -> _FakeAppSession:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    def begin(self) -> _FakeTransaction:
        return _FakeTransaction()

    async def connection(self) -> _FakeAppConnection:
        return self._connection


async def test_idp_subject_unique_violation_on_activation_is_a_401_not_a_500() -> None:
    """A 23505 while activating a ``pending`` row MUST become ``IdentityResolutionError``.

    ``users.idp_subject`` is globally UNIQUE, so a subject already bound to a
    DIFFERENT user makes this UPDATE raise ``IntegrityError``. Letting that
    escape produces a 500 on an authentication path — and Starlette routes the
    ``Exception`` catch-all through ``ServerErrorMiddleware``, ABOVE CORS, so the
    browser shows an opaque "CORS error" with no usable signal. Every other
    rejection on this path is a generic 401; this one has to join them.

    Delete the ``except IntegrityError`` in ``_activate_pending`` and this test
    fails with ``IntegrityError`` instead of ``IdentityResolutionError``.
    """
    connection = _FakeAppConnection(raise_on="UPDATE users SET status = 'active'")
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=_identity_sessionmaker(
            status="pending", idp_subject=None, tokens_valid_from=None
        ),
        app_sessionmaker=lambda: _FakeAppSession(connection),
    )

    with pytest.raises(IdentityResolutionError, match="already bound to a different user"):
        await adapter.resolve(email="collides@example.com", sub="sub-taken", iat=1_700_000_000)

    assert any("UPDATE users SET status = 'active'" in stmt for stmt in connection.executed), (
        "the activation UPDATE must actually have been attempted — otherwise this test "
        "would pass against an adapter that never writes at all"
    )


# ---------------------------------------------------------------------------
# self-service-tekiio-provisioning D1 — provisioning race recovery
# ---------------------------------------------------------------------------


class _SequencedIdentitySession:
    """Async-context-manager whose ``execute()`` returns a DIFFERENT row each call.

    Shares ``rows`` across every session the factory below produces — mirrors
    ``_lookup`` being invoked TWICE within one ``resolve()``: once by the
    dispatcher's first ``_resolve_existing`` (finds nothing, hence
    ``_provision`` is reached), and once more by ``_provision``'s
    ``IntegrityError`` recovery (finds the row the concurrent winner just
    committed).
    """

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    async def __aenter__(self) -> _SequencedIdentitySession:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def execute(self, *_args: object, **_kwargs: object) -> _FakeResult:
        return _FakeResult(self._rows.pop(0))


def _sequenced_identity_sessionmaker(rows: list[Any]) -> Any:
    shared_rows = list(rows)
    return lambda: _SequencedIdentitySession(shared_rows)


@pytest.mark.parametrize(
    "violated_unique_index_message",
    [
        'duplicate key value violates unique constraint "users_email_key"',
        'duplicate key value violates unique constraint "users_idp_subject_key"',
    ],
)
async def test_provisioning_recovers_identically_regardless_of_which_unique_index_raised(
    monkeypatch: pytest.MonkeyPatch, violated_unique_index_message: str
) -> None:
    """Spec: la recuperación es idéntica sin importar cuál índice único disparó.

    ``_provision``'s ``except IntegrityError`` never inspects the driver's
    constraint name — parametrized over BOTH unique indexes design names
    (``users.email``, ``users.idp_subject``) to prove that. An implementation
    that branched on the constraint name (or only handled one of the two)
    would fail exactly ONE of these two parametrizations, never neither.

    The winning row is ALREADY ``active`` (a concurrent self-service login won
    the race) — the recovery reaches the SAME ``_resolve_existing`` guards a
    normal existing-user resolution would, not a reimplementation.
    """
    winner_row = SimpleNamespace(
        id=_USER_ID,
        org_id=_ORG_ID,
        status="active",
        idp_subject="sub-winner",
        tokens_valid_from=None,
        display_name="Winner Display Name",
    )
    identity_sessionmaker = _sequenced_identity_sessionmaker([None, winner_row])

    connection = _FakeAppConnection(
        raise_on="INSERT INTO users", orig_message=violated_unique_index_message
    )

    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.identity_adapter.get_settings",
        lambda: SimpleNamespace(self_service_org_id=_ORG_ID),
    )

    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=identity_sessionmaker,
        app_sessionmaker=lambda: _FakeAppSession(connection),
    )

    identity = await adapter.resolve(
        email="racer@example.com", sub="sub-winner", iat=1_700_000_000, raw={"name": "Racer"}
    )

    assert identity.user_id == _USER_ID
    assert identity.status == "active"
    assert any("INSERT INTO users" in stmt for stmt in connection.executed), (
        "the provisioning INSERT must actually have been attempted — otherwise this "
        "test would pass against an adapter that never tries to provision at all"
    )


@pytest.mark.parametrize(
    ("sqlstate", "what_it_means"),
    [
        ("23503", 'insert or update on table "users" violates foreign key constraint'),
        ("23514", 'new row for relation "users" violates check constraint'),
        ("23502", 'null value in column "org_id" violates not-null constraint'),
    ],
)
async def test_a_non_unique_integrity_error_during_provisioning_is_not_treated_as_a_race(
    monkeypatch: pytest.MonkeyPatch, sqlstate: str, what_it_means: str
) -> None:
    """Only 23505 is the race. Every other integrity failure means the write was WRONG.

    The counterpart of the test above, and the reason the double now carries a
    SQLSTATE: both arrive as the same Python class (``IntegrityError``), so the
    only thing that can tell them apart is the code. A blanket
    ``except IntegrityError`` recovered ALL of them by re-running
    ``_resolve_existing``, which finds no row and returns
    ``access_check_failed`` — byte-identical to the feature being switched off.

    23503 is the one that actually happens: a ``SELF_SERVICE_ORG_ID`` that
    parses as a UUID but names no ``orgs`` row violates ``users.org_id``'s
    foreign key on the very first provisioning INSERT, which is precisely the
    failure the boot validator declines to pre-empt.

    The row sequence has exactly ONE element on purpose: ``_lookup`` consumes
    it, and a recovery attempt would ``pop`` from an empty list and raise
    ``IndexError``. So "the recovery did not run" is enforced by the fixture
    rather than asserted by a comment — this test cannot pass while silently
    taking the path it exists to forbid.
    """
    connection = _FakeAppConnection(
        raise_on="INSERT INTO users", orig_message=what_it_means, orig_sqlstate=sqlstate
    )

    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.identity_adapter.get_settings",
        lambda: SimpleNamespace(self_service_org_id=_ORG_ID),
    )

    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=_sequenced_identity_sessionmaker([None]),
        app_sessionmaker=lambda: _FakeAppSession(connection),
    )

    with pytest.raises(IntegrityError) as excinfo:
        await adapter.resolve(
            email="misconfigured@example.com",
            sub="sub-misconfigured",
            iat=1_700_000_000,
            raw={"name": "Misconfigured"},
        )

    assert getattr(excinfo.value.orig, "sqlstate", None) == sqlstate


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion, unit 1.2 (design D4): the adapter hands the
# PER-FOLDER map to ``AccessProfile`` from the same ``resolve_access`` call.
# ---------------------------------------------------------------------------


class _ScriptedConnection:
    """Answers each SQL constant of ``_access_profile`` with scripted rows."""

    def __init__(self, rows_by_statement: dict[Any, Any]) -> None:
        self._rows_by_statement = rows_by_statement

    async def execute(self, statement: Any, *_args: object, **_kwargs: object) -> Any:
        rows = self._rows_by_statement[statement]
        return SimpleNamespace(
            first=lambda: rows[0] if rows else None,
            fetchall=lambda: list(rows),
        )


async def test_access_profile_carries_the_folder_map_from_the_same_resolution() -> None:
    """``AccessProfile.folder_collection_ids`` is the resolver's map, not a rebuild.

    A granted folder with no classified collection MUST be present with ``()``
    (available, 0 chunks) and an ungranted one absent — the profile is what
    ``reauthorize_persisted_scope`` reads, so a missing pass-through would turn
    every explicit folder entry into "revoked".
    """
    from mobeats_kb.infrastructure.persistence.postgres import identity_adapter as module

    area = "33333333-3333-3333-3333-333333333333"
    connection = _ScriptedConnection(
        {
            module._USER_SUBJECT_SQL: [SimpleNamespace(is_admin=True, level_id=None)],
            module._ACCESS_GRANTS_SQL: [
                SimpleNamespace(area_id=area, sensitivity="publico_interno"),
                SimpleNamespace(area_id=area, sensitivity="confidencial"),
            ],
            module._PERMISSION_GRANTS_SQL: [],
            module._CLASSIFIED_COLLECTIONS_SQL: [
                SimpleNamespace(id="col-p", area_id=area, sensitivity="publico_interno"),
                SimpleNamespace(id="col-r", area_id=area, sensitivity="restringido"),
            ],
            module._AREA_NAMES_SQL: [SimpleNamespace(id=area, name="Tecnologia")],
        }
    )
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=_exploding_app_sessionmaker(),
        app_sessionmaker=_exploding_app_sessionmaker(),
    )

    profile = await adapter._access_profile(connection, _USER_ID, _ORG_ID)  # type: ignore[arg-type]

    from mobeats_kb.domain.value_objects.access import Sensitivity

    assert profile.folder_collection_ids == {
        (area, Sensitivity.PUBLICO_INTERNO): ("col-p",),
        (area, Sensitivity.CONFIDENCIAL): (),
    }
    assert profile.area_collection_ids == {area: ("col-p",)}
