# Ledger congelado — usuarios-buscador-orden-y-alta-honesta

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Chico. Origen: P-10 (pedido del usuario) y UAT-54779
  (U-02a). Target `4bb334a2..581eab68` sobre `fix/uat-usuarios-tabla-y-alta`.
- Lente inicial: **uno**, `review-reliability`. Opus, effort `high`, una pasada.
- Refuter: ninguno (sin hallazgos severos).

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RELIABILITY-001 | `NewUserModal.tsx` (guarda de la rama de rechazo) | WARNING | La guarda contra un resultado viejo no tenía test en la rama de error: cerrar, reabrir y que falle la creación vieja mostraría ese error en el formulario nuevo. | verified |
| RELIABILITY-002 | `lib/users/usersFilter.ts` | WARNING | Buscar "activo" también traía "Inactivo" (substring) y no había forma de aislar por Estado. | verified |

- Transacción de corrección: **una**, `875d230a..ee6e0892`: `4acd1cd2` (001, test del rechazo tardío),
  `329d102c` (002, filtro de Estado por valor exacto; el buscador libre sigue por substring a
  propósito), `ee6e0892` (spec y tasks). Cuatro mutantes muertos.
- Validador acotado: **uno**, sobre `875d230a..ee6e0892`. Veredicto `approve`, sin filas nuevas.
- Estado terminal: `approved`.
