# Archive Report: figma-support-agent-migration

**Estado**: cerrado y archivado
**Fecha de archivo**: 2026-08-20
**Change**: `figma-support-agent-migration`
**Cadena**: lote **#2a** de 5 de la migración Figma «Plataforma Tekiio | On-boarding», sobre el
shell del lote #1 (`figma-shell-home-migration`)
**Modo de almacenamiento**: hybrid (Engram + openspec/filesystem)
**Destino de archivo**: `openspec/changes/archive/figma-support-agent-migration/` — **sin prefijo
de fecha**, por convención verificada del repositorio (los 17 archivos previos son nombres de
change desnudos)
**Estado del merge**: los 3 delta specs integrados en las specs principales

---

## Resumen ejecutivo

El área de contenido de la sección «Agente de Soporte» quedó entregada, verificada y archivada.
La ruta `/chat` pasó de dos paneles a una sola columna centrada en la respuesta, con drawer de
fuentes por respuesta (sin fetch nuevo), controles de feedback con confirmación anunciada, y la
primitiva de tooltip del sistema. **El cambio se archiva con su único CRITICAL resuelto, no con
un PASS que nunca recibió**: `sdd-verify` emitió veredicto **FAIL** (1 CRITICAL, 6 WARNING,
3 SUGGESTION) y el CRITICAL (VER-001) se cerró después, con evidencia, atacando primero el punto
ciego del guard y solo después las dos líneas de configuración muerta. Quedan 6 WARNING y
3 SUGGESTION abiertos, más `RELI-001` y `RELI-002` del ledger de review; ninguno bloquea el
archivo y todos quedan registrados con su razón. **No existe receipt nativo de review**, por una
limitación real del CLI que se documentó en vez de fabricar un evento en un store append-only.

---

## Estado de verificación

```
Veredicto emitido por sdd-verify: FAIL
  1 CRITICAL  → VER-001, RESUELTO tras la emisión del reporte (evidencia en verify-report.md,
                sección "Resolución de VER-001")
  6 WARNING   → abiertos, registrados (VER-002 a VER-007)
  3 SUGGESTION→ abiertos, registrados (VER-008, VER-009, VER-010)

Cobertura: 16 de 17 requirements del delta satisfechos con cobertura ejecutable verde al
           momento del reporte; el 17.º (m3-batch2a-token-additions, escenario 2) quedó
           satisfecho al cerrar VER-001. 39 aserciones de escenario contadas sobre los tres
           spec.md, no estimadas.

Tareas: 100% marcadas [x] — Fases 0 a 9, incluidas 9.1-9.4. Task Completion Gate: PASA.
        No hubo reconciliación excepcional de checkboxes: el árbol archivado no contiene
        ninguna tarea de implementación sin marcar.
```

**Por qué el veredicto no se editó.** El reporte de verificación conserva su `FAIL` literal. Un
reporte reescrito para que diga lo que convenía no verifica nada; la resolución se anexó al final
del documento, fechada y con su evidencia. Esta decisión se respeta en este archivo: el cambio
**ship-ea con su CRITICAL corregido**, no con un PASS retroactivo.

### VER-001 (CRITICAL) — hallazgo y cierre

`m3-batch2a-token-additions` exige que un token aterrice solo si tiene consumidor real, y que
todo token capturado sin consumidor quede registrado con su razón. Dos de las siete claves que
aterrizaron —`borderRadius["m3-xl"]` y `fontSize["title-lg"]`— tenían **cero** consumidores de
producción y ninguna entrada de ledger. El guard que la spec nombra como su verificación
(`test_batch_2a_tokens_without_a_consumer_are_ledgered_not_landed`) solo afirmaba «ledgereado ⇒
no aterrizó», nunca el converso, así que la condición no podía regresionar ni ser detectada.

Cierre, en este orden (el punto ciego primero, las dos líneas después):

1. **La aserción inversa que faltaba.** `test_every_landed_batch_2a_token_has_a_consumer_or_a_recorded_reason`
   recorre las 7 claves marcadas «Aterriza» y exige de cada una un consumidor real O una entrada
   en `LANDED_WITHOUT_CONSUMER` con razón no vacía; `test_landed_without_consumer_exemptions_are_neither_stale_nor_empty`
   impide que una exención sobreviva a la llegada de su consumidor. RED real, con el guard escrito
   antes de tocar nada: `AssertionError: expected [ 'm3-xl', 'title-lg' ] to deeply equal []` — el
   guard nombró de forma independiente exactamente los dos tokens del hallazgo.
2. **`m3-xl` cableado.** `components/ui/text-field.tsx` pasa de `rounded-lg` a `rounded-m3-xl`, el
   consumidor que `design.md` Decisión 2 fila 5 había asignado («contenedor del `TextField` del
   composer») y nunca se cableó. `TextField` tiene un solo consumidor de producción
   (`ChatComposer.tsx:27`), así que cambiar el radio del primitivo ES cambiar el contenedor del
   campo del composer. Cierra además una desviación visual real: `Corner/Extra-large` es 28px, no
   los 8px de `rounded-lg`.
3. **`title-lg` registrado.** Entra en `LANDED_WITHOUT_CONSUMER` con su razón: costura anti-deriva
   declarada, precedente `body-lg`/`label-lg`, consumidor previsto en el correctivo de
   `ModuleCard`. La declaración ya existía en `design.md` y en un comentario del test; faltaba que
   viviera dentro de la estructura que el gate hace cumplir.

Prueba decisiva por el mismo método con que se encontró el defecto — grep del CSS compilado tras
build propio: `.rounded-m3-xl{border-radius:28px}` ahora se emite; `title-lg` sigue en 0 reglas,
ahora declarado.

### VER-004 — riesgo de archivo, cerrado por este archivo

`sdd-verify` marcó como bloqueante de archivo que el `Registro de bajas` de
`openspec/specs/frontend-design-system/spec.md` listaba como consumidores vivos cinco referencias
que este lote invalidó: `ChatPanel.tsx:125,149` (retiradas por D7, la burbuja pasó a `--accent`) y
`DocumentsSidebar.tsx:65,238,241` (archivo borrado por D1). El riesgo era doble: si el `MODIFIED`
reemplazaba el cuerpo del requirement, la tabla se perdía; si no lo reemplazaba, la tabla quedaba
falsa.

**Cerrado en este merge.** La tabla recontada del delta **reemplazó** la tabla stale del lote #1.
Números verificados por grep excluyendo prosa:

| Familia | Antes (lote #1) | Ahora (lote #2a) |
|---|---|---|
| `--nav` / `--nav-foreground` | 4 en 3 archivos | **2 en 2** (`AppNav.tsx:110`, `UserMenuClient.tsx:137`) |
| `--cta` / `--cta-foreground` / `--cta-hover` | 5 en 4 archivos | **6 en 4** (las líneas se movieron con el reskin del composer) |
| `--danger` / `--danger-foreground` | 14 en 8 archivos | **11 en 7** (se fueron las 3 de `DocumentsSidebar.tsx`) |

Ninguna referencia a un archivo inexistente sobrevive como consumidor vivo en el corpus. Las dos
únicas menciones textuales que quedan de esas rutas están en la prosa que **describe la baja**
(«las dos ocurrencias de `ChatPanel.tsx` (antes 125 y 149) las retiró D7»), que es una afirmación
histórica verdadera, no documentación falsa.

---

## Specs integradas

### Capability nueva (spec completa copiada)

| Dominio | Acción | Ruta final | Requirements |
|---|---|---|---|
| `support-agent-answer-experience` | **Creada** | `openspec/specs/support-agent-answer-experience/spec.md` | 5 |

Los 5: `empty-state-renders-icon-copy-and-suggestion-chips`,
`answer-sources-drawer-opens-without-new-fetch`,
`source-drawer-card-exposes-rest-and-hover-focus-states`,
`feedback-icon-controls-have-a-permanent-accessible-description`,
`feedback-confirmation-is-an-announced-live-region-not-a-tooltip`.

Se copiaron literales, con un header de procedencia y metadatos en el estilo del corpus, más las
notas de cierre de archivo (decisión de reuso de `SourceGroupList`, precisión del badge numerado,
la cláusula no implementada de VER-005, la interacción con el invariante de un único
`role="status"`) y los supuestos abiertos, marcados todos como **no normativos**.

### Capabilities modificadas (delta integrado)

| Dominio | Acción | Aporte | Detalle |
|---|---|---|---|
| `chat-query` | Delta integrado | 6 `ADDED` + 1 `MODIFIED` | Tercer change que modifica esta capability (tras `bloque-6-frontend` y `tabular-aggregation-guard`) |
| `frontend-design-system` | Delta integrado | 3 `ADDED` + 2 `MODIFIED` | Segundo change que modifica esta capability (tras `figma-shell-home-migration`) |

**`chat-query` — 6 `ADDED`**: `chat-route-single-column-without-two-pane-layout`,
`chat-composer-adopts-textfield-primitive`, `composer-submit-disabled-while-question-is-empty`,
`user-question-bubble-uses-accent-token-pair`,
`new-chat-button-retained-as-documented-transitional-deviation`,
`e2e-regression-gate-against-pre-change-control`.
**1 `MODIFIED`**: `spinner-durante-loading` — la burbuja «Procesando» adopta el átomo `Spinner` y
se fija el invariante de un único `role="status"` simultáneo. Se conservaron sus 2 escenarios
originales sin tocar y se agregaron 2. Los 10 requirements que el delta no menciona quedaron
intactos.

**`frontend-design-system` — 3 `ADDED`**: `m3-batch2a-token-additions`,
`no-light-mode-token-literal-guard`, `textfield-supports-visually-hidden-label`.
**2 `MODIFIED`**: `no-dead-css-ledger` (cuerpo endurecido en tres direcciones —modificadores de
opacidad, comentarios que no cuentan como consumidor, implicación en ambos sentidos— más el
`Registro de bajas` recontado que reemplaza el stale, más 2 escenarios nuevos) y
`textfield-primitive-lands-adoption-deferred` (lista de call sites diferidos de 6 a 3). Los 8
requirements restantes quedaron intactos.

### Decisiones tomadas en este archivo

1. **Sin prefijo de fecha en la carpeta de archivo.** El skill genérico propone
   `YYYY-MM-DD-{change}`, pero **ninguno de los 17 archivos previos del repositorio lo usa**
   (verificado por listado: `bloque-0-fundacion`, `ingest-csv-source-type`,
   `web-source-upload-and-delete`, `figma-shell-home-migration`, …). La convención del repositorio
   gana sobre la plantilla del skill.
2. **Conteo de procedencia de `frontend-design-system` corregido.** La tabla decía «7 `ADDED`»
   mientras su propio mapa enumeraba 10 requirements. Corregido a 10 y anotado: el conteo era el
   equivocado, no el mapa. Total tras este lote: **13 requirements**.
3. **VER-003 se registra como nota, no se reescribe el requirement.** La enumeración de
   `textfield-primitive-lands-adoption-deferred` dice 3 call sites diferidos y el árbol tiene 2
   (`RELI-006` demostró que la entrada de `ChatPanel.tsx` era vacua desde su origen). El MUST
   normativo se cumple en ambas lecturas. Reescribir un requirement que el delta no autorizó a
   cambiar excede el mandato de esta fase, así que la corrección queda como nota explícita dentro
   del requirement, con la aritmética correcta (6 − 1 migrado − 2 eliminados − 1 vacuo = 2).
4. **Staleness detectada y declarada en `chat-query`, no resuelta.** El lote eliminó
   `components/molecules/SourceCitation.tsx` y su test (código muerto heredado del baseline,
   decisión propia de la Fase 8), pero **su delta no declaró `MODIFIED` ni `REMOVED` sobre
   `render-answer-y-sources-como-citaciones`**, que sigue en la spec principal describiendo ese
   componente por nombre. Estado real: `MessageBubble` renderiza las citas con su propio
   `CitationChip` interno, y las fuentes completas viven en el drawer. Se anotó en el header de
   procedencia de la capability y se registra abajo como ítem abierto. Reconciliarlo requiere un
   delta propio.
5. **La nota de `native-control-themed-background` se integra como no normativa.** El delta
   cerraba con una nota (allowlist de una entrada intacto; piso de completitud de 9 a 7, sigue
   ≥ 5, guard verde sin cambios). Se integró como sección no normativa al final de la capability,
   sin tocar el texto del requirement, porque el lote no emitió delta para él.

---

## Qué se entregó

### Código

- **Ruta a una sola columna**: `app/(app)/chat/page.tsx` renderiza `ChatPanel` directo; se retiró
  `contextSourceUrls`/`setContextSourceUrls`/`onContextChange`.
- **10 rutas eliminadas del repositorio** (no solo desreferenciadas): los 4 componentes de D1
  (`ChatTwoPaneLayout.tsx`, `DocumentsSidebar.tsx`, `DocSearchInput.tsx`, `SourceFilterChips.tsx`),
  sus 3 tests homónimos, `ChatPageLayout.test.tsx`, más `SourceCitation.tsx` y su test (decisión
  propia de la Fase 8 sobre código muerto heredado).
- **Componentes nuevos**: `components/ui/tooltip.tsx`, `components/molecules/IconTooltipButton.tsx`,
  `FeedbackConfirmation.tsx`, `AnswerFeedbackControls.tsx`, `EmptyQueryState.tsx`,
  `components/organisms/SourcesDrawer.tsx`, `lib/chat/queryPhase.ts`.
- **Extensiones aditivas** (default = comportamiento anterior): `TextField` gana `labelHidden`;
  `MessageBubble` gana `onOpenSources?`/`actions?`; `SourceGroupList` gana `showHeading?` más
  badge numerado, icono de link, clamp a 2 líneas y par reposo/hover JS-driven; `FollowUpChips`
  gana `layout="two-plus-one"`; `AnswerFeedbackControls` gana `suppressConfirmation?`.
- **Tokens**: 7 claves aterrizadas con consumidor verificado, 6 al ledger con su razón.
  `--on-secondary-container` en `globals.css`; `borderRadius["m3-lg"]`/`["m3-xl"]`,
  `fontSize["title-lg"/"title-md"/"label-sm"]`, `boxShadow["m3-2"]` en `tailwind.config.ts`.
- **Guards nuevos o endurecidos**: `no-light-mode-tokens.test.ts` (denylist por nombre de variable,
  no por hex); `token-ledger.test.ts` (lookahead con modificador de opacidad, `stripComments` en
  `hasLiveConsumer` y en `extractAliases`, implicación inversa aterriza ⇒ consumidor o razón);
  `text-field.test.tsx` (`readFileSync` en `try/catch`, guard compañero anti-entrada-vacua).
- **Dependencia nueva**: `@radix-ui/react-tooltip` (`package-lock.json` commiteado, +454 líneas).
- **12 commits** por unidad de trabajo, en el orden de `tasks.md`, sobre
  `feat/figma-support-agent-migration`, ya integrados a `dev`. Árbol verificado: `c9c6d4b`.
  Rango: `e973a9e..c9c6d4b`, 50 archivos, +3285/−1461 en `apps/frontend`.

### Especificación

- **1 capability nueva** (`support-agent-answer-experience`, 5 requirements).
- **17 requirements** en el delta (7 en `chat-query`, 5 en `support-agent-answer-experience`,
  5 en `frontend-design-system`), 18 con `native-control-themed-background` verificado sin delta.
- **39 aserciones de escenario**, todas existentes como `it(...)` en `tests/` (verificado por
  `sdd-verify`, una por una).

---

## Evidencia de gates (en el árbol archivado, tras cerrar VER-001)

| Gate | Resultado |
|---|---|
| `npm run typecheck` | limpio, 0 errores |
| `npm run lint` | 0 errores, 1 warning **preexistente** (`app/(app)/chat/page.tsx:51`, `react-hooks/exhaustive-deps`, variable `projectIds`) — mismo archivo y misma línea que el baseline |
| `npm run test` | 70 archivos, **636 passed + 2 skipped, 0 failed** (+2 respecto de los 634 del reporte de verify, por los dos guards nuevos del cierre de VER-001) |
| `npm run build` | éxito, **11/11** páginas estáticas |
| `npm run test:e2e` | **12 passed / 4 failed**, idéntico al control de Fase 0 por test y por causa |
| CSS compilado | `.shadow-m3-2` con ambas capas; `.rounded-m3-xl{border-radius:28px}` emitido |
| `npm run dev` | **no ejecutado** — corrompe el cache `.next` en este entorno (declarado en `design.md`) |

**Los 4 fallos E2E son preexistentes y heredados del lote #1**, no regresiones: 3 tests de
`analyst-flow.spec.ts` más `viewer_puede_preguntar_y_ver_respuesta` de `viewer-flow.spec.ts`,
los 4 con timeout en `getByRole("combobox")` por `projectIds.length > 1` en `chat/page.tsx`.
Mismo conjunto exacto y misma causa que el control tomado antes de tocar la ruta. Cero fallos
nuevos. Corrección de atribución verificada por ejecución real: **no** viven los 4 en
`analyst-flow.spec.ts`, como afirmaban `design.md` y la redacción original de la tarea 0.1.

---

## Desviaciones declaradas

### Desviación 1 — commits sin receipt nativo de review (VER-006, WARNING)

**No existe `receipt.json`.** El transaction quedó en `reviewing`, generation 1, con
`counters.full_reviews: 1` y todo lo demás en cero. Llevarlo a estado terminal exige
`gentle-ai review-step --operation <op>`, y **el vocabulario de operaciones no es descubrible
desde el CLI**: `--help` no está implementado para subcomandos (devuelve `flag: help requested`),
el error de flag inválido no imprime uso, y de los ~18 nombres probados (con prefijo y bare) el
único que el binario acepta es `record-judge-proofs`, exclusivo de Judgment Day. Una búsqueda de
solo lectura sobre el binario confirmó que las cadenas tipo `review/ledger` que aparecen son
sufijos de topic key de Engram y nombres de artefacto de openspec, no tokens de operación: no hay
allow-list de operaciones publicada.

**Se decidió NO adivinar nombres de operación.** Escribir un evento semánticamente inválido en un
store append-only autoritativo es peor que no escribirlo: la cadena falla cerrada en el gate, el
lineage queda inservible y haría falta un cuarto. Ninguno de los probes movió el HEAD del lineage
(verificado antes y después).

**Consecuencia concreta, no formal:** los gates de pre-commit, pre-push, pre-PR y release **no
tienen receipt que validar**. `review-validate` va a reportar `missing`, y eso es estructural, no
opinable: el comando exige un receipt como entrada obligatoria. Quien abra el PR debe saber que
la evidencia sustitutiva es `reviews/policy.md` + `reviews/ledger.json` + la identidad de target
verificada, **no un receipt**.

**Progreso real sobre el lote #1**, y vale registrarlo: el target del lote #1 salió **vacío**
(`base_tree == candidate_tree`, `paths: []`) porque se corrió `review-start` con árbol limpio
después de commitear. Acá el target es real y completo: `base_tree 335847c8`,
`candidate_tree 34cd8bf3`, 50 paths con los 16 untracked declarados, identity
`sha256:212dc6a6…`, coincidente exactamente con el `target_identity` de `ledger.json`. La
corrección de proceso del lote #1 funcionó; lo que falta es una capacidad del CLI.

### Desviación 2 — el lineage autoritativo es `figma-support-agent-migration-3` (VER-008, SUGGESTION)

Tres lineages en el store CAS
(`<git-common-dir>/gentle-ai/review-transactions/v1/`), los dos primeros abandonados:

| Lineage | Estado | `paths` | `intended_untracked` | `target_identity` | `policy_hash` |
|---|---|---|---|---|---|
| `figma-support-agent-migration` | `reviewing` gen 1 | 34 | **0** | `sha256:11445c24…` | `sha256:7027a885…` |
| `figma-support-agent-migration-2` | `reviewing` gen 1 | 50 | 16 | `sha256:212dc6a6…` | `sha256:67629306…` |
| **`figma-support-agent-migration-3`** | `reviewing` gen 1 | 50 | 16 | `sha256:212dc6a6…` | `sha256:798c23aa…` |

Causas de abandono, confirmadas por los datos y no solo por la prosa: el 1.º tenía
`intended_untracked` vacío, así que los 16 archivos nuevos del lote (incluido `SourcesDrawer.tsx`)
quedaban fuera del target — `review-start` omite los untracked salvo que se pasen con
`--intended-untracked-manifest`, flag ausente de `--help`; el 2.º comparte `target_identity` con
el 3.º pero tiene `policy_hash` distinto, la firma exacta de «la política ligada al 2 son otros
bytes». Como `review-start` es génesis y exige predecesor vacío, re-apuntar un lineage es
imposible: un lineage nuevo por corrección es el comportamiento correcto de la herramienta, no un
abuso. **El autoritativo para cualquier validación futura es el sufijo `-3`**, nombrado en la
primera línea de `policy.md` y de `ledger.json`.

### Desviación 3 — `RELI-001` y `RELI-002` registrados y no corregidos

Ninguno deja un requirement de spec insatisfecho; ambos son decisiones de alcance/producto,
clasificados como WARNING/`info`. Detalle en la sección de ítems abiertos.

---

## Ítems abiertos que se llevan al histórico

Ninguno bloquea el archivo. Todos con razón registrada.

### Del reporte de verificación — 6 WARNING

| ID | Requirement / tarea | Qué queda abierto | Acción sugerida |
|---|---|---|---|
| VER-002 | `m3-batch2a-token-additions` | Contradicción spec↔design sin reconciliar: el texto exige «únicamente aquellos con un consumidor real verificado», sin exceptuar las claves `fontSize`, que `design.md` fila 9 y el header del test sí exceptúan por precedente (`body-lg`/`label-lg`, lote 13 finding #8). `title-lg` ya está registrado en `LANDED_WITHOUT_CONSUMER`, así que el gate está verde; lo que difiere es el texto | Agregar la excepción de `fontSize` al requirement, en un delta propio |
| VER-003 | `textfield-primitive-lands-adoption-deferred` | La enumeración dice 3 call sites diferidos; el árbol tiene 2. Registrado como nota dentro del requirement con la aritmética correcta (decisión 3 de este archivo) | Reconciliar la enumeración a 2 en un delta propio |
| VER-004 | `no-dead-css-ledger` | **CERRADO por este archivo** (tabla stale reemplazada por la recontada) | — |
| VER-005 | `feedback-icon-controls-…` | La cláusula sobre `1873:18805` no se implementó ni se declaró diferida: el string «Fragmento utilizado para generar esta respuesta» no existe en el repo y la card de fuente no monta tooltip. Vacua en este lote (prohíbe inventar copy, y no se inventó ninguna); ningún requirement obliga a que la card tenga tooltip | Diferirla explícitamente al #2b o retirar la cláusula |
| VER-006 | Tarea 9.4 | 12 commits sin receipt válido — desviación 1 | Los gates de lifecycle verán `missing`; evidencia sustitutiva en `policy.md`/`ledger.json` |
| VER-007 | `RELI-002` | La justificación escrita en `app/(app)/chat/page.tsx:8-13` y en `proposal.md:105-107` («la exploración/**búsqueda** de todas las fuentes ya vive en `/sources`») **es falsa en la parte de buscar y filtrar**, y se archiva así. Verificado: `/sources` lista fuentes y muestra un badge de tipo; no tiene input de búsqueda ni control de filtro | Corregir la frase (una línea en cada archivo, no depende de ninguna decisión de producto). **Restituir la capacidad sí es decisión del usuario** |

### Del reporte de verificación — 3 SUGGESTION

| ID | Qué queda abierto |
|---|---|
| VER-008 | El lineage autoritativo lleva sufijo `-3`, no el nombre de la tarea 9.1 — desviación 2, documentada arriba y en `policy.md` |
| VER-009 | Comentario stale en `components/ui/text-field.tsx:9`: sigue nombrando `ChatPanel` como call site artesanal, contradicho por `RELI-006`. Mismo tipo de defecto que la tarea 8.5 arregló en ese archivo, reintroducido por el fix de la revisión |
| VER-010 | El escenario de `elevation-2` pide inspeccionar «el CSS compilado» y su test inspecciona `tailwind.config.ts`. No es falso verde: `sdd-verify` lo comprobó donde el escenario pide y ambas capas están presentes; difiere el método |

### Del ledger de review — 2 WARNING sin corregir

| ID | Qué queda abierto | Por qué no se corrigió |
|---|---|---|
| `RELI-001` | Tres ramas de `MessageBubble` quedan inalcanzables en producción tras cablear `onOpenSources`/`actions` (el pill como `span`, la fila por defecto `ConfidenceBadge`+`UsageBadge`, el `SourceGroupList` inline), con tests verdes sobre configuración muerta | Cerrarlo exige volver requeridas esas props y borrar las ramas, lo que **contradice `design.md` Decisión 3** («sin props = DOM de hoy»). Revertir una decisión de diseño registrada excede una transacción de corrección acotada: es decisión del usuario |
| `RELI-002` | El lote retiró búsqueda de fuentes por nombre y filtrado por tipo. Verificado de forma independiente: `/sources` no las reemplaza. La capacidad se fue **sin que ningún contrato la protegiera** — grep sobre `openspec/specs/` de «buscar fuentes», «filtrar por tipo» y variantes: cero coincidencias | Alcance de producto, no comportamiento incorrecto. Requiere decisión del usuario: aceptar la pérdida o restituirla en un cambio propio |

> Observación que vale decir en voz alta, del propio reporte de verificación: si nadie escribió
> esa capacidad como requirement, nada iba a impedir que desapareciera.

### Deuda explícitamente diferida a la Fase 0 del lote #2b

| ID | Qué es | Por qué se difiere |
|---|---|---|
| `FIXVAL-001` | El guard nuevo de `text-field.test.tsx:175` llama `readFileSync` sin `try/catch`, a diferencia de su hermano. Si una ruta de `LEGACY_INPUT_FILES` se borra, aborta con `ENOENT` en vez de fallar con el mensaje legible. Queda rojo igual: no hay verde falso, se pierde el diagnóstico | La transacción de corrección es única y el validador acotado ya emitió `approve` sobre ESTE delta; agregar líneas ahora dejaría el `approve` cubriendo un delta distinto del aprobado |
| `FIXVAL-002` | El mismo guard evalúa el regex de `input` sobre el contenido **crudo**, así que una mención en comentario cuenta como campo artesanal real: **el mismo bug de escaneo de comentarios que `RELI-003` acababa de corregir**, reintroducido por el guard compañero escrito para cerrar `RELI-006`. El arreglo son dos líneas (reusar `stripComments`) | Ídem |

Este es exactamente el patrón con el que la Fase 0 de este lote corrigió los guards que el lote #1
dejó rotos.

### Ítem abierto detectado en este archivo

- **`render-answer-y-sources-como-citaciones` (`chat-query`) quedó stale.** El lote borró
  `SourceCitation.tsx` sin emitir `MODIFIED`/`REMOVED` sobre el requirement que lo nombra. Anotado
  en el header de procedencia de la capability; requiere un delta propio para reconciliarse. Es la
  misma clase de defecto que VER-004, detectada a tiempo en este caso.

### Fuera de alcance, declarado y no contado como gap

Fidelidad visual pixel a pixel (`jsdom` sin motor de layout ni de pintura); estado `:hover` real
vía CSS puro (por eso el par se implementa con `onMouseEnter`/`onMouseLeave`); internals de
`@radix-ui/react-tooltip`, incluido el comportamiento táctil; los 3 supuestos abiertos que
requieren a la diseñadora (color del badge; semántica de `Property 1=Variant2`; copy duplicado
entre `1873:18805` y `1873:18809`); los 4 fallos E2E preexistentes de `/chat`; el feedback sin
persistencia (Decisión 7, `localStorage` rechazado con razón explícita).

---

## Estado del review

| Elemento | Valor |
|---|---|
| Clasificación de riesgo | **Medium** — los 8 disparadores de tier High evaluados contra evidencia y ninguno dispara (0 archivos de auth o permisos; `globals.css` con diff `9 0`, solo adiciones; `queryPhase.ts` función pura y total, sin fallback ni `catch`; la única dependencia nueva es hermana de paquetes ya instalados) |
| Lente ejecutada | **`review-reliability`**, una barrida exhaustiva |
| Hallazgos congelados | 0 BLOCKER, 0 CRITICAL, 4 WARNING, 2 SUGGESTION |
| Refuter | **No invocado** — sin hallazgos severos inferenciales que refutar |
| Transacción de corrección | 1, cuatro unidades de trabajo (`RELI-003` a `RELI-006`), cada una cerrada con mutación real |
| Validador acotado del fix delta | 1, veredicto **`approve`**, 2 SUGGESTION fix-caused registrados como `info` |
| Receipt nativo | **Ausente** — desviación 1 |
| Método de reversión de mutaciones | `cp` desde backup, **nunca** `git checkout`: en un árbol sin commitear, `git checkout` destruye trabajo no commiteado junto con la mutación |

**El hallazgo de mayor valor fue `RELI-003`**, y merece quedar en el histórico: el guard del ledger
de tokens contaba menciones en comentarios como consumidores vivos. Al corregirlo apareció un
segundo defecto latente que la lente no había pedido — `globals.css:33` documenta la forma
`--x: var(--y);` DENTRO de un comentario, así que `extractAliases` venía extrayendo un alias
fantasma— y pasaba desapercibido porque otra mención en comentario (`centre-x` en `HomeClient.tsx`)
lo satisfacía. **Dos bugs de escaneo de comentarios cancelándose entre sí: el guard estaba verde
por coincidencia.**

---

## Trazabilidad Engram

| Artefacto | Topic | Observation ID |
|---|---|---|
| Exploración | `sdd/figma-support-agent-migration/explore` | **#2093** |
| Proposal | `sdd/figma-support-agent-migration/proposal` | **#2094** |
| Spec (3 delta files) | `sdd/figma-support-agent-migration/spec` | **#2096** |
| Design | `sdd/figma-support-agent-migration/design` | **#2097** |
| Tasks | `sdd/figma-support-agent-migration/tasks` | **#2101** |
| Apply progress | `sdd/figma-support-agent-migration/apply-progress` | **#2102** |
| Verify report | `sdd/figma-support-agent-migration/verify` | **#2109** |
| Archive report | `sdd/figma-support-agent-migration/archive` | este documento |

Observaciones relacionadas del mismo ciclo, útiles para el histórico:

| Tipo | Título | ID |
|---|---|---|
| discovery | `design.md` ya existía antes del spec; reconciliación necesaria | **#2098** |
| bugfix | Cerrado el gap de fuentes duplicadas en `MessageBubble` (#2a) | **#2106** |

**Nota sobre el topic de verificación:** se persistió como
`sdd/figma-support-agent-migration/verify`, no `.../verify-report`. El espejo filesystem es
`verify-report.md`.

---

## Contrato que este lote fija para los lotes #2b–#5

Heredado sin volver a decidir:

1. **La ruta de chat es de una sola columna.** El #2b agrega el sidebar de dos columnas como
   organismo hermano nuevo (`AppSidebarSupport`); **NO** reintroduce `ChatTwoPaneLayout`.
2. **Las fuentes se muestran por respuesta, en drawer a demanda.** El catálogo completo del
   proyecto vive en `/sources`. Ningún lote posterior vuelve a poner un panel fijo de fuentes
   junto al chat.
3. **`@radix-ui/react-tooltip` es la primitiva de tooltip del sistema.** `hover-card.tsx` no es su
   sustituto.
4. **Las confirmaciones post-acción son live regions `role="status"`, no tooltips.**
5. **Los componentes shipeados se extienden con props aditivas** (default = comportamiento
   anterior); una estructura y un modelo de datos distintos justifican un hermano nuevo, no una
   prop `variant`.
6. **`TextField` está adoptado en producción.** El diferimiento global del lote #1 queda cerrado;
   los call sites artesanales restantes migran en los lotes que los toquen.
7. **Los tokens se resuelven por valor hex/px contra `figma-context.md`**, nunca por parecido de
   nombre con un token existente.
8. **`review-start` corre con el árbol sucio, antes del primer commit.** Vale para todo lote
   posterior.
9. **La entidad conversación es propiedad del lote #2b**, incluida la decisión arquitectónica
   sobre su relación con `query.py`, hoy stateless por diseño.

Adicional, fijado por el correctivo de VER-001:

10. **Un guard de tokens debe afirmar la implicación en ambas direcciones.** Afirmar solo
    «ledgereado ⇒ no aterrizó» deja pasar config muerta con todos los gates verdes. La lección
    transferible de este lote no son las dos líneas de `tailwind.config.ts`: es que **el guard que
    la spec nombra como su verificación miraba solo la mitad de la aserción que debía proteger**.

---

## Dependencias para el lote #2b

Habilitado por este lote:

- ✅ `support-agent-answer-experience` (los 4 estados, drawer, feedback, tooltips)
- ✅ `frontend-design-system` con los 7 tokens del #2a y la primitiva de tooltip
- ✅ `chat-query` con la ruta a una columna y el composer sobre `TextField`

Pendiente y necesario para el #2b:

- ⚠️ **Entidad conversación** — no existe en ninguna capa (cero archivos de backend la mencionan;
  el historial vive en `useState` de `ChatPanel`, sin id, sin título, sin persistencia). El #2b es
  dueño de la entidad, los endpoints, la persistencia y la decisión arquitectónica.
- ⚠️ **Fase 0 del #2b**: `FIXVAL-001` y `FIXVAL-002`.
- ⚠️ **Correctivo de `ModuleCard`** (D4): downstream de este lote, porque necesita
  `Schemes/On Secondary Fixed` y `Static/Title Large` que el #2a aterrizó.
- ⚠️ **Decisiones del usuario pendientes**: `RELI-001` (ramas muertas de `MessageBubble` vs
  Decisión 3) y `RELI-002` (restituir o aceptar la pérdida de búsqueda/filtrado de fuentes).

---

## Checklist de archivo

- [x] Task Completion Gate: todas las tareas `[x]`, sin reconciliación excepcional
- [x] CRITICAL de verificación resuelto con evidencia antes de archivar (VER-001)
- [x] `no-dead-css-ledger`: tabla stale **reemplazada** por el recuento del #2a (VER-004 cerrado)
- [x] `chat-query`: 6 `ADDED` + 1 `MODIFIED` integrados, 10 requirements no mencionados intactos
- [x] `frontend-design-system`: 3 `ADDED` + 2 `MODIFIED` integrados, 8 requirements intactos
- [x] `support-agent-answer-experience`: capability nueva creada
- [x] Procedencia y mapa requirement → origen actualizados en las dos capabilities modificadas
- [x] Sin prefijo de fecha en la ruta de archivo (convención verificada del repositorio)
- [x] Desviaciones registradas sin maquillarlas (receipt ausente; lineage `-3`; veredicto `FAIL`)
- [x] Ítems abiertos y deuda diferida registrados con su razón
- [x] Report de archivo escrito y persistido en Engram (`sdd/figma-support-agent-migration/archive`)
- [ ] **Movimiento de la carpeta a `openspec/changes/archive/` — pendiente del orquestador** (ver
      abajo)

### Acción pendiente del orquestador

El ejecutor de esta fase no dispuso de herramienta de shell ni de borrado en este contexto, así
que **no pudo mover la carpeta por sí mismo**. El movimiento es un solo comando, sin ambigüedad,
y el destino **no debe pre-existir** (no existe hoy):

```
git mv "openspec/changes/figma-support-agent-migration" "openspec/changes/archive/figma-support-agent-migration"
```

Resultado esperado: 16 archivos bajo `openspec/changes/archive/figma-support-agent-migration/`
(los 15 del cambio más este `archive-report.md`), y `openspec/changes/figma-support-agent-migration/`
inexistente. Este report se escribió **dentro de la carpeta de origen** precisamente para que el
`git mv` lo lleve consigo y no haga falta crear el destino antes, que es cómo el lote #1 terminó
moviendo un solo archivo y dejando 14 atrás.

---

## Cierre

**Alcance entregado**: 17 de 17 requirements del delta, con el CRITICAL cerrado.
**Calidad**: 0 BLOCKER, 0 CRITICAL abiertos. 636 tests verdes, build limpio, E2E sin regresiones.
**Desviaciones**: 3, todas declaradas — receipt nativo ausente, lineage con sufijo `-3`, y dos
WARNING de review conscientemente no corregidos por contradecir decisiones registradas.

El cambio `figma-support-agent-migration` queda **CERRADO**. El lote #2b puede empezar.

---

*Archivo creado el 2026-08-20 por el ejecutor de la fase `sdd-archive`.*
*Procedencia: `openspec/changes/figma-support-agent-migration/` →*
*`openspec/changes/archive/figma-support-agent-migration/` (sin prefijo de fecha).*
