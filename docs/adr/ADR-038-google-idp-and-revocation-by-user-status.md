# ADR-038 — Google como IdP y revocación por estado de usuario (supersede ADR-002)

| Campo | Valor |
|-------|-------|
| ID | ADR-038 |
| Fecha | 2026-08-24 |
| Autores | Equipo Mobeats |
| Supersede | ADR-002 (revocación de JWT: blacklist Redis + tokens de vida corta) |
| Enmendado por | `multi-domain-workspace-access` (2026-09-02) — la cláusula de `hd`, que pasa de un dominio único a membership exacto contra una lista. `sesion-multipestana-y-proyectos-admin` (2026-10-05, design D3) — la cláusula "logout client-side only": el logout del propio usuario revoca en el servidor con `DELETE /auth/session`. Ver los dos addenda en §Decisión y la nota en §Consecuencias. |

## Estado: Decidido

## Contexto

`identity-authz-and-areas` retira Cognito como identity provider en producción y adopta **Google**
(cuentas de Google Workspace) como IdP, con Keycloak local sin cambios para desarrollo. Verificado
contra el discovery document real de Google
(`https://accounts.google.com/.well-known/openid-configuration`):

- `issuer` es exactamente `https://accounts.google.com`, pero los ID tokens reales de Google emiten
  históricamente **ambas** formas: `accounts.google.com` y `https://accounts.google.com`.
- `id_token_signing_alg_values_supported` es `["RS256"]` únicamente.
- `claims_supported` es `["aud","email","email_verified","exp","family_name","given_name","iat",
  "iss","name","picture","sub"]` — **`jti` no está en la lista**, y en la práctica Google no lo
  emite.
- `end_session_endpoint` está **ausente** del discovery document — Google no publica RP-Initiated
  Logout.
- `revocation_endpoint` SÍ está presente (Google puede revocar sus propios tokens), pero queda
  fuera de alcance de este ADR — no es el mecanismo que este documento decide.

ADR-002 decidió una blacklist en Redis indexada por `jti`, con TTL igual al tiempo restante hasta
`exp`, consultada en cada `verify_token()`. Esa decisión depende estructuralmente de que el IdP
emita un `jti` estable y único por token. Google no lo hace. Sin rediseño, **todo login contra
Google sería rechazado en el primer request** por el requirement `jti` de
`_REQUIRED_STANDARD_CLAIMS` (`oidc_adapter.py`).

La ausencia de `end_session_endpoint` es un segundo problema independiente: incluso si la blacklist
sobreviviera de alguna forma, `POST /auth/logout` invalidando el `jti` no tiene ningún equivalente
de "cerrar la sesión en el IdP" al que redirigir — Google no expone esa operación via OIDC estándar.

## Decisión

**Revocación por estado de la fila `users`, no por token individual vía blacklist.**

- `users.status` (`pending` | `active` | `inactive`): un admin marca a una persona `inactive` y su
  **próximo request** es 401 — sin esperar la expiración del token, sin ventana de gracia, sin
  depender de que el usuario "cierre sesión".
- `users.tokens_valid_from` (`NOT NULL DEFAULT now()`): un admin puede invalidar **un** token
  específico (robado, sospechoso) sin desactivar a la persona entera, haciendo
  `UPDATE users SET tokens_valid_from = now()`. Cualquier token con `iat < tokens_valid_from` es
  401 en el siguiente request.
- Ambas comparaciones ocurren en `PostgresIdentityAdapter.resolve` (`identity-provisioning`), que ya
  lee la fila de `users` en cada request protegido — agregar la comparación no cuesta una consulta
  extra, reutiliza la que ya existía para resolver `org_id`/permisos.
- `BlacklistPort`, `ValkeyBlacklistAdapter`, `AuthPort.revoke(jti, exp)` y el endpoint
  `POST /auth/logout` se **eliminan** — código muerto sin `jti` que consumir, siguiendo el
  precedente de este repo de no dejar estructura inerte (`app.current_project_ids`, "es
  decorativo").
- Cambios de contrato en `OIDCAuthAdapter` (`oidc_adapter.py`):
  - `jti` se retira de `_REQUIRED_STANDARD_CLAIMS`; `Claims.jti` se llena con
    `payload.get("jti", "")` y queda como dato de log, nunca como guard.
  - `require_iat: True` — antes `False`. La revocación por `tokens_valid_from` necesita `iat` para
    comparar; hacerlo obligatorio en la capa criptográfica cierra la ventana un nivel antes de
    donde ya la cerraba el resolver de identidad (que se mantiene como defensa en profundidad, no
    se retira).
  - `iss` acepta una TUPLA de formas válidas (`accounts.google.com`,
    `https://accounts.google.com`) — python-jose admite un iterable en la opción `issuer`.
  - `email_verified` MUST ser verdadero; `hd` MUST igualar el dominio de Workspace configurado
    (`google_workspace_hd`, nuevo setting). La ausencia de `hd` (cuentas personales `@gmail.com`,
    que Google nunca marca con `hd`) se rechaza con un mensaje que nombra la causa real ("no es una
    cuenta de este Workspace"), no un genérico "claim faltante" — confundir las dos cosas manda a
    quien lee el log a depurar un token roto en vez de notar que alguien probó con su cuenta
    personal.

    > **2026-09-02 (`multi-domain-workspace-access`):** la cláusula de `hd` de arriba quedó
    > **AMPLIADA, no revocada**, y se conserva tal como se decidió a propósito: un ADR es el
    > registro de qué se decidió y cuándo, y reescribirlo destruiría ese registro. El texto
    > original —"`hd` MUST igualar el dominio de Workspace configurado"— era correcto en su
    > momento: había exactamente un dominio. Hoy `GOOGLE_WORKSPACE_HD` es una **lista separada
    > por comas** y el contrato vigente es **membership exacto** contra el conjunto filtrado
    > `Settings.google_workspace_hds`: `hd` MUST igualar EXACTAMENTE UNO de los dominios
    > configurados —nunca por sufijo, subdominio ni wildcard, que en dominios es un bypass de
    > autenticación— y el mensaje de rechazo enumera TODOS los configurados. El resto de la
    > cláusula (`email_verified`, y el tratamiento de la AUSENCIA de `hd`) sigue vigente sin
    > cambios. Un segundo dominio de Workspace **no** está fuera de contrato. Spec normativa
    > vigente: `openspec/changes/multi-domain-workspace-access/specs/oidc-jwks-validation/spec.md`.
- **Logout pasa a ser client-side only.** El frontend descarta el token/sesión local; no hay una
  llamada de revocación server-side que el botón de logout del usuario dispare. La revocación
  server-side sigue existiendo, pero como acción de **administrador** (`status`/
  `tokens_valid_from`), nunca como algo que el propio usuario invoque sobre sí mismo.

    > **2026-10-05 (`sesion-multipestana-y-proyectos-admin`, design D3):** la cláusula de arriba
    > quedó **REVERTIDA en su parte operativa**, y se conserva tal como se decidió por la misma
    > razón que el addendum de `hd`: un ADR registra qué se decidió y cuándo. Hoy el logout del
    > propio usuario **sí** revoca en el servidor, y lo hace con el **mismo mecanismo** que este
    > ADR eligió: `DELETE /auth/session` (autenticada con `get_current_claims`) ejecuta
    > `UPDATE users SET tokens_valid_from = GREATEST(tokens_valid_from, :floor) WHERE id = :sub`
    > con `:floor = revocation_floor()` (el segundo siguiente del reloj de la app). No revive la
    > blacklist ni `POST /auth/logout`, que siguen retirados. El cliente (`oidc.ts::logout`)
    > captura el token, **inicia** el revoke sin esperarlo, limpia local y avisa a las otras
    > pestañas; el revoke nunca bloquea ni impide la limpieza local. Lo que se mantiene: la
    > revocación sigue siendo **por persona**, no por token — el logout cierra las sesiones del
    > usuario en todos sus dispositivos (pérdida aceptada en el design), y un login que termina
    > en el mismo segundo del logout recibe 401 y se reintenta. Spec normativa vigente:
    > `openspec/changes/sesion-multipestana-y-proyectos-admin/specs/backend-session-tokens/spec.md`
    > y `.../specs/frontend-auth/spec.md` (`logout-limpia-token-y-revoca-sesion`).

## Consecuencias

- Redis/Valkey **sigue en el stack** — el pool de conexiones de `arq` (cola de jobs del worker) lo
  sigue usando. Este ADR retira un consumidor de Redis, no a Redis mismo.
- La propiedad fail-closed de ADR-002 ("si el backend de revocación no responde, se rechaza") se
  conserva y cambia de sujeto: antes era "si Valkey no responde, 401"; ahora es "si Postgres no
  responde durante la resolución de identidad, 401" — misma garantía, otra dependencia.
- Revocar una PERSONA (`status='inactive'`) es ahora más fuerte que revocar un TOKEN — no hay
  ventana de vida del token en absoluto, ni siquiera los ~15 minutos que ADR-002 aceptaba como
  tradeoff.
- Se pierde la granularidad "revocar exactamente este token sin tocar los demás dispositivos de la
  misma persona" que una blacklist por `jti` sí tenía — `tokens_valid_from` invalida TODOS los
  tokens emitidos antes de ese instante, no uno solo. Aceptado: el caso de uso real (token robado,
  admin lo invalida) casi siempre quiere invalidar todo lo emitido hasta ahora, no un dispositivo
  puntual.
- El logout del propio usuario deja de tener un efecto server-side inmediato — un token robado
  ANTES del logout del dueño legítimo sigue siendo válido hasta su `exp` natural, a menos que un
  admin intervenga con `tokens_valid_from`. Este es el tradeoff explícito de moverse a un IdP sin
  `end_session_endpoint`.
  **Superado el 2026-10-05** (ver el addendum D3 en "Decisión"): el logout sube
  `tokens_valid_from` del propio usuario, así que un token robado antes del logout deja de valer
  en cuanto el revoke llega al backend. La ventana que queda es la de un revoke que no llega
  (red caída o backend viejo, que responde 405): ahí rige el texto original de esta consecuencia.
- Diez capabilities de spec nombraban normativamente la blacklist/`jti`/`AuthPort.revoke` y
  requirieron delta en este mismo cambio: `jwt-revocation` (retirada como capability completa),
  `auth-integration-tests`, `auto-instrumentation`, `adrs-docs` (este mismo archivo), `frontend-auth`,
  `frontend-e2e`, `jwt-middleware`, `oidc-jwks-validation`, `rbac-authorization`, `redis-valkey`.

## Alternativas descartadas

### Mantener la blacklist, keyeada por un `jti` sintético generado por el backend

El backend podría fabricar su propio `jti` (p. ej. un hash de `sub` + `iat`) e insertarlo en la
misma blacklist Redis. Rechazado: un `jti` sintético a partir de `sub`+`iat` no es único por sesión
si dos tokens del mismo usuario comparten `iat` (mismo segundo), y complica el modelo sin resolver
el problema real — la revocación por PERSONA es lo que el producto necesita (D6, admin desactiva a
alguien), no la revocación por TOKEN individual como caso principal.

### Introspección contra `revocation_endpoint` de Google en cada request

Google expone `revocation_endpoint`, pero es para que un cliente revoque SUS PROPIOS tokens
(logout), no para que un resource server consulte "¿este token sigue siendo válido?" — no es un
endpoint de introspección (RFC 7662). No resuelve el problema de revocación por decisión del admin.

### Esperar a que Google emita `jti` en el futuro

No hay compromiso público de Google de agregar `jti` a sus ID tokens — la lista
`claims_supported` del discovery document es la superficie estable a día de hoy. Diseñar contra una
promesa no verificable es la clase de riesgo que este documento evita nombrando explícitamente qué
se verificó y qué no.
