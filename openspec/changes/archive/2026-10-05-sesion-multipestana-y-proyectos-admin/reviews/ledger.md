# Ledger congelado — sesion-multipestana-y-proyectos-admin

> **Espejo, NO es un receipt.** Este archivo es un registro no autoritativo, escrito al archivar.
> No existe cadena nativa de review para este cambio: no hay lineage en
> `<git-common-dir>/gentle-ai/review-transactions/v1/`, ni topics `sdd/sesion-multipestana-y-proyectos-admin/review/*`
> en Engram (verify W2). Los lineages de este repo nunca pasan de la génesis, y un receipt escrito a
> mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.
> Fuente: el brief del orquestador, contrastado con los commits de corrección (todos ancestros de
> `6f4bf99`) y con `verify-report.md` §6.

- Operación: review 4R posterior al apply, carril Grande (auth, revocación de sesión, autorización de rutas).
- Lentes iniciales: **risk, reliability, resilience, readability** — una pasada cada una, Opus, effort `high`.
- Refuter: **un** lote. RELIABILITY-001 → `corroborated`.
- Transacción de corrección: **una**, con cuatro unidades de trabajo (53ecabe, df642f9, b176fad, edcb9c0)
  más dos commits de prosa que cierran READABILITY (223fcd6, 6e2fc8b).
- Validador acotado del fix-delta: **approve**, 0 filas `SCOPED`.

## Hallazgos

| id | severidad | claim | evidencia | estado |
|---|---|---|---|---|
| RISK | — | Ledger vacío | — | — |
| RELIABILITY-001 | CRITICAL | Una carga completa de `/logout` nunca difundía el logout: sin handoff corriendo no había canal, y las otras pestañas seguían autenticadas | inferential → `corroborated` por el refuter | fixed (53ecabe) |
| RELIABILITY-002 | WARNING | Bomba de fecha en `test_auth_session_revocation.py`: las aserciones del piso dependían del reloj de la base | inferential | fixed (df642f9) |
| RESILIENCE-001 = RELIABILITY-003 | WARNING | Un `GET /me` tardío devolvía a `authed` una sesión ya limpiada por `clear()` (dos lentes, mismo hallazgo) | inferential | fixed (b176fad) |
| READABILITY-001..005 | WARNING | Prosa rancia: docs, comentarios de config/diseño y del callback seguían describiendo el logout como puramente client-side o no cubrían el caso `superseded` | deterministic | fixed (edcb9c0, 223fcd6, 6e2fc8b) |

Detalle de evidencia de cada corrección (RED/GREEN por unidad): Engram
`sdd/sesion-multipestana-y-proyectos-admin/apply-progress/correction-4r`.

## Decisión previa al review (no es un hallazgo del ledger)

El guard `test_every_destructive_route_declares_its_containment` quedó rojo al registrarse
`DELETE /auth/session`: la ruta no exige capacidad, y declararla Propiedad bajo RLS habría sido falso.
El usuario eligió la **opción (a)**: un tercer mecanismo de contención, cerrado, **Fila propia
(`self-row`)** — c9ed731, fijado normativamente en
`conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`.
Evidencia en Engram `sdd/sesion-multipestana-y-proyectos-admin/apply-progress/correction-self-row`.
