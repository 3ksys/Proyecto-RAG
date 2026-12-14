# Spec: client-catalog-extraction

> **Capability:** `client-catalog-extraction`
> **Origen:** `openspec/changes/archive/2026-12-13-inventario-documentos-por-cliente/specs/client-catalog-extraction/spec.md` — única fuente de esta capability
> (capability nueva; su bloque de operación era `## ADDED Requirements`).
> **Merge:** realizado al archivar `inventario-documentos-por-cliente`. Copia literal de los requirements; el encabezado
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.

## Purpose

Atribuir a cada fuente ingerida los **clientes de Tekiio** a los que pertenece, con evidencia
verificable, y mantener un catálogo derivado de clientes con sus alias. No existe lista maestra: los
clientes se infieren de la documentación. El catálogo alimenta `client-document-inventory`.

**Cliente** (decisión 2): solo empresas externas que son clientes de Tekiio. Tekiio, Oracle/NetSuite,
Mobeats y los proveedores MUST NOT figurar como cliente.

## Requirements

### Requirement: el-catalogo-vive-en-cuatro-tablas-nuevas-sin-tocar-las-existentes

La migración MUST crear exactamente cuatro tablas nuevas —catálogo de clientes, alias de cliente,
vínculo fuente↔cliente y estado de extracción por fuente— y MUST NOT alterar ninguna tabla existente.
El vínculo fuente↔cliente es **N:M** y cada fila MUST registrar la versión de la fuente que la produjo,
la mención, la evidencia (a lo sumo 300 caracteres) y su ubicación (`filename`, `path` o `content`).
El alias normalizado MUST ser único por organización. El estado de extracción MUST ser uno de
`pending`, `done`, `retryable`, `failed` y MUST registrar versión de la fuente, intentos, código del
último error y `extractor_version`. Borrar físicamente una fuente MUST arrastrar sus vínculos y su
estado de extracción. `downgrade()` MUST eliminar solo esas cuatro tablas (pérdida declarada del
catálogo: se regenera con el backfill).

#### Scenario: upgrade y downgrade son simétricos y no tocan tablas existentes

- **GIVEN** la base en la revisión anterior al cambio
- **WHEN** se aplica `upgrade` y luego `downgrade`
- **THEN** tras el `upgrade` existen las cuatro tablas y el esquema de toda tabla previa es idéntico; tras el `downgrade` las cuatro desaparecen y nada más cambia
- _Verificación pytest (integración):_ `test_client_catalog_migration_is_additive_and_reversible`

#### Scenario: un alias normalizado repetido en la misma org es rechazado

- **GIVEN** un alias con `alias_normalized = "lopez hermanos"` en `org-1`
- **WHEN** se inserta otro alias con el mismo valor normalizado en `org-1`, y otro en `org-2`
- **THEN** el primero viola la unicidad y el segundo se acepta
- _Verificación pytest (integración):_ `test_client_alias_normalized_is_unique_per_org`

### Requirement: la-ingesta-exitosa-encola-la-extraccion-sin-poder-fallar-por-ella

Ver `ingestion-pipeline §el-exito-de-la-ingesta-encola-la-extraccion-de-clientes-best-effort`. El
job de extracción MUST recibir solo `org_id` y `source_id`. Con `CLIENT_EXTRACTION_ENABLED=false`
el encolado MUST NOT ocurrir y el job MUST terminar sin efectos (no-op). El comando de backfill
(`§backfill-reanudable-sin-reembedding`) es una orden explícita del operador y **no** consulta
`CLIENT_EXTRACTION_ENABLED`: ese switch gobierna solo el encolado automático y el job del worker.

#### Scenario: con el switch apagado el job no escribe nada

- **GIVEN** `CLIENT_EXTRACTION_ENABLED=false` y una fuente viva sin extracción
- **WHEN** corre el job de extracción para esa fuente
- **THEN** no se llama al LLM y no hay ninguna escritura en las cuatro tablas
- _Verificación pytest (unit):_ `test_extract_source_clients_is_a_noop_when_disabled`

### Requirement: la-entrada-del-extractor-es-acotada

El extractor MUST enviar al LLM, en **una sola** llamada con tool call forzada (`fast_llm`): el nombre
de la fuente, su ruta relativa completa y los **primeros 4 chunks vivos de la versión vigente**, con un
tope duro de 8000 caracteres para el contenido. El catálogo enviado MUST limitarse a los clientes cuyo
alias normalizado aparece como subsecuencia contigua de tokens de la entrada normalizada, con un
máximo de **50** candidatos sin importar el tamaño del catálogo. La lectura de la fuente MUST ocurrir
en una transacción que se cierra **antes** de llamar al LLM.

#### Scenario: el contenido enviado respeta el tope y el número de chunks

- **GIVEN** una fuente con 10 chunks vivos de 2048 caracteres y chunks borrados de una versión anterior
- **WHEN** se arma la entrada del extractor
- **THEN** contiene a lo sumo los 4 primeros chunks vivos de la versión vigente, ningún chunk borrado, y el contenido no supera 8000 caracteres
- _Verificación pytest (unit):_ `test_extractor_input_takes_the_first_four_live_chunks_capped`

#### Scenario: el catálogo enviado se limita a candidatos presentes en la entrada

- **GIVEN** un catálogo de 200 clientes, 60 de ellos con un alias presente en la entrada
- **WHEN** se arma la lista de candidatos
- **THEN** la lista tiene exactamente 50 clientes, todos con un alias presente en la entrada
- _Verificación pytest (unit):_ `test_extractor_candidates_are_bounded_to_present_aliases`

#### Scenario: ninguna conexión del pool queda tomada durante la llamada al LLM

- **GIVEN** un pool de tamaño 1 y un LLM falso que espera un evento
- **WHEN** el extractor está esperando al LLM
- **THEN** otra transacción obtiene la conexión del pool sin esperar
- _Verificación pytest (integración):_ `test_extractor_releases_the_connection_before_the_llm_call`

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

### Requirement: consolidacion-de-alias-determinista-primero

Cada ítem válido MUST resolverse a un cliente en este orden: (1) si su mención normalizada es igual a
un alias existente de la org, ese cliente, sin importar lo que diga el LLM; (2) si no, y trae un
`catalog_client_id` válido, se agrega la mención como alias nuevo de ese cliente; (3) si no, se crea un
cliente nuevo cuyo nombre canónico es la mención tal como aparece. Una carrera por el mismo alias MUST
resolverse sin error y sin duplicar el alias (el segundo escritor relee y usa el existente). No hay
pasada periódica de consolidación en este cambio.

#### Scenario: un alias existente gana sobre la decisión del LLM

- **GIVEN** el alias `lopez hermanos` del cliente C1 y un ítem `mention = "López Hermanos"` con `catalog_client_id = C2` (candidato válido)
- **WHEN** se consolida
- **THEN** el vínculo apunta a C1
- _Verificación pytest (unit):_ `test_existing_alias_wins_over_the_llm_catalog_choice`

#### Scenario: dos extracciones concurrentes con la misma mención nueva crean un solo cliente

- **GIVEN** dos fuentes cuya extracción propone la mención nueva "Ripio" a la vez
- **WHEN** las dos escriben
- **THEN** existe exactamente un alias `ripio` y un cliente, y las dos fuentes quedan vinculadas a él
- _Verificación pytest (integración):_ `test_concurrent_new_mentions_converge_on_one_client`

### Requirement: la-escritura-respeta-la-valla-de-version-y-borrado

La escritura MUST ocurrir en una transacción separada de la lectura que, antes de escribir, bloquea la
fila de la fuente en modo compartido y verifica que siga viva (`deleted_at IS NULL`) y con la **misma
versión** leída al armar la entrada. Si fue borrada o su versión cambió, la extracción MUST NOT escribir
nada (ni vínculos ni estado). Si sigue vigente, MUST reemplazar atómicamente todos los vínculos de esa
fuente y dejar su estado en `done` con esa versión.

#### Scenario: un borrado entre la lectura y la escritura deja cero escrituras

- **GIVEN** una extracción que ya leyó la fuente y espera al LLM
- **WHEN** la fuente se borra antes de la escritura y la extracción termina
- **THEN** no hay vínculos ni fila de estado nuevos o modificados para esa fuente
- _Verificación pytest (integración, mutación obligatoria de la valla):_ `test_extraction_writes_nothing_when_the_source_is_deleted_mid_flight`

#### Scenario: un cambio de versión entre la lectura y la escritura deja cero escrituras

- **GIVEN** una extracción que leyó la versión 3
- **WHEN** una reingesta lleva la fuente a la versión 4 antes de la escritura
- **THEN** la extracción no escribe nada
- _Verificación pytest (integración):_ `test_extraction_writes_nothing_when_the_version_moved`

#### Scenario: una re-extracción reemplaza los vínculos previos

- **GIVEN** una fuente vinculada a C1 y C2 en la versión 3
- **WHEN** una extracción vigente de la versión 4 encuentra solo C1
- **THEN** la fuente queda vinculada solo a C1, con `source_version = 4`, y su estado es `done` en la versión 4
- _Verificación pytest (integración):_ `test_reextraction_replaces_the_source_links`

### Requirement: fallas-de-extraccion-reintentables-y-terminales

Una indisponibilidad del LLM (throttling o timeout) MUST reintentar el job con espera creciente hasta
el máximo de intentos del worker (4); en el último intento el estado MUST quedar `failed` con
`last_error_code = 'llm_unavailable'`. Una respuesta inválida del LLM MUST dejar `failed` con
`llm_response` sin reintentar; esto incluye una respuesta truncada por `max_tokens`, que el adaptador
del LLM reporta como `LLMResponseError` (`llm-generation` §`generate-tool-retorna-dict-del-tool-use-input`)
y que MUST NOT confundirse con un payload vacío válido. Ninguna falla de extracción MUST cambiar el
estado de la fuente ni afectar su ingesta.

#### Scenario: throttling agota los reintentos y queda failed

- **GIVEN** un LLM que lanza `LLMUnavailableError` en cada intento
- **WHEN** el job corre hasta agotar `max_tries`
- **THEN** se ejecutó 4 veces, el estado es `failed` con `llm_unavailable`, y `sources.status` sigue `completed`
- _Verificación pytest (unit):_ `test_extraction_retries_llm_unavailable_then_fails`

#### Scenario: una respuesta inválida falla sin reintento

- **GIVEN** un LLM que lanza `LLMResponseError`
- **WHEN** corre el job
- **THEN** se ejecutó una vez y el estado es `failed` con `llm_response`
- _Verificación pytest (unit):_ `test_extraction_fails_once_on_llm_response_error`

#### Scenario: una respuesta truncada por max_tokens deja failed con llm_response

- **GIVEN** un LLM cuyo adaptador lanza `LLMResponseError` por truncamiento a `max_tokens`
- **WHEN** corre la extracción
- **THEN** el estado es `failed` con `last_error_code = 'llm_response'`, sin reintento y sin vínculos escritos, y la fuente sigue elegible para `--include-failed`
- _Verificación pytest (unit):_ `test_llm_response_error_is_failed_without_a_retry_even_on_the_first_try`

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

### Requirement: la-evidencia-no-sale-del-servidor

`evidence`, `mention` y la ruta relativa de la fuente MUST NOT viajar en ninguna respuesta HTTP, evento
SSE, fila de conversación ni atributo de span. El span `client_extraction.run` MUST llevar solo el
desenlace y la cantidad de ítems aceptados y rechazados, sin tokens (`LLMPort.generate_tool` no
devuelve uso: el backfill informa un costo estimado, no un conteo medido)
(`custom-spans-llm-rag §spans-del-catalogo-del-inventario-y-de-la-descarga`).

#### Scenario: ningún atributo del span de extracción contiene evidencia ni ruta

- **GIVEN** una extracción con evidencia `"BRD López Hermanos"` y ruta `Clientes/Restringido/x.pdf`
- **WHEN** termina con el fixture `span_exporter`
- **THEN** ningún atributo de ningún span contiene esos literales
- _Verificación pytest (unit):_ `test_extraction_span_never_carries_evidence_or_path`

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

### Requirement: solo-el-tema-principal-atribuye-un-documento-a-un-cliente

La llamada forzada al LLM (`record_clients`) MUST exigir en cada ítem un campo `role` con valores
`main_subject | mention`, y el prompt MUST explicar la distinción con los ejemplos de la decisión de
producto. El prompt MUST instruir al modelo a informar **solo** los clientes que son el tema principal
del documento y a **omitir** los que apenas se nombran al pasar (una reunión de estado, un reporte o una
planilla que enumera empresas no lista ninguna); si ningún cliente es el tema principal, MUST pedir una
lista vacía. Solo un ítem con `role` exactamente igual a `main_subject` MUST poder atribuir el
documento a un cliente. Un ítem con `role = mention`, sin `role` o con cualquier otro valor MUST
descartarse (falla cerrada) en la guarda determinística, **antes** de la consolidación de alias: no
crea cliente, no crea alias y no crea vínculo. Los ítems descartados por rol cuentan como rechazados en
el span.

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
- **THEN** el ítem del esquema declara `role` con `enum = ["main_subject", "mention"]` como requerido, y el prompt explica la distinción con los ejemplos de la decisión de producto: propuesta, BRD o contrato del cliente como `main_subject`; reunión de estado, reporte o planilla que enumera empresas como mención; propuesta conjunta como único caso de varios temas principales; ante la duda, no es tema principal
- _Verificación pytest (unit):_ `test_the_tool_schema_requires_a_main_subject_or_mention_role`

#### Scenario: un documento que nombra a muchos clientes no pide listarlos

- **GIVEN** cualquier extracción, en particular la de una reunión de estado que nombra a 25 clientes del catálogo
- **WHEN** se llama al LLM
- **THEN** el prompt instruye informar solo los clientes que son el tema principal, no listar los que apenas se nombran al pasar, y devolver una lista vacía si ninguno lo es; la descripción de la herramienta dice que registra los clientes que son el tema principal (posiblemente ninguno); el `role` sigue siendo requerido
- _Verificación pytest (unit, mutación: revertir la instrucción de omitir las menciones):_ `test_the_prompt_asks_for_main_subjects_only_and_omits_mentions`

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
