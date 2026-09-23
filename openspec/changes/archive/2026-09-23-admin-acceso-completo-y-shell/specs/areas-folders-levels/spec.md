# Delta for areas-folders-levels

Base: `openspec/specs/areas-folders-levels/spec.md`.

- **MODIFIED** `area-con-tres-carpetas-y-tres-niveles-creados-automaticamente`: el alta ahora
  también siembra los grants del Admin. Se copia **entero** —sus tres scenarios— porque el
  archivado reemplaza el bloque completo.

> **Por qué este delta existe aunque el proposal no nombre esta capability.** El scenario base dice
> *"ningún nivel tiene grants de acceso"*. Sigue siendo cierto —las filas nuevas son de sujeto
> Admin, no de Nivel—, pero un verificador que cuente **todas** las filas de `level_area_access` del
> área se pone rojo con el cambio, y un lector puede leer "ninguna fila". La distinción tiene que
> quedar escrita.

## MODIFIED Requirements

### Requirement: area-con-tres-carpetas-y-tres-niveles-creados-automaticamente

Dar de alta un Área MUST requerir únicamente su nombre. La creación MUST generar automáticamente,
en la misma transacción, **exactamente 3 carpetas** con sensibilidad `Público interno`,
`Restringido` y `Confidencial`, y **exactamente 3 Niveles** numerados 1, 2 y 3. Las carpetas MUST
nacer **sin vincular** a Drive y los Niveles MUST nacer **sin grants de acceso de contenido**. El
nombre del Área MUST ser único dentro de la organización.

En la misma transacción, la creación MUST sembrar los grants de contenido del **sujeto Admin** sobre
el área nueva en las 3 sensibilidades, como lo norma
`el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades` (`level-access-grants`).
Esas filas son de sujeto Admin y **MUST NOT** contarse como grants de ningún Nivel.
(Previously: el alta no sembraba ningún grant del Admin, contradiciendo
`level-access-grants §el-admin-es-un-sujeto-de-la-misma-tabla-de-grants`, que manda el acceso por
default del Admin a todas las áreas; y los Niveles se describían como *"sin permisos
configurados"*.)

> **Deriva preexistente, declarada y no resuelta acá:** el texto base decía que los Niveles nacen
> *"sin permisos configurados"*, pero `POST /areas` ya siembra los 5 permisos de plataforma de cada
> Nivel en `true` (`api/routers/areas.py:265-277`), porque así lo exige
> `cinco-permisos-de-plataforma-por-area-mas-nivel`. Lo que el scenario siempre verificó es la
> ausencia de **grants de contenido** de Nivel, que es lo que este bloque dice ahora.

#### Scenario: el alta de un área crea 3 carpetas y 3 niveles

- **GIVEN** una organización sin el área `Tecnología`
- **WHEN** un Admin crea el área enviando solo el nombre `Tecnología`
- **THEN** la respuesta es exitosa y el área queda creada
- **AND** existen exactamente 3 carpetas asociadas, una por cada sensibilidad `P`, `R` y `C`
- **AND** existen exactamente 3 niveles asociados, numerados 1, 2 y 3
- **AND** ninguna carpeta tiene vínculo de Drive y ningún nivel tiene grants de acceso de contenido
- **AND** existen exactamente 3 grants de sujeto Admin sobre el área, uno por sensibilidad
- _Verificación pytest:_ `test_post_areas_creates_area_with_three_folders_and_three_levels`
  (`test_areas_write_surface.py`) — **EXISTENTE; si cuenta todas las filas de `level_area_access`
  del área, MUST filtrar por sujeto Nivel**. Comparte propiedad con
  `test_create_area_creates_three_folders_and_three_levels`, y la mitad Admin con
  `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` (`level-access-grants`)

#### Scenario: las carpetas de un área no se agregan, quitan ni renombran

- **GIVEN** un área existente con sus 3 carpetas
- **WHEN** se intenta crear una cuarta carpeta, borrar una de las 3, o cambiar su sensibilidad vía API
- **THEN** la operación es rechazada con un error explícito
- **AND** el área sigue teniendo exactamente 3 carpetas con las sensibilidades originales
- _Verificación pytest:_ `test_area_folders_are_fixed_and_immutable` — **a crear**

#### Scenario: el alta falla completa si el nombre está repetido

- **GIVEN** una organización que ya tiene el área `Tecnología`
- **WHEN** un Admin intenta crear otra área con el mismo nombre
- **THEN** la operación es rechazada
- **AND** no queda ninguna carpeta, nivel ni grant de sujeto Admin huérfano de ese intento
- _Verificación pytest:_ `test_post_areas_duplicate_name_returns_409_without_orphan_rows`
  (`test_areas_write_surface.py`) — **EXISTENTE, se amplía** con el conteo de grants de sujeto
  Admin. Comparte propiedad con `test_duplicate_area_name_rejected_without_partial_rows`
