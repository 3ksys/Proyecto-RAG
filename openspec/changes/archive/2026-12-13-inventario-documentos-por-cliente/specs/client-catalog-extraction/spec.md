# Delta: client-catalog-extraction (capability nueva)

> **Change:** `inventario-documentos-por-cliente` (OpenProject Tekiio #55909, relacionado #55910).
> Carril **Grande** (migración + RLS). Trazabilidad PRD: §4.2 paso 8 (índice de fuentes), §5.2.
> Diseño: `design.md` D5–D12. Las decisiones de producto 2 (qué es un cliente) y 6 (umbral de
> precisión) son normativas y no se reabren.

## Purpose

Atribuir a cada fuente ingerida los **clientes de Tekiio** a los que pertenece, con evidencia
verificable, y mantener un catálogo derivado de clientes con sus alias. No existe lista maestra: los
clientes se infieren de la documentación. El catálogo alimenta `client-document-inventory`.

**Cliente** (decisión 2): solo empresas externas que son clientes de Tekiio. Tekiio, Oracle/NetSuite,
Mobeats y los proveedores MUST NOT figurar como cliente.

## ADDED Requirements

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
- _Verificación pytest (integración):_ `test_client_catalog_migration_is_additive_and_reversible` — **a crear**

#### Scenario: un alias normalizado repetido en la misma org es rechazado

- **GIVEN** un alias con `alias_normalized = "lopez hermanos"` en `org-1`
- **WHEN** se inserta otro alias con el mismo valor normalizado en `org-1`, y otro en `org-2`
- **THEN** el primero viola la unicidad y el segundo se acepta
- _Verificación pytest (integración):_ `test_client_alias_normalized_is_unique_per_org` — **a crear**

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
- _Verificación pytest (unit):_ `test_extract_source_clients_is_a_noop_when_disabled` — **a crear**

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
- _Verificación pytest (unit):_ `test_extractor_input_takes_the_first_four_live_chunks_capped` — **a crear**

#### Scenario: el catálogo enviado se limita a candidatos presentes en la entrada

- **GIVEN** un catálogo de 200 clientes, 60 de ellos con un alias presente en la entrada
- **WHEN** se arma la lista de candidatos
- **THEN** la lista tiene exactamente 50 clientes, todos con un alias presente en la entrada
- _Verificación pytest (unit):_ `test_extractor_candidates_are_bounded_to_present_aliases` — **a crear**

#### Scenario: ninguna conexión del pool queda tomada durante la llamada al LLM

- **GIVEN** un pool de tamaño 1 y un LLM falso que espera un evento
- **WHEN** el extractor está esperando al LLM
- **THEN** otra transacción obtiene la conexión del pool sin esperar
- _Verificación pytest (integración):_ `test_extractor_releases_the_connection_before_the_llm_call` — **a crear**

### Requirement: la-guarda-de-atribucion-solo-puede-quitar

Cada ítem devuelto por el LLM (`mention`, `evidence`, `location`, `catalog_client_id` opcional) MUST
pasar una guarda **determinística** antes de escribirse; el LLM puede quitar clientes, nunca agregar
uno sin evidencia. Un ítem MUST rechazarse si:

1. su `evidence` normalizada no está contenida en la entrada normalizada;
2. su `mention` normalizada no está contenida en su `evidence` normalizada;
3. su `mention` normalizada está en la denylist (`tekiio`, `oracle`, `netsuite`, `oracle netsuite`,
   `mobeats`) o parece un placeholder (contiene `[`, `<`, `{`, `xxx`, o es igual a `cliente`).

Un `catalog_client_id` que no estaba entre los candidatos enviados MUST ignorarse (el ítem sigue como
mención sin id). Si no queda ningún ítem válido, la extracción MUST terminar en `done` con **cero**
vínculos. La normalización es `client-document-inventory §normalizacion-determinista-de-nombres-de-cliente`.

#### Scenario: una evidencia que no está en la entrada se rechaza

- **GIVEN** una entrada sin el texto "Acme Corp" y un ítem con `evidence = "contrato con Acme Corp"`
- **WHEN** pasa la guarda
- **THEN** el ítem se rechaza y no se escribe ningún vínculo
- _Verificación pytest (unit, mutación obligatoria: saltear el chequeo 1):_ `test_attribution_guard_rejects_evidence_absent_from_input` — **a crear**

#### Scenario: una mención que no está en su evidencia se rechaza

- **GIVEN** un ítem con `mention = "Ripio"` y `evidence = "BRD de López Hermanos"` (presente en la entrada)
- **WHEN** pasa la guarda
- **THEN** el ítem se rechaza
- _Verificación pytest (unit, mutación obligatoria: saltear el chequeo 2):_ `test_attribution_guard_rejects_mention_absent_from_evidence` — **a crear**

#### Scenario: Tekiio, Oracle/NetSuite y placeholders nunca son clientes

- **GIVEN** ítems con menciones `Tekiio`, `Oracle NetSuite`, `NetSuite`, `Mobeats`, `[Cliente]`, `<cliente>`, `XXX S.A.` y `cliente`, todos con evidencia presente
- **WHEN** pasan la guarda
- **THEN** los ocho se rechazan y la extracción termina en `done` con cero vínculos
- _Verificación pytest (unit, `parametrize`):_ `test_attribution_guard_rejects_denylisted_and_placeholder_mentions` — **a crear**

#### Scenario: un id de catálogo fuera de los candidatos se ignora

- **GIVEN** un ítem válido con `catalog_client_id` de un cliente no enviado como candidato
- **WHEN** pasa la guarda y la consolidación
- **THEN** el ítem no se asigna a ese cliente: se resuelve como si no trajera id
- _Verificación pytest (unit):_ `test_attribution_guard_ignores_a_catalog_id_outside_the_candidates` — **a crear**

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
- _Verificación pytest (unit):_ `test_existing_alias_wins_over_the_llm_catalog_choice` — **a crear**

#### Scenario: dos extracciones concurrentes con la misma mención nueva crean un solo cliente

- **GIVEN** dos fuentes cuya extracción propone la mención nueva "Ripio" a la vez
- **WHEN** las dos escriben
- **THEN** existe exactamente un alias `ripio` y un cliente, y las dos fuentes quedan vinculadas a él
- _Verificación pytest (integración):_ `test_concurrent_new_mentions_converge_on_one_client` — **a crear**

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
- _Verificación pytest (integración, mutación obligatoria de la valla):_ `test_extraction_writes_nothing_when_the_source_is_deleted_mid_flight` — **a crear**

#### Scenario: un cambio de versión entre la lectura y la escritura deja cero escrituras

- **GIVEN** una extracción que leyó la versión 3
- **WHEN** una reingesta lleva la fuente a la versión 4 antes de la escritura
- **THEN** la extracción no escribe nada
- _Verificación pytest (integración):_ `test_extraction_writes_nothing_when_the_version_moved` — **a crear**

#### Scenario: una re-extracción reemplaza los vínculos previos

- **GIVEN** una fuente vinculada a C1 y C2 en la versión 3
- **WHEN** una extracción vigente de la versión 4 encuentra solo C1
- **THEN** la fuente queda vinculada solo a C1, con `source_version = 4`, y su estado es `done` en la versión 4
- _Verificación pytest (integración):_ `test_reextraction_replaces_the_source_links` — **a crear**

### Requirement: fallas-de-extraccion-reintentables-y-terminales

Una indisponibilidad del LLM (throttling o timeout) MUST reintentar el job con espera creciente hasta
el máximo de intentos del worker (4); en el último intento el estado MUST quedar `failed` con
`last_error_code = 'llm_unavailable'`. Una respuesta inválida del LLM MUST dejar `failed` con
`llm_response` sin reintentar. Ninguna falla de extracción MUST cambiar el estado de la fuente ni
afectar su ingesta.

#### Scenario: throttling agota los reintentos y queda failed

- **GIVEN** un LLM que lanza `LLMUnavailableError` en cada intento
- **WHEN** el job corre hasta agotar `max_tries`
- **THEN** se ejecutó 4 veces, el estado es `failed` con `llm_unavailable`, y `sources.status` sigue `completed`
- _Verificación pytest (unit):_ `test_extraction_retries_llm_unavailable_then_fails` — **a crear**

#### Scenario: una respuesta inválida falla sin reintento

- **GIVEN** un LLM que lanza `LLMResponseError`
- **WHEN** corre el job
- **THEN** se ejecutó una vez y el estado es `failed` con `llm_response`
- _Verificación pytest (unit):_ `test_extraction_fails_once_on_llm_response_error` — **a crear**

### Requirement: backfill-reanudable-sin-reembedding

MUST existir un comando de operador
(`python -m mobeats_kb.infrastructure.ops.backfill_client_catalog --org-id <uuid> [--collection-id]
[--limit] [--max-rpm 20] [--include-failed] [--dry-run]`) que ejecuta en su propio proceso el **mismo**
caso de uso que el job, con el rol de app y el GUC de la org por transacción. MUST elegir solo fuentes
vivas sin estado `done` en su versión vigente (y las `failed` solo con `--include-failed`), de modo que
re-ejecutarlo sea idempotente y reanudable. MUST NOT re-embeber ni re-indexar nada. MUST respetar
`--max-rpm` y retroceder ante indisponibilidad del LLM. `--dry-run` MUST NOT escribir nada. MUST
registrar el costo estimado de las llamadas.

#### Scenario: una segunda corrida no reprocesa lo hecho

- **GIVEN** un backfill completo sobre 5 fuentes
- **WHEN** se corre otra vez con los mismos argumentos
- **THEN** el LLM no se llama y no hay escrituras
- _Verificación pytest (integración):_ `test_backfill_is_idempotent_and_resumable` — **a crear**

#### Scenario: el backfill no toca chunks, embeddings ni el índice

- **GIVEN** un backfill sobre fuentes ya ingeridas
- **WHEN** termina
- **THEN** no se llamó al `EmbeddingPort` ni al `SearchPort`, y ninguna fila de `chunks` cambió
- _Verificación pytest (integración):_ `test_backfill_never_reembeds_or_reindexes` — **a crear**

#### Scenario: dry-run no escribe

- **GIVEN** fuentes pendientes
- **WHEN** se corre con `--dry-run`
- **THEN** ninguna de las cuatro tablas cambia
- _Verificación pytest (unit):_ `test_backfill_dry_run_writes_nothing` — **a crear**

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
- _Verificación pytest (unit):_ `test_extraction_span_never_carries_evidence_or_path` — **a crear**

### Requirement: medicion-de-precision-antes-de-cerrar

MUST existir una herramienta de operador (`ops/client_attribution_sample --org-id --n 100 --seed`) que
exporta una muestra aleatoria reproducible de vínculos (documento, ruta, mención, evidencia, canónico)
para etiquetado humano y calcula la precisión y su intervalo de Wilson 95% a partir de las etiquetas.
**Criterio de cierre (decisión 6):** estimación puntual de precisión **≥ 0,90** sobre una muestra de
**100** vínculos, reportando el intervalo, ligada al `extractor_version` medido. Incorrecto = Tekiio,
proveedor, placeholder o documento ajeno al cliente.

#### Scenario: misma semilla, misma muestra

- **GIVEN** un catálogo fijo
- **WHEN** se exporta dos veces con `--seed 7 --n 100`
- **THEN** las dos exportaciones son idénticas
- _Verificación pytest (unit):_ `test_attribution_sample_is_reproducible_by_seed` — **a crear**

#### Scenario: el cálculo de precisión reporta el intervalo de Wilson

- **GIVEN** 90 etiquetas correctas sobre 100
- **WHEN** se calcula
- **THEN** precisión = 0,90 e intervalo ≈ [0,83; 0,94], y el reporte nombra el `extractor_version`
- _Verificación pytest (unit):_ `test_attribution_precision_reports_wilson_interval` — **a crear**
