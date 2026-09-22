# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`.

- **MODIFIED** `entrada-de-menu-a-la-bitacora-de-sincronizacion`: cambia el rótulo visible y la
  posición de la entrada. El bloque se copia **entero** —sus dos scenarios incluidos— porque el
  archivado reemplaza el requirement completo y un bloque parcial los perdería.
- **ADDED** dos requirements: el orden de las cinco entradas del menú, y la posición de la barra de
  scroll del área de contenido.

`user-menu-navigation-surface` **no se modifica**: norma los *gates* de "Áreas", "Usuarios" y "Roles
y permisos" y la invariante de que "Gestión de fuentes" existe sin gate, y ninguna de esas cláusulas
cambia. El orden es un eje que ese requirement no toca, así que va en `ADDED`.

## MODIFIED Requirements

### Requirement: entrada-de-menu-a-la-bitacora-de-sincronizacion

El menú de usuario MUST tener una entrada **"Sincronización de documentos"** que navegue a la ruta
de la bitácora, ubicada **al final** de la lista de destinos.
(Previously: el rótulo era "Bitácora de sincronización" y la entrada iba *junto a* "Gestión de
fuentes", o sea segunda de la lista.)

**La ruta NO cambia**: sigue siendo `/drive-sync-log`. Renombrar el rótulo **MUST NOT** tocar la
ruta, el nombre del directorio de la página ni ninguna clave de query.

**Y el título de la pantalla destino MUST decir lo mismo que la entrada.** El `<h1>` de
`app/(app)/drive-sync-log/page.tsx` decía "Bitácora de sincronización" mientras el menú pasaba a
decir otra cosa: un menú que nombra una cosa y lleva a una página que se llama distinto es la misma
clase de contradicción que este cambio viene a cerrar, sólo que entre dos superficies en vez de
entre el texto y los datos.

> **Por qué este párrafo existe.** El verificador del título se implementó desde una adenda de
> `tasks.md` y **ningún requirement lo respaldaba**: al archivar habría quedado un test sin contrato,
> que es el inverso exacto del MUST colgado que este repo documenta cinco veces. Lo levantó `apply`
> y lo absorbe acá el orquestador, antes de archivar.

- **GIVEN** el menú de usuario y la pantalla de sincronización
- **WHEN** se compara el rótulo de la entrada con el `<h1>` de su destino
- **THEN** los dos dicen "Sincronización de documentos"
- **AND** no queda ninguna superficie visible rotulada "Bitácora de sincronización"
- _Verificación vitest:_ `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user`
  — **EXISTENTE, se modifica**: el mismo test cubre las dos superficies a propósito, para que no
  puedan volver a divergir sin ponerse rojo. Mutación que lo mata: revertir el `<h1>` al rótulo
  viejo dejando el menú como está.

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
- **THEN** existe un `menuitem` "Sincronización de documentos" apuntando a `/drive-sync-log`
- **AND** no queda ningún `menuitem` rotulado "Bitácora de sincronización"
- _Verificación vitest:_ `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user` — **EXISTENTE, se modifica**
  (hoy busca el rótulo viejo por regex **y** assertea `items.slice(0, 2) === ["/sources",
  "/drive-sync-log"]`; las dos mitades quedan falsas con este cambio y MUST actualizarse en el mismo
  commit — dejar la aserción de orden vieja es un test colgado que además contradice el requirement
  de orden de abajo)

#### Scenario: navegar desde el menú cierra el menú

- **GIVEN** el menú de usuario abierto
- **WHEN** se hace click en "Sincronización de documentos"
- **THEN** el menú queda cerrado
- _Verificación vitest:_ `test_user_menu_closes_when_navigating_to_the_drive_sync_log` — **EXISTENTE, se modifica**
  (mata al mutante que borra el `onClick`; sin él el menú sigue abierto. Sólo cambia el rótulo que
  busca)

## ADDED Requirements

### Requirement: el-orden-de-las-entradas-del-menu-de-usuario-es-normativo

Las entradas de navegación del menú de usuario MUST aparecer **exactamente en este orden**, de
arriba a abajo:

| # | Entrada | Ruta | Gate |
|---|---|---|---|
| 1 | Áreas | `/areas` | `crear_editar_eliminar_areas` OR `crear_editar_subareas` OR `vincular_carpetas_drive` |
| 2 | Usuarios | `/users` | `crear_editar_desactivar_usuarios` |
| 3 | Roles y permisos | `/roles-permissions` | `configurar_roles_y_permisos` |
| 4 | Gestión de fuentes | `/sources` | **sin gate** |
| 5 | Sincronización de documentos | `/drive-sync-log` | **sin gate** |

El orden MUST ser **estable ante los gates**: un sujeto que no ve una entrada gateada MUST ver las
restantes en el mismo orden relativo. O sea, el orden es una propiedad de la lista, no del subconjunto
que le tocó a un rol.

**Los gates NO cambian con este requirement.** Que las dos entradas sin gate hayan pasado del
principio al final es una decisión de producto sobre jerarquía visual y **MUST NOT** leerse como un
cambio de alcance: quién ve qué sigue exactamente como lo norma `user-menu-navigation-surface`.

Cada entrada MUST conservar su `onClick` que cierra el menú. Reordenar es mover bloques, y el modo de
falla de ese movimiento es perder un handler en el camino: `(app)` es un grupo de rutas compartido,
la transición no remonta el menú, y un `open === true` sobreviviente deja el dropdown tapando la
pantalla destino.

#### Scenario: un administrador con todos los permisos ve las cinco entradas en orden

- **GIVEN** un administrador con los cinco permisos de administración
- **WHEN** abre el menú de usuario
- **THEN** los `menuitem` de navegación aparecen en el orden `/areas`, `/users`, `/roles-permissions`,
  `/sources`, `/drive-sync-log`
- _Verificación vitest:_ `test_user_menu_entries_follow_the_declared_order` — **a crear**
  (assertea la lista **completa** de `href` en orden: una aserción de pertenencia pasaría con
  cualquier permutación, que es justo el defecto que este requirement previene)

#### Scenario: un usuario sin permisos ve las dos entradas sin gate en el mismo orden relativo

- **GIVEN** un usuario autenticado sin ningún permiso de administración
- **WHEN** abre el menú de usuario
- **THEN** los `menuitem` de navegación son exactamente `/sources` y `/drive-sync-log`, en ese orden
- _Verificación vitest:_ `test_user_menu_order_is_stable_when_gated_entries_are_hidden` — **a crear**

#### Scenario: todas las entradas siguen cerrando el menú al navegar

- **GIVEN** el menú abierto, para un sujeto que ve las cinco entradas
- **WHEN** se hace click en cada una de ellas
- **THEN** en los cinco casos el menú queda cerrado
- _Verificación vitest:_ `test_every_user_menu_entry_closes_the_menu_on_navigation` — **a crear**
  (`it.each` sobre las cinco entradas; mata al mutante que pierde un `onClick` al mover el bloque,
  que es el modo de falla propio de un reordenamiento y que los dos tests puntuales existentes
  —fuentes y bitácora— no cubren para las tres gateadas)

---

### Requirement: la-barra-de-scroll-del-area-de-contenido-queda-junto-al-contenido

La barra de scroll vertical del área de contenido MUST quedar **adyacente al borde derecho del
contenido**, no separada de él por un segundo gutter.

**El modelo de scroll MUST NOT cambiar.** El shell sigue siendo dueño del alto y el `<main>` del
shell sigue siendo **el único scroller**; la barra lateral y el encabezado siguen fijos. En
particular **MUST NOT** introducirse `min-h-screen`, `h-screen` ni ninguna unidad derivada de `100vh`
en una pantalla bajo `app/(app)/`, y el guard `no-viewport-height-in-app-shell-pages` MUST seguir
verde. Esto es una corrección de **gutters**, no del modelo de scroll, y así lo decidió el usuario.

La causa MUST corregirse donde está: el gutter lateral del área de contenido **MUST declararse
exactamente una vez**. Hoy se declara **dos**: 24px en el contenedor del shell —lo que ya norma
`navbar-topbar-presentation`— y otros 32px en el `<main>` de cada página. El resultado es que el
contenido termina a 56px del borde mientras la barra queda a 24px, o sea la barra se lee como parte
de la ventana y no del contenido.

> **Y la duplicación ya contradecía el requirement vigente**, no sólo la estética:
> `navbar-topbar-presentation` fija el gutter lateral del área de contenido en **24px**, y siete
> páginas bajo `app/(app)/` declaran además su propio `p-8`. Cuál de los dos gutters se conserva es
> decisión de diseño; lo normativo acá es que quede **uno**.

La corrección MUST aplicarse a **todas** las páginas del shell, no sólo a la bitácora: dejar una
página con un gutter distinto de sus hermanas cambia un defecto uniforme por uno intermitente, que
es más caro de diagnosticar.

#### Scenario: ninguna página del shell declara su propio gutter lateral

- **GIVEN** las páginas bajo `apps/frontend/app/(app)/`
- **WHEN** corre el guard de gutters del área de contenido
- **THEN** ninguna declara padding horizontal propio en su elemento raíz
- _Verificación vitest:_ `test_no_app_shell_page_declares_its_own_horizontal_gutter` — **a crear**
  (guard textual, hermano de `no-viewport-height-in-app-shell-pages`. MUST llevar una aserción
  **anti-vacuidad** —que el escáner encuentra el caso positivo si se le inyecta uno— siguiendo la
  misma regla que el parser del contrato de códigos: un guard que no reconoce nada pasa siempre)

#### Scenario: el guard de altura de viewport sigue verde

- **GIVEN** las páginas del shell después del cambio
- **WHEN** corre el guard de altura de viewport
- **THEN** pasa
- _Verificación vitest:_ `test_no_app_shell_page_declares_its_own_viewport_height`
  (`no-viewport-height-in-app-shell-pages.test.ts`) — **EXISTENTE**
  (control anti-regresión: la tentación al tocar gutters es "arreglar" el alto de paso)

#### Scenario: la geometría resultante se verifica por inspección de diff

- **GIVEN** que `jsdom` no calcula layout real —sin motor de caja, así que la posición de una barra
  de scroll no es asertable—
- **WHEN** se revisa el diff del layout del shell y de las páginas tocadas
- **THEN** se confirma que el gutter lateral queda declarado en un solo lugar y que el scroller no
  cambió
- _Verificación:_ **inspección de diff**, mismo instrumento y mismo motivo que el scenario de
  geometría de `navbar-topbar-presentation` — no se fabrica un test que sólo repetiría el nombre de
  una clase
