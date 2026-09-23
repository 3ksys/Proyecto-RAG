# apply-progress — bitacora-usable-y-colecciones

**Carril Medio. Modo TDD estricto.** Rama `feat/bitacora-usable-y-colecciones`, desde `dev`
actualizado (`b3b1222`). Sin push, sin PR.

- **Batch 1 (PR 1)** — fases 1 a 4 + adenda A.2. **Cerrado.**
- **Batch 2 (PR 2)** — fases 5, 6 y 7 + adenda A.1. **Cerrado.** Con esto el cambio queda
  completo: todas las tareas del archivo están en `[x]`.

---

# Batch 1 — habilitador y transversales (PR 1)

## Evidencia por unidad de trabajo

### Unidad A — booleano de vínculo en `GET /collections` (fase 1) · commit `62873b1`

| | |
|---|---|
| **Comando dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_list_collections_endpoint.py --no-cov` |
| **Resultado exacto** | **4 passed**, exit 0 |
| **RED observado** | **3 failed / 1 passed, exit 1** — o sea fallo real, NO error de colección (que sale con 2). Aserción citada: `assert [sorted(item) for item in body] == [["has_linked_drive_folder","id","name"] …]` → recibido `[{'id':…,'name':…}]`. El test que ya pasaba en rojo es `keeps_id_and_name_unchanged`, que es el control de aditividad y DEBE pasar antes y después |
| **Runtime** | testcontainer real (`pgvector/pgvector:pg16`) + `alembic upgrade`. Docker server 28.1.1. La primera corrida tardó 52 s levantando el contenedor: no hubo auto-salteo |
| **Mutación** | dos mutantes, los dos **mueren con exit 1**: dejando sólo `drive_folder_id IS NOT NULL` (1 failed/3 passed) y dejando sólo `drive_id IS NOT NULL` (1 failed/3 passed). Revertido por `cp` desde backup y verificado por md5 las dos veces |
| **Rollback** | quitar `has_linked_drive_folder` del modelo y de la proyección en `projects.py`, y del `CollectionInfo` de `types/api.ts`. Es aditivo: ningún consumidor lo exige todavía |

### Unidad B — copy colección (fase 2 + A.2) · commit `6e4b7a4`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- CollectionSelector SourcesPanel sources-page ChatPage ChatConversationPage SourcesFilterBar CreateSourceForm native-control-themed-background no-hardcoded-colors no-light-mode-tokens token-ledger token-contrast no-viewport-height-in-app-shell-pages` |
| **Resultado exacto** | **13 test files, 180 passed**, exit 0. **13 archivos para 13 patrones**: ninguno dejó de arrancar |
| **RED observado** | 2.1 → `expected 'Seleccionar proyecto' not to match /proyectos?/i`. 2.3 → 2 failed / 31 passed, con `expected 'No hay fuentes ingresadas aún para es…' to match /colecci[oó]n/i` y `Unable to find … /Seleccioná una colección para ver sus fuentes\./`. A.2 → `Unable to find … /seleccioná una colección/i` |
| **Runtime** | render real con lista poblada y con lista vacía (jsdom). `N/A` para HTTP: los hooks están mockeados y la mitad anti-vacuidad se asserta en la costura que el test posee — `useSources` nunca recibe un id de colección |
| **Falsificación de 2.5** | ampliar un regex contra una página que no renderiza ninguna de las dos formas es indistinguible de no hacer nada, así que se probó **por inyección**: con un cartel de copy nueva en `chat/page.tsx` el test muere (exit 1, 1 failed/24 passed). Archivo restituido y verificado por md5 |
| **Rollback** | revertir las cadenas; ninguna conducta cambió |

### Unidad C — orden y rótulo del menú (fase 3) · commit `4fb7cea`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- UserMenuClient` + los 6 guards transversales |
| **Resultado exacto** | **7 test files, 63 passed**, exit 0 |
| **RED observado** | `expected [ '/sources', '/drive-sync-log', …(3) ] to deeply equal [ '/areas', '/users', …(3) ]`. Después del GREEN cayeron los dos tests existentes que 3.4 anticipaba, y se actualizaron |
| **Runtime** | click real en las cinco entradas con el menú abierto (`it.each`) |
| **Mutación** | el `it.each` no pudo nacer rojo —los handlers ya existían—, así que se probó por mutación: **borrado el `onClick` de `/areas` muere EXACTAMENTE ese caso** (1 failed / 28 passed) y sobreviven los otros cuatro. Restituido por md5 |
| **Rollback** | revertir `UserMenuClient.tsx`. No toca rutas, ni el directorio de la página, ni claves de query, ni gates |

### Unidad D — gutter lateral declarado una sola vez (fase 4) · commit `5b16b55`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- no-app-shell-page-gutter no-viewport-height-in-app-shell-pages` + los 5 transversales restantes + las páginas tocadas |
| **Resultado exacto** | **15 test files, 135 passed**, exit 0 |
| **RED observado** | guard nuevo con las páginas sin tocar: **11 ofensas en 9 archivos**, exit 1 |
| **Conteo previo / posterior** | `p-8` bajo `app/(app)/` **= 7** antes (los 7 exactos de la tarea, línea por línea). Re-grep posterior **sin `head`** = **0**; y **0** también para el root `p-4 md:p-6` |
| **Runtime** | `N/A` justificado: jsdom no calcula layout, así que la posición de una barra de scroll no es asertable. La geometría se verifica por **inspección de diff** — mismo instrumento y mismo motivo que el scenario de geometría de `navbar-topbar-presentation`. El diff da **9 archivos, una línea cada uno**, y el gutter queda declarado únicamente en `app/(app)/layout.tsx` (`px-6`) |
| **Anti-regresión** | `no-viewport-height-in-app-shell-pages` verde. No se introdujo `min-h-screen`, `h-screen` ni ninguna unidad derivada de `100vh` |
| **Rollback** | restituir el padding de las 9 páginas (una línea cada una); el guard nuevo se borra |

### Gates estáticos del batch

`ruff check` → 0 · `ruff format --check` → 0 (441 archivos) · `mypy src` → 0 (201 archivos) ·
`lint-imports` → 0 (3 contratos) · `npm run typecheck` → 0 · `npm run lint` → 0.

La suite completa **no** corre acá: es la tarea 7.3, de la fase de gates, que no pertenece a este batch.

---

## Desviaciones y contradicciones encontradas — reportadas, no resueltas en silencio

1. **El spec se equivoca sobre qué mata al mutante de una sola columna.** El delta de
   `api-endpoints` afirma que juntar "sin dato de Drive" y "legacy" en un solo test mata al mutante
   que chequea una sola columna. **Medido: no lo mata.** Una fila legacy tiene las **dos** columnas
   en NULL —`areas.py` escribe link e identidad en una sola sentencia, y `areas-folders-levels`
   §`una-carpeta-vinculada-tiene-identidad-de-drive-resuelta` declara que el estado a medias MUST
   NOT existir—, así que `drive_folder_id IS NOT NULL` responde falso en los tres casos y
   sobrevive. Se agregaron **dos** filas a medias, una por columna; cada una mata al mutante que
   descarta **su** columna. Una sola no alcanza, y eso también se midió.

2. **El rótulo del selector NO vive en el selector.** La tarea 2.2 nombra sólo las dos cadenas de
   `CollectionSelector`, pero el requirement de `chat-query` alcanza "su rótulo, su `aria-label` y
   su mensaje de vacío", y el **rótulo** lo ponen los tres lugares que lo montan: las dos rutas de
   chat (`<label>Proyecto:</label>` + `aria-label="Selección de proyecto"`) y `SourcesFilterBar`
   (`<span>Proyecto</span>`). Cumplir la tarea al pie dejaba el MUST sin cumplir. Se cambiaron los
   tres, **más** el cartel de colección única de las dos rutas de chat: es la misma superficie, y
   tocar sólo el selector dejaba la pantalla diciendo "Colección:" con dos y "Proyecto:" con una.

3. **Tres tests existentes más que las tareas no nombraban** se ponían rojos con el renombre:
   `SourcesFilterBar.test.tsx` (tres aserciones), `SourcesPanel.test.tsx`
   §`test_renders_no_project_prompt_when_no_active_project`, y los dos de
   `CreateSourceForm.test.tsx`. Actualizados.

4. **`test_sources_page_empty_project_variant_renders_sourcespanels_own_prompt` NO se renombró**,
   contra lo que sugería el delta ("reemplaza"). `openspec/specs/chat-query/spec.md:1869` lo cita
   **por nombre** como control positivo de alcance, y ese requirement no lo modifica este cambio:
   renombrarlo dejaba un **MUST colgado**, la familia de defecto que este repo ya registró cinco
   veces. Se le movió la cadena y el test nuevo va **al lado**.

5. **Son NUEVE páginas con gutter propio, no siete.** El conteo de 7 salía de grepear `p-8` y daba
   exacto, pero las dos rutas de chat declaran el mismo gutter con **otro token** (`p-4 md:p-6`).
   El requirement dice "todas las páginas del shell", y dejar dos con un gutter distinto de sus
   hermanas es justo el defecto intermitente que la cláusula existe para evitar. Las encontró el
   **guard nuevo**, no el grep — que es exactamente para lo que sirve un guard.

6. **`A.2` tiene un criterio de *Hecho* inalcanzable.** Pide que el barrido sobre `components/`
   devuelva "cero cadenas visibles de 'proyecto' fuera de `personal-projects`". El barrido completo
   (sin `head`) muestra que quedan cadenas visibles de "proyecto" que **no** son de
   `personal-projects` y que **ningún delta norma**: la columna "Proyecto" de `SourcesTable`,
   `SourceTableRow`, `CreateSourceModal` ("Proyecto/s" + su texto de apoyo), `DuplicateNameDialog`,
   `ProjectTitleClient` ("Proyecto: {name}", con su propio verificador citado), y todo el módulo
   `ProjectAssistant*`. Son la misma deriva ADR-040, pero son alcance aparte. **La unidad se hizo
   —la tercera cadena y el mensaje de permisos del mismo componente—; el criterio de aceptación,
   como está escrito, no es satisfacible sin abrir ese alcance.**

7. **`A.1` NO se hizo: está fuera del batch asignado, y su ausencia es visible.** El `<h1>` de
   `app/(app)/drive-sync-log/page.tsx:148` sigue diciendo **"Bitácora de sincronización"** mientras
   la entrada de menú ya dice **"Sincronización de documentos"**. Si PR 1 se mergea solo, embarca
   exactamente la inconsistencia que este cambio viene a cerrar: un menú que dice una cosa y lleva
   a una pantalla que dice otra. **Es una línea.** Se deja sin tocar porque el brief acotó el batch
   a las fases 1-4 más A.2 y porque `drive-sync-log/page.tsx` es territorio del batch 2 — pero la
   decisión de dejarla es del orquestador, no mía.

8. **El árbol tiene una modificación ajena**: `openspec/metrics/sdd-cycle-times.jsonl`, del
   orquestador, sin commitear. `commit-guard` la marca, y hay que commitearla o guardarla aparte
   **antes** de `review-start`: la mitad trackeada del target se llena con cualquier archivo
   modificado, pertenezca o no al cambio.

## Trampas de herramienta que costaron una corrida cada una

- **`npx vitest --reporter=basic` no existe en esta versión** y sale con **exit 1**. Un rojo de
  arnés es indistinguible de un RED si uno mira sólo el código de salida. El runner del repo es
  `npm run test -- <patrón>`.
- **Leer con `newline=""` conserva el CRLF**, así que un patrón escrito con `\n` matchea **cero**
  en un archivo CRLF. El helper detecta el EOL del archivo y traduce el patrón, y **aborta** si el
  conteo de matches no es el esperado.
- **La consola es cp1252**: imprimir un `→` levanta `UnicodeEncodeError` **antes** de escribir el
  archivo, así que la edición no ocurre mientras el traceback parece un fallo de match. El reporte
  del helper se sanea a ASCII.
- **Los bloques del menú se movieron por índice de línea, no por texto**: llevan prosa acentuada y
  listas de clases largas. Cada frontera se afirma contra un centinela antes de escribir. Los
  cuatro hunks del diff caen enteros dentro del contenedor de navegación: no hubo reescritura de
  finales de línea.

## Frontera de PR

- Modo: **slice de PR encadenada** (PR 1 de 2). El corte va por dependencia real: PR 1 no depende
  de nada y es revertible entero; PR 2 consume el booleano de 1.3/1.4 y sin PR 1 no puede existir.
- Commits: `3347ad4` (planificación) · `62873b1` (A) · `6e4b7a4` (B) · `4fb7cea` (C) · `5b16b55` (D).
- Líneas autoradas del batch: por encima del presupuesto de 400, como la previsión anticipaba;
  la estrategia de cadena la resuelve el orquestador.


---

# Batch 2 — la bitácora usable (PR 2)

Fases 5, 6 y 7 más la adenda A.1. Depende de 1.3 y 1.4 del batch 1: consume
`has_linked_drive_folder`, que sin PR 1 no existe.

## Evidencia por unidad de trabajo

### Unidad F1 — la guarda del refresco (6.1 / 6.2 / 6.3) · commit `4ccc213`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- drive-sync-log-page` |
| **Resultado exacto** | **1 test file, 9 passed**, exit 0 |
| **RED observado contra el árbol PRISTINO** | exit 1, **1 failed / 8 passed**. Aserción citada: `expected "vi.fn()" to not be called at all, but actually been called 1 times` — y la llamada recibida es **`"/collections/null/drive-sync-events?limit=50"`**, o sea el defecto de dev reproducido literal. Se corrió **antes de tocar la página**, con la guarda viviendo sólo en `enabled`, que es lo que la tarea pedía observar |
| **Mutación** | borrado el `disabled={!activeCollectionId}`: **muere con exit 1** (1 failed / 8 passed), misma aserción. Restituido por `cp` y verificado por md5 (`4c5d345…`) |
| **Anti-regresión (6.3)** | `test_drive_sync_log_refresh_button_refetches` — EXISTENTE — verde en la misma corrida: con colección el botón sigue refrescando |
| **Runtime** | render real en jsdom con el cliente HTTP observado en su frontera (`lib/api/client` mockeado). No hay `N/A`: el escenario del requirement ES el click |
| **Rollback** | quitar `disabled` del botón de `drive-sync-log/page.tsx`. Una línea, sin nada más atado |

### Unidad A.1 — la pantalla se titula igual que su entrada (adenda) · commit `7eeb5af`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- UserMenuClient drive-sync-log-page` |
| **Resultado exacto** | **2 test files, 38 passed**, exit 0 |
| **RED observado** | exit 1, 1 failed / 28 passed. Aserción citada: `expected 'Bitácora de sincronización' to be 'Sincronización de documentos'` |
| **Cómo no vuelven a divergir** | el rótulo se escribe **una vez** (`DRIVE_SYNC_LOG_LABEL`) y el mismo test assertea las dos mitades: el `menuitem` del menú y el `<h1>` de la pantalla destino, leído del fuente. Con anclaje anti-vacuidad (`source.length > 500`) y con la aserción de que el `<h1>` existe, porque un barrido que no encuentra nada pasa siempre |
| **Runtime** | `N/A` justificado para la mitad del `<h1>`: es una propiedad del fuente, no del render — montar la pantalla destino dentro del test del menú agregaría cuatro mocks para verificar una cadena. La mitad del menú sí es render real con el menú abierto |
| **Rollback** | revertir el `<h1>` y las dos aserciones nuevas. No toca la ruta, ni el directorio, ni claves de query |

### Unidad E — selector propio y estados honestos (5.1 / 5.2 / 5.3 / 5.4) · commit `dfd4e49`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- drive-sync-log-page` |
| **Resultado exacto** | **1 test file, 12 passed**, exit 0 |
| **RED observado** | exit 1, **3 failed / 9 passed**. Aserciones citadas: `Unable to find an element with the text: /elegí una colección/i` y, dos veces, `Unable to find a label with the text of: /seleccionar colección/i` |
| **Mutación** | **tres mutantes, los tres mueren con exit 1 y cada uno mata EXACTAMENTE su test**: (a) devolver el `"—"` de relleno → muere 5.1; (b) sacar `setCursorStack([])` de `handleCollectionSelect` → muere 5.4; (c) renderizar siempre la tabla —el mutante que el spec nombra, "devuelve el estado vacío genérico"— → muere 5.1. Restituidos por `cp` y verificados por md5 (`25e64b6…`) las tres veces |
| **Runtime** | render real: sin colección, elegir una en el selector propio, paginar y cambiar de colección. El `collectionStore` va **real**, no mockeado |
| **Rollback** | revertir `drive-sync-log/page.tsx`. El backend queda intacto y `CollectionSelector` no se tocó |

### Unidad F2 — sólo colecciones vinculadas (6.4 / 6.5 / 6.6) · commit `ab03754`

| | |
|---|---|
| **Comando dirigido** | `npm run test -- drive-sync-log-page sources-page ChatPage ChatConversationPage SourcesFilterBar CollectionSelector SourcesPanel UserMenuClient` + los 7 guards |
| **Resultado exacto** | **15 test files, 157 passed**, exit 0. **15 archivos para 15 patrones**: ninguno dejó de arrancar |
| **RED observado** | exit 1, **3 failed / 12 passed**. Aserciones citadas: `expected [ 'col-1', 'col-2' ] to deeply equal [ 'col-1' ]`, `Unable to find an element with the text: /no tiene una carpeta de Drive vinculada/i` y `… /ninguna de tus colecciones tiene una carpeta de Drive vinculada/i` |
| **Mutación de la mitad 1** | sacar el filtro (`linkedCollections = collectionList`): **exit 1**, mueren los **tres** tests de la unidad |
| **Mutación de la mitad 2 — la que el spec nombra** | mudar el filtro **adentro del componente compartido** (`has_linked_drive_folder` agregado a `CollectionSelector`): **exit 1**, muere `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder` con `expected '…CollectionSelector.tsx…' not to contain 'has_linked_drive_folder'`. **Las dos mitades viven en UN solo test**, que es lo que el spec pedía; sin la segunda ese mutante sobrevivía |
| **Runtime** | render real de los tres estados. `/sources` y las rutas de chat quedaron verdes en el mismo comando, con el conjunto resuelto completo |
| **Rollback** | el filtro y los dos mensajes de borde son bloques independientes dentro de `drive-sync-log/page.tsx`; `CollectionSelector`, `/sources` y el chat no se tocaron |

### Unidad F3 — nada se afirma mientras `GET /collections` carga · commit `d9d68f8`

**No sale de ninguna tarea: sale de leer el GREEN de F2.**

| | |
|---|---|
| **Comando dirigido** | `npm run test -- drive-sync-log-page` |
| **Resultado exacto** | **1 test file, 16 passed**, exit 0 |
| **RED observado** | exit 1, 1 failed / 15 passed: `expected document not to contain element, found <p…>La colección activa no tiene una carpeta de Drive vinculada…` |
| **El test nació VERDE, y eso es el hallazgo** | la primera versión llamaba a `mockUseCollections(…)` —el doble— en vez de al helper que lo configura: no cambiaba nada y pasaba **con el defecto puesto**. Indistinguible de un GREEN legítimo. Se lo cazó **volcando el DOM con una aserción forzada**, no leyendo el test; un `console.log` no sirvió porque el reporter lo silencia |
| **Runtime** | render real con `data: undefined`, que es el primer frame de cualquier carga |
| **Rollback** | quitar `collectionsResolved` de las dos derivadas |

## Fase 7 — gates

**7.1 set dirigido de guards** (`native-control-themed-background`, `no-hardcoded-colors`,
`no-light-mode-tokens`, `token-ledger`, `token-contrast`,
`no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`): **7 test files, 37 passed**,
exit 0 — corrido en cada unidad. `CollectionSelector` es un `<select>` y su `bg-background`
sigue escrito **incondicional en su propio tag**: no se movió a constante ni a condición.

**7.2** `test_drive_sync_log_screen_does_not_import_the_http_client` verde en todas las corridas:
`components/` y `app/` siguen sin importar `lib/api/client.ts`, ni type-only.

**7.3 suite completa, UNA vez.** `docker version` da **server 28.1.1** antes de empezar.
**Las dos suites NO corrieron en paralelo**, y ninguna se pipeó: todas redirigen a archivo, así
que el exit code es el del runner.

| Tramo | Resultado | Wall clock |
|---|---|---|
| Backend unit + smoke, `-m "not memory"`, `--no-cov` | **2001 passed, 16 deselected**, exit 0 | 4:09 |
| Backend techos de memoria, `-m "memory"`, `--no-cov` | **16 passed**, exit 0 | 17:44 |
| Backend integración + e2e, `KB_REQUIRE_INTEGRATION=1`, `--no-cov` | **791 passed, 1 skipped**, exit 0 | 6:12 |
| Frontend completa, `npm run test:coverage` | **171 test files passed, 1685 passed / 2 skipped**, exit 0 | 9:07 |

- **El único `skipped` del backend es una exclusión declarada por autor**, no un auto-salteo:
  `@pytest.mark.skip` en `tests/integration/observability/test_e2e_auto_instrumentation.py:495`
  (OpenSearch no tiene instrumentador OTel en PyPI). Con `KB_REQUIRE_INTEGRATION=1` un salteo por
  infraestructura faltante hubiera sido un fallo, y no lo hubo.
- **Los archivos que reportaron aserciones se contaron, no se asumieron**: **171 archivos de test
  en disco** (`find` por `*.test.ts`/`*.test.tsx`, sin `node_modules`) contra **171 reportados por
  vitest**. Ninguno dejó de arrancar. El conteo hace falta porque vitest sale 0 con archivos
  enteros que nunca corrieron.
- **Coverage del frontend, gate global de 80 en las cuatro métricas**: statements **91,91%**
  (2218/2413), branches **86,18%** (1572/1824), functions **91,14%** (700/768), lines **93,54%**
  (2059/2201). Las cuatro por encima.

**Gates estáticos**: `ruff check` → 0 · `ruff format --check` → 0 (441 archivos) · `mypy src` → 0
(201 archivos) · `lint-imports` → 0 (3 contratos) · `npm run typecheck` → 0 · `npm run lint` → 0.

**`commit-guard`** sobre `dev..HEAD`: sin alertas — ningún MUST colgado, sin código muerto nuevo,
árbol sin modificaciones ajenas, sin atribución de IA, métricas registradas.

**7.4 finales de línea.** Los archivos tocados son CRLF y siguen CRLF: toda edición pasó por un
helper que lee con `newline=""`, detecta el EOL, traduce el patrón y **aborta si el conteo de
matches no es el esperado**. `git diff --stat` verificado **proporcional en cada commit**
(12/27, 10/32, 111/104, 85/88, 16/36 líneas), o sea sin reescrituras de archivo entero.

## Desviaciones y contradicciones encontradas — batch 2

1. **El `<h1>` de A.1 no lo norma ningún requirement, y ahora hay un test que lo fija.** El delta
   de `frontend-app-shell` norma el rótulo de la **entrada de menú**; el delta de
   `drive-sync-event-log` no dice nada del título de la pantalla. A.1 vive sólo como adenda del
   orquestador en `tasks.md`. Se implementó porque la adenda lo decide y porque la inconsistencia
   era real, pero **queda un verificador sin requirement que lo respalde**: o el delta de
   `frontend-app-shell` lo absorbe antes de archivar, o al archivar nadie va a saber por qué ese
   test existe.

2. **La tarea 5.3 dice "reemplazar el estado vacío genérico" y lo correcto era NO MONTAR la
   tabla.** El texto falso ("No hay eventos de sincronización para mostrar") no vive en la
   página: vive en `DriveSyncEventsTable.tsx:213`, que es un componente compartido y **puro**.
   Editarlo hubiera cambiado el vacío legítimo —una colección vinculada que de verdad no tiene
   eventos—, que es un estado honesto y no hay que tocar. La página decide **no montar** la tabla
   cuando no hay colección consultable.

3. **Dos consecuencias del filtro que las tareas no anticipaban**, las dos resueltas dentro del
   alcance: (a) "colección activa" y "colección consultable" dejan de ser lo mismo —la activa
   puede venir de `/sources`, donde el conjunto es el completo— y por eso el hook, el botón y la
   tabla pasan a mirar `queryCollectionId`, no `activeCollectionId`; (b) con cero vinculadas, el
   vacío del componente compartido dice "No hay colecciones asignadas", que es **otra afirmación
   falsa** —colecciones hay, vinculadas no—, así que con la lista vacía el selector no se monta.

4. **El fixture de `useCollections` del test no tenía `has_linked_drive_folder`.** Los tests
   existentes mockeaban `{id, name}`, que era el contrato viejo. Con el filtro puesto, `undefined`
   es falsy y la colección desaparecía: los tests preexistentes se hubieran puesto rojos por el
   **fixture**, no por la conducta. Se actualizó el fixture al contrato que el batch 1 embarcó.

5. **El `collectionStore` estaba mockeado y eso volvía infalsificable el escenario del spec.** El
   doble no tenía reactividad, así que "elegir una colección trae sus eventos" no podía fallar.
   Se pasó al store real —estado cliente puro, sin HTTP ni token— y se verificó **aparte** que el
   cambio de arnés era neutro: 9 passed antes y después, sin tocar producción.

6. **Un test nació verde con el defecto puesto** (unidad F3): llamaba al doble en vez de al helper.
   Ver la fila de esa unidad. Es la advertencia del brief materializada, y lo que la cerró no fue
   releer el test sino **volcar el DOM**.

## Trampas de herramienta del batch 2

- **Mover un bloque por índice de línea con un centinela flojo aborta, y eso está bien.** El
  primer intento afirmó el centinela contra la línea del `/**` en vez de la del texto y **el
  helper cortó sin escribir**, que es exactamente para lo que está el `assert`. La corrección fue
  imprimir los bytes reales de las líneas frontera antes de reintentar.
- **`tsc` no ve una TDZ.** Mover la derivación de colecciones **debajo** de `useDriveSyncEvents`
  compila limpio y explota en runtime con `Cannot access 'queryCollectionId' before
  initialization`: 13 tests rojos con **un solo** error real. Lo atrapó la suite dirigida, no el
  typecheck.
- **El reporter de vitest silencia `console.log` en la salida redirigida.** Para ver el DOM hay que
  **forzar una aserción que falle** e imprimirlo en el mensaje; un `console.log` desaparece y deja
  creyendo que el probe no corrió.

## Frontera de PR

- Modo: **slice de PR encadenada** (PR 2 de 2). PR 2 consume el booleano de 1.3/1.4 y sin PR 1 no
  puede existir; la estrategia de cadena la resuelve el orquestador.
- Commits del batch 2: `4ccc213` (F1) · `7eeb5af` (A.1) · `dfd4e49` (E) · `ab03754` (F2) ·
  `d9d68f8` (F3).
- Líneas autoradas del batch 2: ~250 additions + ~60 deletions sobre dos archivos de producción y
  dos de test, o sea **por debajo** del presupuesto de 400 de una PR.

---

# Transaccion de correccion (review) — seis unidades atomicas

**Transaccion unica.** Rama `feat/bitacora-usable-y-colecciones`, arbol limpio al arrancar, un
commit por unidad, sin push y sin PR. El delta es de frontend: no hay ninguna unidad que toque
persistencia, asi que `KB_REQUIRE_INTEGRATION=1` no aplica a ninguna de las seis y se declara por
unidad en vez de correrse por inercia.

## Evidencia por unidad de trabajo

### U1 — el fallo de `GET /collections` deja de ser mudo (CRITICAL) · commit `26260ae`

| | |
|---|---|
| **Comando dirigido** | `npx vitest run tests/unit/app/drive-sync-log-page.test.tsx` |
| **Resultado exacto** | **1 archivo, 18 passed**, exit 0 |
| **RED observado** | **2 failed / 16 passed (18), exit 1**, y por las dos razones correctas: `TestingLibraryElementError: Unable to find an accessible element with the role "alert"` —la pantalla era muda— y `AssertionError: expected 2 to be 3`, o sea carga y fallo renderizando el MISMO parrafo |
| **Gates transversales** | `drive-sync-log-page` + `token-ledger` + `token-contrast` + `no-light-mode-tokens` + `no-viewport-height-in-app-shell-pages` + `text-field`: **6 archivos, 61 passed**, exit 0. `tsc --noEmit` exit 0, `next lint` sin warnings |
| **Runtime** | Render real de la composicion (jsdom) con el `QueryClient` propio de la pagina y el `collectionStore` real. **`N/A` para HTTP**: el fallo que se corrige vive en el hook `useCollections`, que es la frontera mockeada, y la query de eventos queda deshabilitada — se assertea `mockApiClient` sin llamadas |
| **Rollback** | revertir la rama `collectionsFailed` del JSX y volver a desestructurar `useCollections()` sin `isError`, mas los dos tests del `describe` "cuando `GET /collections` falla" |

**Frontera declarada**: el estado de CARGA conserva la copy que decidio el batch 2 ("Elegi una
coleccion"), que es una decision con spec propio. U1 solo exige que los tres estados no colapsen, y
el test lo fija comparando los tres textos: si vuelven a ser dos, se pone rojo.

### U2 — "Ultima corrida" deja de afirmarse sobre un subconjunto (CRITICAL) · commit `5d8a4fa`

| | |
|---|---|
| **Comando dirigido** | `npx vitest run tests/unit/app/drive-sync-log-page.test.tsx` |
| **Resultado exacto** | **1 archivo, 21 passed**, exit 0 |
| **RED observado** | **2 failed / 19 passed (21), exit 1**. Asercion citada: `expect(element).not.toBeInTheDocument()` -> `expected document not to contain element, found <section` — el encabezado de corrida montado con un filtro activo |
| **Gates transversales** | 6 archivos, **64 passed**, exit 0. `tsc --noEmit` exit 0, `next lint` limpio |
| **Runtime** | Render real; el filtro se escribe con `userEvent.type` y el bucket con `userEvent.click`, o sea por los controles, no por props. **`N/A` para HTTP** por el mismo motivo que U1 |
| **Rollback** | volver `newestEvent` a mirar solo `cursorStack`, quitar `queryIsNarrowed`, y revertir el bloque del docstring |

**CORRECCION A LA PRESCRIPCION.** El brief nombra los **tres** handlers que vacian la pila. Solo
**dos** producen la mentira: filtro por archivo y bucket sin coleccion **recortan** el conjunto, asi
que `events[0]` pasa a ser el mas nuevo de un subconjunto. El **tamano de pagina no recorta nada**:
vuelve a la primera pagina de la MISMA secuencia, asi que `events[0]` sigue siendo el evento mas
nuevo de verdad y ocultar el encabezado ahi esconderia un dato correcto. La guarda quedo sobre el
FILTRO, no sobre el reseteo de la pila, y va un tercer test
(`test_drive_sync_log_keeps_the_run_header_when_only_the_page_size_changes`) que fija esa frontera.

### U3 — no se afirma el vinculo de una coleccion desconocida (WARNING) · commit `3841228`

| | |
|---|---|
| **Comando dirigido** | `npx vitest run tests/unit/app/drive-sync-log-page.test.tsx` |
| **Resultado exacto** | **1 archivo, 23 passed**, exit 0 |
| **RED observado** | **1 failed / 22 passed (23), exit 1**. Asercion citada: `expect(element).not.toBeInTheDocument()` -> `expected document not to contain element, found <p` — con la activa en `col-que-ya-no-existe` la pantalla afirmaba que esa coleccion no tiene carpeta vinculada |
| **Gates transversales** | 5 archivos de guards, **43 passed**, exit 0. `tsc --noEmit` exit 0, `next lint` limpio |
| **Runtime** | Render real con el store poblado con un id ausente del conjunto resuelto — el caso de acceso revocado / coleccion borrada / id persistido. **`N/A` para HTTP**: se assertea que no se pide nada |
| **Rollback** | quitar `activeCollectionIsKnown` y volver la condicion a `activeCollectionId !== null`, mas los dos tests del `describe` correspondiente |

La mitad anti-regresion (`..._still_explains_a_known_active_collection_without_a_folder`) existe
porque borrar la explicacion entera tambien pasaria el primer test.

### U4 — el mutante vivo de la guarda del refresco (WARNING) · commit `ef9cad8`

| | |
|---|---|
| **Comando dirigido** | `npx vitest run tests/unit/app/drive-sync-log-page.test.tsx` |
| **Resultado exacto** | **1 archivo, 25 passed**, exit 0 |
| **RED observado** | Es una unidad de MUTACION: el codigo de produccion ya era correcto, asi que el rojo se produce con el mutante. `disabled={!queryCollectionId}` -> `disabled={!activeCollectionId}` (un token) con `tsc --noEmit` **exit 0** —no muere por tipo ni por sintaxis— da **1 failed / 24 passed (25), exit 1**, y el que falla es exactamente `test_drive_sync_log_refresh_is_disabled_when_the_active_collection_is_not_linked`. **Los 24 restantes pasan**, o sea que antes de esta unidad el mutante sobrevivia la suite entera |
| **Reversion de la mutacion** | `cp` desde backup, jamas `git checkout --`. md5 verificado las **dos** veces: `f7d8f3f44a3152ab1b8c127db23bd77b` antes de mutar y despues de revertir, con `git status` mostrando solo el archivo de tests modificado |
| **Runtime** | Render real; el boton se acciona con `userEvent.click`. **`N/A` para HTTP**: la conducta que se fija es justamente que NO se emita la peticion |
| **Rollback** | quitar el `describe` "la guarda del refresco con una activa no vinculada" y revertir el parrafo del docstring |

### U5 — `/sources` verificado por conducta, no por barrido sintactico (WARNING) · commit `4e8244e`

| | |
|---|---|
| **Comando dirigido** | `npx vitest run tests/unit/app/sources-page.test.tsx tests/unit/app/drive-sync-log-page.test.tsx` |
| **Resultado exacto** | **2 archivos, 44 passed**, exit 0 |
| **RED observado** | Tambien por mutacion, y la mutacion esta DISENADA para evadir el barrido: `/sources` filtrando por `["has","linked","drive","folder"].join("_")`, o sea sin la cadena literal en ningun lado (`grep -c has_linked_drive_folder` sobre el archivo mutado = **0**). `tsc --noEmit` **exit 0**. Resultado: **`drive-sync-log-page.test.tsx` PASA** —el barrido sintactico sobrevive el mutante entero— y `sources-page.test.tsx` da **3 failed / 41 passed (44)**, los dos tests nuevos mas `test_sources_page_selecting_a_different_project_updates_the_store`, que solo cae porque el fixture ahora es honesto |
| **Reversion de la mutacion** | `cp` desde backup; md5 `118a44599b0bcc942c20b2b14be95ec5` verificado antes y despues, con `git status` mostrando solo el archivo de tests |
| **Runtime** | Render real de `/sources` con el conjunto mixto, y cambio de coleccion por `userEvent.selectOptions` verificando que el store recibe `proj-2`. **`N/A` para HTTP**: los hooks de datos estan mockeados en la frontera del modulo, que es la convencion de ese archivo |
| **Rollback** | quitar el `describe` "el selector conserva el conjunto resuelto completo" y devolver `COLLECTIONS` al literal sin tipar |

El fixture compartido pasa a estar **tipado** como `CollectionInfo[]` en vez de forzado con
`as unknown as`, y queda **mixto a proposito**: con una coleccion sin carpeta en el conjunto por
defecto, cualquier filtrado en `/sources` rompe tambien tests que ya existian. El escenario del spec
queda con las dos verificaciones nombradas por separado.

### U6 — el stub de extremo a extremo vuelve al contrato vigente (SUGGESTION) · commit `6887196`

| | |
|---|---|
| **Comando dirigido** | `npx tsc --noEmit -p tsconfig.e2e-check.json` (tsconfig acotado, temporal) |
| **Resultado exacto** | **0 errores** en todo el arbol `tests/e2e` |
| **RED observado** | Con el parametro ya tipado como `CollectionInfo[]` y el campo todavia ausente: **2 errores**, `tests/e2e/fixtures/mock-backend.ts(425,5)` y `(426,5)`, los dos `error TS2741: Property 'has_linked_drive_folder' is missing in type '{ id: string; name: string; }' but required in type 'CollectionInfo'`. Que el conteo total del arbol sea exactamente 2 prueba ademas que el tipo nuevo no arrastra dano colateral |
| **Runtime** | **Suite Playwright real**: `npx playwright test` sobre un `next build` + `next start` de verdad, con Chromium. **18 passed / 1 skipped (19)**, exit 0, 2,4 min. Es la unica unidad de la transaccion con frontera de runtime, y esta es su evidencia ejecutada: el stub nuevo viaja por las rutas de `auth.ts` que casi todos los specs usan |
| **Rollback** | devolver el parametro al literal `Array<{ id: string; name: string }>` y quitar el campo de las dos colecciones por defecto |

**DESCUBRIMIENTO, y corrige un supuesto del brief.** El brief dice que el campo "en los tipos no es
opcional", sugiriendo que el typecheck cubriria la deriva. **No la cubre**: `tsconfig.json` tiene
`"exclude": ["node_modules", "tests/e2e"]`, asi que `npm run typecheck` **no mira un solo archivo de
e2e** y el tipo nuevo no lo sostiene ningun gate del repo. Por eso el RED hubo que producirlo con un
tsconfig acotado creado para la ocasion y borrado despues, y por eso la limitacion queda escrita en
el propio archivo, donde la va a leer el proximo que lo toque. **Extender el gate a `tests/e2e` es
una decision de proceso y queda fuera de esta transaccion.**

## Suite completa del frontend — una vez, al final

`npx vitest run` desde `apps/frontend`, sin coverage:

- **171 Test Files passed (171)**, **1696 passed | 2 skipped (1698)**, exit 0, 219,80 s.
- **Conteo de archivos verificado, no asumido**: `npx vitest list` colecta **171** archivos unicos, y
  la suite reporta **171** — o sea que ninguno se quedo sin arrancar. Es el chequeo que existe porque
  una corrida de vitest puede salir verde con archivos enteros que nunca empezaron.
- `node -p "process.cwd()"` devolvio la ruta con la letra de unidad en **mayuscula**, que es la
  condicion que en este repo ya produjo cero workers con exit 0.

`tsc --noEmit` y `next lint` quedan en exit 0 y sin warnings despues de la ultima unidad.

## Suite de extremo a extremo — una vez, por U6

`npx playwright test` desde `apps/frontend`, con el `webServer` haciendo `npm run build && npm run
start` de verdad: **18 passed / 1 skipped (19)**, exit 0, 2,4 min. Los 19 tests aparecen numerados en
la salida (`[1/19]` a `[19/19]`), asi que ninguno se quedo sin arrancar. Es la unica evidencia de
runtime de la transaccion, y corresponde a U6: las otras cinco unidades no tienen frontera de
runtime, por eso su `N/A` va con el motivo en la fila.

## Lo que NO se cerro

Nada de lo prescrito quedo sin aplicar. Las dos desviaciones respecto del brief estan arriba, en la
unidad que las produce: el tamano de pagina fuera de la guarda de U2, y el gate de typecheck que no
alcanza a `tests/e2e` en U6.
