"""Governed-read decompression bound for zip-container (OOXML) formats.

ingest-markdown-json-and-decompression-bound, design.md Decision 1 / Decision 4.
Closes RISK-002-CAP.

Format-agnostic on purpose: takes only raw bytes + numeric bounds, no DOCX
knowledge and no ``Settings`` import, so XLSX/PPTX parsers can reuse it
unmodified (design.md D4). Callers: ``DOCXParser``, ``XLSXParser`` (with its
own ``xlsx_max_decompressed_bytes``) and ``PPTXParser`` (ingesta-pptx, with
the shared ``ooxml_max_decompressed_bytes`` and its own ``pptx_max_members``,
named in the diagnostic through ``max_members_setting``); each reads
``Settings`` itself and passes the values in here.

Security property this enforces (design.md D1): ``ZipInfo.file_size`` (and
any other header-declared size) is NEVER trusted — it is attacker-controlled
data read from the zip's own central directory, before any byte is actually
decompressed. Only bytes ACTUALLY PRODUCED by ``.open(entry)`` chunked reads
count against the cap, and the cap is CUMULATIVE across every member (a
byte cap that resets per member is insufficient — N members each under the
cap can still cumulatively exceed it).

A member count guard is enforced too: a cumulative byte cap alone does not
stop a zip containing millions of zero-byte entries, each of which still
allocates a decompressor object.
"""

from __future__ import annotations

import zipfile
from io import BytesIO

from mobeats_kb.infrastructure.parsers.base import ParseError


def assert_decompression_within_bounds(
    raw: bytes,
    *,
    max_total_bytes: int,
    max_members: int,
    chunk_size: int = 65_536,
    max_members_setting: str | None = None,
) -> None:
    """Raise ``ParseError`` if decompressing ``raw`` would cross either bound.

    Args:
        raw: Raw bytes of a zip-container file (e.g. a DOCX/XLSX/PPTX package).
        max_total_bytes: Cumulative cap, across every member, on bytes
            ACTUALLY produced by decompression. Never derived from any
            header-declared size.
        max_members: Maximum number of entries the archive may contain.
        chunk_size: Read granularity in bytes (default 64 KiB). The governed
            read aborts within one chunk of crossing ``max_total_bytes`` —
            it never fully materialises the offending payload.
        max_members_setting: Optional name of the setting ``max_members``
            came from, appended to the member-count diagnostic as
            ``(<name> exceeded)``. A label only — format-agnostic, no effect
            on acceptance. ``None`` (every caller but ``PPTXParser``) keeps
            the message exactly as it was.

    Returns:
        ``None`` if the archive is within both bounds — the caller may
        proceed to the real parse step.

    Raises:
        ParseError: If the archive is not a valid zip, has more than
            ``max_members`` entries, or its cumulative decompressed size
            (bytes actually read) crosses ``max_total_bytes``.
    """
    try:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            infolist = archive.infolist()
            if len(infolist) > max_members:
                setting = f" ({max_members_setting} exceeded)" if max_members_setting else ""
                raise ParseError(
                    f"Archive has {len(infolist)} members, exceeding the "
                    f"configured limit of {max_members}{setting}."
                )

            total_bytes = 0
            for member in infolist:
                with archive.open(member) as entry:
                    while True:
                        chunk = entry.read(chunk_size)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > max_total_bytes:
                            raise ParseError(
                                "Archive decompresses beyond the configured "
                                f"cap of {max_total_bytes} bytes (cumulative "
                                "across all members)."
                            )
    except zipfile.BadZipFile as exc:
        raise ParseError(f"Invalid or corrupt archive: {exc}") from exc
