# Verify report — `streaming-e-hilo-de-conversacion`

- Carril: **Grande**. Rama `feat/streaming-e-hilo-de-conversacion`, código verificado en HEAD `754613e3`
  (contiene el fix-delta `ce810a1e..b5fc345d` y la evidencia de mutación de `35541330`).
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-10. Docker 28.1.1. Todas las corridas **secuenciales**, una sola vez cada una, desde un
  único runner en background; exit codes reales (sin pipes).

## Veredicto: **PASS WITH WARNINGS** (pass-with-pending)

0 CRITICAL, 4 WARNING, 3 SUGGESTION. Lo pendiente es por diseño (7.1 sin lineage nativo, archive 7.6,
pasos manuales post-deploy 8.1/8.2), no por defecto del código.

## Evidencia de ejecución (código final)

| paso | comando | resultado | rc | wall clock |
|---|---|---|---|---|
| backend estático | `ruff check .` | All checks passed | 0 | 1 s |
| | `ruff format --check .` | 503 files already formatted | 0 | <1 s |
| | `mypy src` | no issues, 222 source files | 0 | 6 s |
| | `lint-imports` | 3 kept, 0 broken | 0 | 2 s |
| backend A | unit sin techos + `tests/test_*.py` (166 archivos), `--no-cov`, `KB_REQUIRE_INTEGRATION=1` | **2538 passed** | 0 | 5,1 min |
| backend B | integración 1-35 (orden alfabético) | **506 passed, 1 skipped** (skip declarado con `@pytest.mark.skip` en `test_e2e_auto_instrumentation.py:495`, exento del gate) | 0 | 8,9 min |
| backend C | integración 36-70 | **545 passed** | 0 | 7,2 min |
| backend D | `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py`, `test_json_time_ceiling.py`, `-o addopts=""`, **sin filtro de marker** | **16 passed**, 0 deselected | 0 | 19,3 min |
| colección | `pytest --collect-only` | 3606 = 2538 + 507 + 545 + 16 | 0 | 51 s |
| frontend estático | `npm run lint` / `typecheck` / `typecheck:e2e` | sin errores | 0/0/0 | 3,6 min / 50 s / 5 s |
| frontend suite | `vitest run --coverage --no-file-parallelism --maxWorkers=3`, cwd con `C:` en mayúscula (verificado con `process.cwd()`) | **207/207 archivos** con al menos una aserción (207 en disco); **2242 passed, 2 skipped**, 0 failed | 0 | 24,2 min |
| coverage | gate 80 en las cuatro métricas | statements **94,22**, branches **88,6**, functions **93,73**, lines **95,69** | - | - |
| e2e | `npx playwright test` (suite completa, chromium, build incluido) | **34 passed**, 0 skipped/flaky; incluye `post_query_envia_authorization_bearer`, `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`, `feedback_vote_survives_a_reload` | 0 | 4,3 min |
| `task ci:validate` | yml + `metrics.py health --strict` + `check-spec-citations.py` | OK; citas: 1811 tipadas, 41 no resueltas = baseline, ninguna nueva | 0 | 4 s |

Wall clock con la máquina cargada por un dev server de Expo ajeno: el chunk de techos (19,3 min) y la
suite de frontend con coverage (24,2 min, contra ~15 de referencia) están inflados por contención; no
se observó un stall. No sirven como línea base.

## Spec compliance (12 deltas)

61 requirements, **259 escenarios**, 259 líneas de verificación. Cada escenario resuelve a un
verificador existente:

- 259 nombres de test únicos citados en contexto de verificación: **254 colectados y ejecutados en
  verde** (pytest por node id colectado; vitest por título en el reporter JSON, ninguno skipped;
  playwright por título en la salida `list`).
- Los 5 que no resuelven: 4 son nombres **históricos** citados como "reapuntado desde", "reemplaza a"
  o "antes citaba" (`test_conversation_list_item_exposes_exactly_the_eight_projection_fields`,
  `test_list_projection_keeps_general_conversations_with_a_null_area_name`,
  `test_lint_imports_rag_does_not_import_infrastructure`, `test_thumb_click_makes_no_network_request`);
  los dos tests que el cambio manda borrar no existen en el código. El quinto es W2.
- Escenarios verificados por otro instrumento, todos en verde arriba: 5 de tipos (`tsc --noEmit`), 1
  por `lint-imports`, 4 citas por archivo de test (`test_query_analyzer_node.py`,
  `test_aggregate_guard_node.py`, `test_aggregate_guard_telemetry.py`: existen y corrieron), 4 por la
  fixture `mock-backend.ts` (cubierta por los specs de `/chat` del e2e).
- **Ninguna cita colgada nueva** (gate `check-spec-citations` OK, y barrido propio sin truncar).
- Specs canónicos pre-sincronizados (`6077f5be`): `chat-query` ya no tiene
  `answer-feedback-persists-in-memory-only-declared-deviation` (REMOVED D6) y ningún spec canónico lo
  nombra; el bloque `support-agent-answer-experience §feedback-confirmation-is-an-announced-live-region-not-a-tooltip`
  es **idéntico** (con CRLF normalizado) al MODIFIED del delta. Los dos ADDED de ese delta y el resto
  de los deltas quedan para archive (esperado).

## Tareas

- B1 (1.0-1.7), B2 (2.1-2.8), B3a (3.1-3.7), B3b (4.0-4.7), B4 (5.1-5.8), gates 6.1-6.3, 2b parte 1
  (2b.1-2b.7), parte 1b (techo a 120 s dentro de 2b.3, `4cebe127`, `b5fc345d`), parte 2 (2b.8a-d),
  validador 2b.9, review 7.2, corrección 7.3 y mutación 7.4: **marcadas con evidencia** (commits y
  conteos). Mutación: 32 mutantes (30 filas, una con tres), 31 muertos con rc=1, 1 equivalente razonado.
- 6.4 sin marcar: su único faltante era el Playwright completo, **corrido acá (34 passed)**; queda
  cerrable en archive.
- 7.1 sin marcar **por diseño** (W1). 7.5 es esta verificación; 7.6 archive pendiente.
- 8.1 y 8.2 (manuales post-deploy) abiertas, del usuario.

## Ledger (`reviews/ledger.md`)

- RISK-001 CRITICAL: fixed `d9a82f5f`, `88b4e394`. RESILIENCE-001 CRITICAL: fixed `49a0761a`.
- RESILIENCE-002, RELIABILITY-001..004, READABILITY-001..004: fixed con shas; B2-maxLength fixed `0b5f8d90`.
- Validador acotado: `approve` sobre `ce810a1e..b5fc345d`; SCOPED-001 aceptado como `info`.
- Los tests que fijan cada fix existen y corrieron verdes en esta verificación.
- **Sin receipt nativo** (el ledger se declara espejo no autoritativo).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: 7.1 sin `review-start` nativo. No hay lineage ni receipt en
  `<git-common-dir>/gentle-ai/review-transactions/v1/`; ningún gate pre-PR puede validar un receipt y
  la aprobación descansa en el ledger espejo. Limitación conocida del repo; no bloquea esta verificación.
- **W2**: `specs/llm-generation/spec.md:44` cita `test_lint_imports_forbids_anthropic_outside_llm_adapter`,
  que no existe. Deuda preexistente (figura en `openspec/specs/.citation-baseline.json`), arrastrada al
  copiar el requirement MODIFIED. El escenario sí está verificado en runtime por `lint-imports`
  (3 kept), pero la cita sigue siendo la del baseline.
- **W3**: SCOPED-001 abierto como limitación conocida (adopción tras un corte de la primera pregunta
  hecha desde un proyecto). Seguimiento comprometido en carril Chico.
- **W4**: el render incremental real (sin buffering a través del ALB) no lo prueba ningún test
  automatizado: el e2e sirve el SSE entero (límite declarado en 5.7). Depende del paso manual 8.2.

### SUGGESTION

- **S1**: `support-agent-answer-experience` (delta línea 47, canónico línea 320) sigue anotando
  `test_thumb_click_sends_exactly_one_feedback_put` como "**a crear**"; ya existe. Limpiar en archive.
- **S2**: marcar 6.4 en archive con la evidencia de Playwright de este reporte.
- **S3**: los 4 escenarios de `rag-graph` citados por archivo, no por test, son formato heredado; si se
  tocan, citar el test concreto.

## Strict TDD

apply-progress (Engram #3148, #3149) trae tabla de evidencia TDD por unidad para B4 y RED por aserción
declarado para B1-B3b y para cada unidad de 2b; los archivos de test citados existen y pasan ahora. Los
tests que apply declaró como guards de regresión sin RED real (por ejemplo
`test_canonicalization_happens_only_on_the_final_event`) tienen un mutante muerto en 7.4.

## Siguiente

`sdd-archive`: sincronizar deltas, marcar 6.4, limpiar S1, notas rancias de `custom-spans-llm-rag` y
`auto-instrumentation`. Push y PR son del usuario; no hay receipt nativo que validar (W1).
