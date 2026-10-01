# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`. Cambio: `hide-chat-collection-selector`.

El chat deja de ofrecer un selector de colección (`chat-query
§el-chat-no-ofrece-ningun-control-de-coleccion`) y `chat-query
§selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat` se retira. Este
requirement nombraba los dos: exigía que "las rutas de chat" siguieran ofreciendo el conjunto
completo y citaba el requirement retirado como el que se regresionaría. Queda sólo `/sources`.

El verificador cambia en el mismo sentido: `SHARED_SELECTOR_PAGES` en
`tests/unit/app/drive-sync-log-page.test.tsx` deja de listar las dos rutas de chat y
`CollectionSelector.tsx` (borrado), y su anclaje pasa de 5 a 2 archivos.

## MODIFIED Requirements

### Requirement: en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada

En la pantalla de bitácora, el selector **MUST** ofrecer **sólo** las colecciones que tienen carpeta
de Drive vinculada. Una colección sin carpeta **nunca** va a tener eventos, así que ofrecerla es
ofrecer un callejón sin salida indistinguible de una carpeta rota.

El criterio de "vinculada" **MUST** ser el mismo que usa el motor para decidir si una colección es
sincronizable —identidad de unidad **y** carpeta resueltas—, y **MUST NOT** inventarse uno propio en
el frontend: el "vinculado legacy" (texto de link sin identidad resuelta) que el motor excluye a
propósito tampoco MUST aparecer acá, porque produce la misma pantalla vacía que este requirement
existe para quitar. La señal MUST viajar desde el servidor; ver el delta de `api-endpoints`.

**Este filtro es exclusivo de la bitácora.** `/sources` **MUST** seguir ofreciendo el conjunto
resuelto completo: ahí una colección sin carpeta es una colección legítima a la que se le van a
cargar fuentes, y filtrarla sería una regresión de
`sources-management §seleccion-multiple-de-colecciones-en-fuentes`. Las rutas de chat ya no ofrecen
ninguna colección (`chat-query §el-chat-no-ofrece-ningun-control-de-coleccion`).
(Previously: *"`/sources` y las rutas de chat MUST seguir ofreciendo el conjunto resuelto completo
[...] una regresión de `selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`"*;
ese requirement y el selector del chat se retiraron en `hide-chat-collection-selector`.)

Dos bordes MUST estar cubiertos, porque los dos son alcanzables el primer día:

1. **Descarte con aviso.** Si la selección recordada es una lista con ids que ya no están entre las
   vinculadas, la pantalla MUST quitarlos de la petición —nunca los pide— y MUST mostrar un **aviso**
   (`role="status"`, no un error), sólo con `GET /collections` ya resuelto:
   - si el id sigue en el conjunto resuelto, el aviso MUST nombrarla: "{nombre} ya no tiene carpeta
     de Drive vinculada y se quitó de la selección";
   - si el id ya no está en el conjunto resuelto, el aviso MUST ser genérico ("Una colección que
     tenías elegida ya no está entre las tuyas y se quitó de la selección") y **MUST NOT** afirmar
     nada sobre su carpeta, porque no se sabe nada de ella.
   El aviso MUST seguir visible hasta que el usuario cambia la selección; al cambiarla, los ids
   descartados dejan de estar recordados. Si al descartar la selección queda vacía, rige el mensaje
   de selección vacía, nunca la tabla vacía ni "no hay eventos".
2. si **ninguna** colección del conjunto resuelto tiene carpeta vinculada, la pantalla MUST decirlo,
   y el selector MUST NOT quedar como un desplegable vacío sin explicación.
(Previously: el borde 1 era *"la colección activa del store **no** tiene carpeta vinculada —la eligió
en `/sources`—"*, y la pantalla lo explicaba con "esa colección no tiene carpeta vinculada" en lugar
de descartarla.)

#### Scenario: el selector de la bitácora esconde las colecciones sin carpeta

- **GIVEN** un conjunto resuelto con dos colecciones, una con carpeta vinculada y otra sin
- **WHEN** se abre el selector de la bitácora
- **THEN** ofrece exactamente la colección vinculada
- **AND** el mismo conjunto en `/sources` sigue ofreciendo las dos
- _Verificación vitest:_ `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder` — **EXISTENTE**, cambia al selector multi
  (la mitad de la bitácora, más el barrido que exige que el filtro no viva en el componente
  compartido)
- _Verificación vitest:_ `test_sources_selector_offers_collections_without_a_linked_drive_folder` y
  `test_sources_can_switch_to_a_collection_without_a_linked_drive_folder` — **EXISTENTES**, sin cambios
  (la mitad de `/sources`, por CONDUCTA: el barrido textual sólo exige que cuatro archivos no
  contengan cierta cadena, así que un filtrado equivalente escrito sin esa cadena literal lo pasa
  entero mientras `/sources` pierde colecciones legítimas)

#### Scenario: una colección recordada que perdió su carpeta se descarta con aviso

- **GIVEN** una selección recordada `[a, b]`, con `a` vinculada y `b` en el conjunto resuelto pero sin carpeta
- **WHEN** se renderiza la bitácora con `GET /collections` resuelto
- **THEN** la petición lleva sólo `a`, y un `status` dice que `{nombre de b}` ya no tiene carpeta vinculada y se quitó
- **AND** no hay ningún `alert`
- _Verificación vitest:_ `test_drive_sync_log_drops_a_remembered_collection_that_lost_its_folder_with_a_notice` — **EXISTENTE** (reemplaza a test_drive_sync_log_explains_an_active_collection_without_a_linked_folder, sin backticks a propósito: nombre RETIRADO con este bloque)

#### Scenario: una colección recordada que ya no es visible se descarta sin afirmar nada de ella

- **GIVEN** una selección recordada `[a, x]`, con `x` fuera del conjunto resuelto
- **WHEN** se renderiza la bitácora con `GET /collections` resuelto
- **THEN** la petición lleva sólo `a`, y el aviso es el genérico, sin mencionar carpeta ni vínculo
- _Verificación vitest:_ `test_drive_sync_log_drops_an_unknown_remembered_collection_with_a_generic_notice` — **EXISTENTE**

#### Scenario: el aviso no aparece mientras cargan las colecciones y dura hasta que el usuario elige

- **GIVEN** una selección recordada con un id descartable y `GET /collections` todavía pendiente
- **WHEN** la lista resuelve y, después, el usuario cambia la selección
- **THEN** antes de resolver no hay aviso; al resolver aparece; al cambiar la selección desaparece y el id descartado ya no está recordado
- _Verificación vitest:_ `test_drive_sync_log_drop_notice_waits_for_the_collections_and_stays_until_the_selection_changes` — **EXISTENTE**

#### Scenario: sin ninguna colección vinculada la pantalla lo dice

- **GIVEN** un conjunto resuelto donde ninguna colección tiene carpeta vinculada
- **WHEN** se renderiza la bitácora
- **THEN** muestra un mensaje que lo explica, y no un selector vacío
- _Verificación vitest:_ `test_drive_sync_log_states_that_no_collection_has_a_linked_folder` — **EXISTENTE**
