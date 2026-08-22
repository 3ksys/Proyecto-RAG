# Delta: conversation-endpoints — conversation-hard-delete

> **Idioma.** Esta delta está escrita en **español neutro**, igual que
> `openspec/specs/conversation-endpoints/spec.md`. El contrato de idioma del proyecto pide artefactos
> en inglés por default, y acá se **desvía a propósito**: los bloques `MODIFIED` reemplazan texto
> normativo español y se van a mergear dentro de un archivo español al archivar, así que escribirlos
> en inglés dejaría un mismo requirement citando a sus hermanos en otro idioma. Las keywords RFC 2119,
> los encabezados de sección, `GIVEN/WHEN/THEN`, los slugs de requirement y los nombres de test quedan
> en inglés, exactamente como ya lo hace el corpus.
>
> **Tamaño.** Excede a propósito el presupuesto genérico de la fase: el carril es GRANDE, el cambio
> habilita una operación **destructiva**, y OpenSpec `MODIFIED` reemplaza el bloque completo — un
> bloque parcial pierde escenarios al archivar. La precisión pesa más que la brevedad acá.
>
> **Modo testing:** Strict TDD — `cd apps/backend && uv run pytest -v`. Integración con
> testcontainers; **el daemon de Docker MUST estar arriba** y la corrida MUST usar
> `KB_REQUIRE_INTEGRATION=1`: sin el daemon los tests se auto-saltean y la suite reporta éxito, que es
> indistinguible de pasar.
>
> **Nombres de test pinneados: se EXTIENDEN, nunca se renombran.**
> `test_conversation_routes_are_nested_under_projects`,
> `test_empty_sub_claim_returns_403_before_opening_transaction`,
> `test_other_owner_conversation_returns_404_on_get_and_patch`,
> `test_conversation_handlers_set_guc_before_any_conversation_sql`,
> `test_conversation_router_is_included_and_documented_in_openapi` y
> `test_conversation_handlers_ignore_client_supplied_org_id` conservan su nombre; la cobertura nueva
> entra como escenario nuevo con nombre nuevo.
>
> **Requirements que se revisaron y NO se modifican, con su razón** (la regla del repo es que nada
> atrapa un MUST colgado):
> - `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id` dice "ninguna de las **tres** rutas" y
>   su escenario habla de "respuestas 200 de las tres rutas". Sigue siendo **literalmente cierto**: el
>   borrado responde **204 sin cuerpo**, así que la cantidad de rutas de conversación con esquema de
>   respuesta sigue siendo exactamente tres. Se declara la revisión para que la no-modificación sea
>   deliberada y auditable, no un olvido.
> - `conversation-persistence/puerto-de-conversacion-corre-dentro-de-transaccion-ajena` exige el
>   contrato de ciclo de vida en el docstring de "**cada** método" y sus escenarios dicen "cada uno de
>   sus métodos", **sin nombrar cantidad**: el método nuevo queda cubierto sin cambio.
>
> **W2 queda NARROWED, no cerrado.** Este cambio no resuelve el finding W2; lo angosta. Lo que
> **sobrevive** y sigue abierto: (1) no hay camino de purga para un operador; (2) el borrado de una
> fuente no cascadea a los turnos que la citan; (3) las conversaciones de una persona que se fue de la
> empresa quedan **inalcanzables para cualquier admin** bajo RLS. Decirlo así es más honesto que
> declarar el finding resuelto.

## MODIFIED Requirements

### Requirement: rutas-de-conversacion-anidadas-bajo-projects

Las cuatro rutas de conversación MUST estar anidadas bajo `/projects/{project_id}`:

| Método y ruta | Auth |
|---|---|
| `GET /projects/{project_id}/conversations` | `Action.READ` |
| `GET /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `PATCH /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `DELETE /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |

La razón de `Action.READ` en las cuatro **no** es una nota de desvío por ruta: es una regla única,
especificada en `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`.

La razón del anidado es **mecánica, no estética**: `api/dependencies/rbac.py:49-90`
(`_resolve_project_id`) resuelve el `project_id` de path o body, y un `project_id` ausente produce un
403 explícito, fail-closed, garantizado por el guardrail
`test_no_protected_endpoint_allows_optional_project_id`. Un `GET /conversations/{id}` sin body ni
`project_id` en el path daría 403 sistemático salvo construyendo maquinaria RBAC nueva que consulte la
base antes de autorizar. Anidar reusa el precedente ya probado `GET /projects/{project_id}/sources` y
**no toca RBAC**.

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail existente MUST seguir en
verde sin modificarse.

(Previamente: el MUST, la tabla y el escenario contaban **tres** rutas y anotaban `Action.READ` del
renombrado como desvío por ruta `(Q1/D5)`.)

#### Scenario: las cuatro rutas están registradas bajo el prefijo de proyecto

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen las cuatro rutas de conversación —incluido el `DELETE`— y todas empiezan con
  `/projects/{project_id}/`
- _Verificación pytest (existente, sin renombrar):_ `test_conversation_routes_are_nested_under_projects`

#### Scenario: el guardrail de project_id opcional sigue en verde

- **GIVEN** las rutas nuevas de conversación
- **WHEN** corre el guardrail existente sobre todos los endpoints protegidos
- **THEN** pasa sin modificaciones: ninguna ruta nueva admite `project_id` opcional
- _Verificación pytest (existente, sin renombrar):_ `test_no_protected_endpoint_allows_optional_project_id`

---

### Requirement: guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion

RLS filtra 0 filas cuando el GUC de usuario está vacío (fail-closed correcto para contención), pero
el **fallo ruidoso corresponde al borde**. Por lo tanto MUST existir una guarda explícita, en un
único lugar de la capa `api/`, que rechace un `claims.sub` vacío **ANTES de abrir la transacción**,
con el mismo criterio fail-closed que `_resolve_project_id` le da a `project_id=""`.

La guarda MUST aplicarse a los cinco handlers que leen, escriben o borran conversaciones: las cuatro
rutas de conversación y `POST /query`. MUST responder 403 en `application/problem+json` y MUST NOT
ejecutar ningún SQL de negocio antes de rechazar. Así "una política que raje donde su hermana filtra"
deja de ser posible: el caso ruidoso nunca llega a la base.

Para el borrado la guarda es además lo que evita el peor caso: un `sub` vacío que llegara a la base
haría que la compuerta del borrado no matcheara y el caller recibiría un 404 sobre una conversación
que **sí** es suya. La guarda sigue viviendo en un solo lugar y ahora cubre cinco handlers.

(Previamente: la guarda se enunciaba para "los **cuatro** handlers … las **tres** rutas de
conversación y `POST /query`".)

#### Scenario: un sub vacío es rechazado con 403 antes de tocar la base

- **GIVEN** un JWT válido cuyo claim `sub` es la cadena vacía
- **WHEN** se invoca cada una de las cinco rutas (las cuatro de conversación y `POST /query`)
- **THEN** la respuesta es HTTP 403 en formato `application/problem+json`
- **AND** no se ejecutó ningún statement de negocio contra PostgreSQL (verificado con un espía de
  statements: sólo pudo correr, como máximo, el arranque de la conexión)
- **AND** en el caso del `DELETE`, ninguna fila de `conversations` ni de `conversation_messages` fue
  eliminada
- _Verificación pytest (existente, sin renombrar):_ `test_empty_sub_claim_returns_403_before_opening_transaction`

#### Scenario: un sub presente no es afectado por la guarda

- **GIVEN** un JWT válido con `sub` no vacío
- **WHEN** se invoca `GET /projects/{project_id}/conversations`
- **THEN** la respuesta es HTTP 200
- _Verificación pytest (existente, sin renombrar):_ `test_non_empty_sub_claim_passes_the_edge_guard`

---

### Requirement: conversacion-invisible-por-rls-responde-404-no-403

Una conversación de otro dueño es **invisible** bajo RLS. La respuesta correcta es **404, no 403**:
un 403 confirmaría que la fila existe y convertiría el endpoint en un oráculo de existencia sobre
conversaciones ajenas. MUST aplicarse a las cuatro rutas de conversación —incluido el borrado— y al
`conversation_id` recibido por `POST /query`.

En el borrado la regla tiene una obligación extra: una conversación invisible MUST responder 404
**y MUST NOT destruir nada**. Un 404 que igual borró es peor que un 403.

**Precisión para no contradecir el corpus vigente:** `api-endpoints`
(`proyecto-invisible-retorna-403`) unifica en **403** el caso del `project_id`, y eso **no cambia** —
ahí la frontera es la membresía en `claims.project_ids`, resuelta antes de tocar la base, y devolver
404 filtraría la existencia de proyectos de otra organización. Las dos reglas conviven porque
protegen recursos distintos: `project_id` fuera de los claims ⇒ 403; `conversation_id` invisible bajo
RLS ⇒ 404.

Un `conversation_id` que no existe y un `conversation_id` que existe pero es de otro dueño MUST ser
**indistinguibles** desde afuera. En el borrado se agrega un tercer caso indistinguible: un
`conversation_id` **ya borrado**.

(Previamente: la regla se enunciaba para "las **tres** rutas de conversación y el `conversation_id`
recibido por `POST /query`", sin la obligación de no-destrucción.)

#### Scenario: la conversación de otro dueño responde 404

- **GIVEN** dos personas de la misma organización, y una conversación del dueño B
- **WHEN** el dueño A hace `GET` y luego `PATCH` sobre ese `conversation_id`
- **THEN** las dos respuestas son HTTP 404 en formato `application/problem+json`
- **AND** el título de la conversación de B no cambió
- _Verificación pytest (existente, sin renombrar):_ `test_other_owner_conversation_returns_404_on_get_and_patch`

#### Scenario: borrar la conversación de otro dueño responde 404 y no destruye nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B con tres turnos
- **WHEN** el dueño A hace `DELETE` sobre ese `conversation_id` (el caso "adivinar el id")
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** después de que la transacción del request terminó, la fila de B sigue existiendo y sus tres
  turnos siguen existiendo
- **AND** control positivo: el mismo `DELETE` hecho por B devuelve 204 y deja cero turnos
- _Verificación pytest:_ `test_other_owner_conversation_delete_returns_404_and_leaves_it_intact`

#### Scenario: inexistente y ajena son indistinguibles

- **GIVEN** un UUID que no corresponde a ninguna fila y el UUID de una conversación ajena
- **WHEN** se consultan los dos
- **THEN** las dos respuestas tienen el mismo status 404 y el mismo cuerpo problem+json salvo por
  campos no discriminantes
- _Verificación pytest (existente, sin renombrar):_ `test_nonexistent_and_foreign_conversation_are_indistinguishable`

#### Scenario: inexistente, ajena y ya borrada son indistinguibles en el borrado

- **GIVEN** un UUID inexistente, el UUID de una conversación ajena y el UUID de una conversación
  propia que ya fue borrada
- **WHEN** se hace `DELETE` sobre los tres
- **THEN** las tres respuestas tienen status 404 y el mismo cuerpo problem+json salvo por campos no
  discriminantes
- _Verificación pytest:_ `test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable`

#### Scenario: un project_id fuera de los claims sigue respondiendo 403

- **GIVEN** un JWT cuyo `project_ids` no incluye `proj-9`
- **WHEN** `GET /projects/proj-9/conversations`
- **THEN** HTTP 403 en formato `application/problem+json` (regla vigente de `api-endpoints`, sin
  cambio)
- _Verificación pytest (existente, sin renombrar):_ `test_conversation_route_with_foreign_project_id_returns_403`

---

### Requirement: handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio

Cada handler de conversación MUST seguir el patrón de composition root ya probado en
`routers/query.py` y `routers/sources.py`, en este orden:

1. Autorizar con `require(Action.READ)` y aplicar la guarda de `sub` vacío (ver
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`).
2. Abrir sesión y transacción (`async with sm() as session: async with session.begin():`).
3. Obtener la conexión (`conn = await session.connection()`).
4. `await set_tenant_guc(conn, claims)` — **antes de cualquier SQL de negocio**.
5. Construir el adaptador de conversación por-request sobre esa conexión.
6. Invocar el método del puerto.
7. Mapear la proyección al esquema de respuesta y retornar.

`org_id` y `sub` MUST tomarse **siempre de los claims**, nunca del body ni de la query string;
`project_id` viene del path. El adaptador MUST instanciarse por-request (lleva la conexión de la
transacción activa), nunca como singleton.

**Desvío declarado del handler de borrado, y sólo de ése:** los tres handlers de lectura y renombrado
levantan su 404 **después** de cerrar el bloque transaccional
(`api/routers/conversations.py:272-273` y `:328-329`, con el bloque abriendo en `:266` y `:322`) y eso
se conserva. El borrado MUST levantar su 404 **DENTRO** del bloque. Razón: para una lectura o un
renombrado, salir del bloque no commitea nada dañino; para un borrado, cualquier divergencia futura
entre la compuerta y los statements destructivos MUST hacer ROLLBACK en vez de COMMIT (ver
`compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo`).

(Previamente: los tres escenarios contaban **tres** rutas y el requirement no declaraba dónde se
levanta el 404.)

#### Scenario: el GUC se setea antes del primer SQL de conversación

- **GIVEN** espías de `set_tenant_guc` y de los métodos del adaptador de conversación
- **WHEN** se invoca cada una de las cuatro rutas con éxito
- **THEN** en las cuatro, `set_tenant_guc` se llamó ANTES del primer método del adaptador
- **AND** en el borrado, `set_tenant_guc` se llamó antes de la compuerta, que es el primer SQL de
  negocio de ese handler
- _Verificación pytest (existente, sin renombrar):_ `test_conversation_handlers_set_guc_before_any_conversation_sql`

#### Scenario: el router de conversaciones está incluido en la app

- **GIVEN** `api/main.py` después de este cambio
- **WHEN** se inspecciona el esquema OpenAPI generado
- **THEN** las cuatro rutas de conversación están documentadas con sus respuestas 401/403/404/422
- **AND** el borrado documenta además **204** (éxito, sin cuerpo) y **409**
- _Verificación pytest (existente, sin renombrar):_ `test_conversation_router_is_included_and_documented_in_openapi`

#### Scenario: el org_id de la respuesta nunca proviene del cliente

- **GIVEN** una request que intenta forzar `org_id` por body o query string
- **WHEN** se invoca cualquiera de las cuatro rutas
- **THEN** el valor del cliente se ignora: el filtrado sigue usando el `org_id` de los claims y el
  resultado es idéntico al de la misma request sin ese parámetro
- **AND** en el borrado, un `org_id` de cliente apuntando a otra organización MUST NOT borrar nada de
  esa organización
- _Verificación pytest (existente, sin renombrar):_ `test_conversation_handlers_ignore_client_supplied_org_id`

## ADDED Requirements

### Requirement: borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos

`DELETE /projects/{project_id}/conversations/{conversation_id}` MUST autorizar con `Action.READ` (ver
`autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`) y devolver **HTTP 204 sin
cuerpo** cuando el borrado ocurre.

El borrado es **DURO** (decidido 2026-08-21). MUST eliminar físicamente la fila de `conversations`
**y todos** sus turnos de `conversation_messages`. MUST NOT introducirse ninguna columna `deleted_at`
ni ningún filtro de visibilidad en las dos tablas: la alternativa de soft delete espejando `sources`
fue **rechazada** porque empuja un filtro a cada query y a cada política de RLS, para siempre.

La eliminación MUST ejecutarse como **statements explícitos y ordenados dentro de una sola
transacción** —hija antes que padre—, nunca con `ON DELETE CASCADE`. La FK de la hija no declara
`ON DELETE`, así que su default es `NO ACTION`: borrar un padre que todavía tiene turnos levanta
23503. **La cascada es obligatoria, no una optimización** — conceder `DELETE` sin ella ships un
endpoint roto. Los statements explícitos además dejan las dos operaciones bajo las políticas y los
GUC del caller, no tocan la FK de tres columnas que tres escenarios normativos pinnean, y conservan
la propiedad de que un escritor futuro que se olvide de la hija **falle ruidosamente** en vez de
huerfanizar en silencio. Esta forma se eligió por razones **independientes** de una pregunta que sigue
**sin medir** —si una cascada de integridad referencial está sujeta a `FORCE ROW LEVEL SECURITY`— y
este requirement MUST NOT afirmar ninguna respuesta a esa pregunta: queda como **prerequisito** de
quien alguna vez proponga `ON DELETE CASCADE`, y es discutible para este cambio porque acá no
participa ninguna cascada de RI.

MUST responder **404, no 204**, cuando la conversación es desconocida, ya fue borrada, es de otro
dueño, o el id no parsea como UUID (reusando `_canonical_conversation_id` sin cambios). Es el mismo
contrato de `DELETE /projects/{project_id}/sources/{source_id}` y la postura "invisible ⇒ 404, nunca
403" de este módulo. **No es idempotente a propósito**: el cambio de UI que exponga el borrado MUST
tratar el 404 como éxito.

El id que el handler reporte internamente MUST leerse de la fila borrada (`RETURNING id::text`),
nunca del string del caller (corrección RISK-001).

#### Scenario: borrar la conversación propia con turnos devuelve 204 y desaparece

- **GIVEN** un JWT válido con rol `analyst` y una conversación propia en `proj-1` con **tres** turnos
- **WHEN** `DELETE /projects/proj-1/conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** la conversación ya no aparece en `GET /projects/proj-1/conversations`
- **AND** `GET /projects/proj-1/conversations/{id}` responde 404
- **AND** no queda ninguna fila en `conversation_messages` con ese `conversation_id`
- _Verificación pytest:_ `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail`
- _Nota:_ este escenario es el que falla con 23503 si el statement de la hija se omite — por eso
  siembra turnos en vez de una conversación vacía

#### Scenario: el borrado elimina sólo los turnos de su propia conversación

- **GIVEN** dos conversaciones propias en `proj-1`, cada una con dos turnos
- **WHEN** se borra una de las dos
- **THEN** los dos turnos de la borrada ya no existen
- **AND** los dos turnos de la hermana siguen existiendo, y su detalle los sigue devolviendo (control
  positivo, para que "cero filas" no pueda pasar en vacío)
- _Verificación pytest:_ `test_delete_conversation_removes_only_its_own_turns`

#### Scenario: un segundo borrado del mismo id responde 404

- **GIVEN** una conversación propia ya borrada con 204
- **WHEN** se repite el mismo `DELETE`
- **THEN** HTTP 404 en formato `application/problem+json` (no 204: el endpoint no es idempotente)
- _Verificación pytest:_ `test_second_delete_of_same_conversation_returns_404`

#### Scenario: un conversation_id malformado responde 404 y no destruye nada

- **GIVEN** un JWT válido y una conversación propia con turnos
- **WHEN** `DELETE` con un `conversation_id` que no parsea como UUID
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** la conversación propia y sus turnos siguen intactos
- _Verificación pytest:_ `test_delete_conversation_with_malformed_uuid_returns_404_and_destroys_nothing`

#### Scenario: el borrado es duro — no hay marca de visibilidad en ninguna de las dos tablas

- **GIVEN** el esquema después de este cambio
- **WHEN** se enumeran las columnas de `conversations` y de `conversation_messages`
- **THEN** ninguna de las dos declara `deleted_at` ni ninguna otra columna de borrado lógico
- _Verificación pytest:_ `test_conversation_tables_have_no_soft_delete_column`

---

### Requirement: compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo

Antes de ejecutar **cualquier** statement destructivo, el borrado MUST ejecutar una compuerta
`SELECT … FOR UPDATE` sobre `conversations` que cierre los **tres** ejes:

| Eje | Quién lo cierra |
|---|---|
| `id` | el predicado de la compuerta |
| `project_id` | el predicado de la compuerta — **RLS no cubre este eje** |
| identidad (`org_id` + `owner_sub`) | la política vigente `tenant_owner_isolation_conversations` |

Si la compuerta no devuelve fila, el handler MUST responder 404 y MUST NOT haber ejecutado ningún
`DELETE`. El 404 MUST levantarse **DENTRO** del bloque `session.begin()`, de modo que la transacción
termine en ROLLBACK y **nada** quede commiteado.

**Por qué tres ejes y no dos.** `conversation_messages` **no tiene** columna `project_id` —su FK es
`(conversation_id, org_id, owner_sub)` y la ausencia es deliberada
(`…/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py:69`)—, así que un `DELETE`
de turnos filtrado sólo por `conversation_id` **no puede** acotarse por proyecto. Sin la compuerta,
un borrado escrito como "hija y después padre" con un `project_id` **equivocado** (cualquier proyecto
del que el caller sea miembro) **destruye todos los turnos**, no matchea ningún padre, **commitea la
destrucción** y responde 404: turnos destruidos y al caller se le informa que no pasó nada. Esa
combinación —404 fuera de la transacción más una hija que no puede filtrar por proyecto— es el bug de
pérdida de datos que este requirement existe para hacer imposible.

**`FOR UPDATE` acá no contradice su ausencia deliberada en `find_own`.** Esa ausencia existe para no
sostener un lock de fila a través de una generación de 5-30 s. Este handler **no tiene fase de
generación**, así que el lock vive microsegundos, y además es lo que vuelve determinista el contrato
410 (ver `conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal`).
**MUST NOT "simplificarse" quitándolo.**

#### Scenario: un project_id equivocado no destruye NADA

- **GIVEN** un caller miembro de `proj-1` y `proj-2`
- **AND** una conversación propia en `proj-1` con **tres** turnos
- **WHEN** `DELETE /projects/proj-2/conversations/{id}` — `conversation_id` real, proyecto equivocado
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** después de que la transacción del request terminó, la fila padre sigue existiendo y sus
  **tres** turnos siguen existiendo
- **AND** control positivo: el mismo `DELETE` contra `proj-1` devuelve 204 y deja cero turnos — sin
  este control, "no se borró nada" podría pasar por una razón equivocada
- _Verificación pytest:_ `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`
- _Nota:_ este es el escenario que habría atrapado el bug de pérdida de datos, y el que falla si se
  quita el término `project_id` de la compuerta o del statement del padre

#### Scenario: la compuerta sin match hace ROLLBACK y nunca commitea

- **GIVEN** un doble de sesión que registra `commit` y `rollback`
- **WHEN** la compuerta no devuelve fila
- **THEN** el handler responde 404
- **AND** no se registró ningún `commit`; la transacción terminó en `rollback`
- _Verificación pytest:_ `test_delete_gate_miss_rolls_back_and_never_commits`

#### Scenario: la compuerta corre antes de cualquier statement destructivo

- **GIVEN** un registrador de los statements ejecutados en la transacción del request
- **WHEN** un borrado exitoso
- **THEN** el primer statement de negocio es el `SELECT … FOR UPDATE` sobre `conversations`
- **AND** los dos `DELETE` vienen después, hija antes que padre
- **AND** ningún `DELETE` aparece antes de la compuerta
- _Verificación pytest:_ `test_delete_executes_gate_before_any_destructive_statement`

---

### Requirement: autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones

Toda operación cuya **única** frontera de autorización es `owner_sub` MUST autorizar con
`Action.READ`. Después de este cambio eso cubre los **cinco** handlers: listado, detalle, renombrado y
**borrado** de conversación, más `POST /query` (misma regla, especificada en
`query-answering/router-composition-root-set-tenant-guc-antes-de-retrieval`).

**Es una regla, no una excepción declarada.** Antes de este cambio el corpus la registraba como tres
notas dispersas de "desvío declarado"; una cuarta nota es donde un corpus empieza a mentir. Este
requirement MUST leerse como el enunciado único de la regla, y ningún requirement nuevo MUST volver a
declararla como desvío.

`Action.DELETE` **no es viable** para el borrado de conversaciones, y no es sólo una inconsistencia de
estilo: lo tienen únicamente `ORG_ADMIN` y `PROJECT_MANAGER`
(`application/services/rbac.py:25-31`), mientras RLS acota la fila a `owner_sub`. Un `ANALYST`, `QA` o
`VIEWER` crea conversaciones a través de `/query` (le alcanza `READ`) y quedaría con filas
**permanentemente imborrables**: no tiene la acción, y ningún admin puede borrar lo que RLS le hace
invisible. Es el inverso exacto de la intención de W2. La frontera real la impone la base con RLS, no
el nombre de la acción.

El **tier de acción owner-scoped** queda **diferido, no descartado**: arreglaría legibilidad y nada
más —lo que refuerza es RLS— a cambio de cambiar la matriz RBAC, que es el chokepoint que cruza todo
endpoint protegido, y de reabrir dos desvíos ya saldados. **Gatillo para revisitarlo:** una cuarta
superficie owner-scoped, o cualquier endpoint owner-scoped sobre un recurso que no sea exclusivamente
del dueño.

#### Scenario: los cinco handlers owner-scoped autorizan con Action.READ

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las cuatro rutas de conversación y `POST /query` con la acción RBAC que exige
  cada una
- **THEN** las cinco exigen `Action.READ`
- _Verificación pytest:_ `test_owner_scoped_conversation_handlers_all_authorize_with_action_read`

#### Scenario: un viewer puede borrar su propia conversación

- **GIVEN** un JWT con rol `viewer` y una conversación propia
- **WHEN** `DELETE` de esa conversación
- **THEN** HTTP 204 — exactamente la capacidad que `Action.READ` preserva y que `Action.DELETE`
  habría negado
- _Verificación pytest:_ `test_delete_own_conversation_with_viewer_role_returns_204`

#### Scenario: un analyst no queda con filas imborrables

- **GIVEN** un JWT con rol `analyst` que creó una conversación a través de `POST /query`
- **WHEN** hace `DELETE` de esa conversación
- **THEN** HTTP 204 y la fila ya no existe
- _Verificación pytest:_ `test_analyst_created_conversation_is_deletable_by_its_owner`

---

### Requirement: unica-ruta-destructiva-autorizada-con-action-read

`Action.READ` ahora autoriza una operación **irreversible**, y la única otra ruta `DELETE` del código
(`delete_source`, `api/routers/sources.py:1100-1103`) autoriza con `Action.DELETE`. Por lo tanto MUST
existir un guardrail de tabla de rutas que afirme que, entre **todas** las rutas registradas cuyo
método HTTP incluye `DELETE`, el borrado de conversación es la **única** autorizada con `Action.READ`,
y todas las demás autorizan con `Action.DELETE`. Un endpoint destructivo futuro MUST NOT poder
heredar el patrón en silencio: MUST fallar acá.

El guardrail MUST vivir en la suite **unitaria**, sin base ni contenedor, por la misma razón que
`test_alembic_has_exactly_one_head`: un guard que se auto-saltea en local no protege a quien está
escribiendo el segundo caso en su rama. Puede recorrer el árbol de dependencias de cada ruta con la
misma técnica que `test_no_protected_endpoint_allows_optional_project_id`. El mensaje de fallo MUST
enumerar las rutas ofensoras, no sólo su cantidad.

#### Scenario: exactamente una ruta destructiva autoriza con Action.READ

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo método HTTP incluye `DELETE` con su acción RBAC
- **THEN** exactamente una autoriza con `Action.READ`, y es
  `DELETE /projects/{project_id}/conversations/{conversation_id}`
- **AND** todas las demás autorizan con `Action.DELETE`
- **AND** el test no abre ninguna conexión a PostgreSQL ni levanta contenedores
- _Verificación pytest:_ `test_conversation_delete_is_the_only_destructive_route_authorized_with_action_read`

#### Scenario: una segunda ruta destructiva con Action.READ hace fallar el guardrail

- **GIVEN** una app con una segunda ruta `DELETE` autorizada con `Action.READ`
- **WHEN** corre el guardrail
- **THEN** falla
- **AND** el mensaje de fallo enumera el método y el path de la ruta ofensora
- _Verificación pytest:_ `test_destructive_route_guard_reports_the_offending_routes`

---

### Requirement: conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal

`POST /query` resuelve el `conversation_id` con una lectura **sin lock** (`find_own`), genera durante
5-30 s y sólo después inserta el turno. Este cambio **crea** una ventana nueva: si el dueño borra la
conversación en ese intervalo, el INSERT del turno viola la FK compuesta (SQLSTATE 23503). Hoy es
imposible porque la fila no puede desaparecer.

En ese caso `POST /query` MUST responder **410 Gone** en `application/problem+json`. MUST NOT
responder 500 ni 200. **410 es terminal**: el cliente MUST NOT reintentar, porque la conversación ya
no existe.

MUST NOT reusarse **409** para este caso. En ese mismo endpoint el 409 ya está tomado por la colisión
de `UNIQUE (conversation_id, turn_index)` (doble submit), que **sí** es reintentable. Los dos exigen
conducta **opuesta** del cliente, y colapsarlos en un status deja la pregunta "¿puedo reintentar?" sin
respuesta posible desde la respuesta.

El 410 **no filtra nada** pese a la postura 404-no-403 del módulo: sólo llega a esa rama un caller
cuyo propio `find_own` acotado por RLS ya matcheó la fila, así que no aprende nada que no supiera.

**Caso espejo, del lado del borrado:** un 23503 durante el `DELETE` MUST traducirse a **409 Conflict**
(reintentable), nunca a 500. Se espera **inalcanzable** bajo la compuerta `FOR UPDATE` —un `/query`
en vuelo sostiene `FOR KEY SHARE` sobre el padre por su chequeo de FK, la compuerta bloquea hasta que
ese commit ocurre, y entonces el statement de la hija ve y borra ese turno— y se traduce igual: son
tres líneas contra un 500 pageado si el razonamiento está mal.

**Este requirement es el dueño del contrato**, porque este cambio es el que crea el modo de falla. La
delta de política de reintentos de **W7** MUST **heredar** "410 es terminal" en vez de volver a
decidirlo; plegar el mapeo dentro de W7 archivaría consejos de reintento contradictorios bajo un mismo
requirement. Refina, sin contradecir, la cláusula vigente de
`query-answering/router-composition-root-set-tenant-guc-antes-de-retrieval` ("si el turno no se puede
persistir, la respuesta MUST NOT emitirse como si se hubiera guardado"): el 410 es un caso concreto de
esa prohibición.

#### Scenario: una conversación borrada durante la generación responde 410

- **GIVEN** dos conexiones y una conversación propia con un turno
- **WHEN** la sesión A hace el probe `find_own` del `conversation_id`
- **AND** la sesión B ejecuta y **commitea** el `DELETE` de esa conversación
- **AND** la sesión A intenta insertar su turno
- **THEN** `POST /query` responde **410** en formato `application/problem+json`
- **AND** no queda ninguna fila en `conversations` ni en `conversation_messages` para ese id
- _Verificación pytest:_ el escenario se verifica en CUATRO piezas, porque ninguna sola
  cubre la carrera y el contrato HTTP a la vez.
  `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation`
  prueba el mecanismo de base con un interleave real de dos conexiones;
  `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409` prueba el
  handler dedicado y que su `type` difiere del 409;
  `test_query_router_does_not_catch_conversation_vanished_inline` y
  `test_real_app_registers_the_conversation_vanished_handler` cierran las dos ventanas de
  regresión que el review de riesgo (RISK-001) encontró abiertas entre las dos primeras:
  un `except` inline en el router colapsaría el `type` a `about:blank` sin cambiar el
  status, y un registro perdido o mal ordenado dejaría el 410 en 500. Ambas son
  propiedades de AUSENCIA, que ningún test de conducta observa cuando dejan de valer.
- _Nota:_ interleave explícito de dos conexiones; es el escenario que falla si se quita el
  `FOR UPDATE` de la compuerta

#### Scenario: 409 y 410 son distinguibles en el mismo endpoint

- **GIVEN** el mismo `POST /query`
- **WHEN** se provoca por un lado una colisión de `turn_index` y por otro la desaparición del padre
- **THEN** la primera responde **409** y la segunda **410**
- **AND** los dos cuerpos problem+json tienen `type` distinto, así que el cliente puede decidir si
  reintentar
- _Verificación pytest:_ `test_query_conflict_and_gone_are_distinguishable`

#### Scenario: un 23503 del lado del borrado responde 409, no 500

- **GIVEN** un `DELETE` de conversación al que le llega una violación de FK compuesta
- **WHEN** se ejecuta
- **THEN** la respuesta es **409** en formato `application/problem+json`, nunca 500
- _Verificación pytest:_ `test_delete_conversation_translates_fk_violation_to_409_not_500`

#### Scenario: OpenAPI documenta el 410 de POST /query

- **GIVEN** el esquema OpenAPI generado después de este cambio
- **WHEN** se inspeccionan las respuestas declaradas de `POST /query`
- **THEN** **410** está documentado con su descripción de terminalidad, junto al 409 ya existente
- _Verificación pytest:_ `test_openapi_documents_410_gone_on_post_query`

---

### Requirement: rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log

Después de commitear, el handler de borrado MUST emitir **una sola** línea `logger.info` con
`org_id`, `project_id`, `conversation_id` y la cantidad de turnos borrados, espejando las líneas de
`delete_source`. La cantidad MUST provenir del rowcount del statement de la hija, sin consulta extra.
La línea MUST NOT incluir `owner_sub` ni el contenido de ninguna pregunta o respuesta.

**Es un supuesto declarado, no una decisión del usuario.** Se adopta porque agregar una línea después
es trivial. Dos reservas quedan **registradas y no saldadas**:

1. La línea **no puede responder quién**. `owner_sub` es lo que lo haría, y está vedado en
   proyecciones, respuestas y spans por privacidad (docblock de módulo de
   `ports/conversation_repository_port.py`). Un rastro que no nombra al actor es un rastro débil, y la
   debilidad es deliberada y declarada, no un descuido.
2. Un producto que persiste preguntas de usuarios puede cargar una **obligación de retención** que
   una línea de log no satisface. Fuera de alcance acá; marcado para el cambio que sea dueño de la
   política de retención.

#### Scenario: un borrado exitoso emite exactamente una línea de auditoría

- **GIVEN** un capturador de logs y una conversación propia con **dos** turnos
- **WHEN** el borrado devuelve 204
- **THEN** se emitió exactamente **una** línea `INFO` de borrado de conversación
- **AND** lleva `org_id`, `project_id`, `conversation_id` y una cantidad de turnos igual a **2**
- _Verificación pytest:_ `test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count`

#### Scenario: la línea de auditoría no lleva owner_sub ni transcripción

- **GIVEN** el capturador de logs de un borrado exitoso
- **WHEN** se inspecciona el mensaje formateado
- **THEN** no contiene el `sub` del caller ni ningún fragmento de `question` o `answer`
- _Verificación pytest:_ `test_delete_conversation_audit_line_omits_owner_sub_and_transcript`

#### Scenario: un 404 no emite línea de borrado

- **GIVEN** un capturador de logs
- **WHEN** la compuerta no matchea y el handler responde 404
- **THEN** no se emitió ninguna línea de borrado de conversación
- _Verificación pytest:_ `test_delete_conversation_gate_miss_emits_no_audit_line`
