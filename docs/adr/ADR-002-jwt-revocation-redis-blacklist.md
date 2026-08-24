# ADR-002 — Revocación de JWT: blacklist en Redis + tokens de vida corta

| Campo | Valor |
|-------|-------|
| ID | ADR-002 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Obsoleto (superseded by ADR-038)

> **2026-08-24 (identity-authz-and-areas §5):** esta decisión asumía un IdP (Keycloak/Cognito) que
> emite un `jti` estable por token. Google —el IdP que reemplaza a Cognito en producción— **no
> emite `jti`** en sus ID tokens, así que una blacklist indexada por `jti` no tiene clave sobre la
> cual operar. `BlacklistPort`/`ValkeyBlacklistAdapter`/`AuthPort.revoke`/`POST /auth/logout` fueron
> retirados del código. Ver ADR-038 para la decisión de reemplazo (revocación por
> `users.status`/`users.tokens_valid_from` en Postgres). Este documento se conserva sin editar más
> abajo — es el registro histórico de por qué se eligió Redis+blacklist en su momento, no una
> descripción del comportamiento actual.

## Contexto

El sistema de RBAC multi-tenant requiere poder revocar un token en tiempo real — casos: logout explícito, baja de usuario, cambio de permisos, sesión comprometida. AD-002 del roadmap fue marcado como prioridad alta y bloqueante para B2.

Los JWT son stateless por diseño: una vez emitidos y firmados por el IdP (Keycloak en local, Cognito en AWS), son válidos hasta su fecha de expiración (`exp`). Sin un mecanismo de revocación explícito, un token comprometido o de un usuario dado de baja sigue siendo aceptado por el sistema hasta que expire naturalmente.

El sistema necesita que la revocación sea efectiva en el próximo request, sin ventanas de gracia de minutos.

## Decisión

**Tokens de vida corta** (access token con TTL de ~15 minutos) combinados con una **blacklist en Redis indexada por `jti`** (JWT ID, campo único por token).

El flujo de validación en cada request:
1. El `AuthPort` verifica la firma del JWT contra la clave pública del JWKS del IdP.
2. El `AuthPort` consulta si el `jti` del token está presente en la blacklist de Redis.
3. Si alguna de las dos verificaciones falla: 401 Unauthorized.

Al revocar un token (logout, baja), se inserta el `jti` en Redis con un TTL igual al tiempo restante hasta el `exp` original del token. Cuando el token habría expirado de todas formas, la entrada en Redis expira también — la blacklist nunca crece sin límite.

Los refresh tokens tienen vida más larga y permiten renovar el access token sin re-login. Su revocación también se gestiona via blacklist (`jti` del refresh token).

En caso de fallo de Redis, la política es **fail-closed**: si no se puede consultar la blacklist, se rechaza el request. Es más seguro denegar que permitir accesos potencialmente revocados.

## Consecuencias

- Revocación efectiva en menos de 1 request, sin esperar al `exp` del token.
- Redis ya está presente en el stack como broker de la cola Arq y como cache general — reutilizar el mismo servicio no agrega infraestructura nueva.
- La blacklist funciona de forma idéntica contra Keycloak (local) y Cognito (AWS) — el IdP solo firma el token; la blacklist es nuestra y no depende del proveedor.
- Cada request agrega una consulta a Redis. La latencia es del orden de sub-milisegundo en condiciones normales; es aceptable. Si se necesita reducirla, se puede agregar un cache local de corta vida (por ejemplo, 30 segundos) en el proceso de la API.
- La política fail-closed implica que si Redis cae, los requests autenticados fallan. Esto es un tradeoff consciente: la seguridad prima sobre la disponibilidad en el caso de revocaciones críticas. Se documenta en el runbook de operaciones de B2.

## Alternativas descartadas

### Solo tokens de vida corta (sin blacklist)

Elimina la complejidad de Redis en la ruta de validación, pero deja una ventana de hasta 15 minutos donde un token revocado sigue siendo válido. Insuficiente para el requisito de "revocación en tiempo real" — un usuario dado de baja puede seguir operando durante esos minutos.

### Introspección OAuth2 contra el IdP en cada request

Mueve la verificación de revocación al IdP (Keycloak/Cognito), que es el punto de verdad natural para el estado de las sesiones. El problema es el acoplamiento: cada request del backend produce una llamada de red al IdP, añadiendo latencia y una dependencia de disponibilidad. Si el IdP tiene un pico de carga o una interrupción parcial, todos los requests del backend se ven afectados. Rechazado por acoplamiento excesivo.

### Tokens opacos + sesión server-side

Elimina el problema de revocación porque el token no contiene información — el servidor consulta el estado de la sesión en cada request. Pero descarta el principal beneficio del JWT: ser stateless. Un sistema de sesiones server-side requiere almacenamiento de sesiones distribuido, coordinación entre instancias y complejidad operativa adicional. Rechazado.
