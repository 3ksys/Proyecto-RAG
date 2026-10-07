# Ledger congelado — citas-con-parentesis

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito por el actor de
> corrección. No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics
> `sdd/citas-con-parentesis/review/*` en Engram. Los lineages de este repo nunca pasan de la
> génesis, y un receipt escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar
> contra este archivo.
> Fuente: el brief del orquestador para la transacción de corrección, contrastado con el commit de
> corrección listado abajo.

- Operación: review posterior al apply y anterior a la mutación (tarea 2.5), carril Chico.
- Lentes iniciales: **reliability** — una pasada, Opus, effort `high`.
- Hallazgos severos: **cero**. La única fila es WARNING (`info`).
- Refuter: ninguno. Sin hallazgos severos inferenciales no hay lote que refutar.
- Transacción de corrección: **una**, de una sola unidad de trabajo (`134d429a`), con su propio
  límite de rollback (`resolveSourceIndex` en `apps/frontend/lib/citations.ts`).
- Validador acotado del fix-delta: **no se corrió**. La evidencia del fix es doble:
  1. El RED observado del test nuevo `test_exact_title_match_beats_an_earlier_substring_match`
     (`it.each` sobre `[source: manual.pdf]` y `(source: manual.pdf)`) contra el código previo:
     rc=1, falla por aserción en las dos filas (`expected n: 2`, `received n: 1`), y GREEN después.
  2. El mutante **M7** de la tarea 2.6 ejercita exactamente las líneas cambiadas: vuelve a colapsar
     las tres pasadas en un solo `if (… || … || …)` por grupo, y el test nuevo muere en sus dos
     filas (rc=1, por aserción).

## Hallazgos

| id | severidad | claim | estado |
|---|---|---|---|
| RELIABILITY-001 | WARNING (`info`) | `resolveSourceIndex` evaluaba las tres reglas de match por grupo en un solo `if (… \|\| … \|\| …)`, así que un grupo anterior que matcheaba de forma laxa le ganaba a uno posterior cuyo título era exacto (`Copia_de_manual.pdf` (1) y `manual.pdf` (2), marcador `[source: manual.pdf]` → 1, documento equivocado), contra la prioridad que promete su docstring | fixed (`134d429a`: una pasada sobre TODOS los grupos por regla — título exacto, `source_url` contiene X, X contiene el título —; gana la primera regla con acierto; X vacío sigue sin resolver. Escenario agregado al delta `chat-query`. RED observado por aserción, rc=1, antes del fix) |

## Mutación

La mutación de la tarea 2.6 corrió contra el código que se embarca: 7 de 7 muertos (M1-M7), cero
equivalentes, con el detalle en `tasks.md` 2.6.
Evidencia por unidad de trabajo: Engram `sdd/citas-con-parentesis/apply-progress`.
