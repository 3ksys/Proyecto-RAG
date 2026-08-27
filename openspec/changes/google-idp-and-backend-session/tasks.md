# Tasks — Google como IdP y sesión emitida por el backend

Batches por clúster de dependencias, techo ~250k tokens y piso ~4 unidades por batch (medido:
batchear sale 2,14× más barato por unidad). **Checkpoint del orquestador entre batches** — es lo que
atrapó tres errores de planificación en ciclos anteriores.

Orden obligatorio: B1 → B2 → B3 → B4. B1 y B2 son backend y se despliegan antes que B3 (frontend);
un frontend nuevo contra un backend viejo manda un token que el middleware no sabe validar.

Strict TDD activo: test rojo antes de implementación en cada unidad.

---

## B1 — Token de sesión propio (backend, sin Google todavía)

Se puede mergear y desplegar solo: el middleware acepta el token propio, y como todavía nadie lo
emite, el login sigue andando por Cognito. Es el batch que hace verificable el resto.

- [ ] **1.1** Port + adapter de sesión: firmar y verificar RS256 con claims `iss`/`aud`/`sub`/`jti`/`iat`/`exp` y NADA más (design D4). Tolerancia de clock skew EXPLÍCITA, no la default de la librería.
- [ ] **1.2** `settings.py`: clave privada de firma, `iss` y `aud` propios, TTL de sesión (default 8 h). Validación de arranque que RECHACE el proceso si la clave falta o el TTL es absurdo — mismo patrón que `_require_google_workspace_hd_when_google_is_the_issuer`.
- [ ] **1.3** Middleware: validar el token propio. **Una sola forma de token** (design D6). El camino de Google sale del middleware.
- [ ] **1.4** Chequeo per-request de `users.status` y `token.iat < users.tokens_valid_from` (design D5, PRD :122). Sin esto la sesión de 8 h viola el requerimiento crítico.
- [ ] **1.5** Tests: firma/verificación, vencido, manipulado, `iss` ajeno, `aud` ajeno, `iat` anterior a `tokens_valid_from`, usuario `inactive`. **Y el test que exige que un id_token de Google VÁLIDO sea RECHAZADO por el middleware** (design D6) — sin ese test la mitigación no está verificada, solo escrita.
- [ ] **1.6** Mutación obligatoria sobre el validador: es frontera de seguridad. Mutar cada rama de rechazo (firma, `exp`, `iss`, `aud`, `status`, `tokens_valid_from`) y confirmar rojo en cada una. Una guarda verde por coincidencia acá es un bypass de auth.

## B2 — Intercambio de código con Google (backend)

- [ ] **2.1** Adapter del token endpoint de Google: POST server-side con `client_secret`, `code`, `code_verifier`, `redirect_uri`, `grant_type`. **Sin** `access_type=offline` (design D7).
- [ ] **2.2** Router de auth NUEVO (hoy no existe): `POST /auth/session` recibe `{code, code_verifier}` → intercambia → valida el id_token con `OIDCAuthAdapter` (firma, `aud`, `hd=tekiio.com.ar`, `exp`) → resuelve el usuario por `idp_subject` → emite el token propio.
- [ ] **2.3** `settings.py`: `GOOGLE_OAUTH_CLIENT_ID` y `GOOGLE_OAUTH_CLIENT_SECRET`.
- [ ] **2.4** Caminos de denegación DISTINGUIBLES, mapeados a los cuatro códigos que el frontend ya sabe mostrar (`inactive_account`, `no_project_access`, `access_check_failed`, `invalid_token`). Un error genérico acá reintroduce la pantalla muda que este diseño ya arregló una vez.
- [ ] **2.5** El error de Google NO se filtra crudo al cliente: `client_secret is missing` o similar es información de configuración nuestra. Log completo, respuesta genérica.
- [ ] **2.6** Tests unitarios + integración con un token endpoint de Google falso: éxito, `hd` ajeno, `aud` ajeno, código ya usado, timeout de Google, usuario inexistente, usuario `inactive`.
- [ ] **2.7** Mutación sobre el endpoint: es frontera de seguridad. En particular mutar la validación de `hd` y la de `aud`.

## B3 — Frontend

- [ ] **3.1** `login()`: armar la URL de autorización con PKCE S256 propio, `state`, y el `code_verifier` en `sessionStorage` (NUNCA `localStorage`, riesgo R6).
- [ ] **3.2** `handleCallback`: validar `state`, postear `{code, code_verifier}` a `/auth/session`, guardar el token propio en `authStore`. Ya no usa `signinRedirectCallback()`.
- [ ] **3.3** Retirar `silentRenew` y arreglar sus TRES call sites: `providers.tsx` (dos) y `client.ts` en el retry de 401 (design D8). Un 401 pasa a mandar al login. **Cambio de comportamiento observable** — necesita test propio, no solo compilar.
- [ ] **3.4** `authStore.setSession` sobre el token propio: ya resuelve permisos por `GET /me`, así que el cambio es de forma de token, no de flujo.
- [ ] **3.5** Copy `loginWith` → Google en los dos locales, y **tensar** `login-copy.test.ts` para EXIGIR que nombre Google. Su docstring ya dice que ese momento es cuando los cinco valores se voltean. Satisface el MUST pendiente `copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1`.
- [ ] **3.6** Tests: callback exitoso, `state` que no coincide, `/auth/session` devolviendo cada uno de los cuatro códigos, 401 llevando al login sin intentar renovar.
- [ ] **3.7** Grepear `silentRenew` y `signinRedirectCallback` en todo `tests/` antes de dar por hecho el batch: un set dirigido es ciego justo donde está el cambio, y saltear eso ya costó 18 tests rotos en un commit reportado como verde.

## B4 — Config, secrets y despliegue

- [ ] **4.1** `mobeats-kb/dev/google-oauth` en Secrets Manager (client secret) y la clave de firma; extender `infra/secrets/40-external-secret-app.yaml`.
- [ ] **4.2** `charts/mobeats-kb/values-dev.yaml`: los cuatro valores al trío de Google + `googleWorkspaceHd: "tekiio.com.ar"`. **Borrar** el candidato `mobeats.io` anotado, que es incorrecto.
- [ ] **4.3** `.gitlab/ci/build.yml`: `NEXT_PUBLIC_OIDC_ISSUER` a `https://accounts.google.com`, `NEXT_PUBLIC_OIDC_CLIENT_ID` desde variable de CI, redirect ya correcto. **Todo en el mismo commit que 4.2.**
- [ ] **4.4** Runbook de despliegue con el ORDEN (backend antes que frontend) y el rollback por config a Cognito.
- [ ] **4.5** Corregir el pedido a infraestructura: la línea «Ningún client secret» es falsa y ese documento ya circuló. Necesario antes de pedir el client de producción.
- [ ] **4.6** Verificar el login real end-to-end en dev con una cuenta `@tekiio.com.ar`. Confirmar además el **paso 4** del pedido (Workspace marcó el Client ID como confiable) — si está bloqueado el síntoma es un error de login sin causa aparente.

## Gates del ciclo

- [ ] Docker arriba ANTES de cualquier fase que toque persistencia (`docker version`, nunca los puertos). Sin daemon, los tests de integración se auto-saltean y la suite reporta éxito igual.
- [ ] Suite completa UNA vez, en gates. Dentro de apply solo dirigido, incluyendo siempre los guards transversales.
- [ ] `ruff check`, `ruff format --check`, mypy, import-linter, `npm run lint`, `npm run typecheck` — leídos del CI y corridos verbatim.
- [ ] Mutación AL FINAL, contra el código que se embarca: si un gate obliga a tocar código después, la evidencia de mutación caduca.
- [ ] `task ci:validate` antes de push.
- [ ] **4R completo** (carril Grande, y además auth/permisos): `review-risk`, `review-reliability`, `review-resilience`, `review-readability`.
- [ ] Antes de `review-start`: árbol sin modificaciones ajenas (hay un `.claude/settings.local.json` pendiente), y `--intended-untracked-manifest` con los archivos nuevos — sin ese flag el target los omite en silencio y el receipt miente.
- [ ] Fila de métricas por checkpoint, con modelo y `effort`, escrita por el orquestador desde la notificación del agente. Sin medición, la fila va sin número y se dice por qué.

## Deuda declarada, fuera de alcance

- Rotación de la clave de firma (design D3).
- Retiro de oidc-client-ts, que para Google solo aporta el logout de Keycloak local (design D9).
- `openspec/config.yaml` dice «Cognito + Redis blacklist»; PRD :75 y :117 divergen. Editar DESPUÉS de `review-start`.
- Sesión persistente entre días (BFF con cookies) si el re-login a las 8 h molesta en la práctica.
