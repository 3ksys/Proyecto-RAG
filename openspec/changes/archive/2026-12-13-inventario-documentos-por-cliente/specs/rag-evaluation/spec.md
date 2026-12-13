# Delta: rag-evaluation

> **Change:** `inventario-documentos-por-cliente`. T1 suma al use case el reader del inventario y el
> tunable `inventory_enabled`; la paridad de composición exige que la herramienta los reciba igual.
> El reader solo lee, así que la prohibición de escribir no cambia.

## MODIFIED Requirements

### Requirement: el-runner-compone-el-use-case-igual-que-t1-y-no-persiste

Cada turno MUST ejecutarse con `QueryKnowledgeUseCase.stream(...)` compuesto como lo compone T1 en
`api/query_turn.py` (`_retrieve_and_generate`), **sin modificar `query_turn.py`**: sesión y
transacción propias → `set_tenant_guc(conn, Claims(org_id=--org-id, sub="eval-runner"))` ANTES de
cualquier SQL → `PgVectorRetrievalAdapter(conn)`, `PostgresSourceFormatReader(conn)` y el reader del
inventario de clientes sobre esa conexión → use case con `embedding`, `search`, `llm` y `fast_llm` de
las mismas factories que usa la API, `aggregate_guard_enabled` de settings e `inventory_enabled` del
`QueryTuning` resuelto. El constructor MUST recibir **el mismo conjunto de kwargs, con valores del
mismo tipo y los mismos valores derivados de settings y del tuning** que en T1. Los tunables MUST
resolverse una vez por ejecución con `QueryTuningPort.for_org(org_id)`.

La herramienta MUST NOT persistir nada: ni conversaciones ni turnos (no hay T0 ni T2) ni ninguna otra
fila. Sus únicas sentencias MUST ser los `set_config` del GUC y lecturas.

(Previously, `inventario-documentos-por-cliente`: la composición no incluía el reader del inventario
ni `inventory_enabled`.)

#### Scenario: la construcción del use case no deriva de la de T1

- **GIVEN** un espía sobre `QueryKnowledgeUseCase.__init__`
- **WHEN** se ejecuta un turno de T1 (con dependencias falsas) y un turno de la herramienta
- **THEN** los dos registran los mismos nombres de kwargs, los mismos tipos por kwarg y los mismos
  `aggregate_guard_enabled` e `inventory_enabled`
- _Verificación pytest (unit):_ `test_evaluate_answers_builds_the_use_case_like_the_query_turn` — test EXISTENTE, **cuerpo modificado** (compara también `inventory_enabled`)

#### Scenario: el GUC se arma antes del retrieval, con el sujeto sintético

- **GIVEN** espías de `set_tenant_guc` y de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** corre un turno
- **THEN** `set_tenant_guc` se llamó antes, con `org_id` del argumento y `sub == "eval-runner"`
- _Verificación pytest (unit):_ `test_evaluate_answers_arms_the_tenant_guc_before_retrieval`

#### Scenario: nunca escribe en la base

- **GIVEN** un registrador de las sentencias ejecutadas en la conexión
- **WHEN** corre un dataset de dos casos multi-turno
- **THEN** no hay ningún `INSERT`, `UPDATE` ni `DELETE`, y no se instanció el repositorio de conversación
- _Verificación pytest (unit):_ `test_evaluate_answers_never_writes_to_the_database`
