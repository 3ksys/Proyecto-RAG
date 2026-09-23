# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Este delta **sólo agrega** un campo a la respuesta de
`GET /collections`. Ningún requirement existente cambia: el barrido sobre `openspec/specs/` no
encontró **ningún** requirement que norme `GET /collections` —las menciones de `chat-query` lo citan
como *fuente* del selector, sin fijar la forma de la respuesta—, así que no hay bloque que copiar.

> **Este delta es la razón por la que el cambio NO es sólo de frontend.** La pantalla de bitácora
> debe ofrecer únicamente colecciones con carpeta de Drive vinculada, y hoy la respuesta es
> `{id, name}`: el dato para distinguirlas **no viaja**. El frontend no puede inferirlo sin pedir el
> detalle de cada colección, que es N+1 peticiones para dibujar un desplegable.

## ADDED Requirements

### Requirement: el-listado-de-colecciones-declara-si-la-coleccion-tiene-carpeta-de-drive-vinculada

`GET /collections` MUST incluir, por ítem, un **booleano** que declare si esa colección tiene carpeta
de Drive vinculada. El campo MUST ser **aditivo**: `id` y `name` MUST seguir presentes con el mismo
nombre y el mismo tipo.

**El criterio MUST ser el mismo que usa el motor de sincronización** para decidir si una colección es
sincronizable: identidad de unidad **y** carpeta resueltas, las dos no nulas. Es el predicado de
`_SELECT_COLLECTION_LINK`, y su motivo ya está normado en `drive-sync-event-log`: el "vinculado
legacy" —texto de link sin identidad resuelta— **MUST NOT** contar como vinculado, porque no hay
carpeta que listar y la pantalla mostraría una colección que nunca va a tener eventos. Duplicar el
criterio con otro más laxo es la forma exacta del defecto que este campo existe para evitar.

El campo MUST derivarse en la **misma consulta** que ya trae `id` y `name` —las tres columnas viven
en la misma tabla—, y **MUST NOT** agregar una petición por colección ni una migración: no hay
columna nueva, sólo una proyección.

**Alternativas descartadas y por qué**, para que no se reabran en apply:

- *Un parámetro de filtro en el endpoint* (`?linked=true`): mueve una decisión de presentación al
  servidor y le da a un mismo endpoint dos significados según un flag; el booleano deja que cada
  pantalla decida, que es lo que hace falta —la bitácora filtra, `/sources` y chat no—.
- *Un endpoint nuevo*: es una superficie más para autorizar y mantener por un booleano.

La autorización **MUST NOT** cambiar: el listado sigue saliendo del conjunto resuelto del llamante y
el campo **MUST NOT** revelar nada de una colección que el llamante no ve. El campo **MUST NOT**
exponer el identificador de la unidad ni el de la carpeta ni ningún valor de configuración de la
credencial —sólo el booleano—, con el mismo criterio que el listado de fuentes.

**El archivo `projects.py` NO se renombra en este cambio**, ni la ruta, ni ninguna ruta de API. Es
alcance aparte y rompería clientes; el nombre del módulo ya está declarado como deriva en su propio
docstring.

#### Scenario: una colección con carpeta vinculada se declara vinculada

- **GIVEN** una colección del conjunto resuelto con identidad de unidad y carpeta resueltas
- **WHEN** se llama a `GET /collections`
- **THEN** su ítem declara el booleano en verdadero, además de `id` y `name`
- _Verificación pytest:_ `test_list_collections_flags_a_collection_with_a_resolved_drive_link` — **a crear**

#### Scenario: una colección sin carpeta y una con vínculo legacy se declaran NO vinculadas

- **GIVEN** una colección sin ningún dato de Drive y otra con vínculo **legacy** —link guardado sin
  identidad resuelta—
- **WHEN** se llama a `GET /collections`
- **THEN** las dos declaran el booleano en falso
- _Verificación pytest:_ `test_list_collections_does_not_flag_an_unlinked_or_legacy_collection` — **a crear**
  (los dos casos en un solo test: separados, el mutante que chequea **una sola** de las dos columnas
  sobrevive al caso "sin ningún dato" y sólo muere en el legacy)

#### Scenario: el campo es aditivo y no rompe a los consumidores actuales

- **GIVEN** el contrato vigente de `GET /collections`
- **WHEN** se llama al endpoint
- **THEN** cada ítem sigue trayendo `id` y `name` con el mismo tipo
- _Verificación pytest:_ `test_list_collections_keeps_id_and_name_unchanged` — **a crear**
- _Y verificación vitest:_ el contrato de cable del frontend MUST reflejar el campo nuevo en
  `types/api.ts`; el typecheck es el verificador de que ningún consumidor lo lea con otro nombre

#### Scenario: el listado no filtra configuración de la credencial

- **GIVEN** una colección vinculada
- **WHEN** se llama a `GET /collections`
- **THEN** el cuerpo no contiene el identificador de unidad, el de carpeta ni ningún valor de
  configuración de la credencial
- _Verificación pytest:_ `test_list_collections_never_leaks_drive_identifiers` — **a crear**
