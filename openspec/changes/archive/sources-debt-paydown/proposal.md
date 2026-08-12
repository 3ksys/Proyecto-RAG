# Proposal: sources-debt-paydown

**PRD traceability**: §11.3 "Ingesta de Fuentes" (`GET`/`DELETE /projects/{id}/sources`), §4.2 step 2 (ingest failure path), §10 perf table (`GET .../sources` P95 300 ms), §12 DoD ("al menos un caso de error").

**Inputs** (no explore phase — these ARE the exploration): the two approved implementation receipts of `web-source-upload-and-delete` (`reviews/implementation/`, `reviews/implementation-frontend/`). Their `residuals_recorded_not_fixed` lists are this change's backlog.

## Intent

The previous change shipped approved but with residuals *recorded, not fixed*, because both review lineages were terminal at `approved`. Two are user-facing traps, one is an unexplained cloud dependency observed live in AWS, one is the tightest missing gate on the CRITICAL that review found. Pay them down in one bounded change **before** the next two features (duplicate detection, then new file types) build on top.

## Code-wins corrections to the inputs

| Input claim | Reality in code — THE CODE WINS |
|---|---|
| "expose the `error_message` column" | **There is no `sources.error_message` column.** The diagnosis is written into `sources.config->>'error'` as raw `str(exc)` (`chunk_repository.py:119-127`). Exposing it means selecting one JSONB key, not a column. |
| `bge_token_counter.py:19` — "In production images the cache is pre-populated at build time to eliminate runtime network dependency" | **False.** `apps/backend/Dockerfile` never pre-populates the HF cache and never sets `HF_HOME`. `Tokenizer.from_pretrained("BAAI/bge-m3")` runs at worker startup (`worker_settings.py::_worker_startup`). That docstring and ADR-025 §Consecuencias describe an intention, not the shipped image. |
| "the appended column must go LAST to keep `id` at index 4" | **Confirmed** — `_LIST_SOURCES_SQL` ends with `s.id::text` (index 4), pinned against real Postgres at `test_list_sources_rls.py:429`. Appending *after* it preserves the pin. But that assertion's own failure message ("The last column ... must be sources.id"), `sources.py:217-220` and `schemas/sources.py:65-69` all assert "LAST" and go stale. Update all three — this repo has already shipped stale-comment defects three times (ledger `READABILITY-001..006`). |

## Scope

### In scope

| # | Item | Where |
|---|---|---|
| 1 | **FCD-1 + RESIL-107** (highest value). Bound the delete with a timeout/`AbortSignal` at the fetch chokepoint, paired with the pending dismissal block; make the header X match its behaviour. The bound is what makes the block *correct*. | `lib/api/client.ts`, `DeleteConfirmDialog.tsx:104-107`, `components/ui/dialog.tsx:47` |
| 2 | Surface the failure reason on a `Fallido` row. Today the row is opaque and the diagnosis lives only in worker logs inside the cluster. | `_LIST_SOURCES_SQL`, `SourceSummary`, `types/api.ts`, `SourceList.tsx` |
| 3 | Remove the runtime Hugging Face dependency — bake the BGE-m3 tokenizer into the image (preferred over merely setting `HF_TOKEN`: it *eliminates* the dependency instead of authenticating it). AWS embeds via Bedrock Cohere, so nobody expects an HF dependency to exist — that is what makes the failure mode confusing. | `apps/backend/Dockerfile`, `bge_token_counter.py`, ADR-025 |
| 4 | **RES-1**: assert `soft_delete('<UPPER-CASE-ALIAS>')` returns `ref.id` equal to the canonical seeded id. Currently absent — the file asserts `storage_key`/`source_type`/`legacy_filename` only. ~5 lines, tightest gate on RISK-001. | `tests/integration/test_source_repository.py:322-460` |
| 5 | **FCD-2** stale banner across a source-type change; **FCD-3** `errorMessageFor`'s back-compat clause renders error copy while the caller says there is none; **RELI-003 residual** — the 409 test asserts element *presence*, never the 409-specific *string*. | `CreateSourceForm.tsx:117,247-252`, `DeleteConfirmDialog.tsx:70-82`, `tests/unit/SourcesPanel.test.tsx` |

### Out of scope

| Item | Why |
|---|---|
| `docs/architecture/estado-actual.md` | The uncommitted +413/-113 rewrite in the working tree is not yet confirmed by the user as theirs to keep. **Blocked**, not deferred. |
| **RISK-002** (compressed-vs-decompressed size bound) | **Deliberately deferred to the future XLSX/PPTX change**, which is already in the parser layer. Touching that layer twice is waste. This omission is a decision, not an oversight. |
| Duplicate-source detection on upload; JSON/MD/XLSX/PPTX/OCR | The user's next two changes, in that order. |
| RESIL-004 (upload admission control), RESIL-104 (client size pre-check) | Capacity/UX, not defects in this scope. |
| Pre-existing frontend branch-coverage debt in 7 untouched files | Structural; pre-dates this work. |

### Frozen — do NOT reopen

Multipart through the API · `Action.DELETE` for delete · S3 purge on delete · the bounded-read cap · the 3 MIME types · backward compatibility of the 4 JSON source types · amendment **AM-1**. Item 1 must not weaken the RESIL-106 dismissal block — it must make it *correct*.

## Approach

Items 2, 4 and 5 are narrow and additive. Item 3 is image/build work: move an existing dependency from runtime to build time. Item 1 is the only structural one — see below.

## The one real design question (sdd-design decides; this proposal does NOT)

The `AbortSignal`/timeout belongs in `apps/frontend/lib/api/client.ts`, the ONLY module allowed to call `fetch`, therefore shared by `useProjects`, `useSources`, `useQueryKnowledge`, `useCreateSource`, `useUploadSource`, `useDeleteSource`, `useSupportedFormats` and the logout path. **This is not a dialog fix — it is a change to the single chokepoint every request passes through.** Open:

1. One global timeout, or a per-call override?
2. Can a 25 MiB multipart upload share a timeout with `GET /projects`?
3. How does an abort surface to the caller so the UI distinguishes "timed out" from "server rejected"?
4. Is an aborted DELETE safe to retry? (Relevant: the endpoint **is** idempotent by design — a repeat DELETE returns 204 and re-runs both purges.)
5. `client.ts` has **two** fetch sites: the main call (`:78`) and the dev-autologin retry (`:101`). Guarding only one makes the guarantee partial.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `frontend-auth`: requirement `api-client-adjunta-bearer-y-maneja-errores-http` gains timeout/abort behaviour.
- `sources-management`: failure reason rendered on the list; the non-dismissible dialog becomes bounded; banner staleness and error-copy gating.
- `api-endpoints`: `GET /projects/{id}/sources` response gains one field.
- `chunking-bge-tokenizer`: the tokenizer MUST load with no outbound network.

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| A global timeout aborts a legitimately slow 25 MiB upload — trading the trap for a worse failure mode | Med | Design answers Q1/Q2; the upload gets its own bound. RED test on the upload path before the guard lands. |
| Exposing `config->>'error'` leaks internals: the value is raw `str(exc)`, and `sources.config` ALSO holds `api_key` for `openproject` (PRD §11.3) | **Med** | Select **only** the `error` key, never `config`. Spec decides sanitization/truncation. The frontend receipt verified that no exception string or server internal reaches the DOM — this change must not silently break that property. |
| The appended column breaks the index-4 `id` pin | Low | Append strictly after `s.id::text`; the real-Postgres assertion is the gate. Update the three stale "LAST" texts. |
| Frontend branches pass at 80.03% — a margin of ~one branch | Med | Every new branch ships with its own test in the same slice. |
| Baking the tokenizer grows the backend image | Low | `tokenizer.json` only (~17 MB), not model weights. |

## Rollback Plan

Every item is independently revertable; there is **no DB migration and no data change**, so no down-migration exists or is needed.

- **1** — revert `client.ts` + `DeleteConfirmDialog.tsx`. Restores the pre-existing trap; not a new break.
- **2** — drop the appended `SELECT` expression and the schema field. The JSON field is additive; a client that does not read it is unaffected.
- **3** — revert the Dockerfile layer; the worker returns to fetching from HF Hub at startup (today's behaviour).
- **4, 5** — test/copy-only. Revert freely.

## Dependencies

- Image build needs network access to the HF Hub **at build time** — that is precisely the point of item 3: move the dependency out of runtime.
- No new runtime service, no new package, no infra change.

## Success Criteria

- [ ] A delete that never settles aborts within the bound; the dialog then becomes dismissible and shows copy distinct from "server rejected".
- [ ] The header X is hidden or visibly disabled while pending — affordance matches behaviour.
- [ ] A `Fallido` row shows its reason in the UI with no cluster-log access, and no `api_key` or internal path reaches the DOM.
- [ ] The worker starts with zero outbound HF Hub requests; the `"You are sending unauthenticated requests to the HF Hub"` line is gone.
- [ ] `soft_delete('<UPPER-CASE-ALIAS>')` returns `ref.id` == the canonical seeded id, and the assertion fails if `id::text` is dropped from `RETURNING`.
- [ ] The 409 test asserts the 409-specific string, not element presence.
- [ ] `test_list_sources_rls.py`'s index-4 pin still passes; all three stale "LAST" texts corrected.
- [ ] Backend: ruff / mypy / import-linter clean, suite green. Frontend: `tsc --noEmit` clean, all four coverage thresholds pass.

## Proposal question round (needs user review — sub-agent cannot ask directly)

Assumptions made, each reversible:

| # | Question | Assumption taken |
|---|---|---|
| 1 | Who is the audience for the failure reason — the end user, or an operator? | End user, in-app on the `Fallido` row. This forces sanitization (see Risks) rather than dumping `str(exc)`. |
| 2 | Is an aborted delete allowed to auto-retry, or must the user re-confirm? | User re-confirms. Auto-retry on an irreversible purge is not assumed, even though the endpoint is idempotent. |
| 3 | Should the timeout apply to every caller now, or only delete + upload in this slice? | Every caller — a chokepoint guard that skips callers leaves the same class of trap elsewhere. |
| 4 | Is a truncated/generic failure reason acceptable if the raw text cannot be safely shown? | Yes — a generic reason plus a correlation handle beats today's opaque row. |
| 5 | Does the tokenizer bake belong here, or in a separate infra change? | Here. It is one Dockerfile layer and it removes a confusing production-only failure mode.|
