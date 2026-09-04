"""Unit tests: the four conversation routes — contract, bounds, RBAC, GUC order.

Spec: conversation-endpoints
  §rutas-de-conversacion-anidadas-bajo-projects
  §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad (bounds)
  §detalle-de-conversacion-con-turnos-acotados-por-limit (bounds)
  §renombrado-autoriza-con-action-read-desvio-declarado (validation)
  §esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id
  §handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio
Design: Decision 8 (nothing leaks identity or tenancy), Decision 11 (one owner
  for the title length)

Precedent for this file's shape: ``tests/unit/test_list_sources_endpoint.py`` —
a mocked sessionmaker returns canned rows, so the response contract and the
authorization paths are verified with NO Docker and NO testcontainers.

WHAT IS PROVEN HERE VERSUS IN ``tests/integration/test_conversation_endpoints.py``
--------------------------------------------------------------------------------
Here: the routes exist and are nested, the OpenAPI documents the error
responses, ``limit``/``title`` bounds produce 422, no response model can carry
``owner_user_id`` or ``org_id``, and ``set_tenant_guc`` runs before the first
business statement. All of that is decidable from the app object and a fake
connection, so none of it can skip itself away when Docker is down.

There: real RLS, real 404-not-403, real ordering, the most-recent-window
scenario. Those need Postgres and they say so.

STRICT TDD: written FIRST (RED). ``api/schemas/conversations.py``,
``api/routers/conversations.py`` and the ``include_router`` line do not exist
yet.
"""

from __future__ import annotations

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

_LIST_PATH = f"/projects/{_PROJECT_ID}/conversations"
_DETAIL_PATH = f"/projects/{_PROJECT_ID}/conversations/{_CONVERSATION_ID}"

#: The OpenAPI path templates the four routes MUST register under.
_LIST_TEMPLATE = "/projects/{project_id}/conversations"
_DETAIL_TEMPLATE = "/projects/{project_id}/conversations/{conversation_id}"

#: Row shapes the adapter reads, so the fake connection can answer like Postgres.
#: The listing/rename row as the adapter reads it. FIVE columns since the
#: personal grouper joined the projection; the trailing `None` is a conversation
#: that is not grouped, which is a real state and not a placeholder.
_SUMMARY_ROW = (_CONVERSATION_ID, "Onboarding RRHH", _STAMP, 3, None)
_HEADER_ROW = (_CONVERSATION_ID, "Onboarding RRHH", _STAMP)
_TURN_ROW = (
    _MESSAGE_ID,
    0,
    "¿Qué es un acorde?",
    "un conjunto de notas",
    0.78,
    0.78,
    [{"id": "chunk-1", "text": "..."}],
    {"total_tokens": 42},
    _STAMP,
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
# Routes are nested, and the router is wired
# ---------------------------------------------------------------------------


def test_conversation_routes_are_nested_under_projects() -> None:
    """spec §Scenario: las cuatro rutas están registradas bajo el prefijo de proyecto.

    Nesting is MECHANICAL, not aesthetic. ``_resolve_project_id`` reads the
    ``project_id`` from the path or from the JSON body, and a protected route
    with neither would be refused by the existing guardrail
    ``test_no_protected_endpoint_allows_optional_project_id``. A
    ``GET /conversations/{id}`` has no body, so it would need brand-new RBAC
    machinery that consults the database BEFORE authorizing. Nesting reuses the
    already-proven ``GET /projects/{project_id}/sources`` shape and touches no
    RBAC code at all.
    """
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]
    assert _LIST_TEMPLATE in paths, (
        f"{_LIST_TEMPLATE!r} is not registered. Registered paths: {sorted(paths)!r}"
    )
    assert _DETAIL_TEMPLATE in paths, (
        f"{_DETAIL_TEMPLATE!r} is not registered. Registered paths: {sorted(paths)!r}"
    )
    assert "get" in paths[_LIST_TEMPLATE]
    assert "get" in paths[_DETAIL_TEMPLATE]
    assert "patch" in paths[_DETAIL_TEMPLATE]
    assert "delete" in paths[_DETAIL_TEMPLATE]

    # THE FOUR NESTED ONES, AND NOT "ALL OF THEM" (PR3c unidad 3.5).
    #
    # This assertion used to read "every conversation route MUST be nested",
    # and the delta retires exactly that claim: a General conversation has no
    # collection, so NO nested route can list it -- there is no legal value for
    # the segment. `GET /conversations` exists alongside them, authorized with
    # `require_scope()`, and it is not an offender. What survives is the
    # property the scenario actually cares about: the four owner-scoped routes
    # are still nested, which is what keeps `_resolve_project_id` and the
    # `test_no_protected_endpoint_allows_optional_project_id` guardrail intact
    # for them.
    for template in (_LIST_TEMPLATE, _DETAIL_TEMPLATE):
        assert template.startswith("/projects/{project_id}/"), (
            f"{template!r} MUST stay nested under /projects/{{project_id}}/"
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
    client, spy = _make_client(_claims(), results=[[_HEADER_ROW], [_TURN_ROW]])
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

    client, spy = _make_client(_claims(), results=[[_HEADER_ROW], [_TURN_ROW]])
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
    client, spy = _make_client(_claims(), results=[[_HEADER_ROW], [_TURN_ROW]])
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
        _claims(), results=[[(_CONVERSATION_ID, "Onboarding", _STAMP, 3, None)]]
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

    client, _ = _make_client(_claims(), results=[[_HEADER_ROW], [_TURN_ROW]])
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

    for name, body in (("list", list_body), ("detail", detail_body), ("patch", patch_body)):
        leaked = _walk_keys(body) & forbidden
        assert leaked == set(), f"the {name} response leaked {sorted(leaked)!r}: {body!r}"

    # Non-vacuous: the bodies really do carry the fields they are supposed to,
    # so the assertions above cannot be passing over empty documents.
    assert _walk_keys(list_body) >= {"conversations", "id", "title", "updated_at", "message_count"}
    assert _walk_keys(detail_body) >= {"turns", "turn_index", "confidence", "retrieval_agreement"}
    assert _walk_keys(patch_body) >= {"id", "title", "updated_at", "message_count"}


def test_detail_turn_carries_both_confidence_fields() -> None:
    """Both confidence fields are emitted on every turn, with the same value.

    ``confidence`` is deprecated and cannot be dropped: an already-open tab reads
    an absent field as ``undefined``, the ``confidence !== null`` guard is then
    true, and ``confidence.toFixed(2)`` throws.
    """
    client, _ = _make_client(_claims(), results=[[_HEADER_ROW], [_TURN_ROW]])
    try:
        body = client.get(_DETAIL_PATH, headers=_BEARER).json()
    finally:
        _cleanup()

    turn = body["turns"][0]
    assert turn["confidence"] == pytest.approx(0.78)
    assert turn["retrieval_agreement"] == pytest.approx(0.78)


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
    """spec §renombrado-autoriza-con-action-read — the capability READ preserves.

    All three routes authorize with ``Action.READ``, INCLUDING the ``PATCH``, and
    that is a DECLARED deviation (Q1/D5). ``Action.WRITE`` in this codebase gates
    changes to the project's SHARED knowledge — sources, documents. The title of
    your own conversation is not shared knowledge, and the real boundary is
    ``owner_user_id``, enforced by the database. Choosing WRITE would leave a
    ``viewer`` with conversations it cannot title.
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


def test_conversation_route_with_foreign_project_id_returns_403() -> None:
    """A ``project_id`` outside the claims is a 403, and that rule does NOT change.

    Two different resources, two different answers, and both are deliberate:
    ``project_id`` outside ``claims.project_ids`` is resolved BEFORE touching the
    database and answers 403 (returning 404 would leak whether projects of other
    organizations exist); a ``conversation_id`` invisible under RLS answers 404
    (returning 403 would confirm the row exists).
    """
    client, spy = _make_client(_claims(), raise_forbidden=True)
    try:
        _assert_problem_json(client.get(_LIST_PATH, headers=_BEARER), 403)
        assert spy.business_statements == []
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
        ("detail", _DETAIL_PATH, "get", [[_HEADER_ROW], [_TURN_ROW]]),
        ("rename", _DETAIL_PATH, "patch", [[_SUMMARY_ROW]]),
    )
    for name, path, method, results in cases:
        client, spy = _make_client(_claims(), results=results)
        try:
            resp = (
                client.patch(path, json={"title": "Onboarding RRHH"}, headers=_BEARER)
                if method == "patch"
                else client.get(path, headers=_BEARER)
            )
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
        results=[[(_CONVERSATION_ID,)], [(), (), ()], [(_CONVERSATION_ID,)]],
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
    delete_results = [[(_CONVERSATION_ID,)], [(), (), ()], [(_CONVERSATION_ID,)]]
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
                f"/projects/{_PROJECT_ID}/conversations/{conversation_id}", headers=_BEARER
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
        results=[[(_CONVERSATION_ID,)], [(), (), ()], [(_CONVERSATION_ID,)]],
    )
    try:
        resp = client.delete(_DETAIL_PATH, headers=_BEARER)
        assert resp.status_code == 204, resp.text
    finally:
        _cleanup()

    assert len(spy.business_statements) == 3, (
        f"expected exactly 3 business statements (gate, child delete, parent delete); got "
        f"{spy.business_statements!r}"
    )
    gate_sql, child_sql, parent_sql = (s.upper() for s in spy.business_statements)
    assert "SELECT" in gate_sql and "FOR UPDATE" in gate_sql, (
        f"the first business statement MUST be the gate: {spy.business_statements[0]!r}"
    )
    assert "DELETE" in child_sql and "CONVERSATION_MESSAGES" in child_sql, (
        f"the second business statement MUST be the child delete: {spy.business_statements[1]!r}"
    )
    assert "DELETE" in parent_sql and "FROM CONVERSATIONS" in parent_sql, (
        f"the third business statement MUST be the parent delete: {spy.business_statements[2]!r}"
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
        resp = client.delete(f"/projects/{_PROJECT_ID}/conversations/{malformed}", headers=_BEARER)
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


def test_owner_scoped_conversation_handlers_all_demand_no_named_permission() -> None:
    """spec §autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones.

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

    owner_scoped = (
        (_PERSON_LIST_TEMPLATE, "GET"),
        (_LIST_TEMPLATE, "GET"),
        (_DETAIL_TEMPLATE, "GET"),
        (_DETAIL_TEMPLATE, "PATCH"),
        (_DETAIL_TEMPLATE, "DELETE"),
        ("/query", "POST"),
    )
    routes_by_key = {
        (route.path, method): route
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }

    offenders = []
    for path, method in owner_scoped:
        route = routes_by_key.get((path, method))
        assert route is not None, f"{method} {path} is not a registered route"
        demand = _required_permission(route)
        if demand != _NO_PERMISSION:
            offenders.append((method, path, demand))

    assert offenders == [], (
        f"every owner-scoped handler MUST authorize WITHOUT a named permission; these "
        f"do not (method, path, demand found): {offenders!r}"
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
# Spec: `conversation-endpoints` §rutas-de-conversacion-anidadas-bajo-projects
#       (MODIFIED), §listado-de-conversaciones-propias-por-persona-ordenado-por-
#       actividad (RENAMED + MODIFIED)
# ---------------------------------------------------------------------------

_PERSON_LIST_TEMPLATE = "/conversations"


def test_person_scoped_conversation_list_route_exists_without_a_collection_segment() -> None:
    """spec §Scenario: existe un listado de conversaciones sin coleccion en el path.

    A General conversation has ``collection_id IS NULL``, so no nested route can
    list it: there is no legal value for the ``{project_id}`` segment. Without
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

    * ``require()`` fail-closes without a ``project_id`` -- unconditionally,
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
        "require() fail-closes without a project_id, so it would 403 this route for "
        f"everybody; got {qualnames!r}"
    )
    assert not any(q.startswith("require_org.") for q in qualnames), (
        "require_org() is admin-only: it would lock a Member's own history behind an "
        f"administration permission, green only for whoever tests with an admin token; "
        f"got {qualnames!r}"
    )


def test_the_nested_list_is_the_person_list_with_a_bound_filter() -> None:
    """spec §Scenario: la ruta anidada es el listado filtrado, no una implementacion aparte.

    Asserted at the level where the property can be MADE true rather than merely
    observed: the two routes MUST produce the SAME statement text and differ
    only in the bound ``collection_id`` -- ``None`` for the person list, the
    path collection for the nested one. Two statements with the same promise are
    two places to diverge, and the behavioural twin
    (``test_nested_route_matches_the_person_list_filtered_by_that_collection``)
    can only catch a divergence its own fixture happens to reach.
    """
    person_client, person_spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        person = person_client.get(f"{_PERSON_LIST_TEMPLATE}?limit=7", headers=_BEARER)
    finally:
        _cleanup()

    nested_client, nested_spy = _make_client(_claims(), results=[[_SUMMARY_ROW]])
    try:
        nested = nested_client.get(f"{_LIST_PATH}?limit=7", headers=_BEARER)
    finally:
        _cleanup()

    assert person.status_code == 200, person.text
    assert nested.status_code == 200, nested.text
    assert person_spy.business_statements == nested_spy.business_statements, (
        "both routes MUST run the SAME statement — the nested one is the person list "
        f"filtered, not a second implementation. person={person_spy.business_statements!r} "
        f"nested={nested_spy.business_statements!r}"
    )
    assert person_spy.business_parameters[0] == {
        "collection_id": None,
        "project_id": None,
        "limit": 7,
    }, (
        "the person list with no query filters MUST bind BOTH axes as None so the statement "
        f"does not restrict on either; got {person_spy.business_parameters[0]!r}"
    )
    # The nested route binds its PATH segment as the COLLECTION filter and the
    # PERSONAL grouper as None. The two are distinct axes that happen to share
    # the word "project" in this codebase's history -- the path segment
    # `/projects/{project_id}` names a collection, the column `project_id` names
    # a personal project -- so binding the path value into the personal slot
    # would compile, typecheck, and filter the wrong thing. This assertion is
    # what makes that a red test instead of a silent behaviour change.
    assert nested_spy.business_parameters[0] == {
        "collection_id": _PROJECT_ID,
        "project_id": None,
        "limit": 7,
    }, (
        "the nested route MUST bind its path collection as the COLLECTION filter and leave the "
        f"personal grouper unfiltered; got {nested_spy.business_parameters[0]!r}"
    )
