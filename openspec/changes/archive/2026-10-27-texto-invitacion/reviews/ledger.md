# Ledger congelado — texto-invitacion

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Chico, **un lente** (`reliability`: el riesgo dominante es
  un test que pase con el texto viejo y con el nuevo). Target `origin/dev..4178e3c4`.
- Lente: una pasada, Opus, effort `high`. Hallazgos severos: **ninguno**. Refuter: ninguno.

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RELIABILITY-001 | `tests/unit/test_invitation_message.py:71-87` | SUGGESTION | El nombre hostil del test de escapado no contiene comillas, así que un mutante `quote=False` sobre el nombre sobrevive. No es explotable (el nombre va en un nodo de texto, no en un atributo); el link sí está cubierto | info |

- Sin hallazgos severos no hay transacción de corrección ni validador acotado.
- Estado terminal: `approved`.
