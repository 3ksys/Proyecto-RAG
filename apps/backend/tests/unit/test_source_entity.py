"""Unit tests for the ``Source`` domain entity's ``storage_key`` field.

web-source-upload-and-delete, design.md D1/MF-02: ``storage_key`` is the single
recorded fact linking a ``sources`` row to its raw-bucket S3 object. It is
declared ``str | None = None`` and LAST on the frozen dataclass because the
entity has 7 REQUIRED fields with no defaults — a bare (default-less) field
would break every existing construction site (``api/routers/sources.py`` for
all five source types, and ``tests/integration/test_source_repository.py``).

No Docker/Postgres needed — this is a pure dataclass-construction test, unlike
the persistence proof in ``tests/integration/test_source_repository.py``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId


def _base_kwargs() -> dict[str, object]:
    return {
        "id": SourceId("11111111-1111-1111-1111-111111111111"),
        "org_id": OrgId("22222222-2222-2222-2222-222222222222"),
        "project_id": CollectionId("33333333-3333-3333-3333-333333333333"),
        "name": "Test Source",
        "source_type": SourceType.MANUAL,
        "config": {"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        "created_at": datetime.now(UTC),
    }


def test_source_constructs_without_storage_key_kwarg() -> None:
    """Every existing construction site omits storage_key — it MUST default to None."""
    source = Source(**_base_kwargs())
    assert source.storage_key is None


def test_source_accepts_explicit_storage_key() -> None:
    """The upload endpoint (a later change) passes an explicit storage_key."""
    source = Source(**_base_kwargs(), storage_key="org/source-id/a.pdf")
    assert source.storage_key == "org/source-id/a.pdf"


def test_source_is_still_frozen() -> None:
    """The dataclass stays immutable after gaining the new field."""
    source = Source(**_base_kwargs())
    try:
        source.storage_key = "mutated"  # type: ignore[misc]
    except Exception as exc:  # noqa: BLE001 - dataclasses raise FrozenInstanceError
        assert "frozen" in str(exc).lower() or "FrozenInstance" in type(exc).__name__
    else:
        raise AssertionError("Source must stay frozen — mutation should have raised")
