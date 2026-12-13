# Delta: query-answering

> **Change:** `inventario-documentos-por-cliente`. El camino `client_inventory` no genera texto
> incremental (como `aggregate_decline`), su kill switch es un tunable del turno (diseño D3) y su
> reader corre sobre la conexión de T1 con el GUC ya armado. El contrato de `QueryResponse` no cambia
> (diseño D13: markdown en `answer`).

## MODIFIED Requirements

### Requirement: el-use-case-expone-un-stream-de-eventos-del-turno

`QueryKnowledgeUseCase.stream(...)` MUST ser un iterador asíncrono que produce, en orden:
`Sources(sources)` a lo sumo una vez y sólo en el camino del generador, cero o más `Delta(text)`, y
exactamente un `Completed(state)` final con el mismo estado que devolvería `execute`. Los caminos
`aggregate_decline`, `client_inventory` y validator MUST producir sólo `Completed`. Una excepción del
pipeline MUST propagarse con su clase (no envuelta en un evento). El use case MUST seguir sin importar
`mobeats_kb.infrastructure`.

(Previously, `inventario-documentos-por-cliente`: no existía el camino `client_inventory`.)

#### Scenario: el camino del generador produce Sources, Deltas y Completed

- **GIVEN** un LLM falso que emite dos deltas
- **WHEN** se consume `uc.stream(...)`
- **THEN** los tipos son `Sources, Delta, Delta, Completed` y la concatenación de deltas es el `answer` del estado final
- _Verificación pytest (unit):_ `test_use_case_stream_yields_sources_then_deltas_then_completed`

#### Scenario: un rechazo por agregación produce sólo Completed

- **GIVEN** un grafo que resuelve por `aggregate_decline`
- **WHEN** se consume `uc.stream(...)`
- **THEN** el único evento es `Completed` con `sources == []` y `confidence is None`
- _Verificación pytest (unit):_ `test_use_case_stream_aggregate_decline_yields_only_completed`

#### Scenario: un inventario produce sólo Completed

- **GIVEN** un grafo que resuelve por `client_inventory`
- **WHEN** se consume `uc.stream(...)`
- **THEN** el único evento es `Completed` con `sources == []`, `confidence is None` y sin `usage`
- _Verificación pytest (unit):_ `test_use_case_stream_client_inventory_yields_only_completed` — **a crear**

---

### Requirement: los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto

`history_turns` (0..10, default 3), `history_answer_max_chars` (200..8000, default 2000),
`streaming_enabled` (default `true`), `heartbeat_interval_s` (5..20, default 15),
`turn_max_duration_s` (30..120, default 120; el máximo es el default por decisión del usuario, porque
dimensiona el presupuesto de apagado) e `inventory_enabled` (default `true`; env
`INVENTORY_INTENT_ENABLED`, expuesto en el ConfigMap del chart) MUST obtenerse de un único puerto
asíncrono indexado por organización (`QueryTuningPort.for_org(org_id)`), resolverse **una vez por
request** en el handler y pasarse como valor. `turn_max_duration_s` es el techo del turno en los
**dos** transportes (`/query` y `/query/stream`): el nombre es neutro porque el techo no es del
streaming (`TURN_MAX_DURATION_S` / `turnMaxDurationS` en el chart). El tope de su rango dimensiona el
presupuesto de apagado del pod (`query-streaming §una-desconexion-del-cliente-no-pierde-el-turno`):
subirlo obliga a redimensionar ese presupuesto. Ningún nodo del grafo ni adaptador MUST leer settings por su cuenta. Un
valor fuera de rango MUST rechazarse al construir la configuración, no recortarse en silencio.
La implementación inicial MAY leer variables de entorno. `inventory_enabled` MUST llegar a
`build_graph` como valor; `ValidateTestCaseUseCase` MUST pasar `False` sin consultar el puerto.

(Previously, `inventario-documentos-por-cliente`: el puerto no exponía `inventory_enabled`.)

#### Scenario: un valor fuera de rango falla al construir

- **GIVEN** `history_turns = 11`, `heartbeat_interval_s = 30` o `turn_max_duration_s = 121`
- **WHEN** se construye la configuración del turno
- **THEN** lanza un error de validación
- _Verificación pytest (unit):_ `test_query_tuning_rejects_out_of_range_values`; en el arranque, `test_settings_cap_the_turn_ceiling_at_120_seconds` (121 rechaza, 120 acepta)

#### Scenario: el techo del turno tiene un nombre neutro de transporte

- **GIVEN** `QueryTuning`, `Settings`, el ConfigMap y los perfiles del chart
- **WHEN** se enumeran sus claves
- **THEN** el techo se llama `turn_max_duration_s` / `TURN_MAX_DURATION_S` / `turnMaxDurationS` (120 en los dos perfiles), y ninguno conserva el nombre `stream_max_duration_s`
- _Verificación pytest (unit):_ `test_the_turn_ceiling_has_a_transport_neutral_name`

#### Scenario: el puerto se consulta una vez por request

- **GIVEN** un `QueryTuningPort` espiado
- **WHEN** corre una repregunta por `/query/stream`
- **THEN** `for_org` se llamó exactamente una vez, con el `org_id` de los claims
- _Verificación pytest (integración):_ `test_query_tuning_is_resolved_once_per_request_from_claims_org`

#### Scenario: inventory_enabled tiene default verdadero y se lee del entorno

- **GIVEN** el entorno sin `INVENTORY_INTENT_ENABLED`, y luego con `INVENTORY_INTENT_ENABLED=false`
- **WHEN** se resuelve `QueryTuning`
- **THEN** `inventory_enabled` es `True` y luego `False`
- _Verificación pytest (unit):_ `test_query_tuning_inventory_enabled_defaults_true_and_reads_env` — **a crear**

#### Scenario: validate_test_case nunca habilita el inventario

- **GIVEN** un `build_graph` espiado
- **WHEN** corre `ValidateTestCaseUseCase`
- **THEN** `build_graph` recibió `inventory_enabled=False`
- _Verificación pytest (unit):_ `test_validate_test_case_builds_the_graph_without_inventory` — **a crear**

## ADDED Requirements

### Requirement: el-reader-del-inventario-corre-sobre-la-conexion-de-t1

El composition root de T1 (`api/query_turn.py`) MUST construir el `ClientInventoryReaderPort` sobre la
**misma** conexión de T1, **después** de `set_tenant_guc`, igual que los adaptadores de retrieval. El
reader MUST NOT abrir otra conexión ni otra transacción, y MUST NOT ejecutar escrituras.

#### Scenario: el GUC se arma antes de la primera consulta del inventario

- **GIVEN** espías de `set_tenant_guc` y del reader de inventario
- **WHEN** corre un turno clasificado `inventory`
- **THEN** `set_tenant_guc` se llamó antes que el reader, sobre la misma conexión
- _Verificación pytest (unit):_ `test_inventory_reader_runs_on_the_t1_connection_after_the_guc` — **a crear**

### Requirement: inventory-response-has-a-distinct-shape

Cuando el grafo resuelve por `client_inventory`, `QueryKnowledgeUseCase.execute` MUST retornar el
`answer` determinístico, `sources: []`, `confidence: None` y sin `usage`. Como en el rechazo por
agregación, `confidence: None` mantiene la respuesta distinguible del caso sin hits (`0.0`), que es
el que dispara el aviso "Sin contexto de fuentes" en el frontend.

#### Scenario: execute retorna la forma del inventario

- **GIVEN** un grafo falso que resuelve por `client_inventory`
- **WHEN** `await uc.execute(...)`
- **THEN** el resultado tiene `sources == []`, `confidence is None`, ninguna clave `usage` con valor, y `answer` es el del nodo
- _Verificación pytest (unit):_ `test_execute_returns_the_inventory_shape` — **a crear**
