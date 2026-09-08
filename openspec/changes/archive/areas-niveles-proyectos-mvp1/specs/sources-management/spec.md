# Delta: sources-management

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`.
> Dos requirements nombran los valores del enum en su **texto normativo**, no solo en fixtures:
> `rbac-viewer-no-ve-el-form` (`:568-581`: *"Los roles con permiso WRITE son: `org_admin`,
> `project_manager`, `analyst`, `qa`. El rol `viewer` MUST NOT tener permiso WRITE"*) y
> `delete-affordance-gated-by-delete-tier` (`:679`: *"visible only when `useCan("DELETE", …)` is
> true (`org_admin`/`project_manager`)"*).
> **Secciones NO normativas:** `Destino de cada test citado`.

## RENAMED Requirements

### Requirement: rbac-viewer-no-ve-el-form → alta-de-fuente-gateada-por-permiso-nombrado

(Reason: el nombre del requirement contiene el valor del enum que se retira, y su regla deja de ser
"el rol `viewer` no ve el form" para pasar a ser "sin el permiso nombrado, el form no está".)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. La
entrada `7 | rbac-viewer-no-ve-el-form` de la tabla de trazabilidad de `:71` MUST actualizarse al
nombre nuevo, o queda como referencia colgada.)

---

## MODIFIED Requirements

### Requirement: alta-de-fuente-gateada-por-permiso-nombrado

El formulario de alta de fuente MUST estar **ausente del DOM** cuando el usuario no tiene el
permiso nombrado que habilita gestionar fuentes propias. MUST NOT bastar con deshabilitarlo ni
ocultarlo por CSS: el requerimiento exige que la acción *"no esté disponible en la UI"* (§3, gating
transversal). El botón de submit MUST NOT ser accesible aunque se altere el DOM manualmente —
defensa adicional: el backend retorna 403 si se intenta el POST sin el permiso.

La visibilidad MUST determinarse consultando el permiso nombrado ya resuelto por el backend
(`use-can-consulta-permisos-nombrados-resueltos-por-el-backend`, `frontend-auth`). MUST NOT
derivarse de un rol, de un Nivel ni de ninguna tabla local de permisos.
(Previously: se gateaba con `useCan('WRITE')` y el texto enumeraba qué valores del enum tenían
WRITE — `org_admin`, `project_manager`, `analyst`, `qa` — y cuál no — `viewer`.)

> **Supuesto explícito**: el permiso que gatea el alta es `gestionar_fuentes_propias`, el 5º de los
> permisos de plataforma (§3, agregado por §6.2 contradicción 2). Es el único de los 5 que habla de
> fuentes. `sdd-design` puede corregirlo; lo normativo es que **haya** un permiso nombrado y que su
> ausencia deje el form fuera del DOM.

#### Scenario: sin el permiso, el formulario no está en el DOM

- **GIVEN** un usuario cuyo permiso de gestionar fuentes propias está en `false`
- **WHEN** se renderiza la página de sources
- **THEN** el form y el botón de submit NO están presentes en el DOM
- **AND** no están meramente deshabilitados ni ocultos por CSS
- _Verificación vitest:_ `test_source_form_absent_without_permission` — test EXISTENTE, renombrado (antes `test_viewer_cannot_see_create_source_form`). No hizo falta reescribir el cuerpo: el componente productivo ya gatea con `useCan("gestionar_fuentes_propias")` (`components/organisms/CreateSourceForm.tsx:272`), y el mock de `useCan` es genérico — solo el nombre y los comentarios nombraban roles retirados

#### Scenario: con el permiso, el formulario se renderiza

- **GIVEN** un usuario con ese permiso en `true`
- **WHEN** se renderiza la página de sources
- **THEN** el form de alta está presente y su submit es accesible
- _Verificación vitest:_ `test_source_form_present_with_permission` — **contradicción con el brief**: no era "a crear". Ya existía como `test_analyst_can_see_create_source_form`, verificando exactamente esta propiedad (permiso=true ⇒ botón presente); se renombró en vez de duplicarlo

#### Scenario: E2E — sin el permiso no hay botón de alta

- **GIVEN** un usuario autenticado contra el mock OIDC cuyo Nivel no tiene el permiso
- **WHEN** navega a `/sources`
- **THEN** la página carga
- **AND** NO existe un botón o formulario para crear una nueva fuente
- _Verificación playwright:_ **SUSPENDIDA (lote 7). El requirement NO se cumple en el camino
  vivo, y esto es un hallazgo de producción, no una cita rota.** Auditando por qué el E2E era
  vacuo apareció lo de fondo: cuando PR6 cambió el punto de entrada de `CreateSourceModal` a
  `NewAreaSourceModal`, **el gate quedó debajo del componente que se dejó de montar**.
  `CreateSourceForm.tsx:272` sigue llamando `useCan("gestionar_fuentes_propias")` —por eso sus
  tests unitarios están verdes— pero ese componente **no tiene punto de entrada de producción**.
  El control vivo es el botón "+ Nueva fuente" de `SourcesFilterBar.tsx:124`, y se renderiza
  **incondicionalmente**: ni la página, ni la barra de filtros, ni `NewAreaSourceModal` consultan
  `useCan`. O sea que este requirement hoy lo satisface **únicamente código muerto**.
  **No es un agujero de seguridad**: el backend exige el mismo permiso nombrado en `POST /sources`
  (`api/routers/sources.py:142` y `:634`), así que un usuario sin él recibe 403. Pero el cuerpo
  normativo de arriba llama a ese 403 *"defensa adicional"* — el gate de UI es el contrato
  primario. El síntoma vivido es que el usuario ve el botón, llena el formulario y recién ahí se
  come el 403. **Diferido por decisión del usuario (2026-09-07)**: implementar el gate es un
  cambio de permisos, que este repo clasifica como carril Grande con 4R completo sin importar el
  tamaño del diff, y el módulo de ingesta de Google Drive va a tocar este mismo flujo de alta.
  Registrado en `tasks.md`. El E2E queda en `test.fixme` con la cadena completa escrita.
- _Nota del lote 6 (por qué no se renombró):_ **paro-y-reporto, no renombrado**. El nombre citado no existe; el test real es `viewer_accede_sources_page_pero_no_ve_form` (`tests/e2e/viewer-flow.spec.ts`). No lo renombré: `tests/e2e/helpers/auth.ts` (comentario en `buildMockJwt`) ya deja documentado que este helper sigue mockeando el JWT por **rol** (`role: "viewer"`) y que el `GET /me` que resuelve permisos nombrados NO está mockeado para el E2E — es deuda pre-existente, no de este lote. Renombrarlo a `test_user_without_permission_cannot_see_create_source_button` prometería por nombre una verificación por permiso que el mecanismo debajo no hace. Además, el E2E no corrió en este ciclo (sin Playwright/servidor levantado), así que cualquier cambio acá quedaría **verificado por nombre y no por ejecución** — no se lo declara como evidencia ejecutada

---

### Requirement: delete-affordance-gated-by-delete-tier

El componente que RENDERIZA las filas de fuentes MUST aceptar un prop opcional
`onRequestDelete?: (sourceId) => void`; el control de borrado MUST renderizarse solo cuando ese
prop se provee, y en su ausencia el componente queda exactamente como antes (sin control de
borrado).

`SourcesPanel` MUST poseer el flujo de borrado: la consulta del permiso, el estado open/close de
`DeleteConfirmDialog` y la mutación `useDeleteSource`. El control de borrado MUST ser visible solo
cuando el permiso de borrado está concedido y MUST permanecer **ausente** —no meramente
deshabilitado— para todo usuario que no lo tenga.
(Previously: el gate era `useCan("DELETE", projectId)` y el texto nombraba `org_admin`/
`project_manager` como los únicos con DELETE, y `analyst`/`qa` como poseedores de `Action.WRITE`
pero no de `Action.DELETE`.)

> **Nota conservada del archivo original, sigue vigente:** este requirement nombraba `SourceList`,
> que era el componente de fila cuando se escribió. Hoy la página renderiza `SourceTableRow` dentro
> de `SourcesTable`, con el MISMO contrato de prop. `SourceList` sigue existiendo y cumpliendo el
> contrato, pero ya no tiene call site de producción. Se conserva porque este requirement y
> `source-list-keyed-by-source-id` lo nombran normativamente; retirarlo de verdad exige su propio
> delta de spec, no un barrido de código muerto.

> **Supuesto explícito, y el más frágil de este delta**: **ningún** permiso del requerimiento
> autoriza borrar una fuente ajena — ver `Hueco abierto` en el delta de `rbac-authorization`. Hasta
> que exista requirement, este spec asume que el borrado queda restringido al sujeto Admin bajo un
> permiso de administración nombrado, y que un sujeto Área+Nivel NO puede recibirlo. La elección es
> deliberadamente restrictiva: abrirla después es barato, cerrarla después es una fuga.

#### Scenario: el gate de borrado pregunta por el SUJETO Admin, no por un permiso nombrado

Este escenario existe porque el "Supuesto explícito" de arriba —el borrado queda restringido al
sujeto Admin y un sujeto Área+Nivel NO puede recibirlo— no tenía ningún escenario que lo aseverara,
y su test sí existía y no lo citaba ningún requirement.

- **GIVEN** `SourcesPanel` renderizando su lista de fuentes
- **WHEN** se resuelve la afordancia de borrado
- **THEN** se consulta el sujeto Admin (`useIsAdminSubject`) y se lo invoca **sin argumentos**
- **AND** NO se consulta ningún `permission_key`: ninguno de los 11 del requerimiento autoriza
  borrar una fuente ajena, así que pedir uno devolvería `false` para siempre y escondería el control
  sin que ningún test se pusiera rojo
- _Verificación vitest:_ `test_the_delete_gate_asks_for_the_admin_subject_not_a_permission`
  (`apps/frontend/tests/unit/SourcesPanel.test.tsx:359`) — test EXISTENTE. Asevera `toHaveBeenCalledWith()` sin argumentos, que es la forma que
  discrimina: un `mockReturnValue` ignora los argumentos y seguiría verde si el gate cambiara de
  sujeto

#### Scenario: sin el permiso de borrado no hay afordancia de borrado

- **GIVEN** la consulta del permiso de borrado mockeada a `false`
- **WHEN** `SourcesPanel` renderiza su lista de fuentes
- **THEN** no hay botón de borrado ni disparador de diálogo en el DOM
- _Verificación vitest:_ **contradicción con el brief** — el nombre citado (`analyst, qa, and viewer see no delete affordance`) no existe en el código, ni como string ni con esa forma. El commit `d5a4af5` ya había migrado `SourcesPanel.test.tsx` a permiso nombrado ANTES de este delta, dejando `test_no_delete_controls_in_success_state`, que comparte exactamente esta propiedad (permiso de borrado mockeado a `false` ⇒ sin botón de borrado). Puente en vez de renombre: este archivo usa la convención `test_snake_case`, no oraciones en inglés natural, así que forzar el nombre pedido rompería la convención local sin motivo

#### Scenario: con el permiso, la afordancia aparece y el borrado se confirma

- **GIVEN** la consulta del permiso de borrado mockeada a `true`
- **WHEN** el usuario hace click en borrar en una fila y confirma en `DeleteConfirmDialog`
- **THEN** `useDeleteSource` se llama con el id de esa fila
- _Verificación vitest:_ **contradicción con el brief** — mismo caso que el escenario anterior: el nombre citado no existe. Comparte propiedad con `test_delete_controls_visible_and_confirm_calls_useDeleteSource_with_row_id` (`SourcesPanel.test.tsx`), ya migrado a permiso nombrado por `d5a4af5`

#### Scenario: un error de borrado mantiene el diálogo abierto con copy específico

- **GIVEN** `useDeleteSource` mockeado para fallar
- **WHEN** el usuario confirma un borrado
- **THEN** el diálogo sigue abierto y muestra el mensaje de error, aseverado como **cadena** y no sólo por presencia (la presencia sola pasaría también con el copy genérico)
- _Verificación vitest:_ `test_delete_error_keeps_dialog_open_with_distinct_409_copy` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:257`) y `test_delete_error_without_http_status_still_shows_generic_message` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:294`) — tests EXISTENTES
- _Alcance, acotado a propósito:_ el THEN decía antes "...y la query de la lista de fuentes **no se invalida**". Ninguno de los dos tests asevera eso: `useDeleteSource` está mockeado, así que la invalidación —y su ausencia— viven dentro del hook. **La NO-invalidación tampoco está cubierta a este nivel.** Prometerla era la misma clase de defecto que el escenario de éxito de abajo

#### Scenario: un borrado exitoso cierra el diálogo

- **GIVEN** `useDeleteSource` mockeado para tener éxito
- **WHEN** el usuario confirma un borrado
- **THEN** `DeleteConfirmDialog` deja de estar en el DOM
- _Verificación vitest:_ `test_delete_success_closes_dialog` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:445`) — test EXISTENTE
- _Alcance, acotado a propósito:_ el THEN decía antes "la query de la lista **se invalida** y la fila desaparece", y el test no verifica ninguna de las dos cosas: `useDeleteSource` está **mockeado**, así que la invalidación de query vive dentro del hook y no se ejercita a este nivel, y la fila no se re-renderiza porque los datos de la lista también son un mock. **La invalidación de query NO está cubierta en este nivel** y se declara acá en vez de inventarle cobertura. Su escenario negativo tiene el mismo agujero, y por eso se acotó igual

---

## ADDED Requirements

### Requirement: alta-por-conector-retenida-sin-punto-de-entrada

**Decisión de producto (2026-09-07)**: el botón "+ Nueva fuente" de `/sources` MUST abrir
`NewAreaSourceModal` (alta por Área + Tipo de carpeta, el flujo V2). El flujo de alta por
conector (`CreateSourceModal`/`CreateSourceForm`, con `SourceConfigFields` y
`SourceTypeSelector` seleccionando entre los 5 valores de `SourceType`) MUST permanecer en el
código — no se borra ningún archivo, tipo ni componente — pero durante este ciclo MUST NOT tener
ningún punto de entrada montado en ninguna pantalla de producción. La razón es que la integración
con Google Drive y la vinculación de carpetas para automatizar la ingesta de fuentes se resuelven
en un módulo aparte, todavía no diseñado; el flujo por conector vuelve a ser alcanzable cuando ese
módulo aterrice y decida cómo se dispara.

Los siguientes nueve requirements de esta misma capability siguen siendo **verdaderos sobre el
componente que describen** — nada de su contrato cambió — pero ninguno de ellos hoy tiene un
call site de producción que los ejercite fuera de sus propios tests:

- `source-type-selector-renderiza-cinco-tipos`
- `source-config-fields-condicionales-por-tipo`
- `create-source-form-validacion-cliente-espeja-discriminador`
- `duplicate-name-dialog-molecule-pura-controlada`
- `precheck-cliente-no-autoritativo-via-cache-de-usesources`
- `use-create-source-mutation-http`
- `alta-de-fuente-gateada-por-permiso-nombrado` (RENAMED de `rbac-viewer-no-ve-el-form` en este
  mismo delta — ver nota debajo)
- `create-source-form-populates-derived-fields-from-file`
- `create-source-form-clean-state-across-submits`

MUST NOT borrarse ninguno de los nueve, ni sus tests, mientras este requirement esté vigente:
retirarlos exigiría su propio delta que declare la capability (o la parte de ella) como REMOVED,
no un barrido de código muerto oportunista.

> **`alta-de-fuente-gateada-por-permiso-nombrado` se cumple por accidente mientras este
> requirement esté vigente.** Ese requirement exige que el formulario de alta por conector esté
> ausente del DOM para quien no tenga el permiso nombrado — y hoy está ausente del DOM para
> **cualquier** usuario, tenga o no el permiso, porque ninguna pantalla lo monta. El gate por
> permiso sigue implementado y sus tests unitarios (que renderizan el componente directamente,
> no la página) lo siguen verificando de forma aislada, pero la propiedad end-to-end que ese
> requirement describe ("sin el permiso, el usuario no ve el botón/form en la pantalla real") no
> tiene hoy ningún escenario de página que la ejercite, porque no hay botón en ninguna pantalla
> real que abra ese formulario. Esto deja de ser cierto en cuanto el módulo futuro monte un punto
> de entrada.

#### Scenario: el botón "+ Nueva fuente" abre el modal V2, no el flujo por conector

- **GIVEN** la página `/sources` renderizada con permiso de alta concedido
- **WHEN** el usuario hace click en "Nueva fuente"
- **THEN** se abre `NewAreaSourceModal` (selects de Área y Tipo de carpeta, dropzone de `.csv`)
- **AND** NO se abre `CreateSourceModal` ni se renderiza `SourceTypeSelector`
- _Verificación vitest:_ `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal`

#### Scenario: el flujo por conector sigue existiendo y sigue siendo importable

- **GIVEN** el código fuente de `apps/frontend/components/organisms/`
- **WHEN** se listan los archivos
- **THEN** `CreateSourceModal.tsx`, `CreateSourceForm.tsx`, `SourceConfigFields.tsx` y
  `SourceTypeSelector.tsx` siguen presentes, y ninguno fue borrado
- **AND** ninguna página de `app/(app)/**` los importa
- _Verificación:_ grep manual de `import.*CreateSourceModal` sobre `app/(app)/`, cero resultados
  de producción (solo el propio archivo del componente y sus tests)

---

## Destino de cada test citado (NO normativo)

| Test citado | Línea | Destino |
|---|---|---|
| `test_viewer_cannot_see_create_source_form` | `:588` | **Reescrito y renombrado** a `test_source_form_absent_without_permission` |
| `test_viewer_cannot_see_create_source_button` (playwright) | `:603` | **NO se renombró.** El cuerpo de este delta lo dice y esta fila lo contradecía: `test_user_without_permission_cannot_see_create_source_button` **no existe en el código**. El test real sigue siendo `viewer_accede_sources_page_pero_no_ve_form` (`tests/e2e/viewer-flow.spec.ts:31`), que gatea por **rol** mockeado y no por permiso nombrado; renombrarlo prometería por nombre una verificación que el mecanismo debajo no hace |
| Escenario `analyst, qa, and viewer see no delete affordance` | `:681` | **Puente, NO renombrado** — el cuerpo argumenta contra el renombre. El nombre citado no existe; la propiedad la cubre `test_no_delete_controls_in_success_state` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:202`), ya migrado a permiso nombrado por `d5a4af5`. Este archivo usa `test_snake_case`, no oraciones en inglés natural |
| Escenario `project_manager or org_admin sees the delete affordance…` | `:687` | **Puente, NO renombrado** — mismo caso que la fila anterior. La propiedad la cubre `test_delete_controls_visible_and_confirm_calls_useDeleteSource_with_row_id` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:220`) |
| Entrada `7 | rbac-viewer-no-ve-el-form` de la tabla de trazabilidad | `:71` | **Actualizar** al nombre nuevo del requirement |
| Mención de `viewer` en la fila `Trazabilidad proposal` | `:97` | **Actualizar**: AD-B6-4 sigue vigente como decisión ("RBAC doble defensa"), cambia el ejemplo |
| Menciones en la `Nota de testing` | `:143-144` | **Actualizar**: el mock deja de ser `useCan('WRITE')` a `false` y pasa a ser el permiso nombrado en `false` |
