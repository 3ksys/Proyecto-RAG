# Verify report — `matriz-acceso-retrieval`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 0
requirements: 1/1
scenarios: 3/3
test_command: pytest dirigido con KB_REQUIRE_INTEGRATION=1 --no-cov (cita de la evidencia de apply); suite completa del backend por chunks
test_exit_code: 0
build_command: ruff check . && ruff format --check . && mypy src && lint-imports && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
```

Esta verificación **cita** evidencia medida por el orquestador y no re-corre la suite.

- Carril: **Chico** (solo tests: sin migración, sin capability nueva, sin cambio de comportamiento de
  producción). Rama `test/matriz-acceso-retrieval`. Apply `41dbb608` (tests) y `45870c20` (docstring),
  delta y tareas `da12d9ab`, ledger espejo `25c58f1c`. Modo: Strict TDD, store híbrido.
- Artefactos: `specs/level-access-grants/spec.md` (1 ADDED), `tasks.md` (6/6 hechas), `reviews/ledger.md`.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo; RELIABILITY-001, info), 0 SUGGESTION.

## Evidencia medida

| gate | resultado |
|---|---|
| Tests nuevos | `apps/backend/tests/integration/test_access_matrix_retrieval.py`: 90 tests contra pgvector y OpenSearch reales; perfiles resueltos desde filas reales de `level_area_access` con `_access_profile`; oráculo escrito a mano |
| Mutación M1 | quitar el filtro de colección de pgvector: 38 failed / 52 passed, rc=1; revertido, sha256 verificado |
| Mutación M2 | quitar el filtro `terms` de colección de OpenSearch: 38 failed, rc=1; revertido, sha256 verificado |
| Docstring (H3) | `test_query_endpoint.py` ya no afirma usar OpenSearch real (usa `_FakeSearch`) |
| Código de producción | sin cambios |
| `ruff check` / `ruff format --check` | rc=0 / rc=0 |
| `mypy src` | rc=0 |
| `lint-imports` | rc=0 |
| `task ci:validate` | rc=0 |
| Suite completa del backend (`KB_REQUIRE_INTEGRATION=1 --no-cov`, en `25c58f1c`) | 3963 recolectados: 3962 passed, 1 skip deliberado preexistente (`test_e2e_auto_instrumentation.py:495`), 0 failed; 3 chunks secuenciales rc 0/0/0 |
| `python scripts/check-spec-citations.py` | antes del archivado rc=0, 2269 citas, 27 no resueltas (baseline); después rc=0, 2272 citas, 27 no resueltas |

## Spec compliance (1 requirement ADDED, 3 escenarios)

| escenario | verificadores | resultado |
|---|---|---|
| la matriz Área × Nivel × sensibilidad contra almacenes reales | `test_general_scope_retrieves_exactly_the_granted_folders`, `test_whole_area_selection_retrieves_exactly_the_granted_folders_or_403`, `test_single_folder_selection_retrieves_the_folder_iff_granted`, `test_multi_entry_selection_is_authorized_whole_or_rejected_whole`, `test_scene_without_a_permission_filter_both_branches_return_all_nine` (M1 y M2 muertos) | COMPLIANT |
| revocar una fila saca la carpeta de las dos ramas | `test_revoking_a_grant_row_removes_the_folder_from_both_branches` | COMPLIANT |
| `POST /query` con los dos almacenes reales cita solo lo concedido | `test_post_query_with_real_stores_cites_exactly_the_granted_folders`, `test_post_query_selection_of_an_ungranted_area_is_403` | COMPLIANT (ver RELIABILITY-001) |

Los ocho nombres resuelven con `def` en `apps/backend/tests` (1 archivo cada uno). El gate de citas
solo indexa el primer nombre de cada marcador (+3 citas); los otros cinco se verificaron por grep.

## Hallazgos

- **W1** (WARNING): sin receipt nativo de review; la aprobación descansa en el ledger espejo
  (`reviews/ledger.md`, 1 lente reliability, Opus `high`, `approved`). Limitación conocida del repo.
- **RELIABILITY-001** (WARNING, info): el caso e2e de `POST /query` solo asevera las `sources`
  fusionadas; una rama léxica muerta pasaría ahí. Las ramas están cubiertas por separado a nivel de nodo.

### Observaciones / seguimiento (no bloquean)

- **H2** (confirmado por apply): ninguna restricción obliga a que `chunks.collection_id` sea igual a
  `sources.collection_id` de su fuente (dos FKs compuestas independientes, migración
  `versions/20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py`); la ingesta escribe la colección
  desde el payload del job (`application/use_cases/ingest_document.py`). No es explotable hoy; un bug en
  ese camino daría a un chunk una sensibilidad distinta de la de su fuente. Requiere migración (carril
  Grande).
