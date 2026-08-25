# Tasks: identity-authz-and-areas

> **Nota de tamaño.** Carril Grande, mismo motivo que `design.md`/`spec.md`: el presupuesto de 530
> palabras no cabe en 4 slices con migraciones, RLS, redisño de revocación y un forecast de PRs
> encadenadas. Desviación deliberada.

## Corrección heredada de la fase de spec — antes de cualquier otra tarea

El spec solo reescribió 5 requirements de `conversation-persistence`. Hay **64** ocurrencias de
`owner_sub`/`current_user_sub` vivas en 4 capabilities (`conversation-persistence` 46,
`conversation-endpoints` 14, `query-answering` 3, `api-endpoints` 1). `query-answering` y
`api-endpoints` no tienen delta en este cambio.

- [x] 0.1 Completar los deltas faltantes: agregar MODIFIED Requirements a
  `openspec/changes/identity-authz-and-areas/specs/query-answering/spec.md` (nuevo archivo, 3
  ocurrencias, `openspec/specs/query-answering/spec.md:236,279,285`) y a
  `specs/api-endpoints/spec.md` (1 ocurrencia, `openspec/specs/api-endpoints/spec.md:219`).
  Expandir `conversation-persistence`/`conversation-endpoints` hasta cubrir sus 46+14.
  **Corrección durante apply:** el delta de `conversation-endpoints` committeado en fase de spec
  solo tenía `ADDED Requirements` (compartir) — le faltaba el `MODIFIED Requirements` del rename
  para sus 6 requirements afectados (14 ocurrencias). Se completó acá, con el mismo patrón de
  `(Previamente: ...)` que `conversation-persistence`.
- [x] 0.2 Verificación ejecutable (criterio de hecho, no "revisé los archivos"):
  `grep -rn "owner_sub\|current_user_sub" openspec/specs/ apps/backend/src apps/frontend` →
  **cero** resultados fuera de notas históricas deliberadas (p. ej. comentarios que documentan
  la migración vieja `f7a8b9c0d1e2`). Verificado: único resto son las notas `(Previamente: ...)`
  en `openspec/specs/` y las dos migraciones históricas (`f7a8b9c0d1e2`, `a8b9c0d1e2f3`) en
  `apps/backend/src`, más la nueva migración de rename (`b9c0d1e2f3a4`) que necesariamente nombra
  el valor viejo en su DDL/downgrade. `apps/frontend`: cero.

## Bloqueado este ciclo — no ejecutable, solo preparado

| Ítem | Por qué | Qué SÍ se hace |
|---|---|---|
| Reset de datos en dev | Lo ejecuta el usuario | Runbook escrito y revisado (Fase 3) |
| Google Cloud project + OAuth client | Necesita acceso del usuario | S2 se escribe; claims/revocación/copy con test, sin E2E |
| Terraform/AWS | Fuera de alcance de este ciclo | Ningún archivo de `infra/terraform` se toca |
| 6.4 — pantalla de gestión de áreas | Espera diseño de Figma (decisión del usuario, 2026-08-24). No existe frame de áreas: los 27 puntos del Figma migrado nunca las incluyeron porque el concepto no existía cuando se dibujó el diseño | Todo el backend de áreas (6.1-6.3) embarca y queda ejercitado por tests. Las áreas quedan administrables por SQL hasta que exista la pantalla |

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~2800-3400 (3 migraciones, 2 roles de BD, port+adapter nuevos, redisño de revocación, 5 endpoints, guard generalizado, mecanismo de copia, pantalla Usuarios, 9 pts Figma, áreas) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | S1 (3 PRs) → S2 (2 PRs) → S3 (4 PRs) → S4 (2 PRs) |
| Delivery strategy | ask-on-risk |
| Chain strategy | feature-branch-chain |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: feature-branch-chain
400-line budget risk: High

### Suggested Work Units

| Unit | Goal | PR | Focused test | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 | Rename global `owner_sub`→`owner_user_id`, GUC→`app.current_user_id` (specs+migración+código) | S1-PR1 (base: tracker) | `pytest tests/unit -k conversation_repository`, guard grep de 0.2 | testcontainers, migración aplicada | revert migración + revert de refs; nada más lo consume aún |
| 2 | `users` cols, `role_grants`, `mobeats_identity`, regla de resolución, `GET /me`, wiring `IdentityResolverPort` | S1-PR2 (base: PR1) | `pytest tests/unit/test_resolution.py tests/integration/test_identity_role.py` | testcontainers + Docker arriba | `alembic downgrade` de la migración S1b; Cognito no se tocó |
| 3 | Runbook de reset de datos (doc) | S1-PR3 (base: PR2) | N/A — es doc; revisión de que cubre D1 completo | N/A (no ejecuta el reset) | revert del archivo, cero acoplamiento a código |
| 4 | Config OIDC Google, retiro `jti`, revocación por `status`/`tokens_valid_from`, retiro blacklist | S2-PR1 (base: PR3) | `pytest tests/unit/test_oidc_adapter.py -k "jti or iss or email_verified"` | N/A — sin credencial Google real; test con payload armado a mano | revert adapter + restaurar `BlacklistPort` si hace falta rollback de emergencia |
| 5 | Copy de login (2 locales), `devAutoLogin` gateado a Keycloak, build args Google | S2-PR2 (base: PR1 de S2) | `npm run test:coverage -- authStore login` | N/A — bloqueado por credencial; smoke manual queda pendiente al usuario | revert de `.gitlab/ci/build.yml` + values de Helm, Cognito sigue vivo |
| 6 | `require_org`, cierre de `project_id is None`, guardián generalizado, CRUD `/users` | S3-PR1 (base: tracker S3, sobre S2-PR2) | `pytest tests/unit/test_require_dependency.py` | testcontainers | revert de `rbac.py` + router `/users`; guardián vuelve al piso `>=4` |
| 7 | `GET /users/directory`, mecanismo de copia (R11+R12), migración `shared_by_user_id` | S3-PR2 (base: PR1) | `pytest tests/integration/test_conversation_share.py` | testcontainers, dos identidades | `alembic downgrade` de `shared_by_user_id`; copias ya creadas quedan como conversaciones normales (aceptado, ver `proposal.md` §6) |
| 8 | Pantalla Usuarios cableada + directorio en selector | S3-PR3 (base: PR2) | `npm run test:coverage -- UsersScreen` | N/A | revert de componentes, pantalla vuelve a mock |
| 9 | 9 pts Figma: F.26/F.27/F.30/F.31 (modal, menú, selector) + F.28 (toast nuevo) | S3-PR4 (base: PR3) | `npm run test:coverage -- ShareModal Toast` | N/A | revert de componentes nuevos, sin tocar `ChatPanel` existente |
| 10 | Migración `areas`, `projects.area_id`, alcance `area` en `role_grants` y en la resolución | S4-PR1 (base: tracker S4, sobre S3-PR4) | `pytest tests/unit/test_resolution.py -k area` | testcontainers | `alembic downgrade` de la migración de áreas |
| 11 | Gestión de áreas en pantalla | S4-PR2 (base: PR1) | `npm run test:coverage -- AreasScreen` | N/A | revert de componentes |

## Phase 1 — S1a: Rename global (fundación, bloquea todo lo que nombra estos campos)

- [x] 1.1 RED: extender `tests/integration/test_conversation_repository.py` con aserciones sobre
  `owner_user_id` (fallan contra el esquema actual).
  **Desviación:** no existe un archivo `test_conversation_repository.py`; se extendió
  `tests/integration/test_conversation_persistence_rls.py` (el archivo real de RLS/adapter de
  conversaciones) con dos tests: `test_conversations_column_is_owner_user_id_not_owner_sub` y
  `test_set_tenant_guc_sets_current_user_id_as_set_local`. RED confirmado contra el esquema sin
  migrar (ver reporte).
- [x] 1.2 Migración Alembic: `ALTER TABLE conversations/conversation_messages RENAME COLUMN
  owner_sub TO owner_user_id`; políticas RLS reescritas contra `app.current_user_id` sin cast
  (mismo patrón sin cast que hoy, ver `design.md` §1.1).
  Un solo lugar, `tenant_guc.py`, redenomina el GUC.
  Archivo: `20260824_0001_b9c0d1e2f3a4_rename_owner_sub_to_owner_user_id.py`.
- [x] 1.3 GREEN: renombrar en código (`conversation_repository.py`, `rbac.py:178`, worker de
  ingesta, routers) y en `openspec/specs/*` per tarea 0.1/0.2.
  El worker de ingesta (`infrastructure/workers/ingest.py`) no necesitó cambios propios: construye
  `Claims(sub="worker", ...)` y comparte `set_tenant_guc`, que ya quedó renombrado en un solo lugar
  (`tenant_guc.py`).
- [x] 1.4 Correr guard grep de 0.2 + `pytest tests/unit -k conversation` + `tests/integration/test_conversation_repository.py`.
  Corrido contra `test_conversation_persistence_rls.py` (ver desviación de 1.1) + el resto de la
  suite de integración de conversaciones para atrapar colateral del rename (ver reporte de apply).

## Phase 2 — S1b: Esquema de identidad, `mobeats_identity`, resolución, `GET /me`

- [x] 2.1 RED: `tests/unit/test_resolution.py` con los tres alcances (org/collection) y colisión
  "específico gana" (mutación nombrada: cambiar la regla a "el más permisivo gana" debe matar el
  test). Implementado con los tres niveles completos (org/area/collection) — ver desviación en el
  reporte: la función pura no depende del esquema, así que escribirla contra los tres niveles ahora
  evita un segundo rewrite cuando S4 (áreas) llegue.
- [x] 2.2 Migración: `users` (`status`, `idp_subject`, `activated_at`, `tokens_valid_from`),
  `role_grants` con FKs compuestas + 2 índices únicos parciales, rol `mobeats_identity` con
  `GRANT SELECT` de 6 columnas y política `identity_lookup_users` (mutación nombrada: quitar la
  condición de GUC vacío debe abrir la ventana fuera de su rango — test negativo en 2.5 debe
  matar la mutación). Archivo:
  `20260824_0002_c0d1e2f3a4b5_identity_schema_and_role_grants.py`. Alcance de `role_grants` en
  esta migración: solo `org`/`collection` — `area` se agrega en S4 (Fase 6, fuera de este batch).
- [x] 2.3 `ports/identity_port.py` (`IdentityResolverPort`) +
  `infrastructure/persistence/postgres/identity_adapter.py`; wiring en `get_current_claims`
  (`api/middleware/auth.py`) sin tocar `set_tenant_guc`/`RbacService`.
- [x] 2.4 `GET /me` con `Depends(get_current_claims)`, sin `require()`, molde de `GET /projects`.
  Archivo: `api/routers/identity.py`.
- [x] 2.5 Integración: `mobeats_identity` con GUC puesto → 0 filas; `mobeats_app` sin GUC → 0
  filas (R4). Los 4 caminos de D6 (no existe/pending/active/inactive) + activación concurrente
  (R2, `UPDATE … WHERE status='pending' RETURNING id`). Archivo:
  `tests/integration/test_identity_provisioning.py`.
- [x] 2.6 Decisión de apertura resuelta: bootstrap del primer admin como **comando CLI**
  idempotente (`identity-provisioning` req. `bootstrap-del-primer-admin-por-comando-cli-idempotente`).
  `role_grants.granted_by` queda **nullable** para ese admin bootstrapeado. Archivo:
  `scripts/bootstrap_admin.py` + `tests/integration/test_bootstrap_admin_cli.py`.
- [x] 2.7 Retirar `_REQUIRED_CUSTOM_CLAIMS = ("org_id",)` de `oidc_adapter.py`. `jti` se mantiene
  en S1 (su retiro es de S2) — no tocado.
  **Mitad frontend cerrada en un batch posterior** (la deuda declarada arriba): `authStore.ts`
  ya no lee `org_id`/`project_ids`/`roles` del JWT — `setSession` ahora decodifica solo identidad
  (`sub`/`jti`/`exp`) y resuelve permisos con `GET /me`, async. Se agregó el estado `resolving`
  (token válido, `/me` en vuelo) entre `anon`/`authenticating` y `authed`, con dos causas
  distinguibles de `no_access` (`inactive_status` | `empty_project_ids`) y fail-closed explícito
  si `GET /me` falla (network/401/403/5xx) — nunca deja al usuario `authed` con permisos vacíos.
  `AuthGuard` trata `resolving` como `authenticating` (spinner, sin redirect, sin "sin acceso").
  `useCan`/`ProjectSelector` no necesitaron cambios propios: ya leían `authStore.claims`
  reactivamente, así que la migración de la FUENTE alcanzó. Copy de `errorNoAccess` corregido
  (ya no promete "una organización y un proyecto"). Mutación confirmada: quitar la guarda de
  `resolving` en `AuthGuard.tsx` puso en rojo `test_auth_guard_does_not_redirect_or_show_no_access_while_resolving`
  (`Unable to find an element by: [data-testid="auth-spinner"]`); revertido con `cp` desde backup,
  diff -q confirmó bytes idénticos. Archivos: `stores/authStore.ts`, `lib/auth/oidc.ts`,
  `lib/auth/useAuth.ts`, `components/organisms/AuthGuard.tsx`, `app/providers.tsx`,
  `types/api.ts` (+`MeResponse`), `messages/{es,en}.json`, y los tests unitarios que mockeaban
  `authStore`/`useCan` (grep dirigido, 13 archivos). Typecheck limpio; suite completa
  **1136 passed, 2 skipped** (no relacionados).
- [x] 2.8 Mutación final contra el código embarcado: regla de resolución (2.1), política
  `identity_lookup_users` (2.2). Ambas confirmadas con `cp` de backup + `diff -q`/`md5sum` para el
  revert (mensajes verbatim en el reporte de apply). Gates finales corridos contra el código
  embarcado: `ruff check`/`ruff format --check`/`mypy src`/`lint-imports` limpios; suite unitaria
  completa **1313 passed**; suite de integración completa **457 passed, 1 skip documentado y no
  relacionado**. Un bug real de migración (`DROP ROLE` en vez de `DROP OWNED BY` en el downgrade
  de `mobeats_identity`) se encontró y corrigió corriendo la suite completa — no lo atrapa ningún
  gate estático. Guards transversales de frontend (`token-ledger`, `text-field`, contraste,
  `no-light-mode`) NO corridos — cero archivos de `apps/frontend` tocados en este batch.

## Phase 3 — S1c: Runbook de reset de datos (bloqueado a ejecución del usuario)

- [x] 3.1 Escribir runbook (`openspec/changes/identity-authz-and-areas/runbook-reset-dev.md`):
  orden de `TRUNCATE`/`DELETE` de conversaciones + fuentes ingestadas, recreación de collections
  vacías, verificación post-reset. Estado de hecho: **runbook escrito y revisado**, no "reset
  ejecutado" — el reset lo corre el usuario.

## Phase 4 — S2: Google como identidad (parcialmente bloqueado — sin credencial no hay E2E)

- [x] 4.1 RED: `tests/unit/test_oidc_adapter.py` con payload sin `jti`, `email_verified: false`,
  `hd` ajeno, `iss` en las dos formas de Google (`accounts.google.com` /
  `https://accounts.google.com`) — payloads armados a mano, **verificable sin credencial**.
  **Desviación de proceso, declarada:** el adaptador y sus tests se escribieron en la misma pasada
  (no RED-commit-then-GREEN-commit secuencial) — el archivo tenía que reescribirse de fondo de
  todos modos (retiro de `FakeBlacklist`/fixtures de blacklist, contrato de claims nuevo), así que
  separar en dos commits habría sido cosmético. Compensado con mutación real al final (ver 4.2):
  cada uno de los 4 checks nuevos se mató con una mutación nombrada contra el código embarcado, que
  es la prueba de que el test realmente discrimina el comportamiento, no solo que "corrió antes de
  la implementación".
- [x] 4.2 GREEN: retirar `jti` de `_REQUIRED_STANDARD_CLAIMS`, `require_iat: True`, `iss` como
  tupla, `email_verified`/`hd` exigidos, setting `google_workspace_hd`.
  **Corrección del orquestador, tras el apply:** la primera versión hacía el chequeo de `hd`
  incondicional, lo cual rompería CADA login contra Keycloak/Cognito en cuanto esta rama llegara a
  `dev` (ninguno de los dos IdP emite `hd`; `dev`, no `main`, es donde el usuario efectivamente
  pushea). Corregido a dos capas: `_require_workspace_domain` salta el chequeo cuando
  `google_workspace_hd` está vacío (el estado veraz para Keycloak/Cognito), y
  `Settings._require_google_workspace_hd_when_google_is_the_issuer` (nuevo `model_validator`)
  rechaza el arranque si `oidc_issuer` es Google Y el dominio sigue vacío — así el salto nunca es un
  agujero silencioso, es inalcanzable en el único despliegue donde importaría. `email_verified`
  sigue siendo incondicional (Keycloak y Cognito ya lo emiten los dos). Dos mutaciones nombradas
  nuevas: forzar el validador de arranque a pasar siempre (mata los tests de `Settings`) y forzar el
  salto incondicional del chequeo de `hd` (mata `test_google_hosted_domain_mismatch_rejected` y
  `test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message`).
- [x] 4.3 Revocación: `UPDATE users SET status='inactive'` invalida en el próximo request;
  `UPDATE … SET tokens_valid_from=now()` invalida tokens con `iat` anterior. Eliminar
  `BlacklistPort`/`ValkeyBlacklistAdapter`/`AuthPort.revoke`.
  El endpoint `POST /auth/logout` (`api/routers/auth.py`) también se eliminó — dependía enteramente
  de `revoke()`. Su entrada en `_NO_AUTHORIZATION_DECISION` (`test_require_dependency.py`) se retiró
  con él; la propia asserción de staleness de ese test es la que lo exigía.
- [x] 4.4 Integración: `tokens_valid_from` invalida `iat` anterior (verificable sin credencial —
  usa un token armado con `iat` sintético contra el flujo interno).
  **Ya estaba hecho.** `test_tokens_valid_from_invalidates_older_iat_tokens` y
  `test_deactivating_user_blocks_next_request_without_logout`
  (`tests/integration/test_identity_provisioning.py`) se escribieron en el batch de corrección C.3
  de S1 (fix de RISK-003, `require_iat` fail-closed en el resolver) y ya cubren exactamente este
  escenario contra `PostgresIdentityAdapter.resolve` directamente. Verificado corriendo ambos de
  nuevo contra el código de este batch: pasan sin cambios.
- [ ] 4.5 Copy de login: `messages/es.json`/`en.json`. **NO marcada [x] a propósito** — el código,
  los tests y el copy están HECHOS y verificados (ver abajo); el CI/Helm de esta misma tarea tiene
  una mitad BLOQUEADA sin credencial (ver más abajo), así que la tarea completa no puede cerrarse.
  `loginWith` → "Google" en los dos locales. `errorNoAccess` (clave única) RETIRADA: D6
  tiene TRES denegados pero el frontend solo distingue DOS desde `GET /me` exitoso
  (`inactive_status`, `empty_project_ids` — `authStore.ts`'s `SetSessionResult`); el tercero (sin
  fila de `users`) llega como 401 de `/me`, indistinguible de una falla transitoria de red/5xx. Se
  escribieron TRES claves, no una ni tres específicas: `errorInactiveAccount`,
  `errorNoProjectAccess` (las dos causas distinguibles, cada una nombra la acción del operador) y
  `errorAccessCheckFailed` (genérico HONESTO para la causa indistinguible — no promete que
  reintentar arregla algo que en la mitad de los casos no se arregla reintentando).

  **Brecha declarada, a propósito no cerrada en este batch:** la tercera causa de D6 (sin fila de
  `users`) NO es distinguible desde el frontend hoy porque `GET /me` devuelve un 401 genérico sin
  discriminador en el cuerpo (`api/dependencies/__init__.py` / el resolver de identidad no
  diferencia "no existe" de cualquier otro 401). Hacerla distinguible exigiría que el backend
  agregue un discriminador al problem-detail del 401 (p. ej. un `code` o `type` RFC7807) — un
  cambio de contrato HTTP que toca `identity-provisioning`/`jwt-middleware`, no algo de frontend.
  Es una decisión separada, deliberada, que NO se cuela en este batch — S2-backend (Fase 4) ya
  está commiteado y no se reabre por esto.

  Detalle completo y trazabilidad de tests en `specs/frontend-auth/spec.md` (requirement
  `copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1`, reescrito en este batch).

  `logout()` reescrito a **puramente client-side** (decisión del usuario, 2026-08-24, forzada
  además por la ausencia de `end_session_endpoint` de Google):
  `revokeAccessTokenServerSide()` y la rama de hosted-UI de Cognito ELIMINADAS;
  `signoutRedirect()` (SLO) solo se intenta cuando `NEXT_PUBLIC_OIDC_ISSUER` tiene forma de
  Keycloak (`_isLocalKeycloakProfile()`, gate estático por forma del issuer, no por
  `NODE_ENV`/discovery en runtime) — contra Google lanzaría intentando resolver un endpoint que no
  existe. `app/(auth)/logout/page.tsx` ajustado para navegar a `/login` explícitamente tras
  `logout()`, porque esa ruta no está bajo `AuthGuard` y, sin la redirección de IdP que existía
  antes, nada más movía al usuario de esa pantalla. Los ~10 tests afectados de
  `oidc.test.ts` (describe "logout — revocación server-side del JTI" completo + describe "logout")
  reescritos; el describe viejo se BORRÓ entero en vez de dejarlo en rojo (una aserción de un
  `fetch` que ya no ocurre es peor que ningún test). `devAutoLogin`/`devRenew` gateados al mismo
  criterio de perfil local (`_isLocalKeycloakProfile()`), no solo al flag
  `NEXT_PUBLIC_DEV_AUTOLOGIN` — un build con el flag prendido por error contra Google se sigue
  negando a ejecutar, en cualquier entorno.

  **`.gitlab/ci/build.yml:79-81` — BLOQUEADO SIN CREDENCIAL, y la mitad bloqueada QUEDA
  bloqueada**: build-args REALES de `build:frontend` actualizados a Google
  (`NEXT_PUBLIC_OIDC_ISSUER=https://accounts.google.com`); `NEXT_PUBLIC_OIDC_CLIENT_ID` queda en
  `"PENDING-GOOGLE-OAUTH-CLIENT-ID"` — un centinela deliberadamente NO creíble (no tiene forma de
  Client ID real). El Client ID real se pide en Settings > CI/CD > Variables (precedencia sobre el
  default del archivo), NUNCA editando este valor por un ID inventado. `NEXT_PUBLIC_COGNITO_DOMAIN`
  RETIRADO de `build.yml` y `Dockerfile` (Cognito se da de baja; el logout puramente client-side no
  necesita reemplazo). `frontend-deployment.yaml` — los 4 env de pod `NEXT_PUBLIC_*` (inertes en
  runtime para un build standalone de Next.js) se ELIMINARON del template en vez de solo
  comentarse; `.Values.frontend.env` queda como documentación pura, ya sin consumidor.

  **`values-dev.yaml` (Helm) — NO se tocó de la misma forma que `build.yml`, y por una buena
  razón: ver el hallazgo justo abajo.** El backend (`auth.*`) y la documentación
  (`frontend.env`) se dejaron/revirtieron a Cognito ACTIVO; el trío de Google queda comentado,
  pendiente, no aplicado.

  **Hallazgo nuevo, no anticipado en el brief — encontrado y CORREGIDO en este mismo batch:**
  wireando `auth.googleWorkspaceHd` (Helm → `GOOGLE_WORKSPACE_HD` en `configmaps.yaml`, para el
  validador de arranque que Fase 4.2 ya agregó a `Settings`), la primera versión de este archivo
  flippeaba `auth.issuer` del backend a Google en el mismo commit, con `googleWorkspaceHd` todavía
  vacío. Esa combinación exacta hace que `Settings._require_google_workspace_hd_when_google_is_the_issuer`
  (Fase 4.2) rechace construir `Settings` — el pod del api entero habría caído en
  CrashLoopBackOff al aplicar ese `values-dev.yaml`, no solo "el login de Google no funciona". El
  orquestador lo revisó y confirmó el riesgo: era además un estado PEOR que el que la propia
  corrección de Fase 4.2 (el chequeo condicional de `hd`) existía para evitar — esa corrección se
  hizo específicamente para que la rama siguiera mergeable a `dev` SIN esperar el Client ID.

  **Corregido:** `values-dev.yaml` (backend `auth.*` Y la documentación `frontend.env`) revertido
  a Cognito ACTIVO — la combinación que hoy arranca y loguea sin cambios. El trío de Google
  (`issuer`/`jwksUri`/`audience`/`googleWorkspaceHd` del backend, `NEXT_PUBLIC_OIDC_ISSUER`/
  `NEXT_PUBLIC_OIDC_CLIENT_ID` del frontend) queda COMENTADO junto a los valores activos, con una
  nota de una línea: los cuatro valores del backend (y los dos del frontend) se descomentan EN EL
  MISMO COMMIT — flipear el issuer solo, sin el dominio de Workspace, es precisamente la
  combinación que tira el pod. Verificado con `helm template` contra ambos values files después
  del revert: `values-dev.yaml` renderiza `OIDC_ISSUER`/`OIDC_AUDIENCE` de Cognito y
  `GOOGLE_WORKSPACE_HD=""` (combinación seguro-arranca); `values.yaml` (perfil local) sigue en
  Keycloak, sin tocar.

  **Segunda corrección del orquestador, sobre `.gitlab/ci/build.yml`.** El batch dejó ese archivo
  apuntando a Google con el Client ID centinela, argumentando que es un estado "degradado pero no
  un outage" porque el backend sigue en Cognito intacto. La descripción es correcta; la conclusión
  no. `NEXT_PUBLIC_OIDC_ISSUER` se hornea ahí y `OIDC_ISSUER` del api sale de `auth.issuer` de
  `values-dev.yaml`: apuntar uno a Google mientras el otro valida Cognito manda a la persona a
  Google, vuelve con un token de Google, y el api lo rechaza por issuer. **El login de `dev` queda
  roto igual**, con las dos mitades "correctas" por separado — que es el mismo desenlace que las
  dos correcciones anteriores existían para evitar, alcanzado por una tercera puerta.

  El invariante es uno solo y ahora está escrito en los dos archivos: **frontend y backend tienen
  que coincidir en el IdP, y se voltean JUNTOS en una sola edición.** `build.yml` vuelve a Cognito
  (issuer + el Client ID real, que coincide con `auth.audience` de `values-dev.yaml`, que es contra
  lo que el api valida el `aud`), con las dos líneas de Google comentadas al lado. Verificado con
  `task ci:validate`: los 6 archivos OK — un yml roto corre 0 jobs y el pipeline se reporta verde.

  Lo que queda BLOQUEADO es entonces **cinco valores en dos archivos, que se descomentan en el
  mismo commit**: `auth.issuer`, `auth.jwksUri`, `auth.audience` y `auth.googleWorkspaceHd` en
  `charts/mobeats-kb/values-dev.yaml`, más `NEXT_PUBLIC_OIDC_ISSUER` y `NEXT_PUBLIC_OIDC_CLIENT_ID`
  en `.gitlab/ci/build.yml`. Faltan dos datos del mundo real: el Client ID de Google Cloud (pedido
  a infraestructura de Tekiio, sin ETA) y el dominio de Workspace (candidato sin confirmar:
  `mobeats.io` — NO se escribe en ningún archivo hasta que alguien lo confirme).

  **Consecuencia de UX en `dev` (Cognito), verificada — no estaba declarada en ningún lado:** con
  la rama de hosted-UI de Cognito ELIMINADA del `logout()` (task 4.5, más arriba), cerrar sesión en
  la app deja intacta la sesión propia de Cognito (la cookie SSO del dominio hosted-UI,
  `mobeats-kb-dev.auth.us-east-1.amazoncognito.com`) — `logout()` ya no llama a
  `https://<domain>/logout`, solo limpia `authStore`/`sessionStorage` locales. Efecto observable en
  `dev`: si la persona hace clic en "Cerrar sesión" y después en "Iniciar sesión" de nuevo,
  `signinRedirect()` la manda al endpoint de autorización de Cognito, que ve la cookie de sesión
  SSO todavía viva y **re-autentica en silencio a la misma persona, sin pedir credenciales**. No es
  un bug de esta implementación — es la consecuencia esperada de que el logout sea puramente
  client-side por decisión (no se revierte esa decisión acá); se documenta para que quien pruebe
  logout en `dev` no lo reporte como "el logout no funciona". Desaparece solo cuando `dev` migre a
  Google (Google tampoco publica `end_session_endpoint`, así que el mismo síntoma seguiría
  aplicando ahí también — no es específico de Cognito).

- [x] 4.6 Decisión resuelta: mail de invitación de D6 tras retirar Cognito → **ninguno** (el admin
  avisa por fuera; `pending` no lo necesita). Si el usuario pide SES después, es alcance nuevo.
  Nada que implementar — decisión ya tomada y registrada en `design.md` §11.

## Phase 5 — S3: Endpoints de usuarios, guard generalizado, compartir (S3b)

- [x] 5.1 RED: extender `tests/unit/test_require_dependency.py` para exigir `require` **o**
  `require_org` en todo endpoint protegido (mutación nombrada: la rama `project_id is None` de
  `api/dependencies/rbac.py:185-188` debe volver a aparecer fail-open y el test debe matarla).
- [x] 5.2 GREEN: `require()` → `ForbiddenError` si `project_id is None`; `require_org(action)`
  contra grant de alcance org; guardián reescrito al invariante real, piso `>= 4` subido (piso real
  `>= 14` tras 5.3).
- [x] 5.3 `GET /users` (`require_org(Action.ADMIN)`), `POST /users` (pending + rol),
  `GET /users/directory` (solo autenticado, payload sin `role`/`status`/`idp_subject`).
- [x] 5.4 RED: token de `viewer` contra `/users` → 403; contra `/users/directory` → 200 con
  aserción sobre **claves ausentes** (R10).
- [x] 5.5 Migración `conversations.shared_by_user_id` (nullable, FK **compuesta** a
  `users (id, org_id)` — una FK simple aceptaría un sharer de otra org). Archivo:
  `20260824_0004_e2f3a4b5c6d7_conversations_shared_by_user_id.py`. Sin cambio de política RLS: la
  columna no participa de ningún predicado existente.
- [x] 5.6 RED: compartir a destinatario **sin** la collection en su conjunto efectivo → 403, cero
  filas insertadas (mutación nombrada: comentar el chequeo de `_recipient_has_project_access`
  produce un 201 que filtra conocimiento — R11; matada y revertida con `cp` desde backup,
  `diff -q` confirmó byte-a-byte).
- [x] 5.7 RED: copiar conversación de 3 turnos sembrados con `turn_index` **no contiguo** (0, 3, 7,
  a propósito — con una secuencia contigua ambas implementaciones coinciden por casualidad),
  aserción sobre la **secuencia** exacta y sobre el contenido por índice, no solo el conteo
  (mutación nombrada: reemplazar el índice verbatim por un `enumerate` equivalente a
  `COALESCE(MAX(turn_index)+1, 0)` produce `[0, 1, 2]` en vez de `[0, 3, 7]` — R12; matada y
  revertida con `cp` desde backup, `diff -q` confirmó byte-a-byte).
- [x] 5.8 GREEN: endpoint `POST .../conversations/{id}/share` — valida acceso del destinatario
  (5.6, `resolve_effective_grants` reutilizada, no `PostgresIdentityAdapter.resolve()`), copia
  preservando `turn_index` (5.7), título verbatim sin prefijo, `owner_user_id` = destinatario,
  `shared_by_user_id` = quien comparte.

  **Corrección al diseño, reportada y no trabajada en silencio:** `design.md:594-595` prescribe la
  copia por `INSERT … SELECT` — imposible bajo la política de dos ejes existente (`WITH CHECK`
  exige `owner_user_id = GUC`; ningún valor único de GUC satisface leer filas del sharer Y escribir
  filas del destinatario en una sola sentencia). Implementado en cambio en DOS fases de GUC dentro
  de la MISMA transacción: (1) lectura del header + turnos bajo el GUC del sharer (ya seteado por
  `set_tenant_guc`); (2) `set_config('app.current_user_id', destinatario, true)` — local a la
  transacción, se resetea solo al COMMIT/ROLLBACK — y luego los dos INSERT explícitos. Verificado
  con test real: las 8 pruebas de `test_conversation_sharing.py` pasan, incluida la que arma la
  copia y la lee de vuelta bajo el GUC del destinatario. `turn_index` viaja como parámetro
  explícito en cada fila del INSERT (nunca `INSERT … SELECT` con agregado), que es lo único que
  R12 pedía en realidad — la mención a `INSERT … SELECT` en el design era el medio propuesto, no el
  requisito.
- [x] 5.9 Frontend: pantalla Usuarios cableada (modales ya existen), selector de destinatarios
  desde `/users/directory`, ítem "Compartir" en el menú de F.25/F.30, modal F.26/F.27, toast F.28
  (átomo nuevo, `role="status"`, respeta "a lo sumo un status a la vez" de `ChatPanel`).

  **Columna mock-only, resuelta por eliminación.** `types/users.ts`/`mockUsers.ts` traían
  `responsible` ("Responsable"), sin ningún correlato en `GET /users` (verificado releyendo
  `api/routers/users.py`: `id, email, display_name, status, role, grants`, nada más). Se eliminó
  la columna y el filtro ("Responsable") en vez de dejarla mockeada al lado de datos reales —
  mezclar ambos habría sido peor que mostrar menos. `lib/users/mockUsers.ts` y `useMockUsers.ts`
  se borraron enteros (sin cita normativa en `openspec/specs/`, verificado por grep).

  **Segundo hallazgo no anticipado en el brief: `NewUserModal` tenía DOS campos más sin
  correlato real.** `POST /users` (`CreateUserRequest`) valida únicamente `{email, role}` —
  `display_name` se deriva del email en el propio handler, y el estado creado es SIEMPRE
  `"pending"` (nunca hay campo `active`). El campo "Nombre" y el switch "Activo" del modal mock
  se habrían tipeado y descartado en silencio. Se sacó "Nombre" y se reemplazó "Activo" por una
  nota estática ("se crea como Pendiente, accede en su primer login") — la misma exigencia que ya
  pedía el brief para `POST /users` en general, aplicada también al form.

  **`EditUserModal`/`DeactivateUserModal` quedan SIN cablear.** Releído `api/routers/users.py`:
  declara exactamente tres rutas (`GET /users`, `POST /users`, `GET /users/directory`), ningún
  PATCH/PUT de edición ni endpoint de baja. Cablearlos habría significado inventar un endpoint
  que no existe — fuera de alcance de una tarea de frontend. Siguen con su `onSaveUser`/
  `onDeactivateUser` mock de siempre, sin punto de montaje (igual que antes de este task).

  **El toast (F.28) se monta en `app/(app)/layout.tsx`, no dentro de `ChatPanel`.** Verificado
  con test, no asumido: `ChatPanel.test.tsx`/`AnswerFeedbackControls.test.tsx` montan
  `<ChatPanel/>` directo, sin el shell — así que el toast del shell nunca coexiste con el
  `role="status"` de `ChatPanel` en el mismo árbol. Los dos test files corrieron sin cambios y
  siguen en verde. Store nuevo `stores/toastStore.ts` (singleton, un solo slot — "un toast nuevo
  reemplaza al anterior, nunca apilan" queda garantizado por construcción, no por disciplina).
  Auto-dismiss a 4000ms: no hay spec que lo pida, es un default razonable, declarado como tal.

  **Compartir es copia, no acceso compartido (D10) — la copy del modal lo dice explícitamente.**
  El paso de confirmación (F.27) incluye una línea aparte: la persona recibe su propia copia tal
  como está en ese momento, los mensajes posteriores de cada lado no se ven entre sí. Verificado
  con un test dedicado que el texto del diálogo NUNCA contiene "en tiempo real"/"sincroniz"/
  "acceso compartido"/"en vivo".

  **403 mapeado a copy propia en dos puntos, sin importar `ApiError` desde ningún componente**
  (frontera arquitectónica ya vigente: `components/`/`app/` no pueden importar `lib/api/client.ts`,
  ni type-only). `GET /users` 403 → "no tenés permisos para ver esta sección" en la propia página
  (no hay señal client-side de admin de org: `GET /me` solo expone rol por PROYECTO, nunca rol de
  org). `share` 403 (R11) → "el destinatario no tiene acceso a esta colección", mapeado en
  `ShareConversationFlow.tsx` leyendo `.status` con cast estructural, igual que
  `ConversationDeleteFlow.tsx` ya hacía.

  **Gates:** `npm run typecheck` (0), `npm run lint` (0 en archivos tocados; 2 warnings
  preexistentes en `chat/page.tsx`/`chat/[conversationId]/page.tsx`, ninguno de este cambio),
  set dirigido (32 archivos, 276 tests, 2 skips preexistentes) incluidos los 5 guardas
  transversales + `ChatPanel.test.tsx` + `AnswerFeedbackControls.test.tsx` + `AppSidebarClient.test.tsx`.

- [x] 5.10 Mutación final: 5.1 (guard), 5.6 (R11), 5.7 (R12), autorización de `/users/directory`.
  Corrida DESPUÉS de los gates y contra el código que se embarca, en ese orden: la evidencia de
  mutación caduca si un gate obliga a tocar el código después. **Las cuatro mataron su test,
  ninguna sobrevivió.** (1) Restaurar la rama fail-open de `require()` → `assert 200 == 403`.
  (2) Comentar el chequeo de acceso del destinatario → 201 con un id de copia real en vez de 403,
  la fuga reproducida en vivo. (3) Renumerar `turn_index` con `enumerate` →
  `expected the exact source sequence [0, 3, 7], got [0, 1, 2]`. (4) Agregar `status` al item de
  `/users/directory` → muere por PRESENCIA de la clave, no por su valor: un `None` también falla,
  que es lo correcto porque la aserción es sobre claves ausentes.
  Cada mutación se aplicó con edición indexada por línea que asierta el contenido esperado ANTES de
  escribir (para fallar ruidoso en vez de mutar la línea equivocada) y se revirtió con `cp` desde
  backup, con `diff -q` byte-idéntico confirmado antes de arrancar la siguiente.

## Phase 6 — S4: Áreas

- [x] 6.1 RED: `tests/unit/test_resolution.py -k area` — expansión de grant de área al conjunto de
  collections.
  **Desviación:** la función pura (`resolve_effective_grants`) ya soportaba los tres niveles desde
  2.1 (escrita así a propósito para no reescribirla en S4 — ver su docstring), así que
  `test_area_grant_expands_to_its_collections` y
  `test_area_scope_wins_over_org_scope_but_loses_to_collection_scope` YA EXISTÍAN y ya estaban
  verdes antes de este batch. Se agregó el caso faltante que el brief pidió explícitamente y que no
  estaba cubierto — `test_area_grant_for_area_with_no_collections_resolves_to_empty_set` (área sin
  collections → conjunto vacío, no error) — también verde de inmediato contra la función pura por
  la misma razón. El RED verdadero de esta fase está a nivel de ADAPTADOR (ver 6.3): antes de la
  migración y del wiring, `tests/integration/test_areas_provisioning.py` fallaba con
  `relation "areas" does not exist` (7 tests, confirmado) y, tras la migración, con
  `assert set() == {...}` (1 test: `test_adapter_resolves_area_grant_to_its_collections` — los
  otros dos tests de wiring pasaban vacuamente contra `areas={}`, señalado en el reporte de apply).
- [x] 6.2 Migración: `areas`, RLS, `projects.area_id`, `role_grants.area_id` + CHECK de forma en 3
  ramas + índice único parcial. Archivo:
  `20260824_0003_d1e2f3a4b5c6_areas_and_role_grants_scope.py`. `UNIQUE (id, org_id)` en `areas`
  (requisito de la FK compuesta), RLS `ENABLE`+`FORCE` con el mismo idioma `NULLIF(...)` que el
  resto de las tablas, y el downgrade declara explícitamente que borra los grants `area` antes de
  restaurar el CHECK angosto de S1 (si no, el propio downgrade fallaría por violar la constraint
  contra filas existentes). Single head confirmado
  (`tests/unit/test_alembic_single_head.py`, 3 passed).
- [x] 6.3 GREEN: paso 1 de la regla de resolución expande `area`→collections; sin tocar
  `RbacService`. La función pura ya lo hacía (ver 6.1); el trabajo real acá fue el ADAPTADOR:
  `PostgresIdentityAdapter` traía `area_id` de `role_grants` (antes solo `collection_id`) y
  construye el mapping `area_id -> (collection_id, ...)` que antes llegaba hardcodeado como
  `areas={}`. Archivo: `infrastructure/persistence/postgres/identity_adapter.py`.

  **Revisión del orquestador sobre el trabajo del agente:** el apply dejó DOS queries a `projects`
  en `_resolve` — `SELECT id` para la expansión de `org` y `SELECT area_id, id ... WHERE area_id IS
  NOT NULL` para la de `area`. La segunda es un subconjunto estricto de las filas de la primera con
  una columna más, así que `SELECT id, area_id FROM projects WHERE org_id = :org` responde las dos
  en una sola query, sin cambio semántico. Se unificó en `_fetch_org_collections`. Importa porque
  esto corre en la resolución de identidad, que es el camino de **toda** request protegida: un
  round trip de más acá es un round trip de más en cada request, y es exactamente la superficie que
  la deuda R6 (p95 sin medir) todavía tiene abierta.
- [ ] 6.4 Frontend: gestión de áreas en pantalla (crear/asignar). **BLOQUEADA — no pendiente.**
  Espera el diseño de Figma de las pantallas de áreas (decisión del usuario, 2026-08-24). Ver la
  fila correspondiente en la tabla de bloqueados. Consecuencia operativa mientras siga bloqueada:
  las áreas son **administrables solo por SQL** — el modelo de permisos funciona completo, pero
  crear un área o asignarle collections es un `INSERT`, no un click. Alcanza para probar S4; no
  alcanza para operarlo.

## Corrección acotada del 4R de S1 (una sola transacción)

- [x] C.1 **RISK-001 (CRITICAL) — la guarda de sujeto fallaba ABIERTA.**
  `identity_adapter.py` exigía `idp_subject is not None and idp_subject != sub`: con
  `idp_subject IS NULL` en una fila `active` la condición cortocircuitaba y **no se verificaba el
  sujeto en absoluto**, concediendo identidad resuelta con `project_ids` y `roles` para cualquier
  `sub`. Corregido a coincidencia **positiva** (`idp_subject != sub` → rechazo), simétrica con la
  guarda hermana de `_activate_pending`. Defensa en dos capas: la migración agrega
  `CHECK (status <> 'active' OR idp_subject IS NOT NULL)`
  (`users_active_requires_idp_subject`) para que el estado sea inalcanzable. No era explotable hoy
  (el único escritor de `active` es `_ACTIVATE_PENDING_SQL`, que escribe ambas columnas en la misma
  sentencia) pero se activaba con el `POST /users` que S3 ya planifica.
- [x] C.2 **RESI-001 + READ-002 (BLOCKER) — dos mitigaciones prometidas por design §8 R3 que no
  existían.** (a) `settings.py` afirmaba que un valor vacío era un error de arranque y las cuatro
  líneas siguientes le ponían un DSN hardcodeado con la password de dev, haciendo el caso vacío
  inalcanzable: ahora el default es `""` y `_require_identity_database_url` rechaza vacío/blanco.
  (b) No había health check de arranque y `create_async_engine` es lazy, así que un
  `mobeats_identity` mal configurado pasaba el deploy en silencio: `lifespan` ahora abre una
  conexión de identidad y aborta ruidosamente, **antes** del pool de Arq.
  (c) Pieza que ninguna lente reportó: Helm **nunca seteaba** `IDENTITY_DATABASE_URL`, así que el
  entorno desplegado usaba el default hardcodeado. Agregada al Secret `mobeats-kb-app-secret` y —
  necesariamente, ver el reporte — al env del Job de Alembic, porque `alembic/env.py` construye el
  objeto `Settings` completo. También al `.env` de `docs/setup/local-run-backend.md`.
- [x] C.3 **RISK-003 (WARNING) — la revocación por persona se salteaba sin `iat`.** Con
  `require_iat: False` en el adaptador OIDC, un token sin `iat` omitía todo el chequeo de
  `tokens_valid_from`. Ahora falla cerrado. **`require_iat` NO se tocó** (es de S2).
  **Consecuencia declarada:** `tokens_valid_from` es `NOT NULL DEFAULT now()`, así que el piso
  existe siempre y esto hace que `iat` sea de hecho obligatorio en el resolver. Cognito siempre lo
  emite, pero tres tests de integración que pasaban `iat=None` para caminos exitosos tuvieron que
  pasar un `iat` real.
- [x] C.4 **RISK-002 + READ-001 — el docstring afirmaba más de lo que la base cumple.** El resumen
  de la migración decía que `mobeats_identity` ve `users` "ONLY when the org GUC is unset". Falso:
  `tenant_isolation_users` es preexistente, no lleva `TO`, y Postgres hace OR de las permisivas —
  el predicado real es `org_id = GUC OR GUC IS NULL`. Docstring, comentario de la política y spec
  alineados a la propiedad **verdadera**, y test nuevo
  (`test_mobeats_identity_with_a_matching_org_guc_sees_that_orgs_users`) que ejercita el caso que
  el test viejo evitaba a propósito, para que angostar `identity_lookup_users` no parezca cerrar
  una ventana que no cierra.
- [x] C.5 **RELI-001 (WARNING) — el test de concurrencia no ejercitaba su escenario.** Usaba el
  **mismo** `sub` para las dos corrutinas, con lo cual la aserción del perdedor era trivialmente
  cierta. Reescrito con dos `sub` distintos —el riesgo que R2 nombra— y aserción sobre el **tipo**
  de la excepción del perdedor (`IdentityResolutionError` → 401, nunca un error de base escapando
  como 500). Pasó sin fase roja: el código ya era correcto, el test era el defecto.
- [x] C.6 **READ-003 (WARNING) — el CLI nombraba el IdP equivocado.** `bootstrap_admin.py` decía
  "puede entrar con Google"; en S1 la identidad es **Cognito** (Google es S2). Corregido, con
  aserción en `test_bootstrap_admin_cli.py` para que la copia cambie deliberadamente cuando S2
  aterrice.
- [x] C.7 **RESI-003 (WARNING) — `resolving` podía colgarse para siempre.** `fetchMe` usaba un
  `fetch` pelado sin cota: un backend que acepta y no responde dejaba al usuario en `resolving` con
  un spinner sin reintento. Agregado `AbortController` + `ME_REQUEST_TIMEOUT_MS` (10s), timer
  limpiado en el camino feliz, y el vencimiento tratado como el fallo de `/me` ya manejado
  (fail-closed). Tests con fake timers, sin temporizadores reales.
- [x] C.8 **RESI-002 — registrado, no arreglado.** Ver la sección siguiente.
- [x] C.9 **Auditoría de citas de test en los deltas de este cambio — 13/138 (9.4%) no resolvían.**
  Dos grupos:
  - **Deriva de nombre (10)**: la cita en el spec no coincidía con el test real, que sí existe.
    Corregidas 6 en `conversation-persistence` (`test_conversation_messages_composite_fk_has_three_columns`,
    `test_conversation_policies_reference_both_gucs_with_nullif`,
    `test_conversations_activity_index_covers_org_owner_project_updated_at`, y 3 nombres que el
    rename D9 nunca aplicó al código porque el test siguió llamándose `_sub`:
    `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`,
    `test_conversations_with_empty_user_sub_guc_returns_zero_rows`,
    `test_user_sub_guc_does_not_leak_across_pooled_connections` — **decisión: corregir la cita, NO
    renombrar el test**, porque los tres nombres `_sub` ya están citados textualmente por el spec
    archivado de `conversation-domain-backend`; renombrar habría convertido 3 citas archivadas
    válidas en colgantes nuevas). 3 en `api-endpoints` (paráfrasis: `test_require_write_with_sufficient_role_returns_claims`,
    `test_require_write_viewer_role_raises_403`, `test_require_no_auth_header_returns_401`). 1 en
    `conversation-endpoints` (`test_owner_scoped_conversation_handlers_all_authorize_with_action_read`
    — **corrección al brief de verify**: el test SÍ existe, introspecciona las rutas reales en vez
    de hardcodear una lista; el audit original no lo encontró por la diferencia de nombre).
  - **Sin test (3, gap real)**: `rls-multitenancy` citaba tres escenarios de la tarea 2.2 (S1b,
    alcance `org`/`collection` de `role_grants`) que nunca tuvieron test — solo la extensión de
    Fase 6 (`area`) los tenía. Escritos en `tests/integration/test_areas_provisioning.py`, modelados
    1:1 sobre sus equivalentes de área, reusando los mismos fixtures/helpers:
    `test_role_grant_collection_cannot_cross_org` (FK compuesta `(collection_id, org_id)`),
    `test_role_grants_isolated_by_org_guc` (RLS por `org_id`),
    `test_second_org_scope_grant_for_same_user_rejected` (índice único parcial `role_grants_org_uq`
    — el invariante del que depende `require_org` para poder tomar `next(...)` sobre los grants de
    alcance org sin que el resultado sea arbitrario). **Cada uno con mutación corrida**: FK borrada
    de la migración ⇒ `DID NOT RAISE IntegrityError` (rojo); política reescrita a `USING (true)` ⇒
    `AssertionError: an org B role_grant leaked...` (rojo); índice único reescrito a no-único ⇒
    `DID NOT RAISE IntegrityError` (rojo). Los tres restaurados con `cp` desde backup,
    `diff -q` confirmó byte-idéntico antes de continuar.
  - **Confirmado sin tocar**: `test_arq_job_has_redis_child_spans` y
    `test_valkey_unavailable_fail_closed_returns_401` — el spec ya los documenta explícitamente
    como renombrados/retirados en el propio texto (`auto-instrumentation`/`jwt-middleware`), no son
    gaps.
  - **Auditoría final**: 138 nombres únicos citados, 135 resuelven directo; los 3 restantes son
    exactamente las dos menciones ya documentadas arriba más el nombre viejo que esa misma nota de
    "renombrado desde" cita como texto explicativo (`test_redis_span_appears_as_child_for_blacklist_check`)
    — **0 gaps reales pendientes**.

## Deuda abierta de S1 — costo por request y medición de latencia de R6

> **Ojo con el identificador:** este bloque se tituló "(RESI-002)" durante el apply, con la
> numeración de ese momento. En el ledger del review 4R del 2026-08-25, `RESI-002` es OTRO hallazgo
> (el preflight del deploy, ya corregido) y esta deuda corresponde a **RESI-004** más el p95 nunca
> medido. Se aclara acá en vez de renumerar hacia atrás.


- [ ] R6.1 **La mitigación de R6 quedó sin evidencia.** `design.md:674` se comprometió a medir el
  p95 de `/query` y `/projects` **antes y después de S1, con el mismo instrumento**, y ninguna
  tarea de las Fases 1-3 lo hizo. Nadie midió; **no hay número, y no se inventa uno**. Lo que S1
  agrega al camino de cada request protegido son dos transacciones cortas extra antes del handler
  (paso (A) como `mobeats_identity` sin GUC, paso (B) como `mobeats_app` con GUC), más una
  conexión de identidad en el arranque.

  **Qué falta medir, y con qué instrumento** — la nota de memoria sobre comparar solo mediciones
  del mismo instrumento aplica de lleno acá, porque el "antes" ya no es reproducible sin volver
  atrás en la historia:

  | Ítem | Detalle |
  |---|---|
  | Métrica | p95 de latencia de request, no promedio |
  | Endpoints | `GET /projects` (el más liviano protegido) y `POST /query` (el más caro) |
  | Instrumento | Los histogramas OTel que ya emite el propio servicio (`api/telemetry.py`, `configure_otel`), leídos del collector. **NO** un cronómetro del cliente ni `curl -w`: mezclaría red y arranque del cliente con el tiempo de servidor, y el "después" no sería comparable con nada |
  | Baseline "antes" | `git checkout` del commit anterior a `3e2c830` (`feat(backend): autorizacion desde la BD...`), mismo entorno, misma carga, mismo collector |
  | Carga | Idéntica en ambas corridas: mismo usuario, misma collection, mismo cuerpo de query, mismo número de requests |
  | Criterio | Sin umbral prometido en el design. Registrar el delta; el cache sigue **fuera de alcance** hasta tener el número (un cache de estado de usuario reintroduce la latencia de revocación que S1 elimina) |

  Riesgo si se queda así: R6 nombra el modo de falla como "invisible sin medición", y sin medición
  el riesgo no está mitigado — está sin observar.

- [ ] R6.2 **RESI-004 — el costo agregado por request es CONTABLE y crece con el catálogo, y no
  se puede recuperar de las trazas.** Esto no es una sospecha de performance: es una lectura del
  código. `_ORG_COLLECTIONS_SQL` (`identity_adapter.py`) es
  `SELECT id, area_id FROM projects WHERE org_id = :org`, **sin `LIMIT` y sin filtrar por los
  grants del que llama**, y corre dentro de `resolve()`, o sea en **CADA request protegido**. Devuelve
  TODA la fila de projects del org, no las que el usuario puede ver: un org con 20 collections paga
  20 filas por request y uno con 2000 paga 2000, aunque el usuario tenga acceso a una sola. Es
  deliberado (design §6, Paso 1: una query contesta las dos expansiones, `org` y `area`), y a la
  escala de hoy no es un problema — lo que falta es el número, no el diagnóstico.

  Lo que lo vuelve deuda y no una nota al pie: **RESI-001 es la razón por la que no se puede
  recuperar de las trazas ya emitidas.** Hasta esta corrección el engine de identidad no estaba
  instrumentado, así que ni el paso (A) ni esta query aparecían en ningún span. Ahora sí
  (`telemetry.py` instrumenta los dos engines), lo que significa que **la medición de R6.1 recién
  ahora es posible con el instrumento que R6.1 exige**, y que el "antes" sigue sin ser recuperable.

  **Fuera de alcance de esta transacción de corrección, a propósito:** optimizar (filtrar por
  grants, cachear, paginar) es una rodaja nueva con su propio riesgo de autorización —el conjunto
  efectivo de collections es una decisión de permisos, no una optimización de query—, y medir
  necesita el baseline de R6.1. Se declara, no se cierra.

## Deuda abierta de S3b — `shared_by_user_id` se escribe y nadie la lee (READ-004)

- [ ] S3b.1 **La columna `conversations.shared_by_user_id` no tiene lector.** Se escribe en el
  camino de compartir (`conversation_repository.py`) y no aparece en ningún response model
  —`api/schemas/conversations.py` la excluye por nombre— ni en el frontend. Hoy lleva
  **procedencia para auditoría**, legible sólo por SQL directo.

  Esto se declara porque durante el apply **dos documentos afirmaban lo contrario en presente**: el
  docstring de la migración `e2f3a4b5c6d7` decía "This column has a reader from day one" y
  `design.md` §S3b decía que "el listado y el detalle lo devuelven y la UI muestra 'Compartido por
  {nombre}'". Las dos frases se corrigieron el 2026-08-25; ésta es la contrapartida honesta.

  **Qué costaría cablear "Compartido por {nombre}"**, para que la próxima persona no tenga que
  re-derivarlo:

  | Pieza | Detalle |
  |---|---|
  | Lectura | Join a `users` bajo la RLS de org normal (rol `mobeats_app`, GUC de org ya seteado) para traer el `display_name` del `shared_by_user_id`. La fila del que compartió es del mismo org por la FK compuesta `(shared_by_user_id, org_id)`, así que la RLS la deja ver. |
  | Contrato | Un campo nuevo en `ConversationSummaryOut` **y** en `ConversationDetailResponse` — el nombre a mostrar, NO el id: `shared_by_user_id` es un identificador interno y la regla de este módulo es nombrar los campos uno por uno para que nada se filtre por accidente. `NULL` (no compartida) tiene que ser representable. |
  | Spec | Delta en `conversation-endpoints` para los dos endpoints: hoy sus escenarios no mencionan el campo, así que agregarlo sin spec sería contrato no especificado. |
  | UI | El sidebar y el detalle. Sin esto, una copia aparece indistinguible de una conversación propia: un título que el destinatario no escribió y un primer turno que no preguntó. |
  | Tests | Un test de que una conversación NO compartida no expone el campo (o lo expone `null`), y uno de que una copia sí nombra a quien compartió. |

  **Por qué no se hizo en la transacción de corrección:** cablear un lector cambia dos response
  models, una spec y la UI. Eso es una rodaja, no una corrección de review.

## Phase 7 — Gates finales

> **La suite completa encontró la rama ROJA después de seis lotes que reportaron verde.** Cuatro
> tests rotos que ningún set dirigido vio, porque cada lote corrió el suyo. Es el caso exacto que la
> regla del repo describe, y es la justificación entera de que esta fase exista. Reparados en el
> commit `cf5b655`; el detalle de los cuatro está ahí.

- [x] 7.1 Docker arriba (`docker version`, nunca puertos) antes de cualquier suite de integración.
  Verificado por respuesta del daemon: Docker Desktop 4.41.2, engine 28.1.1.
- [x] 7.2 Suite completa backend por slice: comandos verbatim de `.gitlab/ci/lint.yml`/`test.yml`.
  Estáticos: ruff 0, `ruff format --check` 0 en 329 archivos, mypy 0 en 154 fuentes,
  import-linter 3/3 contratos. `pytest -m "not memory"` con `KB_REQUIRE_INTEGRATION=1`:
  **1774 passed, 1 skipped, 16 deselected**, exit 0. Partición de memoria en su job aparte con
  `-o addopts=""`: **16 passed**. Aritmética verificada: 1774 + 1 + 16 = 1791 = total colectado —
  el CI exige que `not memory` + `memory` dé el total, y da.
  El único skip es el exento declarado con `@pytest.mark.skip` (instrumentor OTel de OpenSearch);
  con `KB_REQUIRE_INTEGRATION=1` cualquier otro salteo habría sido un fallo.
- [x] 7.3 Suite completa frontend por slice: typecheck limpio, lint con 2 warnings preexistentes
  ajenos (`react-hooks/exhaustive-deps` en las dos páginas de chat) y 0 errores,
  `test:coverage` **129 archivos, 1201 passed, 2 skipped**, 96,41% statements / 90,9% branches /
  97% functions / 97,75% lines, todos sobre el gate de 80.
- [x] 7.4 Guards transversales confirmados dentro de la corrida, no asumidos: `token-ledger`,
  `token-contrast`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages` y
  `tests/unit/components/text-field.tsx` en los 129 archivos del frontend;
  `test_require_dependency.py` dentro de los 1774 del backend.
  Además: `task ci:validate` OK en los 8 yml (un yml roto corre 0 jobs y el pipeline igual se
  reporta verde), y `alembic heads` da UNA sola cabeza, `e2f3a4b5c6d7`, con la cadena
  `b9c0d1e2f3a4 → c0d1e2f3a4b5 → d1e2f3a4b5c6 → e2f3a4b5c6d7`.
