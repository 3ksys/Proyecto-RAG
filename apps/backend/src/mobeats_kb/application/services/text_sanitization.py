"""sanitize_text — the single choke point for U+0000 (NUL) removal.

Design: openspec/changes/ingest-nul-sanitization-and-worker-logging/design.md D1/D2.
Spec: specs/text-sanitization/spec.md, requirement sanitize-nul-single-choke-point.

Invoked EXACTLY ONCE, in IngestDocumentUseCase.execute(), immediately after
``parser.parse(raw)`` and before ChunkingService.chunk() — never in a parser
(pdf_parser.py / docx_parser.py / txt_parser.py) and never in a persistence
adapter (Postgres chunk_repository, OpenSearch). Sanitizing at either adapter
was ruled out ON CORRECTNESS GROUNDS (invariant I-NUL-1): the use case writes
the SAME chunk.text to both Postgres (persist_chunks) and OpenSearch
(_search_port.index) in the same loop, and the OpenSearch write is wrapped in
a deliberate best-effort ``except Exception`` (degrades to pgvector-only). A
sanitization divergence introduced at either adapter would not fail the job
and would leave no trace, silently drifting Postgres and the search index out
of sync for the same chunk id.

PURE ``str -> str``, stdlib-only — same convention as this package's other
pure helpers (upload_policy.py, source_naming.py).
"""

from __future__ import annotations

# The ONLY codepoint this module ever touches. Deliberately narrow: other C0
# control characters (\x01-\x1F excluding NUL), lone surrogates, and
# ￾/￿ are explicitly OUT OF SCOPE (spec text-sanitization,
# "Alternativa explícitamente rechazada") — they are ugly but harmless, and
# stripping them would silently alter client document text the RAG later
# quotes verbatim. NUL is the only character Postgres's text/varchar columns
# reject outright, and the only one with a reproduced incident.
NUL = "\x00"


def sanitize_text(text: str) -> str:
    """Remove every U+0000 (NUL) codepoint from ``text``.

    No other character is modified. NUL is DELETED, not replaced with a
    visible placeholder: it is a control character with no textual
    representation, and substituting one would introduce noise into text the
    RAG cites verbatim.

    Args:
        text: Text returned by a parser's ``parse(raw)`` — may or may not
            contain NUL.

    Returns:
        ``text`` with all U+0000 characters removed. May be the empty string
        if ``text`` consisted entirely of NUL.
    """
    return text.replace(NUL, "")
