# Delta for frontend-e2e

Base: `openspec/specs/frontend-e2e/spec.md`. Cambio: `hide-chat-collection-selector`.

El chat deja de ofrecer un selector de colección (`chat-query
§el-chat-no-ofrece-ningun-control-de-coleccion`). El flujo E2E del analyst incluía el paso
"selecciona el proyecto en el `CollectionSelector`", que ya no es ejecutable. Se retira el paso del
scenario y de los specs de Playwright que lo hacían (`analyst-flow.spec.ts` x3,
`chat-single-scroller.spec.ts`, `viewer-flow.spec.ts`).

## MODIFIED Requirements

### Requirement: flujo-oidc-completo-analyst

Un usuario con rol `analyst` en el proyecto activo MUST poder completar el flujo completo:
login OIDC via PKCE → envio de pregunta → visualizacion de la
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
- **AND** escribe `"que es un acorde?"` en el input del `ChatComposer` y hace submit
- **THEN** el `ChatPanel` muestra el texto `"Un acorde es la combinacion de tres o mas notas"`
- **AND** muestra al menos un elemento que contiene `"s3://mobeats-kb/teoria-musical.pdf"` (source_url) y el numero `2` (chunk_index)
- **AND** muestra el numero `0.82` o su representacion porcentual visible (el `ConfidenceBadge` renderiza el valor de `confidence`)
- _Verificacion playwright:_ `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`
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
- _Verificacion playwright:_ `admin_ve_control_alta_source` — **a crear**, **reemplaza** a
  `analyst_ve_control_alta_source` (`tests/e2e/analyst-flow.spec.ts:167`, en `test.fixme`), que
  afirmaba el control para un analyst y buscaba un `data-testid` que vive sólo en un componente sin
  punto de entrada. MUST afirmar sobre el control vivo de la página
  (Previously: GIVEN *"el usuario autenticado en `proj-1` con el permiso nombrado de alta de fuentes
  concedido"*, WHEN *"navega a `/chat` o a la ruta de sources"*.)
