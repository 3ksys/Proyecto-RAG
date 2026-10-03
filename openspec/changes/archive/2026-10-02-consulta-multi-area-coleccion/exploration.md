# Exploración: consulta-multi-area-coleccion (carril Grande)

> Transcripción del artefacto Engram `sdd/consulta-multi-area-coleccion/explore` (#2943). El agente
> de exploración no tenía herramienta de escritura; el orquestador lo volcó a archivo sin cambios de
> contenido. Las decisiones de producto (P1–P9) se registran abajo a medida que el usuario las toma.

## Estado actual (con file:line)

- **Borde:** `QueryRequest.scope_kind`/`area_id` (`api/schemas/query.py:94-104`). `require_scope()`
  (`api/dependencies/rbac.py:414-479`) lee el body en `_resolve_conversation_scope`
  (`rbac.py:341-411`): sin `scope_kind` → General; forma ilegal → 403 (no 422).
- **Dominio:** `ConversationScope(kind, area_id)` (`domain/value_objects/scope.py:59-150`), espejo
  del CHECK `conversations_scope_shape`.
- **Autorización:** `RbacService.authorize_scope` (`application/services/rbac.py:220-308`):
  General → `profile.collection_ids`; área → `area in profile.area_collection_ids` o 403; devuelve el
  conjunto. Admin NO saltea pertenencia.
- **Resolución:** `identity_adapter.py:139-159`: `level_area_access(area_id, sensitivity)` ×
  `collections(id, area_id, sensitivity)`. `collections_area_sensitivity_uq` (migración
  `b5c6d7e8f9a0:155`) hace biyectiva (área, sensibilidad) ↔ colección.
  `AccessProfile.area_collection_ids: Mapping[area, tuple[ids]]` (`ports/identity_port.py:61-113`);
  clave ausente = 403, `()` = 200 con 0 chunks. D7: los collection ids NO viajan en `/me`.
- **Retrieval:** `PgVectorRetrievalAdapter` filtra `collection_id = ANY(CAST(:cids AS uuid[]))`
  (`retrieval_adapter.py:15,72`). La RLS de chunks/sources es SOLO por org (migración `b3c4d5e6f7a8`,
  `:116-136`). El filtro por carpeta es de aplicación y ya acepta N colecciones: **el retrieval no
  cambia**.
- **Router:** `query.py:397-402` pasa `authorized.collection_ids` tal cual. El follow-up (`:353-366`)
  no compara el scope pedido contra el persistido. Una conversación nueva persiste
  `scope=authorized.scope` y `collection_id=None` (`:336,348`).
- **Persistencia:** la migración `20260903_0002_b5c6d7e8f9a0:299-320` agrega
  `scope_kind text NOT NULL DEFAULT 'general' CHECK IN ('area','general')`, `area_id uuid NULL` con FK
  compuesta `(area_id, org_id) → areas` y el CHECK `conversations_scope_shape`. Puntos del
  repositorio (`conversation_repository.py`):
  - INSERT `:266-269`;
  - listado con LEFT JOIN `areas` para `area_name`, `:425-427`;
  - detalle `:596-597`;
  - PATCH RETURNING `:493-501`;
  - copia de share `:655-657` (preserva el scope);
  - delete `:568`.
- **`GET /collections`** (`api/routers/projects.py:39-60`): solo `id, name, has_linked_drive_folder`
  del conjunto resuelto; no expone área ni sensibilidad. `/me` expone
  `area_access[{area_id, area_name, sensitivities, is_own_area}]`, así que el frontend YA puede armar
  pares (área, sensibilidad) sin ids.
- **Frontend:**
  - `ChatScope` es single (`lib/chat/scopeSelection.ts:20-22`).
  - Cambiar el alcance en una conversación existente abre un chat nuevo (`:67-80`).
  - La URL lleva `?scope=area&area_id=`.
  - `AreaScopeSelector` es single-select y vive en `ChatScopeBar`.
  - La etiqueta de cada fila es `Todas` o `area_name` (`ConversationListItem.tsx:49-81`).
  - Ya existe `CollectionMultiSelector.tsx`, reutilizable.
- **Precedente fail-closed multi:** `authorize_admin_subject_many` (`rbac.py:180-218`): lista vacía
  → 403, dedupe, cada id ajeno → 403, "NUNCA una intersección silenciosa". El estilo del código es
  rechazar, no descartar.

## Requerimientos (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`)

| Sección | Qué dice |
|---|---|
| §1 Reglas (l.48-51) | Se consulta un área puntual o General |
| UC-A4 (l.77-81) | Un área queda limitada a las carpetas habilitadas del Nivel |
| UC-A5 (l.83-87) | General cruza todo "sin necesidad de elegir una por una" |
| §5.2 (l.277) | P/R/C son booleanos independientes |
| §5.3 (l.289-297) | General vacío queda sin resolver |
| §6.5.3 (l.551-553) | General es un valor persistido |
| §6.5.4 (l.591-592) | El selector "persiste durante la conversación", lo que implica que el scope almacenado manda |

Nada sobre elegir varias áreas ni elegir carpetas: **es alcance nuevo de producto.**

## Specs normativos (conteo de matches)

| Spec | Matches | Detalle |
|---|---|---|
| general-query-scope | 12 | 4 requirements |
| chat-query | 58 | single-select `:2012`, `-en-una-consulta-nueva` `:2067`, `-en-una-conversacion-existente` `:2107`, `el-chat-no-ofrece-ningun-control-de-coleccion` `:2186`, `sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` `:1722` |
| conversation-endpoints | 87 | `compartir-...-scope-declarado-de-la-fila-origen` `:1214`, `toda-ruta-de-require-scope-declara-su-scope` `:1495` |
| query-answering | 26 | |
| conversation-persistence | 16 | |
| api-endpoints | 10 | |
| frontend-app-shell | 7 | |
| custom-spans-llm-rag | 3 | `scope.area_id` en el span |
| frontend-home | 3 | |
| frontend-auth | 2 | |
| identity-provisioning | 2 | |
| personal-projects | 2 | |
| rbac-authorization | 2 | |
| frontend-e2e | 1 | |

Relacionados: semantic-retrieval `filtra-conjunto-de-colecciones-explicito`, hybrid-search-fusion
`la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion`, rls-multitenancy
`politicas-rls-por-org-y-coleccion`.

## Tests (no corridos: Docker caído)

- **Integración:** `test_query_endpoint`, `test_query_persists_turn`,
  `test_conversation_endpoints`, `test_conversation_persistence_rls`, `test_conversation_sharing`,
  `test_conversations_migration`, `test_mvp1_access_model`, `test_area_deletion`,
  `test_areas_catalog`, `test_api_endpoints`, `test_b3_e2e`, `test_personal_projects_endpoints`,
  `test_personal_projects_migration`, `test_collections_rename_downgrade_guard`.
- **Unit guards:** `test_conversation_scope` (LEGAL_KINDS contra el texto de la migración),
  `test_require_scope_scope_declaration`, `test_require_dependency`, `test_endpoint_schemas`,
  `test_conversation_repository_port`, `test_conversation_identity_axis`.
- **Frontend:** 38 archivos referencian `scopeKind` o `AreaScopeSelector`.

## Enfoques de persistencia

| Enfoque | Pros | Contras | Esfuerzo |
|---|---|---|---|
| 1. Tabla hija `conversation_scope_folders(conversation_id, org_id, owner_user_id, area_id, sensitivity)` + `scope_kind` ampliado | FK compuesta a `areas` (mantiene la guarda de borrado de área), integridad, consultas | RLS nueva; share y delete deben copiar y cascadear; más joins en el listado | Alto |
| 2. Columna array/jsonb en `conversations` | Una migración chica | Pierde la FK, rompe `test_area_deletion`, deja filas mentirosas tras borrar un área | Medio |
| 3. Híbrido: par actual + tabla hija solo para multi | — | Dos representaciones de lo mismo | — (no recomendado) |

Recomendación del explorador:
- **Enfoque 1.**
- Seleccionar por **par (area_id, sensibilidad)** y no por collection_id.
- Autorización **fail-closed por rechazo (403)**.
- En el follow-up, **el scope almacenado manda**, re-autorizado contra los grants actuales.

## Riesgos

- "El almacenado manda" exige autorizar después de leer la fila. Hoy `require_scope` corre antes de la
  transacción, así que cambia el orden documentado en `query.py:10-36`.
- Cambia la semántica de las filas legacy `area` si la selección se congela en una lista.
- Revocación entre turnos: rechazar toda la consulta o descartar la carpeta revocada.
- El span `scope.area_id` (custom-spans-llm-rag) pasa a ser una lista.
- MUSTs que se invierten: el selector single-select y `el-chat-no-ofrece-ningun-control-de-coleccion`.
  Hay que grepear todos los specs listados.

## Candidatos a agrupar en este ciclo (regla 5)

- Dropear `conversations.collection_id` (nullable, sin escritor; `query.py:95-98`).
- §5.6: revocación de conversaciones compartidas.
- §5.3: General con conjunto vacío.
- Fijar proyectos (§6.5.3, requiere schema).

No hay otros cambios abiertos en `openspec/changes`.

## Preguntas de producto abiertas

| Id | Pregunta |
|---|---|
| P1 | Identificador: par (área, sensibilidad) o collection_id |
| P2 | "Área sin recortar carpetas": dinámico (lo que el nivel tenga hoy) o lista congelada. Define también qué son las filas legacy `area` |
| P3 | Carpeta no autorizada en la petición: 403 a toda la consulta o descartarla |
| P4 | Revocación entre turnos: rechazar o responder con lo que quede |
| P5 | Follow-up: manda el scope almacenado, error por discrepancia, o scope por turno |
| P6 | General: sigue siendo un modo propio o es "todo seleccionado"; si se selecciona todo, se guarda como General o como lista |
| P7 | Etiqueta de sidebar y header para una selección múltiple |
| P8 | Selección mixta: área A completa + una carpeta de B; elegir una carpeta, ¿implica su área? |
| P9 | Cards del inicio y URL: siguen siendo entradas de un área o la URL codifica listas |

## Decisiones del usuario

- **P2 (2026-10-02): dinámico.** Un área sin carpetas marcadas busca en las carpetas que el nivel del usuario tenga habilitadas EN CADA MOMENTO (se resuelve en cada consulta, nunca se congela). Las filas legacy `area` conservan su significado.

- **P8 (2026-10-02): selección mixta permitida.** Por cada área se elige "toda el área" (dinámico, P2) o un subconjunto de sus carpetas (Público interno / Restringido / Confidencial, solo las que el nivel habilita). Marcar una carpeta suelta incluye esa área únicamente en esa carpeta. Se pueden combinar áreas completas y carpetas sueltas de otras áreas en la misma consulta.
- **P6 (2026-10-02): "Todas" (General) sigue siendo un modo propio y dinámico.** Abarca todo lo que el nivel habilita en cada momento, incluidas áreas asignadas después. Marcar a mano todas las áreas se guarda como esa selección, NO como General. En la UI "Todas" va arriba y es excluyente: elegirla desmarca el resto, y marcar cualquier área o carpeta la desmarca.
- **P5 (2026-10-02): la selección queda atada a la conversación y no se puede modificar.** Las repreguntas usan siempre la selección persistida; el backend la lee de la fila y la re-autoriza en cada pregunta, sin confiar en el scope que mande el cliente. En una conversación existente el selector es de solo lectura (muestra la selección, no permite editarla); para otro alcance se abre una consulta nueva. Reemplaza el comportamiento actual en el que cambiar el área en una conversación existente navegaba a un chat nuevo.
- **P4 (2026-10-02): revocación entre turnos = degradar y avisar.** Si a mitad de la conversación se pierde acceso a una carpeta marcada explícitamente, se responde con lo que todavía es visible y la respuesta avisa cuántas carpetas de la selección ya no están disponibles. Si no queda NINGUNA carpeta, la consulta se rechaza con un mensaje claro (nunca una respuesta vacía con apariencia de válida).
- **P7 (2026-10-02): etiqueta de sidebar y encabezado.** Una sola área completa → su nombre (como hoy). Un área con carpetas sueltas → "Área · Carpeta[, Carpeta]" (ej. "Customer Success · Confidencial"). Varias entradas → la primera + contador (ej. "Tecnología + 2"), con el detalle completo en un tooltip y en el selector de solo lectura del encabezado. General sigue mostrando "Todas".
- **P9 (2026-10-02): las cards del inicio no cambian.** Cada card abre una consulta nueva con su única área preseleccionada ("General" → Todas). Antes de la primera pregunta se pueden sumar áreas o carpetas en el selector. La URL sigue llevando solo el área de entrada (`?scope=area&area_id=`); las selecciones múltiples no viajan en la URL.
- **P1 (orquestador, técnica): la selección se expresa por pares (area_id, sensibilidad), no por collection_id.** Es lo que `/me` ya expone, respeta D7 (los collection ids no viajan al cliente) y el servidor lo mapea con la biyectividad de `collections_area_sensitivity_uq`.
- **P3 (orquestador, técnica): una selección INICIAL con una carpeta o área no autorizada se rechaza entera con 403**, como `authorize_admin_subject_many` (nunca intersección silenciosa). La UI solo ofrece lo habilitado, así que esto solo ocurre ante un cliente manipulado. Distinto de P4: allí la carpeta era válida al empezar y se revocó después.

## Alcance agrupado (regla 5, decidido 2026-10-02)

- **Dropear `conversations.collection_id`** (columna sin escritor; `query.py:95-98`), en la misma migración.
- **§5.6 de requerimientos: revocación RETROACTIVA de conversaciones compartidas.** Decisión del usuario: en cada lectura de una conversación recibida se re-evalúa el acceso del receptor. Un turno cuyas citas provienen de alguna carpeta que el receptor ya no puede ver se oculta con un aviso ("contenido no disponible con tu acceso actual"); si no puede ver ninguna, la conversación entera queda bloqueada con ese mensaje. Reemplaza el modelo de snapshot vigente (compartir por copia sin re-evaluación). Coherente con P4/P5: las repreguntas también se re-autorizan contra el acceso actual.
- Fuera de alcance: fijar proyectos (§6.5.3) y General con conjunto vacío (§5.3).
- **Q1 del propose (2026-10-02): la revocación retroactiva aplica a TODAS las conversaciones, recibidas y propias.** Al leer cualquier conversación se re-evalúa el acceso actual del lector; los turnos cuyas citas vienen de carpetas que ya no puede ver se ocultan con aviso.
- **Q2 del propose (2026-10-02): turnos anteriores al cambio = derivar la carpeta desde la fuente.** Se resuelve la carpeta de origen a partir del documento citado (source_url) y su carpeta actual. Si no se puede determinar con certeza (documento borrado, o mismo source_url en más de una carpeta), el turno se OCULTA: nunca se muestra algo que no se pudo autorizar.
- **Q3 de spec/design (2026-10-02): título de una conversación bloqueada = título original + "(Conversación no disponible)".** La conversación sigue listada (se puede abrir el aviso y borrar). Decisión informada del usuario: el título original, derivado de la primera pregunta, queda visible aunque esa pregunta esté oculta; se aceptó ese trade-off frente al título neutro recomendado.
- **Q2 aclarada (2026-10-02): un documento borrado DESPUÉS de la migración NO oculta el turno.** El backfill fija la carpeta de origen; el turno sigue visible mientras el lector pueda ver esa carpeta, y se oculta si pierde el acceso o si la carpeta se borra. Solo los documentos ya inexistentes al migrar (o ambiguos) dejan el turno oculto. Coincide con D6 y con el delta de spec.
- **Q4 del 4R (2026-10-02): RESILIENCE-001 (rollback) se resuelve con la opción B.** Se mantiene el borrado de `conversations.area_id`/`collection_id` en la misma entrega (convención del repo: solo se deploya a dev, sin datos productivos), y se compensa con: runbook de fix-forward (nunca revertir la imagen tras migrar; límites del downgrade documentados), `lock_timeout` en la migración, y deploy en una ventana sin uso avisada. Si el cambio fuera a producción antes de esa ventana, correspondería expand/contract.
