"""Pydantic schemas + metadata table for GET /projects/{project_id}/sources/formats.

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
}


class SupportedFormat(BaseModel):
    """One entry in the supported-formats list.

    Fields:
        content_type: MIME type string — the exact value the upload endpoint's
            ``content_type`` form field and the 415 check compare against.
        label: Human-readable name for a file-picker / UI dropdown.
        extensions: File extensions (e.g. [".pdf"]) for a native file input's
            ``accept`` attribute. Empty when the type is registered but has no
            metadata entry (degrade path — never a 500).
    """

    content_type: str
    label: str
    extensions: list[str]


class SupportedFormatsResponse(BaseModel):
    """Response body for GET /projects/{project_id}/sources/formats.

    Fields:
        formats: One entry per currently-registered parser content_type.
        max_bytes: The upload size cap (Settings.upload_max_bytes) — single
            source of truth for both the router's enforcement and the
            frontend's pre-flight validation.
    """

    formats: list[SupportedFormat]
    max_bytes: int
