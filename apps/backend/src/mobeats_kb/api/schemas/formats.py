"""Pydantic schemas + metadata table for GET /collections/{collection_id}/sources/formats.

web-source-upload-and-delete, design.md D3 + spec api-endpoints
§supported-formats-endpoint + spec text-parsers
§registry-enumeration-is-the-single-source-of-truth.

``_FORMAT_META`` is the ONLY hand-maintained piece here — everything else is
DERIVED from the live parser registry (infrastructure/parsers/parser_factory.py
module-level ``_REGISTRY``) at request time, via the injected
``get_parser_factory()`` provider (never a hardcoded list — spec text-parsers).

If a registered content_type has no entry here, the router DEGRADES rather
than 500s: ``label = content_type`` and ``extensions = []``. The drift gate
that keeps that degrade path from masking a real gap is
``tests/unit/test_formats_contract.py`` (runs over the REAL registry).
"""

from __future__ import annotations

from pydantic import BaseModel

from mobeats_kb.api.settings import Settings

# Maps a registered parser content_type -> (human label, file-picker extensions).
# Keys MUST exactly match infrastructure/parsers/parser_factory.py's _REGISTRY.
_FORMAT_META: dict[str, tuple[str, tuple[str, ...]]] = {
    "application/pdf": ("PDF Document", (".pdf",)),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        "Word Document (DOCX)",
        (".docx",),
    ),
    "text/plain": ("Plain Text", (".txt",)),
    # ingest-markdown-json-and-decompression-bound: added in the SAME task as
    # the matching parser_factory.py `_REGISTRY` entry — test_formats_
    # contract.py's drift gate runs over the live registry and would fail on
    # a registry key with no metadata even transiently.
    "text/markdown": ("Markdown", (".md",)),
    # ingest-json-source-type: added in the SAME commit as the matching
    # parser_factory.py `_REGISTRY` entry — test_formats_contract.py's drift
    # gate runs over the live registry and would fail on a registry key with
    # no metadata even transiently.
    "application/json": ("JSON Document", (".json",)),
    # ingest-xlsx-source-type: added in the SAME commit as the matching
    # parser_factory.py `_REGISTRY` entry — test_formats_contract.py's drift
    # gate runs over the live registry and would fail on a registry key with
    # no metadata even transiently.
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (
        "Excel Spreadsheet (XLSX)",
        (".xlsx",),
    ),
    # ingest-csv-source-type: added in the SAME commit as the matching
    # parser_factory.py `_REGISTRY` entry — test_formats_contract.py's drift
    # gate runs over the live registry and would fail on a registry key with
    # no metadata even transiently. No `.tsv` extension entry (product
    # decision P3, NOT user-confirmed) — `.tsv` stays unselectable in the
    # frontend picker by deliberate omission; a `.tsv` file uploaded with
    # `content_type="text/csv"` still parses correctly (tab is in the
    # delimiter candidate set).
    "text/csv": ("CSV Document", (".csv",)),
    # ingesta-pptx: added in the SAME commit as the matching parser_factory.py
    # `_REGISTRY` entry. `.pptx` only — no `.pptm`/`.ppsx`/`.potx`. No
    # `_FORMAT_MAX_BYTES` entry: the effective cap is the global
    # upload_max_bytes (a deck's bulk is already-compressed media, so the
    # container bound, not an upload cap, is what limits expansion).
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": (
        "PowerPoint Presentation (PPTX)",
        (".pptx",),
    ),
    # ingesta-xls: added in the SAME commit as the matching parser_factory.py
    # `_REGISTRY` entry. `.xlt` (Excel 97-2003 template) shares the MIME and
    # the binary format, so it is advertised too; the OOXML siblings
    # (.xlsm/.xlsb/.xltx/.xltm) are not registered.
    "application/vnd.ms-excel": ("Excel 97-2003 (XLS)", (".xls", ".xlt")),
}

# review Unit 2 (RESIL-001): content_type -> the Settings attribute name for
# its OWN, format-specific ingestion cap, when one is STRICTER than the
# global `upload_max_bytes`. Before this map existed, `/formats` advertised
# (and the upload router enforced) only the 25 MiB global transport cap —
# so a JSON document between the format's own tighter cap and the global cap
# uploaded successfully (201), got enqueued, and only THEN failed in the
# worker with `parse_failed` (a message that reads "corrupted or unsupported
# format", which is false — the file is neither). A silent-rejection window
# for every retry, forever. Only formats with a tighter-than-transport
# ingestion-time bound belong here — most formats have none and fall back to
# the global cap alone.
_FORMAT_MAX_BYTES: dict[str, str] = {
    "application/json": "json_max_input_bytes",
    # ingest-xlsx-source-type: xlsx_max_upload_bytes (12 MiB) is tighter than
    # the global upload_max_bytes — same RESIL-001 rationale as json above.
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx_max_upload_bytes",
    # ingest-csv-source-type: csv_max_upload_bytes (6 MiB, product decision
    # P4, NOT user-confirmed) is tighter than the global upload_max_bytes —
    # same RESIL-001 rationale as json/xlsx above.
    "text/csv": "csv_max_upload_bytes",
    # ingesta-xls: xls_max_upload_bytes (12 MiB) is tighter than the global
    # upload_max_bytes. It is what bounds the SST size and the open time of a
    # BIFF workbook, and it is also the Drive size ceiling (resolve_max_bytes).
    "application/vnd.ms-excel": "xls_max_upload_bytes",
}


def resolve_max_bytes(content_type: str, settings: Settings) -> int:
    """The effective upload cap for ``content_type``: ``min(global, own)``.

    Never larger than the global ``upload_max_bytes`` — a format-specific
    entry in ``_FORMAT_MAX_BYTES`` can only TIGHTEN the effective cap, never
    loosen it beyond transport's own limit.
    """
    global_cap = settings.upload_max_bytes
    attr = _FORMAT_MAX_BYTES.get(content_type)
    if attr is None:
        return global_cap
    own_cap: int = getattr(settings, attr)
    return min(global_cap, own_cap)


def label_for_content_type(content_type: str | None) -> str | None:
    """Human-readable label for a source's MIME ``content_type``.

    Reused by ``GET /collections/{collection_id}/sources`` (the sources list's
    "format" column, product addition — not in the Figma frame) so that
    label can NEVER diverge from the one this module already serves at
    ``GET .../sources/formats``: both read the SAME ``_FORMAT_META`` table,
    the single hand-maintained source of truth guarded by
    ``tests/unit/test_formats_contract.py``'s drift gate.

    ``None`` in -> ``None`` out. A connector-ingested source (google_drive,
    openproject, transcript, video) carries no ``content_type`` in its
    ``config`` at all — only ``ManualConfig`` has the field
    (``api/schemas/source_config.py``) — and
    ``PostgresSourceFormatReader``'s own docstring documents this exact
    "absent means unknown" contract for the same JSONB key. The caller is
    responsible for rendering that ``None`` as an explained empty state,
    never as a blank cell with no explanation.

    Any non-``None`` MIME degrades the SAME way the ``/formats`` endpoint
    already does for a registered-but-unmapped type:
    ``_FORMAT_META.get(content_type, (content_type, ()))`` returns the raw
    MIME itself as the label rather than a generic placeholder or a 500 — a
    real (if unpolished) value beats silently hiding a format that
    legitimately exists.
    """
    if content_type is None:
        return None
    label, _extensions = _FORMAT_META.get(content_type, (content_type, ()))
    return label


class SupportedFormat(BaseModel):
    """One entry in the supported-formats list.

    Fields:
        content_type: MIME type string — the exact value the upload endpoint's
            ``content_type`` form field and the 415 check compare against.
        label: Human-readable name for a file-picker / UI dropdown.
        extensions: File extensions (e.g. [".pdf"]) for a native file input's
            ``accept`` attribute. Empty when the type is registered but has no
            metadata entry (degrade path — never a 500).
        max_bytes: This format's OWN effective upload cap (review Unit 2,
            RESIL-001) — ``min(SupportedFormatsResponse.max_bytes, a
            format-specific cap if one exists)``. Equal to the response-level
            global ``max_bytes`` for every format with no stricter cap of its
            own.
    """

    content_type: str
    label: str
    extensions: list[str]
    max_bytes: int


class SupportedFormatsResponse(BaseModel):
    """Response body for GET /collections/{collection_id}/sources/formats.

    Fields:
        formats: One entry per currently-registered parser content_type.
        max_bytes: The upload size cap (Settings.upload_max_bytes) — single
            source of truth for both the router's enforcement and the
            frontend's pre-flight validation.
    """

    formats: list[SupportedFormat]
    max_bytes: int
