# Delta de client-catalog-extraction

| Campo | Valor |
|---|---|
| Capability | `client-catalog-extraction` |
| Spec base | `openspec/specs/client-catalog-extraction/spec.md` |
| Cambio | `cliente-tema-principal` (carril Chico: sin migración, sin capability nueva, sin auth/RLS) |
| Origen | Observado en dev el 2026-12-14: "¿Qué documentos de clientes hay?" listó 25 clientes, todos apuntando a `20261214 - Tecnología Status Meeting.pdf` |

**Decisión de producto (del usuario, final):** un documento pertenece a un cliente **solo** cuando ese
cliente es su **tema principal** (una propuesta, un BRD, un contrato o un documento de proyecto de ese
cliente). Una mención al pasar —una reunión de estado, un reporte o una planilla que nombra varias
empresas— **no** es una atribución y no debe aparecer en el inventario. Un documento tiene más de un
tema principal solo cuando trata genuinamente de cada uno (por ejemplo, una propuesta conjunta), nunca
porque los enumere.

Barrido de specs principales: ningún otro requirement (`client-document-inventory`, `reingestion`,
`ingestion-pipeline`, `queue-arq`) norma "todo cliente nombrado en el documento"; la regla implícita
vivía solo en la guarda de esta capability.

**Corrección del barrido (review RELI-001/RELI-002):** decía que `client-document-inventory` no requería
delta porque lista clientes a través de vínculos vivos de `source_clients`. Era falso: tras subir el
extractor, esos vínculos siguen siendo los de `v1` hasta que el backfill llega a cada fuente. El cambio
lleva deltas de `client-document-inventory` y `reingestion`, y el requirement de medición de este delta
acota la muestra a la misma población.

## ADDED Requirements

### Requirement: solo-el-tema-principal-atribuye-un-documento-a-un-cliente

La llamada forzada al LLM (`record_clients`) MUST exigir en cada ítem un campo `role` con valores
`main_subject | mention`, y el prompt MUST explicar la distinción con los ejemplos de la decisión de
producto. Solo un ítem con `role` exactamente igual a `main_subject` MUST poder atribuir el documento a
un cliente. Un ítem con `role = mention`, sin `role` o con cualquier otro valor MUST descartarse
(falla cerrada) en la guarda determinística, **antes** de la consolidación de alias: no crea cliente,
no crea alias y no crea vínculo. Los ítems descartados por rol cuentan como rechazados en el span.

#### Scenario: un cliente mencionado al pasar no se atribuye

- **GIVEN** un ítem con evidencia y mención presentes en la entrada y `role = mention`
- **WHEN** pasa la guarda
- **THEN** el ítem se rechaza
- _Verificación pytest (unit, mutación: conservar los `mention`):_ `test_attribution_guard_drops_a_client_that_is_only_mentioned`

#### Scenario: un rol ausente o desconocido falla cerrado

- **GIVEN** ítems por lo demás válidos con `role` ausente, vacío, `other`, `Main_Subject` y `main subject`
- **WHEN** pasan la guarda
- **THEN** los cinco se rechazan
- _Verificación pytest (unit, `parametrize`, mutación: descartar solo `mention`):_ `test_attribution_guard_drops_an_item_without_a_known_main_subject_role`, `test_an_item_without_role_is_not_attributed`

#### Scenario: en una lista mixta solo se vincula el tema principal

- **GIVEN** una propuesta para Ripio que menciona a López Hermanos como referencia
- **WHEN** la extracción escribe
- **THEN** la fuente queda vinculada solo a Ripio y no se crea alias ni cliente para López Hermanos
- _Verificación pytest (unit):_ `test_attribution_guard_keeps_only_the_main_subjects_of_a_mixed_list`, `test_only_the_main_subject_is_linked_and_a_mention_creates_no_client`

#### Scenario: el esquema de la herramienta exige el rol

- **GIVEN** cualquier extracción
- **WHEN** se llama al LLM
- **THEN** el ítem del esquema declara `role` con `enum = ["main_subject", "mention"]` como requerido, y el prompt explica la distinción con los ejemplos de la decisión de producto: propuesta, BRD o contrato del cliente como `main_subject`; reunión de estado, reporte o planilla que enumera empresas como `mention`; propuesta conjunta como único caso de varios temas principales; ante la duda, `mention`
- _Verificación pytest (unit):_ `test_the_tool_schema_requires_a_main_subject_or_mention_role`

### Requirement: la-atribucion-por-tema-principal-es-el-extractor-v2

`EXTRACTOR_VERSION` MUST valer `v2` y MUST registrarse en toda fila de `client_extractions` que escriba
la extracción. Una re-extracción vigente de una fuente cuyos ítems son todos `mention` MUST llamar a
`replace_links` con una lista vacía —lo que borra los vínculos previos, incluidos los escritos por
`v1`— y MUST dejar el estado `done`. Esta versión no borra filas de `clients` que queden sin vínculos:
el inventario no las muestra porque solo lista clientes a través de vínculos vivos.

Subir la versión vuelve a seleccionar en el backfill las fuentes ya extraídas por `v1`
(`§backfill-reanudable-sin-reembedding`).

#### Scenario: una re-extracción con solo menciones borra los vínculos de v1

- **GIVEN** una fuente vinculada por `v1` a un cliente, cuya re-extracción devuelve solo ítems `mention`
- **WHEN** la extracción escribe con la valla abierta
- **THEN** los vínculos de la fuente se reemplazan por ninguno, no se crea alias, y el estado es `done` con `extractor_version = v2`
- _Verificación pytest (unit):_ `test_an_extraction_of_only_mentions_replaces_previous_links_with_nothing`, `test_the_extractor_version_is_bumped_for_main_subject_attribution`

## MODIFIED Requirements

### Requirement: la-guarda-de-atribucion-solo-puede-quitar

Cada ítem devuelto por el LLM (`mention`, `evidence`, `location`, `role`, `catalog_client_id` opcional)
MUST pasar una guarda **determinística** antes de escribirse; el LLM puede quitar clientes, nunca agregar
uno sin evidencia. Un ítem MUST rechazarse si:

0. su `role` no es exactamente `main_subject`
   (`§solo-el-tema-principal-atribuye-un-documento-a-un-cliente`);
1. su `evidence` normalizada no está contenida en la entrada normalizada;
2. su `mention` normalizada no está contenida en su `evidence` normalizada;
3. su `mention` normalizada está en la denylist (`tekiio`, `oracle`, `netsuite`, `oracle netsuite`,
   `mobeats`) o parece un placeholder (contiene `[`, `<`, `{`, `xxx`, o es igual a `cliente`).

Un `catalog_client_id` que no estaba entre los candidatos enviados MUST ignorarse (el ítem sigue como
mención sin id). Si no queda ningún ítem válido, la extracción MUST terminar en `done` con **cero**
vínculos. La normalización es `client-document-inventory §normalizacion-determinista-de-nombres-de-cliente`.

(Antes: el ítem no tenía `role` y no existía el chequeo 0, así que todo cliente nombrado en el documento
con evidencia verificable se atribuía.)

Los cuatro scenarios previos se conservan literales; sus ítems llevan `role = main_subject` (el
helper `_item` de los tests lo pone por defecto), de modo que solo el chequeo bajo prueba puede
rechazarlos.

#### Scenario: una evidencia que no está en la entrada se rechaza

- **GIVEN** una entrada sin el texto "Acme Corp" y un ítem con `evidence = "contrato con Acme Corp"`
- **WHEN** pasa la guarda
- **THEN** el ítem se rechaza y no se escribe ningún vínculo
- _Verificación pytest (unit, mutación obligatoria: saltear el chequeo 1):_ `test_attribution_guard_rejects_evidence_absent_from_input`

#### Scenario: una mención que no está en su evidencia se rechaza

- **GIVEN** un ítem con `mention = "Ripio"` y `evidence = "BRD de López Hermanos"` (presente en la entrada)
- **WHEN** pasa la guarda
- **THEN** el ítem se rechaza
- _Verificación pytest (unit, mutación obligatoria: saltear el chequeo 2):_ `test_attribution_guard_rejects_mention_absent_from_evidence`

#### Scenario: Tekiio, Oracle/NetSuite y placeholders nunca son clientes

- **GIVEN** ítems con menciones `Tekiio`, `Oracle NetSuite`, `NetSuite`, `Mobeats`, `[Cliente]`, `<cliente>`, `XXX S.A.` y `cliente`, todos con evidencia presente
- **WHEN** pasan la guarda
- **THEN** los ocho se rechazan y la extracción termina en `done` con cero vínculos
- _Verificación pytest (unit, `parametrize`):_ `test_attribution_guard_rejects_denylisted_and_placeholder_mentions`

#### Scenario: un id de catálogo fuera de los candidatos se ignora

- **GIVEN** un ítem válido con `catalog_client_id` de un cliente no enviado como candidato
- **WHEN** pasa la guarda y la consolidación
- **THEN** el ítem no se asigna a ese cliente: se resuelve como si no trajera id
- _Verificación pytest (unit):_ `test_attribution_guard_ignores_a_catalog_id_outside_the_candidates`

### Requirement: backfill-reanudable-sin-reembedding

MUST existir un comando de operador
(`python -m mobeats_kb.infrastructure.ops.backfill_client_catalog --org-id <uuid> [--collection-id]
[--limit] [--max-rpm 20] [--include-failed] [--dry-run]`) que ejecuta en su propio proceso el **mismo**
caso de uso que el job, con el rol de app y el GUC de la org por transacción. MUST elegir solo fuentes
vivas sin estado `done` en su versión de fuente vigente **escrito por el `EXTRACTOR_VERSION` vigente**
(y las `failed` del extractor vigente solo con `--include-failed`), de modo que re-ejecutarlo sea
idempotente y reanudable. Una fila de `client_extractions` escrita por un extractor anterior (`done` o
`failed`) MUST NOT bloquear la selección: subir `EXTRACTOR_VERSION` vuelve a seleccionar todo el corpus.
La versión del extractor MUST pasarse explícitamente a la selección (parámetro requerido del puerto, sin
valor por defecto en el adaptador). MUST NOT re-embeber ni re-indexar nada. MUST respetar
`--max-rpm` y retroceder ante indisponibilidad del LLM. `--dry-run` MUST NOT escribir nada. MUST
registrar el costo estimado de las llamadas.

(Antes: "sin estado `done` en su versión vigente", que solo miraba la versión de la fuente; subir
`EXTRACTOR_VERSION` no reprocesaba nada de lo ya extraído.)

#### Scenario: una segunda corrida no reprocesa lo hecho

- **GIVEN** un backfill completo sobre 5 fuentes
- **WHEN** se corre otra vez con los mismos argumentos
- **THEN** el LLM no se llama y no hay escrituras
- _Verificación pytest (integración):_ `test_backfill_is_idempotent_and_resumable`

#### Scenario: el backfill no toca chunks, embeddings ni el índice

- **GIVEN** un backfill sobre fuentes ya ingeridas
- **WHEN** termina
- **THEN** no se llamó al `EmbeddingPort` ni al `SearchPort`, y ninguna fila de `chunks` cambió
- _Verificación pytest (integración):_ `test_backfill_never_reembeds_or_reindexes`

#### Scenario: dry-run no escribe

- **GIVEN** fuentes pendientes
- **WHEN** se corre con `--dry-run`
- **THEN** ninguna de las cuatro tablas cambia
- _Verificación pytest (unit):_ `test_backfill_dry_run_writes_nothing`

#### Scenario: una fila de un extractor anterior no bloquea la re-extracción

- **GIVEN** una fuente con `done` de `v1`, otra con `failed` de `v1` y otra con `done` del extractor vigente, todas en su versión de fuente vigente
- **WHEN** se seleccionan fuentes con el extractor vigente y sin `--include-failed`
- **THEN** se seleccionan las dos de `v1` y no la del extractor vigente
- _Verificación pytest (integración, mutación: quitar la condición de `extractor_version`):_ `test_backfill_reselects_sources_extracted_by_an_older_extractor_version`

### Requirement: medicion-de-precision-antes-de-cerrar

MUST existir una herramienta de operador (`ops/client_attribution_sample --org-id --n 100 --seed`) que
exporta una muestra aleatoria reproducible de vínculos (documento, ruta, mención, evidencia, canónico)
para etiquetado humano y calcula la precisión y su intervalo de Wilson 95% a partir de las etiquetas.
**Criterio de cierre (decisión 6):** estimación puntual de precisión **≥ 0,90** sobre una muestra de
**100** vínculos, reportando el intervalo, ligada al `extractor_version` medido. Incorrecto = Tekiio,
proveedor, placeholder o documento ajeno al cliente.

La población muestreada MUST ser exactamente la que lista el inventario
(`client-document-inventory §el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno`):
solo vínculos de fuentes vivas cuya fila de `client_extractions` está en `done`, escrita por el
`EXTRACTOR_VERSION` vigente y en la misma `source_version` que el vínculo. Así el `extractor_version`
exportado es el que escribió cada vínculo muestreado.

(Antes: se muestreaba todo vínculo de una fuente viva y se le adjuntaba el `extractor_version` de la
fila de estado, aunque esa fila fuera de un intento fallido que no escribió el vínculo: un vínculo de
`v1` salía rotulado `v2`.)

Los dos scenarios previos se conservan literales.

#### Scenario: misma semilla, misma muestra

- **GIVEN** un catálogo fijo
- **WHEN** se exporta dos veces con `--seed 7 --n 100`
- **THEN** las dos exportaciones son idénticas
- _Verificación pytest (unit):_ `test_attribution_sample_is_reproducible_by_seed`

#### Scenario: el cálculo de precisión reporta el intervalo de Wilson

- **GIVEN** 90 etiquetas correctas sobre 100
- **WHEN** se calcula
- **THEN** precisión = 0,90 e intervalo ≈ [0,83; 0,94], y el reporte nombra el `extractor_version`
- _Verificación pytest (unit):_ `test_attribution_precision_reports_wilson_interval`

#### Scenario: la muestra excluye los vínculos que el inventario no lista

- **GIVEN** una fuente con vínculos de `v1`, otra con vínculos de `v1` cuya re-extracción vigente terminó `failed`, y otra con extracción `done` del extractor vigente
- **WHEN** se exporta la muestra
- **THEN** la población es solo el vínculo de la tercera, rotulado con el extractor vigente, e igual al conjunto que lista el inventario
- _Verificación pytest (integración, mutación: quitar la condición de `extractor_version` de la consulta):_ `test_attribution_sample_population_is_exactly_what_the_inventory_lists`
