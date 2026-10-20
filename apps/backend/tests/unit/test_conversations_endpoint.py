"""Unit tests: the five conversation routes — contract, bounds, RBAC, GUC order.

Spec: conversation-endpoints
  §rutas-de-conversacion-propia-sin-coleccion-en-el-path
  §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad (bounds)
  §detalle-de-conversacion-con-turnos-acotados-por-limit (bounds)
  §renombrado-de-conversacion-propia-no-exige-permiso-nombrado (validation)
  §esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id
  §handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio
Design: Decision 8 (nothing leaks identity or tenancy), Decision 11 (one owner
  for the title length)

Precedent for this file's shape: ``tests/unit/test_list_sources_endpoint.py`` —
a mocked sessionmaker returns canned rows, so the response contract and the
authorization paths are verified with NO Docker and NO testcontainers.

WHAT IS PROVEN HERE VERSUS IN ``tests/integration/test_conversation_endpoints.py``
--------------------------------------------------------------------------------
Here: the routes exist and carry NO collection segment, the OpenAPI documents
the error responses, ``limit``/``title`` bounds produce 422, no response model
can carry ``owner_user_id`` or ``org_id``, and ``set_tenant_guc`` runs before
the first business statement. All of that is decidable from the app object and a fake
connection, so none of it can skip itself away when Docker is down.

There: real RLS, real 404-not-403, real ordering, the most-recent-window
scenario. Those need Postgres and they say so.

STRICT TDD: written FIRST (RED). ``api/schemas/conversations.py``,
``api/routers/conversations.py`` and the ``include_router`` line do not exist
yet.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import AuthPort, Claims

_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
_PROBLEM_CT = "application/problem+json"

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_CONVERSATION_ID = str(uuid.uuid4())
_MESSAGE_ID = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}

_STAMP = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)

_LIST_PATH = "/conversations"
_DETAIL_PATH = f"/conversations/{_CONVERSATION_ID}"

#: The OpenAPI path templates the five routes MUST register under. NOT ONE of
#: them carries a collection segment any more (A3): the four that used to be
#: nested under ``/projects/{project_id}/`` lost it, because demanding a
#: collection to reach WHAT IS YOURS left the owner whose authorized set is
#: legitimately empty (§5.3) with a conversation they could create and never
#: open, rename or delete.
_LIST_TEMPLATE = "/conversations"
_DETAIL_TEMPLATE = "/conversations/{conversation_id}"
_SHARE_TEMPLATE = "/conversations/{conversation_id}/share"
#: streaming-e-hilo-de-conversacion D6: the sixth route, the owner's vote on a turn.
_FEEDBACK_TEMPLATE = "/conversations/{conversation_id}/messages/{message_id}/feedback"
_FEEDBACK_PATH = f"/conversations/{_CONVERSATION_ID}/messages/{_MESSAGE_ID}/feedback"
#: What the feedback UPDATE's ``RETURNING`` produces: ``id::text, value, comment``.
_FEEDBACK_ROW = (_MESSAGE_ID, "down", "incompleta")

#: The nested shapes A3 RETIRES. Kept as constants so the negative control below
#: names them exactly rather than grepping for a substring that also matches the
#: ``sources`` routes, which stay nested and are not affected.
#: ADR-040 rename-restante PR3a renamed the collection prefix itself
#: (``/projects/{project_id}`` -> ``/collections/{collection_id}``); these two
#: constants track the CURRENT prefix so the negative control below keeps
#: checking a route that could actually be registered, not a spelling nobody
#: uses anymore.
_RETIRED_NESTED_LIST_TEMPLATE = "/collections/{collection_id}/conversations"
_RETIRED_NESTED_DETAIL_TEMPLATE = "/collections/{collection_id}/conversations/{conversation_id}"

#: Row shapes the adapter reads, so the fake connection can answer like Postgres.
#: The listing/rename row as the adapter reads it. FIVE columns since the
#: personal grouper joined the projection; the trailing `None` is a conversation
#: that is not grouped, which is a real state and not a placeholder.
#: The LIST projection is EIGHT columns since B2 (`48d6edc`): the five it always
#: had plus `scope_kind`, `area_id` and the `area_name` the `LEFT JOIN areas`
#: resolves. This fixture carried five and every list handler raised
#: `IndexError: tuple index out of range` on `row[5]` -- 8 tests red on HEAD,
#: caught two lots later because B2 ran `integration/test_conversation_endpoints.py`
#: and the stale fixture lives in `unit/test_conversations_endpoint.py`. Two files,
#: near-identical names, and the directed set only covered one.
#: General is the shape `POST /query` writes, so `area_id`/`area_name` are None --
#: same convention `_DELETED_ROW` below already follows.
#: consulta-multi-area-coleccion D9 replaced the last two columns: the row now
#: carries `scope_entries` (a jsonb array, `[]` for General) and the count of
#: VISIBLE turns the adapter turns into `access_state` (3 of 3: `ok`).
_SUMMARY_ROW = (
    _CONVERSATION_ID,
    "Onboarding RRHH",
    _STAMP,
    3,
    None,
    "general",
    [],
    3,
)
#: What the PARENT delete's ``RETURNING`` produces: ``id::text, scope_kind``.
#: Since ``a6b7c8d9e0f1`` the area comes from the scope-entry DELETE that runs
#: just before it (canned as ``[]`` — General has no entries), not from the row.
_DELETED_ROW = (_CONVERSATION_ID, "general")
#: The DETAIL header is FOUR columns since ``a6b7c8d9e0f1``: ``scope_kind`` stays
#: on the row and the area moved to the scope entries, read right after the
#: header (canned as ``[]`` below — General has none) and before the turn page.
#: consulta-multi-area-coleccion D8 appended the two counts over EVERY turn
#: (`turn_count`, `visible_count`) that decide `access_state`.
_HEADER_ROW = (_CONVERSATION_ID, "Onboarding RRHH", _STAMP, "general", 1, 1)
#: The page row carries `hidden` right after `turn_index` (D8); a visible turn.
_TURN_ROW = (
    _MESSAGE_ID,
    0,
    False,
    "¿Qué es un acorde?",
    "un conjunto de notas",
    0.78,
    0.78,
    [{"id": "chunk-1", "text": "..."}],
    {"total_tokens": 42},
    _STAMP,
    # streaming-e-hilo-de-conversacion D6: feedback_value, feedback_comment (no vote).
    None,
    None,
)


# ---------------------------------------------------------------------------
# Fake connection + sessionmaker
# ---------------------------------------------------------------------------


class _FakeResult:
    """Canned result. ``rowcount`` defaults to ``len(rows)`` — good enough for
    a ``RETURNING`` statement, where the row list and the affected count
    coincide. The delete's CHILD statement has no ``RETURNING`` (see
    ``_DELETE_CONVERSATION_MESSAGES_SQL``), so its canned "rows" are dummy
    placeholders whose CONTENT nothing reads — only ``len()`` matters there,
    to make ``rowcount`` (``turns_deleted``) the number a test wants.
    """

    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows
        self.rowcount = len(rows)

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._rows)


class _SpyConnection:
    """Records every statement AND its bound parameters, so both are assertable.

    Canned results are consumed by BUSINESS statements only. The three
    ``set_config`` calls do return a row in real Postgres, but nobody reads it —
    letting them consume from the queue here would silently shift every canned
    row by three and make a handler look like it returned an empty page.

    W5 — WHY ``parameters`` IS RECORDED. It used to be accepted and dropped, so
    no test using this spy could observe a VALUE the handler sent to SQL, only
    the statement text. A test that named an invariant about a persisted value
    (the title trim) could then assert only against the canned row it had itself
    supplied, and stayed green when the validator producing that value was
    deleted. One recording, four views: the three statement views below keep
    reading ``statements`` exactly as before, and ``business_parameters`` is what
    lets a test read what was actually bound.
    """

    def __init__(self, results: list[list[tuple[Any, ...]]]) -> None:
        self._results = list(results)
        self.executions: list[tuple[str, Any]] = []

    async def execute(self, statement: Any, parameters: Any = None) -> _FakeResult:
        sql = str(statement)
        self.executions.append((sql, parameters))
        if "set_config" in sql.lower():
            return _FakeResult([])
        rows = self._results.pop(0) if self._results else []
        return _FakeResult(rows)

    @property
    def statements(self) -> list[str]:
        return [sql for sql, _params in self.executions]

    @property
    def guc_statements(self) -> list[str]:
        """Only the TENANT GUCs — the `app.current_*` triple `set_tenant_guc` arms.

        Narrowed from "any set_config" when `conversation-hard-delete` added a
        transaction-local `set_config('lock_timeout', ...)` to bound the delete
        gate's row-lock wait (RESI-001). That statement IS a `set_config`, but it
        is not a tenant GUC: it configures statement behaviour, not identity, and
        counting it here made the "exactly N tenant GUCs" assertion fail for a
        change that never touched tenancy. Narrowing the classifier keeps the
        assertion meaningful; loosening the count to four would have destroyed it.
        """
        return [s for s in self.statements if "set_config('app.current_" in s.lower()]

    @property
    def business_statements(self) -> list[str]:
        """Everything that is neither a tenant GUC nor a session-scoped knob.

        `lock_timeout` is excluded deliberately: it is not business SQL, so
        counting it as the "first business statement" would make the
        GUCs-before-business ordering assertion pass or fail on a statement that
        touches no conversation row.
        """
        return [s for s in self.statements if "set_config" not in s.lower()]

    @property
    def business_parameters(self) -> list[Any]:
        """The bound parameter mapping of each BUSINESS statement, in order.

        ``set_config`` calls are excluded for the same reason they are excluded
        from ``business_statements``: they carry tenancy plumbing, and a test
        indexing ``[0]`` for "the first business statement" must not land on one.
        """
        return [params for sql, params in self.executions if "set_config" not in sql.lower()]


def _make_sessionmaker(spy: _SpyConnection) -> Any:
    """Wrap the spy in the ``async with sm() as session: async with session.begin():`` shape."""
    session = AsyncMock()
    session.connection = AsyncMock(return_value=spy)

    begin_ctx = AsyncMock()
    begin_ctx.__aenter__ = AsyncMock(return_value=None)
    begin_ctx.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin_ctx)

    session_ctx = AsyncMock()
    session_ctx.__aenter__ = AsyncMock(return_value=session)
    session_ctx.__aexit__ = AsyncMock(return_value=False)
    return MagicMock(return_value=session_ctx)


def _claims(
    *,
    sub: str = "auth0|owner-a",
    project_ids: tuple[str, ...] | None = None,
    roles: dict[str, str] | None = None,
) -> Claims:
    return Claims(
        sub=sub,
        org_id=_ORG_ID,
        project_ids=project_ids if project_ids is not None else (_PROJECT_ID,),
        roles=roles if roles is not None else {_PROJECT_ID: "analyst"},
        jti="jti-conversations",
        exp=9_999_999_999,
    )


def _auth_mock(claims: Claims | None) -> AsyncMock:
    mock = AsyncMock(spec=AuthPort)
    if claims is not None:
        mock.verify_token.return_value = claims
    else:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        mock.verify_token.side_effect = AuthError("no token")
    return mock


def _make_client(
    claims: Claims | None,
    *,
    results: list[list[tuple[Any, ...]]] | None = None,
    raise_forbidden: bool = False,
) -> tuple[TestClient, _SpyConnection]:
    from mobeats_kb.api.main import app

    spy = _SpyConnection(results or [])
    rbac = MagicMock(spec=RbacService)
    # THE AUTHORIZED SET IS AN EMPTY TUPLE, NOT A `MagicMock`, AND THAT IS LOAD
    # BEARING. Left unconfigured, `authorize_scope` returns a `MagicMock`, which
    # is TRUTHY — so `AuthorizedScope.collection_ids` was a value no handler
    # could ever find empty, and a handler that reintroduced
    # `if not authorized.collection_ids: raise 403` (A3's defect, expressed
    # minimally) SURVIVED the whole file. Measured: that mutant passed 46 of 46
    # tests here before this line existed.
    #
    # `()` and not a populated tuple: the empty set is the §5.3 Miembro's LEGAL
    # configuration and the exact subject A3 exists for, so it is also the right
    # default for a mock of a service whose contract returns a tuple.
    rbac.authorize_scope.return_value = ()
    # `entry_availability` is a PURE rule over the profile (design D10): the
    # mock delegates to the real one, so `scope.entries[].available` on the
    # detail is computed exactly as production computes it, never a truthy
    # `MagicMock`.
    rbac.entry_availability.side_effect = RbacService().entry_availability
    if raise_forbidden:
        rbac.authorize.side_effect = ForbiddenError("Forbidden")

    app.dependency_overrides[get_auth_port] = lambda: _auth_mock(claims)
    app.dependency_overrides[get_rbac_service] = lambda: rbac
    app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)
    return TestClient(app, raise_server_exceptions=False), spy


def _make_delete_client(
    claims: Claims | None,
    *,
    results: list[list[tuple[Any, ...]]] | None = None,
) -> tuple[TestClient, _SpyConnection, AsyncMock]:
    """Same wiring as ``_make_client``, plus the ``session.begin()`` double itself.

    Needed ONLY by the two delete-transaction-boundary tests below, which must
    tell a clean COMMIT exit (``__aexit__(None, None, None)``) apart from a
    ROLLBACK exit (``__aexit__`` invoked with a propagated exception's type) —
    the one behavioural difference design D5's "404 raised INSIDE
    ``session.begin()``" deviation exists to produce. Kept separate from
    ``_make_sessionmaker``/`_make_client`` (used by every other test in this
    file) so this inspection channel does not change either signature.
    """
    from mobeats_kb.api.main import app

    spy = _SpyConnection(results or [])
    rbac = MagicMock(spec=RbacService)

    session = AsyncMock()
    session.connection = AsyncMock(return_value=spy)
    begin_ctx = AsyncMock()
    begin_ctx.__aenter__ = AsyncMock(return_value=None)
    begin_ctx.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin_ctx)
    session_ctx = AsyncMock()
    session_ctx.__aenter__ = AsyncMock(return_value=session)
    session_ctx.__aexit__ = AsyncMock(return_value=False)
    sm = MagicMock(return_value=session_ctx)

    app.dependency_overrides[get_auth_port] = lambda: _auth_mock(claims)
    app.dependency_overrides[get_rbac_service] = lambda: rbac
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    return TestClient(app, raise_server_exceptions=False), spy, begin_ctx


def _cleanup() -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()


def _assert_problem_json(resp: Any, expected_status: int) -> dict[str, Any]:
    assert resp.status_code == expected_status, (
        f"expected {expected_status}, got {resp.status_code}. Body: {resp.text}"
    )
    assert _PROBLEM_CT in resp.headers.get("content-type", ""), (
        f"expected {_PROBLEM_CT}, got {resp.headers.get('content-type')!r}"
    )
    body = resp.json()
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"RFC 7807 body MUST have EXACTLY {_RFC7807_KEYS}, got {set(body.keys())!r}"
    )
    assert body["status"] == expected_status
    return body


# ---------------------------------------------------------------------------
# The five routes carry no collection segment, and the router is wired
# ---------------------------------------------------------------------------


def test_conversation_routes_carry_no_collection_segment() -> None:
    """spec §Scenario: las cinco rutas de conversación existen sin ningún segmento de colección.

    Re-pointed from ``test_conversation_routes_are_nested_under_projects``,
    whose docstring argued the nesting was MECHANICAL: ``_resolve_collection_id``
    (then named ``_resolve_project_id``) reads the ``collection_id`` from the
    path or the body, and a protected route with neither is refused by
    ``test_no_protected_endpoint_allows_optional_project_id``.
    That premise died twice over. ``require_scope()`` resolves the
    ``AccessProfile`` against the database before authorizing and demands no
    ``collection_id`` anywhere; and a titleholder whose authorized set is EMPTY had
    no legal value to put in the segment, so the routes were unreachable for
    exactly the subject §5.3 declares first-class.
    """
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]
    for template in (_LIST_TEMPLATE, _DETAIL_TEMPLATE, _SHARE_TEMPLATE, _FEEDBACK_TEMPLATE):
        assert template in paths, (
            f"{template!r} is not registered. Registered paths: {sorted(paths)!r}"
        )
    assert "get" in paths[_LIST_TEMPLATE]
    assert "get" in paths[_DETAIL_TEMPLATE]
    assert "patch" in paths[_DETAIL_TEMPLATE]
    assert "delete" in paths[_DETAIL_TEMPLATE]
    assert "post" in paths[_SHARE_TEMPLATE]
    assert "put" in paths[_FEEDBACK_TEMPLATE]
    assert "delete" not in paths[_FEEDBACK_TEMPLATE], (
        "clearing a vote is PUT {value: null}; a DELETE would be a second route with the same "
        "authz plumbing for the same idempotent operation (design D6)"
    )

    for template in (_LIST_TEMPLATE, _DETAIL_TEMPLATE, _SHARE_TEMPLATE, _FEEDBACK_TEMPLATE):
        # Checked against BOTH spellings — the current one (``collection_id``,
        # ADR-040 rename-restante) and the retired one (``project_id``).
        # Checking only the retired spelling would go vacuous the moment
        # someone re-nests a route using the NEW name instead of the old one:
        # the string "{project_id}" would correctly stay absent while
        # "{collection_id}" quietly reappeared, and this assertion would never
        # see it.
        assert "{project_id}" not in template and "{collection_id}" not in template, (
            f"{template!r} MUST NOT carry a collection segment: with an empty authorized set "
            f"there is no legal value for it, and the client has nothing to put there"
        )


def test_no_conversation_route_remains_under_the_collections_prefix() -> None:
    """spec §Scenario: no queda ninguna ruta de conversación anidada bajo collections (A3).

    RENAMED from ``test_no_conversation_route_remains_under_the_projects_prefix``
    (ADR-040 rename-restante, task 3.7) — and REWRITTEN, not just renamed. The
    prefix this test polices moved from ``/projects/{project_id}/`` to
    ``/collections/{collection_id}/`` in the SAME change (task 3.3). Renaming
    only the function name while leaving the body checking the OLD prefix
    would have been the exact vacuous-guard trap this change's own brief warns
    about: every path in the app is guaranteed to not start with a prefix
    nobody uses anymore, so the negative assertion would pass for free, and
    the setup assertion at the bottom (checking that the prefix still holds
    the SOURCES routes) would instead go RED for an unrelated reason — a
    ``still_nested`` list emptied by the rename, not by a real regression.
    Both assertions below are rewritten against the CURRENT prefix so the
    property they were written to protect — a route existing where it
    should not, or vanishing where it should not — is still something that
    can actually happen and therefore actually be caught.

    NEGATIVE CONTROL of the test above, and it is the one that matters. Without
    it, ADDING the five unnested routes and LEAVING the nested ones passes the
    whole scenario above, and the 403 that A3.2 exists to close stays alive
    through the old path.

    The ``sources`` routes stay nested and are NOT affected: the segment still
    authorizes CONTENT, where membership of the collection is exactly the right
    question. Asserting "no route under /collections/ at all" would therefore be
    wrong and would fail for the right reason on the wrong routes.
    """
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]

    for retired in (_RETIRED_NESTED_LIST_TEMPLATE, _RETIRED_NESTED_DETAIL_TEMPLATE):
        assert retired not in paths, (
            f"{retired!r} is STILL registered. A3 retires it; leaving it alive keeps the 403 "
            f"that locks the empty-set owner out of their own history"
        )

    nested_conversation_paths = [
        path
        for path in paths
        if path.startswith("/collections/{collection_id}/") and "conversation" in path
    ]
    assert nested_conversation_paths == [], (
        f"no conversation route may remain under the /collections/{{collection_id}}/ prefix; "
        f"only the sources routes belong there. Found: {nested_conversation_paths!r}"
    )

    still_nested = sorted(p for p in paths if p.startswith("/collections/{collection_id}/"))
    assert still_nested, (
        "setup: the /collections/{collection_id}/ prefix MUST still hold the sources routes, "
        "or this test would pass over an app that lost them too and nobody would notice"
    )


def test_conversation_routes_all_authorize_with_require_scope() -> None:
    """spec §Scenario: las cinco autorizan con require_scope y ninguna con require (A3).

    Read out of the closure CELL, the same technique
    ``test_destructive_route_authorization`` uses, rather than re-invoking the
    factory and hoping two calls compare equal.

    ``require()`` is excluded and not merely absent: it fail-closes without a
    ``collection_id``, so on a route that no longer carries one it would answer 403
    to EVERYBODY. ``require_org()`` and ``require_admin_subject()`` are
    admin-only and fail silently in the worse direction — green for whoever
    writes the route with an admin token, 403 for every Member.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    expected = {
        ("GET", _LIST_TEMPLATE): None,
        ("GET", _DETAIL_TEMPLATE): None,
        ("PATCH", _DETAIL_TEMPLATE): None,
        ("DELETE", _DETAIL_TEMPLATE): None,
        ("PUT", _FEEDBACK_TEMPLATE): None,
        ("POST", _SHARE_TEMPLATE): "compartir_conversaciones",
    }

    found: dict[tuple[str, str], Any] = {}
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods:
            key = (method, route.path)
            if key not in expected:
                continue
            qualnames = [
                getattr(d.call, "__qualname__", "") for d in route.dependant.dependencies if d.call
            ]
            assert any(q.startswith("require_scope.") for q in qualnames), (
                f"{method} {route.path} MUST authorize with require_scope(); got {qualnames!r}"
            )
            for forbidden in ("require.", "require_org.", "require_admin_subject."):
                assert not any(q.startswith(forbidden) for q in qualnames), (
                    f"{method} {route.path} MUST NOT authorize with {forbidden[:-1]}(); "
                    f"got {qualnames!r}"
                )
            dep = next(
                d
                for d in route.dependant.dependencies
                if getattr(d.call, "__qualname__", "").startswith("require_scope.")
            )
            call = dep.call
            freevars = call.__code__.co_freevars  # type: ignore[union-attr]
            closure = call.__closure__  # type: ignore[union-attr]
            assert closure is not None and "permission" in freevars
            found[key] = closure[freevars.index("permission")].cell_contents

    assert found == expected, (
        f"four of the five MUST demand NO named permission and POST .../share MUST demand "
        f"compartir_conversaciones; got {found!r}"
    )


def test_conversation_router_is_included_and_documented_in_openapi() -> None:
    """spec §Scenario: el router de conversaciones está incluido en la app.

    The four routes must document 401/403/404 (and 422 where there is input to
    validate). An endpoint whose OpenAPI claims only 200 is a contract the client
    generator will believe, and #2b-2 generates from this schema.

    The DELETE additionally documents 204 (success, no body) and 409 (a turn
    committed mid-delete, translated from a foreign-key conflict) — spec
    §handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio.
    """
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]
    expectations = (
        (_LIST_TEMPLATE, "get", {"401", "403", "422"}),
        (_DETAIL_TEMPLATE, "get", {"401", "403", "404", "422"}),
        (_DETAIL_TEMPLATE, "patch", {"401", "403", "404", "422"}),
        (_DETAIL_TEMPLATE, "delete", {"204", "401", "403", "404", "409", "422"}),
        (_SHARE_TEMPLATE, "post", {"401", "403", "404", "422"}),
        (_FEEDBACK_TEMPLATE, "put", {"401", "403", "404", "422"}),
    )
    for path, method, required in expectations:
        documented = set(paths[path][method]["responses"])
        missing = required - documented
        assert not missing, (
            f"{method.upper()} {path} does not document {sorted(missing)!r}; it documents "
            f"{sorted(documented)!r}"
        )


def test_conversation_routes_are_tagged_conversations() -> None:
    """The tag is what groups the four routes in the generated client and in the docs."""
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]
    for path, method in (
        (_LIST_TEMPLATE, "get"),
        (_DETAIL_TEMPLATE, "get"),
        (_DETAIL_TEMPLATE, "patch"),
        (_DETAIL_TEMPLATE, "delete"),
        (_SHARE_TEMPLATE, "post"),
    ):
        tags = paths[path][method].get("tags", [])
        assert "conversations" in tags, f"{method.upper()} {path} tags were {tags!r}"


# ---------------------------------------------------------------------------
# Bounds: limit and title
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("limit", [0, -1, 101, 1000])
def test_list_conversations_limit_out_of_range_returns_422(limit: int) -> None:
    """spec §Scenario: limit fuera de rango responde 422.

    Same bound as ``top_k`` (``gt=0, le=100``) and for the same reason: the value
    reaches ``LIMIT :limit`` in SQL, where ``0`` is a page of nothing and a
    negative makes Postgres raise — an unhandled 500 instead of a 422. The upper
    bound is an over-retrieval cost bound.
    """
    client, spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        resp = client.get(f"{_LIST_PATH}?limit={limit}", headers=_BEARER)
        _assert_problem_json(resp, 422)
        assert spy.business_statements == [], (
            f"a rejected limit MUST NOT reach the database; statements: {spy.statements!r}"
        )
    finally:
        _cleanup()


@pytest.mark.parametrize("limit", [0, -1, 101, 1000])
def test_detail_limit_out_of_range_returns_422(limit: int) -> None:
    """spec §Scenario: limit fuera de rango en el detalle responde 422."""
    client, spy = _make_client(_claims(), results=[[_HEADER_ROW], [], [_TURN_ROW]])
    try:
        resp = client.get(f"{_DETAIL_PATH}?limit={limit}", headers=_BEARER)
        _assert_problem_json(resp, 422)
        assert spy.business_statements == [], (
            f"a rejected limit MUST NOT reach the database; statements: {spy.statements!r}"
        )
    finally:
        _cleanup()


def test_list_and_detail_accept_the_documented_default_limits() -> None:
    """Triangulation for the two bound tests: the defaults are INSIDE the range.

    Without this, an implementation whose default fell outside its own bounds
    would satisfy every 422 assertion above while making the plain, parameterless
    request fail.
    """
    client, spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        resp = client.get(_LIST_PATH, headers=_BEARER)
        assert resp.status_code == 200, f"the default limit must be valid: {resp.text}"
        assert spy.business_statements, "the default request must have reached the database"
    finally:
        _cleanup()

    client, spy = _make_client(_claims(), results=[[_HEADER_ROW], [], [_TURN_ROW]])
    try:
        resp = client.get(_DETAIL_PATH, headers=_BEARER)
        assert resp.status_code == 200, f"the default detail limit must be valid: {resp.text}"
    finally:
        _cleanup()


@pytest.mark.parametrize("before", [-1, -100])
def test_detail_negative_before_returns_422(before: int) -> None:
    """The declared lower bound of the ``before`` cursor (``ge=0``) had no test.

    ``turn_index`` is base 0, so a negative cursor can only ever select the empty
    set — but it reaches ``turn_index < CAST(:before AS integer)`` as a bound
    parameter, and accepting it would mean the endpoint documents a bound in
    OpenAPI that it does not enforce. Same shape as the two ``limit`` bound tests
    above, including the "no SQL ran at all" half.
    """
    client, spy = _make_client(_claims(), results=[[_HEADER_ROW], [], [_TURN_ROW]])
    try:
        resp = client.get(f"{_DETAIL_PATH}?before={before}", headers=_BEARER)
        _assert_problem_json(resp, 422)
        assert spy.business_statements == [], (
            f"a rejected cursor MUST NOT reach the database; statements: {spy.statements!r}"
        )
    finally:
        _cleanup()


@pytest.mark.parametrize("title", ["", "   ", "\t\n", "x" * 81, "x" * 500])
def test_patch_conversation_invalid_title_returns_422_and_does_not_change_row(
    title: str,
) -> None:
    """spec §Scenario: un título vacío o sólo espacios responde 422.

    ``"   "`` is the case a bare ``min_length=1`` would let through: three
    characters, all whitespace, which is a blank title as far as any reader is
    concerned. The upper bound is ``CONVERSATION_TITLE_MAX_LEN``, imported from
    the title service so the derive rule and the rename rule cannot disagree.

    "and does not change the row" is asserted the only way a unit test honestly
    can: NO business statement was issued at all, so there was nothing that could
    have written.
    """
    client, spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        resp = client.patch(_DETAIL_PATH, json={"title": title}, headers=_BEARER)
        _assert_problem_json(resp, 422)
        assert spy.business_statements == [], (
            f"an invalid title MUST be rejected before any SQL runs; statements: {spy.statements!r}"
        )
    finally:
        _cleanup()


def test_patch_conversation_title_is_trimmed_before_persisting() -> None:
    """A valid title with surrounding whitespace is stored trimmed.

    Triangulation for the validator: it has to reject blank AND normalize the
    rest, otherwise ``"  Onboarding  "`` and ``"Onboarding"`` become two
    different stored titles for the same user intent.

    W5 — WHAT THIS TEST NOW OBSERVES. The load-bearing assertion is over the
    title the handler BOUND INTO THE SQL, read from ``spy.business_parameters``.
    The response body cannot prove anything here: it echoes the canned row this
    very test supplied, so it reads ``"Onboarding"`` whether the value was
    trimmed or not. Before the spy recorded ``parameters``, deleting
    ``_strip_title`` left this test green — verified by mutation — and no other
    test in the backend covers the trim.
    """
    client, spy = _make_client(
        _claims(),
        # EIGHT columns: the rename projects the same shape as the listing since
        # B2 (`48d6edc`) -- see `_RENAME_CONVERSATION_SQL`, whose outer SELECT is
        # identical to `_LIST_CONVERSATIONS_SQL`.
        results=[[(_CONVERSATION_ID, "Onboarding", _STAMP, 3, None, "general", [], 3)]],
    )
    try:
        resp = client.patch(_DETAIL_PATH, json={"title": "  Onboarding  "}, headers=_BEARER)
        assert resp.status_code == 200, resp.text
        # The canned row echoing back — kept for the response contract, and NOT
        # evidence about the trim (see the docstring).
        assert resp.json()["title"] == "Onboarding"

        assert spy.business_parameters, (
            f"no business statement was captured, so the assertion below would be vacuous; "
            f"statements: {spy.statements!r}"
        )
        bound = spy.business_parameters[0]
        assert bound["title"] == "Onboarding", (
            f"the handler bound {bound.get('title')!r} into the UPDATE. The title MUST be trimmed "
            f"BEFORE it reaches SQL, otherwise '  Onboarding  ' and 'Onboarding' become two "
            f"different stored titles for the same intent"
        )
    finally:
        _cleanup()


def test_patch_conversation_missing_title_returns_422() -> None:
    """``title`` is required — an empty body is a 422, never a no-op 200."""
    client, spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        resp = client.patch(_DETAIL_PATH, json={}, headers=_BEARER)
        _assert_problem_json(resp, 422)
        assert spy.business_statements == []
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# The projections leak nothing
# ---------------------------------------------------------------------------


def _walk_keys(value: Any) -> set[str]:
    """Collect every mapping key at every depth of a JSON document."""
    keys: set[str] = set()
    if isinstance(value, dict):
        keys.update(value.keys())
        for nested in value.values():
            keys |= _walk_keys(nested)
    elif isinstance(value, list):
        for item in value:
            keys |= _walk_keys(item)
    return keys


def test_conversation_responses_omit_owner_user_id_and_org_id() -> None:
    """spec §Scenario: ninguna respuesta de conversación filtra identidad ni tenant.

    Walked at EVERY depth, including the nested turn objects, because the field
    that leaks is rarely the one at the top level.

    ``owner_user_id`` is the OIDC subject of a real person: a stable, issuer-scoped
    identifier. Emitting it turns a conversation list into a directory of
    internal identifiers, lets a client correlate the same person across systems,
    and hands anyone who finds ANY write path the exact literal string needed to
    satisfy the policy's ``WITH CHECK``. ``org_id`` is a tenancy fact the client
    must not learn or echo. Neither is needed: RLS already scopes every list to
    the caller.
    """
    forbidden = {"owner_user_id", "org_id"}

    client, _ = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        list_body = client.get(_LIST_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    client, _ = _make_client(_claims(), results=[[_HEADER_ROW], [], [_TURN_ROW]])
    try:
        detail_body = client.get(_DETAIL_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    client, _ = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        patch_body = client.patch(
            _DETAIL_PATH, json={"title": "Onboarding RRHH"}, headers=_BEARER
        ).json()
    finally:
        _cleanup()

    client, _ = _make_client(_claims(), results=[[_FEEDBACK_ROW]])
    try:
        feedback_body = client.put(
            _FEEDBACK_PATH, json={"value": "down", "comment": "incompleta"}, headers=_BEARER
        ).json()
    finally:
        _cleanup()

    for name, body in (
        ("list", list_body),
        ("detail", detail_body),
        ("patch", patch_body),
        ("feedback", feedback_body),
    ):
        leaked = _walk_keys(body) & forbidden
        assert leaked == set(), f"the {name} response leaked {sorted(leaked)!r}: {body!r}"

    # Non-vacuous: the bodies really do carry the fields they are supposed to,
    # so the assertions above cannot be passing over empty documents.
    assert _walk_keys(list_body) >= {"conversations", "id", "title", "updated_at", "message_count"}
    assert _walk_keys(detail_body) >= {"turns", "turn_index", "confidence", "retrieval_agreement"}
    assert _walk_keys(patch_body) >= {"id", "title", "updated_at", "message_count"}
    assert feedback_body == {"message_id": _MESSAGE_ID, "value": "down", "comment": "incompleta"}


def test_detail_turn_carries_both_confidence_fields() -> None:
    """Both confidence fields are emitted on every turn, with the same value.

    ``confidence`` is deprecated and cannot be dropped: an already-open tab reads
    an absent field as ``undefined``, the ``confidence !== null`` guard is then
    true, and ``confidence.toFixed(2)`` throws.
    """
    client, _ = _make_client(_claims(), results=[[_HEADER_ROW], [], [_TURN_ROW]])
    try:
        body = client.get(_DETAIL_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    turn = body["turns"][0]
    assert turn["confidence"] == pytest.approx(0.78)
    assert turn["retrieval_agreement"] == pytest.approx(0.78)


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion D8/D9/D10 — the frozen read contract
# ---------------------------------------------------------------------------

_AREA_TEC = "a1111111-1111-1111-1111-111111111111"
_AREA_MKT = "a2222222-2222-2222-2222-222222222222"


def test_list_item_and_rename_body_carry_exactly_the_projection_keys() -> None:
    """spec §Scenario: listado devuelve la proyección angosta (cuerpo modificado).

    The list row and the PATCH body are ONE schema: ``scope_entries`` and
    ``access_state`` replaced ``area_id``/``area_name`` on both, and the General
    row carries ``scope_entries: []`` explicitly.
    """
    expected = {
        "id",
        "title",
        "updated_at",
        "message_count",
        "project_id",
        "scope_kind",
        "scope_entries",
        "access_state",
    }
    client, _ = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        item = client.get(_LIST_PATH, headers=_BEARER).json()["conversations"][0]
    finally:
        _cleanup()
    client, _ = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        patched = client.patch(_DETAIL_PATH, json={"title": "Onboarding RRHH"}, headers=_BEARER)
    finally:
        _cleanup()

    assert set(item) == expected, sorted(item)
    assert set(patched.json()) == expected, sorted(patched.json())
    assert item["scope_entries"] == [] and item["access_state"] == "ok", item


def test_detail_reports_access_state_scope_availability_and_hidden_markers() -> None:
    """D8 + D10 over the wire, with the reader's REAL availability rule.

    The reader holds ``Tecnología`` whole and nothing of ``Marketing``, so the
    two entries report ``available`` true and false in persisted order. The
    page mixes a visible turn and a hidden marker whose six content fields are
    ``null`` — ``sources`` included, ``null`` and not ``[]``. There is NO
    top-level ``scope_kind``/``area_id`` any more: the scope is ``scope``.
    """
    from mobeats_kb.ports.identity_port import AccessProfile

    reader = AccessProfile(
        is_admin=False,
        collection_ids=("col-tec",),
        area_collection_ids={_AREA_TEC: ("col-tec",)},
    )
    header = (_CONVERSATION_ID, "Mixta", _STAMP, "selection", 2, 1)
    entries = [(_AREA_TEC, None, "Tecnología"), (_AREA_MKT, ["confidencial"], "Marketing")]
    hidden_row = ("m-hidden", 1, True, None, None, None, None, None, None, _STAMP, None, None)
    client, _ = _make_client(
        _claims_with_access(reader), results=[[header], entries, [hidden_row, _TURN_ROW]]
    )
    try:
        resp = client.get(_DETAIL_PATH, headers=_BEARER)
    finally:
        _cleanup()

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"id", "title", "updated_at", "access_state", "scope", "turns"}, sorted(
        body
    )
    assert body["access_state"] == "partial"
    assert body["scope"] == {
        "kind": "selection",
        "entries": [
            {
                "area_id": _AREA_TEC,
                "area_name": "Tecnología",
                "sensitivities": None,
                "available": True,
            },
            {
                "area_id": _AREA_MKT,
                "area_name": "Marketing",
                "sensitivities": ["confidencial"],
                "available": False,
            },
        ],
    }, body["scope"]
    visible, hidden = body["turns"]
    assert visible["hidden"] is False and visible["question"] == "¿Qué es un acorde?"
    assert hidden == {
        "id": "m-hidden",
        "turn_index": 1,
        "hidden": True,
        "question": None,
        "answer": None,
        "confidence": None,
        "retrieval_agreement": None,
        "sources": None,
        "usage": None,
        "created_at": hidden["created_at"],
        # streaming-e-hilo-de-conversacion D6: a marker carries no vote either.
        "feedback": None,
    }, hidden


def test_conversation_reads_bind_the_readers_current_readable_set() -> None:
    """D8: ``:readable`` is ``authorized.profile.collection_ids``, bound on every read.

    Not the request's authorized scope and not a cached value: the reader's
    CURRENT set, so a revoked folder hides its turns on the very next read.
    """
    from mobeats_kb.ports.identity_port import AccessProfile

    reader = AccessProfile(is_admin=False, collection_ids=("col-b", "col-a"))
    cases = (
        ("list", "get", _LIST_PATH, [[_SUMMARY_ROW]]),
        ("detail", "get", _DETAIL_PATH, [[_HEADER_ROW], [], [_TURN_ROW]]),
        ("rename", "patch", _DETAIL_PATH, [[_SUMMARY_ROW]]),
    )
    for name, method, path, results in cases:
        client, spy = _make_client(_claims_with_access(reader), results=results)
        try:
            resp = (
                client.patch(path, json={"title": "t"}, headers=_BEARER)
                if method == "patch"
                else client.get(path, headers=_BEARER)
            )
        finally:
            _cleanup()
        assert resp.status_code == 200, f"{name}: {resp.text}"
        bound = [p["readable"] for p in spy.business_parameters if p and "readable" in p]
        assert bound, f"{name}: no statement bound :readable; {spy.business_parameters!r}"
        assert all(value == ["col-b", "col-a"] for value in bound), f"{name}: {bound!r}"


# ---------------------------------------------------------------------------
# `usage` is gated by `ver_consumo` — Admin sees it by exception, not by rule
# ---------------------------------------------------------------------------
#
# `is_permission_granted` returns `not is_admin and permission in
# platform_permissions` for every platform key (access_resolution.py) — an
# Admin can NEVER hold `ver_consumo`, it is inapplicable to that subject, not
# toggled off. Gating `usage` on the permission ALONE would therefore hide it
# from every Admin, which removes something the Admin has today. The rule
# this router applies is `ver_consumo OR is_admin`, and it lives HERE (the
# consumption gate), not in `is_permission_granted` or
# `resolve_platform_permissions`: generalizing it there would mean "an Admin
# holds every platform permission", which is exactly the escalation
# `test_admin_subject_does_not_hold_member_platform_permissions` (PR2b) and
# §6.4 both forbid.


#: `_HEADER_ROW` (module-level, 3 columns) predates B2's widened detail
#: projection and is STALE against `get_own_detail` (`scope_kind`/`area_id`
#: now read `header[3]`/`header[4]`) — using it here raises `IndexError`, not
#: a permission mismatch, in EVERY test that hits this route, including the
#: pre-existing `test_detail_turn_carries_both_confidence_fields` above. That
#: breakage is unrelated to this gate and out of scope for this change (fixing
#: the shared constant touches every caller); this local 5-column row sidesteps
#: it for the three tests below without touching the shared fixture.
_HEADER_ROW_WITH_SCOPE = (_CONVERSATION_ID, "Onboarding RRHH", _STAMP, "general", 1, 1)


def _claims_with_access(access: Any, *, sub: str = "auth0|owner-a") -> Claims:
    """`Claims` carrying an explicit `AccessProfile`, bypassing role translation.

    Same pattern as `_scope_claims` in `test_require_dependency.py`:
    `object.__setattr__` because `Claims` is a frozen dataclass, and
    `_legacy_access_profile` prefers an explicit `kb_access` over its
    role-based translation (see its docstring) — which is what lets this
    Member/Admin distinction reach the handler at all.
    """
    claims = Claims(
        sub=sub,
        org_id=_ORG_ID,
        project_ids=(),
        roles={},
        jti="jti-usage-gate",
        exp=9_999_999_999,
    )
    object.__setattr__(claims, "kb_access", access)
    return claims


def test_usage_fields_absent_when_permission_is_off() -> None:
    """Miembro SIN `ver_consumo`: `usage` viaja `null`, aunque el turno lo tenga.

    `_TURN_ROW` trae `usage={"total_tokens": 42}` — un valor no vacio persistido
    — asi que este test falla si el gate no corre: no es una asercion de
    ausencia vacua, el instrumento (`_TURN_ROW`) SI tiene algo que ocultar.
    """
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS
    from mobeats_kb.ports.identity_port import AccessProfile

    granted = tuple(k for k in PLATFORM_PERMISSION_KEYS if k != "ver_consumo")
    member_without = AccessProfile(is_admin=False, collection_ids=(), platform_permissions=granted)
    client, _ = _make_client(
        _claims_with_access(member_without), results=[[_HEADER_ROW_WITH_SCOPE], [], [_TURN_ROW]]
    )
    try:
        body = client.get(_DETAIL_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    assert body["turns"][0]["usage"] is None, (
        f"Miembro sin ver_consumo NO MUST ver usage; got {body['turns'][0]['usage']!r}"
    )


def test_usage_fields_present_when_permission_is_on() -> None:
    """Miembro CON `ver_consumo`: `usage` viaja tal cual se persistio."""
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS
    from mobeats_kb.ports.identity_port import AccessProfile

    member_with = AccessProfile(
        is_admin=False, collection_ids=(), platform_permissions=PLATFORM_PERMISSION_KEYS
    )
    client, _ = _make_client(
        _claims_with_access(member_with), results=[[_HEADER_ROW_WITH_SCOPE], [], [_TURN_ROW]]
    )
    try:
        body = client.get(_DETAIL_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    assert body["turns"][0]["usage"] == {"total_tokens": 42}


def test_usage_fields_present_for_admin_even_without_the_permission() -> None:
    """Admin VE `usage` SIEMPRE — la excepcion declarada, no una generalizacion.

    Un Admin nunca tiene `ver_consumo` concedido (es inaplicable, no apagado:
    `is_permission_granted` corta por `is_admin` antes de mirar la tupla), asi
    que gatear SOLO por el permiso le quitaria al Admin algo que hoy tiene.
    """
    from mobeats_kb.ports.identity_port import AccessProfile

    admin = AccessProfile(is_admin=True, collection_ids=(), admin_permissions=())
    client, _ = _make_client(
        _claims_with_access(admin), results=[[_HEADER_ROW_WITH_SCOPE], [], [_TURN_ROW]]
    )
    try:
        body = client.get(_DETAIL_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    assert body["turns"][0]["usage"] == {"total_tokens": 42}


# ---------------------------------------------------------------------------
# Authorization and the GUC
# ---------------------------------------------------------------------------


def test_conversation_routes_without_token_return_401() -> None:
    """No credentials at all is a 401, never a 403 and never an empty 200."""
    for path, method in ((_LIST_PATH, "get"), (_DETAIL_PATH, "get"), (_DETAIL_PATH, "patch")):
        client, spy = _make_client(None)
        try:
            resp = (
                client.patch(path, json={"title": "x"}, headers=_BEARER)
                if method == "patch"
                else client.get(path, headers=_BEARER)
            )
            _assert_problem_json(resp, 401)
            assert spy.business_statements == []
        finally:
            _cleanup()


def test_conversation_routes_with_viewer_role_are_allowed() -> None:
    """spec §renombrado-de-conversacion-propia-no-exige-permiso-nombrado.

    All the owner-scoped routes authorize with NO named permission, INCLUDING
    the ``PATCH``, and that is a RULE and not a per-route deviation. A named
    write capability in this codebase gates changes to the collection's SHARED
    knowledge — sources, documents. The title of your own conversation is not
    shared knowledge, and the real boundary is ``owner_user_id``, enforced by
    the database. Demanding one would leave a read-only subject with
    conversations it can create and cannot title.
    """
    viewer = _claims(roles={_PROJECT_ID: "viewer"})

    client, _ = _make_client(viewer, results=[[_SUMMARY_ROW]])
    try:
        assert client.get(_LIST_PATH, headers=_BEARER).status_code == 200
    finally:
        _cleanup()

    client, _ = _make_client(viewer, results=[[_SUMMARY_ROW]])
    try:
        resp = client.patch(_DETAIL_PATH, json={"title": "Renamed by viewer"}, headers=_BEARER)
        assert resp.status_code == 200, (
            f"a viewer MUST be able to rename its own conversation (Action.READ, Q1/D5): "
            f"{resp.text}"
        )
    finally:
        _cleanup()


def test_conversation_routes_do_not_403_on_collection_membership() -> None:
    """spec §Scenario: el dueño sin ninguna colección autorizada puede abrir/renombrar/borrar (A3).

    Re-pointed from ``test_conversation_route_with_foreign_project_id_returns_403``,
    which is NOT EXPRESSIBLE any more: there is no ``collection_id`` in these paths
    to make foreign. The 403-on-foreign-collection rule survives untouched for
    the CONTENT routes (``GET|POST /collections/{collection_id}/sources``), where
    membership of the collection is exactly the right question, and
    ``test_require_dependency`` guards it there.

    What replaces it is the property A3 buys, asserted at the cheapest level
    that can see it: with ``rbac.authorize`` raising ``ForbiddenError`` for every
    collection — which is EXACTLY what an empty ``profile.collection_ids``
    produces — all four owner-scoped routes still answer 2xx. Put ``require()``
    back on any of them and this goes red immediately, because that factory
    routes through ``authorize`` and this one does not.

    The behavioural twin over a real Postgres is
    ``test_owner_with_an_empty_authorized_set_completes_the_full_conversation_lifecycle``;
    neither replaces the other, and this half is the one that cannot self-skip
    when Docker is down.
    """
    # `raise_forbidden=True` arms `rbac.authorize`, the entry point `require()`
    # uses. `require_scope()` calls `authorize_scope` instead, so a route on the
    # right factory never reaches the armed one.
    client, spy = _make_client(
        _claims(project_ids=()), results=[[_SUMMARY_ROW]], raise_forbidden=True
    )
    try:
        listing = client.get(_LIST_PATH, headers=_BEARER)
        assert listing.status_code == 200, (
            f"the person-scoped listing MUST NOT depend on collection membership: {listing.text}"
        )
        assert spy.business_statements, (
            "and it MUST actually reach the database, or this test would pass over a route "
            "that answered 200 without doing anything"
        )
    finally:
        _cleanup()

    client, _ = _make_client(
        _claims(project_ids=()), results=[[_HEADER_ROW], [], [_TURN_ROW]], raise_forbidden=True
    )
    try:
        detail = client.get(_DETAIL_PATH, headers=_BEARER)
        assert detail.status_code == 200, f"detail: {detail.text}"
    finally:
        _cleanup()

    client, _ = _make_client(
        _claims(project_ids=()), results=[[_SUMMARY_ROW]], raise_forbidden=True
    )
    try:
        renamed = client.patch(_DETAIL_PATH, json={"title": "Mine"}, headers=_BEARER)
        assert renamed.status_code == 200, f"rename: {renamed.text}"
    finally:
        _cleanup()

    client, _ = _make_client(
        _claims(project_ids=()),
        results=[[(_CONVERSATION_ID,)], [(), (), ()], [], [_DELETED_ROW]],
        raise_forbidden=True,
    )
    try:
        deleted = client.delete(_DETAIL_PATH, headers=_BEARER)
        assert deleted.status_code == 204, (
            f"the owner of an EMPTY authorized set MUST be able to delete what is theirs — a "
            f"row they can create and never destroy is the 'permanently undeletable row' this "
            f"module already declares actively WRONG: {deleted.text}"
        )
    finally:
        _cleanup()


def test_conversation_handlers_set_guc_before_any_conversation_sql() -> None:
    """spec §Scenario: el GUC se setea antes del primer SQL de conversación.

    Shape borrowed from ``test_set_tenant_guc_called_before_semantic_search``.
    The statement spy sits on the connection the handler receives, so the
    assertion is over the real ORDER of what was executed, not over a call to a
    mock.

    LOS DOS GUCs son requeridos antes de la primera sentencia de negocio, no
    solo el de org: las politicas de conversaciones comparan contra
    ``app.current_user_id``, asi que una sentencia de negocio emitida despues del
    GUC de org pero antes del de usuario leeria CERO filas y se veria como una
    lista vacia.

    (Eran TRES hasta PR2b: ``app.current_project_ids`` se retiro en 2b.4 por
    decorativo — ninguna politica lo leia — y porque su valor dejo de significar
    algo con el drop de ``role_grants``.)
    """
    cases = (
        ("list", _LIST_PATH, "get", [[_SUMMARY_ROW]]),
        ("detail", _DETAIL_PATH, "get", [[_HEADER_ROW], [], [_TURN_ROW]]),
        ("rename", _DETAIL_PATH, "patch", [[_SUMMARY_ROW]]),
        # streaming-e-hilo-de-conversacion D6: the vote follows the same composition root.
        ("feedback", _FEEDBACK_PATH, "put", [[_FEEDBACK_ROW]]),
    )
    for name, path, method, results in cases:
        client, spy = _make_client(_claims(), results=results)
        try:
            if method == "patch":
                resp = client.patch(path, json={"title": "Onboarding RRHH"}, headers=_BEARER)
            elif method == "put":
                resp = client.put(
                    path, json={"value": "down", "comment": "incompleta"}, headers=_BEARER
                )
            else:
                resp = client.get(path, headers=_BEARER)
            assert resp.status_code == 200, f"{name}: {resp.text}"
        finally:
            _cleanup()

        assert len(spy.guc_statements) == 2, (
            f"{name}: expected BOTH tenant GUCs to be armed, got {spy.guc_statements!r}"
        )
        assert not [s for s in spy.guc_statements if "app.current_project_ids" in s], (
            f"{name}: `app.current_project_ids` se retiro en PR2b y NO debe volver"
        )
        assert spy.business_statements, (
            f"{name}: no business statement was captured — the spy did not hook and the ordering "
            f"assertion below would be vacuous. Statements: {spy.statements!r}"
        )
        first_business = spy.statements.index(spy.business_statements[0])
        last_guc = max(spy.statements.index(s) for s in spy.guc_statements)
        assert last_guc < first_business, (
            f"{name}: set_tenant_guc MUST complete before the first business statement. Order: "
            f"{spy.statements!r}"
        )
        assert "app.current_user_id" in " ".join(spy.guc_statements), (
            f"{name}: the user GUC is the one the conversation policies read; it was not set. "
            f"GUCs: {spy.guc_statements!r}"
        )

    # The delete handler's first business statement is the GATE
    # (SELECT ... FOR UPDATE), not a plain read — this SAME assertion,
    # extended to the fourth route (design D2). Canned results: the gate
    # matches one row, the child delete affects 3 dummy rows (rowcount only,
    # no RETURNING), the parent delete's RETURNING produces one row.
    client, spy = _make_client(
        _claims(),
        results=[[(_CONVERSATION_ID,)], [(), (), ()], [], [_DELETED_ROW]],
    )
    try:
        resp = client.delete(_DETAIL_PATH, headers=_BEARER)
        assert resp.status_code == 204, f"delete: {resp.text}"
    finally:
        _cleanup()

    assert len(spy.guc_statements) == 2, (
        f"delete: expected BOTH tenant GUCs to be armed, got {spy.guc_statements!r}"
    )
    assert not [s for s in spy.guc_statements if "app.current_project_ids" in s], (
        "delete: `app.current_project_ids` se retiro en PR2b y NO debe volver"
    )
    assert spy.business_statements, (
        f"delete: no business statement was captured — the spy did not hook and the ordering "
        f"assertion below would be vacuous. Statements: {spy.statements!r}"
    )
    first_business = spy.statements.index(spy.business_statements[0])
    last_guc = max(spy.statements.index(s) for s in spy.guc_statements)
    assert last_guc < first_business, (
        f"delete: set_tenant_guc MUST complete before the gate, which is the first business "
        f"statement of the delete handler. Order: {spy.statements!r}"
    )
    assert "FOR UPDATE" in spy.business_statements[0].upper(), (
        f"delete: the first business statement MUST be the gate (SELECT ... FOR UPDATE); got "
        f"{spy.business_statements[0]!r}"
    )


def test_conversation_handlers_ignore_client_supplied_org_id() -> None:
    """spec §Scenario: el org_id de la respuesta nunca proviene del cliente.

    A query string trying to force ``org_id`` changes nothing: the value that
    reaches the GUC comes from the verified claims, and the response is identical
    to the same request without the parameter.
    """
    client, spy_plain = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        plain = client.get(_LIST_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    client, spy_forged = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        forged = client.get(
            f"{_LIST_PATH}?org_id={uuid.uuid4()}&owner_user_id=auth0%7Csomebody-else",
            headers=_BEARER,
        ).json()
    finally:
        _cleanup()

    assert plain == forged, (
        f"a client-supplied org_id/owner_user_id changed the response: {plain!r} vs {forged!r}"
    )
    forged_gucs = " ".join(spy_forged.guc_statements)
    assert "set_config" in forged_gucs
    assert spy_plain.guc_statements == spy_forged.guc_statements, (
        "the GUC statements must be identical regardless of what the client sent"
    )

    # In the delete too: a forged org_id/owner_user_id in the query string MUST NOT
    # change what is bound into the tenant GUCs. `project_id` is unaffected —
    # it comes from the path, which the query string cannot forge.
    delete_results = [[(_CONVERSATION_ID,)], [(), (), ()], [], [_DELETED_ROW]]
    client, spy_plain_delete = _make_client(_claims(), results=list(delete_results))
    try:
        plain_delete = client.delete(_DETAIL_PATH, headers=_BEARER)
    finally:
        _cleanup()

    client, spy_forged_delete = _make_client(_claims(), results=list(delete_results))
    try:
        forged_delete = client.delete(
            f"{_DETAIL_PATH}?org_id={uuid.uuid4()}&owner_user_id=auth0%7Csomebody-else",
            headers=_BEARER,
        )
    finally:
        _cleanup()

    assert plain_delete.status_code == 204, plain_delete.text
    assert forged_delete.status_code == 204, forged_delete.text
    assert spy_plain_delete.guc_statements == spy_forged_delete.guc_statements, (
        "delete: the GUC statements must be identical regardless of what the client sent"
    )


# ---------------------------------------------------------------------------
# The schema module keeps one owner for the title length
# ---------------------------------------------------------------------------


def test_rename_schema_imports_the_title_length_constant() -> None:
    """design Decision 11: ONE owner for the maximum title length.

    The router derives titles with ``CONVERSATION_TITLE_MAX_LEN`` and the rename
    schema caps them with the same constant. A second, hand-copied number here
    would let the server derive a title the client cannot send back unchanged —
    a 422 on a value the server itself produced.
    """
    from mobeats_kb.api.schemas.conversations import RenameConversationRequest
    from mobeats_kb.application.services.conversation_title import CONVERSATION_TITLE_MAX_LEN

    field = RenameConversationRequest.model_fields["title"]
    constraints = [
        getattr(meta, "max_length", None)
        for meta in field.metadata
        if getattr(meta, "max_length", None) is not None
    ]
    assert constraints == [CONVERSATION_TITLE_MAX_LEN], (
        f"RenameConversationRequest.title's max_length MUST be CONVERSATION_TITLE_MAX_LEN "
        f"({CONVERSATION_TITLE_MAX_LEN}); found {constraints!r}"
    )


def test_conversation_schemas_declare_no_identity_or_tenancy_fields() -> None:
    """Structural counterpart to the response-body walk: no schema even HAS the fields.

    The body walk proves nothing leaked for the rows those tests used. This
    proves the models could not leak for ANY row, which is the invariant that
    survives a new fixture.
    """
    from mobeats_kb.api.schemas import conversations as schemas

    forbidden = {"owner_user_id", "org_id"}
    for name in (
        "ConversationSummaryOut",
        "ListConversationsResponse",
        "ConversationTurnOut",
        "ConversationDetailResponse",
        "RenameConversationRequest",
    ):
        model = getattr(schemas, name)
        declared = set(model.model_fields)
        leaked = declared & forbidden
        assert leaked == set(), f"{name} declares {sorted(leaked)!r}"


def test_invisible_conversation_returns_404_not_403() -> None:
    """spec §conversacion-invisible-por-rls-responde-404-no-403 — the container-free half.

    The port returns ``None`` when there is no conversation visible to this
    caller, which covers BOTH "does not exist" and "belongs to somebody else":
    RLS makes the two indistinguishable, and so must the response. A 403 would
    confirm the row exists and turn the endpoint into an existence oracle over
    other people's conversations.

    A fake connection returning no rows reproduces exactly what RLS produces, so
    the STATUS CODE rule is provable with no container. What still needs Postgres
    is that RLS really does hide owner B's row
    (``test_other_owner_conversation_returns_404_on_get_and_patch``); this test
    covers the mapping, that one covers the filtering.

    RED WAS OBSERVED BY MUTATION on the real tree: both ``HTTPException(404,
    ...)`` calls in the router were changed to 403, this test failed on both
    routes, and they were restored.
    """
    for method in ("get", "patch"):
        client, spy = _make_client(_claims(), results=[[]])
        try:
            resp = (
                client.patch(_DETAIL_PATH, json={"title": "Renamed"}, headers=_BEARER)
                if method == "patch"
                else client.get(_DETAIL_PATH, headers=_BEARER)
            )
            body = _assert_problem_json(resp, 404)
            assert body["detail"] == "The requested resource was not found.", (
                f"{method}: the 404 body MUST be the generic one, so an unknown id and a foreign "
                f"id are indistinguishable. Got: {body!r}"
            )
            # Non-vacuous: the handler really did query before answering 404, so
            # this is the RLS-filtered path and not an early rejection.
            assert spy.business_statements, (
                f"{method}: the handler must have issued its read before answering 404; "
                f"statements: {spy.statements!r}"
            )
        finally:
            _cleanup()


def test_nonexistent_and_foreign_conversation_bodies_are_identical() -> None:
    """Two different ids, one indistinguishable answer.

    Asserted on the whole body except ``instance`` (which echoes the request path
    and therefore differs by construction). If a future handler ever added "no
    such conversation" versus "not yours" detail text, this fails — which is the
    point: the discriminating field IS the leak.
    """
    first_id = str(uuid.uuid4())
    second_id = str(uuid.uuid4())
    bodies = []
    for conversation_id in (first_id, second_id):
        client, _ = _make_client(_claims(), results=[[]])
        try:
            resp = client.get(
                f"/collections/{_PROJECT_ID}/conversations/{conversation_id}", headers=_BEARER
            )
            body = _assert_problem_json(resp, 404)
            body.pop("instance")
            bodies.append(body)
        finally:
            _cleanup()

    assert bodies[0] == bodies[1], (
        f"an unknown conversation and a foreign one must be indistinguishable apart from the "
        f"echoed path; got {bodies[0]!r} vs {bodies[1]!r}"
    )


# ---------------------------------------------------------------------------
# conversation-hard-delete — the fourth route (DELETE), container-free half
# ---------------------------------------------------------------------------


def test_delete_gate_miss_rolls_back_and_never_commits() -> None:
    """spec §Scenario: la compuerta sin match hace ROLLBACK y nunca commitea.

    The gate's ``SELECT ... FOR UPDATE`` matches no row ⇒ ``delete_own``
    returns ``None`` ⇒ the handler raises 404 INSIDE ``session.begin()``
    (design D5's declared deviation from the other three handlers, which
    raise AFTER their block closes). That exception MUST propagate through
    the transaction context manager as a ROLLBACK — ``__aexit__`` invoked
    with a non-``None`` exception type — never a clean COMMIT exit.
    """
    client, spy, begin_ctx = _make_delete_client(_claims(), results=[[]])
    try:
        resp = client.delete(_DETAIL_PATH, headers=_BEARER)
        _assert_problem_json(resp, 404)
    finally:
        _cleanup()

    assert spy.business_statements, (
        f"the gate must have been issued before the 404; statements: {spy.statements!r}"
    )
    assert len(spy.business_statements) == 1, (
        f"a gate miss MUST NOT issue either delete statement; statements: "
        f"{spy.business_statements!r}"
    )
    assert begin_ctx.__aexit__.await_args is not None, (
        "session.begin()'s __aexit__ was never invoked — the handler never opened or never "
        "closed the transaction block"
    )
    exc_type = begin_ctx.__aexit__.await_args.args[0]
    assert exc_type is not None, (
        f"a gate miss MUST exit the transaction via a propagated exception (ROLLBACK), never a "
        f"clean exit (COMMIT); __aexit__ was called with {begin_ctx.__aexit__.await_args.args!r}"
    )


def test_delete_executes_gate_before_any_destructive_statement() -> None:
    """spec §Scenario: la compuerta corre antes de cualquier statement destructivo.

    Statement recorder over a successful delete: the gate (``SELECT ... FOR
    UPDATE``) is the FIRST business statement, the two DELETEs come after
    (child before parent), and no DELETE appears before the gate.
    """
    client, spy, _begin_ctx = _make_delete_client(
        _claims(),
        results=[[(_CONVERSATION_ID,)], [(), (), ()], [], [_DELETED_ROW]],
    )
    try:
        resp = client.delete(_DETAIL_PATH, headers=_BEARER)
        assert resp.status_code == 204, resp.text
    finally:
        _cleanup()

    # FOUR since `a6b7c8d9e0f1` (design D7): the scope entries are a second child,
    # deleted explicitly between the turns and the parent — the FK is NO ACTION.
    assert len(spy.business_statements) == 4, (
        f"expected exactly 4 business statements (gate, turn delete, entry delete, parent "
        f"delete); got {spy.business_statements!r}"
    )
    gate_sql, child_sql, entries_sql, parent_sql = (s.upper() for s in spy.business_statements)
    assert "DELETE" in entries_sql and "CONVERSATION_SCOPE_ENTRIES" in entries_sql, (
        f"the third business statement MUST be the entry delete: {spy.business_statements[2]!r}"
    )
    assert "SELECT" in gate_sql and "FOR UPDATE" in gate_sql, (
        f"the first business statement MUST be the gate: {spy.business_statements[0]!r}"
    )
    assert "DELETE" in child_sql and "CONVERSATION_MESSAGES" in child_sql, (
        f"the second business statement MUST be the child delete: {spy.business_statements[1]!r}"
    )
    assert "DELETE" in parent_sql and "FROM CONVERSATIONS" in parent_sql, (
        f"the fourth business statement MUST be the parent delete: {spy.business_statements[3]!r}"
    )
    delete_indexes = [i for i, sql in enumerate(spy.business_statements) if "DELETE" in sql.upper()]
    assert min(delete_indexes) > 0, (
        f"no DELETE may appear before the gate; statements: {spy.business_statements!r}"
    )


def test_delete_conversation_with_malformed_uuid_returns_404_and_destroys_nothing() -> None:
    """spec §Scenario: un conversation_id malformado responde 404 y no destruye nada.

    ``_canonical_conversation_id`` parses the path parameter BEFORE the
    transaction opens (unchanged from the read/rename handlers), so a
    malformed id never even reaches the gate: zero business statements.
    """
    malformed = "not-a-uuid-at-all"
    client, spy = _make_client(_claims())
    try:
        resp = client.delete(f"/conversations/{malformed}", headers=_BEARER)
        _assert_problem_json(resp, 404)
        assert spy.business_statements == [], (
            f"a malformed id MUST NOT reach the database; statements: {spy.statements!r}"
        )
    finally:
        _cleanup()


def test_delete_conversation_translates_fk_violation_to_409_not_500() -> None:
    """spec §Scenario: un 23503 del lado del borrado responde 409, no 500.

    Design D3's mirror case: expected UNREACHABLE under the gate's
    ``FOR UPDATE`` lock (a turn cannot commit mid-delete without the parent
    delete's own statement having already blocked on it — see mutation M2's
    reverse-interleave executioner in ``tests/integration/test_query_persists_turn.py``
    for the ONE way this becomes reachable). It is translated anyway: three
    lines against a paged 500 if that reasoning is ever wrong.

    Patches ``PostgresConversationRepository.delete_own`` directly (same
    technique ``test_turn_persistence_failure_is_not_reported_as_saved`` in
    ``tests/integration/test_query_persists_turn.py`` uses) rather than
    threading a fake SQLSTATE through ``_SpyConnection``: this test's job is
    the ROUTER's MAPPING, not the adapter's OWN SQLSTATE detection — which is
    unreachable in series for the same reason ``test_a_turn_index_conflict_is_a_409_and_not_a_500``
    (``tests/unit/test_query_router_conversation.py``) declares the ``/query``
    side's race uncovered here and leaves it to mutation M2 instead.
    """
    from unittest.mock import patch

    from mobeats_kb.ports.conversation_repository_port import ConversationVanishedError

    client, spy, begin_ctx = _make_delete_client(_claims())
    vanished = ConversationVanishedError(
        "a turn committed to this conversation while the delete was in progress"
    )
    try:
        with patch(
            "mobeats_kb.infrastructure.persistence.postgres.conversation_repository"
            ".PostgresConversationRepository.delete_own",
            new=AsyncMock(side_effect=vanished),
        ):
            resp = client.delete(_DETAIL_PATH, headers=_BEARER)
        _assert_problem_json(resp, 409)
    finally:
        _cleanup()

    assert begin_ctx.__aexit__.await_args is not None
    exc_type = begin_ctx.__aexit__.await_args.args[0]
    assert exc_type is not None, (
        "a translated FK conflict MUST roll back (propagate out of "
        f"session.begin()), never commit; __aexit__ was called with "
        f"{begin_ctx.__aexit__.await_args.args!r}"
    )


def test_owner_scoped_handlers_demand_no_named_permission() -> None:
    """spec §autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones.

    A RULE, not three scattered per-route deviation notes (design D4): every
    owner-scoped handler — the four conversation routes plus ``POST /query`` —
    authorizes WITHOUT demanding a named permission.

    PR2b REEXPRESO LA REGLA SIN DEBILITARLA. Decia "todos autorizan con
    ``Action.READ``", el tier mas bajo de una escalera monotona. Esa escalera se
    retiro (ver ``RbacService``), asi que la misma propiedad se escribe hoy como
    ``require()`` sin ``permission``: la decision de autorizacion de estas rutas
    es la pertenencia de la coleccion al conjunto resuelto y nada mas. Es la
    AUSENCIA de un eje de capacidad, no el peldano mas bajo de uno — y el borde
    resultante es identico, porque en los dos casos lo unico que protege la fila
    es RLS sobre ``owner_user_id``.

    OJO CON EL DETALLE QUE VOLVERIA VACUO A ESTE TEST SI SE COPIA MAL: la free
    variable del closure se llama ahora ``permission``, no ``action``. Leyendo la
    vieja, ``_required_permission`` devolveria ``None`` para TODAS las rutas — y
    ``None`` es justo lo que "sin permiso nombrado" esperaria, asi que el test
    quedaria VERDE sin haber leido nada. Por eso el sentinel es explicito
    (``_NO_PERMISSION``) y hay una asercion de que la free variable existe.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    _NO_PERMISSION = "<none>"

    def _walk(dependant: Any) -> Any:
        stack = list(dependant.dependencies)
        while stack:
            dep = stack.pop()
            yield dep
            stack.extend(dep.dependencies)

    def _required_permission(route: APIRoute) -> str | None:
        for dep in _walk(route.dependant):
            call = getattr(dep, "call", None)
            qn = getattr(call, "__qualname__", "")
            # BOTH factories, and that is not a widening of the rule -- it is
            # what keeps the rule from going blind. PR3c unidad 3.5 moved
            # `POST /query` from `require()` to `require_scope()`; a guard that
            # matched only `require.` would have found no dependency at all on
            # that route, returned `None`, and reported the endpoint as an
            # offender OR (had the sentinel been `None`) passed vacuously. The
            # property is "no NAMED PERMISSION", which is orthogonal to which
            # of the four factories decides.
            if qn.startswith(("require.", "require_scope.")) and "_dep" in qn:
                freevars = call.__code__.co_freevars
                closure = call.__closure__
                assert closure is not None and "permission" in freevars, (
                    f"{qn}'s closure MUST expose `permission` as a free variable; "
                    f"got freevars={freevars!r}. Without it this guard reads nothing "
                    "and passes vacuously."
                )
                value = closure[freevars.index("permission")].cell_contents
                return _NO_PERMISSION if value is None else str(value)
        return None

    # FIVE without a capability plus the ONE exception, and the exception is
    # asserted POSITIVELY rather than skipped. A test that only listed the five
    # would stay green if `compartir_conversaciones` fell off `POST .../share`,
    # which is the one route in this module where a capability is the right
    # answer and the only one of the 13 migrated endpoints that GAINED a gate.
    expected: dict[tuple[str, str], str] = {
        (_LIST_TEMPLATE, "GET"): _NO_PERMISSION,
        (_DETAIL_TEMPLATE, "GET"): _NO_PERMISSION,
        (_DETAIL_TEMPLATE, "PATCH"): _NO_PERMISSION,
        (_DETAIL_TEMPLATE, "DELETE"): _NO_PERMISSION,
        ("/query", "POST"): _NO_PERMISSION,
        (_SHARE_TEMPLATE, "POST"): "compartir_conversaciones",
    }
    routes_by_key = {
        (route.path, method): route
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }

    offenders = []
    for (path, method), demanded in expected.items():
        route = routes_by_key.get((path, method))
        assert route is not None, f"{method} {path} is not a registered route"
        demand = _required_permission(route)
        if demand != demanded:
            offenders.append((method, path, demand, demanded))

    assert offenders == [], (
        f"every owner-scoped handler MUST authorize WITHOUT a named permission, and "
        f"POST .../share MUST demand compartir_conversaciones; these do not "
        f"(method, path, demand found, demand expected): {offenders!r}"
    )
    assert _NO_PERMISSION not in {_required_permission(routes_by_key[(_SHARE_TEMPLATE, "POST")])}, (
        "the share route MUST NOT read as 'no capability' — if it does, the rule has been "
        "widened to a route the requirement carves out"
    )


def test_delete_conversation_translates_lock_timeout_to_409_not_a_hang() -> None:
    """RESI-001: a bounded gate wait surfaces as 409, never as an unbounded hang.

    The 4R resilience lens found the gate's ``SELECT ... FOR UPDATE`` had no
    ``lock_timeout``. Postgres row locks block INDEFINITELY by default, so a delete
    queued behind a slow holder -- a ``/query`` inside its 5-30 s generation, a
    concurrent rename, a connection that died before COMMIT -- would hang while
    holding a checked-out connection from the SINGLE process-wide pool that every
    conversation route and ``POST /query`` also draw from. Enough of them starve
    endpoints that have nothing to do with deleting.

    A hang is also INVISIBLE: ``BatchSpanProcessor`` exports a span only when it
    closes, so an in-flight block emits no trace, no log and no metric until it
    resolves. That is why this is a 409 and not "eventually fine".

    409 and not 410: the conflict is TRANSIENT, so retrying later is meaningful --
    the opposite instruction from the terminal 410 of a conversation already gone.

    Same patching technique as the sibling FK-violation test above: this asserts the
    ROUTER'S MAPPING. The adapter's own 55P03 detection is unreachable in series and
    is left to the bound's integration behaviour.
    """
    from unittest.mock import patch

    from mobeats_kb.ports.conversation_repository_port import ConversationLockTimeoutError

    client, spy, begin_ctx = _make_delete_client(_claims())
    timed_out = ConversationLockTimeoutError(
        "Timed out after 5000ms waiting for the row lock on conversation c-1 (RESI-001)."
    )
    try:
        with patch(
            "mobeats_kb.infrastructure.persistence.postgres.conversation_repository"
            ".PostgresConversationRepository.delete_own",
            new=AsyncMock(side_effect=timed_out),
        ):
            resp = client.delete(_DETAIL_PATH, headers=_BEARER)
        _assert_problem_json(resp, 409)
    finally:
        _cleanup()

    assert begin_ctx.__aexit__.await_args is not None
    exc_type = begin_ctx.__aexit__.await_args.args[0]
    assert exc_type is not None, (
        "a lock timeout MUST roll back (propagate out of session.begin()), never "
        f"commit; __aexit__ was called with {begin_ctx.__aexit__.await_args.args!r}"
    )


# ---------------------------------------------------------------------------
# RELI-002 — ShareConversationRequest._must_be_a_uuid had NO test at all
#
# Deleting that validator left the whole suite green while turning a 422 into a
# 500: a non-UUID `recipient_user_id` reached SQL, where the `uuid` comparison
# raises. This repo already paid for this exact shape once — see
# `test_query_schema.py::test_query_request_rejects_a_malformed_conversation_id`,
# which is the same guard on the same kind of field, and which DOES have a test.
# ---------------------------------------------------------------------------


def test_share_request_accepts_a_well_formed_uuid() -> None:
    """The happy path, normalised: the value is returned as canonical UUID text."""
    from mobeats_kb.api.schemas.conversations import ShareConversationRequest

    recipient = "3f2504e0-4f89-11d3-9a0c-0305e82c3301"
    req = ShareConversationRequest(recipient_user_id=recipient)

    assert req.recipient_user_id == recipient
    assert isinstance(req.recipient_user_id, str), (
        "the field MUST stay a `str`: the repository passes it to SQL as text and "
        "OpenAPI keeps declaring `string` for existing clients"
    )


def test_share_request_rejects_a_malformed_recipient_user_id() -> None:
    """A non-UUID `recipient_user_id` MUST 422 at the edge, never reach SQL.

    Without the validator this value flows into a query comparing against a
    `uuid` column, which raises inside the request handler — a 500 on a route
    whose every other rejection is a deliberate 4xx.
    """
    import pytest as _pytest
    from pydantic import ValidationError

    from mobeats_kb.api.schemas.conversations import ShareConversationRequest

    with _pytest.raises(ValidationError) as exc_info:
        ShareConversationRequest(recipient_user_id="valentina@mobeats.io")

    assert "recipient_user_id" in str(exc_info.value)


def test_share_request_rejects_an_empty_recipient_user_id() -> None:
    """Empty string is not "absent" — sharing with nobody is not a valid request."""
    import pytest as _pytest
    from pydantic import ValidationError

    from mobeats_kb.api.schemas.conversations import ShareConversationRequest

    with _pytest.raises(ValidationError) as exc_info:
        ShareConversationRequest(recipient_user_id="")

    assert "recipient_user_id" in str(exc_info.value)


# ---------------------------------------------------------------------------
# PR3c unidad 3.5 -- the person-scoped listing
#
# Spec: `conversation-endpoints`
#       §rutas-de-conversacion-propia-sin-coleccion-en-el-path (RENAMED +
#       MODIFIED), §listado-de-conversaciones-propias-por-persona-ordenado-por-
#       actividad (RENAMED + MODIFIED)
# ---------------------------------------------------------------------------

#: The same template as ``_LIST_TEMPLATE`` since A3 -- kept as its own name
#: because the tests below are about the PERSON axis specifically, and merging
#: the two names would erase which property each test is really about.
_PERSON_LIST_TEMPLATE = _LIST_TEMPLATE


def test_person_scoped_conversation_list_route_exists_without_a_collection_segment() -> None:
    """spec §Scenario: existe un listado de conversaciones sin coleccion en el path.

    A General conversation has ``collection_id IS NULL``, so no nested route can
    list it: there is no legal value for the ``{collection_id}`` segment. Without
    this route, unidad 3.5 creates rows the owner loses the moment the page
    reloads -- operable if you already hold the id, and unreachable from any
    screen. Measured, not assumed: ``_LIST_CONVERSATIONS_SQL`` filtered
    ``c.collection_id = :collection_id`` unconditionally, and ``= NULL`` is
    never true.
    """
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]

    assert _PERSON_LIST_TEMPLATE in paths, (
        f"{_PERSON_LIST_TEMPLATE!r} is not registered. Registered paths: {sorted(paths)!r}"
    )
    assert "get" in paths[_PERSON_LIST_TEMPLATE]


def test_the_person_scoped_list_authorizes_with_require_scope_not_require_or_require_org() -> None:
    """spec §Scenario …: its authorization dependency is ``require_scope()``.

    All three exclusions are asserted because each fails differently and two of
    them fail SILENTLY IN THE WRONG DIRECTION:

    * ``require()`` fail-closes without a ``collection_id`` -- unconditionally,
      since S3 -- so the route would answer 403 to everybody. Relaxing it is
      forbidden by ``general-query-scope``.
    * ``require_org()`` is admin-only, so the route would be green for whoever
      wrote it (they test with an admin token) and 403 for every Member,
      locking a person's OWN history behind an administration permission.
    * no dependency at all would leave a protected route unguarded.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    route = next(
        r
        for r in app.routes
        if isinstance(r, APIRoute) and r.path == _PERSON_LIST_TEMPLATE and "GET" in r.methods
    )
    qualnames = [
        getattr(d.call, "__qualname__", "") for d in route.dependant.dependencies if d.call
    ]

    assert any(q.startswith("require_scope.") for q in qualnames), (
        f"GET /conversations MUST authorize with require_scope(); got {qualnames!r}"
    )
    assert not any(q.startswith("require.") for q in qualnames), (
        "require() fail-closes without a collection_id, so it would 403 this route for "
        f"everybody; got {qualnames!r}"
    )
    assert not any(q.startswith("require_org.") for q in qualnames), (
        "require_org() is admin-only: it would lock a Member's own history behind an "
        f"administration permission, green only for whoever tests with an admin token; "
        f"got {qualnames!r}"
    )


def test_list_conversations_accepts_no_collection_or_area_parameter() -> None:
    """spec §Scenario: el listado no acepta ningún parámetro de colección ni de área (A3).

    Re-pointed from ``test_the_nested_list_is_the_person_list_with_a_bound_filter``,
    which fixed *"the nested route is the person list with its path collection
    bound"*. A3 does not rename that route, it RETIRES it, so the scenario is
    not expressible: there is no second route to compare against.

    What the retirement needs instead is a NEGATIVE control, and this is it.
    Without one, leaving the ``collection_id`` parameter wired up and simply not
    documenting it passes every other scenario of the listing, and the inert
    axis survives. Two halves, because two different mutants exist:

    1. The OpenAPI query parameters are exactly ``limit`` and the personal
       project. A parameter that exists is a parameter a client will send.
    2. Sending one anyway MUST NOT alter what reaches the database. FastAPI
       ignores unknown query parameters, so the bind dictionary is where the
       proof is: a route that quietly forwarded it would show it here.
    """
    from mobeats_kb.api.main import app

    parameters = app.openapi()["paths"][_LIST_TEMPLATE]["get"].get("parameters", [])
    names = {p["name"] for p in parameters}
    assert names == {"limit", "project_id"}, (
        f"the listing accepts EXACTLY the limit and the personal-project filter; a collection "
        f"or area parameter is the retired axis coming back. Got {sorted(names)!r}"
    )

    client, spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        resp = client.get(
            f"{_LIST_TEMPLATE}?limit=7&collection_id={_PROJECT_ID}&area_id={_PROJECT_ID}",
            headers=_BEARER,
        )
    finally:
        _cleanup()

    assert resp.status_code == 200, resp.text
    # `readable` is the reader's current readable set (consulta-multi-area-coleccion
    # D8/D9): it decides each row's `access_state` and filters nothing.
    assert spy.business_parameters[0] == {
        "project_id": None,
        "limit": 7,
        "readable": [_PROJECT_ID],
    }, (
        "a collection or area parameter MUST NOT reach the statement: the listing binds only "
        f"the personal-project filter, the limit and the readable set; got "
        f"{spy.business_parameters[0]!r}"
    )
    statement = spy.business_statements[0].lower()
    # `collection_id` MUST NOT appear ANYWHERE: A3 retired that axis from this
    # route entirely, projection included. Word-bounded: `source_collection_ids`
    # (the per-turn provenance behind `access_state`) is a different column.
    assert not re.search(r"collection_id", statement), (
        f"the statement MUST NOT name the retired collection axis (A3.4); got {statement!r}"
    )
    # `area_id`, on the other hand, MUST appear in the PROJECTION since B2
    # (`48d6edc`): the listing now carries `scope_kind`/`area_id`/`area_name` so
    # the sidebar can label each row. What A3.4 forbids is FILTERING by the axis,
    # not naming it.
    #
    # This assertion used to search the WHOLE statement, and B2 made that proxy
    # false while the property it stood for stayed true. Narrowed to the WHERE
    # clause, which is where the property actually lives: a route that quietly
    # filtered by area would show it here, and the projection is free to carry it.
    # `rsplit`, NOT `split`: the statement has TWO `where`s, and the first belongs
    # to the correlated subquery that computes `message_count`
    # (`... FROM conversation_messages m WHERE m.conversation_id = c.id`). Splitting
    # on the first one hands back the projection instead of the filter, and the
    # assertion then fails on the `area_id` the projection is SUPPOSED to carry.
    where_clause = statement.rsplit(" where ", 1)[1]
    assert "area_id" not in where_clause, (
        f"the listing MUST NOT filter by the area axis (A3.4) — the projection may carry it, "
        f"the WHERE may not; got {where_clause!r}"
    )
