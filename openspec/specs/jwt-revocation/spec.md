# Spec: jwt-revocation

> **Capability:** `jwt-revocation`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/jwt-revocation/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `jwt-revocation` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.6 |
| Trazabilidad proposal | §What Changes §6 — "Mecanismo de revocación según AD-002"; §Riesgos R2 (fail-open) |
| Decisiones resueltas | ADR-002 (blacklist `jti` en Valkey, TTL=exp, **fail-closed**); ADR-016 (Valkey oficial) |
| ADR relacionados | ADR-002, ADR-016 |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/auth/valkey_blacklist.py` (nuevo), `ports/auth_port.py` (método `revoke()` — ya declarado) |
| Depende de | B1 (Valkey corriendo en `mobeats-kb-valkey:6379`) |
| Habilita | B2.3 (el adaptador OIDC llama al blacklist antes de retornar Claims), B2.4 (middleware) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_valkey_blacklist.py` |

---

## Nota de testing (Strict TDD)

La blacklist Valkey se testea con un **fake de Valkey en memoria** (dict Python) para los unit tests, y con un **Valkey real vía testcontainer o `fakeredis`** para los tests de integración de B2.7. Los unit tests MUST cubrir: inserción con TTL, consulta de presencia, ausencia (token no revocado), y **el escenario crítico de fail-closed** (Valkey no disponible → rechaza). Los tests MUST escribirse ANTES de la implementación.

---

## Requirements

**Ninguno. Esta capability quedó SIN requirements al archivar `identity-authz-and-areas`** (merge
del 2026-09-02): su bloque `## REMOVED Requirements` retiró los CUATRO requirements que tenía
(`insercion-en-blacklist-con-ttl`, `consulta-de-blacklist-en-verify-token`,
`fail-closed-ante-valkey-no-disponible`, `ttl-correcto-previene-acumulacion`), con 10 escenarios en
total. ADR-002 (blacklist Valkey por `jti`, fail-closed) quedó invalidado: Google no emite un `jti`
estable, así que no hay clave que blacklistear.

La revocación NO desapareció — cambió de mecanismo y de dueño. Vive ahora en:

- `identity-provisioning` §`revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist`
  (`users.status` / `users.tokens_valid_from`, leídos en cada request).
- `jwt-middleware` §`revocacion-en-tiempo-real-por-request` (los tres rechazos, y la propiedad
  fail-closed con Postgres como sujeto en lugar de Valkey).

El registro de cada retiro está abajo. **Es registro histórico NO normativo**: nada de lo que sigue
es un requirement vigente.

---

## Retiros al archivar `identity-authz-and-areas` — registro NO normativo

### Retirado: `insercion-en-blacklist-con-ttl`

- **Reason:** Google no emite `jti`, así que no hay clave estable para blacklistear. La revocación
  pasa a ser por `users.status`/`tokens_valid_from`, ver `identity-provisioning`.
- **Migration:** `AuthPort.revoke(jti, exp)` y `ValkeyBlacklistAdapter` se eliminan. Ningún endpoint
  de logout llama más a `revoke()`; el cliente simplemente descarta el token.

### Retirado: `consulta-de-blacklist-en-verify-token`

- **Reason:** mismo motivo — no hay `jti` estable que consultar.
- **Migration:** reemplazado por la lectura de `users.status`/`tokens_valid_from` en la resolución de
  identidad, en cada request, ver `identity-provisioning` requirement
  `revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist`.

### Retirado: `fail-closed-ante-valkey-no-disponible`

- **Reason:** no hay más dependencia de Valkey en la revocación.
- **Migration:** la propiedad fail-closed se conserva y cambia de sujeto — ahora es "si Postgres no
  responde durante la resolución de identidad, propaga y da 401", fijado en
  `identity-provisioning`.

### Retirado: `ttl-correcto-previene-acumulacion`

- **Reason:** no hay blacklist que acumule claves.
- **Migration:** None — no hay equivalente necesario; el estado de usuario no tiene TTL, se
  actualiza por acción explícita del admin.
