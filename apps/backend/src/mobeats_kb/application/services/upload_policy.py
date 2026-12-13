"""Pure upload policy — sanitize / key / cap (web-source-upload-and-delete, design.md D7/D10).

PURE by design (design.md D2): no I/O, no Starlette, no FastAPI, no
infrastructure imports. This module is Strict-TDD-testable with zero HTTP
wiring — the router (api/routers/sources.py, the composition root) is the
only caller that touches request.stream()/MultiPartParser.

Three responsibilities, each load-bearing (design.md invariants table):

  sanitize_filename       — I-2 / SEV-002: the ONLY filename that ever reaches
                             ``config`` (via ManualConfig) and the storage key.
                             NFD-normalizes, strips diacritics, replaces unsafe
                             characters, and keeps ONLY the basename (path
                             traversal is neutralized structurally, not by a
                             blocklist of "../" patterns).
  build_raw_storage_key   — D1/I-2: byte-identical to
                             ingest_document.py:137's canonical_key and
                             workers/ingest.py:160's legacy derivation.
  assert_within_limit     — I-1/D7: the bounded-read cap check, called by the
                             router after EVERY chunk drained from
                             request.stream(). ``Content-Length`` is NEVER the
                             authority — this function is.
"""

from __future__ import annotations

import re
import unicodedata

# Every character NOT in this set is replaced with '_'. Deliberately ASCII-only
# (no locale-dependent behaviour) — extension dots and hyphens/underscores are
# preserved verbatim.
_SAFE_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]")
_COLLAPSE_UNDERSCORES_RE = re.compile(r"_+")

# Basenames that sanitize down to "nothing meaningful" (e.g. an all-traversal
# input like "../../..", or a genuinely empty string) fall back to this name —
# never an empty string, which would corrupt the storage key shape
# f"{org_id}/{source_id}/{filename}" (design.md D1/I-2).
_FALLBACK_NAME = "upload"

# Maximum length of the SANITIZED basename (stem + extension). Long enough for
# any real-world document name, short enough to stay well under filesystem/S3
# key-length limits even after the "{org_id}/{source_id}/" prefix is added.
_MAX_NAME_LENGTH = 200


class UploadTooLargeError(Exception):
    """Raised by assert_within_limit when the bounded read exceeds the cap.

    The router (api/routers/sources.py) catches this and raises
    HTTPException(413, ...) — this module never imports FastAPI/Starlette.
    """

    def __init__(self, read_so_far: int, limit: int) -> None:
        self.read_so_far = read_so_far
        self.limit = limit
        super().__init__(f"Upload body exceeded the {limit}-byte limit (read {read_so_far} bytes).")


class UnsupportedUploadTypeError(Exception):
    """Declared for module-surface parity with UploadTooLargeError (design.md
    Interfaces / Contracts — application/services/upload_policy.py).

    content_type validation itself is NOT a pure/offline concern: it must be
    checked against the LIVE parser registry (infrastructure/parsers/
    parser_factory.py's module-level _REGISTRY, via the injected
    get_parser_factory() provider), which this module deliberately does not
    import (D2 — pure policy stays free of that composition). The router
    performs that check directly and raises HTTPException(415, ...); this
    exception type exists so a future caller that DOES want a pure-Python
    signal (e.g. a CLI validator) has one to raise without depending on
    Starlette/FastAPI.
    """


def _strip_diacritics(value: str) -> str:
    """NFD-normalize and drop combining marks (category 'Mn').

    "Técnico" -> NFD decomposes 'é' into 'e' + COMBINING ACUTE ACCENT (Mn) ->
    dropping Mn characters yields "Tecnico".
    """
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _basename_only(value: str) -> str:
    """Return only the final path segment, splitting on BOTH '/' and '\\'.

    A raw browser-supplied filename could theoretically carry either separator
    (a crafted multipart part, or a Windows-authored '..\\x.pdf'). Threat
    matrix: path traversal into another org's S3 prefix.
    """
    normalized = value.replace("\\", "/")
    return normalized.rsplit("/", 1)[-1]


def sanitize_filename(raw: str) -> str:
    """Return a safe basename: NFD-normalized, diacritics stripped, unsafe
    characters replaced, path segments removed, truncated (extension kept),
    and never empty (spec uploaded-filename-sanitization; design.md I-2).

    The result is embedded verbatim into ``ManualConfig(filename=...)`` (D10)
    and into the raw-bucket storage key (D1) — it is the ONLY filename that
    ever reaches either place. It later resurfaces as every resulting chunk's
    citation ``source_url`` (ingest_document.py).
    """
    basename = _basename_only(raw)
    no_diacritics = _strip_diacritics(basename)
    safe = _SAFE_CHARS_RE.sub("_", no_diacritics)
    safe = _COLLAPSE_UNDERSCORES_RE.sub("_", safe).strip("_")

    if not safe or safe.strip(".") == "":
        # Empty input, or an input that was ENTIRELY traversal/dot segments
        # (e.g. "../../.." -> basename ".." -> stripped to "") — the fallback
        # keeps the storage-key shape valid (never an empty path segment).
        return _FALLBACK_NAME

    if len(safe) > _MAX_NAME_LENGTH:
        stem, dot, ext = safe.rpartition(".")
        if dot and stem:
            # Keep the extension; truncate the stem to fit the overall budget.
            keep = _MAX_NAME_LENGTH - len(dot) - len(ext)
            safe = f"{stem[: max(keep, 1)]}{dot}{ext}"
        else:
            safe = safe[:_MAX_NAME_LENGTH]

    return safe


def build_raw_storage_key(org_id: str, source_id: str, filename: str) -> str:
    """Return the raw-bucket key ``{org_id}/{source_id}/{filename}``.

    MUST be called with the SAME ``filename`` (the sanitized basename) that is
    embedded in ``ManualConfig`` — that identity is what makes the upload
    endpoint's ``storage_key`` byte-identical to the canonical key derived
    elsewhere (design.md D1/I-2, SEV-002).

    READ-004 correction: this is now the ONLY place the
    ``{org}/{sid}/{filename}`` shape is written as an f-string. Every other
    production derivation site CALLS this function instead of re-deriving the
    shape locally — ``application/use_cases/ingest_document.py``'s
    ``canonical_key``, ``infrastructure/workers/ingest.py``'s legacy
    ``effective_storage_key`` fallback, and ``api/routers/sources.py``'s
    DELETE-route legacy-filename fallback all call it — so the key-identity
    invariant is enforced in code, not only in prose.
    """
    return f"{org_id}/{source_id}/{filename}"


def resolve_raw_storage_key(
    *,
    org_id: str,
    source_id: str,
    storage_key: str | None,
    legacy_filename: str | None,
) -> str | None:
    """Return the effective raw-object key of an AUTHORIZED source row, or ``None``.

    The single derivation shared by ``DELETE /collections/{cid}/sources/{sid}`` (purge) and
    ``GET /sources/{sid}/download`` (serve): the persisted ``storage_key`` when the row has
    one, else the legacy key built from the RAW ``config->>'filename'`` (MF-01: never
    sanitized, byte-identical to the ingest worker's derivation) through
    ``build_raw_storage_key``. ``None`` when the row has neither, which the delete logs
    and the download treats as "no raw object".

    Every input is a field of the ROW the caller already authorized (or of the token's org,
    for ``org_id``); nothing from the request path, query or headers may reach this
    function except the ``source_id`` already resolved to that row (design RISK-001 /
    source-download §la-clave-de-storage-sale-de-la-fila-autorizada).
    """
    if storage_key is not None:
        return storage_key
    if legacy_filename:
        return build_raw_storage_key(org_id, source_id, legacy_filename)
    return None


def assert_within_limit(read_so_far: int, limit: int) -> None:
    """Raise UploadTooLargeError once ``read_so_far`` exceeds ``limit``.

    Called by the router after EVERY chunk drained from ``request.stream()``
    (design.md D7/I-1) — the sole enforcement point for the upload cap.
    ``Content-Length`` is never trusted as authority; only actual bytes
    consumed matter here. The boundary itself (``read_so_far == limit``) is
    allowed — the violation is strictly ``> limit``.
    """
    if read_so_far > limit:
        raise UploadTooLargeError(read_so_far, limit)
