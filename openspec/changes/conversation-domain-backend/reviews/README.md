# Notas de lifecycle — `conversation-domain-backend` (#2b-1)

Este archivo es **untracked y está fuera del target del review**. Existe para que la evidencia
que no puede vivir en `tasks.md` tenga un lugar, y para que nadie confunda cuatro checkboxes
abiertos con cuatro ítems de trabajo abiertos.

## El target, y las tareas 8.4 a 8.7

`review-start` cerró bien: identity `sha256:ef59a37e…`, `candidate_tree d81fb528…`,
`state reviewing`, `mode ordinary_4r`, `generation 1`, **37 paths — 16 trackeados + 21 untracked
declarados**. El manifest funcionó: `intended_untracked` volvió con los 21 paths, no vacío.

Pero **tres documentos del propio cambio quedaron dentro del target**, del lado trackeado:

```
openspec/changes/conversation-domain-backend/design.md
openspec/changes/conversation-domain-backend/tasks.md
openspec/changes/conversation-domain-backend/specs/conversation-persistence/spec.md
```

La instrucción de exclusión del orquestador cubría el **manifest de untracked**. Esos tres están
trackeados y modificados —las correcciones de H10, del hallazgo de `TYPE_CHECKING` y del texto del
spec— así que la mitad trackeada del target los levantó con `git diff`.

**Consecuencia**: cualquier edición posterior a esos tres mueve el `candidate_tree`, y el gate del
PR reporta `scope-changed`.

### Decisión: congelarlos

Las tareas **8.4 a 8.7 quedan sin marcar a propósito**. Su evidencia vive en `apply-progress.md`
—untracked, fuera del target— y en los artefactos de `reviews/`. Marcar los checkboxes sería
elegir entre dos cosas peores: marcar antes de ejecutar (evidencia no corrida) o marcar después y
garantizar un `scope-changed` que obliga a un lineage nuevo.

Cuatro checkboxes abiertos con evidencia completa es preferible a un receipt que el gate rechaza.

Las correcciones de **código** durante la transacción de corrección sí mueven el árbol, y eso está
previsto: el transaction distingue `initial_review_tree` de `final_candidate_tree`. Lo que no está
previsto es churn de documentación ajeno al fix.

### El arreglo durable para los próximos lotes

**Commitear los documentos de openspec ANTES de correr `review-start`.** Así llegan limpios, no
aparecen en `git diff`, y el target contiene únicamente lo que se entrega. La tanda #2a excluyó
openspec entero y lo logró; acá se excluyó solo la mitad untracked y se filtraron tres archivos.

La lección general: **el modelo de target de la herramienta no puede representar documentación que
narra su propia revisión.** Hay que sacarla del camino antes, no durante.

## H16 — por qué la mutación del `NULLIF` sobre `owner_sub` es vacua

La fila 4.4 de `tasks.md` prometía un RED inalcanzable. Quitar el `NULLIF` del eje de persona deja
el archivo de RLS en `17 passed`.

La causa son **dos mecanismos independientes, cada uno suficiente**:

1. `NULLIF(current_setting('app.current_user_sub', true), '')` convierte el GUC vacío en `NULL`, y
   `owner_sub = NULL` es falso para toda fila.
2. `owner_sub text NOT NULL CHECK (owner_sub <> '')` hace que una fila cuyo dueño sea el string
   vacío sea **inexpresable**, así que `owner_sub = ''` no matchea nada de todos modos.

Ningún test puede distinguirlos, porque el resultado observable es idéntico: 0 filas.

**Corrección al texto del spec.** `specs/conversation-persistence/spec.md` presenta el `NULLIF`
como el mecanismo que cierra el agujero. Es más preciso decir que el `CHECK` lo cierra y el
`NULLIF` es redundancia deliberada — o al revés, según cuál se saque primero. Lo importante para
quien mantenga esto: **son dos, y sacar uno "porque el otro ya cubre" deja el sistema con un solo
mecanismo sin que ningún test lo note.**

Ese texto NO se corrige acá: el spec está dentro del target y editarlo movería el
`candidate_tree`. Si una lente lo levanta, se corrige en la transacción de corrección; si no,
queda para el delta del próximo lote, registrado en este archivo.

Mismo patrón que el intento fallido de mutación sobre la trampa 2, donde cambiar solo el alias
(`AS message_count` → `AS msg_cnt_group_by`) no movió el guard: **una mutación cuenta sólo si
ataca lo que la aserción realmente lee.**

## Clasificación y lentes

Tier **High**, derivado del diff: cambia políticas de RLS, agrega un GUC, toma una decisión de
autorización (`Action.READ` en un endpoint que ahora escribe) y toca aislamiento multitenant.
Cuatro lentes, no una: `review-risk`, `review-reliability`, `review-resilience`,
`review-readability`, cada una una barrida exhaustiva.

Detalle de la clasificación y los 9 ítems declarados en `policy.md`.
