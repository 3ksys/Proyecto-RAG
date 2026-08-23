# Proposal: chat-url-canonicalization

**Carril: CHICO.** Sin migración, sin capability nueva de backend, sin auth/RLS. Frontend
únicamente; el backend queda intacto. Spec delta de una página + tasks inline, un batch de apply,
un lente de review.

## El defecto

Reportado por el usuario dos veces sobre `dev`: **hacer clic en "Nueva consulta" no limpia la
conversación.**

Secuencia que falla:

1. El usuario está en `/chat?new=1` → `chat/page.tsx` mapea `new=1` a `conversationId={null}` →
   panel limpio. Correcto.
2. El usuario pregunta → el `onSuccess` de `useQueryKnowledge` en `ChatPanel` corre
   `setActiveConversationId(data.conversation_id)` — adoptado **solo en memoria**. El URL sigue
   siendo `/chat?new=1`.
3. El usuario hace clic en "Nueva consulta" → `AppSidebar.tsx:140` tiene un `href="/chat?new=1"`
   **fijo** → es el MISMO URL en el que ya está → la prop `conversationId` no cambia → la guarda de
   fase de render de `ChatPanel` compara `null !== null` → false → no dispara nada → la conversación
   se queda en pantalla.

## Causa raíz

La decisión **D4** de `figma-conversation-chrome`
(`openspec/changes/archive/figma-conversation-chrome/proposal.md:179`), que congeló el URL. Su
contabilizado de costos estaba **incompleto**: declaró únicamente "recargar una pestaña `?new=1`
muestra un composer en blanco" y no previó que el **control primario de la pantalla queda muerto**.

El usuario aprobó retirar D4 y canonicalizar el URL.

## Por qué esto arregla el bug

Después de canonicalizar, el usuario está en `/chat/{id}`. "Nueva consulta" → `/chat?new=1` cruza
dos archivos de página → remontaje → `conversationId={null}` → panel limpio. Ese es exactamente el
camino que el usuario ya confirmó funcionando ("cuando selecciono una conversación de la lista y
luego le doy nueva consulta, funciona bien"). Canonicalizar mueve **todos** los casos al camino que
ya funcionaba.

## Alcance, acotado a propósito

Se canonicaliza **SOLO** la pestaña `?new=1`, y solo en la transición donde adopta su primer
`conversation_id` asignado por el servidor.

**NO** se canonicaliza `/chat` sin parámetro (resume-latest). Hacerlo cambiaría como efecto
colateral el comportamiento observable de otro requirement ratificado
(`bare-chat-resumes-latest-conversation`), y además hay cuatro aserciones e2e
(`analyst-flow.spec.ts:48,110,143,177`) que afirman `toHaveURL("/chat")` después de navegar a
`/chat`. Ese camino ya funciona: es un cambio de search param en el MISMO archivo de página, la prop
pasa de `undefined` a `null` y la guarda existente dispara. Se verifica con un test; no se cambia.

## Lo que carga el peso: prefetch antes de navegar

`/chat?new=1` y `/chat/{id}` son dos archivos de página DISTINTOS, así que `router.replace`
**desmonta** el panel y remonta el de la otra ruta. El panel remontado llama a
`useConversationTurns`, encuentra caché vacía, `turnsQuery.isLoading` pasa a `true` — lo que alimenta
`isHistoryLoading` y reemplazaría la respuesta que el usuario está leyendo por un estado de carga.
Ese flash visible es exactamente el costo que D4 se negó a pagar, y shipearlo sería una regresión.

Por eso la página hace `await queryClient.prefetchQuery(...)` de la MISMA clave que usa
`useConversationTurns` y **solo entonces** navega. El remontaje encuentra caché caliente,
`isLoading` es `false`, no hay flash.

**No se siembra la caché con `setQueryData`** desde la respuesta de la mutación: es imposible hacerlo
fielmente. `ConversationTurn` exige `turn_index` y `created_at`, y `ConversationDetail` exige `title`
y `updated_at` (`types/api.ts:126-144`); `QueryResponse` (`types/api.ts:60-90`) no transporta ninguno
de los cuatro. Fabricarlos metería un `title` inventado en la caché que alimenta el sidebar, mientras
el servidor deriva títulos con sus propias reglas de truncado. El prefetch mantiene al servidor como
autoridad y no fabrica nada.

## Deuda que este cambio cierra de paso

El **KNOWN GAP** documentado en `ConversationTitleClient.tsx` —el navbar no podía mostrar el título
de una pestaña `?new=1` que ya había respondido, porque es un hermano de `ChatPanel` sin store
compartido— queda cerrado **sin cambio de lógica**. Ese gap pedía "un mecanismo compartido (store o
cambio de ruta)"; el cambio de ruta es exactamente lo que este cambio introduce.

## Riesgos

| Riesgo | Mitigación |
|---|---|
| Flash de carga en el remontaje | Prefetch con `await` antes de `router.replace`, más un test que prueba el ORDEN (no solo que ambos ocurrieron) |
| Clave de prefetch derivando de la del hook | Una sola definición: `conversationTurnsQueryOptions`, consumida por el hook Y por el prefetch; probada por identidad de caché |
| Re-navegar en cada turno | El panel anuncia solo la PRIMERA adopción (compara contra `activeConversationId`) |
| Widening accidental a `/chat` sin parámetro | Guarda `isDetachedNewChat` en la página + test dedicado |

## Costo aceptado, declarado

D4 dio DOS razones, no una. La primera (el flash de carga) la resuelve el prefetch. La segunda —"un
`router.replace` remontaría la ruta dinámica y **refetchearía el detalle inmediatamente después de
responder**"— **sigue siendo cierta**: el prefetch ES ese fetch. Este cambio paga entonces **un
`GET /projects/{id}/conversations/{id}` extra por conversación nueva** (una vez por conversación, no
por turno: los turnos de seguimiento no re-anuncian nada).

Se acepta a ojos abiertos. La alternativa es que el control primario de la pantalla siga muerto, y un
request por conversación nueva es barato al lado de eso. La otra vía —sembrar la caché sin request—
quedó descartada arriba por imposible de hacer fielmente.

La tercera razón de D4 ("un URL que el usuario alcanza en un clic desde el sidebar") es justamente la
que falló: desde el sidebar se alcanza la LISTA, y "Nueva consulta" no lleva a la conversación —
lleva al URL en el que el usuario ya estaba.
