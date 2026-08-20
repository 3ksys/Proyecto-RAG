# Delta for chat-query

## ADDED Requirements

### Requirement: chat-route-single-column-without-two-pane-layout

La ruta `app/(app)/chat/page.tsx` MUST renderizar una sola columna centrada en la respuesta.
MUST NOT importar ni renderizar `ChatTwoPaneLayout`, y el panel fijo `DocumentsSidebar` (con
`DocSearchInput`/`SourceFilterChips`) MUST NOT existir en esta ruta — la exploración de fuentes
completas del proyecto vive en `/sources`. Los cuatro archivos (`ChatTwoPaneLayout.tsx`,
`DocumentsSidebar.tsx`, `DocSearchInput.tsx`, `SourceFilterChips.tsx`) y sus cuatro tests
(`ChatPageLayout.test.tsx`, `DocumentsSidebar.test.tsx`, `DocSearchInput.test.tsx`,
`SourceFilterChips.test.tsx`) MUST eliminarse del repositorio, no solo quedar sin referencia.

#### Scenario: la ruta de chat no importa el layout de dos paneles

- **GIVEN** `chat/page.tsx` después de este cambio
- **WHEN** se analiza su grafo de imports
- **THEN** no importa `ChatTwoPaneLayout`, `DocumentsSidebar`, `DocSearchInput` ni
  `SourceFilterChips`
- _Verificación vitest:_ `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar`

#### Scenario: las ocho rutas retiradas ya no existen

- **GIVEN** el repositorio después de este cambio
- **WHEN** se verifica la existencia de las ocho rutas enumeradas arriba
- **THEN** ninguna existe en disco
- _Verificación vitest:_ `test_two_pane_layout_files_and_their_tests_are_deleted`

> **Precisión sobre el mapeo componente↔test.** No son "cuatro componentes y sus cuatro
> tests": `ChatTwoPaneLayout.tsx` NO tiene test propio, y `ChatPageLayout.test.tsx` es de
> hecho el test del layout de dos paneles — nombrado por la página en vez de por el
> componente, y afirma que rendericen `DocumentsSidebar` y `ChatPanel` a la vez. Las ocho
> rutas son entonces 4 componentes + 3 tests homónimos + ese test de layout.
>
> **La cobertura de layout de la página NO se pierde.** `design.md` proponía reescribir
> `ChatPageLayout.test.tsx` en su mismo path para afirmar una columna en vez de dos paneles,
> lo que contradecía este requirement. Resolución: se retira ese path y la cobertura pasa a
> `tests/unit/ChatPage.test.tsx`, afirmando el layout de una columna.
>
> El nombre importa: un archivo llamado `ChatPageLayout` que afirmara una sola columna
> después de existir para afirmar dos paneles sería un nombre que ya no describe su
> contenido — la clase de defecto que este proyecto viene corrigiendo. Path nuevo, nombre
> honesto.

### Requirement: chat-composer-adopts-textfield-primitive

El input de pregunta de `ChatComposer` MUST implementarse con la primitiva compartida
`components/ui/text-field.tsx` (con su label visualmente oculto — ver
`textfield-supports-visually-hidden-label` en `frontend-design-system`), reemplazando el
`<input>` artesanal actual. El comportamiento externo existente (trim antes de enviar, limpieza
tras el submit, deshabilitado mientras `isPending`/`disabled`, nombre accesible "Pregunta") MUST
preservarse sin cambios observables desde afuera del componente.

#### Scenario: el input del composer se produce vía TextField

- **GIVEN** `ChatComposer` después de este cambio
- **WHEN** se inspecciona el input renderizado
- **THEN** proviene de la primitiva `TextField` y conserva el nombre accesible "Pregunta"
- _Verificación vitest:_ `test_chat_composer_question_input_renders_via_textfield_primitive`

#### Scenario: el comportamiento previo del composer no cambia

- **GIVEN** la suite existente de `ChatComposer.test.tsx`
- **WHEN** corre después de la adopción de `TextField`
- **THEN** los escenarios de trim/limpieza y de deshabilitado siguen pasando sin modificarse
- _Verificación vitest (existentes, sin renombrar):_
  `test_typing_and_submit_calls_onSubmit_with_trimmed_value_and_clears_input`,
  `test_submit_control_is_disabled_while_isPending`, `test_disabled_prop_prevents_submit`

### Requirement: composer-submit-disabled-while-question-is-empty

El botón de envío MUST estar deshabilitado cuando la pregunta (recortada) está vacía, además de
las condiciones existentes de `isPending`/`disabled` — es lo que distingue visualmente los
estados de Figma "vacío" (`1873:18619`, botón deshabilitado) y "escribiendo" (`1873:18637`,
botón habilitado). Esto MODIFICA el comportamiento del test existente
`test_submit_control_is_enabled_when_not_pending`, que hoy renderiza el composer SIN texto y
afirma que el botón NO está deshabilitado; ese test MUST actualizarse para tipear una pregunta
no vacía antes de la aserción, porque un composer vacío ahora también deshabilita el envío.

#### Scenario: el envío está deshabilitado con la pregunta vacía o solo espacios

- **GIVEN** `ChatComposer` con `isPending={false}` y el input vacío
- **WHEN** se inspecciona el botón de envío
- **THEN** está deshabilitado
- _Verificación vitest:_ `test_submit_control_is_disabled_when_question_is_empty`

#### Scenario: el envío se habilita al escribir contenido no vacío

- **GIVEN** `ChatComposer` con el input vacío
- **WHEN** el usuario tipea un carácter no-espacio
- **THEN** el botón de envío pasa a estar habilitado
- _Verificación vitest:_ `test_submit_control_is_enabled_once_question_has_content`

### Requirement: user-question-bubble-uses-accent-token-pair

La burbuja tipo pill de la pregunta del usuario en `ChatPanel` (tanto pendiente como en
historial) MUST resolver a `bg-accent`/`text-accent-foreground`, no a
`bg-nav`/`text-nav-foreground`. Resuelto por hex contra `figma-context.md`: la burbuja
"Procesando" es fondo celeste con texto oscuro (`#9fcbf2`/`#09293b`, exactamente
`--accent`/`--accent-foreground` ya existentes en `globals.css`), mientras que `--nav`/
`--nav-foreground` alias a Surface/On Surface (fondo oscuro, texto claro) — el par opuesto.

#### Scenario: la burbuja de usuario usa el par de tokens accent

- **GIVEN** `ChatPanel` con al menos una pregunta pendiente o en historial
- **WHEN** se inspecciona su burbuja
- **THEN** lleva las clases `bg-accent` y `text-accent-foreground`, y NO lleva `bg-nav` ni
  `text-nav-foreground`
- _Verificación vitest:_ `test_user_question_bubble_uses_accent_token_pair_not_nav`

### Requirement: new-chat-button-retained-as-documented-transitional-deviation

"＋ Nuevo chat" MUST conservarse en `ChatComposer` en este lote — el composer de Figma
(`1873:18633`) modela solo `Text field` + `Button`, y la acción equivalente ("+ Nueva consulta")
vive en el sidebar diferido al lote #2b. MUST marcarse con un comentario `TODO(#2b)` junto al
botón para que el review no lo lea como una migración infiel.

#### Scenario: la desviación queda documentada en el código

- **GIVEN** `ChatComposer.tsx` después de este cambio
- **WHEN** se inspecciona su fuente
- **THEN** existe un comentario que contiene `TODO(#2b)` junto al botón "＋ Nuevo chat"
- _Verificación vitest:_ `test_new_chat_button_deviation_is_documented_with_todo_2b`

### Requirement: e2e-regression-gate-against-pre-change-control

`app/(app)/chat/page.tsx` tiene 4 fallos E2E preexistentes en `analyst-flow.spec.ts`
(`projectIds.length > 1`, los 4 empiezan en `getByRole("combobox")`) desde el lote #1. Antes de
tocar esta ruta, `npm run test:e2e` MUST correrse como control, y su salida exacta — incluido el
motivo de cada fallo, no solo el conteo — MUST quedar registrada: al menos uno de los 4 tests
(`analyst-flow.spec.ts:70-77`) tiene una SEGUNDA causa de fallo hoy inalcanzable (espera un
enlace con nombre accesible que solo produce `SourceCitation.tsx`, componente sin consumidores
de producción); si este lote reubica esos datos sin actualizar esa aserción, deja una trampa
para el lote que arregle la primera causa. Después del cambio, el conteo de fallos para las
specs de `/chat` MUST ser ≤ el del control, y MUST NOT aparecer ningún fallo nuevo ausente del
control.

#### Scenario: los fallos E2E de /chat no aumentan respecto del control

- **GIVEN** la salida registrada de `npm run test:e2e` (con motivo por test) tomada ANTES de
  modificar `chat/page.tsx`
- **WHEN** la suite corre después de aplicar este cambio
- **THEN** el conjunto de specs de `/chat` que fallan es un subconjunto del control (mismo
  conteo o menor, ningún fallo nuevo)
- _Verificación:_ diff de la salida de `npm run test:e2e` contra el control registrado (gate de
  proceso, no un test unitario nuevo)

#### Scenario: la aserción hoy inalcanzable de analyst-flow no queda como trampa

- **GIVEN** `analyst-flow.spec.ts:70-77`, que espera un enlace producido por `SourceCitation`
  (sin consumidores de producción hoy)
- **WHEN** este lote reubica los datos de fuentes/confianza dentro del drawer y del tooltip ⓘ
- **THEN** esa aserción se actualiza para reflejar la nueva ubicación de los datos, con la misma
  intención original (verificar que la fuente/confianza es visible), aunque siga inalcanzable
  por la causa preexistente del combobox
- _Verificación:_ diff de `analyst-flow.spec.ts` en el PR (revisión manual, no un test nuevo)

## MODIFIED Requirements

### Requirement: spinner-durante-loading

Durante la ejecución de la mutation (`isPending === true`), la UI MUST mostrar un componente
`Spinner` accesible. El `Spinner` MUST tener `role="status"` y un texto accesible
(`aria-label` o `aria-live` region) que indique que se está procesando la consulta. El
botón de submit MUST estar deshabilitado mientras `isPending === true` para evitar envíos
duplicados. El `Spinner` MUST desaparecer del DOM cuando `isPending === false`.

El `Spinner` es un átomo puro: recibe props opcionales (`label?: string`) y no tiene
lógica interna más allá de la presentación.

Además, la burbuja de "Procesando" que `ChatPanel` renderiza en el historial mientras espera
respuesta MUST usar el átomo `Spinner` existente — los tres puntos animados (`animate-bounce`)
que hoy renderiza ese bloque MUST NOT seguir shipeándose. En TODO momento MUST existir como
máximo un único elemento `role="status"` en el DOM durante `isPending === true` — no dos: si el
`Spinner` se agrega al bloque de "Procesando" del transcript, MUST retirarse del botón de envío
de `ChatComposer` (donde vive hoy), para no duplicar el rol y romper cualquier consulta que
espere un único `role="status"` (`getByRole` lanza excepción con más de una coincidencia).

(Previamente: el bloque "Procesando" de `ChatPanel` renderizaba tres `<span>` con
`animate-bounce`, sin relación con el átomo `Spinner`, que solo se usaba dentro del botón de
envío de `ChatComposer` — dos indicadores de carga distintos y sin invariante de unicidad entre
ellos.)

#### Scenario: Spinner aparece al enviar la pregunta

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado en estado `isPending=true`
- **WHEN** se renderiza el componente
- **THEN** existe un elemento con `role="status"` en el DOM
- **AND** el botón de submit está deshabilitado (`disabled` attribute)
- _Verificación vitest:_ `test_spinner_visible_when_is_pending_true`

#### Scenario: Spinner desaparece cuando llega la respuesta

- **GIVEN** `ChatPanel` con `useQueryKnowledge` mockeado pasando a `isPending=false` y `data` definido
- **WHEN** se renderiza el componente
- **THEN** no existe ningún elemento con `role="status"` en el DOM
- **AND** el botón de submit está habilitado
- _Verificación vitest:_ `test_spinner_hidden_when_response_received`

#### Scenario: la burbuja de Procesando usa el átomo Spinner, no puntos animados

- **GIVEN** `ChatPanel` con `isPending=true` y una `pendingQuestion`
- **WHEN** se renderiza el bloque de "Procesando"
- **THEN** ese bloque contiene el átomo `Spinner` (role="status")
- **AND** no existe ningún elemento con la clase `animate-bounce` en ese bloque
- _Verificación vitest:_ `test_processing_bubble_renders_spinner_atom_not_animated_dots`

#### Scenario: nunca hay más de un role="status" simultáneo mientras isPending

- **GIVEN** `ChatPanel` con `isPending=true` (con o sin `pendingQuestion`)
- **WHEN** se cuentan los elementos `role="status"` en el DOM
- **THEN** hay como máximo uno — `ChatComposer` ya no monta su propio `Spinner` en el botón de
  envío una vez que el transcript lo muestra
- _Verificación vitest:_ `test_at_most_one_role_status_element_while_pending`
