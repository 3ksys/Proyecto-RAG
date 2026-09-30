"""Unit tests: the read endpoint of the Drive sync log and its schemas.

``drive-sync-event-log``, cluster 5 (units **5.1**, **5.2**, **5.4** and **5.5**).
Design **D4** (keyset pagination, opaque cursor, no total) and **D12** (RBAC:
collection scope with NO named permission). Spec: ``api-endpoints``
§``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset``.

WHAT IS A UNIT TEST HERE AND WHAT IS NOT
-----------------------------------------
Everything the ROUTER decides lives here, behind a fake
``DriveSyncEventLogPort``: the page-size ceiling, the 422 of a malformed cursor,
the shape of the body, and the fact that the cursor reaches the port DECODED.
None of those needs a server.

What does need one is in ``tests/integration/test_drive_sync_events_api.py``:
the first real keyset page and the collection scope, because the ``WHERE`` that
scopes it lives in SQL and a double would answer whatever it was told to.

THE TRAP THIS FILE IS WRITTEN AGAINST
--------------------------------------
A "malformed cursor returns 422" test passes for at least three reasons that
have nothing to do with the cursor: a Pydantic 422 over ``limit``, a 404 for a
collection that does not exist, a 403 from authorization. So every 422 assertion
below ALSO asserts the body, and the malformed-cursor test asserts that the very
same request with a WELL-FORMED cursor answers 200 — which is what makes the
red attributable to the cursor and to nothing else.

Strict TDD: written BEFORE ``api/schemas/drive_sync_events.py`` and
``api/routers/drive_sync_events.py`` existed (RED -> GREEN).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.schemas.drive_sync_events import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.drive_sync_events import (
    CONSECUTIVE_FAILURES_ALERT_THRESHOLD,
    CURSOR_HELD_ALERT_RUNS,
)
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
    DriveSyncEventRecord,
    EventCursor,
    encode_cursor,
)
from tests.conftest import make_auth_override, make_claims

_ORG_ID = str(uuid.uuid4())
_COLLECTION_ID = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer test-token"}

#: Anything whose NAME claims to count rows. Deliberately broader than the
#: literal "total" the spec forbids: an estimate published as ``approx_rows`` is
#: the same lie under another name.
_COUNTING_NAME = re.compile(r"total|count|estimate|estimated|rows", re.IGNORECASE)


def _looks_like_a_count(key: str) -> bool:
    return bool(_COUNTING_NAME.search(key))


def _all_keys(node: Any) -> list[str]:
    """Every key of a nested JSON body, so a count cannot hide one level down."""
    if isinstance(node, dict):
        keys: list[str] = []
        for key, value in node.items():
            keys.append(key)
            keys.extend(_all_keys(value))
        return keys
    if isinstance(node, list):
        return [key for item in node for key in _all_keys(item)]
    return []


# ---------------------------------------------------------------------------
# 5.1 — the schemas: default 50, hard ceiling 200, both validated by Pydantic
# ---------------------------------------------------------------------------


def test_drive_sync_events_query_defaults_to_the_configured_page_size() -> None:
    """An absent ``limit`` is the configured default, not an arbitrary literal.

    The bound is read from ``Settings``' own field default rather than written
    again here: two copies of "50" is how the schema and the configuration drift
    apart with every test still green.
    """
    from mobeats_kb.api.schemas.drive_sync_events import (
        PAGE_SIZE_DEFAULT,
        DriveSyncEventsQuery,
    )
    from mobeats_kb.api.settings import Settings

    assert PAGE_SIZE_DEFAULT == Settings.model_fields["drive_sync_event_page_size"].default
    assert DriveSyncEventsQuery(collection_id=[_COLLECTION_ID]).limit == PAGE_SIZE_DEFAULT


def test_drive_sync_events_query_rejects_a_page_over_the_ceiling() -> None:
    """The ceiling is REFUSED, never silently clamped.

    Clamping would answer a request nobody made and report success, which is the
    same family of defect as degrading a malformed cursor to "from the
    beginning" (D4).
    """
    from mobeats_kb.api.schemas.drive_sync_events import (
        PAGE_SIZE_MAX,
        DriveSyncEventsQuery,
    )
    from mobeats_kb.api.settings import Settings

    assert PAGE_SIZE_MAX == Settings.model_fields["drive_sync_event_page_max"].default

    selection = [_COLLECTION_ID]  # required since bitacora-seleccion-multiple (D3)
    DriveSyncEventsQuery(collection_id=selection, limit=PAGE_SIZE_MAX)  # the ceiling is legal

    with pytest.raises(ValidationError):
        DriveSyncEventsQuery(collection_id=selection, limit=PAGE_SIZE_MAX + 1)
    with pytest.raises(ValidationError):
        DriveSyncEventsQuery(collection_id=selection, limit=0)


def test_drive_sync_event_severity_is_the_literal_the_service_owns() -> None:
    """The schema RE-EXPORTS the vocabulary's ``Severity``; it does not restate it.

    A second hand-written literal would be a fifth foot of the closed vocabulary
    that nothing keeps in step with the other four (D2).
    """
    from mobeats_kb.api.schemas import drive_sync_events as schemas
    from mobeats_kb.application.services.drive_sync_events import Severity

    assert schemas.Severity is Severity


# ---------------------------------------------------------------------------
# The fake port: the API READS and nothing else (D10)
# ---------------------------------------------------------------------------


class _RecordingEventLog(DriveSyncEventLogPort):
    """Records every ``list_events`` call and REFUSES to write.

    ``emit`` and ``record_run`` raise instead of returning: the log is the voice
    of the engine and the API never writes to it (D10). A double that silently
    accepted a write would let that invariant break without a red.
    """

    def __init__(self, page: DriveSyncEventPage) -> None:
        self.page = page
        self.calls: list[dict[str, Any]] = []
        #: What `corpus_run_health` answers, and every call it received.
        self.health: tuple[CorpusRunHealth, ...] = ()
        self.health_calls: list[dict[str, Any]] = []

    async def emit(self, events: Sequence[Any]) -> None:  # pragma: no cover - must never run
        raise AssertionError("the API MUST NOT write to the log (D10)")

    async def record_run(self, run: Any) -> None:  # pragma: no cover - must never run
        raise AssertionError("the API MUST NOT write to the log (D10)")

    async def list_events(
        self,
        *,
        org_id: str,
        collection_ids: Sequence[str],
        limit: int,
        before: EventCursor | None = None,
        file_id: str | None = None,
        unattributed: bool = False,
    ) -> DriveSyncEventPage:
        self.calls.append(
            {
                "org_id": org_id,
                "collection_ids": tuple(collection_ids),
                "limit": limit,
                "before": before,
                "file_id": file_id,
                "unattributed": unattributed,
            }
        )
        return self.page

    async def corpus_run_health(
        self, *, org_id: str, collection_ids: Sequence[str]
    ) -> tuple[CorpusRunHealth, ...]:
        self.health_calls.append({"org_id": org_id, "collection_ids": tuple(collection_ids)})
        return self.health

    async def corpus_failure_streak(
        self, *, org_id: str, drive_id: str
    ) -> CorpusRunHealth | None:  # pragma: no cover - the API never reads the streak
        raise AssertionError("the streak is the worker's read, not the API's")


def _record(**overrides: Any) -> DriveSyncEventRecord:
    base: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "seq": 41,
        "org_id": _ORG_ID,
        "run_id": str(uuid.uuid4()),
        "collection_id": _COLLECTION_ID,
        "file_id": "file-acta",
        "source_id": str(uuid.uuid4()),
        "code": "ingested",
        "severity": "info",
        "occurred_at": datetime(2026, 9, 18, 12, 0, tzinfo=UTC),
        "message": None,
        "payload": {},
    }
    base.update(overrides)
    return DriveSyncEventRecord(**base)


def _page(*records: DriveSyncEventRecord, next_cursor: str | None = None) -> DriveSyncEventPage:
    return DriveSyncEventPage(events=tuple(records), next_cursor=next_cursor)


def _make_client(
    log: _RecordingEventLog, *, collection_ids: tuple[str, ...] = (_COLLECTION_ID,)
) -> TestClient:
    from mobeats_kb.api.dependencies import get_auth_port, get_drive_sync_event_log
    from mobeats_kb.api.main import app

    # `org_admin` -> the Admin subject: the log is Admin-only
    # (api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin),
    # and these tests pin the listing contract, not the gate.
    claims = make_claims(_ORG_ID, collection_ids, roles=dict.fromkeys(collection_ids, "org_admin"))
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_drive_sync_event_log] = lambda: log
    return TestClient(app, raise_server_exceptions=False)


def _cleanup() -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()


def _url(*, collection_ids: Sequence[str] = (_COLLECTION_ID,), **query: Any) -> str:
    """``GET /drive-sync-events`` with the selection as a REPEATED query parameter."""
    pairs = [("collection_id", c) for c in collection_ids] + list(query.items())
    suffix = "&".join(f"{k}={v}" for k, v in pairs)
    base = "/drive-sync-events"
    return f"{base}?{suffix}" if suffix else base


# ---------------------------------------------------------------------------
# 5.1 over HTTP — the ceiling answers 422, and says which field
# ---------------------------------------------------------------------------


def test_drive_sync_events_page_size_is_capped() -> None:
    """spec api-endpoints, scenario "el tamano de pagina tiene techo duro".

    The body is asserted and not only the status: a 422 here is reachable from
    the cursor, from an unknown query parameter and from the collection segment,
    so a status-only assertion would pass for a reason this test does not name.
    The same request at exactly the ceiling MUST answer 200, which is what makes
    the red attributable to the ceiling.
    """
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        refused = client.get(_url(limit=PAGE_SIZE_MAX + 1), headers=_BEARER)
        assert refused.status_code == 422, refused.text
        assert "limit" in refused.text

        # The listing was NOT attempted: refusing must happen before the query.
        assert log.calls == []

        allowed = client.get(_url(limit=PAGE_SIZE_MAX), headers=_BEARER)
        assert allowed.status_code == 200, allowed.text
        assert log.calls[-1]["limit"] == PAGE_SIZE_MAX
    finally:
        _cleanup()


def test_drive_sync_events_default_page_size_reaches_the_port() -> None:
    """An absent ``limit`` is the configured default, end to end."""
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        assert log.calls[-1]["limit"] == PAGE_SIZE_DEFAULT
        assert log.calls[-1]["org_id"] == _ORG_ID
        assert log.calls[-1]["collection_ids"] == (_COLLECTION_ID,)
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# 5.4 — a malformed cursor is 422, and the listing NEVER restarts
# ---------------------------------------------------------------------------


def test_malformed_cursor_returns_422_instead_of_restarting_the_listing() -> None:
    """spec api-endpoints, scenario "un cursor malformado es 422".

    THREE assertions, and the second is the one that matters. Degrading to "from
    the beginning" answers page 40 with page 1 and reports success, so a test
    that only checked the status would still pass if the handler swallowed the
    error and returned the first page with some OTHER 422 in the way. Here:

    1. the status is 422 AND the body names the cursor (not ``limit``, not a
       collection, not authorization);
    2. the port was never called, so no listing was produced at all;
    3. the SAME request with a well-formed cursor answers 200 — which is what
       proves the 422 came from the cursor value and not from the request shape.
    """
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        refused = client.get(_url(before="not-a-cursor!!"), headers=_BEARER)
        assert refused.status_code == 422, refused.text
        body = refused.json()
        assert "cursor" in (str(body.get("detail", "")) + str(body.get("title", ""))).lower(), body
        assert "limit" not in refused.text

        assert log.calls == [], "a malformed cursor MUST NOT produce any listing"

        well_formed = encode_cursor(
            EventCursor(occurred_at=datetime(2026, 9, 18, 11, 0, tzinfo=UTC), seq=17)
        )
        accepted = client.get(_url(before=well_formed), headers=_BEARER)
        assert accepted.status_code == 200, accepted.text
        assert len(log.calls) == 1
    finally:
        _cleanup()


def test_the_cursor_reaches_the_port_decoded_and_never_as_text() -> None:
    """The cursor travels DECODED to the query layer, never as the raw string.

    The opaque token is user input that ends in a ``WHERE``. What crosses the
    port is the typed pair, so there is no string left for anybody downstream to
    interpolate even by accident.
    """
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        instant = datetime(2026, 9, 18, 10, 30, tzinfo=UTC)
        cursor = encode_cursor(EventCursor(occurred_at=instant, seq=99))
        response = client.get(_url(before=cursor, file_id="file-acta"), headers=_BEARER)
        assert response.status_code == 200, response.text

        passed = log.calls[-1]["before"]
        assert isinstance(passed, EventCursor)
        assert passed.occurred_at == instant
        assert passed.seq == 99
        assert log.calls[-1]["file_id"] == "file-acta"
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# 5.5 — no total, and no credential configuration
# ---------------------------------------------------------------------------


def test_drive_sync_events_response_carries_no_total_count() -> None:
    """spec api-endpoints, scenario "la respuesta no trae total".

    Asserted as a CLOSED key set plus a recursive sweep for anything that smells
    like a count. The closed set is what makes this able to fail: adding
    ``total`` (or ``estimated_total``, or ``count``) to the response model turns
    it red, which a "no key named total" check alone would not do for a
    differently-named estimate.
    """
    log = _RecordingEventLog(_page(_record(), _record(), next_cursor="Y3Vyc29y"))
    # A non-empty health entry, so the sweep below also walks its keys.
    log.health = (_health(consecutive_failures=3),)
    client = _make_client(log)
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        body = response.json()

        # `sync_schedule` (bitacora-nombres-y-scroll-del-chat) describes the cron,
        # not the log: it carries no count, and the sweep below still proves it.
        # `run_health` (drive-sync-aislar-cambio-y-alertar) describes the runs of
        # each drive: a streak length, not a total of the log.
        assert set(body) == {"events", "next_cursor", "sync_schedule", "run_health"}
        assert body["next_cursor"] == "Y3Vyc29y"
        assert len(body["events"]) == 2

        offenders = [key for key in _all_keys(body) if _looks_like_a_count(key)]
        assert offenders == [], f"the response MUST NOT carry a total: {offenders}"
    finally:
        _cleanup()


def test_drive_sync_events_never_leak_credential_config() -> None:
    """spec api-endpoints, scenario "el endpoint no filtra configuracion de la credencial".

    The row handed to the endpoint carries a realistic failure diagnostic, and
    the service-account configuration is read from the live settings. Two
    assertions, for two different leaks:

    - no credential configuration value appears anywhere in the body — nothing
      pulls it into the response;
    - the published field set of an event is exactly the closed set of
      ``DriveSyncEventOut`` — so publishing one more fact is an edit to the
      schema, never a value that arrived with the row.
    """
    log = _RecordingEventLog(
        _page(
            _record(
                code="drive_fetch_failed",
                severity="error",
                message="drive refused the download for this file",
                payload={"reason": "forbidden", "http_status": 403},
            )
        )
    )
    client = _make_client(log)
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        body = response.json()

        settings = get_settings()
        for configured in (
            settings.drive_service_account_email,
            settings.drive_wif_project_number,
            settings.drive_wif_pool_id,
            settings.drive_wif_provider_id,
        ):
            if configured:
                assert configured not in response.text

        for secret in ("client_secret", "private_key", "credential", "service_account"):
            assert secret not in response.text.lower()

        assert set(body["events"][0]) == {
            "id",
            "run_id",
            "code",
            "severity",
            "occurred_at",
            "collection_id",
            "file_id",
            "source_id",
            "message",
            "payload",
            # bitacora-nombres-y-scroll-del-chat: the resolved name of the file.
            "file_name",
        }
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# 5.2 — the route is collection-scoped, which is what the guardrail reads
# ---------------------------------------------------------------------------


def test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone() -> None:
    """bitacora-seleccion-multiple D1: ONE route, bare, read-only.

    ``/drive-sync-events`` exists with ``GET`` only (the log is written by the
    engine, never by the API: D10), and the collection-scoped route it replaces
    is NOT registered any more. Two routes for the same read would be two ways
    of authorizing it, and the retired one would keep answering an old bundle
    that nothing tests.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    api_routes = [r for r in app.routes if isinstance(r, APIRoute)]
    route = next((r for r in api_routes if r.path == "/drive-sync-events"), None)
    assert route is not None, "the listing route is not registered in api/main.py"
    assert route.methods == {"GET"}, "the log is read-only over HTTP (D10)"

    retired = [
        r.path for r in api_routes if r.path == "/collections/{collection_id}/drive-sync-events"
    ]
    assert retired == [], "the collection-scoped route MUST NOT stay registered (D1)"


# ---------------------------------------------------------------------------
# bitacora-seleccion-multiple D3 -- the ceiling of 50 ids, AFTER authorization
# ---------------------------------------------------------------------------


def test_more_than_fifty_collection_ids_return_422_and_fifty_are_accepted() -> None:
    """spec api-endpoints, scenario "mas de 50 ids es 422, y 50 pasan".

    The ids are 51 and 50 repetitions of ONE authorized collection: the ceiling
    counts what the caller SENT, not what survives deduplication, and every
    repetition is in the caller's set so the red is the ceiling and not the gate.
    """
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        refused = client.get(_url(collection_ids=[_COLLECTION_ID] * 51), headers=_BEARER)
        assert refused.status_code == 422, refused.text
        assert "collection_id" in refused.text
        assert log.calls == [], "the listing MUST NOT run above the ceiling"

        accepted = client.get(_url(collection_ids=[_COLLECTION_ID] * 50), headers=_BEARER)
        assert accepted.status_code == 200, accepted.text
        # The handler lists the AUTHORIZED set, deduplicated -- not the raw query.
        assert log.calls[-1]["collection_ids"] == (_COLLECTION_ID,)
    finally:
        _cleanup()


def test_the_authorization_is_decided_before_the_query_is_validated() -> None:
    """spec api-endpoints, scenario "la autorizacion se decide antes que la forma de la query".

    401 -> 403 -> 422. An empty selection with a ``limit`` out of range is 403,
    and so is a foreign id repeated past the ceiling: the shape of a request is
    not revealed to a caller who may not make it. The control request at the
    end is the same malformed ``limit`` with an AUTHORIZED selection, which is
    422 -- so the 403s above are the gate and not some other refusal.
    """
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        empty = client.get(_url(collection_ids=(), limit=PAGE_SIZE_MAX + 1), headers=_BEARER)
        assert empty.status_code == 403, empty.text

        foreign = str(uuid.uuid4())
        over = client.get(_url(collection_ids=[foreign] * 51), headers=_BEARER)
        assert over.status_code == 403, over.text

        authorized = client.get(_url(limit=PAGE_SIZE_MAX + 1), headers=_BEARER)
        assert authorized.status_code == 422, authorized.text
        assert log.calls == []
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Correccion del review, U1 — el bucket sin coleccion cruza el endpoint
# ---------------------------------------------------------------------------


def test_the_unattributed_bucket_reaches_the_port_and_is_off_by_default() -> None:
    """``unattributed`` es la UNICA forma de llegar a tres de los 25 codigos.

    ``unattributed``, ``cursor_held`` y ``budget_starved`` se emiten con
    ``collection_id`` nulo, y en SQL una igualdad contra NULL nunca es
    verdadera: sin este parametro ninguna consulta del producto puede
    devolverlos. La mitad "por default no" es tan normativa como la otra —
    invertirlo cambiaria la respuesta de todo llamante existente sin que nadie
    tocara una linea.
    """
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log)
    try:
        assert client.get(_url(), headers=_BEARER).status_code == 200
        assert log.calls[-1]["unattributed"] is False

        response = client.get(_url(unattributed="true"), headers=_BEARER)
        assert response.status_code == 200, response.text
        assert log.calls[-1]["unattributed"] is True
        # La seleccion SIGUE viajando: es el alcance de autorizacion, aunque
        # la consulta del bucket no la lea.
        assert log.calls[-1]["collection_ids"] == (_COLLECTION_ID,)
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# bitacora-nombres-y-scroll-del-chat B4 — how often the sync runs
# ---------------------------------------------------------------------------


def _schedule_env(monkeypatch: pytest.MonkeyPatch, *, enabled: bool, dsn: str) -> None:
    monkeypatch.setenv("DRIVE_SYNC_ENABLED", "true" if enabled else "false")
    monkeypatch.setenv("DRIVE_SYNC_DATABASE_URL", dsn)
    get_settings.cache_clear()


_SWEEP_DSN = "postgresql+asyncpg://mobeats_drive_sync:x@db/mobeats_kb"


def test_drive_sync_events_response_carries_the_sync_schedule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """spec api-endpoints §la-bitacora-publica-la-frecuencia-del-sincronizador.

    The minutes are the SAME constant the cron registers, sorted ascending, and
    `enabled` is true with the flag on and the sweep DSN set.
    """
    from mobeats_kb.application.services.drive_sync_schedule import DRIVE_SYNC_CRON_MINUTES

    _schedule_env(monkeypatch, enabled=True, dsn=_SWEEP_DSN)
    client = _make_client(_RecordingEventLog(_page(_record())))
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        schedule = response.json()["sync_schedule"]

        assert schedule == {"enabled": True, "minutes_past_hour": [5, 20, 35, 50]}
        assert schedule["minutes_past_hour"] == sorted(DRIVE_SYNC_CRON_MINUTES)
    finally:
        _cleanup()
        get_settings.cache_clear()


@pytest.mark.parametrize(
    ("enabled", "dsn"),
    [(False, _SWEEP_DSN), (True, ""), (False, "")],
    ids=["flag-off", "no-sweep-dsn", "both-off"],
)
def test_drive_sync_events_schedule_is_off_unless_the_flag_and_the_sweep_dsn_are_set(
    monkeypatch: pytest.MonkeyPatch, enabled: bool, dsn: str
) -> None:
    """At the ROUTE: the handler reads both conditions, not only the flag.

    The minutes still travel when the sync is off: they describe the cron, and
    the screen decides what to say about a schedule that does not run.
    """
    _schedule_env(monkeypatch, enabled=enabled, dsn=dsn)
    client = _make_client(_RecordingEventLog(_page(_record())))
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        assert response.json()["sync_schedule"] == {
            "enabled": False,
            "minutes_past_hour": [5, 20, 35, 50],
        }
    finally:
        _cleanup()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# drive-sync-aislar-cambio-y-alertar C3 — run_health on the same response
# ---------------------------------------------------------------------------

_OTHER_COLLECTION_ID = str(uuid.uuid4())
_RUN_AT = datetime(2026, 9, 29, 12, 5, tzinfo=UTC)
_FAILING_SINCE = datetime(2026, 9, 29, 11, 50, tzinfo=UTC)
_HELD_SINCE = datetime(2026, 9, 29, 10, 5, tzinfo=UTC)


def _health(**overrides: Any) -> CorpusRunHealth:
    base: dict[str, Any] = {
        "drive_id": "drive-a",
        "collection_ids": (_COLLECTION_ID,),
        "consecutive_failures": 0,
        "failing_since": None,
        "last_error_code": None,
        "last_run_id": str(uuid.uuid4()),
        "last_run_at": _RUN_AT,
        "last_outcome": "ok",
        "held_runs": 0,
        "cursor_held_since": None,
    }
    base.update(overrides)
    return CorpusRunHealth(**base)


def _wire(entry: dict[str, Any]) -> dict[str, Any]:
    """Parse the instants back, so the comparison is on values and not on a format."""
    parsed = dict(entry)
    for key in ("last_run_at", "failing_since", "cursor_held_since"):
        if parsed[key] is not None:
            parsed[key] = datetime.fromisoformat(parsed[key])
    return parsed


def test_the_listing_carries_run_health_for_the_authorized_selection() -> None:
    """spec api-endpoints §la-bitacora-publica-la-salud-de-las-corridas-de-corpus.

    Two collections of the SAME drive: one entry, with both ids, projected field
    by field onto a CLOSED key set plus the server-computed ``alerting``. The
    read happens exactly ONCE per request (MUST be one extra read).
    """
    selection = (_COLLECTION_ID, _OTHER_COLLECTION_ID)
    entry = _health(
        collection_ids=selection,
        consecutive_failures=2,
        failing_since=_FAILING_SINCE,
        last_error_code="DriveUnavailable",
        last_outcome="failed",
        held_runs=3,
        cursor_held_since=_HELD_SINCE,
    )
    log = _RecordingEventLog(_page(_record()))
    log.health = (entry,)
    client = _make_client(log, collection_ids=selection)
    try:
        response = client.get(_url(collection_ids=selection), headers=_BEARER)
        assert response.status_code == 200, response.text

        run_health = response.json()["run_health"]
        assert [_wire(item) for item in run_health] == [
            {
                "drive_id": "drive-a",
                "collection_ids": list(selection),
                "consecutive_failures": 2,
                "failing_since": _FAILING_SINCE,
                "last_error_code": "DriveUnavailable",
                "last_run_id": entry.last_run_id,
                "last_run_at": _RUN_AT,
                "last_outcome": "failed",
                "held_runs": 3,
                "cursor_held_since": _HELD_SINCE,
                "failures_alerting": True,
                "held_alerting": False,
                "alerting": True,
            }
        ]
        assert log.health_calls == [{"org_id": _ORG_ID, "collection_ids": selection}]
    finally:
        _cleanup()


def test_run_health_is_present_on_older_pages_file_filters_and_the_bucket() -> None:
    """``run_health`` describes the DRIVE, not the page: ``before``, a file
    filter and ``unattributed=true`` answer the same list, read over the same
    authorized set."""
    log = _RecordingEventLog(_page(_record()))
    log.health = (_health(consecutive_failures=2, failing_since=_FAILING_SINCE),)
    client = _make_client(log)
    try:
        baseline = client.get(_url(), headers=_BEARER)
        assert baseline.status_code == 200, baseline.text
        expected = baseline.json()["run_health"]
        assert len(expected) == 1

        cursor = encode_cursor(EventCursor(occurred_at=_RUN_AT, seq=7))
        variants = {
            "older page": _url(before=cursor),
            "file filter": _url(file_id="file-acta"),
            "bucket": _url(unattributed="true"),
        }
        for label, url in variants.items():
            response = client.get(url, headers=_BEARER)
            assert response.status_code == 200, f"{label}: {response.text}"
            assert response.json()["run_health"] == expected, label

        assert [call["collection_ids"] for call in log.health_calls] == [(_COLLECTION_ID,)] * 4
    finally:
        _cleanup()


@pytest.mark.parametrize("failures", [0, 1, 2, 3])
def test_run_health_alerting_follows_the_shared_threshold(failures: int) -> None:
    """``alerting`` is the server's reading of the constant the worker logs at.

    The spec fixes it at two ("una corrida fallida es rutina"); the parameters
    straddle the boundary on both sides so ``>=`` vs ``>`` and a lowered
    threshold both turn a case red.
    """
    assert CONSECUTIVE_FAILURES_ALERT_THRESHOLD == 2
    log = _RecordingEventLog(_page(_record()))
    log.health = (
        _health(
            consecutive_failures=failures,
            failing_since=_FAILING_SINCE if failures else None,
            last_outcome="failed" if failures else "ok",
        ),
    )
    client = _make_client(log)
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        (entry,) = response.json()["run_health"]
        assert entry["alerting"] is (failures >= CONSECUTIVE_FAILURES_ALERT_THRESHOLD)
    finally:
        _cleanup()


@pytest.mark.parametrize(
    ("failures", "held", "failures_alerting", "held_alerting"),
    [
        pytest.param(0, 3, False, False, id="three-held-is-an-in-flight-deferral"),
        pytest.param(0, 4, False, True, id="four-held-alerts-alone"),
        pytest.param(1, 4, False, True, id="held-alerts-with-a-streak-below-its-threshold"),
        pytest.param(2, 3, True, False, id="failures-alert-with-held-below-its-threshold"),
        pytest.param(2, 4, True, True, id="both-causes"),
    ],
)
def test_run_health_alerting_is_either_cause_with_its_own_threshold(
    failures: int, held: int, failures_alerting: bool, held_alerting: bool
) -> None:
    """Correction RESILIENCE-001: an indefinitely held cursor ALERTS.

    ``held_alerting`` is ``held_runs >= CURSOR_HELD_ALERT_RUNS`` (4, the
    boundary is straddled at 3/4), ``failures_alerting`` is the streak rule, and
    ``alerting`` is their OR -- so "held alone" and "failures alone" both alert,
    which an AND would turn red. Each cause travels as its own server-computed
    boolean, so the screen never writes either threshold.
    """
    assert CURSOR_HELD_ALERT_RUNS == 4
    log = _RecordingEventLog(_page(_record()))
    log.health = (
        _health(
            consecutive_failures=failures,
            failing_since=_FAILING_SINCE if failures else None,
            last_outcome="failed" if failures else "ok",
            held_runs=held,
            cursor_held_since=_HELD_SINCE,
        ),
    )
    client = _make_client(log)
    try:
        response = client.get(_url(), headers=_BEARER)
        assert response.status_code == 200, response.text
        (entry,) = response.json()["run_health"]
        assert entry["held_runs"] == held
        assert datetime.fromisoformat(entry["cursor_held_since"]) == _HELD_SINCE
        assert entry["failures_alerting"] is failures_alerting
        assert entry["held_alerting"] is held_alerting
        assert entry["alerting"] is (failures_alerting or held_alerting)
    finally:
        _cleanup()


def test_run_health_reads_only_the_authorized_collections() -> None:
    """The read receives ``authorized.collection_ids`` -- deduplicated, in the
    caller's order -- NEVER the raw ``?collection_id`` list.

    The request repeats an id on purpose: the raw query is ``(A, B, A)`` and the
    authorized set is ``(A, B)``, so passing the requested ids is observable.
    """
    selection = (_COLLECTION_ID, _OTHER_COLLECTION_ID)
    log = _RecordingEventLog(_page(_record()))
    client = _make_client(log, collection_ids=selection)
    try:
        requested = (_COLLECTION_ID, _OTHER_COLLECTION_ID, _COLLECTION_ID)
        response = client.get(_url(collection_ids=requested), headers=_BEARER)
        assert response.status_code == 200, response.text
        assert response.json()["run_health"] == []

        assert log.health_calls == [{"org_id": _ORG_ID, "collection_ids": selection}]
        assert log.health_calls[-1]["collection_ids"] == log.calls[-1]["collection_ids"]
    finally:
        _cleanup()
