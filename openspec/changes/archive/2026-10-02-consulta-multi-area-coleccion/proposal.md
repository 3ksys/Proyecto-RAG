# Proposal: consulta-multi-area-coleccion

> Carril **Grande**: migración (tabla hija, drop de `conversations.collection_id`), autorización
> nueva sobre N entradas, RLS nueva y revocación retroactiva de toda conversación (propia y
> recibida). Artefactos en español
> neutro. Las decisiones P1–P9 y el alcance agrupado de `exploration.md` son **finales**
> (usuario, 2026-10-02) y no se reabren.
>
> **Trazabilidad al PRD** (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`):
> §1 (l.48-51) solo habla de "un área puntual o General"; UC-A4 (l.77-81) limita un área a las
> carpetas habilitadas del Nivel; UC-A5 (l.83-87) define General; §6.5.4 (l.591-592) dice que el
> selector "persiste durante la conversación"; §5.6 (l.313-322) deja abierta la elección
> snapshot/retroactiva. **Elegir varias áreas y elegir carpetas es alcance de producto NUEVO**: el
> PRD no lo menciona.

## Intent

El selector de Colección que se retiró nunca filtró nada. Hoy el usuario elige **una** área o
General, y no puede acotar a varias áreas ni a carpetas (Público interno / Restringido /
Confidencial). El pedido es acotar por áreas y carpetas, con la selección atada a la conversación.

## Scope

### In Scope

1. **Modelo de alcance**: `General` (modo propio, dinámico, P6) | **selección** de entradas
   `{area_id, sensitivities: todas-dinámicas | subconjunto explícito}` (P2, P8). En el cable viajan
   pares `(area_id, sensibilidad)`, **nunca** `collection_id` (P1, D7); el servidor los mapea por
   `collections_area_sensitivity_uq`. El retrieval no cambia (ya acepta N colecciones).
2. **Autorización**:
   - Selección inicial con cualquier entrada no autorizada → **403 entero**, sin intersección
     silenciosa (P3, precedente `authorize_admin_subject_many`, `rbac.py:180-218`).
   - En repreguntas, el alcance **se lee de la fila** y se re-autoriza contra los grants
     **actuales** en cada pregunta; el del cliente se ignora (P5).
   - Revocación entre turnos → se responde con lo visible y se avisa cuántas carpetas ya no están;
     sin ninguna → rechazo claro (P4).
   - **Riesgo arquitectónico principal**: autorizar después de leer la fila invierte el orden
     documentado en `api/routers/query.py:10-36` (paso 0 `require_scope()` antes de abrir la
     transacción). La guarda de costo (autorizar antes de generar) MUST sobrevivir.
3. **Persistencia** (enfoque 1 de la exploración): tabla hija con FK compuesta a `areas`, RLS
   owner-scoped, copia en share y cascada en delete. Migración legacy: `general` sigue general; una
   fila `area` → una entrada "toda el área, dinámica" (mismo significado, P2). Drop de
   `conversations.collection_id` en la misma migración.
4. **§5.6 retroactiva en TODA conversación** (propia y recibida, Q1): en cada lectura se
   re-evalúa el acceso ACTUAL del lector. Un turno con citas de carpetas que el lector ya no puede
   leer se oculta con aviso; si no queda ninguno visible, la conversación se bloquea. Reemplaza el
   snapshot. **Turnos legacy** (Q2): la carpeta de origen se deriva de la fuente citada
   (`source_url` → su carpeta actual); si no se puede determinar con certeza (fuente borrada, o el
   mismo `source_url` en más de una carpeta), el turno se **oculta** (fail-closed).
5. **Frontend**: multiselección "Área de consulta" (Todas excluyente arriba; por área completa o
   carpetas; solo carpetas habilitadas, desde `/me.area_access`), selector de solo lectura en
   conversaciones existentes, etiquetas P7, cards de Home y URL sin cambios (P9).
6. **Observabilidad**: `scope.area_id` del span pasa a lista (`custom-spans-llm-rag`).

### Out of Scope

| No-goal | Razón |
|---|---|
| Fijar proyectos (§6.5.3) | Decidido fuera de este ciclo |
| General con conjunto vacío (§5.3) | Decidido fuera de este ciclo |
| Generar follow-ups reales | No pedido |
| Enlace a `/project-assistant` | No pedido |
| Selección múltiple en la URL | P9 |

## Aclaraciones contra el árbol (contradicciones con el brief)

- **C1. Falta un spec en la lista de la exploración, y es el que más se invierte.**
  `conversation-sharing-area-level §compartir-es-snapshot-y-el-riesgo-esta-aceptado` (`:154-180`)
  dice "MUST NOT implementarse revocación retroactiva en este ciclo (§5.6, decisión de producto
  tomada)", con el escenario `test_shared_conversation_survives_recipient_level_change`.
  `conversation-endpoints:1260-1263` lo cita. La decisión del usuario lo revierte; entra como
  capability modificada.
- **C2. Los turnos NO guardan la procedencia por carpeta.** `sources` es
  `[{source_url, chunk_index}]` (`rag/nodes/generator.py:74`), jsonb en `conversation_messages`
  (`versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py:161`), copiado verbatim al
  compartir (`conversation_repository.py:1150`). §5.6 exige persistir la colección de origen por
  turno (server-side, D7). Los **turnos legacy** no la tienen: se derivan por fuente o se ocultan
  (Q2, resuelta).
- **C3. La RLS no puede imponer §5.6 tal como está**: chunks/sources solo filtran por org
  (`b3c4d5e6f7a8:116-136`), y la RLS de conversaciones es por dueño. El ocultamiento es de
  aplicación, en lectura, salvo que design proponga otra cosa.
- **C4. El pipeline RAG no usa historial** (ningún match de `history` en `rag/`): un turno oculto no
  puede filtrarse por la repregunta. Si eso cambia, §5.6 debe cubrirlo.
- **C5.** `conversations.collection_id` no viaja en el cable (`api/schemas/conversations.py:92`);
  el drop es interno (entidad, repositorio, share, guards de migración).

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?**
   - Cambiar el área dentro de una conversación existente (hoy navega a un chat nuevo,
     `lib/chat/scopeSelection.ts:67-80`): pasa a solo lectura y se abre "Nueva consulta".
   - El receptor de una compartida pierde la garantía de snapshot (buscado, C1).
   - **En sus propias conversaciones**, el usuario deja de ver los turnos cuyas citas vienen de
     carpetas que su Nivel ya no habilita; hoy los ve siempre (Q1).
   - Turnos legacy cuya fuente se borró o cuyo `source_url` está en más de una carpeta quedan
     ocultos aunque el usuario los viera hasta ayer (Q2, fail-closed).
   - Una selección múltiple armada antes de preguntar se pierde al recargar (no está en la URL, P9).
   - Filas legacy: nada; una área completa se etiqueta igual que hoy.
2. **¿Qué async resuelve con el componente desmontado?** El `POST /query` del primer turno: si el
   usuario abrió otra conversación o "Nueva consulta", el éxito NO puede navegar ni escribir la
   selección de la pantalla nueva. Guardar por id de conversación/intención, nunca en un
   `onSuccess` de nivel hook. También: la lectura de una compartida que vuelve bloqueada.
3. **¿Qué controles navegan a la URL que este cambio congela?** Cards de Home, "Nueva consulta",
   ítems del sidebar. Con la URL fija en el área de entrada, estando en
   `/chat?scope=area&area_id=X` con áreas sumadas, un `<Link>` a esa misma URL **no cambia
   estado** y la selección no se resetea. El reset MUST colgar de la intención de navegación, no
   del cambio de URL.

## Capabilities

### New Capabilities
- `query-scope-selection`: forma de la selección, mapeo par→colección, 403 inicial,
  re-autorización por pregunta y degradación con aviso.

### Modified Capabilities

| Spec | Qué cambia |
|---|---|
| `chat-query` | **Se invierten**: `selector-area-de-consulta-single-select` (`:2012`), `...-en-una-consulta-nueva` (`:2067`), `...-en-una-conversacion-existente` (`:2107`, de navegar a solo lectura), `el-chat-no-ofrece-ningun-control-de-coleccion` (`:2186`), `sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve` (`:1722`, P7) |
| `general-query-scope` | `el-scope-de-conversacion-es-un-valor-persistido` (`:26`), `la-autorizacion-de-scope-es-explicita-y-fail-closed` (`:103`) |
| `conversation-endpoints` | **Se invierte** `compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen` (`:1214`); `toda-ruta-de-require-scope-declara-su-scope...` (`:1495`); la lectura del detalle (propia y recibida) oculta turnos y bloquea |
| `conversation-sharing-area-level` | **Se invierte** `compartir-es-snapshot-y-el-riesgo-esta-aceptado` (`:154`) → retroactiva (C1) |
| `conversation-persistence`, `query-answering`, `api-endpoints` | Tabla hija, procedencia por turno, orden de pasos, contrato de `/query` |
| `rls-multitenancy`, `rbac-authorization` | RLS de la tabla hija; autorización multi |
| `frontend-app-shell`, `frontend-home`, `frontend-e2e`, `frontend-auth` | Selector, etiquetas, cards sin cambios, e2e |
| `custom-spans-llm-rag` | `scope.area_id` como lista |
| `identity-provisioning`, `personal-projects` | Solo si sus citas de scope cambian (grepear) |
| `semantic-retrieval`, `hybrid-search-fusion` | Sin cambio de comportamiento esperado; verificar citas |

## Approach

Backend: tipo de dominio de selección + `scope_kind` ampliado; autorización en dos momentos
(dependencia para la inicial, re-autorización tras el paso 4c para la repregunta, antes de
generar); procedencia por turno escrita junto al turno; filtro de turnos en la lectura de toda
conversación, con derivación fail-closed para los turnos legacy. Frontend: selector multi (reusar `CollectionMultiSelector` si su tipo, hoy atado a
Fuentes, se generaliza; si no, molécula nueva), solo lectura en conversación existente.

## Affected Areas

| Área | Impacto |
|---|---|
| `apps/backend/src/mobeats_kb/api/{routers/query.py,schemas/query.py,dependencies/rbac.py}` | Modified |
| `.../application/services/rbac.py`, `domain/value_objects/scope.py`, `ports/identity_port.py` | Modified |
| `.../infrastructure/persistence/postgres/{conversation_repository.py,versions/<nueva>}` | Modified/New |
| `.../rag/nodes/generator.py` (procedencia), spans | Modified |
| `apps/frontend/lib/chat/scopeSelection.ts`, `AreaScopeSelector`, `ChatScopeBar`, `ConversationListItem.tsx`, `CollectionMultiSelector.tsx` | Modified |
| Tests listados en la exploración (14 de integración, 6 guards unit, 38 archivos frontend) | Modified |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Reordenar la autorización deja una ventana que genera sin autorizar | Media | Re-autorización antes del paso 5, test por cada rama y mutación sobre la guarda |
| Fuga por intersección silenciosa en la selección inicial | Media | 403 entero, tests por entrada ajena/vacía, mutación |
| §5.6 sin procedencia en turnos legacy muestra de más | Media | Q2: derivar solo con certeza, si no ocultar; tests por fuente borrada y por `source_url` repetido |
| Ocultar turnos propios sorprende al usuario (pierde historial visible) | Media | Aviso explícito por turno y en la conversación bloqueada; decidido por el usuario (Q1) |
| Re-evaluar acceso en cada lectura encarece el detalle y el listado | Media | Medir en design; el conjunto resuelto ya se calcula por request |
| Filas legacy cambian de significado | Baja | Migración "toda el área, dinámica" + test de equivalencia de colecciones resueltas |
| Guarda de borrado de área (`test_area_deletion`) pierde efecto | Media | FK compuesta en la tabla hija |
| Reset de selección invisible con `<Link>` a la misma URL | Media | Pregunta 3; test e2e |

## Rollback Plan

- **Fix forward, no rollback** (RESILIENCE-001, opción B; decisión Q4 en `exploration.md`). El
  procedimiento operativo vive en `docs/setup/consulta-multi-area-coleccion-deploy-runbook.md`: medir el backfill antes (tarea 2.5), deploy en una
  ventana sin uso avisada, y **nunca** volver a la imagen anterior después de que la migración
  commiteó (código viejo contra schema nuevo; `/health` no lo detecta). Un fallo transitorio se
  reintenta; un bug se corrige con un commit nuevo.
  (Antes: "Revertir el PR" + downgrade.)
- La migración fija `lock_timeout = 5s` en los dos sentidos: bloqueada por una transacción larga,
  falla rápido y se revierte entera en vez de encolar todo el tráfico detrás de sus locks.
- El downgrade **no** es la vía de recuperación. **Se niega** (patrón
  `test_collections_rename_downgrade_guard`) si hay filas no representables como
  `(scope_kind, area_id)`: varias entradas o subconjunto de carpetas, y el mensaje apunta al
  runbook. Si todas son representables, reconstruye el par desde la tabla hija.
- `conversations.collection_id` vuelve nullable y **vacía**: los valores legacy se pierden. Se
  declara; no hay lector semántico (C5).
- La procedencia por turno se descarta en el downgrade; el snapshot vuelve a regir.

## Dependencies

- Docker arriba (`docker version`) y `KB_REQUIRE_INTEGRATION=1`.
- Entrega: **un solo PR con `size:exception`** (regla vigente del usuario).

## Open technical questions (para design)

| # | Pregunta |
|---|---|
| T1 | Dónde vive la re-autorización: dependencia en dos fases o servicio llamado tras 4c; cómo se documenta el nuevo orden |
| T2 | Procedencia: columna `uuid[]` por turno, `collection_id` dentro de cada entrada de `sources` o tabla. Legacy: derivar en lectura o backfill en la migración (la regla de Q2 fija el resultado, no el mecanismo); un backfill congela la carpeta de hoy, la derivación en lectura sigue a la carpeta actual |
| T3 | Imposición de §5.6: filtro de repositorio con el conjunto resuelto o política RLS |
| T4 | Forma del body de `/query`, tope de entradas, dedupe, 403 vs 422 ante forma ilegal (hoy 403) |
| T5 | Valor de `scope_kind` ampliado y guard `LEGAL_KINDS` contra el texto de la migración |
| T6 | Proyección del listado para etiquetas P7 sin N+1 |
| T7 | Forma del aviso de degradación (P4) en la respuesta y si se persiste en el turno |
| T8 | Turnos sin citas (decline, sin contexto) ante §5.6: visibles siempre |

## Proposal question round

Decisiones de producto P1–P9 resueltas (no se reabren). **Q1 y Q2 resueltas por el usuario
(2026-10-02)**, también registradas en `exploration.md`:

| # | Pregunta | Respuesta |
|---|---|---|
| Q1 | ¿El ocultamiento de §5.6 aplica también a conversaciones **propias**? | **Sí, a TODAS** (propias y recibidas). En cada lectura se re-evalúa el acceso ACTUAL del lector |
| Q2 | Turnos **legacy** sin procedencia | **Derivar** la carpeta de origen de la fuente citada (`source_url` → su carpeta actual). Si no se puede con certeza (fuente borrada, o el mismo `source_url` en más de una carpeta), el turno se **oculta** |

## Success Criteria

- [ ] Una selección mixta (área completa + carpeta suelta de otra) responde solo con chunks de esas colecciones.
- [ ] Una entrada no autorizada en la selección inicial da 403; una repregunta ignora el alcance del cliente.
- [ ] Revocar una carpeta entre turnos degrada con aviso; revocar todas rechaza con mensaje claro.
- [ ] Las filas legacy resuelven exactamente las mismas colecciones antes y después de migrar.
- [ ] Un lector (dueño o receptor) sin acceso a una carpeta citada no ve ese turno; sin turnos visibles, la conversación queda bloqueada.
- [ ] Un turno legacy con fuente borrada o con `source_url` en más de una carpeta queda oculto.
- [ ] El downgrade se niega con filas no representables, con test.
- [ ] Todos los MUSTs listados quedan reescritos en deltas, sin MUSTs colgados (grep de citas).
