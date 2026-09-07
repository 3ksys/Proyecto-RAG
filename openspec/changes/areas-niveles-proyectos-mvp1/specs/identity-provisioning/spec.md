# Delta: identity-provisioning

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`.
> **Y contiene el hallazgo de seguridad de este lote.** El requirement
> `aprovisionamiento-self-service-en-el-primer-login` declara en `:505-510` un invariante explícito:
> *"el default es seguro SOLO hasta que exista contenido restringido (…) Este sistema MUST NOT
> ingerir material restringido en la estructura actual antes de que exista un modelo de
> sensibilidad/áreas (…) El disparador es la PRIMERA ingesta restringida, no una fecha."*
>
> **Este cambio ES ese modelo.** El invariante no se satisface por implementarlo: se **activa**. El
> default hoy es `scope_type='org'`, `role='viewer'`, que `:545-553` demuestra que expande a todas
> las collections del org, **incluidas las que todavía no existen**. Si sobrevive tal cual junto al
> eje de sensibilidad, cada cuenta de Google Workspace del dominio permitido lee `Confidencial`
> desde su primer request. `openspec/config.yaml:13` confirma que el aprovisionamiento self-service
> está **vivo en dev**.
> **Secciones NO normativas:** `Destino de cada test citado`.

## MODIFIED Requirements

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
Nivel, y esa asignación es una acción auditada de un Admin (UC-R1), no un efecto colateral de
loguearse.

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
  `test_login_unknown_email_provisions_active_user_with_self_service_grant` — test EXISTENTE, **a reescribir y renombrar** a `test_login_unknown_email_provisions_active_user_without_any_grant`. El nombre viejo afirma que se crea un grant, que es exactamente lo que este delta prohíbe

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
- _Verificación pytest:_ `test_self_service_viewer_sees_collections_created_after_provisioning` — test EXISTENTE, **a reescribir e invertir**, renombrándolo a `test_self_service_user_does_not_see_collections_created_after_provisioning`. **MUST NOT borrarse**: es el único test que prueba la propiedad de no-expansión, y borrarlo dejaría el fail-open sin guardia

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
(Previously: creaba la fila con un grant `('org', NULL, 'org_admin')`.)

> Este requirement gana importancia con el delta: como el aprovisionamiento self-service ya no
> concede nada, **el bootstrap CLI pasa a ser el único camino para que exista el primer sujeto con
> capacidad de asignar sujetos**. Antes era una conveniencia; ahora es el arranque en frío.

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

#### Scenario: el administrador del bootstrap puede llegar a la pantalla de configuración

- **GIVEN** el primer administrador creado por el bootstrap, ya activado
- **WHEN** navega a la configuración de permisos de Admin
- **THEN** la pantalla carga (permiso mínimo no destildable)
- _Verificación pytest:_ `test_bootstrap_admin_can_reach_admin_config_screen` — creado en `test_identity_provisioning.py` (CLI real + primer login vía `adapter.resolve`, no una fila insertada a mano). Cierra el arranque en frío: sin este escenario, un bootstrap que no concede el mínimo produce un sistema inarrancable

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
- _Verificación pytest (unit, función pura):_ `test_collection_scope_wins_over_org_scope_even_if_less_permissive` — test EXISTENTE, **a reescribir e invertir**, renombrándolo a `test_overlapping_grants_are_unioned_not_ranked`. **MUST NOT borrarse sin reemplazo**: es el único test que fija qué pasa ante solapamiento, y sin él la implementación puede elegir cualquier semántica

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
- _Verificación pytest:_ `test_org_grant_covers_all_org_collections_when_no_more_specific_grant` — test EXISTENTE, **a reescribir e invertir**, renombrándolo a `test_user_without_grants_resolves_to_an_empty_set`. Es la contraparte directa del fail-open que este delta cierra en el aprovisionamiento self-service

---

## ADDED Requirements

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

---

## ADDED Requirements (frontend-auth)

> **Nota de ubicación (NO normativa):** el requirement de abajo modifica el comportamiento del
> callback OIDC del **frontend**, que vive en `openspec/specs/frontend-auth/spec.md`
> (`auth-callback-cambia-el-code-por-la-sesion-del-backend`). Se documenta acá, junto al código que
> lo origina, porque el `code` de Problem Detail que consume es el que el requirement de arriba
> agrega; `sdd-tasks` MUST colocarlo físicamente en el delta de `frontend-auth`, no en éste.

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

---

## Destino de cada test citado (NO normativo)

| Test citado | Línea | Destino |
|---|---|---|
| `test_login_unknown_email_provisions_active_user_with_self_service_grant` | `:536` | **Reescrito y renombrado** a `..._without_any_grant`. El nombre viejo afirma lo contrario del comportamiento nuevo |
| `test_self_service_viewer_sees_collections_created_after_provisioning` | `:553` | **Reescrito e invertido**, renombrado a `test_self_service_user_does_not_see_collections_created_after_provisioning`. MUST NOT borrarse |
| `test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent` | `:543` | **Sin cambios** |
| `test_login_with_failed_crypto_checks_never_creates_a_user_row` | `:563` | **Sin cambios** |
| `test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user` | `:572` | **Modificado**: se retira la aserción sobre `role_grants` |
| `test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it` | `:585` | **Modificado**: se agrega la aserción de que el sujeto asignado por el admin sobrevive |
| `test_bootstrap_cli_creates_first_admin_pending_without_area_or_level` (antes `..._with_org_grant`) | `:344` | **Renombrado**, no reescrito: el cuerpo ya cumplía la propiedad nueva antes de este lote |
| `test_bootstrap_cli_rerun_on_existing_email_is_idempotent` | `:351` | **Sin cambios** |
| `test_collection_scope_wins_over_org_scope_even_if_less_permissive` | `:176` | **Reescrito e invertido**, renombrado a `test_overlapping_grants_are_unioned_not_ranked`. MUST NOT borrarse: es el único test que fija la semántica de solapamiento |
| `test_area_grant_expands_to_its_collections` | `:183` | **Modificado**: el payload pasa de rol a sensibilidad; el mecanismo de expansión sobrevive intacto |
| `test_org_grant_covers_all_org_collections_when_no_more_specific_grant` | `:190` | **Reescrito e invertido**, renombrado a `test_user_without_grants_resolves_to_an_empty_set` |

> **Corrección de proceso, y vale registrarla.** Los dos nombres de requirement de este delta los
> inferí primero por su contenido y **los dos estaban mal**: escribí
> `resolucion-de-grants-most-specific-wins-por-rol` (real:
> `resolucion-de-permisos-a-tres-niveles-mas-especifico-gana`) y `bootstrap-cli-crea-el-primer-admin`
> (real: `bootstrap-del-primer-admin-por-comando-cli-idempotente`). Un `REMOVED` o un `MODIFIED` que
> no matchea ningún requirement existente es un **no-op silencioso** al archivar: se ve exactamente
> igual que uno aplicado. Es la misma familia que el reemplazo de string que matchea cero y reporta
> éxito. Enumerar los encabezados reales del archivo antes de escribir el bloque cuesta una llamada
> y es la única defensa.
