"""Unit tests: IngestDocumentUseCase sanitizes U+0000 (NUL) at the single
choke point (design.md D1) and preserves invariant I-NUL-1 — Postgres and
OpenSearch receive byte-identical text for the same chunk id.

Strict TDD: written FIRST. Before the sanitize_text() call is wired into
ingest_document.py, `test_nul_in_parsed_text_never_reaches_persist_chunks`
and `test_postgres_and_opensearch_receive_identical_sanitized_text` MUST fail
(the fakes below capture raw, NUL-laden text).

Uses the SAME fake-based unit style as test_ingest_document_use_case_logging.py
— no testcontainers, no KB_REQUIRE_INTEGRATION — because IngestDocumentUseCase
depends only on ports, and a plain in-memory ChunkRepositoryPort + SearchPort
fake is sufficient to observe exactly what text reaches each of the two writes
inside the SAME execute() call. This is deliberately NOT the (heavier)
testcontainer-based integration test: I-NUL-1 is about what the use case
HANDS to each port, which fakes observe directly and cheaply.
"""

from __future__ import annotations

from typing import Any

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
from mobeats_kb.domain.entities.chunk import Chunk

# ---------------------------------------------------------------------------
# Minimal fakes
# ---------------------------------------------------------------------------


class _FakeStorage:
    async def get_object(self, bucket: str, key: str) -> bytes:
        return b"raw-bytes"

    async def put_object(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        return None


class _NulParser:
    """Simulates a parser (PDF/DOCX/TXT — any of them) that returned NUL."""

    def __init__(self, text: str) -> None:
        self._text = text

    def parse(self, raw: bytes) -> str:
        return self._text


class _NulParserFactory:
    def __init__(self, text: str) -> None:
        self._text = text

    def get_parser(self, content_type: str) -> _NulParser:
        return _NulParser(self._text)


class _FakeChunkRepo:
    """Records the exact Chunk objects passed to persist_chunks — this is the
    Postgres side of invariant I-NUL-1.
    """

    def __init__(self) -> None:
        self.status_updates: list[tuple[str, str, str | None]] = []
        self.persisted_chunks: list[Chunk] = []

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        return False

    async def update_source_status(
        self, source_id: str, status: str, error_message: str | None = None
    ) -> None:
        self.status_updates.append((source_id, status, error_message))

    async def has_active_chunks(self, source_id: str) -> bool:
        return False

    async def soft_delete_active_chunks(self, source_id: str) -> int:
        return 0

    async def bump_source_version(self, source_id: str) -> None:
        return None

    async def get_source_version(self, source_id: str) -> int:
        return 1

    async def persist_chunks(self, chunks: list[Chunk], version: int = 1) -> None:
        self.persisted_chunks.extend(chunks)


class _FakeSearchPort:
    """Records the exact documents passed to index() — this is the OpenSearch
    side of invariant I-NUL-1.
    """

    def __init__(self) -> None:
        self.indexed_documents: list[tuple[str, dict[str, Any]]] = []

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        self.indexed_documents.append((doc_id, document))

    async def index_bulk(
        self, index_name: str, documents: list[tuple[str, dict[str, Any]]]
    ) -> None:
        # This fake DUCK-TYPES SearchPort instead of subclassing it, so it does
        # not inherit the port's default `index_bulk`. When the pipeline switched
        # to bulk indexing, the missing method raised AttributeError, the
        # use case's best-effort `except` swallowed it, and this test failed on
        # an empty index — which is how the swallowing itself was found.
        for doc_id, document in documents:
            await self.index(index_name, doc_id, document)

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def delete(self, index_name: str, doc_id: str) -> None:
        return None

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        return 0


def _make_use_case(
    parsed_text: str, chunk_repo: _FakeChunkRepo, search_port: _FakeSearchPort
) -> IngestDocumentUseCase:
    return IngestDocumentUseCase(
        storage=_FakeStorage(),  # type: ignore[arg-type]
        parser_factory=_NulParserFactory(parsed_text),
        chunking_service=ChunkingService(),
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
        search_port=search_port,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# Core sanitization behaviour
# ---------------------------------------------------------------------------


async def test_nul_in_parsed_text_never_reaches_persist_chunks() -> None:
    """A NUL embedded in the parser's output must be gone by the time
    persist_chunks() is called — the choke point sits between parse() and
    chunk(), so persist_chunks NEVER sees U+0000.
    """
    chunk_repo = _FakeChunkRepo()
    search_port = _FakeSearchPort()
    parsed_text = "clean text before\x00clean text after, long enough to survive chunking rules."
    use_case = _make_use_case(parsed_text, chunk_repo, search_port)

    result = await use_case.execute(
        org_id="org-1",
        project_id="proj-1",
        source_id="src-nul-1",
        source_type="manual",
        storage_key="org-1/src-nul-1/doc.pdf",
        content_type="application/pdf",
    )

    assert result is None
    assert chunk_repo.persisted_chunks, "Expected at least one persisted chunk"
    for chunk in chunk_repo.persisted_chunks:
        assert "\x00" not in chunk.text, f"NUL leaked into persisted chunk text: {chunk.text!r}"


# ---------------------------------------------------------------------------
# I-NUL-1 — the invariant's only guard: both ports receive IDENTICAL text
# ---------------------------------------------------------------------------


async def test_postgres_and_opensearch_receive_identical_sanitized_text() -> None:
    """I-NUL-1: for the SAME chunk id, the text handed to persist_chunks
    (Postgres) and the text handed to _search_port.index (OpenSearch) MUST be
    the exact same string, and NEITHER may contain U+0000.

    This test would FAIL if sanitization were ever moved into either adapter
    instead of the shared use-case choke point: an adapter-local sanitizer
    would, by construction, only clean the text on ITS OWN side — the fakes
    here capture what the use case ACTUALLY HANDS to each port, not what an
    adapter does internally, so a hypothetical Postgres-only or
    OpenSearch-only sanitizer would leave one side's captured text containing
    NUL while the other side's does not, breaking the equality/no-NUL
    assertions below.
    """
    chunk_repo = _FakeChunkRepo()
    search_port = _FakeSearchPort()
    parsed_text = "postgres and search must match\x00even with a null right here in the middle."
    use_case = _make_use_case(parsed_text, chunk_repo, search_port)

    result = await use_case.execute(
        org_id="org-1",
        project_id="proj-1",
        source_id="src-nul-2",
        source_type="manual",
        storage_key="org-1/src-nul-2/doc.pdf",
        content_type="application/pdf",
    )

    assert result is None
    assert chunk_repo.persisted_chunks, "Expected at least one persisted chunk"
    assert search_port.indexed_documents, "Expected at least one indexed document"

    postgres_text_by_id = {str(c.id.value): c.text for c in chunk_repo.persisted_chunks}
    opensearch_text_by_id = {doc_id: doc["text"] for doc_id, doc in search_port.indexed_documents}

    assert postgres_text_by_id.keys() == opensearch_text_by_id.keys()
    for chunk_id, pg_text in postgres_text_by_id.items():
        os_text = opensearch_text_by_id[chunk_id]
        assert pg_text == os_text, (
            f"chunk {chunk_id}: Postgres text {pg_text!r} != OpenSearch text {os_text!r}"
        )
        assert "\x00" not in pg_text
        assert "\x00" not in os_text


# ---------------------------------------------------------------------------
# Ordering: sanitization sits BEFORE the no-text-extracted guard
# ---------------------------------------------------------------------------


async def test_text_emptied_by_sanitization_marks_no_text_extracted() -> None:
    """A document whose entire parsed text is U+0000 must sanitize down to an
    empty string and fall into the EXISTING no-text-extracted guard — the
    sanitize_text() call must sit BEFORE that guard, not after (design.md D1
    "Si el saneo vacía el texto"). Zero chunks are persisted, and the failure
    message is the pre-existing one, not a new one.
    """
    chunk_repo = _FakeChunkRepo()
    search_port = _FakeSearchPort()
    all_nul_text = "\x00\x00\x00\x00"
    use_case = _make_use_case(all_nul_text, chunk_repo, search_port)

    result = await use_case.execute(
        org_id="org-1",
        project_id="proj-1",
        source_id="src-nul-empty",
        source_type="manual",
        storage_key="org-1/src-nul-empty/doc.pdf",
        content_type="application/pdf",
    )

    assert result is None
    assert chunk_repo.status_updates == [
        ("src-nul-empty", "failed", "No text extracted from document")
    ]
    assert chunk_repo.persisted_chunks == []
    assert search_port.indexed_documents == []


async def test_text_with_only_whitespace_after_sanitization_marks_no_text_extracted() -> None:
    """NUL interleaved with only whitespace also sanitizes down to a
    whitespace-only string, which the pre-existing `.strip()` check already
    treats as empty — no new code path, same guard as pure-NUL input.
    """
    chunk_repo = _FakeChunkRepo()
    search_port = _FakeSearchPort()
    text = "  \x00 \x00\n\x00\t "
    use_case = _make_use_case(text, chunk_repo, search_port)

    result = await use_case.execute(
        org_id="org-1",
        project_id="proj-1",
        source_id="src-nul-ws",
        source_type="manual",
        storage_key="org-1/src-nul-ws/doc.pdf",
        content_type="application/pdf",
    )

    assert result is None
    assert chunk_repo.status_updates == [
        ("src-nul-ws", "failed", "No text extracted from document")
    ]
    assert chunk_repo.persisted_chunks == []
