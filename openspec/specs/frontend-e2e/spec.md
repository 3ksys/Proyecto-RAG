# Spec: frontend-e2e

> **Capability:** `frontend-e2e`
> **Origen:** dos cambios han aportado a esta capability:
> - `bloque-6-frontend` aportó el framework E2E y 6 requirements (B6.6)
> - `figma-shell-home-migration` aporta 2 requirements nuevos (shell + home smoke tests)
>
> **Merge:** realizado al archivar `figma-shell-home-migration`. Los requirements de `bloque-6-frontend` se transcriben verbatim. Los 2 nuevos requirements de `figma-shell-home-migration` se agregan al final. El encabezado de operación delta `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
>
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de reconciliación (B6 F4 — MVP)` (antes de los requirements); `Nota de testing` (antes de los requirements)
>
> **Modificado por `sesion-multipestana-y-proyectos-admin`** (carril Grande, archivado el 2026-10-05). **Modifico 1**: `ruta-protegida-redirige-a-login-sin-token`. **Agrego 1**: `una-pestana-nueva-entra-con-la-sesion-de-otra-del-mismo-contexto`.
> Delta de origen: `openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/frontend-e2e/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/sesion-multipestana-y-proyectos-admin/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.
>
> **Modificado por `fragmentos-en-panel-de-fuentes`** (carril Medio, archivado el 2026-10-06). **Modifico 1**: `flujo-oidc-completo-analyst` (la fuente se ve como texto —nombre de archivo, conteo y texto del fragmento—, nunca como enlace; el fixture de `/query` lleva `text`).
> Delta de origen: `openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/specs/frontend-e2e/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/fragmentos-en-panel-de-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen. Ajustes de archivado: la "Nota de testing" y el punto 1 de la "Nota de reconciliacion" dejan de describir `sources` sólo con `source_url` y `chunk_index`.
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 1**: `boundary-arquitectonico-verificado-en-e2e`. **Agregó 1**: `en-e2e-el-backend-de-test-responde-la-consulta-por-json-y-por-stream`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/frontend-e2e/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

> Esta tabla registra el estado al cierre de su ciclo (`bloque-6-frontend`). El contrato vigente vive en los requirements de abajo; donde difieran, manda el requirement — y antes que cualquiera de ellos, la **Declaración de estado de la suite E2E**.

| Campo | Valor |
|-------|-------|
| Capability | `frontend-e2e` |
| Change | `bloque-6-frontend` |
| Tarea roadmap | B6.6 |
| Trazabilidad proposal | §What Changes §F4 "E2E Playwright + gate de DONE"; §Riesgos R5 (Keycloak `mobeats-frontend` no configurado), R6 (token storage XSS) |
| Decisiones resueltas | AD-B6-1 (stack: Next.js 14 + Playwright); AD-B6-2 (OIDC PKCE, token en memoria, cliente público `mobeats-frontend`); AD-B6-4 (RBAC doble defensa: backend = autoridad, UI oculta controles por rol); AD-B6-5 (tipos TS espejan schemas Pydantic frozen) |
| ADR relacionados | ADR-031..034 (se promueven en el gate de DONE de B6); ADR-018 (Keycloak/OIDC); ADR-014 (monorepo naming) |
| Archivos afectados | `apps/frontend/e2e/` (tests Playwright nuevos); `apps/frontend/e2e/fixtures/mock-oidc.ts` (fixture del proveedor OIDC de test); `apps/frontend/e2e/fixtures/users.ts` (tokens/claims pre-cargados por rol); `apps/frontend/playwright.config.ts` (configuracion global, baseURL, webServer); `apps/frontend/e2e/helpers/auth.ts` (helpers de login programatico) |
| Depende de | `frontend-auth` (B6.2 — OIDC PKCE, AuthGuard, `/auth/callback`); `chat-query` (B6.3 — ChatPanel, `/query`); `sources-management` (B6.4 — form de alta de source, `useCan`); backend CORS (F0 — `CORSMiddleware` en `api/main.py`) |
| Habilita | Gate de DONE de B6 (`npm run test:e2e` verde); B7 (instrumentacion OTel, puede depender de los flujos E2E como smoke); B8 (deploy completo — los E2E son el smoke de prod) |
| Modo testing | **Playwright (E2E)** — flujos por rol contra el frontend Next.js real + un backend de test (testcontainer o mock HTTP) + un mock OIDC que emite JWT RS256 con las claims del contrato frozen (`Claims`: sub, org_id, project_ids, roles, jti, exp). NO se usa un Keycloak real en CI. |

---

## Nota de reconciliación (B6 F4 — MVP)

**Estrategia implementada vs. estrategia especificada — leer antes de juzgar esta spec.**

La implementación MVP del suite E2E (entregada en B6 F4) usa **inyección de fake-JWT en
`sessionStorage`** (`loginAs` via `page.addInitScript`) más **mocks de backend via
`page.route`**. Esta estrategia está alineada con:

- el **design §8** ("Keycloak testcontainer OR un mock que emita JWT RS256 con las claims" —
  ambas opciones son válidas según el design; el MVP elige la más liviana), y
- las **tasks 4.1 y 4.2** (mock `/query` + `/sources` via `page.route`).

Las siguientes partes de esta spec quedan **DIFERIDAS a B8 (prod-smoke con Keycloak real)**:

1. **Estrategia mock-OIDC-server** (Requirement `mock-oidc-strategy`): el servidor HTTP en
   `globalSetup` con endpoints `/.well-known/openid-configuration`, `/jwks`, `/authorize` y
   `/token`; la clave RS256 generada en runtime; la inyección de `NEXT_PUBLIC_OIDC_ISSUER`
   al `webServer`. La lógica de `handleCallback`/`signinRedirectCallback` (PKCE real) está
   cubierta por tests **UNIT** en `tests/unit/lib/auth/oidc.test.ts`. La verificación de firma
   RS256 es responsabilidad de `oidc-client-ts` (la librería), no de nuestro código — diferir
   la E2E de esto es **low-risk**.

2. **Flujo PKCE real** dentro de `flujo-oidc-completo-analyst` (Requirement
   `flujo-oidc-completo-analyst`): el redirect a `/authorize` del mock OIDC → callback a
   `/auth/callback` queda diferido. El test MVP ejercita el flujo post-callback (autenticación
   ya completada) via `loginAs`, que es suficiente para validar los renders del `ChatPanel`,
   las fuentes citadas y el `ConfidenceBadge`.

3. **Tests nombrados diferidos**:
   - `mock_oidc_emits_valid_rs256_jwt_consumable_by_authstore` — diferido a B8
   - `mock_oidc_no_external_network_dependency` — diferido a B8

**El contrato de esta spec NO se elimina** — los Requirements `mock-oidc-strategy` y la rama
PKCE de `flujo-oidc-completo-analyst` permanecen documentados abajo como la especificación
completa de lo que B8 debe implementar.

**Nota sobre la firma del token inyectado:** donde esta spec dice que el token inyectado
"MUST ser un JWT RS256 firmado por la clave del mock OIDC (no un JWT falso no verificable)",
el MVP usa un token con firma falsa (`fakesig_e2e_mock`). Esto es válido porque `jwt-decode`
(usado en `authStore.ts`) **no verifica la firma** — solo decodifica el payload. La
verificación de firma RS256 la realiza el backend (via `OIDCAuthAdapter`) sobre tokens
**reales** — no sobre los tokens E2E de test. El riesgo es cero en el contexto del suite E2E
(el backend es mockeado via `page.route`). Esta excepción es explícita y acotada al entorno
de test E2E del MVP.

---

## Nota de testing

Esta capability es la UNICA especificacion cuyo modo de testing es exclusivamente **Playwright (E2E)**. No hay tests Vitest en este spec.

Los tests DEBEN:

- Ejecutarse con `npm run test:e2e` (alias de `playwright test`) desde `apps/frontend/`.
- Correr contra el servidor Next.js levantado por `playwright.config.ts` (`webServer`) y un backend de test accesible en la URL configurada por `NEXT_PUBLIC_API_URL`.
- Usar un **mock OIDC** (no Keycloak real) que emita JWT RS256 validos con las claims del contrato frozen (`Claims`): `sub`, `org_id`, `project_ids`, `roles` (dict project_id → Role), `jti`, `exp`. El mock OIDC DEBE exponer los endpoints minimos: `/.well-known/openid-configuration`, `/jwks`, `/authorize`, `/token`. Puede implementarse como un servidor HTTP en el proceso de test (Playwright `globalSetup`) o usando una libreria como `mock-jwks` o `@axa-fr/oidc-client-mock`.
- Usar un **backend de test** (testcontainer Postgres+pgvector o un servidor HTTP mock — `msw` en modo Node o un servidor Express efimero) que devuelva respuestas fijas que espejen el contrato frozen (`QueryResponse`: `answer`, `sources: list[dict]` con `source_url`, `chunk_index` y `text` —el texto del fragmento, ausente en turnos anteriores a `fragmentos-en-panel-de-fuentes`—, `confidence: float|null`, `status`; `CreateSourceResponse`: `source_id`, `job_id`, `status:"queued"`).
- Cada test es INDEPENDIENTE: no comparte estado de sesion entre tests (cada test llama a `auth.loginAs(role)` que setea el token en sessionStorage/memoria ANTES de navegar, evitando el flujo OIDC completo en cada caso — ver Requirement `login-programatico-por-rol`).
- Los tests DEBEN fallar (RED) si el flujo OIDC no completa, si el componente no renderiza la respuesta del backend, o si un control visible no deberia estarlo segun el rol.
- Nombres de test canonicos: los definidos en `_Verificacion playwright:_` de cada Scenario.

Runner:
```
npm run test:e2e                          # todos los escenarios
npx playwright test e2e/analyst-flow.spec.ts --headed   # un archivo con UI
npx playwright test --reporter=html       # reporte HTML para CI
```

---

## Declaración de estado de la suite E2E (2026-09-08) — leer antes que cualquier requirement

Esta declaración es **a nivel de suite a propósito**. Tratar estos casos de a uno es exactamente cómo
se revisó una mitad de un par de tests y no la otra; los requirements de abajo la referencian en vez
de repetirla.

1. **Ningún job de CI invoca Playwright.** El script `test:e2e` existe (`apps/frontend/package.json`)
   y nada lo llama. Verificado el 2026-09-08 con un barrido sin truncar sobre `.gitlab-ci.yml` y
   `.github/`: cero coincidencias. O sea que **ningún requirement de esta capability tiene hoy
   evidencia ejecutada**, y un escenario verde acá no significa nada hasta que alguien lo corra.
2. **El helper de login no mockea `GET /me`.** `tests/e2e/helpers/auth.ts:36-45` lo documenta él
   mismo: `authStore.setSession` ya no lee `org_id`/`project_ids`/`roles_json` del token —sólo valida
   `sub`/`jti`/`exp`— y resuelve los permisos desde `GET /me`, respuesta que este helper **no
   siembra**. Su propio comentario lo declara *"tracked as a risk, not silently assumed to still
   work"*.
3. **Consecuencia para leer los escenarios de abajo.** Los fixtures que muestran
   `roles: { "proj-1": "analyst" | "viewer" }` describen con exactitud **lo que el helper sigue
   inyectando en el payload**, y por eso NO se reescriben uno por uno. Lo que está muerto no es el
   literal sino la **inferencia**: ese mapa ya no determina qué ve el usuario. Donde un escenario
   derivaba visibilidad de un rol, la fuente vigente es el permiso nombrado resuelto por `GET /me`.
4. **Rehacer la superficie E2E es su propio lote.** Esta declaración registra el estado; no lo
   arregla.

---

## Requirements

### Requirement: mock-oidc-strategy

El suite E2E MUST usar un proveedor OIDC de test (mock OIDC) que emita JWT RS256 con las
claims del contrato frozen. MUST NOT depender de un Keycloak real ni de ninguna red externa
en CI. El mock OIDC MUST exponer al menos: `/.well-known/openid-configuration` (con
`issuer`, `jwks_uri`, `authorization_endpoint`, `token_endpoint`), un endpoint JWKS con la
clave publica RS256, y un endpoint `/token` que intercambie un code PKCE por un
`access_token` con las claims configuradas por el test. Las claims del token MUST
incluir los campos que `authStore.setSession` valida: `sub` (str), `jti` (str) y `exp` (unix
timestamp). `org_id`, `project_ids` y `roles` PUEDEN seguir viajando en el payload —el contrato
`Claims` los conserva (`ports/auth_port.py:23`)— pero MUST NOT tratarse como fuente de
autorización: los permisos se resuelven contra `GET /me`, y leer `claims.roles` para autorizar está
prohibido por un guard AST (`tests/unit/test_claims_are_not_an_authorization_input.py:95`).
MUST NOT existir en esta spec una enumeración de valores de rol ni una tabla rol→permiso: el enum
`Role` no existe en producción y `test_frontend_has_no_local_permission_table`
(`tests/unit/lib/auth/useCan.test.ts:147`) prohíbe la tabla local.
El mock OIDC MUST iniciarse
en `globalSetup` de Playwright y detenerse en `globalTeardown`. Su URL MUST inyectarse
como variable de entorno `NEXT_PUBLIC_OIDC_ISSUER` al servidor Next.js del `webServer`.
MUST NOT almacenarse ningun secret real (client_secret, clave privada de produccion) en el
repositorio — la clave RS256 del mock OIDC es efimera y generada en runtime por el test.
(Previously: *"Las claims … MUST incluir exactamente los campos del contrato frozen `Claims`: `sub`, `org_id`, `project_ids`, `roles`, `jti`, `exp`. El rol MUST ser uno de los valores del enum frozen `Role`: `org_admin | project_manager | analyst | qa | viewer | none`."*)

#### Scenario: el mock OIDC emite un JWT RS256 valido consumible por el AuthStore

- **GIVEN** el mock OIDC iniciado en `globalSetup` con una clave RS256 generada en runtime
- **AND** claims configuradas: `{ sub: "u-1", org_id: "org-test", project_ids: ["proj-1"], roles: { "proj-1": "analyst" }, jti: "jti-abc", exp: <ahora + 3600> }`
- **WHEN** el frontend completa el flujo PKCE contra el mock OIDC y recibe el `access_token`
- **THEN** `authStore.claims` contiene exactamente `{ sub: "u-1", org_id: "org-test", project_ids: ["proj-1"], roles: { "proj-1": "analyst" } }`
- **AND** `authStore.status === "authed"`
- **AND** el token NO esta en `localStorage` (XSS — MUST NOT)
- _Verificacion playwright:_ `mock_oidc_emits_valid_rs256_jwt_consumable_by_authstore`

#### Scenario: el mock OIDC no depende de red externa en CI

- **GIVEN** el entorno CI sin acceso a Keycloak ni a ningun IdP externo
- **WHEN** se ejecuta `npm run test:e2e`
- **THEN** el suite completa los 3 flujos criticos (analyst, viewer, unauthenticated) en menos de 120s
- **AND** ningun test realiza requests HTTP a dominios fuera de `localhost`
- _Verificacion playwright:_ `mock_oidc_no_external_network_dependency`

---

### Requirement: login-programatico-por-rol

Para evitar repetir el flujo OIDC completo (browser redirect → authorize → callback) en cada
test, el suite MUST proveer un helper `auth.loginAs(role: 'analyst' | 'viewer', projectId: string)`
que inyecta el token directamente en `sessionStorage` y en el `authStore` de Zustand via
`page.evaluate`, simulando el estado post-callback. Este helper MUST usarse en `beforeEach`
de cada test que requiera autenticacion. MUST NOT leer ni escribir `localStorage` (violacion
del contrato de seguridad AD-B6-2: token en memoria/sessionStorage, NUNCA localStorage).
El token inyectado MUST ser un JWT RS256 firmado por la clave del mock OIDC (no un JWT
falso no verificable) para que el `authStore` lo valide con `jwt-decode` correctamente.
Solo el test `analyst-full-oidc-flow` (Requirement `flujo-oidc-completo-analyst`) DEBE
ejercer el flujo PKCE real (redirect completo) para validar el callback una vez.

#### Scenario: loginAs inyecta el token en sessionStorage sin tocar localStorage

- **GIVEN** una pagina en blanco (sin sesion activa)
- **WHEN** `await auth.loginAs('analyst', 'proj-1')` se ejecuta en `beforeEach`
- **THEN** `sessionStorage.getItem('oidc:token')` (o la clave equivalente usada por `authStore`) contiene el JWT
- **AND** `localStorage.getItem('oidc:token')` es `null`
- **AND** `authStore.status` evaluado via `page.evaluate` retorna `"authed"`
- _Verificacion playwright:_ `login_programatico_no_usa_localstorage`

#### Scenario: loginAs configura claims correctas segun el rol

- **GIVEN** `auth.loginAs('viewer', 'proj-1')` ejecutado
- **WHEN** se evalua `window.__authStore.getState().claims` via `page.evaluate`
- **THEN** `claims.roles["proj-1"] === "viewer"`
- **AND** `claims.org_id === "org-test"`
- _Verificacion playwright:_ `login_programatico_configura_claims_por_rol`

---

### Requirement: flujo-oidc-completo-analyst

Un usuario con rol `analyst` en el proyecto activo MUST poder completar el flujo completo:
login OIDC via PKCE → envio de pregunta → visualizacion de la
respuesta del backend (`answer`, `sources` citados con `source_url`, `chunk_index` y `text`,
`confidence` como numero visible). Este test MUST ejercer el flujo PKCE real (redirect
browser a `/authorize` del mock OIDC → callback a `/auth/callback`) al menos una vez para
validar la integracion end-to-end. El backend de test MUST retornar una `QueryResponse`
con `{ answer: "Un acorde es...", sources: [{ source_url: "s3://bucket/doc.pdf", chunk_index: 2, text: "Un acorde mayor se forma con..." }], confidence: 0.82, status: "ok" }`.
El frontend MUST renderizar el `answer` textualmente, cada `source_url` como texto (nombre de
archivo) junto a su conteo de fragmentos y al texto de cada fragmento, y el `confidence` como numero
visible (PRD §5.3). Ningún `source_url` MUST renderizarse como enlace.
MUST NOT requerir intervencion manual del usuario (el test es completamente automatizado).

El control de alta de source es **sólo del sujeto Admin**
(`sources-management §alta-de-fuente-gateada-por-permiso-nombrado`), así que el scenario de alta de
este bloque MUST ejecutarse con un sujeto Admin, no con el analyst.
(Previously, `fragmentos-en-panel-de-fuentes`: cada `source_url` se renderizaba "como enlace o texto
citado con el `chunk_index`", y el fixture no llevaba `text`.)
(Previously: el scenario de alta lo ejecutaba un sujeto *"con el permiso nombrado de alta de fuentes
concedido (`useCan("gestionar_fuentes_propias")` → `true`)"*.)

#### Scenario: analyst loguea via OIDC y ve la respuesta con fuentes y confidence

- **GIVEN** el mock OIDC configurado con claims `{ sub: "u-analyst", org_id: "org-test", project_ids: ["proj-1"], roles: { "proj-1": "analyst" } }`
- **AND** el backend de test configurado para responder a `POST /query` con `{ answer: "Un acorde es la combinacion de tres o mas notas", sources: [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2, text: "Un acorde mayor se forma con la tonica, la tercera mayor y la quinta justa" }], confidence: 0.82, status: "ok" }`
- **WHEN** el browser navega a `/login`
- **AND** completa el flujo PKCE (redirect → mock OIDC authorize → callback)
- **AND** escribe `"que es un acorde?"` en el input del `ChatComposer` y hace submit
- **THEN** el `ChatPanel` muestra el texto `"Un acorde es la combinacion de tres o mas notas"`
- **AND** al abrir el panel de fuentes se ven `teoria-musical.pdf`, `1 fragmento` y el texto del fragmento
- **AND** no existe ningún `link` cuyo nombre o `href` contenga `teoria-musical.pdf`
- **AND** muestra el numero `0.82` o su representacion porcentual visible (el `ConfidenceBadge` renderiza el valor de `confidence`)
- _Verificacion playwright:_ `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence` —
  test EXISTENTE, **cuerpo modificado** (antes buscaba un `link` a la fuente; el fixture de
  `tests/e2e/fixtures/mock-backend.ts` lleva `text`)
  (`hide-chat-collection-selector`: el paso *"selecciona el proyecto `proj-1` en el `CollectionSelector`"* se
  retiró del scenario y del test: el chat ya no tiene control de colección, ver
  `chat-query §el-chat-no-ofrece-ningun-control-de-coleccion`. Ese paso era además la causa del
  timeout `getByRole("combobox")` registrado en `chat-query §e2e-regression-gate-against-pre-change-control`.)

#### Scenario: el ConfidenceBadge muestra color verde para confidence >= 0.7

- **GIVEN** el analyst autenticado (via `auth.loginAs`) y la respuesta del backend con `confidence: 0.82`
- **WHEN** el `ChatPanel` renderiza la respuesta
- **THEN** el elemento `[data-testid="confidence-badge"]` tiene la clase CSS de color verde (tailwind `text-green-*` o clase equivalente configurada)
- **AND** muestra el valor `0.82` legible
- _Verificacion playwright:_ `confidence_badge_verde_para_confidence_alto`

#### Scenario: el sujeto Admin ve el control de alta de source

- **GIVEN** el sujeto Admin autenticado, con `proj-1` en su conjunto resuelto
- **WHEN** navega a `/sources`
- **THEN** el control de alta de source ("+ Nueva fuente") esta VISIBLE y HABILITADO
- _Verificacion playwright:_ `admin_ve_control_alta_source`, **reemplaza** a
  `analyst_ve_control_alta_source` (un `test.fixme` de `tests/e2e/analyst-flow.spec.ts`, ya retirado), que
  afirmaba el control para un analyst y buscaba un `data-testid` que vive sólo en un componente sin
  punto de entrada. MUST afirmar sobre el control vivo de la página
  (Previously: GIVEN *"el usuario autenticado en `proj-1` con el permiso nombrado de alta de fuentes
  concedido"*, WHEN *"navega a `/chat` o a la ruta de sources"*.)

---

### Requirement: rbac-viewer-no-ve-control-alta-source

Un usuario que **no es el sujeto Admin** MUST NOT ver el control de alta de source ni ningún otro
control cuya acción exija ser el Admin. Si entra directamente a `/sources`, MUST ver, **dentro del
shell**, el mensaje de acceso denegado de
`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`, sin tabla ni control de
alta, y **MUST NOT** ser redirigido fuera del shell. El backend sigue siendo la autoridad: toda la
superficie de fuentes responde 403 a quien no es el Admin.
(Previously: *"Un usuario sin el permiso nombrado de alta de fuentes MUST NOT ver el control … El
ocultamiento MUST implementarse con … `useCan(permission: PermissionKey)` … Si el usuario entra
directamente a `/sources`, MUST ver la página con el formulario de alta oculto o deshabilitado, y
MUST NOT ser redirigido (la ruta es protegida por autenticación, no por permiso)"*. La ruta pasa a
estar protegida por **sujeto**, y el gate deja de ser un permiso nombrado.)

El slug conserva `viewer` aunque el eje ya no es un rol: lo cita el encabezado de
`tests/e2e/viewer-flow.spec.ts:4`, y renombrarlo fabricaría la referencia colgada.

#### Scenario: viewer no ve el boton de alta de source en la UI

- **GIVEN** `auth.loginAs('viewer', 'proj-1')` ejecutado (claims: `{ roles: { "proj-1": "viewer" } }`)
- **WHEN** el browser navega a `/chat`
- **THEN** el elemento con `data-testid="add-source-btn"` NO existe en el DOM (o tiene `display:none`)
- **AND** ningun elemento con texto "Agregar fuente" o "Add source" es visible
- _Verificacion playwright:_ `viewer_en_sources_ve_acceso_denegado_sin_alta` —
  (ajuste del archivado de `admin-acceso-completo-y-shell`: el test que este scenario citaba navegaba
  a `/chat`, que nunca monta el control de alta para ningún rol, así que era un no-op y se retiró;
  ver el encabezado de `tests/e2e/viewer-flow.spec.ts`. La ausencia del alta se verifica en
  `/sources`, la única página que monta el control)

#### Scenario: viewer que entra a /sources ve acceso denegado, sin alta

- **GIVEN** `auth.loginAs('viewer', 'proj-1')` ejecutado
- **WHEN** el browser navega a `/sources`
- **THEN** la pagina carga dentro del shell, sin redirect
- **AND** muestra el mensaje de acceso denegado
- **AND** no hay tabla de fuentes ni control de alta
- _Verificacion playwright:_ `viewer_en_sources_ve_acceso_denegado_sin_alta` — **a crear**, **reemplaza**
  a `viewer_accede_sources_page_pero_no_ve_form` (`tests/e2e/viewer-flow.spec.ts:69`), cuyo nombre
  afirma que el viewer accede a la página. Las citas del nombre viejo en
  `tests/e2e/viewer-flow.spec.ts:7,19`, `tests/e2e/analyst-flow.spec.ts:149` y
  `tests/e2e/fixtures/mock-backend.ts:394` MUST actualizarse en el mismo commit
  (Previously: *"viewer puede ver la pagina de chat pero no el formulario de alta — la pagina carga
  sin error (no 403, no redirect) … el formulario de alta NO es visible"*.)

#### Scenario: un sujeto que no es Admin puede igualmente preguntar y ver la respuesta

- **GIVEN** `auth.loginAs('viewer', 'proj-1')` ejecutado
- **AND** el backend de test responde a `POST /query` con `{ answer: "Respuesta de prueba", sources: [], confidence: 0.0, status: "ok" }`
- **WHEN** el viewer escribe `"pregunta de prueba"` y hace submit en el `ChatComposer`
- **THEN** el `ChatPanel` muestra `"Respuesta de prueba"` — preguntar no exige ser Admin ni un permiso nombrado; lo concede la pertenencia de la colección (`require_scope()`, `api/routers/query.py:245`)
- **AND** el `ConfidenceBadge` esta visible (aunque sea en gris para confidence 0.0)
- _Verificacion playwright:_ `viewer_puede_preguntar_y_ver_respuesta`
  (es el control positivo de la decisión del usuario: los demás roles **siguen consultando** según su alcance)

---

### Requirement: ruta-protegida-redirige-a-login-sin-token

Una visita sin token de autenticacion a cualquier ruta protegida (bajo `(app)/`, ej. `/chat`,
`/sources`), **sin otra pestaña autenticada abierta en el mismo contexto de navegador**, MUST
resultar en una redireccion automatica a `/login`, después de la espera acotada del handoff entre
pestañas. El `AuthGuard` en `(app)/layout.tsx` es el responsable de esta redireccion. MUST NOT
exponer el contenido de la ruta protegida a un usuario no autenticado (ni siquiera un flash breve de
contenido). MUST NOT retornar 401 ni 403 HTTP (es una redireccion del lado del cliente, no del
servidor). La URL final MUST ser `/login` sin parámetro `redirect`. La ruta `/login` MUST ser
accesible sin autenticacion (no redirige nuevamente).
(Previously: el GIVEN no consideraba otras pestañas —no había handoff— y la URL final podía ser
`/login?redirect=/chat` a elección del apply.)

#### Scenario: visita sin token a /chat redirige a /login

- **GIVEN** un contexto de browser nuevo, sin sesion activa (sin token en sessionStorage ni en memoria)
- **AND** sin otra pestaña autenticada en ese contexto
- **AND** ningun token previo en el `authStore` (estado inicial `status: "anon"`)
- **WHEN** el browser navega directamente a `/chat`
- **THEN** la URL final es `/login`, sin parámetro `redirect`
- **AND** la pagina muestra el boton de inicio de sesion
- **AND** el contenido del `ChatPanel` NO es visible en ningun momento (sin flash de contenido)
- _Verificacion playwright:_ `ruta_protegida_sin_token_redirige_a_login`

#### Scenario: visita sin token a /sources redirige a /login

- **GIVEN** un contexto de browser nuevo, sin sesion activa y sin otra pestaña autenticada
- **WHEN** el browser navega directamente a `/sources`
- **THEN** la URL final es `/login`, sin parámetro `redirect`
- **AND** el formulario de sources NO es visible
- _Verificacion playwright:_ `ruta_sources_sin_token_redirige_a_login`

#### Scenario: /login es accesible sin autenticacion

- **GIVEN** el browser sin sesion activa
- **WHEN** el browser navega a `/login`
- **THEN** HTTP 200 (o la pagina carga correctamente en Next.js App Router)
- **AND** la URL permanece en `/login` (no redirige en loop)
- **AND** el elemento de accion de login (boton "Iniciar sesion" o similar) es visible
- _Verificacion playwright:_ `login_page_accesible_sin_autenticacion`

---

### Requirement: token-nunca-en-localstorage

En ningun flujo E2E (login OIDC completo, reload de pagina, navegacion entre rutas) MUST el
token de acceso almacenarse en `localStorage`. El unico storage permitido (ademas de la
memoria de Zustand) es `sessionStorage`. Esta restriccion deriva de AD-B6-2 (vector XSS).
El test MUST verificarlo inspeccionando `localStorage` via `page.evaluate` despues del login
y despues de un reload de pagina.

#### Scenario: el token no aparece en localStorage tras el login OIDC completo

- **GIVEN** el analyst que completa el flujo OIDC completo (el test `flujo-oidc-completo-analyst`)
- **WHEN** el login completa exitosamente y el `authStore.status` es `"authed"`
- **THEN** `page.evaluate(() => Object.keys(localStorage))` NO contiene ninguna clave que incluya el texto del access_token o el string "oidc" relacionado a tokens
- **AND** `page.evaluate(() => sessionStorage.getItem('oidc:token'))` (o la clave real) NO es `null`
- _Verificacion playwright:_ `token_no_en_localstorage_tras_login`

#### Scenario: el token no aparece en localStorage tras reload de pagina

- **GIVEN** el analyst autenticado (via `auth.loginAs`)
- **WHEN** `page.reload()` se ejecuta
- **THEN** `authStore.status` sigue siendo `"authed"` (rehidratacion desde sessionStorage)
- **AND** `localStorage` no contiene el token
- _Verificacion playwright:_ `token_no_en_localstorage_tras_reload`

---

### Requirement: boundary-arquitectonico-verificado-en-e2e

Los tests E2E MUST verificar indirectamente que la frontera arquitectonica del design §0 no
fue rota: el cliente HTTP del browser (TanStack Query hooks + la capa `lib/api`) MUST
enviar el header `Authorization: Bearer <token>` en la request de consulta —`POST /query/stream`
con el streaming activo, `POST /query` sin él—. El test
MUST interceptar **los dos** endpoints con `page.route()` o `page.on('request', ...)` de Playwright,
MUST aseverar que al menos una request de consulta fue observada (para no ser verde por vacuidad) y
verificar la presencia del header en ella. MUST NOT verificar el valor del token (es un detalle
interno del `authStore`), solo que el header existe y tiene el formato `Bearer <algo>`.
Este requirement NO testea la logica interna del componente — testea el comportamiento
observable del browser en el flujo completo.
(Previously: el header se exigía "en los requests a `POST /query`" y el interceptor era
`page.route('**/query', ...)`, que no ve `/query/stream`.)

#### Scenario: la request de consulta incluye el header Authorization Bearer en el browser

- **GIVEN** `auth.loginAs('analyst', 'proj-1')` ejecutado
- **AND** interceptores Playwright sobre `**/query` y `**/query/stream` que capturan los headers del request
- **WHEN** el analyst envia una pregunta en el `ChatComposer`
- **THEN** se observó exactamente una request de consulta
- **AND** tiene el header `Authorization` con valor que empieza por `"Bearer "`
- **AND** el valor no es `"Bearer null"` ni `"Bearer undefined"`
- _Verificacion playwright:_ `post_query_envia_authorization_bearer` — test EXISTENTE, **cuerpo modificado** (intercepta los dos endpoints y asevera que hubo request)

---

### Requirement: shell-and-home-smoke

Un usuario autenticado de cualquiera de los roles del PRD §3.1 MUST poder cargar `/`, ver el
nuevo navbar, el `sidebar-consultas` y ambas cards de módulo, y navegar a
`/chat` activando una card de módulo. Esto cierra el hueco que dejó el
suite anterior, donde ningún escenario verificaba la ruta raíz. El wordmark del
sidebar MUST afirmarse por NOMBRE ACCESIBLE (`getByRole("img", { name: "Tekiio" })`),
nunca por el texto literal que renderizaba antes de existir el asset SVG — el nombre
accesible es el contrato; el tratamiento visual del wordmark no lo es.

#### Scenario: el usuario autenticado carga / y ve el nuevo shell y el contenido de inicio

- GIVEN `auth.loginAs('analyst', 'proj-1')` ejecutado
- WHEN el navegador navega a `/`
- THEN el navbar, el wordmark (por nombre accesible "Tekiio"), el `sidebar-consultas`,
  el titular de saludo y ambas cards de módulo son visibles
- _Verificacion playwright:_ `authenticated_user_sees_shell_and_home_on_root_route`

#### Scenario: activar una card de módulo navega a /chat

- GIVEN la pantalla de inicio autenticada del escenario anterior
- WHEN se activa la card "Agente de Soporte"
- THEN el navegador navega a `/chat`
- _Verificacion playwright:_ `module_card_activation_navigates_to_chat`

---

### Requirement: unauthenticated-root-redirects-to-login

Un navegador no autenticado que visita `/` MUST ser redirigido a `/login`,
igual que el comportamiento vigente de rutas protegidas ahora que `/` renderiza
`inicio` en lugar de un redirect pelado.

#### Scenario: la visita no autenticada a / redirige a /login

- GIVEN ninguna sesión OIDC establecida
- WHEN el navegador navega a `/`
- THEN es redirigido a `/login`
- _Verificacion playwright:_ `unauthenticated_root_visit_redirects_to_login`

### Requirement: e2e-seleccion-multiple-y-reinicio-de-nueva-consulta

El suite E2E MUST cubrir, contra `tests/e2e/fixtures/mock-backend.ts`, el flujo de selección
múltiple de punta a punta: armar una selección mixta en una consulta nueva, verificar que el
`POST /query` la transporta como entradas por área y sensibilidad sin ningún id de colección, ver el
selector en solo lectura después de la primera respuesta, y reiniciar la selección con
`+ Nueva consulta` estando en la misma URL. El mock MUST devolver, para el listado y el detalle,
`scope_kind`, `scope_entries` / `scope.entries[].available` y `access_state` con la forma de
`conversation-endpoints`.

#### Scenario: una selección mixta viaja en el body y queda de solo lectura

- GIVEN `auth.loginAs('analyst', 'proj-1')` con `area_access` de dos áreas, y `/chat?new=1&scope=area&area_id=a-1`
- WHEN el usuario suma la carpeta `Confidencial` de `a-2`, pregunta y recibe la respuesta
- THEN el body interceptado de `POST /query` lleva `scope_kind: "selection"` y
  `entries: [{area_id: "a-1", sensitivities: null}, {area_id: "a-2", sensitivities: ["confidencial"]}]`,
  y ningún id de colección
- AND después de la respuesta el selector muestra `Tecnología + 1` y sus opciones no se pueden marcar
- _Verificacion playwright:_ `mixed_selection_travels_in_the_body_and_becomes_read_only`

#### Scenario: Nueva consulta sobre la misma URL reinicia la selección

- GIVEN `/chat?new=1` con dos áreas marcadas y ninguna pregunta enviada
- WHEN el usuario activa `+ Nueva consulta` en el sidebar
- THEN el selector muestra `Todas` y la siguiente pregunta viaja con `scope_kind: "general"`
- _Verificacion playwright:_ `new_query_link_on_the_same_url_resets_the_selection`

#### Scenario: un turno oculto se ve como aviso

- GIVEN el mock devuelve el detalle de `c-1` con un turno `hidden: true` entre dos visibles
- WHEN el usuario abre `/chat/c-1`
- THEN el turno del medio muestra "Contenido no disponible con tu acceso actual" y no muestra pregunta ni respuesta
- _Verificacion playwright:_ `hidden_turn_renders_the_access_notice`

#### Scenario: una conversación bloqueada se lista con su título y la marca

- GIVEN el mock devuelve en `GET /conversations` una fila con `access_state: "blocked"`
- WHEN el sidebar renderiza
- THEN la fila muestra su título original seguido de `(Conversación no disponible)`
- _Verificacion playwright:_ `blocked_conversation_is_listed_with_the_unavailable_marker`

---

> **Nota de reconciliacion design-vs-backend-schemas:**
>
> 1. **`sources` en `QueryResponse`**: el schema frozen (`query.py`) define `sources: list[dict[str, Any]]`.
>    El design §4 especifica que cada elemento DEBE contener `source_url: str` y `chunk_index: int`
>    (D-citas de B5), y desde `fragmentos-en-panel-de-fuentes` también `text: str`, el texto del
>    fragmento que vio el modelo (`query-answering §las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual`).
>    Los fixtures del backend de test llevan esas tres claves y ninguna otra. El test verifica que el
>    frontend muestra el nombre de archivo, el conteo de fragmentos y el texto del fragmento, sin
>    enlace (`§flujo-oidc-completo-analyst`).
>    (Previously: *"Esta spec usa esa forma en los fixtures del backend de test (no inventa campos
>    adicionales). El test verifica que el frontend renderiza `source_url` y `chunk_index` — no mas
>    campos porque el schema no los garantiza como required."*)
>
> 2. **`confidence: float | null`**: el schema frozen permite `None` (no calculado) y `0.0` (sin hits).
>    El design §4 (`ConfidenceBadge`) mapea `null` a "sin dato" y `0.0` a badge rojo/gris.
>    Esta spec usa `confidence: 0.0` en el fixture del viewer (sin contexto) y `confidence: 0.82`
>    en el fixture del analyst (con contexto). El color verde para ≥ 0.7 viene del design §4.
>
> 3. **`Claims.roles`**: el schema frozen (`auth_port.py:23`) sigue definiendo `roles: dict[str, str]`,
>    y los fixtures de estos tests siguen inyectando `{ "proj-1": "analyst" }` / `{ "proj-1": "viewer" }`
>    en el payload del JWT mockeado — eso es cierto y NO cambió. Lo que cambió es que **ese mapa ya no
>    decide nada**: `authStore.setSession` no lo lee (`tests/e2e/helpers/auth.ts:36-45`) y los permisos
>    salen de `GET /me`. **Se retiran de este punto la enumeración del enum `Role` y la tabla
>    `useCan('WRITE')` → rol** que estaban escritas a mano acá: el enum no existe en producción, y
>    **`test_frontend_has_no_local_permission_table`** (`tests/unit/lib/auth/useCan.test.ts:147`) es un
>    guard de FUENTE que prohíbe exactamente esa tabla — escribirla en un spec la resucita como
>    contrato. Ver la **Declaración de estado de la suite E2E** de arriba.
>    (Previously: *"El enum `Role` tiene los valores: `org_admin | project_manager | analyst | qa |
>    viewer | none`. El `useCan('WRITE')` mapea `analyst`, `qa`, `project_manager`, `org_admin` →
>    WRITE; `viewer` → solo READ."*)
>
> 4. **`CreateSourceResponse`**: el schema frozen define `source_id: str`, `job_id: str`, `status: str = "queued"`.
>    Los E2E de sources-management solo verifican que el viewer NO ve el form (RBAC UI). El submit
>    exitoso de sources queda cubierto por la spec `sources-management`. Esta spec no duplica ese flujo.
>
> 5. **Estrategia mock OIDC**: el design §8 menciona "Keycloak testcontainer con realm pre-cargado
>    OR un mock que emite JWT RS256 con las claims". Esta spec opta por el mock OIDC (no testcontainer
>    de Keycloak) como estrategia primaria en CI: menor overhead, cero dependencia de red externa,
>    mismo nivel de validacion para el frontend (el `oidc-client-ts` valida la firma RS256 del mock
>    igual que la de Keycloak real). Un Keycloak testcontainer puede usarse en entornos de integracion
>    plena (no CI rapido) — eso queda fuera del scope de esta spec.

---

### Requirement: una-pestana-nueva-entra-con-la-sesion-de-otra-del-mismo-contexto

En un mismo contexto de navegador, una página nueva que navega a una ruta protegida mientras otra
página del contexto está autenticada MUST entrar sin pasar por `/login`, recibiendo la sesión por
`BroadcastChannel` (`frontend-auth §la-sesion-se-entrega-entre-pestanas-del-mismo-origen`). Un
logout explícito en una página MUST llevar a `/login` a las demás. Ninguna página MUST tener el token
en `localStorage`. La sesión de la página A MUST sembrarse con `page.addInitScript` (que es por
página), de modo que la página B no lo reciba por la siembra. Este e2e es además la primera medición
real de la latencia contra `HANDOFF_WAIT_MS = 400`, que el design declara hipótesis.

#### Scenario: la página B entra sin login gracias a la página A

- **GIVEN** la página A autenticada en `/chat` y la página B en el mismo contexto, sin token propio
- **WHEN** B navega directamente a `/chat`
- **THEN** B queda en `/chat` sin pasar por `/login`
- **AND** `localStorage` no contiene el token en ninguna de las dos
- _Verificación playwright:_ `pestana_nueva_entra_con_la_sesion_de_otra_pestana` (`tests/e2e/session-handoff.spec.ts`)

#### Scenario: el logout en A lleva a B a /login

- **GIVEN** A y B autenticadas en el mismo contexto
- **WHEN** A cierra sesión desde el menú de usuario
- **THEN** B termina en `/login`
- _Verificación playwright:_ `logout_en_una_pestana_cierra_las_demas` (`tests/e2e/session-handoff.spec.ts`)

---

### Requirement: en-e2e-el-backend-de-test-responde-la-consulta-por-json-y-por-stream

Donde un requirement o escenario vigente de esta capacidad dice que "el backend de test responde a
`POST /query` con X", o intercepta el body de `POST /query`, MUST leerse como la request de consulta
que el browser emita: el mock MUST servir el mismo `QueryResponse` X como cuerpo JSON en `**/query` y
como `data` del evento `final` en `**/query/stream`, y una aserción sobre el body MUST aplicarse a la
request que efectivamente se emitió. Los E2E MUST correr con el streaming activo (la configuración
por defecto) para ejercer el camino real.

#### Scenario: el flujo del analyst renderiza la respuesta llegada por stream

- **GIVEN** el mock de la configuración por defecto (streaming activo)
- **WHEN** el analyst pregunta "que es un acorde?"
- **THEN** la request emitida es `POST /query/stream` y el `ChatPanel` muestra el `answer`, las fuentes y la confianza del fixture
- _Verificacion playwright:_ `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence` — test EXISTENTE, **cuerpo modificado** (asevera el endpoint emitido)
