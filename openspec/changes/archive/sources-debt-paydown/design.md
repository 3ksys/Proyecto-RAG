# Design: sources-debt-paydown

**Traceability**: proposal.md items 1–5 · PRD §11.3, §4.2 step 2, §10, §12 · receipts `reviews/implementation/receipt.json` (RES-1, RISK-002) and `reviews/implementation-frontend/receipt.json` (FCD-1/2/3, RELI-003 residual, RESIL-107, coverage margin).

> **Size note**: this artifact exceeds the 800-word design budget in `sdd-design/SKILL.md`. The launch contract requires five answered design questions with named rejected alternatives, a seven-site stale-text register, four timeout tiers and a Strict-TDD order. Content is compressed into tables rather than dropped. Deliberate deviation.

## Technical Approach

One bounded change, four deliverable slices, no DB migration and no data change.

| Slice | Item | Core move |
|---|---|---|
| **A** | 1 (FCD-1 + RESIL-107) + FCD-3 | Put a **tiered, per-call timeout** in the single `fetch` chokepoint `lib/api/client.ts`, translate an abort into a **typed statusless error**, and make the dialog's dismissal block *correct* by giving it an end. |
| **B** | 2 | Surface a **server-mapped failure code** + **correlation id** on `Fallido` rows. One appended SQL expression, one response field, one frontend copy map. |
| **C1** | 5 (FCD-2, RELI-003) + **6 (new, live bug)** + **7 (new)** | The **second-upload-cycle** slice: kill the `content_type` desync by deriving the type from the `File`, add an always-present placeholder option, auto-fill the name from the filename, clear both stale banners. |
| **C2** | 3, 4 | Infrastructure + gate: bake `tokenizer.json` into the image; add the RES-1 repository assertion. |

**Why C split into C1/C2** (the only re-slicing; everything else in the prior revision stands). Both halves fit the 400-line budget together (~350), so this is **not** a budget split — it is a coherence split. C1 is React state and form UX; C2 is a build-time supply-chain change plus a real-Postgres assertion. Asking one reviewer to context-switch between `ADD --checksum` and a controlled `<select>`'s fallback rendering costs more than a fourth PR does.

## Decisions already made by the user — recorded, closed

| # | Decision | Preserved rationale |
|---|---|---|
| **U1** | Failure reasons surface as **server-mapped** copy plus a **correlation id**. The raw exception string **never leaves the server**. Unmapped classes fall back to generic copy. Mapping happens server-side so the raw value never crosses the boundary. | The diagnosis lives in `sources.config->>'error'` as raw `str(exc)` (`chunk_repository.py:119-127`), and `sources.config` **also holds `api_key`** for `openproject` sources (PRD §11.3). The raw error shares a JSONB blob with a credential, and the frontend receipt **certified** that no exception string reaches the DOM. Select **only** the `error` key — never the whole `config` blob. |
| **U2** | An aborted or timed-out `DELETE` is **never auto-retried by the UI**. | The endpoint *is* idempotent server-side (repeat `DELETE` → 204, re-runs both purges), so retry is safe — but auto-retrying an irreversible destructive action whose outcome the user cannot observe is the wrong default. Surface the timeout; the person decides. |
| **U3** | **CONFIRMED (this revision) — do not reopen.** U1 is satisfied by server-side **classification** into a closed-set `failure_code`, with the voseo strings staying in the frontend beside `submitErrorMessageFor` / `errorMessageFor`. | The property U1 actually required is *"the raw exception string never crosses the boundary"*, and a closed-set code satisfies it completely. Keeping the strings client-side is better for `next-intl` and consistent with the two existing error-copy functions. The wording "server-mapped **copy**" in U1 referred to the mapping, not to the wire format. **D7.2 is closed.** |

None is reopened below. No frozen decision of `web-source-upload-and-delete` or amendment **AM-1** is reopened.

## Code-wins corrections to the inputs

| Input claim | Reality — **the code wins** |
|---|---|
| "**THREE** texts assert 'LAST' and go stale" | **At least seven texts across six files.** The launch brief named `test_list_sources_rls.py:430`, `routers/sources.py:217-220`, `schemas/sources.py:65-69`. Also stale: `routers/sources.py:255-256` ("4 fields become 5" + the field list), `schemas/sources.py:54-70` (docstring field list), `apps/frontend/types/api.ts:198` + `:200-203` ("Declared LAST to mirror the backend's `_LIST_SOURCES_SQL` column order"), `components/molecules/SourceList.tsx:8-13` (enumerates exactly what a row shows). See the stale-text register. |
| `bge_token_counter.py` "In production images the cache is pre-populated at build time" | **Confirmed false.** `apps/backend/Dockerfile` (57 lines, read in full) never pre-populates an HF cache and never sets `HF_HOME`. `Tokenizer.from_pretrained("BAAI/bge-m3")` (`bge_token_counter.py:61`) runs at worker startup from the single production construction site `worker_settings.py:374`. The startup warning is **expected behaviour, not a regression**. |
| — (new finding) | **`bge_token_counter.py:55-56` already lies.** The parameter is named `tokenizer_path_or_id` and documented as accepting a "local path to the tokenizer.json", but `:61` calls `Tokenizer.from_pretrained(...)`, which resolves **hub ids only** — `Tokenizer.from_file(path)` is the local loader. Passing a filesystem path today fails. D9 makes that docstring true. |
| "`client.ts` has TWO unguarded fetch sites at `:78` and `:101`" | **Confirmed exactly.** `client.ts:78` (main) and `client.ts:101` (dev-autologin retry). |
| "the index-4 `id` pin" | **Confirmed.** `_LIST_SOURCES_SQL` ends with `s.id::text` (`routers/sources.py:208`); pinned at `test_list_sources_rls.py:429`. `test_list_sources_rls.py:418` says "the 5th column MUST be the source id" — that stays **true** and needs no edit; `:430`'s "The **last** column" goes stale. |
| "RELI-003 residual asserts presence only" | **Confirmed.** `tests/unit/SourcesPanel.test.tsx:272` — `expect(screen.getByTestId("delete-error-message")).toBeInTheDocument()`, no string assertion, under a test named `..._with_distinct_409_copy`. |
| The `content_type` desync at `SourceConfigFields.tsx:184-198` | **Confirmed line for line.** `:187` `value={values["content_type"] ?? ""}`; `:192` the **only** `<option value="">` is guarded by `formats.length === 0`; `:189` `disabled={formats.length === 0 \|\| formatsLoading}`. Upload `onSuccess` clears state at `CreateSourceForm.tsx:211`, and `:308` `key={fileInputResetKey}` **remounts the whole molecule** (not just the file input), so it re-renders with `values={}` → `value=""` → no matching option → the browser paints the first `<option>`. `REQUIRED_CONFIG_FIELDS.manual = ["content_type"]`, so `validate()` correctly reports it missing. **Both surfaces are right; the state IS empty.** |
| "deriving `content_type` from the file is what design.md of the previous change originally intended" | **Not supported — THE CODE AND THE FROZEN SPEC WIN.** `openspec/changes/web-source-upload-and-delete/specs/sources-management/spec.md:20` **mandates** the select: "`manual` → un select de `content_type` (opciones derivadas de una prop opcional `formats`, nunca hardcodeadas) + un input de archivo nativo", and `:24` records the free-text inputs being *deliberately* replaced by it (D11/SEV-004). The implementation matched its spec exactly. Derivation is therefore a **spec change**, not a restoration of intent — see D13's spec-amendment note. This does not weaken the argument for doing it; it changes who owns the paperwork. |
| Auto-fill must use the **original** filename with diacritics | **Confirmed, and there is nothing to accidentally reuse.** `sanitize_filename` is **backend-only** (`apps/backend/src/mobeats_kb/application/services/upload_policy.py:98`, NFD → strip `Mn` → `[^A-Za-z0-9._-]`→`_`). The frontend has **no** sanitizer anywhere. Its output is embedded verbatim into `ManualConfig(filename=...)` and the raw storage key (invariant **I-2**, `design.md:28`), so it must stay byte-identical to the worker's `canonical_key`. The display name is a **different value with a different purpose** and the frontend MUST NOT mirror that function. |

## Architecture Decisions

### D1 — Q1: one global timeout or a per-call override?

**Choice**: a **per-call override with a documented default**, as a third positional parameter: `apiClient<T>(path, init, timeoutMs = DEFAULT_TIMEOUT_MS)`. Four named module constants, no env vars.
**Rejected**: (a) a single global bound — a 25 MiB multipart upload and `GET /projects` (P95 300 ms) cannot share a bound without either breaking the upload or leaving the read effectively unbounded; (b) env-configurable bounds (`process.env.X ?? default`) — adds one uncovered `??` branch per tier against a ~one-branch coverage margin, for values that are product decisions, not deployment ones.
**Rationale**: the chokepoint keeps ONE mechanism; only the number varies. Every bound below is derived from a documented number, not a guess.

| Constant | Value | Derivation |
|---|---|---|
| `DEFAULT_TIMEOUT_MS` | 10 000 | ~33× the `GET /projects/{id}/sources` P95 of 300 ms (PRD §10). Covers `useProjects`, `useSources`, `useSupportedFormats`, `useCreateSource`, logout. |
| `QUERY_TIMEOUT_MS` | 30 000 | 15× the documented `/query` **P95 SLA of 2000 ms** (ADR-026, ADR-029) and 10× the P1 alert threshold of 3 s (PRD §408). `useQueryKnowledge` only. |
| `DELETE_TIMEOUT_MS` | 30 000 | The delete fans out to Postgres (with its own `lock_timeout`), OpenSearch `delete_by_term` and S3 delete. 30 s leaves room for one slow dependency while keeping the modal's wait finite and human. |
| `UPLOAD_TIMEOUT_MS` | 180 000 | **Q2.** Derived from the cap: 26 214 400 B / 180 s ≈ **1.16 Mbps minimum sustained uplink**, recorded in the constant's comment as the assumption. |

### D2 — Q2: what bound for the upload?

**Choice**: `UPLOAD_TIMEOUT_MS = 180_000`, a **total wall-clock** bound, with the assumed uplink written next to the number.
**Rejected**: a **progress-based / idle** timeout that resets on upload progress — `fetch` exposes **no** upload-progress events; that requires `XMLHttpRequest`, which would mean a second HTTP path outside the `client.ts` chokepoint. Trading the chokepoint invariant for a nicer bound is a bad trade.
**Rationale**: the server enforces 25 MiB by bounded reading and `StoragePort.put_object` takes **bytes** with no streaming, so the request cannot complete until the whole body has arrived *and* been buffered *and* pushed to S3. The bound must therefore cover the slowest realistic full-body transfer, and the assumption must be explicit so the next person can move the number with evidence instead of by feel.

### D3 — Q3: how does an abort surface to the caller?

**Choice**: a new exported `ApiTimeoutError extends Error` carrying `readonly timeout = true` and `readonly timeoutMs: number`, and **no `status` field at all**. Plus `export type ApiRequestError = ApiError | ApiTimeoutError` and `export function isTimeoutError(e: unknown): e is ApiTimeoutError`. `useDeleteSource` and `useUploadSource` widen their error type from `ApiError` to `ApiRequestError`.
**Rejected**: (a) an `ApiError` with a **synthetic status** (0, 408 or 504) — this reintroduces exactly the **RESIL-102** defect shape (copy derived from a parsed status), lies about a response that never existed, and makes a real server 408/504 indistinguishable from a client abort; (b) a new `lib/api/errors.ts` imported directly by components — it would slip past the boundary regex `/^import\s+.*from\s+['"][@./]*lib\/api\/client['"]/m` on a technicality while violating what the boundary is *for*.
**Rationale**: RESIL-102's lesson is that a statusless error must still render something. Widening the mutation error type to a union makes `tsc` show every consumer that `.status` may be absent — the type system now carries the lesson. Components read the marker through the **already-established** structural-cast pattern (`CreateSourceForm.tsx:118-124`, `SourcesPanel.tsx:74-81`), so no component imports `client.ts`:

```ts
// SourcesPanel.tsx — same cast pattern the boundary already forces for `.status`
const deleteTimedOut = (deleteMutation.error as { timeout?: boolean } | null)?.timeout === true;
```

### D4 — Q4: both fetch sites, one budget

**Choice**: one `AbortController` per `apiClient` invocation, its `signal` passed to **both** `fetch` calls (`:78` and `:101`), armed by a single `setTimeout` cleared in a `finally`. The 401-retry inherits the **remaining** budget, not a fresh one. `init` is typed `Omit<RequestInit, "signal">` so a caller-supplied signal is a **compile error**, not a silent drop.

```ts
const controller = new AbortController();
let timedOut = false;
const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeoutMs);
try { /* both fetch(url, { ...init, headers, signal: controller.signal }) calls */ }
catch (e) { if (timedOut) throw new ApiTimeoutError(timeoutMs); throw e; }
finally { clearTimeout(timer); }
```

**Rejected**: (a) guarding only the main call — leaves the guarantee partial exactly on the dev-autologin path, which is the path a throttled background tab actually takes; (b) a **fresh** budget per attempt — doubles worst-case wall clock, so the dialog's bound silently becomes 2 × `DELETE_TIMEOUT_MS`; (c) `AbortSignal.timeout(ms)` and `AbortSignal.any([...])` — not cancellable (leaves a dangling timer for every request in the suite), `AbortSignal.any` availability in jsdom is unverified, and composition requires a nullish branch to support a capability **zero** current callers use (verified across all eight call sites).
**Rationale**: `AbortController` is unconditionally present in jsdom, so **no `vitest.setup.ts` change is needed** — which matters, because the frontend receipt proved coverage genuineness by showing `git diff --stat` on `vitest.config.ts` / `vitest.setup.ts` was empty. Keeping both files untouched keeps that proof cheap for the next review. The captured `timedOut` flag is what makes the timeout *distinguishable*; a raw `TypeError` from an offline fetch still passes through unwrapped, so RESIL-102's existing generic-copy path is unchanged.

### D5 — Q5: what does an abort change server-side? Nothing.

**Choice**: state plainly that abort is **client-only** and make the copy non-committal.

| Aborted request | Server reality |
|---|---|
| `DELETE .../sources/{id}` | The transaction may have **already committed** and both purges may have run; only the 204 was never received. A repeat `DELETE` is safe (idempotent → 204, re-runs both purges) — but per **U2** the UI never issues it automatically. |
| `POST .../sources/upload` | Either the multipart read was cut short (`ClientDisconnect` → no row) **or** the body had already been read, in which case the S3 object, the `sources` row and the enqueued job **all exist** and a fully-ingested source will appear. The client cannot tell which. |

**Rationale**: this is precisely why the copy must not promise anything, and it is the honest basis for U2. Concrete voseo strings:

- delete timeout — "No pudimos confirmar si la fuente se eliminó. Puede que la operación se haya completado. Actualizá la lista para verificar antes de volver a intentar."
- upload timeout — "La subida tardó demasiado y se canceló. Puede que el archivo se haya subido igual: revisá la lista de fuentes antes de volver a intentarlo."

**One active remedy** (not a retry): `useDeleteSource` gains `onError: (e) => { if (isTimeoutError(e)) queryClient.invalidateQueries({ queryKey: ["sources", project_id] }) }`. This does **not** weaken design D13 of the previous change (invalidate on success only, so an errored row stays visible for a targeted retry): on a *timeout* the outcome is unknown, and a refetch tells the truth either way — the row disappears if the delete landed, and remains retryable if it did not. It is not auto-retry: no second `DELETE` is ever issued.

### D6 — The dialog dismissal bound (FCD-1)

**Choice**: the bound is **`DELETE_TIMEOUT_MS` itself** — the component gets **no new timer and no new state**. React Query flips `isPending → isError` when the mutation settles with `ApiTimeoutError`, so dismissal re-enables automatically and the timeout copy appears in the existing `role="alert"` block. The RESIL-106 `handleOpenChange` guard (`DeleteConfirmDialog.tsx:104-107`) **stays** — Escape and overlay click still route through it.
**Rejected**: a `useEffect` + `setTimeout` inside `DeleteConfirmDialog` that re-enables dismissal after N seconds — it would put a second, independent bound in a **pure** molecule (breaking its "no hooks beyond React's own" contract), and it would re-enable dismissal while the request was *still in flight*, which is the exact state RESIL-106 exists to prevent.
**Rationale**: one bound, in one place, owned by the layer that actually holds the request. The dismissal block becomes correct because the pending state now provably ends.

**Header X**: `components/ui/dialog.tsx:47` renders `DialogPrimitive.Close` unconditionally with `disabled:pointer-events-none` in its className but **no `disabled` attribute is ever passed** — visually enabled, functionally inert.
**Choice**: `DialogContent` gains an optional `closeDisabled?: boolean`, forwarded to `DialogPrimitive.Close` as `disabled`, plus `disabled:opacity-40` in that className. `DeleteConfirmDialog` passes `closeDisabled={isPending}`.
**Rejected**: hiding the X while pending (`hideClose`) — removes a stable landmark, causes layout shift on every delete, and discards the "you cannot cancel right now" signal a visibly-disabled control conveys. (The frozen "delete affordance **absent**, not disabled" decision is about a *permanently unavailable* capability gated by tier; a *temporarily busy* control is the opposite case, and the footer buttons already use `disabled` + `disabled:opacity-60`.)

### D7 — The mapped-reason contract (item 2, U1)

**Choice**: three parts.

1. **Classification lives on the server**, in a total pure function in `api/routers/sources.py` next to `_LIST_SOURCES_SQL`:
   `_failure_code(status: str, raw: str | None) -> str | None` — returns `None` unless `status == "failed"`, then matches a closed sentinel set, else `"unknown"`. The response carries **the code only**; `raw` is read into the API process solely to classify it and is never placed on a response model.
2. **The wire carries a code, not prose.** `SourceSummary` gains `failure_code: str | None = None`; the closed set is `parse_failed | no_text_extracted | enqueue_failed | invalid_job_payload | unknown | null`. The Spanish voseo copy is rendered by a total frontend map `failureReasonFor(code)` in `SourceList.tsx` — the same pattern the frontend already uses for `submitErrorMessageFor` / `errorMessageFor`, whose voseo consistency the frontend receipt verified.
3. **One-line write-path assist**: `ingest_document.py:205` prefixes parser failures with a shared module constant `PARSE_FAILURE_PREFIX = "parse_failed: "`, imported by the router (`api → application` is the allowed import-linter direction). Without it the single highest-value class — a corrupt or unreadable file — is unclassifiable, because the writer stores bare `str(exc)`.

| Failure class | Sentinel in `config->>'error'` | Writer |
|---|---|---|
| `parse_failed` | `PARSE_FAILURE_PREFIX` prefix | `ingest_document.py:205` |
| `no_text_extracted` | exact `"No text extracted from document"` | `ingest_document.py:212` |
| `enqueue_failed` | exact `"Failed to enqueue ingestion job after upload."` | `routers/sources.py:610` |
| `invalid_job_payload` | prefix `"run_ingest_source: project_ids is empty"` | `workers/ingest.py:148` |
| `unknown` | anything else — e.g. the generic pipeline catch `str(exc)` at `workers/ingest.py:278` | — |

**Confirmed by the user in this revision (U3)**: the split — classification on the server, strings in the frontend — is the intended reading of U1. `sdd-tasks` and `sdd-apply` must treat it as closed, not as an open tradeoff.
**Rejected**: (a) **client-side** mapping of the raw string — violates U1 and the frontend receipt's certification; (b) a **substring/regex classifier over arbitrary `str(exc)` text** — the stale-text defect class this repo has now shipped five times; the sentinel set above matches only strings **we author**; (c) a **write-time `error_code` JSONB key** plus `ChunkRepositoryPort.update_source_status(error_code=...)` — strictly more robust and it would keep the raw value inside Postgres entirely, but it changes a **port contract** and five call sites for a debt-paydown slice, and the user already accepted generic copy as sufficient (proposal Q4). **Recorded as the natural follow-up** if `unknown` proves too frequent in practice; (d) server-rendered Spanish copy on the wire — splits copy ownership across two apps and two languages while `next-intl` and every existing string live in the frontend.

### D8 — The correlation id: reuse the existing `source_id`

**Choice**: the correlation id **is** `SourceSummary.id`, already in the response at index 4. **Zero new fields, zero generation, zero storage change.** `SourceList` renders it as `Código: {id.slice(0, 8)}` with the full UUID in `title` for copying.
**Operator path**: `SELECT config->>'error' FROM sources WHERE id = '<uuid>'`, or grep the worker logs — every failure log site already carries it (`workers/ingest.py:262-267` `"ingest_source FAILED: org_id=%s source_id=%s error=%r"`; `routers/sources.py:597-602`; the backend receipt's log-leak check confirmed the 8 new log sites carry `source_id`).
**Rejected**: (a) minting a new `incident_id` UUID at failure-write time — needs a new JSONB key at every writer **and appears in no existing log line**, so an operator literally could not use it to find the raw error; (b) exposing the Arq `job_id` — verified **not persisted** on the row (`routers/sources.py:182-194` returns it in the 201 and never stores it), so `GET /sources` cannot produce it without a schema change.
**Degradation**: an unmapped class yields `failure_code = "unknown"` → generic copy → and the correlation id is still rendered, so the row is actionable even when the reason is not.

### D9 — Item 3: bake `tokenizer.json`, do not authenticate the fetch

**Choice**: download the single file at **build time** to a known path and load it **from that path**.

```dockerfile
# builder stage — pin the content, do not trust whatever HF serves today
ADD --checksum=sha256:<PIN> \
    https://huggingface.co/BAAI/bge-m3/resolve/main/tokenizer.json \
    /opt/tokenizers/bge-m3/tokenizer.json
RUN chmod -R a+rX /opt/tokenizers          # ADD <url> lands 0600; appuser must read it
# runtime stage
COPY --from=builder /opt/tokenizers /opt/tokenizers
ENV KB_BGE_TOKENIZER_PATH=/opt/tokenizers/bge-m3/tokenizer.json
```

`BgeTokenCounter.__init__` chooses `Tokenizer.from_file(v)` when `v` resolves to an existing file, else `Tokenizer.from_pretrained(v)` — which **makes the existing `tokenizer_path_or_id` docstring true** (see code-wins table). The env var is resolved at the **composition root**, `worker_settings.py:374`, alongside the sibling adapters' endpoints; the hub-id default is retained so local dev and the test suite are unchanged.
**Rejected**: (a) setting `HF_TOKEN` — merely *authenticates* the runtime request; the outbound dependency, the cold-start latency and the single point of failure all remain, and it puts a credential in the worker env for a **public** file; (b) pre-populating the HF cache via `from_pretrained` in the builder + `HF_HOME` — depends on the `hf-hub` crate's **undocumented on-disk cache layout** surviving `tokenizers` upgrades; a layout change silently reintroduces the runtime fetch, which is exactly how ADR-025's aspiration failed the first time; (c) vendoring `tokenizer.json` into git — a ~17 MB blob in history for every clone, forever.
**arm64 / layer cost**: `tokenizer.json` is **pure JSON and architecture-neutral**, so the same ~17 MB layer serves both arches and does not multiply per-arch — unlike any compiled artifact. Model weights are **not** fetched. ADR-025 §Consecuencias is updated from aspiration to shipped fact.

### D10 — RES-1: the tightest gate on RISK-001

**Choice**: add to `tests/integration/test_source_repository.py` (alongside `test_soft_delete_returns_ref_and_sets_deleted_at:326`) a real-Postgres test:

```python
alias = str(source.id.value).replace("-", "").upper()      # 32-char upper hex
ref = await SQLASourceRepository(app_conn).soft_delete(alias, proj_a_id)
assert ref is not None
assert ref.id == str(source.id.value)   # canonical, lower-case, hyphenated
```

**Rejected**: asserting this at the endpoint layer — the fix-delta validator already proved endpoint tests **cannot** discriminate, because `str(uuid.UUID(x))` and Postgres `id::text` are byte-identical whenever the row matches.
**Rationale**: it fails if `id::text` is dropped from `_SOFT_DELETE_SQL`'s `RETURNING` (positional mapping shifts `ref.id` to `storage_key`) and it fails if the repository ever echoes the caller's string back. ~5 lines; the file currently asserts `storage_key` / `source_type` / `legacy_filename` only (`:341`, `:342`, `:454-456`).

### D11 — FCD-2: stale banner across a source-type change (**and an observed stale success banner**)

**Choice**: destructure `reset` from **both** mutations in `CreateSourceForm` and call both in `handleTypeChange` (`:247-252`), next to the existing `setConfigValues({}) / setSelectedFile(null) / setErrors({})`.
**Rejected**: a `dismissedErrorForType` state guard — more state and more branches against a ~one-branch coverage margin, to emulate what `reset()` already does.
**Rationale**: `reset()` clears `isError` **and** `isSuccess`, which also kills the **stale success banner** (`:259-269`, which re-renders a *previous* `source_id`). That half is **no longer hypothetical**: the user's screenshot shows the green "Fuente creada correctamente" banner carrying a **prior** `source_id` while the new validation error is on screen at the same time. One fix, two bugs — so the test set must cover **both** banners clearing, not only the error one (TDD step 18).

### D12 — FCD-3 + RELI-003 residual

**FCD-3 choice**: drop the backward-compatibility clause. `errorMessageFor` becomes total on three inputs with strict precedence:

```ts
function errorMessageFor(hasError: boolean, status: number | null | undefined, isTimeout: boolean) {
  if (!hasError) return null;              // was: if (!hasError && status == null) — FCD-3
  if (isTimeout) return TIMEOUT_COPY;      // D5 — non-committal
  if (status === 409) return CONFLICT_COPY;
  return GENERIC_COPY;
}
```

**Named ripple, in-slice**: removing `&& status == null` means fixtures that pass only `errorStatus` now render nothing. `tests/unit/DeleteConfirmDialog.test.tsx:95-124` — the very test the receipt cites as the 409-vs-500 **distinctness proof** — must gain an explicit `hasError`. The distinctness assertion itself must be preserved verbatim; losing it would delete RESIL-102's discrimination proof.
**RELI-003 residual choice**: `tests/unit/SourcesPanel.test.tsx:272` changes from `toBeInTheDocument()` to `toHaveTextContent("Esta fuente está siendo procesada en este momento")` so the test's name (`..._with_distinct_409_copy`) is honoured by its assertion.

### D13 — NEW item 6: the `content_type` desync (live bug in AWS on a second upload)

**The defect, and why it is nobody's fault alone.** This is an **emergent** defect from two individually-correct fixes:

| Fix | What it did | In isolation |
|---|---|---|
| **SEV-004** | Replaced free-text `filename`/`content_type` inputs with a **controlled** `<select>` sourced from the registry | Correct — free text cannot carry the file's bytes |
| **RESIL-105** | Made the post-upload reset actually clear state (`setConfigValues({})` + a remount key) | Correct — the file input was still showing the previous filename |

Clearing a **text input** shows an empty box: honest. Clearing a **controlled select with no option matching `""`** shows the *first* option: a lie. Neither fix is wrong; their composition is. **The next reader needs to see this**, because the reflex ("which fix was the bug?") has no answer here.

**Test gap, precisely**: nothing exercises a **second submit after a successful first one**. The reviews caught the file input not resetting (RESIL-105) but never ran the full second cycle. The RED test must be exactly that cycle.

**Choice** — three parts, in this order of importance:

1. **Derive, don't ask.** On every file-selection event, `CreateSourceForm` sets `content_type` from the selected `File` via an exported pure helper `deriveContentType(file, formats)`: match `file.type` against `formats[].content_type` first, then fall back to matching the file's extension against `formats[].extensions`. The derivation is **registry-bounded** — it can only ever produce a `content_type` the formats endpoint already serves, so the **frozen 3-MIME-type decision is untouched** and no type can be invented client-side.
2. **The select stays, as a visible OVERRIDE.** Not a mandatory step. `REQUIRED_CONFIG_FIELDS.manual = ["content_type"]` stays as-is, so if derivation finds nothing and the user does not override, `validate()` still blocks the submit with `content_type es requerido` — the honest state.
3. **Safety net**: an **always-present** placeholder `<option value="">` whose *label* varies, replacing the conditionally-rendered one at `:192`:

```tsx
<option value="">
  {formats.length === 0 ? "No hay formatos disponibles" : "Seleccioná un tipo"}
</option>
{formats.map((f) => <option key={f.content_type} value={f.content_type}>{f.label}</option>)}
```

This makes *"an option matching `''` always exists"* **structural** rather than conditional, so an empty state can never render a lie again even if someone later changes or removes the derivation. It also preserves RESIL-103's empty-registry message.

**The two questions this raises, answered:**

| Question | Decision | Rationale |
|---|---|---|
| `file.type` empty or absent from the registry (browsers do this — `.md` yields `text/markdown` or `""`) | Fall back to the **extension** match; if that also misses, set `content_type` to `""`, leave the placeholder selected, and let `validate()` block the submit. **No guessing, no default-to-PDF.** | `.md` is not among the 3 frozen MIME types anyway, so an unmatched file is genuinely unsupported *today*; the honest outcome is "you must choose", not a silent wrong type that becomes a server 415. |
| Can the override contradict the file? | **Yes. The override always wins and is never blocked or auto-corrected.** | `file.type` is a **guess** from the OS extension map, not from content. The server is the authority (bounded read → parser factory → 415, or a parse failure). Making the client authoritative over a value it cannot verify would break the legitimate mis-typed-extension case. And slice B now renders `parse_failed` copy for the downstream outcome, so the system still tells the truth. |
| Does a new file overwrite a manual override? | **Yes — derivation assigns on every file-selection event, derived-or-empty.** | Asymmetry with D14 and it is deliberate: `content_type` is a **property of the file**, so a value derived for the previous file must never silently apply to a new one; the name is **authored content**, so it is never destroyed. Cost: re-selecting the *same* unmatched file clears a manual override — rare, one click to recover, and strictly safer than carrying a stale type across files. |

**Rejected**: (a) a placeholder `<option value="">` **alone**, with the select left mandatory — fixes the lie but keeps a redundant step the file itself already answers, and leaves the desync class alive (any future reset re-creates it); (b) making the select **uncontrolled** — hides the state instead of fixing it and breaks the reset; (c) deriving on the **server** from the uploaded bytes — the server already does this authoritatively at parse time; the client needs a value *before* the request exists, and this would not populate the field.

**Spec impact (must reach `sdd-spec`)**: the `source-config-fields-condicionales-por-tipo` scenario at `web-source-upload-and-delete/specs/sources-management/spec.md:20` currently mandates the select as *the* input. This change **amends** that requirement: the select persists as an override with a permanent placeholder, plus registry-bounded derivation from the `File`. This is not a frozen decision (the frozen list is multipart-through-the-API, `Action.DELETE`, the S3 purge, the bounded-read cap, the 3 MIME types, the 4 JSON types' backward compatibility, AM-1) — but it **is** a spec requirement that must be modified explicitly rather than drifted past.

### D14 — NEW item 7: auto-fill the name from the filename

**Choice**: on file selection, if `name.trim() === ""`, set `name` to `deriveDisplayName(file.name)` — an exported pure helper that strips **only the last** extension and **preserves everything else, diacritics included**. It **never** overwrites a non-empty field.

`"3ksys - Moova - BRD Implementación Localización Chile (BRD-PROY-020).pdf"` → `"3ksys - Moova - BRD Implementación Localización Chile (BRD-PROY-020)"`.

| Input | Output | Why |
|---|---|---|
| `a.b.c.pdf` | `a.b.c` | Last extension only |
| `README` (no dot) | `README` | Nothing to strip |
| `.gitignore` (dot at index 0) | `.gitignore` | Stripping would yield `""` |
| `file.` | `file` | Trailing dot trimmed |

**Explicitly rejected**: reusing or mirroring `sanitize_filename` (`upload_policy.py:98`). It NFD-normalizes and strips diacritics **on purpose**, because its output must stay byte-identical to the worker's `canonical_key` (invariant **I-2** / SEV-002). The display name is a different value with a different purpose, and the user expects to *see* the accents. Mirroring it client-side would both mangle the copy and create a second, drifting definition of a security-relevant string.
**Also rejected**: filling the name on every file selection — destroys what the user typed; and pre-filling at *render* time rather than on the selection event — would fight the controlled input on every keystroke.

**Known consequence, handed forward — NOT solved here.** Auto-naming makes **duplicate source names more likely**, which weakens exactly the guarantee `DeleteConfirmDialog` exists to provide: it names the source precisely so the user cannot delete the wrong row (`DeleteConfirmDialog.tsx:4-8` — "real project data has near-identical names repeated across rows"), and this user's project already contains near-identical names. **Duplicate-source detection is the user's next change**, so this is stated here as an accepted, recorded consequence rather than rediscovered as a surprise then. Two properties already limit the blast radius and must stay intact: rows are keyed and targeted by `source.id`, never by name (`SourceList.tsx:192`, `:153`), and `SourcesPanel` **snapshots** `{id, name}` when the dialog opens (`:67`) instead of re-deriving from live data.

## Data Flow

```
Slice A — the bounded chokepoint
  hook (timeoutMs tier) ──► apiClient ──► AbortController + setTimeout(timer)
                                │              │ fires
                                ├─ fetch :78 ──┤ abort  ──► timedOut = true
                                └─ fetch :101 ─┘             │
                                                             ▼
   ApiTimeoutError{timeout:true, timeoutMs}  ◄── catch(e){ if (timedOut) ... }
                                │
        React Query isPending ──┴──► isError  ──► dismissal re-enables (no new timer)
                                                 X visibly disabled only while pending
                                                 timeout copy: outcome UNKNOWN, never auto-retried

Slice B — mapped reason + correlation id
  worker/use-case  ──► config->>'error' = str(exc) | authored sentinel   [stays in Postgres]
  _LIST_SOURCES_SQL ─► ..., s.id::text, s.config->>'error'   (appended AFTER index 4)
        │                                     │
        │                          _failure_code(status, raw)   [API process only]
        ▼                                     ▼
  SourceSummary{name,type,status,chunk_count,id,failure_code}   ← raw NEVER on the model
        │
  SourceList ─► failureReasonFor(code) + "Código: " + id.slice(0,8)  (title = full uuid)

Slice C1 — the second-upload cycle (today's lie, and the fix)
  TODAY:  upload onSuccess ──► setConfigValues({}) ──► remount (key)
            ──► select value="" ──► NO option matches "" ──► browser paints option[0] "PDF Document"
            ──► validate() says "content_type es requerido"        ← both correct, UI lies
  AFTER:  file selected ──► deriveContentType(file, formats)  [file.type → extension → ""]
                        └──► deriveDisplayName(file.name)  ONLY if name is empty (diacritics kept)
          select = OVERRIDE, always has <option value=""> ──► empty state cannot lie
          no match ──► "" ──► validate() blocks ──► user chooses (never a silent default)
```

## File Changes

| File | Action | Slice | Change |
|---|---|---|---|
| `apps/frontend/lib/api/client.ts` | Modify | A | 4 timeout constants; `init: Omit<RequestInit,"signal">`; `timeoutMs` 3rd param; one `AbortController` + `timedOut` flag wrapping **both** fetch sites (`:78`, `:101`); `ApiTimeoutError`; `ApiRequestError`; `isTimeoutError`. |
| `apps/frontend/lib/api/useDeleteSource.ts` | Modify | A | Error type → `ApiRequestError`; pass `DELETE_TIMEOUT_MS`; `onError` invalidates `["sources", project_id]` **only** on timeout (D5). |
| `apps/frontend/lib/api/useUploadSource.ts` | Modify | A | Error type → `ApiRequestError`; pass `UPLOAD_TIMEOUT_MS`. |
| `apps/frontend/lib/api/useQueryKnowledge.ts` | Modify | A | Pass `QUERY_TIMEOUT_MS`. |
| `apps/frontend/components/ui/dialog.tsx` | Modify | A | `DialogContent` gains `closeDisabled?: boolean` → `DialogPrimitive.Close disabled` + `disabled:opacity-40` (`:47`). |
| `apps/frontend/components/molecules/DeleteConfirmDialog.tsx` | Modify | A | `isTimeout?: boolean` prop; `errorMessageFor` total on 3 inputs (FCD-3); timeout copy; `closeDisabled={isPending}`; keep the `handleOpenChange` guard. |
| `apps/frontend/components/organisms/SourcesPanel.tsx` | Modify | A | `deleteTimedOut` via the established structural cast; pass `isTimeout`. |
| `apps/backend/src/mobeats_kb/api/routers/sources.py` | Modify | B | Append `s.config->>'error'` **after** `s.id::text`; `_failure_code()`; `failure_code=` in the `SourceSummary` build (`:270-276`); fix stale texts `:217-220`, `:255-256`. |
| `apps/backend/src/mobeats_kb/api/schemas/sources.py` | Modify | B | `failure_code: str | None = None`; document the closed set; fix stale text `:54-70`. |
| `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` | Modify | B | `PARSE_FAILURE_PREFIX` constant; prefix at `:205`. |
| `apps/frontend/types/api.ts` | Modify | B | `failure_code?: string \| null`; fix stale texts `:198`, `:200-203`. |
| `apps/frontend/components/molecules/SourceList.tsx` | Modify | B | `failureReasonFor(code)` total map; render reason + `Código:` on `failed` rows only; fix stale text `:8-13`. |
| `apps/frontend/components/organisms/CreateSourceForm.tsx` | Modify | **C1** | Exported pure `deriveContentType(file, formats)` + `deriveDisplayName(filename)`; `handleFileChange` sets `content_type` (derived-or-empty) and fills `name` only when empty; `reset()` from both mutations in `handleTypeChange` (D11). |
| `apps/frontend/components/molecules/SourceConfigFields.tsx` | Modify | **C1** | Always-present `<option value="">` with a varying label, replacing the `formats.length === 0 &&` conditional at `:192`; update the `:8-16` docstring (the select is now an override, not the sole input). |
| `apps/backend/Dockerfile` | Modify | **C2** | `ADD --checksum` the tokenizer; `chmod`; `COPY --from=builder`; `ENV KB_BGE_TOKENIZER_PATH`. |
| `apps/backend/src/.../tokenizers/bge_token_counter.py` | Modify | **C2** | `from_file` vs `from_pretrained`; rewrite the false `:16-19` network/cache note and make `:55-56` true. |
| `apps/backend/src/.../adapters/queue/worker_settings.py` | Modify | **C2** | `:374` resolves `KB_BGE_TOKENIZER_PATH` at the composition root. |
| `docs/adr/ADR-025-*.md` | Modify | **C2** | §Consecuencias: aspiration → shipped fact, with the mechanism. |
| `apps/backend/tests/integration/test_source_repository.py` | Modify | **C2** | **RES-1** (D10). |
| `apps/backend/tests/integration/test_list_sources_rls.py` | Modify | B | Fix the stale failure message `:430`; keep the index-4 pin `:429` **unchanged** (it is the gate). |
| `apps/frontend/tests/unit/{client,DeleteConfirmDialog,SourcesPanel,SourceList,CreateSourceForm,SourceConfigFields,useDeleteSource}.test.*` | Modify | A/B/C1 | See TDD order. |
| `apps/backend/tests/unit/test_*sources*.py` | Modify | B | `_failure_code` table-driven unit tests + endpoint row-mapping tests. |
| `apps/frontend/vitest.config.ts`, `vitest.setup.ts` | **Untouched** | — | Deliberate: keeps the receipt's coverage-genuineness proof (`git diff --stat` empty) cheap to re-derive. D4 chose `AbortController` precisely so no polyfill is needed. |

## Stale-text register — part of the change, not polish

**Seven** "LAST" / field-count texts across **six** files (the brief named three), **plus one** behaviour docstring from slice C1 = **eight** sites.

| # | Site | Goes stale because |
|---|---|---|
| 1 | `api/routers/sources.py:217-220` | "`s.id::text` appended **LAST**" — no longer last. |
| 2 | `api/routers/sources.py:255-256` | "4 fields become 5" + the field list — now 6. |
| 3 | `api/schemas/sources.py:54-70` | `id` "Appended **LAST**" + the docstring field list. |
| 4 | `tests/integration/test_list_sources_rls.py:430` | Failure message "The **last** column … must be sources.id". (`:418` "the 5th column" stays true — do **not** edit it.) |
| 5 | `apps/frontend/types/api.ts:198` | `Spec R-GS-07: { name, type, status, chunk_count, id }`. |
| 6 | `apps/frontend/types/api.ts:200-203` | `id` "Declared **LAST** to mirror … `_LIST_SOURCES_SQL` column order". |
| 7 | `components/molecules/SourceList.tsx:8-13` | Enumerates exactly what a row shows; the failure reason and correlation id are new. |
| 8 | `components/molecules/SourceConfigFields.tsx:8-16` (slice C1) | Describes the manual branch as free-text inputs "REPLACED by a `content_type` &lt;select&gt; sourced from the optional `formats` prop". After D13 the select is an **override** over a derived value, with a permanent placeholder. |

`test_list_sources_rls.py:418` ("the 5th column MUST be the source id") stays **TRUE** and **MUST NOT be edited** — only `:430`'s "the **last** column" is stale.

Also corrected, not stale but **false today**: `bge_token_counter.py:16-19` (the cache claim) and `:55-56` (the local-path claim).

## Interfaces / Contracts

```ts
// lib/api/client.ts
export const DEFAULT_TIMEOUT_MS = 10_000;
export const QUERY_TIMEOUT_MS   = 30_000;
export const DELETE_TIMEOUT_MS  = 30_000;
export const UPLOAD_TIMEOUT_MS  = 180_000;   // 25 MiB @ ~1.16 Mbps sustained

export class ApiTimeoutError extends Error {
  readonly timeout = true as const;          // structural marker for components
  constructor(readonly timeoutMs: number) { super(`Request timed out after ${timeoutMs}ms`); this.name = "ApiTimeoutError"; }
}
export type ApiRequestError = ApiError | ApiTimeoutError;
export function isTimeoutError(e: unknown): e is ApiTimeoutError;
export async function apiClient<T = unknown>(
  path: string, init?: Omit<RequestInit, "signal">, timeoutMs?: number
): Promise<T>;
```

```python
# api/schemas/sources.py
class SourceSummary(BaseModel):
    name: str
    type: str = Field(validation_alias="source_type")
    status: str
    chunk_count: int
    id: str                          # index 4 — the pin at test_list_sources_rls.py:429
    failure_code: str | None = None  # index 5, appended AFTER the pin. Closed set:
    # parse_failed | no_text_extracted | enqueue_failed | invalid_job_payload | unknown | None
    # NEVER the raw config->>'error' value (U1).
```

```ts
// CreateSourceForm.tsx — exported for direct unit test; module-level pure helpers,
// matching how submitErrorMessageFor / errorMessageFor already live in their component files.
export function deriveContentType(file: File, formats: SupportedFormat[]): string;
// 1. formats.find(f => f.content_type === file.type)?.content_type
// 2. else match the file's extension against f.extensions
// 3. else "" — never a default, never a guess
export function deriveDisplayName(filename: string): string;
// last extension only; diacritics preserved; ".gitignore" and "README" returned unchanged
```

## Testing Strategy — Strict TDD order (RED first, by concrete file)

Strict TDD is on. Every step writes the failing test **before** the implementation, in the slice's own commit.

**Slice A**
1. RED `apps/frontend/tests/unit/lib/api/client.test.ts` — a `fetch` mock that never resolves + `vi.useFakeTimers()`: (a) rejects with `ApiTimeoutError` after `DEFAULT_TIMEOUT_MS`; (b) the **retry** site (`NEXT_PUBLIC_DEV_AUTOLOGIN=true`, first response 401, retry never resolves) also rejects with `ApiTimeoutError`; (c) both fetch calls receive the **same** `signal`; (d) a settled request leaves **no pending timer** (`vi.getTimerCount() === 0`); (e) an explicit `timeoutMs` overrides the default; (f) an offline `TypeError` still propagates **unwrapped** (RESIL-102 regression guard).
2. GREEN `lib/api/client.ts`.
3. RED `tests/unit/useDeleteSource.test.ts` — invalidates `["sources", pid]` on an `ApiTimeoutError`; does **not** invalidate on an `ApiError(500)`; issues **exactly one** `DELETE` (U2 no-auto-retry guard).
4. GREEN the three hooks + `useQueryKnowledge` tier.
5. RED `tests/unit/DeleteConfirmDialog.test.tsx` — timeout copy renders and is `textContent`-distinct from both the 409 and the generic copy; `hasError=false` renders nothing **even when `errorStatus=500`** (FCD-3); the X is `disabled` while pending and enabled after; update `:95-124` to pass `hasError` while **preserving** the 409-vs-500 distinctness assertion.
6. GREEN `DeleteConfirmDialog.tsx` + `components/ui/dialog.tsx`.
7. RED `tests/unit/SourcesPanel.test.tsx` — a mutation erroring with `{ timeout: true }` renders the timeout copy, and the dialog is dismissible afterwards.
8. GREEN `SourcesPanel.tsx`. Gate: `npm run test:coverage` — all four thresholds.

**Slice B**
9. RED `apps/backend/tests/unit/` — table-driven `_failure_code`: one case per sentinel, one `unknown` for a raw `str(exc)`, `None` for every non-`failed` status, `None` for a `failed` row with no `error` key.
10. RED endpoint row-mapping test: a 6-tuple row maps `id` from index 4 and `failure_code` from index 5; **a raw error string never appears in the serialized response** (assert the response JSON does not contain the raw fixture text, and contains no `api_key`).
11. RED `test_list_sources_rls.py` — real Postgres: the index-4 pin at `:429` still passes **unchanged**, plus a new assertion that index 5 is the `error` key of a seeded failed row and that a seeded `config.api_key` is absent from the row tuple.
12. GREEN SQL + schema + router + `PARSE_FAILURE_PREFIX`.
13. RED `tests/unit/SourceList.test.tsx` — one test per `failureReasonFor` branch (5 codes + null), the correlation id renders as the first 8 chars with the full id in `title`, and a non-`failed` row renders neither.
14. GREEN `SourceList.tsx` + `types/api.ts`. Gate: coverage.

**Slice C1 — the second-upload cycle**
15. RED `tests/unit/CreateSourceForm.test.tsx` — **the exact missing cycle**: submit a manual upload successfully, then select a **second** file, and assert (a) the `content_type` select's **selected value** is the derived type, not merely that some option is displayed; (b) submitting immediately succeeds — **no** `content_type es requerido`. This test must fail against today's code for the *right* reason: `value=""` with no matching option. Add the discrimination case: a file whose `type` is `""` and whose extension is unknown leaves the placeholder selected and **does** block the submit.
16. RED same file, direct unit tests of the exported helpers — `deriveContentType`: MIME hit / extension fallback / no match → `""`; `deriveDisplayName`: `a.b.c.pdf`, `README`, `.gitignore`, `file.`, and the real diacritics case `"3ksys - Moova - BRD Implementación Localización Chile (BRD-PROY-020).pdf"` (asserting the accents **survive** — this is the anti-`sanitize_filename` guard).
17. RED `tests/unit/SourceConfigFields.test.tsx` — an `<option value="">` exists **even when `formats.length > 0`** (the structural safety net), and the empty-registry label is still "No hay formatos disponibles" (RESIL-103 preserved).
18. RED `tests/unit/CreateSourceForm.test.tsx` (FCD-2, **both halves**) — switching type away and back after a *failed* submit renders **no** error banner, **and** after a *successful* submit renders **no** success banner carrying the prior `source_id` (the observed screenshot bug).
19. RED — name auto-fill: fills from the filename when the field is empty; **does not** overwrite a typed name; a second file does not clobber a name the user typed after the first.
20. GREEN `CreateSourceForm.tsx` + `SourceConfigFields.tsx`.
21. `tests/unit/SourcesPanel.test.tsx:272` → assert the 409-specific **string** (RELI-003 residual). Gate: `npm run test:coverage`.

**Slice C2 — infrastructure + gate**
22. RED `tests/integration/test_source_repository.py` — **RES-1** (D10). Discrimination check: temporarily drop `id::text` from `RETURNING` in a scratch copy and confirm the test fails.
23. RED `tests/unit/test_bge_token_counter.py` — `BgeTokenCounter(<path to a real tokenizer.json>)` loads via `from_file`; a hub id still routes to `from_pretrained`.
24. GREEN `bge_token_counter.py` + `worker_settings.py` + `Dockerfile` + ADR-025.
25. Manual verification (no automated gate exists for image behaviour): build the image, run the worker with the network blocked, assert startup succeeds and the `"You are sending unauthenticated requests to the HF Hub"` line is **absent**.

| Layer | What | Approach |
|---|---|---|
| Unit (FE) | timeout at both fetch sites, timer cleanup, error translation, three copy maps, X affordance | vitest + jsdom, fake timers, assertions on **rendered text**, never on mock calls |
| Unit (FE) | **the full second-upload cycle**, derived `content_type`, the structural `option value=""`, name auto-fill, both banners clearing | The cycle and the banners assert **rendered DOM**; the two pure helpers are unit-tested directly for their edge cases (cheaper than driving 8 filename variants through a form) |
| Unit (BE) | `_failure_code` totality, row mapping, no-raw-in-response | pytest table-driven |
| Integration (BE) | index-4 pin intact, index 5 semantics, no `api_key` in the row, RES-1 canonical `ref.id` | real Postgres (`KB_REQUIRE_INTEGRATION=1`) |
| Manual | offline worker startup | documented build + run step |

### Coverage arithmetic — the ~one-branch margin is real

Baseline: **413/516 = 80.03%** (threshold 80%, all four metrics, scope `components/** lib/** stores/**`).

| Slice | New branches | Sources |
|---|---|---|
| A | ~4 | timeout default + abort translation, `errorMessageFor` ×1, `closeDisabled` ×1 |
| B | ~8 | `failureReasonFor` ×6, the `failed`-row render guard, `useDeleteSource.onError` ×1 |
| C1 | ~8 | `deriveContentType` ×3, `deriveDisplayName` ×3, the name-empty guard ×1, the placeholder label ternary ×1 (net ~0 — it *replaces* a conditional render) |

≈ **22** new branches → 538 total. The threshold then needs **431** covered against a baseline of 413, so **break-even is 18 of 22**; covering all 22 gives **435/538 = 80.86%**. The margin is still thin, so: every new branch ships with its own test **in the same slice**, and `npm run test:coverage` is a **per-slice** gate, never an end-of-change one. C1 is the tightest slice — 8 new branches against ~0 headroom — which is another reason it is its own PR. The 7 pre-existing low-coverage files stay untouched (out of scope) and remain the structural cause.

## Threat Matrix

**N/A** — this change introduces no routing change (one additive field on an existing route), no shell command, no subprocess, no VCS/PR automation, no executable-file classification (the upload path's content-type handling is untouched) and no process-integration boundary in application code. The one non-application boundary is the **build-time remote fetch** in D9, controlled explicitly by the `ADD --checksum=sha256:<PIN>` content pin (fallback if the builder lacks BuildKit `--checksum`: `RUN curl -fsSL … && echo "<PIN>  <path>" | sha256sum -c -`). The pin value is computed once and recorded by `sdd-tasks`; an unpinned `ADD` is not acceptable.

## Migration / Rollout

**No migration.** No DDL, no data change, no backfill. `failure_code` is additive and nullable; rows that failed before this change simply carry a raw string that classifies as `unknown` → generic copy → still actionable via the correlation id. No feature flag: each slice is small and independently revertable, which is a better rollback unit than a flag.

**Delivery slicing** (Feature Branch Chain: A → B → C1 → C2, each child targeting the previous branch). Rough authored line estimate: A ≈ 400, B ≈ 380, **C1 ≈ 260**, **C2 ≈ 110** — **total ≈ 1150, so the 400-line review budget is at risk and chaining is required**. The exact guard lines (`Decision needed before apply`, `Chained PRs recommended`, `400-line budget risk`) are `sdd-tasks`' contract, not this artifact's.

**C1 could ship first if the live bug is urgent.** It has no dependency on A or B: nothing in the desync fix touches `client.ts`, the SQL or the response shape. If the user wants the second-upload bug fixed before the timeout work lands, reorder to C1 → A → B → C2 with no design change — only the branch parents move.

## Rollback

| Slice | Revert | Resulting state |
|---|---|---|
| A | `client.ts`, the 3 hooks, `dialog.tsx`, `DeleteConfirmDialog.tsx`, `SourcesPanel.tsx` | Restores the pre-existing unbounded-fetch trap. Not a **new** break. Note: RESIL-106's dismissal block returns to being *incorrect* — so A reverts as a whole, never partially. |
| B | Drop the appended `SELECT` expression, the schema field, the frontend field and the copy map | Additive JSON field disappears; a client that never read it is unaffected. The `PARSE_FAILURE_PREFIX` write-path line may stay or go independently (it only makes the stored string more specific). |
| C1 | Revert `CreateSourceForm.tsx` + `SourceConfigFields.tsx` | Restores the second-upload desync and both stale banners — today's behaviour, a **live bug**, so this is the slice least worth reverting. If only part must go, the **placeholder `<option value="">` should stay**: it is 3 lines and it alone stops the UI lying. |
| C2 | Revert the Dockerfile layer + the two Python files | Worker returns to fetching from the HF Hub at startup — today's behaviour. Tests (RES-1, RELI-003) revert freely. |

No down-migration exists or is needed.

## Out of scope — deliberate, not oversight

| Item | Why |
|---|---|
| **RISK-002** (compressed-vs-decompressed size bound) | **Explicitly deferred to the future XLSX/PPTX change**, which already opens the parser layer. Touching that layer twice is waste. **This omission is a recorded decision, not an oversight.** |
| `docs/architecture/estado-actual.md` | The uncommitted +413/−113 rewrite in the working tree is **blocked** on the user, not deferred. |
| Duplicate-source detection; JSON/MD/XLSX/PPTX/OCR | The user's next two changes, in that order. **D14 hands the duplicate-name consequence forward explicitly**: auto-naming raises duplicate-name likelihood, which weakens `DeleteConfirmDialog`'s naming guarantee. Recorded as an accepted consequence, not solved here. |
| Warning the user when a manual `content_type` override contradicts `file.type` | D13 decided the override always wins and is never blocked. The server is the authority (415 / parse failure), and slice B now renders that outcome as mapped copy. |
| RESIL-004 (upload admission control), RESIL-104 (client size pre-check) | Capacity/UX, not defects in this scope. |
| Pre-existing branch-coverage debt in 7 untouched files | Structural; pre-dates this work. |
| Write-time `error_code` JSONB key (D7 alternative c) | Recorded follow-up if `unknown` proves too frequent. |

## Open Questions

- [x] **D7.2 — wire shape. CLOSED, confirmed by the user (U3).** Server-side classification into a closed-set `failure_code`, voseo strings in the frontend beside `submitErrorMessageFor` / `errorMessageFor`. The property U1 required was "the raw exception string never crosses the boundary", which a closed-set code satisfies completely. **Do not reopen.**
- [ ] **D2 — the 180 s upload bound** assumes ≥1.16 Mbps sustained uplink for a worst-case 25 MiB file. No telemetry exists to validate it. Ship the number with the assumption in a comment; revisit with evidence.
- [ ] **D9 — the `sha256` pin** for `BAAI/bge-m3/tokenizer.json` must be computed once and recorded by `sdd-tasks`; the ~17 MB size is an estimate to confirm at pin time.
- [ ] **D13 — spec amendment required, not optional.** `sdd-spec` must modify the `source-config-fields-condicionales-por-tipo` scenario at `web-source-upload-and-delete/specs/sources-management/spec.md:20`, which currently mandates the select as *the* input. Not a frozen decision, but it must be changed explicitly rather than drifted past.
- [ ] **D13 — extension-matching data.** The fallback matches against `SupportedFormat.extensions`, which the formats endpoint already serves and `test_formats_contract.py` already asserts non-empty for every registry key. Confirm at task time that the served extension strings include the leading dot (or normalise both sides in `deriveContentType`) — a mismatch here degrades silently to "no match", i.e. to the safe branch, so it fails safe but would quietly defeat the fallback.
