# Ledger congelado — evaluacion-de-respuestas

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, la mutación y los gates, carril Medio. Target `4124b37d..6fe98c04`.
- Lente inicial: **uno**, `review-reliability` (riesgo dominante: comportamiento del runner, métricas y
  tests). Opus, effort `high`, una pasada.
- Hallazgos severos: **ninguno**. Tres filas `info`, todas huecos de test donde un mutante habría
  sobrevivido. El orquestador decidió corregirlas igual.
- Refuter: ninguno (sin hallazgos severos inferenciales).

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RELIABILITY-001 | `runner.py:253-259` | WARNING | Ningún test verificaba los argumentos que el runner pasa a `uc.stream()`; `top_k`, `org_id` o `collection_ids` erróneos pasaban la suite y el reporte declaraba el `--top-k` del operador | verified |
| RELIABILITY-002 | `runner.py:241-249` | WARNING | Ningún test fijaba `llm`/`fast_llm`; intercambiarlos hacía generar con el modelo del juez mientras el reporte decía `judge_is_generator_model: false` | verified |
| RELIABILITY-003 | `runner.py:252` | SUGGESTION | El inicio del cronómetro (invocación de `stream()`) no estaba fijado; medir desde la apertura de sesión pasaba igual | verified |

- Transacción de corrección: **una**, solo tests, una unidad por hallazgo con su commit:
  `bdc672aa` (001), `a332ea2b` (002), `eeda27d1` (003), `c11e2763` (nota en tasks.md).
  Seis mutantes, todos muertos por aserción. `git diff 6fe98c04..c11e2763 -- apps/backend/src` vacío
  (verificado por el orquestador).
- Validador acotado: **uno**, sobre `6fe98c04..c11e2763`. Veredicto `approve`, sin filas nuevas. Sus dos
  salvedades (no podía correr git) las cerró el orquestador: diff de producción vacío, y el test de
  TTFT reescrito conserva las aserciones del caso sin deltas (`test_evaluate_answers_runner.py:553-558`).
- Estado terminal: `approved`.
