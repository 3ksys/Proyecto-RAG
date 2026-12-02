# Delta for identity-provisioning

Base: `openspec/specs/identity-provisioning/spec.md`. Carril **Medio**. Fuente: OpenProject #55744 y
el diseño resuelto del orquestador. El contrato HTTP del renombre vive en
`api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario`; acá se fija solo su relación con
el login.

**Estado del código verificado al escribir este delta.** El único escritor de `display_name` en el
camino de identidad es el `INSERT` del aprovisionamiento self-service (claim `name`, o la parte local
del email si falta). La activación de un `pending` y el login de un `active` no lo escriben. Este
requirement **fija** esa propiedad, que hoy es accidental: ningún test la protegía.

## ADDED Requirements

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
- _Verificación pytest (integración, testcontainers):_ `test_first_login_of_a_renamed_pending_user_keeps_the_edited_name` (`tests/integration/test_identity_provisioning.py`) — a crear (mutante obligatorio: agregar `display_name = :name` al `UPDATE` de activación)

#### Scenario: un active renombrado conserva el nombre en el login siguiente

- **GIVEN** un `active` renombrado por un administrador a "Juan Gómez"
- **WHEN** vuelve a iniciar sesión con un claim `name` distinto
- **THEN** `display_name` sigue siendo "Juan Gómez", y `GET /me` lo devuelve
- _Verificación pytest (integración, testcontainers):_ `test_login_after_a_rename_keeps_the_edited_name` (`tests/integration/test_identity_provisioning.py`) — a crear

#### Scenario: GET /me refleja el renombre sin un login nuevo

- **GIVEN** un `active` con una sesión vigente
- **WHEN** un administrador lo renombra y él llama a `GET /me` con el mismo token
- **THEN** el body lleva el `display_name` nuevo
- _Verificación pytest (integración, testcontainers):_ `test_get_me_reflects_a_rename_without_a_new_login` (`tests/integration/test_users_rename.py`) — a crear
