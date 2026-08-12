# Delta for chunking-bge-tokenizer

| Field | Value |
|---|---|
| Capability | `chunking-bge-tokenizer` |
| Base spec | `openspec/changes/bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D9 |

## ADDED Requirements

### Requirement: chunking-bge-tokenizer-loads-without-outbound-network

The BGE-m3 tokenizer used by `BgeTokenCounter` MUST be available to the worker at startup without requiring a runtime network request to any third-party host. Ingestion MUST NOT depend on reaching an external host to obtain the tokenizer at runtime.

#### Scenario: the worker starts and ingests with outbound network unavailable

- GIVEN the worker process starts with outbound network access to third-party hosts blocked
- WHEN a document is ingested through `ChunkingService` with `BgeTokenCounter`
- THEN the tokenizer loads successfully and ingestion completes without any outbound request to a third-party host

#### Scenario: no unauthenticated third-party request warning is emitted at startup

- GIVEN the worker starts in a production-equivalent image
- WHEN startup completes
- THEN no log line reports an unauthenticated or unexpected request to a third-party tokenizer host
