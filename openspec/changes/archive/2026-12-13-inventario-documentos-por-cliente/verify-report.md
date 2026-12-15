# Informe de verificación: inventario-documentos-por-cliente

Rama `fix/55909-inventario-clientes`, HEAD 67f3a29c (código idéntico a 90ad967c; base de comparación 289b9afc). Modo: hybrid. Strict TDD activo.

## Veredicto: PASS WITH WARNINGS

0 CRITICAL, 5 WARNING, 4 SUGGESTION. Se puede avanzar a la revisión 4R; los riesgos abiertos de la sección final se entregan al review, no se corrigen aquí.

## Completitud de tareas

- Unidades 1.1 a 6.4: todas `[x]` (30 de 30). Coinciden con el estado del código (los archivos y tests citados existen).
- 7.1 (mutación) y 7.2 (operaciones post-merge) pendientes por diseño. No bloquean este veredicto; 7.1 debe correrse sobre el código final antes del archivado.

## Evidencia de ejecución

- Gates reportados por el orquestador sobre 90ad967c, no re-ejecutados: backend 4653 + 26 de memoria, 1 skip exento, 0 fallos, con `KB_REQUIRE_INTEGRATION=1`; frontend 216/216 archivos, 2423 tests; ruff, format, mypy, lint-imports, next lint, typecheck, `task ci:validate` y checker de citas sin hallazgos nuevos.
- Confirmación dirigida en este verify (HEAD): `tests/unit/test_source_download_route.py tests/unit/test_raw_key_derivation.py tests/unit/test_valkey_rate_limiter.py tests/unit/rag/test_client_inventory_node.py`, `uv run pytest --no-cov`, exit 0, 74 passed.

## Matriz de cumplimiento (specs contra tests)

Conteo real de los 17 `spec.md`: **53 requirements, 199 scenarios** (3 capabilities nuevas, 14 deltas).

| Concepto | Resultado |
|---|---|
| Citas únicas `test_*` en specs | 208 |
| Resuelven a un test real (`def`/`it`/`test`, incl. `.each`) | 202 |
| No resuelven | 6, todas falsos positivos (clasificadas abajo) |
| Citas colgadas reales (MUST sin verificador) | **0** |
| Nombres `test_*` citados en `tasks.md` que no son funciones | 37, todos stems de archivo; los 45 archivos citados existen en `apps/backend/tests` |
| Scenarios con test citado | 195 de 199 |
| Scenarios sin test, justificados | 4 (detalle abajo) |
| Requirements sin ningún verificador | 0 |

Las 6 citas que no resuelven:
- `test_aggregate_guard_node`, `test_aggregate_guard_telemetry`, `test_rag_state`, `test_query_knowledge_use_case`: nombres de archivo, no funciones (existen como `.py`).
- `test_lint_imports_rag_does_not_import_infrastructure` (`specs/rag-graph/spec.md:298`) y `test_route_by_intent_always_goes_to_retriever_query` (`:430`): texto histórico heredado verbatim de `openspec/specs/rag-graph/spec.md:346,452` ("Antes citaba…", "se borran"). No son verificadores de ningún MUST. Deuda previa, no introducida por este cambio.

Los 4 scenarios sin test:
- `aggregate-query-guard`: "analyzer seam classifies intent=aggregate…" y "…intent=query…" son scenarios preexistentes del requirement modificado; los cubren los tests existentes del analyzer (el cambio solo suma el scenario de `inventory`, que sí cita `test_inventory_intent_never_reaches_the_aggregate_guard`).
- `client-document-inventory`, "el documento del reporte aparece y ningún placeholder" (`:111`): aceptación manual en dev, depende del backfill (7.2).
- `client-document-inventory`, "la corrida de aceptación cumple el criterio" (`:269`): corrida de operador con modelo real (7.2). Ambos declarados como no-pytest en el propio spec.

Mapeo requirement a código (muestreo de símbolos, todos presentes): `rag/nodes/client_inventory.py`, `rag/graph.py:95,277,315,326` (ruta `client_inventory`, kill switch), `application/use_cases/extract_source_clients.py:69` (span), `infrastructure/workers/extract_clients.py`, `api/routers/source_download.py`, `api/main.py:148` (CORS), `ports/storage_port.py` (`open_object`, `StoredObject`), `charts/mobeats-kb/templates/configmaps.yaml:211-214` (4 variables).

## Desviaciones aceptadas en apply: consistencia con specs y design

| Desviación | Estado |
|---|---|
| Orden `&`→`y` antes de no-alfanumérico | Consistente: `client-document-inventory/spec.md:143-147` y `design.md` D4 |
| Span `client_extraction.run` sin tokens | Consistente: `custom-spans-llm-rag/spec.md:58`, `client-catalog-extraction/spec.md:242`, `design.md:200` |
| Backfill ignora `CLIENT_EXTRACTION_ENABLED` | Consistente: `client-catalog-extraction/spec.md:48-51`; código `backfill_client_catalog.py:29` |
| `client_mention` conserva tokens sobrevivientes | Consistente: `rag-graph/spec.md:700` |
| Nombre `INVENTORY_INTENT_ENABLED` | Consistente en specs y design (sin variante `INVENTORY_ENABLED`); chart y settings alineados |
| Copy de toasts 404/429 y fallback "en un rato" | Consistente: `chat-query/spec.md:304-305,329` |
| `StoredObject.close` extra | **WARNING W3**: spec lagging |
| CORS expone también `Retry-After` | **WARNING W2**: spec lagging y sin test |

## Código eliminado o reemplazado

- Derivación inline de la clave cruda en `api/routers/sources.py` (delete): reemplazada por `resolve_raw_storage_key`, compartida con la descarga. Ningún requirement de `openspec/specs/` nombra la derivación inline ni sus marcadores (`MF-01`, `READ-004`); `text-sanitization/spec.md:23,57` nombra `build_raw_storage_key`, que sigue existiendo. Sin MUST colgado.
- Comentario "nothing new is allowed" de `MessageBubble.tsx`: ningún spec principal lo cita; el requirement que lo respaldaba (`chat-query/spec.md:441`, "Nada en el chat enlaza a `source_url`") está modificado por el delta (`specs/chat-query/spec.md:31-39,107`). Consistente.

## Conflictos con specs principales no cubiertos por un delta

Barridos: `sources-management`, `minio-object-storage`, `storage-s3`, `api-endpoints`, `rls-multitenancy`, `queue-arq`, `custom-spans-llm-rag`, CORS, intents de `/query`, RAGState de 25 campos.

- RAGState 25 campos, enum de intents, prompt del analyzer, ruteo: todos cubiertos por el delta de `rag-graph` (26 campos, cuatro valores).
- `sources-management`: sin norma sobre descarga ni sobre exposición del objeto raw. Sin conflicto.
- CORS: ningún spec principal norma `expose_headers`; solo `otel-bootstrap` norma el orden de middleware. Sin conflicto.
- Guardia "toda ruta de fuentes exige sujeto Admin" (`api-endpoints:3016,3137`): su prefijo es `/collections/{id}/sources`, no alcanza `/sources/{id}/download`; el delta lo declara explícitamente.
- Residual (**W5**): `openspec/specs/rag-graph/spec.md:1074,1130` (`query-analyzer-y-embedder-corren-concurrentes`) fija resultados idénticos "para los paths query, validate y aggregate". No contradice (el path inventory es nuevo y no pasa por el use case de la misma forma), pero la enumeración queda incompleta. No hay delta.

## Hallazgos

### CRITICAL
Ninguno.

### WARNING
- **W1.** Storage caído después de la autorización produce 500, no 503. `api/routers/source_download.py:424-431` solo captura `StorageKeyNotFoundError`; `StorageUnavailableError` (que `storage-s3` exige lanzar) se propaga sin handler registrado en `api/error_handlers.py`. Ningún spec fija el status del escenario (`source-download/spec.md:27` solo cubre `sub` vacío). Brecha de spec más defecto de manejo; al 4R.
- **W2.** `api/main.py:148` expone `Retry-After` en CORS, pero `source-download/spec.md:124,145` solo norma `Content-Disposition`, y `test_cors_exposes_content_disposition` (`tests/integration/test_source_download_endpoint.py:699-707`) solo afirma ese. El toast 429 con "en N segundos" (`chat-query/spec.md:305`) depende de que el navegador pueda leer `Retry-After`: comportamiento visible al usuario sin MUST ni test. Si se quita `Retry-After` de la lista, ningún test falla.
- **W3.** `StoredObject.close` (`ports/storage_port.py:84-93`) es parte del contrato de recursos (el consumidor MUST esperarlo) pero `storage-s3/spec.md:49-55` describe `StoredObject` solo con `content_length` y `chunks`. El MUST "si el consumidor deja de iterar, el cuerpo se cierra" se cumple vía `close`, que el spec no nombra.
- **W4.** Mutación 7.1 pendiente sobre las unidades marcadas [M] (guardas de autorización, valla de escritura, saneo de cabeceras, límite de tasa, anclaje del patrón `kb-source`). La repo exige mutación al final en fronteras de seguridad; es requisito previo del archivado.
- **W5.** Enumeración residual de paths en `openspec/specs/rag-graph/spec.md:1074,1130` (ver arriba).

### SUGGESTION
- **S1.** Los specs conservan 111 líneas con la marca "— **a crear**" (en los 16 archivos con verificadores) aunque todos los tests existen. Limpiarlas al archivar para que el spec principal no declare tests pendientes.
- **S2.** Las 2 citas históricas heredadas (`rag-graph/spec.md:298,430`) seguirán sumando a la deuda de citas no resueltas; considerar no re-emitirlas en el spec principal.
- **S3.** RED de las rutas 4.4 a 4.6 no capturado por separado (riesgo abierto 4): la evidencia de que los tests fallaban por la razón correcta no es reproducible. La mutación 7.1 es el sustituto.
- **S4.** `design.md` no documenta `close` ni `Retry-After` en CORS (D18/D21): alinear con W2/W3.

## Riesgos abiertos para el review 4R (no se corrigen aquí)

1. Fallo de storage tras autorizar devuelve 500 en vez de 503 (W1, `source_download.py:424-431`).
2. `_AuditedStreamingResponse.finalize` (`source_download.py:267-272`) solo corre si Starlette invoca `__call__`; si la respuesta se descarta antes (error de middleware o handler posterior), la conexión de storage y la línea de auditoría no se liberan ni emiten. Cerrar con `try/finally` fuera de `__call__` o verificar que ningún camino la descarta.
3. Ventana fija de límite de tasa permite 2x en el borde (D21 aceptado; `design.md:44`); umbrales sin medir, registrados en `docs/planning/pendientes.md`.
4. RED de los tests de ruta 4.4 a 4.6 no capturado por separado (S3).
5. Además: mutación 7.1 pendiente (W4) y aceptación de ruteo y precisión post-merge (7.2).
