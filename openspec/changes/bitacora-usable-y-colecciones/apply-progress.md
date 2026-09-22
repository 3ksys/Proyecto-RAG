# apply-progress — bitacora-usable-y-colecciones

**Batch 1 (PR 1)** — fases 1 a 4 + adenda A.2. **Carril Medio. Modo TDD estricto.**
Rama `feat/bitacora-usable-y-colecciones`, desde `dev` actualizado (`b3b1222`). Sin push, sin PR.

Fases 5 y 6 (batch 2) **NO** entran acá y siguen en `[ ]`.

---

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
