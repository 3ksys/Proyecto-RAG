# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Este delta **agrega** una entrada al menú de
usuario y **no modifica** `user-menu-navigation-surface`: ese requirement norma las entradas de
"Áreas" y "Roles y permisos" y sus gates de permiso, y ninguna de sus cláusulas cambia. Por eso va en
`ADDED` — un bloque `MODIFIED` parcial sobre ese requirement perdería scenarios al archivar.

## ADDED Requirements

### Requirement: entrada-de-menu-a-la-bitacora-de-sincronizacion

El menú de usuario MUST agregar una entrada "Bitácora de sincronización" que navegue a la ruta de la
bitácora, ubicada junto a "Gestión de fuentes".

La entrada **MUST NOT** gatearse por un permiso nombrado, y **MUST** replicar exactamente el
tratamiento de "Gestión de fuentes", que hoy no lleva gate. Esto es deliberado y contraintuitivo:
las otras tres entradas de administración sí van gateadas, pero el endpoint de la bitácora tiene el
mismo alcance que el de fuentes —alcance por colección **sin permiso nombrado**—, así que gatear la
entrada con una clave inventada sería más estricto que la pantalla que muestra los mismos nombres de
archivo, y además exigiría una clave de permiso nueva, que el usuario descartó.

El `onClick` que **cierra el menú** al navegar **no es opcional**: una transición dentro del shell no
remonta el menú, así que sin él el dropdown queda abierto tapando la página destino.

Hacer click en la entrada **estando ya en la ruta de la bitácora** **MUST NOT** ser el mecanismo de
frescura de la pantalla: navegar a la URL actual no produce cambio de estado. La frescura la norma
`drive-sync-event-log`, por polling y botón.

#### Scenario: cualquier usuario autenticado ve la entrada

- **GIVEN** un usuario autenticado sin ningún permiso de administración
- **WHEN** abre el menú de usuario
- **THEN** existe un `menuitem` "Bitácora de sincronización" apuntando a la ruta de la bitácora
- _Verificación vitest:_ `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user` — **EXISTENTE**

#### Scenario: navegar desde el menú cierra el menú

- **GIVEN** el menú de usuario abierto
- **WHEN** se hace click en "Bitácora de sincronización"
- **THEN** el menú queda cerrado
- _Verificación vitest:_ `test_user_menu_closes_when_navigating_to_the_drive_sync_log` — **EXISTENTE**
  (mata al mutante que borra el `onClick`; sin él el menú sigue abierto)
