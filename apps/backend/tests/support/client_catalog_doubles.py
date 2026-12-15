"""In-memory doubles for the client-extraction use case, the worker job and the backfill.

``FakeClientCatalog`` implements ``ClientCatalogRepositoryPort`` in memory and records
the ORDER of its operations in ``events``, which is how the tests assert that the read
transaction closed before the LLM was called and that nothing was written when the
source-version/deleted fence is closed.

``ScriptedLLM`` is the ``generate_tool`` boundary: it returns a scripted payload, raises
a scripted exception, or runs a hook first (to simulate the source moving mid-flight).
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from mobeats_kb.ports.client_catalog_port import (
    ClientCandidate,
    ClientCatalogRepositoryPort,
    ClientWriteSession,
    SourceClientLink,
    SourceExtractionInput,
)
from mobeats_kb.ports.llm_port import LLMPort

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

    from mobeats_kb.ports.client_catalog_port import AliasRequest


class ScriptedLLM(LLMPort):
    """``generate_tool`` returns ``payload`` (or raises ``error``); everything else is unused."""

    def __init__(
        self,
        payload: dict[str, Any] | None = None,
        *,
        error: Exception | None = None,
        before: Callable[[], Awaitable[None]] | None = None,
        events: list[str] | None = None,
    ) -> None:
        self.payload = payload if payload is not None else {"clients": []}
        self.error = error
        self.before = before
        self.events = events
        self.calls: list[dict[str, Any]] = []

    async def generate(self, *args: Any, **kwargs: Any) -> str:  # pragma: no cover
        raise AssertionError("the extractor only uses generate_tool")

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        self.calls.append(
            {"system": system, "messages": messages, "tools": tools, "tool_choice": tool_choice}
        )
        if self.events is not None:
            self.events.append("llm")
        if self.before is not None:
            await self.before()
        if self.error is not None:
            raise self.error
        return self.payload


class _FakeWriteSession(ClientWriteSession):
    def __init__(self, catalog: FakeClientCatalog, source_id: str, version: int) -> None:
        self._catalog = catalog
        self._source_id = source_id
        self._version = version

    async def find_alias_owners(self, aliases_normalized: Sequence[str]) -> dict[str, str]:
        self._catalog.events.append("find_owners")
        return {
            a: self._catalog.aliases[a] for a in aliases_normalized if a in self._catalog.aliases
        }

    async def resolve_aliases(self, requests: Sequence[AliasRequest]) -> dict[str, str]:
        self._catalog.events.append("resolve")
        resolved: dict[str, str] = {}
        for request in sorted(requests, key=lambda r: r.alias_normalized):
            owner = self._catalog.aliases.get(request.alias_normalized)
            if owner is None:
                owner = request.client_id or str(uuid.uuid4())
                self._catalog.aliases[request.alias_normalized] = owner
                self._catalog.created_aliases.append(request.alias_normalized)
            resolved[request.alias_normalized] = owner
        return resolved

    async def replace_links(self, links: Sequence[SourceClientLink]) -> None:
        self._catalog.events.append("replace_links")
        self._catalog.links[self._source_id] = (self._version, tuple(links))

    async def record_status(
        self, status: str, *, error_code: str | None, extractor_version: str
    ) -> None:
        self._catalog.events.append("status")
        self._catalog.statuses.append(
            (self._source_id, self._version, status, error_code, extractor_version)
        )


class FakeClientCatalog(ClientCatalogRepositoryPort):
    def __init__(
        self,
        *,
        source: SourceExtractionInput | None = None,
        candidates: Sequence[ClientCandidate] = (),
        aliases: dict[str, str] | None = None,
        fence_open: bool = True,
        pending: Sequence[str] = (),
    ) -> None:
        self.source = source
        self.candidates = tuple(candidates)
        self.aliases: dict[str, str] = dict(aliases or {})
        self.fence_open = fence_open
        self.pending = tuple(pending)
        self.events: list[str] = []
        self.links: dict[str, tuple[int, tuple[SourceClientLink, ...]]] = {}
        self.statuses: list[tuple[str, int, str, str | None, str]] = []
        self.created_aliases: list[str] = []
        self.candidate_inputs: list[str] = []
        self.read_kwargs: list[dict[str, Any]] = []
        self.selection_calls: list[dict[str, Any]] = []

    async def read_source_for_extraction(
        self, org_id: str, source_id: str, *, max_chunks: int
    ) -> SourceExtractionInput | None:
        self.events.append("read")
        self.read_kwargs.append({"org_id": org_id, "source_id": source_id, "max": max_chunks})
        return self.source

    async def list_candidates(
        self, org_id: str, normalized_input: str, *, limit: int = 50
    ) -> tuple[ClientCandidate, ...]:
        self.events.append("candidates")
        self.candidate_inputs.append(normalized_input)
        return self.candidates

    async def find_alias_owners(
        self, org_id: str, aliases_normalized: Sequence[str]
    ) -> dict[str, str]:  # pragma: no cover - the writes go through the session
        raise AssertionError("alias writes must go through the write session")

    async def resolve_aliases(
        self, org_id: str, requests: Sequence[AliasRequest]
    ) -> dict[str, str]:  # pragma: no cover - the writes go through the session
        raise AssertionError("alias writes must go through the write session")

    async def list_sources_needing_extraction(
        self,
        org_id: str,
        *,
        collection_id: str | None,
        limit: int | None,
        include_failed: bool,
        extractor_version: str,
    ) -> tuple[str, ...]:
        self.events.append("select")
        self.selection_calls.append(
            {
                "collection_id": collection_id,
                "limit": limit,
                "include_failed": include_failed,
                "extractor_version": extractor_version,
            }
        )
        return self.pending if limit is None else self.pending[:limit]

    @asynccontextmanager
    async def write_session(
        self, org_id: str, source_id: str, *, expected_version: int
    ) -> AsyncIterator[ClientWriteSession | None]:
        self.events.append("write_open")
        if not self.fence_open:
            yield None
            self.events.append("write_close")
            return
        yield _FakeWriteSession(self, source_id, expected_version)
        self.events.append("write_close")


def source_input(
    *,
    source_id: str = "src-1",
    name: str = "Tekiio - Ripio - BRD.pdf",
    version: int = 1,
    relative_path: str | None = "Clientes/Restringido/Ripio/brd.pdf",
    chunks: Sequence[str] = ("Contrato con Ripio para la conciliacion bancaria.",),
) -> SourceExtractionInput:
    return SourceExtractionInput(
        source_id=source_id,
        name=name,
        version=version,
        relative_path=relative_path,
        chunk_texts=tuple(chunks),
    )
