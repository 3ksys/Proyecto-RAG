"""Composition root — dependency injection wiring.

This module is the ONLY place where concrete adapters are instantiated
and injected into use cases. Nothing else should instantiate adapters.

Design §2.2: "api/dependencies.py is the composition root: the only place
where adapters are instantiated and injected where use cases expect a port."

Wiring is implemented in B3+ when adapters and use cases are complete.
"""

from __future__ import annotations

# TODO (B3): Wire adapters to ports.
#
# Example (pseudocode):
#
# from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3Adapter
# from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
# from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
# from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqAdapter
# from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchAdapter
# from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaAdapter
#
# from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
# from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase
#
# async def get_ingest_use_case() -> IngestDocumentUseCase:
#     return IngestDocumentUseCase(
#         storage=S3Adapter(...),
#         embedding=OllamaAdapter(...),
#         search=OpenSearchAdapter(...),
#         queue=ArqAdapter(...),
#     )
