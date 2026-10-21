# Archive report — `evaluacion-de-respuestas`

- Fecha: 2026-10-21. Carril **Medio** (sin `proposal` ni `design`: entradas `explore.md` + brief).
- Rama `feat/evaluacion-de-respuestas`, base del archivado HEAD `59afc7ae`, árbol limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/evaluacion-de-respuestas/archive-report`.
- Movido con `git mv` desde `openspec/changes/evaluacion-de-respuestas/`; el origen ya no existe
  (`test ! -e` → OK). Los 7 artefactos movidos son renames al 100%, sin modificaciones.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (0 abiertas) |
| Verify | **PASS WITH WARNINGS** tras el addendum del orquestador. El encabezado YAML del informe conserva `verdict: fail` / `critical_findings: 1` del verificador original (TDD-001, evidencia de proceso); el addendum lo cierra con el RED observado por unidad. Se archiva sobre el veredicto del addendum |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md`, que no es un receipt |
| Coverage por archivo | No medido en local (W2, `--no-cov`); lo produce CI |

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `rag-evaluation` | Reescrito | **Eliminó 3** (`ragas-en-dependencias-dev`, `script-computa-cuatro-metricas-ragas`, `feedback-ad-004-cross-encoder`), **modificó 3** (`dataset-gold-standard-estructura-valida`, `thresholds-objetivo-prd-6-1`, `aislamiento-offline-no-hot-path`), **agregó 7**. Encabezado, tabla de metadatos, `Nota de testing` y `Nota de reconciliación` reescritos para describir la herramienta de operador. Se conservan el desvío deliberado del PRD §6.1 (golden fuera de Git) y la explicación de Context Precision/Recall sin mapear (en el requirement y en la nota). 10 requirements vigentes |
| `custom-spans-llm-rag` | 1 MODIFIED | `span-raiz-rag-pipeline-en-query-router` reemplazado entero por el bloque del delta |
| `query-answering` | 1 ADDED | `el-resultado-del-use-case-expone-retrieval-question-solo-del-lado-del-servidor`, al final del archivo |

Cada spec lleva su bloque "Modificado por" / "Reescrito por" apuntando al delta y al ledger archivados.

**Diff del bloque de `custom-spans-llm-rag`** (delta contra el bloque principal, líneas 353-521 antes
del merge): exactamente tres diferencias, todas intencionales —
1. la viñeta `rag.faithfulness_score`: la justificación pasa de "RAGAS es offline-only en
   `eval/ragas_eval.py`" a la herramienta `evaluate_answers`; el MUST (no emitir) no cambia;
2. una nota `(Previously, evaluacion-de-respuestas: ...)` agregada que registra ese cambio;
3. el título de escenario `(diferido, RAGAS offline)` → `(diferido, faithfulness solo offline)`.
Ninguna otra línea difiere (la cuarta "diferencia" de `diff` es la línea en blanco separadora final).

## Ajustes de archivado

- **S1**: 35 marcas "**a crear**" quitadas (32 en `rag-evaluation`, 3 en `query-answering`). Los 35
  nombres resuelven a exactamente un `def test_` en `apps/backend/tests`.
- **S2**: dos citas por línea rancias en `custom-spans-llm-rag`, re-medidas al archivar:
  `test_pipeline_span.py:132` → `:215` (`test_query_router_emits_rag_pipeline_span_with_scope_and_org`)
  y `:253` → `:304` (`test_query_router_omits_scope_area_ids_in_general_mode`). El nombre del test ya
  va en la misma cita, así que la cita sobrevive a un nuevo corrimiento por símbolo.
- **S3**: notas fechadas (2026-10-21), sin reescribir filas históricas: `docs/architecture/estado-actual.md`
  (debajo de la tabla de bloques, por la fila B5) y `docs/architecture/mobeats-knowledgebase-architecture.md`
  (debajo de la tabla de entornos §6.2, de la tabla de alertas §7.2 y del bloque del pipeline §8).
- **Baseline de citas**: salieron las **14** entradas `openspec/specs/rag-evaluation/spec.md::...`
  de `openspec/specs/.citation-baseline.json` (antes líneas 25-38). Ninguno de esos 14 nombres
  aparece en el spec reescrito.

## Gate de citas

`python scripts/check-spec-citations.py` (desde la raíz, como `.gitlab/ci/lint.yml:85`): rc 0,
**1843 tipadas, 27 no resueltas** (41 en verify − las 14 retiradas), "ninguna cita nueva sin resolver".

## Barrido `ragas` / `ragas_eval` / `judge-model` en `openspec/specs/` (sin truncar)

32 hits, 0 de `judge-model`. Todos justificados:
- `custom-spans-llm-rag`: el bloque "Modificado por" (:29) y la nota `(Previously, ...)` (:406-407).
  Historia.
- `rag-evaluation`: encabezado (historia del script y de las 14 citas), descargos "no son métricas
  RAGAS" (:14, :50-51), las notas `(Previously: ...)` de los tres MODIFIED, la explicación de por qué
  Context Precision/Recall RAGAS no se mapean (requirement y nota de reconciliación), el escenario
  y el test `test_report_metric_names_are_not_ragas_names_and_carry_definitions` (prohíbe los nombres
  RAGAS), y el requirement `sin-dependencia-ragas-ni-script-heredado` con sus dos escenarios (prohíbe
  la dependencia y el directorio). Ninguno describe RAGAS como instrumento vigente.

## Citas de tests en los specs fusionados

| spec | nombres citados | no resueltos |
|---|---|---|
| `rag-evaluation` | 32 | 0 |
| `custom-spans-llm-rag` | 45 | 1 — `test_otel_purity`: es el **nombre del archivo** `tests/unit/test_otel_purity.py` en una línea `_Verificacion CI:_` (:571), falso positivo; fuera del bloque de este cambio |
| `query-answering` | 63 | 1 — `test_lint_imports_query_knowledge_no_infrastructure_import` (:122): deuda preexistente, ya en el baseline; fuera del bloque de este cambio |

## Referencias a la ruta vieja

`git grep "openspec/changes/evaluacion-de-respuestas"` fuera de este directorio y de
`openspec/metrics/`: **0**. Las menciones dentro de los artefactos archivados son historia y no se
reescriben.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| explore | #3259 |
| decisión (exportación de feedback fuera) | #3260 |
| spec | #3261 |
| tasks | #3262 |
| apply-progress | #3263 |
| verify-report | #3272 |
| proposal / design | no existen (carril Medio) |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- **S4** (verify): `git_sha` del reporte es siempre `null` en el pod (ninguna imagen setea `GIT_SHA`).
  Seguimiento en carril Chico si se quiere atar corridas a un commit.
- Exportación del feedback 👎: diferida al próximo ciclo Grande junto con la pantalla de ajustes de
  admin (#3260).
- AD-004 (ADR-028) queda sin disparador numérico: la decisión del cross-encoder la toma una persona
  comparando hit@k/MRR/recall@k entre corridas.
