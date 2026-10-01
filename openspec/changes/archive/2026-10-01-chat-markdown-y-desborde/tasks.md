# Tasks — chat-markdown-y-desborde

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS): spec delta + tasks inline +
apply en una pasada + 1 lente. Origen: QA del deploy de dev (2026-10-01), dos defectos contra los
criterios del ticket del rebrand ("mantener jerarquía tipográfica y legibilidad en respuestas",
"no rompe el layout").

## Specs

- [x] 1.1 `specs/chat-query`: MODIFIED `render-answer-y-sources-como-citaciones` (jerarquía del
  markdown declarada por elemento; `min-w-0` + `break-words` en la respuesta).
- [x] 1.2 `specs/frontend-app-shell`: ADDED `el-documento-nunca-desborda-en-horizontal`.

## Código (Strict TDD)

- [x] 2.1 RED: `tests/unit/MessageBubble-markdown.test.tsx` (11 tests, 10 rojos por aserción; el de
  citas en lista/título nació verde: red de regresión), `test_the_content_column_may_shrink_below_its_content_width`
  (`app-layout.test.tsx`), guard `no-viewport-width-in-app.test.ts` (verde desde el inicio: cero
  ocurrencias medidas antes de escribirlo), e2e `chat-no-horizontal-overflow.spec.ts` (rojo medido:
  documento de 2275px en ventana de 1280).
- [x] 2.2 GREEN defecto 1: `MessageBubble.tsx` — `prose prose-sm` retirado; clases explícitas en el
  mapa `components` (h1–h6, p, ul/ol, li, strong, em, code, pre, table con wrapper scrolleable,
  th/td, blockquote, a); las clases de react-markdown (`language-*`, task-list) se conservan.
- [x] 2.3 GREEN defecto 2: `app/(app)/layout.tsx` — `min-w-0` en la columna de contenido y en
  `<main>` (causa raíz); defensivo `min-w-0` en la raíz de `MessageBubble` y `min-w-0 break-words`
  en la respuesta.
- [x] 2.4 Guard `no-app-shell-page-gutter.test.ts` actualizado: fijaba el string exacto de la clase
  de la columna.

## Verificación

- [x] 3.1 Focalizados + guards transversales verdes; `typecheck`, `typecheck:e2e`, `lint` limpios.
- [x] 3.2 Mutaciones: quitar `list-disc`, quitar `min-w-0` de la columna del shell.
- [x] 3.3 e2e `chat-no-horizontal-overflow` + `chat-single-scroller` ejecutados contra build real con
  mock backend.

## Follow-ups (del lente `review-reliability`, ver `reviews/ledger.md`)

- [ ] RELIABILITY-001 (WARNING): el MUST "las citas inline siguen resolviéndose dentro de título,
  ítem de lista, celda y cita" sólo se afirma para `h2` y `li`
  (`tests/unit/MessageBubble-markdown.test.tsx:103-112`); los wrappers de `td`/`th`/`blockquote`
  (`components/molecules/MessageBubble.tsx:217-223`) no tienen test. Agregar celda, encabezado de
  tabla y cita con `[source: X]`, y mutar reemplazando cada `makeCitationWrapper` por un elemento
  plano hasta ver el rojo.
