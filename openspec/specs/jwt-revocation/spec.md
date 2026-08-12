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

### Requirement: insercion-en-blacklist-con-ttl

`AuthPort.revoke(jti, exp)` MUST insertar el `jti` en Valkey con TTL igual a `max(exp - now, 0)` segundos. Si `exp` ya pasó (`exp < now`), MUST NOT insertar el `jti` (el token ya expiró naturalmente, no hace falta blacklistearlo). La key MUST tener un prefijo que evite colisiones con otras keys de Valkey (ej: `jwt:blacklist:{jti}`).

#### Scenario: revoke inserta jti en Valkey con TTL correcto

- **GIVEN** un `jti = "tok-abc"` y `exp = int(time.time()) + 900` (expira en 15 min)
- **WHEN** se llama `await blacklist.revoke("tok-abc", exp)`
- **THEN** la key `jwt:blacklist:tok-abc` existe en Valkey con TTL entre 895 y 900 segundos (margen por ejecución)
- _Verificación pytest:_ `test_revoke_sets_key_with_ttl` — fake Valkey que registra calls a `SET key value EX ttl`; assert key exists y TTL ≈ `exp - now`

#### Scenario: revoke con token ya expirado NO inserta en Valkey

- **GIVEN** un `jti = "tok-old"` y `exp = int(time.time()) - 60` (expiró hace 1 minuto)
- **WHEN** se llama `await blacklist.revoke("tok-old", exp)`
- **THEN** NO se inserta ninguna key en Valkey (el token ya es inválido por expiración)
- _Verificación pytest:_ `test_revoke_expired_token_no_insert` — fake Valkey; assert no keys insertadas

#### Scenario: la key en Valkey usa el prefijo correcto

- **GIVEN** `jti = "unique-id-123"`
- **WHEN** se llama `await blacklist.revoke("unique-id-123", future_exp)`
- **THEN** la key insertada es `jwt:blacklist:unique-id-123` (o el prefijo configurado), no solo `unique-id-123`
- _Verificación pytest:_ `test_revoke_key_has_correct_prefix` — assert que la key insertada en el fake coincide con `f"jwt:blacklist:{jti}"`

---

### Requirement: consulta-de-blacklist-en-verify-token

El adaptador OIDC MUST consultar la blacklist Valkey como parte de `verify_token()`, DESPUÉS de validar firma y claims. Si el `jti` del token está en la blacklist, MUST lanzar `AuthenticationError` indicando token revocado. La consulta MUST usar la misma convención de key que `revoke()`.

#### Scenario: token con jti en blacklist es rechazado por verify_token

- **GIVEN** un token JWT válido en firma y claims, con `jti = "tok-revoked"`
- **AND** la key `jwt:blacklist:tok-revoked` existe en Valkey (TTL > 0)
- **WHEN** se llama `await adapter.verify_token(revoked_token)`
- **THEN** lanza `AuthenticationError` con mensaje `"Token has been revoked"` (o equivalente)
- _Verificación pytest:_ `test_revoked_jti_in_verify_token_raises_auth_error` — fake Valkey con `jwt:blacklist:tok-revoked` presente; assert `pytest.raises(AuthenticationError)`

#### Scenario: token con jti no revocado pasa la verificación de blacklist

- **GIVEN** un token JWT válido con `jti = "tok-active"` NO presente en la blacklist
- **WHEN** se llama `await adapter.verify_token(active_token)`
- **THEN** NO lanza excepción por blacklist y retorna `Claims` normalmente
- _Verificación pytest:_ `test_non_revoked_token_passes_blacklist_check` — fake Valkey vacío; assert retorna `Claims`

#### Scenario: logout agrega jti a blacklist y la request siguiente con ese token retorna 401

- **GIVEN** un usuario autenticado con token `jti="tok-logout-test"` y `exp` futuro
- **WHEN** se llama `await auth_port.revoke("tok-logout-test", exp)` (flujo de logout)
- **AND** luego se llama `await adapter.verify_token(same_token)` con el mismo token
- **THEN** `verify_token()` lanza `AuthenticationError` (el jti está en blacklist)
- _Verificación pytest:_ `test_logout_then_verify_raises` — secuencia `revoke()` → `verify_token()` sobre mismo jti; assert `pytest.raises(AuthenticationError)`

---

### Requirement: fail-closed-ante-valkey-no-disponible

Cuando Valkey no está disponible durante la consulta de blacklist en `verify_token()`, el adaptador MUST lanzar `AuthenticationError` (rechazar el request). MUST NOT asumir que el token no está revocado cuando la blacklist es inaccesible. Este comportamiento implementa el requisito `AD-002` y mitiga el riesgo `R2` (fail-open accidental).

#### Scenario: Valkey caído en verify_token resulta en AuthenticationError (fail-closed)

- **GIVEN** un token JWT con firma válida y claims válidos
- **AND** Valkey no responde (conexión rechazada, timeout)
- **WHEN** se llama `await adapter.verify_token(valid_token)`
- **THEN** lanza `AuthenticationError` con mensaje indicando que la blacklist no está disponible
- **AND** MUST NOT retornar `Claims` (no se permite al request pasar)
- _Verificación pytest:_ `test_valkey_unavailable_fail_closed` — mock de cliente Valkey que lanza `ConnectionError`; assert `pytest.raises(AuthenticationError)` y NOT `isinstance(result, Claims)`

#### Scenario: Valkey caído en revoke no silencia el error

- **GIVEN** Valkey no responde
- **WHEN** se llama `await blacklist.revoke(jti, exp)`
- **THEN** lanza la excepción de conectividad (MUST NOT silenciar) para que el llamador (handler de logout) sepa que la revocación falló
- _Verificación pytest:_ `test_valkey_unavailable_revoke_raises` — mock Valkey con `ConnectionError`; assert que la excepción se propaga (no se traga)

#### Scenario: operación no crítica en Valkey caído (READ solo) sigue fail-closed

- **GIVEN** una request entrante con token válido en firma
- **AND** Valkey no disponible (la consulta de blacklist falla con timeout)
- **WHEN** el middleware llama a `verify_token()`
- **THEN** la response al cliente es HTTP 401 (NO 200, NO 500)
- _Verificación pytest (integración, parte de B2.7):_ `test_e2e_valkey_down_returns_401` — TestClient con Valkey mock que falla; assert `response.status_code == 401`

---

### Requirement: ttl-correcto-previene-acumulacion

Los `jti` en la blacklist MUST expirar automáticamente cuando el token subyacente expire (`TTL = exp - now`). Después del TTL, la key MUST desaparecer de Valkey sin intervención manual. Esto evita que la blacklist crezca indefinidamente (tokens revocados cuyos JWTs ya están expirados de todas formas no necesitan permanecer en la blacklist).

#### Scenario: key de jti expira después del TTL en Valkey

- **GIVEN** un `jti` insertado con `TTL = 2` segundos (para test)
- **WHEN** se espera 3 segundos
- **THEN** la key `jwt:blacklist:{jti}` ya NO existe en Valkey
- _Verificación (integración con Valkey real o fakeredis):_ `test_jti_key_expires_after_ttl` — usa `fakeredis` con tiempo simulado o un Valkey real vía testcontainer; assert `EXISTS jwt:blacklist:{jti}` retorna 0 tras expiración
