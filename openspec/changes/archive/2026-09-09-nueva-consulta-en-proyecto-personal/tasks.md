# Tasks: Nueva consulta en proyecto personal

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | ~150-250 (1 nuevo componente chico + 2 wiring points + 5 tests nuevos + 1 docblock) |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 | Barra "Nueva consulta" en `PersonalProjectDetailPanel.tsx` + captura `attach_project_id` en `ChatPanel`/`chat/page.tsx` | PR único | `vitest run PersonalProjectDetailPanel ChatPage` | N/A — sin DB, mock de `useAssignConversationToProject` | revertir el archivo set completo, ningún caller externo |

## Phase 1: RED — tests nuevos (chat-query, 3 escenarios)

- [x] 1.1 `app/(app)/chat/page.test.tsx` (o archivo equivalente ya existente para `ChatPage`): escribir
  `test_query_variables_capture_attach_project_id_at_issue_time_not_at_resolve_time` — activar
  proyecto A, resolver bajo B activo; **falla si** el `PUT` de agrupamiento sale con el
  `project_id` de B en vez de A (o si no hay forma de distinguir cuál se usó). Cubre el escenario
  "activar el proyecto B antes de que la consulta del proyecto A resuelva no cruza el agrupamiento".
- [x] 1.2 Mismo archivo: `test_no_attach_project_id_in_url_emits_no_grouping_put` — abrir
  `/chat?new=1` sin `attach_project_id`, resolver; **falla si** se emite cualquier `PUT` de
  agrupamiento (mock de la mutación debe registrar cero llamadas y el test debe fallar si se
  registra una).
- [x] 1.3 Mismo archivo: `test_grouping_is_skipped_silently_when_page_unmounts_before_resolve` —
  activar barra, desmontar antes de resolver; **falla si** se emite el `PUT` post-desmontaje o si
  aparece cualquier error visible (assert sobre ausencia de toast/mensaje de error, no solo sobre
  el `PUT`).
- [x] 1.4 Correr los tres contra el código actual (sin `attach_project_id` implementado): confirmar
  que 1.1 y 1.2 dan ROJO por ausencia de la funcionalidad (1.3 puede dar verde por vacuidad si no
  existe ningún camino que emita el PUT — anotar cuál es el caso antes de seguir).

## Phase 2: GREEN — captura en `chat/page.tsx` / `ChatPanel.tsx`

- [x] 2.1 Extender el tipo `QueryInput` (client-side, junto a `collection_id`) con
  `attach_project_id: string | null`, en el mismo archivo de tipos donde vive `collection_id` hoy.
  MUST NOT tocar `QueryRequest`/`api/schemas/query.py`.
- [x] 2.2 En el punto donde se emite la mutación de `/query` (donde hoy se arma `collection_id`),
  leer `attach_project_id` de `searchParams` UNA vez, al emitir, y guardarlo en las `variables` de
  esa mutación — mismo mecanismo que `collection_id`.
- [x] 2.3 En `handleConversationAdopted` (`app/(app)/chat/page.tsx:247-278`), leer
  `attach_project_id` desde las variables de la mutación resuelta (nunca desde `searchParams` en
  ese punto), y si no es `null`, llamar `useAssignConversationToProject` con ese `project_id` y el
  `conversationId` recibido. Reusar la guarda de montaje `isMountedRef` ya existente (línea ~159)
  para el skip silencioso.
- [x] 2.4 Correr 1.1, 1.2, 1.3 en verde. Si 1.3 no daba rojo en 1.4, confirmar ahora que sigue en
  verde y que de verdad ejercita la guarda (mutar temporalmente la condición de `isMountedRef` y
  ver que 1.3 se rompe, revertir).

## Phase 3: RED — tests nuevos (personal-projects, 2 escenarios de UI)

- [x] 3.1 Test file de `PersonalProjectDetailPanel`: escribir
  `test_activating_the_bar_twice_on_the_same_url_starts_two_distinct_chats` — click en la barra,
  click otra vez sin navegar; **falla si** el segundo click no dispara una navegación/estado nuevo
  (composer no queda vacío / no se detecta un segundo intento de arranque) — el mismo defecto que
  `SidebarPinnedProjects.tsx:23` ya documenta. Assert sobre la propiedad observable (se inicia un
  chat nuevo), no sobre la implementación de routing.
- [x] 3.2 Mismo archivo: `test_activating_the_bar_groups_the_resulting_conversation_to_the_project`
  — activar la barra, escribir una pregunta, resolver con `conversation_id` de servidor; **falla
  si** no se emite ningún `PUT /personal-projects/{project_id}/conversations/{conversation_id}` con
  ese `conversation_id`.
- [x] 3.3 Confirmar rojo contra el código actual (la barra no existe hoy en este panel).

## Phase 4: GREEN — barra en `PersonalProjectDetailPanel.tsx`

- [x] 4.1 Agregar la barra "Nueva consulta para este proyecto" (Figma `2400:26376`) al panel. Cada
  activación MUST producir un router push/nueva navegación real hacia
  `/chat?new=1&attach_project_id={id}` que fuerce el evento incluso si la URL ya coincide (no un
  `<Link>` simple) — mismo requisito que evita el defecto de 3.1.
- [x] 4.2 Correr 3.1 y 3.2 en verde.

## Phase 5: Documentación y trazabilidad

- [x] 5.1 Reescribir (no borrar) el docblock de `PersonalProjectDetailPanel.tsx:57-71` ("NO 'NUEVA
  CONSULTA...' BAR, Y NO ES UN DESCUIDO"): registrar que la barra SE CONSTRUYÓ en este cambio, que
  `POST /query` sigue sin transportar la asociación, y que la asociación ocurre después vía el
  `PUT` ya existente. Dejar constancia de qué cambió y por qué, no borrar el razonamiento previo.
- [x] 5.2 Una vez escritos los 5 tests de las Fases 1 y 3, volver a `openspec/changes/nueva-consulta-en-proyecto-personal/specs/personal-projects/spec.md`
  y `.../chat-query/spec.md` y reemplazar cada `_Verificación vitest:_ test NUEVO a escribir en
  este cambio` por el nombre real del test que lo verifica. Sin este paso, el cambio archiva
  requirements cuyo verificador es la frase "un test a escribir", y `lint:spec-citations` NO
  detecta esto porque una cita sin nombre no tiene nada que resolver.

## Phase 6: Decisiones a exponer al usuario (no resolver acá)

- [x] 6.1 **Orden de `ConversationRowMenu.tsx`**: el frame de Figma trae 3 ítems, el componente real
  trae 5 (superset, ninguna capability falta). La única divergencia es el ORDEN de "Compartir" vs
  "Quitar del proyecto"; el docstring actual (`ConversationRowMenu.tsx:83-93`) justifica el orden
  vigente por ejes ("Agregar/Quitar del proyecto" son el mismo eje de agrupamiento y van antes de
  "Compartir", que es el único ítem que saca la conversación del alcance del caller). Presentar
  esta justificación al usuario; "dejar como está" cierra el punto. No tocar el orden en este
  cambio.
- [x] 6.2 **Playwright**: no corrió para el trabajo frontend reciente y se declaró sin correr en vez
  de reportarse verde. Este cambio es 100% frontend — momento natural para saldar la deuda. Costo
  real: requiere `next build && next start` (no cabe en una corrida corta). Presentar al usuario
  para aceptar el costo o diferirlo; no decidir acá.
- [x] 6.3 **Gate de suite completa de backend**: la regla del repo es "suite completa UNA vez por
  cambio, NO NEGOCIABLE" (nacida de un caso donde un set dirigido era ciego justo donde estaba el
  cambio). Este cambio toca CERO archivos backend. Correr la suite de ~20 min contra un diff sin
  backend es cuestionable; saltearla contradice la regla escrita tal cual está. Presentar la
  disyuntiva al orquestador/usuario para que decida; no resolverla acá.

## Gates (correr una vez, al final del cambio)

- [x] G.1 Verificar el working directory (drive letter en mayúscula) antes de correr `vitest run`
  — una letra en minúscula arranca cero workers y sale con exit 0 igual.
- [x] G.2 `npx tsc --noEmit` limpio.
- [x] G.3 `npx next lint` limpio.
- [x] G.4 `npx vitest run --coverage=false` — reportar el CONTEO DE ARCHIVOS (esperado 162+), no
  solo pass/fail. No pipear la salida; redirigir a archivo o leer `${PIPESTATUS[0]}`.
  RESULTADO: 163 test files passed (163), 1602 tests passed, 2 skipped (pre-existentes). Una
  corrida intermedia encontró 14 tests rotos en `tests/unit/app/project-detail-page.test.tsx`
  (colateral: la barra agrega `useRouter()` al panel, y ese archivo no mockeaba
  `next/navigation`; y uno de sus tests afirmaba la AUSENCIA de la barra, premisa retirada por
  este cambio) — corregido y re-verificado en verde antes de este resultado final.
- [x] G.5 No correr backend gates (cero archivos `.py` tocados) salvo que la decisión de 6.3
  resuelva lo contrario. No se corrieron — cero archivos backend tocados; 6.3 queda abierta.

## Decisiones del usuario (2026-09-09) — cerradas

- **6.1 Orden del menu (E.3): QUEDA COMO ESTA.** `ConversationRowMenu.tsx` es un superset de su
  frame; ninguna capacidad falta. La unica divergencia era el orden de "Compartir" vs "Quitar del
  proyecto", y el docstring ya lo justifica por ejes. Sin cambio de codigo.

- **6.2 Playwright: CORRIDO, y el resultado cambio el plan.** 12 failed / 2 skipped / 4 passed en
  6,3 min. Se corrio la MISMA suite en `dev` para poder atribuir: 12 failed / 4 passed en 6,7 min, y
  el `diff` de los tests fallidos da **IDENTICO**. Conclusion: **este cambio no introduce ninguna
  regresion e2e**; la suite ya estaba rota.
  Causa raiz, una sola y no doce: `tests/e2e/fixtures/mock-backend.ts` no stubea `GET /me`, y la app
  paso a resolver permisos y sujeto desde ese endpoint (`ee6ab33`). Sin sesion, todo redirige a
  `/login` y falla cualquier test que asuma usuario autenticado.
  **NO es ADR-040**: su PR3b toco solo la clave de coleccion del helper (`PROJECT_STORAGE_KEY` ->
  `COLLECTION_STORAGE_KEY`), de forma consistente; la clave de sesion no se toco.
  Se difiere a un cambio propio, junto con el job de CI. **Agregar el job hoy pondria el pipeline en
  rojo permanente**, y un job siempre rojo se ignora o se desactiva, que es peor que no tenerlo.
  Dato para dimensionarlo cuando llegue: **6,3-6,7 min** con los browsers ya cacheados, dos
  mediciones independientes.

- **6.3 Suite de backend: NO se corre, y el motivo queda escrito.** Este cambio toca **cero**
  archivos de backend. La regla del repo ("suite completa UNA vez por cambio, NO NEGOCIABLE") nacio
  de un caso donde el set dirigido era ciego justo donde estaba el cambio; aca no hay cambio de
  backend que pueda ser ciego. Se documenta la excepcion para que no se vuelva costumbre silenciosa:
  la regla sigue vigente para cualquier cambio que toque `apps/backend/`.


## Nota de reconciliacion de archivado (2026-09-09)

Los tres items de la Fase 6 quedaron marcados `[ ]` porque eran preguntas para el usuario, no
tareas de implementacion pendientes. Los tres se resolvieron y quedaron documentados en la seccion
"Decisiones del usuario (2026-09-09) - cerradas" de este mismo archivo (6.1 sin cambio de codigo,
6.2 corrido con resultado analizado, 6.3 explicitamente diferido con motivo). El agente de archivado
marca los checkboxes `[x]` para reflejar ese cierre, por instruccion explicita del orquestador y con
la seccion de decisiones cerradas como evidencia -- no se reinterpreta ningun contenido, solo se
sincroniza el checkbox con la decision ya tomada y registrada.
