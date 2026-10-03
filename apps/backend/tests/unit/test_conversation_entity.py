"""Unit tests: ``ConversationId`` + the ``Conversation`` / ``ConversationMessage`` entities.

Spec: conversation-persistence
  §conversation-id-value-object-mismo-molde-que-los-cinco-existentes
  §entidades-conversation-frozen-y-puras
Design: Decision 7 (``owner_user_id`` is a bare ``str``; ``UserId`` stays unused)

Precedent for this file's shape: ``tests/unit/test_source_entity.py`` — pure
dataclass construction, no Docker, no Postgres, no ``Settings()``.

STRICT TDD: written FIRST (RED), then ``ConversationId`` /
``ConversationMessageId`` land in ``domain/value_objects/ids.py`` and
``domain/entities/conversation.py`` is created (GREEN).

WHY ``owner_user_id`` IS NOT A VALUE OBJECT HERE (Decision 7)
---------------------------------------------------------
``owner_user_id`` is an OIDC subject: an opaque, issuer-scoped string we never mint.
``UserId.generate()`` mints a UUID v4 for a row of ``users``, so typing
``owner_user_id`` as ``UserId`` would assert a ``sub`` <-> ``users.id`` mapping that
exists nowhere in this system. The only invariant ``UserId`` would add
(non-empty) is already enforced twice: ``CHECK (owner_user_id <> '')`` in the
migration and the empty-``sub`` guard at the HTTP edge.
"""

from __future__ import annotations

import dataclasses
import uuid
from datetime import UTC, datetime

import pytest

from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage
from mobeats_kb.domain.value_objects.ids import (
    ConversationId,
    ConversationMessageId,
    OrgId,
)
from mobeats_kb.domain.value_objects.scope import ConversationScope

_OWNER_SUB = "auth0|abc123"


def _conversation_kwargs() -> dict[str, object]:
    return {
        "id": ConversationId.generate(),
        "org_id": OrgId("22222222-2222-2222-2222-222222222222"),
        "owner_user_id": _OWNER_SUB,
        "title": "How do I rotate the ingest credentials?",
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
        # PR3c unidad 3.5: the scope is a REQUIRED value on the row. Since
        # `a6b7c8d9e0f1` it is the ONLY scope the row declares (design D7).
        "scope": ConversationScope.general(),
    }


def _message_kwargs() -> dict[str, object]:
    return {
        "id": ConversationMessageId.generate(),
        "org_id": OrgId("22222222-2222-2222-2222-222222222222"),
        "owner_user_id": _OWNER_SUB,
        "conversation_id": ConversationId.generate(),
        "question": "How do I rotate the ingest credentials?",
        "created_at": datetime.now(UTC),
    }


# ---------------------------------------------------------------------------
# Requirement: conversation-id-value-object-mismo-molde-que-los-cinco-existentes
# ---------------------------------------------------------------------------


def test_conversation_id_generate_returns_uuid4_string() -> None:
    """Spec §Scenario: generate produce un UUID válido y str devuelve el valor."""
    cid = ConversationId.generate()

    parsed = uuid.UUID(cid.value)
    assert parsed.version == 4, f"generate() must mint a UUID v4, got v{parsed.version}"
    assert str(cid) == cid.value, "__str__ must return the raw value, not a repr"


def test_conversation_id_rejects_empty_value() -> None:
    """Spec §Scenario: un valor vacío es rechazado en construcción.

    Same mould as the five pre-existing ids: the guard lives in
    ``__post_init__`` and raises ``ValueError``, so an empty id can never reach
    a SQL bind parameter in the first place.
    """
    with pytest.raises(ValueError, match="ConversationId cannot be empty"):
        ConversationId(value="")


def test_conversation_message_id_follows_the_same_mould() -> None:
    """``ConversationMessageId`` is minted by us, so it is a typed id like the rest.

    NOT covered by tasks.md 1.2, which lists only ``ConversationId``. See the
    deviation recorded in apply-progress: ``ConversationMessage.id`` needs a
    type, every other entity in ``domain/entities/`` types its own id with its
    own value object (``Chunk.id: ChunkId``), and reusing ``ConversationId`` for
    a message would conflate two id spaces.
    """
    mid = ConversationMessageId.generate()

    assert uuid.UUID(mid.value).version == 4
    assert str(mid) == mid.value
    with pytest.raises(ValueError, match="ConversationMessageId cannot be empty"):
        ConversationMessageId(value="")


# ---------------------------------------------------------------------------
# Requirement: entidades-conversation-frozen-y-puras
# ---------------------------------------------------------------------------


def test_conversation_entities_are_frozen() -> None:
    """Spec §Scenario: las entidades son inmutables."""
    conversation = Conversation(**_conversation_kwargs())  # type: ignore[arg-type]
    message = ConversationMessage(**_message_kwargs())  # type: ignore[arg-type]

    with pytest.raises(dataclasses.FrozenInstanceError):
        conversation.title = "mutated"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        message.question = "mutated"  # type: ignore[misc]


def test_conversation_owner_user_id_stays_a_bare_str() -> None:
    """Decision 7: ``owner_user_id`` is NOT wrapped in a value object.

    Pinned by a test because "we deliberately did not type this field" is the
    kind of decision a later reader undoes as an oversight.
    """
    for entity in (Conversation, ConversationMessage):
        annotation = {f.name: f.type for f in dataclasses.fields(entity)}["owner_user_id"]
        assert annotation in ("str", str), (
            f"{entity.__name__}.owner_user_id must stay a bare str (Decision 7), got {annotation!r}"
        )


def test_conversation_message_carries_no_turn_index() -> None:
    """``turn_index`` is computed by the server, so the entity cannot carry it.

    Design Decision 3: the INSERT derives it with
    ``COALESCE(MAX(m.turn_index) + 1, 0)`` inside the statement itself. A field
    here would invite a caller to compute it in Python, which is the race the
    SQL aggregate exists to avoid — and the value it guessed would be silently
    ignored by the adapter.
    """
    names = {f.name for f in dataclasses.fields(ConversationMessage)}
    assert "turn_index" not in names, (
        "turn_index is server-computed (Decision 3); an entity field would be a lie"
    )


def test_conversation_entities_declare_defaulted_fields_last() -> None:
    """Spec §entidades-conversation-frozen-y-puras: defaults go LAST.

    Enforced by a test, not by convention: Python only raises at class-creation
    time when a NON-defaulted field follows a defaulted one, so the ordering can
    silently drift when a new required field is appended at the end with a
    throwaway default just to keep the class importable.
    """
    for entity in (Conversation, ConversationMessage):
        has_default = [
            f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING  # type: ignore[misc]
            for f in dataclasses.fields(entity)
        ]
        first_default = next((i for i, flag in enumerate(has_default) if flag), len(has_default))
        assert all(has_default[first_default:]), (
            f"{entity.__name__}: every field after the first defaulted one must also have a "
            f"default — got {has_default!r}"
        )


def test_conversation_message_optional_fields_default_to_the_failed_turn_shape() -> None:
    """Decision 2: a failed turn is persisted with ``answer = NULL``.

    The defaults are the failed-turn shape on purpose — constructing a message
    from a question alone yields exactly the row a hard failure writes, so the
    error path cannot forget a field.
    """
    message = ConversationMessage(**_message_kwargs())  # type: ignore[arg-type]

    assert message.answer is None
    assert message.confidence is None
    assert message.retrieval_agreement is None
    assert message.sources == ()
    assert message.usage is None


# ---------------------------------------------------------------------------
# PR3c unidad 3.5 — the persisted query scope (general-query-scope
# §el-scope-de-conversacion-es-un-valor-persistido)
# ---------------------------------------------------------------------------


def test_conversation_carries_its_scope_as_a_value_not_as_an_absence() -> None:
    """The scope of a conversation is a VALUE on the row, never an absence.

    ``general-query-scope`` §el-scope-de-conversacion-es-un-valor-persistido
    requires the scope to be persisted explicitly and to distinguish "one
    concrete area" from "General". Reading it off an absent column would be
    exactly the absence the requirement forbids.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    kwargs = _conversation_kwargs() | {"scope": ConversationScope.general()}
    conversation = Conversation(**kwargs)  # type: ignore[arg-type]

    assert conversation.scope == ConversationScope.general()
    assert conversation.scope.is_general
    assert conversation.scope.entries == ()


def test_a_conversation_scoped_to_an_area_names_that_area_in_its_scope() -> None:
    """A selection conversation names its areas in ``scope`` — and only there.

    An area spans N folders — its three sensitivity levels — so picking ONE of
    them to store in the row is the "lying row" ADR-040 rejected. The honest
    scope is the list of entries (design D7).
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry

    area = "55555555-5555-5555-5555-555555555555"
    kwargs = _conversation_kwargs() | {
        "scope": ConversationScope.selection((ScopeEntry(area_id=area, sensitivities=None),)),
    }
    conversation = Conversation(**kwargs)  # type: ignore[arg-type]

    assert conversation.scope.kind == "selection"
    assert conversation.scope.area_ids == (area,)


def test_the_conversation_entity_has_no_collection_or_area_field() -> None:
    """consulta-multi-area-coleccion 2.6: the entity lost ``collection_id`` with its column.

    Re-pointed from ``test_collection_id_stays_writable_so_a_legacy_row_can_still_be_expressed``:
    that positive control protected a field whose column ``a6b7c8d9e0f1``
    DROPPED (design D7). Keeping the field would let a writer state a collection
    the database can no longer store — the repository had to refuse it at
    runtime. Removing it makes that write unrepresentable instead. ``area_id``
    is asserted absent too: the areas live in ``scope.entries``.
    """
    names = {f.name for f in dataclasses.fields(Conversation)}
    assert not names & {"collection_id", "area_id", "project_id"}, (
        f"Conversation MUST declare its scope only through `scope`; got fields {sorted(names)!r}"
    )
    assert names == {
        "id",
        "org_id",
        "owner_user_id",
        "title",
        "created_at",
        "updated_at",
        "scope",
    }, f"unexpected Conversation fields: {sorted(names)!r}"


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion 3.1 — per-turn provenance (design D5)
# ---------------------------------------------------------------------------


def test_a_turn_without_citations_defaults_to_an_empty_provenance() -> None:
    """The failed-turn shape cites nothing, so its provenance is ``()`` -> ``'{}'``.

    ``'{}'`` is the VISIBLE value on the read side (D8): a turn that cites
    nothing exposes nothing, so every reader sees it -- failed turns included.
    """
    message = ConversationMessage(**_message_kwargs())  # type: ignore[arg-type]

    assert message.source_collection_ids == ()


def test_a_cited_turn_cannot_claim_an_empty_provenance() -> None:
    """``sources`` non-empty with ``()`` would persist ``'{}'``: VISIBLE to everybody.

    That is the one value that turns a forgotten provenance into exposed cited
    content, so it is refused at construction instead of persisted.
    """
    with pytest.raises(ValueError, match="provenance"):
        ConversationMessage(  # type: ignore[arg-type]
            **_message_kwargs(),
            sources=({"source_url": "kb://doc", "chunk_index": 0},),
        )


def test_a_cited_turn_accepts_its_collections_or_an_uncertain_provenance() -> None:
    cited = ConversationMessage(  # type: ignore[arg-type]
        **_message_kwargs(),
        sources=({"source_url": "kb://doc", "chunk_index": 0},),
        source_collection_ids=("33333333-3333-3333-3333-333333333333",),
    )
    uncertain = ConversationMessage(  # type: ignore[arg-type]
        **_message_kwargs(),
        sources=({"source_url": "kb://doc", "chunk_index": 0},),
        source_collection_ids=None,
    )

    assert cited.source_collection_ids == ("33333333-3333-3333-3333-333333333333",)
    assert uncertain.source_collection_ids is None, "None persists NULL: hidden for every reader"
