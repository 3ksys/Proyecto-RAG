# Delta for areas-folders-levels

Base: `openspec/specs/areas-folders-levels/spec.md`.

El requirement de la pantalla (`:268`) no nombra los ejes —remite al conjunto cerrado de
`api-endpoints`, así que sus textos por `code` siguen al conjunto sin tocar el requirement—, pero sí
fija qué dice la confirmación, y con el borrado de accesos la confirmación tiene que avisarlo.

- **MODIFIED** `el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo`: la confirmación avisa
  que se eliminan los accesos de sus Niveles y los de otras Áreas sobre ella. Se copia entero.

## MODIFIED Requirements

### Requirement: el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo

La pantalla de detalle de un Área MUST ofrecer "Eliminar área" en su encabezado **sólo** a quien
tiene `crear_editar_eliminar_areas`. Activarlo MUST abrir una confirmación que nombra el Área, dice
que el borrado es irreversible, que también se eliminan los accesos configurados de sus Niveles y los
accesos que Niveles de **otras** Áreas tenían sobre ella, y, si el Área tiene subáreas, que las que no
tienen usuarios se eliminan con ella. El aviso de los accesos va **siempre**, haya o no accesos: la
pantalla no los conoce sin pedirlos, y lo que avisa es configuración de otras Áreas que se pierde
(`api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`). Sin confirmar MUST NOT emitirse
ninguna petición.

(Previously: la confirmación no mencionaba los accesos, porque un Área con accesos configurados no
se podía borrar: respondía 409 `acceso_propio` o `acceso_cruzado`.)

- **Éxito** (204, o 404 porque ya no existe): la pantalla MUST reemplazar la entrada del historial
  por `/areas` —volver atrás no regresa a un Área borrada— y la lista MUST dejar de mostrarla. El
  detalle del Área borrada MUST NOT volver a pedirse al servidor mientras se navega.
- **Rechazo 409**: la confirmación MUST quedar abierta y mostrar, como alerta, el motivo que
  corresponde al `code` de la respuesta (un texto por cada valor del conjunto cerrado de
  `api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`); un `code` ausente o desconocido
  MUST mostrar el texto de `en_uso`. MUST NOT decir ni insinuar que algo se borró.
- **Tiempo agotado**: el resultado es desconocido; el texto MUST NOT afirmar que el borrado no
  ocurrió, y la información del Área MUST refrescarse.
- **Cualquier otro error**: un texto genérico de fallo.
- Si la respuesta llega cuando la pantalla ya no está montada, MUST NOT navegar.

#### Scenario: sin el permiso no hay botón

- **GIVEN** un usuario sin `crear_editar_eliminar_areas` que ve el detalle de un Área
- **WHEN** se renderiza el encabezado
- **THEN** no existe el control "Eliminar área"
- _Verificación vitest:_ `test_area_detail_hides_delete_without_the_permission` (`AreaDetail.test.tsx`)

#### Scenario: la confirmación avisa que se eliminan los accesos, propios y ajenos

- **GIVEN** la confirmación abierta
- **WHEN** se renderiza
- **THEN** el texto dice que se eliminan los accesos configurados de sus niveles y los que niveles de
  otras áreas tenían sobre esta área
- _Verificación vitest:_ `test_delete_area_dialog_warns_that_access_configuration_is_deleted_too`
  (`DeleteAreaDialog.test.tsx`)

#### Scenario: confirmar borra y reemplaza la ruta por la lista

- **GIVEN** un Área sin uso y un usuario con el permiso
- **WHEN** confirma la eliminación y el servidor responde 204
- **THEN** se llama `router.replace("/areas")` y se invalidan las Áreas, las colecciones y los permisos de administración
- **AND** el detalle del Área se marca obsoleto sin volver a pedirse
- _Verificación vitest:_ `test_delete_area_navigates_with_replace_and_invalidates_its_caches`;
  `test_use_delete_area_treats_404_as_already_deleted` (`useDeleteArea.test.ts`)

#### Scenario: cada code muestra su motivo y el diálogo queda abierto

- **GIVEN** la confirmación abierta
- **WHEN** el servidor responde 409 con `code` = cada valor del conjunto cerrado, y con uno desconocido
- **THEN** la alerta muestra el texto de ese `code` (el de `en_uso` para el desconocido) y el diálogo sigue abierto
- _Verificación vitest:_ `test_area_delete_error_message_has_one_text_per_code` (`areaDeleteErrors.test.ts`) y
  `test_delete_area_dialog_shows_the_reason_and_stays_open`

#### Scenario: una respuesta tardía no navega desde otra pantalla

- **GIVEN** una eliminación pendiente
- **WHEN** el detalle se desmonta y después el servidor responde 204
- **THEN** no se llama `router.replace`, y las cachés igual se invalidan
- _Verificación vitest:_ `test_delete_area_does_not_navigate_after_unmount`

#### Scenario: el tiempo agotado no afirma que no se borró

- **GIVEN** la confirmación abierta
- **WHEN** la petición agota su tiempo
- **THEN** el texto dice que no se pudo confirmar el resultado y las cachés del Área se invalidan
- _Verificación vitest:_ `test_use_delete_area_invalidates_on_timeout`
