# Exploration: fragmentos-en-panel-de-fuentes

Mirror of Engram `sdd/fragmentos-en-panel-de-fuentes/explore` (#3024), copied verbatim.

**What**: Explored showing chunk text in the chat Sources drawer and removing the link to the original.

**Why**: User decision 2026-10-06.

**Where**: rag/nodes/generator.py:96 (sources built = {source_url, chunk_index}; RetrievedChunk.text available, retrieval_port.py:51-57, reranker.py:148 lexical path too); api/schemas/query.py:267 and conversations.py:211 are open list[dict]; conversation_messages.sources jsonb NOT NULL DEFAULT '[]' (migration 20260820_0001_f7a8b9c0d1e2:161), written verbatim conversation_repository.py:1127, nulled when hidden :727, copied verbatim on share :901-959. Frontend: types/api.ts:112-115 closed QuerySource; lib/citations.ts:191 groupSources RE-PROJECTS chunks to {source_url,chunk_index} (would silently drop text); SourceGroupList.tsx:67-71 <a href target=_blank>; MessageBubble.tsx:66-79 CitationChip ALSO links to source_url.

**Learned**:

- source_url is NOT a Drive URL: ingest.py:124 = config.source_url or filename; Drive config (sync_drive_corpus.py:1859-1867) and uploads (upload_policy.py:104-106) set only filename. So href is a relative filename -> the link is broken today; user loses nothing functional.
- Persistence: text is NOT stored today. Option A (add "text" key to sources dict) needs ZERO DDL (jsonb opaque, schemas open); old turns lack text -> UI fallback. Backfill by (source_url, chunk_index) is unsound: source_url is ambiguous across collections (migration a6b7c8d9e0f1 D6 backfill made such turns NULL), and re-ingestion changes text. Option B (re-read at read time) shows current text, not what model saw, and needs a keyed lookup + RLS on read path.
- Access loss (req doc 5.6) is RESOLVED: conversation-sharing-area-level spec "una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura" + conversation-persistence D8: turn hidden whole (sources nulled in SQL) unless source_collection_ids <@ reader readable set. Stored text inherits this gate; share copies it verbatim to recipient, same gate.
- Never add chunk_id/source_id/collection_id to sources (conversations.py:196-201 invariant: sources reaches client verbatim).
- Chunk size: worker uses ChunkingService(chunk_size=300 tokens) ingest.py:302; top_k default 10, client max 100 (query.py schema:147) -> worst case ~100 chunks of text per turn in jsonb.
- Chunk text carries no path/sensitivity metadata (ingest/chunking never touch relative_path).
- Normative specs naming the frozen pair/link: chat-query:147,174,378-381,422,428-435; rag-graph:84,395,410,429; query-answering:118,698,744-749; frontend-e2e:90,215 (allows "enlace o texto citado"); frontend-auth:813 (index signature already allows extras). Only exact-equality backend test: tests/unit/rag/test_generator_node.py:100.
- Lane: no migration/auth/RLS -> Chico/Medio by criteria; recommend Medio (cross-stack contract, ~5 specs); persisted verbatim text in shared copies is a data-exposure surface -> consider review-risk/4R.

## Spec-phase addendum (2026-10-06)

The spec phase found one capability the exploration did not list: `support-agent-answer-experience`
(`panel-de-fuentes-contrato-visual-del-rebrand` requires "un ícono de enlace" per item, and
`source-drawer-card-exposes-rest-and-hover-focus-states` requires the card itself to receive keyboard
focus). See `specs/support-agent-answer-experience/spec.md`.
