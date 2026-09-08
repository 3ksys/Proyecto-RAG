# Delta: query-answering

> **Cambio:** `areas-niveles-proyectos-mvp1`, **PR3 unidad 3.5** (modo General persistido).
>
> **Este delta no estaba en el plan y es obligatorio.** `tasks.md` N2 lo había previsto y nunca se
> escribió; `apply` se frenó en la unidad 3.5 en vez de ejecutar. La unidad 3.5 reemplaza el paso 1
> (`require(Action.READ)` → `require_scope()`) y **borra el paso 6 entero** (el `SELECT 1` de
> existencia de colección) de un requirement VIVO que ningún otro delta de este cambio toca.
> Sin este delta quedarían **dos MUSTs colgados**, se borraría el test de uno de ellos
> (`test_phantom_project_id_rejected_before_retrieval_and_llm`, verde hoy), y al archivar
> `query-answering` y `general-query-scope` quedarían **vivos y contradiciéndose** — el mismo estado
> que `frontend-auth` con `silentRenew`, que `CLAUDE.md` registra como un spec inusable como línea
> base.
>
> **Secciones NO normativas de este delta:** `Qué se preserva` y `Alcance: lo que este delta NO toca`.
>
> **Ampliación posterior a `8fa2c41`.** Este archivo cubría UN requirement
> (`router-composition-root-set-tenant-guc-antes-de-retrieval`). La pasada de spec que desbloqueó las
> unidades 3.4/3.5 encontró que esta capacidad describe `/query` en **dos** requirements: el segundo,
> `contrato-completo-post-query-json-schema`, fija el **schema del request** y nombra `project_id`
> como campo obligatorio. Su bloque `MODIFIED` está al final. La `Lección de proceso` de `tasks.md`
> Fase 4c queda **corregida**: no alcanza con grepear la ruta y tratar cada *capacidad* como
> candidata a delta — hay que tratar cada **requirement** que la nombre, porque una capacidad con
> delta puede tener otro requirement sin él, que es exactamente lo que pasó acá.

## Qué se preserva, y no sólo se reemplaza (NO normativo)

El paso 6 no era sólo autorización: era una **guarda de costo**. Su test verifica que un
`project_id` fantasma se rechaza **ANTES del retrieval y ANTES del LLM**, con un `LLMPort` falso que
lanza `AssertionError` si lo invocan y un spy sobre `semantic_search`. Esa propiedad no se pierde:
se mueve **más temprano y a un instrumento más fuerte**.

- **Quién rechaza ahora al fantasma:** `require_scope()`, en el **paso 1**, que es una dependencia de
  FastAPI y por lo tanto corre **antes de que el handler abra la sesión y la transacción** — más
  temprano que el paso 6, que corría dentro de `session.begin()`. `rbac.authorize_scope` 403ea un
  `area_id` que no sea **clave** de `profile.area_collection_ids` (`rbac.py:205-207`).
- **Por qué la clase de defecto se cierra por derivación y no por chequeo posterior:**
  `AccessProfile.collection_ids` y `area_collection_ids` se **resuelven contra la base en cada
  request** (`resolve_access`), así que un id que no es fila **no puede entrar al conjunto**. El
  `SELECT 1` existía porque el eje viejo venía de `claims.project_ids` —un valor del **token**, que
  puede nombrar una fila borrada—. Con el conjunto derivado, no hay un valor de token que verificar.
- **Dónde queda su test:** **reapuntado**, no borrado, a
  `test_phantom_area_id_rejected_before_retrieval_and_llm`, con el **mismo instrumento** (LLM falso
  que revienta + spy de `semantic_search`) y el mismo aserto de costo cero. Un test de "no se gastó
  plata en el LLM" que desapareciera junto con su MUST sería cobertura perdida, no movida.

`ausente` y `vacío` MUST NOT colapsarse: un área concedida cuyo conjunto resuelto es `()` es un scope
legítimo y responde 200 con 0 chunks (`general-query-scope §general-con-conjunto-vacio-…`). Sólo el
área **ausente del mapa** es 403.

## Alcance: lo que este delta NO toca (NO normativo)

- **N2 se cierra por borrado, no por corrección.** El identificador stale (`SELECT 1 FROM projects`,
  cuando el código ya decía `collections`) desaparece con el paso que lo contenía. No hace falta
  renombrarlo antes de borrarlo.
- **El listado de conversaciones** se resuelve en el delta de `conversation-endpoints` de este mismo
  cambio, no acá.
- **`require()` no se toca.** Su fail-closed incondicional y su guardrail
  `test_no_protected_endpoint_allows_optional_project_id` MUST permanecer intactos
  (`general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed`).

---

## MODIFIED Requirements

### Requirement: router-composition-root-set-tenant-guc-antes-de-retrieval

El handler `POST /query` en `api/routers/query.py` MUST instanciar los adaptadores por-request
dentro de la sesión activa y MUST invocar `set_tenant_guc(conn, claims)` ANTES de construir el use
case, invocar el grafo o ejecutar cualquier SQL de negocio. El orden MUST ser:

1. **Autorizar por scope con `require_scope()`** —de las cuatro factories vigentes, ninguna otra
   sirve acá: `require()` fail-cierra sin `project_id`, `require_org()` y `require_admin_subject()`
   son admin-only— y **rechazar un
   `claims.sub` vacío ANTES de abrir la transacción** (guarda de borde de D6, especificada en
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`, capacidad
   `conversation-endpoints`; `require_scope()` la lleva igual que las otras tres factories). La
   dependencia MUST devolver **la identidad Y el conjunto autorizado** (`AuthorizedScope`: `claims`,
   `scope`, `collection_ids`). El handler MUST NOT rearmar ese conjunto por su cuenta: derivarlo en
   el handler sería autorizar por alcance ahí, que es exactamente el eje que este cambio separa.
   Un scope **irresoluble** (discriminador desconocido, `area` sin área, `general` reclamando una)
   MUST ser 403, nunca 422 ni 500.
2. Abrir sesión y transacción (`async with sm() as session: async with session.begin():`).
3. Obtener la conexión (`conn = await session.connection()`).
4. Llamar `await set_tenant_guc(conn, claims)`, que arma los **dos** GUCs de RLS vigentes:
   `app.current_org_id` y `app.current_user_id`. MUST ser exactamente esos dos. El helper MUST NOT
   armar ningún GUC derivado del eje de colecciones del token: ese tercer GUC se retiró en PR2b
   (unidad 2b.4) por decorativo —ninguna política lo leía— y dos guards vigentes fallan si vuelve
   (`test_set_tenant_guc_sets_current_user_id_as_set_local`,
   `tests/unit/test_require_dependency.py:1130`;
   `test_conversation_handlers_set_guc_before_any_conversation_sql`,
   `tests/unit/test_conversations_endpoint.py:1023`).
5. Instanciar los adaptadores por-request sobre esa conexión: `PgVectorRetrievalAdapter(conn)`, el
   lector de formato de fuente (`PostgresSourceFormatReader(conn)`, ya vigente por
   `tabular-aggregation-guard` D2) y el repositorio de conversación.
6. Si el body trae `conversation_id`, resolverlo bajo RLS con una lectura barata: invisible o
   inexistente ⇒ **404** y **nada escrito**, ANTES de gastar retrieval y generación. Ausente ⇒ no se
   crea nada todavía.
7. Construir `QueryKnowledgeUseCase(...)` con los ports inyectados, **filtrando el retrieval por el
   conjunto `collection_ids` que devolvió el paso 1**. Conjunto vacío MUST significar **0 chunks**,
   NUNCA "sin filtro".
8. `await uc.execute(...)`.
9. **Escrituras, al final de la transacción y en este orden**: si no había `conversation_id`, crear
   la conversación con el título derivado de la primera pregunta (D8, sin LLM) **y con el scope que
   autorizó el request** (`scope_kind` y, si es un área, su `area_id`), tomado del `AuthorizedScope`
   del paso 1 y **no re-derivado**; insertar el turno en `conversation_messages` con `turn_index`
   siguiente, `question`, `answer` (NULL si no se produjo), `confidence`, `retrieval_agreement`,
   `sources` y `usage`.
10. `UPDATE conversations SET updated_at = now() WHERE id = :conversation_id` como **último
    statement** de la transacción: un INSERT en la hija **no** dispara el `BEFORE UPDATE` del padre,
    así que sin este *touch* explícito el listado no se ordena por actividad (D9). Ubicarlo al final
    acota la ventana de lock sobre la fila padre.
11. Retornar `QueryResponse(...)` con `answer`, `sources`, `status`, `usage`, **los dos** campos de
    confianza (`confidence` **y** `retrieval_agreement`, valor idéntico), `conversation_id` y
    `message_id`.
(Previously: el paso 1 autorizaba con `require(Action.READ)`; había un paso 6 —hoy retirado— que
verificaba con `SELECT 1 FROM projects WHERE id = :project_id AND org_id = :org_id` que el
`project_id` del body existiera como fila real, respondiendo 403 si faltaba; la secuencia tenía 12
pasos y el retrieval se filtraba por un identificador de colección escalar del body. El paso 4 decía
que `set_tenant_guc` seteaba **tres** GUCs y nombraba `app.current_project_ids` como el segundo:
esa lista quedó stale cuando PR2b/2b.4 lo retiró, y este bloque la corrige a dos.)

**El eje de autorización de este endpoint deja de ser un identificador de colección escalar.** El
request MUST declarar su scope —un área concreta o General— y el endpoint MUST NOT tomar ninguna
decisión de autorización ni de filtrado de retrieval a partir de un identificador de colección
escalar del body. Una conversación nacida en `/query` MUST NOT recibir un `collection_id` inventado:
un scope de área abarca N carpetas y elegir una sería la **fila mentirosa** que ADR-040 rechaza.

**Por qué el paso 6 se retira y qué lo reemplaza, sin perder la guarda de costo.** El paso 6 existía
porque el eje venía del **token** (`claims.project_ids`), que puede nombrar una colección borrada, y
el fallo se pagaba tarde: la FK compuesta lo rechazaba con 500 **después** de la generación completa
del LLM. Con `require_scope()` el conjunto se **deriva de la base en cada request**, así que un id
que no es fila no puede entrar; y un **área declarada que no está en el mapa resuelto** se rechaza
con **403 en la dependencia**, o sea **antes** de abrir la transacción y por lo tanto antes del
retrieval y del LLM. La propiedad "un scope fantasma no cuesta ni una búsqueda ni un token de
generación" MUST seguir verificada, y su escenario está abajo.

**403 y no 404**, preservando la propiedad de no-oráculo que el paso retirado ya argumentaba: una
respuesta distinguible convertiría al endpoint en un oráculo de existencia sobre áreas y colecciones.

**El guardrail de autorización se generaliza, no se debilita.** Todo endpoint protegido MUST usar
exactamente una de `require()`, `require_org()`, `require_admin_subject()` o `require_scope()` —
nunca ninguna. Y `require_scope()` deja de tener cero call sites con este endpoint, así que el
guardrail que hasta hoy no se podía escribir sin ser verde por vacuidad MUST escribirse **en el
mismo commit**: una ruta protegida por `require_scope()` que no declara scope MUST estar en una
lista razonada.

**El turno se persiste en la MISMA transacción que lo produce.** Un endpoint separado dejaría dos
round trips y la posibilidad de perder el turno en silencio si el segundo falla. Consecuencias que
MUST cumplirse:

- Si el pipeline RAG falla después de que la conversación quedó resuelta, el turno MUST persistirse
  con `answer = NULL` y quedar visible y reintentable en el detalle (Q4). La respuesta HTTP MUST NOT
  ser un 200 con forma de respuesta exitosa: MUST ser un error en `application/problem+json`.
- Si el turno **no se puede persistir**, la respuesta MUST NOT emitirse como si se hubiera guardado:
  MUST NOT devolver 200 con `conversation_id`/`message_id`.
- El endpoint MUST seguir siendo de **lectura de contenido** —`require_scope()` sin permiso nombrado
  (D3)— aunque escriba. La frontera de la escritura la impone RLS por `owner_user_id`, no el código
  de aplicación; exigir un permiso de escritura dejaría a un sujeto que sólo puede leer sin poder
  consultar, regresión fijada por el escenario de sujeto de sólo lectura de este mismo requirement.

El router MUST obtener `LLMPort`, `EmbeddingPort` y `SearchPort` via `Depends` (singletons
`lru_cache` análogos a `get_auth_port`). `PgVectorRetrievalAdapter`, el lector de formato de fuente y
el repositorio de conversación MUST instanciarse por-request (no singleton) porque llevan la conexión
de la txn activa. El campo `org_id` MUST tomarse de los `claims` JWT (nunca del body) y `owner_user_id`
MUST tomarse de `claims.sub` (nunca del body).

MUST reemplazar el stub `not_implemented_until_b5` completamente; ese stub MUST NOT existir en el
handler definitivo.

(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con un sujeto de sólo lectura retorna 200 con answer, sources, confidence y status ok

- **GIVEN** la app FastAPI con `POST /query` cableado al use case real
- **AND** un JWT RS256 válido de un sujeto con acceso de contenido y `org_id="org-test"`
- **AND** un body que declara su scope (`scope_kind`) y `question`, `top_k=5`
- **AND** `ClaudeAdapter` reemplazado por un fake que retorna `{"answer": "Un acorde es...", "sources": [...], "confidence": 0.78}`
- **WHEN** `POST /query` con el JWT y el body anterior
- **THEN** HTTP 200
- **AND** body JSON contiene `{"answer": "Un acorde es...", "sources": [...], "confidence": 0.78, "retrieval_agreement": 0.78, "status": "ok"}`
- **AND** además `conversation_id` y `message_id`, los dos UUID en formato string
- _Verificación pytest:_ `test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence`
  — test EXISTENTE, **cuerpo modificado** (el body declara scope; el nombre se conserva porque la
  propiedad que asevera no cambió)

#### Scenario: POST /query sin token retorna 401 RFC 7807

- **GIVEN** la app FastAPI con `POST /query`
- **AND** ningun header `Authorization`
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 401
- **AND** body JSON contiene `{"type": ..., "status": 401, ...}` (formato RFC 7807 o equivalente del proyecto)
- _Verificación pytest:_ `test_post_query_without_token_returns_401` — test EXISTENTE, sin cambios

#### Scenario: POST /query con un sujeto que sólo puede leer retorna 200

- **GIVEN** un JWT RS256 de un sujeto sin ningún permiso de escritura y con acceso de contenido
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 200 — consultar no exige un permiso de escritura, y D3 lo conserva aunque el
  endpoint escriba su propio turno
- _Verificación pytest:_ `test_post_query_with_read_only_subject_returns_200` — **renombrado** desde
  `test_post_query_with_viewer_role_returns_200`. El spec original pedía explícitamente NO
  renombrarlo; esa instrucción queda superada por el retiro del enum `Role`, y
  `api-endpoints` (tabla de tests de este mismo cambio) declara que este delta lo declara.

#### Scenario: set_tenant_guc se invoca antes del retrieval cosine

- **GIVEN** un spy/mock de `set_tenant_guc` que registra el orden de llamadas
- **AND** un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` exitoso
- **THEN** `set_tenant_guc` se llama ANTES que `semantic_search`
- _Verificación pytest:_ `test_set_tenant_guc_called_before_semantic_search` — test EXISTENTE, sin cambios

#### Scenario: se arman exactamente los dos GUCs vigentes y el tercero retirado no vuelve

El negativo va con su control positivo en el MISMO escenario a propósito: "ninguna sentencia nombra
el GUC retirado" lo satisface también un helper que no arma NADA, y esa lectura deja las políticas de
conversaciones devolviendo 0 filas con el test verde. La aserción de conteo y de identidad es la que
lo impide.

- **GIVEN** un spy sobre las sentencias ejecutadas en la conexión del request
- **WHEN** `set_tenant_guc(conn, claims)` corre en `POST /query` y en las cuatro rutas de conversación
- **THEN** (control positivo) se ejecutan **exactamente dos** `set_config`, y son `app.current_org_id`
  y `app.current_user_id`, las dos en la forma `set_config(..., true)` (SET LOCAL) y con el valor
  como parámetro ligado
- **AND** (negativo) ninguna de las dos nombra el GUC de colecciones retirado en PR2b
- _Verificación pytest:_ `test_set_tenant_guc_sets_current_user_id_as_set_local`
  (`tests/unit/test_require_dependency.py:1130`) y
  `test_conversation_handlers_set_guc_before_any_conversation_sql`
  (`tests/unit/test_conversations_endpoint.py:1023`) — los dos EXISTENTES y verdes; MUST NOT
  relajarse ni borrarse

#### Scenario: el GUC se setea antes de cualquier SQL de conversación

- **GIVEN** spies de `set_tenant_guc` y de los métodos del repositorio de conversación
- **WHEN** `POST /query` exitoso, con y sin `conversation_id`
- **THEN** `set_tenant_guc` se llamó antes del primer método del repositorio en los dos casos
- _Verificación pytest:_ `test_set_tenant_guc_called_before_any_conversation_sql` — test EXISTENTE, sin cambios

#### Scenario: el turno se persiste en la misma transacción y queda legible

- **GIVEN** un `POST /query` exitoso que devolvió `conversation_id` y `message_id`
- **WHEN** se consulta el detalle de esa conversación
- **THEN** el turno con ese `message_id` está presente, con la pregunta, la respuesta y los dos
  campos de confianza
- _Verificación pytest:_ `test_post_query_persists_turn_readable_through_detail_endpoint` — test
  EXISTENTE, sin cambios

#### Scenario: un conversation_id ajeno se rechaza antes de gastar retrieval

- **GIVEN** una conversación del dueño B y un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** `semantic_search` no fue invocado
- **AND** no se escribió ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing`
  — test EXISTENTE, sin cambios

#### Scenario: un pipeline que falla persiste el turno con answer nulo y no responde 200

- **GIVEN** un `conversation_id` propio y un grafo RAG configurado para fallar después de que la
  conversación quedó resuelta
- **WHEN** `POST /query`
- **THEN** la respuesta es un error en `application/problem+json`, no un 200 con forma de éxito
- **AND** el detalle de la conversación muestra el turno con `answer: null` en el `turn_index`
  siguiente
- _Verificación pytest:_ `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json`
  — test EXISTENTE, sin cambios

#### Scenario: si el turno no se puede persistir, la respuesta no se emite como guardada

- **GIVEN** un repositorio de conversación cuya escritura del turno falla
- **WHEN** `POST /query` con una respuesta ya generada por el grafo
- **THEN** la respuesta NO es 200 con `conversation_id`/`message_id`
- **AND** no queda ninguna fila de conversación ni de turno persistida
- _Verificación pytest:_ `test_turn_persistence_failure_is_not_reported_as_saved` — test EXISTENTE,
  sin cambios

#### Scenario: el touch de updated_at es el último statement de la transacción

- **GIVEN** un registrador de los statements ejecutados en la transacción del request
- **WHEN** `POST /query` exitoso
- **THEN** el último statement de negocio es el `UPDATE conversations SET updated_at = now()` de la
  conversación afectada
- **AND** el listado de conversaciones devuelve esa conversación primero
- _Verificación pytest:_ `test_updated_at_touch_is_the_last_statement_of_the_query_transaction` —
  test EXISTENTE, sin cambios

#### Scenario: un scope de área fantasma se rechaza antes de invocar retrieval o LLM

Reemplaza a `un project_id fantasma se rechaza antes de invocar retrieval o LLM`. El escenario se
**reapunta** al eje nuevo con el MISMO instrumento en vez de borrarse: lo que verificaba no era la
existencia de una fila, era que **un scope inalcanzable no cuesta ni una búsqueda ni un token de
generación**, y esa propiedad sobrevive intacta al cambio de eje. Borrarlo junto con su MUST sería
cobertura perdida, no movida.

- **GIVEN** un JWT válido de un sujeto **sin** grants en el área `A`, y un body que declara
  `scope_kind = 'area'` con `area_id = A` (área existente ajena, y también probado con un `area_id`
  que no es fila de `areas`)
- **AND** un fake `LLMPort` cuyo `generate`/`generate_tool` lanzan `AssertionError` si se invocan
  (mismo mecanismo que `_AggregateFakeLLM`, `test_query_endpoint.py:266-289`) y un spy sobre
  `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` con ese scope, probado con y sin `conversation_id`
- **THEN** HTTP 403 en `application/problem+json`, y ni el LLM ni `semantic_search` fueron invocados
  en ningún caso (el test no falla por `AssertionError` y el spy queda en `[]`)
- **AND** no se escribió ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_phantom_area_id_rejected_before_retrieval_and_llm` — **reapuntado**
  desde `test_phantom_project_id_rejected_before_retrieval_and_llm`

#### Scenario: un área concedida con conjunto vacío responde 200 con 0 chunks, no 403

Control negativo del anterior, y la parte que un `if not` rompe. Sin él, una implementación que
403ee todo scope cuyo conjunto sea falsy pasaría el escenario de arriba y colapsaría **ausente** con
**vacío**, que `general-query-scope` declara distintos y prohíbe colapsar.

- **GIVEN** un sujeto con el área `A` concedida pero cuya sensibilidad no clasifica ninguna colección
  (entrada `()` en el mapa resuelto)
- **WHEN** `POST /query` con `scope_kind = 'area'` y `area_id = A`
- **THEN** HTTP 200, con 0 chunks recuperados y el generador declarando falta de contexto
- **AND** el status NO es 403 ni 500
- _Verificación pytest:_ `test_query_on_a_granted_area_with_an_empty_set_returns_200_with_zero_chunks`
  (`tests/integration/test_query_persists_turn.py:972`) — test EXISTENTE

#### Scenario: un scope irresoluble es 403, no 422 ni 500

- **GIVEN** un JWT válido
- **WHEN** `POST /query` con `scope_kind` desconocido, y luego con `scope_kind = 'area'` sin
  `area_id`, y luego con `scope_kind = 'general'` declarando un `area_id`
- **THEN** las tres respuestas son HTTP 403 en `application/problem+json`
- **AND** en ninguna se invocó el retrieval ni el LLM
- _Verificación pytest:_ `test_query_with_an_unresolvable_scope_is_403_not_422_or_500` (`tests/integration/test_query_persists_turn.py:1070`) — test EXISTENTE

#### Scenario: la conversación creada persiste el scope que autorizó el request

Sin este escenario, una implementación que autorice con un scope y persista otro pasa toda la suite:
las dos mitades son observables por separado y ningún test las compara.

- **GIVEN** un `POST /query` sin `conversation_id` que declara `scope_kind = 'area'` con un área
  concedida
- **WHEN** se lee la fila creada
- **THEN** su `scope_kind` y su `area_id` son exactamente los que autorizó la dependencia
- **AND** repetido con `scope_kind = 'general'`, la fila queda con `scope_kind = 'general'` y
  `area_id IS NULL`
- **AND** en los dos casos `collection_id IS NULL` — el endpoint no inventa una carpeta
- _Verificación pytest:_ `test_query_persists_the_scope_that_authorized_the_request` (`tests/integration/test_query_persists_turn.py:1148`) — test EXISTENTE

#### Scenario: el guardrail de scope declarado deja de ser verde por vacuidad

Este escenario existe porque hasta este commit el guardrail **no se podía escribir**:
`require_scope()` tenía cero call sites, así que recorrería un conjunto vacío y pasaría sin poder
fallar — la clase de test que este repo ya midió tres veces. `POST /query` es su primer call site,
así que MUST escribirse en el mismo commit.

- **GIVEN** las rutas protegidas por `require_scope()` después de este cambio
- **WHEN** corre el guardrail
- **THEN** recorre un conjunto **no vacío** (al menos `POST /query`)
- **AND** cada una declara su scope en el request o está en una lista razonada de excepciones
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted` (`tests/unit/test_require_dependency.py:1908`) — test EXISTENTE

#### Scenario: el guardrail de require() sigue verde sin modificarse

- **GIVEN** el conjunto de endpoints protegidos tras el cambio
- **WHEN** corre el guardrail existente
- **THEN** pasa sin modificaciones: `require()` no se relajó para aceptar un scope ausente
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE,
  MUST NOT relajarse ni borrarse

---

### Requirement: contrato-completo-post-query-json-schema

> **Segundo requirement de ESTA capacidad, agregado en la pasada de spec de la unidad 3.5.** El delta
> original (`8fa2c41`) cerró `router-composition-root-…` y dio la capacidad por cubierta. No lo
> estaba: `query-answering` describe `/query` en **dos** requirements, y éste es el que fija el
> **schema del request**, nombrando `project_id: str` como campo obligatorio. Es el **cuarto** sitio
> normativo de `/query` y ninguno de los tres bloqueos anteriores lo grepeó — la pregunta correcta no
> es "¿esta capacidad tiene delta?" sino "¿este *requirement* tiene delta?".
>
> **Sus dos tests citados no existen** (`test_query_request_validates_required_fields`,
> `test_query_response_sources_contain_source_url_and_chunk_index`): son citas colgadas
> **preexistentes**, de la clase que este repo mide en ~10%. No las hereda este delta — se reapuntan
> abajo a los tests que sí existen y que la unidad 3.5 falsifica de verdad.

El endpoint `POST /query` MUST aceptar `QueryRequest` con los campos `question: str`, el **scope
declarado** (`scope_kind: str` y `area_id: str | None`) y `top_k: int` (con default razonable, MAY ser
10), más `conversation_id: str | None`. El campo `project_id` MUST NOT formar parte del schema del
request: el eje de autorización y de filtrado es el scope, y un campo residual de colección escalar
sería un segundo eje vivo y no observado.

`scope_kind` MUST admitir exactamente `'area'` y `'general'`. `area_id` MUST estar presente cuando
`scope_kind = 'area'` y MUST estar ausente cuando `scope_kind = 'general'`. Una combinación
irresoluble MUST resolverse en **403**, no en 422 ni en 500 — la autorización de scope es la que
decide, y un 422 delataría la forma del scope antes de autorizar (regla fijada en
`router-composition-root-set-tenant-guc-antes-de-retrieval`, escenario del scope irresoluble).

MUST retornar `QueryResponse` con al menos `answer: str`, `sources: list[dict]`, `confidence: float |
None`, `retrieval_agreement: float | None`, `status: str`, `conversation_id` y `message_id`. Los
campos de `sources` MUST incluir `source_url: str` y `chunk_index: int` en cada elemento (D-citas).
MUST NOT incluir campos privados como `org_id` en la respuesta (el org_id viene del claim JWT, no del
body ni de la respuesta), y MUST NOT incluir ningún identificador de colección escalar: un scope de
Área abarca N carpetas y devolver una sería la fila mentirosa que ADR-040 rechaza.

(Previously: el schema exigía `project_id: str` como campo requerido junto a `question` y `top_k`, sin
mencionar el scope ni `conversation_id`; la respuesta se describía sin `retrieval_agreement`,
`conversation_id` ni `message_id`, que requirements posteriores ya habían agregado sin actualizar este
bloque.)

#### Scenario: QueryRequest exige question y el scope declarado, y ya no acepta project_id como requerido

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye sin `question`
- **THEN** lanza `ValidationError`
- **AND** construida con `question` y `scope_kind = 'general'` no lanza y los campos son accesibles
- **AND** construida con `question` y `scope_kind = 'area'` **sin** `area_id`, el request no resuelve
  a un scope válido
- **AND** la ausencia de `project_id` NO es un error de validación
- _Verificación pytest:_ `test_query_request_requires_question_and_declared_scope` — **reapuntado**
  desde `test_query_request_requires_project_id_and_question`
  (`tests/unit/test_endpoint_schemas.py:80`), que hoy asevera lo contrario: que omitir `project_id`
  lanza `ValidationError`. Es el test que la unidad 3.5 falsifica de frente

#### Scenario: el campo de la pregunta se llama question, no query_text

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye con `question` y un scope declarado
- **THEN** `req.question` es el valor enviado
- **AND** el modelo NO tiene atributo `query_text`
- **AND** el modelo NO tiene atributo `project_id`
- _Verificación pytest:_ `test_query_request_field_is_question_not_query_text` — test EXISTENTE
  (`tests/unit/test_endpoint_schemas.py:114`), **cuerpo modificado**: hoy asevera
  `req.project_id == "proj-1"`. El `AND` de `project_id` ausente es el control que impide que el eje
  viejo sobreviva como campo residual aceptado y silenciosamente ignorado

#### Scenario: top_k conserva su default y sus cotas

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye con `question` y un scope declarado, sin `top_k`
- **THEN** `req.top_k == 10`
- **AND** `top_k = 0` y `top_k = 101` lanzan `ValidationError` — la cota existe para que un valor
  inválido se rechace en el borde (422) y no llegue al `LIMIT :k` de Postgres como un 500
- _Verificación pytest:_ `test_query_request_default_top_k` — test EXISTENTE
  (`tests/unit/test_endpoint_schemas.py:136`), **cuerpo modificado** (el constructor declara scope)

#### Scenario: sources en QueryResponse contiene source_url y chunk_index

- **GIVEN** `QueryResponse` con `sources=[{"source_url": "s3://b/f.pdf", "chunk_index": 3, ...}]`
- **WHEN** `r.model_dump()`
- **THEN** cada elemento de `sources` contiene `source_url` y `chunk_index`
- _Verificación pytest:_ `test_query_response_sources_contain_source_url_and_chunk_index`
  (`tests/unit/test_endpoint_schemas.py:153`) — test EXISTENTE. La redacción anterior lo declaraba
  "cita colgada preexistente, **a crear**", y era falso: el test existe y pasa (verificado por
  ejecución). No falta nada; lo que faltaba era resincronizar el spec con la implementación que
  aterrizó después de escribirlo

#### Scenario: la respuesta no filtra org_id ni ningún identificador de colección

Control positivo-por-ausencia del párrafo de campos privados. Sin él, la prohibición no tiene ningún
test que la sostenga y es un MUST que sólo existe en prosa.

- **GIVEN** un `POST /query` exitoso en modo Área y otro en modo General
- **WHEN** se inspecciona el JSON de las dos respuestas
- **THEN** ninguna contiene `org_id`
- **AND** ninguna contiene `project_id` ni ningún otro identificador de colección escalar en el nivel
  superior de la respuesta
- _Verificación pytest:_ `test_query_response_omits_org_id_and_collection_identifiers` (`tests/integration/test_query_persists_turn.py:1204`, y su gemelo de esquema en `tests/unit/test_endpoint_schemas.py:181`) — test EXISTENTE
