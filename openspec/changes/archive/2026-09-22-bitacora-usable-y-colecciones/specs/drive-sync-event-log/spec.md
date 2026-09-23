# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`. Este delta **sólo agrega** requirements sobre la
pantalla. Ninguno de los siete requirements vigentes cambia: el vocabulario, la emisión, el
append-only, el eje cronológico, la retención, la forma de la tabla, la frescura y los guards
transversales siguen exactamente como están. Por eso va todo en `ADDED` — un bloque `MODIFIED`
parcial sobre `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo` perdería sus tres scenarios al
archivar.

Lo que este delta cierra es un defecto **verificado en dev**: una carpeta vinculada produjo 22
eventos correctos y la pantalla dijo que no había ninguno, porque no hay forma de elegir la
colección desde la bitácora.

## ADDED Requirements

### Requirement: la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna

La pantalla de bitácora MUST renderizar **su propio selector de colección**, reusando el componente
`CollectionSelector`. Compartir el `collectionStore` **MUST NOT** considerarse suficiente.

> **Esto corrige una lectura de D7 del ciclo anterior**, que decía *"ruta hermana con el selector de
> colección compartido"*. Se implementó compartiendo **el store** y no **el selector**, y son cosas
> distintas: `drive-sync-log/page.tsx` lee `useActiveCollectionId()` pero el único control que la
> escribe vive en `SourcesFilterBar`, dentro de `/sources`. Un usuario que entra directo a la
> bitácora —el estado inicial de **cualquier usuario nuevo**— no tiene forma de elegir nada y ve una
> pantalla permanentemente vacía.

**Sin colección elegida, la pantalla MUST decir que hay que elegir una, y MUST NOT afirmar que no
hay eventos.** "No hay eventos de sincronización para mostrar" es una afirmación sobre los datos, y
es **falsa** cuando lo que pasa es que no se pidió nada: medido en dev con 22 eventos escritos. Por
la misma razón, el encabezado **MUST NOT** renderizar un nombre de colección de relleno (hoy `—`)
cuando no hay colección: un guión donde va un nombre se lee como "esta colección no tiene nombre".

**Cambiar de colección MUST vaciar la pila de cursores**, por la misma razón de corrección —no sólo
de usabilidad— por la que ya la vacían el filtro de archivo, el tamaño de página y el bucket sin
colección: un cursor de keyset tomado sobre una secuencia apunta a una posición que en otra
secuencia no existe.

#### Scenario: sin colección activa la pantalla pide elegir una y no afirma que no hay eventos

- **GIVEN** la pantalla montada con el `collectionStore` sin colección activa
- **WHEN** se renderiza
- **THEN** muestra un mensaje que pide elegir una colección
- **AND** el texto "No hay eventos de sincronización para mostrar" **no** aparece
- **AND** no se renderiza ningún `—` en el lugar del nombre de la colección
- _Verificación vitest:_ `test_drive_sync_log_without_a_collection_asks_for_one_instead_of_claiming_there_are_no_events` — **a crear**
  (mata al mutante que devuelve el estado vacío genérico; el test **MUST** afirmar la ausencia del
  texto falso, no sólo la presencia del correcto, porque renderizar los dos también es el defecto)

#### Scenario: la pantalla ofrece un selector propio y elegir una colección trae sus eventos

- **GIVEN** la pantalla montada sin colección activa y un `GET /collections` con dos colecciones
- **WHEN** el usuario elige una en el selector de la propia pantalla
- **THEN** se pide la bitácora de **esa** colección
- _Verificación vitest:_ `test_drive_sync_log_renders_its_own_collection_selector_and_fetches_on_select` — **a crear**
  (mata al mutante que borra el selector y deja sólo la lectura del store: sin él no hay nada que
  clickear y el test no puede pasar)

#### Scenario: cambiar de colección vuelve a la primera página

- **GIVEN** la pantalla mostrando una página que no es la primera
- **WHEN** el usuario cambia de colección
- **THEN** la petición siguiente va **sin cursor**
- _Verificación vitest:_ `test_drive_sync_log_resets_the_cursor_stack_when_the_collection_changes` — **a crear**

---

### Requirement: ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion

El control de refresco **MUST NOT** disparar una petición cuando no hay colección activa, y el
`enabled` del hook **MUST NOT** considerarse la guarda.

> **Medido en el árbol, no razonado.** `useDriveSyncEvents` declara `enabled: !!args.collectionId`,
> así que la guarda existe; pero el botón hace `onClick={() => void query.refetch()}`, y un
> `refetch()` manual de TanStack Query **corre igual con `enabled` en falso**. El resultado
> observado en dev es `GET /collections/null/drive-sync-events` → 403 → "No se pudo leer la
> bitácora", o sea la pantalla mandando a buscar un problema de permisos que no existe.

La guarda MUST vivir **en el control**: el control MUST estar deshabilitado, o su handler MUST
retornar sin llamar al servidor, cuando no hay colección. Esto **MUST NOT** debilitar
`la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess`: con colección elegida, el
botón sigue siendo obligatorio y sigue refetcheando.

#### Scenario: sin colección, el botón Actualizar no llega al servidor

- **GIVEN** la pantalla montada sin colección activa y el cliente HTTP observado
- **WHEN** se intenta actualizar con el control de refresco
- **THEN** no se emite ninguna petición
- **AND** no aparece el mensaje de error de lectura de la bitácora
- _Verificación vitest:_ `test_drive_sync_log_refresh_never_requests_without_a_collection` — **a crear**
  (mata al mutante que restituye `onClick={() => void query.refetch()}` sin guarda; con la guarda
  puesta sólo en `enabled` el test queda **rojo**, que es exactamente la mutación que hay que matar)

#### Scenario: con colección, el botón sigue refrescando

- **GIVEN** la pantalla con una colección activa
- **WHEN** se hace click en "Actualizar"
- **THEN** se dispara una request nueva
- _Verificación vitest:_ `test_drive_sync_log_refresh_button_refetches` — **EXISTENTE**
  (control anti-regresión: la guarda nueva **MUST NOT** apagar el botón en el caso normal)

---

### Requirement: en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada

En la pantalla de bitácora, el selector **MUST** ofrecer **sólo** las colecciones que tienen carpeta
de Drive vinculada. Una colección sin carpeta **nunca** va a tener eventos, así que ofrecerla es
ofrecer un callejón sin salida indistinguible de una carpeta rota.

El criterio de "vinculada" **MUST** ser el mismo que usa el motor para decidir si una colección es
sincronizable —identidad de unidad **y** carpeta resueltas—, y **MUST NOT** inventarse uno propio en
el frontend: el "vinculado legacy" (texto de link sin identidad resuelta) que el motor excluye a
propósito tampoco MUST aparecer acá, porque produce la misma pantalla vacía que este requirement
existe para quitar. La señal MUST viajar desde el servidor; ver el delta de `api-endpoints`.

**Este filtro es exclusivo de la bitácora.** `/sources` y las rutas de chat **MUST** seguir
ofreciendo el conjunto resuelto completo: ahí una colección sin carpeta es una colección legítima a
la que se le van a cargar fuentes, y filtrarla sería una regresión de
`selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`.

Dos bordes MUST estar cubiertos, porque los dos son alcanzables el primer día:

1. si la colección activa del store **no** tiene carpeta vinculada —la eligió en `/sources`—, la
   pantalla MUST decir que esa colección no tiene carpeta vinculada, y **MUST NOT** mostrar la tabla
   vacía ni el mensaje de "no hay eventos";
2. si **ninguna** colección del conjunto resuelto tiene carpeta vinculada, la pantalla MUST decirlo,
   y el selector MUST NOT quedar como un desplegable vacío sin explicación.

#### Scenario: el selector de la bitácora esconde las colecciones sin carpeta

- **GIVEN** un conjunto resuelto con dos colecciones, una con carpeta vinculada y otra sin
- **WHEN** se abre el selector de la bitácora
- **THEN** ofrece exactamente la colección vinculada
- **AND** el mismo conjunto en `/sources` sigue ofreciendo las dos
- _Verificación vitest:_ `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder`
  (la mitad de la bitácora, más el barrido que exige que el filtro no viva en el componente
  compartido)
- _Verificación vitest:_ `test_sources_selector_offers_collections_without_a_linked_drive_folder` y
  `test_sources_can_switch_to_a_collection_without_a_linked_drive_folder` (la mitad de `/sources`,
  por CONDUCTA: el barrido textual sólo exige que cuatro archivos no contengan cierta cadena, así
  que un filtrado equivalente escrito sin esa cadena literal lo pasa entero mientras `/sources`
  pierde colecciones legítimas. Verificado mutando `/sources` con un filtro que arma el nombre del
  campo en tiempo de ejecución: el barrido queda verde y estos dos se ponen rojos)

#### Scenario: una colección activa sin carpeta vinculada se explica, no se muestra vacía

- **GIVEN** el store con una colección activa que no tiene carpeta vinculada
- **WHEN** se renderiza la bitácora
- **THEN** dice que esa colección no tiene carpeta de Drive vinculada
- **AND** no afirma que no hay eventos
- _Verificación vitest:_ `test_drive_sync_log_explains_an_active_collection_without_a_linked_folder` — **a crear**

#### Scenario: sin ninguna colección vinculada la pantalla lo dice

- **GIVEN** un conjunto resuelto donde ninguna colección tiene carpeta vinculada
- **WHEN** se renderiza la bitácora
- **THEN** muestra un mensaje que lo explica, y no un desplegable vacío
- _Verificación vitest:_ `test_drive_sync_log_states_that_no_collection_has_a_linked_folder` — **a crear**

---

### Requirement: la-pantalla-sigue-cumpliendo-los-guards-transversales-con-los-controles-nuevos

Los controles que agrega este cambio MUST cumplir los mismos guards que ya norma
`la-pantalla-cumple-los-guards-transversales-del-frontend`, y uno MUST tratarse explícitamente:
`CollectionSelector` **es un `<select>`**, y el escaneo de `native-control-themed-background` es
**textual**, así que su clase `bg-*` MUST seguir siendo incondicional **en su propio tag**. Un
`bg-*` movido a una constante compartida o a una expresión condicional es invisible para el guard.

Siguen vigentes sin cambio: cero literales de color, cero tokens de modo claro, todo token nuevo
declarado, y la frontera dura de imports —`components/` y `app/` **MUST NOT** importar
`lib/api/client.ts`, **ni type-only**—.

#### Scenario: los controles nuevos no rompen ningún guard transversal

- **GIVEN** la pantalla con su selector de colección
- **WHEN** corren los guards de fondo de control nativo, colores hardcodeados, modo claro y ledger de tokens
- **THEN** los cuatro pasan
- _Verificación vitest:_ `test_every_native_form_control_resolves_to_an_explicit_themed_background`
  (`native-control-themed-background.test.ts`) — **EXISTENTE**, cubre el `<select>` nuevo sin cambios

#### Scenario: la pantalla sigue sin importar el cliente HTTP

- **GIVEN** los archivos de la pantalla y sus componentes después del cambio
- **WHEN** se enumeran sus imports, incluidos los `import type`
- **THEN** ninguno referencia `lib/api/client`
- _Verificación vitest:_ `test_drive_sync_log_screen_does_not_import_the_http_client` — **EXISTENTE**
