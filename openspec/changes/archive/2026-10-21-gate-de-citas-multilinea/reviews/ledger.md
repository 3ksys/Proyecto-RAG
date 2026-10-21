# Ledger congelado — gate-de-citas-multilinea

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Chico. Target `c0047c1a..ed3cbe0e` (commits `62f5b1fa`,
  `40aa26cc`, `ed3cbe0e`).
- Lente inicial: **uno**, `review-reliability` (el gate es una guarda). Opus, effort `high`, una pasada.
- Refuter: ninguno (sin hallazgos severos).

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RELIABILITY-001 | delta `ci-cd-scaffold/spec.md:38`; `scripts/check-spec-citations.py` (docstring ítem 7) | WARNING | Un marcador entre backticks con un `test_` entre backticks en la misma línea producía una cita sin resolver: al archivar, el gate habría salido 1. El docstring decía más de lo que hacía el código. **Confirmado por el orquestador ejecutando `_citation_at` sobre esa línea.** | verified |
| RELIABILITY-002 | `scripts/check-spec-citations.py` (regla `citaba`) | WARNING | `citaba` cortaba el resto de la línea y bloqueaba la continuación: podía esconder en silencio una cita viva. Sin instancia en el corpus actual. | verified |

- Transacción de corrección: **una**, `6345ba5f..eecec7e8`: `381bb946` (001), `416b6114` (002),
  `eecec7e8` (nota en tasks.md). Seis mutantes muertos. Corpus 2111 → 2110: la única fila perdida es
  `frontend-auth/spec.md:1489`, una fila tachada de una tabla de historial (mención, no cita; el test
  sigue citado tres veces más), verificado por el orquestador. Simulación de archive: 16 citas del
  delta, todas resuelven. Punto ciego residual declarado: "citaba `a`; ahora" con el nombre vivo recién
  en la línea siguiente.
- Validador acotado: **uno**, sobre `6345ba5f..eecec7e8`. Veredicto `approve`, sin filas nuevas;
  ningún marcador real del corpus queda tomado como mención.
- Estado terminal: `approved`.
