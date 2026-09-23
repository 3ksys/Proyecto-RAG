# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`.

- **ADDED** `la-pantalla-de-sincronizacion-es-solo-del-admin`: la capa de ruta del frontend.

**El filtro de "sólo colecciones vinculadas" NO cambia**
(`en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada`). Lo que cambia es que
el Admin **tiene** las colecciones: con los grants completados, una carpeta vinculada por la UI deja
de quedar fuera y la pantalla deja de afirmar *"ninguna de tus colecciones tiene una carpeta de Drive
vinculada"* cuando es falso.

> **Prosa que queda desactualizada y no se toca acá:**
> `retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro` (`:340-341`) describe que el endpoint
> publica `message` *"a cualquier llamante que tenga la colección en su set resuelto: sin permiso
> nombrado y sin rol de administrador"*. Es la **justificación** de un MUST que sigue vigente
> —clasificar en vez de publicar el cuerpo de Google—, no un MUST sobre el alcance, así que no queda
> colgado; pero al archivar esa frase MUST decir "al sujeto Admin". El requirement tiene doce
> scenarios y copiarlo entero por una frase de contexto no se justifica en este delta.

## ADDED Requirements

### Requirement: la-pantalla-de-sincronizacion-es-solo-del-admin

La ruta `/drive-sync-log` MUST mostrar su contenido **únicamente al sujeto Admin**, con el mismo
tratamiento que `/sources` (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`):
un sujeto que no es Admin MUST ver, dentro del shell, el mensaje de acceso denegado, y **MUST NOT**
ver la tabla, el selector ni el control de refresco. La ruta **MUST NOT** redirigir fuera del shell.

La página **MUST NOT** pedir la bitácora —ni por la consulta inicial, ni por polling, ni por el botón
"Actualizar"— **mientras el sujeto no esté resuelto como Admin**. Esto suma a
`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`, no la reemplaza: allí la guarda
es "hay colección"; acá es "es Admin", y las dos MUST cumplirse.

El criterio de "es Admin" MUST ser la forma del sujeto ya resuelta por el backend
(`useIsAdminSubject`), y **MUST NOT** derivarse de un permiso nombrado.

**Precedencia sobre los scenarios existentes:** todo scenario vigente de esta capability que
renderiza la pantalla se entiende ejecutado por el **sujeto Admin**, y sus verificadores
(`drive-sync-log-page.test.tsx`) MUST renderizar con claims de sujeto Admin.

#### Scenario: un Miembro que entra por URL ve acceso denegado y no se pide la bitácora

- **GIVEN** un sujeto Área+Nivel con colecciones vinculadas en su alcance
- **WHEN** navega directo a `/drive-sync-log` y pasa un intervalo de polling
- **THEN** ve el mensaje de acceso denegado, sin tabla ni selector
- **AND** no se emite ninguna petición a `drive-sync-events`
- _Verificación vitest:_ `test_drive_sync_log_denies_a_member_without_requesting_events` — **a crear**
  (con el intervalo de polling avanzado: sin él, un `refetchInterval` activo detrás del mensaje
  pasaría el test)

#### Scenario: el Admin ve su carpeta vinculada en el selector

- **GIVEN** el sujeto Admin con una colección con carpeta de Drive vinculada en su conjunto resuelto
- **WHEN** abre `/drive-sync-log`
- **THEN** el selector la ofrece, y la pantalla no afirma que ninguna colección tiene carpeta vinculada
- _Verificación vitest:_ `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder` —
  **EXISTENTE**; MUST renderizar como sujeto Admin
