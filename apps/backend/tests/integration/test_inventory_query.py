"""Integration: the client inventory through ``/query`` and ``/query/stream``, over real RLS.

Spec: client-document-inventory
  §el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno
  §el-filtro-por-cliente-no-es-un-oraculo
query-streaming §la-gramatica-del-stream-tiene-exactamente-un-evento-terminal
Design: "Estrategia de pruebas" -- the SECURITY INVARIANT, points (1), (2), (4), (5).

THE SETUP
---------
One org, the folder catalog of ``test_query_persists_turn`` (Tecnologia P/R/C, Marketing C,
Ventas P) plus the client catalog: "Ripio" with documents in Tecnologia (the reader's area A)
and "Acme Corp S.A." only in Marketing/C (area B, which the reader of A does NOT reach).
Every source has a ``done`` extraction, so the "catalog is still being completed" note never
muddies a byte comparison.

THE LLM IS A SEAM
-----------------
The analyzer's tool call is scripted (``intent=inventory`` + a ``client_mention``): the
classification is a model judgment and is exercised by the labeled-set tool, not here. What
IS real is everything the security invariant depends on: the authorization, the GUC, RLS,
the reader's SQL and the persisted turn. The generator is armed to FAIL if reached.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -v tests/integration/test_inventory_query.py
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine as _create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_query_tuning,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.application.use_cases.extract_source_clients import EXTRACTOR_VERSION
from mobeats_kb.domain.value_objects.client_name import normalize_client_name
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort
from tests.conftest import make_auth_override
from tests.integration.test_query_persists_turn import (
    _APP_PASSWORD,
    _APP_USER,
    _BEARER,
    _C,
    _DB_NAME,
    _FOLDER_COLLECTIONS,
    _MKT,
    _ORG_ID,
    _OWNER_PASSWORD,
    _OWNER_USER,
    _P,
    _PG_IMAGE,
    _R,
    _TEC,
    _claims,
    _FakeEmbedding,
    _FakeLLM,
    _FakeSearch,
    _seed_tenancy,
)
from tests.integration.test_query_turn import _events, _parse_sse
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_TEC_FOLDERS = tuple(_FOLDER_COLLECTIONS[(_TEC, level)] for level in (_P, _R, _C))
_TEC_P = _FOLDER_COLLECTIONS[(_TEC, _P)]
_TEC_R = _FOLDER_COLLECTIONS[(_TEC, _R)]
_MKT_C = _FOLDER_COLLECTIONS[(_MKT, _C)]

_GENERAL_QUESTION = "¿Qué documentos de clientes tenés disponibles?"
_ACME_QUESTION = "Listame los documentos de Acme"
_UNKNOWN_QUESTION = "Listame los documentos de Zeta Inexistente"
_RIPIO_DOC = "Ripio - BRD - Limite de crédito.pdf"
_RIPIO_ANNEX = "Ripio - Anexo.pdf"
_ACME_DOC = "Acme - Contrato marco.pdf"
_EMPTY_FILTERED = "No encontré documentos de ese cliente en las áreas a las que tenés acceso."


class _InventoryLLM(_FakeLLM):
    """Classifies ``inventory`` with a scripted mention; generating is a bug."""

    def __init__(self, mention: str | None = None) -> None:
        self.mention = mention
        self.generated = 0

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {"intent": "inventory", "filters": {}}
        if self.mention is not None:
            result["client_mention"] = self.mention
        return result

    async def generate(self, *args: Any, **kwargs: Any) -> str:
        self.generated += 1
        raise AssertionError("an inventory turn must never reach the generator")

    async def stream_with_usage(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:  # type: ignore[override]
        self.generated += 1
        raise AssertionError("an inventory turn must never reach the generator")
        yield  # pragma: no cover - makes this an async generator


@dataclass
class _FixedTuning(QueryTuningPort):
    tuning: QueryTuning

    async def for_org(self, org_id: str) -> QueryTuning:
        return self.tuning


# ---------------------------------------------------------------------------
# Container and seeds
# ---------------------------------------------------------------------------


async def _seed_inventory(owner_url: str) -> None:
    engine = _create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        ripio, acme = str(uuid.uuid4()), str(uuid.uuid4())
        for client_id, canonical, aliases in (
            (ripio, "Ripio", ("Ripio",)),
            (acme, "Acme Corp S.A.", ("Acme Corp S.A.",)),  # normalizes to "acme"
        ):
            await conn.execute(
                sa.text("INSERT INTO clients (id, org_id, canonical_name) VALUES (:i, :o, :n)"),
                {"i": client_id, "o": _ORG_ID, "n": canonical},
            )
            for alias in aliases:
                await conn.execute(
                    sa.text(
                        "INSERT INTO client_aliases (org_id, client_id, alias, alias_normalized) "
                        "VALUES (:o, :c, :a, :n)"
                    ),
                    {
                        "o": _ORG_ID,
                        "c": client_id,
                        "a": alias,
                        "n": normalize_client_name(alias),
                    },
                )
        for collection, name, client_id in (
            (_TEC_P, _RIPIO_DOC, ripio),
            (_TEC_R, _RIPIO_ANNEX, ripio),
            (_MKT_C, _ACME_DOC, acme),
        ):
            source_id = str(uuid.uuid4())
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, "
                    "config, version) VALUES (:i, :o, :c, :n, 'manual', 'completed', "
                    "CAST('{}' AS jsonb), 1)"
                ),
                {"i": source_id, "o": _ORG_ID, "c": collection, "n": name},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO source_clients (org_id, source_id, client_id, source_version, "
                    "mention, evidence, evidence_location) "
                    "VALUES (:o, :s, :c, 1, (SELECT canonical_name FROM clients WHERE id = :c), "
                    "'e', 'filename')"
                ),
                {"o": _ORG_ID, "s": source_id, "c": client_id},
            )
        # Every source of the org is extracted: the "catalog incomplete" note stays out.
        await conn.execute(
            sa.text(
                "INSERT INTO client_extractions (org_id, source_id, source_version, status, "
                "attempts, extractor_version) "
                "SELECT s.org_id, s.id, s.version, 'done', 1, :x FROM sources s "
                "WHERE s.org_id = :o AND NOT EXISTS (SELECT 1 FROM client_extractions e "
                "WHERE e.source_id = s.id AND e.org_id = s.org_id)"
            ),
            {"o": _ORG_ID, "x": EXTRACTOR_VERSION},
        )
    await engine.dispose()


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        asyncio.run(_seed_tenancy(endpoint.owner_url()))
        asyncio.run(_seed_inventory(endpoint.owner_url()))
        yield endpoint


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = _create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@dataclass
class _App:
    engine: AsyncEngine
    tuning: QueryTuning

    def client(self, claims: Claims, llm: LLMPort) -> httpx.AsyncClient:
        from mobeats_kb.api.main import app

        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
        app.dependency_overrides[get_rbac_service] = RbacService
        app.dependency_overrides[get_llm_adapter] = lambda: llm
        app.dependency_overrides[get_fast_llm_adapter] = lambda: llm
        app.dependency_overrides[get_embedding_adapter] = _FakeEmbedding
        app.dependency_overrides[get_search_adapter] = _FakeSearch
        app.dependency_overrides[get_query_tuning] = lambda: _FixedTuning(self.tuning)
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://kb")


@pytest.fixture
async def inventory_app(app_engine_url: str) -> AsyncIterator[_App]:
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    engine = _create_async_engine(app_engine_url)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    try:
        yield _App(engine=engine, tuning=QueryTuning(inventory_enabled=True))
    finally:
        in_flight = getattr(app.state, "in_flight_turns", None)
        if in_flight is not None:
            await in_flight.drain(10.0)
        app.dependency_overrides.clear()
        await engine.dispose()


def _reader_of_a(owner: str) -> Claims:
    """Reads every Tecnologia folder (area A) and nothing in Marketing (area B)."""
    return _claims(sub=owner, area_collection_ids={_TEC: _TEC_FOLDERS})


def _reader_of_a_and_b(owner: str) -> Claims:
    return _claims(sub=owner, area_collection_ids={_TEC: _TEC_FOLDERS, _MKT: (_MKT_C,)})


def _body(question: str, **extra: Any) -> dict[str, Any]:
    return {"question": question, "scope_kind": "general", **extra}


async def _post_json(client: httpx.AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post("/query", json=body, headers=_BEARER)
    assert response.status_code == 200, response.text
    return dict(response.json())


async def _post_stream_final(client: httpx.AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post("/query/stream", json=body, headers=_BEARER)
    assert response.status_code == 200, response.text
    frames = _events(_parse_sse(response.text))
    assert [f.kind for f in frames] == ["meta", "final"], [f.kind for f in frames]
    return dict(frames[-1].data)


async def _persisted_provenance(conn: AsyncConnection, owner: str, message_id: str) -> list[str]:
    async with conn.begin():
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        row = (
            await conn.execute(
                sa.text(
                    "SELECT source_collection_ids::text[] FROM conversation_messages WHERE id = :i"
                ),
                {"i": message_id},
            )
        ).one()
    return sorted(row[0] or [])


# ---------------------------------------------------------------------------
# The invariant
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("transport", ["json", "stream"])
async def test_inventory_never_names_a_client_outside_the_authorized_scope(
    inventory_app: _App, transport: str
) -> None:
    owner = f"auth0|inv-scope-{uuid.uuid4()}"
    llm = _InventoryLLM()

    async with inventory_app.client(_reader_of_a(owner), llm) as client:
        post = _post_json if transport == "json" else _post_stream_final
        body = await post(client, _body(_GENERAL_QUESTION))

    answer = body["answer"]
    assert "**Ripio** (2)" in answer, "control: the authorized client is listed"
    assert _RIPIO_DOC in answer.replace("\\", "")
    assert "acme" not in answer.casefold()
    assert "acme" not in json.dumps(body).casefold()
    assert body["sources"] == []
    assert body["confidence"] is None
    assert body["usage"] is None
    assert llm.generated == 0


@pytest.mark.asyncio
async def test_unauthorized_client_mention_is_byte_identical_to_unknown_client(
    inventory_app: _App, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|inv-oracle-{uuid.uuid4()}"
    strip = {"conversation_id", "message_id"}
    results: dict[str, dict[str, Any]] = {}
    provenance: dict[str, list[str]] = {}

    for label, mention, question in (
        ("unauthorized", "Acme", _ACME_QUESTION),
        ("unknown", "Zeta Inexistente", _UNKNOWN_QUESTION),
    ):
        async with inventory_app.client(_reader_of_a(owner), _InventoryLLM(mention)) as client:
            body = await _post_json(client, _body(question))
        provenance[label] = await _persisted_provenance(app_conn, owner, body["message_id"])
        results[label] = {k: v for k, v in body.items() if k not in strip}

    # Control: for a subject who DOES reach area B the same mention matches, so the identical
    # answers below come from the scope filter and not from a mention that matches nothing.
    async with inventory_app.client(_reader_of_a_and_b(owner), _InventoryLLM("Acme")) as client:
        reaches_b = await _post_json(client, _body(_ACME_QUESTION))
    assert "**Acme Corp S.A.** (1)" in reaches_b["answer"]

    assert results["unauthorized"]["answer"] == _EMPTY_FILTERED, "control: the empty filtered copy"
    assert results["unauthorized"] == results["unknown"]
    assert json.dumps(results["unauthorized"], sort_keys=True) == json.dumps(
        results["unknown"], sort_keys=True
    ), "byte for byte"
    assert provenance["unauthorized"] == provenance["unknown"] == []
    for label, body in results.items():
        text = json.dumps(body, ensure_ascii=False).casefold()
        assert "acme" not in text, f"{label}: the mention is never echoed"
        assert "zeta" not in text, f"{label}: the mention is never echoed"


@pytest.mark.asyncio
async def test_inventory_respects_the_selected_scope(inventory_app: _App) -> None:
    owner = f"auth0|inv-selected-{uuid.uuid4()}"
    llm = _InventoryLLM()
    claims = _reader_of_a_and_b(owner)

    async with inventory_app.client(claims, llm) as client:
        everything = await _post_json(client, _body(_GENERAL_QUESTION))
        selected = await _post_json(
            client,
            {
                "question": _GENERAL_QUESTION,
                "scope_kind": "selection",
                "entries": [{"area_id": _TEC, "sensitivities": None}],
            },
        )

    assert "Acme Corp" in everything["answer"], "control: the user reaches B in general scope"
    assert "acme" not in selected["answer"].casefold()
    assert "**Ripio** (2)" in selected["answer"]


@pytest.mark.asyncio
async def test_inventory_followup_after_revocation_drops_the_client(
    inventory_app: _App,
) -> None:
    owner = f"auth0|inv-revoked-{uuid.uuid4()}"
    llm = _InventoryLLM()

    async with inventory_app.client(_reader_of_a_and_b(owner), llm) as client:
        first = await _post_json(client, _body(_GENERAL_QUESTION))
    assert "Acme Corp" in first["answer"], "control: the opening turn names the client"

    # The same subject lost area B before asking again, in the same conversation.
    async with inventory_app.client(_reader_of_a(owner), llm) as client:
        followup = await _post_json(
            client, _body(_GENERAL_QUESTION, conversation_id=first["conversation_id"])
        )

    assert "acme" not in followup["answer"].casefold()
    assert "**Ripio** (2)" in followup["answer"]


@pytest.mark.asyncio
async def test_query_stream_inventory_emits_meta_then_final(
    inventory_app: _App, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|inv-stream-{uuid.uuid4()}"

    async with inventory_app.client(_reader_of_a(owner), _InventoryLLM()) as client:
        final = await _post_stream_final(client, _body(_GENERAL_QUESTION))
        detail = await client.get(f"/conversations/{final['conversation_id']}", headers=_BEARER)

    assert final["sources"] == []
    assert final["confidence"] is None
    assert final["usage"] is None
    assert "**Ripio** (2)" in final["answer"]
    (turn,) = detail.json()["turns"]
    assert turn["answer"] == final["answer"], "the persisted answer is the inventory"
    provenance = await _persisted_provenance(app_conn, owner, final["message_id"])
    assert provenance == sorted([_TEC_P, _TEC_R]), "provenance covers the counted collections"
