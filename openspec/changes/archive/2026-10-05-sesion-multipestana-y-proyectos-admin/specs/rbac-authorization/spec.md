# Delta for rbac-authorization

Base: `openspec/specs/rbac-authorization/spec.md`. Origen: decisión del orquestador sobre la
contradicción #4 del reporte de spec. El punto 1 de este requirement prohíbe "un atajo por condición
de administrador", y `design.md` D5 agrega uno en `POST /personal-projects`. Ese atajo existía ya en
el código (`_can_view_usage`) sin que ningún spec lo nombrara.

- **MODIFIED** `autorizacion-por-sujeto-y-permiso-nombrado`: la prohibición sobre la función
  `(sujeto, permiso) → bool` queda **intacta**. Se agrega una excepción **cerrada y enumerada** para
  un punto de decisión (una ruta o un campo de su respuesta) **fuera** de esa función.

**Hallazgo al enumerar:** `_can_view_usage` (`apps/backend/src/mobeats_kb/api/routers/conversations.py:355-381`)
**no gatea una ruta, sino un campo** (`usage`) del detalle de conversación. Por eso la excepción se
formula sobre "punto de decisión", y no solo sobre "ruta". **Ningún spec principal nombra esa
excepción** (grep de `ver_consumo` en `openspec/specs/**`: 4 hits en 3 archivos, ninguno sobre el
Admin). El único escenario que la gobierna,
`level-access-grants §gating-transversal-permiso-apagado-accion-ausente` ("permiso de ver consumo
apagado → el dato no viaja"), cubre solo el caso negativo del Miembro. Esta lista pasa a ser el lugar
que la nombra.

## MODIFIED Requirements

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

**Excepción cerrada, fuera de la función.** Los puntos 1 y 3 rigen la función, y
`is_permission_granted` MUST seguir devolviendo `false` para el Admin sobre toda clave de plataforma.
Un **punto de decisión** (una ruta, o un campo de su respuesta) MAY combinar con OR la condición
"el sujeto es Admin" con **un** permiso de plataforma nombrado, y solo si se cumplen las tres
condiciones siguientes:

1. El punto figura en la lista de abajo.
2. El spec que gobierna ese punto nombra la excepción.
3. El predicado es local a ese punto y MUST NOT moverse a `is_permission_granted`, a
   `resolve_platform_permissions` ni a ninguna función compartida.

Agregar un punto nuevo MUST hacerse editando esta lista. Copiar el predicado sin editarla es un
defecto.

| Punto de decisión | Predicado | Spec que nombra la excepción |
|---|---|---|
| `POST /personal-projects` | `_can_create_personal_project`: `is_admin or crear_proyectos` | `personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso` |
| Campo `usage` del detalle de conversación (`conversations.py::_can_view_usage`) | `is_admin or ver_consumo` | Ninguno más que esta lista (ver el hallazgo de arriba) |

(Previously: el requirement prohibía todo atajo por condición de administrador sin distinguir la
función de un punto de decisión. `_can_view_usage` ya existía en el código sin que ningún spec lo
nombrara.)

#### Scenario: sin fila de concesión, el permiso está denegado

- **GIVEN** un sujeto sin ninguna concesión para el permiso `compartir_conversaciones`
- **WHEN** se evalúa ese permiso
- **THEN** el resultado es `false`
- **AND** la operación correspondiente lanza `ForbiddenError`
- _Verificación pytest:_ `test_subject_without_grant_row_is_forbidden` — reescribe `test_role_none_all_actions_forbidden` (preserva la propiedad fail-closed que ese test verificaba)

#### Scenario: un permiso no implica ningún otro

- **GIVEN** un sujeto con `compartir_conversaciones` en `true` y los otros 4 permisos de plataforma sin fila
- **WHEN** se evalúan los 5 permisos
- **THEN** solo `compartir_conversaciones` retorna `true`
- **AND** los otros 4 retornan `false`
- _Verificación pytest:_ `test_named_permissions_do_not_imply_each_other`

#### Scenario: el sujeto Admin no obtiene permisos de plataforma por serlo

- **GIVEN** el sujeto Admin con los 6 permisos de administración en `true`
- **WHEN** se evalúa un permiso de plataforma de Miembro sobre ese sujeto
- **THEN** el resultado es `false` (los ejes son disjuntos, §6.5.6 resolución 2), también para `crear_proyectos` y `ver_consumo`
- _Verificación pytest:_ `test_admin_subject_does_not_hold_member_platform_permissions`

#### Scenario: el Admin tiene los 6 permisos de administración por default

- **GIVEN** una instalación recién sembrada
- **WHEN** se evalúan los 6 permisos de administración sobre el sujeto Admin
- **THEN** los 6 retornan `true`
- _Verificación pytest:_ `test_admin_subject_holds_every_admin_permission_by_default` — hereda la intención de `test_org_admin_all_actions_allowed`

#### Scenario: excepción enumerada — el Admin crea un proyecto personal

- **GIVEN** un sujeto `is_admin=True` sin claves de plataforma
- **WHEN** hace `POST /personal-projects` con un nombre
- **THEN** 201, aunque `is_permission_granted("crear_proyectos")` siga en `false` para él
- _Verificación pytest:_ `test_an_admin_subject_without_platform_keys_can_create_one` (`tests/integration/test_personal_projects_endpoints.py`, a crear)

#### Scenario: excepción enumerada — el Admin ve el consumo de una conversación

- **GIVEN** un sujeto Admin sin `ver_consumo` (no puede tenerlo)
- **WHEN** consulta el detalle de una conversación
- **THEN** la respuesta trae los campos de `usage`
- _Verificación pytest:_ `test_usage_fields_present_for_admin_even_without_the_permission` — test EXISTENTE (`tests/unit/test_conversations_endpoint.py:1054`), sin cambios
