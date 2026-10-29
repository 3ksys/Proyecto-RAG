# Ledger congelado — matriz-acceso-retrieval

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Chico, **un lente** (`reliability`: el riesgo dominante es
  un test de frontera de seguridad que no pueda fallar). Target `origin/dev..da12d9ab`.
- Lente: una pasada, Opus, effort `high`. Hallazgos severos: **ninguno**. Refuter: ninguno.

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RELIABILITY-001 | `apps/backend/tests/integration/test_access_matrix_retrieval.py:773-788` | WARNING | El caso e2e `test_post_query_with_real_stores_cites_exactly_the_granted_folders` solo asevera `sources` (salida fusionada). `_lexical_or_degrade` convierte cualquier excepción de OpenSearch en `[]`, así que una rama léxica caída o mal cableada pasa igual porque pgvector solo produce el mismo conjunto. Una fuga léxica sí se vería; lo que no se ve es la ausencia de la rama. Las ramas están cubiertas por separado a nivel de nodo | info |

- Sin hallazgos severos no hay transacción de corrección ni validador acotado.
- Estado terminal: `approved`.
