# Ledger congelado — alta-de-fuente-formatos-del-backend

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Chico. Origen: UAT-54777. Target `53d09da1` y
  `a422b1d3` sobre `fix/uat-formatos-de-carga`.
- Lente inicial: **uno**, `review-reliability`. Opus, effort `high`, una pasada.
- Refuter: ninguno (sin hallazgos severos).

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RELIABILITY-001 | `NewAreaSourceModal.tsx` (tope por formato); `apps/backend/.../routers/sources.py:~819-843` | WARNING | Cerca del tope global de 25 MiB el backend devuelve 413 (aplica el tope al cuerpo multipart entero) y el modal mostraba "Intentá de nuevo": todo reintento fallaba igual. | verified |
| RELIABILITY-002 | `NewAreaSourceModal.test.tsx` | WARNING | Ningún test usaba un tamaño igual al tope: el mutante `>=` sobrevivía. | verified |

- Transacción de corrección: **una**, `d758f2dd..f3db19c2`: `8fbd25a2` (002, tests en el tope exacto),
  `50bddee5` (001, mensaje de tamaño ante un 413, sin margen inventado en el cliente), `f3db19c2`
  (nota en tasks.md). Dos mutantes muertos.
- Validador acotado: **uno**, sobre `d758f2dd..f3db19c2`. Veredicto `approve`, sin filas nuevas;
  confirmó que el cast lee el `ApiError.status` real que lanza `throwForErrorResponse`.
- Estado terminal: `approved`.
