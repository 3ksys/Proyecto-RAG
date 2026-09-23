# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`.

- **ADDED** `la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`: la capa de ruta del frontend.
- **MODIFIED** `alta-de-fuente-gateada-por-permiso-nombrado`: el alta pasa del permiso de
  plataforma `gestionar_fuentes_propias` al **sujeto Admin**. Se copia entero.

**El slug `alta-de-fuente-gateada-por-permiso-nombrado` NO se renombra**, aunque ya no describe un
permiso nombrado: está citado desde `sources-management/spec.md:50,76,151,1341,1350` y desde
`apps/frontend/tests/e2e/viewer-flow.spec.ts:63`. Renombrar acá fabricaría esas referencias
colgadas. Queda como deuda declarada, igual que `delete-source-action-delete-tier`.

## ADDED Requirements

### Requirement: la-pantalla-de-gestion-de-fuentes-es-solo-del-admin

La ruta `/sources` MUST mostrar su contenido **únicamente al sujeto Admin**. Es la capa de ruta de
la decisión del usuario; las otras dos son la entrada de menú
(`frontend-app-shell §user-menu-navigation-surface`) y los endpoints
(`api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`). **Ocultar la
entrada no es autorizar**, y un Miembro llega igual por URL directa o por un marcador guardado.

Un sujeto que no es Admin y entra a `/sources` MUST ver, dentro del shell, un **mensaje de acceso
denegado** —el mismo tratamiento que ya dan las rutas de Roles y permisos a quien no tiene el
permiso—, y **MUST NOT** ver la tabla, el selector de colección ni el botón "Nueva fuente". La ruta
**MUST NOT** redirigir fuera del shell ni romperse.

La página **MUST NOT** emitir ninguna petición a la superficie de fuentes (listado, `/formats`,
subida) **mientras el sujeto no esté resuelto como Admin**: ni para un Miembro, ni durante la ventana
en que la identidad todavía no resolvió. Un 403 del servidor es la defensa, no el camino normal.

El criterio de "es Admin" MUST ser la forma del sujeto ya resuelta por el backend
(`useIsAdminSubject`, `lib/auth/useCan.ts:139`), y **MUST NOT** derivarse de un permiso nombrado.

**Precedencia sobre los scenarios existentes:** todo scenario vigente que renderiza la página
`/sources` —en esta capability y en `chat-query §las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`
(su control positivo `/sources` sigue pidiendo un proyecto)— se entiende ejecutado por el **sujeto
Admin**, y sus verificadores MUST renderizar con claims de sujeto Admin. Con claims de Miembro, esos
tests medirían el mensaje de acceso denegado en vez de su propio contrato.

**Qué pierde el usuario, dicho acá porque es deliberado:** un Miembro de área pierde ver sus
fuentes y subirlas. Sigue consultando en el chat según su alcance.

#### Scenario: un Miembro que entra por URL ve acceso denegado y la página no pide nada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos y colecciones en su alcance
- **WHEN** navega directo a `/sources`
- **THEN** ve el mensaje de acceso denegado, sin tabla, sin selector y sin "Nueva fuente"
- **AND** no se emite ninguna petición al listado de fuentes ni a `/formats`
- _Verificación vitest:_ `test_sources_page_denies_a_member_without_requesting_the_sources_surface` — **a crear**
  (con los 5 permisos: un gate por `gestionar_fuentes_propias` pasaría sin ellos)

#### Scenario: mientras la identidad no resolvió, la página no pide fuentes

- **GIVEN** la página montada con la identidad todavía sin resolver
- **WHEN** se renderiza
- **THEN** no se emite ninguna petición a la superficie de fuentes
- _Verificación vitest:_ `test_sources_page_requests_nothing_before_the_subject_resolves` — **a crear**

#### Scenario: el Admin ve todas las colecciones de su conjunto, vinculadas o no

- **GIVEN** el sujeto Admin con un conjunto resuelto que incluye una colección con carpeta de Drive
  vinculada y otra sin
- **WHEN** abre `/sources`
- **THEN** el selector ofrece las dos
- _Verificación vitest:_ `test_sources_selector_offers_collections_without_a_linked_drive_folder` —
  **EXISTENTE** (`sources-page.test.tsx`); MUST renderizar con claims de sujeto Admin. La UI ya
  cumple esta conducta; lo que el cambio agrega es que el Admin **tenga** todas las colecciones
  (`level-access-grants §el-completado-inserta-todo-grant-del-admin-faltante-de-forma-idempotente`)

## MODIFIED Requirements

### Requirement: alta-de-fuente-gateada-por-permiso-nombrado

El control de alta de fuente —el botón "+ Nueva fuente" de `/sources` y el formulario de alta por
conector— MUST estar **ausente del DOM** para todo sujeto que **no sea el Admin**, y **presente**
para el sujeto Admin. MUST NOT bastar con deshabilitarlo ni ocultarlo por CSS: el requerimiento
exige que la acción *"no esté disponible en la UI"* (§3, gating transversal). El botón de submit
MUST NOT ser accesible aunque se altere el DOM manualmente — defensa adicional: el backend retorna
403 a todo sujeto que no sea el Admin.

**El Admin es el único que puede subir documentos a mano.** La visibilidad MUST determinarse por la
**forma del sujeto** ya resuelta por el backend (`useIsAdminSubject`), y **MUST NOT** depender de
`gestionar_fuentes_propias` ni de ningún otro permiso de plataforma: el Admin nunca los ejerce
(`access_resolution.py:295-296`), así que un gate por esa clave deja el alta **inalcanzable para
todos**. Qué pasa con la clave en el catálogo lo decide `design`; los dos mecanismos cumplen este
requirement.
(Previously: la visibilidad se determinaba con `useCan("gestionar_fuentes_propias")`
—`app/(app)/sources/page.tsx:110` y `components/organisms/CreateSourceForm.tsx:272`—, y el
*"supuesto explícito"* fijaba que el permiso que gatea el alta era esa clave. Antes, `useCan('WRITE')`.)

#### Scenario: un sujeto que no es Admin no tiene el control de alta en el DOM

- **GIVEN** un sujeto Área+Nivel con `gestionar_fuentes_propias` concedido
- **WHEN** se renderiza el formulario de alta por conector (`CreateSourceForm`)
- **THEN** el form y el botón de submit NO están presentes en el DOM
- **AND** no están meramente deshabilitados ni ocultos por CSS
- _Verificación vitest:_ `test_source_form_absent_without_permission` — **EXISTENTE, cambia de
  conducta**: MUST declarar un sujeto Miembro **con** la clave concedida y afirmar la ausencia; con
  la clave en `false` el test no distingue el gate nuevo del viejo
  (Previously: GIVEN *"un usuario cuyo permiso de gestionar fuentes propias está en `false`"*.)

#### Scenario: el Admin tiene el control de alta

- **GIVEN** el sujeto Admin, que no tiene `gestionar_fuentes_propias`
- **WHEN** se renderiza la página de sources, y por separado el formulario de alta por conector
- **THEN** el botón "+ Nueva fuente" está presente en la página, y el form con su submit está
  presente en el componente
- _Verificación vitest:_ `test_sources_page_shows_nueva_fuente_to_the_admin_subject` — **a crear**
  (`sources-page.test.tsx`; es el caso que hoy deja el botón fuera del DOM)
- _Y verificación vitest:_ `test_source_form_present_with_permission` (`CreateSourceForm.test.tsx`) —
  **EXISTENTE, cambia de conducta**: MUST renderizar como sujeto Admin **sin** la clave
- _Y verificación vitest:_ `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal` —
  **EXISTENTE**; MUST renderizar como sujeto Admin

#### Scenario: E2E — un Miembro no llega al alta

- **GIVEN** un usuario autenticado contra el mock OIDC que no es el sujeto Admin
- **WHEN** navega a `/sources`
- **THEN** ve el mensaje de acceso denegado
- **AND** NO existe un botón o formulario para crear una nueva fuente
- _Verificación playwright:_ `viewer_en_sources_ve_acceso_denegado_sin_alta` —
  **reemplaza** a `viewer_accede_sources_page_pero_no_ve_form` (`tests/e2e/viewer-flow.spec.ts:69`),
  cuyo nombre y cuerpo afirman que el viewer *accede* a la página; ver `frontend-e2e
  §rbac-viewer-no-ve-control-alta-source`
  (Previously: el scenario estaba **SUSPENDIDO** porque el gate vivía en un componente sin punto de
  entrada. Con la página gateada por sujeto, la cadena completa vuelve a ser verificable.)
