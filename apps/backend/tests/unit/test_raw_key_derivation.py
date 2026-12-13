"""Unit tests for the raw-object key derivation shared by download and delete (B4, unit 4.3).

Spec: ``source-download §la-clave-de-storage-sale-de-la-fila-autorizada``. Design D16/D19.

The two routes must agree on the key to the byte: the delete purges the object the download
serves. If each derived it on its own, a change to one would orphan objects (delete) or
fail to serve them (download) with no error anywhere.
"""

from __future__ import annotations

import inspect
import uuid

from mobeats_kb.application.services.upload_policy import (
    build_raw_storage_key,
    resolve_raw_storage_key,
)

_ORG = str(uuid.uuid4())
_SID = str(uuid.uuid4())


def test_resolve_raw_storage_key_prefers_the_persisted_key() -> None:
    assert (
        resolve_raw_storage_key(
            org_id=_ORG, source_id=_SID, storage_key="persisted/key.pdf", legacy_filename="x.pdf"
        )
        == "persisted/key.pdf"
    )


def test_resolve_raw_storage_key_derives_the_legacy_key_from_the_raw_filename() -> None:
    """MF-01: RAW, never sanitized, byte-identical to the ingest worker's derivation."""
    raw = "Límite de crédito (v2).pdf"
    assert resolve_raw_storage_key(
        org_id=_ORG, source_id=_SID, storage_key=None, legacy_filename=raw
    ) == build_raw_storage_key(_ORG, _SID, raw)


def test_resolve_raw_storage_key_is_none_without_key_and_without_filename() -> None:
    assert (
        resolve_raw_storage_key(org_id=_ORG, source_id=_SID, storage_key=None, legacy_filename=None)
        is None
    )
    assert (
        resolve_raw_storage_key(org_id=_ORG, source_id=_SID, storage_key=None, legacy_filename="")
        is None
    )


def test_download_and_delete_share_the_raw_key_derivation() -> None:
    """Both routers call the ONE function, and neither keeps an inline copy."""
    from mobeats_kb.api.routers import source_download, sources

    assert sources.resolve_raw_storage_key is resolve_raw_storage_key
    assert source_download.resolve_raw_storage_key is resolve_raw_storage_key

    # No inline derivation left in either handler: the shape is written in exactly one place.
    assert "build_raw_storage_key(" not in inspect.getsource(sources.delete_source)
    assert "build_raw_storage_key(" not in inspect.getsource(source_download)

    # Control: for a legacy row, the key each route would use is the same, and not None.
    key = resolve_raw_storage_key(
        org_id=_ORG, source_id=_SID, storage_key=None, legacy_filename="legacy.pdf"
    )
    assert key == f"{_ORG}/{_SID}/legacy.pdf"
