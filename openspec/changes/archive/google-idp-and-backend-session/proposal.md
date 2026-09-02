# Proposal — Google como IdP y sesión emitida por el backend

Change ID: `google-idp-and-backend-session` | Carril: **Grande** (toca auth) | Modo SDD: hybrid
Depende de: `identity-authz-and-areas` (autorización desde la base, ya shipeado, sin archivar)

## Trazabilidad PRD

`docs/requirements/prd-knowledge-platform-v1.0.0.md`:

- **:117** — «Token: JWT firmado con RS256, claims incluyen `org_id`, `project_ids[]`, `roles[]`».
  Este cambio adopta RS256. Los claims de autorización NO se adoptan: `identity-authz-and-areas`
  ya movió `project_ids`/`roles` del token a la base (`GET /me`), así que esa mitad de :117 está
  superada por una decisión posterior y shipeada. Divergencia PREEXISTENTE, documentada acá porque
  este cambio la hace visible, no porque la introduzca.
- **:122** — «Requerimiento crítico: el acceso a un proyecto debe ser revocable **en tiempo real**.
  El RBAC Service debe invalidar el JWT scope sin necesidad de que el usuario haga logout».
  Es la restricción que gobierna el diseño entero (ver `design.md` D5). Una sesión de 8 h solo es
  admisible porque el middleware resuelve estado y permisos contra la base en CADA request.
- **:89** — servicios stateless, sesión vía JWT. Se preserva: no hay sesión en memoria ni store.
- **:508** — todos los endpoints requieren `Authorization: Bearer {jwt}`. Se preserva el transporte;
  cambia QUIÉN firma el JWT.
- **:75** — «Auth / RBAC | AWS Cognito». Desactualizado (Cognito retirado). Drift preexistente.

## Por qué

El login de la plataforma debe usar el correo corporativo de Tekiio, con Google Workspace como
IdP. El cliente ya entregó el OAuth Client ID, el secret y el dominio (`tekiio.com.ar`).

La infraestructura OIDC ya está shipeada, pero **una medición contra el client real invalidó el
supuesto sobre el que estaba construida**. El frontend hace el intercambio de código en el browser
como cliente público. Google lo rechaza:

```
[3] Code exchange WITHOUT client_secret   -> HTTP 400  invalid_request / client_secret is missing
[4] CONTROL: same code, WITH secret       -> HTTP 200  ACEPTADO
[6] Refresh WITHOUT client_secret         -> HTTP 400  invalid_request / client_secret is missing
```

El client es de tipo «Web application», el único tipo de Google para web, y Google le emite secret
incondicionalmente. El pedido a infraestructura afirmaba «Ningún client secret… PKCE con cliente
público»: esa afirmación era aspiracional y **es falsa**. Hay que corregirla antes de pedir el
client de producción.

Segunda rotura, independiente: la renovación de sesión usa `signinSilent({prompt:'none'})`, que
oidc-client-ts implementa con un iframe oculto. Medido:

```
$ curl -D - "https://accounts.google.com/o/oauth2/v2/auth?..."
X-Frame-Options: DENY
```

Google rehúsa ser embebido, así que ese mecanismo no puede funcionar — no por el secret, sino
porque el transporte no existe.

## Qué se hace

El intercambio de código se muda al backend, que tiene el secret. Una vez ahí, el id_token de
Google deja de viajar al browser: el backend valida el id_token UNA vez y emite **su propio** token
de sesión (RS256, 8 h). Alternativa descartada y por qué: `design.md` D2.

## Alcance

**Dentro:** endpoint de intercambio + emisión de sesión; middleware validando el token propio;
arranque de PKCE en el frontend; retiro de `silentRenew`; secret y clave de firma en Secrets
Manager; los cinco valores de config a Google; copy `loginWith` a Google.

**Fuera, explícito:** refresh tokens de Google (nunca se piden), cookies httpOnly, CSRF, BFF
completo, client de producción. Ninguna migración: no hay tabla nueva; `users.status` y
`users.tokens_valid_from` ya existen.

## Módulos afectados

| Módulo | Cambio |
|---|---|
| `apps/backend/.../api/routers/` | router de auth NUEVO (hoy no existe ninguno) |
| `apps/backend/.../api/middleware/auth.py` | valida el token propio, NO el de Google |
| `apps/backend/.../infrastructure/adapters/auth/` | adapter de intercambio con Google + firma/verificación de sesión |
| `apps/backend/.../api/settings.py` | client id/secret de Google, clave de firma, TTL |
| `apps/frontend/lib/auth/oidc.ts` | `login()` dueño del PKCE; `handleCallback` al backend; `silentRenew` retirado |
| `apps/frontend/app/providers.tsx`, `lib/api/client.ts` | tres call sites de `silentRenew` |
| `charts/`, `.gitlab/ci/build.yml`, `infra/secrets/` | cinco valores + dos secrets |

## Rollback

Todo el cambio de IdP es reversible por configuración porque Cognito sigue existiendo: revertir los
cinco valores a Cognito devuelve el login anterior. El código nuevo (endpoint + emisión de sesión)
NO es reversible por config — si hay que volver atrás con código ya desplegado, el revert es del
commit de frontend+backend en conjunto, nunca de una mitad: front y back tienen que coincidir en
quién firma el token o el login se rompe con las dos mitades pareciendo correctas.

Orden de despliegue obligatorio: backend primero (acepta el token propio), frontend después. Un
frontend nuevo contra un backend viejo manda un token que el middleware no sabe validar.
