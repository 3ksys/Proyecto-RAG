# Política de review — lineage 2 de `conversation-domain-backend`

Lineage: **`conversation-domain-backend-2`**
Predecesor: `conversation-domain-backend`, estado **`escalated`**, 4R completo con ledger congelado
de 15 hallazgos.

## Por qué existe un lineage nuevo

El lineage 1 terminó en `escalated`, que es estado terminal: no habilita otra transacción de
corrección ni otra validación acotada. El validador acotado del fix delta demostró que el hallazgo
CRITICAL **C2 no quedó cerrado**, y el orquestador lo midió de forma independiente.

El usuario dio la acción explícita de mantenedor que `escalated` requiere. El arreglo mueve el
`candidate_tree`, así que el receipt del lineage 1 no puede cubrirlo. De ahí el lineage 2.

## Lo que este lineage NO vuelve a revisar

El lineage 1 corrió las cuatro lentes sobre el target completo y su ledger está congelado. Este
lineage revisa **únicamente el delta del arreglo de FIXVAL-001**. No reabre el diff original, no
relitiga los 13 hallazgos restantes, y no toca los cinco `declared_not_corrected`.

Seis de los siete arreglos del lineage 1 quedaron **verificados como cerrados** por su validador
acotado: C1, W3, W4, W5, W6 y S1+S4. Este lineage no los revisa de nuevo.

## El delta

Dos archivos:

| Archivo | Qué cambió |
|---|---|
| `application/services/conversation_title.py` | Se **borra** la rama `endswith(_ELLIPSIS)` y su prosa; queda el comentario que explica por qué se fue |
| `tests/unit/test_conversation_title.py` | Test nuevo del round trip, el contraejemplo agregado a la parametrización, y el test de la fila legada afirmando el comportamiento nuevo |

### Por qué borrar y no apretar la cota

Apretar la cota interna a `budget` hace la rama **inalcanzable**: un `head` dentro del presupuesto
de texto implica un total dentro de la cota, y eso ya salía por el retorno temprano. No quedaba una
tercera conducta que preservar. Borrarla no es preferencia de estilo, es lo único que deja el código
sin código muerto.

### Efecto sobre las filas legadas, medido

Una fila de 81 caracteres **normaliza una vez a 80** y desde ahí es estable
(`derive_title(derive_title(x)) == derive_title(x)`, verificado). Es estrictamente mejor que la
promesa anterior de devolverla intacta: con 81 caracteres esa fila **nunca podía renombrarse**, y
ahora sí. Y la población real es cero: la migración nunca corrió fuera de contenedores de test y el
cambio está sin mergear.

## Clasificación de riesgo

La clasificación se deriva del delta, no del cambio completo, y no de su tamaño — este proyecto no
usa umbral de líneas.

| Categoría High | Veredicto |
|---|---|
| Auth, security, update, payments | **No dispara** — el delta toca derivación de títulos y su test |
| Cambio de permisos | **No dispara** — ni RBAC ni RLS ni GUCs en el delta |
| Pérdida o exposición de datos | **No dispara** — sin cambios de persistencia; el efecto sobre filas legadas es una normalización a la cota que ya declara el spec |
| Integración con shell o procesos | **No dispara** |
| Chokepoint por el que pasa todo request | **No dispara** — `derive_title` corre solo cuando `POST /query` crea una conversación nueva |
| Modo de falla nuevo e invisible | **No dispara** — el delta ELIMINA uno: la rama producía 81 caracteres con la suite verde |
| Despierta código que ningún caller alcanzaba | **No dispara** — lo contrario, borra código |
| Dependencia de red en build o runtime | **No dispara** |

**Tier Medium ⇒ exactamente UNA lente.**

### Lente elegida: `review-reliability`

El riesgo dominante es precisamente lo que falló en el lineage 1: **una invariante afirmada en
cuatro artefactos que el código violaba, con la suite verde porque ninguna parametrización incluía
el contraejemplo.** Eso es cobertura y determinismo, no seguridad ni legibilidad.

La pregunta que esta lente tiene que responder: ¿el arreglo cierra el caso *y* la cobertura nueva
puede fallar por el motivo que declara, o quedó otro contraejemplo a una fila de parametrización de
distancia?

## Evidencia previa al review

- RED real antes del fix: `assert 81 <= 80`, dos tests en rojo (el round trip nuevo y la invariante
  parametrizada con el contraejemplo).
- GREEN después: 29 de 29 en `test_conversation_title.py`.
- Medición del arreglo, cuatro entradas: elipsis en la cota, token largo, palabras y fila legada de
  81 → **las cuatro dan 80 y el schema de renombrado las acepta**. Idempotencia sobre la
  normalizada: verdadera.
- Gates estáticos: `ruff check` limpio · `ruff format --check` 311 archivos · `mypy --strict` 145
  archivos · `lint-imports` **3 kept, 0 broken**.
- Dirigidos con `KB_REQUIRE_INTEGRATION=1` (título, endpoints unitarios, endpoints de integración y
  persistencia del turno): **95 passed**, cero skips, 65 segundos.
- Suite completa con el gate duro: corriendo al momento de escribir esta política; su resultado se
  anexa antes de los commits.

## Lo que queda fuera del target, a propósito

Los documentos untracked bajo `openspec/changes/conversation-domain-backend/` — `apply-progress.md`,
`reviews/`. Son la salida del review y ligarlos al snapshot previo garantiza `scope-changed` en el
gate del PR en el momento en que se escriba el ledger.

**Lección del lineage 1, que acá se aplica**: esa exclusión cubrió solo la mitad untracked, y tres
documentos **trackeados** del propio cambio (`design.md`, `tasks.md`,
`specs/conversation-persistence/spec.md`) entraron al target por `git diff`. El arreglo durable es
commitear los documentos de openspec ANTES de `review-start`. En este lineage el delta no los toca,
así que el problema no se repite; queda anotado para los próximos lotes.
