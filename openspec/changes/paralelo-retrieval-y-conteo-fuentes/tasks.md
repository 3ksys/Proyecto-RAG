# Tasks: paralelo-retrieval-y-conteo-fuentes

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS). Sin `proposal` ni `design`: el
diseño viene del brief del orquestador del 2026-10-07 y está fijado en `specs/` (4 deltas).
**Modo TDD estricto**: cada unidad lleva su RED **observado** (fallo por aserción o timeout, `rc == 1`,
nunca por colección/sintaxis) antes del GREEN. Backend: `uv run pytest <archivos> -m "not memory" --no-cov`
desde `apps/backend`. Frontend: `npx vitest run <archivos>` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** Los deltas exceden las 650 palabras del skill: los MODIFIED
> copian el bloque entero y cada escenario nombra su test.

**Fuera de alcance**: generator/streaming (cambio Grande aparte), arreglar la latencia de BM25 (B solo
mide), `ProjectAssistantAnsweredState` (mock fijo "1 fuente").

**Resoluciones (normativas para apply; reportar cualquier contradicción):**
- **A — PENDIENTE DE VISTO BUENO DEL ORQUESTADOR.** La topología del brief no da ganancia: LangGraph es
  BSP (`pregel/_runner.py:476-486`, el paso termina cuando terminan TODAS sus tareas), así que un
  `retriever` en el paso 2 espera al analyzer del paso 1. Esta spec fija: nodo compuesto `retrieval`
  (embedder → retriever → reranker en secuencia, reusando `make_embedder`/`make_retriever`/`make_reranker`,
  sin span propio), `START→query_analyzer`, `START→retrieval`, `add_edge(["query_analyzer","retrieval"],
  "join_analysis_and_retrieval")`, y las aristas condicionales actuales (incluido el mapeo D6) salen del
  join. Ahorro esperado ≈ 0,58 s, no ≈ 0,9 s.
- **B** — el adapter fija `opensearch.took_ms` con `trace.get_current_span()` (patrón `csv_parser.py:514`),
  justo antes del `return` (después de `_assert_the_index_can_answer`), así un `StaleSearchIndexError`
  lo deja ausente. `SearchPort` no cambia. Único llamador: `retriever.py:132`.
- **C** — `MessageBubble` deriva N de `groupSources(sources).length`; no reimplementa la agrupación.

**Set transversal backend** (`$GUARDS`): `tests/unit/test_otel_purity.py` y `uv run lint-imports`.
**Set transversal frontend** (`$FE_GUARDS`): `tests/unit/token-ledger.test.ts`,
`tests/unit/components/text-field.test.tsx`, `tests/unit/token-contrast.test.ts`,
`tests/unit/no-light-mode-tokens.test.ts`, `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **450 – 650** autoradas (tests ~65%) |
| 400-line budget risk | **Medium** |
| Chained PRs recommended | No |
| Delivery strategy | single-pr, `size:exception` si supera 400 |
| Chain strategy | size-exception |

Decision needed before apply: **Sí — visto bueno a la topología de A** (o elegir el subgrafo).
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: Medium

### Suggested Work Units

| Unit | Goal | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| A | Analyzer ∥ recuperación completa | `uv run pytest tests/unit/rag/ tests/unit/observability/ tests/unit/use_cases/test_query_knowledge_use_case.py $GUARDS -m "not memory" --no-cov` | N/A: ports falsos con `asyncio.Event` | Revertir `graph.py`, borrar el nodo compuesto |
| B | `opensearch.took_ms` en `rag.lexical_search` | `uv run pytest tests/unit/adapters/ tests/unit/observability/test_rag_node_spans.py $GUARDS -m "not memory" --no-cov` | `span_exporter` + cliente OpenSearch falso | Revertir `opensearch_adapter.py` |
| C | Pill cuenta documentos | `npx vitest run tests/unit/MessageBubble-citations.test.tsx tests/unit/MessageBubble.test.tsx tests/unit/SourcesDrawer.test.tsx tests/unit/components/ProjectAssistantPanel.test.tsx $FE_GUARDS` | N/A: render RTL | Revertir `MessageBubble.tsx` |
| D | Prosa, docstrings y citas | grep de citas (2.6) | N/A | Revertir prosa |

**Paralelismo**: un escritor, secuencial (A, B, C, D). A y B tocan `test_rag_node_spans.py` y no deben
correr en worktrees separados.

---

## Clúster 1 — Apply  *(un batch, 4 unidades; techo ~250k)*

**Unidad A — analyzer concurrente con toda la recuperación** (`rag-graph`)
- [x] 1.1 RED `tests/unit/rag/test_build_graph.py`: `test_build_graph_retrieval_runs_while_the_analyzer_is_in_flight`
      (`generate_tool` espera un evento que setean los dos `*_search`; `wait_for(..., 2)` — RED esperado por **timeout**),
      `test_build_graph_cancels_the_sibling_branch_when_one_fails` (dos parametrizaciones; registrar `CancelledError`),
      `test_build_graph_retrieval_branch_embeds_searches_and_reranks_once`, `test_build_graph_generator_runs_once_after_the_join`;
      cuerpo de `test_build_graph_returns_compiled_graph` (7 nodos). Borrar
      `test_build_graph_retriever_waits_for_both_query_analyzer_and_embedder` (afirma lo que se elimina).
      **Si `test_build_graph_cancels_the_sibling_branch_when_one_fails` nace verde** (esperable: hoy analyzer y
      embedder ya comparten paso), registrarlo y obtener el rojo por mutación en 2.5.
- [x] 1.2 GREEN: nodo compuesto (`make_retrieval_branch` o equivalente en `rag/nodes/`), nodo join que retorna `{}`,
      cableado de `graph.py:216-238` y docstrings (`graph.py:1-19`, `:120-146`). Los 5 tests de paths existentes y
      `test_rag_pipeline_span_nesting_all_spans_share_trace_id` MUST pasar sin tocar sus aserciones (los spans
      `rag.embedder`/`rag.retriever`/`rag.reranker` siguen hijos de `rag.pipeline`).
      *Commit*: `perf(rag): el analyzer corre en paralelo con toda la recuperación`
      **Observado en apply (2026-10-07), no predicho:** RED = 3 rojos (`…_returns_compiled_graph` por aserción,
      `…_in_flight` y `…_cancels_…[query_analyzer]` por `TimeoutError`); nacieron verdes `…[retrieval]`,
      `…_embeds_searches_and_reranks_once` y `…_generator_runs_once_after_the_join`. Mutante A2 (condicionales
      desde `retrieval`, sin join): muere con `KeyError: 'intent'` en 17 tests + el conjunto de nodos (18 rojos).
      Mutante A3 (join partido en dos aristas simples): **equivalente**, 139/139 verdes en rag+observability+use case.

**Unidad B — took de OpenSearch** (`custom-spans-llm-rag`)
- [x] 1.3 RED `tests/unit/adapters/test_opensearch_took_attribute.py` (nuevo): `test_lexical_search_span_carries_opensearch_took_ms`,
      `test_lexical_search_span_has_no_took_when_lexical_degrades` (excepción del cliente y `StaleSearchIndexError`),
      `test_lexical_search_without_took_sets_no_attribute`. Reusar el patrón de cliente falso de
      `test_opensearch_stale_index_detection.py`; capturar spans con `span_exporter`.
- [x] 1.4 GREEN `opensearch_adapter.py:577-593`. `test_no_pipeline_span_carries_the_question_or_a_collection_id` MUST seguir verde.
      *Commit*: `feat(observabilidad): took de OpenSearch en rag.lexical_search`

**Unidad C — el pill cuenta documentos** (`chat-query`, `support-agent-answer-experience`)
- [x] 1.5 RED `MessageBubble-citations.test.tsx`: `test_pill_counts_documents_not_fragments` (10 fragmentos / 4 docs),
      `test_pill_singular_when_all_fragments_come_from_one_document` (texto exacto), `test_pill_count_matches_the_rendered_source_groups`.
      `SourcesDrawer.test.tsx`: `test_pill_and_drawer_agree_on_document_count_with_several_fragments_per_document`
      (`MessageBubble` real + `SourcesDrawer`, 7 fragmentos / 3 docs).
- [x] 1.6 GREEN `MessageBubble.tsx:291-298` con `groupSources` importado de `@/lib/citations`. Cabecera de
      `MessageBubble.tsx:5` y de `MessageBubble-citations.test.tsx:4-9` ("sources.length").
      *Commit*: `fix(chat): el pill de fuentes cuenta documentos, no fragmentos`

**Unidad D — prosa y citas**
- [x] 1.7 `openspec/specs/rag-graph/spec.md` nota de reconciliación 2 (`:788-791`, "el `retriever` hace join sobre
      ambos") y la cabecera de `retriever.py:6-7` ("runs concurrently with the query_analyzer"). Re-grepear sin `head`
      las citas por línea de los archivos tocados (`graph.py`, `retriever.py`, `MessageBubble.tsx`, `opensearch_adapter.py`)
      en `openspec/specs/` y en los deltas de este cambio. *Commit*: `docs(rag): prosa del grafo tras el paralelo`

## Clúster 2 — Gates, suite, review, mutación  *(último, contra el código que se embarca)* [docker]

- [x] 2.1 `docker version`; `KB_REQUIRE_INTEGRATION=1`. Backend, verbatim de `.gitlab/ci/lint.yml`: `uv run ruff check .`,
      `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`. Mirar dónde quedó cada `# type: ignore[call-overload]`.
- [x] 2.2 Frontend, verbatim de `.gitlab/ci/lint.yml`/`test.yml`: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`;
      `$FE_GUARDS` dirigidos.
- [x] 2.3 **Suite backend UNA vez**, `--no-cov`, `-m "not memory"`, partida por lista ordenada de archivos, con
      `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py` y `test_json_time_ceiling.py` aparte; sin pipear (exit code real).
- [x] 2.4 **Suite frontend UNA vez**, `npm run test:coverage` en background (~15 min), **nunca en paralelo con 2.3**.
      Contar archivos que reportaron aserciones contra el total, no solo el exit code.
- [x] 2.5 Review (orquestador): 1 lente `review-reliability` **antes** de mutar.
      **Hecho (2026-10-07):** 0 severos, 1 WARNING (RELIABILITY-001: el fake léxico no fijaba `opensearch.took_ms`).
      Corregido en `590b9eb5`, RED por aserción observado antes del fix. Espejo: `reviews/ledger.md`.
- [x] 2.6 Mutación (orquestador; obligatoria en A). Backup re-tomado antes de cada ronda, hash antes y después, revertir con `cp`:
      - A1: topología del brief (embedder, retriever, reranker como nodos separados) → MUST morir `…_in_flight` por timeout.
      - A2: aristas condicionales desde `retrieval` sin join → registrar cómo muere (se espera `KeyError: 'intent'`: la rama
        condicional lee el state con las escrituras del nodo propio, no las del hermano del mismo paso). Pinnear lo observado.
      - A3: join en lista → dos aristas simples. **Predicho equivalente** con esta topología (las dos aristas salen del mismo
        paso; `branch:to:<join>` dispara una vez). Verificarlo y registrarlo; NO vale la predicción del brief, que asumía ramas
        de distinta profundidad.
      - A4: retriever antes que embedder dentro del compuesto → MUST morir.
      - B1: `took` fijado antes de `_assert_the_index_can_answer` → MUST morir `…_degrades`. B2: `took` ausente → `0` → MUST morir.
      - C1: volver a `sources.length` → MUST morir. C2: agrupación duplicada a mano (`new Set(urls).size`) → **equivalente**
        por tests; lo cubre el review (la spec prohíbe reimplementar).
      **Observado contra el código final (después de `590b9eb5`), 2026-10-07** — backup en scratchpad, sha256 igual antes y
      después de cada revert, cada mutante verificado aplicado por hash:
      | Mutante | Resultado | rc | Cómo muere |
      |---|---|---|---|
      | A1 | muerto | 1 | `…_in_flight` y `…_cancels_…[query_analyzer]` por `TimeoutError`; `…_returns_compiled_graph` por aserción |
      | A2 | muerto | 1 | 27 rojos, todos `KeyError: 'intent'` (pinneado) |
      | A3 | **equivalente** | 0 | 223/223 verdes: las dos ramas terminan en el mismo superstep, el join dispara una vez |
      | A4 | muerto | 1 | 30 rojos, `KeyError: 'query_embedding'` |
      | B1 | muerto | 1 | `…_has_no_took_when_lexical_degrades[stale-index]` por aserción |
      | B2 | muerto | 1 | `…_without_took_sets_no_attribute[no-took]` (`{'opensearch.took_ms': 0}`) |
      | B3 (took con id de colección) | muerto | 1 | `…_carries_opensearch_took_ms`: `"1873:['col-1']" == 1873` |
      | B4 (took en un span equivocado) | muerto | 1 | `…_carries_opensearch_took_ms`: `KeyError` |
      | C1 | muerto | 1 | 3 tests de `MessageBubble-citations` + `…_pill_and_drawer_agree_…` |
      | C2 | **equivalente** | 0 | 41/41, los 4 archivos reportaron: `groupSources` agrupa por el string exacto `source.source_url` sin normalizar (`lib/citations.ts:184-196`), así que `groupSources(s).length === new Set(urls).size` para toda entrada |
- [ ] 2.7 Verify, `task ci:validate`, archive. Commits convencionales en español, sin atribución de IA. Push/PR/merge son del usuario.

## Clúster 3 — Verificación manual post-deploy (dev)

- [ ] 3.1 En signoz-dev, la traza `rag.pipeline` muestra `rag.query_analyzer` solapado con `rag.embedder` > `rag.retriever` > `rag.reranker`.
- [ ] 3.2 Sobre ≥ 20 consultas: comparar `opensearch.took_ms` contra la duración del span HTTP POST a OpenSearch. La diferencia es
      conexión/TLS/SigV4 (aiohttp manda `Connection: close`, docstring de `opensearch_adapter.py` ~:160-185). Decide el próximo cambio.
