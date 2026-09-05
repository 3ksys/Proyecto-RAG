# Delta: rbac-authorization

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`
> (ADR-040 dec. 3, ratificada por el orquestador el 2026-09-03).
> **Por qué este spec es el de mayor daño:** `openspec/specs/rbac-authorization/spec.md:66-73`
> contiene una **matriz de permisos literal** de 6 filas (los 5 valores del enum + `none`) × 4
> acciones, y `:28` exige cubrir *"la matriz completa `rol × acción × membresía` (5 roles × 4
> acciones = 20 combinaciones)"* con `--cov-fail-under=100`. Si el enum desaparece sin este delta,
> queda un MUST que indexa por valores inexistentes y un gate de cobertura sobre una matriz que ya
> no existe.
> **Secciones NO normativas de este delta:** `Modelo de reemplazo`, `Destino de cada test citado`,
> `Hueco abierto`.

---

## Modelo de reemplazo (NO normativo — encuadre para leer los requirements)

La matriz vieja conflaciona **dos preguntas** que el modelo nuevo separa:

| Pregunta | Antes | Ahora |
|---|---|---|
| ¿Qué contenido puede leer? | `Action.READ` según el tier del rol | El conjunto `(área, sensibilidad)` del sujeto, expandido a colecciones — `level-access-grants` |
| ¿Qué capacidad puede ejercer? | `WRITE`/`DELETE`/`ADMIN` según el tier | Un **permiso nombrado**: uno de los 5 de plataforma (sujeto = Área+Nivel) o uno de los 6 de administración (sujeto = Admin) |

**El eje `Action` no sobrevive como escalera ordenada, y esto es derivable, no una preferencia.**
La matriz de `:66-73` es monótona: `org_admin ⊇ project_manager ⊇ analyst/qa ⊇ viewer ⊇ none`.
§3 del requerimiento dice que los checkboxes de un Nivel son *"libres, sin restricciones cruzadas"*
y §5.2 lo repite para P/R/C. Una escalera ordenada es exactamente la derivación por jerarquía que
el modelo nuevo prohíbe. Conservar `Action` como tier reintroduciría por la puerta de atrás la
jerarquía que `level-access-grants` acaba de rechazar.

> **Supuesto explícito** (`sdd-design` decide la forma concreta; `sdd-tasks` reconcilia): el enum
> `Action` puede sobrevivir como **verbo** para nombrar la operación de un endpoint, pero la
> decisión de autorización MUST resolverse contra un permiso nombrado o contra el conjunto de
> acceso de contenido, nunca contra un orden entre roles. Lo normativo de este delta son las
> propiedades de los escenarios, no la supervivencia del identificador `Action`.

---

## REMOVED Requirements

### Requirement: matriz-de-permisos-rol-accion

(Reason: la matriz está indexada por los 5 valores del enum `Role`, que se retira, y su **forma**
—una escalera monótona de tiers— es incompatible con el modelo nuevo, donde los permisos son
booleanos independientes sin validación cruzada (§3) y el acceso de contenido no se deriva por
jerarquía (§5.2). No es un renombre de etiquetas: el requirement afirma una relación de orden
entre sujetos que el requerimiento del cliente prohíbe.)

(Migration: lo reemplaza `autorizacion-por-sujeto-y-permiso-nombrado` en este mismo delta, más
`grants-de-contenido-dispersos-por-sujeto-area-sensibilidad`,
`cinco-permisos-de-plataforma-por-area-mas-nivel` y
`seis-permisos-de-administracion-con-minimo-no-destildable` de `level-access-grants`. Los 6 tests
que citaba tienen destino individual en `Destino de cada test citado`. La propiedad fail-closed que
verificaba el escenario de `none` se preserva en el escenario de ausencia de fila.)

### Requirement: cobertura-de-matriz-completa

(Reason: existe únicamente para garantizar la cobertura de `_PERMISSIONS`, la matriz que se retira.
Su scenario exige *"tests para las 20 combinaciones (5 roles × 4 acciones)"* y un
`--cov-fail-under=100` sobre `rbac.py`. Con la matriz retirada, el gate mide una estructura
inexistente.)

(Migration: lo reemplaza `cobertura-de-la-resolucion-de-permisos` en este mismo delta, que conserva
la **intención** —ningún cambio en la resolución pasa desapercibido— y el gate de cobertura al
100% de ramas, cambiando el objeto medido. La exigencia de `--cov-fail-under=100` sobre el módulo
de resolución MUST NOT relajarse en la migración.)

---

## MODIFIED Requirements

### Requirement: verificacion-de-membresia-al-proyecto

La autorización MUST verificar, **antes** que cualquier otra cosa, que la colección solicitada
pertenece al **conjunto de colecciones accesibles** que se resuelve para el sujeto del usuario a
partir de sus grants de contenido. Si la colección no está en ese conjunto, MUST lanzar
`ForbiddenError` (HTTP 403) sin importar qué permisos nombrados tenga el sujeto. La pertenencia al
conjunto es verificación previa a la verificación del permiso.

El conjunto MUST resolverse desde la base por request y MUST NOT leerse de claims del token
(ADR-038: la autorización se resuelve en Postgres, no en el token). La **ausencia** de acceso MUST
expresarse como ausencia de la colección en el conjunto, nunca como una entrada en `false`.
(Previously: verificaba `project_id in claims.project_ids` y luego el rol del enum en
`claims.roles[project_id]`.)

#### Scenario: usuario sin acceso a la colección recibe 403

- **GIVEN** un usuario cuyo conjunto resuelto de colecciones accesibles contiene `col-A` y no `col-B`
- **AND** se solicita acceso a `col-B`
- **WHEN** se ejecuta la autorización
- **THEN** lanza `ForbiddenError` con mensaje **genérico** (`"Forbidden"`) — NO revela si el motivo es falta de acceso o falta de permiso
- **AND** el mensaje MUST NOT contener el identificador de la colección solicitada, el número de Nivel ni el nombre del permiso
- _Verificación pytest:_ `test_non_member_raises_forbidden` y `test_non_member_message_does_not_leak` — tests EXISTENTES, **a reapuntar** (la propiedad probada sobrevive: colección fuera del conjunto → 403 genérico)

#### Scenario: usuario con la colección en su conjunto y el permiso requerido es autorizado

- **GIVEN** un usuario cuyo conjunto resuelto contiene `col-A`
- **AND** cuyo sujeto tiene el permiso nombrado que la operación exige
- **WHEN** se ejecuta la autorización sobre `col-A`
- **THEN** NO lanza ninguna excepción
- _Verificación pytest:_ `test_subject_with_grant_is_authorized` — **a crear**, reescribe `test_member_with_sufficient_role_no_exception`

#### Scenario: la colección está en el conjunto pero falta el permiso nombrado

- **GIVEN** un usuario cuyo conjunto resuelto contiene `col-A`
- **AND** cuyo sujeto NO tiene el permiso que la operación exige
- **WHEN** se ejecuta la autorización sobre `col-A`
- **THEN** lanza `ForbiddenError`
- _Verificación pytest:_ `test_collection_in_set_without_permission_is_forbidden` — **a crear**, reescribe `test_member_without_role_entry_raises_forbidden`

---

### Requirement: forbidden-error-bien-definido

`ForbiddenError` MUST ser una excepción del dominio de aplicación (no una excepción de FastAPI ni
de una librería externa). MUST ser catcheable en el middleware para retornar HTTP 403 con body
JSON `{"detail": "Forbidden"}`. MUST NOT exponer detalles internos del usuario, del Área, del
Nivel ni del permiso denegado en la response HTTP.
(Previously: la prohibición de fuga se enunciaba sobre "el rol"; el escenario usaba un usuario
`viewer` intentando `Action.DELETE`.)

> **FASE DE VERIFICACIÓN (NO confundir con B2.5).** Los dos escenarios HTTP de abajo
> (`test_forbidden_error_returns_403`, `test_403_body_does_not_leak_role_info`) ejercitan el
> **exception handler del middleware**, que es código de la Fase 5 / B2.4 (`jwt-middleware`), NO de
> la Fase 1 / B2.5. El test de la Fase 1 que cubre la no-fuga a nivel de dominio es
> `test_forbidden_error_does_not_leak_role_or_action` (sobre `str(exc)`), que NO sustituye a los
> dos tests HTTP. Un verify de B2.5 NO debe declarar estos dos escenarios cubiertos.

#### Scenario: ForbiddenError se captura en el middleware como 403

- **GIVEN** un handler cuya autorización falla por falta de permiso
- **WHEN** el middleware captura `ForbiddenError`
- **THEN** retorna HTTP 403 con body `{"detail": "Forbidden"}` (o mensaje equivalente, sin revelar el sujeto ni el recurso)
- _Verificación pytest:_ `test_forbidden_error_returns_403` — test EXISTENTE, sin cambios

#### Scenario: ForbiddenError no expone el sujeto ni el permiso en la response

- **GIVEN** un usuario de `Tecnología` Nivel 2 al que se le deniega una operación que exige `gestionar_fuentes_propias`
- **WHEN** el middleware retorna HTTP 403
- **THEN** el body JSON NO contiene el nombre del área, el número del Nivel, el alias del Nivel ni el nombre del permiso denegado
- _Verificación pytest:_ `test_403_body_does_not_leak_role_info` — test EXISTENTE, **a reescribir** manteniendo el nombre (la propiedad es la misma; cambian los literales que se asevera que NO aparecen)

---

## ADDED Requirements

### Requirement: autorizacion-por-sujeto-y-permiso-nombrado

La decisión de autorización MUST ser una función de `(sujeto, permiso nombrado) → bool`, donde el
**sujeto** es una combinación Área+Nivel o el rol Admin, y el **permiso nombrado** es uno de los 5
de plataforma o uno de los 6 de administración. La función MUST cumplir:

1. **Dispersa y fail-closed**: la ausencia de una concesión MUST significar denegado. MUST NOT
   existir un default permisivo ni un atajo por condición de administrador.
2. **Sin jerarquía**: ningún permiso MUST implicar otro. Otorgar un permiso "más fuerte" MUST NOT
   habilitar uno "más débil", porque no existe un orden entre ellos.
3. **Sujetos disjuntos**: un permiso de administración MUST ser concedible solo al sujeto Admin, y
   un permiso de plataforma solo a un sujeto Área+Nivel. Cruzarlos MUST rechazarse (§6.4: otorgar
   "configurar roles y permisos de cualquier área" a un Nivel es una escalada de privilegios).
4. **Lógica pura**: la resolución MUST NOT hacer I/O; recibe los grants ya cargados y decide.

#### Scenario: sin fila de concesión, el permiso está denegado

- **GIVEN** un sujeto sin ninguna concesión para el permiso `compartir_conversaciones`
- **WHEN** se evalúa ese permiso
- **THEN** el resultado es `false`
- **AND** la operación correspondiente lanza `ForbiddenError`
- _Verificación pytest:_ `test_subject_without_grant_row_is_forbidden` — **a crear**, reescribe `test_role_none_all_actions_forbidden` (preserva la propiedad fail-closed que ese test verificaba)

#### Scenario: un permiso no implica ningún otro

- **GIVEN** un sujeto con `compartir_conversaciones` en `true` y los otros 4 permisos de plataforma sin fila
- **WHEN** se evalúan los 5 permisos
- **THEN** solo `compartir_conversaciones` retorna `true`
- **AND** los otros 4 retornan `false`
- _Verificación pytest:_ `test_named_permissions_do_not_imply_each_other` — **a crear**

#### Scenario: el sujeto Admin no obtiene permisos de plataforma por serlo

- **GIVEN** el sujeto Admin con los 6 permisos de administración en `true`
- **WHEN** se evalúa un permiso de plataforma de Miembro sobre ese sujeto
- **THEN** el resultado es `false` (los ejes son disjuntos, §6.5.6 resolución 2)
- _Verificación pytest:_ `test_admin_subject_does_not_hold_member_platform_permissions` — **a crear**

#### Scenario: el Admin tiene los 6 permisos de administración por default

- **GIVEN** una instalación recién sembrada
- **WHEN** se evalúan los 6 permisos de administración sobre el sujeto Admin
- **THEN** los 6 retornan `true`
- _Verificación pytest:_ `test_admin_subject_holds_every_admin_permission_by_default` — **a crear**, hereda la intención de `test_org_admin_all_actions_allowed`

#### Scenario: la resolución no hace I/O

- **GIVEN** la función de resolución de permisos
- **WHEN** se la invoca con los grants pasados como argumento y sin conexión a base
- **THEN** decide sin abrir conexión ni ejecutar ninguna query
- _Verificación pytest:_ `test_permission_resolution_is_pure_without_io` — **a crear**

---

### Requirement: cobertura-de-la-resolucion-de-permisos

Los tests de la resolución de permisos MUST cubrir la **matriz completa** de combinaciones
`(tipo de sujeto × permiso × presencia/ausencia de concesión)`, de modo que ningún cambio futuro
en la tabla de grants o en la función de resolución pase desapercibido. Un test parametrizado con
la matriz explícita es el mecanismo recomendado. La cobertura de ramas del módulo de resolución
MUST ser del 100% y el gate MUST NOT relajarse respecto del que protegía a `rbac.py`.

**La cobertura por porcentaje MUST NOT considerarse suficiente por sí sola**: el módulo de
resolución es una frontera de seguridad, así que MUST cubrirse con mutación (regla de `CLAUDE.md`:
mutación obligatoria donde el código es un guard o una frontera de seguridad).

#### Scenario: el test parametrizado cubre los dos tipos de sujeto y los 11 permisos

- **GIVEN** los 5 permisos de plataforma y los 6 de administración
- **WHEN** se corre la suite unitaria de resolución de permisos
- **THEN** existen casos para cada permiso con concesión presente y con concesión ausente, para el tipo de sujeto que corresponde
- **AND** existen casos de cruce rechazado (permiso de administración sobre sujeto Área+Nivel y viceversa)
- _Verificación pytest:_ `test_permission_matrix_is_fully_parametrized` — **a crear**, reemplaza `test_parametrized_covers_all_matrix_combinations`

#### Scenario: la cobertura de ramas del módulo de resolución es del 100%

- **GIVEN** el módulo de resolución de permisos
- **WHEN** se corre la suite con `--cov` sobre ese módulo y `--cov-fail-under=100`
- **THEN** el comando retorna código 0
- _Verificación:_ gate de CI, hereda el de `cobertura-de-matriz-completa`

#### Scenario: mutar la denegación por defecto mata al menos un test

- **GIVEN** la función de resolución
- **WHEN** se muta el retorno por defecto de `false` a `true` para un permiso sin concesión
- **THEN** al menos un test falla
- _Verificación:_ ronda de mutación sobre el módulo de resolución, corrida **al final**, contra el código que se embarca

---

## Destino de cada test citado (NO normativo)

Ninguna cita queda colgada. Los 6 tests de la matriz retirada:

| Test citado | Línea | Destino |
|---|---|---|
| `test_org_admin_all_actions_allowed` | `:80` | **Retirado.** Razón: `org_admin` no es un sujeto del modelo nuevo. Hereda su intención `test_admin_subject_holds_every_admin_permission_by_default` |
| `test_viewer_read_allowed` / `test_viewer_write_delete_admin_forbidden` | `:89` | **Retirados.** Razón: `viewer` era el tier "solo lectura", que ahora es un sujeto sin permisos de plataforma y con su propio conjunto de contenido. Cubierto por los casos negativos de `gating-transversal-permiso-apagado-accion-ausente` (`level-access-grants`) |
| `test_project_manager_admin_forbidden` | `:96` | **Retirado.** Razón: probaba que un tier intermedio no alcanzaba `ADMIN`. La propiedad equivalente —un Nivel no puede recibir un permiso de administración— la cubre `test_admin_permission_cannot_be_granted_to_a_level` (`level-access-grants`) |
| `test_analyst_permissions` | `:105` | **Retirado.** Razón: mismo tier que `qa`; sin contraparte en el modelo nuevo |
| `test_qa_permissions` | `:114` | **Retirado.** Razón: ídem |
| `test_role_none_all_actions_forbidden` | `:121` | **Reescrito** como `test_subject_without_grant_row_is_forbidden`. Es el único de los seis cuya propiedad —fail-closed ante ausencia— sobrevive intacta y MUST NOT perderse |
| `test_parametrized_covers_all_matrix_combinations` | `:129-135` | **Reescrito** como `test_permission_matrix_is_fully_parametrized` |
| `test_non_member_raises_forbidden`, `test_non_member_message_does_not_leak` | `:44` | **Reapuntados** al conjunto de colecciones accesibles |
| `test_member_with_sufficient_role_no_exception` | `:51` | **Reescrito** como `test_subject_with_grant_is_authorized` |
| `test_member_without_role_entry_raises_forbidden` | `:58` | **Reescrito** como `test_collection_in_set_without_permission_is_forbidden` |
| `test_forbidden_error_returns_403` | `:150` | **Sin cambios** |
| `test_403_body_does_not_leak_role_info` | `:157` | **Reescrito conservando el nombre**; cambian los literales cuya ausencia se asevera |
| `test_forbidden_error_does_not_leak_role_or_action` | `:143` | **Reapuntado**: `str(exc)` no debe filtrar área, nivel ni permiso |

---

## Hueco abierto — qué pierde el usuario que hoy tiene (NO normativo)

**Los 11 permisos del requerimiento no cubren todas las acciones que la API autoriza hoy.** El caso
concreto y verificado es el borrado de fuentes: `api-endpoints/spec.md:482` exige `Action.DELETE`
para `DELETE /projects/{id}/sources/{id}`, hoy en manos de `org_admin` y `project_manager`. En el
modelo nuevo:

- los 5 permisos de plataforma solo llegan a `agregar/desactivar fuentes **propias**` — "desactivar"
  no es "borrar", y "propias" no es "ajenas";
- los 6 de administración cubren áreas, carpetas de Drive, sub-áreas, roles, usuarios y asignación
  — **ninguno menciona fuentes**.

O sea que **nadie queda claramente autorizado a borrar una fuente ajena**, y ese es exactamente el
tipo de pérdida silenciosa que la primera pregunta de `CLAUDE.md` existe para atrapar.

> **Supuesto explícito, fail-closed y reversible**, hasta que exista requirement: el borrado de
> fuentes ajenas MUST quedar restringido al sujeto Admin bajo un permiso de administración nombrado,
> y MUST NOT ser concedible a un sujeto Área+Nivel. Elegí la opción restrictiva porque abrirla
> después es barato y cerrarla después es una fuga. **Bloquea a `sdd-tasks`**: si el design no lo
> resuelve, hay que preguntarle al cliente antes de implementar el endpoint.
