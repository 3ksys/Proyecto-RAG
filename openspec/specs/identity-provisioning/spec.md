# Spec: identity-provisioning

> **Capability:** `identity-provisioning`
> **Origen:** capability NUEVA, creada al archivar tres cambios encadenados, en este orden:
> 1. `openspec/changes/identity-authz-and-areas/specs/identity-provisioning/spec.md` — la creó
>    (`## ADDED Requirements`, 8 requirements / 24 escenarios).
> 2. `openspec/changes/google-idp-and-backend-session/specs/identity-provisioning/spec.md` —
>    `## ADDED Requirements` (+2 requirements: resolución por id de usuario y `email` como fuente
>    de display).
> 3. `openspec/changes/self-service-tekiio-provisioning/specs/identity-provisioning/spec.md` —
>    `## ADDED Requirements` (+2: aprovisionamiento self-service y `display_name`) y
>    `## MODIFIED Requirements` (supersede `resolucion-de-identidad-por-id-de-usuario` y
>    `mobeats-identity-rol-de-lectura-pre-guc`, y aporta
>    `el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token`).
> **Merge:** realizado al archivar los tres cambios (2026-09-02). El orden es load-bearing: el
> conjunto de columnas del GRANT de `mobeats_identity` pasó de SEIS (capa 1) a SIETE (capa 3), y
> mergear la capa 3 antes que la 1 habría dejado el conjunto de seis como texto final, reinstalando
> la cita colgada `test_mobeats_identity_grant_covers_exactly_six_columns` y el riesgo de un
> `REVOKE SELECT (display_name)` que rompe el saludo de `GET /me`.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** ninguna — todo lo que
> sigue a `## Requirements` es normativo.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 3**: `aprovisionamiento-self-service-en-el-primer-login`, `bootstrap-del-primer-admin-por-comando-cli-idempotente`, `resolucion-de-permisos-a-tres-niveles-mas-especifico-gana`. **Agrego 2**: `el-retorno-de-google-distingue-dominio-no-autorizado-de-otras-fallas`, `el-callback-oidc-muestra-un-mensaje-distinto-para-dominio-no-autorizado`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/identity-provisioning/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `usuarios-invitacion-y-borrado`** (carril Grande, UAT-54779 parte U-02b y P-11, archivado el 2026-10-23). **Agregó 1**: `borrar-un-pending-no-bloquea-su-login-con-self-service`. **Modificó 1**: `revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist` (la desactivación por API, un `inactive` no se re-aprovisiona, reactivar no rehabilita tokens viejos).
> Delta de origen: `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/specs/identity-provisioning/spec.md`. Evidencia, review (4R, espejo `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/usuarios-invitacion-y-borrado/archive-report` (Engram).
> Bloques copiados enteros del delta; sin ajustes de archivado (las marcas "a crear" se conservan como en el delta: los tests existen y el verify los corrió).
>
> **Modificado por `edit-user-display-name`** (carril Medio, OpenProject #55744, archivado el 2026-12-02). **Agregó 1**: `un-nombre-editado-sobrevive-al-login` (después de `el-display-name-del-llamante-es-la-fuente-de-saludo`), que fija como contrato que el login no reescribe `display_name` sobre una fila existente.
> Delta de origen: `openspec/changes/archive/2026-12-02-edit-user-display-name/specs/identity-provisioning/spec.md`. Evidencia en `sdd/edit-user-display-name/apply-progress` (Engram) y `sdd/edit-user-display-name/archive-report`.
> Bloque copiado entero del delta; ajuste de archivado: las marcas "a crear" se quitaron (la ubicación del test ya estaba citada y el test existe).

| Campo | Valor |
|-------|-------|
| Capability | `identity-provisioning` |
| Changes | `identity-authz-and-areas`, `google-idp-and-backend-session`, `self-service-tekiio-provisioning` |
| Trazabilidad | `design.md` §1.1, §2, §4, §5, §7 (capa 1); D4, D5, PRD :122 (capa 2); `proposal.md` Scope §1, Decisiones A/B, Risks #2/#3/#5 (capa 3) |
| Decisiones resueltas | D3 (la fuente de verdad de permisos es la BD, no el token); D6 (tabla de estados de `users`); Decisión A (`granted_via`); Decisión B (`active` directo en self-service) |
| ADR relacionados | ADR-038 (supersede ADR-002: la blacklist Valkey por `jti` se retiró — ver `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`; la capability `jwt-revocation` se borró el 2026-09-07), ADR-011 |
| Archivos afectados | `infrastructure/persistence/postgres/identity_adapter.py`, `ports/identity_port.py`, `api/settings.py`, `api/routers/identity.py`, `api/middleware/auth.py`, migraciones de `users` / `role_grants` |
| Habilita | `jwt-middleware` §revocacion-en-tiempo-real-por-request, `backend-session-tokens` |
| Modo testing | **Strict TDD — pytest** (unit + integración con testcontainers Postgres) |

---

## Requirements

### Requirement: ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email

El backend MUST resolver la identidad buscando en `users` por **email verificado** del IdP, nunca
por subject. El resultado MUST seguir la tabla de D6: sin fila → 401; `pending` → activa la fila
(`status='active'`, guarda `idp_subject`, setea `activated_at`) en ese mismo login y continúa;
`active` → continúa; `inactive` → 401.

#### Scenario: email sin fila en users es rechazado

- **GIVEN** un ID token con `email_verified=true` y un email sin fila en `users`
- **WHEN** se resuelve la identidad
- **THEN** HTTP 401
- _Verificación pytest:_ `test_login_unknown_email_returns_401`

#### Scenario: usuario pending se activa en el primer login exitoso

- **GIVEN** una fila `status='pending'`, `idp_subject=NULL` para ese email
- **WHEN** se resuelve la identidad con un `sub` de Google
- **THEN** la fila queda `status='active'`, `idp_subject` = ese `sub`, `activated_at` seteado
- **AND** la request continúa (no 401)
- _Verificación pytest (integración, testcontainers):_ `test_login_pending_user_activates_and_stores_idp_subject`

#### Scenario: usuario inactive es rechazado

- **GIVEN** una fila `status='inactive'`
- **WHEN** se resuelve la identidad
- **THEN** HTTP 401
- _Verificación pytest:_ `test_login_inactive_user_returns_401`

#### Scenario: usuario active con subject ya asignado y distinto es rechazado

- **GIVEN** una fila `active` con `idp_subject = "sub-A"`
- **WHEN** llega un token con `sub = "sub-B"` para el mismo email
- **THEN** HTTP 401 (el email no prueba identidad si el subject no coincide)
- _Verificación pytest:_ `test_login_active_user_with_mismatched_subject_returns_401`

#### Scenario: usuario active sin subject registrado es rechazado (coincidencia POSITIVA)

La guarda de subject MUST exigir coincidencia **positiva** (`idp_subject == sub`), no ausencia de
discrepancia. Una guarda de la forma `idp_subject is not None and idp_subject != sub` cortocircuita
sobre el NULL y **concede identidad resuelta, con `project_ids` y `roles`, para CUALQUIER `sub`** —
falla ABIERTA. Esta es la mitad de código de una defensa en dos capas.

- **GIVEN** una fila `status='active'` con `idp_subject IS NULL`
- **WHEN** llega un token con cualquier `sub`
- **THEN** HTTP 401
- _Verificación pytest (unit, fila entregada a mano):_
  `test_active_row_with_null_idp_subject_rejects_any_subject`

#### Scenario: la base hace imposible el estado `active` sin `idp_subject`

La otra mitad de la defensa. La capa de código es la que se olvida; la de base es la que no.

- **GIVEN** la migración de S1 aplicada
- **WHEN** un escritor intenta `INSERT` o `UPDATE` de una fila con `status='active'` y
  `idp_subject IS NULL`
- **THEN** Postgres MUST rechazar la escritura por la constraint
  `users_active_requires_idp_subject`
- _Verificación pytest (integración, testcontainers):_
  `test_active_row_without_idp_subject_is_rejected_by_the_database`

---

### Requirement: mobeats-identity-rol-de-lectura-pre-guc

MUST existir el rol de base `mobeats_identity`: `LOGIN`, `NOINHERIT`, `NOSUPERUSER`,
`NOBYPASSRLS`, con `GRANT SELECT` de exactamente `(id, org_id, email, status, idp_subject,
tokens_valid_from, display_name)` sobre `users`, y una política `identity_lookup_users` cuyo
`USING` solo matchea cuando `app.current_org_id` está vacío/ausente.

`display_name` entra por la MISMA razón que `email` en su momento: el token de sesión no lleva
ninguno de los dos (design D4), así que la lectura per-request (`resolve_by_user_id`) es el único
lugar donde el camino autenticado puede obtenerlos, y `GET /me` es su lector. El GRANT es
column-scoped y aditivo: no toca ninguno de los otros seis privilegios.

**Lo que esa política NO garantiza.** `tenant_isolation_users` es preexistente (migración B2), **no
lleva cláusula `TO`** —así que aplica también a este rol— y Postgres hace **OR** de las políticas
permisivas. El predicado efectivo de `mobeats_identity` sobre `users` es por lo tanto
`org_id = GUC` **OR** `GUC IS NULL`, **no** "solo con el GUC vacío". Con el GUC apuntando a un org
real, este rol **sí** ve las filas de ese org. No es exposición en este slice (la conexión de
identidad es un engine físicamente separado, `_lookup` corre **sin** GUC, y las siete columnas son
subconjunto de lo que `mobeats_app` ya lee), pero afirmar la propiedad prolija dejaría un invariante
que la base nunca hizo cumplir. **Angostar `identity_lookup_users` NO cierra la ventana con el GUC
puesto**: la política que habría que mover es `tenant_isolation_users`.

#### Scenario: mobeats_identity no ve nada con un GUC de org que no posee filas

- **GIVEN** una conexión como `mobeats_identity` con `app.current_org_id` seteado a un org **sin
  filas propias**
- **WHEN** se hace `SELECT` sobre `users`
- **THEN** 0 filas (ambas políticas deniegan, por la misma razón inequívoca)
- _Verificación pytest (integración, testcontainers):_ `test_mobeats_identity_sees_nothing_with_org_guc_set`

#### Scenario: con un GUC que SÍ matchea, mobeats_identity ve las filas de ese org

La conducta real de la combinación OR, fijada a propósito para que un cambio futuro no se apoye en
la propiedad que la base no cumple.

- **GIVEN** una conexión como `mobeats_identity` con `app.current_org_id` seteado a un org **que
  tiene filas**
- **WHEN** se hace `SELECT` sobre `users`
- **THEN** ve las filas de **ese** org (vía `tenant_isolation_users`), y **solo** de ese org — una
  fila de otro org sí sería una fuga cross-tenant
- _Verificación pytest (integración, testcontainers):_
  `test_mobeats_identity_with_a_matching_org_guc_sees_that_orgs_users`

#### Scenario: mobeats_app no ve nada sobre users sin el GUC de org puesto

- **GIVEN** una conexión como `mobeats_app` sin `app.current_org_id` seteado
- **WHEN** se hace `SELECT` sobre `users`
- **THEN** 0 filas (la política de `tenant_isolation_users` sigue aplicando; `identity_lookup_users`
  no lleva cláusula `TO mobeats_app`)
- _Verificación pytest:_ `test_mobeats_app_sees_nothing_without_org_guc`

#### Scenario: la migración crea el rol con las columnas exactas otorgadas

- **GIVEN** la migración de S1 más la de `self-service-tekiio-provisioning`, ambas aplicadas
- **WHEN** se consulta `information_schema.column_privileges` para `mobeats_identity` sobre `users`
- **THEN** el conjunto de columnas con `SELECT` es exactamente `{id, org_id, email, status,
  idp_subject, tokens_valid_from, display_name}`
- **AND** restaurar el conjunto de seis rompería el saludo de `GET /me`, no solo un test
- _Verificación pytest:_ `test_mobeats_identity_grant_covers_exactly_seven_columns`

---

### Requirement: resolucion-de-permisos-a-tres-niveles-mas-especifico-gana

La resolución de identidad MUST expandir las concesiones de acceso del usuario al conjunto de
`(collection_id, sensibilidad)` que puede leer, recorriendo los alcances disponibles. La expansión
de un alcance de **área** al conjunto de sus colecciones MUST conservarse: es el mecanismo que
sostiene el acceso por Área del modelo nuevo.

**La precedencia por especificidad se retira, y esto no es una simplificación: es la propiedad que
el modelo nuevo exige.** Las concesiones MUST **unirse**, nunca competir. No existe "un grant más
específico degrada a uno más amplio", porque no hay un orden entre sujetos ni entre sensibilidades
que permita decir cuál es más permisivo (§5.2: `P`, `R` y `C` son booleanos independientes). La
**ausencia** de concesión MUST significar denegado, y una concesión MUST NOT poder revocar a otra:
revocar es borrar la fila, no agregar una fila que gane.

El resultado MUST alimentar la respuesta de identidad
(`la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad`, `level-access-grants`) y MUST NOT
alimentar `claims.roles` ni ningún mapa de roles en el token: ADR-038 ya establece que la
autorización se resuelve en Postgres por request.
(Previously: expandía a `(collection_id, role)` y, ante colisión, ganaba el alcance más específico
—`collection > area > org`— "nunca el rol más permisivo"; el resultado alimentaba
`claims.project_ids` y `claims.roles`, "que `RbacService` sigue consumiendo sin cambios".)

#### Scenario: dos concesiones sobre la misma colección se unen, no compiten

- **GIVEN** un sujeto con una concesión de área que otorga `P` sobre las colecciones de `Tecnología`
- **AND** otra concesión que otorga `C` sobre una colección concreta de esa área
- **WHEN** se resuelve el acceso sobre esa colección
- **THEN** el conjunto de sensibilidades es `{P, C}`
- **AND** ninguna de las dos concesiones degrada ni anula a la otra
- _Verificación pytest (unit, función pura):_ `test_overlapping_grants_are_unioned_not_ranked` (`apps/backend/tests/unit/services/test_access_resolution.py`) — reescribe e invierte al test anterior (Previously: citaba `test_collection_scope_wins_over_org_scope_even_if_less_permissive`). **MUST NOT borrarse sin reemplazo**: es el único test que fija qué pasa ante solapamiento, y sin él la implementación puede elegir cualquier semántica

#### Scenario: una concesión de área se expande al conjunto de collections del área

- **GIVEN** un área con dos collections y una concesión de área que otorga `R`
- **WHEN** se resuelve
- **THEN** el conjunto resuelto incluye las dos collections con `R`
- _Verificación pytest:_ `test_area_grant_expands_to_its_collections` — test EXISTENTE, **a modificar** (el payload pasa de un rol a una sensibilidad; el mecanismo de expansión no cambia)

#### Scenario: sin ninguna concesión, el conjunto resuelto es vacío

- **GIVEN** un usuario sin ninguna fila de concesión y tres collections en el org
- **WHEN** se resuelve
- **THEN** el conjunto resuelto es vacío
- **AND** ninguna de las tres collections aparece
- _Verificación pytest:_ `test_user_without_grants_resolves_to_an_empty_set`
  (`test_access_resolution.py:100`) — test EXISTENTE, reapuntado desde
  test_org_grant_covers_all_org_collections_when_no_more_specific_grant (invertido: el fail-open
  se cerró). Es la contraparte directa del fail-open que este delta cierra en el aprovisionamiento
  self-service

### Requirement: get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base

`GET /me` MUST autorizar solo con `Depends(get_current_claims)` (sin `require()`) y devolver la
identidad del llamante — `org_id`, `status`, `email`, `display_name`, `is_admin`, `level`,
`area_access`, `platform_permissions`, `admin_permissions` (`MeResponse`,
`api/routers/identity.py:71-101`) — resuelta desde la BD, no del token. MUST adelantarse a S1 para
que el frontend pueda migrar antes de que Google deje de emitir claims custom.
(Previously: la lista decía `org_id`, `status`, `project_ids`, `roles`; `project_ids` y `roles` se
retiraron en PR2b unidad 2b.4 — dejarlos habría devuelto `project_ids: []` con 200, que un cliente
lee como "esta persona no tiene acceso a nada" en vez de "este campo ya no significa nada".)

#### Scenario: GET /me devuelve la resolución de la base, no del token

- **GIVEN** un usuario con grants de BD que difieren de los claims viejos (`org_id`, `project_ids`,
  `roles`) que todavía trae el `Claims` del token
- **WHEN** `GET /me`
- **THEN** el body refleja los grants de BD
- _Verificación pytest:_ `test_get_me_reflects_database_access_not_token_claims`
  (`test_identity_provisioning.py:599`) — reapuntado desde
  test_get_me_reflects_database_grants_not_token_claims

#### Scenario: GET /me sin autenticación responde 401

- **GIVEN** una request sin `Authorization`
- **WHEN** `GET /me`
- **THEN** HTTP 401
- _Verificación pytest:_ `test_get_me_without_token_returns_401`

---

### Requirement: activacion-idempotente-de-usuario-pending-bajo-concurrencia

La activación de un usuario `pending` MUST ser un `UPDATE ... WHERE id=:id AND status='pending'
RETURNING id` condicional; si devuelve 0 filas, MUST releerse el estado en vez de asumir fallo.

#### Scenario: dos requests concurrentes del mismo usuario pending activan sin duplicar ni fallar

- **GIVEN** dos sesiones concurrentes resolviendo el mismo usuario `pending` con el mismo `sub`
- **WHEN** ambas ejecutan la activación
- **THEN** exactamente una ejecuta el `UPDATE` condicional con éxito y la otra relee `status='active'`
  con el mismo `idp_subject` y continúa sin error

#### Scenario: dos requests concurrentes con `sub` DISTINTOS producen un rechazo limpio, no un 500

El riesgo que `design.md` R2 nombra no es el escenario de arriba —con el mismo `sub` la
aserción del perdedor es trivialmente cierta— sino **dos `sub` distintos** sobre la misma fila:
el modo de falla a descartar es una violación de `UNIQUE (idp_subject)` emergiendo como 500 en
vez del 401 que corresponde.

- **GIVEN** dos sesiones concurrentes resolviendo el mismo usuario `pending` con `sub` **distintos**
- **WHEN** ambas ejecutan la activación
- **THEN** exactamente una queda `active` con su `idp_subject`, y la otra MUST recibir
  `IdentityResolutionError` (→ 401), **nunca** un error de base de datos escapando como 500
- _Verificación pytest (integración, dos sesiones):_
  `test_concurrent_pending_activation_with_two_distinct_subjects`

---

### Requirement: revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist

Desactivar una persona (`UPDATE users SET status='inactive'`) MUST producir 401 en el próximo
request, sin depender de la vida del token. `UPDATE users SET tokens_valid_from = now()` MUST
invalidar cualquier token con `iat < tokens_valid_from`, incluso si la persona sigue `active`.

**La desactivación tiene ruta.** `PUT /users/{user_id}/deactivation` MUST escribir `status='inactive'`
y, en la misma escritura, subir `tokens_valid_from` al **piso de revocación compartido** (el mismo de
`PUT /users/{user_id}/admin`, calculado con el reloj de la aplicación), nunca a `now()` de la base.

**Un `inactive` no vuelve por el self-service.** Su login MUST responder 401 y MUST NOT crear una fila
nueva, aunque el aprovisionamiento self-service esté activo: la fila existe, así que no es un email
desconocido.

**Reactivar no rehabilita tokens viejos.** La reactivación MUST NOT bajar `tokens_valid_from`: un token
emitido antes de la desactivación MUST seguir rechazado. Reactivar a quien nunca inició sesión MUST
devolverlo a `pending` —`active` sin `idp_subject` viola `users_active_requires_idp_subject`—, y su
primer login lo activa por el camino de siempre (`ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email`).
(Previously: la desactivación solo era alcanzable por SQL; nada fijaba que un `inactive` no se
re-aprovisiona, ni qué pasa con el piso y con un `pending` al reactivar.)

#### Scenario: desactivar a una persona bloquea su próximo request sin logout

- **GIVEN** un usuario `active` con un token válido y no expirado
- **WHEN** un admin hace `UPDATE users SET status='inactive'` y el usuario reintenta con el mismo
  token
- **THEN** HTTP 401
- _Verificación pytest (integración):_ `test_deactivating_user_blocks_next_request_without_logout`

#### Scenario: tokens_valid_from invalida un token con iat anterior sin desactivar a la persona

- **GIVEN** un usuario `active` con `tokens_valid_from = T`
- **WHEN** llega un token con `iat < T`
- **THEN** HTTP 401
- **AND** un token nuevo con `iat >= T` pasa
- _Verificación pytest (integración):_ `test_tokens_valid_from_invalidates_older_iat_tokens`

#### Scenario: un token SIN `iat` no puede saltear la revocación (fail-closed)

**Actualizado por S2 (`design.md` §5): `oidc_adapter.py` ahora valida con `require_iat: True`** — el
endurecimiento que este mismo escenario anticipaba como "alcance de S2" ya aterrizó (ver
`oidc-jwks-validation`, requirement `require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from`).
Un token sin `iat` MUST ser rechazado ya en la capa de criptografía, antes de llegar al resolver.

Este escenario sigue vivo como **defensa en profundidad, no redundancia decorativa**: prueba el
resolver de forma AISLADA, con un `iat=None` construido a mano (nunca un token real, que el
adaptador ya rechaza antes) — exactamente lo que exige la guarda que sobrevive en
`identity_adapter.py`. Las dos capas son deliberadas: si un refactor futuro relaja `require_iat` en
el adaptador OIDC, esta guarda sigue cerrando la ventana sin que nadie tenga que acordarse de las
dos a la vez.

- **GIVEN** un usuario con `tokens_valid_from` seteado (siempre, por el default de la columna)
- **WHEN** `PostgresIdentityAdapter.resolve` recibe `iat=None` directamente (bypaseando el
  adaptador OIDC, que ya no deja pasar este caso)
- **THEN** `IdentityResolutionError` — MUST rechazarse, no omitir el chequeo
- **AND** esto es defensa en profundidad respecto del `require_iat: True` del adaptador OIDC, no un
  sustituto — las dos capas se mantienen deliberadamente
- _Verificación pytest (unit, fila entregada a mano):_
  `test_missing_iat_is_rejected_when_tokens_valid_from_is_set`

#### Scenario: la desactivación por API rechaza el próximo request por id

- **GIVEN** un usuario `active` con un token que hoy pasa la resolución por id
- **WHEN** un admin lo desactiva por `PUT /users/{user_id}/deactivation`
- **THEN** el próximo request con ese token responde 401
- _Verificación pytest (integración):_ `test_deactivation_endpoint_returns_401_on_the_next_request_by_id` — a crear

#### Scenario: un inactive no se re-aprovisiona con self-service activo

- **GIVEN** un usuario desactivado por API y self-service activo
- **WHEN** esa persona inicia sesión con su cuenta del Workspace
- **THEN** 401 y la cantidad de filas de `users` con su email sigue siendo una, `inactive`
- _Verificación pytest (integración):_ `test_login_of_a_deactivated_user_with_self_service_on_returns_401_without_a_new_row` — a crear

#### Scenario: reactivar a quien nunca entró lo deja pending y su primer login lo activa

- **GIVEN** un `pending` desactivado y después reactivado por API
- **WHEN** inicia sesión por primera vez
- **THEN** antes del login la fila está `pending`; después, `active` con su `idp_subject`
- _Verificación pytest (integración):_ `test_reactivating_a_never_logged_in_user_returns_it_to_pending_and_login_activates_it` — a crear

#### Scenario: un token previo a la desactivación sigue rechazado tras reactivar

- **GIVEN** un `active` con un token emitido antes de desactivarlo
- **WHEN** se lo desactiva, se lo reactiva y reintenta con ese token
- **THEN** 401; un token emitido después de la reactivación pasa
- _Verificación pytest (integración):_ `test_a_token_issued_before_deactivation_stays_rejected_after_reactivation` — a crear

---

### Requirement: la-conexion-de-identidad-se-verifica-en-el-arranque

`IDENTITY_DATABASE_URL` MUST NOT tener un default no vacío: un valor vacío o en blanco MUST ser un
error de arranque, **no** un default silencioso (design §8 R3). Esto es lo OPUESTO a
`reconciler_database_url`, que es vacío a propósito porque ese rol se crea `NOLOGIN` y un entorno
sin cablear es su estado esperado; `mobeats_identity` está en el camino caliente de **cada** request
protegido.

Además, el arranque de la API MUST **abrir** una conexión con el rol `mobeats_identity` y fallar
ruidosamente si no puede. `create_async_engine` es **lazy**: construir el engine no prueba nada. Sin
esta verificación, un rol dejado `NOLOGIN`, con la password equivocada o sin sus `GRANT` de columnas
pasaba el deploy en silencio y aparecía en el primer request real de un usuario como un 401
genérico — el mismo síntoma que un token inválido.

#### Scenario: IDENTITY_DATABASE_URL vacío es un error de arranque

- **GIVEN** `IDENTITY_DATABASE_URL` vacío o solo espacios
- **WHEN** se construye `Settings`
- **THEN** MUST fallar con `ValidationError` nombrando la variable
- **AND** `RECONCILER_DATABASE_URL` MUST seguir aceptando vacío (la asimetría es el punto)
- _Verificación pytest (unit):_ `test_empty_identity_database_url_is_rejected`,
  `test_blank_identity_database_url_is_rejected`,
  `test_identity_database_url_default_is_empty`,
  `test_reconciler_database_url_stays_optional`

#### Scenario: el arranque abre una conexión de identidad y aborta si falla

- **GIVEN** un rol `mobeats_identity` inalcanzable (sin `LOGIN`, password equivocada, sin grants)
- **WHEN** corre el `lifespan` de la API
- **THEN** MUST levantar un error que nombre el rol y `IDENTITY_DATABASE_URL`, abortando el arranque
- **AND** la verificación MUST correr **antes** de crear el pool de Arq, para que un rol mal
  configurado se reporte como sí mismo y no detrás de una falla de Valkey
- _Verificación pytest (unit):_ `test_lifespan_opens_an_identity_connection_at_startup`,
  `test_lifespan_fails_loudly_when_the_identity_connection_is_refused`,
  `test_identity_check_runs_before_the_arq_pool_is_created`,
  `test_identity_failure_message_names_the_role`

---

### Requirement: bootstrap-del-primer-admin-por-comando-cli-idempotente

MUST existir un comando de CLI (siguiendo el molde de `scripts/seed_tenant.py`) que cree el primer
usuario **administrador** con un email dado. MUST ser idempotente: correrlo dos veces sobre el
mismo email MUST NOT crear una fila duplicada ni fallar con un 500 de constraint — `users.email` es
`UNIQUE`.

El usuario creado MUST quedar marcado como administrador (sujeto Admin), MUST NOT recibir Área,
Sub-área ni Nivel (§3: los tipos son mutuamente excluyentes), y MUST quedar alcanzado por los 6
permisos de administración vigentes del rol, incluido el **permiso mínimo no destildable** —
`seis-permisos-de-administracion-con-minimo-no-destildable` en `level-access-grants`. Sin esa
garantía, el bootstrap puede producir un sistema sin ningún camino de vuelta desde la UI.

Si el email ya existe como Miembro —con Área, Sub-área y Nivel o sin ellos— el comando MUST marcarlo
como administrador **y** dejar `level_id` y `subarea_id` en `NULL` en la misma escritura, sin tocar su
`status`. Es el camino de **recuperación** cuando una organización se queda sin Admins, y ahí el
candidato natural es un Miembro que ya trabaja en ella: sin esa limpieza, `users_subject_shape`
rechaza la escritura y el camino falla justo cuando hace falta. La Sub-área no la cubre el CHECK, así
que su limpieza MUST sostenerla el comando.

**Piso de revocación y auditoría, sólo si el tipo cambia.** Cuando la escritura cambia `is_admin` de
verdad —una fila creada, o un Miembro promovido— el comando MUST, en esa misma escritura, subir
`tokens_valid_from` al piso compartido con `PUT .../admin`
(`api-endpoints §la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes`):
el Miembro promovido MUST recibir 401 con su token actual y volver a iniciar sesión, igual que en
`put-users-admin-cambia-el-tipo-de-sujeto`. Después del commit MUST emitir exactamente **una** línea
`admin_role_changed` con `via=bootstrap_cli`, `actor_id=none` y el tipo anterior (`absent` si la fila
se creó).

Una corrida que **no** cambia `is_admin` —el email ya es administrador, con o sin Sub-área residual—
MUST NOT subir el piso ni emitir la línea: limpiar sólo una Sub-área residual no es un cambio de tipo,
igual que el no-op de `PUT .../admin`. La limpieza MUST seguir ocurriendo.

El comando MUST configurar el logging estándar del backend antes de escribir: sin eso, una línea
`INFO` de `mobeats_kb.audit` se descarta en silencio en un proceso de script.
(Previously: el bootstrap no tocaba `tokens_valid_from` ni dejaba ninguna línea de auditoría, y no
configuraba el logging; un Miembro promovido conservaba su token viejo con los claims de Miembro.)

El bootstrap es el camino del **primer** administrador, no de todos. Los siguientes MUST llegar
desde la aplicación, por un Admin ya existente: creados como administradores
(`api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin`) o promovidos desde un
usuario existente (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`). Los dos exigen un
sujeto Admin previo, así que ninguno reemplaza al bootstrap en el arranque en frío.
(Previously: la nota decía que el bootstrap era *"el único camino para que exista el primer sujeto con
capacidad de asignar sujetos"* sin nombrar los caminos de los administradores siguientes; el alta con
`is_admin=true` ya existía y la promoción no.)

> Este requirement gana importancia con el delta: como el aprovisionamiento self-service ya no
> concede nada, **el bootstrap CLI pasa a ser el único camino para que exista el primer sujeto con
> capacidad de asignar sujetos**. Antes era una conveniencia; ahora es el arranque en frío. Sigue
> siendo cierto con la promoción desde la UI: promover exige un Admin que ya exista.

#### Scenario: el bootstrap crea el primer administrador en pending

- **GIVEN** ninguna fila en `users`
- **WHEN** se corre el comando con un email dado
- **THEN** existe una fila `status='pending'` marcada como administrador
- **AND** NO tiene Área, Sub-área ni Nivel asignados
- _Verificación pytest:_ `test_bootstrap_cli_creates_first_admin_pending_without_area_or_level` — test EXISTENTE, renombrado (el cuerpo ya aseveraba `is_admin is True` / `level_id is None` / `subarea_id is None` desde PR2b; solo el nombre de la función seguía diciendo `_with_org_grant`, así que fue rename puro, no reescritura)

#### Scenario: correr el bootstrap dos veces sobre el mismo email es idempotente

- **GIVEN** el comando ya corrido una vez para un email
- **WHEN** se corre de nuevo con el mismo email
- **THEN** no se crea una segunda fila y el comando no falla con un error de constraint
- _Verificación pytest:_ `test_bootstrap_cli_rerun_on_existing_email_is_idempotent` — test EXISTENTE, sin cambios

#### Scenario: el bootstrap promueve a un Miembro existente con Nivel, limpiando su sujeto

- **GIVEN** un Miembro `active` con Área, Sub-área y Nivel
- **WHEN** se corre el comando con su email
- **THEN** el comando termina sin error, la fila queda administrador con Nivel y Sub-área en `NULL`, y sigue `active`
- _Verificación pytest:_ `test_bootstrap_cli_promotes_an_existing_member_with_a_level_clearing_the_subject`

#### Scenario: promover a un Miembro activo sube el piso y audita una vez

- **GIVEN** un Miembro `active` con un token que hoy pasa, y el logging real leído en el logger raíz, como el dueño no superusuario
- **WHEN** se corre el comando con su email
- **THEN** `tokens_valid_from` sube al piso y ese token recibe 401
- **AND** hay exactamente una línea `admin_role_changed` con `via=bootstrap_cli` y `actor_id=none`
- _Verificación pytest:_ `test_bootstrap_cli_promoting_an_active_member_moves_the_floor_and_audits_once` — **a crear** (`test_bootstrap_admin_cli.py`, `rls_owner_url`)

#### Scenario: repetir sobre un administrador no sube el piso ni audita

- **GIVEN** un email que ya es administrador
- **WHEN** se corre el comando otra vez
- **THEN** `tokens_valid_from` no cambia y no hay ninguna línea `admin_role_changed`
- _Verificación pytest:_ `test_bootstrap_cli_rerun_on_an_admin_neither_moves_the_floor_nor_audits` — **a crear** (mutación exigida: piso sólo ante un cambio)

#### Scenario: limpiar una Sub-área residual no sube el piso ni audita

- **GIVEN** un administrador con una `subarea_id` residual
- **WHEN** se corre el comando con su email
- **THEN** la Sub-área queda en `NULL`, y ni el piso ni la auditoría se mueven
- _Verificación pytest:_ `test_bootstrap_cli_residual_subarea_cleanup_neither_moves_the_floor_nor_audits` — **a crear**

#### Scenario: crear el primer administrador audita con tipo anterior absent

- **GIVEN** ninguna fila para el email, y el logging real leído en el logger raíz
- **WHEN** se corre el comando
- **THEN** hay exactamente una línea `admin_role_changed` con `before_is_admin=absent`
- _Verificación pytest:_ `test_bootstrap_cli_creating_the_first_admin_audits_before_is_admin_absent` — **a crear** (mutación exigida: quitar la configuración del logging)

#### Scenario: el administrador del bootstrap puede llegar a la pantalla de configuración

- **GIVEN** el primer administrador creado por el bootstrap, ya activado
- **WHEN** navega a la configuración de permisos de Admin
- **THEN** la pantalla carga (permiso mínimo no destildable)
- _Verificación pytest:_ `test_bootstrap_admin_can_reach_admin_config_screen` — creado en `test_identity_provisioning.py` (CLI real + primer login vía `adapter.resolve`, no una fila insertada a mano). Cierra el arranque en frío: sin este escenario, un bootstrap que no concede el mínimo produce un sistema inarrancable

#### Scenario: el administrador del bootstrap, ya activo, promueve a un segundo administrador

- **GIVEN** el administrador del bootstrap, ya activado, y un Miembro existente
- **WHEN** lo promueve por `PUT /users/{user_id}/admin`
- **THEN** la organización tiene dos administradores, y el segundo no pasó por el bootstrap
- _Verificación pytest:_ comparte propiedad con `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape` (`api-endpoints`)

### Requirement: resolucion-de-identidad-por-id-de-usuario

`IdentityResolverPort` MUST exponer una resolución por **id de usuario de la aplicación**, además
de la existente por email. MUST devolver la misma `ResolvedIdentity` que la resolución por email —
`user_id`, `org_id`, `status`, `email`, `display_name` y `access` (el `AccessProfile`,
`ports/identity_port.py:175-185`)— de modo que el middleware y todo lo que consume `Claims` no
cambien.
(Previously: la lista incluía `project_ids`, `roles` y `org_role`. Los tres salían de
`role_grants`, tabla dropeada en PR2b unidad 2b.4, y su retiro está declarado en
`ports/identity_port.py:126-138`.)

MUST rechazar con `IdentityResolutionError` cuando: no existe usuario con ese id, `users.status`
no es `active`, o el `iat` recibido es anterior a `users.tokens_valid_from`. Un `iat` ausente MUST
ser un rechazo, no un pase.

MUST NOT escribir, y MUST NOT aprovisionar. La creación de una fila nueva —igual que la activación
de una `pending`— pertenece al login: es el único momento en que existen el email y el
`idp_subject` verificados por el IdP para hacerlo con evidencia. Un `user_id` que no resuelve a
ninguna fila en este camino es un rechazo, nunca un disparador de aprovisionamiento: el `sub` de
un token de sesión propio no prueba nada por sí mismo —a diferencia del `sub` de Google en
`resolve()`— así que tratarlo como señal de aprovisionamiento abriría una vía para que un `sub`
forjado o rancio acuñe un usuario.

MUST resolver los grants efectivos con la MISMA lógica que la resolución por email.

#### Scenario: un usuario activo resuelve a la misma identidad que por email

- **GIVEN** un usuario `active` con grants conocidos
- **WHEN** se lo resuelve por su `user_id` con un `iat` válido
- **AND** se lo resuelve por su `email` con el mismo `iat`
- **THEN** las dos `ResolvedIdentity` son equivalentes en `user_id`, `org_id`, `status`,
  `email`, `display_name` y `access` (el `AccessProfile`)
  (Previously: la lista incluía `project_ids`, `roles` y `org_role`, los tres retirados en PR2b
  unidad 2b.4.)
- _Verificación pytest:_ `test_resolve_by_user_id_matches_resolve_by_email`

#### Scenario: un usuario inactivo es rechazado

- **GIVEN** un usuario con `status = 'inactive'`
- **WHEN** se lo resuelve por `user_id`
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_inactive_user`

#### Scenario: un id inexistente es rechazado, nunca dispara aprovisionamiento

- **GIVEN** un `user_id` que no corresponde a ninguna fila
- **WHEN** se lo resuelve
- **THEN** lanza `IdentityResolutionError`
- **AND** no se crea ninguna fila `users` como consecuencia
- **AND** esto es deliberadamente distinto de `resolve(email=...)`, cuya rama
  `CODE_UNKNOWN_USER` ahora aprovisiona — los dos caminos divergen a propósito acá
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_unknown_id_without_provisioning`

#### Scenario: un iat anterior a tokens_valid_from es rechazado

- **GIVEN** un usuario `active` con `tokens_valid_from` seteado
- **WHEN** se lo resuelve con un `iat` anterior a ese instante
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_stale_iat`

#### Scenario: un iat ausente es rechazado, no ignorado

- **GIVEN** un usuario `active` con `tokens_valid_from` seteado
- **WHEN** se lo resuelve sin `iat`
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_missing_iat`

#### Scenario: la resolución por id NO activa un usuario pending

- **GIVEN** un usuario con `status = 'pending'`
- **WHEN** se lo resuelve por `user_id`
- **THEN** lanza `IdentityResolutionError`
- **AND** la fila sigue en `pending` después de la llamada: no hubo escritura
- _Verificación pytest:_ `test_resolve_by_user_id_does_not_activate_pending`

---

### Requirement: el-email-del-llamante-es-la-fuente-de-display

`GET /me` MUST devolver el `email` del llamante, leído de su fila en `users`, además de
`org_id`, `status`, `display_name`, `is_admin`, `level`, `area_access`, `platform_permissions` y
`admin_permissions` (`api/routers/identity.py:71-101`).
(Previously: la lista decía `org_id`, `status`, `project_ids` y `roles`; los dos últimos se
retiraron en PR2b unidad 2b.4 junto con `role_grants` — ver `ports/identity_port.py:126-138`.)

El motivo no es completitud: es que sin ese campo **no queda ninguna fuente de nombre**. El
token de sesión lleva `iss`, `aud`, `sub`, `jti`, `iat` y `exp` y nada más
(`backend-session-tokens` §el-token-de-sesion-no-lleva-autorizacion), y su `sub` es `users.id`.
La cadena de display del frontend es `name` -> parte local del `email` -> `sub`, así que con las
dos primeras vacías la única rama alcanzable es `sub` y la UI saluda a la persona con su UUID
interno. Medido en dev el 2026-08-28: `¡Hola, 0c99af28-e957-4239-aad1-ce978e878abf!`.

`email` MUST viajar en `ResolvedIdentity` y NOT en `Claims`. `Claims` es el objeto que porta
permisos; esto es una etiqueta para un saludo, y tiene un solo lector — el mismo criterio con el
que `status` ya vive en `ResolvedIdentity` y no en `Claims`.

`email` MUST ser un campo requerido de `ResolvedIdentity`, sin default. Un default vacío dejaría
compilar y desplegar a un resolver que se olvide de poblarlo, y el síntoma no sería un error
sino el UUID de vuelta en el saludo — la regresión que este requirement existe para cerrar.

El frontend MUST preferir el `email` de `GET /me` sobre el claim homónimo del token, y MUST
tratar la cadena vacía como ausente en las dos fuentes. Lo primero porque la fila de la base es
la autoridad de identidad y un claim del token puede estar viejo; lo segundo porque un `email`
presente pero vacío haría renderizar `¡Hola, !` en vez de caer a la prioridad siguiente.

#### Scenario: GET /me devuelve el email del llamante

- **GIVEN** un usuario `active` con su fila en `users`
- **WHEN** `GET /me`
- **THEN** el body incluye `email` con el valor de la fila
- _Verificación pytest:_ `test_get_me_reflects_database_access_not_token_claims`
  (`test_identity_provisioning.py:599`) — reapuntado desde
  test_get_me_reflects_database_grants_not_token_claims

#### Scenario: el frontend prefiere el email de /me sobre el del token

- **GIVEN** un token que trae un `email` distinto al de la respuesta de `GET /me`
- **WHEN** `setSession` resuelve la sesión
- **THEN** `claims.email` es el de `GET /me`
- _Verificación vitest:_ `prefers GET /me over the token's own email claim`

#### Scenario: el email del token es el fallback cuando /me no lo trae

- **GIVEN** un token con `email` y una respuesta de `GET /me` sin ese campo
- **WHEN** `setSession` resuelve la sesión
- **THEN** `claims.email` es el del token
- **AND** ese fallback cubre el modo IdP-token (Keycloak local) y un frontend nuevo contra un
  api anterior a este campo
- _Verificación vitest:_ `falls back to the token's email when /me omits it`

#### Scenario: un email vacío se trata como ausente, no como valor

- **GIVEN** ninguna de las dos fuentes con un valor no vacío
- **WHEN** `setSession` resuelve la sesión
- **THEN** `claims.email` queda ausente
- **AND** un string vacío haría renderizar `¡Hola, !` en vez de caer a la prioridad siguiente
- _Verificación vitest:_ `leaves email ABSENT rather than empty when neither source has a value`

---

### Requirement: aprovisionamiento-self-service-en-el-primer-login

`resolve()` MUST provisionar, en vez de rechazar, un `email` verificado por el IdP que no tiene
fila en `users` (hoy la rama `CODE_UNKNOWN_USER`). El INSERT MUST ocurrir DENTRO de la misma
transacción `mobeats_app` que la rama de usuario existente ya abre — no una segunda transacción
ni un segundo método de puerto — para que `_effective_permissions` siga siendo una única
implementación de "qué puede ver esta persona" para los dos caminos.

La fila nueva MUST insertarse directamente como `status='active'`, con el `idp_subject`
verificado y `activated_at=now()` (Decisión B): el subject ya fue probado ANTES de que la fila
exista, así que `pending` —que codifica "invitado, aún no probado"— no aplica acá.

**El grant por default MUST ser el conjunto vacío.** Un usuario auto-aprovisionado MUST quedar
**sin sujeto asignado**: sin Área, sin Nivel y sin marca de administrador, y por lo tanto sin
ninguna fila de acceso de contenido y sin ningún permiso nombrado. MUST NOT recibir un grant de
alcance `org` ni ningún otro acceso amplio. La marca `granted_via='self_service'` MUST conservarse
para los grants que un Admin le asigne después, porque sigue siendo la única forma de distinguir el
origen sin depender de la coincidencia implícita `granted_by IS NULL` (Decisión A).
(Previously: el default era `scope_type='org'`, `role='viewer'`, `granted_via='self_service'`, con
un invariante en prosa que declaraba ese default seguro **solo** hasta la primera ingesta
restringida.)

`org_id` MUST resolverse desde un campo de `Settings` validado junto con `google_workspace_hd`
(no una tabla). `display_name` (columna `NOT NULL`) MUST poblarse con el claim `name` del perfil
verificado cuando esté presente, y con la parte local del email cuando no lo esté.

**El invariante de `:505-510` queda SATISFECHO por eliminación de su causa, no por implementar el
modelo.** El disparador que ese texto nombraba —la primera ingesta restringida— deja de importar
porque ya no hay un default que expanda. Un usuario recién aprovisionado consulta en modo General
sobre un conjunto vacío y recibe 0 chunks sin error, que es la degradación que
`general-query-scope` fija. **La fricción es deliberada**: alguien tiene que asignarle Área y
Nivel, y esa asignación es una acción deliberada de un Admin (UC-R1), no un efecto colateral de
loguearse. La asignación de Área y Nivel **no** deja una línea de auditoría; la auditoría por log
cubre solo el cambio de **tipo** de sujeto (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`
y el alta de un administrador).
(Previously, en este párrafo: *"esa asignación es una acción auditada de un Admin"*, que era falso: el
`PATCH` que la asigna nunca emitió ningún registro.)

El aprovisionamiento MUST NOT ampliar quién puede entrar. `hd`/`email_verified` ya se exigen en la
capa criptográfica ANTES de que `resolve()` se llame; un token que falla cualquiera de los dos
nunca llega a esta rama.

**La carrera de primer login, en los DOS índices únicos.** Un INSERT concurrente para el mismo
login (mismo email, mismo `idp_subject`) puede violar `users.email` UNIQUE o `users.idp_subject`
UNIQUE — cuál de los dos lo reporta depende del orden de evaluación de Postgres, no es
determinístico. La recuperación MUST NOT condicionarse a cuál constraint disparó: MUST capturar la
violación (23505) sin distinguir el índice, releer por `_lookup(email)`, y CONTINUAR por la rama
de usuario existente — que puede a su vez necesitar activar una fila `pending` creada
concurrentemente por un ADMIN, no por otro login self-service. Este re-lookup es distinto al de
`_activate_pending`, que relee por un `user_id` que ya tiene: acá no existe `user_id` todavía, la
única llave disponible es el email.

#### Scenario: un email verificado sin fila se aprovisiona activo y sin ningún acceso

- **GIVEN** un token con `hd`/`email_verified` válidos y un email sin fila en `users`
- **WHEN** se resuelve la identidad
- **THEN** existe una fila `users` con `status='active'`, `idp_subject` = el `sub` del token, y
  `display_name` tomado del claim `name`
- **AND** NO existe ninguna fila de grant de contenido para ese usuario
- **AND** su conjunto resuelto de colecciones accesibles es vacío
- **AND** la request continúa sin 401
- _Verificación pytest (integración, testcontainers):_
  `test_login_unknown_email_provisions_active_user_without_any_grant` (`apps/backend/tests/integration/test_identity_provisioning.py`) — reescribe y renombra al test anterior (Previously: citaba `test_login_unknown_email_provisions_active_user_with_self_service_grant`). El nombre viejo afirmaba que se crea un grant, que es exactamente lo que este requirement prohíbe

#### Scenario: sin claim name, display_name cae a la parte local del email

- **GIVEN** un token verificado sin claim `name`
- **WHEN** se aprovisiona
- **THEN** `display_name` es la parte local del email, nunca `NULL`
- _Verificación pytest:_ `test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent` — test EXISTENTE, sin cambios

#### Scenario: una collection creada después del aprovisionamiento NO es visible para el usuario nuevo

Este escenario es el **inverso exacto** del que reemplaza, y esa inversión es el punto: el
mecanismo que antes demostraba por qué el default dejaba de ser seguro ahora demuestra que ya no
expande.

- **GIVEN** un usuario recién aprovisionado, sin sujeto asignado
- **WHEN** se crea una collection nueva en ese org, sin ningún grant adicional
- **THEN** el usuario NO la ve en su conjunto de colecciones accesibles
- **AND** una consulta en modo General le devuelve 0 chunks, sin error
- _Verificación pytest:_ `test_self_service_user_does_not_see_collections_created_after_provisioning`
  (`test_identity_provisioning.py:1315`) — test EXISTENTE, reapuntado desde
  test_self_service_viewer_sees_collections_created_after_provisioning (invertido: el fail-open se
  cerró). **MUST NOT borrarse**: es el único test que prueba la propiedad de no-expansión, y
  borrarlo dejaría el fail-open sin guardia

#### Scenario: un token que falla la verificación criptográfica nunca crea una fila

- **GIVEN** un token con `email_verified=false` o con `hd` distinto del configurado
- **WHEN** se intenta el login
- **THEN** HTTP 401 y CERO filas nuevas en `users`
- **AND** el aprovisionamiento no es un segundo punto de entrada: es inalcanzable sin pasar antes
  por la verificación criptográfica
- _Verificación pytest (integración):_ `test_login_with_failed_crypto_checks_never_creates_a_user_row` — test EXISTENTE, sin cambios

#### Scenario: dos primeros logins concurrentes para el mismo email producen una sola fila

- **GIVEN** dos requests concurrentes de login para el mismo email nuevo, mismo `sub`
- **WHEN** ambas intentan aprovisionar
- **THEN** exactamente una fila `users` existe al final
- **AND** ninguna de las dos requests recibe 500
- _Verificación pytest (integración, dos sesiones concurrentes):_ `test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user` — test EXISTENTE, **a modificar** (hoy asevera además que existe un `role_grants`; esa aserción se retira)

#### Scenario: la carrera contra una fila pending creada por un admin activa esa fila, no falla

El perdedor de la carrera no siempre es "otro login self-service" — puede ser un admin creando la
fila por `POST /users` en el mismo instante.

- **GIVEN** un admin crea una fila `pending` para un email justo mientras esa persona hace su
  primer login con Google
- **WHEN** el aprovisionamiento self-service colisiona contra esa fila
- **THEN** la request de login termina activando la fila `pending` (`status='active'`,
  `idp_subject` seteado), en vez de fallar
- **AND** el sujeto que el admin le asignó (Área+Nivel o administrador) se conserva — el camino
  self-service MUST NOT sobreescribirlo con el default vacío
- _Verificación pytest (integración):_ `test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it` — test EXISTENTE, **a modificar** (agregar la aserción de que el sujeto asignado sobrevive)

#### Scenario: la recuperación es idéntica sin importar cuál índice único disparó

- **GIVEN** una colisión reportada por el índice de `idp_subject` en vez del de `email` (mismo
  email, mismo sub, pero Postgres evalúa ese índice primero)
- **WHEN** se recupera
- **THEN** el resultado es idéntico al de la colisión por email: una sola fila, sin 500
- **AND** esto prueba que la recuperación no asume cuál de los dos índices disparó
- _Verificación:_ escenario EXISTENTE, sin cambios

### Requirement: el-display-name-del-llamante-es-la-fuente-de-saludo

`GET /me` MUST devolver `display_name`, leído de `users.display_name`. Una migración aditiva MUST
otorgar `GRANT SELECT (display_name) ON users TO mobeats_identity` — mismo patrón con el que
`email` se agregó. Sin ese GRANT el saludo cae a la parte local del email o, en el peor caso, al
UUID interno.

`display_name` MUST viajar en `ResolvedIdentity` como campo REQUERIDO, sin default — mismo
criterio que `email`: un default vacío dejaría compilar a un resolver que se olvida de poblarlo, y
el síntoma sería el saludo roto, no un error. MUST NOT viajar en `Claims` — dato de display con un
solo lector, igual que `email` y `status`.

#### Scenario: GET /me devuelve el display_name real

- **GIVEN** un usuario `active` con `display_name` poblado
- **WHEN** `GET /me`
- **THEN** el body incluye `display_name` con el valor de la fila
- _Verificación pytest:_ `test_get_me_includes_display_name_from_the_database`

#### Scenario: el camino per-request también lo trae, no solo el login

- **GIVEN** ese mismo usuario, resuelto por `user_id` (camino per-request)
- **WHEN** se lee su identidad resuelta
- **THEN** `display_name` coincide con el valor de la fila, igual que en el login
- _Verificación pytest:_ `test_resolve_by_user_id_includes_display_name`

---

### Requirement: un-nombre-editado-sobrevive-al-login

El login MUST NOT escribir `users.display_name` sobre una fila **existente**. El claim `name` del
perfil del IdP MUST usarse solo al **crear** la fila por aprovisionamiento self-service
(`aprovisionamiento-self-service-en-el-primer-login`); la activación de un `pending` y cada login
posterior de un `active` MUST conservar el `display_name` de la fila, aunque el claim traiga otro
valor. Un nombre editado por un administrador es la fuente de verdad desde ese momento.

`GET /me` y la resolución per-request MUST reflejar el nombre editado desde el request siguiente al
renombre, sin depender de un nuevo login (la identidad se lee de la base en cada request, según
`el-display-name-del-llamante-es-la-fuente-de-saludo`).

#### Scenario: un pending renombrado conserva el nombre al activarse

- **GIVEN** un `pending` creado como "Ana Pérez" y renombrado a "Ana María Pérez"
- **WHEN** hace su primer login con un claim `name="Ana P."`
- **THEN** la fila queda `active` y `display_name` sigue siendo "Ana María Pérez"
- _Verificación pytest (integración, testcontainers):_ `test_first_login_of_a_renamed_pending_user_keeps_the_edited_name` (`tests/integration/test_identity_provisioning.py`) (mutante obligatorio: agregar `display_name = :name` al `UPDATE` de activación)

#### Scenario: un active renombrado conserva el nombre en el login siguiente

- **GIVEN** un `active` renombrado por un administrador a "Juan Gómez"
- **WHEN** vuelve a iniciar sesión con un claim `name` distinto
- **THEN** `display_name` sigue siendo "Juan Gómez", y `GET /me` lo devuelve
- _Verificación pytest (integración, testcontainers):_ `test_login_after_a_rename_keeps_the_edited_name` (`tests/integration/test_identity_provisioning.py`)

#### Scenario: GET /me refleja el renombre sin un login nuevo

- **GIVEN** un `active` con una sesión vigente
- **WHEN** un administrador lo renombra y él llama a `GET /me` con el mismo token
- **THEN** el body lleva el `display_name` nuevo
- _Verificación pytest (integración, testcontainers):_ `test_get_me_reflects_a_rename_without_a_new_login` (`tests/integration/test_users_rename.py`)

---

### Requirement: el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token

El INSERT de auto-aprovisionamiento MUST fijar `users.tokens_valid_from` derivándolo del `iat` del
token que se está por emitir (`to_timestamp(:iat)`), NOT del `DEFAULT now()` de la columna.

Y MUST rechazar el aprovisionamiento cuando el `iat` es `None`, en vez de caer al default: sin `iat`
no hay valor del cual derivar el piso, y aceptarlo dejaría al usuario nuevo con un piso puesto por el
reloj de la base — exactamente lo que este requirement evita.

**El motivo, medido y con una corrección declarada.** La guarda de revocación es
`iat < int(tokens_valid_from.timestamp())` (`identity_adapter.py`, `_require_iat_after_revocation_floor`), o sea que **los dos lados se
truncan al segundo**. Por eso NO existe el problema de precisión de microsegundos que la primera
versión del design afirmaba: probado con la copia exacta de la guarda, una fila creada a `.001`, `.5`,
`.7` o `.999999` de segundo **pasa** en los cuatro casos.

Lo que sí rompe es que `now()` sale del reloj de **Postgres** y el `iat` del reloj del **proceso
Python**. Con la base adelantada ≥1 s respecto de la app, `int(floor)` supera al `iat` y **toda
request de esa sesión responde 401** tras un login exitoso. Medido: 0 s pasa; 1 s, 2 s y 5 s rechazan.

La activación por admin no expone esto porque `_ACTIVATE_PENDING_SQL` no toca `tokens_valid_from`: el
piso quedó fijado mucho antes que el token. **El auto-aprovisionamiento es el primer camino donde la
creación de la fila y la emisión del token son simultáneas**, y por lo tanto el primero donde el
acuerdo entre dos relojes decide si alguien puede usar la aplicación.

Derivar el piso del `iat` no corrige un truncamiento: elimina la dependencia de que dos relojes
coincidan, que es una propiedad que nadie puede garantizar.

#### Scenario: el piso de un usuario nuevo se deriva del iat, no del reloj de la base

- **GIVEN** un login de un `@tekiio.com.ar` sin fila en `users`
- **WHEN** el aprovisionamiento inserta la fila
- **THEN** `users.tokens_valid_from` es igual a `to_timestamp(iat)` del token emitido
- **AND** NO es el `now()` de la transacción
- _Verificación pytest:_ `test_provisioned_user_revocation_floor_comes_from_token_iat`

#### Scenario: con el reloj de la base adelantado, la primera sesión sigue funcionando

- **GIVEN** un reloj de base adelantado varios segundos respecto del que emite el `iat`
- **WHEN** un usuario nuevo se aprovisiona y usa su token
- **THEN** las requests siguientes NO dan 401
- **AND** este escenario falla si el INSERT vuelve a depender del `DEFAULT now()`
- _Verificación pytest:_ `test_provisioned_user_survives_database_clock_ahead_of_app_clock`

#### Scenario: sin iat no se aprovisiona

- **GIVEN** un token verificado cuyo `iat` es `None`
- **WHEN** llega a la rama de aprovisionamiento
- **THEN** lanza `IdentityResolutionError` y NO inserta ninguna fila
- **AND** aceptarlo dejaría el piso a merced del reloj de la base, que es lo que este requirement evita
- _Verificación pytest:_ `test_provisioning_refuses_a_token_without_iat`

### Requirement: el-retorno-de-google-distingue-dominio-no-autorizado-de-otras-fallas

> **Agregado en la pasada de PR6 (Bloque F).** Ni el documento de casos de uso ni el Figma V2
> tienen un frame para el retorno del login de Google cuando falla — ni para el caso genérico ni
> para "dominio no autorizado" en particular (verificado: la página `902:11743` no lo lista). Este
> requirement fija la **propiedad exigible** —que las dos causas se distingan— y usa la misma forma
> que `la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas` (`areas-folders-levels`): la
> disposición visual del mensaje queda **bloqueada hasta que exista diseño**; lo que MUST cumplirse
> es el comportamiento de los escenarios de abajo, no un layout.

El rechazo criptográfico de `resolve()` (`hd` distinto del configurado, o `email_verified=false`)
MUST distinguirse, en el `code` del `Problem Detail` que responde `POST /auth/session`, entre
**dominio no autorizado** (`unauthorized_domain`, cuando `hd` no coincide con
`google_workspace_hd`) y **falla genérica de verificación** (`callback_failed`, cualquier otro
motivo: `email_verified=false`, token malformado, `state` no coincide). Sin esta distinción, un
usuario de un dominio ajeno y un usuario cuyo login falló por cualquier otro motivo reciben
exactamente el mismo mensaje, y el primero — el único caso que un usuario legítimo puede resolver
por sí mismo, usando la cuenta correcta— no tiene forma de saber qué corregir.

Esta clasificación es la misma disciplina que `zero_access_cause` (`level-access-grants`): una
etiqueta estable en un campo, no una subcadena de la prosa del mensaje.

#### Scenario: un dominio no configurado responde con el código distinguible

- **GIVEN** un token verificado cuyo `hd` no coincide con `google_workspace_hd`
- **WHEN** `POST /auth/session`
- **THEN** HTTP 401 con `Problem Detail.code == "unauthorized_domain"`
- **AND** CERO filas nuevas en `users` (mismo invariante que la falla genérica)
- _Verificación pytest:_ `test_post_auth_session_unauthorized_domain_returns_distinguishable_code`
  — **a crear**, comparte la mitad "cero filas" con
  `test_login_with_failed_crypto_checks_never_creates_a_user_row`

#### Scenario: las otras causas de rechazo siguen respondiendo el código genérico

- **GIVEN** un token con `email_verified=false` (dominio correcto)
- **WHEN** `POST /auth/session`
- **THEN** HTTP 401 con `Problem Detail.code == "callback_failed"`, no `unauthorized_domain`
- _Verificación pytest:_ `test_post_auth_session_generic_crypto_failure_keeps_callback_failed_code`
  — **a crear**

### Requirement: el-callback-oidc-muestra-un-mensaje-distinto-para-dominio-no-autorizado

Cuando `POST /auth/session` responde 401 con `Problem Detail.code == "unauthorized_domain"`, el
callback (`auth-callback-cambia-el-code-por-la-sesion-del-backend`, `frontend-auth`) MUST redirigir
a `/login?error=unauthorized_domain` — un valor de `error` **distinto** del genérico
`callback_failed` que ese requirement ya fija para el resto de las fallas. La pantalla de login
MUST leer ese parámetro y mostrar un mensaje que nombre la causa (dominio no autorizado), distinto
del mensaje genérico de `callback_failed`. **El layout de ese mensaje NO existe en el Figma V2** y
queda bloqueado hasta que exista diseño — lo exigible es que el texto distinga la causa, no dónde
ni cómo se pinta.

#### Scenario: dominio no autorizado redirige con un error distinguible

- **GIVEN** un callback cuyo intercambio el backend rechaza con `code == "unauthorized_domain"`
- **WHEN** `handleCallback()` procesa la respuesta
- **THEN** redirige a `/login?error=unauthorized_domain`, no a `/login?error=callback_failed`
- _Verificación vitest:_ `test_handle_callback_redirects_with_unauthorized_domain_error_code` —
  **a crear**

#### Scenario: la pantalla de login distingue los dos mensajes

- **GIVEN** `/login?error=unauthorized_domain` y, en otro render, `/login?error=callback_failed`
- **WHEN** la pantalla de login renderiza cada uno
- **THEN** los dos textos son distintos entre sí, y el de `unauthorized_domain` nombra el dominio
  como la causa
- _Verificación vitest:_ `test_login_screen_renders_a_distinct_message_for_unauthorized_domain` —
  **a crear**

#### Scenario: cualquier otra falla sigue mostrando el mensaje genérico ya existente

- **GIVEN** `/login?error=callback_failed`
- **WHEN** la pantalla de login renderiza
- **THEN** el mensaje es el genérico ya especificado por `auth-callback-cambia-el-code-por-la-sesion-del-backend`, sin cambios
- _Verificación vitest:_ escenario EXISTENTE de esa capability, sin cambios

### Requirement: borrar-un-pending-no-bloquea-su-login-con-self-service

Borrar un usuario `pending` (`api-endpoints §delete-users-elimina-solo-un-usuario-pending`) elimina su
fila y nada más. Si el aprovisionamiento self-service está activo, el próximo login de esa persona con
una cuenta del Workspace MUST seguir el camino de un email desconocido: crea una fila `active` **sin
sujeto** (`aprovisionamiento-self-service-en-el-primer-login`). Esto es **deliberado y declarado**: la
forma de impedirle el ingreso es desactivarla, no borrarla. Con self-service apagado, el login MUST
responder 401 como para cualquier email sin fila.

#### Scenario: con self-service, el login posterior al borrado aprovisiona sin sujeto

- **GIVEN** un `pending` con Área y Nivel, borrado por API, y self-service activo
- **WHEN** esa persona inicia sesión con su cuenta del Workspace
- **THEN** existe una fila nueva `active` sin Área, Nivel ni marca de administrador
- _Verificación pytest (integración):_ `test_login_after_deleting_a_pending_user_self_provisions_without_subject` — a crear

#### Scenario: sin self-service, el login posterior al borrado es 401

- **GIVEN** un `pending` borrado por API, y self-service apagado
- **WHEN** esa persona inicia sesión
- **THEN** 401 y ninguna fila nueva
- _Verificación pytest (integración):_ `test_login_after_deleting_a_pending_user_without_self_service_returns_401` — a crear
