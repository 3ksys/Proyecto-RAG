# Delta for jwt-revocation

> Trazabilidad: `design.md` §5. ADR-002 (blacklist Valkey por `jti`, fail-closed) queda invalidado:
> Google no emite `jti` estable, y D3 mueve la revocación al estado de la persona en la BD.

## REMOVED Requirements

### Requirement: insercion-en-blacklist-con-ttl

(Reason: Google no emite `jti`, así que no hay clave estable para blacklistear. La revocación pasa
a ser por `users.status`/`tokens_valid_from`, ver `identity-provisioning`.)
(Migration: `AuthPort.revoke(jti, exp)` y `ValkeyBlacklistAdapter` se eliminan. Ningún endpoint de
logout llama más a `revoke()`; el cliente simplemente descarta el token.)

### Requirement: consulta-de-blacklist-en-verify-token

(Reason: mismo motivo — no hay `jti` estable que consultar.)
(Migration: reemplazado por la lectura de `users.status`/`tokens_valid_from` en la resolución de
identidad, en cada request, ver `identity-provisioning` requirement
`revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist`.)

### Requirement: fail-closed-ante-valkey-no-disponible

(Reason: no hay más dependencia de Valkey en la revocación.)
(Migration: la propiedad fail-closed se conserva y cambia de sujeto — ahora es "si Postgres no
responde durante la resolución de identidad, propaga y da 401", fijado en
`identity-provisioning`.)

### Requirement: ttl-correcto-previene-acumulacion

(Reason: no hay blacklist que acumule claves.)
(Migration: None — no hay equivalente necesario; el estado de usuario no tiene TTL, se actualiza
por acción explícita del admin.)
