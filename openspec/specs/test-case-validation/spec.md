# Spec: test-case-validation

> **Capability:** `test-case-validation`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/test-case-validation/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de reconciliacion: desajuste tipo `test_case` (str -> dict)` (antes de los requirements); `Nota de testing (Strict TDD)` (antes de los requirements)

> Esta tabla registra el estado al cierre de su ciclo (`bloque-5-rag-engine`). El contrato vigente vive en los requirements de abajo; donde difieran, manda el requirement.

| Campo | Valor |
|-------|-------|
| Capability | `test-case-validation` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.6 + B5.8 |
| Trazabilidad proposal | §What Changes §5 "Grafo LangGraph + nodo validator + use cases (B5.6 + ensamblado)"; §What Changes §6 "Cableado de endpoints + composition root (B5.8)"; §Riesgos R5 (desajuste `test_case: str` vs `dict`; falta `EmbeddingPort`), R6 (suggestions/confidence ausentes en `ValidateResponse`) |
| Decisiones resueltas | D-validate (`ValidateTestCaseUseCase.execute(test_case: dict)` + `EmbeddingPort`/`RetrievalPort` en el constructor); D-grafo (nodo `validator` dentro de `build_graph`, depende solo de ports inyectados, composicion en `api/routers/validate.py`); D-scope (B5 incluye `/validate/test-case`); D-retrieval (RetrievalPort — nuevo, puro de lectura; ChunkRepositoryPort queda puro de escritura); D-llm (ClaudeAdapter via LLMPort — tool_use `validate(is_valid, issues)`) |
| ADR relacionados | ADR-026 (LLMPort/Claude); ADR-027 (RetrievalPort/pgvector cosine); ADR-030 (grafo LangGraph) — se escriben en el apply |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/use_cases/validate_test_case.py` (fix — reemplazo del stub); `apps/backend/src/mobeats_kb/rag/nodes/validator.py` (nuevo); `apps/backend/src/mobeats_kb/api/routers/validate.py` (fix — composition root real); `apps/backend/src/mobeats_kb/api/schemas/validate.py` (aditivo: `suggestions: list \| None`, `confidence: float \| None`); `apps/backend/tests/unit/use_cases/test_validate_test_case_use_case.py` (nuevo); `apps/backend/tests/unit/rag/nodes/test_validator_node.py` (nuevo); `apps/backend/tests/integration/api/test_validate_endpoint.py` (nuevo) |
| Depende de | B5.1 (`ClaudeAdapter` + `LLMPort.generate_tool`); B5.3 (`RetrievalPort` + `PgVectorRetrievalAdapter`); B5.5 (`build_graph` + `RAGState` + nodo retriever/reranker); B2 (RBAC `require(Action.WRITE)`, `set_tenant_guc`, RS256 JWT); B3 (`ValidateRequest`/`ValidateResponse` schemas base, endpoint stub) |
| Habilita | B5.10 (evaluacion offline: `mobeats_kb.infrastructure.ops.evaluate_answers` cubre hoy el camino de query, no el validator); B6 (frontend consume `/validate/test-case` con contrato real) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/use_cases/test_validate_test_case_use_case.py apps/backend/tests/unit/rag/nodes/test_validator_node.py -v --tb=short` (unit: ports mockeados con `AsyncMock`); `uv run pytest apps/backend/tests/integration/api/test_validate_endpoint.py -v --tb=short` (integration: testcontainer Postgres+pgvector + OpenSearch + ClaudeAdapter fake) |

---

## Nota de reconciliacion: desajuste tipo `test_case` (str -> dict)

El stub actual `ValidateTestCaseUseCase.execute(test_case: str)` contradice:
- `ValidateRequest.test_case: dict[str, Any]` (schema de B3, ya en disco — fuente de la verdad del contrato HTTP).
- La decision D-validate del design: `execute(test_case: dict, project_id, org_id)`.

El stub ademas NO recibe `EmbeddingPort` ni `RetrievalPort` en su constructor (recibe solo `LLMPort` + `SearchPort`), lo que lo hace incapaz de embebeer ni recuperar chunks.

**Esta spec formaliza el fix como requisito funcional.** En el apply, el stub se reemplaza en su totalidad. El contrato del router (`ValidateResponse`) se extiende aditivamente con `suggestions: list[str] | None` y `confidence: float | None` (el design lo recomienda como "aditivo — decidir en la spec").

---

## Nota de testing (Strict TDD)

Esta capability tiene dos capas de tests:

**Unit (sin I/O real):**
- `ValidateTestCaseUseCase`: ports (`LLMPort`, `EmbeddingPort`, `RetrievalPort`, `SearchPort`) reemplazados por `AsyncMock`. Se verifica la orquestacion (llamadas al grafo, mapeo de resultado) y los contratos de tipo.
- Nodo `validator`: `LLMPort.generate_tool` mockeado para retornar el dict de tool_use `{is_valid, issues}`. Se verifica que el estado RAG se actualiza correctamente.
- Tests DEBEN existir y fallar (RED) antes de que exista el use case real. La implementacion los hace pasar (GREEN).

**Integration (testcontainers):**
- Postgres+pgvector con RLS activo; OpenSearch; `ClaudeAdapter` fake (mock HTTP o fixture que retorna respuesta fija).
- `POST /validate/test-case` completo: JWT firmado RS256 -> RBAC -> `set_tenant_guc` -> grafo -> respuesta real.
- Test de aislamiento RLS: org A no puede ver chunks de org B en la validacion.

**Gate:**
- `uv run pytest` exit 0.
- `uv run lint-imports` exit 0: `rag/nodes/validator.py` NO importa `infrastructure`; `anthropic` NO aparece en `rag/` ni en `application/`.

Runner unit: `uv run pytest apps/backend/tests/unit/use_cases/test_validate_test_case_use_case.py apps/backend/tests/unit/rag/nodes/test_validator_node.py -v --tb=short`

Runner integration: `uv run pytest apps/backend/tests/integration/api/test_validate_endpoint.py -v --tb=short`

---

## Requirements

---

### Requirement: validate-use-case-signature-fix

`ValidateTestCaseUseCase` MUST recibir `EmbeddingPort`, `RetrievalPort`, `SearchPort` y
`LLMPort` en su constructor. El metodo `execute` MUST aceptar `test_case: dict[str, Any]`
(NOT `str`). El use case MUST construir el `RAGState` inicial y delegar al grafo
compilado via `graph.ainvoke`. MUST retornar un `dict` con al menos las claves
`is_valid: bool | None`, `issues: list[str]`, `suggestions: list[str] | None`,
`confidence: float | None`. MUST NOT importar `infrastructure` ni `anthropic` directamente
(solo ports).

#### Scenario: constructor acepta los cuatro ports requeridos

- **GIVEN** la clase `ValidateTestCaseUseCase` importada de `application/use_cases/validate_test_case.py`
- **WHEN** se instancia con `llm=AsyncMock(LLMPort)`, `embedding=AsyncMock(EmbeddingPort)`, `retrieval=AsyncMock(RetrievalPort)`, `search=AsyncMock(SearchPort)`
- **THEN** la instancia se crea sin excepcion
- **AND** los cuatro atributos privados estan presentes en la instancia
- _Verificacion pytest:_ `test_validate_use_case_constructor_accepts_four_ports`

#### Scenario: execute recibe test_case como dict (no str)

- **GIVEN** `ValidateTestCaseUseCase` instanciado con ports `AsyncMock`
- **AND** el grafo mockeado retorna `{"is_valid": True, "issues": [], "suggestions": None, "confidence": 0.9}`
- **WHEN** `await uc.execute(test_case={"title": "login test", "steps": ["open app"]}, project_id="proj-1", org_id="org-1")`
- **THEN** no lanza `TypeError` ni `ValidationError`
- **AND** el resultado contiene `is_valid == True`
- _Verificacion pytest:_ `test_validate_use_case_execute_accepts_dict_test_case`

#### Scenario: execute rechaza test_case str (regresion — el tipo viejo era incorrecto)

- **GIVEN** `ValidateTestCaseUseCase` instanciado con ports `AsyncMock`
- **WHEN** se intenta llamar `await uc.execute(test_case="texto plano", project_id="p", org_id="o")`
- **THEN** lanza `TypeError` (o el llamador recibe un error de tipo antes de la llamada)
- _Verificacion pytest:_ `test_validate_use_case_execute_rejects_str_test_case`

#### Scenario: el use case no importa infrastructure ni anthropic

- **GIVEN** el modulo `mobeats_kb.application.use_cases.validate_test_case`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0; el modulo NO importa ningun simbolo de `mobeats_kb.infrastructure` ni del paquete `anthropic`
- _Verificacion:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports` (job de `.gitlab/ci/lint.yml` y `task backend:lint`), contratos
  *Only adapters touch infrastructure SDKs* (prohíbe `mobeats_kb.infrastructure`) y *Domain/application/ports/rag are pure (no external SDKs)*
  (prohíbe `anthropic`) (`apps/backend/pyproject.toml`, `[tool.importlinter]`); los dos incluyen `mobeats_kb.application` en `source_modules`. Antes citaba `test_lint_imports_validate_use_case_no_infrastructure`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: validate-use-case-mapea-resultado-del-grafo

`execute` MUST extraer del estado final del grafo (`RAGState`) los campos `is_valid`,
`issues`, `suggestions`, `confidence` y retornarlos como `dict`. Si `is_valid` no esta
presente en el estado (nodo no ejecutado o error parcial), MUST retornar `is_valid=None`.
Si `confidence` no esta en el estado, MUST retornar `confidence=None`. MUST NOT lanzar
`KeyError` crudo si algun campo opcional falta en el estado.

#### Scenario: resultado con todos los campos presentes se mapea correctamente

- **GIVEN** un grafo fake que en `ainvoke` retorna `{"is_valid": False, "issues": ["Missing precondition"], "suggestions": ["Add setup step"], "confidence": 0.75}`
- **WHEN** `await uc.execute(test_case={"title": "t"}, project_id="p", org_id="o")`
- **THEN** el dict retornado tiene `is_valid == False`, `issues == ["Missing precondition"]`, `suggestions == ["Add setup step"]`, `confidence == 0.75`
- _Verificacion pytest:_ `test_validate_use_case_maps_full_graph_result`

#### Scenario: resultado sin confidence retorna confidence=None

- **GIVEN** un grafo fake que retorna `{"is_valid": True, "issues": []}` (sin `confidence` ni `suggestions`)
- **WHEN** `await uc.execute(test_case={"title": "t"}, project_id="p", org_id="o")`
- **THEN** el dict retornado tiene `confidence == None` y `suggestions == None`
- **AND** no lanza `KeyError`
- _Verificacion pytest:_ `test_validate_use_case_returns_none_confidence_when_missing`

---

### Requirement: validator-node-invoca-llm-tool-use

El nodo `validator` en `rag/nodes/validator.py` MUST invocar `LLMPort.generate_tool` con
un tool `validate` que tenga parametros `is_valid: bool` e `issues: list[str]`. El nodo
MUST retornar una actualizacion parcial del estado con `is_valid` e `issues`. El sistema
SHOULD incluir `suggestions: list[str]` en el tool schema como campo opcional (MAY ser
`None` si el LLM no lo provee). El nodo MUST NOT importar `infrastructure` ni `anthropic`.

El prompt del validador MUST incluir los chunks recuperados (de `state["reranked_chunks"]`)
como contexto de specs de referencia. El test_case a validar MUST tomarse de
`state["test_case"]` (campo nuevo en `RAGState`).

#### Scenario: nodo validator extrae is_valid e issues del tool_use response

- **GIVEN** `make_validator(llm=AsyncMock(LLMPort), embedding=AsyncMock(EmbeddingPort), retrieval=AsyncMock(RetrievalPort), search=AsyncMock(SearchPort))`
- **AND** `llm.generate_tool` configurado para retornar `{"is_valid": True, "issues": [], "suggestions": ["Consider edge case X"]}`
- **AND** state con `test_case={"title": "login"}`, `reranked_chunks=[...]`, `project_id="p"`, `org_id="o"`
- **WHEN** se invoca el nodo con ese state
- **THEN** la actualizacion retornada contiene `{"is_valid": True, "issues": [], "suggestions": ["Consider edge case X"]}`
- _Verificacion pytest:_ `test_validator_node_extracts_is_valid_and_issues`

#### Scenario: nodo validator invoca generate_tool con tool schema correcto

- **GIVEN** `make_validator(llm=mock_llm, ...)` y un state valido
- **WHEN** se invoca el nodo
- **THEN** `mock_llm.generate_tool` es llamado exactamente una vez
- **AND** el argumento `tools` incluye un tool con `name == "validate"` y propiedades `is_valid` e `issues`
- _Verificacion pytest:_ `test_validator_node_calls_generate_tool_with_validate_schema`

#### Scenario: nodo validator no importa infrastructure

- **GIVEN** el modulo `mobeats_kb.rag.nodes.validator`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0; el modulo NO importa ningun simbolo de `mobeats_kb.infrastructure`
- _Verificacion:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports` (job de `.gitlab/ci/lint.yml` y `task backend:lint`), contrato
  *Only adapters touch infrastructure SDKs* (`apps/backend/pyproject.toml`, `[tool.importlinter]`): `mobeats_kb.rag` está en `source_modules`. Antes citaba `test_lint_imports_validator_node_no_infrastructure`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: validate-rag-state-incluye-test-case

`RAGState` (en `rag/state.py`) MUST incluir el campo `test_case: dict | None` (total=False,
por lo tanto opcional). El nodo `retriever` y el nodo `reranker` MUST funcionar sin
cambios cuando `intent == "validate"` (ya los atraviesa el flujo, segun el grafo de §6
del design). El nodo `validator` MUST leer `state["test_case"]` para construir el prompt.

#### Scenario: RAGState acepta el campo test_case

- **GIVEN** la clase `RAGState` de `rag/state.py`
- **WHEN** se construye `state: RAGState = {"question": "validate", "test_case": {"title": "test"}, "collection_ids": ("p",), "org_id": "o", "top_k": 5}`
- **THEN** mypy/pyright no reporta error de tipo en ese dict
- **AND** `state["test_case"]["title"] == "test"`
- _Verificacion (typecheck, NO pytest):_ **el verificador es `uv run mypy src`** (job de
  `.gitlab/ci/lint.yml`). `RAGState` declara `test_case: dict[str, Any]` (`rag/state.py`, `total=False`)
  y `rag/nodes/validator.py` lo lee como `state["test_case"]` sobre un `RAGState`: si el campo
  faltara, mypy fallaría con un error de clave de TypedDict. Un test de runtime no puede verificar
  la forma de un TypedDict. El WHEN usaba `project_id`, campo que ya no existe (hoy `collection_ids`). Antes citaba `test_rag_state_accepts_test_case_field`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: validate-endpoint-reemplaza-stub

El router `api/routers/validate.py` MUST reemplazar el stub por una composition root real:
instancia `PgVectorRetrievalAdapter(conn)`, llama `set_tenant_guc(conn, claims)` antes
de invocar el use case, e invoca `ValidateTestCaseUseCase(...).execute(test_case=body.test_case, ...)`.
MUST retornar HTTP 200 con `ValidateResponse` conteniendo `is_valid: bool`, `issues: list[str]`,
`status: "ok"`, y opcionalmente `suggestions: list[str] | None`, `confidence: float | None`.
La respuesta MUST tener `status: "ok"` (NOT `"not_implemented_until_b5"`).

El endpoint MUST autorizar exigiendo el **sujeto Admin** sobre la coleccion del `project_id`
(`require_admin_subject()`), NO un permiso nombrado y NO el eje de roles.
(Previously: los escenarios de abajo decian `role=EDITOR (tiene Action.WRITE)` y
`role=VIEWER (solo Action.READ)`. Ese eje se retiro **entero** del contrato de identidad --- ya no
existen ni el enum `Role` ni `Action`--- y ademas `EDITOR` nunca fue uno de sus cinco valores
(`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`), asi que ese escenario nombraba un rol
que no existio nunca.)

> **Decision registrada (2026-09-08)**: ninguno de los 11 `permission_key` del requerimiento nombra
> la validacion de casos de prueba, y el producto CONFIRMO que es tarea del Admin. Deja de ser un
> hueco pendiente de decision y pasa a ser **el contrato**. Ser Admin NO saltea la puerta de
> pertenencia: la coleccion debe estar igual en el conjunto resuelto. Ver
> `RbacService.authorize_admin_subject` y `api-endpoints SSpost-validate-test-case`.

`ValidateResponse` MUST extenderse aditivamente (no romper schema B3):
- Agregar `suggestions: list[str] | None = None`
- Agregar `confidence: float | None = None`
- Cambiar el default de `status` a `"ok"` en el camino feliz

#### Scenario: POST /validate/test-case con el sujeto Admin retorna 200 con is_valid y status ok

- **GIVEN** un JWT firmado RS256 cuyo sujeto resuelto es **Admin**
- **AND** la coleccion del `project_id` esta en su conjunto resuelto
- **AND** un `test_case` dict valido: `{"title": "test login", "steps": ["open app", "enter credentials"]}`
- **AND** el grafo retorna `{"is_valid": True, "issues": [], "suggestions": None, "confidence": 0.88}`
- **WHEN** `POST /validate/test-case` con ese body y Authorization header
- **THEN** HTTP 200
- **AND** body JSON contiene `is_valid`, `issues` como lista y `status: "ok"`
- _Verificacion pytest:_ `test_validate_endpoint_returns_200_for_admin_subject`

#### Scenario: POST /validate/test-case con un Miembro con capacidad de escritura retorna 403

El sujeto de este escenario es **normativo**, no un detalle de redaccion: MUST ser uno que
**pasaba el gate viejo y no pasa el nuevo**. Un `viewer` NO sirve como negativo, porque lo rechazan
los dos modelos --- su 403 no distingue uno del otro y el test queda verde bajo cualquiera de ellos.
Un Miembro con los 5 permisos de plataforma si discrimina: tiene capacidad de escritura y no es
Admin, y los dos ejes son disjuntos (ningun permiso de plataforma acumula hasta Admin).

- **GIVEN** un JWT firmado RS256 cuyo sujeto resuelto es un **Miembro (no Admin) con los 5 permisos de plataforma**
- **AND** la coleccion del `project_id` esta en su conjunto resuelto
- **WHEN** `POST /validate/test-case` con body valido
- **THEN** HTTP 403
- **AND** body JSON sigue el schema `ProblemDetail`, y no nombra el sujeto, el rol ni el permiso
- _Verificacion pytest:_ `test_validate_endpoint_returns_403_for_member_with_write_capability`

#### Scenario: POST /validate/test-case sin JWT retorna 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** `POST /validate/test-case`
- **THEN** HTTP 401
- **AND** body JSON sigue el schema `ProblemDetail`
- _Verificacion pytest:_ `test_validate_endpoint_returns_401_without_jwt`

#### Scenario: POST /validate/test-case con body invalido (test_case no es dict) retorna 422

- **GIVEN** un JWT valido cuyo sujeto resuelto es **Admin**
- **AND** body JSON con `"test_case": "texto plano"` (string, no dict)
- **WHEN** `POST /validate/test-case`
- **THEN** HTTP 422
- **AND** body JSON sigue el schema `ProblemDetail`
- _Verificacion pytest:_ `test_validate_endpoint_returns_422_for_non_dict_test_case`

#### Scenario: ValidateResponse incluye campos aditivos suggestions y confidence

- **GIVEN** la clase `ValidateResponse` importada de `api/schemas/validate.py`
- **WHEN** se instancia con `is_valid=True, issues=[], status="ok", suggestions=["Add step"], confidence=0.9`
- **THEN** la instancia tiene `suggestions == ["Add step"]` y `confidence == 0.9`
- **AND** instancias existentes sin esos campos siguen siendo validas (defaults `None`)
- _Verificacion pytest:_ `test_validate_response_includes_additive_fields`

---

### Requirement: validate-endpoint-aplica-rls

El composition root en `validate.py` MUST llamar `set_tenant_guc(conn, claims)` antes de
ejecutar el use case. La query cosine de `PgVectorRetrievalAdapter` CORRE dentro de la
misma transaccion Postgres donde se seteo el GUC. Sin el GUC seteado la policy
`tenant_isolation_chunks` devuelve 0 filas — el test MUST verificar este aislamiento.

#### Scenario: set_tenant_guc se llama antes de invocar el use case

- **GIVEN** `set_tenant_guc` patcheado como `AsyncMock`
- **AND** un JWT valido con WRITE y un body valido
- **WHEN** `POST /validate/test-case`
- **THEN** `set_tenant_guc` es llamado exactamente una vez con `(conn, claims)` antes de que el use case sea invocado
- _Verificacion pytest:_ `test_validate_endpoint_calls_set_tenant_guc_before_use_case`

#### Scenario: org A no obtiene chunks de org B en la validacion (aislamiento RLS)

- **GIVEN** testcontainer Postgres+pgvector con RLS activo (`tenant_isolation_chunks`)
- **AND** chunks de org-A y chunks de org-B insertados (con `embedding IS NOT NULL`)
- **AND** JWT con `org_id=org-A`
- **WHEN** `POST /validate/test-case` con `project_id` de org-A
- **THEN** el retrieval interno SOLO recupera chunks de org-A (0 chunks de org-B)
- **AND** la respuesta HTTP 200 solo cita fuentes de org-A en el contexto del validator
- _Verificacion pytest:_ `test_validate_endpoint_rls_org_a_cannot_see_org_b_chunks`

---

### Requirement: validate-response-schema-retrocompatible

`ValidateResponse` MUST ser retrocompatible con B3: una respuesta que solo tenga
`is_valid`, `issues` y `status` MUST deserializarse sin error. Los campos nuevos
`suggestions` y `confidence` MUST tener default `None`. El valor `status: "not_implemented_until_b5"`
es obsoleto pero NO se prohibe (retrocompatibilidad con logs/tests de B3 que lo capturen).

#### Scenario: ValidateResponse con solo campos B3 sigue siendo valida

- **GIVEN** el dict `{"is_valid": True, "issues": [], "status": "ok"}`
- **WHEN** `ValidateResponse(**dict)` o `ValidateResponse.model_validate(dict)`
- **THEN** no lanza `ValidationError`
- **AND** `response.suggestions == None` y `response.confidence == None`
- _Verificacion pytest:_ `test_validate_response_b3_subset_still_valid`

---

> **Nota de reconciliacion design-vs-proposal:**
>
> 1. **`suggestions` en `ValidateResponse`**: el proposal no menciona `suggestions` explicitamente para la respuesta HTTP (solo las lista en el dict interno del use case). El design §7 dice "Decidir exponer suggestions/confidence — el design recomienda aditivo". Esta spec decide: EXPONER ambos como campos opcionales (`None` por defecto). **Gana el design** en la recomendacion aditiva.
>
> 2. **Autorizacion del endpoint**: el endpoint autoriza exigiendo el **sujeto Admin** (`require_admin_subject()` — `api/routers/validate.py:71`), NO un permiso nombrado. Ver el requirement de arriba y la decision registrada del 2026-09-08.
>    (Previously: este punto decia, en presente afirmativo, *"**`Action.WRITE` en el endpoint**: el router B3 ya usa `require(Action.WRITE)`. El design confirma este criterio. **No hay conflicto.**"* Era falso por partida doble: el enum `Action` se retiro del producto, y el texto contradecia de frente al requirement de este mismo archivo, que exige el sujeto Admin y "NO un permiso nombrado y NO el eje de roles". Un lector que llegaba por esta nota se llevaba lo contrario del contrato, con un "no hay conflicto" encima.)
>
> 3. **`SearchPort` en el constructor**: el stub actual tiene `SearchPort` en el constructor. El design §5 muestra que el nodo `validator` llama a `retriever` (que usa `SearchPort`). El use case DEBE pasar `SearchPort` al grafo. Esta spec lo mantiene como dependencia del constructor. No hay conflicto design-vs-proposal — el design lo requiere implicitamente via el flujo del grafo.
>
> 4. **`test_case` como campo de `RAGState`**: el design (§6) muestra `RAGState` sin el campo `test_case` explicito (no lo lista). Sin embargo, el nodo `validator` (§5) lee el test_case del state. Esta spec agrega `test_case: dict | None` a `RAGState`. **Gana el design en el comportamiento**; el campo es una consecuencia necesaria del flujo descrito.
