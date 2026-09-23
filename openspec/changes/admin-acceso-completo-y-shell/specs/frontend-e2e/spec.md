# Delta for frontend-e2e

Base: `openspec/specs/frontend-e2e/spec.md`.

- **MODIFIED** `rbac-viewer-no-ve-control-alta-source`: su cuerpo manda que un usuario sin el
  permiso que entra a `/sources` *"MUST ver la página … y MUST NOT ser redirigido (la ruta es
  protegida por autenticación, no por permiso)"*. Con este cambio la ruta pasa a estar protegida
  por **sujeto**: el MUST queda colgado. **No estaba en el brief ni en el proposal**; lo encontró el
  barrido de `/sources` sobre `openspec/specs/`.
- **MODIFIED** `flujo-oidc-completo-analyst`: su scenario *"un sujeto con el permiso de alta ve el
  control de alta de source"* pasa a ser del **sujeto Admin**.

Los dos bloques se copian enteros. Los dos e2e que recorren `/sources` como no-Admin son
`tests/e2e/viewer-flow.spec.ts:69-70` (`viewer_accede_sources_page_pero_no_ve_form`) y
`tests/e2e/analyst-flow.spec.ts:167-172` (`analyst_ve_control_alta_source`, en `test.fixme`).
El helper `auth.loginAs` sólo conoce `'analyst' | 'viewer'`, y ninguno de los dos es el sujeto Admin:
para el scenario del Admin hace falta un fixture de sujeto Admin en el mock de `GET /me`.

## MODIFIED Requirements

### Requirement: flujo-oidc-completo-analyst

Un usuario con rol `analyst` en el proyecto activo MUST poder completar el flujo completo:
login OIDC via PKCE → seleccion de proyecto → envio de pregunta → visualizacion de la
respuesta del backend (`answer`, `sources` citados con `source_url` y `chunk_index`,
`confidence` como numero visible). Este test MUST ejercer el flujo PKCE real (redirect
browser a `/authorize` del mock OIDC → callback a `/auth/callback`) al menos una vez para
validar la integracion end-to-end. El backend de test MUST retornar una `QueryResponse`
con `{ answer: "Un acorde es...", sources: [{ source_url: "s3://bucket/doc.pdf", chunk_index: 2 }], confidence: 0.82, status: "ok" }`.
El frontend MUST renderizar el `answer` textualmente, cada `source_url` como enlace
o texto citado con el `chunk_index`, y el `confidence` como numero visible (PRD §5.3).
MUST NOT requerir intervencion manual del usuario (el test es completamente automatizado).

El control de alta de source es **sólo del sujeto Admin**
(`sources-management §alta-de-fuente-gateada-por-permiso-nombrado`), así que el scenario de alta de
este bloque MUST ejecutarse con un sujeto Admin, no con el analyst.
(Previously: el scenario de alta lo ejecutaba un sujeto *"con el permiso nombrado de alta de fuentes
concedido (`useCan("gestionar_fuentes_propias")` → `true`)"*.)

#### Scenario: analyst loguea via OIDC y ve la respuesta con fuentes y confidence

- **GIVEN** el mock OIDC configurado con claims `{ sub: "u-analyst", org_id: "org-test", project_ids: ["proj-1"], roles: { "proj-1": "analyst" } }`
- **AND** el backend de test configurado para responder a `POST /query` con `{ answer: "Un acorde es la combinacion de tres o mas notas", sources: [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2 }], confidence: 0.82, status: "ok" }`
- **WHEN** el browser navega a `/login`
- **AND** completa el flujo PKCE (redirect → mock OIDC authorize → callback)
- **AND** selecciona el proyecto `proj-1` en el `CollectionSelector`
- **AND** escribe `"que es un acorde?"` en el input del `ChatComposer` y hace submit
- **THEN** el `ChatPanel` muestra el texto `"Un acorde es la combinacion de tres o mas notas"`
- **AND** muestra al menos un elemento que contiene `"s3://mobeats-kb/teoria-musical.pdf"` (source_url) y el numero `2` (chunk_index)
- **AND** muestra el numero `0.82` o su representacion porcentual visible (el `ConfidenceBadge` renderiza el valor de `confidence`)
- _Verificacion playwright:_ `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`
  (con una sola colección, el paso "selecciona `proj-1`" es justamente el caso que el `<select>` sin
  placeholder no disparaba; ver `chat-query §selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`)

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
- _Verificacion playwright:_ `admin_ve_control_alta_source` — **a crear**, **reemplaza** a
  `analyst_ve_control_alta_source` (`tests/e2e/analyst-flow.spec.ts:167`, en `test.fixme`), que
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
- _Verificacion playwright:_ `viewer_no_ve_control_alta_source`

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
