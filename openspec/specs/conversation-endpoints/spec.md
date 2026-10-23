# Spec: conversation-endpoints

> **Capacidad nueva.** No existe `openspec/specs/conversation-endpoints/spec.md` antes de este cambio: todo este archivo es originalmente `## ADDED Requirements` del delta en `openspec/changes/conversation-domain-backend/specs/conversation-endpoints/spec.md`.
> **Origen:** `openspec/changes/conversation-domain-backend/proposal.md` (D2, D4, D5, D6, §HTTP
> contract, §Contract for #2b-2).
> **Alcance:** backend. Este archivo fija el contrato que #2b-2 (`figma-conversation-domain-ui`)
> hereda sin volver a decidir nada de dominio. **Cero UI.**
> **Modo testing:** Strict TDD — `cd apps/backend && uv run pytest -v`. Integración con
> testcontainers (PostgreSQL real + RLS + JWT RS256 de fixture); auto-salteo local salvo
> `KB_REQUIRE_INTEGRATION=1`, gate ON en CI.
>
> **Resolución del question round (§Proposal question round), aplicada acá:**
> *Este bloque registra el estado al cierre de su ciclo. El contrato vigente vive en los requirements de abajo; donde difieran, manda el requirement.*
> - **Q1 — acción RBAC del renombrado: `Action.READ`.** Consistente con D3. Razón registrada: el
>   título de la conversación propia no es conocimiento compartido del proyecto, y la frontera real
>   es `owner_user_id` por RLS. Se declaraba como desvío para la lente de review.
>   **Puntero reapuntado (2026-09-08):** el requirement se renombró a
>   `renombrado-de-conversacion-propia-no-exige-permiso-nombrado` (renombre registrado abajo, en la
>   nota de `areas-niveles-proyectos-mvp1`), y ese requirement dice que **ya no es un desvío: es la
>   regla** — el renombrado autoriza con `require_scope()` sin permiso nombrado
>   (`api/routers/conversations.py:548`). O sea que este encabezado afirmaba lo contrario de su
>   propio cuerpo.
> - **Q2 — aislamiento por persona Y por proyecto.** Dos proyectos ⇒ dos listas separadas para la
>   misma persona. La ruta anidada de D4 lo implica y este archivo lo fija por escenario.
> - **Q5 — sin techo de turnos.** El detalle se acota con `limit` más un máximo duro; la paginación
>   por cursor queda diferida con esa razón registrada.
>
> **Fuera de alcance, con su razón ya registrada en la propuesta:** borrado de conversaciones,
> persistencia de feedback, titulado por LLM, provisioning de `users`, paginación por cursor y
> **cualquier archivo de `apps/frontend`**.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 7**: `compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo` -> `compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`; `listado-de-conversaciones-propias-por-proyecto-ordenado-por-actividad` -> `listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`; `rutas-de-conversacion-anidadas-bajo-projects` -> `rutas-de-conversacion-propia-sin-coleccion-en-el-path`; `renombrado-autoriza-con-action-read-desvio-declarado` -> `renombrado-de-conversacion-propia-no-exige-permiso-nombrado`; `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones` -> `autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones`; `compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection` -> `compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen`; `unica-ruta-destructiva-autorizada-con-action-read` -> `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`. **Modifico 11**: `compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`, `borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos`, `compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen`, `rutas-de-conversacion-propia-sin-coleccion-en-el-path`, `listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`, `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`, `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`, `detalle-de-conversacion-con-turnos-acotados-por-limit`, `renombrado-de-conversacion-propia-no-exige-permiso-nombrado`, `autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones`, `rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log`. **Agrego 2**: `el-titular-de-conjunto-vacio-alcanza-su-propio-historial`, `toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/conversation-endpoints/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `sesion-multipestana-y-proyectos-admin`** (carril Grande, archivado el 2026-10-05). **Modifico 1**: `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`.
> Delta de origen: `openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/conversation-endpoints/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/sesion-multipestana-y-proyectos-admin/archive-report` (Engram).
> Bloque copiado entero; sin ajustes de archivado.
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 3**: `rutas-de-conversacion-propia-sin-coleccion-en-el-path`, `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`, `la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`. **Agregó 2**: `el-turno-visible-expone-su-feedback`, `la-ruta-de-feedback-y-el-stream-siguen-las-reglas-de-las-rutas-propias`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/conversation-endpoints/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `usuarios-invitacion-y-borrado`** (carril Grande, UAT-54779 parte U-02b y P-11, archivado el 2026-10-23). **Modificó 1**: `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` (fila de `DELETE /users/{user_id}` en el inventario y su escenario).
> Delta de origen: `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/specs/conversation-endpoints/spec.md`. Evidencia, review (4R, espejo `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/usuarios-invitacion-y-borrado/archive-report` (Engram).
> Bloques copiados enteros del delta; sin ajustes de archivado (las marcas "a crear" se conservan como en el delta: los tests existen y el verify los corrió).

---

## Requirements

### Requirement: rutas-de-conversacion-propia-sin-coleccion-en-el-path

**Ninguna ruta de conversación propia MUST llevar una colección en el path.** Las seis rutas son:

| Método y ruta | Auth |
|---|---|
| `GET /conversations` | `require_scope()`, sin permiso nombrado |
| `GET /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `PATCH /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `DELETE /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `PUT /conversations/{conversation_id}/messages/{message_id}/feedback` | `require_scope()`, sin permiso nombrado |
| `POST /conversations/{conversation_id}/share` | `require_scope("compartir_conversaciones")` |

`GET /collections/{collection_id}/conversations` MUST NOT existir. No se renombra a `/areas/{area_id}/…`
ni a ninguna otra forma anidada: ver A3.4 (no hay pantalla que lo pida) y, aunque la hubiera, un
listado anidado sería la misma promesa que el listado por persona con un filtro, y **dos caminos con
la misma promesa son dos lugares donde divergir**.
(Previously: el texto normativo prohibía `GET /projects/{project_id}/conversations`; tras el rename
el segmento retirado es de COLECCIÓN, así que la prohibición se reformula sobre
`/collections/{collection_id}/conversations`.)

**Que las cinco sin permiso nombrado no exijan capacidad NO es una nota de desvío por ruta: es una
regla única.** El vocabulario vigente de autorización son las cinco factories —`require(permiso)`,
`require_org(permiso)`, `require_admin_subject()`, `require_admin_subject_many()`,
`require_scope(permiso opcional)`— y en las cinco rutas la demanda MUST ser `require_scope()` **sin**
permiso nombrado. El argumento **sobrevive entero**:
consultar, renombrar, votar o borrar **lo propio** MUST NOT exigir un permiso de escritura ni de
borrado. Un sujeto que sólo puede leer contenido tiene conversaciones, las nombra, las vota y las
borra; gatearlas con una capacidad lo dejaría con conversaciones imborrables e irrenombrables. Es el
mismo criterio —qué acota el radio, no qué palabra se nombra— que fija
`radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` más abajo.

**Por qué `require_scope()` y por qué las otras cuatro factories MUST NOT usarse acá.** `require()`
fail-cierra sin `project_id` y relajarlo está **prohibido**
(`general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed`), así que una ruta sin
colección en el path no puede usarla. `require_org()` es admin-only y encerraría el propio historial
de un Miembro detrás de un permiso de administración — modo de falla silencioso en la dirección peor,
porque queda verde para quien lo escribe (que prueba con token de admin) y 403 para todos los demás.
`require_admin_subject()` es la misma objeción, más fuerte, y `require_admin_subject_many()` (su
variante sobre un conjunto de colecciones de la query) también. Queda `require_scope()`, que resuelve el
`AccessProfile` contra la base antes de autorizar, no exige ningún `project_id` en ningún lado del
request, y **acepta un scope que resuelve vacío** — que es la propiedad de la que depende A3.2.

**La frontera del recurso es la RLS de propietario** (`org_id` + `owner_user_id`, `FORCE`), no una
decisión de autorización sobre una colección. `require_scope()` decide si el sujeto puede operar;
la política decide sobre qué filas. En la ruta de feedback, además, el turno MUST ser visible para
el lector (`answer-feedback §un-turno-no-votable-responde-404-indistinguible`).
(Previously, `streaming-e-hilo-de-conversacion`: eran **cinco** rutas, cuatro sin permiso nombrado;
no existía la ruta de feedback.)
(Previously: las rutas eran **cuatro** y todas MUST empezaban con `/projects/{project_id}/`, con el
fundamento de que una ruta sin `project_id` en el path *"daría 403 sistemático salvo construyendo
maquinaria RBAC nueva que consulte la base antes de autorizar"* — maquinaria que `require_scope()`
ya provee. La columna **Auth** enunciaba las cuatro como `Action.READ`, un enum retirado por PR2b.
Luego el listado se desanidó y quedaron **cinco** rutas, cuatro anidadas con `require()` más
`GET /conversations` con `require_scope()`; A3 desanida las cuatro restantes, retira el listado por
colección y unifica la factory. El requirement
`autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`, que este bloque había dejado
para "su propio cambio", entra en este delta bajo su nombre nuevo.)

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail de `project_id` opcional
MUST seguir en verde sin modificarse, y el guardrail generalizado —todo endpoint protegido usa
exactamente una de `require()` / `require_org()` / `require_admin_subject()` /
`require_admin_subject_many()` / `require_scope()`, nunca ninguna— MUST cubrir las seis rutas.

#### Scenario: las seis rutas de conversación existen sin ningún segmento de colección (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen `GET /conversations`, `GET|PATCH|DELETE /conversations/{conversation_id}`,
  `PUT /conversations/{conversation_id}/messages/{message_id}/feedback` y
  `POST /conversations/{conversation_id}/share`
- **AND** ninguna de las seis contiene el segmento `{project_id}` ni `{collection_id}`
- _Verificación pytest:_ `test_conversation_routes_carry_no_collection_segment` — test EXISTENTE,
  **cuerpo modificado** (seis rutas)

#### Scenario: no queda ninguna ruta de conversación anidada bajo collections (A3)

Control negativo del anterior. Sin él, **agregar** las rutas y **dejar** las anidadas pasa el
escenario de arriba entero, y el 403 que A3.2 cierra sigue vivo por la ruta vieja.

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo path empieza con `/collections/{collection_id}/`
- **THEN** ninguna de ellas es de conversación — sólo quedan las de `sources`
- _Verificación pytest:_ `test_no_conversation_route_remains_under_the_collections_prefix` — test
  EXISTENTE, sin cambios

#### Scenario: las seis autorizan con require_scope y ninguna con require (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se lee la factory de autorización de cada una de las seis rutas de conversación
- **THEN** las seis usan `require_scope`
- **AND** cinco de ellas no declaran ningún `permission_key`, y `POST …/share` declara
  `compartir_conversaciones`
- **AND** ninguna usa `require`, `require_org` ni `require_admin_subject`
- _Verificación pytest:_ `test_conversation_routes_all_authorize_with_require_scope` — test EXISTENTE,
  **cuerpo modificado** (seis rutas)

#### Scenario: el listado por persona no exige ser administrador

Este escenario existe porque el modo de falla es silencioso en la dirección equivocada: cablear la
ruta con `require_org()` la deja verde para quien la escribe —que suele probar con un token de
admin— y 403 para todos los demás.

- **GIVEN** un JWT de un Miembro de área **sin** ningún permiso de administración, con una
  conversación propia
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y la conversación aparece
- _Verificación pytest:_ `test_person_scoped_list_does_not_require_an_admin_subject`

#### Scenario: el guardrail de project_id opcional sigue en verde

- **GIVEN** las rutas de conversación después de este cambio
- **WHEN** corre el guardrail existente sobre todos los endpoints protegidos
- **THEN** pasa sin modificaciones: ninguna ruta admite `project_id` opcional
- _Verificación pytest (existente, sin renombrar):_ `test_no_protected_endpoint_allows_optional_project_id`

### Requirement: guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion

RLS filtra 0 filas cuando el GUC de usuario está vacío (fail-closed correcto para contención), pero
el **fallo ruidoso corresponde al borde**. Por lo tanto MUST existir una guarda explícita, en un
único lugar de la capa `api/`, que rechace un `claims.sub` vacío **ANTES de abrir la transacción**,
con el mismo criterio fail-closed que `_resolve_collection_id` le da a `collection_id=""`.

La guarda MUST aplicarse a los **ocho** handlers que leen, escriben o borran conversaciones: las
**seis** rutas de conversación, `POST /query` y `POST /query/stream`. MUST responder 403 en
`application/problem+json` —en `/query/stream`, antes de abrir el stream— y MUST NOT ejecutar ningún
SQL de negocio antes de rechazar. Así "una política que raje donde su hermana filtra" deja de ser
posible: el caso ruidoso nunca llega a la base.

**La guarda MUST vivir en las factories, no en los routers, y por eso el desanidado no la mueve.**
Las cinco factories la tienen —`require_scope()` incluida (`rbac.py::require_scope`, el
`if not claims.sub` de su `_dep`)—, así que cambiar de
`require()` a `require_scope()` conserva la cobertura sin copiarla. Copiarla por router serían N
copias mañana, y quien se olvide de una embarca un artefacto de RLS en vez de un 403.
(Previously, `streaming-e-hilo-de-conversacion`: la guarda cubría **seis** handlers —las cinco rutas
de conversación y `POST /query`—; no existían la ruta de feedback ni `POST /query/stream`.)
(Previously: la guarda cubría **cinco** handlers —las **cuatro** rutas anidadas más `POST /query`— y
el escenario positivo invocaba `GET /projects/{project_id}/conversations`, una ruta que A3 retira.)

Para el borrado la guarda es además lo que evita el peor caso: un `sub` vacío que llegara a la base
haría que la compuerta del borrado no matcheara y el caller recibiría un 404 sobre una conversación
que **sí** es suya.

#### Scenario: un sub vacío es rechazado con 403 antes de tocar la base

- **GIVEN** un JWT válido cuyo claim `sub` es la cadena vacía
- **WHEN** se invoca cada una de las ocho rutas (las seis de conversación, `POST /query` y `POST /query/stream`)
- **THEN** la respuesta es HTTP 403 en formato `application/problem+json`, y en `/query/stream` no se emite ningún evento
- **AND** no se ejecutó ningún statement de negocio contra PostgreSQL (verificado con un espía de
  statements: sólo pudo correr, como máximo, el arranque de la conexión)
- **AND** en el caso del `DELETE`, ninguna fila de `conversations` ni de `conversation_messages` fue
  eliminada, y en el del `PUT` de feedback ningún voto cambió
- _Verificación pytest:_ `test_empty_sub_claim_returns_403_before_opening_transaction` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, ocho rutas)

#### Scenario: un sub presente no es afectado por la guarda

Control positivo, sin el cual una guarda que rechace **todo** pasa el escenario de arriba entero.

- **GIVEN** un JWT válido con `sub` no vacío
- **WHEN** se invoca `GET /conversations`
- **THEN** la respuesta es HTTP 200
- _Verificación pytest:_ `test_non_empty_sub_claim_passes_the_edge_guard` — test EXISTENTE, sin cambios

### Requirement: listado-de-conversaciones-propias-por-persona-ordenado-por-actividad

`GET /conversations` MUST devolver HTTP 200 con la proyección angosta de la capacidad
`conversation-persistence`: cada elemento con exactamente `id`, `title`, `updated_at`,
`message_count`, `project_id` —el agrupador personal, `null` cuando la conversación no está
agrupada—, el **eje de alcance** —`scope_kind` (`"general" | "selection"`) y
`scope_entries: [{area_id, area_name, sensitivities}]`, vacío en modo General, con `sensitivities`
`null` para un área completa, en el **orden persistido**— y `access_state`
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`). Ordenados por
`updated_at DESC` — y el orden lo mantiene la base, no el cliente. El
mismo esquema es el cuerpo del renombrado (`PATCH`), que devuelve esa misma proyección. MUST NOT
incluir ningún identificador de colección
(`query-scope-selection §la-seleccion-viaja-como-pares-area-sensibilidad-y-nunca-como-colecciones`).

**El eje de alcance viaja porque la pantalla lo muestra por fila, y sin él no es construible.** El
historial del sidebar y el detalle de proyecto rotulan **cada** conversación con su alcance (Figma
`2395:20846`, P7). Cada `area_name` MUST resolverse del lado del servidor, en la misma consulta del
listado y sin N+1, como fija `conversation-persistence`: el cliente **no puede** resolverlo contra un
catálogo, porque el único que existe (`GET /areas`) está gateado contra un permiso de Admin
(`api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`) y el sidebar lo usa todo
usuario. Resolverlo acá cuesta **cero** requests extra: la etiqueta llega en la misma respuesta que
la fila.

**`scope_entries` MUST estar presente siempre, vacío en modo General.** MUST NOT omitirse ni
venir ausente: un campo ausente hace indistinguible "es General" de "el servidor no lo mandó", que es
el mismo criterio por el que `project_id` es `null` explícito y no opcional.

**El nombre del PROYECTO no viaja, y es deliberado.** La fila lleva `project_id` y el cliente
resuelve su nombre contra el catálogo que ya carga: los proyectos personales son del propio
solicitante, así que ese catálogo es completo **por construcción** y no necesita un permiso que un
Miembro no tenga. Es la asimetría con `area_name`, y la razón es la alcanzabilidad del catálogo, no
una preferencia de estilo.

El parámetro `limit` MUST tener default y **máximo duro**, siguiendo el precedente `top_k`
(`gt=0, le=100`): fuera de rango MUST responder 422 en `application/problem+json`. No hay techo de
turnos ni paginación por cursor en este lote (Q5, diferido con razón registrada).

**El aislamiento es POR PERSONA.** La lista MUST contener todas las conversaciones cuyo
`owner_user_id` es el `sub` del solicitante, **cualquiera sea su alcance**: una selección de una o
varias áreas, el modo General, o agrupadas en un Proyecto personal — incluidas las bloqueadas por
`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`. La respuesta MUST NOT
incluir conversaciones de otro dueño, ni siquiera dentro de la misma organización. Es el *historial
general del usuario* que UC-P3 y UC-P4 nombran como el lugar al que una conversación **vuelve**
cuando sale de un proyecto.

**La colección MUST NOT ser un filtro del listado, ni una partición (A3).** El listado MUST NOT
aceptar ningún parámetro de colección. Dos razones, y la primera basta:

1. **No hay columna que filtrar.** `conversations.collection_id` se retiró en
   `consulta-multi-area-coleccion`; antes ya era un eje que envejecía hacia cero, porque `/query`
   nunca la escribía (Addendum 2) — la clase R1 de estructura inerte que este repo ya registró.
2. **No tiene consumidor.** Ninguna pantalla del corpus se organiza por carpeta de sensibilidad. La
   premisa *"la pantalla de un área lo necesita"* era falsa; ver A3.4.

**El área tampoco es un filtro en este cambio, y se declara para que apply no lo invente (A3).** El
listado MUST NOT aceptar un parámetro de área. El área viaja como **etiqueta por fila** (las entradas
del eje de alcance, arriba), que es lo único que el corpus pide; no hay ningún requirement, caso de
uso ni frame que pida un historial filtrado por área. Agregarlo ahora sería sustituir un eje inerte
por otro. Cuando llegue la pantalla que lo pida, entra con ella y con el índice que lo sirva.

**El agrupador personal es el ÚNICO filtro del listado.** MUST aceptar un filtro por proyecto
personal; presente, MUST devolver sólo las conversaciones agrupadas en ese proyecto; ausente, MUST
NOT restringir por proyecto. MUST NOT tratarse como un eje de autorización: un proyecto ajeno no
puede devolver nada, porque toda fila alcanzable ya está acotada por `owner_user_id`.

**Por qué ese filtro es necesario y filtrar del lado del cliente NO es equivalente.** Dos razones,
las dos verificables en el corpus:

1. **Este mismo cambio ya creó el índice que lo sirve, y hoy no hay consulta que lo camine.**
   `conversation-persistence §indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`
   ADDED `ix_conversations_project_activity` sobre `(org_id, owner_user_id, project_id,
   updated_at DESC)` parcial, y dice textualmente que *"sirve el detalle de un Proyecto personal, que
   es una consulta distinta"*. Sin este filtro esa consulta no existe en ninguna ruta: es estructura
   inerte, el mismo defecto que el repo ya registró como R1.
2. **El techo duro de `limit` hace que el filtrado en cliente omita en silencio.** `limit` tiene
   máximo duro 100 y no hay paginación por cursor (Q5, diferido). Una persona con más de 100
   conversaciones que abra el detalle de un proyecto vería sólo las que entraron en la página, sin
   nada que lo indique. Una pantalla que omite en silencio es peor que una ausente.

**Fuera de alcance, declarado para que apply no lo invente:** no hay filtro de "sin agrupar", no hay
filtro por colección y no hay filtro por área. Las conversaciones que salen de un proyecto ya vuelven
al listado sin filtro, que es lo que UC-P3 y UC-P4 piden.
(Previously: el eje de scope por fila era `scope_kind`, `area_id` y `area_name` —un único área, los
dos últimos `null` en General—, y el aislamiento mencionaba "el modo General (`collection_id IS
NULL`)". Antes: el aislamiento era *"por persona **y** por proyecto"*, el `project_id` del path era
obligatorio y particionaba el resultado —*"dos proyectos ⇒ dos listas disjuntas"*—, y una
conversación con `collection_id IS NULL` no aparecía en ningún listado de ninguna colección; el
requirement autorizaba con `Action.READ` sobre la colección del path. Cada elemento llevaba
**exactamente cuatro** campos y luego cinco, con `project_id`; y hasta A3 el listado aceptaba **dos**
filtros —colección y proyecto personal—.)

#### Scenario: listado devuelve la proyección angosta ordenada por actividad

- **GIVEN** un JWT válido y tres conversaciones propias con distintos `updated_at`
- **WHEN** `GET /conversations`
- **THEN** HTTP 200
- **AND** cada elemento tiene exactamente las claves `id`, `title`, `updated_at`, `message_count`,
  `project_id`, `scope_kind`, `scope_entries` y `access_state`
- **AND** el orden es `updated_at` descendente
- _Verificación pytest:_ `test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`
  — test EXISTENTE, **cuerpo modificado** (`scope_entries` y `access_state` reemplazan a
  `area_id`/`area_name`)

#### Scenario: las entradas viajan resueltas y la fila General trae un arreglo vacío

Sin esta pareja, la enumeración de claves de arriba la pasa igual un arreglo cableado a vacío
—y también la pasa una respuesta a la que le **falta** la fila General, porque el escenario no cuenta
filas.

- **GIVEN** dos conversaciones propias, una con `[Tecnología:toda, Marketing:{C}]` y otra en modo General
- **WHEN** `GET /conversations`
- **THEN** la respuesta trae **dos** elementos
- **AND** la primera trae `scope_kind == "selection"` y dos `scope_entries` en ese orden:
  `Tecnología` con `sensitivities: null` y `Marketing` con `sensitivities: ["confidencial"]`, cada
  una con su `area_name` real
- **AND** la General trae `scope_kind == "general"` y `scope_entries` **presente** y vacío
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_conversations_resolves_entry_area_names_and_keeps_general_rows_with_no_entries` —
  **reapuntado** desde `test_list_conversations_resolves_area_name_and_keeps_general_rows_with_null`

#### Scenario: el JSON declara el arreglo de entradas incluso en General

- **GIVEN** una conversación propia en modo General
- **WHEN** `GET /conversations` y se inspeccionan las claves del elemento en el JSON crudo
- **THEN** la clave `scope_entries` está presente, con valor `[]`
- _Verificación pytest:_ `test_list_conversations_emits_the_entries_key_as_an_empty_array_not_omitted`
  — **reapuntado** desde `test_list_conversations_emits_area_keys_as_explicit_null_not_omitted`

#### Scenario: project_id viaja por fila y distingue agrupada de no agrupada

Sin esta pareja, un `project_id` cableado a `null` pasa el escenario de arriba exactamente igual que
la implementación correcta, y UC-P3 sigue sin poder ofrecer "quitar" desde el historial.

- **GIVEN** dos conversaciones propias, una agrupada en el proyecto personal `p-1` y otra sin agrupar
- **WHEN** `GET /conversations`
- **THEN** la fila de la agrupada trae `project_id == "p-1"` y la de la otra trae `project_id: null`
- **AND** el renombrado de la agrupada (`PATCH`) devuelve un cuerpo con el mismo `project_id`
- _Verificación pytest:_ `test_list_rows_carry_project_id_null_when_ungrouped_and_set_when_grouped`

#### Scenario: el filtro por proyecto personal devuelve sólo las de ese proyecto

- **GIVEN** conversaciones propias en el proyecto `p-1`, en `p-2` y una sin agrupar
- **WHEN** se pide el listado filtrado por `p-1` y luego por `p-2`
- **THEN** cada respuesta contiene exactamente las de su propio proyecto
- **AND** la conversación sin agrupar no aparece en ninguna de las dos
- _Verificación pytest:_ `test_list_conversations_project_filter_returns_only_that_project`

#### Scenario: el listado sin filtro de proyecto es superconjunto estricto del filtrado

Control positivo del anterior: sin él, una implementación que ignore el filtro y una que lo aplique
siempre pasan el escenario de arriba por caminos distintos, y ninguna se distingue de la correcta.

- **GIVEN** las mismas conversaciones
- **WHEN** se pide `GET /conversations` sin filtro de proyecto y luego filtrado por `p-1`
- **THEN** la respuesta sin filtro contiene **todas**, incluidas las de `p-2` y la sin agrupar
- **AND** la filtrada contiene sólo las de `p-1`
- _Verificación pytest:_ `test_unfiltered_list_is_a_strict_superset_of_the_project_filtered_one`

#### Scenario: el listado no acepta ningún parámetro de colección ni de área (A3)

Control negativo del retiro. Sin él, dejar el parámetro de colección cableado y sin documentar pasa
todos los escenarios de arriba, y el eje inerte sobrevive.

- **GIVEN** el esquema de la ruta `GET /conversations` después de este cambio
- **WHEN** se enumeran sus parámetros de query
- **THEN** están `limit` y el filtro por proyecto personal, y **ninguno más**
- **AND** una request que envíe un parámetro de colección o de área MUST NOT alterar el resultado
- _Verificación pytest:_ `test_list_conversations_accepts_no_collection_or_area_parameter`

#### Scenario: filtrar por un proyecto ajeno devuelve vacío, no contenido ajeno

- **GIVEN** un proyecto personal de otra persona de la misma organización, con conversaciones
  agrupadas en él
- **WHEN** el solicitante pide el listado filtrado por el id de ese proyecto
- **THEN** HTTP 200 con cero elementos — nunca 403, y nunca una fila ajena
- _Verificación pytest:_ `test_filtering_by_a_foreign_project_returns_an_empty_list`

#### Scenario: el listado filtrado por proyecto camina el índice parcial

Sin este escenario, `ix_conversations_project_activity` sigue siendo estructura inerte: existe, su
definición se verifica, y ninguna consulta lo usa.

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona, una parte agrupada en `p-1`,
  y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado filtrada por `p-1`
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_project_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_project_filtered_list_plan_scans_the_partial_project_activity_index`

#### Scenario: limit fuera de rango responde 422

- **GIVEN** un JWT válido
- **WHEN** `GET /conversations?limit=0` y luego con `limit=101`
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_limit_out_of_range_returns_422` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: una conversación General aparece en el listado de su dueño

Es la razón por la que el eje del listado se movió, y es el escenario que hace operable a la unidad
3.5: sin él, `/query` en modo General crea una fila que ninguna pantalla puede volver a producir y el
usuario la pierde en cuanto recarga.

- **GIVEN** una conversación propia en modo General
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y esa conversación está en la lista
- **AND** el mismo `id` resuelve en el detalle, el `PATCH` de título y el `DELETE`
- _Verificación pytest:_ `test_a_general_conversation_appears_in_its_owners_list` — test EXISTENTE,
  **fixture modificado** (ya no siembra `collection_id`)

#### Scenario: el listado devuelve filas de todo alcance, sin partición (A3)

La propiedad que fijaba la partición por colección se retiró con el eje; lo que queda es la
propiedad opuesta y verificable: que el alcance **no** acote nada.

- **GIVEN** tres conversaciones propias: una con `[Tecnología:toda]`, otra con `[Marketing:{C}]` y una
  tercera en modo General
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y las **tres** están en la respuesta
- _Verificación pytest:_ `test_list_conversations_returns_rows_of_every_scope_without_partition` —
  **reapuntado** desde `test_list_conversations_returns_rows_of_every_collection_and_of_none`, cuyo
  fixture sembraba filas legacy con `collection_id`, columna retirada

#### Scenario: una conversación bloqueada sigue en el listado

- **GIVEN** una conversación propia y una recibida por compartir, cuyos detalles hoy responden
  bloqueados
- **WHEN** `GET /conversations`
- **THEN** las dos aparecen con su `title` original —sin ningún texto agregado por el servidor—, su
  `message_count` sin cambios y `access_state == "blocked"`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_blocked_conversation_stays_in_the_list_with_its_title_and_count`

#### Scenario: el listado no incluye conversaciones de otro dueño de la misma organización

- **GIVEN** dos personas de la misma organización con conversaciones propias
- **WHEN** cada una hace `GET /conversations`
- **THEN** ninguna ve los `id` de la otra
- _Verificación pytest:_ `test_list_conversations_excludes_other_owners_same_org` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: sin token responde 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** `GET /conversations`
- **THEN** HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_without_token_returns_401` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: el listado sin filtro sigue caminando el índice por persona

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado sin filtro
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_owner_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_list_conversations_plan_scans_activity_index_without_aggregate_node` —
  test EXISTENTE, sin cambios (`conversation-persistence` ya lo declara así). _Nota de apply
  (B2b):_ el cuerpo sólo cambió en el diccionario de binds (`readable` entra, el `collection_id`
  sobrante sale) porque la sentencia ahora liga el conjunto legible; la aserción —cadena externa
  `Limit → … → Index Scan` sin `Aggregate`— no cambió y sigue verde: las entradas y los conteos
  de `access_state` son subconsultas escalares (`SubPlan`), evaluadas sólo para las filas que
  pasan el `LIMIT`. Lo mismo vale para el escenario del índice parcial de arriba.

### Requirement: detalle-de-conversacion-con-turnos-acotados-por-limit

`GET /conversations/{conversation_id}` MUST autorizar con `require_scope()` sin permiso nombrado y
devolver HTTP 200 con la conversación y sus turnos ordenados por `turn_index ASC`. MUST aceptar
`limit` (con default y máximo duro, mismo criterio que el listado) y `before` para acotar la
ventana; fuera de rango MUST responder 422. Cada turno MUST evaluarse contra el acceso actual del
lector, y la visibilidad de cada turno y el `access_state` MUST seguir
`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`.

El detalle MUST traer además `scope`: `kind` (`"general" | "selection"`) y
`entries: [{area_id, area_name, sensitivities, available}]` en el orden persistido, donde
`available` se calcula **en cada lectura** con el perfil del lector y las mismas reglas de
`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`. Es lo que pinta el selector de
solo lectura y lo que habilita o no el composer (`chat-query
§selector-area-de-consulta-en-una-conversacion-existente`).
(Previously: la ruta era `GET /projects/{project_id}/conversations/{conversation_id}` y autorizaba
con `Action.READ` —enum retirado por PR2b—; A3 retira el segmento de colección y fija la factory
vigente. Hasta `consulta-multi-area-coleccion` todo turno se emitía completo, sin re-evaluar el
acceso del lector.)

Cada turno **visible** MUST emitir **los dos** campos de confianza —`confidence` y
`retrieval_agreement`— con el mismo valor: `confidence` está deprecado pero **no se puede dejar de
emitir** (`api/schemas/query.py:84-103` documenta la cadena de fallo exacta y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija). Un turno fallido MUST aparecer con
`answer: null` en vez de omitirse (Q4).

El detalle MUST devolver la ventana **más reciente** de turnos, no la más vieja. El orden de
SALIDA es `turn_index ASC`, pero la ventana que se acota con `limit` MUST ser la del final de la
conversación: abrir una conversación larga por sus turnos más viejos obliga al usuario a paginar
hasta donde estaba.

#### Scenario: el detalle devuelve los turnos en orden ascendente

- **GIVEN** una conversación propia con tres turnos
- **WHEN** `GET /conversations/{id}`
- **THEN** HTTP 200 y los turnos vienen ordenados por `turn_index` ascendente
- _Verificación pytest:_ `test_get_conversation_detail_returns_turns_ordered_by_turn_index_asc` —
  test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: la ventana acotada es la más reciente, no la más vieja

Este escenario existe porque el anterior **no puede fallar por la razón que importa**. Con tres
turnos sembrados y un `limit` por default mayor que tres, `ORDER BY turn_index ASC LIMIT` y
`ORDER BY turn_index DESC LIMIT` seguido de invertir la tupla devuelven exactamente lo mismo. La
propiedad que distingue las dos implementaciones es `turnos > limit`, y ningún escenario la
ejercitaba.

Se pasa un `limit` explícito y pequeño en vez de sembrar `limit + 1` turnos con el default: una
fixture de 51 filas es lenta y la propiedad que hace falta es la relación entre las dos
cantidades, no un conteo absoluto.

- **GIVEN** una conversación propia con **tres** turnos, `turn_index` **0, 1 y 2**
- **WHEN** `GET /conversations/{id}?limit=2`
- **THEN** la respuesta trae los turnos `turn_index` **1 y 2**, en ese orden — los **dos últimos**
  de los tres sembrados
- **AND** MUST NOT traer el turno `turn_index` 0
- _Verificación pytest:_ `test_detail_window_is_the_most_recent_turns_not_the_oldest` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)
- _Nota:_ una implementación con `ORDER BY turn_index ASC LIMIT 2` devolvería los turnos 0 y 1 y
  fallaría este escenario, que es exactamente su propósito
- _Numeración:_ `turn_index` es **base 0** — el agregado del `INSERT` es
  `COALESCE(MAX(m.turn_index) + 1, 0)`, así que el primer turno de una conversación es 0. El
  escenario se enuncia además de forma posicional ("los dos últimos de los tres sembrados") para que
  la intención sobreviva si la base cambiara. Si la fixture siembra a través del adaptador obtiene
  0/1/2 sola; si siembra por SQL crudo MUST fijar esos valores explícitamente

#### Scenario: cada turno emite confidence y retrieval_agreement

- **GIVEN** una conversación con un turno visible persistido con `confidence = 0.78`
- **WHEN** se consulta el detalle
- **THEN** el turno trae `confidence` y `retrieval_agreement`, los dos presentes y con el mismo valor
- _Verificación pytest:_ `test_detail_turn_emits_both_confidence_and_retrieval_agreement` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: un turno fallido aparece con answer nulo

- **GIVEN** una conversación con un turno persistido con `answer = NULL`
- **WHEN** se consulta el detalle
- **THEN** ese turno aparece en la lista con `answer: null` y su `turn_index` en la secuencia
- _Verificación pytest:_ `test_detail_includes_failed_turn_with_null_answer` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: limit fuera de rango en el detalle responde 422

- **GIVEN** un JWT válido y una conversación propia
- **WHEN** se consulta el detalle con `limit=0` y luego con un `limit` por encima del máximo duro
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_detail_limit_out_of_range_returns_422` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: el dueño sin ninguna colección autorizada puede abrir lo suyo (A3)

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia de dos turnos nacida en modo General, sin citas
- **WHEN** `GET /conversations/{id}`
- **THEN** HTTP 200 con los dos turnos completos — nunca 403 — y `access_state == "ok"`
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_owner_with_an_empty_authorized_set_can_open_their_own_conversation`

#### Scenario: el detalle marca cada entrada del alcance como disponible o no

- **GIVEN** una conversación con `[Tecnología:toda, Marketing:{C}]` cuyo lector perdió `(Marketing, C)`
- **WHEN** `GET /conversations/{id}`
- **THEN** `scope.kind == "selection"` y `scope.entries` trae `Tecnología` con `available: true` y
  `Marketing` con `available: false`, en ese orden y con sus `area_name`
- **AND** al devolverle el grant, la lectura siguiente trae las dos con `available: true`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_detail_scope_entries_report_availability_computed_on_each_read`

### Requirement: renombrado-de-conversacion-propia-no-exige-permiso-nombrado

`PATCH /conversations/{conversation_id}` MUST aceptar `{ "title": ... }` y devolver HTTP 200 con la
conversación actualizada.

**Autoriza con `require_scope()` SIN permiso nombrado, y eso ya no es un desvío: es la regla.**
Razón: un permiso de escritura en este código gatea cambios al **conocimiento compartido** (fuentes,
documentos); el título de la conversación propia no es conocimiento compartido. La frontera real es
`owner_user_id` y la impone la base con RLS, no el código de aplicación. Exigir un permiso de
escritura dejaría a un sujeto de sólo lectura con conversaciones que no puede titular. Se lee junto a
`autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones`, que lo enuncia para las
cinco rutas más `POST /query`.
(Previously: la ruta era `PATCH /projects/{project_id}/conversations/{conversation_id}`, y el
requirement decía *"Autoriza con `Action.READ`, y esto es un desvío declarado (Q1/D5)"* nombrando
`Action.WRITE` y el rol `viewer`. El enum `Action` fue retirado por PR2b —`grep "class Action"
apps/backend/src/` devuelve cero, verificado— y la escalera monótona que lo sostenía no existe: el
desvío por ruta ya había sido reemplazado por una regla única. A3 retira además el segmento de
colección del path.)

`title` MUST validarse: no vacío después de recortar espacios y con el mismo máximo de largo que el
título derivado; violarlo MUST responder 422 en `application/problem+json`. El renombrado MUST
actualizar `updated_at` por el trigger, sin que el escritor lo mencione. El cuerpo de la respuesta
MUST ser la misma proyección angosta del listado.

#### Scenario: renombrar la conversación propia devuelve 200 con el título nuevo

- **GIVEN** un JWT con rol `analyst` y una conversación propia
- **WHEN** `PATCH /conversations/{id}` con `{"title": "Onboarding RRHH"}`
- **THEN** HTTP 200 y el body trae `title == "Onboarding RRHH"`
- **AND** `updated_at` quedó mayor que su valor anterior
- _Verificación pytest:_ `test_patch_conversation_title_returns_200_with_new_title` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: renombrar sube la conversación al tope de la lista — efecto aceptado, no bug

El trigger `BEFORE UPDATE` no distingue qué columna cambió, así que el `PATCH` de título mueve
`updated_at` igual que un turno nuevo y la conversación renombrada pasa al tope del orden
`updated_at DESC`. **Se acepta y se fija por escenario.**

Se acepta porque suprimirlo exigiría deshabilitar el trigger en ese statement — exactamente la
clase de cosa que cada escritor tendría que recordar, que es la razón textual por la que el
precedente (`sources_set_updated_at`) eligió un trigger en vez de un `SET` por statement.

Se fija por escenario porque sin él el comportamiento parece un defecto: quien mire la lista del
sidebar va a ver una conversación vieja saltar al tope tras un renombrado y no va a tener forma de
saber si es intencional.

- **GIVEN** dos conversaciones propias, la A con `updated_at` más viejo que la B
- **AND** el listado devuelve `[B, A]`
- **WHEN** `PATCH` del título de **A**
- **AND** se vuelve a pedir el listado
- **THEN** el orden es `[A, B]`
- _Verificación pytest:_ `test_rename_lifts_conversation_to_top_of_activity_order` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: un sujeto sin ningún permiso de escritura puede renombrar su propia conversación

- **GIVEN** un JWT de un Miembro de área sin ningún `permission_key` de gestión de contenido, y una
  conversación propia
- **WHEN** `PATCH /conversations/{id}` con un título válido
- **THEN** HTTP 200 — esta es exactamente la capacidad que la ausencia de permiso nombrado preserva
  y que exigir una capacidad habría negado
- _Verificación pytest:_ `test_patch_conversation_title_without_any_write_permission_returns_200` —
  **reapuntado** desde `test_patch_conversation_title_with_viewer_role_returns_200`

#### Scenario: un título vacío o sólo espacios responde 422

- **GIVEN** un JWT válido y una conversación propia
- **WHEN** `PATCH` con `{"title": "   "}` y luego con un título por encima del máximo de largo
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- **AND** el título persistido no cambió
- _Verificación pytest:_ `test_patch_conversation_invalid_title_returns_422_and_does_not_change_row`
  — test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: el dueño sin ninguna colección autorizada puede renombrar lo suyo (A3)

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia nacida en modo General
- **WHEN** `PATCH /conversations/{id}` con un título válido
- **THEN** HTTP 200 — nunca 403
- _Verificación pytest (integración, Postgres real):_
  `test_owner_with_an_empty_authorized_set_can_rename_their_own_conversation`

### Requirement: conversacion-invisible-por-rls-responde-404-no-403

Una conversación de otro dueño es **invisible** bajo RLS. La respuesta correcta es **404, no 403**:
un 403 confirmaría que la fila existe y convertiría el endpoint en un oráculo de existencia sobre
conversaciones ajenas. MUST aplicarse a las cuatro rutas de conversación —incluido el borrado— y al
`conversation_id` recibido por `POST /query`.

En el borrado la regla tiene una obligación extra: una conversación invisible MUST responder 404
**y MUST NOT destruir nada**. Un 404 que igual borró es peor que un 403.

**Precisión para no contradecir el corpus vigente:** `api-endpoints`
(`coleccion-invisible-retorna-403`, renombrado desde `proyecto-invisible-retorna-403` en ADR-040
rename-restante) unifica en **403** el caso del `collection_id`, y eso **no cambia** —
ahí la frontera es la membresía en el conjunto de colecciones resuelto, resuelta antes de tocar la base, y devolver
404 filtraría la existencia de colecciones de otra organización. Las dos reglas conviven porque
protegen recursos distintos: `collection_id` fuera del conjunto resuelto ⇒ 403; `conversation_id` invisible bajo
RLS ⇒ 404.

Un `conversation_id` que no existe y un `conversation_id` que existe pero es de otro dueño MUST ser
**indistinguibles** desde afuera. En el borrado se agrega un tercer caso indistinguible: un
`conversation_id` **ya borrado**.

#### Scenario: la conversación de otro dueño responde 404

- **GIVEN** dos personas de la misma organización, y una conversación del dueño B
- **WHEN** el dueño A hace `GET` y luego `PATCH` sobre ese `conversation_id`
- **THEN** las dos respuestas son HTTP 404 en formato `application/problem+json`
- **AND** el título de la conversación de B no cambió
- _Verificación pytest:_ `test_other_owner_conversation_returns_404_on_get_and_patch`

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
- _Verificación pytest:_ `test_nonexistent_and_foreign_conversation_are_indistinguishable`

#### Scenario: inexistente, ajena y ya borrada son indistinguibles en el borrado

- **GIVEN** un UUID inexistente, el UUID de una conversación ajena y el UUID de una conversación
  propia que ya fue borrada
- **WHEN** se hace `DELETE` sobre los tres
- **THEN** las tres respuestas tienen status 404 y el mismo cuerpo problem+json salvo por campos no
  discriminantes
- _Verificación pytest:_ `test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable`

(El escenario "un project_id fuera de los claims sigue respondiendo 403" que vivía acá se retira,
registrado como REMOVED por `adr-040-rename-restante`: la ruta que afirmaba (`GET
/projects/proj-9/conversations`) la retiró A3 desde antes de este rename —este mismo requirement,
dos párrafos arriba, dice que NO existe—, `claims.project_ids` se retiró en PR2b, y su verificador
citado, `test_conversation_route_with_foreign_project_id_returns_403`, no existe como `def` en
ningún archivo de test. El test real es `test_a_foreign_collection_no_longer_gates_a_conversation_route`
y prueba la propiedad OPUESTA: un caller sin ninguna colección en su conjunto SÍ llega a su propio
historial con 200, porque el filtro por colección se retiró junto con la ruta anidada. La propiedad
de 403-por-colección-fuera-de-conjunto para RUTAS DE COLECCIÓN —no de conversación— sigue cubierta,
sin cambios, por `api-endpoints §coleccion-invisible-retorna-403`.)

---

### Requirement: esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id

Los esquemas de respuesta de `api/schemas/conversations.py` MUST NOT incluir `owner_user_id` ni
`org_id` en ninguna de las tres rutas, por el mismo criterio que ya fija
`contrato-completo-post-query-json-schema` ("MUST NOT incluir campos privados como `org_id`") y por
la razón registrada en `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion`:
`owner_user_id` es el identificador de usuario de la KB y no tiene ninguna necesidad de producto del
lado del cliente — la UI no filtra por dueño porque no puede ver lo ajeno.

(Previamente este requirement se llamaba `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id`
y hablaba de `owner_sub` como "identificador de sujeto del IdP".)

#### Scenario: ninguna respuesta de conversación filtra identidad ni tenant

- **GIVEN** respuestas 200 de las tres rutas de conversación
- **WHEN** se inspeccionan los cuerpos JSON, incluidos los objetos anidados de turno
- **THEN** ninguna clave `owner_user_id` ni `org_id` aparece en ningún nivel
- _Verificación pytest:_ `test_conversation_responses_omit_owner_user_id_and_org_id`

---

### Requirement: handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio

Cada handler de conversación MUST seguir el patrón de composition root ya probado en
`routers/query.py` y `routers/sources.py`, en este orden:

1. Autorizar con `require_scope()` —sin permiso nombrado en las cuatro rutas de conversación propia (`api/routers/conversations.py:452`, `:504`, `:548`, `:616`) y con `require_scope("compartir_conversaciones")` en la de compartir (`:875`)— y aplicar la guarda de `sub` vacío (ver
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`).
   (Previously: decía *"Autorizar con `require(Action.READ)`"*. Era la última isla del enum retirado en este archivo, y la peor de todas por estar dentro de una **receta que apply copia**: el mismo spec ya se había corregido más abajo, en `§compartir-...` y en `§autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones`.)
2. Abrir sesión y transacción (`async with sm() as session: async with session.begin():`).
3. Obtener la conexión (`conn = await session.connection()`).
4. `await set_tenant_guc(conn, claims)` — **antes de cualquier SQL de negocio**.
5. Construir el adaptador de conversación por-request sobre esa conexión.
6. Invocar el método del puerto.
7. Mapear la proyección al esquema de respuesta y retornar.

`org_id` y `sub` MUST tomarse **siempre de los claims**, nunca del body ni de la query string;
`project_id` viene del path. El adaptador MUST instanciarse por-request (lleva la conexión de la
transacción activa), nunca como singleton.

#### Scenario: el GUC se setea antes del primer SQL de conversación

- **GIVEN** espías de `set_tenant_guc` y de los métodos del adaptador de conversación
- **WHEN** se invoca cada una de las cuatro rutas con éxito
- **THEN** en las cuatro, `set_tenant_guc` se llamó ANTES del primer método del adaptador
- _Verificación pytest:_ `test_conversation_handlers_set_guc_before_any_conversation_sql`

#### Scenario: el router de conversaciones está incluido en la app

- **GIVEN** `api/main.py` después de este cambio
- **WHEN** se inspecciona el esquema OpenAPI generado
- **THEN** las cuatro rutas de conversación están documentadas con sus respuestas 401/403/404/409/422/204
- _Verificación pytest:_ `test_conversation_router_is_included_and_documented_in_openapi`

#### Scenario: el org_id de la respuesta nunca proviene del cliente

- **GIVEN** una request que intenta forzar `org_id` por body o query string
- **WHEN** se invoca cualquiera de las cuatro rutas
- **THEN** el valor del cliente se ignora: el filtrado sigue usando el `org_id` de los claims y el
  resultado es idéntico al de la misma request sin ese parámetro
- _Verificación pytest:_ `test_conversation_handlers_ignore_client_supplied_org_id`

---

### Requirement: borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos

`DELETE /conversations/{conversation_id}` MUST realizar borrado duro —sin
`deleted_at`— de la conversación propia y todos sus turnos en una transacción única, responder HTTP
**204 sin cuerpo**, y responder **404 para desconocida/ajena/ya borrada** (indistinguible) e
**indistinguible** de inexistente.

El borrado MUST ser **acotado por compuerta de identidad** (ver `compuerta-de-identidad…`) y consistir
en exactamente tres statements ordenados en una sola transacción — **NO `ON DELETE CASCADE`** (ver
razón en `compuerta-de-identidad…`). La compuerta ejecuta un `SELECT … FOR UPDATE`, no deja registros
visibles si hay desacuerdo. El `RETURNING id::text` MUST devolver el id leído de la fila, no el
parámetro del cliente.

La conversación se identifica por `conversation_id` bajo la RLS de propietario. **La ruta MUST NOT
llevar ninguna colección en el path (A3)** y MUST autorizarse con `require_scope()` sin permiso
nombrado: exigir una colección le negaba el borrado de lo propio al titular cuyo conjunto autorizado
es vacío, y no se lo negaba a nadie más.
(Previously: la ruta era `DELETE /projects/{project_id}/conversations/{conversation_id}`, el borrado
MUST era "acotado por compuerta de tres ejes", y el `project_id` del path formaba parte del predicado
de identidad. Luego dejó de identificar la fila pero MUST seguía autorizando la ruta con 403 por
membresía; A3 retira también eso.)

#### Scenario: borrado de conversación propia devuelve 204 y la elimina junto a sus turnos

- **GIVEN** un JWT con rol `analyst` y una conversación propia con tres turnos
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la conversación y sus tres turnos no existen
- _Verificación pytest:_ `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail`
  — test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: borrado de conversación inexistente responde 404

- **GIVEN** un JWT válido y un UUID que no corresponde a ninguna fila
- **WHEN** `DELETE /conversations/{uuid-inexistente}`
- **THEN** HTTP 404 en formato `application/problem+json`
- _Verificación pytest:_ `test_second_delete_of_same_conversation_returns_404` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: la ruta anidada de borrado ya no existe (A3)

Control negativo del desanidado. Sin él, agregar la ruta nueva y **dejar** la vieja pasa todos los
escenarios de arriba, y el segmento que A3 declara retirado sigue vivo y sigue devolviendo 403 al
titular de §5.3.
(Previously: la ruta emitida era `/projects/{project_id}/conversations/...`; tras el rename de
`sources` a `/collections/{collection_id}/...` esa ruta ya no resuelve NADA —ni siquiera `sources`
vive ahí—, así que un 404 dejó de probar que la app rechace específicamente una conversación
anidada. Se reformula emitiendo la request contra el prefijo vigente, `/collections/{collection_id}/`,
donde `sources` sí resuelve.)

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumeran las rutas registradas
- **THEN** ninguna ruta de conversación propia lleva el prefijo `/collections/{collection_id}/`
- **AND** `GET|PATCH|DELETE /collections/{collection_id}/conversations/{conversation_id}` y
  `POST .../conversations/{conversation_id}/share` responden 404 de ruta no registrada, para un
  `collection_id` real
- _Verificación pytest:_ `test_no_conversation_route_is_nested_under_collections` —
  **renombrado y reescrito** desde `test_the_nested_conversation_routes_are_gone`

### Requirement: compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo

La compuerta MUST ejecutarse **dentro de `session.begin()`** con un `SELECT … FOR UPDATE` que
identifique la fila por **`id`** y la acote por los dos GUC de RLS (`org_id` y `owner_user_id`, vía la
política `tenant_owner_isolation_conversations`). El `SELECT` aterriza en ninguna fila si falla
cualquiera de esos ejes — la compuerta devuelve `None` inmediatamente sin ejecutar ningún `DELETE`.

La compuerta MUST NOT filtrar por ningún eje de alcance —ni la selección de la conversación ni la
procedencia de sus turnos— ni por `project_id`, y **el `DELETE` del padre MUST llevar exactamente el
mismo predicado de identidad que la compuerta**. La simetría es normativa: es la propiedad, no el
conteo de ejes, la que impide la pérdida de datos (ver el párrafo siguiente). Las entradas de la
selección (`conversation_scope_entries`) MUST borrarse con un `DELETE` **explícito**, en la misma
transacción, **después** del de turnos y **antes** del del padre; su FK hacia `conversations` es
`NO ACTION` y MUST NOT ser `ON DELETE CASCADE`, de modo que un padre borrado sin borrar sus
entradas falle con 23503 en vez de dejar huérfanos silenciosos (mismo principio que
conversation-hard-delete D1). La procedencia de los turnos es una columna del turno y desaparece con
él.
(Previously: decía "MUST NOT filtrar por `collection_id` ni por `project_id`" y no mencionaba la
selección ni la procedencia, que no existían; antes, la compuerta MUST filtraba sobre "las tres
columnas de aislamiento: `id`, `project_id` (directo) y los dos GUC", y el `DELETE` del padre repetía
ese par.)

**Por qué sacar el eje de colección NO reintroduce la pérdida de datos que esta compuerta existe para
impedir.** El peligro que fijó `conversation-hard-delete` —y que su escenario
`test_child_delete_by_conversation_id_is_not_project_scoped` caracteriza— **no es el eje de colección:
es el DESAJUSTE entre las dos mitades del borrado.** `conversation_messages` no tiene columna de
colección —su FK es `(conversation_id, org_id, owner_user_id)` y la ausencia es deliberada—, así que el
`DELETE` de turnos **no puede** acotarse por colección. El bug era la asimetría: compuerta con el eje +
hija sin el eje ⇒ con un `collection_id` equivocado los turnos se destruyen, el padre no matchea, se
commitea la destrucción y se responde 404. Turnos destruidos, y al caller se le informa que no pasó
nada. Quitar el eje de **las dos** mitades **elimina** el desajuste en vez de reintroducirlo: la
compuerta matchea, los dos `DELETE` corren sobre la misma fila y el 204 es veraz. Lo que sigue cerrando
el borrado es la política, que filtra por `org_id` **y** por `owner_user_id`: una conversación borrable
por el caller es **suya** (ver `conversacion-invisible-por-rls-responde-404-no-403`, cuyo escenario
`test_other_owner_conversation_delete_returns_404_and_leaves_it_intact` pasa a ser la cobertura
principal de esa frontera).

**El costo aceptado se volvió el argumento para retirar el path (A3).** Este párrafo declaraba que el
dueño podía borrar su conversación *"desde el path de cualquier colección de la que sea miembro"*, y
que la membresía seguía gateando la ruta con 403. Las dos mitades juntas dicen que el segmento no
excluye a nadie que tenga **una** colección y excluye por completo a quien no tenga **ninguna** —el
Miembro de §5.3—. Por eso la ruta pasa a `DELETE /conversations/{conversation_id}`, sin colección en
el path (ver A3.3 y `rutas-de-conversacion-propia-sin-coleccion-en-el-path`). Lo que gatea el borrado
es la política de propietario, y era lo único que lo gateaba de verdad.

**¿Por qué `FOR UPDATE` acá?** El puerto no ejecuta el generador de LLM, así que no hay wait extenso.
La compuerta aterrizaría el delete side por cinco segundos mientras el `/query` en otra conexión
sostiene un `FOR KEY SHARE` en la fila, y la serialización es lo que hace que DELETE-side 23503 sea
**imposible en práctica** — inalcanzable. El `FOR UPDATE` marca la invariante: la destrucción es
atómica respecto a cualquier lectura de la familia de la fila. MUST NOT simplificarse a sólo `SELECT`
sin el `FOR UPDATE`, aunque lo hiciera pasar una simple suite: hay una prueba dedicada del interlock
(la reverse-interleave, `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`), y ese
test **MUST NOT** morir cuando se mutea el `FOR UPDATE`.

**Compuerta primero, siempre.** El borrado pasa a ser compuerta + `DELETE` de turnos + `DELETE` de
entradas de la selección + `DELETE` del padre, en ese orden. Colapsarlo —borrar sin compuerta
previa— sigue siendo una regresión de pérdida de
datos y no un refactor, por la misma razón de siempre: sin la compuerta, el `DELETE` de turnos corre
antes de saber si el padre es alcanzable.

404 es **levantada dentro de `session.begin()`** — la transacción se abre y se cierra sólo si la
compuerta matcheó. Así "compuerta matcheó, luego statement falló, luego commit ocurrió" es imposible:
todos los statements están en la transacción y si alguno falla el `begin()` automático revuelca.

#### Scenario: la compuerta retorna None cuando el id no existe

- **GIVEN** un UUID que no corresponde a ninguna fila
- **WHEN** se invoca `delete_own(conversation_id)` desde el adaptador
- **THEN** devuelve `None`
- **AND** ningún `DELETE` fue ejecutado
- _Verificación pytest:_ `test_delete_gate_miss_rolls_back_and_never_commits` — test EXISTENTE, sin cambios

#### Scenario: la compuerta ejecuta FOR UPDATE antes de cualquier destructivo

- **GIVEN** espías de statements ejecutados
- **WHEN** se invoca `delete_own` exitosamente
- **THEN** el primer statement es el `SELECT … FOR UPDATE`
- **AND** los tres siguientes son, en orden, el `DELETE` de turnos, el de entradas de la selección y
  el del padre
- _Verificación pytest:_ `test_delete_executes_gate_before_any_destructive_statement` — test EXISTENTE,
  **aserción modificada** (cuatro statements en vez de tres)

#### Scenario: borrar el padre sin borrar sus entradas falla con 23503

- **GIVEN** una conversación con dos entradas de selección
- **WHEN** se ejecuta por SQL un `DELETE` del padre y de sus turnos sin borrar las entradas
- **THEN** el `DELETE` del padre falla con SQLSTATE `23503` y no queda ninguna entrada huérfana
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`; mata al mutante
  que quita el `DELETE` hijo o agrega `ON DELETE CASCADE`):_
  `test_deleting_the_parent_without_its_scope_entries_fails_with_23503`

#### Scenario: las dos mitades del borrado llevan el mismo predicado de identidad

Este escenario es la guarda anti-desajuste, y existe porque es la propiedad que reemplaza al eje
retirado. Un futuro que devuelva un eje de alcance a la compuerta sin devolverlo al `DELETE` del
padre —imposible en la hija— reintroduce exactamente el bug de destruir y responder 404.

- **GIVEN** los statements de borrado del adaptador de conversación
- **WHEN** se inspecciona el texto SQL de la compuerta y el del `DELETE` del padre
- **THEN** los dos identifican la fila por `id` y **ninguno** de los dos nombra `collection_id`,
  `project_id`, la selección ni la procedencia
- **AND** el `DELETE` de turnos identifica por `conversation_id` solo
- _Verificación pytest:_ `test_delete_gate_and_parent_delete_share_the_same_identity_predicate`

#### Scenario: el borrado destruye la fila nombrada y sólo esa, sin importar el alcance de ninguna otra (A3)

Reemplaza a `compuerta con project_id errado no destruye nada y responde 404`: bajo el eje nuevo ese
`DELETE` ya no es un miss, es un acierto. **(A3)**: sin colección en el path, la propiedad que hay que
matar es que el borrado no arrastre filas vecinas.

- **GIVEN** un caller con una conversación propia con `[Tecnología:toda]` y tres turnos, otra propia
  con `[Marketing:{C}]`, y una tercera propia en modo General
- **WHEN** `DELETE /conversations/{id-de-la-primera}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la primera, sus tres turnos y sus entradas de
  selección no existen
- **AND** la de `Marketing` —con sus entradas— y la General siguen existiendo intactas
- _Verificación pytest:_ `test_delete_destroys_only_the_named_conversation_regardless_of_collection`
  — test EXISTENTE, **fixture modificado** (ya no siembra `collection_id`, columna retirada)

#### Scenario: una conversación General es borrable por su dueño

Es la razón por la que el eje se movió: bajo el par `(id, collection_id)` ninguna fila sin colección
matcheaba, así que la compuerta devolvía `None` y el dueño recibía 404 sobre su propia conversación.

- **GIVEN** una conversación propia en modo General, con dos turnos
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest:_ `test_delete_a_general_conversation_returns_204` — **reapuntado** desde
  `test_delete_a_general_conversation_with_null_collection_returns_204`

#### Scenario: el dueño sin ninguna colección autorizada puede borrar lo suyo (A3)

Es el escenario de A3.2 sobre el borrado, y sin él el desanidado queda sin matador: con **una** sola
colección en el conjunto, la ruta anidada y la desanidada se comportan igual y ningún escenario las
distingue.

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia de dos turnos nacida de `POST /query` en modo General
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo — nunca 403
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_owner_with_an_empty_authorized_set_can_delete_their_own_conversation`

### Requirement: autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones

Los handlers de conversación propia MUST autorizarse con `require_scope()` **sin permiso nombrado**
—la regla es única, no una desviación por ruta— y `POST /query` MUST hacer lo mismo. La única
excepción es `POST /conversations/{conversation_id}/share`, que exige
`compartir_conversaciones` porque compartir **sí** es una capacidad y
`conversation-sharing-area-level` la nombra.

Razón: el título y el contenido de la conversación propia no son conocimiento compartido de la
organización; la frontera real es `owner_user_id` y la impone la base con RLS. Un sujeto puede crear
conversaciones en `POST /query`, y si los handlers de lectura, renombrado o borrado exigieran una
capacidad de escritura o de borrado quedaría con filas que no puede ni titular ni eliminar.

**Y la regla MUST NOT reintroducirse por el eje de la colección.** Exigir que el llamante pertenezca
a una colección para llegar a **lo suyo** produce el mismo estado —una fila permanentemente
inalcanzable— por un eje distinto, y para el sujeto de §5.3 lo produce siempre. Ver A3.
(Previously: *"Los cuatro handlers de conversación (las cuatro rutas) MUST autorizarse con
**`Action.READ`**"*, con el fundamento enunciado contra `Action.WRITE`, `Action.DELETE` y el rol
`viewer`. El enum `Action` fue retirado por PR2b —`grep "class Action" apps/backend/src/` devuelve
cero, verificado—, así que el requirement gobernaba con vocabulario inexistente; el escenario
`test_conversation_handlers_all_authorize_with_action_read` no podía expresar la propiedad que decía
verificar. Además eran **cuatro** rutas y ahora son **cinco**, `share` no figuraba, y A3 cambia la
factory de `require()` a `require_scope()`.)

#### Scenario: las cinco rutas de conversación y POST /query autorizan sin permiso nombrado

- **GIVEN** la app FastAPI de producción
- **WHEN** se lee la demanda de autorización del closure de la factory que protege cada una de las
  seis rutas
- **THEN** las cinco sin capacidad —`GET /conversations`, `GET|PATCH|DELETE
  /conversations/{conversation_id}` y `POST /query`— devuelven `None` como `permission_key`
- **AND** `POST /conversations/{conversation_id}/share` devuelve `compartir_conversaciones`
- **AND** ninguna de las seis reporta "ninguna decisión de autorización"
- _Verificación pytest:_ `test_owner_scoped_handlers_demand_no_named_permission` — **reapuntado**
  desde `test_conversation_handlers_all_authorize_with_action_read`

#### Scenario: un sujeto sin ninguna capacidad de contenido ejerce las cinco rutas

Control positivo del anterior, y el que hace fallar una implementación que gatee cualquiera de las
cinco: leer la firma de una dependencia no prueba que el request llegue.

- **GIVEN** un JWT de un Miembro de área con **cero** `permission_key` de gestión de contenido y una
  conversación propia
- **WHEN** invoca el listado, el detalle, el renombrado y el borrado de esa conversación
- **THEN** las cuatro responden 2xx, nunca 403
- _Verificación pytest (integración):_ `test_a_subject_with_no_content_capability_can_use_all_own_conversation_routes`

### Requirement: radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva

**La propiedad del corpus no es qué mecanismo de autorización usa cada ruta destructiva, sino qué acota su
radio de destrucción.** Toda ruta cuyo método HTTP sea `DELETE` MUST tener su radio acotado por al menos uno
de estos tres mecanismos, y MUST declararlo explícitamente:

- **Capacidad** — la dependencia de autorización exige un `permission_key` nombrado o el sujeto Admin;
- **Propiedad bajo RLS** — una política `FORCE ROW LEVEL SECURITY` acota toda fila alcanzable por la ruta al
  `owner_user_id` del llamante, de modo que el radio máximo es *lo propio*; o
- **Fila propia (`self-row`)** — excepción **cerrada**, no una tercera vía general: la ruta muta **sólo
  la fila del propio llamante**, seleccionada por el `claims.sub` autenticado y **nunca** por un
  identificador del path, de la query o del cuerpo. Sus cuatro condiciones están más abajo.

Una ruta destructiva sin **ninguno** de los tres es el ofensor que este requirement existe para impedir:
quien llegue a la ruta podría destruir CUALQUIER fila, no sólo la propia. Ese sigue siendo el peligro fijado,
textual y sin debilitar.
(Previously: *"entre todas las rutas cuyo método HTTP es `DELETE`, exactamente una MUST autorizar con
`Action.READ` … todas las otras MUST autorizar con `Action.DELETE`"*. El enum `Action` fue retirado por PR2b,
así que la regla vieja no tenía traducción literal; el conteo "exactamente una" tampoco sobrevive a las dos
rutas de `personal-projects`.)

**La excepción `self-row` es cerrada y MUST NOT debilitar la regla para ninguna otra ruta.** Una ruta
con `self-row` no tiene factory de autorización —su demanda leída es "ninguna decisión"—, que es exactamente
el ofensor al que se somete a toda otra ruta. Por eso se admite sólo si cumple **las cuatro** condiciones,
y el guard MUST fallar ante cualquiera que no se cumpla:

1. **Lista cerrada.** La ruta MUST figurar en `SELF_ROW_ALLOWLIST`, que hoy contiene exactamente
   `("DELETE", "/auth/session")`. Declarar `self-row` en el inventario MUST NOT alcanzar: ampliar la
   excepción es una decisión visible en esa lista, nunca el efecto lateral de una fila. La lista y las
   filas del inventario que declaran `self-row` MUST ser el mismo conjunto.
2. **Sin parámetros de path.** El path MUST NOT contener `{…}`: un identificador que envía el llamante
   es justamente cómo una ruta deja de seleccionar la fila por `claims.sub` y pasa a seleccionar la que
   el llamante nombre.
3. **Claims autenticados.** El árbol de dependencias de la ruta MUST contener `get_current_claims`
   (comparada por identidad, recorriendo el árbol igual que para leer la demanda): sin claims
   autenticados no hay `claims.sub` por el cual seleccionar la fila.
4. **Test de filas ajenas.** La fila del inventario MUST nombrar el test de integración que prueba que
   las filas de otros usuarios quedan intactas, y ese test MUST existir: el archivo bajo
   `tests/integration/` y una función `def <nombre>(` en él. **El control es textual**: no importa ni
   corre el test; que esté verde es trabajo de la suite de integración.

(Previously: *"por al menos uno de estos dos mecanismos"*, sin excepción. `DELETE /auth/session`, que
agrega este cambio, no cabía en ninguno: no exige capacidad, y declararla Propiedad bajo RLS sería una
declaración falsa.)

**Destruir no es desagrupar, y la regla MUST NOT tratarlos igual.** El método `DELETE` describe la semántica
HTTP del recurso, no la del dato. Una ruta que sólo **retira una pertenencia** —dejando la fila intacta y
alcanzable por su dueño— MUST declararse como no destructiva y MUST NOT exigir una capacidad de borrado por
el solo hecho de responder a `DELETE`. `personal-projects` ya exige que al quitar una conversación de un
proyecto *"persiste en el historial general"*, y que al eliminar un proyecto *"todas sus conversaciones MUST
volver al historial general, intactas"*: un permiso destructivo sobre esas rutas contradiría esos MUST.

**Inventario normativo de las rutas de método `DELETE`.** Esta tabla es el estado declarado; una ruta nueva
MUST agregarse acá en el mismo cambio que la crea.

| Ruta | ¿Destruye filas? | Qué acota su radio |
|---|---|---|
| `DELETE /collections/{collection_id}/sources/{source_id}` | Sí — soft-delete de la fuente y sus chunks, purga de OpenSearch y del objeto raw | **Capacidad**: el permiso nombrado de borrado de fuentes (hoy, el sujeto Admin — hueco declarado en `api-endpoints/delete-source-action-delete-tier`) |
| `DELETE /conversations/{conversation_id}` | Sí — **borrado duro e irreversible** de la fila y de todos sus turnos | **Propiedad bajo RLS**: `tenant_owner_isolation_conversations` (`org_id` + `owner_user_id`). Sin capacidad **por diseño**: exigir una dejaría al dueño con una conversación imborrable. Sin colección en el path **por diseño (A3)**: exigirla dejaba al dueño de conjunto vacío con una conversación imborrable por el otro eje |
| `DELETE /personal-projects/{project_id}` | Sí, pero **sólo el agrupamiento** — nunca contenido | **Propiedad bajo RLS**: la política de `personal_projects` (`org_id` + `owner_user_id`, `FORCE`). Las conversaciones vuelven al historial general por `ON DELETE SET NULL (project_id)`, garantía de la base y no del handler |
| `DELETE /personal-projects/{project_id}/conversations/{conversation_id}` | **No** — desagrupa: nulea `conversations.project_id` | **Propiedad bajo RLS** sobre las dos tablas. Al no destruir, MUST NOT exigir una capacidad de borrado |
| `DELETE /areas/{area_id}` | Sí — el Área con sus 3 carpetas fijas, sus 3 Niveles y sus subáreas **sin usuarios**, pero **sólo si nada la usa**; y con ella la **configuración de accesos** que la nombra: toda fila de `level_area_access` cuyo sujeto es uno de sus Niveles o cuyo destino es el Área —incluidos los accesos que Niveles de **otras** Áreas tenían sobre ella— y los `platform_permission_grants` de sus Niveles | **Capacidad**: `crear_editar_eliminar_areas`, y el handler es **fail-closed**: responde 409 con el motivo (`api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`) si hay un usuario asignado a un Nivel del Área, una subárea con usuarios, una carpeta con link de Drive, documentos (activos o borrados lógicamente), estado o historial de sincronización, o conversaciones de cualquier dueño. **Nunca cascadea** a contenido ni a usuarios. Los accesos no son un motivo de rechazo: son configuración y se borran; como nadie tiene asignado un Nivel del Área, ningún usuario pierde acceso resuelto a contenido que siga existiendo, y lo que otra Área pierde es su acceso configurado a la borrada. El radio es *un Área sin uso más la configuración de accesos que la nombra* |
| `DELETE /subareas/{subarea_id}` | Sí — sólo la fila de la sub-área | **Capacidad**: `crear_editar_subareas`. El handler pone `users.subarea_id` en NULL antes de borrar (la FK no declara `ON DELETE`), y el acceso **no está indexado por sub-área**, así que no cambia el acceso resuelto de ningún sujeto |
| `DELETE /auth/session` | **No** — sube `tokens_valid_from` de **una** fila, la del llamante; no borra ninguna | **Fila propia (`self-row`)**: `WHERE id = claims.sub`, sin parámetros de path, query ni cuerpo. **No** es Propiedad bajo RLS: la política de `users` aísla sólo por `org_id`, así que RLS no separa al llamante de un colega de su misma organización — lo separa el `WHERE`, y lo fija `test_delete_auth_session_touches_only_the_callers_row` (`tests/integration/test_auth_session_revocation.py`) |
| `DELETE /users/{user_id}` | Sí — **borrado duro de una sola fila** de `users`, y **sólo si está `pending`** (nunca inició sesión, así que no tiene contenido propio) | **Capacidad**: `crear_editar_desactivar_usuarios` (`require_org`). El handler bloquea la fila y borra condicionado a `status='pending'`: un `active` o `inactive` responde 409 y nunca se borra (se desactiva por `PUT /users/{user_id}/deactivation`, que no es `DELETE`). Una FK que referencie la fila responde 409, **nunca cascadea**. El llamante no puede borrarse a sí mismo (422). El radio es *una invitación pendiente* (`api-endpoints §delete-users-elimina-solo-un-usuario-pending`) |

(Previously: la fila de `/areas` nombraba entre sus motivos de rechazo un grant con sujeto un Nivel
del Área y un grant de otra Área que la apuntaba, y afirmaba que nunca cascadeaba a acceso resuelto.
Antes de eso nombraba sólo tres ejes y no arrastraba subáreas; la de `/subareas` atribuía el NULL a
un `ON DELETE SET NULL` que la FK no tiene. Luego: el inventario no tenía la fila de
`DELETE /users/{user_id}`, ruta que agrega `usuarios-invitacion-y-borrado`.)

**Qué MUST aseverar el guard** (`tests/unit/test_destructive_route_authorization.py`):

1. **Reconoce las CINCO factories de autorización**: `require()`, `require_org()`, `require_admin_subject()`,
   `require_admin_subject_many()` —con su prefijo propio: su qualname NO empieza con
   `"require_admin_subject."`— y **`require_scope()`**. Hoy el clasificador ignora la cuarta y reporta las rutas de `require_scope` como
   *"ninguna decisión de autorización"* — que su propio docstring llama *"un ofensor distinto y peor"*. Eso es
   **falso**: `require_scope()` autoriza, y resuelve el `AccessProfile` contra la base antes de hacerlo. El
   clasificador quedó stale desde PR3c y MUST corregirse.
2. **`None` MUST seguir significando "ninguna decisión de autorización"** y MUST seguir siendo ofensa para
   toda ruta que no declare `self-row`; la exención MUST NOT filtrarse a otro mecanismo.
   Colapsarlo con "autoriza sin capacidad nombrada" haría que una ruta destructiva sin guarda se leyera como
   la excepción legítima.
3. **Toda ruta de método `DELETE` registrada en la app MUST estar en el inventario de arriba.** Una ruta no
   declarada MUST hacer fallar el guard, aunque su autorización sea correcta: el modo de falla que este punto
   cierra es que alguien agregue la quinta ruta y nadie decida nada.
4. **El mensaje de falla MUST enumerar las rutas ofensoras** (método, path y demanda leída), no un conteo.
5. **Una ruta que declara `self-row` MUST cumplir las cuatro condiciones de la excepción**, cada una
   verificada por separado.

#### Scenario: toda ruta destructiva de la app declara qué acota su radio

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumera toda ruta cuyo conjunto de métodos incluye `DELETE` y se lee la demanda de
  autorización del closure de la factory que la protege
- **THEN** hay al menos cuatro rutas — el guard no puede ser trivialmente cierto sobre una sola
- **AND** cada una coincide exactamente con su fila del inventario normativo: la misma clasificación
  destruye/desagrupa y el mismo mecanismo de contención
- **AND** ninguna reporta "ninguna decisión de autorización", salvo las de `SELF_ROW_ALLOWLIST`, que
  cumplen las cuatro condiciones de la excepción
- **AND** `SELF_ROW_ALLOWLIST` coincide exactamente con las filas del inventario que declaran `self-row`
- _Verificación pytest:_ `test_every_destructive_route_declares_its_containment` — **reapuntado** desde
  `test_conversation_delete_is_the_only_destructive_route_without_a_capability`

#### Scenario: el borrado de usuarios está declarado como capacidad que destruye filas

- **GIVEN** la app FastAPI de producción con `DELETE /users/{user_id}` registrada
- **WHEN** se corre el guard
- **THEN** la ruta coincide con su fila del inventario: destruye filas, contenida por la capacidad `crear_editar_desactivar_usuarios`
- **AND** quitar la fila del inventario hace fallar el guard nombrando la ruta
- _Verificación pytest (unit):_ `test_every_destructive_route_declares_its_containment` — test EXISTENTE, **cambia** (fila nueva en `DESTRUCTIVE_ROUTE_INVENTORY`)

#### Scenario: el clasificador reconoce las cinco factories, incluida require_scope

(Previously: *"el clasificador reconoce las cuatro factories, incluida require_scope"*, nombre que
todavía cita el docstring del test; la quinta, `require_admin_subject_many()`, la sumó
`bitacora-seleccion-multiple`.)

Este escenario existe porque el defecto que fija **hoy está vivo y es silencioso en la dirección peor**: el
clasificador stale marca a las tres rutas de `require_scope` como "sin ninguna decisión de autorización".

- **GIVEN** una app fixture con cinco rutas `DELETE`, una por factory: `require("gestionar_fuentes_propias")`,
  `require_org("...")`, `require_admin_subject()`, `require_scope("crear_proyectos")` y
  `require_admin_subject_many()`
- **WHEN** se lee la demanda de cada una
- **THEN** las tres con permiso nombrado devuelven **ese** `permission_key`, las dos de Admin
  (`require_admin_subject()` y `require_admin_subject_many()`) devuelven el sentinel de sujeto Admin, y
  **ninguna** devuelve `None`
- _Verificación pytest:_ `test_the_guard_recognizes_all_five_authorization_factories` (renombrado desde
  test_the_guard_recognizes_all_four_authorization_factories)

#### Scenario: control positivo — una ruta destructiva sin ninguna decisión de autorización sigue siendo detectada

Sin este escenario, arreglar el clasificador mal —haciendo que **nada** devuelva `None`— dejaría el guard
verde por dejar de detectar a **todos**. Es exactamente el modo de falla que PR2b ya documentó al leer la
free variable equivocada.

- **GIVEN** una app fixture con una ruta `DELETE` **sin ninguna dependencia de autorización**
- **WHEN** se corre el guard contra ella
- **THEN** falla
- **AND** el mensaje enumera el método y el path de la ruta ofensora, no sólo su cantidad
- _Verificación pytest:_ `test_a_destructive_route_with_no_authorization_decision_is_an_offender`

#### Scenario: una ruta destructiva no declarada hace fallar el guard

- **GIVEN** una app fixture con una ruta `DELETE` correctamente autorizada por `require_scope()` pero
  **ausente** del inventario normativo
- **WHEN** se corre el guard
- **THEN** falla, nombrando la ruta no declarada
- _Verificación pytest:_ `test_an_undeclared_destructive_route_fails_the_guard`

#### Scenario: exigir una capacidad no es ofensa

Control positivo que se conserva: sin él, la función de ofensores podría marcar a TODA ruta destructiva y el
test contra la app real seguiría pasando por coincidencia de orden.

- **GIVEN** una app fixture con una ruta `DELETE` protegida por el sujeto Admin y otra por un permiso nombrado
- **WHEN** se corre el guard
- **THEN** no reporta ninguna ofensa
- _Verificación pytest:_ `test_a_destructive_route_demanding_a_capability_is_not_an_offender` — test
  EXISTENTE, sin cambios

#### Scenario: una ruta que declara self-row fuera de la lista cerrada hace fallar el guard

- **GIVEN** una fila `self-row` sin parámetros de path, con `get_current_claims` y con un test de filas
  ajenas real, pero para una ruta **ausente** de `SELF_ROW_ALLOWLIST`
- **WHEN** se corre el chequeo de `self-row`
- **THEN** falla con exactamente un motivo: la ruta no está en la lista cerrada
- _Verificación pytest:_ `test_a_self_row_route_outside_the_closed_allowlist_fails_the_guard`

#### Scenario: una ruta self-row con parámetro de path hace fallar el guard

- **GIVEN** una fila `self-row` para `DELETE /auth/session/{user_id}`, presente en una lista cerrada que la
  nombra, con `get_current_claims` y con un test de filas ajenas real
- **WHEN** se corre el chequeo de `self-row`
- **THEN** falla con exactamente un motivo: el parámetro de path
- _Verificación pytest:_ `test_a_self_row_route_with_a_path_parameter_fails_the_guard`

#### Scenario: una ruta self-row sin la dependencia de claims autenticados hace fallar el guard

- **GIVEN** una app fixture con `DELETE /auth/session` declarada `self-row` y **sin** `get_current_claims`
  en su árbol de dependencias, y otra app con la misma ruta **con** esa dependencia
- **WHEN** se corre el chequeo de `self-row` contra cada una, leyendo el árbol real de la ruta
- **THEN** la primera falla con exactamente un motivo, que nombra `get_current_claims`
- **AND** la segunda no reporta nada
- _Verificación pytest:_ `test_a_self_row_route_without_the_authenticated_claims_dependency_fails_the_guard`

#### Scenario: una ruta self-row sin un test de integración real de filas ajenas hace fallar el guard

- **GIVEN** una fila `self-row` en la lista cerrada, sin parámetros de path y con `get_current_claims`
- **WHEN** su test de filas ajenas falta, nombra una función que no está en el archivo, nombra un archivo
  inexistente o nombra un archivo fuera de `tests/integration/`
- **THEN** en cada uno de los cuatro casos el chequeo falla con exactamente un motivo: el test de
  integración
- _Verificación pytest:_ `test_a_self_row_route_without_a_real_cross_user_test_fails_the_guard`

#### Scenario: la ruta self-row declarada y en la lista cerrada no es ofensa

Control positivo: sin él, los cuatro escenarios anteriores pasarían también contra un guard que rechace
**toda** ruta `self-row`, y `DELETE /auth/session` quedaría roja para siempre.

- **GIVEN** `DELETE /auth/session` declarada `self-row`, en la lista cerrada, sin parámetros de path, con
  `get_current_claims` y nombrando `test_delete_auth_session_touches_only_the_callers_row`
- **WHEN** se corren el chequeo de `self-row` y el de ofensores de autorización
- **THEN** ninguno reporta nada, aunque su demanda leída sea "ninguna decisión"
- _Verificación pytest:_ `test_a_declared_self_row_route_is_not_an_offender`

#### Scenario: ninguna decisión de autorización sigue siendo ofensa fuera de self-row

- **GIVEN** la misma ruta sin factory de autorización, declarada `rls-ownership` en lugar de `self-row`
- **WHEN** se corre el chequeo de ofensores de autorización
- **THEN** la reporta con demanda `None`: la exención no se filtra a otro mecanismo
- _Verificación pytest:_ `test_no_authorization_decision_stays_an_offense_for_every_non_self_row_route`

#### Scenario: desagrupar una conversación de un proyecto no destruye nada

Es la distinción que el requirement introduce, y sin este escenario "no destruye" queda como afirmación de
prosa que ninguna aserción sostiene.

- **GIVEN** una conversación propia con tres turnos, agrupada en un proyecto personal propio
- **WHEN** `DELETE /personal-projects/{project_id}/conversations/{conversation_id}`
- **THEN** HTTP 204
- **AND** después de que la transacción cerró, la conversación y sus tres turnos **siguen existiendo**
- **AND** aparece en `GET /conversations`, el historial general de su dueño, con `project_id` nulo
- _Verificación pytest (integración):_ `test_detaching_a_conversation_from_a_project_destroys_nothing`

#### Scenario: eliminar un proyecto personal no destruye sus conversaciones

- **GIVEN** un proyecto personal propio con dos conversaciones agrupadas
- **WHEN** `DELETE /personal-projects/{project_id}`
- **THEN** HTTP 204 y la fila del proyecto no existe
- **AND** las dos conversaciones siguen existiendo intactas y aparecen en `GET /conversations`
- _Verificación pytest (integración):_ `test_deleting_a_personal_project_leaves_its_conversations_intact`

### Requirement: conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal

Cuando una conversación es borrada **durante** la generación de `POST /query` (un interlock inevitable
en una API concurrente), el endpoint MUST discriminar dos casos en la respuesta del cliente:

| Situación | Status | Comportamiento del cliente | Justificación |
|---|---|---|---|
| Turno duplicado: dos request idénticas, la segunda se pisa en `turn_index` | 409 Conflict | **Reintentable**. El cliente ya tiene su turno persistido. | Existente, anterior a este cambio. |
| Conversación desaparece entre `find_own` y `insert_turn` | 410 Gone | **NO reintentable**. El recurso se evaporó. Terminal. | Nueva en este cambio. |

La respuesta 410 es **terminal** bajo el criterio `max-retries=0` de RFC 7231 — nunca se reintenta. El
status 409 ya estaba en `/query` para el conflicto de `turn_index`, así que 410 es el discriminante.

El `ConversationVanishedError` MUST levantarse cuando un `INSERT` de turno viola la FK compuesta con
un SQLSTATE 23503. MUST tener un docstring que reconcilie sus dos call sites opposites (repository
exception → 410 en `/query`, 409 en `DELETE /conversations`), así que una tercera ubicación wired
por nombre **sin leer el docstring** no puede equivocar el contrato.

#### Scenario: conversación borrada durante generación responde 410 no 500

- **GIVEN** dos conexiones: A hace `/query` y espera en generación, B ejecuta
  `DELETE /projects/{id}/conversations/{id}` y hace **commit** en otra transacción
- **WHEN** A intenta insertar el turno después de generar
- **THEN** HTTP 410 Gone en formato `application/problem+json`
- **AND** `type` en problem+json es **distinto** del 409 (`Conflict` vs `Gone`)
- **AND** no hay turno en la conversación (al revés de 409, donde el turno ya existe)
- _Verificación pytest:_ `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409`
  (`test_rfc7807_handlers.py`) y
  `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation`
  (`test_query_persists_turn.py:1751`) — el escenario se divide en estos dos tests; reapuntado
  desde test_query_returns_410_when_conversation_is_deleted_during_generation

#### Scenario: 410 es terminal en OpenAPI

- **GIVEN** el esquema OpenAPI del endpoint `POST /query`
- **WHEN** se inspecciona la documentación de 410
- **THEN** lleva la anotación que indica no-retryable (RFC 7231: esta es una cuestión de
  documentación de intención, no de enforcement automático)
- _Verificación pytest:_ `test_openapi_documents_410_gone_on_post_query`

---

### Requirement: rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log

Después de que la transacción de `DELETE /conversations/{conversation_id}` cierra **exitosamente**,
MUST emitirse **exactamente una** línea de log en nivel **INFO**, espejando la línea de auditoría de
`delete_source`. El log MUST portar `org_id`, `conversation_id`, `turns_deleted` (el conteo exacto de
turnos que desaparecieron) y el **alcance de la fila borrada**: `scope_kind` y la lista de `area_id`
de sus entradas —vacía en General—. MUST NOT portar `owner_user_id` (se barró de projections y spans
por privacidad) ni ningún identificador de colección.

**El `project_id` sale del log y lo reemplaza el alcance de la fila (A3).** La línea vieja lo tomaba
del path, y ese segmento ya no existe. Reemplazarlo por el `collection_id` de la fila habría sido peor
que omitirlo —era `NULL` en toda fila nueva, y la columna se retiró en `consulta-multi-area-coleccion`—:
una columna de auditoría constante es ruido que aparenta ser dato. El alcance de la fila es el eje
honesto (Addendum 2) y está poblado siempre.
(Previously: la línea portaba `scope_kind`, y `area_id` cuando el scope era de área —un único área—.
Antes, la ruta era `DELETE /projects/{id}/conversations/{id}` y la línea MUST portaba `project_id`,
tomado del path.)

Esta línea se adopta como una **STATED ASSUMPTION** — el usuario **NO HA DECIDIDO** sobre este
punto (D6). El log no puede responder la pregunta *"quién la borró?"* porque `owner_user_id` está
explícitamente barrado de projections/spans. Y una operación que persiste las preguntas del usuario,
aunque sea de corta duración, puede llevar una **obligación de retención** que una línea de log no
satisface. Si el usuario descubre una necesidad de auditoría que nombre al actor o que persista el
contexto, la línea se modifica en un solo sitio (`api/routers/conversations.py`), reversible en una
línea.

#### Scenario: delete exitoso emite exactamente una línea de auditoría

- **GIVEN** un espía de logs en nivel INFO
- **WHEN** `DELETE /conversations/{id}` de una conversación propia con `[A:toda, B:{C}]` y dos turnos
- **THEN** se captura exactamente una línea INFO
- **AND** contiene `org_id`, `conversation_id`, `scope_kind`, los `area_id` `A` y `B`, y `turns_deleted=2`
- **AND** MUST NOT contener `project_id`, `owner_user_id` ni ningún id de colección
- _Verificación pytest:_ `test_delete_conversation_logs_one_audit_line_with_org_scope_and_turn_count`
  — test EXISTENTE, **cuerpo modificado** (dos entradas)

#### Scenario: el borrado de una conversación General audita scope general sin áreas

Control positivo del anterior: sin él, una línea con la lista de áreas cableada a un valor fijo pasa
el escenario de arriba igual que la correcta.

- **GIVEN** un espía de logs en nivel INFO y una conversación propia en modo General
- **WHEN** `DELETE /conversations/{id}`
- **THEN** la línea trae `scope_kind = "general"` y la lista de `area_id` vacía
- _Verificación pytest:_ `test_delete_of_a_general_conversation_audits_general_scope_with_no_area`

#### Scenario: fallo en gate emite cero líneas de auditoría

- **GIVEN** un espía de logs
- **WHEN** `DELETE` sobre un `conversation_id` inexistente (gate miss)
- **THEN** no se captura ninguna línea de auditoría
- _Verificación pytest:_ `test_delete_conversation_gate_miss_emits_no_audit_line` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

### Requirement: compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen

`POST /conversations/{conversation_id}/share` MUST autorizar con
`require_scope("compartir_conversaciones")` —el permiso de plataforma que
`conversation-sharing-area-level §sin-permiso-de-compartir-la-accion-no-existe` ya exige— sobre la
conversación propia del llamante, y MUST recibir un `recipient_user_id`. La conversación origen la
acota la RLS de propietario, no el permiso: sin `compartir_conversaciones` la respuesta es 403, y
sobre una conversación ajena es 404 (ver el escenario de abajo).

**Por qué `require_scope(…)` y no `require(…)`, y por qué la puerta del permiso NO se debilita (A3).**
`require()` fail-cierra sin `project_id` y relajarlo está prohibido
(`general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed`), así que una ruta sin
colección en el path sólo puede usar la hermana explícita. La puerta del permiso sobrevive entera:
`authorize_scope` evalúa **dos** puertas en orden —pertenencia del scope, y después el
`permission_key` si la operación exige uno— y esta operación lo exige. Lo que cambia es **contra qué**
se resuelve el permiso: antes contra la colección del **path**, ahora contra el scope. Eso no
ensancha nada, porque la colección del path la elegía el llamante: un sharer con el permiso concedido
en cualquier colección de su conjunto ya podía nombrar esa colección en el path para satisfacer la
puerta. La resolución por scope dice en voz alta lo que ya era cierto y elimina el oráculo.

**Alternativa más estricta, evaluada y NO adoptada:** resolver el permiso del emisor contra las
carpetas de la **fila origen**. Se descarta porque no es expresable para una conversación General
—no nombra carpetas—, y una regla con un agujero en el modo que este cambio hace de primera clase es
peor que una regla uniforme. Si más adelante se quiere endurecer, es un cambio propio con su propio
delta.
(A4: el argumento original la describía como *"simétrico con el acceso del destinatario"*. Esa
simetría ya no existe —el destinatario no se resuelve contra ninguna colección—, así que la
alternativa queda descartada por su propia razón y no por paralelismo.)

**QUIÉN PUEDE RECIBIR NO LO DECIDE ESTE REQUIREMENT, Y NINGUNA COLECCIÓN PARTICIPA DE ESA DECISIÓN
(A4).** El predicato del destinatario es —entero y sin complemento—
`conversation-sharing-area-level §compartir-exige-coincidencia-exacta-de-area-y-nivel`: coincidencia
**exacta** de Área **y** Nivel entre emisor y destinatario. Este endpoint MUST evaluarlo en el
servidor, MUST rechazar con 403 y **no insertar ninguna fila** cuando no se cumple, y **MUST NOT**
agregarle ninguna comprobación sobre colecciones: ni la de la fila origen, ni una del request, ni el
conjunto efectivo del emisor o del destinatario.

**Por qué la comprobación por colección se RETIRA y no se conserva "por las dudas", y esto es una
prueba, no una preferencia.** Dos sujetos que coinciden exacto en (Área, Nivel) resuelven a **la
misma fila de `area_levels`** —`UNIQUE (org_id, area_id, level_number)` no deja una segunda fila a la
que resolver—, y `level_area_access` se keyea por `subject_level_id`. Sus conjuntos de grants son
por lo tanto **idénticos por construcción**, no parecidos. Una comprobación por colección no puede
entonces responder "no" para nadie a quien este predicado responda "sí": es una rama que ninguna
entrada legal alcanza. Conservarla sería un comentario que compila, más tests que pasarían por una
razón distinta a su nombre — el defecto que este repo ya pagó tres veces.

**El único caso que la comprobación vieja rechazaba y ésta admite** es un emisor compartiendo una
fila con turnos que su **propio** Nivel ya no alcanza. Ya no es un riesgo aceptado: la copia se crea,
pero cada lectura del receptor —y del propio emisor— oculta los turnos cuyas citas no puede leer
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`,
`conversation-sharing-area-level §una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`).
Compartir MUST NOT re-evaluar ni filtrar turnos en el momento de copiar: la revocación ocurre en la
lectura, no en la copia.

**LO QUE LA FILA ORIGEN SÍ GOBIERNA ES EL DESTINO DE LA COPIA: ES FIDELIDAD, NO AUTORIZACIÓN (A4).**
La lectura que resuelve la conversación propia para compartir MUST proyectar el **alcance declarado
completo** de la fila —`scope_kind` y **todas** sus entradas, con su tipo y sus sensibilidades—
junto con `id` y `title`, y la copia MUST escribir ese alcance **verbatim**, en el mismo orden.
MUST NOT tomarlo de ningún otro lado, y MUST NOT dejarlo a los DEFAULT de columna. Las entradas
(`conversation_scope_entries`) MUST leerse bajo los GUC del emisor y escribirse con
`owner_user_id` = receptor, después del padre. Los turnos MUST copiarse con su
`source_collection_ids` verbatim, `NULL` incluido
(`conversation-persistence §la-copia-preserva-la-procedencia-de-cada-turno`).

Esa proyección **cambió de razón, no de valor**. Bajo el eje viejo era entrada de autorización; con la
identidad en `id` solo, el path ya no coincide con la colección de la fila, así que una copia armada
desde el request aterrizaría en un alcance cuyo contenido no lleva: la **fila mentirosa** que el
ADR-040 rechaza. Con el desanidado no queda ningún alcance en el request que se pueda sustituir,
pero el valor equivocado sigue siendo alcanzable por la otra vía, y ya ocurrió: al no nombrar
`scope_kind` ni `area_id`, toda copia nacía con el DEFAULT `'general'` y sin área — un scope **más
ancho** que el de la fila que copia, y sin síntoma hasta que algo lo lee.

**Ésa es la frontera de sensibilidad que sobrevive**, y es la razón por la que el escenario de
degradación se **reencuadra** en vez de borrarse (ADR-040 Enmienda 1 pto. 2: los tests no se borran,
se reapuntan a la propiedad). La forma vieja del peligro —el destinatario alcanza menos que el
emisor— quedó **inconstruible**: exige acceso asimétrico, y mismo Nivel lo prohíbe por la prueba de
arriba. La forma viva es la misma frase con otro sujeto: **la copia declara un alcance más ancho que
el del original** —General en vez de una selección, o un área completa en vez de carpetas
explícitas, o menos entradas—. Se fija abajo, con su control positivo sobre la rama General.

**El orden de los tres pasos es normativo (A4).** El endpoint MUST resolver la fila propia **primero**
(404 si no existe o es ajena), **después** el predicado de Área+Nivel (403), y sólo entonces escribir
la copia. Bajo el predicado viejo el orden lo forzaba una dependencia de datos —la comprobación
necesitaba la colección de la fila—; el predicado nuevo sólo necesita dos `user_id`, así que
**nada más que el orden de las líneas lo sostiene**. Invertirlo convierte el endpoint en un oráculo de
existencia: un 403 le confirmaría al llamante que la conversación de otra persona existe.

Una conversación General es compartible como cualquier otra: el predicado no la consulta, y su modo
General MUST sobrevivir la copia sin sustituirse por ninguna selección.

Al éxito: MUST crear una conversación nueva con `owner_user_id` = destinatario, `shared_by_user_id` =
dueño original, `title` verbatim, el alcance declarado de la fila origen, y todos los turnos
existentes copiados preservando `turn_index` y su procedencia (ver
`compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal` en
`conversation-persistence`). MUST responder HTTP 201 con el `id` de la copia. El original MUST NOT
modificarse.
(Previously: la proyección y la copia nombraban `collection_id`, `scope_kind` y `area_id` —un único
área—; el párrafo "El único caso…" declaraba ese caso como el riesgo de snapshot aceptado
(`conversation-sharing-area-level §compartir-es-snapshot-y-el-riesgo-esta-aceptado`, REMOVED en este
cambio); y la alternativa estricta se descartaba porque una General tenía `collection_id IS NULL`.
Antes: la ruta era `POST /projects/{project_id}/conversations/{conversation_id}/share`; el endpoint
verificaba el acceso efectivo del **destinatario a la colección de la fila origen**, no fijaba el
orden de los tres pasos y la autorización se enunciaba como `Action.READ`. A3 retiró el path y movió
la puerta a `require_scope("compartir_conversaciones")`; A4 retiró la comprobación por colección.)

#### Scenario: compartir a un destinatario del mismo Área y Nivel crea la copia (A4)

- **GIVEN** una conversación propia de A, y B en la **misma** Área y el **mismo** Nivel que A
- **WHEN** A comparte con B
- **THEN** HTTP 201, existe una copia con `owner_user_id = B`, `shared_by_user_id = A`
- **AND** la conversación original de A no cambió
- _Verificación pytest (integración):_ `test_share_creates_the_copy_when_area_and_level_match` —
  **a renombrar** desde `test_share_conversation_with_recipient_having_project_access_creates_copy`
  (misma propiedad, mismo cuerpo; el nombre viejo nombra el predicado retirado y **miente sobre lo
  que el test verifica**, que es justamente la forma de defecto que este repo ya pagó tres veces)

#### Scenario: un destinatario que el predicado rechaza no deja ninguna fila escrita (A4)

La mitad **transaccional** del rechazo, que es lo único que este requirement aporta: **qué causa** un
rechazo lo fija `conversation-sharing-area-level`, con sus cuatro escenarios y sus dos mutaciones
nombradas. Acá se fija que el rechazo ocurre **antes** de cualquier escritura. Sin este escenario, una
implementación que copie primero y valide después devuelve 403 y deja la copia en la base.

- **GIVEN** una conversación propia de A y un destinatario que el predicado de Área+Nivel rechaza
- **WHEN** A intenta compartir con él
- **THEN** HTTP 403
- **AND** cero filas nuevas en `conversations`, en `conversation_messages` y en la selección para ese
  destinatario
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_share_to_a_rejected_recipient_writes_nothing` — **a renombrar** desde
  `test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing` (mismo
  cuerpo; el nombre viejo describe el predicado retirado, y su propio docstring ya declara que "el
  nombre es más viejo que el predicado")

#### Scenario: la copia MUST NOT declarar un alcance más ancho que el de la fila origen (A4)

**Frontera de sensibilidad — es el reencuadre del escenario de degradación, no su reemplazo.** La
forma viva del peligro **ya ocurrió en el código** con el eje viejo: sin nombrar el alcance, la copia
nacía `'general'`, que es el más ancho. Con la selección hay más maneras de ensanchar —perder una
entrada, o convertir carpetas explícitas en área completa— y ningún otro escenario las ve.

- **GIVEN** una conversación propia de A con `[A1:toda, A2:{C}]`, y B en la misma Área y el mismo
  Nivel que A
- **WHEN** A hace `POST /conversations/{id}/share` con `recipient_user_id = B`
- **THEN** HTTP 201
- **AND** la copia de B tiene exactamente `[A1:toda, A2:{C}]`, en ese orden — **no** General, **no**
  `A2:toda` y **no** una sola entrada
- _Verificación pytest (integración, frontera de sensibilidad — cubierta también por mutación;
  requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_shared_copy_preserves_the_source_scope_kind_and_area`
  — test EXISTENTE (PR5), **cuerpo modificado** (dos entradas, una de carpetas explícitas)

#### Scenario: una conversación General se copia como General (A4)

Control positivo del anterior, y **no es simetría decorativa**: sin él, un writer que hardcodee una
selección cualquiera pasa el escenario de arriba entero.

- **GIVEN** una conversación propia de A en modo General, y B en la misma Área y el mismo Nivel que A
- **WHEN** A la comparte con B
- **THEN** HTTP 201
- **AND** la copia de B es General y no tiene ninguna entrada
- _Verificación pytest (integración):_ `test_share_a_general_conversation_succeeds_for_the_same_area_and_level`
  — test EXISTENTE (PR5), **aserción modificada** (sin `area_id`)

#### Scenario: la copia preserva la procedencia de cada turno

- **GIVEN** una conversación propia de A cuyos dos turnos tienen procedencia `{Tecnología/P}` y
  `{Tecnología/C}`, y B en la misma Área y Nivel
- **WHEN** A la comparte con B
- **THEN** los turnos de la copia tienen exactamente esa procedencia, turno por turno
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_share_copy_preserves_the_provenance_of_each_turn` — reemplaza a
  `test_share_copy_takes_the_collection_id_of_the_source_row`, cuya columna se retiró

#### Scenario: la lectura de la fila origen proyecta su alcance declarado completo (A4)

Guarda textual sobre la sentencia, no sobre el comportamiento. Existe porque los escenarios de
fidelidad de arriba son de integración y **se auto-saltean sin Docker**: sin esta guarda, quitar
el alcance de la proyección deja la suite verde en cualquier máquina sin daemon.

- **GIVEN** la lectura que resuelve la conversación propia para compartir
- **WHEN** se inspecciona lo que proyecta
- **THEN** proyecta `id`, `title`, `scope_kind` y las entradas de la selección, y **no** nombra
  `collection_id`
- _Verificación pytest (unit):_ `test_the_share_source_read_projects_the_whole_declared_scope_of_the_row`
  — test EXISTENTE, **aserción modificada** (sin `collection_id`, con las entradas)

#### Scenario: una conversación ajena responde 404 aunque el destinatario también sea inválido (A4)

Control de **orden**, y el orden dejó de estar sostenido por los datos: el predicado de Área+Nivel sólo
necesita dos `user_id`, así que nada impide evaluarlo antes de resolver la fila. Si se evalúa antes, un
403 le confirma al llamante que la conversación ajena existe. El escenario de 404 de abajo no lo ve —su
destinatario es válido, así que pasa con las dos órdenes.

- **GIVEN** una conversación de B, y un destinatario que el predicado de Área+Nivel rechazaría
- **WHEN** A intenta compartir el `conversation_id` de B con ese destinatario
- **THEN** HTTP 404 — nunca 403
- _Verificación pytest (integración, frontera de seguridad):_
  `test_share_of_a_foreign_conversation_is_404_even_when_the_recipient_is_ineligible`

#### Scenario: el destinatario puede continuar su copia sin afectar el original

- **GIVEN** una copia recién compartida a B
- **WHEN** B hace `POST /query` con el `conversation_id` de la copia
- **THEN** el turno nuevo se agrega a la copia de B, autorizado contra el alcance persistido de la
  copia y los grants actuales de B
- **AND** la conversación original de A no gana ningún turno
- _Verificación pytest:_ `test_recipient_can_continue_shared_copy_without_affecting_original` — test
  EXISTENTE, **cuerpo modificado** (la repregunta no envía alcance)

#### Scenario: compartir una conversación ajena responde 404, no 403

- **GIVEN** dos personas de la misma org, y una conversación del dueño B
- **WHEN** A intenta compartir el `conversation_id` de B
- **THEN** HTTP 404 (invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`)
- _Verificación pytest:_ `test_share_foreign_conversation_returns_404` — test EXISTENTE, sin cambios

### Requirement: el-titular-de-conjunto-vacio-alcanza-su-propio-historial

**Un titular cuyo conjunto autorizado de colecciones es vacío MUST poder ejercer las cinco rutas de
conversación propia sobre sus propias filas.** Ninguna ruta de conversación propia MUST exigir
pertenencia a una colección: si `POST /query` persiste una conversación para ese sujeto —y MUST
hacerlo, `general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`—, entonces
esa fila MUST ser legible, continuable, renombrable, borrable y compartible por su dueño.

**La propiedad es de cierre, no de ruta:** todo estado que el sistema le permite CREAR a un sujeto,
el sistema MUST permitirle LEERLO y DESTRUIRLO. Una fila creable e inalcanzable es el estado que
`api/routers/conversations.py` ya declara *"actively WRONG"* —*"a permanently undeletable row"*— y
que este cambio cerró por el eje del permiso nombrado; A3 lo cierra por el eje de la colección.

**El conjunto vacío es una configuración LEGAL, no un error de aprovisionamiento**, y por eso el
defecto MUST NOT cerrarse aprovisionando ni rechazando: §5.3 admite un Miembro de área cuyo Nivel no
habilita ninguna carpeta, y `authorize_scope` tiene prohibido colapsar *scope vacío* con *scope
irresoluble*.

Este requirement MUST NOT leerse como permiso para relajar ninguna otra frontera: la frontera del
recurso sigue siendo la RLS de propietario, y las rutas de **contenido** (`/collections/{collection_id}/…`)
conservan su 403 por membresía sin cambios.

#### Scenario: el ciclo completo de una conversación con conjunto autorizado vacío

Escenario de extremo a extremo, y es el que reproduce el defecto: cada paso por separado ya está
cubierto arriba, pero lo que estaba roto era la **secuencia** —se podía crear y listar, y no se podía
abrir ni borrar—.

- **GIVEN** un Miembro de área correctamente aprovisionado cuyo Nivel no habilita ninguna carpeta, de
  modo que `profile.collection_ids` es vacío
- **WHEN** hace `POST /query` en modo General, y luego, con el `conversation_id` que la respuesta
  devolvió: `GET /conversations`, `GET /conversations/{id}`, `PATCH /conversations/{id}` y
  `DELETE /conversations/{id}`
- **THEN** el `POST /query` responde 200 con 0 chunks y la conversación queda persistida
- **AND** las cuatro operaciones siguientes responden 2xx — **ninguna** responde 403
- **AND** después del `DELETE`, la fila y sus turnos no existen
- _Verificación pytest (integración, Postgres real):_
  `test_owner_with_an_empty_authorized_set_completes_the_full_conversation_lifecycle`

#### Scenario: control positivo — un titular con colecciones sigue teniendo el mismo ciclo

Sin este control, una implementación que rompa el caso normal para arreglar el vacío pasa el
escenario de arriba entero.

- **GIVEN** un Miembro con dos colecciones habilitadas
- **WHEN** ejecuta la misma secuencia sobre una conversación de área
- **THEN** las cinco operaciones responden 2xx y el borrado destruye la fila
- _Verificación pytest (integración):_ `test_owner_with_collections_completes_the_same_lifecycle`

#### Scenario: la frontera de propietario NO se relaja

Control negativo, y el que impide leer este requirement como una apertura.

- **GIVEN** dos personas de la misma organización, la segunda con `profile.collection_ids` vacío
- **WHEN** la segunda invoca `GET`, `PATCH` y `DELETE` sobre el `conversation_id` de la primera
- **THEN** las tres responden 404 —invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`— y nunca 200
- **AND** la conversación de la primera sigue existiendo intacta
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_an_empty_set_subject_still_cannot_reach_another_owners_conversation`

### Requirement: toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada

`_resolve_conversation_scope` cae a **General** cuando el request no declara `scope_kind`, y su
propio docstring declara que la guarda contra el abuso de ese default *"todavía no existe"* y que la
DEBE escribir la unidad 3.5, *"en el mismo commit que le da a esta factory su primer endpoint"*. A3
suma a `require_scope()` las cuatro rutas de conversación propia que desanida, así que MUST existir
el guardrail `test_require_scope_routes_declare_a_scope_or_are_allowlisted`.

**Corrección C1 — ni este requirement ni el guardrail MUST nombrar un conteo absoluto de rutas.**
La primera redacción decía que A3 llevaba los endpoints de `require_scope()` *"de uno a seis"* y
pedía un escenario con *"exactamente seis entradas"*. **Era falso al escribirse y se verificó contra
la app:** el conteo omitía las **siete** rutas de `personal-projects` que PR4 registró en esta misma
factory, así que el conjunto ya era nueve antes de A3 y es trece después. Hardcodear seis habría
dejado el guardrail **rojo contra una app correcta**, que es peor que uno vacuo. Y el defecto no es
el número equivocado sino la clase: **cualquier ruta nueva sobre esta factory vuelve falso el
número el día que se agrega**, así que un conteo absoluto es un requirement que caduca solo. Lo que
se exige es una **igualdad exacta de conjuntos** contra un inventario declarado, que es
estrictamente más fuerte que cualquier total y no envejece.

El guardrail MUST enumerar toda ruta protegida por `require_scope()` y exigir que cada una **declare
un scope en su request** o **esté en una lista razonada**, con una razón escrita por entrada — el
mismo mecanismo que `_NO_AUTHORIZATION_DECISION`. Poner un endpoint de contenido en esta factory sin
declarar scope MUST ser un acto visible y revisable, nunca una omisión silenciosa.

**Las cinco rutas de conversación propia MUST estar en la lista razonada, con esta razón:** el alcance
de una conversación vive en su FILA —su selección persistida—, no en la URL ni en el body, y a la
altura de una dependencia todavía no hay transacción con la que leerlo; su frontera es la RLS de
propietario, no el alcance. `POST /query` MUST NOT estar en la lista: declara su alcance en el body
para la consulta que crea una conversación. Que en una repregunta ese alcance se ignore y mande el
persistido (`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`) no lo saca de
la mitad declarante: la declaración existe en su schema y decide la conversación nueva.
(Previously: la razón de la lista nombraba el scope de la fila como `scope_kind`/`area_id`, y
`POST /query` declaraba su scope en el body en todos los casos, sin distinguir la repregunta.)

**El conjunto recorrido MUST derivarse de la app registrada**, nunca del inventario: un guardrail
que lee la lista como fuente de verdad no puede fallar nunca.

**El guardrail MUST NOT poder pasar por vacuidad.** Un guardrail que recorre un conjunto vacío pasa
sin poder fallar y además afirma que sí protege — la clase que este repo ya midió tres veces. Por eso
el guardrail MUST aseverar además que el conjunto recorrido **no está vacío** y que es **exactamente
igual** al inventario declarado. El inventario MUST tener sus **dos** mitades escritas —las rutas
allowlisteadas y las que declaran su scope— y las dos MUST ser disjuntas: sin la segunda mitad, una
ruta nueva que declare su scope entra sin que nadie la registre, y con un total en vez de un
conjunto una ruta que se va y otra que llega en el mismo commit se cancelan.

#### Scenario: toda ruta de require_scope declara scope o está allowlisteada con razón

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumeran las rutas protegidas por `require_scope()`
- **THEN** el conjunto no está vacío y contiene `POST /query`
- **AND** es **exactamente igual** al inventario declarado — ninguna aserción nombra un total
- **AND** cada una declara `scope_kind` en su request o figura en la lista razonada con una razón no
  vacía
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted`

#### Scenario: una ruta de require_scope sin scope y sin entrada en la lista falla el guardrail

Control positivo sin el cual la lista puede crecer sola: si el guardrail se implementa leyendo la
lista como fuente de verdad en vez de la app, nunca falla.

- **GIVEN** una app fixture con una ruta protegida por `require_scope()` que no declara `scope_kind`
  y **no** está en la lista razonada
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando el método y el path de la ruta
- _Verificación pytest:_ `test_an_undeclared_require_scope_route_fails_the_guardrail`

#### Scenario: una entrada de la lista con razón vacía falla el guardrail

- **GIVEN** una app fixture cuya ruta de `require_scope()` figura en la lista con razón vacía
- **WHEN** se corre el guardrail
- **THEN** falla
- _Verificación pytest:_ `test_an_allowlist_entry_without_a_reason_fails_the_guardrail`

#### Scenario: una entrada rancia de la lista falla el guardrail (C1)

Mitad complementaria de la igualdad de conjuntos. Sin ella, la lista sigue excusando una ruta que
dejó de existir, y una excusa sin sujeto es exactamente lo que preaprueba a la próxima ruta que
reutilice ese método y path.

- **GIVEN** un inventario que allowlistea una ruta que la app ya no protege con `require_scope()`
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando la entrada rancia
- _Verificación pytest:_ `test_a_stale_allowlist_entry_fails_the_guardrail`

#### Scenario: una ruta que declara su scope pero no está en el inventario falla el guardrail (C1)

**Es el escenario que un conteo no puede tener, y por eso es el matador de C1.** Una ruta que
declara `scope_kind` pasa el predicado de arriba sin figurar en ninguna lista; con un total, que
entre una y se vaya otra en el mismo commit deja el número intacto. Sólo la igualdad de conjuntos lo
ve.

- **GIVEN** una app fixture con una ruta de `require_scope()` que **sí** declara `scope_kind` en su
  body, y un inventario declarado que no la incluye
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando la ruta que sobra en la app
- _Verificación pytest:_ `test_a_declaring_route_missing_from_the_inventory_fails_the_guardrail`

#### Scenario: control positivo — agregar una ruta a la factory y al inventario deja el guardrail verde (C1)

Sin él, un guardrail que falle siempre satisface los tres negativos de arriba, y —lo que C1 arregla—
uno que hardcodee un total quedaría rojo contra una app correcta sin que ningún escenario lo diga.

- **GIVEN** una app fixture con una ruta de `require_scope()` nueva, registrada también en el
  inventario declarado con su razón
- **WHEN** se corre el guardrail
- **THEN** pasa
- _Verificación pytest:_ `test_a_new_route_registered_in_the_inventory_keeps_the_guardrail_green`

### Requirement: la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector

Trazabilidad: §5.6 (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:313-322`),
que deja abierta la elección snapshot/retroactiva; el usuario eligió **retroactiva** y la extendió a
**toda** conversación, propia y recibida (Q1).

En **cada** lectura de una conversación —`GET /conversations/{conversation_id}` y
`GET /conversations`— el servidor MUST evaluar cada turno contra el **conjunto legible actual del
lector**: las colecciones que sus grants vigentes le habilitan en el momento de la lectura
(`profile.collection_ids`, el mismo conjunto que resolvería General). La evaluación MUST NOT
depender del alcance de la conversación, de quién la creó ni de si es una copia compartida, y MUST
NOT reutilizar el resultado de una lectura anterior.

La procedencia de cada turno es `conversation_messages.source_collection_ids`
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`). Un turno
es **visible** si y solo si su procedencia **no es `NULL`** y está **contenida** en el conjunto
legible del lector:

| `source_collection_ids` | Visibilidad |
|---|---|
| `'{}'` (sin citas: rechazo, falta de contexto, turno fallido con `answer` nulo — T8) | visible siempre |
| no vacío | visible sii **todas** sus colecciones están en el conjunto legible del lector |
| `NULL` (procedencia incierta: turno legacy que el backfill no pudo resolver, Q2) | **oculto** para todo lector |

Una colección borrada deja en la procedencia un id que ningún perfil contiene: el turno queda oculto.

**Turno oculto.** MUST seguir apareciendo en su posición, como marcador con `id`, `turn_index`,
`created_at` y `hidden: true`, y con `question`, `answer`, `sources`, `usage`, `confidence`,
`retrieval_agreement` y `feedback` nulos. El contenido MUST nulificarse en la propia consulta SQL, de
modo que no salga de la base. Ocupa su lugar en la ventana de `limit`/`before` como cualquier otro
turno, y el cursor `before` sigue siendo válido.

**Estado de acceso.** El detalle y cada fila del listado MUST traer
`access_state: "ok" | "partial" | "blocked"`, calculado sobre **todos** los turnos de la
conversación, no sobre la página: `ok` si ningún turno está oculto, `partial` si alguno lo está y
alguno no, y `blocked` si la conversación tiene al menos un turno y **ninguno** es visible.

**Conversación bloqueada.** Con `access_state: "blocked"` el detalle MUST responder HTTP 200 sin
contenido de ningún turno. MUST NOT responder 403 ni 404 por esta regla: la fila sigue siendo del
lector, y renombrarla, borrarla y listarla no cambian
(`§el-titular-de-conjunto-vacio-alcanza-su-propio-historial`, propiedad de cierre).

**Ocultar no es borrar.** Si el lector recupera el acceso, la lectura siguiente MUST volver a
mostrar el turno completo.

**El listado no excluye por esta regla.** `GET /conversations` MUST seguir devolviendo toda
conversación propia —también las recibidas por compartir, que son filas propias del receptor—,
incluidas las bloqueadas, con su `title` **original** sin modificar y su `message_count` sin cambios.
La marca visible de conversación bloqueada la agrega el cliente a partir de `access_state`
(`chat-query §una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible`).
**Trade-off aceptado por el usuario** (2026-10-02, `exploration.md` Q3 de spec/design): el título
original —derivado de la primera pregunta, que puede estar oculta— queda visible; se eligió frente a
un título neutro.

**Un turno oculto MUST NOT alimentar ninguna repregunta ni aceptar un voto.** El pipeline RAG usa
historial desde `streaming-e-hilo-de-conversacion`: los turnos que este requirement oculta para el
lector MUST NOT llegar a la reescritura, al retrieval ni a la generación de su repregunta
(`query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`), y MUST NOT poder
votarse (`answer-feedback §un-turno-no-votable-responde-404-indistinguible`). El historial, el voto
y esta lectura MUST usar **el mismo** predicado de visibilidad, no tres copias.
(Previously: "Hoy el pipeline RAG no usa historial (C4 de la propuesta); si alguna vez lo usa, los
turnos que este requirement oculta para el lector MUST NOT llegar al retrieval ni a la generación de
su repregunta"; el marcador oculto no tenía `feedback` porque no existía.)

#### Scenario: un turno propio que cita una carpeta revocada se oculta

- **GIVEN** una conversación propia con tres turnos: el primero cita `Tecnología/P`, el segundo
  `Tecnología/C` y el tercero `Tecnología/P`
- **WHEN** el dueño pierde `(Tecnología, C)` y abre el detalle
- **THEN** HTTP 200, el primero y el tercero vienen completos y el segundo viene con `hidden: true`,
  su `id`, su `turn_index`, su `created_at` y `question`, `answer`, `sources` y `feedback` nulos
- **AND** `access_state == "partial"`
- _Verificación pytest (integración, Postgres real, frontera de seguridad — cubierta también por
  mutación; requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read` — test EXISTENTE, **cuerpo modificado** (afirma también `feedback` nulo, con el turno votado de antemano)

#### Scenario: un turno que cita dos carpetas se oculta si falta cualquiera

- **GIVEN** un turno que cita `Tecnología/P` y `Marketing/C`
- **WHEN** el lector conserva `(Tecnología, P)` y pierde `(Marketing, C)`
- **THEN** el turno viene oculto — no basta con leer una de sus carpetas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_is_hidden_when_any_of_its_cited_folders_is_unreadable`

#### Scenario: recuperar el acceso vuelve a mostrar el turno

- **GIVEN** el turno oculto del escenario anterior
- **WHEN** un Admin le devuelve `(Marketing, C)` al lector y éste abre el detalle otra vez
- **THEN** el turno viene completo, con su pregunta, su respuesta y sus citas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_regaining_access_shows_the_hidden_turn_again`

#### Scenario: un turno sin citas es siempre visible

- **GIVEN** un turno con `source_collection_ids = '{}'` (falta de contexto) y otro fallido con
  `answer` nulo y `'{}'`
- **WHEN** el lector no tiene ninguna carpeta habilitada
- **THEN** los dos vienen completos y `access_state == "ok"`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_without_citations_is_always_visible`

#### Scenario: sin ningún turno visible la conversación se bloquea con 200

- **GIVEN** una conversación propia cuyos dos turnos citan sólo `Tecnología/C`
- **WHEN** el dueño pierde `(Tecnología, C)` y abre el detalle
- **THEN** HTTP 200 con `access_state == "blocked"` y ningún contenido de turno
- **AND** `GET /conversations` la sigue listando con su `title` original y `access_state == "blocked"`,
  y `PATCH` y `DELETE` sobre ella responden 2xx
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_conversation_with_no_visible_turn_is_blocked_but_stays_listed_and_deletable`

#### Scenario: el estado bloqueado se calcula sobre toda la conversación, no sobre la página

- **GIVEN** una conversación de tres turnos donde sólo el `turn_index` 0 es visible
- **WHEN** `GET /conversations/{id}?limit=2`
- **THEN** los dos turnos de la página vienen ocultos y `access_state == "partial"`, no `"blocked"`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_access_state_is_computed_over_every_turn_not_the_page`

#### Scenario: una procedencia NULL se oculta para todo lector

- **GIVEN** un turno con `source_collection_ids IS NULL` —el backfill de la migración no resolvió su
  fuente (`conversation-persistence §la-migracion-conserva-el-significado-de-cada-conversacion-legacy`)—
- **WHEN** lo lee un usuario con acceso a todas las carpetas de la organización
- **THEN** el turno viene oculto
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_a_turn_with_null_provenance_is_hidden_for_every_reader`

#### Scenario: una colección borrada oculta los turnos que la citan

- **GIVEN** un turno con procedencia `{col-X}` y la colección `col-X` borrada después
- **WHEN** lo lee un usuario con acceso a todas las carpetas que quedan
- **THEN** el turno viene oculto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_citing_a_deleted_collection_is_hidden`

#### Scenario: los turnos ocultos ocupan su lugar en la ventana

- **GIVEN** una conversación de tres turnos con `turn_index` 0, 1 y 2, el 2 oculto
- **WHEN** `GET /conversations/{id}?limit=2`
- **THEN** vienen los turnos 1 (completo) y 2 (oculto), en ese orden
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_hidden_turns_keep_their_place_in_the_detail_window`

#### Scenario: lectura, historial y voto comparten el predicado de visibilidad

Sin este escenario, tres implementaciones del predicado pueden divergir y la que diverge es la que
fuga: una lectura correcta convive con un historial o un voto que deja pasar el turno oculto.

- **GIVEN** el código del repositorio de conversación
- **WHEN** se inspeccionan la consulta de detalle, la de historial y el `UPDATE` de feedback
- **THEN** las tres construyen la condición de visibilidad desde la misma función, y mutarla deja rojos a la vez los tests de lectura oculta, de historial D8 y de feedback D8
- _Verificación pytest (unit + mutación):_ `test_detail_history_and_feedback_share_one_visibility_predicate`

---

### Requirement: el-turno-visible-expone-su-feedback

Cada turno **visible** del detalle (`GET /conversations/{conversation_id}`) MUST traer
`feedback: {value: "up" | "down", comment: string | null} | null` con el voto persistido de su dueño
(`null` sin voto). Un turno oculto MUST traer `feedback: null`
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`). La fecha del voto MUST NOT
exponerse. El listado (`GET /conversations`) MUST NOT exponer votos.

#### Scenario: el detalle trae el voto de cada turno visible

- **GIVEN** una conversación con un turno `up`, uno `down` con comentario y uno sin voto
- **WHEN** el dueño lee el detalle
- **THEN** los tres traen `feedback` con `{value: "up", comment: null}`, `{value: "down", comment: <texto>}` y `null` respectivamente
- _Verificación pytest (integración):_ `test_detail_turns_expose_their_feedback`

#### Scenario: el listado no expone votos

- **GIVEN** la misma conversación
- **WHEN** `GET /conversations`
- **THEN** ninguna fila tiene la clave `feedback` en ningún nivel
- _Verificación pytest (integración):_ `test_conversation_list_does_not_expose_feedback`

---

### Requirement: la-ruta-de-feedback-y-el-stream-siguen-las-reglas-de-las-rutas-propias

`PUT /conversations/{conversation_id}/messages/{message_id}/feedback` MUST seguir el patrón de
composition root de `§handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio`
(GUC antes del primer SQL, adaptador por-request, `org_id` y `sub` sólo de los claims), MUST responder
404 —nunca 403— ante una conversación o turno invisible
(`§conversacion-invisible-por-rls-responde-404-no-403`), y su respuesta MUST NOT incluir
`owner_user_id` ni `org_id` (`§esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id`).
En el inventario de `§toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada`, la
ruta de feedback MUST figurar en la lista razonada con la misma razón que las otras rutas de
conversación propia, y `POST /query/stream` MUST figurar entre las que declaran su alcance en el body,
igual que `POST /query`.

#### Scenario: el PUT de feedback setea el GUC antes de su primer SQL

- **GIVEN** espías de `set_tenant_guc` y del adaptador de conversación
- **WHEN** se vota con éxito
- **THEN** `set_tenant_guc` se llamó antes del primer método del adaptador
- _Verificación pytest:_ `test_conversation_handlers_set_guc_before_any_conversation_sql` — test EXISTENTE, **cobertura ampliada** a la ruta de feedback

#### Scenario: el inventario de require_scope incluye las dos rutas nuevas

- **GIVEN** la app de producción
- **WHEN** corre el guardrail del inventario
- **THEN** pasa con la ruta de feedback en la lista razonada (razón no vacía) y `POST /query/stream` entre las que declaran scope
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted` — test EXISTENTE, **inventario ampliado**

#### Scenario: la respuesta del voto no filtra identidad ni tenant

- **GIVEN** un `PUT` de feedback exitoso
- **WHEN** se inspecciona el cuerpo
- **THEN** no contiene `owner_user_id` ni `org_id`
- _Verificación pytest:_ `test_conversation_responses_omit_owner_user_id_and_org_id` — test EXISTENTE, **cobertura ampliada** a la ruta de feedback
