# Ledger congelado — usuarios-invitacion-y-borrado

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply y a los gates, carril Grande. Target `680c0a0e..03080f61`.
- Lentes iniciales: **4R completo** — `risk`, `resilience`, `reliability`, `readability`; una pasada
  cada uno, Opus, effort `high`, lanzados en un mismo mensaje.
- Hallazgos severos: **ninguno**. Refuter: ninguno.

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RISK-001 | `api/routers/users.py` `_DEACTIVATE_USER_SQL` | WARNING | Desactivar escribía el piso de sesiones sin `GREATEST`: un pod con el reloj atrasado podía bajarlo y, al reactivar, revivir tokens viejos. **Confirmado por el orquestador.** | verified |
| RISK-002 | `DELETE /users/{id}` + `POST /users` | WARNING | Borrar y volver a crear un `pending` reinicia el cupo de reenvíos. | **aceptado** por el usuario (design §Riesgos aceptados) |
| RESILIENCE-001 | `lib/api/client.ts`, hooks de alta y reenvío | WARNING | Timeout de cliente de 10 s contra techo de SES de 8 s más dos transacciones: el cliente abortaba con el servidor ya comprometido y la UI invitaba a reintentar. | verified |
| RELIABILITY-001 | `api/user_invitations.py` (claim SQL) | WARNING | La poda de envíos de más de 24 h del SQL no tenía test; sus mutantes sobrevivían. | verified |
| RELIABILITY-002 | `api/user_invitations.py` (claim SQL) | WARNING | El borde de 60 s solo se probaba en la función pura, no en el SQL. | verified |
| RELIABILITY-003 | `lib/users/invitationLine.ts` | WARNING | La fecha local solo se probaba al mediodía UTC: un regreso a UTC sobrevivía. | verified |
| READABILITY-001 | `users.py` resumen OpenAPI de DELETE | WARNING | Prometía desactivar a los no `pending`; la ruta devuelve 409. | verified |
| READABILITY-002/003/004 | throttle, helper de tests, docstring del router | SUGGESTION | Docstrings desactualizados y helper desfasado. | verified |
| READABILITY-005 | orden de locks duplicado | SUGGESTION | Extraer a una función compartida. | fuera de alcance (ya fijado por test) |

- Transacción de corrección: **una**, `76f7a1ec..e59c54ee` (8 unidades + docs), 30 mutantes muertos.
- Validador acotado: **uno**, sobre ese delta. Veredicto `approve`, sin filas nuevas. Su única
  precisión (el alta de un Admin sí tiene línea de auditoría) se corrigió en design.md.
- Estado terminal: `approved`. Queda la mutación final (7.4) sobre el código que se embarca.
